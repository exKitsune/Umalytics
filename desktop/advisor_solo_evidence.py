"""Traceable explanations for a completed Custom race build.

Only observed counters, measured outcomes, catalog predicates and estimated
opportunities are surfaced. Never convert a pack score into a win rate.
"""
from advisor_solo_health import Health, RecoveryPanel, early_recovery
from advisor_solo_draws import matched
from advisor_solo_endurance import contrast
from collections import Counter
from itertools import combinations
from math import comb

from advisor_comparison import Difference, fast_decile
from advisor_plans import planner
from advisor_settings import constraints
from advisor_solo_context import clamp, random_gold, gate_names, variable_cost
from advisor_solo_links import PHASES, dependencies, forecast
from advisor_solo_pack import Pack, profile, popularity_probability, post_count
from advisor_solo_position import changes as position_changes, opportunity, traffic_shifts


def tags(ctx,form):
    info,z = ctx.describe(form),ctx.effect(form)
    text = ctx.text[form]
    if not z['available']:
        return ['unavailable']
    result = []
    if z['start_delay']:
        result.append('delay')
    if z['accel_start']:
        result.append('launch')
    if z['accel_late'] or (z['accel'] and info['approach']):
        result.append('kick')
    if z['hp']>0:
        result.append('recover')
    elif z['hp']<0:
        result.append('spendsHp')
    if z['velocity'] or z['instant']:
        if z['late'] or info['approach']:
            result.append('finish')
        elif z['mid'] or info['opening']:
            result.append('position')
        else:
            result.append('velocity')
    if any(z['green_'+stat] for stat in ('speed','stamina','power','guts','wit')):
        result.append('passive')
    if z['lane']:
        result.append('lane')
    if z['rival_hp'] or z['rival_speed']:
        result.append('rivals')
    if 'post_number' in text:
        result.append('post')
    if 'same_skill_horse_count==1' in text:
        result.append('unique')
    elif 'same_skill_horse_count>=5' in text:
        result.append('shared')
    elif 'running_style_equal_popularity_one' in text:
        result.append('styleFavorite')
    if info['roster']:
        result.append('roster')
    if 'popularity' in text:
        result.append('popularityOnly' if popularity_probability(text) is not None else 'favorite')
    if info['drafting']:
        result.append('behind')
    if info['behind'] or 'bashin_diff_behind' in text:
        result.append('chased')
    if info['blocked']:
        result.append('blocked')
    if info['move']:
        result.append('pass')
    if z['at_front']:
        result.append('lead')
    elif info['rank_gate']:
        result.append('rank')
    if 'slope==' in text or 'slope_random' in text:
        result.append('slope')
    if 'corner' in text:
        result.append('corner')
    if 'straight' in text or 'corner==0' in text:
        result.append('straight')
    if info['traffic'] and not any(k in result for k in
            ('lead','rank','blocked','pass','roster','post','favorite','behind','chased')):
        result.append('traffic')
    return result


def rounded_chance(x):
    # Keep a rare chance distinct from a proven impossibility in the UI.
    return round(x,4) if .0001<=x<=.9999 else x


def count_bonus(skill_count):
    # GlobalSim value usage 2 counts learned rows other than the skill
    # itself. This is independent of how many of them actually activate.
    return min(20,max(0,skill_count-1))


def scales_with_count(ctx,form):
    ctx.effect(form)
    branches = ctx.branches.get(form,ctx.metadata.get(str(form),{}).get('branches',()))
    return any(effect.get('valueUsage')==2 for branch in branches for effect in branch.get('effects',()))


def count_change(ctx,before,after):
    """Use the final inventories, including restored and evolved tiers."""
    start,end = count_bonus(len(before)),count_bonus(len(after))
    if start==end:
        return {}
    shared = [i for i in sorted(before & after) if scales_with_count(ctx,i)]
    return dict(countChange=dict(targets=shared,before=start,after=end)) if shared else {}


def details(search,row,participant,scores):
    ctx = search.ctx
    inv = [s['id'] for s in participant['uma']['skills']]
    ids = {search.endpoint(i,inv):i for i in row['ids']}
    locks = search.current_locks if row['label']=='Your plan' else search.locked
    links = dependencies(ctx,inv)
    chains,extra = {},{}
    if search.pack.shape!='alone':
        from advisor_solo_chain_model import ERROR
        observed = {int(k):v/row['samples'] for k,v in row['activations'].items()}
        shifts = traffic_shifts(ctx,search.pack,inv,observed)
        if (row.get('health') or {}).get('width') and not ctx.base['drain'] and row['samples']>=64:
            import advisor_solo_endurance as endurance
            extra['endurance'] = endurance.forecast(ctx,search.pack,inv,observed,row,search.params.get('debuffers'))
        panels = [forecast(ctx,links,observed,p.mix,p) for p in (search.pack,search.front,search.late)]
        for link in links:
            i = link['target']
            if i in panels[0]:
                current,front,late = (round(panel[i],4) for panel in panels)
                chains[i] = dict(opportunity=current,front=front,late=late,chain=True,
                                 typicalError=ERROR.get(link['phase']) if ctx.field_size==9 and search.pack.strength=='typical' else None)
    checks = {}
    for form in inv:
        info = ctx.describe(form)
        z = ctx.effect(form)
        key = ids.get(form)
        solo = row['activations'].get(str(form),0)/row['samples']
        item = dict(form=form,tags=tags(ctx,form),fieldSize=ctx.field_size)
        if scales_with_count(ctx,form):
            item['countBonus'] = count_bonus(len(inv))
        if 'post' in item['tags']:
            count = post_count(ctx.text[form],ctx.field_size)
            if count is not None:
                item['posts'] = [count,ctx.field_size]
        targets = search.pack.rival_targets(form)
        if targets is not None:
            item['rivalTargets'] = targets
        same = search.pack.same_style(form)
        if same:
            item['sameStyle'] = same
        if any(link['phase']=='randomGold' and link['target']==form for link in links):
            item['tags'] = ['randomGold']
        elif random_gold(ctx.metadata.get(str(form),{})):
            item['tags'].append('drawGold')
        regions = ctx.intervals.get(form)
        distance = ctx.course['distance']
        if regions and 'randomGold' not in item['tags'] and sum(b-a for a,b in regions)<.96*distance:
            item['distance'] = distance
            item['windows'] = [[round(a),round(b)] for a,b in regions]
            item['lateStart'] = round(2*distance/3)
        if key is not None:
            item.update(purchase=key,price=search.prices[key])
            if key in locks:
                item['locked'] = True
        if info['rank_gate']:
            # Skip a misleading single band when branches have different
            # position checks or the narrower band only improves the effect.
            gates = [gate_names(c,ctx.field_size) for c in ctx.text[form].split('@')]
            bands = {(g.get('first',1),g.get('last',ctx.field_size)) for g in gates}
            if len(bands)==1 and info['trigger_min']<=info['trigger_max']:
                item.update(first=info['trigger_min'],last=info['trigger_max'])
            else:
                item['tags'] = [tag for tag in item['tags'] if tag not in ('rank','lead')]
                item['tags'].append('multiple')
        if z['hp']>0:
            item['recovery'] = round(z['hp'],3)
        elif z['hp']<0:
            item['hpCost'] = round(-z['hp'],3)
            costs = variable_cost(ctx.branches.get(form,()))
            if costs:
                item['costRolls'] = costs
        if z['accel_window'] and z['accel']>0:
            item['window'] = round(z['accel_window']/z['accel'],3)
        if form in chains:
            item.update(chains[form])
        elif info['traffic'] and search.pack.shape!='alone' and z['available']:
            # Use the final inventory's readings consistently across all three
            # shapes, including manual and learned skills without a pilot.
            base = search.pack.infer(form,solo)
            shift = shifts.get(form,0.)
            item['opportunity'] = opportunity(base,shift)
            if abs(item['opportunity']-base)>=.03:
                item['paceShift'] = round(item['opportunity']-base,4)
            from advisor_solo_pressure import PRESSURE
            if PRESSURE.get('conditions') and search.pack.rule(form) is None:
                if ctx.field_size==9:
                    from advisor_solo_pressure import TYPICAL_ERROR as errors
                else:
                    from advisor_solo_field_model import ERROR as errors
                typical = errors.get(profile(ctx,form))
                if typical is not None and search.pack.strength=='typical':
                    item['typicalError'] = typical
                shape = search.pack.shape
                neutral = search.pack.reference(form,solo,shape)
                levels = [rounded_chance(opportunity(clamp(neutral+search.pack.relative(form,solo,shape,level)),shift))
                          for level in ('weaker','typical','stronger')]
                if max(levels)-min(levels)>=.03:
                    item['byStrength'] = levels
            item['opportunity'] = rounded_chance(item['opportunity'])
            item['front'] = rounded_chance(search.front.infer(form,solo))
            item['late'] = rounded_chance(search.late.infer(form,solo))
        if z['rival_hp'] or z['rival_speed']:
            item['targetsRivals'] = True
        checks[str(form)] = item
    return dict(skills=checks,links=links,**extra,**search.reasons.get(row['label'],{}))


def comparisons(variants,shop,career,metadata,search_gold=None):
    """One legal control per purchase. Revalidate all evolution conditions."""
    checkout = planner(shop,career,metadata).checkout
    for j,(label,ids,_,runner) in enumerate(variants):
        buy = (planner(shop,career,metadata,search_gold).checkout
               if search_gold is not None and label.startswith('Build ') else checkout)
        if label=='Recorded':
            continue
        inv = {s['id'] for s in runner['uma']['skills']}
        for i in ids:
            form = next((c['evo'] for c in shop['choices'] if c['id']==i and c.get('evo') in inv),i)
            base = buy([k for k in ids if k!=i])[0]
            before = {s['id'] for s in base['uma']['skills']}
            yield j,i,form,base,sorted(inv-before-{form}),sorted(before-inv)


class Timing:
    """Only compare cast times on the same draws where both versions fired."""
    def __init__(self,targets):
        self.samples = {target:Difference() for target in targets}
        self.together = Counter()
        self.initial = Counter()

    def add(self,before,after):
        for i,change in self.samples.items():
            if i in before and i in after:
                self.together[i] += 1
                self.initial[i] += before[i]
                change.add(after[i]-before[i],self.together[i])

    def summary(self,i):
        n = self.together[i]
        if n<2:
            return {}
        x = self.samples[i]
        if abs(x.avg)<max(.05,1.96*x.error(n)):
            return {}
        return dict(together=n,seconds=self.initial[i]/n,shift=x.avg)


class Checkpoints:
    """Positive means the selected version reached this marker sooner.

    Use paired draws at each marker. Never subtract two independent means
    and assume the errors are independent. Hold just four running moments.
    """
    def __init__(self):
        self.n = 0
        self.differences = [Difference() for _ in range(4)]

    def add(self, selected, control):
        for a, b in zip(getattr(selected, 'splits', ()), getattr(control, 'splits', ())):
            self.n += 1
            for diff, x, y in zip(self.differences, a, b):
                diff.add(y-x, self.n)

    def result(self, n):
        if n != self.n or n < 2:
            return {}
        return dict(checkpoints=[dict(value=d.avg, se=d.error(n)) for d in self.differences])


class Removal:
    """Accumulate moments for one omission in a bounded amount of memory."""
    def __init__(self,i,form,changed,restored,links,ctx=None):
        self.item = dict(id=i,form=form,changed=changed,restored=restored)
        # For an equipped heal the reference is its own matched omission.
        # Never credit the same HP twice or assume a restored white is absent.
        hp = early_recovery(ctx,form) if ctx and not (restored or changed) else None
        self.cover = RecoveryPanel([hp]) if hp else None
        self.related = tuple(dict.fromkeys(t['target'] for t in links
            if form in t['sources'] and t['target'] not in changed))
        self.original,self.control = Counter(),Counter()
        self.timing = Timing(self.related)
        self.changes = TriggerChanges(self.related,2)
        self.diff = Difference()
        self.n = self.total = self.empty = self.faster = self.slower = self.initial_empty = 0
        self.before, self.after = Health(), Health()
        self.checkpoints = Checkpoints()

    def add(self,rows,controls):
        if len(controls)!=len(rows):
            raise ValueError('Incomplete custom race check.')
        self.before.add(rows)
        self.after.add(controls)
        if self.cover:
            self.cover.add(controls)
        self.checkpoints.add(rows, controls)
        for a,b in zip(rows,controls):
            self.n += 1
            change = b[0]-a[0]
            self.diff.add(change,self.n)
            # A centisecond, with tolerance for subtraction at the threshold.
            self.faster += change >= .01-1e-8
            self.slower += change <= -.01+1e-8
            self.total += b[0]
            self.initial_empty += a[1]
            self.empty += b[1]
            self.original.update(a[2].keys())
            self.control.update(b[2].keys())
            self.timing.add(a[2],b[2])
            if self.related:
                self.changes.add((a[2],b[2]))

    def finish(self):
        if self.n<2:
            raise ValueError('Incomplete custom race check.')
        impact = [dict(target=k,withSkill=self.original[k],without=self.control[k],
                       clear=self.changes.clear(k,[self.original[k],self.control[k]],self.n),
                       **self.timing.summary(k)) for k in self.related]
        if self.cover and (result := self.cover.result(self.n)):
            self.item['recovery'] = result
        if self.before.n == self.after.n == self.n:
            self.item.update(fullSpurt=self.before.full,withoutSpurt=self.after.full,
                             earlyEmpty=self.before.critical,withoutEarly=self.after.critical)
        return dict(self.item,active=self.original[self.item['form']],value=self.diff.avg,
                    se=self.diff.error(self.n),without=self.total/self.n,empty=self.empty,links=impact,
                    faster=self.faster,slower=self.slower,**self.checkpoints.result(self.n))

    def explain(self,ctx,pack,params,bags):
        item = self.finish()
        item.update(count_change(ctx,*bags))
        if pack.shape!='alone':
            panels = [self.original,self.control]
            add_estimates(item,ctx,pack,bags,panels,self.n)
            health = [s.result(self.n) for s in (self.before,self.after)]
            item.update(contrast(ctx,pack,params,bags,panels,health,[self.initial_empty,self.empty],self.n))
        return item


def difference(i,form,changed,restored,rows,controls,links,search,runner,control):
    trial = Removal(i,form,changed,restored,links,search.ctx)
    trial.add(rows,controls)
    bags = [{s['id'] for s in u['uma']['skills']} for u in (runner,control)]
    return trial.explain(search.ctx,search.pack,search.params,bags)


def pack_links(ctx,pack,inventories,counts,n,changed):
    """Project a common target from each complete inventory independently.

    Only include actual contributors with a traffic or roster condition in
    the chain. Small model differences should not masquerade as evidence.
    Keep the estimate separate from the matched solo observations.
    """
    if pack.shape=='alone':
        return []
    common = set.intersection(*inventories)
    targets = set()
    panels = []
    for inv,observed in zip(inventories,counts,strict=True):
        links = [link for link in dependencies(ctx,sorted(inv))
                 if link['target'] in common and link['phase'] in PHASES and not link.get('boost')]
        for link in links:
            if (changed.intersection(link['sources']) and any(
                    ctx.describe(i)['traffic'] for i in [link['target'],*link['sources']])):
                targets.add(link['target'])
        rates = {i:v/n for i,v in observed.items()}
        panels.append(forecast(ctx,links,rates,pack.mix,pack))
    result = []
    for target in sorted(targets):
        if all(target in v for v in panels):
            chances = [round(v[target],4) for v in panels]
            if max(chances)-min(chances)>=.05:
                result.append(dict(target=target,opportunities=chances))
    return sorted(result,key=lambda row:min(row['opportunities'])-max(row['opportunities']))[:3]


def add_estimates(item,ctx,pack,bags,panels,n):
    # Report the effect of including the skill, as for the paired timing result.
    positions = position_changes(ctx,pack,bags[1],bags[0],panels[1],panels[0],n,item.get('checkpoints'))
    if positions:
        item['positionLinks'] = positions
    if not item['links']:
        return
    estimates = pack_links(ctx,pack,bags,panels,n,{item['form']})
    if estimates:
        item['packLinks'] = estimates


class TriggerChanges:
    """Matched tests for preselected trigger links across purchase variants.

    Only draws with different activation outcomes inform a comparison.
    Apply an exact two-sided sign test to those draws, accounting for all
    tested links and contrasts. Ignore changes smaller than three points.
    """
    def __init__(self,targets,arms):
        self.targets = sorted(targets)
        self.contrasts = list(combinations(range(arms),2))
        # One bit per matched draw. The number of timing runs is fixed,
        # even for a 64-arm check. Computing disagreements at the end
        # avoids updating every pair of subsets for every race.
        self.hits = {i:[0]*arms for i in self.targets}
        self.bit = 1

    def add(self,events):
        if not self.hits:
            return
        for i,masks in self.hits.items():
            for arm,active in enumerate(events):
                if i in active:
                    masks[arm] |= self.bit
        self.bit <<= 1

    def clear(self,i,counts,n):
        tests = len(self.targets)*len(self.contrasts)
        for a,b in self.contrasts:
            delta = abs(counts[a]-counts[b])
            different = (self.hits[i][a]^self.hits[i][b]).bit_count()
            if delta<max(3,.03*n) or delta*delta<4*different:
                continue
            # P(X <= minority) for X ~ Binomial(different, 1/2).
            minority = (different-delta)//2
            # Adjacent binomial coefficients avoid repeated factorials on
            # the optional 40k deep check. Stop once the threshold fails.
            count = tail = 1
            for j in range(1,minority+1):
                count = count*(different-j+1)//j
                tail += count
                if 40*tests*tail > 1<<different:
                    break
            if 40*tests*tail <= (1<<different):
                return True
        return False


def combinations_count(chosen):
    if (not isinstance(chosen,list) or not 2<=len(chosen)<=6
            or any(type(i)!=int for i in chosen) or len(set(chosen))!=len(chosen)):
        raise ValueError('Choose two to six different purchases from this build.')
    return 1<<len(chosen)


def marginal_weights(bit,count):
    """Average over all purchase orders, using the exact Shapley weights.

    Six skills require 32 comparisons per skill.
    Share the resulting gain evenly across equivalent contributors, without
    counting an interaction once per participant.
    """
    return [(mask,mask|bit,1/(count*comb(count-1,mask.bit_count())))
            for mask in range(1<<count) if not mask&bit]


def interactions(values,bits):
    """Summarize how a pair changes each other's value within this group.

    Average the mixed second differences with the two purchases treated
    as one block in a random purchase order. A global subtraction at just
    one checkout can miss an interaction that needs a third skill.
    The unit is model utility. Never present this as an observed time or WR.
    """
    pairs = []
    ix = list(bits)
    n = len(ix)
    for i,j in combinations(sorted(ix),2):
        a,b = bits[i],bits[j]
        interaction = Counter()
        contrasts = []
        for k in range(len(values)):
            if k&(a|b):
                continue
            weight = 1/((n-1)*comb(n-2,k.bit_count()))
            terms = Counter()
            for index,sign in ((k|a|b,1),(k,1),(k|a,-1),(k|b,-1)):
                for key,x in values[index].items():
                    terms[key] += sign*x
                    interaction[key] += weight*sign*x
            contrasts.append((k,sum(terms.values())))
        total = sum(interaction.values())
        if abs(total)<.03:
            continue
        support = min(interaction,key=lambda k:(-interaction[k] if total>0 else interaction[k],k))
        row = dict(pair=[ix.index(i),ix.index(j)],boost=total>0,driver=support)
        # A two-skill explanation is misleading for a threshold that requires
        # three or more contributors. Check *all* subsets missing each other
        # purchase. Only name it if the effect in this direction disappears
        # throughout. This is a dependence of the estimate, not a game rule.
        sign = 1 if total>0 else -1
        gate = [q for q,item in enumerate(ix) if item not in (i,j) and
                max(sign*v for k,v in contrasts if not k&bits[item])<min(.015,.25*abs(total))]
        if gate:
            row['withOthers'] = gate
        pairs.append((abs(total),row))
    # Avoid showing every correlation as a discovery. Look for a
    # material effect and show only the strongest one in either direction.
    seen,shown = set(),[]
    for _,row in sorted(pairs,reverse=True,key=lambda item:item[0]):
        if row['boost'] not in seen:
            shown.append(row)
            seen.add(row['boost'])
    return shown


class Endpoint:
    """Summarize the endpoints of a user test using its existing draws."""
    def __init__(self):
        self.health = Health()
        self.timing = Counter()
        self.total = 0.
        self.bins = Counter()

    def add(self,rows):
        self.health.add(rows)
        for time,_,events in rows:
            self.total += time
            self.bins[round(time*1000)] += 1
            self.timing.update(events)

    def tails(self,n):
        return dict(fast=fast_decile(self.bins,n),slow=-fast_decile({-k:v for k,v in self.bins.items()},n))

    def metrics(self,n,counts,result,empty):
        mean = self.total/n
        return dict(mean=mean,fast=result['fast'],slow=result['slow'],health=self.health.result(n),
                    active={i:c/n for i,c in counts.items()},empty=empty/n,
                    when={i:t/(mean*counts[i]) for i,t in self.timing.items() if counts[i]})


def field_model(trials,shop,career,metadata,params,n):
    """Reuse the original search for a follow-up. Never rerun or change it."""
    if n<64 or not params.get('pilot') or params.get('pack')=='alone':
        return None
    from advisor_solo_search import Search
    model = Search(trials,shop,career,metadata,dict(params,optimize=False))
    return model if model.restore() else None


def field_comparison(trials,shop,career,metadata,params,n,ids,runners,endpoints,counts,stats,empty):
    """Compare the second purchase to the first on the same search estimates."""
    from advisor_solo_search import verdict
    model = field_model(trials,shop,career,metadata,params,n)
    if not model:
        return {}
    values = [model.compare_factors(items,runner,result.metrics(n,active,row,hits))
              for items,runner,result,active,row,hits in
              zip(ids,runners,endpoints,counts,stats,empty,strict=True)]
    return dict(field=verdict(values[1],values[0]))


def pair(trials,shop,career,metadata,ids,chosen,n,params):
    """Evaluate every subset while holding the remaining purchases fixed.

    Estimate the joint gain, departure from the sum of standalone effects
    and each skill's marginal contributions separately on every draw. Keep
    the covariance between variants by using the same seeds for all of them.
    Rebuild inventories to include restorations and lost evolutions.
    """
    size = combinations_count(chosen)
    if any(i not in ids for i in chosen) or n<2:
        raise ValueError('Choose different purchases from this build.')
    buy = planner(shop,career,metadata).checkout
    bits = {i:1<<j for j,i in enumerate(chosen)}
    selected = [[i for i in ids if i not in bits or bits[i]&mask] for mask in range(size)]
    runners = [buy(purchases)[0] for purchases in selected]
    edges = [marginal_weights(bit,len(chosen)) for bit in bits.values()]
    marginal = [Difference() for _ in chosen]
    removal = [Difference() for _ in chosen]
    inv = [{s['id'] for s in r['uma']['skills']} for r in runners]
    evos = {c['id']:c.get('evo') for c in shop['choices']}
    forms = [evos[i] if evos[i] in inv[-1] else i for i in chosen]
    # Changes beyond the chosen purchases include any learned tier restored
    # when removing an upgrade and other skills that change evolution.
    extra = sorted(set.union(*inv)-set.intersection(*inv)-set(forms))
    from advisor_solo_context import SoloContext
    track = trials.refs.course_data[str(params['course']['courseId'])]
    ctx = SoloContext(metadata,track,params['course'],runners[-1],params['stress'],params.get('fieldSize',9))
    ctx.apply_course(params['mood'])
    common = set.intersection(*inv)
    targets = {link['target'] for bag in inv for link in dependencies(ctx,sorted(bag))
               if link['target'] in common and (bag-common).intersection(link['sources'])}
    changes = TriggerChanges(targets,len(runners))
    model = field_model(trials,shop,career,metadata,params,n)
    endpoints = [Endpoint() for _ in runners]
    counts = [Counter() for _ in runners]
    exhausted = [0]*size
    synergy,joint = Difference(),Difference()
    checkpoints = Checkpoints()
    runners = matched(runners)
    chunk = min(256,4096//size)
    for start in range(0,n,chunk):
        seeds = trials.draws(min(chunk,n-start))
        data = [trials.race(runner,seeds) for runner in runners]
        if any(len(batch)!=len(seeds) for batch in data):
            raise ValueError('Incomplete combination check.')
        checkpoints.add(data[-1], data[0])
        for index,(batch,endpoint) in enumerate(zip(data,endpoints,strict=True)):
            endpoint.add(batch)
            for _,empty,events in batch:
                exhausted[index] += int(empty)
                counts[index].update(events.keys())
        for j,draw in enumerate(zip(*data),start+1):
            t = [row[0] for row in draw]
            benefit = t[0]-t[-1]
            joint.add(benefit,j)
            synergy.add(benefit-sum(t[0]-t[bit] for bit in bits.values()),j)
            for bit,weights,part,last in zip(bits.values(),edges,marginal,removal):
                part.add(sum((t[a]-t[b])*p for a,b,p in weights),j)
                last.add(t[size-1-bit]-t[-1],j)
            changes.add([row[2] for row in draw])
    variants = [dict(time=e.total/n,empty=exhausted[j],**e.tails(n)) for j,e in enumerate(endpoints)]
    credits = [dict(value=part.avg,se=part.error(n),last=last.avg,lastSE=last.error(n))
               for part,last in zip(marginal,removal)]
    links = []
    for i in changes.targets:
        hits = [row[i] for row in counts]
        if changes.clear(i,hits,n):
            links.append(dict(target=i,counts=hits))
    links.sort(key=lambda x:max(x['counts'])-min(x['counts']),reverse=True)
    pack = Pack(ctx,career.get('aptitudes',{}),params.get('pack','mixed'),params.get('lineup'),params.get('allyCount'),params.get('strength','typical'))
    estimated = pack_links(ctx,pack,inv,counts,n,set(forms))
    splits = checkpoints.result(n)
    positions = position_changes(ctx,pack,inv[0],inv[-1],counts[0],counts[-1],n,splits.get('checkpoints'))
    splits.update(count_change(ctx,inv[0],inv[-1]))
    splits.update(contrast(ctx,pack,params,[inv[0],inv[-1]],[counts[0],counts[-1]],
                           [endpoints[j].health.result(n) for j in (0,-1)],[exhausted[0],exhausted[-1]],n))
    if model:
        from advisor_solo_search import verdict
        values = [model.compare_factors(selected[j],runners[j],e.metrics(n,counts[j],variants[j],exhausted[j]))
                  for j,e in enumerate(endpoints)]
        splits['field'] = verdict(values[-1],values[0])
        for bit,credit in zip(bits.values(),credits,strict=True):
            credit['field'] = verdict(values[-1],values[size-1-bit])
        if all(value is not None for value in values):
            splits['interactions'] = interactions(values,bits)
    return dict(n=n,ids=chosen,forms=forms,changed=extra,links=links[:3],packLinks=estimated,
                variants=variants,credits=credits,
                joint=joint.avg,jointSE=joint.error(n),synergy=synergy.avg,se=synergy.error(n),
                positionLinks=positions,**splits)


def replacement(trials,shop,career,metadata,params,ids,swap,n):
    """Check the user's proposed exchange, without selecting or saving a build.

    Prices include hints, upgrades and Fast Learner. Validate the new ledger
    and resolve all evolution and trigger changes before using a shared seed.
    """
    if (not isinstance(swap,list) or len(swap)!=2 or not all(type(i) is int for i in swap)
            or swap[0] not in ids or swap[1] in ids or n<2):
        raise ValueError('Choose one purchase and one available replacement.')
    old,new = swap
    other = [i if i!=old else new for i in ids]
    offers = {c['id']:c for c in shop['choices']}
    if new not in offers or offers[new].get('conflict'):
        raise ValueError('The replacement does not fit this race.')
    constraints(shop,other,params.get('locked',[]),params.get('excluded',[]))
    present = set(other)|set(shop['owned'])
    if any(offers[i].get('via') and offers[i]['via'] not in present for i in other):
        raise ValueError('This combination needs another purchase to activate.')
    buy = planner(shop,career,metadata).checkout
    runners = matched([buy(ids)[0],buy(other)[0]])
    inv = [{s['id'] for s in runner['uma']['skills']} for runner in runners]
    forms = [offers[i]['evo'] if offers[i].get('evo') in bag else i for i,bag in zip(swap,inv)]
    # Restrict comparisons to known contributors. Race dynamics may
    # change unrelated activations even with the same initial rolls.
    from advisor_solo_context import SoloContext
    track = trials.refs.course_data[str(params['course']['courseId'])]
    ctx = SoloContext(metadata,track,params['course'],runners[0],params['stress'],params.get('fieldSize',9))
    ctx.apply_course(params['mood'])
    related = {link['target'] for bag,form in zip(inv,forms) for link in dependencies(ctx,sorted(bag))
               if form in link['sources']}
    timing = Timing(related & inv[0] & inv[1])
    changes = TriggerChanges(timing.samples,2)
    casts = [Counter(),Counter()]
    exhausted = [0,0]
    endpoints = [Endpoint(),Endpoint()]
    checkpoints = Checkpoints()
    diff = Difference()
    for start in range(0,n,256):
        seeds = trials.draws(min(256,n-start))
        sample = [trials.race(runner,seeds) for runner in runners]
        if any(len(batch)!=len(seeds) for batch in sample):
            raise ValueError('Incomplete replacement check.')
        checkpoints.add(sample[1], sample[0])
        for endpoint,batch in zip(endpoints,sample,strict=True):
            endpoint.add(batch)
        for j,(before,after) in enumerate(zip(*sample),start+1):
            diff.add(before[0]-after[0],j)
            timing.add(before[2],after[2])
            changes.add([before[2],after[2]])
            for index,(_,empty,events) in enumerate((before,after)):
                casts[index].update(events.keys())
                exhausted[index] += empty
    outcomes = [dict(**e.tails(n),empty=exhausted[j],active=casts[j][forms[j]]) for j,e in enumerate(endpoints)]
    links = [dict(target=i,before=casts[0][i],after=casts[1][i],**timing.summary(i))
             for i in changes.targets if changes.clear(i,[casts[0][i],casts[1][i]],n) or timing.summary(i)]
    pack = Pack(ctx,career.get('aptitudes',{}),params.get('pack','mixed'),params.get('lineup'),params.get('allyCount'),params.get('strength','typical'))
    estimated = pack_links(ctx,pack,inv,casts,n,set(forms))
    splits = checkpoints.result(n)
    positions = position_changes(ctx,pack,*inv,*casts,n,splits.get('checkpoints'))
    splits.update(count_change(ctx,*inv))
    splits.update(contrast(ctx,pack,params,inv,casts,[e.health.result(n) for e in endpoints],exhausted,n))
    splits.update(field_comparison(trials,shop,career,metadata,params,n,[ids,other],runners,endpoints,
                                   casts,outcomes,exhausted))
    if pack.shape!='alone':
        for form,outcome,bag,observed in zip(forms,outcomes,inv,casts,strict=True):
            links_to_form = [v for v in dependencies(ctx,sorted(bag)) if v['target']==form]
            projections = forecast(ctx,links_to_form,{i:v/n for i,v in observed.items()},pack.mix,pack)
            if form in projections:
                outcome['opportunity'] = round(projections[form],4)
            elif ctx.describe(form)['traffic'] and ctx.effect(form)['available']:
                shifts = traffic_shifts(ctx,pack,bag,{i:v/n for i,v in observed.items()})
                base = pack.infer(form,outcome['active']/n)
                outcome['opportunity'] = round(opportunity(base,shifts.get(form,0.)),4)
    return dict(n=n,forms=forms,value=diff.avg,se=diff.error(n),outcomes=outcomes,links=links,packLinks=estimated,
                lost=sorted(inv[0]-inv[1]-{forms[0]}),gained=sorted(inv[1]-inv[0]-{forms[1]}),
                remaining=shop['budget']-sum(offers[i]['price'] for i in other),positionLinks=positions,**splits)


def check(trials,shop,career,metadata,params,ids,n):
    """Optional deeper check. One matched panel, no optimizer rerun."""
    from advisor_solo_context import SoloContext
    runner = planner(shop,career,metadata).checkout(ids)[0]
    inv = [s['id'] for s in runner['uma']['skills']]
    course = trials.refs.course_data[str(params['course']['courseId'])]
    context = SoloContext(metadata,course,params['course'],runner,params['stress'],params.get('fieldSize',9))
    context.apply_course(params['mood'])
    links = dependencies(context,inv)
    controls = list(comparisons([('Your plan',ids,0,runner)],shop,career,metadata))
    values = [Removal(i,form,changed,restored,links,context) for _,i,form,_,changed,restored in controls]
    paired = matched([runner]+[c[3] for c in controls])
    model = field_model(trials,shop,career,metadata,params,n)
    endpoints = [Endpoint() for _ in paired] if model else []
    total = empty = 0
    for start in range(0,n,256):
        seeds = trials.draws(min(256,n-start))
        full = trials.race(paired[0],seeds)
        if len(full)!=len(seeds):
            raise ValueError('Incomplete custom race check.')
        total += sum(r[0] for r in full)
        empty += sum(r[1] for r in full)
        if model:
            endpoints[0].add(full)
        for j,(test,base) in enumerate(zip(values,paired[1:],strict=True),1):
            changed = trials.race(base,seeds)
            test.add(full,changed)
            if model:
                endpoints[j].add(changed)
    pack = Pack(context,career.get('aptitudes',{}),params.get('pack','mixed'),params.get('lineup'),params.get('allyCount'),params.get('strength','typical'))
    items = []
    if model and values:
        from advisor_solo_search import verdict
        baseline = endpoints[0]
        metrics = baseline.metrics(n,values[0].original,baseline.tails(n),empty)
        full_score = model.compare_factors(ids,runner,metrics)
    for j,(test,(_,i,form,control,_,_)) in enumerate(zip(values,controls,strict=True),1):
        bags = [set(inv),{s['id'] for s in control['uma']['skills']}]
        item = test.explain(context,pack,params,bags)
        if model and i not in model.locked:
            endpoint = endpoints[j]
            metrics = endpoint.metrics(n,test.control,endpoint.tails(n),test.empty)
            other = model.compare_factors([k for k in ids if k!=i],control,metrics)
            item['field'] = verdict(full_score,other)
        items.append(item)
    return dict(n=n,full=total/n,empty=empty,items=items)
