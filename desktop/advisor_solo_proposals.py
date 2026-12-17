"""Learn from this shop's complete purchases, for candidate generation only."""
from bisect import bisect_right
from collections import defaultdict
from heapq import heappush, heappop

from advisor_plans import _advance


def alternatives(choices,budget,values):
    """Yield grouped checkouts in descending additive value, including ties.

    Each node fixes a prefix and optimizes the rest with the same suffix
    frontiers. Partition its other solutions by the first different group.
    Skipping a group is itself a choice. No visited set or full enumeration
    is needed. Callers cap the number of pops and check actual eligibility.
    """
    groups = defaultdict(list)
    for c in choices:
        if c['price']<=budget:
            groups[c['group']].append(c)
    options = list(groups.values())
    tail = {0:(0.,())}
    tables = []
    for rows in reversed(options):
        tables.append((list(tail),tail))
        tail = _advance(tail,rows,budget,values)
    tables.reverse()
    score,ids = tail[next(reversed(tail))]
    queue = [(-score,tuple(sorted(ids)),0)]
    while queue:
        _,ids,start = heappop(queue)
        yield ids
        picked = set(ids)
        prefix = ()
        left = budget
        earned = 0.
        for j,rows in enumerate(options):
            chosen = next((c for c in rows if c['id'] in picked),None)
            if j>=start:
                costs,tail = tables[j]
                for c in [None,*rows]:
                    if c is chosen:
                        continue
                    rest = left-c['price'] if c else left
                    if rest<0:
                        continue
                    score,extra = tail[costs[bisect_right(costs,rest)-1]]
                    more = (c['id'],) if c else ()
                    candidate = tuple(sorted(prefix+more+extra))
                    total = earned+score+(values[c['id']] if c else 0.)
                    heappush(queue,(-total,candidate,j+1))
            if chosen:
                left -= chosen['price']
                earned += values[chosen['id']]
                prefix += (chosen['id'],)


def fitted(scores,prior):
    """Ridge regression on first-heat scores, centered on pilot effects.

    The free intercept absorbs the runner's baseline. Center each sparse
    column implicitly using the mean residual. Skills always bought together
    have little independent evidence, so shrink their corrections toward
    zero. A fixed number of alternating passes bounds work even on big shops.
    """
    n = len(scores)
    peak = max(scores.values())
    estimates = dict(prior)
    # Twice the finalist tolerance. A single stamina collapse should not
    # make every skill in that build look like a poor purchase.
    residual = [max(v-peak,-.12)-sum(prior[i] for i in ids) for ids,v in scores.items()]
    pos = defaultdict(list)
    for j,ids in enumerate(scores):
        for i in ids:
            pos[i].append(j)
    avg = sum(residual)/n
    penalty = 4.
    for step in range(8):
        for i in sorted(pos,reverse=step%2):
            group = pos[i]
            count = len(group)
            if count==n:
                continue
            error = sum(residual[j] for j in group)-count*avg
            delta = (error+penalty*(prior[i]-estimates[i]))/(penalty+count*(1-count/n))
            estimates[i] += delta
            avg -= delta*count/n
            for j in group:
                residual[j] -= delta
    return estimates
