'''Preview bounded recovery or deletion of decoded game responses.'''
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import sys
import threading

from career_shops import SHOP, FILE, INVALID, VENUS, data, fingerprint, traces
from storage import linked, atomic_bytes

# The collector and the recovery preview use exactly the same allowlist.
if not getattr(sys,'frozen',False):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts/proxy'))
from race_extract import extract_races, stamp_race_clocks

LIMIT = 16*1024*1024


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def existing(service):
    known = set()
    for path in service.inbox.glob('*.json'):
        if linked(path) or path.stat().st_size>LIMIT:
            continue
        try:
            raw = path.read_bytes()
            value = json.loads(raw.decode('utf-8-sig'))
            entries = value if isinstance(value,list) else [value]
            for row in entries:
                text = row.get('race_scenario') or row.get('simDataBase64')
                if isinstance(text,str):
                    known.add(digest(text))
                if row.get('race_category')=='other' and path.name.startswith('observed-'):
                    source = raw if len(entries)==1 else json.dumps(row,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
                    service.recovered_program(row,hashlib.sha256(source).hexdigest())
        except INVALID:
            continue
    return known


class Archive:
    def __init__(self,service):
        self.service = service
        self.lock = threading.Lock()
        self.root = service.data_dir
        self.cache = self.root/'cache'
        self.responses = self.cache/'responses'

    def dispatch(self,body):
        if not self.lock.acquire(blocking=False):
            raise ValueError('An archive scan is already running.')
        try:
            if any(linked(p) for p in (self.cache,self.responses,self.cache/'api-trace.jsonl',self.service.inbox)):
                raise ValueError('Linked storage refused.')
            return self.scan(body)
        finally:
            self.lock.release()

    def scan(self,body):
        action = body.get('action')
        if action not in ('scan','recover','clear'):
            raise ValueError('Unknown archive action.')
        files = {}
        for p in self.responses.glob('*.json'):
            if FILE.fullmatch(p.name) and not linked(p) and p.is_file():
                st = p.stat()
                files[p.name] = st.st_size, st.st_mtime_ns
        live = self.cache/SHOP
        if live.is_file() and not linked(live):
            st = live.stat()
            files[SHOP] = st.st_size, st.st_mtime_ns
        def size(db):
            return sum(p.stat().st_size for p in (db,db.with_name(db.name+'-wal')) if p.is_file() and not linked(p))
        stats = dict(count=len(files),bytes=sum(row[0] for row in files.values()),
                     simulator=size(self.root/'simulator.sqlite'),analysis=size(self.cache/'analysis.sqlite'),
                     opponents=size(self.cache/'pisces.json')+sum(size(p) for p in self.cache.glob('advisor-cm*.json')))
        if body.get('quick') is True and action=='scan':
            return stats
        known = existing(self.service)
        candidates = {}
        programs = self.service.game_race_data.read().get("racePrograms",{}) if hasattr(self.service,"game_race_data") else None
        for t in traces(self.cache):
            if t['file'] not in files or t['route'] not in (VENUS+'race_start',VENUS+'venus_race_start'):
                continue
            try:
                at = datetime.fromisoformat(t['at'])
                if at.tzinfo is None or at.strftime('%Y%m%dT%H%M%S')!=t['file'][:15]:
                    continue
                d = data(self.cache,t)
                rows = extract_races({'data':d},endpoint=t['route'],captured_at=t['at'])
                if len(rows)!=1:
                    continue
                row = rows[0]
                key = digest(row['race_scenario'])
                if key in known or row.get('race_category')!='career' or not row.get('race_program_id'):
                    continue
                if programs is not None and str(row['race_program_id']) not in programs:
                    continue
                row.pop('_room_join',None)
                stamp_race_clocks(rows,t['at'],False)
                candidates[key] = (t,row)
            except INVALID:
                continue
        revision = fingerprint([files,sorted(candidates)])
        if action=='scan':
            return dict(stats,missing=len(candidates),revision=revision)
        if body.get('revision')!=revision or body.get('confirm')!=action:
            raise ValueError('Archive changed. Scan again before continuing.')
        count = 0
        if action=='recover':
            for key,(t,row) in candidates.items():
                path = self.service.inbox/('observed-'+t['file'][:15]+'-'+key[:12]+'.json')
                raw = json.dumps(row,ensure_ascii=False,allow_nan=False).encode()
                if not path.exists() and len(raw)<=LIMIT:
                    atomic_bytes(path,raw)
                    stamp = datetime.fromisoformat(t['at']).timestamp()
                    os.utime(path,(stamp,stamp))
                    count += 1
            if count:
                self.service.library_changed()
        else:
            # Never remove the race library, links, veteran store, diagnostics or new captures.
            for name,stamp in files.items():
                path = live if name==SHOP else self.responses/name
                if not linked(path) and path.is_file():
                    st = path.stat()
                    if stamp==(st.st_size,st.st_mtime_ns):
                        path.unlink()
                        count += 1
        return dict(affected=count)
