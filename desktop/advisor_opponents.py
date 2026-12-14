"""Match public rival builds to aggregate worker outcomes, scoped to one job.

Never use the comparison panels for proposing builds. Repeated simulations
improve one opponent's measurement, not the number of independent builds.
"""
from collections import Counter, defaultdict
from itertools import combinations
from math import sqrt
from operator import add

from advisor_plans import best_list
from advisor_settings import strategy


def residuals(rows):
    """Remove coarse differences in build quality before comparing owners.

    Centered ridge regression, using a few coordinate passes on the small
    numeric design plus a shrunken intercept per outfit. No catalog-specific
    skill weights. Fit independently on each half of the training owners.
    """
    n = len(rows)
    y = [r[0] for r in rows]
    avg = sum(y)/n
    y = [v-avg for v in y]
    cards = defaultdict(list)
    for i,(_,card,_,_) in enumerate(rows):
        cards[card].append(i)
    columns = []
    for values in zip(*(r[2] for r in rows)):
        avg = sum(values)/n
        x = [v-avg for v in values]
        norm = sum(v*v for v in x)
        if norm:
            columns.append([x,norm*(1+24/n),0])
    offsets = {}
    for _ in range(3):
        for c in columns:
            x,denom,old = c
            delta = sum(a*b for a,b in zip(x,y))/denom-old*(24/(n+24))
            c[2] += delta
            y = [a-delta*b for a,b in zip(y,x)]
        for card,indices in cards.items():
            old = offsets.get(card,0)
            delta = (sum(y[i] for i in indices)-12*old)/(len(indices)+12)
            offsets[card] = old+delta
            for i in indices:
                y[i] -= delta
    return y


def contrast(cells):
    """One with/without difference or a four-cell interaction contrast."""
    if min(c[0] for c in cells)<12:
        return None
    means = [total/n for n,total,sq in cells]
    variance = sum(max(0,sq-total*total/n)/(n*(n-1)) for n,total,sq in cells)
    value = means[0]-means[1]
    if len(cells)==4:
        value += means[3]-means[2]
    return value,variance,sum(1/c[0] for c in cells)


def consistent(parts, pair=False):
    # This is a screening heuristic, not a significance test. Require
    # agreement in direction and shrink sparse estimates toward zero.
    a,b = parts
    if not a or not b or a[0]*b[0]<=0:
        return 0.
    delta = (a[0]+b[0])/2
    if abs(delta)<max(.003,(1.25 if pair else .9)*sqrt(a[1]+b[1])):
        return 0.
    return delta/(1+12*(a[2]+b[2]))


def effects(folds):
    def moments(y,indices):
        return len(indices),sum(y[i] for i in indices),sum(y[i]**2 for i in indices)
    def subtract(all_,part):
        return tuple(a-b for a,b in zip(all_,part))
    if min(map(len,folds))<48:
        return {},[]
    halves = []
    for rows in folds:
        y = residuals(rows)
        members = defaultdict(set)
        for i,(_,_,_,skills) in enumerate(rows):
            for sid in skills:
                members[sid].add(i)
        halves.append((y,moments(y,range(len(y))),members,
                       {sid:moments(y,idx) for sid,idx in members.items()}))
    singles = {}
    both = halves[0][2].keys() & halves[1][2].keys()
    for sid in sorted(both):
        value = consistent([contrast([by[sid],subtract(all_,by[sid])]) for _,all_,_,by in halves])
        if value:
            singles[sid] = value

    # Test common pairs even if their individual associations were weak.
    # Bound the work as new skill tiers are added to the game.
    def support(sid):
        return min(min(by[sid][0],all_[0]-by[sid][0]) for _,all_,_,by in halves)
    pairs = []
    for i,j in combinations(sorted(both,key=lambda sid:(-support(sid),sid))[:12],2):
        parts = []
        for y,all_,members,by in halves:
            shared = moments(y,members[i] & members[j])
            left,right = subtract(by[i],shared),subtract(by[j],shared)
            neither = subtract(subtract(all_,by[i]),right)
            parts.append(contrast([shared,left,right,neither]))
        value = consistent(parts,pair=True)
        if value>0:
            pairs.append((value,i,j))
    return singles,sorted(pairs,reverse=True)[:3]


class OpponentStudy:
    def __init__(self,field,params,shop):
        self.teams = field['teams']
        self.tokens = {id(team[0]):i for i,team in enumerate(self.teams)}
        self.shared_ace = False
        self.goal = params['goal']
        self.role = params.get('role','ace')
        self.style = shop['focal']['strategy']
        self.mates = len(params['allies'])
        self.width = 2 if self.goal in ('solo','team') else 1
        self.records = (field.get('records') or []) if (
            self.width==2 and field['meta']['courseId']==params['course']['courseId']) else []
        self.observed = {}
        self.forms = {i for c in shop['choices'] for i in c.get('forms',[c['id']])}
        self.sources = {}
        self.proposed = []

    def labels(self,chunk):
        offset = self.mates
        tokens = self.tokens
        if self.width==2:
            return [tokens[id(others[i])] for _,others,_,_ in chunk for i in (offset,offset+3)]
        return [tokens[id(others[offset])] for _,others,_,_ in chunk]

    def packet(self,chunk):
        return ('"advisorObserve":['+str(1+self.mates)+','+','.join(map(str,self.labels(chunk)))+'],').encode()

    def consume(self,reply,chunk):
        expected = Counter(self.labels(chunk))
        rows = reply.get('advisorObservations')
        error = 'Incomplete rival observations. Update the simulator and retry.'
        if not isinstance(rows,list) or len(rows)!=len(expected):
            raise ValueError(error)
        for entry in rows:
            if not isinstance(entry,list) or len(entry)!=4 or type(entry[0]) is not int:
                raise ValueError(error)
            token,*runners = entry
            n = expected.pop(token,0)
            if not n:
                raise ValueError(error)
            for runner,p in zip(runners,self.teams[token]):
                if (not isinstance(runner,list) or len(runner)!=9+len(p['uma']['skills'])
                        or min(runner)<0 or runner[0]!=n or runner[1]>runner[2] or runner[2]>n
                        or max(runner[8:])>n or min(runner[3:5])<n
                        or max(runner[3:5])>(9 if self.width==2 else 12)*n):
                    raise ValueError(error)
            wins = sum(r[1] for r in runners)
            if any(r[2]!=wins for r in runners):
                raise ValueError(error)
            previous = self.observed.get(token)
            self.observed[token] = runners if not previous else [
                list(map(add,a,b)) for a,b in zip(previous,runners)]

    def matches(self,p):
        return p['strategy']==self.style and bool(p.get('debuffer'))==(self.role=='debuffer')

    def fit(self,training,choices,history=False):
        """Only training tokens may influence proposals, even for history."""
        if self.width!=2 or not (self.records if history else self.observed):
            return
        folds = [],[]
        # Use the opposing runner's own results for both shared ace screens.
        # Team victories still count during screening and final validation.
        team_goal = self.goal=='team' and not self.shared_ace
        # A conditional evolution may never occur on the proposed list.
        # Do not transfer a gold correlation to its evolution or vice versa.
        usable = {c.get('forms',[c['id']])[0] for c in choices if len(c.get('forms',()))<=1}
        for k,team in enumerate(training):
            token = self.tokens[id(team[0])]
            record = self.records[token] if history else self.observed.get(token)
            if not record or (history and record[0]<20):
                continue
            for slot,p in enumerate(team):
                if not self.matches(p):
                    continue
                uma = p['uma']
                stats = uma['stats']
                if history:
                    outcome = record[1 if team_goal else 2+slot]/record[0]
                else:
                    r = record[slot]
                    outcome = r[2 if team_goal else 1]/r[0]
                x = tuple(stats[key] for key in ('speed','stamina','power','guts','wisdom')) + (
                    len(uma['skills']), p['distance']=='S', p['surface']=='S', p['strategyAptitude']=='S',
                    sum(sum(q['uma']['stats'].values()) for q in team if q is not p),
                    sum(bool(q.get('debuffer')) for q in team if q is not p))
                skills = {s['id'] for s in uma['skills'] if s['id'] in usable}
                folds[k%2].append((outcome,uma['cardId'],x,skills))
        singles,pairs = effects(folds)
        name = 'history' if history else 'simulation'
        support = Counter(sid for fold in folds for _,_,_,skills in fold for sid in skills if sid in singles)
        overlap = [sum(i in skills and j in skills for fold in folds for _,_,_,skills in fold) for _,i,j in pairs]
        # String keys keep the saved result fingerprint stable even when
        # the catalog mixes numeric IDs of different lengths.
        self.sources[name] = dict(runners=sum(map(len,folds)),signals={str(i):v for i,v in singles.items()},
                                  pairs=pairs,owners={str(i):n for i,n in support.items()},overlap=overlap)

    def suggest(self,choices,remaining,values,known,limit):
        """Generate legal checkouts, never bonuses on actual scores."""
        offers = {c.get('forms',[c['id']])[0]:c for c in choices if len(c.get('forms',()))<=1}
        signals = defaultdict(float)
        pairs = []
        for source in self.sources.values():
            for sid,signal in source['signals'].items():
                signals[int(sid)] += signal
            pairs.extend(source['pairs'])
        if limit<=0 or not signals and not pairs:
            return
        weights = values.copy()
        for sid,signal in signals.items():
            weights[offers[sid]['id']] += max(-.24,min(.24,signal*6))
        anchors = [[i,j] for _,i,j in sorted(pairs,reverse=True)] + [[]]
        anchors.extend([sid] for sid in sorted(signals,key=signals.get,reverse=True)[:3] if signals[sid]>0)
        for anchor in anchors:
            forced = [offers[sid] for sid in anchor]
            taken = {c['group'] for c in forced}
            left = remaining-sum(c['price'] for c in forced)
            if len(taken)!=len(forced) or left<0:
                continue
            rest = [c for c in choices if c['group'] not in taken]
            picked = [c['id'] for c in forced]+best_list(rest,left,weights)
            # A negative estimate can leave a free slot. Saturate in a
            # deterministic order without advancing the race draw stream.
            left = remaining-sum(c['price'] for c in choices if c['id'] in picked)
            taken.update(c['group'] for c in rest if c['id'] in picked)
            for c in sorted(rest,key=lambda c:-weights[c['id']]):
                if c['price']<=left and c['group'] not in taken:
                    picked.append(c['id'])
                    taken.add(c['group'])
                    left -= c['price']
            ids = tuple(sorted(picked))
            if ids and ids not in known:
                self.proposed.append(ids)
                yield ids
                limit -= 1
                if not limit:
                    break

    def report(self,done):
        """Descriptive data over all simulated teams, after model selection."""
        styles = defaultdict(lambda:[0]*11)
        skills = defaultdict(lambda:[0]*7)
        matched = 0
        for token,rows in self.observed.items():
            record = self.records[token] if self.records else None
            for p,r in zip(self.teams[token],rows):
                profile = styles[strategy(p)]
                profile[0] += 1
                for i in range(9):
                    profile[i+1] += r[i]
                profile[10] += sum(r[9:])
                if not self.matches(p):
                    continue
                matched += 1
                for s,count in zip(p['uma']['skills'],r[9:]):
                    sid = s['id']
                    if sid not in self.forms:
                        continue
                    v = skills[sid]
                    v[0] += 1
                    v[1] += r[0]
                    v[2] += count
                    v[3] += r[1]/r[0]
                    v[4] += r[2]/r[0]
                    if record:
                        v[5] += 1
                        v[6] += record[1]/record[0]
        starts = sum(row[1] for row in styles.values())
        if starts!=done*self.width*3:
            raise ValueError('Incomplete opponent sample.')
        groups = []
        for style,(size,n,wins,team,rank,early,time,gap,delay,good,casts) in sorted(styles.items()):
            groups.append(dict(style=style,runners=size,starts=n,wins=wins,teamWins=team,
                               rank=round(rank/n,2),early=round(early/n,2),good=good,
                               seconds=round(time/n/1000,3),gap=round(gap/n/1000,3),
                               delay=round(delay/n/1000,1),casts=round(casts/n,2)))
        seen = []
        for sid,(n,appearances,active,solo,team,records,historical) in skills.items():
            seen.append(dict(id=sid,runners=n,starts=appearances,active=active,
                             solo=round(solo/n,5),team=round(team/n,5),records=records,
                             historical=round(historical/records,5) if records else None))
        return dict(teams=len(self.observed),starts=starts,matched=matched,styles=groups,
                    skills=sorted(seen,key=lambda r:(-r['runners'],r['id'])),
                    sources=self.sources,proposed=len(self.proposed),style=self.style)
