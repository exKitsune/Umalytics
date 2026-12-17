"""Whole-build skill requirements for a single runner in an anonymous pack."""
import re

from advisor_solo_context import random_gold, can_draw, clamp
from advisor_solo_pack import positions, roster_probability, popularity_probability
from advisor_personalize import predict

PHASES = ('start','middle','heal','all','later_half','end_after')


def contributes(ctx,i,target,phase):
    """Keep only possible sources in the phase and before the deadline.

    These are not observed counts. A skill can fire more than once, move
    between phases or draw a location outside the intersection.
    """
    z = ctx.effect(i)
    if not z['available'] or i==target:
        return False
    ctx.describe(i)
    if phase=='heal' and (z['hp']<=0 or z['need_heal']):
        return False
    if phase=='start' and z['need_start'] or phase=='middle' and z['need_middle']:
        return False
    distance = ctx.course['distance']
    bands = dict(start=(0.,distance/6),middle=(distance/6,distance*2/3),
                 end_after=(distance*2/3,distance*5/6),later_half=(distance/2,distance))
    start,end = bands.get(phase,(0.,distance))
    latest = max((b for _,b in ctx.intervals.get(target,())),default=distance)
    end = min(end,latest)
    if end<=start:
        return False
    text = ctx.text[i]
    if z['start_delay'] or (z['start'] and not z['multi'] and ('phase==0' in text or
            any(b.get('rawDuration')==-1 for b in ctx.branches.get(i,())))):
        return start==0.
    if z['need_middle'] and end<=distance/6 or 'activate_count_later_half' in text and end<=distance/2:
        return False
    if 'activate_count_end_after' in text and end<=distance*2/3:
        return False
    if z['need_start'] and phase=='middle' and not z['multi']:
        return False
    # Static phase checks have a small allowance at the end in the
    # simulator. Don't claim a wholly early skill is a mid-race contributor.
    if phase=='middle' and 'phase==0' in text and '@' not in text:
        return False
    if phase=='end_after' and 'phase==1' in text and '@' not in text:
        return False
    areas = ctx.intervals.get(i,[(0.,distance)])
    return any(a<end and b>start for a,b in areas)


def coincident(ctx,source,target):
    """Could another skill fire during this trigger's active window?

    A passive or start-delay correction is spent at the gate. For a
    repeatable or random cast keep the union of all eligible stretches.
    This lists possibilities. Paired deletions establish actual support.
    """
    if source==target or not ctx.effect(source)['available']:
        return False
    windows = ctx.intervals.get(target,())
    z = ctx.effect(source)
    if z['start_delay'] or all(b.get('rawDuration')==-1 for b in ctx.branches.get(source,())):
        return any(lo==0 for lo,_ in windows)
    return any(a<d and b>c for a,b in windows for c,d in ctx.intervals.get(source,()))


def dependencies(ctx,skills):
    """Potential sources for a count, with the current purchase forms."""
    links = []
    forcing = [i for i in skills if random_gold(ctx.metadata.get(str(i),{}))]
    for target in skills:
        if forcing and not ctx.effect(target)['available'] and can_draw(ctx.metadata.get(str(target),{})):
            links.append(dict(target=target,phase='randomGold',need=1,sources=forcing))
        ctx.describe(target)
        text = ctx.text[target]
        if 'is_activate_any_skill==1' in text:
            sources = [i for i in skills if coincident(ctx,i,target)]
            links.append(dict(target=target,phase='coincident',need=1,sources=sources))
        for phase,number in dict.fromkeys(re.findall(r'activate_count_(start|middle|heal|end_after|later_half|all)>=(\d+)',text)):
            need = int(number)
            if not need:
                continue
            sources = [i for i in skills if contributes(ctx,i,target,phase)]
            item = dict(target=target,phase=phase,need=need,sources=sources)
            # A lower tier of the effect can trigger without the count.
            # Barcarole of Blessings is one such two-branch skill.
            if any('activate_count_'+phase+'<=' in c or 'activate_count_'+phase+'<' in c
                   for c in text.split('@')):
                item['boost'] = True
            links.append(item)
    return links


def at_least(rates,need):
    """Poisson binomial tail for reaching an activation count.

    Use a per-source opportunity, not the total number of attempts. A
    second activation is a separate feature in the calibration below.
    """
    if need<=0:
        return 1.
    if len(rates)<need:
        return 0.
    below = [1.]+[0.]*(need-1)
    for p in rates:
        for j in range(need-1,0,-1):
            below[j] = below[j]*(1-p)+below[j-1]*p
        below[0] *= 1-p
    return clamp(1-sum(below))


def source_rates(ctx,i,solo,mix,phase,target,pack=None):
    """Turn a possible region into an opportunity before the target closes."""
    z,f = ctx.effect(i),ctx.describe(i)
    text = ctx.text[i]
    d = ctx.base['distance']
    windows = ctx.intervals.get(i,[(0,d)])
    a,b = dict(start=(0.,d/6),middle=(d/6,d*2/3),later_half=(d/2,d),
               end_after=(d*2/3,d*5/6)).get(phase,(0,d))
    b = min(b,max((v for _,v in ctx.intervals.get(target,())),default=d))
    # Immediate and fixed effects occur on the first eligible metre.
    immediate = z['start_delay'] or any(branch.get('rawDuration')==-1 for branch in ctx.branches.get(i,()))
    overlap = sum(max(0,min(v,b)-max(u,a)) for u,v in windows)
    if immediate:
        share = float(not a)
    elif z['random'] or f['traffic'] or z['multi']:
        total = sum(v-u for u,v in windows)
        share = clamp(overlap/max(1.,total))
    else:
        share = float(bool(windows) and a<=windows[0][0]<b)
    style = ctx.base['style']
    estimate = solo
    if f['traffic']:
        roll = clamp(1-90/max(1,ctx.base['wit']),.2,1.) if f['lottery'] else 1.
        if pack and pack.custom:
            rule = pack.rule(i)
            if rule is not None:
                return share,rule
        roster = roster_probability(text,style,mix)
        popularity = popularity_probability(text) if 'popularity' in text else None
        if roster is not None:
            estimate = roll*roster*f['lot']
        elif popularity is not None:
            estimate = roll*popularity
        elif f['rank_gate'] or f['contact']:
            # One snapshot would undercount repeated opportunities to
            # change position. Calibrate the residual on complete kits.
            hit = (positions(text,style,pack.prior,pack.slots) if pack and pack.custom else
                   positions(text,style,mix))
            estimate = roll*(hit+.32*(1-hit))*f['lot']
            if f['contact']:
                estimate *= .62
            if pack and pack.strength!='typical':
                estimate += pack.relative(i,solo,pack.shape,pack.strength)
    return share,clamp(estimate)


def features(ctx,link,observed,mix,pack=None):
    """No field measurements enter an estimate. Fit only on offline labels."""
    target = link['target']
    need,phase = link['need'],link['phase']
    own = observed.get(target,0.)
    text = ctx.text[target]
    style = ctx.base['style']
    check = ctx.describe(target)
    expected,base = [],[]
    rank = 1.
    if check['rank_gate']:
        rank = (positions(text,style,pack.prior,pack.slots) if pack and pack.custom else
                positions(text,style,mix))
    missing = contact = roster = repeat = mid = early = trailing = late = stat = 0.
    for i in link['sources']:
        f,z = ctx.describe(i),ctx.effect(i)
        solo = observed.get(i,0.)
        share,chance = source_rates(ctx,i,solo,mix,phase,target,pack)
        base.append(share*solo)
        expected.append(share*chance)
        missing += (chance-solo)*share
        contact += f['traffic']*share
        roster += (f['roster'] or f['rivals'])*share
        repeat += z['multi']*share*chance
        early += (z['start'] or f['opening'])*chance
        mid += z['mid']*chance
        trailing += f['rank_gate']*(1-solo)
        late += z['late']*chance
        stat += z['start']*f['traffic']
    yes = at_least(expected,need)
    before = at_least(base,need)
    return dict(own=own,need=need,count=len(base),active=sum(base),possible=sum(expected),
                precursor=yes,spare=at_least(expected,need+1),alone=before,shift=yes-before,missing=missing,
                backup=sum(expected)-need,traffic=contact,roster=roster,repeat=repeat,late=late,early=early,
                mid=mid,trailing=trailing,green=stat,rank=rank,ranked=check['rank_gate'],reference=rank*yes,
                style=style,front=mix[0]+mix[1],ahead=sum(mix[:style-1])+.5*mix[style-1],
                lottery=check['lottery'],distance=ctx.base['distance'],wit=ctx.base['wit'],
                deadline=max((v for _,v in ctx.intervals.get(target,())),default=0.)/ctx.base['distance'],
                optional=bool(link.get('boost')),**{p:p==phase for p in PHASES})


def probability(ctx,link,observed,mix,pack=None):
    from advisor_solo_chain_model import CHAIN
    if not link['sources'] and not link.get('boost'):
        return 0.
    if pack and pack.custom and not link.get('boost'):
        viable = [i for i in link['sources'] if not pack.blocked(i)]
        if len(viable)<link['need'] and not any(ctx.effect(i)['multi'] for i in viable):
            return 0.
    v = features(ctx,link,observed,mix,pack)
    if v['need']>v['count'] and not v['repeat'] and not v['optional'] and not v['own']:
        return 0.
    return clamp(predict(CHAIN,v))


def forecast(ctx,links,observed,mix,pack=None):
    """Update chains only. A lower, unconditional branch is a separate case."""
    return {item['target']:probability(ctx,item,observed,mix,pack) for item in links
            if item['phase'] in PHASES and not item.get('boost')}


def effects(ctx,inv,observed,mix,pack=None):
    """Add the cost of a missed trigger or the benefit of meeting it in traffic.

    For each activation-count condition measure the shift away from the
    isolated baseline and its exposure to the other abilities actually equipped.
    """
    rates = forecast(ctx,dependencies(ctx,inv),observed,mix,pack)
    launch = mid = late = hp = linked = uncertain = 0.
    for i,chance in rates.items():
        z = ctx.effect(i)
        diff = chance-observed.get(i,0.)
        speed = (z['velocity']+z['instant'])*z['duration']*ctx.base['distance']/20000
        impulse = z['accel']*.4+speed
        if z['need_start']:
            launch += z['accel']*.6*diff
        elif z['need_middle']:
            mid += speed*diff
        else:
            late += impulse*diff
        hp += z['hp']*.022*diff
        linked += impulse*chance
        uncertain += (impulse+z['hp']*.022)*chance*(1-chance)
    return dict(chain_start=launch,chain_mid=mid,chain_late=late,chain_hp=hp,chain_active=linked,
                chain_risk=uncertain)
