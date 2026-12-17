"""Find cheaper versions of the same course-specific speed effect.

These are optional edits to a purchase list. Keep the original skills, draw
slots, results and legal search space intact. Tag and family differences can
matter for evolutions even when conditional velocity boosts look identical.
"""
from collections import defaultdict

from advisor_plans import qualifies
from career_shops import advisor_reference
from sandbox_popularity import ATOM


def _boost(sid, definitions, metadata, gates):
    """Compare actual worker inputs, limiting the match to simple white skills."""
    skill = definitions.get(str(sid), {})
    doc = metadata.get(str(sid), {})
    branches = skill.get('alternatives', ())
    if (len(branches)!=1 or skill.get('rarity')!=1 or doc.get('rarity')!=1
            or not skill.get('isGeneralSkill') or 'popularityBonuses' not in doc):
        return None
    branch = branches[0]
    effects = branch.get('effects', ())
    if len(effects)!=1 or branch.get('precondition') or branch.get('baseDuration',0)<=0:
        return None
    effect = effects[0]
    if (effect.get('type')!=27 or effect.get('target')!=1 or effect.get('modifier',0)<=0
            or effect.get('additionalActivate') or effect.get('valueUsage')!=1):
        return None
    # Allow only a known, satisfied distance or strategy gate. Leave every
    # dynamic predicate in place. Reject disjunctions and unrecognized terms.
    terms = []
    for token in (branch.get('condition') or '').split('&'):
        match = ATOM.fullmatch(token)
        if match and match[2]=='==' and gates.get(match[1])==int(match[3]):
            continue
        terms.append(token)
    if terms not in (['straight_random==1'], ['all_corner_random==1']):
        return None
    normalized = dict(skill,tags=None,alternatives=[dict(branch,condition=terms[0])])
    return normalized,doc['popularityBonuses']


def same_boosts(shop, career, metadata, definitions, track):
    """Return pairs of offer IDs, most expensive first within each pair."""
    if not shop or shop.get('evolving'):
        return []
    gates = dict(distance_type=track.get('distanceType'),running_style=shop['focal']['strategy'])
    old = {}
    for sid in shop['owned']:
        base = career['evolutions'].get(str(sid),{}).get('gold',sid)
        group = career['skills'].get(str(base),{}).get('group')
        if group is not None:
            old[group] = sid
    # Compare the net change to every requirement, including counters which
    # might only become relevant with a later gold purchase.
    possible = set(shop['owned']) | {c['id'] for c in shop['choices']}
    card = shop['focal']['uma']['cardId']
    conditions = {i for rule in career['evolutions'].values()
                  if rule['card']==card and rule['gold'] in possible
                  for group in rule['groups'] for i in group}
    names = advisor_reference()['descriptions']
    if any(not names.get(str(i)) for i in conditions):
        return []
    goals = [names[str(i)] for i in conditions if names[str(i)].startswith('Obtain ')]
    # New acquisition requirements need explicit support before a swap can
    # promise that both purchases earn the same evolution credit.
    if any(qualifies(g,0,{},unknown=None) is None for g in goals):
        return []
    def credit(sid):
        return [int(qualifies(g,sid,metadata)) if sid else 0 for g in goals]
    bins = defaultdict(list)
    pairs = []
    for c in shop['choices']:
        if c.get('conflict') or c.get('evo') or c.get('via') or c.get('gold'):
            continue
        sid = c['id']
        prior = old.get(c['group'])
        added = _boost(sid,definitions,metadata,gates)
        before = _boost(prior,definitions,metadata,gates) if prior else ()
        if not added or before is None:
            continue
        change = tuple(x-y for x,y in zip(credit(sid),credit(prior)))
        key = (added[0]['alternatives'][0]['condition'],change,bool(prior))
        for other,upper,lower in bins[key]:
            if (c['group']==other['group'] or c['price']==other['price']
                    or added!=upper or before!=lower):
                continue
            pair = (sid,other['id']) if c['price']>other['price'] else (other['id'],sid)
            pairs.append(pair)
        bins[key].append((c,added,before))
    return pairs
