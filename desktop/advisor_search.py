"""Budgeted design for an individual shop. No persisted model or skill IDs."""
from collections import defaultdict
from functools import lru_cache
from itertools import combinations


LIMIT = 96
BUDGETS = (2000,3000,4000,8000,20000,30000,40000)
MODES = ('quick','thorough','custom')
# Old saved searches and the benchmark CLI still pass these names.
LEGACY_MODES = ('fixed','balanced','exhaustive')
MIN_RACES = BUDGETS[0]
MAX_RACES = 2**31-1


def validate_budget(value):
    if type(value)!=int or not MIN_RACES<=value<=MAX_RACES:
        raise ValueError(f'Choose a whole number from {MIN_RACES:,} to {MAX_RACES:,} races.')
    return value


def breadth(budget):
    # Split extra work between covering more hypotheses and repeating
    # each on more fields. Bound resident inventories even on long runs.
    return min(8.,max(1.,(budget/40000)**.75))


def candidate_limit(budget):
    # Interpolate the small CPU schedule for arbitrary intermediate sizes.
    limits = (18,24,28,48,80,96,112)
    for i,stop in enumerate(BUDGETS[1:]):
        if budget<=stop:
            start = BUDGETS[i]
            return limits[i]+(limits[i+1]-limits[i])*(budget-start)//(stop-start)
    return int(limits[-1]*breadth(budget))


def enumeration_limit(budget):
    if budget<8000:
        return 0
    return min(768, max(16, budget*LIMIT//40000))


def eligible(shop,locked,excluded):
    fixed = [c for c in shop['choices'] if c['id'] in locked]
    groups = {c['group'] for c in fixed}
    remaining = shop['budget']-sum(c['price'] for c in fixed)
    choices = [c for c in shop['choices'] if c['price']<=remaining and not c['conflict']
               and c['group'] not in groups and c['id'] not in excluded]
    return fixed,remaining,choices


def groups(choices):
    result = defaultdict(list)
    for c in choices:
        result[c['group']].append((c['id'],c['price']))
    return tuple(tuple(g) for g in result.values())


@lru_cache(maxsize=32)
def space(options, budget):
    """Count nonempty legal purchase sets including partial spending.

    Values stay integers until the API boundary. Prune equivalent budgets
    using the maximum cost of all groups, independent of the game catalog.
    """
    total = sum(max(p for _,p in g) for g in options)
    if budget>=total:
        count = 1
        for g in options:
            count *= len(g)+1
        return count-1
    counts = {0:1}
    for g in options:
        updated = counts.copy()
        for _,price in g:
            for spent,n in counts.items():
                cost = spent+price
                if cost<=budget:
                    updated[cost] = updated.get(cost,0)+n
        counts = updated
    return sum(counts.values())-1


def enumerate_lists(options, budget, limit=LIMIT):
    if space(options,budget)>limit:
        raise ValueError('Too many purchases for exhaustive search.')
    rows = [((),0)]
    for g in options:
        rows += [(ids+(sid,),spent+price) for sid,price in g for ids,spent in rows
                 if spent+price<=budget]
    return [tuple(sorted(ids)) for ids,_ in rows[1:]]


def describe(shop,locked,excluded):
    fixed,left,choices = eligible(shop,locked,excluded)
    count = space(groups(choices),left)
    # When a player locked skills, the locked-only purchase is itself
    # a nonempty checkout. Keep SP is always an independent baseline.
    return dict(legal=str(count+bool(fixed)),eligible=len(choices),limit=LIMIT)


def schedule(mode,requested,rate,eligible_count):
    """Never extrapolate a slow/fallback device from another machine."""
    validate_budget(requested)
    if mode not in MODES+LEGACY_MODES:
        raise ValueError('Invalid search settings.')
    if mode=='quick':
        cap = 20000 if not rate else rate*4.65
        return max((n for n in BUDGETS if n<=min(cap,30000)),default=BUDGETS[0])
    if mode=='balanced':
        return 40000 if eligible_count>55 else 30000
    if mode=='exhaustive':
        return 30000
    if mode=='thorough':
        return 40000
    return requested


class Coverage:
    """Constrained covering design. Each row is a bitset of unseen partners."""
    def __init__(self, choices, budget):
        self.by_id = {c['id']:c for c in choices}
        self.bits = {i:1<<j for j,i in enumerate(self.by_id)}
        self.left = {}
        for i,c in self.by_id.items():
            self.left[i] = sum(self.bits[j] for j,d in self.by_id.items()
                               if d['group']!=c['group'] and d['price']+c['price']<=budget)
        self.total = self.missing()
        self.unseen = set(self.bits)
        self.budget = budget

    def missing(self):
        return sum(x.bit_count() for x in self.left.values())//2

    def observe(self,ids):
        mask = ~sum(self.bits[i] for i in ids)
        self.unseen.difference_update(ids)
        for i in ids:
            self.left[i] &= mask

    def pack(self, first, ranking):
        """Greedily prefer fresh feasible pairs and uncovered endpoints."""
        left = self.budget-self.by_id[first]['price']
        used = {self.by_id[first]['group']}
        ids = [first]
        mask = self.bits[first]
        while True:
            best,key = None,(0,0,0)
            for i in ranking:
                c = self.by_id[i]
                if c['group'] in used or c['price']>left:
                    continue
                gain = (self.left[i]&mask).bit_count()
                score = (int(i in self.unseen),gain,self.left[i].bit_count())
                if score>key and (gain or i in self.unseen):
                    best,key = i,score
            if best is None:
                break
            ids.append(best)
            mask |= self.bits[best]
            c = self.by_id[best]
            used.add(c['group'])
            left -= c['price']
        return ids

    def proposals(self, fill, weights, cap):
        order = sorted(self.bits,key=lambda i:weights[i]/max(1,self.by_id[i]['price']),reverse=True)
        for _ in range(cap):
            if not self.unseen and not any(self.left.values()):
                return
            first = max(order,key=lambda i:(i in self.unseen,self.left[i].bit_count()))
            ids = fill(self.pack(first,order),lambda i:weights[i]/max(1,self.by_id[i]['price']))
            self.observe(ids)
            yield ids


class PairModel:
    """Cross-fitted interaction corrections from paired omissions.

    For a purchase i, predict how its paired gain changes in the presence
    of another purchase j. Split by entire checkout, never by replicate.
    Shrink noisy differences towards zero. Never use validation outcomes.
    """
    def __init__(self):
        self.rows = defaultdict(dict)
        self.links = {}
        self.gain = 0.

    def record(self,sid,ids,y):
        # Repeated measurements of one checkout get a single vote.
        row = self.rows[sid].setdefault(ids,[0.,0])
        row[0]+=y
        row[1]+=1

    @staticmethod
    def fit(rows):
        n = len(rows)
        if n<10:
            return 0.,{}
        avg = sum(y for _,y in rows)/n
        moments = {}
        for ids,y in rows:
            for j in ids:
                m = moments.setdefault(j,[0,0.])
                m[0]+=1
                m[1]+=y-avg
        # Ridge on centered binary indicators. Rare partners shrink more.
        return avg,{j:(total/(k*(n-k)/n+12),k/n) for j,(k,total) in moments.items()
                    if min(k,n-k)>=4 and total}

    @staticmethod
    def standout(rows,avg,coeff):
        # Broad corrections can drown an isolated interaction in unrelated
        # noise. Nominate only the strongest standardized contrast per fold.
        n = len(rows)
        energy = sum((y-avg)**2 for _,y in rows)
        if not coeff or energy<=1e-12:
            return None
        def strength(j):
            effect,p = coeff[j]
            support = n*p*(1-p)
            return abs(effect)*(support+12)/support**.5
        j = max(coeff,key=strength)
        return j if strength(j)**2 >= 2.6**2*energy/n else None

    def train(self):
        base = loss = 0.
        sparse = {}
        sparse_gain = 0.
        self.links = {}
        links = {}
        for sid,samples in self.rows.items():
            if len(samples)<24:
                continue
            rows = [(ids,v/n) for ids,(v,n) in samples.items()]
            # Split by deterministic key hash to keep all partners and
            # repeated measurements from one inventory in the same fold.
            halves = [[],[]]
            for row in rows:
                halves[hash(row[0])&1].append(row)
            if min(map(len,halves))<10:
                continue
            nominated = []
            for train,test in (halves,halves[::-1]):
                avg,coeff = self.fit(train)
                j = self.standout(train,avg,coeff)
                if j is not None:
                    d,p = coeff[j]
                    # Each fold predicts the other before either nomination
                    # is accepted. Demand improvement in BOTH directions.
                    gain = sum((y-avg)**2-(y-avg-.35*d*((j in ids)-p))**2 for ids,y in test)
                    if gain>0:
                        nominated.append((j,gain,d))
                intercept = avg-.35*sum(d*p for d,p in coeff.values())
                slope = {i:.35*d for i,(d,_) in coeff.items()}
                for ids,y in test:
                    base += (y-avg)**2
                    loss += (y-intercept-sum(slope.get(j,0) for j in ids))**2
            _,coeff = self.fit(rows)
            if coeff:
                links[sid] = coeff
            if (len(nominated)==2 and nominated[0][0]==nominated[1][0]
                    and nominated[0][2]*nominated[1][2]>0):
                j = nominated[0][0]
                if j in coeff:
                    sparse[sid] = {j:coeff[j]}
                    sparse_gain += sum(g for _,g,_ in nominated)
        self.gain = (base-loss)/base if base>1e-12 else 0.
        # Keep an additive fallback when the auxiliary measurements have
        # no out-of-fold predictive value. Cap trust on marginal evidence.
        if sparse and sparse_gain>base-loss:
            self.gain = sparse_gain/base
            self.links = sparse
        elif self.gain>0:
            self.links = links

    def terms(self,values):
        linear = values.copy()
        pairs = defaultdict(dict)
        trust = .35*min(1.,self.gain/.012)
        for i,coeff in self.links.items():
            for j,(d,p) in coeff.items():
                if i==j or i not in linear or j not in linear:
                    continue
                w = trust*d
                linear[i] -= p*w
                pair = pairs[i].get(j,0.)+.5*w
                pairs[i][j] = pairs[j][i] = pair
        return linear,pairs


def exchange(order, by_id, budget, model, values, seen, limit):
    """Stream exact quadratic scores for legal one/two-group exchanges.

    Precompute marginal scores around each anchor, then adjust only the
    changed edges. Retain the best proposal for each incoming package.
    """
    linear,links = model.terms(values)
    price = {i:c['price'] for i,c in by_id.items()}
    bits = {g:1<<j for j,g in enumerate(dict.fromkeys(c['group'] for c in by_id.values()))}
    groups = {i:bits[c['group']] for i,c in by_id.items()}
    evaluated = 0
    winners = {}
    work = 0
    for anchor in order:
        held = sum(groups[i] for i in anchor)
        spare = budget-sum(price[i] for i in anchor)
        delta = {i:v+sum(links[i].get(j,0.) for j in anchor) for i,v in linear.items()}
        offset = sum((linear[i]+delta[i])*.5 for i in anchor)
        entrants = [i for i in by_id if i not in anchor]
        def changes(seq,sign):
            for i in seq:
                yield (i,),groups[i],price[i],delta[i]
            for i,j in combinations(seq,2):
                if groups[i]!=groups[j]:
                    yield (i,j),groups[i]|groups[j],price[i]+price[j],delta[i]+delta[j]+sign*links[i].get(j,0.)
        exits = sorted(changes(anchor,-1),key=lambda row:-row[2])
        # A work cap also bounds searches where most proposals do not fit.
        # Try productive changes first, independent of catalog ID order.
        entrants.sort(key=lambda i:delta[i]/max(price[i],1),reverse=True)
        for incoming,mask,cost,gain in changes(entrants,1):
            required = mask&held
            edges = links[incoming[0]]
            other = links[incoming[1]] if len(incoming)==2 else {}
            best = winners.get(incoming)
            for outgoing,removed,refund,loss in exits:
                if evaluated>=limit or work>=4*limit:
                    break
                work += 1
                if cost>spare+refund:
                    break
                if required & ~removed:
                    continue
                evaluated+=1
                score = offset+gain-loss
                if model.links:
                    for i in outgoing:
                        score-=edges.get(i,0.)+other.get(i,0.)
                if best is None or score>best[0]:
                    ids = tuple(sorted(set(anchor).difference(outgoing).union(incoming)))
                    if ids not in seen:
                        best = (score,ids)
            if best:
                winners[incoming] = best
            if evaluated>=limit or work>=4*limit:
                break
        if evaluated>=limit or work>=4*limit:
            break
    return evaluated,[ids for _,ids in sorted(winners.values(),reverse=True)]


def targeted_triples(early,starters,chain,mid,by_id,budget,weights,scale=1.):
    """Small catalog-driven sample of triggers with two activators."""
    result = []
    def strongest(pool,n):
        return sorted(pool,key=lambda i:(-weights[i],i))[:n]
    for targets,sources in ((early,starters),(chain,mid)):
        for target in strongest(targets,int(3*scale**.5)):
            for a,b in combinations(strongest(sources,int(6*scale**.5)),2):
                ids = (target,a,b)
                if (len({by_id[i]['group'] for i in ids})==3 and
                    sum(by_id[i]['price'] for i in ids)<=budget):
                    result.append(frozenset(ids))
    return list(dict.fromkeys(result))


def agreement(variants,data):
    """Did both independent validation panels have the same unique winner?"""
    builds = [row for v,row in zip(variants,data) if v[0].startswith('Build ')]
    if len(builds)<2:
        return None
    n = len(builds[0])//2
    return panel_winners([[sum(r[4] for r in row[part]) for row in builds]
                          for part in (slice(None,n),slice(n,None))])


def panel_winners(panels):
    if len(panels[0])<2:
        return None
    leaders = []
    for values in panels:
        top = max(values)
        if values.count(top)>1:
            return 'tie'
        leaders.append(values.index(top))
    return 'agree' if leaders[0]==leaders[1] else 'split'
