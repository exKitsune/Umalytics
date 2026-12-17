"""Keep distinct, competitive alternatives within an independent validation budget."""
from math import sqrt


def cm_options(order,selection,tournament,available,extra):
    """Offer more builds only if they can still receive substantial matched panels.

    A draw is distinct when the personal or team winner changes. Use screening
    outcomes only. The validation schedule has independent opponents and seeds.
    """
    keep = order[:4]
    limit = min(10,available//2700-extra)
    masks = tournament.masks
    n = tournament.draws
    if limit<=4 or not masks or n<64 or len(order)<=4:
        return keep
    primary = .3 if tournament.team else .7
    def discord(a,b):
        x,y = masks[a]
        p,q = masks[b]
        return (primary*(x^p).bit_count()+(1-primary)*(y^q).bit_count())/n
    best = order[0]
    pool = [v for v in order[4:36] if selection[best]-selection[v] <=
            min(.025,.003+1.2*sqrt(discord(v,best)/n))]
    while pool and len(keep)<limit:
        distance = {v:min(discord(v,k) for k in keep) for v in pool}
        contender = max(pool,key=lambda v:selection[v]+.5*sqrt(distance[v]/n))
        pool.remove(contender)
        if distance[contender]>=max(.012,4/n):
            keep.append(contender)
    return keep


def custom_options(order,values,metrics,series,prices,limit):
    """Keep the original leaders and close alternatives for plausible fields.

    Choose across the whole second heat. Never consult the fresh confirmation
    draws to decide which alternatives will be shown.
    """
    keep = order[:3]
    if len(order)<=3 or limit<=3:
        return keep
    high = max(values.values())
    # The field model treats gaps below .03 as unresolved, .03-.06 as slight.
    eligible = [k for k in order if high-values[k]<=.06]
    if not eligible:
        return keep
    picks = []
    specialists = set()
    def nominate(key):
        winner = min(eligible,key=key)
        if winner not in keep and winner not in picks:
            picks.append(winner)
    for column in ('mean','fast','slow'):
        quickest = min(eligible,key=lambda k:metrics[k][column])
        if min(metrics[k][column] for k in keep)-metrics[quickest][column]>=.01:
            nominate(lambda k:metrics[k][column])
    for scores in series:
        specialist = max(eligible,key=lambda k:sum(scores[k].values()))
        if sum(scores[specialist].values())-max(sum(scores[k].values()) for k in keep)>=.005:
            specialists.add(specialist)
    if min(metrics[k]['empty'] for k in keep)-min(metrics[k]['empty'] for k in eligible)>=.02:
        nominate(lambda k:(metrics[k]['empty'],metrics[k]['slow']))
    # Unspent SP alone never earns a validation seat.
    # Use at most one seat to check a challenger whose central timing
    # curve leads all three favorites. Timing alone never scores a win.
    challenger = None
    if all('deciles' in metrics[k] for k in eligible+keep):
        def lead(k):
            return min(before-after for a in keep
                       for before,after in zip(metrics[a]['deciles'],metrics[k]['deciles'],strict=True))
        candidates = [k for k in eligible if k not in keep
                      and metrics[k]['empty']<=metrics[keep[0]]['empty']+.02
                      and metrics[k].get('thin',0)<=metrics[keep[0]].get('thin',0)+.05]
        if candidates:
            best = max(candidates,key=lambda k:(lead(k),values[k]))
            if lead(best)>=.02:
                challenger = best
    if challenger is not None:
        keep.append(challenger)
    # Prefer several different SP allocations over a cluster of tier swaps.
    pool = [k for k in eligible if k not in keep and (k in specialists or
            high-values[k]<(.02 if k in picks else .009))]
    while pool and len(keep)<limit:
        def priority(k):
            distance = min(len(set(k)^set(a)) for a in keep)
            return values[k]+.002*min(6,distance)+.01*(k in picks)+.025*(k in specialists)
        choice = max(pool,key=priority)
        keep.append(choice)
        pool.remove(choice)
    return keep
