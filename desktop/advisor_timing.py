"""Timing and trigger estimates used only to nominate full race candidates."""
import re
from itertools import combinations
from bisect import bisect_right

from advisor_plans import frontier


def trigger_times(condition, course):
    """Approximate progress at activation, conditional on a successful cast.

    Quantiles are used only to price a handful of timing-dependent packages.
    The simulator independently samples actual windows for each race.
    """
    d = course['distance']
    def region(a, b):
        return tuple((a+(b-a)*f)/d for f in (.125, .375, .625, .875))
    if 'activate_count_end_after' in condition:
        return (.84, .875, .90, .96)
    if 'activate_count_end' in condition:
        return (.69, .735, .795, .88)
    match = re.search(r'remain_distance<=(\d+)', condition)
    if match:
        return (1-int(match[1])/d,)
    match = re.search(r'distance_rate_after_random==(\d+)', condition)
    if match:
        return region(d*int(match[1])/100, d)
    match = re.search(r'phase_(firsthalf_|laterhalf_)?random==([0-3])', condition)
    if match:
        phase = int(match[2])
        a,b = [0, d/6, 2*d/3, 5*d/6, d][phase:phase+2]
        if match[1] == 'firsthalf_':
            b = (a+b)/2
        elif match[1]:
            a = (a+b)/2
        return region(a,b)
    floor = d/6 if 'phase==1' in condition else 0
    match = re.search(r'distance_rate>=(\d+)', condition)
    if match:
        floor = max(floor,d*int(match[1])/100)
    if 'accumulatetime>=10' in condition:
        floor = max(floor,195)
    corners = course.get('corners', ())
    if 'corner_random' in condition:
        # First matching corner among alternative triggers.
        numbers = {int(i) for i in re.findall(r'corner_random==(\d+)', condition)}
        for j,c in enumerate(corners):
            if (1 in numbers and len(numbers)==4 and j==max(0,len(corners)-4)
                    or len(numbers)<4 and j+5-len(corners) in numbers):
                return region(c['start'],c['start']+c['length'])
    if 'corner!=0' in condition:
        areas = [(c['start'],c['start']+c['length']) for c in corners]
    elif 'corner==0' in condition:
        areas = [(s['start'],s['end']) for s in course.get('straights',())]
    elif 'slope==' in condition:
        direction = -1 if 'slope==2' in condition else 1
        areas = [(s['start'],s['start']+s['length']) for s in course.get('slopes',())
                 if s['slope']*direction>0]
    else:
        return region(max(floor,d*.23),d*(.66 if 'phase==1' in condition else .8))
    for a,b in areas:
        if b>floor:
            return (max(floor,a)/d,)
    return (1.,)


def nth_activation(casts, need, distance, floor=0.):
    """Probability of reaching a trigger and its overlap with late acceleration.

    Each offer can fire once. With each distinct time, convolve the Bernoulli
    probabilities of casting by that point, then difference successive CDFs.
    """
    if len(casts)<need or not 1<=need<=6:
        return 0.,0.
    reached,fit = 0.,0.
    for t in sorted({v for _,times in casts for v in times}):
        less = [1.]+[0.]*(need-1)
        for rate,times in casts:
            p = rate*sum(z<=t for z in times)/len(times)
            for i in range(need-1,0,-1):
                less[i] = (1-p)*less[i]+p*less[i-1]
            less[0] *= 1-p
        now = 1-sum(less)
        # Early casts can overlap the phase boundary. Very late casts waste
        # acceleration but keep some value from velocity and recovery.
        delta = (max(floor,t)-2/3)*distance
        window = max(0.,1-abs(delta)/(distance*.105 if delta<0 else 112))
        fit += (now-reached)*window
        reached = now
    return reached,fit

def packages(profile, models, limit):
    """Solve the non-recovery part of the shop once at every useful SP total.

    Compare affordable sets of casts with different failure probabilities,
    trigger timings and HP reserves. A heal that replaces an owned tier
    replaces its activation too. Current rules are read from the catalog.
    """
    ctx = profile.ctx
    options, prices = profile.by_id, {i:c['price'] for i,c in profile.by_id.items()}
    attrs = {i:ctx.effect(form) for i,form in profile.form.items()}
    own = {i:ctx.effect(i) for i in profile.owned}
    heal = {i for i,a in attrs.items() if a['hp']>0 and not a['need_heal']}
    if not heal:
        return
    required = max([a['need_heal'] for a in own.values()]+[0])
    if not required and ctx.reserve>8 and not any(profile.health.get(i,0)>.045 for i in heal):
        return
    groups = {options[i]['group'] for i in heal}
    candidates = [i for i,c in options.items() if c['group'] in groups]
    # Keep the working set bounded for large and future catalogs.
    if len(candidates)>12:
        candidates = sorted(candidates,key=lambda i:-models[1][i]/max(1,prices[i]))[:12]
        groups = {options[i]['group'] for i in candidates}
    rest = [c for c in options.values() if c['group'] not in groups]
    def times(form):
        doc = ctx.metadata.get(str(form),{})
        cond = '@'.join(b.get('condition','') for b in doc.get('branches',()))
        return trigger_times(cond,ctx.course)
    dist = ctx.course['distance']
    possible = {i:(profile.activation_rate[i],times(profile.form[i])) for i in candidates if i in heal}
    base = {i:(min(.98,max(.3,1-90/max(1,profile.stats['wisdom']))),times(i))
            for i,v in own.items() if v['hp']>0 and not v['need_heal']}
    packages = []
    # A trigger can have a minimum progress condition as well as an
    # activation count. Only the last needed recovery moves its timing.
    floor = 0.
    for i,a in own.items():
        if a['need_heal']==required and required:
            for b in ctx.metadata.get(str(i),{}).get('branches',()):
                for p in re.findall(r'distance_rate>=(\d+)',b.get('condition','')):
                    floor = max(floor,int(p)/100)
    cost = {}
    for i in candidates:
        a = attrs[i]
        # Estimate movement of recovery hybrids separately from the HP.
        cost[i] = (.045*a['travel']+.18*a['accel'])*profile.activation_rate[i]
    for size in range(min(len(groups),max(2,required+1),5)+1):
        for ids in combinations(candidates,size):
            if len({options[i]['group'] for i in ids})!=size:
                continue
            left = profile.budget-sum(prices[i] for i in ids)
            if left<0:
                continue
            replaced = {profile.replaces[i] for i in ids}
            casts = [c for i,c in base.items() if i not in replaced]
            purchases = [i for i in ids if i in possible]
            casts.extend(possible[i] for i in purchases)
            need = max([required]+[attrs[i]['need_heal'] for i in ids])
            if len(casts)<need:
                continue
            chance,fit = nth_activation(casts,need,dist,floor) if need else (0.,0.)
            gain = sum(possible[i][0]*attrs[i]['hp'] for i in purchases)
            gain += sum(v[0]*own[i]['hp'] for i,v in base.items() if i not in replaced)
            bucket = (min(len(casts),need+1),int(gain>=3.2),int(fit>.23))
            if need:
                # Include alternatives in which a different recovery sets
                # the trigger. A fourth cast can move a three-cast unique
                # too early and still act as a backup on a failed check.
                bucket += (tuple(sorted(options[i]['group'] for i in purchases)),)
            packages.append((ids,left,gain,chance,fit,bucket))
    picks = {}
    for j,values in enumerate(models[:3]):
        frontier0 = frontier(rest,profile.budget,values)
        ordered = sorted(frontier0)
        best = {}
        for pack,left,gain,chance,fit,bucket in packages:
            pos = ordered[bisect_right(ordered,left)-1]
            score,items = frontier0[pos]
            amount = max(.0,min(10.,3-ctx.reserve+ctx.base['drain']*.35))
            score += (.095,.14,.07)[j]*chance+(.26,.36,.13)[j]*fit
            score += (.019,.035,.01)[j]*min(gain,amount)
            for i in pack:
                if i not in heal:
                    score += values[i]
                else:
                    direct = min(.15,cost[i])
                    if required:
                        score += direct if j!=2 else .66*direct+.34*min(.07,values[i])
                    else:
                        score += direct if j==1 else .45*direct+.55*min(.09,values[i])
            ids = tuple(sorted(pack+items))
            if ids and (bucket not in best or best[bucket][0]<score):
                best[bucket] = score,ids
        for rank,(_,ids) in enumerate(sorted(best.values(),reverse=True)):
            picks[ids] = min(picks.get(ids,1e6),rank*3+j)
    yield from sorted(picks,key=picks.get)[:limit]
