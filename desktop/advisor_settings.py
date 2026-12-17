'''Validate temporary Advisor inputs independently of the captured checkout.'''
from copy import deepcopy

from advisor_field import mismatch
from advisor_plans import evolution_plan
from career_shops import STATS, advisor_reference, offered_tiers
from sandbox_inputs import aptitudes, integer, race_aptitudes


def configure(original, edits, career, metadata, definitions, course, track, keep_gold=()):
    keys = {'budget','fast','stats','fans','strategy','aptitudes'}
    if not isinstance(edits,dict) or edits.keys()-keys or (edits and original.get('evolving')):
        raise ValueError('Invalid runner settings.')
    shop = deepcopy(original)
    focal = shop['focal']
    uma = focal['uma']
    # Opting out is allowed only for this outfit. Opting in never bypasses
    # eligibility, which is checked again for every candidate inventory.
    available = {int(i) for i,rule in career['evolutions'].items() if rule['card']==uma['cardId']}
    if (not isinstance(keep_gold,(list,tuple)) or len(keep_gold)>len(available)
            or any(type(k)!=int or k not in available for k in keep_gold)
            or len(set(keep_gold))!=len(keep_gold)):
        raise ValueError('Choose an evolution from this runner.')
    shop['keepGold'] = sorted(keep_gold)
    if edits:
        shop['modified'] = True
        if 'budget' in edits:
            shop['budget'] = integer(edits['budget'],'SP',1,99999)
        if 'fast' in edits:
            if type(edits['fast'])!=bool:
                raise ValueError('Choose a Fast Learner setting.')
            shop['fast'] = edits['fast']
        if 'fans' in edits:
            uma['fans'] = integer(edits['fans'],'Fans',0,2**53-1)
        stats = edits.get('stats',{})
        if not isinstance(stats,dict) or stats.keys()-set(STATS):
            raise ValueError('Choose valid stats.')
        shop['editedStats'] = bool(stats)
        for key,value in stats.items():
            uma['stats'][key] = integer(value,key,1,2000)
        if 'aptitudes' in edits:
            uma['aptitudes'] = aptitudes(edits['aptitudes'])
            focal['aptitudeOverrides'] = {}
        if 'strategy' in edits:
            if 'aptitudes' not in uma:
                raise ValueError('Unknown running style aptitude.')
            focal['strategy'] = integer(edits['strategy'],'Style',1,4)
        # Hints are shared by group and rarity. Reprice the entire chain,
        # applying discounts and rounding separately on each unowned tier.
        original_offers = {c['id']:c for c in shop['choices']}
        def tier(c):
            return c['group'],2 if c['gold'] else 1
        hints = {tier(c):c['hint'] for c in original_offers.values()}
        owned = {career['evolutions'].get(str(i),{}).get('gold',i) for i in shop['owned']}
        for c in offered_tiers(career,owned,hints,shop['fast'],set(),set()):
            if c['id'] in original_offers:
                original_offers[c['id']].update(price=c['price'],hint=c['hint'])
    focal.update(race_aptitudes(focal,track))
    _,shop['options'] = evolution_plan(shop,[],career,metadata,preview=True)
    order = advisor_reference()['display']
    for c in shop['choices']:
        c['display'] = order.get(str(c['id']),99999)
        # Recorded evolutions describe the old purchase only. This gold can
        # have different eligibility in each newly proposed combination.
        option = next((e for e in shop['options'] if e['gold']==c['id']),None)
        c['evo'] = option['id'] if option else None
        candidates = [c['id']]
        if option and option['id'] in keep_gold:
            option = None
        if option and option['met']:
            candidates = [option['id']]
        elif option and shop.get('rank') is not None and shop['rank']>=career['evolutions'][str(option['id'])]['rank']:
            # A new purchase can raise a skill counter, never a race or stat
            # counter. Incomplete evidence cannot unlock an evolution.
            if option['requirements'] and all(any(
                    check['current_count']>=check['total_count'] or check['description'].startswith('Obtain ')
                    for check in group if check['total_count']>0) for group in option['requirements']):
                candidates.append(option['id'])
        c['forms'] = candidates
        conflicts = [mismatch(definitions[str(i)],focal['strategy'],track,course) if str(i) in definitions else 'Unsupported'
                     for i in candidates]
        c['conflict'] = conflicts[0] if all(conflicts) else None
    return shop


def strategy(p):
    if p.get('debuffer'):
        return 6
    return 5 if p['strategy']==1 and any(s['id']==202051 for s in p['uma']['skills']) else p['strategy']


def rank_band(teams, mode):
    if mode=='mixed':
        return teams
    mid = len(teams)//2
    return teams[:mid] if mode=='strong' else teams[mid:]


def opponents(teams,mode,style):
    integer(style,'Rival style',0,6)
    teams = rank_band(teams,mode)
    if style:
        teams = [t for t in teams if any(strategy(p)==style for p in t)]
    return teams


def constraints(shop,ids,locked,excluded):
    offers = {c['id']:c for c in shop['choices']}
    if (set(locked+excluded)-offers.keys() or set(excluded)&set(ids) or set(locked)-set(ids)
            or any(offers[i]['conflict']=='Unsupported' for i in locked)):
        raise ValueError('Include locked skills and remove excluded skills from your selection.')
    if len({offers[i]['group'] for i in locked})!=len(locked) or sum(offers[i]['price'] for i in locked)>shop['budget']:
        raise ValueError('Lock one affordable tier per skill.')
