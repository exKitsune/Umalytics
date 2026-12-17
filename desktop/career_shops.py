'''Recover priced, final-turn career receipts without retaining raw responses.'''
from collections import defaultdict
from hashlib import sha256
import json
import re
import sys
from sandbox_inputs import build, integer
from pathlib import Path
from functools import lru_cache

if not getattr(sys,'frozen',False):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts/proxy'))
from career_projection import HISTORY, LOAD, SHOP, read_shop
from storage import linked


@lru_cache(maxsize=1)
def advisor_reference():
    root = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parents[1]))
    return json.loads((root/'src/data/advisor-reference.json').read_bytes())


STATS = ('speed', 'stamina', 'power', 'guts', 'wisdom')
STYLES = ('nige', 'senko', 'sashi', 'oikomi')
HINTS = (0, 10, 20, 30, 35, 40)
VENUS = '/\x75mamusume/single_mode_venus/'
FREE = '/\x75mamusume/single_mode_free/'
AUTO = '/\x75mamusume/idle_single_mode/end'
FINISH = (VENUS+'finish',FREE+'finish')
GAIN = (VENUS+'gain_skills',FREE+'gain_skills')
BOUNDARIES = (*FINISH,VENUS+'start',FREE+'start',VENUS+'factor_select',FREE+'factor_select')
FILE = re.compile(r'\d{8}T\d{6}-[0-9a-f]{8}\.json')
INVALID = (ValueError, TypeError, KeyError, IndexError, AttributeError, OSError, RecursionError)


def fingerprint(obj):
    return sha256(json.dumps(obj, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def runner(card, stats, skills, style, grades, fans, wins):
    if len(grades) != 3 or any(g not in tuple('GFEDCBAS') for g in grades):
        raise ValueError('Missing aptitude')
    integer(style, 'Strategy', 1, 5)
    if style == 5 and not any(s['id'] == 202051 for s in skills):
        raise ValueError('Missing Runaway')
    if not skills or len(stats) != 5:
        raise ValueError('Incomplete build')
    uma = build(dict(id='runner', name=str(card), charaId=card // 100, cardId=card,
                     stats=dict(zip(STATS, stats)), skills=skills, fans=fans, careerWins=wins))
    return dict(uma=uma, strategy=1 if style == 5 else style, distance=grades[0],
                surface=grades[1], strategyAptitude=grades[2])


def veteran(row):
    style = integer(row['running_style'], 'Strategy', 1, 4)
    grades = [row['proper_distance_middle'], row['proper_ground_turf'],
              row['proper_running_style_' + STYLES[style - 1]]]
    participant = runner(row['card_id'], [row[k] for k in ('speed','stamina','power','guts','wiz')],
                  [dict(id=s['skill_id'], level=s['level']) for s in row['skill_array']], style,
                  ['GFEDCBAS'[integer(v,'Aptitude',1,8)-1] for v in grades], row['fans'], row['wins'])


    keys = ['ground_turf','ground_dirt','distance_short','distance_mile','distance_middle','distance_long',
            *['running_style_'+key for key in STYLES]]
    if all('proper_'+k in row for k in keys):
        participant['uma']['aptitudes'] = dict(zip(('turf','dirt','short','mile','middle','long','front','pace','late','end'),
            ('GFEDCBAS'[integer(row['proper_'+k],'Aptitude',1,8)-1] for k in keys)))
        participant['aptitudeOverrides'] = {}
    return participant


def price(before, after, career, *, preview=False):
    '''Price each selectable endpoint incl. prerequisites above the highest owned tier.'''
    evo = career['evolutions']
    def paid(row):
        return {evo.get(str(s['skill_id']), {}).get('gold',s['skill_id']) for s in row['skill_array']}
    owned = paid(before)
    learned = paid(after) - owned
    if any(str(i) not in career['skills'] or career['skills'][str(i)]['rarity'] not in (1,2) for i in learned):
        raise ValueError('Unknown new skill')
    hints = {(s['group_id'],s['rarity']):integer(s['level'],'Hint',0,5) for s in before['skill_tips_array']}
    native = native_skills(career,before.get('card_id'),before.get('talent_level',0))
    for i in native:
        skill = career['skills'].get(str(i))
        if skill:
            hints.setdefault((skill['group'],skill['rarity']),0)
    # A gold offer makes its unowned prerequisites available at their own hint levels.
    for group,rarity in list(hints):
        if rarity==2:
            hints.setdefault((group,1),0)
    fast = 7 in before['chara_effect_id_array']
    choices = offered_tiers(career,owned,hints,fast,native,learned)
    picked = [c for c in choices if c['recorded']]
    # A level change to an unpriced native unique is harmless. Unknown paid tiers are not.
    if len(picked)!=len(learned) or sum(c['price'] for c in picked) != before['skill_point']-after['skill_point'] or (not picked and not preview):
        raise ValueError('Receipt does not reconcile')
    return choices,fast


def native_skills(career, card, rank):
    offers = career.get('outfitSkills',{}).get(str(card))
    if offers is None:
        offers = advisor_reference()['offers'].get(str(card),[])
    return {i for i,level in offers if level<=rank}


def offered_tiers(career,owned,hints,fast,native,learned):
    tiers = defaultdict(list)
    for sid,s in career['skills'].items():
        if s['rarity'] in (1,2) and s['cost'] is not None and s['order'] > 0:
            tiers[s['group']].append((s['order'],int(sid),s))
    choices = []
    for group,rows in tiers.items():
        floor = max((o for o,i,_ in rows if i in owned), default=0)
        if len({o for o,_,_ in rows}) != len(rows):
            continue
        cost = base = 0
        for order,i,s in sorted(rows):
            if order <= floor:
                continue
            key = (group,s['rarity'])
            hint = hints.get(key,0)
            base += s['cost']
            cost += s['cost'] * (100 - HINTS[hint] - 10 * fast) // 100
            if key in hints or i in learned:
                choices.append(dict(id=i,group=group,price=cost,base=base,hint=hint,gold=s['rarity']==2,native=i in native,
                                    recorded=i in learned))
    return choices


# A synthetic shop is separate from any captured receipt. Keep this list
# independent of the selected event so changing courses preserves the basket.
PRACTICE_OFFERS = (200012,200172,200331,200332,200351,200352,200361,200362,200431,
                   200432,200462,200492,200512,201591,201651,201661,210281)
STYLE_OFFERS = ((201242,201252,201271),(201312,201322),(201382,201392),(201452,201462))


def practice_shop(key, row, career):
    focal = veteran(row)
    uma = focal['uma']
    skills, rules = career['skills'],career['evolutions']
    original = {s['id'] for s in uma['skills']}
    def purchasable(i):
        skill = skills.get(str(i),{})
        return skill.get('rarity') in (1,2) and skill.get('cost') is not None
    base = {rules.get(str(i),{}).get('gold',i) for i in original}
    owned = {i for i in base if not purchasable(i)}
    uma['skills'] = [s for s in uma['skills'] if s['id'] in owned]
    if not uma['skills']:
        raise ValueError('Choose a veteran with a native unique.')
    bands = ('distance_short','distance_mile','distance_middle','distance_long')
    distance = max(range(4),key=lambda i:row.get('proper_'+bands[i],0))
    extra = set(PRACTICE_OFFERS+STYLE_OFFERS[focal['strategy']-1])
    extra.add((200962,201032,201102,201172)[distance])
    offers = (base-owned) | {i for i in extra if purchasable(i)}
    hints = {(skills[str(i)]['group'],skills[str(i)]['rarity']):0 for i in offers}
    choices = [dict(c,evo=None,extra=c['id'] not in base)
               for c in offered_tiers(career,owned,hints,False,set(),set()) if c['id'] in offers]
    if not (base-owned)<={c['id'] for c in choices}:
        raise ValueError('This veteran has an unpriced purchase.')
    counters = []
    # The roster proves a completed evolution, but not which event or race
    # was used. Give credit to a completed non-purchase group as a whole.
    # Always re-evaluate stat thresholds and skill counts on each build.
    descriptions = advisor_reference()['descriptions']
    proven = []
    for sid,rule in rules.items():
        if rule['card']!=uma['cardId']:
            continue
        for group in rule['groups']:
            if int(sid) in original and all(not descriptions.get(str(i),'').startswith(('Obtain ','Attain ')) for i in group):
                proven.append(group)
                continue
            for i in group:
                text = descriptions.get(str(i),'')
                current = 0
                stat = re.fullmatch(r'Attain at least ([0-9,]+) (Speed|Stamina|Power|Guts|Wit)',text)
                if stat:
                    total = int(stat[1].replace(',',''))
                    current = uma['stats'][{'Wit':'wisdom'}.get(stat[2],stat[2].lower())]
                elif text=='Obtain the skill "Runaway"':
                    total = 1
                elif count:=re.match(r'Obtain at least ([0-9]+) ',text):
                    total = int(count[1])
                else:
                    continue
                counters.append(dict(condition_id=i,total_count=total,current_count=current))
    shop = dict(practice=key,pending=True,budget=3200,fast=False,rank=row.get('talent_level'),
                choices=choices,owned=sorted(owned),focal=focal,counters=counters,proven=proven,progress=[])
    return dict(shop,key=fingerprint(shop)[:24])


def eligibility(sid, snapshot, career):
    rule = career['evolutions'].get(str(sid))
    if not rule or rule['card']!=snapshot.get('card_id'):
        return None
    progress = {q['condition_id']:q['current_count']>=q['total_count']
                for q in snapshot.get('skill_upgrade_info_array',[]) if q.get('total_count',0)>0}
    rank = snapshot.get('talent_level')
    if rank is None or not rule['groups']:
        return None
    if rank<rule['rank']:
        return False
    unknown = False
    for group in rule['groups']:
        if group not in snapshot.get('proven',()) and not any(progress.get(i) for i in group):
            if all(i in progress for i in group):
                return False
            unknown = True
    return None if unknown else True


def receipt(t,before,after,final,career):
    choices,fast = price(before,after,career)
    focal = veteran(final)
    evo = career['evolutions']
    observed = {evo[str(s['id'])]['gold']:s['id'] for s in focal['uma']['skills'] if str(s['id']) in evo}
    progress = [dict(id=i,gold=gold,met=eligibility(i,after,career)) for gold,i in observed.items()]
    for c in choices:
        c['evo'] = observed.get(c['id'])
    shop = dict(at=t['at'],focal=focal,budget=before['skill_point'],fast=fast,choices=choices,progress=progress,
                counters=before.get('skill_upgrade_info_array',[]),rank=before.get('talent_level'),scenario=before.get('scenario_id'),
                owned=[s['skill_id'] for s in before['skill_array']])
    return dict(shop, key=fingerprint(shop)[:24])


def checkout_plan(shop, career):
    """Validate immutable inputs once and retain the original order of receipt skills."""
    focal = shop['focal']
    uma = build(focal['uma'])
    skills = career['skills']

    def group(sid):
        gold = career['evolutions'].get(str(sid), {}).get('gold', sid)
        return skills.get(str(gold), {}).get('group')

    replaces = {c['group'] for c in shop['choices'] if c['recorded']}
    old = {group(i): integer(i, 'Skill ID', 1, 2**31-1) for i in shop['owned']}
    inventory = []
    for skill in uma['skills']:
        sid = skill['id']
        key = group(sid)
        original = old.get(key) if key in replaces else sid
        inventory.append((key, original, sid, skill['level']))
    choices = [(c['id'], c['group'], c['price'], integer(c['evo'] or c['id'], 'Skill ID', 1, 2**31-1))
               for c in shop['choices']]

    def buy(ids):
        wanted = set(ids)
        cost = 0
        selected = {}
        for sid, key, price, endpoint in choices:
            if sid in wanted:
                selected[key] = endpoint
                cost += price
        if len(selected) != len(ids) or len(wanted) != len(ids) or cost > shop['budget']:
            raise ValueError('Choose one affordable tier per skill.')
        # Keep replacement slots stable. With a simple omission, the engine
        # can then consume the same initialization lottery as the full list.
        result = []
        for key, original, current, level in inventory:
            sid = selected.pop(key, original)
            if sid:
                result.append({'id': sid, 'level': level if sid == current else 1})
        result.extend({'id': i, 'level': 1} for i in selected.values())
        if len(result) > 100 or len({s['id'] for s in result}) != len(result):
            raise ValueError('A build can contain up to 100 distinct skills.')
        return {**focal, 'uma': {**uma, 'stats': uma['stats'].copy(), 'skills': result}}

    return buy


def checkout(shop, ids, career):
    """Use final stats and hold all other purchases and observed evolutions fixed."""
    return checkout_plan(shop, career)(ids)


def traces(cache, *, tail=False):
    path = cache/'api-trace.jsonl'
    if linked(path) or linked(cache/'responses') or not path.is_file():
        return
    with path.open('rb') as stream:
        if tail:
            stream.seek(max(0,path.stat().st_size-128*1024))
        for line in stream:
            try:
                t = json.loads(line)
                if t['status']==200 and FILE.fullmatch(t['file']) and (t['route'].startswith((VENUS,FREE)) or t['route']==AUTO):
                    yield {k:t[k] for k in ('at','route','status','file')}
            except INVALID:
                continue


def trace_tail(cache):
    return list(traces(cache,tail=True))[-40:]


def shop_events(cache):
    path = cache/SHOP
    if not path.exists():
        return list(traces(cache))
    rows = read_shop(path)
    # The first response after updating from the old archive format can be
    # a load with no history. Join only the immediately preceding final turn
    # of this exact career. The live snapshot always supplies the shop.
    if any(t['route'] in BOUNDARIES or
           t['route'] in HISTORY and data(cache,t).get('race_history') for t in rows):
        return rows
    latest = data(cache,rows[-1])
    runner = chara(latest)
    if not runner or not open_phase(rows[-1]['route'],latest,runner,True):
        return rows
    current = identity(runner)
    previous = []
    for t in reversed(trace_tail(cache)):
        if t['route'] in BOUNDARIES:
            break
        try:
            d = data(cache,t)
            z = chara(d)
            if not z:
                continue
            if identity(z)!=current:
                break
            previous.append(t)
            if t['route'] in HISTORY and d.get('race_history'):
                return previous[::-1]+rows
        except INVALID:
            break
    return rows


def data(cache,t):
    if 'body' in t:
        return t['body']['data']
    path = cache/'responses'/t['file']
    if linked(path) or path.stat().st_size>32*1024*1024:
        raise ValueError('Invalid response')
    a = json.loads(path.read_bytes())
    if any(a[k]!=t[k] for k in ('route','at','status')):
        raise ValueError('Trace mismatch')
    d = a['body']['data']
    if t['route']==AUTO and 'end_info' in d:
        history = d['progress_log_info']['race_history_array']
        return dict(d['end_info'],race_history=[h['race_history'] for h in history])
    return d


def chara(d):
    return d.get('chara_info') or d.get('single_mode_start_common',{}).get('chara_info')


def identity(z):
    return z['single_mode_chara_id'], z['start_time'], z['card_id'], z['turn']


def open_phase(route, d, z, include_evolutions):
    if z.get('turn')!=78 or d.get('unchecked_event_array'):
        return None
    if z.get('playing_state')!=5 and not (route in (AUTO,*GAIN,*LOAD) and z.get('state')==3):
        return None
    if z.get('skill_point',0)>0:
        return 'shop'
    if include_evolutions and route in (*GAIN,*LOAD) and z.get('skill_point')==0:
        return 'evolving'
    return None


def latest_open(cache,include_evolutions=False):
    rows = read_shop(cache/SHOP) if (cache/SHOP).exists() else trace_tail(cache)
    for t in reversed(rows):
        try:
            route = t['route']
            if t.get('status')!=200 or not FILE.fullmatch(t['file']):
                continue
            if route in BOUNDARIES:
                return None
            if route!=AUTO and not route.startswith((VENUS,FREE)):
                continue
            d = data(cache,t)
            z = chara(d)
            if not z:
                continue
            phase = open_phase(route,d,z,include_evolutions)
            if phase:
                return dict(career=fingerprint(identity(z))[:24],revision=fingerprint(z)[:16],evolving=phase=='evolving')
            return None
        except INVALID:
            continue
    return None


def pending(cache,events,career,include_evolutions=False):
    # Each response is a snapshot. Only a post-finale state with a matching
    # race history can supply the career-win input without inventing it.
    latest = None
    # A legacy tail and a compact file are both bounded at 40 entries.
    for t in reversed(events[-80:]):
        if t['route'] in BOUNDARIES:
            break
        d = data(cache,t)
        z = chara(d)
        if not z:
            continue
        if z.get('turn')!=78:
            break
        if latest is None:
            if not open_phase(t['route'],d,z,include_evolutions):
                break
            latest = (t,z)
        if identity(z)!=identity(latest[1]):
            break
        if t['route'] not in HISTORY or not d.get('race_history'):
            continue
        at,state = latest
        history = d['race_history']
        if not isinstance(history,list) or not history or not all(type(r.get('result_rank')) is int and r['result_rank']>0 for r in history):
            break
        wins = sum(r['result_rank']==1 for r in history)
        focal = veteran(dict(state,wins=wins,running_style=state['race_running_style']))
        choices,fast = price(state,state,career,preview=True)
        progress = []
        for sid,rule in career['evolutions'].items():
            if rule['card']!=state['card_id']:
                continue
            met = eligibility(int(sid),state,career)
            progress.append(dict(id=int(sid),gold=rule['gold'],met=met))
            if met:
                for choice in choices:
                    if choice['id']==rule['gold']:
                        choice['evo']=int(sid)
        for choice in choices:
            choice.setdefault('evo',None)
        # Already learned golds with confirmed counters are assumed evolved.
        confirmed = {item['gold']:item['id'] for item in progress if item['met'] is True}
        for skill in focal['uma']['skills']:
            if skill['id'] in confirmed:
                skill.update(id=confirmed[skill['id']],level=1)
        evolving = state['skill_point']==0
        if not choices and not evolving:
            break
        shop = dict(at=at['at'],focal=focal,budget=state['skill_point'],fast=fast,choices=choices,
                    progress=progress,pending=True,evolving=evolving,counters=state.get('skill_upgrade_info_array',[]),
                    rank=state.get('talent_level'),scenario=state.get('scenario_id'),owned=[s['skill_id'] for s in state['skill_array']])
        # Capture time, endpoint and filenames can all change on reconnect.
        # Only the career identity and effective Advisor inputs identify a build.
        career_id = fingerprint(identity(state))[:24]
        inputs = {k:v for k,v in shop.items() if k!='at'}
        inputs['counters'] = sorted(inputs['counters'],key=lambda c:c['condition_id'])
        return dict(shop,key=fingerprint([career_id,inputs])[:24],career=career_id)
    return None


def matches_previous_key(cache, shop, key):
    """Pre-upgrade comparisons hashed the entire shop, including capture time."""
    if not shop.get('pending') or not shop.get('career') or not isinstance(key,str):
        return False
    snapshot = {k:v for k,v in shop.items() if k not in ('key','career')}
    for t in reversed(shop_events(cache)[-80:]):
        if t['route'] in BOUNDARIES:
            break
        z = chara(data(cache,t))
        if not z:
            continue
        if fingerprint(identity(z))[:24]!=shop['career']:
            break
        if fingerprint(dict(snapshot,at=t['at']))[:24]==key:
            return True
    return False


def recover(cache,career):
    # Prefer the live purchase or evolution window. Never substitute a
    # previous runner for an open career with incomplete capture data.
    events = shop_events(cache)
    if not events:
        return None
    try:
        preview = pending(cache,events,career,include_evolutions=True)
    except INVALID:
        preview = None
    if preview or latest_open(cache,include_evolutions=True):
        return preview
    final = {}
    seen = set()
    for idx in range(len(events)-1,-1,-1):
        t = events[idx]
        try:
            if t['route'] not in (*FINISH,*GAIN) or ('body' not in t and not (cache/'responses'/t['file']).is_file()):
                continue
            if t['route'] in FINISH:
                d = data(cache,t)['single_mode_finish_common']
                v = next((v for v in d['trained_chara'] if v['trained_chara_id']==d['trained_chara_id']),None)
                if v:
                    final[identity(d['chara_info'])] = v
                continue
            y = chara(data(cache,t))
            key = identity(y)
            if key[-1]!=78 or key not in final or key in seen:
                continue
            seen.add(key)
            # Only the last checkout can be undone without assuming later purchases.
            for prev in reversed(events[max(0,idx-31):idx]):
                x = chara(data(cache,prev))
                if not x or identity(x)!=key:
                    continue
                shop = receipt(t,x,y,final[key],career)
                ids = [c['id'] for c in shop['choices'] if c['recorded']]
                if checkout(shop,ids,career)==shop['focal']:
                    return shop
                break
        except INVALID:
            continue
    return None
