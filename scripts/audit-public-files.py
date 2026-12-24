"""Check the intended Git source inventory without printing possible secrets."""
from pathlib import Path
import argparse
import re
import subprocess
import sys
from public_json import PATTERN as PUBLIC_NAME_PATTERN

ROOT = Path(__file__).resolve().parents[1]
PRIVATE_PREFIXES = ('backups/', 'captures/', 'research/', '.cache/', 'artifacts/', 'test-output/',
    'node_modules/', 'dist/', 'Umalytics-data/', 'UmaTrace-data/', '.aws/', '.ssh/', '.codex/')
PRIVATE_EXTENSIONS = {'.pem', '.key', '.pfx', '.p12', '.cer', '.crt', '.pcap', '.pcapng',
    '.har', '.etl', '.exe', '.dll', '.pdb', '.sqlite', '.sqlite3', '.db', '.mdb', '.dmp',
    '.msi', '.msix', '.zip', '.7z', '.log'}
PATTERNS = {
    'private-key material': re.compile(rb'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----'),
    'GitHub access token': re.compile(rb'(?:ghp_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})'),
    'AWS access key': re.compile(rb'AKIA[0-9A-Z]{16}'),
    'personal Windows path': re.compile(rb'(?i)[A-Z]:[\\/]+Users[\\/]+(?!Public\b|Default\b)[^\\/\s"<>]+'),
    'Windows machine SID': re.compile(rb'S-1-5-21-\d{4,}-\d{4,}-\d{4,}'),
}


def git(*args):
    return subprocess.run(['git', '-c', f'safe.directory={ROOT.as_posix()}', *args],
        cwd=ROOT, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout


def staged_files():
    # Read the index blobs through a single Git process. Object IDs keep
    # whitespace, newlines and colons in filenames out of the batch protocol.
    entries = git('ls-files', '--stage', '-z').split(b'\0')
    with subprocess.Popen(['git', '-c', f'safe.directory={ROOT.as_posix()}', 'cat-file', '--batch'],
                          cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as batch:
        for entry in entries:
            if not entry:
                continue
            info, name = entry.split(b'\t', 1)
            _, oid, stage = info.split()
            if stage != b'0':
                raise SystemExit('Resolve index conflicts before the publication audit.')
            batch.stdin.write(oid + b'\n')
            batch.stdin.flush()
            header = batch.stdout.readline().split()
            if len(header) != 3 or header[:2] != [oid, b'blob']:
                raise SystemExit('Unable to read a staged file for the publication audit.')
            size = int(header[2])
            raw = batch.stdout.read(size)
            if len(raw) != size or batch.stdout.read(1) != b'\n':
                raise SystemExit('Incomplete staged file in the publication audit.')
            yield name.decode('utf8'), raw
        batch.stdin.close()
        if batch.wait():
            raise SystemExit('Git failed while reading the publication inventory.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    inventory = parser.add_mutually_exclusive_group()
    inventory.add_argument('--staged', action='store_true', help='Audit the actual index bytes only.')
    inventory.add_argument('--dist', action='store_true', help='Audit the built public viewer.')
    args = parser.parse_args()
    source = ROOT / 'dist' if args.dist else ROOT
    if args.dist:
        if not (source / 'index.html').is_file():
            raise SystemExit('Build the viewer before auditing its output.')
        files = sorted(path.relative_to(source).as_posix() for path in source.rglob('*') if path.is_file())
    elif not args.staged:
        names = git('ls-files', '--cached', '--others', '--exclude-standard', '-z')
        files = sorted(set(item.decode('utf-8') for item in names.split(b'\0') if item))
        files = [name for name in files if (source / name).is_file()]
    inventory = staged_files() if args.staged else ((name, (source / name).read_bytes()) for name in files)
    issues = []
    size = count = 0
    for name, raw in inventory:
        count += 1
        path = Path(name)
        if PUBLIC_NAME_PATTERN.search(name):
            issues.append((name, 'public naming in file path'))
        if (name.startswith(PRIVATE_PREFIXES) or path.suffix.lower() in PRIVATE_EXTENSIONS
                or 'target' in path.parts or 'development-captures' in path.parts
                or path.name == 'development-capture.json'):
            issues.append((name, 'private/generated file path'))
        if name.startswith('docs/') and name.endswith('-investigation.md'):
            issues.append((name, 'machine-specific investigation note'))
        if path.name in ('credentials.json', 'settings.local.json', '.env') or path.name.startswith('.env.') and path.name != '.env.example':
            issues.append((name, 'local credentials/configuration file'))
        size += len(raw)
        if any(PUBLIC_NAME_PATTERN.search(raw.decode(encoding, errors='ignore'))
               for encoding in ('utf-8', 'utf-16-le', 'utf-16-be')):
            issues.append((name, 'public naming in file content'))
        for label, pattern in PATTERNS.items():
            if pattern.search(raw):
                issues.append((name, label))
    print(f'Audited {count} files ({size / 1024 / 1024:.2f} MiB).')
    for name, issue in issues:
        print(f'{name}: {issue}')
    if issues:
        print('Possible private material must be reviewed before publication; matched values were not printed.')
    return 1 if issues else 0


if __name__ == '__main__':
    sys.exit(main())
