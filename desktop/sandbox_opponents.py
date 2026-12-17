"""Team picker and seed-matched draws from the Advisor's validated CM snapshots."""
import json
import random
import re
import secrets

import advisor_field
import advisor_guests
from advisor_settings import rank_band
from career_shops import INVALID
from engine_skill_catalog import references
from sandbox_inputs import integer, scheduled_seed
from storage import linked


def criteria(data):
    if not isinstance(data, dict) or data.get('mode') not in ('mixed', 'strong', 'reserve'):
        raise ValueError('Choose a rank band.')
    filters = data.get('filters')
    match = advisor_guests.match_filter(filters)
    if not filters.keys() <= {*advisor_guests.STATS, 'personal', 'team', 'races', 'style', 'skills', 'maximums'}:
        raise ValueError('Unknown team filter.')
    return match


def validate_sources(raw, setup):
    for team, original in zip(setup['teams'], raw['teams']):
        key = 'rotation' if 'rotation' in original else 'pick'
        if key not in original:
            continue
        data = original[key]
        if (not isinstance(data, dict) or not isinstance(data.get('event'), str)
                or data['event'] not in advisor_field.SOURCES
                or not re.fullmatch('[0-9a-f]{64}', str(data.get('digest')))):
            raise ValueError('Choose a valid opponent source.')
        source = dict(event=data['event'], digest=data['digest'])
        if key == 'rotation':
            criteria(data)
            ids = [p['id'] for p in setup['participants'] if p['team']==team['id']]
            if len(ids)!=3 or setup.get('variations',{}).get('participantId') in ids:
                raise ValueError('A rotating team needs three reserved slots and cannot be edited individually.')
            source.update(mode=data['mode'], filters=data['filters'])
        else:
            source['index'] = integer(data.get('index'), 'Team index', 0, advisor_field.MAX_TEAMS-1)
        team[key] = source


def matches(field, request):
    test = criteria(request)
    band = rank_band(range(len(field['teams'])), request['mode'])
    return [i for i,_ in test(field, first_only=True) if i in band]


class TeamPool:
    """Retain validated teams, without the Advisor's encoded native packets."""
    def __init__(self, prepared):
        self.field, self.pool = prepared.field, prepared.pool
        self.charts = {}
        self.last = None

    def filtered(self, request):
        key = json.dumps([request.get('mode'),request.get('filters')],sort_keys=True)
        saved = self.last
        if saved and saved[0]==key:
            return saved[1]
        indices = matches(self.field,request)
        self.last = key,indices
        return indices

    def distribution(self, style):
        if style not in self.charts:
            self.charts[style] = advisor_guests.distributions(self.field,style)
        return self.charts[style]


def _stamp(path):
    stat = path.stat()
    return stat.st_mtime_ns, stat.st_ctime_ns, stat.st_size, stat.st_ino


def _remember(advisor, event, stamp, fingerprint, pool):
    # Two different events can occupy the two opponent slots. Bound the
    # combined number of retained teams even for very large snapshots.
    fields = advisor.simulator_fields
    fields.pop(event, None)
    fields[event] = stamp, fingerprint, pool
    while len(fields)>1 and sum(len(item[2].field['teams']) for item in fields.values()) > advisor_field.MAX_TEAMS:
        del fields[next(iter(fields))]


def preload(advisor, events):
    if (not isinstance(events,list) or len(events)>len(advisor_field.SOURCES)
            or not all(isinstance(e,str) and e in advisor_field.SOURCES for e in events)):
        raise ValueError('Invalid simulator events.')
    refs = None
    ready = []
    for event in dict.fromkeys(events):
        path = advisor.dataset_path(event)
        if linked(path) or not path.is_file():
            continue
        try:
            if refs is None:
                refs = references(advisor.service.sandbox.installed()[1])
            if load(advisor,event,refs):
                ready.append(event)
        except INVALID:
            # A speculative load cannot authorize a draw. Run or the picker
            # checks the current file and reports missing/stale data as usual.
            continue
    return dict(ready=ready)


def load(advisor, event, refs, refresh=False):
    # Do not switch the Advisor's current career, runner or opponent selections.
    from career_advisor import PreparedField, publish_field
    path = advisor.dataset_path(event)
    if linked(path):
        raise ValueError('Linked field cache refused.')
    course = dict(advisor_field.CONDITIONS, courseId=advisor_field.SOURCES[event][1])
    fingerprint = refs.fingerprint
    # A Run request that arrives during preload reuses the same read.
    # Never hold this lock across a download.
    with advisor.simulator_field_lock:
        prepared = None
        if path.is_file():
            stamp = _stamp(path)
            cached = advisor.simulator_fields.get(event)
            if cached and cached[:2]==(stamp,fingerprint):
                prepared = cached[2]
            else:
                try:
                    entry = advisor.read_field(path,event,course,refs,encode=False)
                    if entry and stamp==_stamp(path):
                        prepared = TeamPool(entry)
                        _remember(advisor,event,stamp,fingerprint,prepared)
                except INVALID:
                    if not refresh:
                        raise ValueError('Saved teams are incompatible. Download this event again.') from None
    if refresh:
        def progress(done,total):
            if advisor.stop_download.is_set() or advisor.service.closed.is_set():
                raise InterruptedError()
            with advisor.download_lock:
                advisor.download.update(done=done,total=total)
        try:
            field = advisor_field.refresh(refs.skill_data, advisor.feed, event=event,
                                          cached=prepared.field if prepared else None, progress=progress)
            with advisor.simulator_field_lock:
                templates,key = publish_field(path,field,course,refs,advisor.stop_download,advisor.service.closed)
                prepared = TeamPool(PreparedField.prepare(key,field,templates))
                _remember(advisor,event,_stamp(path),fingerprint,prepared)
        except InterruptedError:
            raise ValueError('Download cancelled.') from None
        except INVALID:
            raise ValueError('Could not refresh teams. Check the connection or use the saved snapshot.') from None
    return prepared


def browse(advisor, body, refresh=False):
    sources = [dict(event=k, label=v[2], course=v[1], saved=advisor.dataset_path(k).is_file())
               for k,v in advisor_field.SOURCES.items()]
    event = body.get('event')
    if not event and not refresh:
        return dict(sources=sources)
    if not isinstance(event,str) or event not in advisor_field.SOURCES:
        raise ValueError('Unknown opponent event.')
    prepared = None
    if not refresh and body.get('digest'):
        with advisor.simulator_field_lock:
            cached = advisor.simulator_fields.get(event)
            path = advisor.dataset_path(event)
            if (cached and cached[2].pool['digest']==body['digest']
                    and not linked(path) and path.is_file() and cached[0]==_stamp(path)):
                prepared = cached[2]
    if not prepared:
        refs = references(advisor.service.sandbox.installed()[1])
        prepared = load(advisor, event, refs, refresh)
    if not prepared:
        return dict(count=0, teams=[])
    field = prepared.field
    pool = prepared.pool
    indices = prepared.filtered(body)
    start = integer(body.get('offset',0), 'Offset', 0, advisor_field.MAX_TEAMS)
    if body.get('random') and indices:
        start = secrets.randbelow(len(indices))
    records = field.get('records') or []
    teams = [dict(index=i, runners=field['teams'][i], record=records[i] if records else None)
             for i in indices[start:start+(1 if body.get('random') else 8)]]
    reply = dict(count=len(indices), teams=teams, digest=pool['digest'], snapshot=pool['snapshot'],
                 local=pool.get('local',False), hasRecords=pool['hasRecords'])
    if body.get('charts'):
        reply.update(skillIds=pool['skillIds'], charts=prepared.distribution(body['filters'].get('style',0)))
    return reply


def schedule(advisor, setup, refs, seeds=None):
    rotations = [t for t in setup.get('teams',[]) if 'rotation' in t]
    if not rotations:
        return None
    reserved = {(t['pick']['digest'],t['pick']['index']) for t in setup['teams'] if 'pick' in t}
    pools = []
    fields = {}
    for t in rotations:
        rule = t['rotation']
        event, digest = rule['event'],rule['digest']
        if event not in fields:
            fields[event] = load(advisor,event,refs)
        prepared = fields[event]
        if not prepared or prepared.pool['digest']!=digest:
            raise ValueError(f"Reopen {t['name']} and select the current {event.upper()} snapshot.")
        choices = [i for i in prepared.filtered(rule) if (digest,i) not in reserved]
        if not choices:
            raise ValueError(f"No available teams for {t['name']}. Broaden its filters.")
        pools.append((t['id'], digest, prepared.field['teams'], choices))
    pools.sort(key=lambda p:len(p[3]))
    names = refs.metadata.get('characters',{})
    result = []
    for sample in range(setup['count']):
        seed = seeds[sample] if seeds else scheduled_seed(setup,sample)
        rng = random.Random(f'{seed}:opponents')
        # At most six trios. Matching on a random prefix of that size suffices
        # even when several narrow, overlapping filters need distinct teams.
        options = {tid:rng.sample(ids,min(len(ids),len(pools))) for tid,_,_,ids in pools}
        assigned = {}
        def assign(tid, digest, seen):
            for index in options[tid]:
                key = digest,index
                if key in seen:
                    continue
                seen.add(key)
                if key not in assigned or assign(assigned[key],digest,seen):
                    assigned[key] = tid
                    return True
            return False
        for tid,digest,_,_ in pools:
            if not assign(tid,digest,set()):
                raise ValueError('Too few distinct opponent teams. Broaden the filters.')
        chosen = {tid:i for (_,i),tid in assigned.items()}
        draw = {}
        for tid,_,teams,_ in pools:
            i = chosen[tid]
            slots = [p for p in setup['participants'] if p['team']==tid]
            for slot,member in zip(slots,teams[i]):
                u = member['uma']
                grades = {k:member[k] for k in ('surface','distance','strategyAptitude')}
                uma = dict(u,id=slot['uma']['id'],name=names.get(str(u['charaId'])) or u['name'])
                draw[slot['id']] = dict(**grades,aptitudeOverrides=grades,uma=uma,strategy=member['strategy'],sourceIndex=i)
        result.append(draw)
    return result


def apply_draw(setup, draw):
    return dict(setup, participants=[{**p,**draw.get(p['id'],{})} for p in setup['participants']])
