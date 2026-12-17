"""Adapt purchase proposals to the selected training teams and legal checkout."""
from math import sqrt
from advisor_context import RaceContext, field_profile
from advisor_partners import EventPartners, event_partners
from advisor_plans import best_list, forced_lists
from advisor_ranking import mechanics


def sampled(v,raw,base,p):
    """Compute decision features for one offered endpoint.

    Signs are treatment minus control for wins, control minus treatment
    for place and time. Degrees of improvement are separate from exposure.
    """
    personal,group,place,duration,spurt,tired,ally = base
    active,solo,team,places,seconds,boost,empty,partner,clipped,sd,disagree,flip,places2,absolute,faster,slower,large,loss = p
    solo,team = -solo,-team
    race = personal-.5*solo
    unit = sqrt(max(.01,race*(1-race)))
    support = group-.5*team
    cap = sqrt(max(.01,support*(1-support)))
    return dict(v,mechanical=raw,win_delta=solo,team_delta=team,place_delta=places,
                time_delta=seconds,spurt_delta=-boost,tired_delta=empty,partner_delta=partner,
                time_gain=clipped,volatility=sd,personal_changed=disagree,team_changed=flip,
                rank_sq=places2,absolute_time=absolute,faster=faster,slower=slower,
                faster_large=large,slower_large=loss,rate=race,team_rate=support,
                median_place=place+.5*places,ally_place=ally+.5*partner,
                reliability=spurt+.5*boost,drained=tired+.5*empty,team_scale=cap,
                personal_scale=unit,time_signal=clipped*unit,team_signal=clipped*cap,
                position_signal=places*unit,speed_signal=(faster-slower)*unit,
                opening_signal=v['start']*clipped,scoring=unit*v['gain'],
                acceleration=unit*v['kick'],chance=unit*v['passive_gain'],
                net=solo*.49+team*.22+.62*clipped+.031*places,efficiency=solo/(.05+disagree))


class MatchedEffects:
    """Accumulate paired outcomes without saving per-race traces."""
    def __init__(self):
        self.amounts = {}

    def observe(self, i, target, full, control):
        a,p,activated,depleted,_,x = full[:6]
        b,q,_,tired,_,y = control[:6]
        win = int(q==0)-int(p==0)
        team = int(b)-int(a)
        rank = q-p
        gap = y['seconds']-x['seconds']
        short = max(-.48,min(.48,gap))
        spurt = x.get('spurt',True)
        z = (int(target in activated),win,team,rank,gap,
             int(y.get('spurt',True))-int(spurt),int(tired)-int(depleted),y['ally']-x['ally'],
             short,short*short,win*win,team*team,rank*rank,abs(gap),short>0,short<0,short>.1,short<-.1,
             p==0,a,p,x['seconds'],spurt,depleted,x['ally'])
        s = self.amounts.get(i)
        if s is None:
            self.amounts[i] = [1,*z]
        else:
            s[0] += 1
            for j,v in enumerate(z,1):
                s[j] += v

    def features(self,i):
        n,*z = self.amounts[i]
        v = [a/n for a in z]
        v[9] = sqrt(max(0,v[9]-v[8]**2))
        return n,v[:18],v[18:]


def predict(model,features):
    values = [features[k] for k in model['features']]
    if 'packed' in model:
        from advisor_forest import predict_packed
        return predict_packed(model,values)
    result = 0.
    for node in model['trees']:
        while isinstance(node,list):
            node = node[2 if values[node[0]]<=node[1] else 3]
        result += node
    return result


def proportional_tiers(by_id, forms, metadata, context, excluded):
    """Identify tiers that differ only in strength of a single effect.

    In particular, a recovery plus an additional boost, two distinct trigger
    conditions, and an upgrade from an owned skill are not exchangeable.
    """
    groups = {}
    for i,c in by_id.items():
        if i in excluded or len(c.get('forms',())) != 1:
            continue
        form = forms[i]
        blocks = metadata.get(str(form),{}).get('branches',())
        if len(blocks)!=1 or not context.effect(form)['available']:
            continue
        branch = blocks[0]
        effects = branch.get('effects',())
        if len(effects)!=1:
            continue
        effect = effects[0]
        kind = effect.get('type')
        strength = effect.get('rawValue',0)
        if kind not in (1,3,4,5,22,27,31) or strength<=0 or effect.get('targetType',1)!=1:
            continue
        key = (c['group'],branch.get('condition'),branch.get('precondition'),
               branch.get('rawDuration'),branch.get('rawCooldown'),kind,
               effect.get('valueUsage'),effect.get('targetValue'))
        groups.setdefault(key,{})[i] = strength
    return [x for x in groups.values() if len(set(x.values()))>1]


def pool_tiers(groups, models, counts):
    """Shrink noisy upgrade differences toward a common return per unit.

    The last proposal stays fully independent to cover nonlinear thresholds.
    """
    for raw in groups:
        scale = max(raw.values())
        size = {i:k/scale for i,k in raw.items()}
        for values,weight in zip(models,(.47,.51,.32)):
            slope = sum(counts[i]*size[i]*values[i] for i in size)/sum(
                counts[i]*size[i]**2 for i in size)
            for i in size:
                values[i] += weight*(size[i]*slope-values[i])


class Purchases:
    def __init__(self,shop,career,metadata,params,races,teams,mates,by_id,locked,usage,remaining,make):
        self.observed = MatchedEffects()
        self.by_id = by_id
        self.budget = remaining
        self.make = make
        self.usage = usage
        self.fixed = make(())[0]
        self.owned = [s['id'] for s in self.fixed['uma']['skills']]
        self.stats = self.fixed['uma']['stats']
        self.metadata = metadata
        self.style = self.fixed['strategy']
        course = races.refs.course_data[str(params['course']['courseId'])]
        profile = field_profile(teams,metadata)
        self.ctx = RaceContext(metadata,course,params['course'],self.fixed,mates,profile)
        partners = event_partners(teams,shop,params,mates,params.get('seed',0) ^ 0x72A9)
        if isinstance(partners,EventPartners):
            # The prior sees representative teammate features, never an empty
            # two-seat team or the held-out opponents from the final races.
            self.ctx.average_partners(self.fixed,[partners.draw(()) for _ in range(64)],profile)
        self.form = {i:(c.get('forms') or [i])[0] for i,c in by_id.items()}
        self.inventory = {}
        for i in self.owned:
            prior = career['evolutions'].get(str(i),{}).get('gold',i)
            record = career['skills'].get(str(prior))
            if record:
                self.inventory[record['group']] = i
        self.replaces = {i:self.inventory.get(c['group']) for i,c in by_id.items()}

    def inventory_for(self,basket):
        return [s['id'] for s in self.make(tuple(sorted(basket)))[0]['uma']['skills']]

    def forecast(self,i,rate,inventory):
        from advisor_estimator import GAIN, WINS
        def amount(form):
            v = self.ctx.features(form,rate,inventory)
            if not v['available']:
                return 0.,0.,0.
            raw = mechanics({'id':form},self.metadata,self.style,rate)
            return predict(GAIN,v),predict(WINS,v),raw
        gain,wins,raw = amount(self.form[i])
        old = self.replaces[i]
        if old and old!=self.form[i]:
            g,w,r = amount(old)
            gain,wins,raw = gain-g,wins-w,raw-r
        return gain,wins,raw

    def activation(self,i):
        v = self.ctx.effect(self.form[i])
        if not v['available']:
            return 0.
        if v['start'] and not v['triggers'] and not v['duration'] and not v['start_delay']:
            return .98
        if v['ordered'] or v['crowd']:
            return .45
        if v['triggers']:
            return .72
        return max(.40,min(.96,1-90/max(1,self.stats['wisdom'])))

    def before(self):
        rates = {i:self.activation(i) for i in self.by_id}
        priors = {}
        for i,r in rates.items():
            gain,wins,raw = self.forecast(i,r,self.owned)
            priors[i] = (.66*gain+.11*raw+.86*wins+.004*sqrt(self.usage[i]))*(
                max(1,self.by_id[i]['price'])/180)**.16
        return priors

    def starts(self,priors,rng,scale):
        """Sample entire SP-legal loadouts for measuring marginal effects."""
        pool = []
        for attempt in range(int(15*min(2.,scale))):
            tilt = rng.uniform(-.24,.38)
            sd = rng.uniform(.004,.018)
            weights = {i:(v+rng.gauss(0.,sd))*(max(1,self.by_id[i]['price'])/180)**tilt
                       for i,v in priors.items()}
            ids = best_list(list(self.by_id.values()),self.budget,weights)
            rng.shuffle(ids)
            pool.append(ids)
        self.completions = {}
        if len(self.by_id)<=128:
            choices = list(self.by_id.values())
            # Keep one exact funding plan for each possible first purchase.
            for i,ids in forced_lists(choices,self.budget,priors):
                self.completions[i] = ids
        return pool

    def substitutions(self,models,leaders):
        """Offer high tiers and expensive situational skills with their funding."""
        if not self.completions or not leaders:
            return []
        choices = list(self.by_id.values())
        values = {i:.20*models[0][i]+.32*models[1][i]+.32*models[2][i]+.16*models[3][i]
                  for i in self.by_id}
        # Account for the risk of breaking a working combination in one
        # scenario, then fund large departures from the leader in the other.
        results = {}
        for j,leader in enumerate(leaders[:2]):
            w = {i:v+.012*(i in leader) if j==0 else .3*v+.7*models[2][i]
                 for i,v in values.items()}
            for incoming,ids in forced_lists(choices,self.budget,w):
                if incoming in leader:
                    continue
                best = max(m[incoming] for m in models)
                uplift = max(0.,min(.05,best-values[incoming]))
                bid = sum(values[i] for i in ids)+.45*uplift
                if ids not in results or results[ids]<bid:
                    results[ids] = bid
        return sorted(results,key=results.get,reverse=True)

    def after(self,pilot,scores,anchors):
        from advisor_estimator import RACE, SCALED
        models = [{},{},{},{}]
        main = self.inventory_for(anchors[0])
        self.activation_rate = {}
        self.health = {}
        for i,c in self.by_id.items():
            n,z,base = self.observed.features(i)
            rate = self.activation_rate[i] = z[0]
            self.health[i] = scores[i]['seconds']
            inventory = [s for s in main if s not in c['forms'] and
                         self.metadata.get(str(s),{}).get('groupId')!=c['group']]
            which = next((s for s in main if s in c['forms']),self.form[i])
            v = self.ctx.features(which,rate,inventory)
            raw = mechanics({'id':which},self.metadata,self.style,rate)
            v = sampled(v,raw,base,z)
            learned = predict(RACE,v)
            steady = predict(SCALED,v)
            gain,wins,raw = self.forecast(i,rate,inventory)
            prior = .62*gain+.10*raw+.76*wins
            # The mixed signal is expressed in approximate seconds. Convert
            # win probability to the same scale locally, varying by field.
            p = max(.12,v['personal_scale'])
            scale = 1/(.13+1.03*p)
            pop = .004*sqrt(self.usage[i])
            effect = learned*scale
            adj = steady*scale
            # Subtract paired noise within the same runner before relying
            # on cross-event priors. Trust direct outcomes more for runners
            # with frequent wins and for timing-dependent activation chains.
            threshold = 170/(1+2*max(0,v['rate'])+.75*bool(v['heal_trigger']))
            trust = min(.78,n/(n+threshold))
            if self.replaces[i]:
                effect = adj = .8*v['net']+.2*prior
            local = (.8*effect+.2*adj)*(1-trust)+trust*v['net']
            if not rate and not self.replaces[i]:
                prior = local = effect = adj = pop = 0
            models[0][i] = .75*prior+.25*local+pop
            models[1][i] = .88*local+.12*prior+.5*pop
            models[2][i] = .85*effect+.15*adj
            models[3][i] = .3*effect+.2*local+.5*v['net']+.25*pop
        omit = {i for i in self.by_id if self.replaces[i] or not self.activation_rate[i]}
        groups = proportional_tiers(self.by_id,self.form,self.metadata,self.ctx,omit)
        pool_tiers(groups,models,{i:self.observed.amounts[i][0] for i in self.by_id})
        return tuple(models)

    def decisive(self,models):
        """Price tail outcomes separately from small improvements to safe races.

        Mix one hypothesis based on changing a loss into a win, another based
        on gains in overall pace. For uncertain conditions, preserve a paired
        alternative around a proven leader. The subsequent heats decide.
        """
        choices = list(self.by_id.values())
        rank,upside,timing,backup = {},{},{},{}
        for i in self.by_id:
            n,z,base = self.observed.features(i)
            active,personal,team,place,seconds,spurt,empty,ally,pace,noise,turns,flip,*rest = z
            v = self.ctx.effect(self.form[i])
            support = .6*turns+.4*flip
            probability = .6*base[0]+.4*base[1]
            unit = 1/(.14+sqrt(max(.01,probability*(1-probability))))
            net = -(.6*personal+.4*team)*unit
            scale0 = min(.8,n/(n+90+350*support))
            expected = sum(values[i] for values in models)/4
            speed = .86*pace+.024*place
            diff = max(-.07,min(.09,net-speed))
            if not active and not self.replaces[i]:
                expected = diff = 0.
            rank[i] = expected+.74*scale0*diff
            # Infrequent triggers should retain a chance
            # to compete, with an optimism term bounded in seconds.
            error = min(.075,unit*sqrt(support/n)) if active else 0.
            edge = max(0.,rest[-2]-rest[-1]) if active else 0.
            upside[i] = expected+.33*error+.074*edge+.28*scale0*diff
            timing[i] = expected+.068*active*v['accel_window']+.022*active*v['instant']
            backup[i] = expected+.12*max(-.16,min(.16,-spurt))+.045*active*v['accel_start']
        baskets = []
        for w in (rank,upside,timing,backup):
            for drag in (0.,.14):
                weight = {i:v*(max(1,self.by_id[i]['price'])/180)**drag for i,v in w.items()}
                ids = tuple(sorted(best_list(choices,self.budget,weight)))
                if ids:
                    baskets.append(ids)
        return baskets

    def intensive(self,models,leaders,rng,count):
        """Solve many group-constrained optima across a range of cost slopes."""
        choices = list(self.by_id.values())
        price = {i:c['price'] for i,c in self.by_id.items()}
        packages = []
        for j in range(count):
            base = models[(j//4)%4]
            tilt = (.30,.14,.0,-.17)[j%4]
            weight = {i:v*(max(1,price[i])/180)**tilt for i,v in base.items()}
            if j>=16:
                leader = leaders[j%min(len(leaders),6)]
                weight = {i:v+rng.uniform(0,.018)*(i in leader)+rng.gauss(0,.003) for i,v in weight.items()}
            ids = tuple(sorted(best_list(choices,self.budget,weight)))
            if ids:packages.append(ids)
        return packages

    def funded(self,models,anchors,limit):
        from advisor_timing import packages
        yield from packages(self,models,limit)
