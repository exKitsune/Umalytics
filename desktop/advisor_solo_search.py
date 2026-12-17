"""On-device custom race search. Run only the selected runner in GlobalSim.

Use legal purchases for every observation (including the controls). Learn
from matched omissions in varied contexts, propose complementary checkouts,
then score complete inventories on shared seeds. The last draw is independent.
"""
from advisor_solo_health import Health, early_recovery
from advisor_solo_position import traffic_shifts, opportunity
from advisor_solo_draws import matched
import advisor_solo_endurance as endurance
from collections import Counter, defaultdict
from itertools import islice
from statistics import median
from copy import copy
from advisor_finalists import custom_options

import advisor_search as design
import advisor_solo_space as space
import advisor_solo_proposals as proposals
from advisor_comparison import Difference
from advisor_combinations import neighbors
from advisor_plans import best_list, forced_lists, planner
from advisor_ranking import trigger_sets
from advisor_solo_context import SoloContext, reading, clamp
from advisor_solo_links import effects as linked_effects
from advisor_solo_pack import Pack, PREFERENCES, preferences, lineup, field_settings, field_strength
from advisor_solo_value import (Estimate, upgrade_terms, adjusted, averaged, build_terms, coefficients,
                                estimate, priorities, skill_terms, contributions, reasons)
from advisor_solo_rank import VERSION
from advisor_timing import packages


def inventory(runner):
    return [s['id'] for s in runner['uma']['skills']]


def settings(params):
    pack,risk = preferences(params.get('pack','mixed'),params.get('risk','balanced'))
    size,allies = field_settings(params.get('fieldSize',9),params.get('allyCount'))
    endurance.validate(params,pack,size-1-allies)
    slots = lineup(params.get('lineup'),size)
    strength = field_strength(params.get('strength','typical'))
    params.update(fieldSize=size,allyCount=allies,strength=strength if pack!='alone' else 'typical')
    if any(slots) and pack!='alone':
        params['lineup'] = list(slots)
    else:
        params.pop('lineup',None)
    params.update(pack=pack,risk=risk,soloModel=VERSION)


def observed(form,full,without):
    return reading([r[0] for r in full],sum(r[1] for r in full),sum(form in r[2] for r in full),
                   sum(r[2].get(form,0.) for r in full),[r[0] for r in without],sum(r[1] for r in without))


class Measurements:
    """Pool disjoint draw blocks before calculating tails and activation rates.

    Keep times for quantiles but discard individual event logs after each
    block. Even the larger searches keep just one counter per skill.
    """
    def __init__(self):
        self.times = []
        self.active = Counter()
        self.when = Counter()
        self.health = Health()
        self.empty = self.hp = self.thin = 0

    def add(self,rows):
        self.health.add(rows)
        hp = getattr(rows,'finish_hp',())
        self.hp += len(hp)
        self.thin += sum(v<=300 for v in hp)
        for t,tired,events in rows:
            self.times.append(t)
            self.empty += tired
            self.active.update(events.keys())
            self.when.update(events)
        return self

    def metrics(self,curves=False):
        times = sorted(self.times)
        n = len(times)
        k = max(1,round(n*.1))
        mean = sum(times)/n
        extra = {}
        if curves and n>=64:
            extra['deciles'] = tuple(times[(n*k-1)//10] for k in range(1,10))
            if self.hp==n:
                extra['thin'] = self.thin/n
        return dict(**extra,mean=mean,when={i:v/(self.active[i]*mean) for i,v in self.when.items()},
                    fast=sum(times[:k])/k,slow=sum(times[-k:])/k,
                    active={i:count/n for i,count in self.active.items()},
                    health=self.health.result(n),empty=self.empty/n)


def summary(rows,*,curves=False):
    return Measurements().add(rows).metrics(curves)


def typical_change(xs):
    # The same outlier control used when proposing new builds.
    center = median(xs)
    radius = max(.01,2*median(abs(x-center) for x in xs))
    return sum(clamp(x,center-radius,center+radius) for x in xs)/len(xs)


def direction(delta):
    # A narrow difference often reverses on new draws. Use the same
    # threshold for the shop and for comparisons of complete lists.
    return 'close' if abs(delta)<.03 else 'here' if delta>0 else 'other'


def field_ranks(changes,prices):
    """Compare actual form omissions across distinct pilot inventories.

    Only expose ordinal ranks. The learned utility mixes several targets
    and has neither a physical unit nor a calibrated probability scale.
    """
    effects = {}
    for key,groups in changes.items():
        values = [sum(xs)/len(xs) for xs in groups.values()]
        delta = typical_change(values)
        votes = Counter(direction(v) for v in values)
        effects[key] = (delta,dict(builds=len(values),better=votes['here'],worse=votes['other']))
    def ranks(values):
        # Ties share the better rank, including near-zero machine noise.
        ordered = sorted(((round(x,6),key) for key,x in values.items()),reverse=True)
        previous = None
        for index,(value,key) in enumerate(ordered,1):
            if value!=previous:
                rank = index
                previous = value
            yield key,rank
    overall = dict(ranks({k:v for k,(v,_) in effects.items()}))
    efficiency = dict(ranks({k:v*100/prices[k[0]] for k,(v,_) in effects.items() if prices[k[0]]>0}))
    for key,(delta,counts) in effects.items():
        yield key,dict(**counts,rank=overall[key],total=len(overall),perSP=efficiency.get(key),
                       priced=len(efficiency),edge=direction(delta))


def close_contenders(order,values,metrics,error):
    """Spend the second block near the cut, protecting distinct alternatives.

    The allowance is in model units, not a confidence interval. The ranker
    already resolves mean pace at roughly a quarter score unit per second.
    """
    anchor = order[2]
    def close(k):
        noise = (error.get(k,0.)**2+error.get(anchor,0.)**2)**.5
        return values[anchor]-values[k]<=min(.04,.01+.5*noise)
    pool = [k for k in order if values[order[0]]-values[k]<=.06]
    protect = {min(pool,key=lambda k:metrics[k][name]) for name in ('mean','fast','slow','empty')}
    protect.update(order[:3])
    cap = max(8,min(32,len(order)*2//3))
    selected = set(protect)
    for k in order:
        if len(selected)>=cap:
            break
        if close(k):
            selected.add(k)
    return [k for k in order if k in selected]


class Purchases:
    """The setup preview and the optimizer must use the same eligible skills."""
    def __init__(self,track,shop,career,metadata,params):
        settings(params)
        self.shop,self.params = shop,params
        self.locked = tuple(params.get('locked',()))
        self.checkout = planner(shop,career,metadata).checkout
        fixed,left,choices = space.eligible(shop,self.locked,params.get('excluded',()))
        self.fixed,self.budget = fixed,left
        self.focal = self.make(())
        self.owned = inventory(self.focal)
        self.stats = self.focal['uma']['stats']
        self.ctx = SoloContext(metadata,track,params['course'],self.focal,params['stress'],params['fieldSize'])
        self.ctx.apply_course(params['mood'])
        aptitudes = career.get('aptitudes',{})
        slots,allies = params.get('lineup'),params['allyCount']
        self.pack = Pack(self.ctx,aptitudes,params['pack'],slots,allies,params['strength'])
        self.risk = params['risk']
        params['expectation'] = dict(outfits=self.pack.outfits,size=self.pack.size,mix=[round(x,4) for x in self.pack.mix])
        if self.pack.strength!='typical':
            params['expectation']['strength'] = self.pack.strength
        if self.pack.known:
            params['expectation']['known'] = self.pack.known
        self.capacity = 100-len(self.owned)
        existing = self.existing = space.inventory_groups(self.owned,career)
        for i in self.owned:
            self.ctx.describe(i)
        self.choices = space.with_room(choices,self.capacity,existing,self.owned)
        if (params['optimize'] or params.get('pilot')) and (self.pack.custom or self.pack.shape=='alone'):
            before = {c['id'] for c in self.choices}
            self.choices = space.lineup_choices(shop,self.pack,self.choices,self.owned,left,self.capacity,existing)
            blocked = before.difference(c['id'] for c in self.choices)
            if blocked:
                params['expectation']['blocked'] = sorted(blocked)
        self.trigger_only = {c['id'] for c in self.choices if c.get('triggerOnly')}
        self.required = space.prerequisites(self.choices,self.owned)
        self.by_id = {c['id']:c for c in self.choices}

    def make(self,ids):
        return self.checkout(self.locked+tuple(ids))[0]

    def describe(self):
        info = space.space(self.choices,self.budget,self.capacity,self.existing,self.fixed,self.required)
        blocked = self.params['expectation'].get('blocked')
        if blocked:
            info['blocked'] = blocked
        if self.trigger_only:
            info['triggerOnly'] = sorted(self.trigger_only)
        return info


class Search(Purchases):
    def __init__(self,trials,shop,career,metadata,params):
        track = trials.refs.course_data[str(params['course']['courseId'])]
        # The saved pilots were collected under the original locks and
        # exclusions. Never change the baseline as a user edits My Build.
        initial = params.get('pilotRules') if not params['optimize'] else None
        original = dict(params,**initial) if initial else params
        self.pilot_version = params.get('soloModel')
        self.current_locks = tuple(params.get('locked',()))
        if initial and initial['keepGold']!=shop.get('keepGold',[]):
            # Changing the target tier can change course and lineup eligibility.
            # Rebuild the original offers from the already priced shop. Never
            # reapply the user's edits to SP, stats, hints or aptitudes.
            from advisor_settings import configure
            from advisor_solo_context import course_limits
            definitions = trials.refs.skill_data
            shop = configure(shop,{},career,metadata,definitions,params['course'],track,initial['keepGold'])
            for c in shop['choices']:
                c.pop('via',None)
            course_limits(shop,track,params['course'],metadata,params['mood'],definitions)
        super().__init__(track,shop,career,metadata,original)
        if initial:
            params['expectation'] = original['expectation']
        self.trials = trials
        self.rng = trials.random
        self.previous_heat = (0,{})
        self.contenders = {}
        self.portfolio = None
        self.needs_cover = set()
        self.rechecked = {}
        self.pressure = params.get('debuffers')
        aptitudes = career.get('aptitudes',{})
        slots,allies = params.get('lineup'),params['allyCount']
        self.aptitudes = aptitudes
        self.front = Pack(self.ctx,aptitudes,'front',slots,allies,params['strength'])
        self.late = Pack(self.ctx,aptitudes,'late',slots,allies,params['strength'])
        self.prices = {c['id']:c['price'] for c in shop['choices']}
        self.evo = {c['id']:c['evo'] for c in shop['choices'] if c.get('evo')}
        self.replaces = {i:self.existing.get(c['group']) for i,c in self.by_id.items()}
        self.form = {}
        self.estimates = {}
        self.per_form = {}
        self.weights = coefficients(self.ctx,self.owned,self.risk,self.pack.shape,self.pack.direction()) if self.pack.shape!='alone' else {}
        endurance.adjust(self.ctx,self.weights,params.get('debuffers'))
        self.terms = {}
        self.marginals = None
        self.shared = {}
        if self.pack.shape!='alone':
            for i in self.by_id:
                self.ctx.describe(i)
                if 'same_skill_horse_count' in self.ctx.text[i]:
                    chance = self.pack.rule(i)
                    if chance is not None and chance<.01:
                        self.shared[i] = chance
        self.reasons = {} if params['optimize'] else {k:dict(v) for k,v in params.get('originalReasons',{}).items()}
        self.candidates = {}
        self.coverage = space.coverage(self.choices,self.budget,self.capacity,self.existing,self.required)
        self.pilot = space.coverage(self.choices,self.budget,self.capacity,self.existing,self.required)
        self.limit = design.candidate_limit(params.get('budget',40000))

    def endpoint(self,i,skills):
        evo = self.evo.get(i)
        return evo if evo in skills else i

    def fill(self,prefix,weight=None,positive=False):
        pool = self.rng.sample(self.choices,len(self.choices))
        if weight:
            ranked = [(weight(c['id']),c) for c in pool]
            ranked.sort(key=lambda pair:pair[0],reverse=True)
            pool = [c for value,c in ranked if not positive or value>0]
        ids = []
        groups = set()
        spaces = self.capacity
        left = self.budget
        for i in (*prefix,*(c['id'] for c in pool)):
            if i in self.required and self.required[i] not in ids:
                continue
            c = self.by_id[i]
            space = self.replaces[i] is None
            if c['group'] not in groups and c['price']<=left and spaces>=space:
                left -= c['price']
                spaces -= space
                groups.add(c['group'])
                ids.append(i)
        return tuple(sorted(ids))

    def plan(self):
        # Set the actual budget after constructing contexts. Each treatment
        # supplies a common draw to many controls. Even a short run should
        # give the whole shop a turn before repeating one skill.
        cap = self.params['budget']
        schedule = []
        runs = 0
        cycles = max(1,min(18,round(5*(cap/40000)**.62)))
        for j in range(cycles):
            todo = set(self.by_id)
            group = []
            while todo:
                first = self.rng.choice(sorted(todo))
                prefix = [self.required[first],first] if first in self.required else [first]
                ids = self.fill(prefix,(lambda i:i in todo) if j%3!=1 else None)
                tested = tuple(sorted(todo.intersection(ids)))
                group.append((ids,tested))
                todo.difference_update(tested)
            size = sum(1+len(tested) for _,tested in group)
            if j and (runs+size)*6>.26*cap:
                break
            runs += size
            schedule.extend(group)
        if runs*2>cap*.60:
            # At the minimum budget a future catalogue can have more tests
            # than races. Sample without replacement, keep at least two
            # seeds per test, and report only real observations to the UI.
            slots = int(cap*.30)
            retained = []
            for ids,tests in schedule:
                if slots<2:
                    break
                if len(tests)+1>slots:
                    tests = sorted(self.rng.sample(tests,slots-1))
                slots -= 1+len(tests)
                retained.append((ids,tests))
            return retained,2
        n = max(2,min(192,int(.26*cap/runs)))
        return schedule,n

    def predict(self,i,form,inv,observation):
        """Estimate this terminal skill, crediting only the actual upgrade."""
        if self.pack.shape=='alone' or (self.by_id[i].get('via') and not self.ctx.effect(form)['available']):
            g = observation['gain_s']
            ac = observation['isolated']
            return Estimate(g,g,g,ac,g,ac,self.ctx.describe(form)['mechanical'])
        if i in self.trigger_only:
            # Use its roster activation in the chain estimator, never a
            # predicted direct benefit against absent opponents.
            a = self.pack.infer(form,observation['isolated'])
            return Estimate(0.,0.,0.,a,0.,observation['isolated'],0.)
        x = estimate(self.ctx,form,inv,observation)
        old = self.replaces.get(i)
        if old and self.ctx.effect(old)['available']:
            # Pilots already measure the net time. Do not credit an upgrade
            # with the entire traffic premium of a tier already learned.
            magnitude = self.ctx.describe(old)['mechanical']
            ratio = clamp(magnitude/max(.001,x.mechanical))
            x = Estimate(*(v+(x.gain-v)*ratio for v in x[:3]),x.chance,x.gain,
                         x.isolated,max(0.,x.mechanical-magnitude))
        return adjusted(self.ctx,self.pack,form,x)

    def prior(self,i,form):
        """An unobserved endpoint only nominates a build, never an impact."""
        info,z = self.ctx.describe(form),self.ctx.effect(form)
        if not z['available'] or self.pack.shape=='alone':
            return Estimate(*(0.,)*7)
        roll = clamp(1-90/max(1,self.stats['wisdom']),.2,1.) if info['lottery'] else 1.
        p = info['mechanical']
        a = self.pack.infer(form,0. if info['traffic'] else roll*info['lot'])
        old = self.replaces.get(i)
        if old and old!=form and self.ctx.effect(old)['available']:
            p = max(0.,p-self.ctx.describe(old)['mechanical'])
        value = min(.25,.64*p*a)
        return Estimate(value,value,value,a,0.,0.,p)

    def measure(self,compare=False):
        schedule,n = self.plan()
        treatments = []
        # In small exhaustive searches these comparisons are for display only.
        # Bound the extra summaries on exceptionally large shops.
        report = self.pack.shape!='alone'
        recorded = Counter()
        predictions = defaultdict(list)
        effects = defaultdict(Difference)
        counts,active,evolved = Counter(),Counter(),Counter()
        contexts = defaultdict(set)
        # Keep gold and evolved observations separate for the shop. Preserve
        # pooled estimates for candidate generation and previous results.
        forms = {}
        for ids,tested in schedule:
            self.pilot.observe(ids)
            seeds = self.trials.draws(n)
            full = self.make(ids)
            inv = inventory(full)
            removed = [self.make([k for k in ids if k!=i]) for i in tested]
            checked = matched([full,*removed])
            treatment = self.trials.race(checked[0],seeds)
            omissions = []
            for i,dropped,alternative in zip(tested,removed,checked[1:],strict=True):
                form = self.endpoint(i,inv)
                control = self.trials.race(alternative,seeds)
                if compare or (report and (len(self.choices)<=108 or recorded[i,form]<2)):
                    omissions.append((i,dropped,summary(control)))
                    recorded[i,form] += 1
                obs = observed(form,treatment,control)
                predictions[i,form].append(self.predict(i,form,inv,obs))
                contexts[i].add(ids)
                split = None
                if i in self.evo:
                    if (i,form) not in forms:
                        forms[i,form] = [Difference(),0,0,set()]
                    split = forms[i,form]
                    split[3].add(ids)
                for (a,_,events),(b,_,_) in zip(treatment,control):
                    counts[i] += 1
                    active[i] += form in events
                    evolved[i] += form!=i
                    effects[i].add(b-a,counts[i])
                    if split:
                        split[1] += 1
                        split[2] += form in events
                        split[0].add(b-a,split[1])
            if omissions:
                treatments.append((ids,full,summary(treatment),omissions))
        scores = {}
        by_id = defaultdict(list)
        per_id = defaultdict(list)
        for (i,form),items in predictions.items():
            self.per_form[i,form] = averaged(items)
            per_id[i].append((form,self.per_form[i,form]))
            by_id[i].extend(items)
            if i not in self.form or len(items)>len(predictions[i,self.form[i]]):
                self.form[i] = form
        for i,items in by_id.items():
            form = self.form[i]
            x = self.estimates[i] = averaged(items)
            scores[i] = dict(score=effects[i].avg,se=effects[i].error(counts[i]),pairs=counts[i],
                activated=active[i],evolvedPairs=evolved[i],pairedBuilds=len(contexts[i]),
                contexts=len(schedule),form=form,opportunity=self.per_form[i,form].chance,
                traffic=bool(self.ctx.describe(form)['traffic']))
            for endpoint,prediction in per_id[i]:
                extra = {}
                hp = early_recovery(self.ctx,endpoint)
                if hp:
                    extra['earlyHeal'] = hp
                if i in self.evo:
                    delta,total,hits,groups = forms[i,endpoint]
                    extra.update(score=delta.avg,se=delta.error(total),pairs=total,
                                 activated=hits,pairedBuilds=len(groups),opportunity=prediction.chance,
                                 traffic=bool(self.ctx.describe(endpoint)['traffic']))
                    scores[i].setdefault('forms',{})[str(endpoint)] = extra
                else:
                    scores[i].update(extra)
        self.complete_priors()
        self.activation_rate = {i:s.chance for i,s in self.estimates.items()}
        self.health = {i:s.gain for i,s in self.estimates.items()}
        marginals = self.rescore(treatments,scores) if treatments else None
        self.marginals = marginals if compare else None
        if self.pack.shape!='alone':
            # Reuse a few aggregates per skill when comparing My Build. No
            # sampled runner, raw race, seed stream or per-trial trace is kept.
            self.params['pilot'] = [[i,self.form[i],list(x),
                [[form,list(v)] for form,v in per_id[i]] if len(per_id[i])>1 else []]
                for i,x in self.estimates.items() if (i,self.form[i]) in self.per_form]
        return scores

    def rescore(self,treatments,scores):
        """Estimate opportunity cost in the builds where a skill was tested.

        The full-build model needs the completed first pass. Keep just the
        summaries until we can rescore the same matched arms. No extra draws.
        """
        effects = defaultdict(list)
        changes = defaultdict(lambda:defaultdict(list))
        for ids,full,result,omissions in treatments:
            score = self.score(ids,full,result)
            equipped = set(inventory(full))
            valid = all((j,self.endpoint(j,equipped)) in self.per_form for j in ids)
            for i,runner,metrics in omissions:
                minus = tuple(j for j in ids if j!=i)
                delta = score-self.score(minus,runner,metrics)
                effects[i].append(delta)
                # Do not rate an illegal omission or an unobserved form
                # unlocked by removing a different purchase.
                if not valid or self.pack.shape=='alone' or any(self.required.get(j)==i for j in minus):
                    continue
                if self.evo:
                    after = set(inventory(runner))
                    if any((j,self.endpoint(j,after)) not in self.per_form for j in minus if j in self.evo):
                        continue
                changes[i,self.endpoint(i,equipped)][ids].append(delta)
        for (i,form),rating in field_ranks(changes,self.prices):
            target = scores[i]['forms'][str(form)] if i in self.evo else scores[i]
            # Vary the unknown seats, leaving manually assigned strategies
            # untouched. Do not extrapolate rivalry effects from a skill
            # which can only help by unlocking a different purchase.
            if (target['traffic'] and self.pack.known<len(self.pack.slots)
                    and not self.ctx.effect(form)['triggers'] and i not in self.trigger_only):
                rate = self.per_form[i,form].isolated
                front,late = self.front.infer(form,rate),self.late.infer(form,rate)
                if abs(front-late)>=.03:
                    rating['mix'] = [round(front,4),round(late,4)]
            target['fieldRank'] = rating
        raw = {i:typical_change(xs) for i,xs in effects.items()}
        # Put the two sources of evidence on the same scale.
        values = self.models['model']
        unit = sum(abs(values[i]) for i in raw)/(sum(abs(x) for x in raw.values()) or 1.)
        return {i:raw[i]*unit if i in raw else v for i,v in values.items()}

    def add(self,ids):
        key = tuple(sorted(ids))
        if self.required:
            key = tuple(i for i in key if i not in self.required or self.required[i] in key)
        if len(key)>self.capacity and sum(self.replaces[i] is None for i in key)>self.capacity:
            key = self.fill(sorted(key,key=self.models['model'].get,reverse=True))
        if self.trigger_only:
            for i in sorted(self.trigger_only.intersection(key)):
                full = set(inventory(self.make(key)))
                if not space.linked_source(self.pack,[i],full):
                    dropped = tuple(k for k in key if k!=i)
                    if full-{i}==set(inventory(self.make(dropped))):
                        key = dropped
        if (key or self.locked) and key not in self.candidates and len(self.candidates)<self.limit:
            self.candidates[key] = self.make(key)
            self.coverage.observe(key)

    def wide(self):
        # Bound both RAM and calculation time on a future catalogue-sized
        # practice shop. The full pilots remain eligible for every proposal.
        policies = [self.models[key] for key in ('model','package','pace','direct','speed','solo','mechanics')]
        target = int(self.limit*.78)
        for values in policies:
            for power in (.92,0.,.53):
                self.add(self.fill([],lambda i:values[i]/max(1,self.prices[i])**power,True))
        for j in range(target*3):
            if len(self.candidates)>=target:
                return
            values = self.rng.choice(policies)
            power = self.rng.random()
            jitter = (.005,.015,.03)[j%3]
            self.add(self.fill([],lambda i:(values[i]+self.rng.gauss(0.,jitter))/max(1,self.prices[i])**power,True))
        if not self.candidates:
            self.add(self.fill([]))

    def revisit(self,report):
        # Recheck legality against this search's actual roster, shop and
        # evolution constraints. Use ordinary seats, without a score bonus.
        prior = self.params.pop('retest',())
        if not prior or int(report['legal'])<=self.limit:
            return
        locked = set(self.locked)
        for ids in prior[:2]:
            if not locked.issubset(ids) or len(ids)!=len(set(ids)):
                continue
            key = tuple(sorted(set(ids)-locked))
            if (not set(key).issubset(self.by_id)
                    or len({self.by_id[i]['group'] for i in key})!=len(key)
                    or sum(self.prices[i] for i in key)>self.budget
                    or sum(self.replaces[i] is None for i in key)>self.capacity
                    or any(i in self.required and self.required[i] not in key for i in key)):
                continue
            self.add(key)
        if self.candidates:
            report['retested'] = len(self.candidates)

    def propose(self,report):
        if int(report['legal'])<=self.limit:
            for ids in space.lists(self.choices,self.budget,self.capacity,self.existing,self.required):
                self.add(ids)
            if self.locked:
                self.add(())
            return
        for i,via in self.required.items():
            if len(self.candidates)>=max(1,self.limit//8):
                break
            values = self.models['package']
            self.add(self.fill([via,i],lambda k:values[k]/max(1,self.prices[k]),True))
        if len(self.choices)>108 or self.budget>8500:
            return self.wide()
        models = self.models
        proposals = [models[k] for k in ('package','model','pace')]
        def seed(values):
            ids = best_list(self.choices,self.budget,values)
            self.add(ids)
            return sum(values[i] for i in ids)
        optima = [seed(values) for values in proposals]
        for k in ('direct','speed','solo','mechanics'):
            seed(models[k])
        scale = design.breadth(self.params['budget'])
        for ids in packages(self,proposals,min(self.limit//3,round(32*scale))):
            self.add(ids)
        for model in proposals:
            for ids in trigger_sets(self.shop,self.fixed,self.choices,self.ctx.metadata,self.budget,model):
                self.add(ids)
        if self.params['budget']>=20000 and self.pack.shape!='alone':
            from advisor_portfolio import from_custom
            portfolio = self.portfolio = from_custom(self)
            if portfolio:
                before = len(self.candidates)
                room = min(self.limit//8,max(0,int(self.limit*.78)-before))
                for ids in portfolio.propose(self.candidates,room):
                    self.add(ids)
                report.update(mechanical=len(self.candidates)-before,priced=len(portfolio.cache))
        policies = list(zip(proposals[:2],optima[:2]))
        if self.marginals:
            # Explore both agreement and disagreement with the cheaper
            # per-skill models. Compare loss relative to each model's best
            # legal checkout so its numerical scale cannot monopolize the queue.
            for w,key in ((1.,'model'),(.72,'package'),(.52,'model'),(.33,'pace')):
                mixed = {i:w*x+(1-w)*models[key][i] for i,x in self.marginals.items()}
                best = seed(mixed)
                if key!='pace' and w<1:
                    policies.append((mixed,best))
        queue = []
        for model,best in policies:
            for _,ids in forced_lists(self.choices,self.budget,model):
                queue.append((sum(model[i] for i in ids)-best,ids))
        target = int(self.limit*.78)
        for _,ids in sorted(queue,reverse=True):
            if len(self.candidates)>=target:
                break
            self.add(ids)
        # Add nearby alternatives, including swaps across several price tiers.
        for j in range(min(3*self.limit,round(50*scale))):
            if len(self.candidates)>=target:
                break
            raw = self.rng.choice(proposals+[models['speed']])
            if j%3!=2:
                weights = {i:x+self.rng.gauss(0.,.009) for i,x in raw.items()}
                self.add(best_list(self.choices,self.budget,weights))
            else:
                self.add(self.fill([],lambda i:(raw[i]+self.rng.gauss(0.,.018))/max(1,self.prices[i])))
        if not self.candidates:
            self.add(self.fill([]))

    def details(self,ids,runner,summary):
        inv = inventory(runner)
        terms = []
        active = {}
        for i in ids:
            form = self.endpoint(i,inv)
            if (i,form) not in self.terms:
                x = self.per_form.get((i,form))
                if x is None:
                    x = self.prior(i,form)
                old = self.replaces.get(i)
                if not x.chance or i in self.trigger_only or not self.ctx.effect(form)['available']:
                    vector = {}
                elif old and self.ctx.effect(old)['available']:
                    vector = upgrade_terms(self.ctx,form,x,old,self.prior(i,old))
                else:
                    vector = skill_terms(self.ctx,form,x)
                self.terms[i,form] = vector,x.chance
            vector,chance = self.terms[i,form]
            terms.append(vector)
            active[form] = chance
        for i in inv:
            if i not in active:
                active[i] = self.pack.infer(i,summary['active'].get(i,0.))
        sums = {k:sum(model[i] for i in ids) for k,model in self.models.items()}
        # A new companion purchase may have unlocked an evolution that
        # none of this skill's pilot contexts happened to contain.
        for i in ids:
            if i not in self.evo:
                continue
            form = self.endpoint(i,inv)
            specific = self.per_form.get((i,form))
            if specific is None:
                specific = self.prior(i,form)
            if self.estimates[i]!=specific:
                local = priorities(self.ctx,{i:self.by_id[i]},{i:form},{i:specific},{i})
                for key,model in local.items():
                    sums[key] += model[i]-self.models[key][i]
        result = build_terms(self.ctx,inv,active,terms,summary,sums)
        result.update(linked_effects(self.ctx,inv,summary['active'],self.pack.mix,self.pack))
        return result

    def base_factors(self,ids,runner,metrics):
        terms = self.details(ids,runner,metrics) if self.pack.shape!='alone' else {}
        values = contributions(metrics,self.pack.shape,self.risk,terms,self.weights)
        if self.pack.shape=='mixed' and not self.pack.custom:
            inv = inventory(runner)
            rates = metrics['active']
            shifts = traffic_shifts(self.ctx,self.pack,inv,rates)
            # Credit only the change in opportunity. The ranker already
            # prices the reference activation and recovery has its own model.
            for i,shift in shifts.items():
                z = self.ctx.effect(i)
                if z['hp'] or not (z['velocity'] or z['instant'] or z['accel']):
                    continue
                rate = self.pack.infer(i,rates.get(i,0.))
                delta = opportunity(rate,shift)-rate
                values['traffic'] += .5*delta*min(.25,self.ctx.describe(i)['mechanical'])
        if self.pack.shape!='alone' and metrics.get('health'):
            values['stamina'] -= endurance.shortfall(metrics['health'],self.risk)
            if metrics.get('tiebreak') and not self.params.get('stress'):
                values['stamina'] -= endurance.close_call(
                    self.ctx,self.pack,inventory(runner),metrics,self.pressure,self.risk)
        return values

    def factors(self,ids,runner,metrics):
        result = self.base_factors(ids,runner,metrics)
        if not self.shared:
            return result
        removed = {}
        # A passive requiring multiple other owners may have effectively no
        # chance of firing. The ranker learned mostly unconditional passives.
        # Average its full contribution with the same inventory without it.
        # Keep any value from unlocking an evolution. The same timing can only
        # be reused if the skill never fired and no other skill changed.
        for i,chance in self.shared.items():
            if i not in ids or metrics['active'].get(i):
                continue
            other = tuple(k for k in ids if k!=i)
            dropped = self.make(other)
            if set(inventory(runner))-{i}!=set(inventory(dropped)):
                continue
            baseline = self.base_factors(other,dropped,metrics)
            for k,x in result.items():
                removed[k] = removed.get(k,0.)+(1-chance)*(x-baseline.get(k,0.))
        for k,x in removed.items():
            result[k] -= x
        return result

    def score(self,ids,runner,metrics):
        return sum(self.factors(ids,runner,metrics).values())

    def heat(self,keys,target):
        previous,old = self.previous_heat
        n = min(512,max(2,target//len(keys)))
        adaptive = (previous and self.pack.shape!='alone' and self.params['budget']>=30000
                    and len(keys)>=16 and 96<=n<512)
        prefix = 3*n//4 if adaptive else n
        saved = {}
        seeds = self.trials.draws(prefix)
        results = {}
        error,pace = {},{}
        group = matched([self.candidates[ids] for ids in keys])
        def measure(ids,paired,block):
            readings = saved.get(ids) or Measurements()
            readings.add(self.trials.race(paired,block))
            if adaptive:
                saved[ids] = readings
            metrics = readings.metrics(bool(previous))
            count = len(readings.times)
            # Use the extra forecast only on the second cut and the final
            # comparison. Pilot and deletion tests stay inexpensive.
            metrics['tiebreak'] = bool(previous) and count>=64
            results[ids] = self.score(ids,self.candidates[ids],metrics)
            if previous and self.params['budget']>=30000 and self.pack.shape!='alone':
                self.contenders[ids] = metrics
            if metrics.get('health') and metrics['health'].get('width'):
                error[ids] = metrics['health']['width'][-1]/count**.5
                pace[ids] = metrics['mean']+.15*metrics['slow']
                if self.portfolio and not previous:
                    # A first warning is enough to test recovery alternatives.
                    # It does not award a bonus in any race or comparison.
                    health = metrics['health']
                    if metrics['empty']>=.02 or health['full']<.95 or health['margin']<3:
                        self.needs_cover.add(ids)
        for ids,paired in zip(keys,group,strict=True):
            measure(ids,paired,seeds)
        def order(pool,count):
            # Center returning builds on this block before reusing the first
            # heat. Compute the shift again after pooling the extra draws.
            common = [k for k in pool if k in old]
            if common:
                shift = sum(old[k]-results[k] for k in common)/len(common)
                for k in common:
                    results[k] += (old[k]-results[k]-shift)*previous/(previous+count)
            return sorted(pool,key=lambda k:(-self.precision(results[k]),sum(self.prices[i] for i in k)))
        ordered = order(keys,prefix)
        if adaptive:
            live = close_contenders(ordered,results,self.contenders,error)
            extra = min(512-prefix,(n-prefix)*len(keys)//len(live))
            more = self.trials.draws(extra)
            # Reuse the full roll layout, even when a skill disappears from
            # every surviving inventory. Only equally tested builds advance.
            paired = dict(zip(keys,group,strict=True))
            for ids in live:
                measure(ids,paired[ids],more)
            n = prefix+extra
            ordered = order(live,n)
            self.params['search'].update(refined=len(live),initialDraws=prefix,extraDraws=extra)
        self.previous_heat = (n,{k:results[k] for k in ordered})
        if self.portfolio and error and len(ordered)>3:
            cut = 3 if previous else max(3,min(95,len(ordered)//5))
            anchor = ordered[cut-1]
            # Combine projected movement with measured pace. The timing
            # error sets a tolerance for a single close call at each cut.
            # It is only a heuristic for scores that also include traffic.
            def independent(k):
                return self.portfolio.score(k)[5]-.35*pace[k]
            if not all(k in pace for k in ordered):
                return ordered
            contender = max(ordered,key=independent)
            if contender in ordered[:cut]:
                return ordered
            width = (error[contender]**2+error[anchor]**2)**.5
            if results[anchor]-results[contender]>min(.04,.015+1.65*width):
                return ordered
            ordered.remove(contender)
            ordered.insert(cut-1,contender)
        elif not previous and self.pack.shape!='alone' and len(ordered)>=20 and error:
            # One challenger from inside the timing uncertainty of the cutoff.
            # Keep the leader and never use this bonus in the final ordering.
            index = min(95,len(ordered)//5)-1
            tail = ordered[index:]
            def upper(ids):
                return results[ids]+.25*min(.08,error.get(ids,0.))
            challenger = max(tail,key=upper)
            ordered.remove(challenger)
            ordered.insert(index,challenger)
        return ordered

    def precision(self,value):
        # Do not spend SP on a fractional effect far below model precision.
        return round(value,5) if self.shared else value

    def recombine(self):
        """Use complete builds to propose different allocations of the same SP."""
        first = self.previous_heat[1]
        if not self.marginals or len(first)<24 or self.params['budget']<30000:
            return 0
        # Preserve room for the usual neighbor and recovery proposals.
        # Bound the extra heap work even when many plans are duplicates.
        room = min(self.limit//7,(self.limit-len(self.candidates))//2)
        if room<=0:
            return 0
        start = len(self.candidates)
        weights = proposals.fitted(first,self.marginals)
        self.limit += room
        plans = proposals.alternatives(self.choices,self.budget,weights)
        for ids in islice(plans,3*room+2):
            self.add(ids)
            if len(self.candidates)-start>=room:
                break
        added = len(self.candidates)-start
        self.limit -= room-added
        return added

    def shortlist(self,stage):
        if not self.choices:
            if self.params['expectation'].get('blocked'):
                if self.pack.shape=='alone':
                    raise ValueError('No remaining skill can activate alone. Choose a pack to include other runners.')
                raise ValueError('The lineup rules out every remaining purchase. Adjust the strategies or skill rules.')
            raise ValueError('No additional skills fit. Compare your selection or adjust the rules.')
        p = self.params
        report = p['search'] = self.describe()
        stage('Checking individual skills in different builds')
        compare = (self.pack.shape!='alone' and int(report['legal'])>self.limit
                   and len(self.choices)<=108 and self.budget<=8500)
        scores = self.measure(compare)
        stage('Checking combinations and timing')
        self.revisit(report)
        self.propose(report)
        if not self.candidates:
            raise ValueError('No useful targets in this lineup. Check the rival strategies or compare your own build.')
        cap = p['budget']
        screening = min(cap,(cap-self.trials.done)/.74)
        order = self.heat(list(self.candidates),int(screening*.29))
        before = len(order)
        cut = max(3,min(95,len(order)//5))
        leaders = order[:cut]
        extra = self.recombine()
        if extra:
            report['recombined'] = extra
        if before<int(report['legal']):
            for group,anchor in enumerate(leaders[:4]):
                room = (self.limit-len(self.candidates))//(4-group)
                weights = self.models[('package','model','pace','speed')[group]]
                if len(anchor)>40:
                    # Exchanging all pairs in 100-slot practice builds can
                    # be quadratic in both available and selected skills.
                    candidates = (self.fill(self.rng.sample(anchor,len(anchor)-j%9-1),
                        lambda i:weights[i]+self.rng.gauss(0.,.015),True) for j in range(room*2))
                else:
                    if group<2 and anchor in self.needs_cover and room>=4:
                        # Spend two of the existing seats on alternative ways
                        # of funding a meaningful recovery. Keep normal trades
                        # when the shop offers no such purchase.
                        start = len(self.candidates)
                        funded = self.portfolio.recoveries(anchor,weights,self.candidates)
                        for ids in islice(funded,2):
                            self.add(ids)
                        room -= len(self.candidates)-start
                    candidates = neighbors(anchor,self.by_id,self.budget,weights,self.candidates)
                for ids in islice(candidates,room):
                    self.add(ids)
        leaders += list(self.candidates)[before:]
        stage('Comparing complete builds')
        if len(leaders)>1:
            # Keep the original number of draws per comparison when possible.
            # Reserve at least half of the screening allowance for other work.
            target = int(.16*screening)
            ordinary = len(leaders)-extra
            if extra and ordinary>0:
                target = min(int(.21*screening),target//ordinary*len(leaders))
            leaders = self.heat(leaders,target)
        options = self.options(leaders)
        self.recheck_acceleration(options,report,scores)
        result = []
        for ids in options:
            full = list(self.locked)+list(ids)
            result.append(('Build '+str(len(result)+1),full,sum(self.prices[i] for i in full),self.candidates[ids]))
        for i,s in scores.items():
            s.update(builds=len(self.candidates),tournamentBuilds=sum(i in key for key in self.candidates))
        report.update(limit=self.limit,pilotPairs=self.pilot.total-self.pilot.missing(),proposed=len(self.candidates)-before,
            exhaustive=not report.get('atLeast') and len(self.candidates)==int(report['legal']),screened=len(self.candidates),skills=len(scores),
            feasiblePairs=self.coverage.total,pairs=self.coverage.total-self.coverage.missing(),
            training=self.trials.done,model='custom',gain=0,predictions=len(self.candidates))
        return result,scores

    def recheck_acceleration(self,options,report,scores):
        """Revisit conditional acceleration in the strongest kit using each form.

        An early pilot can have very few other boosts. A speed cap can make the
        same purchase much less useful in a complete kit. Never infer that an
        empty track can measure a blocked or passing requirement.
        """
        if self.pack.shape=='alone' or len(options)<2 or self.params['budget']<30000:
            return
        varying = set.union(*map(set,options))-set.intersection(*map(set,options))
        targets = defaultdict(list)
        for i in sorted(varying):
            if (i not in scores or self.form[i]!=i or self.replaces[i] or i in self.evo
                    or i in self.trigger_only or i in self.required.values()):
                continue
            x,z = self.estimates[i],self.ctx.effect(i)
            if (not self.ctx.describe(i)['traffic'] or z['accel']<=0 or z['hp'] or z['triggers']
                    or z['velocity'] or z['instant'] or x.isolated<.25 or x.gain<.015):
                continue
            for ids in options:
                if i in ids:
                    without = self.make(tuple(j for j in ids if j!=i))
                    if set(inventory(self.candidates[ids]))-{i}==set(inventory(without)):
                        targets[ids].append((i,without))
                        break
        if not targets:
            return
        # The fresh validation and explanation draws stay independent.
        arms = sum(1+len(tests) for tests in targets.values())
        n = min(256,int(.15*(self.params['budget']-self.trials.done)/arms))
        if n<96:
            return
        seeds = self.trials.draws(n)
        report['accelerationRaces'] = n*arms
        for ids,tests in targets.items():
            runner = self.candidates[ids]
            inv = inventory(runner)
            group = matched([runner]+[other for _,other in tests])
            full = self.trials.race(group[0],seeds)
            for (i,_),control in zip(tests,group[1:],strict=True):
                obs = observed(i,full,self.trials.race(control,seeds))
                old = self.estimates[i]
                error = (obs['consistency']**2/(n-1)+scores[i]['se']**2)**.5
                change = abs(obs['gain_s']-old.gain)
                weight = clamp((change-2*error)/max(.015,.25*old.gain))
                if not weight:
                    continue
                local = self.predict(i,i,inv,obs)
                updated = Estimate(*(a+weight*(b-a) for a,b in zip(old,local,strict=True)))
                self.per_form[i,i] = self.estimates[i] = updated
                self.terms.pop((i,i),None)
                self.rechecked[i] = (old.gain,updated.gain)
                for entry in self.params['pilot']:
                    if entry[0]==i:
                        entry[2] = list(updated)
                        break
        if self.rechecked:
            self.complete_priors()

    def options(self,leaders):
        """Nominate alternatives on screening draws. Reserve fresh timing and omission runs."""
        seats = (self.params['budget']-self.trials.done)//(1800*(2 if self.params.get('stress') else 1))
        limit = min(10,seats-int(bool(self.params.get('ids'))))
        if limit<=3 or not self.contenders or len(leaders)<=3:
            return leaders[:3]
        eligible = leaders[:min(32,len(leaders))]
        finalists = {k:(k,self.candidates[k],self.contenders[k]) for k in eligible}
        measured = {k:self.factors(*v) for k,v in finalists.items()}
        tests = self.alternatives(finalists,measured)
        series = [scores for table in tests.values() for scores in table.values() if scores is not measured]
        return custom_options(eligible,self.previous_heat[1],self.contenders,series,self.prices,limit)

    def explain_removal(self,variant,item,before,after,control):
        """Decompose a local choice on the same draws as the time comparison.

        This does not take part in selection. A negative comparison can still
        appear in a selected list, for instance after a noisy screening draw.
        """
        label,ids,_,runner = variant
        if item['id'] in self.locked:
            return
        if label=='Your plan' and self.pack.shape!='alone' and len(before)>=30:
            without = [i for i in ids if i!=item['id']]
            item['field'] = verdict(self.compare_factors(ids,runner,summary(before)),
                                    self.compare_factors(without,control,summary(after)))
            return
        if not label.startswith('Build '):
            return
        selected = tuple(sorted(set(ids).difference(self.locked)))
        without = tuple(i for i in selected if i!=item['id'])
        if any(self.required.get(i)==item['id'] for i in without):
            item['requiredBy'] = [i for i in without if self.required.get(i)==item['id']]
            return
        full = self.factors(selected,runner,summary(before))
        other = self.factors(without,control,summary(after))
        if self.pack.shape!='alone' and len(before)>=30:
            equipped,remaining = set(inventory(runner)),set(inventory(control))
            if (all((i,self.endpoint(i,equipped)) in self.per_form for i in selected)
                    and all((i,self.endpoint(i,remaining)) in self.per_form for i in without)):
                item['field'] = verdict(full,other)
        item['drivers'] = reasons(full,other)
        margin = sum(full.values())-sum(other.values())
        if abs(margin)>(.001 if self.pack.shape=='alone' else .03) and len(before)>=30:
            item['favored'] = margin>0

    def restore(self):
        """Restore pilot measurements only for the original forms and search rules."""
        pilot = self.params.get('pilot')
        if not pilot or self.pack.shape=='alone' or self.pilot_version!=VERSION:
            return False
        for i,form,avg,details in pilot:
            if i not in self.by_id or form not in (i,self.evo.get(i)):
                return False
            self.estimates[i] = Estimate(*avg)
            self.form[i] = form
            if details:
                for key,x in details:
                    self.per_form[i,key] = Estimate(*x)
            else:
                self.per_form[i,form] = self.estimates[i]
        self.complete_priors()
        return True

    def complete_priors(self):
        # Include unobserved siblings in tier pooling. A prior can
        # nominate a build, but cannot justify a field comparison.
        for i,c in self.by_id.items():
            if i not in self.estimates:
                self.form[i] = (c.get('forms') or [i])[0]
                self.estimates[i] = self.prior(i,self.form[i])
        self.models = priorities(self.ctx,self.by_id,self.form,self.estimates,
                                 {i for i,old in self.replaces.items() if old is not None})

    def compare_factors(self,ids,runner,metrics,computed=None):
        if not set(self.locked).issubset(ids):
            return None
        optional = tuple(sorted(set(ids).difference(self.locked)))
        equipped = set(inventory(runner))
        if (self.locked or self.params.get('pilotRules')) and set(inventory(self.make(optional)))!=equipped:
            return None
        if any((i,self.endpoint(i,equipped)) not in self.per_form for i in optional):
            return None
        if any(self.required.get(i) and self.required[i] not in optional for i in optional):
            return None
        return computed if computed is not None else self.factors(optional,runner,metrics)

    def in_pack(self,pack):
        """Reprice traffic-sensitive opportunities for a different mix of strategies.

        The pilot already includes a balanced field correction. Reuse its measured
        solo contribution, updating just the relative opportunity of the field
        component. Owned skills, activation chains and stamina use the new pack too.
        """
        view = copy(self)
        view.pack = pack
        view.terms = {}
        view.weights = coefficients(self.ctx,self.owned,self.risk,pack.shape,pack.direction())
        endurance.adjust(self.ctx,view.weights,self.pressure)
        def project(form,x):
            if not self.ctx.describe(form)['traffic']:
                return x
            chance = pack.infer(form,x.isolated)
            if chance<=0:
                return Estimate(0.,0.,0.,0.,x.gain,x.isolated,x.mechanical)
            ratio = clamp((chance+.06)/(x.chance+.06),.1,1.8)
            return Estimate(*(v*ratio for v in x[:3]),chance,x.gain,x.isolated,x.mechanical)
        view.per_form = {key:project(key[1],x) for key,x in self.per_form.items()}
        view.estimates = {i:project(self.form[i],x) for i,x in self.estimates.items()}
        view.models = priorities(self.ctx,self.by_id,self.form,view.estimates,
                                 {i for i,old in self.replaces.items() if old is not None})
        return view

    def alternatives(self,finalists,measured):
        """Change one assumption at a time on the *same* completed purchases.

        All columns reuse the same timing draws. Preserve fixed runners and
        never change selection, costs or stored results.
        """
        valid = {label:row for label,row in finalists.items() if measured.get(label) is not None}
        if len(valid)<2:
            return {}
        count = self.params.get('debuffers')
        direction = self.pack.direction()
        base = {name:coefficients(self.ctx,self.owned,name,self.pack.shape,direction) for name in PREFERENCES}
        def compare(priority,pressure):
            if (priority,pressure)==(self.risk,count):
                return measured
            weights = base[priority].copy()
            endurance.adjust(self.ctx,weights,pressure)
            # A shallow view shares the evidence caches. Keep the active
            # coefficients and the shopper's current priority untouched.
            view = copy(self)
            view.risk,view.weights,view.pressure = priority,weights,pressure
            return {label:view.factors(*row) for label,row in valid.items()}
        series = dict(priority={name:compare(name,count) for name in PREFERENCES})
        if self.pack.known<len(self.pack.slots):
            packs = [self.front,self.late]
            if self.pack.shape!='mixed':
                packs.append(Pack(self.ctx,self.aptitudes,'mixed',self.pack.slots,
                                  self.pack.allies,self.pack.strength))
            series['pack'] = {self.pack.shape:measured}
            for pack in packs:
                if pack.shape!=self.pack.shape:
                    view = self.in_pack(pack)
                    series['pack'][pack.shape] = {k:view.factors(*row) for k,row in valid.items()}
        if not self.params.get('stress'):
            cap = min(endurance.MAX_DEBUFFERS,self.pack.size-1-self.pack.allies)
            series['debuffers'] = {str(n) if n is not None else 'auto':compare(self.risk,n)
                                   for n in [None,*range(cap+1)]}
        return series

    def confirm(self,rows,variants):
        """Rank the finalists once. A later comparison can never renumber them."""
        optimize = self.params['optimize']
        if not optimize and not self.restore():
            return
        winners = {}
        values = {}
        measured = {}
        finalists = {}
        for row,(label,ids,cost,runner) in zip(rows,variants,strict=True):
            if not label.startswith('Build ') and label!='Your plan':
                continue
            metrics = dict(mean=row['finishTime'],fast=row['fastDecile'],slow=row['slowDecile'],
                           when={int(i):t/row['finishTime'] for i,t in row['triggerTime'].items()},
                           active={int(i):n/row['samples'] for i,n in row['activations'].items()},
                           health=row.get('health'),empty=row['empty']/row['samples'],tiebreak=row['samples']>=64)
            if optimize and label.startswith('Build '):
                optional = tuple(sorted(set(ids).difference(self.locked)))
                values[label] = self.factors(optional,runner,metrics)
                winners[label] = (-self.precision(sum(values[label].values())),cost)
            if self.pack.shape!='alone' and row['samples']>=64:
                measured[label] = self.compare_factors(ids,runner,metrics,values.get(label))
                finalists[label] = tuple(sorted(set(ids).difference(self.locked))),runner,metrics
        series = self.alternatives(finalists,measured)
        for label,a in measured.items():
            pairs = {other:verdict(a,b) for other,b in measured.items() if other!=label}
            for other,result in pairs.items():
                if result['edge']!='missing' and series:
                    result['scenarios'] = scenario_comparisons(series,label,other)
            if pairs:
                self.reasons.setdefault(label,{})['fieldAgainst'] = pairs
        if not optimize:
            return
        order = self.params['buildOrder'] = sorted(winners,key=winners.get)
        if len(order)>1:
            if (self.rechecked and self.risk=='balanced' and self.pack.shape=='mixed'
                    and not self.pack.custom and not self.params.get('stress') and self.pressure is None):
                ranked = {r['label']:r for r in rows if r['label'] in winners}
                slow = ranked[order[0]]
                quick = min(ranked.values(),key=lambda r:r['finishTime'])
                if (winners[quick['label']][0]-winners[order[0]][0]<.03
                        and pace_tiebreak(slow,quick,self.rechecked)):
                    order.remove(quick['label'])
                    order.insert(0,quick['label'])
                    # Explain the largest measured revision on the displaced side.
                    skill = max((i for i in self.rechecked if i in slow['ids'] and i not in quick['ids']),
                                key=lambda i:self.rechecked[i][0]-self.rechecked[i][1])
                    old,new = self.rechecked[skill]
                    self.reasons.setdefault(order[0],{})['paceTie'] = dict(
                        against=order[1],skill=skill,start=round(1000*old),final=round(1000*new))
            if (self.risk=='balanced' and self.pack.shape!='alone' and not self.params.get('stress')
                    and not self.reasons.get(order[0],{}).get('paceTie')):
                leader = order[0]
                by_name = {r['label']:r for r in rows}
                def forecast(label):
                    _,runner,metrics = finalists[label]
                    return endurance.forecast(self.ctx,self.pack,inventory(runner),metrics['active'],
                                              by_name[label],self.pressure)
                for name in order[1:]:
                    if winners[name][0]-winners[leader][0]>=.015:
                        break
                    tie = reserve_tiebreak(by_name[leader],by_name[name],forecast)
                    if tie:
                        order.remove(name)
                        order.insert(0,name)
                        self.reasons.setdefault(name,{})['reserveTie'] = tie
                        break
            top,other = order[:2]
            # If we passed up a faster alternative, explain that tradeoff.
            fastest = min((r for r in rows if r['label'] in values),key=lambda r:r['finishTime'])
            if top!=fastest['label']:
                other = fastest['label']
            comparisons = {}
            for label in order[1:]:
                drivers = reasons(values[top],values[label])
                if not drivers and winners[top][0]==winners[label][0] and winners[top][1]<winners[label][1]:
                    drivers = ['cost']
                comparisons[label] = drivers
            self.reasons.setdefault(top,{}).update(alternative=other,reasons=comparisons[other],comparisons=comparisons)


def reserve_tiebreak(leader,challenger,forecast):
    """Resolve a near tie only when both timing and stamina favor the swap."""
    pair = challenger.get('soloAgainst',{}).get(leader['label'])
    if (not pair or challenger['samples']<256 or pair['delta']>=-max(.01,pair['margin'])
            or challenger['empty']>leader['empty']):
        return None
    if any(not (row.get('health') or {}).get('width') for row in (leader,challenger)):
        return None
    if challenger['health']['full']<leader['health']['full']:
        return None
    if not all(leader[k]>=challenger[k] for k in ('fastDecile','medianTime','slowDecile')):
        return None
    before,after = (forecast(row['label']) for row in (leader,challenger))
    # Auto checks both reference exposures, just like close_call. Changes
    # smaller than two typical forecast errors cannot displace the leader.
    counts = [before['count']] if before['count'] is not None else range(min(2,len(before['estimates'])))
    improvement = min(before['estimates'][k]-after['estimates'][k] for k in counts)
    if improvement<max(.12,2*max(before['errors'][k] for k in counts)):
        return None
    return dict(against=leader['label'],gain=round(-pair['delta']*1000),
                reduction=round(100*improvement),count=before['count'],checks=len(counts))


def pace_tiebreak(leader,challenger,checked):
    """A matched speed edge may resolve a close call after a failed pilot."""
    pair = challenger.get('soloAgainst',{}).get(leader['label'])
    n = challenger['samples']
    if (not pair or n<256 or pair['delta']>=-pair['margin'] or pair['faster']<.55*n
            or challenger['empty']>leader['empty']+.01*n):
        return False
    if not all(k in leader and k in challenger and leader[k]-challenger[k]>=.01
               for k in ('fastDecile','p10','medianTime','p90','slowDecile')):
        return False
    # Require actual evidence of diminishing returns on the purchases
    # being traded away. A faster curve alone regularly loses in traffic.
    def shortfall(a,b):
        return sum(max(0.,old-new) for i,(old,new) in checked.items() if i in a['ids'] and i not in b['ids'])
    return shortfall(leader,challenger)-shortfall(challenger,leader)>.02


def scenario_comparisons(series,label,other):
    """Expose ordinal verdicts only. Do not present model scores as seconds."""
    def choice(values):
        v = verdict(values[label],values[other])
        if v['edge']=='close':
            return dict(edge='close')
        drivers = v[v['edge']]
        summary = dict(edge=v['edge'],slight=v['slight'])
        if drivers:
            summary['driver'] = drivers[0]
        return summary
    return {kind:{setting:choice(data) for setting,data in table.items()} for kind,table in series.items()}


def verdict(a,b):
    """Direction of a model preference, never a win rate or a confidence interval.

    On held-event exchanges small score differences often reversed. Don't
    recommend one alternative by a sliver. Retain both sides of the trade.
    """
    if a is None or b is None:
        return dict(edge='missing')
    margin = sum(a.values())-sum(b.values())
    edge = direction(margin)
    return dict(edge=edge,here=reasons(a,b),other=reasons(b,a),slight=.03<=abs(margin)<.06)
