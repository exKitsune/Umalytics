"""Nominate complete CM builds that trade several upgrades for other skills.

These estimates only decide which purchases get to race. The final ordering
comes from fresh fields. The input contains eligible offers and remaining SP
after locks, exclusions, discounts and upgrades from learned skills.
"""
from bisect import bisect_left
from collections import Counter
from heapq import nlargest
from itertools import combinations
from typing import NamedTuple


class Move(NamedTuple):
    sp: int
    groups: int
    drop: tuple
    add: tuple


def estimates(profile, models):
    """Compare the pilot with two alternative valuations of speed and timing."""
    base, pace, finish = {}, {}, {}
    for sid in profile.by_id:
        value = sum(m[sid]*p for m,p in zip(models,(.22,.33,.30,.15)))
        _, observed, _ = profile.observed.features(sid)
        activation, clipped, faster, slower = (observed[i] for i in (0,8,14,15))
        effect = profile.ctx.effect(profile.form[sid])
        travel = effect['travel']
        late = travel*effect['late']
        old = profile.replaces[sid]
        if old:
            previous = profile.ctx.effect(old)
            travel -= previous['travel']
            late -= previous['travel']*previous['late']
        # Approximate time at 20 m/s. Do not price an upgrade as a whole skill.
        travel = max(0.,travel)*activation/20
        late = max(0.,late)*activation/20
        steady = .55*clipped+.3*value+.15*(faster-slower)*.09
        base[sid] = value
        pace[sid] = .60*value+.40*steady+.30*max(0.,late-value)+.16*max(0.,travel-value)
        finish[sid] = (value+.26*(late+.22*travel)+.20*max(0.,travel-value)
                       -.22*(value*effect['accel_random']))
    return base,pace,finish


def moves(options, triples=False):
    """Combine changes to distinct skill families. SP amounts are unsigned."""
    yield from options
    for a,b in combinations(options,2):
        if not a.groups & b.groups:
            yield Move(a.sp+b.sp, a.groups|b.groups, a.drop+b.drop, a.add+b.add)
    if triples:
        for a,b,c in combinations(options,3):
            if not (a.groups & b.groups or (a.groups|b.groups) & c.groups):
                yield Move(a.sp+b.sp+c.sp, a.groups|b.groups|c.groups,
                           a.drop+b.drop+c.drop, a.add+b.add+c.add)


def gain(move, values):
    return sum(values[i] for i in move.add)-sum(values[i] for i in move.drop)


def savings(refunds, values):
    """Index the twelve cheapest losses for each minimum refund in one pass."""
    amounts, options, best = [], [], []
    # Same-SP ties must all compete before the result is queried.
    for move in sorted(refunds,key=lambda m:-m.sp):
        loss = (-gain(move,values),move)
        if len(best)<12 or loss<best[-1]:
            best = sorted([*best,loss])[:12]
        if amounts and move.sp==amounts[-1]:
            options[-1] = best
        else:
            amounts.append(move.sp)
            options.append(best)
    amounts.reverse()
    options.reverse()
    options.append(())
    return lambda amount: options[bisect_left(amounts,amount)]


def shortlist(upgrades, refunds, spare, values):
    affordable = savings(refunds,values)
    def offers():
        for buy in upgrades:
            added = gain(buy,values)
            count = 0
            for loss,sell in affordable(buy.sp-spare):
                if buy.groups & sell.groups:
                    continue
                left = spare+sell.sp-buy.sp
                penalty = .000055*left+.00010*max(0,left-48)
                yield added-loss-penalty,buy,sell,penalty
                count += 1
                if count==3:
                    break
    return nlargest(55,offers())


def exchanges(anchor, choices, budget, seen, models, limit, capacity=100, replaced=()):
    """Try two new purchases funded by up to three omissions or downgrades."""
    if (not anchor or not limit or len(anchor)>60 or len(choices)>160
            or not set(anchor)<=choices.keys()):
        return []
    prices = {i:c['price'] for i,c in choices.items()}
    spare = budget-sum(prices[i] for i in anchor)
    groups = {g:1<<j for j,g in enumerate(dict.fromkeys(c['group'] for c in choices.values()))}
    masks = {i:groups[c['group']] for i,c in choices.items()}
    chosen = {masks[i]:i for i in anchor}
    if spare<0 or len(chosen)!=len(anchor):
        return []
    picks = set(anchor)
    down = [Move(prices[i],masks[i],(i,),()) for i in anchor]
    up = []
    for i in choices:
        if i in picks:
            continue
        mask = masks[i]
        old = chosen.get(mask)
        previous = (old,) if old is not None else ()
        cost = prices[i]-prices.get(old,0)
        if cost<0:
            down.append(Move(-cost,mask,previous,(i,)))
        elif any(m[i]>m.get(old,0.) for m in models):
            up.append(Move(cost,mask,previous,(i,)))
    if not up:
        return []
    # Bound both work and storage independently of the number of legal lists.
    up.sort(key=lambda m:sum(gain(m,v) for v in models)/max(36,m.sp)**.74,reverse=True)
    down.sort(key=lambda m:-gain(m,models[0])/max(35,m.sp)**.8)
    upgrades = list(moves(up[:36]))
    refunds = [Move(0,0,(),()),*moves(down[:25],triples=True)]
    options = {}
    for values in models:
        for _,buy,sell,fee in shortlist(upgrades,refunds,spare,values):
            ids = tuple(sorted(picks.difference(buy.drop,sell.drop).union(buy.add,sell.add)))
            if ids in seen or ids in options or sum(i not in replaced for i in ids)>capacity:
                continue
            scores = [gain(buy,v)+gain(sell,v)-fee for v in models]
            options[ids] = scores,buy.add,sell.drop

    # Spread a limited number of seats across different sources of SP and
    # different new purchases. Duplicates never consume a screening slot.
    selected = Counter()
    def rank(ids):
        scores,added,removed = options[ids]
        return (.7*scores[model]+.1*sum(scores)
                -.014*sum(selected[i] for i in added)/len(added)
                -.008*sum(selected[i] for i in removed)/max(1,len(removed)))
    result = []
    for j in range(min(limit,len(options))):
        model = (2,0,1,2)[j%4]
        ids = max(options,key=rank)
        _,added,removed = options.pop(ids)
        result.append(ids)
        selected.update(added)
        selected.update(removed)
    return result


def propose(profile, models, leaders, manual, seen, limit):
    """Prefer a competitive manual build, with a second distinct starting point."""
    if not leaders or limit<1 or len(profile.by_id)>160:
        return []
    choices = profile.by_id
    budget = profile.budget
    selected = tuple(sorted(i for i in manual if i in choices))
    bids = estimates(profile,models)
    def total(ids):
        return sum(bids[0][i] for i in ids)
    def generate(start, count, known):
        return exchanges(start,choices,budget,known,bids,count,100-len(profile.owned),replaced)

    replaced = {i for i,v in profile.replaces.items() if v}
    spend = sum(choices[i]['price'] for i in selected)
    good = .76*budget<=spend<=budget and selected and total(selected)>=total(leaders[0])-.19
    first = selected if good else leaders[0]
    second = leaders[0] if first!=leaders[0] else max(leaders[:5],key=lambda x:len(set(first)^set(x)))
    proposals = generate(first,limit,seen)
    if second==first or limit<=3:
        return proposals
    preferred = proposals[:limit-3]
    return preferred+generate(second,3,seen|set(preferred))
