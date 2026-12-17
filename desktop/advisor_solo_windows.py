"""Intersect course geometry with the distance predicates in a skill.

These are possible trigger locations in metres. Dynamic checks (such as
position, HP or having passed a rival) are left to the worker and pack model.
An unknown predicate must never erase an otherwise feasible skill.
"""
from functools import lru_cache

from sandbox_popularity import ATOM


@lru_cache(maxsize=4096)
def atoms(clause):
    return tuple((key,op,int(n)) for key,op,n in ATOM.findall(clause))


def gaps(intervals,d):
    end = 0.
    for a,b in intervals:
        if a>end:
            yield end,a
        end = max(end,b)
    if end<d:
        yield end,d


def intersect(one,two):
    return [(max(a,c),min(b,d)) for a,b in one for c,d in two if a<d and b>c]


def union(spans):
    result = []
    for lo,hi in sorted(spans):
        if result and lo<=result[-1][1]:
            result[-1] = result[-1][0],max(hi,result[-1][1])
        else:
            result.append((lo,hi))
    return tuple(result)


class Windows:
    """Shared geometry for a single race. Cache only this course's predicates."""

    def __init__(self,track):
        d = self.d = track['distance']
        self.phases = (0.,d/6,d*2/3,d*5/6,d)
        self.whole = [(0.,d)]
        self.areas = {}
        self.memo = {}
        if 'corners' in track:
            turns = [(c['start'],c['start']+c['length']) for c in track['corners']]
            area = self.areas
            area['corner','==',0] = list(gaps(turns,d))
            area['corner','!=',0] = turns
            area['all_corner_random','==',1] = turns
            for i in range(1,5):
                # Turns are numbered backwards from the finish. A set of four
                # random alternatives can sample the first available turn on
                # shorter layouts, so keep the union for random turn checks.
                area['corner','==',i] = [turns[j] for j in range(len(turns)+i-5,-1,-4)]
                area['corner_random','==',i] = turns
            a,b = turns[-1] if turns else (d,d)
            area['is_finalcorner','==',1] = [(a,d)] if turns else []
            area['is_finalcorner','==',0] = [(0.,a)] if turns else []
            area['is_finalcorner_random','==',1] = [(a,b)] if turns else []
            area['is_finalcorner_laterhalf','==',1] = [((a+b)/2,b)] if turns else []
        if track.get('straights'):
            segments = track['straights']
            straights = [(s['start'],s['end']) for s in segments]
            self.areas['straight_random','==',1] = straights
            self.areas['is_last_straight','==',1] = [straights[-1]]
            self.areas['last_straight_random','==',1] = [straights[-1]]
            start = straights[-1][0]
            self.areas['is_last_straight_onetime','==',1] = [(start,start+10)]
            if all('frontType' in s for s in segments):
                for side in (1,2):
                    self.areas['straight_front_type','==',side] = [
                        span for s,span in zip(segments,straights) if s['frontType']==side]
        if 'slopes' in track:
            slopes = track['slopes']
            if all('start' in q and 'length' in q for q in slopes):
                strips = [(q['start'],q['start']+q['length']) for q in slopes]
                self.areas['slope','==',0] = list(gaps(strips,d))
                for i,name in ((1,'up'),(2,'down')):
                    bands = [s for s,q in zip(strips,slopes) if q['slope']*(3-2*i)>0]
                    self.areas['slope','==',i] = bands
                    self.areas[name+'_slope_random','==',1] = bands
        self.areas['is_lastspurt','==',1] = [(d*2/3,d)]

    def bounds(self,key,op,n):
        d = self.d
        if key in ('phase','phase_random','phase_firsthalf_random','phase_laterhalf_random') and 0<=n<=3:
            a,b = self.phases[n:n+2]
            if op=='==':
                if key=='phase_firsthalf_random':
                    b = (a+b)/2
                if key=='phase_laterhalf_random':
                    a = (a+b)/2
                # A few phase checks have a ten-metre allowance at the end.
                # Be conservative so an unknown exception stays selectable.
                return [(a,b+10 if key=='phase' else b)]
            if op in ('>=','>'):
                return [(a if op=='>=' else b,d)]
            if op in ('<=','<'):
                return [(0.,b if op=='<=' else a)]
        if key=='remain_distance':
            if op=='==':
                return [(d-n,d-n+1)]
            if op in ('>=','<='):
                return [(d-n,d)] if op=='<=' else [(0.,d-n)]
        if key=='distance_rate_after_random' and op=='==':
            return [(d*n/100,d)]
        if key=='distance_rate' and op in ('>=','<='):
            return [(d*n/100,d)] if op=='>=' else [(0.,d*n/100)]
        return self.areas.get((key,op,n))

    def region(self,clause):
        if clause not in self.memo:
            spans = self.whole
            for item in atoms(clause):
                bounds = self.bounds(*item)
                if bounds is not None:
                    spans = intersect(spans,bounds)
                    if not spans:
                        break
            self.memo[clause] = union(spans)
        return self.memo[clause]
