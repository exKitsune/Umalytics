"""Features shared by offline endurance checks and in-app finalist explanations."""
from math import exp, sqrt

from advisor_solo_context import clamp


MAX_DEBUFFERS = 4


def shortfall(health,risk):
    """Penalize running out early more than coasting the final metre.

    spent is the unconditional mean metres left at depletion (including
    zero for finishers). The worker allows 60 metres in its spurt plan.
    This supplement uses measured trials, including the requested HP
    drain, and never applies an assumed second dose of debuffs.
    """
    severity = health['critical']+health['spent']/60
    return {'balanced':.02,'reliable':.08,'upside':.005}[risk]*min(.8,severity)


def scenarios(ctx):
    """Interactions used when learning the local value of additional stamina."""
    v = ctx.base
    return dict(base=1.,distance=.6*clamp((v['distance']-1920)/620,-1.3,1.3),
                front=.6*v['front'],rear=.5*v['closer'],reserve=.65*clamp(ctx.reserve/5,-1,1))


def validate(params,pack,rivals):
    """Separate an exact HP stress test from the uncertain effect of rivals."""
    value = params.get('debuffers')
    if value is None:
        params.pop('debuffers',None)
    elif type(value)!=int or not 0<=value<=min(rivals,MAX_DEBUFFERS):
        raise ValueError(f'Choose between 0 and {min(rivals,MAX_DEBUFFERS)} rival debuffers.')
    elif params.get('stress') or pack=='alone':
        raise ValueError('Choose either an expected debuffer count or a fixed HP drain.')


def adjust(ctx,weights,count):
    from advisor_solo_rank import TACTICS
    # These synthetic populations widen the calibration range. Give them
    # only a quarter vote so they cannot erase historical recovery tradeoffs.
    for name,weight in TACTICS.get('population',{}).items():
        weights[name] = weights.get(name,0.)+.25*weight
    if count is None:
        return
    # Measure the change from the mix of opponents the base ranker saw.
    # Only stamina and recovery features change. Leave mean and tails intact.
    step = (count-TACTICS['center'])*TACTICS['shrinkage']
    for key,x in scenarios(ctx).items():
        if x:
            for name,weight in TACTICS[key].items():
                weights[name] = weights.get(name,0.)+weight*x*step


def risk(features,count,model):
    from advisor_personalize import predict
    score = predict(model,dict(features,exposure=count))
    return 1./(1.+exp(-clamp(score,-50.,50.)))


def expected_errors(pack,errors):
    sample = 'standard' if pack.size==9 and pack.allies==2 else 'variable'
    cap = min(pack.size-1-pack.allies,MAX_DEBUFFERS)
    # Leave the scores and probabilities intact. Each column has its own
    # mean absolute error estimated on held-event predictions.
    return errors.get(sample+'_by_count',[errors[sample]]*(cap+1))[:cap+1]


def close_call(ctx,pack,inventory,metrics,count,priority):
    """Small tie-breaker for a collapse that is rare in the solo draws.

    With unknown roles, check ordinary traffic and one rival debuffer
    when possible. Ignore the first typical forecast error unless we
    also observe depletion. Both adjustments have independent caps.
    """
    from advisor_solo_endurance_model import ENDURANCE, ERROR
    errors = expected_errors(pack,ERROR)
    counts = range(min(2,len(errors))) if count is None else (count,)
    features = exposure(ctx,pack,inventory,metrics['active'],metrics['health'],metrics['empty'])
    rates = [risk(features,k,ENDURANCE) for k in counts]
    excess = sum(max(0.,v-errors[k]) for k,v in zip(counts,rates))/len(counts)
    cap = {'balanced':.005,'reliable':.009,'upside':.001}[priority]
    return cap*clamp(excess/.15)+corroborated_loss(sum(rates)/len(rates),metrics['empty'],priority,metrics['health'])


def corroborated_loss(rate,empty,priority,health=None):
    """Add a bounded downside when both measurements flag a stamina shortfall.

    Use the smaller of the forecast and the measured rate. Saturate once
    misses are common, since depletion near the line needn't lose the race.
    Fixed drain and solo-only runs are handled by their measured losses.
    """
    limit = {'balanced':.042,'reliable':.06,'upside':.008}[priority]
    frequency = clamp((min(rate,empty)-.01)/.05)
    if priority=='balanced' and health and 'spent' in health and 'critical' in health:
        # Reserve half the penalty for meaningful fades. Use *unconditional*
        # exposure so adding another very late miss cannot improve the score.
        # One 60 m fade in eight draws saturates this part. Keep the forecast
        # cap and leave explicit safety/upside preferences alone.
        exposure = health['critical']+health['spent']/60
        # Where a majority of field runs are forecast to run dry, the
        # solo finish is less representative. Taper the discount rather
        # than charging a second independent forecast penalty.
        discount = min(.5,1-rate)
        frequency -= discount*max(0.,frequency-4*exposure)
    return limit*frequency


def forecast(ctx,pack,inventory,active,row,count):
    """Estimate exhaustion separately from the observed empty-track statistic."""
    from advisor_solo_endurance_model import ENDURANCE, ERROR
    features = exposure(ctx,pack,inventory,active,row['health'],row['empty']/row['samples'])
    end = min(features['rivals'],MAX_DEBUFFERS)
    estimates = [round(risk(features,k,ENDURANCE),4) for k in range(end+1)]
    errors = expected_errors(pack,ERROR)
    return dict(estimates=estimates,count=count,errors=errors,
                typicalError=errors[count] if count is not None else max(errors))


def contrast(ctx,pack,params,bags,panels,health,exhausted,n):
    """Identify material stamina tradeoffs between two *matched* purchases.

    Compare the same debuffer count on both sides. For Auto, choose only
    an endpoint of the tested range and label that assumption. This is a
    scenario comparison, not a significance test or a causal field effect.
    """
    if (pack.shape=='alone' or ctx.base['drain'] or n<64 or
            not all(h and 'width' in h for h in health)):
        return {}
    from advisor_solo_endurance_model import ENDURANCE, ERROR
    cap = min(MAX_DEBUFFERS,pack.size-1-pack.allies)
    expected = params.get('debuffers')
    scenarios = (0,cap) if expected is None else (expected,)
    pair = []
    for inv,observed,state,hits in zip(bags,panels,health,exhausted,strict=True):
        rates = {i:x/n for i,x in observed.items()}
        x = exposure(ctx,pack,sorted(inv),rates,state,hits/n)
        pair.append([risk(x,k,ENDURANCE) for k in scenarios])
    errors = expected_errors(pack,ERROR)
    eligible = [j for j,k in enumerate(scenarios) if abs(pair[0][j]-pair[1][j])>=max(.10,2*errors[k])]
    if not eligible:
        return {}
    index = max(eligible,key=lambda j:abs(pair[0][j]-pair[1][j]))
    first,second = (p[index] for p in pair)
    return dict(exhaustion=dict(count=scenarios[index],before=round(first,4),after=round(second,4)))


def exposure(ctx, pack, inventory, active, health, exhausted):
    """Estimate where the runner may be more or less vulnerable in company.

    Apply the *difference* in opportunity between the time trial and the
    selected field. Never give a second credit for a recovery which was
    already active in the timed runs.
    """
    b = ctx.base
    margin = health['margin']
    delta = spread = heal = speed = cost = 0.
    for i in inventory:
        z = ctx.effect(i)
        if not z['available']:
            continue
        v = z['hp']
        rate = active.get(i,0.)
        moving = (z['velocity']+z['instant'])*z['duration']
        if v==0 and moving==0:
            continue
        p = pack.infer(i,rate)
        if v>0:
            heal += p*v
            spread += p*(1-p)*v*v
        if v<0:
            cost -= p*v
        delta += (p-rate)*v
        speed += (p-rate)*moving
    width = health.get('width') or [0.]*5
    return dict(distance=b['distance'],dirt=int(b['dirt']),ground=b['surface_drag'],
        uphill=b['uphill'],downhill=b['downhill'],run_in=b['run_in'],first=b['first_turn'],
        turns=b['turn_count'],straight=b['straight_count'],style=b['style'],
        front=b['front'],closer=b['closer'],speed=b['speed'],guts=b['guts'],wit=b['wit'],
        stamina=b['stamina'],power=b['power'],reserve=ctx.reserve,full=health['full'],
        margin=margin,gap=health['gap'],spare=health['spare'],skip=health['skip'],
        critical=health['critical'],low=health['vulnerable'],empty=exhausted,
        distance_lost=health['spent'],variation=width[-1],mid=width[1],tail=width[-2],
        adjusted=margin+delta,missing=delta,heal=heal,cost=cost,speed_diff=speed,
        uncertain=sqrt(spread),size=pack.size,allies=pack.allies,rivals=pack.size-1-pack.allies,
        leaders=sum(pack.mix[:2]),same=pack.mix[0 if b['style']==5 else b['style']-1])
