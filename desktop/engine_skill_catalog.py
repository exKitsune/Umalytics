"""Immutable service-owned catalog snapshots for new simulations and captures."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re
import threading

from globalsim_bridge.adapter import ReferenceData, canonical
from globalsim_bridge.profiles import PROFILE_COMMITS
from globalsim_bridge.reference_snapshot import freeze
from globalsim_bridge.bundled_skills import ROWS, SOURCE
from globalsim_bridge.skill_catalog import Compiler, CONTRACT, audited_build, GRANDMASTERS_SOURCES
from storage import atomic_json, linked


def sha(value):
    return hashlib.sha256(canonical(value)).hexdigest()


class EngineSkillCatalog:
    def __init__(self, simulation):
        self.simulation = simulation
        self.directory = simulation.service.data_dir / 'engine-skill-catalogs'
        self.memo = None
        self._report = (None, {})
        self.display_cache = {}
        self.last_read = None
        self.display_lock = threading.Lock()

    @property
    def rejected(self):
        return self._report[1]

    def issues_for(self, key):
        """Only describe a failed import for the catalog that attempted it."""
        active, issues = self._report
        return issues if key and key == active else {}

    def path(self, key, display=False):
        if not re.fullmatch(r'[a-f0-9]{64}', str(key)):
            raise ValueError('Invalid skill catalog identity')
        folder = self.directory / 'display' if display else self.directory
        path = folder / (key + '.json')
        if linked(self.directory) or linked(folder) or linked(path):
            raise ValueError('Linked skill catalog refused')
        return path

    def read(self, key):
        path = self.path(key)
        if path.stat().st_size > 16*1024*1024:
            raise ValueError('Skill catalog too large')
        raw = path.read_bytes()
        # Only reuse an authenticated snapshot on an exact byte match.
        # Consumers treat the pinned definitions as immutable.
        cached = self.last_read
        if cached and cached[0] == key and cached[1] == raw:
            return cached[2]
        value = json.loads(raw)
        if sha(value) != key:
            raise ValueError('Skill catalog identity changed')
        value = freeze(value)
        self.last_read = key, raw, value
        return value

    def extend(self, manifest):
        candidates = [b for b in manifest['bundles'] if b.get('kind') == 'simulation' and b.get('profile') in PROFILE_COMMITS
                      and b.get('decisionTraceSchema') in ('umalytics-decisions-v1', 'umalytics-decisions-v2')]
        if not candidates: return manifest
        base = candidates[-1]
        build_path = self.simulation.path(base['artifact']).parent / 'build.json'
        if not build_path.is_file(): return manifest
        build = json.loads(build_path.read_bytes())
        if not audited_build(build) or build.get('artifactSha256') != base['artifact_sha256']:
            return manifest  # A new engine revision needs its own reviewed contract.
        catalog = getattr(self.simulation.service, 'catalog', None)
        master = getattr(self.simulation.service, 'game_race_data', None)
        installed = master.read() if master else {}
        master_source = installed.get('installedGameRaceSource')
        identity = sha(manifest), master_source and master_source['sha256']
        # Query the digest under the same lock as engine_snapshot. A cache
        # hit needs no copy of the underlying skill definitions. A miss
        # records the revision captured with the rows in case of a refresh.
        if self.memo and catalog and hasattr(catalog, 'engine_revision'):
            if self.memo[0] == (identity, catalog.engine_revision()):
                return deepcopy(self.memo[1])
        revision, rows, source = catalog.engine_snapshot() if catalog else (None, None, None)
        stamp = identity, revision
        if self.memo and self.memo[0] == stamp:
            return deepcopy(self.memo[1])
        refs = ReferenceData.load(self.simulation.path(base['appRoot']), self.simulation.path(base['resourceRoot']), base['profile'])
        if refs.fingerprint != base['data_sha256']:
            raise ValueError('Base simulator data changed')
        rows = {**ROWS, **(rows or {})}
        if installed.get('skills'):
            from master_metadata import engine_rows
            rows.update(engine_rows(installed['skills']))
        mechanics = build.get('instrumentation', {}).get('sourceSha256')
        gm = mechanics in GRANDMASTERS_SOURCES
        additions, presentation, rejected = Compiler.for_source(refs.skill_data, mechanics).additions(rows, refs.skill_data)
        snapshot = dict(contract=CONTRACT, artifact=base['artifact_sha256'], baseData=refs.fingerprint,
            source=source or SOURCE, rows={sid:rows[sid] for sid in additions}, definitions=additions, presentation=presentation)
        if gm:
            snapshot['mechanicsSource'] = mechanics
        if master_source:
            snapshot['installedGameSource'] = master_source
            snapshot['popularitySkills'] = {sid: {key: skill[key] for key in ('activateLot', 'branches', 'popularityBonuses') if key in skill}
                for sid, skill in installed.get('skills', {}).items()}
        key = sha(snapshot)
        path = self.path(key)
        self.directory.mkdir(parents=True, exist_ok=True)
        if not path.exists(): atomic_json(path, snapshot)
        extended = deepcopy(manifest)
        # Retain previous data identities so saved jobs and additional impact
        # samples keep precisely the definitions with which they were started.
        saved = sorted(self.directory.glob('*.json'), key=lambda p: (p.stem == key, p.name))
        by_base = {(b['artifact_sha256'], b['data_sha256']):b for b in candidates}
        for file in saved:
            try:
                value = self.read(file.stem)
                original = by_base.get((value['artifact'], value['baseData']))
                if not original: continue
                original_refs = refs if original == base else ReferenceData.load(self.simulation.path(original['appRoot']), self.simulation.path(original['resourceRoot']), original['profile'])
                updated = original_refs.with_skill_catalog(value)
                extended['bundles'].append({**original, 'engine_id': original['engine_id'] + '-skills-' + file.stem[:16],
                    'data_sha256': updated.fingerprint, 'skillCatalog': file.stem})
            except (ValueError, OSError, KeyError, TypeError):
                if file.stem == key: raise
                continue
        self._report = (key, rejected)
        self.memo = (stamp, extended)
        return deepcopy(extended)

    def display_reference(self, base_path, catalog, master_projection=None):
        """Persist matching mechanics for dashboard calculations, too."""
        # Parallel races share one content-addressed reference. Publish it once
        # before any dashboard opens it (Windows cannot replace an open file).
        with self.display_lock:
            return self._display_reference(base_path, catalog, master_projection)

    def _display_reference(self, base_path, catalog, master_projection):
        if not catalog and not master_projection: return base_path, hashlib.sha256(base_path.read_bytes()).hexdigest()
        stamp = base_path.stat()
        cache_key = (str(base_path), stamp.st_mtime_ns, stamp.st_size, sha(catalog),
                     (master_projection or {}).get('installedGameRaceSource', {}).get('sha256'))
        if cache_key in self.display_cache:
            return self.display_cache[cache_key]
        data = json.loads(base_path.read_bytes())
        if master_projection:
            from game_race_data import merge_metadata
            data['metadata'] = merge_metadata(data['metadata'], master_projection)
        for sid, row in (catalog or {}).get('presentation', {}).items():
            data['metadata']['skills'][sid] = row
            data['metadata']['skillNames'][sid] = row['name']
        if catalog:
            data['skillIds'] = sorted(set(data['skillIds']) | catalog['definitions'].keys(), key=int)
            data['engineSkillCatalog'] = sha(catalog)
        raw = canonical(data)
        key = hashlib.sha256(raw).hexdigest()
        path = self.path(key, True)
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            # atomic_json uses its own whitespace; this identity binds bytes.
            from storage import atomic_bytes
            atomic_bytes(path, raw)
        self.display_cache[cache_key] = (path, key)
        while len(self.display_cache) > 8:
            self.display_cache.pop(next(iter(self.display_cache)))
        return path, key


def references(config):
    refs = ReferenceData.load(config.umalytics_root, config.globalsim_root, config.profile)
    return refs.with_skill_catalog(config.skill_catalog) if getattr(config, "skill_catalog", None) else refs
