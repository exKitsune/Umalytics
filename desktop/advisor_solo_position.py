"""Inventory effects on traffic opportunities.

The pace correction uses other purchases before the late race. The separate
matched checkpoint model below measures changes between two builds.

The checkpoint head only predicts a *difference*. Every training comparison holds
the runner, skill, other teams, course and seeds constant. It has no
intercept and cannot estimate an absolute activation rate or win rate.
"""
from advisor_solo_context import clamp
from advisor_solo_geometry import geometry


def eligible(ctx,pack,i):
    """No guesses about an earlier opportunity from a later checkpoint."""
    f,z = ctx.describe(i),ctx.effect(i)
    return (z['available'] and f['traffic'] and not z['triggers'] and
            (f['rank_gate'] or f['drafting']>0 or f['move']) and
            f['trigger_min']<=f['trigger_max'] and geometry(ctx,i)['zone_entry']>=2/3-1e-7
            and pack.rule(i) is None)


def target_terms(ctx,i):
    """Describe the position a skill requires, relative to this running style."""
    f,z = ctx.describe(i),ctx.effect(i)
    text = ctx.text[i]
    ranked = bool(f['rank_gate'])
    a,b = f['trigger_min'],f['trigger_max']
    # The learned displacement is in ranks among nine entrants. Map
    # endpoints without moving the first or last slot outside that scale.
    if ctx.field_size!=9:
        a,b = (1+(rank-1)*8/(ctx.field_size-1) for rank in (a,b))
    leader = bool(z['at_front'] or ranked and b<=2)
    front = ranked and b<=5
    back = ranked and a>=4
    following = f['drafting']>0
    steady = 'continue' in text
    style = ctx.base['style']
    targets = (leader,front and not leader,back,ranked and not (leader or front or back),following)
    offset = clamp(((a+b)/2-(style*2-1))*.25,-1.,1.)
    return (*targets,steady,'is_overtake' in text,not ranked and not following and not steady,bool(f['move']),
            ranked*(a-1)*.25,ranked*(9-b)*.25,ranked*(a-1)*(9-b)*.0625,
            ranked*offset,ranked*offset**2,*(v*(style==1) for v in targets),*(v*(style>=3) for v in targets))


def pace_terms(ctx,pack,inventory,rates,times):
    """Use the start, the approach and only the first three checkpoints.

    Do not condition on the focal skill firing, the final time or the outcome.
    For traffic skills use the pack model's typical rate within a broad
    activation band to reduce noise from small differences on solo draws.
    """
    start = green = opening = pre = traffic = 0.
    for i in inventory:
        f,z = ctx.describe(i),ctx.effect(i)
        if not z['available']:
            continue
        a = geometry(ctx,i)
        if a['zone_entry']>=2/3-1e-7:
            continue
        p = rates.get(i,0.)
        if f['traffic'] and not z['triggers'] and pack.rule(i) is None:
            p = pack.infer(i,.88 if p>.1 else 0.)
        speed = (z['velocity']+z['instant'])*z['duration']*ctx.base['distance']/20000*p
        start += p*(z['start_delay']*.12+z['accel_start']*.45)
        green += p*(z['green_power']*.00055+z['green_wit']*.00045+
                    z['green_speed']*.00059+z['green_guts']*.00018)
        if a['zone_opening_speed'] or z['start'] or f['opening']:
            opening += speed
        pre += speed*(1-a['zone_closing'])
        if f['traffic']:
            traffic += speed*(1-a['zone_closing'])
    return (start,green,opening,pre,traffic,-times[0],-times[1],-times[2])


def traffic_shifts(ctx,pack,inventory,rates):
    """Adjust mixed-field chances using the build's early positioning tools.

    Calibrated on nine-runner mixed fields. A specified field or an explicit
    pressure extreme takes precedence. No opponent, event, skill or card IDs.
    """
    if pack.shape!='mixed' or pack.custom or ctx.style==5:
        return {}
    targets = {}
    for i in inventory:
        f,z = ctx.describe(i),ctx.effect(i)
        if (not f['traffic'] or not z['available'] or z['triggers'] or pack.rule(i) is not None
                or '@' in ctx.text[i] or not f['lot']):
            continue
        if f['near']>=2 and pack.style==1:
            targets[i] = -.11
        elif f['rank_gate'] and geometry(ctx,i)['zone_entry']>=.5:
            if f['trigger_min']==1 and f['trigger_max']<=4:
                targets[i] = .14 if f['trigger_max']==1 else .05
            elif f['trigger_min']>=4 and f['trigger_max']==pack.size:
                targets[i] = -.06
    if not targets:
        return {}
    # Normalize velocity duration to a 2 km race. Exclude the target's
    # contribution even when its opportunity spans several race phases.
    def pace(bag):
        _,green,_,pre,*_ = pace_terms(ctx,pack,bag,rates,(0.,0.,0.))
        return green+pre*2000/ctx.base['distance']
    total = pace(inventory)
    result = {}
    for i,limit in targets.items():
        early = total-pace((i,))
        if early>.30:
            result[i] = limit*clamp(3*(early-.30))
    return result


def opportunity(rate,shift):
    """A bounded residual cannot turn a hard zero or one into a soft gate."""
    if rate<=0. or rate>=1.:
        return rate
    return rate+clamp(shift,-.48*rate,.48*(1-rate))


def changes(ctx,pack,before,after,original,other,n,checkpoints):
    """Return only sizable, plausible shifts, separate from observed solo results.

    The sign is for the second inventory relative to the first. Neither the
    split times nor the predictions are retained from an earlier request.
    """
    if pack.shape=='alone' or n<128 or not checkpoints or len(checkpoints)!=4:
        return []
    common = before & after
    targets = [i for i in sorted(common) if eligible(ctx,pack,i)]
    if not targets:
        return []
    from advisor_solo_position_model import POSITION
    rates = [{i:k/n for i,k in counts.items()} for counts in (original,other)]
    # The caller always supplies first time minus second. Only differences
    # enter this regression, so the time origin can be zero for every split.
    early = pace_terms(ctx,pack,before,rates[0],(0.,0.,0.))
    later = pace_terms(ctx,pack,after,rates[1],tuple(-p['value'] for p in checkpoints[:3]))
    dx = [b-a for a,b in zip(early,later)]
    if max(map(abs,dx[:5]))<.005:
        return []
    results = []
    for i in targets:
        p = pack.infer(i,rates[0].get(i,0.))
        if not .035<p<.965:
            continue
        target = target_terms(ctx,i)
        w = [sum(t*b for t,b in zip(target,row,strict=True)) for row in POSITION['coefficients']]
        change = sum(s*v for s,v in zip(w,dx,strict=True))
        error = sum(abs(s)*v['se'] for s,v in zip(w[-3:],checkpoints[:3]))
        # Suppress extrapolation, large errors on the matched splits, and
        # effects that would require an impossible activation probability.
        if not max(.04,2.58*error)<abs(change)<.10 or not 0<p+change<1:
            continue
        f = ctx.describe(i)
        kind = ('lead' if f['trigger_max']==1 else 'draft' if f['drafting']
                else 'pass' if f['move'] else 'position')
        results.append(dict(target=i,kind=kind,change=round(change,4)))
    return sorted(results,key=lambda r:-abs(r['change']))[:2]
