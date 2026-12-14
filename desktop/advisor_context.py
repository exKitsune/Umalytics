"""Features for predicting the value of a purchase on unfamiliar courses.

Only skill mechanics, race geometry and the current participants are inputs.
The field summary is built from training trios before any comparison race.
"""
from math import sqrt
import re

from sandbox_popularity import static_checks


def _average(values):
    return sum(values)/max(1,len(values))


def _stats(p):
    s = p.get('uma',{}).get('stats',{})
    return tuple(s.get(k,0) for k in ('speed','stamina','power','guts','wisdom'))


def _skills(p):
    return (s['id'] for s in p.get('uma',{}).get('skills',()))


def _effects(metadata,i):
    return (e for b in metadata.get(str(i),{}).get('branches',()) for e in b.get('effects',()))


def field_profile(teams,metadata):
    """Bound setup cost even when every public team is available."""
    n = min(384,len(teams))
    runners = [p for j in range(n) for p in teams[j*len(teams)//n]]
    aces = [p for p in runners if not p.get('debuffer')] or runners
    scale = max(1,len(runners))
    drains = {}
    def stamina_loss(i):
        if i not in drains:
            drains[i] = max((max(0,-e.get('rawValue',0)) for e in _effects(metadata,i)
                             if e.get('type')==9 and e.get('targetType',1)>1), default=0)
        return drains[i]
    styles = [6*sum(p.get('strategy')==s for p in runners)/scale for s in range(1,6)]
    drain = sum(stamina_loss(i) for p in runners for i in _skills(p))
    typical = tuple(_average(x) for x in zip(*map(_stats,aces))) if aces else (0,)*5
    return dict(styles=styles,stats=typical,drain=6*drain/scale/100,
                debuffers=6*sum(bool(p.get('debuffer')) for p in runners)/scale,
                aptitude=_average([p.get('distance')=='S' for p in aces]),
                skills=_average([len(p.get('uma',{}).get('skills',())) for p in aces]))


def _window(condition, course):
    """Geometric estimate of the overlap with late acceleration, in metres.

    Keep alternatives separate. A skill on the final straight can fire
    immediately after the phase line on one track and far too late on another.
    """
    d = course['distance']
    line = d*2/3
    turns = course.get('corners',())
    last = turns[-1]['start'] if turns else d
    end = last+turns[-1]['length'] if turns else 0
    best = -d
    for part in condition.split('@'):
        lo,hi = 0,d
        if any(k in part for k in ('phase>=2','phase==2','is_lastspurt==1','phase_firsthalf_random==2')):
            lo = line
        if 'phase_firsthalf_random==2' in part:
            lo += d/24
        if 'phase==3' in part or 'phase_firsthalf_random==3' in part:
            lo = d*5/6
        if 'is_finalcorner_laterhalf==1' in part:
            lo = max(lo,(last+end)/2)
        elif 'is_finalcorner==1' in part:
            lo = max(lo,last)
        if 'is_finalcorner==0' in part:
            hi = min(hi,last)
        for op,x in re.findall(r'(?<!\w)remain_distance([<>]=)(\d+)',part):
            if op=='<=':
                lo = max(lo,d-int(x))
            else:
                hi = min(hi,d-int(x))
        for op,x in re.findall(r'(?<!\w)distance_rate([<>]=)(\d+)',part):
            if op=='>=':
                lo = max(lo,d*int(x)/100)
            else:
                hi = min(hi,d*int(x)/100)
        if 'corner!=0' in part:
            intervals = ((t['start'],t['start']+t['length']) for t in turns)
        elif 'corner==0' in part or 'straight_front_type' in part:
            intervals = ((s['start'],s['end']) for s in course.get('straights',()))
        else:
            intervals = ((0,d),)
        for start,stop in intervals:
            if max(lo,start)<min(hi,stop):
                at = max(lo,start)
                best = max(best, -abs(at-line))
                break
    return max(0, 1+best/180)


def _timing(cond,course):
    """Earliest useful trigger in metres relative to entry to late-race."""
    d = course['distance']
    at = re.search(r'remain_distance<=(\d+)',cond)
    if at:
        return d-int(at[1])
    if 'phase==1&corner==0' in cond:
        return min((max(s['start'],d/6) for s in course.get('straights',())
                    if s['end']>d/6),default=d)
    if 'slope==' in cond:
        downhill = 'slope==2' in cond
        return min((s['start'] for s in course.get('slopes',()) if
                    (s['slope']<0)==downhill and s['start']+s['length']>=200),default=d)
    if 'corner_random' in cond:
        # Treat turns as alternative regions, with a bias toward early checks.
        turns = course.get('corners',())
        return _average([t['start']+t['length']/2 for t in turns])
    if 'distance_rate_after_random==50' in cond:
        return d*.75
    if any(k in cond for k in ('phase==1','phase_random==1','phase_laterhalf_random==1')):
        return d*.42
    if 'distance_rate>=50' in cond:
        return d*.55
    return d*.86 if 'activate_count_end' in cond or 'is_lastspurt' in cond else d*.5


def _conditional_scale(runner, mates):
    """Approximate the engine's magnitude tiers before drawing mood and gates."""
    def tier(number, bounds):
        return .8+.1*sum(number>=t for t in bounds)
    uma = runner['uma']
    fans = uma.get('fans',0)
    factors = {10:tier(uma.get('careerWins',0),(6,14,18,25)),
               12:1. if fans>=99999999 else tier(fans,(20000,50000,100000,160000)),
               13:tier(max(_stats(runner)),(600,800,1000,1100))}
    for j,raw in enumerate(zip(*(_stats(v) for v in (runner,*mates))),3):
        effective = sum(v-max(v-1200,0)*.5 for v in raw)
        factors[j] = tier(effective,(1200,1800,2600,3600))
    return factors


def _available(branch, conditions):
    # Keep unknown/dynamic predicates, including the randomized gate.
    for text in (branch.get('precondition'),branch.get('condition')):
        if not any(all(key not in conditions or test(conditions[key],threshold)
                       for key,test,threshold in clause) for clause in static_checks(text)):
            return False
    return True


def _effect(i, metadata, course, conditions=None, factors=None):
    doc = metadata.get(str(i),{})
    branches = doc.get('branches',())
    bs = [b for b in branches if _available(b,conditions or {})]
    # Effects in a branch occur together. Never sum mutually exclusive branches.
    v = {}
    for b in bs:
        t = max(0,b.get('rawDuration',0))/10000
        for e in b.get('effects',()):
            x = e.get('rawValue',0)/10000 * (factors or {}).get(e.get('valueUsage'),1.)
            k = e.get('type')
            if e.get('targetType',1)!=1:
                k = 'rival_hp' if k==9 else 'rival_speed' if k==21 else 'rival_other'
                x = abs(x)
            elif k==10:
                x = 1-x
            for key,value in ((k,x),('duration',t),(('span',k),t*x)):
                if abs(value)>abs(v.get(key,0)):
                    v[key] = value
    cond = '@'.join(b.get('condition','') for b in bs)
    dur = v.get('duration',0)
    late = any(k in cond for k in ('is_lastspurt==1','phase>=2','phase==2','phase_firsthalf_random==2'))
    early = 'phase==0' in cond or 'activate_count_start' in cond
    middle = any(k in cond for k in ('phase_random==1','phase==1&','phase_laterhalf_random==1','phase_firsthalf_random==1'))
    passive = any(b.get('rawDuration')==-1 for b in bs)
    at = _window(cond,course) if v.get(31) or v.get(27) else 0.
    speed = v.get(('span',27),0)+v.get(('span',22),0)
    hp = v.get(9,0)*100
    d = course['distance']
    cooldown = min((b.get('rawCooldown',0)/10000 for b in bs),default=0)
    start = early or passive or bool(v.get(10))
    repeats = int(0<cooldown<100)
    def demand(phase):
        return max((int(x) for x in re.findall(r'activate_count_'+phase+r'>=(\d+)',cond)),default=0)
    when = _timing(cond,course) if hp else 0
    return dict(available=int(not branches or bool(bs)),need_heal=demand('heal'),need_middle=demand('middle'),need_start=demand('start'),
                heal_at=when/d,scheduled=int('remain_distance' in cond),heal_window=(when-d*2/3) if hp else 0,
                green_speed=v.get(1,0),green_stamina=v.get(2,0),green_power=v.get(3,0),
                green_guts=v.get(4,0),green_wit=v.get(5,0),vision=v.get(8,0),hp=hp,
                rival_hp=100*v.get('rival_hp',0),rival_speed=v.get('rival_speed',0),
                start_delay=v.get(10,0),lane=v.get(28,0),duration=dur,
                velocity=v.get(27,0),instant=v.get(22,0),accel=v.get(31,0),
                power_time=v.get(('span',31),0)*d/1000,travel=speed*d/1000,
                velocity_window=at*v.get(27,0),accel_window=at*v.get(31,0),
                accel_start=v.get(31,0)*early,accel_late=v.get(31,0)*late,
                accel_random=v.get(31,0)*('random' in cond),
                start=int(start),mid=int(middle),late=int(late),multi=repeats,
                corner=int('corner_random' in cond),straight=int('straight_random' in cond),
                extend=int('is_finalcorner' in cond),spurt=int('is_lastspurt' in cond),
                ordered=int('order' in cond),crowd=int('blocked' in cond or 'near' in cond),
                at_front=int('order==1' in cond),unconditional=int('always' in cond or passive),
                triggers=int('activate_count' in cond),random=int('random' in cond),
                evolved=int(doc.get('rarity')==6),branches=len(bs))


class RaceContext:
    """Reusable descriptors shared by offers and complete purchase proposals."""
    def __init__(self, metadata, course, settings, runner, mates, profile):
        self.course = course
        self.metadata = metadata
        self.effects = {}
        d = course['distance']
        speed,stamina,power,guts,wit = _stats(runner)
        strategy = runner['strategy']
        self.style = strategy
        self.factors = _conditional_scale(runner,mates)
        self.conditions = dict(running_style=1 if strategy==5 else strategy, is_basis_distance=int(d%400==0))
        for key,source in [('rotation','turn'), ('distance_type','distanceType'), ('ground_type','surface'),
                           ('track_id','raceTrackId')]:
            if source in course:
                self.conditions[key] = course[source]
        for key in ('season','weather','time','grade','ground'):
            if key in settings:
                self.conditions['ground_condition' if key=='ground' else key] = settings[key]
        field_speed,field_stamina,field_power,field_guts,field_wit = profile['stats']
        allies = [p for p in mates if not p.get('debuffer')]
        same = sum(p.get('strategy')==strategy for p in allies)
        front = sum(p.get('strategy',3)==1 for p in mates)
        mass = .8*(0,.95,.89,1,.995,.86)[strategy]
        self.capacity = d+mass*stamina
        # Approximate margin for a distance-scaled effort. The pilot observes
        # actual HP and full-spurt outcomes, including skill timing and traffic.
        self.reserve = 100*(mass*stamina/d-.24-.00005*(speed-1400)-.06*(sqrt(800/max(1,guts))-1))
        self.base = dict(distance=d,dirt=course.get('surface')==2,
            uphill=sum(q['length'] for q in course.get('slopes',()) if q['slope']>0)/d,
            downhill=sum(q['length'] for q in course.get('slopes',()) if q['slope']<0)/d,
            turn_count=len(course.get('corners',())),straight_count=len(course.get('straights',())),
            surface_drag=settings.get('ground',1),style=strategy,speed=speed,stamina=stamina,
            power=power,guts=guts,wit=wit,capacity=self.capacity/d,reserve=self.reserve,
            dist_grade=runner.get('distance')=='S',track_grade=runner.get('surface')=='S',
            style_grade=runner.get('strategyAptitude')=='S',pace_gap=speed-field_speed,
            power_gap=power-field_power,wit_gap=wit-field_wit,stamina_gap=stamina-field_stamina,
            guts_gap=guts-field_guts,field_aptitude=profile['aptitude'],drain=profile['drain'],
            n_debuff=profile['debuffers'],partners=len(allies),team_style=same,
            team_gap=max((_stats(p)[0] for p in allies),default=0)-speed,
            team_skills=sum(len(p.get('uma',{}).get('skills',())) for p in allies),
            expected_front=profile['styles'][0]+front,opposed=profile['styles'][strategy-1],
            crowded=sum(profile['styles'][:strategy-1]),opponent_skills=profile['skills'])

    def average_partners(self,runner,draws,profile):
        """Average the teammate-dependent inputs before estimating any purchase."""
        contexts = [RaceContext(self.metadata,self.course,{},runner,pair,profile) for pair in draws]
        for name in ('partners','team_style','team_gap','team_skills','expected_front'):
            self.base[name] = _average([ctx.base[name] for ctx in contexts])
        for key in range(3,8):
            self.factors[key] = _average([ctx.factors[key] for ctx in contexts])

    def effect(self,i):
        if i not in self.effects:
            self.effects[i] = _effect(i,self.metadata,self.course,self.conditions,self.factors)
        return self.effects[i]

    def features(self,i,active,inventory):
        v = self.effect(i)
        others = [self.effect(k) for k in inventory if k!=i]
        health = sum(o['hp'] for o in others if not o['need_heal'])
        extra = sum(o['green_stamina'] for o in others)*75/self.capacity
        margin = self.reserve+health+extra-self.base['drain']
        n = sum(o['start'] for o in others)
        demand = max((o['need_heal'] for o in others),default=0)
        opening = max((o['need_start'] for o in others),default=0)
        middle = max((o['need_middle'] for o in others),default=0)
        triggers = [o for o in others if o['hp']>0 and not o['need_heal']]
        times = sorted([o['heal_at'] for o in triggers]+([v['heal_at']] if v['hp']>0 else []))
        reach = times[demand-1] if demand and len(times)>=demand else 0
        return dict(self.base,**v,active=active,start_count=n,other_heal=health,
                    heal_trigger=demand,chain_count=len(triggers),missing=demand-len(triggers),
                    central_heal=(v['hp']>0 and demand==len(triggers)+1),
                    surplus_heal=(v['hp']>0 and demand>0 and len(triggers)>=demand),
                    trigger_time=reach,timing_fit=(max(0,1-abs(reach-2/3)*12) if v['hp']>0 else 0),
                    open_gate=int(bool(opening and v['start'] and opening-n==1)),
                    middle_gate=int(bool(middle and v['mid'] and middle>sum(o['mid'] for o in others))),
                    margin=margin,middle_count=sum(o['mid'] for o in others),
                    other_accel=sum(o['accel_window'] for o in others),
                    other_start=sum(o['accel_start'] for o in others),
                    other_speed=sum(o['travel'] for o in others),count=len(others),
                    gain=v['travel']*active,kick=v['accel']*active,
                    accel_fit=v['accel_window']*active,early_fit=v['accel_start']*active,
                    passive_gain=v['green_speed']*active*self.base['distance']/2000,
                    recovery_fit=v['hp']*active*max(0,min(1,(4-margin)/8)))
