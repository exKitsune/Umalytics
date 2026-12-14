"""Generate purchase hypotheses. Only races decide which lists advance."""
from itertools import combinations
import re

from advisor_plans import best_list


def recovery_packages(shop, fixed, choices, metadata, budget, values):
    """Condition the entire knapsack on distinct recovery groups.

    Count possible triggers, never assumed activations. Include a spare for
    conditional heals and leave the unconstrained seeds in the tournament.
    """
    def branches(sid):
        return metadata.get(str(sid),{}).get('branches',())

    def heal(sid):
        return any(e.get('targetType')==1 and e.get('type')==9 and e.get('rawValue',0)>0
                   for b in branches(sid) for e in b.get('effects',()))

    owned = set(shop.get('owned',()))
    owned.update(c['id'] for c in fixed)
    demands = [(sid,int(n)) for sid in owned for b in branches(sid)
               for n in re.findall(r'activate_count_heal>=(\d+)',b.get('condition',''))]
    if not demands:
        return
    needed = max(n-sum(heal(i) for i in owned if i!=sid) for sid,n in demands)
    if not 1<=needed<=5:
        return
    heals = [c for c in choices if any(heal(i) for i in c.get('forms') or [c['id']])]
    def reliability(c):
        conditions = ' '.join(b.get('condition','') for b in branches(c['id']))
        return (any(token in conditions for token in ('blocked_', 'activate_count_end', 'order')),
                c['price'], -values[c['id']])
    heals.sort(key=reliability)
    heal_groups = {c['group'] for c in heals}
    others = [c for c in choices if c['group'] not in heal_groups]
    for size in (needed,needed+1):
        options = [pack for pack in combinations(heals[:8],size)
                   if len({c['group'] for c in pack})==size and sum(c['price'] for c in pack)<=budget]
        for pack in options[:4 if size==needed else 2]:
            left = budget-sum(c['price'] for c in pack)
            yield [c['id'] for c in pack]+best_list(others,left,values)


def neighbors(anchor, by_id, budget, values, seen):
    """Rank one/two-group exchanges, including simultaneous tier changes.

    Examine the best legal incoming pairs per removal. Masks make group
    conflicts cheap and the sorted list lets us stop at the first matches.
    """
    groups = {g:1<<j for j,g in enumerate(dict.fromkeys(c['group'] for c in by_id.values()))}
    mask = {i:groups[c['group']] for i,c in by_id.items()}
    price = {i:c['price'] for i,c in by_id.items()}
    left = budget-sum(price[i] for i in anchor)
    held = sum(mask[i] for i in anchor)
    def changes(ids):
        for size in (1,2):
            for part in combinations(ids,size):
                if size==2 and mask[part[0]]==mask[part[1]]:
                    continue
                yield (sum(values[i] for i in part),sum(price[i] for i in part),
                       sum(mask[i] for i in part),part)
    # Bound the quadratic scan for unusually large practice shops.
    incoming = sorted((i for i in by_id if i not in anchor),key=values.get,reverse=True)[:48]
    additions = sorted(changes(incoming),reverse=True)
    ranked = {}
    for loss,refund,removed,out in changes(anchor):
        matches = 0
        for gain,cost,added,enter in additions:
            if cost>left+refund or added & (held ^ removed):
                continue
            result = tuple(sorted((set(anchor)-set(out)).union(enter)))
            if result in seen:
                continue
            ranked[result] = gain-loss
            matches += 1
            if matches==3:
                break
    # Give distinct incoming packages a turn before repeating an exchange.
    tried = set()
    for ids in sorted(ranked,key=ranked.get,reverse=True):
        incoming = frozenset(ids).difference(anchor)
        if incoming not in tried:
            tried.add(incoming)
            yield ids
