"""Alternative purchases from whole-inventory mechanics and local evidence.

The same code serves competitive and custom searches. No event, runner or
skill IDs. These estimates nominate contenders only, never award a win.
"""
from math import sqrt
from collections import Counter

from advisor_effort import reference
from advisor_plans import forced_lists
from advisor_solo_context import SoloContext, clamp
from advisor_solo_links import dependencies, at_least


def opportunity(prior,observed,n):
    # Conditional abilities may be rare. At 100 paired fields almost 90%
    # of the estimate is specific to these trios, strategy and course.
    return (12*prior+n*observed)/(12+n)


def from_field(profile,models,refs,params):
    ctx = SoloContext(profile.metadata,profile.ctx.course,params['course'],profile.fixed)
    mood = params.get('mood') or 3
    if params.get('randomMood'):
        mood = 3
    ctx.apply_course(mood)
    ctx.factors.update(profile.ctx.factors)
    effort = reference(refs,ctx,profile.fixed,mood)
    if not effort:
        return None
    rates,uncertainty = {},{}
    fatigue = 0.
    for i in profile.by_id:
        n,obs,base = profile.observed.features(i)
        rates[i] = opportunity(profile.activation(i),obs[0],n)
        # SE of clipped paired time and of discordant outcomes. Cap the
        # influence of a rare collapse when searching for alternatives.
        uncertainty[i] = min(.025,(obs[9]+.25*sqrt(obs[10]))/sqrt(max(1,n)))
        fatigue += base[5]+.5*obs[6]
    risk = fatigue/len(profile.by_id)
    drain = min(6.,profile.ctx.base['drain']*.35)
    return Portfolio(profile,ctx,effort,models,rates,uncertainty,risk,drain)


def from_custom(search):
    effort = reference(search.trials.refs,search.ctx,search.focal,search.params['mood'])
    if not effort:
        return None
    models = search.models
    bids = (models['model'],models['pace'],models['package'],search.marginals or models['direct'])
    uncertainty = {i:min(.025,abs(bids[0][i]-bids[-1][i])) for i in search.by_id}
    drain = search.params['stress'] or (search.params.get('debuffers') or 0)*1.5
    return Portfolio(search,search.ctx,effort,bids,search.activation_rate,uncertainty,0.,drain)


class Portfolio:
    """Precompute one table per shop, then price legal complete purchases."""
    def __init__(self,profile,ctx,effort,models,rates,uncertainty,fatigue,drain):
        self.profile = profile
        self.ctx = ctx
        self.effort = effort
        self.rates = {}
        self.value,self.physical,self.attack,self.explore = {},{},{},{}
        self.reliable = {}
        self.steady = {}
        self.confidence = {}
        self.base_margin = effort.margin-drain
        self.fatigue = fatigue
        self.owned = tuple(profile.owned)
        self.cache = {}
        self.fixed = {}
        for i in self.owned:
            e = ctx.effect(i)
            self.fixed[i] = effort.skill(i)
            self.rates[i] = 1. if e['unconditional'] else clamp(1-90/max(1,profile.stats['wisdom']))
        for i,c in profile.by_id.items():
            form = profile.form[i]
            p = self.rates[form] = clamp(rates[i])
            z = ctx.effect(form)
            self.fixed[form] = effort.skill(form)
            metres,hp,late = self.fixed[form]
            old = profile.replaces[i]
            if old:
                metres -= self.fixed[old][0]
            v = sum(m[i] for m in models)/len(models)
            # Price a net upgrade. A forced tier that only lengthens a
            # recovery, or a green without speed, keeps its measured value.
            movement = clamp(p*metres/effort.base,-.12,.22)
            blend = .68 if z['travel']>0 else .22 if z['green_speed'] else 0.
            if z['accel']:
                # Gains from simultaneous acceleration saturate. The exact
                # position of the transition is uncertain even in a fixed field.
                blend = .25 if z['accel_random'] else .08
                movement = min(movement,1.35*max(0.,v))
            proxy = v+blend*(movement-v)
            if hp>0 and z['hp']>0:
                proxy += .35*max(0.,v-movement)
            self.value[i] = v
            self.physical[i] = proxy
            # Late speed has fewer opportunities to be lost to pace keeping.
            # A high-roll policy values a full late cast even if gated on place.
            flying = max(0.,metres)/effort.base if z['travel']>0 else 0.
            self.attack[i] = proxy+.45*late*flying*sqrt(p)
            # Use a separate downside policy. Requiring another runner to
            # be nearby is less dependable than a location-only condition.
            contact = ctx.describe(form)['contact'] or z['crowd']
            self.reliable[i] = (self.attack[i]-.014*contact-.15*uncertainty[i]
                                -.32*max(0.,proxy)*z['accel_random'])
            # Reduce dependence on the random pilot in one policy. Competing
            # acceleration and additional speed from a passive are nonlinear.
            prior = ctx.describe(form)['mechanical']
            if old:
                prior -= ctx.describe(old)['mechanical']
            if z['accel']:
                prior = min(prior, .085 if z['accel_random'] else .12)
            if z['travel']>0:
                prior = max(prior,metres/effort.base)
            self.steady[i] = (.44*self.reliable[i]+.56*p*prior
                              +.22*late*flying*sqrt(p)-.012*contact)
            self.confidence[i] = uncertainty[i]
            self.explore[i] = max(v,proxy)+.7*uncertainty[i]+.25*abs(v-proxy)
        # Use a single, optimistic dependency graph for proposal generation.
        # A concrete purchase below can only use sources it actually owns.
        self.conditional = set()
        for i,c in profile.by_id.items():
            for form in c.get('forms',()):
                if form!=profile.form[i]:
                    self.conditional.add(i)
                    self.fixed[form] = effort.skill(form)
                    self.rates[form] = self.rates[profile.form[i]]
        self.links = dependencies(ctx,list(self.fixed))
        self.demand = {}
        for link in self.links:
            for i in link['sources']:
                self.demand[i] = self.demand.get(i,0.)+.02/max(1,len(link['sources']))**.5

    def score(self,ids):
        if ids in self.cache:
            return self.cache[ids]
        p = self.profile
        present = set(self.owned).difference(p.replaces[i] for i in ids)
        present.update(p.form[i] for i in ids)
        if self.conditional.intersection(ids):
            # Re-evaluate skill counters for the actual checkout. The field
            # planner returns (runner, changes), Custom returns the runner.
            runner = p.make(ids)
            if isinstance(runner,tuple):
                runner = runner[0]
            present = {s['id'] for s in runner['uma']['skills']}
            for form in present.difference(self.fixed):
                self.fixed[form] = self.effort.skill(form)
                self.rates[form] = clamp(1-90/max(1,p.stats['wisdom']))
        margin = self.base_margin
        spread = 0.
        stack = 0.
        for form in sorted(present):
            rate = self.rates[form]
            hp = self.fixed[form][1]
            margin += rate*hp
            spread += rate*(1-rate)*hp*hp
            z = self.ctx.effect(form)
            if z['accel'] and z['accel_late']:
                stack += rate*max(0.,self.fixed[form][0])
        # Diminishing value beyond a safe margin. A failing conditional
        # recovery is less reliable than a permanent stamina increase.
        stress = margin-.45*sqrt(spread)
        risk = (.006+.016*min(1.,self.fatigue*4))*clamp(1.-stress,0.,8.)
        bonus = -risk-.006*max(0.,stack-5.)
        for link in self.links:
            if link['target'] not in present:
                continue
            rates = [self.rates[i] for i in link['sources'] if i in present]
            prob = at_least(rates,link['need'])
            bonus += (.018 if link.get('boost') else .045)*(prob-1.)
        value = sum(self.value[i] for i in ids)
        work = sum(self.physical[i] for i in ids)
        attack = sum(self.attack[i] for i in ids)
        disagreement = sum(abs(self.physical[i]-self.value[i])+self.confidence[i] for i in ids)
        score = (.58*value+.42*work+bonus,work+bonus,attack+.55*bonus,
                 .5*(value+work)+.3*disagreement+bonus,
                 sum(self.reliable[i] for i in ids)+.35*bonus,
                 sum(self.steady[i] for i in ids)+.25*bonus)
        self.cache[ids] = score
        return score

    def propose(self,known,limit):
        """Two-sided grouped DP prices every endpoint several different ways.

        Keep alternatives near the best solution under any one policy. Each
        may change many tiers at once. Choice count, not legal-list count,
        bounds the candidate pool and the number of dependency evaluations.
        """
        p = self.profile
        if limit<=0 or len(p.by_id)>128 or p.budget>8500:
            return []
        sustain = {}
        for i,sid in p.form.items():
            old = p.replaces[i]
            credit = self.fixed[sid][1]*self.rates[sid]
            if old:
                credit -= self.fixed[old][1]*self.rates[old]
            need = clamp((4-self.base_margin)/6)+min(.5,self.fatigue)
            sustain[i] = (self.physical[i]+.012*need*clamp(credit,-4.,5.)
                          +self.demand.get(sid,0.)*self.rates[sid])
        pool = {}
        for weights in (self.physical,self.attack,sustain,self.explore,self.reliable,self.steady):
            for _,ids in forced_lists(list(p.by_id.values()),p.budget,weights):
                if ids in known or ids in pool:
                    continue
                if len(ids)+len(self.owned)>100 and sum(not p.replaces[i] for i in ids)>100-len(self.owned):
                    continue
                pool[ids] = self.score(ids)
        # Keep several ways to pay for valuable skills. A diversity penalty
        # stops a single group of otherwise identical tiers filling the heat.
        leaders = []
        counts = Counter()
        for j in range(min(limit,len(pool))):
            k = (5,4,2,1,0,3)[j%6]
            top = max(pool,key=lambda ids:pool[ids][k]-.002*sum(counts[i] for i in ids))
            leaders.append(top)
            counts.update(top)
            del pool[top]
        return leaders

    def recoveries(self,anchor,weights,known):
        """Price a safety trade including the opportunity cost of the old tier."""
        from advisor_combinations import neighbors
        p = self.profile
        credit = {}
        for i,form in p.form.items():
            old = p.replaces[i]
            credit[i] = self.rates[form]*self.ctx.effect(form)['hp']
            if old:
                credit[i] -= self.rates[old]*self.ctx.effect(old)['hp']
        if max(credit.values(),default=0.)<1.:
            return
        current = sum(credit[i] for i in anchor)
        safer = {i:weights[i]+.01*credit[i] for i in p.by_id}
        for ids in neighbors(anchor,p.by_id,p.budget,safer,known):
            if sum(credit[i] for i in ids)>=current+1.:
                yield ids

    def reconsider(self,order,selection,tournament,limit):
        """Reopen close calls on paired training fields, preserving top seeds."""
        leaders = order[:limit]
        if limit<5 or len(order)<=limit or not tournament.masks:
            return leaders
        masks,n = tournament.masks,tournament.draws
        def error(a,b):
            # Paired Bernoulli differences. Use discordances for both goals.
            x,y = masks[a]
            u,v = masks[b]
            return sqrt(.7*(x^u).bit_count()+.3*(y^v).bit_count())/n
        cutoff = leaders[-1]
        options = [b for b in order[limit:] if selection[b]+1.65*error(cutoff,b)>=selection[cutoff]]
        if not options:
            return leaders
        # A fast physical plan can be hurt by one unlucky traffic pattern.
        # Shrink toward it only inside this tie region, never in validation.
        def score(b):
            evidence = sum(self.score(b)[j]-self.score(cutoff)[j] for j in (0,1,4,5))/4
            return selection[b]+.25*error(b,leaders[0])+.24*clamp(evidence,-.06,.06)
        best = max(options,key=score)
        if score(best)>score(cutoff)+.15*error(best,cutoff):
            leaders[-1] = best
        return leaders
