"""Durable deleted races. All mutations run under the library's service lock."""
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
import re
import uuid

from storage import atomic_bytes, linked


HEADER_LIMIT = 64 * 1024


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


class RaceRecycleBin:
    def __init__(self, service, limit, reserved):
        self.service = service
        self.folder = service.data_dir / 'recycle-bin'
        self.limit = limit
        self.reserved = reserved

    def _source(self, stem):
        if (not isinstance(stem, str) or not 1 <= len(stem) <= 240 or self.reserved(stem)
                or any(s in stem for s in ('/', '\\', '..', ':', '\0'))):
            raise ValueError('Invalid race name.')
        inbox = self.service.inbox
        path = inbox / (stem + '.json')
        if linked(inbox) or linked(path) or path.resolve().parent != inbox.resolve():
            raise ValueError('Linked race storage refused.')
        return path

    def _file(self, token):
        if not isinstance(token, str) or not re.fullmatch('[0-9a-f]{32}', token):
            raise ValueError('Invalid Recycle Bin item.')
        path = self.folder / (token + '.race')
        if linked(self.folder) or linked(path):
            raise ValueError('Linked Recycle Bin storage refused.')
        return path

    def _read(self, token, full=False):
        path = self._file(token)
        if not path.is_file():
            raise ValueError('This race is no longer in the Recycle Bin.')
        with path.open('rb') as stream:
            line = stream.readline(HEADER_LIMIT + 1)
            if len(line) > HEADER_LIMIT or not line.endswith(b'\n'):
                raise ValueError('Invalid Recycle Bin record.')
            header = json.loads(line)
            if (not isinstance(header, dict) or not isinstance(header.get('entry'), dict)
                    or not isinstance(header.get('deletedAt'), str)
                    or not all(isinstance(header['entry'].get(k), str) for k in ('id', 'filename', 'sha256', 'receivedAt'))):
                raise ValueError('Invalid Recycle Bin header.')
            if not full:
                return header
            payload = stream.read(self.limit + 1)
        if len(payload) > self.limit or digest(payload) != header['entry']['sha256']:
            raise ValueError('The saved race is damaged. The bin was left unchanged.')
        return header, payload

    def expire(self, now=None):
        # Opt in explicitly. Only the time of the move counts, even for races
        # that were recorded years before they entered the bin.
        if self.service.settings.get('recycleBinDays') != 30 or linked(self.folder):
            return
        cutoff = (now or datetime.now(timezone.utc)) - timedelta(days=30)
        for path in self.folder.glob('*.race'):
            try:
                header = self._read(path.stem)
                deleted = datetime.fromisoformat(header['deletedAt'])
                if deleted.tzinfo is None or deleted > cutoff:
                    continue
                # Leave damaged records in place for manual recovery.
                verified, _ = self._read(path.stem, True)
                if verified == header:
                    self._file(path.stem).unlink()
            except (OSError, ValueError, OverflowError, RecursionError):
                continue

    def _list(self):
        if linked(self.folder):
            raise ValueError('Linked Recycle Bin storage refused.')
        items = []
        unreadable = 0
        for path in self.folder.glob('*.race'):
            if not re.fullmatch('[0-9a-f]{32}', path.stem):
                continue
            try:
                row = self._read(path.stem)
            except (OSError, ValueError, RecursionError):
                # One broken record must not hide or destroy unrelated races.
                unreadable += 1
                continue
            items.append(dict(token=path.stem, deletedAt=row['deletedAt'], entry=row['entry']))
        items.sort(key=lambda row: row['deletedAt'], reverse=True)
        return dict(items=items, unreadable=unreadable, revision=digest(encode([item['token'] for item in items])))

    def _summary(self, path, index):
        # Use the normal library caption, identity and hash even for a race
        # buried in an older multi-race document with empty slots.
        page = self.service.races(index + 1, path.stem, summary=True)
        wanted = f'{path.stem}~{index}'
        for row in page['races']:
            if row['id'] == wanted or (index == 0 and row['id'] == path.stem):
                return row
        raise ValueError('Race not found.')

    def _publish(self, path):
        self.service._race_metadata.pop(path.name, None)
        self.service.library_changed()

    def move(self, race_id, expected=None):
        if not isinstance(race_id, str) or len(race_id) > 240:
            raise ValueError('Invalid race.')
        stem, sep, suffix = race_id.rpartition('~')
        index = int(suffix) if sep and suffix.isdecimal() else None
        path = self._source(stem if index is not None else race_id)
        if not path.is_file() or path.stat().st_size > self.limit:
            raise ValueError('Race not found.')
        stat = path.stat()
        raw = path.read_bytes()
        data = json.loads(raw.decode('utf-8-sig'))
        count = len(data) if isinstance(data, list) else 0
        if isinstance(data, list):
            if index is None or index >= count or not isinstance(data[index], dict):
                raise ValueError('Race not found.')
        elif index not in (None, 0) or not isinstance(data, dict):
            raise ValueError('Race not found.')
        index = index or 0
        entry = self._summary(path, index)
        # Keep single captures byte for byte. Never keep sibling races in
        # another item's payload, even after the last live slot is removed.
        payload = encode(data[index]) if count > 1 else raw
        if digest(payload) != entry['sha256'] or (expected is not None and expected != entry['sha256']):
            raise ValueError('This race changed. Refresh the library before removing it.')
        remaining = None
        if count > 1:
            data[index] = None
            if any(isinstance(row, dict) for row in data):
                remaining = encode(data)
        header = encode(dict(entry=entry, stem=path.stem, count=count, index=index,
                             modified=stat.st_mtime_ns, deletedAt=datetime.now(timezone.utc).isoformat())) + b'\n'
        if len(header) > HEADER_LIMIT or len(payload) > self.limit or (remaining and len(remaining) > self.limit):
            raise ValueError('Race exceeds the file size limit.')
        token = uuid.uuid4().hex
        saved = self._file(token)
        self.folder.mkdir(exist_ok=True)
        # Commit the rescue copy first. A failed save leaves the library intact.
        atomic_bytes(saved, header + payload)
        try:
            if path.read_bytes() != raw:
                raise ValueError('Race changed while moving it to the Recycle Bin.')
            if remaining is None:
                path.unlink()
            else:
                atomic_bytes(path, remaining)
        except Exception:
            saved.unlink(missing_ok=True)
            raise
        if remaining is not None:
            os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns))
        self._publish(path)
        return token

    def restore(self, token):
        header, payload = self._read(token, True)
        path = self._source(header['stem'])
        index, count = header['index'], header['count']
        if (type(count) is not int or type(index) is not int or not 0 <= count <= self.limit // 2
                or not 0 <= index < max(1, count)):
            raise ValueError('Invalid saved race slot.')
        conflict = 'Another race occupies this slot. Both copies have been kept.'
        modified = header['modified']
        if path.exists() and (not path.is_file() or path.stat().st_size > self.limit):
            raise ValueError(conflict)
        current = path.read_bytes() if path.exists() else None
        output = payload
        if count > 1:
            if current is None:
                entries = [None] * count
            else:
                entries = json.loads(current.decode('utf-8-sig'))
                if not isinstance(entries, list) or len(entries) != count:
                    raise ValueError(conflict)
                modified = path.stat().st_mtime_ns
            if entries[index] is not None and encode(entries[index]) != payload:
                raise ValueError(conflict)
            entries[index] = json.loads(payload)
            output = encode(entries)
        elif current is not None and current != payload:
            raise ValueError(conflict)
        if len(output) > self.limit:
            raise ValueError('Restoring this race would exceed the file size limit.')
        if current != output:
            atomic_bytes(path, output)
            os.utime(path, ns=(modified, modified))
        self._publish(path)
        entry = self._summary(path, index)
        if entry['sha256'] != header['entry']['sha256']:
            raise ValueError('Restored race could not be verified. The bin copy was kept.')
        self._file(token).unlink()
        return dict(entry=entry)

    def dispatch(self, body):
        action = body.get('action')
        if action == 'move':
            return dict(token=self.move(body.get('id'), body.get('sha256')))
        if action == 'list':
            self.expire()
            return self._list()
        if action == 'restore':
            return self.restore(body.get('token'))
        if action not in ('purge', 'empty') or body.get('confirm') != action:
            raise ValueError('Confirm permanent deletion.')
        if action == 'purge':
            tokens = [body.get('token')]
        else:
            snapshot = self._list()
            if snapshot['unreadable'] or body.get('revision') != snapshot['revision']:
                raise ValueError('The Recycle Bin changed. Review its contents again.')
            tokens = [item['token'] for item in snapshot['items']]
        for token in tokens:
            self._file(token).unlink(missing_ok=True)
        return dict(ok=True)
