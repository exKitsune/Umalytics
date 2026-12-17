"""Select the shared Windows build and publication version before packaging."""
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from desktop.app_components import release_version


def next_version(source, latest_tag, latest_commit, commit):
    current = release_version(latest_tag.removeprefix('v'))
    floor = release_version(source)
    if (not current or not floor or not latest_tag.startswith('v')
            or not all(re.fullmatch('[0-9a-f]{40}', sha) for sha in (latest_commit, commit))):
        raise ValueError('Invalid source version or latest release identity.')
    if latest_commit == commit:
        return latest_tag[1:]  # Reruns must see the existing immutable release.
    if floor > current:
        return source
    major, minor, patch = current
    if patch == 0xffffffff:
        raise ValueError('Set the next release series in package.json.')
    return f'{major}.{minor}.{patch + 1}'


if __name__ == '__main__':
    source = json.loads((ROOT / 'package.json').read_bytes())['version']
    print('version=' + next_version(source, *sys.argv[1:]))
