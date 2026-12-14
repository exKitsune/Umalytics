"""Sufficient statistics for matched Advisor comparisons, independent of batch size."""
from collections import Counter, defaultdict
from itertools import combinations
from statistics import NormalDist

from advisor_interval import paired_win_interval
from advisor_search import panel_winners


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
        self.times = [Counter() for _ in variants] if self.cm and n>=100 else []

    def add(self,results,count):
        width = len(self.rows)
        stream = iter(results)
        for index in range(self.done,self.done+count):
            block = [next(stream,None) for _ in range(width)]
            if any(r is None for r in block):
                raise ValueError('Incomplete comparison panel.')
            half = int(index>=self.n//2)
            offset = index+1-half*(self.n//2)
            control = block[0]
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
                for trio in trios:
                    g = self.groups[i][trio]
                    g[0] += 1
                    g[1] += won
                    g[2] += solo
                    g[3] += value
            if self.changes:
                # 0 rival, 1 ally, 2 runner. Nine counts per pair, independent
                # of packet boundaries and the number of requested races.
                winners = [2 if r[1]==0 else int(r[0]) for r in block]
                for (i,j),matrix in self.changes.items():
                    matrix[3*winners[i]+winners[j]] += 1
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
        """Pairwise details for the UI. Reuse nine counts per pair, never re-simulate."""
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
            result[self.rows[other]['label']] = dict(changes=changes,personal=gap(personal),team=gap(team))
        return result

    def finish(self):
        n = self.n
        if self.done!=n or n<2:
            raise ValueError('Incomplete comparison panel.')
        alpha = .05/max(1,len(self.rows)-1)
        for i,row in enumerate(self.rows):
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
                if self.times:
                    row['fastDecile'] = fast_decile(self.times[i],n)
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
