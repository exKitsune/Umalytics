'''Matched skill and checkout trials against frozen public trios, one local job at a time.'''
import json
from hashlib import sha256
from dataclasses import dataclass, replace
import random
import secrets
import time
import threading
from collections import Counter
from pathlib import Path

import advisor_field
from advisor_custom import custom_shop
import advisor_time_trial as time_trial
from advisor_opponents import OpponentStudy
import advisor_search as design
from advisor_solo_context import course_limits
from advisor_solo_pack import field_preview
from advisor_comparison import Comparison, close_runner_alternative, inventory_key
import advisor_guests
from advisor_partners import ally_slots, event_partners
from advisor_sampling import matched_pool, full_field_size
from advisor_trials import prepare_shop, schedules, award, fixed_rates
from advisor_settings import configure, constraints, opponents, strategy
from advisor_batch import Races, Templates
from globalsim_bridge.runtime import _WorkerFailure
from advisor_optimizer import compare_evolution, metric, optimize, rematch, explain_list, impact_sample_size, practice_npcs, draw_lineup
from advisor_plans import evolution_plan
from advisor_savings import same_boosts
from career_shops import latest_open, advisor_reference, shop_events, pending, matches_previous_key, SHOP
from sandbox_inputs import conditions, race_aptitudes
from statistics import mean, stdev
from advisor_interval import paired_binomial_interval, paired_schedule_interval, paired_win_interval
from career_shops import INVALID, fingerprint, recover, veteran, practice_shop
from engine_skill_catalog import references
from storage import atomic_bytes, atomic_json, linked

VERSION = 17
MAX_FIELD_BYTES = 128 * 1024 * 1024
COMPARISON_SIZES = (32,64,128,256,512,1024,2048,4096,8192)


def race_source(request, course, tracks):
    """Local modes have their own save identities and never borrow an event."""
    kind, goal = request.get('kind'),request.get('goal')
    if kind=='trials' or goal=='trials' or request.get('category') is not None:
        if kind not in (None,'trials') or goal not in (None,'trials') or not request.get('category'):
            raise ValueError('Select a Team Trials distance.')
        return 'trials',False
    if kind=='custom':
        return 'custom',False
    if kind in ('cm','loh'):
        event = advisor_field.source_for(course['courseId'],tracks,kind,request.get('number'))
    else:
        event = request.get('event','cm23')
    if not isinstance(event,str) or event not in advisor_field.SOURCES:
        raise ValueError('Choose a public event.')
    return event,goal!='time'


def comparison_key(shop, goal, kind):
    # A Trials search must not evict a CM result for the same skill shop.
    if goal=='trials' or kind=='trials':
        return shop,'trials'
    if kind=='custom':
        return shop,'custom'
    return shop,'time' if goal=='time' else 'event'


def publish_field(path, field, course, refs, cancel, closed):
    """Keep the previous snapshot usable if the new one fails validation."""
    raw = json.dumps(field,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode('utf-8')
    if len(raw)>=MAX_FIELD_BYTES:
        raise ValueError('Opponent snapshot too large.')
    key = (field['meta']['event'],course['courseId'],refs.fingerprint,sha256(raw).digest())
    templates = Templates(refs,compact_only=True).load(field['teams'],course)
    if cancel.is_set() or closed.is_set():
        raise InterruptedError()
    atomic_bytes(path,raw)
    return templates,key


def without_duplicates(teams,participants):
    # Opponents have no full ten-grade aptitude sheet.
    def identity(p):
        return fingerprint({k:v for k,v in p['uma'].items() if k not in ('aptitudes','id','name','memo','skills')} |
                           {'skills':sorted(p['uma']['skills'],key=lambda s:s['id'])})
    # Most outfits recur across the field. Only hash the full inventory for
    # runners whose outfit and base stats could be an exact duplicate.
    candidates = {}
    for p in participants:
        uma = p['uma']
        candidates.setdefault(uma.get('cardId'),[]).append(uma.get('stats'))
    excluded = {identity(p) for p in participants}
    def allowed(p):
        uma = p['uma']
        possible = candidates.get(uma.get('cardId'))
        return not possible or uma.get('stats') not in possible or identity(p) not in excluded
    return [t for t in teams if all(allowed(p) for p in t)]


def evolution_variants(shop,ids,career,metadata,sid):
    keep = set(shop.get('keepGold',()))
    evolved,changes = evolution_plan(shop,ids,career,metadata,skip=keep-{sid})
    if not any(e['id']==sid and e['active'] for e in changes):
        raise ValueError('Select the gold skill and satisfy its evolution requirements first.')
    ordinary,_ = evolution_plan(shop,ids,career,metadata,skip=keep|{sid})
    return ordinary,evolved


def matched_comparison(saved, cache, shop):
    """Bind a verified comparison to this exact inventory, including older captures."""
    if not saved or saved.get('phase')!='complete':
        return None
    params = saved['params']
    if params['version']!=VERSION or saved['identity']!=fingerprint([params,saved['rows'],saved.get('scores',{})]):
        return None
    if params['shop']==shop['key']:
        return saved
    if not matches_previous_key(cache,shop,params['shop']):
        return None
    # Keep the verified file intact. Rebind the in-memory copy so comparisons,
    # impact checks and the UI all use the same stable shop key.
    params = dict(params,shop=shop['key'])
    return dict(saved,params=params,identity=fingerprint([params,saved['rows'],saved.get('scores',{})]))


def saved_selection(params, shop, roster):
    """Recover editable choices without treating old simulation results as current."""
    ids,locked,excluded = (params.get(k,[]) for k in ('ids','locked','excluded'))
    if any(not isinstance(a,list) or len(a)>100 or not all(type(i) is int for i in a)
           or len(set(a))!=len(a) for a in (ids,locked,excluded)):
        return None
    constraints(shop,ids,locked,excluded)
    picked = [c for c in shop['choices'] if c['id'] in ids]
    if (len({c['group'] for c in picked})!=len(ids) or sum(c['price'] for c in picked)>shop['budget']
            or any(c['conflict']=='Unsupported' for c in picked)):
        return None
    fields = ('shop','ids','locked','excluded','keepGold','edits','kind','role','goal','stress','pack','risk','strength','lineup','fieldSize','allyCount','debuffers','style',
              'fieldMode','randomMood','mood','n','optimize','fullField','searchMode','budget','acePreferences')
    return dict({k:params[k] for k in fields if k in params},
                allies=[k if k in roster else '' for k in params['allies']])


def matching_search(previous,params):
    """Re-race the saved finalists only within their original race setup.

    Purchase rules constrain the next search. They can change while the
    player edits a challenger without disqualifying the original benchmarks.
    """
    if not previous or previous.get('phase')!='complete':
        return False
    old = previous['params']
    keys = ('shop','version','catalog','engine','kind','event','snapshot','source','field','fieldMode',
            'style','category','goal','course','mood','randomMood','edits','allies','stress','pack','risk','strength','lineup','fieldSize','allyCount','debuffers','soloModel')
    return (bool(old.get('optimize') or old.get('buildOrder'))
            and old.get('role','ace')==params.get('role','ace')
            and all(old.get(k)==params.get(k) for k in keys))


def repeat_candidates(previous,params):
    """Carry only the last two purchase lists. All scoring starts over."""
    if (params.get('kind')!='custom' or params.get('goal')!='time' or not params.get('optimize')
            or params.get('budget',0)<30000 or params.get('pack')=='alone' or not matching_search(previous,params)):
        return []
    old = previous['params']
    if (not old.get('optimize') or old.get('budget')!=params['budget']
            or any(set(old.get(k,()))!=set(params.get(k,())) for k in ('locked','excluded','keepGold'))):
        return []
    builds = {r['label']:r['ids'] for r in previous['rows'] if r['label'].startswith('Build ')}
    return [builds[label] for label in old.get('buildOrder',[])[:2] if label in builds]


def comparison_variants(shop,career,metadata,params,previous,identity):
    """Rebuild every compared runner from local offers, including evolutions."""
    scores = {}
    if candidates := repeat_candidates(previous,params):
        params['retest'] = candidates
    reuse = not params['optimize'] and matching_search(previous,params)
    if not params['optimize'] and identity and (not reuse or identity!=previous['identity']):
        raise ValueError('The saved builds changed. Reload the Advisor to compare.')
    recorded = [c['id'] for c in shop['choices'] if c['recorded']]
    variants = []
    def include(label,selected,source=shop):
        focal = shop['focal'] if label=='Recorded' else evolution_plan(source,selected,career,metadata)[0]
        if not any(focal==v[3] for v in variants):
            cost = sum(c['price'] for c in shop['choices'] if c['id'] in selected)
            variants.append((label,selected,cost,focal))
    if not shop.get('pending') and not params['edits']:
        include('Recorded',recorded)
    test_owned = shop.get('sandbox') and not params['ids'] and not params['optimize']
    include('Your plan' if test_owned else 'Keep SP',[])
    if reuse:
        builds = [r for r in previous['rows'] if r['label'].startswith('Build ')]
        # Keep the original list numbers even when the new sample
        # changes the order of the results or matches the manual plan.
        params['buildOrder'] = previous['params'].get('buildOrder') or [
            r['label'] for r in sorted(builds,key=lambda r:(-r['value'],r['cost']))]
        # The same SP purchase can represent different runners. Recreate
        # the optimized benchmarks with the search's original form choices.
        old = previous['params']
        if 'search' in old:
            params['search'] = old['search']
            params['searchMode'] = old.get('searchMode','fixed')
            params['budget'] = old['budget']
            # Keep the original search diagnostics when re-comparing the
            # builds. New comparison outcomes never retrain the model.
            learned = old.get('opponents',{})
            if learned.get('sources'):
                params['originalLearning'] = dict(sources=learned['sources'],proposed=learned['proposed'])
        params['searchGold'] = old.get('searchGold',old.get('keepGold',[]))
        if params.get('kind')=='custom':
            # The saved recommendation stays in the original order. Carry
            # over only the reason, never the old measurements or triggers.
            reasons = {}
            for row in builds:
                info = row.get('advice',{})
                if info.get('comparisons') or info.get('reasons'):
                    reasons[row['label']] = dict(alternative=info['alternative'],reasons=info['reasons'],
                                                 comparisons=info.get('comparisons',{}),original=True)
                    for key in ('paceTie','reserveTie'):
                        if info.get(key):
                            reasons[row['label']][key] = info[key]
            params['originalReasons'] = reasons
            if old.get('pilot'):
                params['pilot'] = old['pilot']
                params['pilotRules'] = old.get('pilotRules',dict(locked=old['locked'],excluded=old['excluded'],
                                                                 keepGold=params['searchGold']))
        original = dict(shop,keepGold=params['searchGold'])
        for row in builds:
            include(row['label'],row['ids'],original)
        scores = previous.get('scores',{})
    include('Your plan',params['ids'])
    return variants,scores


def finalist_gaps(rows,outcomes,*,binary=False):
    """Estimate uncertainty between complete alternatives on identical draws."""
    from statistics import NormalDist
    finalists = [i for i,row in enumerate(rows) if row['label'].startswith('Build ') or row['label']=='Your plan']
    if len(finalists)<2:
        return
    lead = max(finalists,key=lambda i:(rows[i]['value'],-rows[i]['cost']))
    # Allow for the displayed winner being selected on the same panel.
    alpha = .05 / (len(finalists)*(len(finalists)-1)//2)
    z = NormalDist().inv_cdf(1-alpha/2)
    for i in finalists:
        if i==lead:
            continue
        paired = [a[4]-b[4] for a,b in zip(outcomes[i],outcomes[lead])]
        gap = dict(leader=rows[lead]['label'],delta=mean(paired),margin=z*stdev(paired)/len(paired)**.5)
        if binary:
            up,down = sum(x>0 for x in paired),sum(x<0 for x in paired)
            gap.update(gained=up,lost=down,bounds=list(paired_win_interval(up,down,len(paired),alpha)))
        rows[i]['gap'] = gap


def matchup_table(data):
    # Conditional on facing the composition in the actual 3-team CM race.
    groups = {}
    for won,finish,_,_,score,_,opponents in data:
        for trio in opponents:
            row = groups.setdefault(trio,dict(styles=trio,n=0,team=0,solo=0,points=0))
            row['n'] += 1
            row['team'] += won
            row['solo'] += finish==0
            row['points'] += score
    return sorted(groups.values(),key=lambda r:(-r['n'],r['styles']))


def summarize(outcomes,variants,control,*,scheduled=False):
    interval = paired_schedule_interval if scheduled else paired_binomial_interval
    rows = []
    for i,(label,ids,cost,runner) in enumerate(variants):
        data = outcomes[i]
        pairs = [(base[0],run[0]) for base,run in zip(outcomes[control],data)]
        gained = sum(b and not a for a,b in pairs)
        lost = sum(a and not b for a,b in pairs)
        activations = Counter()
        known = all(run[2] is not None for run in data)
        if known:
            for run in data:
                activations.update(run[2])
        panels = []
        # No owner appears in both halves. Keep the selected checkout
        # fixed across panels and account for each displayed alternative.
        for segment in (pairs[:len(pairs)//2],pairs[len(pairs)//2:]):
            panels.append(dict(delta=sum(int(b)-int(a) for a,b in segment),
                interval=interval(segment,.05/(2*(len(variants)-1))) if i!=control else None))
        rows.append(dict(panels=panels,label=label,ids=ids,cost=cost,team=sum(run[0] for run in data),
            solo=sum(run[1]==0 for run in data),mean=sum(run[1]+1 for run in data)/len(data),
            gained=gained,lost=lost,activations={str(k):v for k,v in activations.items()} if known else None,
            empty=sum(run[3] for run in data) if all(type(run[3])==bool for run in data) else None,
            interval=interval(pairs,.05/(len(variants)-1)) if i!=control else None))
        if i!=control:
            individual = [(base[1]==0,run[1]==0) for base,run in zip(outcomes[control],data)]
            rows[-1]['personal'] = dict(gained=sum(b and not a for a,b in individual),
                                        lost=sum(a and not b for a,b in individual),
                                        interval=interval(individual,.05/(len(variants)-1)))
    return rows


def veteran_choices(snapshot, definitions, track, practice=None):
    markers = {str(f['trained_chara_id']): f['icon_type']+1 for f in snapshot.get('favorites') or []
               if isinstance(f,dict) and 'trained_chara_id' in f and type(f.get('icon_type')) is int and f['icon_type']>=0}
    roster, umas, selected = [], {}, None
    for v in snapshot.get('veterans',[]):
        try:
            p = veteran(v)
            k = fingerprint(p)[:24]
            p.update(race_aptitudes(p,track))
            if k in umas or any(str(s['id']) not in definitions for s in p['uma']['skills']):
                continue
            row = dict(key=k,cardId=p['uma']['cardId'],charaId=p['uma']['charaId'],
                       score=v['rank_score'],rank=v.get('rank'),distance=p['distance'],surface=p['surface'],
                       marker=markers.get(str(v.get('trained_chara_id'))),
                       created=v.get('create_time') if isinstance(v.get('create_time'),str) else None,
                       style=strategy(p),stats=p['uma']['stats'],aptitude=p['strategyAptitude'],
                       skills=len(p['uma']['skills']))
            if practice==k:
                selected = v
            umas[k] = p
            roster.append(row)
        except INVALID:
            continue
    # Trials autofill still prioritizes course fit. Picker sorting is independent.
    roster.sort(key=lambda p:(p['distance'] in 'SA' and p['surface'] in 'SA',p['score']),reverse=True)
    return roster, umas, selected


def skill_availability(ids, definitions, installed, rejected):
    """Report only the requested IDs. Never infer mechanics from display text."""
    result = {}
    for sid in ids:
        key = str(sid)
        if key in definitions:
            result[key] = 'supported'
            continue
        error = rejected.get(key,'')
        if error.startswith('Unsupported effect/target/scaling:'):
            result[key] = 'effect'
        elif error.startswith('Unsupported condition'):
            result[key] = 'condition'
        elif error or key in installed:
            result[key] = 'unavailable'
        else:
            result[key] = 'unknown'
    return result


@dataclass
class PreparedField:
    """One validated event, with immutable descriptions reused across mode switches."""
    key: tuple
    field: dict
    templates: Templates
    guests: list
    pool: dict

    @classmethod
    def prepare(cls,key,field,templates):
        teams,meta = field['teams'],field['meta']
        guests = [(advisor_guests.describe(field,i,slot),slot)
                  for i in sorted(advisor_guests.bootstrap(len(teams))) for slot in range(3)]
        pool = dict(meta,event=key[0],complete=advisor_field.sufficient(meta),
                    hasRecords=any(field.get('records',[])),
                    skillIds=sorted({s['id'] for t in teams for p in t for s in p['uma']['skills']}),
                    teamStyles=[[strategy(p) for p in t] for t in teams])
        return cls(key,field,templates,guests,pool)


class Advisor:
    def __init__(self,service):
        self.service = service
        self.search_rates = {}
        self.host_hints = {}
        self.cache = Path(service.data_dir)/'cache'
        self.mutex = threading.Lock()
        self.rematch_progress = None
        self.stop = threading.Event()
        self.thread = None
        self.status = dict(phase='idle')
        self.time_trial = False
        self.download = None
        self.download_lock = threading.Lock()
        self.stop_download = threading.Event()
        self.feed = advisor_field.PublicFeed(self.stop_download, service.closed)
        self.shop = None
        self.umas = {}
        self.field = None
        self.templates = None
        self.prepared_field = None
        self.simulator_fields = {}
        self.simulator_field_lock = threading.Lock()
        self.signal_cache = (None,None)
        self.recent = {}
        self.last = self.cache/"last-comparison.json"

    def signal(self):
        path = self.cache/'api-trace.jsonl'
        try:
            if any(linked(p) for p in (path,self.cache,self.cache/'responses')):
                return None
            live = self.cache/SHOP
            if live.exists():
                info = live.stat()
                stamp = (info.st_mtime_ns, info.st_size)
            else:
                stamp = (path.stat().st_mtime_ns,path.stat().st_size,(self.cache/'responses').stat().st_mtime_ns)
            if self.signal_cache[0]!=stamp:
                signal = latest_open(self.cache,include_evolutions=True)
                if signal:
                    state = pending(self.cache,shop_events(self.cache),self.service.game_race_data.read()['career'],include_evolutions=True)
                    if state and state['career']==signal['career']:
                        signal['revision'] = state['key']
                    else:
                        signal = None
                self.signal_cache = (stamp,signal)
            return self.signal_cache[1]
        except INVALID:
            return None

    def close(self):
        self.stop_download.set()
        self.stop.set()
        if self.thread:
            self.thread.join(timeout=3)

    def configured(self,key,edits,keep_gold=(),mood=5):
        if not self.shop or self.shop['key']!=key:
            raise ValueError('Reload your career.')
        shop = configure(self.shop,edits,self.career,self.metadata,self.definitions,self.course,self.track,keep_gold)
        if getattr(self,'event',None)=='custom':
            course_limits(shop,self.track,self.course,self.metadata,mood,self.definitions)
        return prepare_shop(shop,self.definitions,self.schedule,self.tracks)

    def dataset_path(self,event):
        return self.cache/('pisces.json' if event=='cm23' else 'advisor-'+event+'.json')

    def remember(self,comparison):
        # Switching veterans can reuse a completed comparison in this
        # session. Optimize always draws fresh fields and a new seed.
        params = comparison['params']
        key = comparison_key(params['shop'],params.get('goal'),params.get('kind'))
        self.recent.pop(key,None)
        self.recent[key] = comparison
        if len(self.recent)>8:
            self.recent.pop(next(iter(self.recent)))

    def read_field(self,path,event,course,refs,*,encode=True):
        # Retain only the last validated event while an offline mode is open.
        # Recheck the bytes even if someone preserved the file's timestamps.
        if not path.is_file() or path.stat().st_size>=MAX_FIELD_BYTES:
            return None
        raw = path.read_bytes()
        key = (event,course['courseId'],refs.fingerprint,sha256(raw).digest())
        prepared = self.prepared_field
        if prepared and prepared.key==key:
            return prepared
        loaded = json.loads(raw)
        meta = loaded['meta']
        if (meta.get('event','cm23')!=event or fingerprint(loaded['teams'])!=meta['digest']
                or len(loaded['teams'])!=meta['count']):
            return None
        advisor_field.validate_records(loaded)
        templates = Templates(refs,compact_only=True).load(loaded['teams'],course,encode=encode)
        return PreparedField.prepare(key,loaded,templates)

    def load(self,refresh,document=None,request=None):
        request = request or {}
        course = conditions(request.get('course',advisor_field.CONDITIONS))
        bundle,runtime = self.service.sandbox.installed()
        refs = references(runtime)
        track = refs.course_data.get(str(course['courseId']))
        if not track or str(course['courseId']) not in getattr(refs,'app_courses',refs.course_data):
            raise ValueError('Course unavailable in this simulator.')
        kind = request.get('kind')
        event,use_field = race_source(request,course,refs.course_data)
        solo = not use_field and event!='trials'
        if not use_field and (refresh or document is not None):
            raise ValueError('This race mode does not use an opponent dataset.')
        master = self.service.game_race_data.read()
        career = master.get('career',{})
        baseline = self.service.game_race_data.offline.get('skills',{})
        current = master.get('skills',{})
        compatibility = dict(total=len(current),new=len(current.keys()-baseline.keys()),
            eventOnly=[int(k) for k in current if refs.skill_data.get(k,{}).get('raceInactive')],
            changed=sum(current[k]!=baseline[k] for k in current.keys() & baseline.keys()),
            unsupported=[int(k) for k in current if k not in refs.skill_data],bundled=bool(master.get('installedGameRaceSource',{}).get('bundled')))
        if not career.get('evolutions') or bundle['profile']!='v77':
            raise ValueError('Update the desktop simulator and Grandmasters data.')
        if linked(self.cache) or linked(self.cache/'responses') or linked(self.cache/'api-trace.jsonl'):
            raise ValueError('Linked archives are unavailable.')
        category = request.get('category')
        league = request.get('kind')=='loh'
        schedule = schedules(course,category,league)
        if any(str(options[0][0]['courseId']) not in refs.course_data for options in schedule):
            raise ValueError('One or more Team Trials layouts are unavailable.')
        practice = request.get('practice')
        snapshot = self.service.veterans.get()
        roster, umas, selected = veteran_choices(snapshot,refs.skill_data,track,practice)
        if 'sandbox' in request:
            original = custom_shop(request['sandbox'],master,refs.skill_data)
        else:
            # Older local benchmark archives can still be replayed.
            original = practice_shop(practice,selected,career) if selected else recover(self.cache,career)
        shop = configure(original,{},career,current,refs.skill_data,course,track,original.get('initialGold',())) if original else None
        if event=='custom':
            course_limits(shop,track,course,current,request.get('mood',5),refs.skill_data)
        prepare_shop(shop,refs.skill_data,schedule,refs.course_data)
        prepared = None
        waiting = not shop and request.get('sourceMode')=='career' and not refresh and document is None
        if use_field:
            path = self.dataset_path(event)
            if linked(path):
                raise ValueError('Linked field cache refused.')
            if not waiting:
                try:
                    prepared = self.read_field(path,event,course,refs)
                except INVALID:
                    pass
        field = prepared.field if prepared else None
        # A legacy 600-team or capped sample remains usable offline. Only a
        # complete verified download can suppress a requested refresh.
        if refresh and field:
            refresh = advisor_field.needs_refresh(field['meta'], request.get('manual') is True)
        if refresh or document is not None:
            def progress(done,total):
                if self.stop_download.is_set() or self.service.closed.is_set():
                    raise InterruptedError()
                with self.download_lock:
                    if self.download is not None:
                        self.download.update(done=done,total=total)
            try:
                field = (advisor_field.from_pages(document,refs.skill_data) if document is not None
                         else advisor_field.refresh(refs.skill_data,self.feed,event=event,cached=field,
                             progress=progress))
                if field['meta']['event']!=event:
                    raise ValueError('Choose the matching opponent event.')
                templates,key = publish_field(path,field,course,refs,self.stop_download,self.service.closed)
                prepared = PreparedField.prepare(key,field,templates)
            except InterruptedError:
                raise ValueError('Download stopped.') from None
            except INVALID as exc:
                if document is not None:
                    raise ValueError('Choose matching event pages and a complete snapshot.') from exc
                raise ValueError('Could not update teams from \x48akuraku.') from exc
        self.course,self.event,self.track = course,event,track
        self.time_trial = solo
        self.schedule,self.tracks,self.category,self.league = schedule,refs.course_data,category,league
        self.metadata,self.definitions = current,refs.skill_data
        self.shop,self.umas = original,umas
        self.field,self.templates = field,prepared.templates if prepared else None
        if use_field and not waiting:
            self.prepared_field = prepared
        guests = []
        self.guest_teams = {}
        def register(guest,slot):
            i = guest['team']
            key = guest['key']
            if key not in self.umas:
                self.umas[key] = field['teams'][i][slot]
                self.guest_teams[key] = i
                guests.append(guest)
        def restore(keys):
            if field and isinstance(keys,list):
                for name in keys[:2]:
                    if isinstance(name,str) and name not in self.umas:
                        location = advisor_guests.locate(field,name)
                        if location:
                            register(advisor_guests.describe(field,*location),location[1])
        if field:
            # Bootstrap auto-fill with a stratified sample. The random
            # picker searches every team locally, including unsampled ranks.
            for guest,slot in prepared.guests:
                register(guest,slot)
            restore(request.get('allies'))
            restore(self.status.get('params',{}).get('allies'))
        self.career = dict(career,aptitudes=master.get('localCatalog',{}).get('aptitudes',{}))
        self.bundle = bundle
        self.catalog = fingerprint([runtime.skill_catalog,{k:v for k,v in advisor_reference().items() if k not in ('display','conditions','trials')}])
        preview = None
        if event=='custom':
            preview = field_preview(track,self.career['aptitudes'])
            # New outfits can change the prior, even when no skill changed.
            self.catalog = fingerprint([self.catalog,preview])
        if schedule:
            self.catalog = fingerprint([self.catalog,schedule,'trials-v4'])
        active = self.status['phase']=='running'
        if not active:
            self.status = dict(phase='idle')
        meta = self.field['meta'] if self.field else {}
        selection = None
        if not active and shop:
            try:
                saved = self.recent.get(comparison_key(shop['key'],request.get('goal'),kind))
                if not saved and not linked(self.last) and self.last.is_file() and self.last.stat().st_size<500_000:
                    saved = json.loads(self.last.read_bytes())
                saved = matched_comparison(saved,self.cache,original)
                if saved:
                    params = saved['params']
                    if solo:
                        time_trial.stress_level(params.get('stress',0))
                    restore(params.get('allies'))
                    same_setup = (params['course']==course and params['event']==event and
                                  params.get('category')==category and (params['goal']=='loh')==league and
                                  (params['goal']=='time')==solo)
                    comparison_current = (same_setup and (kind!='custom' or params.get('soloModel')==time_trial.custom.VERSION)
                               and params['engine']==bundle['artifact_sha256'] and
                               params['catalog']==self.catalog and params['field']==meta.get('digest') and
                               params['snapshot']==meta.get('snapshot') and params['source']==meta.get('source') and
                               all(k in self.umas for k in params['allies'] if k) and
                               ally_slots(params['allies'],params['goal'],self.umas)==params['allies'])
                    if comparison_current:
                        self.remember(saved)
                        self.status = saved
                    elif shop.get('career') and (same_setup or (
                            kind in ('trials','custom') and params.get('kind')==kind and
                            params.get('category')==category and params['course']==course)):
                        # Old local-mode saves referenced CM data. Keep only valid
                        # purchases, never the old win rates or guest runners.
                        adjusted = self.configured(shop['key'],params.get('edits',{}),params.get('keepGold',[]),params.get('mood',5))
                        selection = saved_selection(params,adjusted,self.umas)
            except INVALID:
                pass
        pool = prepared.pool if prepared else None
        catalog = getattr(getattr(self.service,'simulation',None),'skill_catalog',None)
        issues = catalog.issues_for(bundle.get('skillCatalog')) if catalog else {}
        compatibility['status'] = skill_availability(
            compatibility['unsupported'], refs.skill_data, current, issues)
        if pool:
            # Describe the download with today's engine, without rewriting the
            # saved snapshot or counting each shared skill as a separate team.
            missing = advisor_field.missing_skills(meta)
            pool = dict(pool,missing=missing,skillStatus=skill_availability(
                missing,refs.skill_data,current,issues))
        usage = {}
        if field and shop and shop['options']:
            same = [p['uma'] for team in field['teams'] for p in team
                    if p['uma']['cardId']==shop['focal']['uma']['cardId']]
            counts = Counter(i for u in same for i in {s['id'] for s in u['skills']})
            usage = {str(e['id']):dict(total=len(same),gold=counts[e['gold']],evolved=counts[e['id']])
                     for e in shop['options']}
        events = [dict(key=event,courseId=advisor_field.SOURCES[event][1],
                       name=advisor_field.SOURCES[event][2],cached=bool(field))] if use_field else []
        if shop and event!='trials' and not league:
            shop['sameBoosts'] = same_boosts(shop,self.career,self.metadata,self.definitions,self.track)
        return dict(shop=shop,selection=selection,packPreview=preview,incomplete=not shop and bool(latest_open(self.cache,True)),
                    event=event,evolutionUsage=usage,guests=guests,trials=advisor_reference()['trials'],events=events,compatible=compatibility,roster=roster,rosterAt=snapshot.get('capturedAt'),pool=pool,status=self.status,
                    engine=bundle['artifact_sha256'][:12])

    @staticmethod
    def speed_key(engine,goal,course,category):
        # Never learn another event's speed when the user changes tabs or
        # loads a different course during an in-flight comparison.
        return (engine,goal,course['courseId'],category)

    def search_rate(self,goal):
        key = self.speed_key(self.bundle['artifact_sha256'],goal,self.course,self.category)
        return self.search_rates.get(key)

    def purchase_space(self,shop,locked,excluded,body):
        if getattr(self,'event',None)!='custom':
            return design.describe(shop,locked,excluded)
        mood = body.get('mood',5)
        if type(mood)!=int or mood not in range(1,6):
            raise ValueError('Invalid mood.')
        params = dict(course=self.course,locked=locked,excluded=excluded,optimize=True,mood=mood,
                      stress=time_trial.stress_level(body.get('stress',0)),pack=body.get('pack','mixed'),strength=body.get('strength','typical'),
                      fieldSize=body.get('fieldSize',9),allyCount=body.get('allyCount'),lineup=body.get('lineup'))
        return time_trial.custom.Purchases(self.track,shop,self.career,self.metadata,params).describe()

    def dispatch(self,path,body):
        if path=='simulator-preload':
            # Loading local data never owns the Advisor selection mutex.
            from sandbox_opponents import preload
            return preload(self,body.get('events'))
        if path=='resume':
            if self.status.get('phase')=='running' or (body.get('sourceMode')=='custom' and
                    self.status.get('phase')=='complete' and self.status['params'].get('sandbox')):
                return self.status['params']
            if not linked(self.cache) and not linked(self.last) and self.last.is_file() and self.last.stat().st_size<500_000:
                try:
                    saved = json.loads(self.last.read_bytes())
                    p = saved['params']
                    if p['version']==VERSION and saved['identity']==fingerprint([p,saved['rows'],saved.get('scores',{})]):
                        return dict(sandbox=bool(p.get('sandbox')),pack=p.get('pack','mixed'),risk=p.get('risk','balanced'),strength=p.get('strength','typical'),lineup=p.get('lineup'),fieldSize=p.get('fieldSize',9),allyCount=p.get('allyCount'),debuffers=p.get('debuffers'),stress=time_trial.stress_level(p.get('stress',0)),course=conditions(p['course']),event=p['event'],goal=p['goal'],role=p.get('role','ace'),auto=p.get('auto',True),kind=p.get('kind'),preset=p.get('preset'),category=p.get('category'))
                except INVALID:
                    pass
            return {}
        if path=='download':
            # Polling and cancellation must work while the refresh owns the
            # Advisor mutex, including the manifest and first page request.
            with self.download_lock:
                if not self.download or self.download['id']!=body.get('id'):
                    return {}
                if body.get('stop') is True:
                    self.stop_download.set()
                return dict(self.download)
        if path=='rematch-progress':
            with self.download_lock:
                progress = self.rematch_progress
                if not progress or progress['id']!=body.get('id'):
                    return {}
                if body.get('stop') is True:
                    self.stop.set()
                return progress.copy()
        if path=='status':
            return self.status
        if path=='cancel':
            self.stop.set()
            return self.status
        if not self.mutex.acquire(blocking=False):
            raise ValueError('Advisor is busy. Try again shortly.')
        try:
            if self.thread and self.thread.is_alive() and path not in ('load','preview'):
                raise ValueError('Finish or cancel the active comparison.')
            if path=='simulator-teams':
                from sandbox_opponents import browse
                return browse(self,body)
            if path=='roster':
                if not self.shop or self.shop['key']!=body.get('shop') or self.course!=body.get('course'):
                    raise ValueError('Reload the current runner before choosing a teammate.')
                snapshot = self.service.veterans.get(after=body.get('after'))
                if snapshot.get('unchanged'):
                    return {'unchanged':True}
                roster, veterans, _ = veteran_choices(snapshot,self.definitions,self.track)
                # Retain guest entries and already pinned runners for comparisons.
                self.umas.update(veterans)
                return dict(roster=roster,rosterAt=snapshot.get('capturedAt'))
            if path=='load':
                return self.load(False,request=body)
            if path in ('refresh','simulator-refresh'):
                transfer_id = body.get('id')
                if transfer_id is not None and (not isinstance(transfer_id,str) or len(transfer_id)>64):
                    raise ValueError('Invalid download identifier.')
                with self.download_lock:
                    self.stop_download.clear()
                    self.download = dict(id=transfer_id)
                try:
                    if path=='simulator-refresh':
                        from sandbox_opponents import browse
                        return browse(self,body,refresh=True)
                    return self.load(True,request=body)
                finally:
                    with self.download_lock:
                        self.download = None
            if path=='import':
                self.stop_download.clear()
                return self.load(False,body.get('document',body),body)
            if path=='search-space':
                shop = self.configured(str(body.get('shop')),body.get('edits',{}),body.get('keepGold',[]),body.get('mood',5))
                locked,excluded = body.get('locked',[]),body.get('excluded',[])
                goal = body.get('goal')
                if (goal not in ('team','solo','loh','trials','time') or
                        any(not isinstance(v,list) or len(v)>100 or not all(type(i)==int for i in v)
                            or len(v)!=len(set(v)) for v in (locked,excluded))):
                    raise ValueError('Invalid search settings.')
                constraints(shop,locked,locked,excluded)
                info = self.purchase_space(shop,locked,excluded,body)
                rate = self.search_rate(goal)
                return dict(info,rate=rate,budgets={m:design.schedule(m,30000,rate,info['eligible'])
                            for m in design.MODES if m!='custom'},minRaces=design.MIN_RACES,maxRaces=design.MAX_RACES)
            if path in ('configure','preview'):
                shop = self.configured(str(body.get('shop')),body.get('edits',{}),body.get('keepGold',[]),body.get('mood',5))
                if path=='configure':
                    if self.event!='trials' and not self.league:
                        shop['sameBoosts'] = same_boosts(shop,self.career,self.metadata,self.definitions,self.track)
                    return shop
                ids = body.get('ids')
                if not shop or not isinstance(ids,list) or len(ids)>100 or not all(type(i)==int for i in ids):
                    raise ValueError('Reload your career.')
                _,changes = evolution_plan(shop,body['ids'],self.career,self.metadata,preview=True)
                return dict(changes=changes)
            if path=='guest':
                other = body.get('other')
                if not self.shop or not isinstance(other,str):
                    raise ValueError('Reload your runner.')
                teammate = self.umas.get(other)
                result,location = advisor_guests.draw(self.field,body,self.shop['focal']['uma']['charaId'],
                    teammate['uma']['charaId'] if teammate else None,self.guest_teams.get(other))
                if location:
                    i,slot = location
                    key = result['guest']['key']
                    self.umas[key] = self.field['teams'][i][slot]
                    self.guest_teams[key] = i
                return result
            if path=='impact':
                return self.impact(body)
            if path=='rematch':
                return self.rematch(body)
            if path=='evolution':
                return self.start(body,evolution=True)
            if path=='run':
                return self.start(body)
            raise ValueError('Unknown comparison action')
        finally:
            self.mutex.release()

    def observe_rivals(self,races,teams,params,shop):
        if teams and self.field and races.can_observe:
            races.opponents = OpponentStudy(self.field,params,shop)

    def rematch(self,body):
        """Recreate the two stored finalists, leaving search and manual results intact."""
        key = body.get('id')
        labels = body.get('labels')
        if (not isinstance(key,str) or not 1<=len(key)<=64 or not isinstance(labels,list)
                or len(labels)!=2 or not all(isinstance(k,str) for k in labels) or labels[0]==labels[1]):
            raise ValueError('Choose two different builds to rematch.')
        saved = self.status
        if saved['phase'] in ('error','cancelled') and self.shop:
            saved = self.recent.get(comparison_key(self.shop['key'],'solo',None),saved)
        if saved['phase']!='complete' or saved['identity']!=body.get('identity'):
            raise ValueError('Select two current finalists.')
        p = saved['params']
        meta = self.field['meta'] if self.field else {}
        if (p.get('kind')!='cm' or p['goal'] not in ('solo','team') or not self.field
                or p['course']!=self.course or p['event']!=self.event or p['catalog']!=self.catalog
                or p['engine']!=self.bundle['artifact_sha256'] or p['field']!=meta.get('digest')
                or p['source']!=meta.get('source') or p['snapshot']!=meta.get('snapshot')
                or any(k and k not in self.umas for k in p['allies'])):
            raise ValueError('Reload the CM event before a rematch.')
        shop = self.configured(p['shop'],p['edits'],p['keepGold'],p.get('mood',5))
        variants = []
        for label in labels:
            row = next((r for r in saved['rows'] if r['label']==label),None)
            if not row or not (label=='Your plan' or label.startswith('Build ')):
                raise ValueError('Select two current finalists.')
            keep = p['keepGold'] if label=='Your plan' else p.get('searchGold',p['keepGold'])
            runner,_ = evolution_plan(shop,row['ids'],self.career,self.metadata,skip=keep)
            evolved = sorted(s['id'] for s in runner['uma']['skills'] if str(s['id']) in self.career['evolutions'])
            cost = sum(c['price'] for c in shop['choices'] if c['id'] in row['ids'])
            if evolved!=sorted(row['evolved']) or cost!=row['cost']:
                raise ValueError('The cost or evolution of this build changed. Compare it again.')
            variants.append((label,row['ids'],cost,runner))
        if inventory_key(variants[0][3])==inventory_key(variants[1][3]):
            raise ValueError('Both builds have the same effective skills.')
        mates = [self.umas[k] for k in p['allies'] if k]
        teams = opponents(self.field['teams'],p['fieldMode'],p['style'])
        teams = without_duplicates(teams,[*mates,*(v[3] for v in variants)])
        if len(teams)<32:
            raise ValueError('Too few teams for a rematch.')
        seed = 1+secrets.randbelow(2**31-2)
        partners = event_partners(teams,shop,p,mates,seed)
        n = 20000
        check = dict(p,optimize=False,rematch=True,seed=seed,n=n,raceCount=2*n,rivalRoles=meta.get('roles') is True)
        _,runtime = self.service.sandbox.installed(self.bundle)
        refs = self.templates.refs if self.templates else references(runtime)
        self.stop.clear()
        done = 0
        def advance():
            nonlocal done
            if self.stop.is_set() or self.service.closed.is_set():
                raise InterruptedError()
            done += 1
            if not done%256:
                with self.download_lock:
                    self.rematch_progress['done'] = done
        races = Races(replace(runtime,cancel_event=self.stop),refs,check,{},metric,advance,self.templates,
                      tier_metadata=self.metadata)
        try:
            with self.download_lock:
                self.rematch_progress = dict(id=key,done=0,total=2*n)
            return rematch(races,variants,check,teams,partners,n)
        except (InterruptedError,_WorkerFailure) as exc:
            if isinstance(exc,_WorkerFailure) and exc.code!='CANCELLED':
                raise
            raise ValueError('Rematch stopped.') from None
        finally:
            with self.download_lock:
                self.rematch_progress = None
            races.close()

    def impact(self,body):
        # Keep the finished search available throughout this optional check.
        # Only a result from the currently loaded shop can be re-evaluated.
        saved = self.status
        custom = getattr(self,'time_trial',False) and getattr(self,'event',None)=='custom'
        if getattr(self,'time_trial',False) and not custom:
            raise ValueError('Use the time trial results for activation data.')
        if saved['phase'] in ('error','cancelled') and self.shop:
            saved = self.recent.get(comparison_key(self.shop['key'],'trials' if self.category else 'solo',
                                                    'custom' if custom else None),saved)
        ids = body.get('ids')
        row = next((r for r in saved.get('rows',[]) if r['ids']==ids
                    and r['label']==body.get('label',r['label']) and r['label']!='Recorded'),None)
        if (saved['phase']!='complete' or saved['identity']!=body.get('identity')
                or not isinstance(ids,list) or not ids or len(ids)>100 or not all(type(i)==int for i in ids)
                or not row):
            raise ValueError('Select a current build to check.')
        budget = body.get('budget',4096)
        n = impact_sample_size(len(ids),budget)
        if ('pair' in body or 'swap' in body) and not custom:
            raise ValueError('Choose a custom race for a combination check.')
        if 'swap' in body and 'pair' in body:
            raise ValueError('Choose one type of skill comparison.')
        params = dict(saved['params'],seed=1+secrets.randbelow(2**31-2))
        keep = params.get('keepGold',[])
        if row['label'].startswith('Build '):
            keep = params.get('searchGold',keep)
            if custom and params.get('pilotRules'):
                params.update(params['pilotRules'])
        shop = self.configured(params['shop'],params['edits'],keep,params.get('mood',5))
        if custom:
            if params.get('kind')!='custom' or params.get('course')!=self.course:
                raise ValueError('Reload the custom race before testing this purchase.')
            _,runtime = self.service.sandbox.installed(self.bundle)
            self.stop.clear()
            sim = time_trial.Trials(replace(runtime,cancel_event=self.stop),references(runtime),params,lambda _:None)
            try:
                if 'swap' in body:
                    return time_trial.evidence.replacement(sim,shop,self.career,self.metadata,params,ids,body['swap'],budget//2)
                if 'pair' in body:
                    arms = time_trial.evidence.combinations_count(body['pair'])
                    return time_trial.evidence.pair(sim,shop,self.career,self.metadata,ids,body['pair'],budget//arms,params)
                return time_trial.evidence.check(sim,shop,self.career,self.metadata,params,ids,n)
            finally:
                sim.close()
        mates = [self.umas[k] for k in params['allies'] if k]
        teams = opponents(self.field['teams'] if self.field else [],params['fieldMode'],params['style'])
        teams = without_duplicates(teams,mates+[evolution_plan(shop,ids,self.career,self.metadata)[0]])
        partners = event_partners(teams,shop,params,mates,params['seed'])
        _,runtime = self.service.sandbox.installed(self.bundle)
        refs = self.templates.refs if self.templates else references(runtime)
        trials = params['goal']=='trials'
        rates = fixed_rates(shop,refs.skill_data,self.schedule,self.tracks) if trials else {}
        npcs = practice_npcs(self.track,refs.skill_data,11-len(mates)-(3 if teams else 0)) if trials or self.league else []
        self.stop.clear()
        check = dict(params,optimize=False,raceCount=(len(ids)+1)*n)
        races = Races(replace(runtime,cancel_event=self.stop),refs,check,rates,metric,lambda:None,self.templates,
                      tier_metadata=self.metadata)
        try:
            self.observe_rivals(races,teams,params,shop)
            result = explain_list(races,shop,self.career,self.metadata,params,teams,partners,npcs,self.schedule,ids,budget)
            if races.opponents:
                result['opponents'] = races.opponents.report(check['raceCount'])
            return result
        finally:
            races.close()

    def start(self,body,evolution=False):
        started = time.monotonic()
        n = body.get('n')
        trial_mode = body.get('goal')=='trials'
        meta = self.field['meta'] if self.field else {}
        solo = body.get('goal')=='time'
        if trial_mode and (self.field or body.get('role','ace')!='ace' or body.get('kind') not in (None,'trials') or not n):
            raise ValueError('Team Trials uses the points objective and local runners.')
        if (body.get('kind')=='custom')!=(getattr(self,'event',None)=='custom') or (body.get('kind')=='custom' and not solo):
            raise ValueError('Custom races use solo time trials.')
        if solo!=getattr(self,'time_trial',False) or (solo and (evolution or body.get('kind') not in ('custom','cm')
                or body.get('randomMood') or body.get('allies')!=[] or n==0 or body.get('role','ace')!='ace')):
            raise ValueError('Reload the time trial and select a fixed mood.')
        if ((not self.field and not trial_mode and not solo) or type(n)!=int or (n!=0 and n not in COMPARISON_SIZES)
            or body.get('course',self.course)!=self.course or body.get('event',self.event)!=self.event
            or trial_mode!=bool(self.category) or body.get('category')!=self.category
            or (body.get('goal')=='loh')!=self.league
            or body.get('field',meta.get('digest'))!=meta.get('digest')):
            raise ValueError('Reload the career and choose a compatible dataset.')
        edits = body.get('edits',{})
        shop = self.configured(str(body.get('shop')),edits,body.get('keepGold',[]),body.get('mood',5))
        allies = ally_slots(body.get('allies',[]),body.get('goal','team'),self.umas)
        preferences = body.get('acePreferences')
        if preferences is not None and (not isinstance(preferences,list) or len(preferences)!=2 or
                any(v not in ('auto',None) and (type(v)!=int or not 0<=v<=6) for v in preferences)):
            raise ValueError('Invalid ace preference.')
        guest_teams = [self.guest_teams[k] for k in allies if k in self.guest_teams]
        if len(set(guest_teams))!=len(guest_teams):
            raise ValueError('Choose guests from different teams.')
        mates = [self.umas[k] for k in allies if k]
        if len({v['uma']['charaId'] for v in [shop['focal'],*mates]})!=len(mates)+1:
            raise ValueError('Select three different characters.')
        ids = body.get('ids')
        locked = body.get('locked',[])
        omitted = body.get('excluded',[])
        for values in (ids,locked,omitted):
            if (not isinstance(values,list) or len(values)>100 or not all(type(i)==int for i in values)
                    or len(set(values))!=len(values)):
                raise ValueError('Invalid skill choices.')
        constraints(shop,ids,locked,omitted)
        if any(c['id'] in ids and c['conflict']=='Unsupported' for c in shop['choices']):
            raise ValueError('Remove unsupported skills before comparing.')
        mode = body.get('fieldMode','mixed')
        goal = body.get('goal','team')
        role = body.get('role','ace')
        budget = design.validate_budget(body.get('budget',3000))
        mood = body.get('mood',5)
        search = not evolution and body.get('optimize') is True
        if (role not in ('ace','debuffer') or mode not in ('mixed','strong','reserve') or goal not in ('solo','team','loh','trials','time')
            or type(mood)!=int or mood not in range(1,6)):
            raise ValueError('Invalid optimization settings.')
        search_mode = body.get('searchMode','fixed')
        if search:
            info = self.purchase_space(shop,locked,omitted,body)
            rate = self.search_rate(goal)
            budget = design.schedule(search_mode,budget,rate,info['eligible'])
            if search_mode=='exhaustive' and int(info['legal'])>design.LIMIT:
                raise ValueError('Too many purchases for exhaustive search. Lock or exclude more skills.')
        seed = 1+secrets.randbelow(2**31-2)
        style = body.get('style',0)
        teams = opponents(self.field['teams'] if self.field else [],mode,style)
        kind,preset = body.get('kind'),body.get('preset','')
        if kind not in (None,'cm','loh','trials','custom') or not isinstance(preset,str) or len(preset)>80:
            raise ValueError('Choose a race mode.')
        random_mood = body.get('randomMood') is True
        if kind in ('cm','loh') or trial_mode:
            mood,random_mood = 5,kind!='cm'
        if trial_mode or solo:
            style,mode = 0,'mixed'
            if solo:
                preferences = None
        params = dict(version=VERSION,practice=shop.get('practice'),category=self.category,fieldMode=mode,randomMood=random_mood,mood=mood,
            shop=shop['key'],allies=allies,acePreferences=preferences,n=n,ids=ids,goal=goal,role=role,budget=budget,optimize=search,
            event=self.event,snapshot=meta.get('snapshot'),source=meta.get('source'),engine=self.bundle['artifact_sha256'],
            edits=edits,keepGold=shop['keepGold'],locked=locked,excluded=omitted,style=style,auto=body.get('auto') is True,kind=kind,preset=preset,
            field=meta.get('digest'),seed=seed,catalog=self.catalog,course=self.course)
        if shop.get('sandbox'):
            params['sandbox'] = True
        if solo:
            params['stress'] = time_trial.stress_level(body.get('stress',0))
            if kind=='custom':
                params.update(pack=body.get('pack','mixed'),risk=body.get('risk','balanced'),strength=body.get('strength','typical'),lineup=body.get('lineup'),
                              fieldSize=body.get('fieldSize',9),allyCount=body.get('allyCount'),debuffers=body.get('debuffers'))
                time_trial.custom.settings(params)
        if search:
            params['searchMode'] = search_mode
        points = goal in ('trials','loh')
        if evolution:
            sid = body.get('evolution')
            count = body.get('pairs')
            if type(sid)!=int or type(count)!=int or count not in (0,512,2048,4096,8192,16384):
                raise ValueError('Choose an evolution and a supported sample size.')
            ordinary,evolved = evolution_variants(shop,ids,self.career,self.metadata,sid)
            teams = without_duplicates(teams,[*mates,ordinary,evolved])
            if not trial_mode and len(teams)<2:
                raise ValueError('Broaden the opponent filters.')
            if count==0:
                if not teams:
                    raise ValueError('Choose a fixed sample size for local races.')
                count = full_field_size(len(teams),points)
            _,runtime = self.service.sandbox.installed(self.bundle)
            refs = self.templates.refs if self.templates else references(runtime)
            rates = fixed_rates(shop,refs.skill_data,self.schedule,self.tracks) if trial_mode else {}
            npcs = practice_npcs(self.track,refs.skill_data,11-len(mates)-(3 if teams else 0)) if trial_mode or self.league else []
            self.stop.clear()
            partners = event_partners(teams,shop,params,mates,seed)
            test_params = dict(params,optimize=False,raceCount=2*count)
            races = Races(replace(runtime,cancel_event=self.stop),refs,test_params,rates,metric,lambda:None,self.templates,
                          tier_metadata=self.metadata)
            try:
                self.observe_rivals(races,teams,params,shop)
                result = compare_evolution(races,params,teams,partners,npcs,self.schedule,ordinary,evolved,count)
                if races.opponents:
                    result['opponents'] = races.opponents.report(2*count)
                return result
            finally:
                races.close()
        variants,scores = comparison_variants(shop,self.career,self.metadata,params,
            self.recent.get(comparison_key(shop['key'],goal,kind)),body.get('compareWith'))
        if shop.get('evolving'):
            raise ValueError('No SP remaining. Review eligible evolutions.')
        if not search and len(variants)<2 and not ((solo or shop.get('sandbox')) and any(v[0]!='Keep SP' for v in variants)):
            raise ValueError('Pick a skill or choose Optimize.')
        teams = without_duplicates(teams,[*mates,*(v[3] for v in variants)])
        if n==0 and not search:
            # Resolve only after excluding guest owners and exact clones.
            n = full_field_size(len(teams),points)
            params.update(n=n,fullField=True)
        if len(teams)<32 and not solo and not trial_mode:
            raise ValueError('Too few teams. Broaden the opponent filters.')
        _,runtime = self.service.sandbox.installed(self.bundle)
        self.stop.clear()
        size = len(variants)
        if solo and not search:
            size = sum(v[0]!='Keep SP' for v in variants)*(2 if params['stress'] else 1)
        self.status = dict(phase='running',done=0,total=budget if search else n*size,params=params)
        self.thread = threading.Thread(target=self.run,args=(replace(runtime,cancel_event=self.stop),teams,variants,
            mates,params,shop,self.career,self.metadata,self.track,self.schedule,scores,self.templates,started,self.field),daemon=True,name='advisor')
        self.thread.start()
        return self.status

    def run(self,runtime,teams,variants,mates,params,shop,career,metadata,track,schedule,scores,templates=None,started=None,field=None):
        races = None
        try:
            if started is None:
                started = time.monotonic()
            refs = templates.refs if templates else references(runtime)
            rates = fixed_rates(shop,refs.skill_data,schedule,refs.course_data) if params['goal']=='trials' else {}
            done = 0
            def update():
                nonlocal done
                if self.stop.is_set() or self.service.closed.is_set():
                    raise InterruptedError()
                done += 1
                if done%128==0:
                    self.status = dict(self.status,done=done)
            def progress(stage,count,training,scored=0,total=None,plans=None):
                if plans:
                    self.status = dict(self.status,preliminary=plans)
                self.status = dict(self.status,done=done,stage=stage,scored=scored,count=count,training=training,
                                   total=total or params['budget'])
            speed_key = self.speed_key(params['engine'],params['goal'],params['course'],params.get('category'))
            if params['goal']=='time':
                def advance(count):
                    nonlocal done
                    if self.stop.is_set() or self.service.closed.is_set():
                        raise InterruptedError()
                    done = count
                    self.status = dict(self.status,done=done)
                def stage(label,total=None):
                    self.status = dict(self.status,stage=label,total=total or params['budget'])
                races = time_trial.Trials(runtime,refs,params,advance)
                rows,scores = time_trial.evaluate(races,shop,career,metadata,params,variants,scores,stage)
                execution,hint,recovered = dict(reference=done-races.native,cpu=races.native),None,False
            else:
                batch_params = dict(params,raceCount=params['n']*len(variants)) if not params['optimize'] else params
                races = Races(runtime,refs,batch_params,rates,metric,update,templates,tier_metadata=metadata)
                if teams and field and params.get('kind')=='cm':
                    params['rivalRoles'] = field['meta'].get('roles') is True
                if teams and field and races.can_observe:
                    races.opponents = OpponentStudy(field,params,shop)
                races.host_hint = self.host_hints.get(speed_key)
                def recover():
                    self.status = dict(self.status,recovered=True)
                races.on_recovery = recover
                npcs = practice_npcs(track,refs.skill_data,11-len(mates)-(3 if teams else 0)) if params['goal'] in ('loh','trials') else []
                n = params['n']
                if params['optimize']:
                    variants,outcomes,scores,n = optimize(races,shop,career,metadata,params,teams,mates,npcs,progress,schedule,rates,collect=Comparison)
                else:
                    rng = random.Random(params['seed'])
                    pool = matched_pool(teams,n,bool(npcs),rng)
                    partners = event_partners(teams,shop,params,mates,params['seed'])
                    if teams:
                        params['coverage'] = dict(eligible=len(teams),training=0,finalists=min(len(teams),len(pool)))
                    if schedule:
                        schedule = rng.sample(schedule,len(schedule))
                    contenders = [v[3] for v in variants]
                    if getattr(races,'aligned',False):
                        contenders = races.matched(contenders)
                        params['matchedComparison'] = '_rolls' in contenders[0]
                    tasks,fields = [],[]
                    for idx in range(n):
                        rivals = pool[idx:idx+1] if npcs else pool[2*idx:2*idx+2]
                        lineup = draw_lineup(rng,rivals,partners,npcs,schedule,idx)
                        fields.append(lineup)
                        tasks.extend((runner,*lineup) for runner in contenders)
                    outcomes = Comparison(variants,n,params['goal'])
                    outcomes.watch(races,variants,params)
                    outcomes.add(races.batch(tasks),n,fields=fields,roles=params.get('rivalRoles',False))
                if self.stop.is_set():
                    raise InterruptedError()
                hint = races.host_hint
                recovered = races.recovering
                execution = races.counts.copy() if races.accelerate else dict(reference=done)
                if done!=self.status['total'] or sum(execution.values())!=done:
                    raise ValueError('Incomplete simulation results.')
                if races.opponents:
                    params['opponents'] = races.opponents.report(done)
                    if 'originalLearning' in params:
                        params['opponents'].update(params.pop('originalLearning'))
                races.close()
                races = None
                rows = outcomes.finish()
                if params['optimize'] and params['goal']=='solo' and params.get('role','ace')=='ace':
                    alternative = close_runner_alternative(rows)
                    if alternative:
                        params['search']['closeRunner'] = alternative
                screening = params.get('search',{}).get('screening')
                for i,row in enumerate(rows):
                    if screening is not None and i in outcomes.finalists:
                        row['screenRaces'] = screening.get(inventory_key(variants[i][3]),0)
                    if outcomes.changes and i in outcomes.finalists:
                        row['against'] = outcomes.comparisons(i)
                    row['evolved'] = [s['id'] for s in variants[i][3]['uma']['skills'] if str(s['id']) in career['evolutions']]
                    fixed = iter(mates)
                    row['lineup'] = [strategy(variants[i][3])]+[strategy(next(fixed)) if key else 0 for key in params['allies']]
                    if params['goal']=='trials':
                        skills = variants[i][3]['uma']['skills']
                        row['expectedActivations'] = sum(rates.get(s['id'],row['activations'].get(str(s['id']),0)/n) for s in skills)
                        row['rates'] = {str(s['id']):rates.get(s['id'],row['activations'].get(str(s['id']),0)/n) for s in skills}
                        row['maximum'] = sum(award(s,refs.skill_data) for s in skills)
            scores = {str(k):v for k,v in scores.items()}
            complete = dict(recovered=recovered,execution=execution,phase='complete',params=params,rows=rows,scores=scores,done=done,
                            identity=fingerprint([params,rows,scores]),seconds=round(time.monotonic()-started,2))
            if self.stop.is_set():
                raise InterruptedError()
            if not recovered and hint is not None and execution.get('gpu'):
                self.host_hints[speed_key] = hint
            if params['optimize'] and complete['seconds']>0 and not recovered:
                key = speed_key
                rate = done/complete['seconds']
                # Respond immediately to contention. Step up gradually to
                # avoid oscillating between expensive budget tiers.
                self.search_rates[key] = min(rate,.6*rate+.4*self.search_rates.get(key,rate))
            if not params.get('sandbox'):
                atomic_json(self.last,complete)
            self.remember(complete)
            self.status = complete
        except Exception as exc:
            if self.stop.is_set() or isinstance(exc,InterruptedError):
                self.status = dict(phase='cancelled')
                return
            self.status = dict(phase='error',message=str(exc)[:180] if isinstance(exc,ValueError)
                               else 'The local simulator stopped. No partial comparison was saved.')
        finally:
            if races:
                races.close()
