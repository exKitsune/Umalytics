"""Sufficient statistics for matched Advisor comparisons, independent of batch size."""
from collections import Counter, defaultdict
from hashlib import blake2b
from itertools import combinations
from statistics import NormalDist

from advisor_interval import paired_win_interval
from advisor_search import panel_winners


def inventory_key(runner):
    """Local lookup for one effective checkout, including evolution choices.

    Preserve neither player identity nor the runner's inventory in the index.
    A different purchase order producing the same race skills is the same build.
    """
    skills = sorted((s['id'],s.get('level',1)) for s in runner['uma']['skills'])
    return blake2b(repr(skills).encode('ascii'),digest_size=16).hexdigest()


def screening_counts(counts, entries):
    """Index only full competitive races. Pilot omissions have a different purpose."""
    result = Counter()
    for ids,n in counts.items():
        if n:
            result[inventory_key(entries[ids])] += n
    return dict(result)


def fast_decile(histogram, n):
    """Mean of the fastest tenth, using bounded millisecond bins."""
    take = max(1, n//10)
    left, total = take, 0
    for ms in sorted(histogram):
        used = min(left, histogram[ms])
        total += used*ms
        left -= used
        if not left:
            return total / take / 1000
    raise ValueError('Incomplete finish times.')


def finish_profiles(rows,times,n):
    """Publish a common, bounded histogram without retaining individual runs.

    Bins are half-open millisecond intervals. Store exact quantiles before
    combining bins so one anomalous finish cannot change the reported spread.
    """
    if not times or not all(times):
        return
    start = min(map(min,times))
    end = max(map(max,times))
    width = 1
    while (end-start)//width>=128:
        width *= 2
    count = (end-start)//width+1
    for row,hist in zip(rows,times,strict=True):
        bins = [0]*count
        seen = 0
        for ms in sorted(hist):
            hits = hist[ms]
            bins[(ms-start)//width] += hits
            for k,label in ((1,'p10'),(9,'p90')):
                if 10*seen<k*n<=10*(seen+hits):
                    row[label] = ms/1000
            seen += hits
        row.update(medianTime=median_finish(hist,n),fastDecile=fast_decile(hist,n),
                   slowDecile=-fast_decile({-ms:c for ms,c in hist.items()},n),
                   finishBins=dict(start=start,width=width,counts=bins))


def hp_profiles(rows,remaining,n):
    """Finish-line HP in hundredths of a percent. Reserve bin 0 for zero.
    Positive bins include their upper bound. Never impute older worker data.
    """
    if not remaining or n<=0 or any(sum(hist.values())!=n for hist in remaining):
        return
    highest = max(map(max,remaining))
    width = next(w for w in (1,2,5,10,20,25,50,100) if highest<=100*w)
    for row,hist in zip(rows,remaining,strict=True):
        counts = [0]*(1+(highest+width-1)//width)
        seen = 0
        summary = dict(width=width,counts=counts,median=_median(hist,n)/100,
                       lowCount=sum(v for hp,v in hist.items() if hp<=300))
        for hp,hits in sorted(hist.items()):
            counts[(hp+width-1)//width] += hits
            for k,label in ((1,'p10'),(9,'p90')):
                if 10*seen<k*n<=10*(seen+hits):
                    summary[label] = hp/100
            seen += hits
        row['hpBins'] = summary


def median_finish(histogram,n):
    """Middle finish in seconds, averaging both middle observations for even n."""
    return _median(histogram,n)/1000


def _median(histogram,n):
    if n<=0 or sum(histogram.values())!=n:
        raise ValueError('Incomplete finish times.')
    left = (n-1)//2
    seen = 0
    first = None
    for ms in sorted(histogram):
        seen += histogram[ms]
        if first is None and seen>left:
            first = ms
        if seen>n//2:
            return (first+ms)/2
    raise ValueError('Incomplete finish times.')


class Difference:
    """Online paired differences. Keep discordant counts for binary intervals."""
    __slots__ = ('up','down','avg','m2')
    def __init__(self):
        self.up = self.down = 0
        self.avg = self.m2 = 0.

    def add(self,x,n):
        self.up += x>0
        self.down += x<0
        d = x-self.avg
        self.avg += d/n
        self.m2 += d*(x-self.avg)

    def error(self,n):
        return (max(0.,self.m2)/(n*(n-1)))**.5

    def bounds(self,n,alpha):
        return list(paired_win_interval(self.up,self.down,n,alpha))


class RaceConditions:
    """Keep paired event counts from a rematch. A missing flag stays unknown."""
    def __init__(self):
        self.samples = 0
        self.pairs = {key:[0,0,Difference()] for key in ('rushed','spurt')}
        # For races in which only one build won, count the other placing.
        # Store one small histogram per direction, never individual runs.
        self.other_places = [[0]*8,[0]*8]
        self.only_first, self.only_second = Counter(), Counter()

    def observe(self,stream):
        rows = iter(stream)
        for a in rows:
            b = next(rows,None)
            if b is None:
                raise ValueError('Incomplete rematch.')
            self.samples += 1
            first,second = a[1],b[1]
            if (first==0)!=(second==0):
                self.other_places[int(second==0)][max(first,second)-1] += 1
            # Common activations cancel. Store only discordant counts, then use
            # the existing per-build totals to report their two rates.
            if a[2] is not None and b[2] is not None:
                one,two = set(a[2]),set(b[2])
                self.only_first.update(one-two)
                self.only_second.update(two-one)
            for key,counts in self.pairs.items():
                if counts is None:
                    continue
                first,second = a[5].get(key),b[5].get(key)
                if type(first)!=bool or type(second)!=bool:
                    self.pairs[key] = None
                    continue
                counts[0] += first
                counts[1] += second
                counts[2].add(int(first)-int(second),self.samples)
            yield a
            yield b

    def report(self):
        return {key:[a,b,*pairs.bounds(self.samples,.05/2)]
                for key,counts in self.pairs.items() if counts is not None and self.samples
                for a,b,pairs in (counts,)}

    def shared_activations(self,skills,rows):
        """Adjust for every common skill, including those that never triggered."""
        totals = [r['activations'] for r in rows]
        if not self.samples or not skills or None in totals:
            return {}
        result = {}
        for sid in sorted(skills):
            first,second = (counts[sid] for counts in totals)
            if first==second:
                continue
            up,down = self.only_first[sid],self.only_second[sid]
            if up-down!=first-second:
                raise ValueError('Inconsistent paired activation counts.')
            lo,hi = paired_win_interval(up,down,self.samples,.05/len(skills))
            if lo>0 or hi<0:
                result[str(sid)] = [first,second,lo,hi]
        return result


class LineupSplits:
    """Paired totals grouped only by facts known before the start.

    Opposing debuffers use three bins, capped at two. A runner can have
    company in its strategy from either team. The six intersections are
    kept separate so a marginal split cannot hide a different field mix.
    """
    def __init__(self,*,roles=False,strategy=None):
        self.roles = roles
        self.strategy = strategy
        self.groups = {}

    @staticmethod
    def style(runner):
        style = runner.get('strategy') if isinstance(runner,dict) else None
        # Match the engine's base_running_style, including debuffers.
        return 1 if style==5 else style if style in (1,2,3,4) else None

    def group(self,others):
        pressure = min(2,sum(bool(p.get('debuffer')) for p in others[2:])) if self.roles else None
        shared = None
        if self.strategy and len(others)==8:
            styles = [self.style(p) for p in others]
            if None not in styles:
                shared = self.strategy in styles
        return pressure,shared

    def observe(self,fields,stream):
        rows = iter(stream)
        for others in fields:
            a,b = next(rows,None),next(rows,None)
            if a is None or b is None:
                raise ValueError('Incomplete rematch.')
            k = self.group(others)
            if k not in self.groups:
                self.groups[k] = [0,[0,0,0],[0,0,0],[Difference() for _ in range(3)]]
            group = self.groups[k]
            group[0] += 1
            n,first,second,pairs = group
            for j,(x,y) in enumerate(((a[1]==0,b[1]==0),(a[0],b[0]),(a[3],b[3]))):
                if j==2 and (type(x)!=bool or type(y)!=bool):
                    pairs[j] = None
                if pairs[j] is not None:
                    first[j] += int(x)
                    second[j] += int(y)
                    pairs[j].add(int(x)-int(y),n)
            yield a
            yield b
        if next(rows,None) is not None:
            raise ValueError('Unexpected rematch results.')

    def report(self,by_roles=True,by_style=False):
        # With missing role/style data suppress the entire affected table.
        # Never present a partial sample as the full schedule.
        if not self.groups or any((by_roles and d is None) or (by_style and s is None)
                                  for d,s in self.groups):
            return []
        bins = defaultdict(list)
        for (d,s),values in self.groups.items():
            bins[(d if by_roles else None,s if by_style else None)].append(values)
        if len(bins)<2:
            return []
        result = []
        # Paired binary intervals only need counts of discordant outcomes.
        alpha = .05/(3*(3 if by_roles else 1)*(2 if by_style else 1))
        for (d,s),groups in sorted(bins.items()):
            n = sum(g[0] for g in groups)
            row = dict(samples=n)
            if by_roles:
                row['debuffers'] = d
            if by_style:
                row['shared'] = s
            for i,key in enumerate(('personal','team','exhaustion')):
                pairs = [g[3][i] for g in groups]
                if all(p is not None for p in pairs):
                    lo,hi = paired_win_interval(sum(p.up for p in pairs),sum(p.down for p in pairs),n,alpha)
                    row[key] = [sum(g[1][i] for g in groups),sum(g[2][i] for g in groups),lo,hi]
            result.append(row)
        return result

    def tables(self):
        result = {}
        if self.roles:
            result['byDebuffers'] = self.report()
        styles = self.report(False,True) if self.strategy else []
        if styles:
            result.update(strategy=self.strategy,byStrategy=styles)
            if result.get('byDebuffers'):
                result['byLineup'] = self.report(True,True)
        return result


def close_runner_alternative(rows):
    """Find a faster finalist inside a narrow, statistically unresolved WR gap.

    A placement signal is useful when one or two changed results decide
    the order. Never change observed wins, the leader or the gap intervals.
    """
    finalists = [row for row in rows if row['label'].startswith('Build ')]
    if len(finalists)<2:
        return None
    lead = max(finalists,key=lambda r:(r['solo'],-r['cost']))
    n = lead['samples']
    if n<2000 or lead['solo']<10 or 'gap' in lead:
        return None
    def gain(row):
        gap = row.get('gap',{})
        bounds = gap.get('bounds')
        if (gap.get('leader')!=lead['label'] or not bounds or not bounds[0]<=0<=bounds[1]
                or row['samples']!=n or lead['solo']-row['solo']>.003*n):
            return 0.
        seconds = lead['finishTime']-row['finishTime']
        place = lead['mean']-row['mean']
        if seconds<=0 or place<=0:
            return 0.
        return (row['solo']-lead['solo'])/n+.06*seconds+.01*place
    other = max(finalists,key=gain)
    if gain(other)<=0:
        return None
    return dict(label=other['label'],leader=lead['label'],wins=lead['solo']-other['solo'],
                seconds=lead['finishTime']-other['finishTime'],places=lead['mean']-other['mean'])


class FieldSplits:
    """Matched validation outcomes by rival composition, never by race result.

    One pass across the six rivals per draw. Hold only aggregate discordances
    for the requested objective and the predeclared subgroups.
    """
    def __init__(self):
        self.counts = Counter()
        self.flips = defaultdict(Counter)
        self.complete = True

    def add(self,others,block,pairs,personal,roles):
        if len(others)!=8 or any(not isinstance(r,dict) for r in others[2:]):
            self.complete = False
            return
        rivals = others[2:]
        keys = []
        if roles:
            pressure = sum(bool(r.get('debuffer')) for r in rivals)
            keys.append(('none','one','several')[min(2,pressure)])
        styles = [LineupSplits.style(r) for r in rivals]
        if None not in styles:
            rear = sum(s>=3 for s in styles)
            keys.append('late' if rear>=4 else 'front' if rear<=2 else 'mixed')
        self.counts.update(keys)
        wins = [int(r[1]==0 if personal else r[0]) for r in block]
        for i,j in pairs:
            if wins[i]!=wins[j]:
                self.flips[(i,j) if wins[i] else (j,i)].update(keys)

    def compare(self,i,j,n):
        if not self.complete:
            return {}
        result = {}
        for names in (('none','one','several'),('late','mixed','front')):
            if sum(self.counts[k] for k in names)!=n:
                continue
            for k in names:
                if k=='mixed' or k=='one':
                    continue
                size = self.counts[k]
                if min(size,n-size)<100:
                    continue
                up,down = self.flips[i,j],self.flips[j,i]
                result[k] = [size,up[k],down[k],
                             sum(up[z] for z in names if z!=k),sum(down[z] for z in names if z!=k)]
        return result


class Comparison:
    """Consume whole fields. Never reset a validation half at a packet boundary."""
    def __init__(self,variants,n,goal):
        self.variants,self.n,self.goal = variants,n,goal
        self.done = 0
        self.rows = [dict(label=label,ids=ids,cost=cost,samples=n,team=0,solo=0,mean=0,
                          value=0,empty=0,activations=Counter()) for label,ids,cost,_ in variants]
        self.details = [Counter() for _ in variants]
        self.groups = [defaultdict(lambda:[0,0,0,0]) for _ in variants]
        self.personal = [Difference() for _ in variants]
        self.baseline = [Difference() for _ in variants]
        self.panels = [[Difference() for _ in variants] for _ in range(2)]
        self.totals = [[0]*len(variants) for _ in range(2)]
        self.builds = [i for i,v in enumerate(variants) if v[0].startswith('Build ')]
        self.finalists = sorted(self.builds+[i for i,v in enumerate(variants) if v[0]=='Your plan'])
        self.paired = {(i,j):Difference() for i,j in combinations(self.finalists,2)}
        self.cm = goal in ('solo','team')
        self.changes = {key:[0]*9 for key in self.paired} if self.cm else {}
        # Ordered exhaustion discordances only. None on older workers stays
        # unknown even if another packet supplies the missing HP flag.
        self.exhaustion = {pair:[0,0] for pair in self.changes}
        self.times = [Counter() for _ in variants] if self.cm and n>=100 else []
        self.remaining = [Counter() for _ in self.times]
        # On the very same draws, how often did a faster finish matter?
        # Count leads >=10ms separately from flips of the chosen objective.
        self.pace = {pair:[0,0,0,0] for pair in self.changes} if self.times else {}

        self.fields = FieldSplits()
        self.windows = None

    def watch(self,races,variants,params):
        if self.cm and getattr(races,'report_windows',False):
            from advisor_windows import SpurtWindows
            tracker = SpurtWindows(races,variants,params)
            if tracker.rows:
                self.windows = tracker

    def add(self,results,count,*,fields=None,roles=False):
        width = len(self.rows)
        stream = iter(results)
        for index in range(self.done,self.done+count):
            block = [next(stream,None) for _ in range(width)]
            if any(r is None for r in block):
                raise ValueError('Incomplete comparison panel.')
            half = int(index>=self.n//2)
            offset = index+1-half*(self.n//2)
            control = block[0]
            if self.windows:
                self.windows.observe(block)
            for i,(won,place,active,empty,value,detail,trios) in enumerate(block):
                row = self.rows[i]
                solo = int(place==0)
                row['team'] += won
                row['solo'] += solo
                row['mean'] += place+1
                row['value'] += value
                if type(empty)!=bool:
                    row['empty'] = None
                elif row['empty'] is not None:
                    row['empty'] += empty
                if active is None:
                    row['activations'] = None
                elif row['activations'] is not None:
                    row['activations'].update(active)
                self.totals[half][i] += value
                self.personal[i].add(solo-int(control[1]==0),index+1)
                self.panels[half][i].add(int(won)-int(control[0]),offset)
                self.baseline[i].add(value-control[4],index+1)
                parts = self.details[i]
                if self.goal=='trials':
                    parts.update(detail)
                else:
                    parts['spurt'] += detail['spurt']
                    parts['seconds'] += detail['seconds']
                    if self.times:
                        self.times[i][round(detail['seconds']*1000)] += 1
                        if 'finishHp' in detail:
                            self.remaining[i][detail['finishHp']] += 1
                for trio in trios:
                    g = self.groups[i][trio]
                    g[0] += 1
                    g[1] += won
                    g[2] += solo
                    g[3] += value
            if self.changes and fields is not None:
                self.fields.add(fields[index-self.done][0],block,self.changes,self.goal=='solo',roles)
            if self.changes:
                # 0 rival, 1 ally, 2 runner. Nine counts per pair, independent
                # of packet boundaries and the number of requested races.
                winners = [2 if r[1]==0 else int(r[0]) for r in block]
                for (i,j),matrix in self.changes.items():
                    matrix[3*winners[i]+winners[j]] += 1
                    if self.pace:
                        gap = block[i][5]['seconds']-block[j][5]['seconds']
                        if abs(gap)>=.01-1e-8:
                            first = int(gap>0)
                            counts = self.pace[i,j]
                            counts[first] += 1
                            if block[i][4]!=block[j][4]:
                                counts[first+2] += 1
                    a,b = block[i][3],block[j][3]
                    if a!=b and type(a)==bool and type(b)==bool:
                        self.exhaustion[i,j][int(b)] += 1
            for (i,j),diff in self.paired.items():
                diff.add(block[i][4]-block[j][4],index+1)
        if next(stream,None) is not None:
            raise ValueError('Unexpected comparison results.')
        self.done += count

    def agreement(self):
        return panel_winners([[segment[i] for i in self.builds] for segment in self.totals])

    def switches(self, i, reference):
        """Return wins changing hands from the reference to row i."""
        m = self.changes[min(i,reference),max(i,reference)]
        if i>reference:
            m = [m[a+3*b] for a in range(3) for b in range(3)]
        return dict(won=m[6],lost=m[2],allyWon=m[3],allyLost=m[1],
                    fromAlly=m[7],toAlly=m[5])

    def comparisons(self, i):
        """Reuse the winner and exhaustion counts for each matched pair."""
        if not self.changes or i not in self.finalists:
            return {}
        result = {}
        # All two-way finalist comparisons, across both objectives.
        alpha = .05/(2*len(self.changes))
        for other in self.finalists:
            if other==i:
                continue
            changes = self.switches(i,other)
            personal = changes['won']+changes['fromAlly'],changes['lost']+changes['toAlly']
            team = changes['won']+changes['allyWon'],changes['lost']+changes['allyLost']
            def gap(counts):
                return list(paired_win_interval(*counts,self.n,alpha))
            record = dict(changes=changes,personal=gap(personal),team=gap(team))
            if self.pace:
                fast,slow,f_flips,s_flips = self.pace[min(i,other),max(i,other)]
                record['pace'] = [fast,slow,f_flips,s_flips] if i<other else [slow,fast,s_flips,f_flips]
            splits = self.fields.compare(i,other,self.n)
            if splits:
                record['fields'] = splits
            if self.rows[i]['empty'] is not None and self.rows[other]['empty'] is not None:
                # Separate, simultaneous family for the secondary HP outcome.
                # Positive delta means this runner exhausted more often.
                a,b = self.exhaustion[min(i,other),max(i,other)]
                more,less = (a,b) if i<other else (b,a)
                record['exhaustion'] = list(paired_win_interval(more,less,self.n,.05/len(self.changes)))
            result[self.rows[other]['label']] = record
        return result

    def finish(self):
        n = self.n
        if self.done!=n or n<2:
            raise ValueError('Incomplete comparison panel.')
        alpha = .05/max(1,len(self.rows)-1)
        for i,row in enumerate(self.rows):
            if self.windows:
                readings = [r for r in self.windows.report() if r['label']==row['label']]
                if readings:
                    row['spurtWindows'] = readings
            diff = self.baseline[i]
            row.update(delta=diff.avg,se=diff.error(n),mean=row['mean']/n,value=row['value']/n)
            if row['activations'] is not None:
                row['activations'] = {str(k):v for k,v in row['activations'].items()}
            a,b = (p[i] for p in self.panels)
            row['panels'] = [dict(delta=d.up-d.down,interval=d.bounds(m,alpha/2) if i else None)
                             for d,m in ((a,n//2),(b,n-n//2))]
            up,down = a.up+b.up,a.down+b.down
            row.update(gained=up,lost=down,interval=list(paired_win_interval(up,down,n,alpha)) if i else None)
            if i:
                d = self.personal[i]
                row['personal'] = dict(gained=d.up,lost=d.down,interval=d.bounds(n,alpha))
            row['matchups'] = [dict(styles=k,n=v[0],team=v[1],solo=v[2],points=v[3])
                               for k,v in sorted(self.groups[i].items(),key=lambda t:(-t[1][0],t[0]))]
            if self.goal=='trials':
                row['breakdown'] = {k:v/n for k,v in self.details[i].items()}
            else:
                row.update(fullSpurt=self.details[i]['spurt'],finishTime=self.details[i]['seconds']/n)
        finish_profiles(self.rows,self.times,n)
        hp_profiles(self.rows,self.remaining,n)
        if self.paired:
            lead = max(self.finalists,key=lambda i:(self.rows[i]['value'],-self.rows[i]['cost']))
            alpha = .05/len(self.paired)
            z = NormalDist().inv_cdf(1-alpha/2)
            for i in self.finalists:
                if i==lead:
                    continue
                d = self.paired[min(i,lead),max(i,lead)]
                gap = dict(leader=self.rows[lead]['label'],delta=d.avg if i<lead else -d.avg,margin=z*d.error(n))
                if self.goal in ('team','solo'):
                    lo,hi = d.bounds(n,alpha)
                    gap['bounds'] = [lo,hi] if i<lead else [-hi,-lo]
                    # Compare the displayed list against the leader.
                    # A different teammate winning the same race changes neither.
                    gap['gained'],gap['lost'] = (d.up,d.down) if i<lead else (d.down,d.up)
                    gap['changes'] = self.switches(i,lead)
                self.rows[i]['gap'] = gap
        return self.rows
