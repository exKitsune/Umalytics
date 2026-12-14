"""Authenticate the maintained fork archive, including its compact observer."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile

from simulator_source import source_lock, verify_source

ROOT = Path(__file__).resolve().parents[1]
UPSTREAM_REVISION = source_lock()['upstreamRevision']


def instrumentation():
    files = ['simulation/instrumentation/engine.patch', 'simulation/instrumentation/decision_trace.rs']
    pins = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in files}
    identity = hashlib.sha256(json.dumps(pins, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    return {'upstreamCommit': UPSTREAM_REVISION, 'schema': 'umalytics-decisions-v2', 'files': pins, 'sha256': identity}


def validate_prepared_source(stage):
    identity = json.loads((stage / 'instrumentation.json').read_text(encoding='utf-8'))
    if any(identity.get(k) != v for k, v in instrumentation().items()):
        raise ValueError('Saved instrumentation does not match the reviewed patch.')
    actual = hashlib.sha256(b''.join(
        p.relative_to(stage).as_posix().encode() + b'\0' + p.read_bytes()
        for p in sorted((stage / 'src').rglob('*')) if p.is_file())).hexdigest()
    lock = source_lock()
    if actual != identity.get('sourceSha256') or actual != lock.get('preparedSourceSha256', lock['sourceSha256']):
        raise ValueError('Saved instrumented source differs from the reviewed source hash.')
    return identity


def prepare(source, *, development=False):
    source = source.resolve()
    revision = verify_source(source, development=development)['revision']
    git = ['git', '-c', 'safe.directory=' + source.as_posix(), '-C', str(source)]
    archive = subprocess.check_output([*git, 'archive', revision])
    target = ROOT / '.cache/globalsim-traced'
    target.parent.mkdir(exist_ok=True)
    # Release builds use only committed archives. A local review build may
    # overlay the exact source snapshot independently pinned by source-lock.
    with tempfile.TemporaryDirectory(prefix='trace-source-', dir=target.parent) as temporary:
        stage = Path(temporary)
        with tarfile.open(fileobj=io.BytesIO(archive)) as bundle:
            bundle.extractall(stage, filter='data')
        if development:
            shutil.rmtree(stage / 'src')
            shutil.copytree(source / 'src', stage / 'src')
            shutil.copyfile(source / 'instrumentation.json', stage / 'instrumentation.json')
            if (source / 'NOTICE').is_file():
                shutil.copyfile(source / 'NOTICE', stage / 'NOTICE')
        lock = source_lock()
        if lock.get('mechanicsPatchSha256'):
            from simulator_source import source_digest
            patch = (ROOT / 'simulation/instrumentation/grandmasters.patch').read_bytes()
            if (source_digest(stage) != lock['sourceSha256']
                    or hashlib.sha256(patch).hexdigest() != lock['mechanicsPatchSha256']):
                raise ValueError('Simulator base or mechanics patch differs from reviewed source.')
            subprocess.run(['git', 'apply', '--whitespace=error', '-'], cwd=stage, input=patch, check=True)
            receipt = stage / 'instrumentation.json'
            details = json.loads(receipt.read_bytes())
            if lock.get('advisorPatchSha256'):
                speed = (ROOT / 'simulation/instrumentation/advisor-speed.patch').read_bytes()
                if (source_digest(stage) != lock['advisorBaseSha256']
                        or hashlib.sha256(speed).hexdigest() != lock['advisorPatchSha256']):
                    raise ValueError('Advisor patch or base differs from reviewed source.')
                subprocess.run(['git', '-c', 'core.autocrlf=false', 'apply', '--whitespace=error', '-'], cwd=stage, input=speed, check=True)
                shutil.copytree(ROOT / 'simulation/instrumentation/advisor', stage / 'src/advisor')
                # Build glue is part of the authenticated src tree. Use the
                # same cc dependency already locked for the retail allocator.
                manifest = stage / 'Cargo.toml'
                config = manifest.read_bytes().replace(
                    b'[package]', b'[package]\nbuild = "src/advisor/build.rs"', 1)
                manifest.write_bytes(config + b'\n[build-dependencies]\ncc = "1"\n')
                cargo_lock = stage / 'Cargo.lock'
                package = b'name = "race_engine_rs"\nversion = "0.1.0"\ndependencies = [\n'
                locked = cargo_lock.read_bytes().replace(b'\r\n', b'\n')
                if locked.count(package) != 1:
                    raise ValueError('Expected a single pinned race engine package.')
                cargo_lock.write_bytes(locked.replace(package, package + b' "cc",\n'))
                details.update(advisorBaseSha256=lock['advisorBaseSha256'],
                               advisorPatchSha256=lock['advisorPatchSha256'])
            details.update(sourceSha256=source_digest(stage), mechanicsPatchSha256=lock['mechanicsPatchSha256'])
            receipt.write_text(json.dumps(details), encoding='utf8')
        identity = validate_prepared_source(stage)
        if target.resolve() != ROOT.resolve() / '.cache/globalsim-traced' or target.is_symlink():
            raise ValueError('Unsafe simulator source cache path')
        if target.exists():
            shutil.rmtree(target)
        shutil.copytree(stage, target)
    return identity


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--development', action='store_true')
    args = parser.parse_args()
    print(json.dumps(prepare(args.source, development=args.development), indent=2))
