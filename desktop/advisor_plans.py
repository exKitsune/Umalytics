'''Build mutually exclusive, SP-feasible purchases. Estimate unlocks from captured counters.'''
from collections import defaultdict
import re

from career_shops import advisor_reference, checkout_plan, eligibility

TAGS = {'Front Runner':101, 'Pace Chaser':102, 'Late Surger':103, 'End Closer':104,
        'sprint race':201, 'mile race':202, 'medium race':203, 'long race':204, 'dirt race':502}
EFFECTS = {'increase velocity': {22,27}, 'increase acceleration':{31},
           'recover endurance':{9}, 'increase navigation':{28}}


def qualifies(description, skill_id, metadata, *, unknown=False):
    """Allow callers that assert two purchases are interchangeable to fail closed."""
    if description == 'Obtain the skill "Runaway"':
        return skill_id==202051
    condition = re.fullmatch(r'Obtain at least \d+ (.+) skills',description)
    definition = metadata.get(str(skill_id),{})
    if condition:
        key = condition[1]
        if key=='passive':
            return skill_id in advisor_reference()['passive']
        if key in TAGS:
            return TAGS[key] in definition.get('tagIds',[])
    condition = re.fullmatch(r'Obtain at least \d+ skills that (.+)',description)
    if condition and condition[1] in EFFECTS:
        return any(e['type'] in EFFECTS[condition[1]] and e.get('rawValue',0)>0 and e.get('targetType')==1
                   for b in definition.get('branches',[]) for e in b.get('effects',[]))
    return unknown


def planner(shop, career, metadata, skip=None):
    """Compile one runner's evolution rules and counter predicates per search."""
    rules = career['evolutions']
    card = shop['focal']['uma']['cardId']
    options = [(int(sid), rule) for sid, rule in rules.items() if rule['card'] == card]
    if skip is None:
        skip = shop.get('keepGold', ())
    # Always start from the pre-purchase inventory. A recorded evolution alone
    # is not proof that its prerequisites survive a different checkout.
    buy = checkout_plan({**shop, 'choices': [{**c, 'evo': None} for c in shop['choices']]}, career)
    gold = {int(i): rule['gold'] for i, rule in rules.items()}
    # Only already learned Custom skills are fixed. A career receipt can
    # include evolutions from purchases that the current plan omits.
    learned_evos = gold.keys() & set(shop['owned']) if shop.get('sandbox') else set()
    before = {gold.get(i, i) for i in shop['owned']}
    possible = {c['id'] for c in shop['choices']} | {s['id'] for s in shop['focal']['uma']['skills']}
    possible = {gold.get(i, i) for i in possible} | before
    counters = []
    for c in shop.get('counters', []):
        text = advisor_reference()['descriptions'].get(str(c['condition_id']), '')
        matches = {i for i in possible if qualifies(text, i, metadata)}
        start = c['current_count'] - len(matches & before)
        if shop.get('editedStats') and (stat := re.fullmatch(r'Attain at least [0-9,]+ (Speed|Stamina|Power|Guts|Wit)', text)):
            start = shop['focal']['uma']['stats'][{'Wit': 'wisdom'}.get(stat[1], stat[1].lower())]
        counters.append((dict(c, description=text), matches, start))
    proven = shop.get('proven', ())
    snapshot = dict(proven=proven, talent_level=shop.get('rank'), card_id=card)

    def read_counters(owned):
        return [dict(c, current_count=max(0, start + len(matches & owned))) for c, matches, start in counters]

    def preview_tier(change, rule, after, progress):
        # Project just this upgrade, replacing any white in the same group.
        # Never change the inventory or eligibility used for the actual run.
        base = rule['gold']
        change['afterPurchase'] = change['met']
        change['rank'] = snapshot['talent_level']
        change['requiredRank'] = rule['rank']
        if change['id'] in learned_evos:
            change['requirements'] = []
            return
        projected = {}
        if base not in after and base in possible:
            group = career['skills'][str(base)]['group']
            upgraded = {i for i in after if career['skills'].get(str(i),{}).get('group') != group}
            info = read_counters(upgraded | {base})
            change['afterPurchase'] = eligibility(change['id'], dict(snapshot, skill_upgrade_info_array=info), career)
            projected = {c['condition_id']: c['current_count'] for c in info}
        # Missing counters are unknown, not failed. Show the requirement
        # anyway so the user knows which evidence is missing.
        descriptions = advisor_reference()['descriptions']

        def requirement(i):
            check = progress.get(i)
            if not check:
                return dict(condition_id=i, description=descriptions.get(str(i),''), total_count=0, current_count=0)
            if i in projected and projected[i] != check['current_count']:
                return dict(check, projected_count=projected[i])
            return check
        change['requirements'] = [[requirement(i) for i in group] for group in rule['groups'] if group not in proven]

    def plan(ids,details=True,*,preview=False):
        runner = buy(ids)
        inventory = runner['uma']['skills']
        after = set()
        for s in inventory:
            s['id'] = gold.get(s['id'], s['id'])
            after.add(s['id'])
        info = read_counters(after)
        progress = {c['condition_id']: c for c in info}
        current = dict(snapshot, skill_upgrade_info_array=info)
        changes = []
        for sid, rule in options:
            base = rule['gold']
            met = sid in learned_evos or eligibility(sid, current, career)
            active = bool(met and base in after and sid not in skip)
            if active:
                for s in inventory:
                    if s['id'] == base:
                        s['id'] = sid
            if details:
                change = dict(id=sid, gold=base, met=met, active=active, owned=base in after)
                if preview:
                    preview_tier(change, rule, after, progress)
                else:
                    change['requirements'] = [] if sid in learned_evos else [
                        [progress[i] for i in group if i in progress] for group in rule['groups'] if group not in proven]
                changes.append(change)
            elif active:
                changes.append(dict(id=sid,gold=base,active=True))
        return runner, changes

    plan.checkout = lambda ids: plan(ids,details=False)

    # A pure deletion cannot change another endpoint when the group has
    # no previously owned tier and no counter reads the deleted skill.
    # For these controls the worker can mask it in the full inventory.
    replaced = set()
    for item in buy(())['uma']['skills']:
        base_id = gold.get(item['id'],item['id'])
        replaced.add(career['skills'].get(str(base_id),{}).get('group'))
    counted = set().union(*(matches for _,matches,_ in counters))
    plan.independent = frozenset(c['id'] for c in shop['choices']
                                 if c['group'] not in replaced and c['id'] not in counted)
    return plan


def evolution_plan(shop, ids, career, metadata, skip=None, *, preview=False):
    return planner(shop, career, metadata, skip)(ids,preview=preview)


def _advance(previous, options, budget, values):
    updated = dict(previous)
    for c in options:
        sid,price = c['id'],c['price']
        for spent,(total,ids) in previous.items():
            cost = spent+price
            if cost>budget:
                break
            value = total+values[sid]
            if cost not in updated or value>updated[cost][0]:
                updated[cost]=(value,ids+(sid,))
    # A less expensive basket with equal or higher value dominates.
    best = -float('inf')
    result = {}
    for cost in sorted(updated):
        if updated[cost][0]>best:
            best=updated[cost][0]
            result[cost]=updated[cost]
    return result


def forced_lists(choices, budget, values):
    """Best additive completion for every affordable endpoint.

    Two passes over the grouped budget frontiers make a conditional checkout
    cheap. To force a tier, join the groups on its left and right with the
    residual SP. The other tiers in that group are unavailable by construction.
    """
    from bisect import bisect_right
    groups = defaultdict(list)
    for c in choices:
        if c['price']<=budget:
            groups[c['group']].append(c)
    options = list(groups.values())
    prefix = [{0:(0.,())}]
    for rows in options[:-1]:
        prefix.append(_advance(prefix[-1],rows,budget,values))
    suffix = {0:(0.,())}
    for j in range(len(options)-1,-1,-1):
        costs = list(suffix)
        for c in options[j]:
            left = budget-c['price']
            best = -float('inf')
            for spend,(utility,ids) in prefix[j].items():
                if spend>left:
                    break
                cost = costs[bisect_right(costs,left-spend)-1]
                extra,more = suffix[cost]
                if utility+extra>best:
                    best = utility+extra
                    complete = ids+(c['id'],)+more
            yield c['id'],tuple(sorted(complete))
        if j:
            suffix = _advance(suffix,options[j],budget,values)


def frontier(choices, budget, values):
    '''Non-dominated grouped purchases at every reachable spend.'''
    groups = defaultdict(list)
    for c in choices:
        if c['price']<=budget:
            groups[c['group']].append(c)
    frontier = {0:(0,())}
    for options in groups.values():
        frontier = _advance(frontier,options,budget,values)
    return frontier


def best_list(choices, budget, values):
    '''Exact grouped knapsack for an additive estimate, then verify the joint build.'''
    return list(max(frontier(choices,budget,values).values())[1])


def propose(choices, scores, budget):
    # Favor different risk/spending profiles, then try substitutions.
    def values(weight):
        return {i:s['score']-weight*s['se'] for i,s in scores.items()}
    selected = []
    def add(label, options, weights, limit):
        ids = best_list(options, limit, weights)
        if ids and not any(set(row[1])==set(ids) for row in selected):
            selected.append((label,ids))
    if scores and all('net' in s for s in scores.values()):
        add('Activation points',choices,{i:s['net'] for i,s in scores.items()},budget)
    add('Highest estimate',choices,values(0),budget)
    # Flat or noisy skill scores are common in a small pilot. Test a full
    # checkout as well as the unrestricted estimate on the independent panel.
    weights = {c['id']:max(0,scores[c['id']]['score'])+c['price']*.0001 for c in choices}
    add('Full budget',choices,weights,budget)
    add('Lower uncertainty',choices,values(.65),budget)
    add('Save SP',choices,values(0),int(.85*budget))
    if selected:
        for k in sorted(selected[0][1],key=lambda i:scores[i]['score']):
            if len(selected)>=4:
                break
            add('Alternative', [c for c in choices if c['id']!=k],values(0),budget)
    return selected[:4]
