"""Course-local proposals for CM aces. Only fresh field races determine reported WR."""
from collections import defaultdict
from math import sqrt
import re

from advisor_plans import best_list
from advisor_combinations import recovery_packages, neighbors
from advisor_search import exchange


def branches(c, metadata):
    return [b for form in c.get('forms') or [c['id']]
            for b in metadata.get(str(form),{}).get('branches',())]


def mechanics(c, metadata, style, active):
    """Approximate progress in seconds, conditional on measured activation.

    Catalog magnitudes and durations provide a prior for noisy paired gains.
    Velocity over distance-scaled duration, permanent stats, early and late
    acceleration need quite different scales. Branches can be alternatives.
    """
    value = 0.
    for b in branches(c,metadata):
        condition = b.get('condition','')
        duration = max(0,b.get('rawDuration',0))/10000
        effect = 0.
        for e in b.get('effects',()):
            if e.get('targetType')!=1:
                continue
            t,x = e['type'],e.get('rawValue',0)/10000
            if t in (22,27):
                # Current speed can also help during acceleration.
                effect += x*duration*(.098 if t==22 else .084)
            elif t==31:
                if 'activate_count_start' in condition or 'phase==0' in condition:
                    effect += x*min(1.,duration/1.6)*(.95 if style==1 else .53)
                elif 'phase>=2' in condition or 'phase==2' in condition:
                    effect += x*min(duration,2.4)*.47
                elif 'is_lastspurt' in condition or 'phase_firsthalf_random==2' in condition:
                    effect += x*min(duration,2.4)*.22
                else:
                    effect += .10*x
            elif t in (1,2,3,4,5) and not duration:
                effect += x*(0,.00112,.00015,.00077,.00027,.00048)[t]
            elif t==10:
                effect += (1-x)*(.079 if style==1 else .042)
            elif t==28 and 'phase==0' in condition:
                effect += .04
        value = max(value,effect)
    return value*active


class Pilot:
    """Use the same treatment for a runner and team estimate, including losses."""
    def __init__(self):
        self.samples = defaultdict(list)

    def add(self, sid, full, control):
        # Wins have high variance, especially when teammates can win instead.
        # Bound the leverage of failed spurts and retain actual WR separately.
        t = max(-.45,min(.45,control[5]['seconds']-full[5]['seconds']))
        win = int(full[1]==0)-int(control[1]==0)
        rank = control[1]-full[1]
        team = int(full[0])-int(control[0])
        self.samples[sid].append((t,win,rank,team))
        return t+.25*win+.023*rank

    def estimates(self, by_id, scores, metadata, style, usage):
        prior, local, attack, support = {},{},{},{}
        for i,c in by_id.items():
            rows = self.samples[i]
            n = len(rows)
            rate = scores[i]['activated']/scores[i]['pairs']
            raw = mechanics(c,metadata,style,rate)
            t,win,rank,team = (sum(z)/n for z in zip(*rows))
            err = sqrt(sum((r[0]-t)**2 for r in rows)/n)
            # Vary trust by the measured noise and number of paired draws.
            trust = n/(n+(.75+err*12)**2*18)
            signal = .85*t+.032*rank
            pop = .026*sqrt(max(0.,usage.get(i,0.)))
            # The popularity term is small. Do not systematically discount
            # higher tiers because the lower endpoint is more common.
            amount = raw*(1-trust)+signal*trust
            prior[i] = .82*raw+.18*signal+pop
            local[i] = amount+.18*min(.18,max(-.06,win))*min(1.,sqrt(n/130))+pop*.52
            attack[i] = .52*raw+.34*signal+.51*min(.18,max(-.035,win))+pop
            support[i] = local[i]+.35*min(.12,max(-.06,team))
        return prior,local,attack,support


def trigger_sets(shop, fixed, choices, metadata, budget, values):
    """Reprice complete builds with a trigger and its activators together."""
    available = {c['id']:c for c in choices}
    owned = [{'id':i} for i in shop.get('owned',())]+list(fixed)
    attrs = {}
    triggers = []
    for c in owned+choices:
        sid = c['id']
        phases = set()
        for b in branches(c,metadata):
            cond = b.get('condition','')
            for phase,number in re.findall(r'activate_count_(start|middle|heal)>=(\d+)',cond):
                triggers.append((sid,phase,int(number)))
            types = {e['type'] for e in b.get('effects',()) if e.get('targetType')==1 and e.get('rawValue',0)>0}
            if 9 in types:
                phases.add('heal')
            if 10 in types or b.get('rawDuration')==-1 or 'phase==0&' in cond:
                phases.add('start')
            if any(k in cond for k in ('phase_random==1','phase==1&','phase_laterhalf_random==1','phase_firsthalf_random==1')):
                phases.add('middle')
        attrs[sid] = phases

    for sid,phase,count in dict.fromkeys(triggers):
        need = count-sum(phase in attrs[o['id']] for o in owned if o['id']!=sid)
        if need<1 or need>6:
            continue
        target = [available[sid]] if sid in available else []
        eligible = [c for c in choices if phase in attrs[c['id']] and c['id']!=sid]
        # Try low-cost and high-impact packages, with a spare when possible.
        for exponent,spare in ((1.,0),(0.,0),(1.,1)):
            forced = target.copy()
            groups = {c['group'] for c in forced}
            for c in sorted(eligible,key=lambda c:-values[c['id']]/max(1,c['price'])**exponent):
                if c['group'] not in groups:
                    forced.append(c)
                    groups.add(c['group'])
                    if len(forced)==len(target)+need+spare:
                        break
            left = budget-sum(c['price'] for c in forced)
            if left>=0 and len(forced)==len(target)+need+spare:
                yield [c['id'] for c in forced]+best_list([c for c in choices if c['group'] not in groups],left,values)


def suggest(shop,fixed,choices,metadata,budget,models,model,anchors,known,rng,size,scale,fill):
    """Several independent starting points, then exchanges and crossovers."""
    by_id = {c['id']:c for c in choices}
    prior,local,attack,_ = models
    # Mix large simultaneous changes with small, adjacent upgrades. No
    # proxy here is ever added to a finalist's measured score.
    extra = {}
    def propose(ids,weights=local):
        ids = fill(ids,lambda i:weights[i]/max(1,by_id[i]['price']))
        if ids and ids not in known and len(extra)<size:
            extra[ids] = None
    def add_family(values):
        propose(best_list(choices,budget,values),values)
    for values in models:
        add_family(values)
    for values in (local,prior,attack):
        for ids in trigger_sets(shop,fixed,choices,metadata,budget,values):
            propose(ids,values)
        for ids in recovery_packages(shop,fixed,choices,metadata,budget,values):
            propose(ids,values)
    for values in (local,prior,attack):
        for exponent in (-.24,.24):
            add_family({i:v*(max(1,by_id[i]['price'])/180)**exponent for i,v in values.items()})
    first = list(extra)[:4]
    inspected,options = exchange(first+anchors[:4],by_id,budget,model,local,
                                 set(known)|set(extra),int(100000*scale))
    for ids in options[:int(7*scale)]:
        propose(ids)
    for anchor in anchors[:4]:
        for ids in neighbors(anchor,by_id,budget,local,set(known)|set(extra)):
            old = len(extra)
            propose(ids)
            if len(extra)>old:
                break
    # Draw perturbations once per endpoint, then solve the grouped budget
    # exactly. This allows several jointly funded changes in one proposal.
    for j in range(min(3*size,160)):
        if len(extra)>=size:
            break
        base = models[j%len(models)]
        a = rng.choice(anchors[:6])
        b = rng.choice(first or anchors[:6])
        radius = rng.uniform(.004,.019)
        carry = rng.uniform(.0,.035)
        values = {i:v+rng.gauss(0,radius)+carry*((i in a)+(i in b)) for i,v in base.items()}
        if j<36 or len(by_id)<55:
            add_family(values)
        else:
            propose([],values)
    return list(extra),inspected


def reallocate(tournament,models,by_id,budget,seen,leaders):
    """Propose new purchases using only completed training heats.

    Fit the unexplained part of whole-build performance, shrinking toward
    the omission pilot. Centering in Tournament already accounts for the
    difficulty of each field. Cap the weight of returning leaders.
    """
    ledger = tournament.history
    if len(ledger)<8 or len(by_id)>128 or not leaders:
        return
    prior,local,attack,_ = models
    base = {i:.24*prior[i]+.51*local[i]+.25*attack[i] for i in by_id}
    weights,errors = [],[]
    features = {i:[] for i in by_id}
    for j,(ids,(solo,group,seconds,rank,n)) in enumerate(ledger.items()):
        weights.append(min(2.,n/100))
        value = (.48*solo+.24*group-.67*seconds-.058*rank)/n
        errors.append(value-sum(base[i] for i in ids))
        for i in ids:
            features[i].append(j)
    total = sum(weights)
    values = base.copy()
    for _ in range(7):
        offset = sum(v*w for v,w in zip(errors,weights))/total
        errors = [e-offset for e in errors]
        for i,rows in features.items():
            if rows:
                residual = sum(errors[j]*weights[j] for j in rows)-5*(values[i]-base[i])
                correction = residual/(5+sum(weights[j] for j in rows))
                values[i] += correction
                for j in rows:
                    errors[j] -= correction

    # Price an upgrade together with its funding. Force only the incoming
    # tier. The grouped knapsack can downgrade several other skills at once.
    choices = list(by_id.values())
    anchor = leaders[0]
    held = {by_id[i]['group']:i for i in anchor}
    used = set()
    penalty = dict.fromkeys(by_id,0.)
    for _ in range(7):
        w = {i:val-penalty[i] for i,val in values.items()}
        ids = tuple(sorted(best_list(choices,budget,w)))
        for i in ids:
            penalty[i] += .003
        if ids and ids not in seen and ids not in used:
            used.add(ids)
            yield ids
            if len(used)>=4:
                break
    def potential(c):
        i = c['id']
        old = held.get(c['group'])
        cost = c['price']-(by_id[old]['price'] if old else 0)
        return values[i]-values.get(old,0)-.00015*cost
    tiers = sorted((c for c in choices if c['id'] not in anchor and
                    (c['group'] in held or c.get('gold'))),key=potential,reverse=True)
    keep = {i:v+.014*(i in anchor) for i,v in values.items()}
    for c in tiers[:6]:
        others = [o for o in choices if o['group']!=c['group']]
        basket = best_list(others,budget-c['price'],keep)
        ids = tuple(sorted([c['id'],*basket]))
        if ids not in seen and ids not in used:
            used.add(ids)
            yield ids
            if len(used)>=6:
                return


def field_scores(order, samples, n):
    """Estimate early strength using near misses on the same field.

    Credit time gained when winning was feasible. Limit the influence of
    stamina collapses and separate consistent small gains from the upper tail.
    """
    size = len(order)
    pace = [0.]*size
    times = [[] for _ in order]
    for start in range(0,len(samples),size):
        draw = samples[start:start+size]
        clock = sorted(v[0] for v in draw)
        middle = clock[size//2]
        chance = sum(v[1]==0 for v in draw)/size
        weight = .27+.32*chance+.22*sqrt(chance*(1-chance))
        for j,(t,place,_,_) in enumerate(draw):
            times[j].append(t)
            gap = max(-.43,min(.43,middle-t))
            pace[j] += weight*gap+.087*(gap>.10)-.116*(gap<-.10)+.095*(place<=1)
    for j,row in enumerate(times):
        row.sort()
        pace[j] -= n*(.09*row[n//10]+.07*row[n//2])
    middle = sum(pace)/size
    return {ids: (pace[j]-middle)/n for j,ids in enumerate(order)}


def finish_chances(order, samples):
    """Estimate how often each finish would beat other fields in this heat.

    Each field contributes one median rival threshold, regardless of how
    many candidates it has. Team credit requires beating a rival who also
    beat both allies. Actual finishes against the matched field still carry
    blocking and pacing interactions. Validation only counts wins.
    """
    from bisect import bisect_right
    count = len(order)
    thresholds, cover = [], []
    for j in range(0,len(samples),count):
        row = samples[j:j+count]
        cutoff = sorted(t+r for t,_,r,_ in row)[count//2]
        teammate = sorted(t+a for t,_,_,a in row)[count//2]
        thresholds.append(min(cutoff,teammate))
        if cutoff<teammate:
            cover.append(cutoff)
    thresholds.sort()
    cover.sort()
    n = len(thresholds)
    solo, group = dict.fromkeys(order,0.),dict.fromkeys(order,0.)
    def near(gap):
        return .5+.5*gap/sqrt(.0484+gap*gap)
    for k,(seconds,_,rival,ally) in enumerate(samples):
        ids = order[k%count]
        # Integrate each time over the observed distribution, also allowing
        # a smooth margin around the actual opponent and ally in this race.
        solo[ids] += .65*(n-bisect_right(thresholds,seconds))/n+.35*near(min(rival,ally))
        group[ids] += .65*(len(cover)-bisect_right(cover,seconds))/n+.35*near(rival-min(0.,ally))
    for values in (solo,group):
        origin = sum(values.values())/count
        for ids in values:
            values[ids] = (values[ids]-origin)/n
    return solo,group


def independent_contenders(ordered, selection, masks, n, width, weight):
    """Keep finalists that win different draws within statistical uncertainty.

    Estimate paired variance by XOR on small bitsets. Compare each challenger
    with the most similar retained outcome. Never promote a duplicate just
    because its skill names or SP costs differ.
    """
    if len(ordered)<=width or len(ordered)<3 or not n:
        return
    # Reserve the top score and each objective leader. Only materialize
    # outcomes for contenders within reach, even in a long custom run.
    opponents = ordered[:min(36,len(ordered))]
    options = opponents[3:]
    distinct = dict.fromkeys(options, float('inf'))
    def compare(a):
        p,q = masks[a]
        for b in options:
            r,s = masks[b]
            var = .65*(p^r).bit_count()+.35*(q^s).bit_count()
            distinct[b] = min(distinct[b],sqrt(var)/n)
    for a in ordered[:3]:
        compare(a)
    for j in range(3,min(width,len(opponents))):
        chosen = max(options,key=lambda k:selection[k]+weight*distinct[k])
        options.remove(chosen)
        if ordered[j]!=chosen:
            ordered.remove(chosen)
            ordered.insert(j,chosen)
        compare(chosen)


class Tournament:
    """Accumulate matched, centered evidence instead of forgetting earlier heats."""
    def __init__(self, team, *, shared=False):
        self.team = team
        self.shared = shared
        self.history = defaultdict(lambda:[0.]*5)
        self.intensive = False
        self.approx = None
        self.expected = defaultdict(lambda:[0.,0.])
        self.anchor = None
        self.heats = 0
        self.masks = None

    def heat(self, order, results):
        count = len(order)
        wins = dict.fromkeys(order,0)
        personal = dict(wins)
        team = dict(wins)
        times = dict(wins)
        ranks = dict(wins)
        n = 0
        laps = [] if self.intensive else None
        self.heats += 1
        self.masks = {k:[0,0] for k in order} if self.intensive and self.heats>=2 else None
        for idx,rec in enumerate(results):
            ids = order[idx%count]
            won,place,_,_,value,detail = rec[:6]
            wins[ids] += value
            team[ids] += int(won)
            personal[ids] += int(place==0)
            times[ids] += detail['seconds']
            ranks[ids] += place
            if self.masks:
                mask = self.masks[ids]
                mask[0] = (mask[0]<<1) | int(place==0)
                mask[1] = (mask[1]<<1) | int(won)
            if laps is not None:
                laps.append((detail['seconds'],place,detail.get('rival'),detail.get('partner')))
            n += 1
        if not n or n%count:
            raise ValueError('Incomplete race heat.')
        n //= count
        self.draws = n
        # Center each fresh set of races against the returning anchors so
        # an easy block cannot swamp a proposal made in a later heat.
        common = [ids for ids in order if ids in self.history] or order
        for j,source in enumerate((personal,team,times,ranks)):
            origin = sum(source[k] for k in common)/len(common)
            old = sum(self.history[k][j]/max(1,self.history[k][4]) for k in common if self.history[k][4])/len(common)
            for k in order:
                self.history[k][j] += source[k]-origin+n*old
        for k in order:
            self.history[k][4] += n
        if self.intensive:
            pace = sum(personal.values())/(n*count)
            slope = max(.06,(pace*(1-pace))**.5)
            edge = field_scores(order,laps,n)
            measured = all(v[2] is not None and v[3] is not None for v in laps)
            if measured:
                for j,values in enumerate(finish_chances(order,laps)):
                    origin = sum(values[k] for k in common)/len(common)
                    old = sum(self.expected[k][j]/max(1,self.history[k][4]-n) for k in common)/len(common)
                    for k in order:
                        self.expected[k][j] += n*(values[k]-origin+old)
            base = {ids:sum(self.approx[i] for i in ids) for ids in order}
            origin = sum(base.values())/count
        def scores(ids):
            solo,group,seconds,place,total = self.history[ids]
            # Finish time and position are low-noise early signals. Their
            # contribution falls as the number of actual wins increases.
            w = 170/(total+170)
            speed = -(.31*seconds+.045*place)
            if self.intensive:
                w = 740/(total+740)
                face = min(.52,125/(total+170))
                speed = -(.22*seconds+.028*place)*slope
                speed += edge[ids]*slope*total
                gain = min(.30,max(-.30,base[ids]-origin))
                # The pilot can miss a conditional late acceleration that
                # rarely changes mean time but decides a meaningful win.
                ace = (1-.78*w)*solo+w*(speed+face*gain*slope*total)
            else:
                ace = (1-.75*w)*solo+w*speed
            if self.intensive:
                weight = .24+.26*(1-w)
                group = weight*group+(1-weight)*ace
            else:
                group = (.26+.34*(1-w))*group+(.74-.34*(1-w))*ace
            if self.intensive and measured:
                weight = .42*w
                estimate,assist = self.expected[ids]
                ace = (1-weight)*ace+weight*estimate
                group = (1-weight)*group+weight*assist
            return ace/total,group/total
        self.anchor = max(order,key=lambda k:scores(k)[0])
        if self.shared:
            # Keep both objectives on identical opponents. A strong ally can
            # supply a team win regardless of the focal runner's purchase.
            estimates = {k:scores(k) for k in order}
            self.group = {k:v[1] for k,v in estimates.items()}
            return wins,{k:.70*a+.30*b for k,(a,b) in estimates.items()},team,personal
        return wins,{k:scores(k)[int(self.team)] for k in order},team,personal

    def rank(self,order,selection):
        ordered = sorted(order,key=selection.get,reverse=True)
        if self.shared:
            # Both contenders stay within the four finalist slots.
            for best in (self.anchor,max(order,key=self.group.get)):
                if best not in ordered[:3]:
                    ordered.remove(best)
                    ordered.insert(2,best)
            if self.masks:
                independent_contenders(ordered,selection,self.masks,self.draws,
                                       8 if self.heats==2 else 4,
                                       .80 if self.heats==2 else .45)
        elif self.team and self.anchor not in ordered[:3]:
            ordered.remove(self.anchor)
            ordered.insert(2,self.anchor)
        return ordered
