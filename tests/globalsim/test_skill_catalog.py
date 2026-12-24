"""Catalog compiler, immutable revisions and installed-engine integration."""
from copy import deepcopy
from dataclasses import replace
import hashlib
import os
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'desktop'))
from globalsim_bridge.adapter import ReferenceData, canonical
from globalsim_bridge.bundled_skills import ROWS
from globalsim_bridge.skill_catalog import Compiler, catalog_rows, CONTRACT, audited_build
from engine_skill_catalog import EngineSkillCatalog, references
from simulation_service import SimulationService
from sandbox_inputs import prepare
from globalsim_bridge.runtime import _run_worker, _canonical


def fixture():
    """Small contract fixture independent of an optional packaged engine."""
    return {'1': {'alternatives': [dict(condition='&'.join([
        'always==1', 'phase==1', 'phase>=2', 'distance_rate>=40', 'distance_rate<=50',
        'order_rate>=30', 'order_rate<=80', 'corner!=0', 'remain_distance>=399',
        'remain_distance<=401', 'order<=3', 'is_lastspurt==1', 'ground_type==2',
        'blocked_side_continuetime>=2', 'grade==100', 'popularity<=3',
        'distance_type==4', 'is_finalcorner_laterhalf==1']), durationUsage=1,
        effects=[dict(type=t,target=1,targetValue=0,additionalActivate=0,valueUsage=1)
                 for t in (1,9,22,27,31)])]}}


class SkillCompilerTests(unittest.TestCase):
    def setUp(self): self.compiler = Compiler(fixture())

    def test_restricted_target_imports_follow_the_worker_revision(self):
        from game_race_data import offline_projection
        from master_metadata import engine_rows
        from globalsim_bridge.skill_catalog import ATOM, GRANDMASTERS_MARGIN_SOURCES, GRANDMASTERS_SOLO_SOURCES
        rows = engine_rows(offline_projection()['skills'])
        untested = deepcopy(rows['100851'])
        untested['condition_groups'][0]['effects'][1]['target_details'] = 6
        # Pin the last pre-target build. Newer workers can also report margins.
        legacy = '97c93f125eaf20da53b180af4eb2bb2ff88c471b2c124bd6be87cd8b69d751b1'
        self.assertIn(legacy,GRANDMASTERS_MARGIN_SOURCES)
        self.assertNotIn(legacy,GRANDMASTERS_SOLO_SOURCES)
        for source in GRANDMASTERS_MARGIN_SOURCES:
            with self.subTest(source=source):
                compiler = Compiler.for_source(fixture(),source)
                for sid in ('100851','900851','202541','202542','108501111','108501211'):
                    raw = rows[sid]
                    # Isolate targeting from the compact fixture's predicate subset.
                    for group in raw['condition_groups']:
                        compiler.ops.update((k,op) for k,op,_ in ATOM.findall(group['condition']))
                    accepted,_,rejected = compiler.additions({sid:raw},{})
                    self.assertIn(sid,accepted if source in GRANDMASTERS_SOLO_SOURCES else rejected)
                self.assertIn('100851',compiler.additions({'100851':untested},{})[2])
                buff = deepcopy(rows['100851'])
                buff['condition_groups'][0]['effects'][1]['value'] = 500
                self.assertIn('100851',compiler.additions({'100851':buff},{})[2])

    def test_only_the_exact_inactive_event_bonus_can_reuse_the_pinned_definition(self):
        from game_race_data import offline_projection
        from master_metadata import engine_rows
        from globalsim_bridge.skill_catalog import GRANDMASTERS_SOURCE
        row = engine_rows(offline_projection()['skills'])['1000013']
        installed = {**fixture(), '1000012': dict(alternatives=[], raceInactive=True, tags=[0])}
        compiler = Compiler.for_source(installed, GRANDMASTERS_SOURCE)
        self.assertEqual(compiler.compile(row), installed['1000012'])
        mixed = deepcopy(row)
        mixed['condition_groups'][0]['effects'].append(dict(type=1, value=10000))
        for altered in (mixed, dict(row, id=1000014), dict(row, dataRegion='JP'),
                        dict(row, unsupportedFields=['future'])):
            with self.assertRaises(ValueError):
                compiler.compile(altered)
        for legacy in (Compiler(installed), Compiler.for_source(fixture(), GRANDMASTERS_SOURCE)):
            with self.assertRaises(ValueError):
                legacy.compile(row)

    def test_release_engine_pin_has_an_audited_skill_import_contract(self):
        lock=json.loads((ROOT/'simulation/source-lock.json').read_bytes())
        self.assertTrue(audited_build({'sourceCommit': None if lock.get('pendingReview') else lock['revision'],
            'upstreamCommit': lock['upstreamRevision'], 'instrumentation': {'sourceSha256': lock['sourceSha256']}}),
            'Audit the skill import contract when changing the engine; do not silently disable imports')
        self.assertFalse(audited_build({'sourceCommit':None}), 'An absent receipt must never count as an audited build')

    def test_nine_complete_definitions_and_level_scaling(self):
        accepted, presentation, rejected = self.compiler.additions(ROWS, fixture())
        self.assertEqual(set(accepted), set(ROWS)); self.assertEqual(rejected, {})
        self.assertEqual(accepted['110671']['wisdomCheck'], 0)
        self.assertFalse(accepted['110671']['isGeneralSkill'])
        self.assertEqual(accepted['910671']['wisdomCheck'], 1)
        self.assertTrue(accepted['910671']['isGeneralSkill'])
        effects = accepted['110671']['alternatives'][0]['effects']
        self.assertEqual([e['type'] for e in effects], [27,9])
        self.assertEqual([e['levelModifiers'][5] for e in effects], [1.13,1.1])
        self.assertEqual(len(accepted['100471']['alternatives']), 2)
        self.assertIn('grade==100&popularity<=3', accepted['100471']['alternatives'][0]['condition'])
        self.assertEqual(accepted['900991']['alternatives'][0]['precondition'], 'phase==1&blocked_side_continuetime>=2&corner!=0')
        self.assertEqual(accepted['110161']['alternatives'][1]['precondition'], '')
        self.assertEqual(presentation['910681']['branches'][0]['rawDuration'], 24000)

    def test_future_supported_definition_is_accepted_without_id_whitelist(self):
        row = deepcopy(ROWS['110671']);row['id']=1234567
        row['condition_groups'][0]['condition']='distance_rate>=42&distance_rate<=56&order_rate<=77'
        row['condition_groups'][0]['effects'][0]['value']=3750
        accepted, _, rejected = self.compiler.additions({'1234567':row}, fixture())
        self.assertFalse(rejected);self.assertEqual(accepted['1234567']['alternatives'][0]['effects'][0]['modifier'],3750)
        self.assertFalse(self.compiler.additions({'1234567':row},{'1234567':{}})[0], 'Installed definitions are never overwritten')

    def test_unknown_branch_effect_target_or_operator_rejects_whole_skill(self):
        mutations = [lambda g:g.update(condition='is_exist_skill_id==100101'),
            lambda g:g.update(condition='future_condition==1'),lambda g:g.update(condition='phase!=2'),
            lambda g:g.update(future_scale=1),lambda g:g['effects'].append({'type':999,'value':1}),
            lambda g:g['effects'][0].update(value_scale=999),lambda g:g['effects'][0].update(target=99),
            lambda g:g['effects'][0].update(value=float('nan'))]
        for change in mutations:
            row=deepcopy(ROWS['110161']);change(row['condition_groups'][1])
            accepted, _, rejected=self.compiler.additions({'110161':row},fixture())
            self.assertFalse(accepted);self.assertIn('110161',rejected)

    def test_passive_tags_do_not_depend_on_icon_color(self):
        row=deepcopy(ROWS['110671']);row.update(id=202999,iconid=20181)
        row['condition_groups']=[{'condition':'always==1','base_time':-1,'effects':[{'type':1,'value':400000}]}]
        self.assertEqual(self.compiler.compile(row)['tags'],[601])
        row['condition_groups'][0]['effects'][0]['value']=-400000;row['iconid']=10014
        self.assertEqual(self.compiler.compile(row)['tags'],[])
        row['condition_groups'][0]['effects'][0]['value']=400000;row['id']=1200999
        self.assertEqual(self.compiler.compile(row)['tags'],[])

    def test_global_patch_inheritance_and_japanese_fallback(self):
        row=deepcopy(ROWS['110671']);row.pop('dataRegion');row.pop('unreleasedGlobal')
        inherited=deepcopy(ROWS['910671']);row['gene_version']=inherited
        row['loc']={'en':{'condition_groups':[{'condition':'phase>=2','base_time':40000,'effects':[{'type':27,'value':2500}]}]}}
        rows=catalog_rows([row]);self.assertEqual(rows['110671']['condition_groups'][0]['base_time'],40000)
        self.assertEqual(rows['910671']['dataRegion'],'Global')
        del row['loc'];self.assertEqual(catalog_rows([row])['110671']['dataRegion'],'JP')


class DisplayReferenceConcurrencyTests(unittest.TestCase):
    def test_parallel_races_publish_the_reference_once(self):
        from concurrent.futures import ThreadPoolExecutor
        import threading, time
        from unittest.mock import patch
        from storage import atomic_bytes
        with tempfile.TemporaryDirectory(dir=ROOT/'.cache') as folder:
            base=Path(folder)/'base.json'
            base.write_text(json.dumps({'metadata':{'skills':{},'skillNames':{}},'skillIds':[]}))
            catalog=EngineSkillCatalog(SimpleNamespace(service=SimpleNamespace(data_dir=Path(folder))))
            start=threading.Barrier(8)
            publishing=threading.Lock()
            def write(path,raw):
                if not publishing.acquire(blocking=False):
                    raise PermissionError('Concurrent Windows reference replacement')
                try:
                    time.sleep(.03)
                    return atomic_bytes(path,raw)
                finally:publishing.release()
            def run(_):
                start.wait(timeout=5)
                return catalog.display_reference(base,{'definitions':{},'presentation':{}})
            with patch('storage.atomic_bytes',side_effect=write) as writes, ThreadPoolExecutor(max_workers=8) as pool:
                results=list(pool.map(run,range(8)))
            self.assertEqual(len(set(results)),1)
            self.assertEqual(writes.call_count,1)
            path,key=results[0]
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(),key)


class InstalledCatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.environ.get('UMALYTICS_TEST_INSTALLED') != '1':
            raise unittest.SkipTest('Run the installed-worker group after packaging')
        lock = json.loads((ROOT/'simulation/source-lock.json').read_bytes())
        path = ROOT/'simulation/installed-bundles.json'
        if not path.is_file():
            raise RuntimeError('Build the pinned simulator before running installed-worker')
        # Exercise the same last simulation entry as current(), even if an older
        # matching bundle also happens to be installed.
        cls.base = next((r for r in reversed(json.loads(path.read_bytes())['bundles'])
                         if r['kind'] == 'simulation'), None)
        if not cls.base or not cls.base.get('persistentWorker') or cls.base.get('profile') != lock['version']:
            raise RuntimeError(f"Expected pinned {lock['version']} persistent worker, found {cls.base and cls.base['engine_id']}")
        artifact = ROOT/cls.base['artifact']
        build = json.loads(artifact.with_name('build.json').read_bytes())
        if (build.get('instrumentation', {}).get('sourceSha256') != lock['preparedSourceSha256'] or
                build.get('sourceCommit') != lock['revision'] or build.get('development') or
                build.get('upstreamCommit') != lock['upstreamRevision'] or
                build.get('artifactSha256') != cls.base['artifact_sha256'] or
                hashlib.sha256(artifact.read_bytes()).hexdigest() != cls.base['artifact_sha256']):
            raise RuntimeError('Installed worker does not match the pinned release source and manifest')

    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(dir=ROOT/'.cache');self.addCleanup(self.temp.cleanup)
        self.rows=deepcopy(ROWS);self.revision='initial'
        service=SimpleNamespace(data_dir=Path(self.temp.name),catalog=SimpleNamespace(engine_snapshot=lambda:(self.revision,self.rows,{'url':'fixture'})))
        self.sim=SimulationService(service,ROOT);self.addCleanup(self.sim.close)

    def current(self):
        _,manifest=self.sim.config();bundle=[r for r in manifest['bundles'] if r['kind']=='simulation'][-1]
        config=self.sim.bindings({'bundles':[bundle]},'test')[0][bundle['engine_id']].config
        return manifest,bundle,config,references(config)

    def test_global_master_coverage_on_prepared_engine(self):
        from game_race_data import offline_projection
        from master_metadata import engine_rows
        # Use the packaged base definitions but the target build's import rules.
        # A developer may still be running the previous released executable.
        refs = ReferenceData.load(ROOT / self.base['appRoot'], ROOT / self.base['resourceRoot'], self.base['profile'])
        lock = json.loads((ROOT / 'simulation/source-lock.json').read_bytes())
        compiler = Compiler.for_source(refs.skill_data, lock['preparedSourceSha256'])
        rows = engine_rows(offline_projection()['skills'])
        accepted, _, rejected = compiler.additions(rows, refs.skill_data)
        missing = set(rows) - set(refs.skill_data) - set(accepted)
        inactive = {sid for sid, skill in {**refs.skill_data, **accepted}.items()
                    if sid in rows and skill.get('raceInactive')}
        self.assertEqual(inactive, {'1000011', '1000012', '1000013'})
        self.assertEqual(rows['1000013']['condition_groups'], rows['1000012']['condition_groups'])
        self.assertEqual(accepted.get('1000013', refs.skill_data.get('1000013')), refs.skill_data['1000012'])
        self.assertFalse(missing, {sid: (rows[sid].get('name_en'), rejected.get(sid)) for sid in sorted(missing)})

        # Imports never replace IDs in a signed base bundle. Check for new
        # conditions or numeric effects under those IDs as well as new IDs.
        active = {sid: rows[sid] for sid in (rows.keys() & refs.skill_data.keys()) - inactive}
        compiled, _, errors = compiler.additions(active, {})
        self.assertFalse(errors, errors)
        for sid, proposed in compiled.items():
            pinned = refs.skill_data[sid]
            with self.subTest(sid=sid, name=rows[sid].get('name_en')):
                for key in ('rarity', 'wisdomCheck', 'priority'):
                    self.assertEqual(pinned[key], proposed[key])
                # The worker reads only the green-skill bit from tag IDs.
                self.assertEqual(any(601<=tag<=615 for tag in pinned['tags']), bool(proposed['tags']))
                for a, b in zip(pinned['alternatives'], proposed['alternatives'], strict=True):
                    self.assertEqual({k:v for k,v in a.items() if k!='effects'},
                                     {k:v for k,v in b.items() if k!='effects'})
                    for old, new in zip(a['effects'], b['effects'], strict=True):
                        # Purchased non-unique skills use level 1, even at max hint.
                        if pinned['rarity'] not in (3,4,5):
                            old = {**old, 'levelModifiers': old['levelModifiers'][:1]}
                            new = {**new, 'levelModifiers': new['levelModifiers'][:1]}
                        self.assertEqual(old, new)

    def test_unchanged_catalog_skips_snapshot_and_tracks_refresh_during_read(self):
        catalog = self.sim.service.catalog
        original = catalog.engine_snapshot
        catalog.engine_revision = lambda: self.revision
        first = self.sim.config()[1]
        def unnecessary():
            self.fail("Copied a cached engine catalog")
        catalog.engine_snapshot = unnecessary
        self.assertEqual(self.sim.config()[1], first)
        self.revision = 'changed'
        def refresh():
            self.revision = 'newest'
            return original()
        catalog.engine_snapshot = refresh
        refreshed = self.sim.config()[1]
        catalog.engine_snapshot = unnecessary
        self.assertEqual(self.sim.config()[1], refreshed)
        refreshed['bundles'].clear()
        self.assertTrue(self.sim.config()[1]['bundles'])

    def test_revision_pins_and_matching_display_reference(self):
        manifest,first,config,refs=self.current();self.assertEqual(refs.fingerprint,first['data_sha256'])
        self.rows['1234567']=deepcopy(ROWS['110671']);self.rows['1234567']['id']=1234567;self.revision='next'
        manifest,second,_,updated=self.current()
        self.assertNotEqual(first['data_sha256'],second['data_sha256']);self.assertIn(first,manifest['bundles'])
        self.assertNotIn('1234567',refs.skill_data);self.assertIn('1234567',updated.skill_data)
        inference=next(r for r in reversed(manifest['bundles']) if r['kind']=='inference')
        path,key=self.sim.skill_catalog.display_reference(ROOT/inference['data'],config.skill_catalog)
        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(),key)
        self.assertEqual(json.loads(path.read_bytes())['metadata']['skills']['900991']['branches'][0]['effects'][0]['rawValue'],700)
        # A restarted service retains old catalog identities even offline.
        self.sim.skill_catalog=EngineSkillCatalog(self.sim)
        self.assertIn(first,self.current()[0]['bundles'])

    def test_custom_draws_keep_shared_skills_aligned_without_awarding_missing_skills(self):
        from test_sandbox import setup
        from advisor_solo_draws import matched
        from advisor_time_trial import Trials
        from globalsim_bridge.skill_catalog import GRANDMASTERS_SOURCE
        _,_,config,refs = self.current()
        if (config.skill_catalog or {}).get('mechanicsSource')!=GRANDMASTERS_SOURCE:
            self.fail('Current single-runner worker required')
        template = setup()['participants'][0]
        def runner(*extra):
            inventory = (110061,200331,200572,201352,201571,201611,*extra)
            skills = [dict(id=i,level=5 if i==110061 else 1) for i in sorted(inventory)]
            return dict(template,uma=dict(template['uma'],charaId=1006,cardId=100602,skills=skills))
        course = dict(courseId=10506,weather=1,ground=1,season=1,time=2,grade=100)
        trials = Trials(config,refs,dict(course=course,mood=5,seed=15537,stress=0,kind='custom'),lambda _:None)
        self.addCleanup(trials.close)
        seeds = trials.draws(64)
        # Uma Stan needs another runner. Concentration modifies start delay.
        control,crowd,start = matched([runner(),runner(201591),runner(200431)])
        before = trials.race(control,seeds)
        inactive = trials.race(crowd,seeds)
        early = trials.race(start,seeds)
        self.assertEqual(before,inactive)
        self.assertEqual(before.splits,inactive.splits)
        self.assertEqual(before.health,inactive.health)
        self.assertFalse(any(200431 in row[2] or 201591 in row[2] for row in before))
        self.assertTrue(any(200431 in row[2] for row in early))
        self.assertTrue(any(a[0]!=b[0] for a,b in zip(before,early,strict=True)))

    def test_rival_aggregates_match_the_same_runner_in_the_player_slot(self):
        from test_sandbox import setup
        from globalsim_bridge.skill_catalog import GRANDMASTERS_SOURCE
        _,_,config,refs = self.current()
        if (config.skill_catalog or {}).get('mechanicsSource')!=GRANDMASTERS_SOURCE:
            self.fail('Current observation worker required')
        value = setup()
        value.update(courseId=10506,keepSeed=True,shuffleGates=False,seed=1)
        for i,p in enumerate(value['participants']):
            p.update(gate=9-i,popularity=i+1)
            p['uma']['skills'] = [dict(id=s,level=1) for s in (200431,200332)]
        spec,_ = prepare(value,refs)
        spec.update(omitFrames=True,retainAllFrames=False,decisionTrace=False,traceConservePower=False)
        spec.pop('dataSignature',None)
        data = spec.pop('skillData')
        jobs = [dict(spec,seed=i) for i in range(1,13)]
        def run(rows,**options):
            request = dict(threads=3,advisorRaces=rows,skillData=data,**options)
            reply = _run_worker(config,_canonical(request)+b'\n')[0]
            self.assertNotIn('error',reply)
            return reply
        plain = run(jobs)
        self.assertNotIn('advisorObservations',plain)
        labels = [3,*range(24)]
        native = run(jobs,accelerate=True,advisorObserve=labels)
        rust = run(jobs,advisorObserve=labels)
        self.assertEqual(plain['advisorResults'],native['advisorResults'])
        self.assertEqual(native['advisorObservations'],rust['advisorObservations'])
        rotated = []
        for job in jobs:
            for slot in range(3,9):
                lineup = job['horses'].copy()
                lineup[0],lineup[slot] = lineup[slot],lineup[0]
                rotated.append(dict(job,horses=lineup))
        for i,player in enumerate(run(rotated)['advisorResults']):
            token,*runners = native['advisorObservations'][i//3]
            self.assertEqual(token,i//3)
            row = runners[i%3]
            self.assertEqual(row[0],1)
            self.assertEqual(row[1],int(player['results'][0]==0))
            self.assertEqual(row[3],player['results'][0]+1)
            self.assertAlmostEqual(row[5]/1000,player['time'],delta=.00051)
            self.assertAlmostEqual(row[7]/1e6,player['start'],delta=.00000051)
            self.assertEqual(row[9:],[int(s in player['activated']) for s in (200431,200332)])

    def test_carnival_bonus_is_inactive_but_retained_in_the_learned_skill_count(self):
        from game_race_data import offline_projection
        from master_metadata import engine_rows
        from globalsim_bridge.skill_catalog import GRANDMASTERS_SOURCE
        from test_sandbox import setup
        rows = engine_rows(offline_projection()['skills'])
        self.rows = {sid: rows[sid] for sid in ('1000013', '210281')}
        _, _, config, refs = self.current()
        if (config.skill_catalog or {}).get('mechanicsSource') != GRANDMASTERS_SOURCE:
            self.fail('Requires a worker with event-only import support')
        self.assertEqual(refs.skill_data['1000013'], refs.skill_data['1000012'])
        value = setup()
        value.update(courseId=10903, keepSeed=True, shuffleGates=False, seed=4)
        for runner in value['participants']:
            runner['uma']['skills'] = [dict(id=200431, level=1)]

        def race(bonus, own_skill=200431):
            skills = [dict(id=own_skill, level=1)]
            if bonus:
                skills.append(dict(id=bonus, level=1))
            value['participants'][0]['uma']['skills'] = skills
            spec, _ = prepare(value, refs)
            spec['retainAllFrames'] = False
            ordinary = _run_worker(config, _canonical(spec)+b'\n')[0]
            spec.update(omitFrames=True, decisionTrace=False, traceConservePower=False)
            spec.pop('dataSignature', None)
            data = spec.pop('skillData')
            payload = dict(threads=3, advisorRaces=[dict(spec, seed=i) for i in range(1,20)], skillData=data)
            fast = _run_worker(config, _canonical(payload)+b'\n')[0]
            from globalsim_bridge.decision_trace import expand_trace
            applied = [e for e in expand_trace(ordinary['decisionTrace'])['events']
                       if e['kind']=='effect-applied' and e['horseIndex']==0]
            self.assertFalse(any(e['skillId']==str(bonus) for e in applied))
            boost = next((e['data']['modifier'] for e in applied if e['skillId']=='210281'),None)
            return ordinary['results'], ordinary['frames'], fast['advisorResults'], boost

        baseline = race(None)
        for bonus in (1000011, 1000012, 1000013):
            self.assertEqual(race(bonus), baseline, bonus)

        # Like both older bonus IDs, the learned entry can still strengthen
        # Wisdom of the Earth, even though no Carnival effect fires.
        self.assertAlmostEqual(race(None,210281)[-1], .35, places=6)
        first = race(1000012,210281)
        self.assertAlmostEqual(first[-1], .3535, places=6)
        self.assertEqual(race(1000013,210281), first)

    def test_global_speed_debuffs_reach_only_the_intended_rivals(self):
        from game_race_data import offline_projection
        from master_metadata import engine_rows
        from globalsim_bridge.decision_trace import expand_trace
        from globalsim_bridge.skill_catalog import GRANDMASTERS_SOLO_SOURCES
        from test_sandbox import setup

        # Exercise the unmodified Global definitions, including all self boosts.
        speeds = {100851: -.05, 900851: -.025, 202541: -.15, 202542: -.035, 108501111: -.15, 108501211: -.15}
        rows = engine_rows(offline_projection()['skills'])
        self.rows = {str(i): rows[str(i)] for i in speeds}
        _, _, config, refs = self.current()
        if (config.skill_catalog or {}).get('mechanicsSource') not in GRANDMASTERS_SOLO_SOURCES:
            self.fail('Requires a worker with top-four targeting')
        value = setup()
        value.update(courseId=10903, keepSeed=True, shuffleGates=False, seed=4)
        # Same field, interchanging white and gold so each gets a chance to fire.
        covered = set()
        split_top_four = False
        for white, gold in ((202542, 202541), (202541, 202542)):
            ids = [None, None, None, 100851, 900851, gold, white, 108501111, 108501211]
            for index, (runner, sid) in enumerate(zip(value['participants'], ids)):
                runner.update(strategy=3 if index>=2 else 1, team=index//3)
                runner['uma']['skills'] = [dict(id=sid, level=1)] if sid else []
            spec, _ = prepare(value, refs)
            spec['retainAllFrames'] = True
            out = _run_worker(config, _canonical(spec)+b'\n')[0]
            events = expand_trace(out['decisionTrace'])['events']
            self.assertTrue(out['decisionTrace']['complete'])
            for event in events:
                if event['kind'] != 'effect-queued':
                    continue
                sid, owner = int(event['skillId']), event['horseIndex']
                # Selection uses positions at the start of the activation tick.
                horses = out['frames'][event['tick']-1]['horses']
                order = sorted(range(9), key=lambda i: -horses[i]['pos'])
                at = order.index(owner)
                if sid in (100851, 900851):
                    candidates = order[:4]
                    split_top_four |= any(i//3==owner//3 for i in candidates) and order[4]//3!=owner//3
                elif event['data']['ability']==1:
                    count = 1 if sid==108501211 else 3
                    candidates = order[max(0,at-count):at][::-1]
                else:
                    candidates = order[at+1:at+4]
                self.assertEqual(event['data']['targets'], [i for i in candidates if i//3!=owner//3], sid)
            for sid, speed in speeds.items():
                queued = [i for e in events if e['kind']=='effect-queued' and e['skillId']==str(sid)
                          for i in e['data']['targets']]
                applied = [e for e in events if e['kind']=='effect-applied' and e['skillId']==str(sid)
                           and e['data']['type']==21]
                self.assertCountEqual(queued, [e['horseIndex'] for e in applied], sid)
                for e in applied:
                    self.assertAlmostEqual(e['data']['modifier'], speed, places=6)
                    covered.add(sid)
        self.assertEqual(covered, set(speeds))
        self.assertTrue(split_top_four, 'Exercise teammate exclusion with a rival in fifth')

    def test_advisor_matches_standard_worker_and_isolates_start_modifier(self):
        from test_sandbox import setup
        _,_,config,refs = self.current()
        value = setup()
        value['courseId'] = 10506
        for p in value['participants']:
            p['uma']['skills'] = [dict(id=200431,level=1)]
        spec,_ = prepare(value,refs)
        spec.update(omitFrames=True,retainAllFrames=False,decisionTrace=False,traceConservePower=False)
        spec.pop('dataSignature',None)
        data = spec.pop('skillData')
        races = [dict(spec,seed=i,**changes) for i in range(1,13)
                 for changes in ({},dict(omitPurchase='200431'))]
        payload = dict(threads=3,advisorRaces=races,skillData=data)
        reply = _run_worker(config,_canonical(payload)+b'\n')[0]
        self.assertNotIn('error',reply)
        results = reply['advisorResults']
        self.assertEqual(len(results),len(races))
        self.assertTrue(any(200431 in r['activated'] for r in results))
        for full,omitted in zip(results[::2],results[1::2]):
            self.assertNotIn(200431,omitted['activated'])
            factor = .4 if 200431 in full['activated'] else 1.
            self.assertAlmostEqual(full['start'],omitted['start']*factor,places=6)
        for i in (0,6,22):
            standard = _run_worker(config,_canonical(dict(races[i],skillData=data))+b'\n')[0]
            self.assertEqual(results[i]['results'],[r['finishOrder'] for r in standard['results']])
            runner = standard['results'][0]
            for compact,original in [('phases','positioningPhases'),('start','startDelayTime'),
                                     ('rush','rushingStartCount'),('penalty','rushingPenaltyCount')]:
                self.assertEqual(results[i][compact],runner[original])

    def test_engine_loads_every_branch_and_emits_definition_and_wit_traces(self):
        _,_,config,refs=self.current()
        from test_sandbox import setup
        value=setup();value['courseId']=10506
        ids=list(ROWS)
        for i,p in enumerate(value['participants']):
            p['uma']['skills']=[{'id':int(ids[i]),'level':6 if int(ids[i])<900000 else 1}]
        spec,_=prepare(value,refs);spec['retainAllFrames']=False
        modeled,_,_=_run_worker(config,_canonical(spec)+b'\n')
        self.assertNotIn('error',modeled);self.assertEqual(len(modeled['results']),9)
        from globalsim_bridge.decision_trace import expand_trace
        events=expand_trace(modeled['decisionTrace'])['events']
        for sid in ids:
            definitions=[e for e in events if e['kind']=='skill-definition' and e['skillId']==sid]
            self.assertEqual(len(definitions),len(refs.skill_data[sid]['alternatives']),sid)
            self.assertTrue(any(e['kind']=='skill-wit' and e['skillId']==sid for e in events),sid)
        self.assertTrue(modeled['decisionTrace']['complete'])

    def test_all_twelve_activation_branches_fire_on_eligible_fields(self):
        _,_,config,refs=self.current()
        from test_sandbox import setup
        value=setup();value['participants']=[deepcopy(value['participants'][0]) for _ in range(18)]
        value.update(keepSeed=True,shuffleGates=False,seed=1)
        for i,p in enumerate(value['participants']):
            p.update(id=str(i),gate=i+1,popularity=i+1,strategy=2,team=i,randomizeMood=False)
            p['uma']['stats'].update(speed=1200,stamina=1600,power=1000,guts=800,wisdom=1200)
            p['uma']['skills']=[{'id':int(sid),'level':6 if int(sid)<900000 else 1} for sid in ROWS]
        seen=set()
        for course in (10506,10613):
            value['courseId']=course
            spec,_=prepare(value,refs);spec.update(retainAllFrames=False,decisionTrace=False)
            modeled,_,_=_run_worker(config,_canonical(spec)+b'\n')
            self.assertNotIn('error',modeled)
            seen.update((str(e['skillId']),e['detailIndex']) for e in modeled['skillDetailEvents'] if str(e['skillId']) in ROWS)
        expected={(sid,i) for sid in ROWS for i in range(len(refs.skill_data[sid]['alternatives']))}
        self.assertEqual(seen,expected)

    def test_future_skill_reaches_the_real_dashboard_worker(self):
        import gzip,shutil
        from sandbox_service import SandboxService
        from test_sandbox import setup
        if not shutil.which('node') or not (ROOT/'simulation/analysis/worker.mjs').exists():
            self.fail('Built dashboard worker required')
        future=deepcopy(ROWS['110671']);future.update(id=1234567,name_en='Future supported skill')
        self.rows['1234567']=future;self.revision='future'
        manifest,bundle,config,refs=self.current()
        inference=next(r for r in reversed(manifest['bundles']) if r['kind']=='inference')
        service=self.sim.service;service.simulation=self.sim
        service.analysis_service=SimpleNamespace(available=True,node=shutil.which('node'),root=ROOT,
            node_sha256=lambda:hashlib.sha256(Path(shutil.which('node')).read_bytes()).hexdigest(),
            worker=ROOT/'simulation/analysis/worker.mjs',reference_path=lambda key:ROOT/inference['data'])
        store=SandboxService(service);self.addCleanup(store.close)
        value=setup();value['courseId']=10506
        for p in value['participants']:p['uma']['skills']=[{'id':1234567,'level':1}]
        job={'id':'catalog-dashboard-test','setup':value,'engine':bundle,'referenceKey':inference['data_sha256']}
        summary,packed=store.execute(job,config,refs,0,False)
        if bundle.get('decisionTraceSchema') == 'umalytics-decisions-v2':
            from unittest.mock import patch
            def diagnostic_worker(config,payload):
                request=json.loads(payload);request['traceDiagnostics']=True
                # Diagnostics explicitly request the expanded legacy schema.
                return _run_worker(replace(config,retain_binary_metadata=False),_canonical(request)+b'\n')
            with patch('sandbox_service._run_worker',side_effect=diagnostic_worker):
                diagnostic_summary,diagnostic_packed=store.execute(job,config,refs,0,False)
            def clean(value):
                if isinstance(value,dict):return {k:clean(v) for k,v in value.items() if k not in ('sequence','lastSequence')}
                return [clean(v) for v in value] if isinstance(value,list) else value
            self.assertEqual(clean(summary),clean(diagnostic_summary))
            self.assertEqual(clean(json.loads(gzip.decompress(packed))),clean(json.loads(gzip.decompress(diagnostic_packed))))
        self.assertEqual(len(summary['runners']),9)
        dashboard=json.loads(gzip.decompress(packed));path=self.sim.skill_catalog.path(dashboard['referenceKey'],True)
        display=json.loads(path.read_bytes())
        self.assertEqual(display['metadata']['skills']['1234567']['name'],'Future supported skill')
        self.assertIn('1234567',display['skillIds'])
        self.assertTrue(any(s['id']==1234567 for r in summary['runners'] for s in r['skills']))

    def test_verified_catalog_can_be_shared_without_mutation(self):
        _,bundle,config,_ = self.current()
        catalog = self.sim.skill_catalog.read(bundle['skillCatalog'])
        self.assertIs(self.sim.skill_catalog.read(bundle['skillCatalog']),catalog)
        with self.assertRaises(TypeError):
            catalog['definitions']['110671']['alternatives'][0]['effects'][0]['modifier'] = 9999

    def test_tampered_snapshot_is_rejected(self):
        _,bundle,config,_=self.current();path=self.sim.skill_catalog.path(bundle['skillCatalog'])
        value=json.loads(path.read_bytes());value['definitions']['110671']['alternatives'][0]['effects'][0]['modifier']=9999
        path.write_text(json.dumps(value))
        with self.assertRaisesRegex(ValueError,'identity changed'):self.sim.bindings({'bundles':[bundle]},'test')

    def test_installed_master_new_skill_refreshes_worker_without_replacing_old_snapshot(self):
        import os, sqlite3
        from game_race_data import GameRaceData
        from globalsim_bridge.decision_trace import expand_trace
        from test_sandbox import setup
        master=Path(self.temp.name)/'master.mdb'
        db=sqlite3.connect(master)
        db.executescript('''
            CREATE TABLE race_instance(id INTEGER,race_id INTEGER,time INTEGER);
            CREATE TABLE race(id INTEGER,course_set INTEGER,grade INTEGER);
            CREATE TABLE race_course_set(id INTEGER);
            CREATE TABLE text_data(category INTEGER,[index] INTEGER,text TEXT);
            INSERT INTO text_data VALUES(47,202999,'Future installed skill');
        ''')
        columns=['id INTEGER','group_id INTEGER DEFAULT 1','rarity INTEGER DEFAULT 1',
                 'activate_lot INTEGER DEFAULT 0','icon_id INTEGER DEFAULT 10011']
        for branch in (1,2):
            columns += [f"condition_{branch} TEXT DEFAULT ''",f"precondition_{branch} TEXT DEFAULT ''",
                        f'float_cooldown_time_{branch} INTEGER DEFAULT 5000000',
                        f'float_ability_time_{branch} INTEGER DEFAULT -1',f'ability_time_usage_{branch} INTEGER DEFAULT 1']
            for i in (1,2,3):
                columns += [f'{field}_{branch}_{i} INTEGER DEFAULT {default}' for field,default in
                    [('ability_type',0),('float_ability_value',0),('ability_value_usage',1),
                     ('ability_value_level_usage',0),('target_type',1),('target_value',0),('additional_activate_type',0)]]
        db.execute('CREATE TABLE skill_data('+','.join(columns)+')')
        db.execute("INSERT INTO skill_data(id,condition_1,ability_type_1_1,float_ability_value_1_1) VALUES(202999,'always==1',1,400000)")
        db.commit();db.close()
        reader=GameRaceData(lambda:(master,))
        self.sim.service.game_race_data=reader
        _,first,config,refs=self.current()
        self.assertIn('202999',refs.skill_data)
        self.assertEqual(refs.skill_data['202999']['alternatives'][0]['effects'][0]['modifier'],400000)
        self.assertEqual(config.skill_catalog['presentation']['202999']['name'],'Future installed skill')
        value=setup()
        value['courseId']=10506
        for participant in value['participants']:participant['uma']['skills']=[{'id':202999,'level':1}]
        spec,_=prepare(value,refs);spec['retainAllFrames']=False
        modeled,_,_=_run_worker(config,_canonical(spec)+b'\n')
        self.assertNotIn('error',modeled)
        events=expand_trace(modeled['decisionTrace'])['events']
        self.assertTrue(any(e['kind']=='skill-definition' and e['skillId']=='202999' for e in events))
        stamp=master.stat()
        db=sqlite3.connect(master)
        db.execute('UPDATE skill_data SET float_ability_value_1_1=500000 WHERE id=202999')
        db.execute("INSERT INTO text_data VALUES(47,203999,'Unsupported future mechanic')")
        db.execute("INSERT INTO skill_data(id,condition_1,ability_type_1_1,float_ability_value_1_1) VALUES(203999,'future_condition==1',1,400000)")
        db.commit();db.close()
        os.utime(master,ns=(stamp.st_atime_ns,stamp.st_mtime_ns))
        manifest,second,_,updated=self.current()
        self.assertNotEqual(first['data_sha256'],second['data_sha256'])
        self.assertIn(first,manifest['bundles'])
        self.assertEqual(refs.skill_data['202999']['alternatives'][0]['effects'][0]['modifier'],400000)
        self.assertEqual(updated.skill_data['202999']['alternatives'][0]['effects'][0]['modifier'],500000)
        self.assertNotIn('203999',updated.skill_data)
        self.assertIn('Unsupported condition',self.sim.skill_catalog.rejected['203999'])
        self.assertIn('203999',self.sim.skill_catalog.issues_for(second['skillCatalog']))
        self.assertEqual(self.sim.skill_catalog.issues_for(first['skillCatalog']),{})
        self.assertEqual(self.sim.skill_catalog.issues_for(None),{})


if __name__=='__main__':unittest.main()
