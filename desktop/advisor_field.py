'''Fixed event, read-only public observations. Never send a local setup or owner.'''
from collections import Counter
from urllib.parse import urlencode
from urllib.request import Request, urlopen
import gzip
import io
import json
import zlib
import re
import random
import time
from urllib.error import HTTPError
from email.utils import parsedate_to_datetime
from datetime import datetime, timezone

from career_shops import INVALID, fingerprint, runner

CONDITIONS = dict(courseId=10504,weather=1,season=1,ground=1,time=2,grade=100)
IMPORT_PAGES = 6
PAGE_SIZE = 100
# Bound per-client traffic and memory even if a provider returns a bad count.
# The worker accepts 16-bit team labels. Keep well below that limit.
MAX_TEAMS = 40_000
# Keep transfer between surfaces and distance bands explicit. The public feeds
# contain only the three grades used in their original event.
SOURCES = {
    'cm23': (800005,10504,'Nakayama 2,000 m - Turf'),
    'cm22': (800001,10611,'Tokyo 1,600 m - Dirt'),
    'cm21': (800002,10701,'Chukyo 1,200 m - Turf'),
    'cm20': (800023,10506,'Nakayama 2,500 m - Turf'),
    'cm19': (800017,10808,'Kyoto 2,200 m - Turf'),
    'cm18': (800004,10903,'Hanshin 1,600 m - Turf'),
    'cm17': (800025,11103,'Ooi 2,000 m - Dirt'),
    'cm16-post': (800013,10501,'Nakayama 1,200 m - Turf')
}


MAX_PAGE_BYTES = 4_000_000


def read_page(response):
    # Bound the body on both sides of decompression. Some provider caches
    # still serve identity responses even when the client requests gzip.
    raw = response.read(MAX_PAGE_BYTES+1)
    if len(raw)>MAX_PAGE_BYTES:
        raise ValueError('Oversize opponent data')
    encoding = response.headers.get('Content-Encoding','identity').lower().strip()
    if encoding=='gzip':
        try:
            with gzip.GzipFile(fileobj=io.BytesIO(raw)) as stream:
                raw = stream.read(MAX_PAGE_BYTES+1)
        except (OSError, EOFError, zlib.error) as exc:
            raise ValueError('Invalid compressed opponent data') from exc
        if len(raw)>MAX_PAGE_BYTES:
            raise ValueError('Oversize opponent data')
    elif encoding!='identity':
        raise ValueError('Unknown opponent data encoding')
    return json.loads(raw)


def request(path):
    req = Request('https://\x68akuraku.moe/api/simdata/'+path,
                  headers={'Accept':'application/json','Accept-Encoding':'gzip','User-Agent':'Umalytics/1.0'})
    with urlopen(req, timeout=10) as response:
        return read_page(response)


class PublicFeed:
    """One per desktop service. Advisor dispatch serializes all downloads."""
    def __init__(self, cancel, closed):
        self.cancel, self.closed = cancel, closed
        self.next_request = self.retry_after = 0
        self.manifest = None
        self.manifest_until = 0

    def __call__(self, path):
        if time.monotonic() < self.retry_after:
            raise ValueError('Opponent provider cooling down')
        if path=='manifest' and self.manifest and time.monotonic()<self.manifest_until:
            if self.cancel.is_set() or self.closed.is_set():
                raise InterruptedError()
            return self.manifest
        if self.cancel.wait(max(0, self.next_request-time.monotonic())) or self.closed.is_set():
            raise InterruptedError()
        self.next_request = time.monotonic()+1
        try:
            result = request(path)
            if path=='manifest' and isinstance(result,dict) and isinstance(result.get('snapshots'),list):
                self.manifest = result
                self.manifest_until = time.monotonic()+60
            return result
        except HTTPError as exc:
            if exc.code in (429, 503):
                header = (exc.headers or {}).get('Retry-After', '').strip()
                try:
                    wait = (int(header) if header.isdigit() else
                            parsedate_to_datetime(header).timestamp()-time.time())
                    self.retry_after = time.monotonic()+max(60, float(wait))
                except (ValueError, TypeError, OverflowError, OSError):
                    self.retry_after = time.monotonic()+60
            raise


def record(raw):
    """Public team member wins are positional. A runner's own wins are career wins."""
    n, wins, members = raw.get('n'), raw.get('wins'), raw.get('memberWins')
    if (type(n) is int and n>0 and type(wins) is int and 0<=wins<=n and
            isinstance(members,list) and len(members)==3 and
            all(type(v) is int and 0<=v<=wins for v in members) and sum(members)==wins):
        return [n,wins,*members]
    return None


def validate_records(field):
    """Ignore incomplete optional stats from older or damaged caches."""
    records = field.get('records')
    if records is None:
        return
    if not isinstance(records,list) or len(records)!=len(field['teams']):
        field.pop('records',None)
        return
    field['records'] = [record(dict(n=r[0],wins=r[1],memberWins=r[2:]))
                        if isinstance(r,list) and len(r)==5 else None for r in records]


def source_for(course_id, courses, kind, number=None):
    """Prefer the event on its own course, then same layout, surface and distance band.

    An older CM or a League preset can share a layout with an unrelated CM.
    The UI marks those selections as substitutes even on the exact same course.
    """
    if kind in ('trials','custom'):
        return None
    target = courses[str(course_id)]
    def score(key):
        cid = SOURCES[key][1]
        candidate = courses[str(cid)]
        match = type(number) is int and key.split('-')[0]==f'{kind}{number}' and cid==course_id
        return (not match, cid!=course_id, candidate['surface']!=target['surface'],
                candidate['distanceType']!=target['distanceType'],
                abs(candidate['distance']-target['distance']))
    return min((key for key,(_,cid,_) in SOURCES.items() if str(cid) in courses),key=score)


def sufficient(meta):
    sample, total = meta.get('sample'), meta.get('available')
    return (not meta.get('local') and meta.get('roles') is True and
            type(sample) is int and type(total) is int and total>=64 and
            sample==min(total,MAX_TEAMS))


def missing_skills(meta):
    """Per-skill team counts use integer keys on download, strings on disk."""
    counts = meta.get('missing')
    if not isinstance(counts,dict):
        return {}
    return {str(skill):count for skill,count in counts.items()
            if re.fullmatch(r'[1-9][0-9]{0,9}',str(skill)) and type(count) is int and count>0}


def needs_refresh(meta, manual=False):
    # An explicit check can pick up the last publication even on the same day.
    return manual or not sufficient(meta) or not fresh(meta)


def fresh(meta):
    try:
        checked = datetime.fromisoformat(meta.get('checkedAt') or meta['retrieved'])
        return 0 <= (datetime.now(timezone.utc)-checked).total_seconds() < 86400
    except (KeyError, ValueError, TypeError, OverflowError):
        return False


def member(m):
    if m['card']//100!=m['chara']:
        raise ValueError('Outfit mismatch')
    role = m.get('style',m['racingStyle'])
    if type(role)!=int or role not in range(1,7):
        raise ValueError('Invalid role')
    participant = runner(m['card'],m['stats'],[dict(id=i, level=l) for i,l in m['skills']],
                  m['racingStyle'],m['aptitudes'],m['fanCount'],m['singleModeWinCount'])
    if role==6:
        participant['debuffer'] = True
    return participant


def rank_pages(total,bands,rng):
    """One non-overlapping window per stratum, followed by a uniform rotation.

    Without the final shift, central ranks are overrepresented, particularly
    when a page covers more than half the stratum. The rotation gives every
    rank exactly 100*bands/total inclusion probability before eligibility checks.
    """
    shift = rng.randrange(total)
    return sorted((shift+rng.randint(total*i//bands,total*(i+1)//bands-PAGE_SIZE))%total
                  for i in range(bands))


def refresh(definitions,fetch=request,*,local=False,event='cm23',page_offsets=None,progress=None,cached=None):
    instance,course,title = SOURCES[event]
    snapshots = [s for s in fetch('manifest')['snapshots'] if
        s['cmId']==event and re.fullmatch(re.escape(event)+r'-[0-9-]{8,10}(?:-10m)?',s['snapshotId'])
        and s['raceInstanceId']==instance and s['startTimeType']==1
        and s['meta']['course'].endswith(' - '+title)]
    if not snapshots:
        raise ValueError('No compatible event snapshot')
    # The feed has published both YYYYMMDD and YYYY-MM-DD identifiers.
    def snapshot_date(sid):
        return sid[len(event)+1:].removesuffix('-10m').replace('-','')
    source = max(snapshots,key=lambda s:snapshot_date(s['snapshotId']))
    sid = source['snapshotId']
    source_hash = source['sourceSha256']
    if not re.fullmatch('[0-9a-f]{64}',source_hash):
        raise ValueError('Missing source digest')
    if cached and not local:
        meta = cached['meta']
        if (meta.get('event')==event and not meta.get('local') and
                snapshot_date(meta.get('snapshot',''))>snapshot_date(sid)):
            raise ValueError('The published opponent snapshot is older than the saved one')
        # The disk cache keeps only playable teams. A new catalog can make
        # previously rejected trios playable even after an event closes.
        newly_supported = any(skill in definitions for skill in missing_skills(meta))
        if (meta.get('event') == event and sufficient(meta) and not newly_supported and
                meta.get('snapshot') == sid and meta.get('source') == source_hash):
            return dict(cached, meta=dict(meta, checkedAt=datetime.now(timezone.utc).isoformat()))
    def page(offset,limit=PAGE_SIZE):
        params = urlencode(dict(slots='[{},{},{}]',players='unique',sort='lower',limit=limit,offset=offset))
        result = fetch(f'snapshots/{sid}/teams?{params}')
        if result['snapshotId']!=sid:
            raise ValueError('Snapshot changed')
        return result
    # The first request also supplies the total. Keep every rank and the
    # final partial page. Only oversized feeds use the rotating rank sample.
    first = page(0, PAGE_SIZE if page_offsets is None else 1)
    total = first['totalTeams']
    if type(total)!=int or not 64<=total<=10_000_000:
        raise ValueError('Insufficient owner sample')
    complete = page_offsets is None and total<=MAX_TEAMS
    sample = IMPORT_PAGES*PAGE_SIZE if page_offsets is not None else min(total,MAX_TEAMS)
    bands = (sample+PAGE_SIZE-1)//PAGE_SIZE
    teams,owners,unique,builds = [],set(),set(),set()
    records = []
    rejected,missing,styles,observed = Counter(),Counter(),Counter(),Counter()
    prefix = []
    if page_offsets is not None:
        # Existing imports are six complete, non-circular pages.
        offsets = page_offsets
        if len(offsets)!=bands or any(type(n)!=int or n<total*i//bands or n+PAGE_SIZE>total*(i+1)//bands
                                      for i,n in enumerate(offsets)):
            raise ValueError('Expected one complete page per rank band')
    elif complete:
        offsets = list(range(0,total,PAGE_SIZE))
    else:
        offsets = rank_pages(total,bands,random.SystemRandom())
        wrap = max(0,offsets[-1]+PAGE_SIZE-total)
        if wrap:
            prefix = first['teams'][:wrap]
            if len(prefix)!=wrap:
                raise ValueError('Incomplete snapshot page')

    for index,offset in enumerate(offsets):
        if progress:
            progress(index,bands)
        start = offset if complete else min(offset,total-PAGE_SIZE)
        batch = first if start==0 and page_offsets is None else page(start)
        if batch['totalTeams']!=total or len(batch['teams'])!=min(PAGE_SIZE,total-start):
            raise ValueError('Incomplete snapshot page')
        # Restore ascending rank order for the strong/reserve filters.
        rows_in_rank_order = batch['teams'][offset-start:]
        if index==0:
            rows_in_rank_order = prefix+rows_in_rank_order
        for raw in rows_in_rank_order:
            try:
                owner = raw['owner']['id']
                rows = raw['members']
                if not owner or len(rows)!=3 or len({m['chara'] for m in rows})!=3:
                    raise ValueError()
                trio = [member(m) for m in rows]
                observed.update(m.get('style',m['racingStyle']) for m in rows)
                unknown = {s['id'] for p in trio for s in p['uma']['skills'] if str(s['id']) not in definitions}
                if unknown:
                    missing.update(unknown)
                    rejected['unsupported'] += 1
                    continue
                key = fingerprint(sorted(trio,key=lambda p:p['uma']['cardId']))
                members = {fingerprint(p['uma']) for p in trio}
                if owner in owners or key in unique or not members.isdisjoint(builds):
                    rejected['duplicate'] += 1
                    continue
                owners.add(owner)
                unique.add(key)
                builds.update(members)
                styles.update(m.get('style',m['racingStyle']) for m in rows)
                teams.append(trio)
                records.append(record(raw))
            except INVALID:
                rejected['incomplete'] += 1
    if progress:
        progress(bands,bands)
    if len(teams)<64:
        raise ValueError('Too few complete teams')
    return dict(teams=teams,records=records,meta=dict(roles=True,event=event,courseId=course,local=local,retrieved=datetime.now(timezone.utc).isoformat(),snapshot=sid,source=source['sourceSha256'],available=total,
        count=len(teams),sample=sample,offsets=offsets,styles=dict(styles),observed=dict(observed),
        missing=dict(missing),rejected=dict(rejected),digest=fingerprint(teams)))


def from_pages(document,definitions):
    # Accept the original manifest entry and six matching public pages only.
    # The same projection drops owner identifiers and non-race data again.
    snapshot = document['snapshot']
    pages = {item['offset']:item for item in document['pages']}
    if len(pages)!=IMPORT_PAGES or len(document['pages'])!=IMPORT_PAGES:
        raise ValueError('Six unique pages required')
    def fetch(path):
        from urllib.parse import parse_qs,urlsplit
        if path=='manifest':
            return dict(snapshots=[snapshot])
        params = parse_qs(urlsplit(path).query)
        if params['limit']==['1']:
            return dict(snapshotId=snapshot['snapshotId'],totalTeams=next(iter(pages.values()))['totalTeams'])
        return pages[int(params['offset'][0])]
    return refresh(definitions,fetch,local=True,event=snapshot['cmId'],page_offsets=sorted(pages))


def mismatch(definition,style,course=None,settings=None):
    '''Only flag a conflict when every alternative has a mandatory false predicate.'''
    values = dict(rotation=1,season=1,weather=1,ground_condition=1,distance_type=3,
                  running_style=style,ground_type=1,track_id=10005)
    if course and settings:
        values.update(rotation=course['turn'],season=settings['season'],weather=settings['weather'],
                      ground_condition=settings['ground'],distance_type=course['distanceType'],
                      ground_type=course['surface'],track_id=course['raceTrackId'])
    labels = dict(rotation='Direction',season='Season',weather='Weather',ground_condition='Going',
                  distance_type='Distance',running_style='Style',ground_type='Surface',track_id='Track')
    conflicts = set()
    for alt in definition.get('alternatives',[]):
        found = set()
        for expr in (alt.get('condition',''),alt.get('precondition','')):
            branches = []
            for branch in expr.split('@'):
                bad = set()
                for token in branch.split('&'):
                    match = re.fullmatch(r'([a-z_]+)==(\d+)',token)
                    if match and match[1] in values and values[match[1]]!=int(match[2]):
                        bad.add(labels[match[1]])
                branches.append(bad)
            if all(branches):
                found.update(*branches)
        if not found:
            return None
        conflicts.update(found)
    return ' / '.join(sorted(conflicts)) or None
