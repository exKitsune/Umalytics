"""Small analytic pack model for Custom races. Never creates opponent builds.

Use the local catalogue to estimate likely running styles on the selected
surface and distance. Integrate over style counts and rank bands. A scenario
is a sensitivity check, not an estimate of the actual matchmaking pool.
"""
from functools import lru_cache
from itertools import product
from math import comb, exp
import re

from advisor_solo_context import COMPARE as TESTS, DEFAULT_FIELD, MAX_FIELD, clamp, threshold
from advisor_solo_windows import atoms
from sandbox_popularity import ATOM


STRENGTH = {'weaker':-1,'typical':0,'stronger':1}


def field_strength(value):
    if not isinstance(value,str) or value not in STRENGTH:
        raise ValueError('Choose a weaker, typical or stronger field.')
    return value


PACKS = ('mixed','front','late','alone')
PREFERENCES = ('balanced','reliable','upside')
STYLES = ('nige','senko','sashi','oikomi')
AUTO = (0,)*(DEFAULT_FIELD-1)


def field_settings(size=DEFAULT_FIELD,allies=None):
    """Expected size includes the user. At least one runner must be a rival."""
    if type(size)!=int or not 2<=size<=MAX_FIELD:
        raise ValueError(f'Choose a field size from 2 to {MAX_FIELD}, including your runner.')
    if allies is None:
        allies = min(2,size-2)
    if type(allies)!=int or not 0<=allies<=min(2,size-2):
        raise ValueError('Leave space in the field for at least one rival.')
    return size,allies


def lineup(value=None,size=DEFAULT_FIELD):
    """Teammates first, then rivals. Zero leaves a strategy unknown."""
    size,_ = field_settings(size)
    if value is None:
        return (0,)*(size-1)
    if (not isinstance(value,(list,tuple)) or len(value)!=size-1
            or any(type(i)!=int or not 0<=i<=5 for i in value)):
        raise ValueError(f'Choose Auto or a strategy for each of the other {size-1} runners.')
    return tuple(value)


@lru_cache(maxsize=MAX_FIELD)
def posts(size):
    """One entry per gate. Mirrors GlobalSim's gate_block table."""
    if size<=8:
        return tuple(range(1,size+1))
    base,extra = divmod(size,8)
    return tuple(post for post in range(1,9) for _ in range(base+(post>8-extra)))


def fixed_counts(slots):
    # GlobalSim groups Runaway with Front Runner for roster conditions.
    return (slots.count(1)+slots.count(5),slots.count(2),slots.count(3),slots.count(4))


def expected(slots, prior):
    known = fixed_counts(slots)
    unknown = slots.count(0)
    return tuple((k+unknown*q)/len(slots) for k,q in zip(known,prior))


def preferences(pack,risk):
    if pack not in PACKS or risk not in PREFERENCES:
        raise ValueError('Choose a pack and a race objective.')
    return pack,risk


def affinities(track,aptitudes):
    """Each outfit gets one vote, split over its strong strategies.

    Use a smooth floor for trainable grades. A weak aptitude can be raised,
    but does not dominate when a new surface has few suitable outfits.
    """
    grades = dict(S=1.,A=1.,B=.6,C=.25,D=.105,E=.04,F=.015,G=.005)
    course = track.get('distanceType')
    ground = track.get('surface')
    counts = [2.]*4
    total = 0
    if course in (1,2,3,4) and ground in (1,2):
        for row in aptitudes.values():
            if not isinstance(row,(list,tuple)) or len(row)!=10 or any(x not in grades for x in row):
                continue
            fit = grades[row[ground-1]]*grades[row[course+1]]
            choices = [grades[x] for x in row[6:]]
            norm = sum(choices)
            for j,value in enumerate(choices):
                counts[j] += fit*value/norm
            total += 1
    # This describes possible strategies, not popularity. Pull towards an
    # even mix to avoid treating the number of outfits as a usage survey.
    norm = sum(counts)
    return total,tuple(.5*v/norm+.125 for v in counts)


def profile_mix(mix,shape):
    # Keep a share of each viable strategy, including the light tail of a
    # skewed field. The training panels used similarly skewed trios.
    factors = {'front':(1.4,1.,.16,.06),'late':(.06,.16,1.,1.65)}.get(shape)
    if not factors:
        return mix
    style = [a*b for a,b in zip(mix,factors)]
    return tuple(v/sum(style) for v in style)


def field_preview(track,aptitudes):
    """Send only course-specific proportions, never rosters, to the setup UI."""
    total,mix = affinities(track,aptitudes)
    return dict(outfits=total,profiles={k:profile_mix(mix,k) for k in PACKS if k!='alone'})


@lru_cache(maxsize=128)
def spread(style,mix,slots=AUTO):
    """Distribution of the runner's rank among the expected runners.

    A same-style rival is exchangeable. Adjacent styles overlap more than
    distant ones. Mid/late speed and the spurt blur these bands further.
    """
    probabilities = []
    for phase in (.93,.55,.31):
        if not any(slots):
            p = sum(q/(1+exp((j+1-style)*2.1*phase)) for j,q in enumerate(mix))
            probabilities.append(tuple(distribution(p,len(slots))))
            continue
        # Convolve individual chances of being ahead. Conditioning
        # on known styles narrows a band even if its expected mix is identical.
        odds = [1/(1+exp((j+1-style)*2.1*phase)) for j in range(4)]
        average = sum(q*r for q,r in zip(mix,odds))
        mass = [1.]
        for slot in slots:
            p = (1/(1+exp((.45-style)*2.1*phase)) if slot==5
                 else odds[slot-1] if slot else average)
            mass = [(1-p)*a+p*b for a,b in zip(mass+[0.],[0.]+mass)]
        probabilities.append(tuple(mass))
    return tuple(probabilities)


def distribution(p,n=DEFAULT_FIELD-1):
    return (comb(n,k)*p**k*(1-p)**(n-k) for k in range(n+1))


def positions(cond,style,mix,slots=AUTO):
    """Union OR branches over the same possible ranks. Round like the worker."""
    bands = spread(style,mix,slots)
    size = len(slots)+1
    best = [0.]*size
    for term in cond.split('@'):
        checks = [(TESTS[op],threshold(int(n),size) if k=='order_rate' else int(n))
                  for k,op,n in ATOM.findall(term) if k in ('order','order_rate')]
        phase = 2 if any(k in term for k in ('phase==3','is_lastspurt','phase_random==3')) else (
            1 if any(k in term for k in ('is_finalcorner','phase>=2','phase==2','distance_rate>=50')) else 0)
        for j,p in enumerate(bands[phase]):
            if all(test(j+1,t) for test,t in checks):
                best[j] = max(best[j],p)
    return clamp(sum(best))


# On an empty course the worker uses a single gate, popularity 1 and
# one runner. Test both the precondition and activation of each branch.
# A rank fraction is rounded to a runner count, including a possible zero.
ALONE = dict(order=1,popularity=1,post_number=1,running_style_count_same=1,
             running_style_count_same_rate=1,same_skill_horse_count=1,
             running_style_equal_popularity_one=1,change_order_onetime=0,
             change_order_up_end_after=0,change_order_up_finalcorner_after=0,
             is_overtake=0,blocked_front=0,blocked_front_continuetime=0,
             blocked_side_continuetime=0,near_count=0,is_surrounded=0,
             infront_near_lane_time=0,behind_near_lane_time=0,is_behind_in=0,
             overtake_target_time=0,overtake_target_no_order_up_time=0,
             order_rate_in20_continue=0,order_rate_in40_continue=0,
             compete_fight_count=0,temptation_opponent_count_infront=0,
             temptation_opponent_count_behind=0,is_other_character_activate_advantage_skill=0)
for name in STYLES:
    ALONE['running_style_count_'+name+'_otherself'] = 0
    ALONE['running_style_temptation_opponent_count_'+name] = 0


def solo_possible(ctx,i):
    """Only rule out known impossibilities. An unknown clause stays viable."""
    def allows(clause):
        for k,op,t in atoms(clause):
            if k in ('bashin_diff_infront','bashin_diff_behind'):
                # No adjacent runner means no comparison, even for <=.
                return False
            if k in ('order_rate','running_style_count_same_rate'):
                if not TESTS[op](1,int(t/100+.5)):
                    return False
            elif k in ALONE and not TESTS[op](ALONE[k],t):
                return False
        return True
    ctx.describe(i)
    return any(all(any(allows(c) for c in (b.get(k) or '').split('@'))
                   for k in ('condition','precondition')) for b in ctx.branches.get(i,()))


def feasible_ranks(conditions,size):
    """Evaluate simultaneous rank tests against a single discrete position.

    Precondition and activation can be reached at different times. An
    unknown clause stays possible. Never exclude by an estimated probability.
    """
    for clause in conditions.split('@'):
        tests = []
        for name,op,n in atoms(clause):
            if name=='order' or name=='order_rate':
                tests.append((TESTS[op],n if name=='order' else threshold(n,size)))
            if name=='popularity' and not any(TESTS[op](k,n) for k in range(1,size+1)):
                break
            if name in ('near_count','near_infront_count') and not any(TESTS[op](k,n) for k in range(size)):
                break
            if name.startswith('order_rate_in') and op=='==' and n==1:
                match = re.fullmatch(r'order_rate_in(\d+)_continue',name)
                if match and threshold(int(match[1]),size)<1:
                    break
        else:
            if any(all(test(rank,n) for test,n in tests) for rank in range(1,size+1)):
                return True
    return False


def post_count(cond,size):
    """Count starting gates that satisfy at least one post requirement."""
    clauses = [[(TESTS[op],n) for key,op,n in atoms(clause) if key=='post_number']
               for clause in cond.split('@')]
    if not all(clauses):
        return None
    return sum(any(all(test(post,n) for test,n in row) for row in clauses) for post in posts(size))


def popularity_probability(cond,size=DEFAULT_FIELD):
    """Integrate mutually exclusive popularity and lottery branches.

    With no opponents, assume exchangeable popularity ranks. A single lot
    is drawn for a runner. Two overlapping OR arms share the same roll.
    Leave any compound position or timing requirement to the full model.
    """
    arms = []
    for clause in cond.split('@'):
        terms = ATOM.findall(clause)
        if not any(k=='popularity' for k,_,_ in terms):
            return None
        tests = []
        chance = 1.
        for key,op,n in terms:
            if key=='popularity':
                tests.append((TESTS[op],int(n)))
            elif key=='random_lot' and op=='==':
                chance = min(chance,clamp(int(n)/100))
            else:
                return None
        arms.append((tests,chance))
    return sum(max((p for tests,p in arms if all(test(rank,n) for test,n in tests)),default=0.)
               for rank in range(1,size+1))/size


def roster_probability(cond,style,mix,slots=AUTO):
    """Analytic probabilities for start slots and strategy-count passives."""
    size = len(slots)+1
    clauses = []
    for clause in cond.split('@'):
        parts = []
        for k,op,n in ATOM.findall(clause):
            n = int(n)
            if k=='post_number':
                parts.append(('gate',TESTS[op],n,0))
            elif k in ('running_style_count_same','running_style_count_same_rate'):
                if k.endswith('_rate'):
                    n = threshold(n,size)
                parts.append((style,TESTS[op],n,1))
            elif k.startswith('running_style_count_') and k.endswith('_otherself'):
                name = k[20:-10]
                if name in STYLES:
                    parts.append((STYLES.index(name)+1,TESTS[op],n,0))
        if not parts:
            return None
        clauses.append(parts)
    # Never assume independent multinomial counts when several styles occur
    # in one predicate. With 17 peers there are only 1,140 possible counts.
    known = (0,*fixed_counts(slots))
    unknown = slots.count(0)
    keys = {k for c in clauses for k,*_ in c}
    if len(keys)==1:
        key, = keys
        dist = [1/size]*size if key=='gate' else distribution(mix[key-1],unknown)
        return sum(p for n,p in enumerate(dist)
                   if any(all(test(posts(size)[n] if k=='gate' else n+known[k]+skip,need)
                              for k,test,need,skip in c) for c in clauses))
    result = 0.
    for a,b,c in product(range(unknown+1),repeat=3):
        d = unknown-a-b-c
        if d<0:
            continue
        counts = (0,a,b,c,d)
        chance = comb(unknown,a)*comb(unknown-a,b)*comb(c+d,c)
        for count,p in zip(counts[1:],mix):
            chance *= p**count
        for gate in posts(size):
            if any(all(test(gate if k=='gate' else counts[k]+known[k]+skip,t) for k,test,t,skip in group) for group in clauses):
                result += chance/size
    return clamp(result)


def profile(ctx,i):
    """Coarse categories for held-out errors. No personal or skill IDs."""
    info = ctx.describe(i)
    t = ctx.text[i]
    if 'popularity' in t:
        return 'popularity'
    if 'temptation_opponent' in t or 'is_other_character' in t:
        return 'opponent_state'
    if 'blocked' in t or 'lane_type' in t or 'is_surrounded' in t:
        return 'blocked'
    if 'bashin_diff' in t or 'distance_diff' in t:
        return 'gap'
    if 'near_' in t:
        return 'proximity'
    if 'continue' in t:
        return 'continuous'
    if info['move']:
        return 'move'
    if ctx.effect(i)['at_front']:
        return 'lead'
    return 'position' if info['rank_gate'] else 'other'


def condition_features(ctx,form,mix,slots=AUTO,prior=None):
    """Encode direction, thresholds and duration, including continuous checks.

    A pack with many rivals ahead makes both a two-length deficit and a
    two-length lead possible. Preserve the direction of the inequality
    instead of representing both conditions by their absolute threshold.
    """
    text = ctx.text[form]
    style = ctx.base['style']
    terms = ATOM.findall(text)
    out = {}
    tests = {k:[] for k in ('distance_diff_top','distance_diff_rate','bashin_diff_infront',
             'bashin_diff_behind','near_count','order','order_rate','lane_type','hp_per')}
    band = []
    for key,op,n in terms:
        if key in tests:
            v = int(n)
            tests[key].append((op,v))
        if key.startswith('order_rate_'):
            gate = re.fullmatch(r'order_rate_(in|out)([0-9]+)_continue',key)
            if gate and op=='==' and n=='1':
                band.append('order_rate'+('<=' if gate[1]=='in' else '>')+gate[2])
    for key,pairs in tests.items():
        out[key+'_lo'] = max((n for op,n in pairs if op in ('==','>','>=')),default=-1)
        out[key+'_hi'] = min((n for op,n in pairs if op in ('==','<','<=')),default=-1)
    gates = ctx.geometry[form]
    extra = {key:gates.get(key,-1) for key in ('blocked_front_continuetime','blocked_side_continuetime',
             'overtake_target_time','overtake_target_no_order_up_time','is_badstart','temptation_count',
             'is_temptation','is_surrounded','compete_fight_count','is_move_lane','is_behind_in')}
    early,mid,end = spread(style,prior or mix,slots)
    lo = max(1,ctx.describe(form)['trigger_min'])
    hi = max(0,min(len(slots)+1,ctx.describe(form)['trigger_max']))
    out.update(extra,continues=positions('&'.join(band),style,prior or mix,slots) if band else -1.,
               gate_early=sum(early[lo-1:hi]),gate_mid=sum(mid[lo-1:hi]),gate_end=sum(end[lo-1:hi]),
               approaching='change_order_onetime<0' in text,dropping='change_order_onetime>0' in text,
               rush='temptation_opponent_count' in text,pass_check='change_order_up' in text,
               earlier=any(b.get('precondition') for b in ctx.branches.get(form,())),
               or_count=text.count('@'),runaway=ctx.style==5,
               ground=ctx.base['surface_drag'],turf_grade=ctx.base['track_grade'],
               energy=ctx.reserve,stamina=ctx.base['stamina'],guts=ctx.base['guts'],
               slow_mates=mix[3],lead_rivals=mix[0])
    for name,p in zip(STYLES,mix):
        if 'running_style_temptation_opponent_count_'+name in text:
            out['target_style'] = p
            break
    else:
        out['target_style'] = -1.
    return out


def pressure_features(ctx,form,isolated,mix,extended=False,slots=AUTO,prior=None):
    """Summarize opportunities at an anonymous start.

    Use observable course geometry, trigger conditions, and the runner's
    own kit. No rival identities, inventories, results, or live usage.
    """
    info,z = ctx.describe(form),ctx.effect(form)
    text = ctx.text[form]
    style = ctx.base['style']
    rank = positions(text,style,prior or mix,slots)
    peers = mix[style-1]
    ahead = sum(mix[:style-1])+.5*peers
    row = dict(style=style,isolated=isolated,rank=rank,ahead=ahead,same=peers,
        fast=mix[0]+mix[1],early=info['opening'],start=z['start'],mid=z['mid'],
        late=z['late'],finish=info['approach'],slot=info['rivals'],crowd=info['blocked'],
        lottery=info['lottery'],move=info['move'],near=info['near'],draft=info['drafting'],
        chased=info['behind'],upper=info['trigger_max'],lower=info['trigger_min'],
        leader=z['at_front'],ranked=info['rank_gate'],order=z['ordered'],heal=z['need_heal'],
        pressure=int('bashin_diff_behind' in text),margin=int('distance_diff_top' in text),
        traffic=info['contact'],duration=info['time_floor'],roster=info['roster'],
        overtake=int('is_overtake' in text),passer=int('change_order' in text),
        boxed=int('blocked_front' in text),final=int('is_finalcorner' in text),
        pace=int('is_lastspurt' in text),turn=ctx.base['last_turn'],run_in=ctx.base['run_in'],
        approach=z['extend'],distance=ctx.base['distance'],wit=ctx.base['wit'],
        aptitude=ctx.base['dist_grade'],timing=z['accel_window'])
    if ctx.known is not None:
        from advisor_solo_geometry import geometry
        row.update({'layout_'+key:value for key,value in geometry(ctx,form).items()})
        row.update(first_turn=ctx.base['first_turn'],speed=ctx.base['speed'],power=ctx.base['power'],
                   slope=ctx.base['uphill'],sweep=ctx.base['turn_count'],dirt=ctx.base['dirt'])
    if extended:
        row.update(condition_features(ctx,form,mix,slots,prior))
    return row


class Pack:
    def __init__(self,ctx,aptitudes,shape,slots=None,allies=None,strength='typical'):
        self.strength = field_strength(strength) if shape!='alone' else 'typical'
        self.shifts = {}
        if ctx.known is None:
            ctx.apply_course(5)
        self.ctx = ctx
        self.shape = shape
        self.style = ctx.base['style']
        self.outfits,mix = affinities(ctx.course,aptitudes)
        self.mixed = mix
        self.size,self.allies = field_settings(ctx.field_size,allies)
        self.slots = lineup(slots if shape!='alone' else None,self.size)
        self.known = sum(bool(i) for i in self.slots)
        self.custom = bool(self.known or self.size!=DEFAULT_FIELD or self.allies!=2)
        self.prior = self.adjust(shape)
        self.mix = expected(self.slots,self.prior) if self.known else self.prior
        self.roster = {}
        self.pressure = {}

    def direction(self):
        """Interpolate between measured pressure extremes, never beyond them."""
        value = {'mixed':0.,'front':.65,'late':-.65,'alone':0.}[self.shape]
        if not self.known:
            return value
        share = self.known/len(self.slots)
        fixed = sum(fixed_counts(self.slots)[:2])/self.known
        tilt = clamp(1.6*(fixed-sum(self.mixed[:2])),-.65,.65)
        return (1.-share)*value+share*tilt

    def adjust(self,shape):
        return profile_mix(self.mixed,shape)

    def infer(self,i,isolated):
        """Estimate a roster-dependent opportunity without an omission pilot."""
        if not self.ctx.effect(i)['available']:
            return 0.
        if self.shape=='alone' or not self.ctx.describe(i)['traffic']:
            return isolated
        rule = self.rule(i)
        if rule is not None:
            return rule
        return self.project(i,isolated,self.shape)

    def relative(self,i,isolated,shape,level):
        """Move opportunities, never the runner's stats or hard conditions.

        Measured changes are for nine-runner fields. Shrink in small fields,
        and halve the raw shift to avoid extrapolating the full stress test.
        """
        if level=='typical' or self.shape=='alone':
            return 0.
        key = (i,isolated,shape,level)
        if key not in self.shifts:
            if (not self.ctx.effect(i)['available'] or not self.ctx.describe(i)['traffic']
                    or self.rule(i) is not None or self.ctx.effect(i)['triggers']
                    or profile(self.ctx,i)=='opponent_state'):
                return 0.
            from advisor_solo_strength_model import STRENGTH as model
            from advisor_personalize import predict
            rate = self.reference(i,isolated,shape)
            features = self.features(i,isolated,shape)
            signal = predict(model,dict(features,forecast=rate,strength=STRENGTH[level]))
            self.shifts[key] = .5*min(1.,(self.size-1)/8)**.5*signal
        return self.shifts[key]

    def features(self,i,isolated,shape):
        from advisor_solo_pressure import PRESSURE
        prior = self.adjust(shape)
        mix = expected(self.slots,prior) if self.known else prior
        return pressure_features(self.ctx,i,isolated,mix,PRESSURE.get('conditions',False),self.slots,prior)

    def reference(self,i,isolated,shape):
        from advisor_solo_pressure import PRESSURE
        from advisor_personalize import predict
        key = (i,isolated,shape)
        if key not in self.pressure:
            features = self.features(i,isolated,shape)
            rate = clamp(predict(PRESSURE,features))
            if self.size!=DEFAULT_FIELD or self.allies!=2:
                from advisor_solo_density import adjust
                rate = adjust(features,profile(self.ctx,i),rate,self.size,self.allies)
            self.pressure[key] = rate
        return self.pressure[key]

    def project(self,i,isolated,shape):
        rate = self.reference(i,isolated,shape)
        return clamp(rate+self.relative(i,isolated,shape,self.strength))

    def rule(self,i):
        data = self.ctx.describe(i)
        if i in self.roster:
            return self.roster[i]
        self.roster[i] = self._rule(i,data)
        return self.roster[i]

    def _rule(self,i,data):
        cond = self.ctx.text[i]
        roll = data['lot']
        if self.size!=DEFAULT_FIELD and self.impossible(i):
            return 0.
        roster = roster_probability(cond,self.style,self.prior,self.slots)
        if self.custom and 'running_style_temptation_opponent_count_' in cond:
            # This predicate counts only rivals in a rush. Own teammates
            # do not make it possible, even when they share the strategy.
            chances = expected(self.slots[self.allies:],self.prior)
            if any(not p and 'running_style_temptation_opponent_count_'+name+'>=1' in cond
                   for name,p in zip(STYLES,chances)) and '@' not in cond:
                return 0.
        if roster is None:
            if 'popularity' in cond and 'running_style_equal_popularity_one' not in cond:
                roster = popularity_probability(cond,self.size)
                roll = 1.  # the lot has already been integrated for each arm
            elif 'running_style_equal_popularity_one==1' in cond:
                # The focal runner can also be the favorite. Absent actual
                # popularity data, treat each runner equally.
                roster = (1+(self.size-1)*self.mix[self.style-1])/self.size
            elif 'same_skill_horse_count' in cond:
                from advisor_solo_pressure import SHARED
                rules = [(TESTS[op],int(n)) for name,op,n in ATOM.findall(cond) if name=='same_skill_horse_count']
                # The count includes this runner. Use a smoothed peer rate
                # by kind of condition, never a claim about a particular lobby.
                if len(rules)==1:
                    test,n = rules[0]
                    share = SHARED['unique' if n==1 else 'common']
                    roster = sum(p for k,p in enumerate(distribution(share,self.size-1)) if test(k+1,n))
        if roster is not None:
            if data['lottery']:
                roster *= clamp(1-90/max(1,self.ctx.base['wit']),.2,1.)
            return clamp(roster*roll)
        return None

    def impossible(self,i):
        text = self.ctx.text[i]
        if any(name in text for name in ('order','popularity','near_count','near_infront_count')):
            if not any(all(feasible_ranks(b.get(key) or '',self.size) for key in ('condition','precondition'))
                       for b in self.ctx.branches.get(i,())):
                return True
        if 'same_skill_horse_count' in text and '@' not in text:
            for key,op,n in atoms(text):
                if key=='same_skill_horse_count' and not any(TESTS[op](k,n) for k in range(1,self.size+1)):
                    return True
        return False

    def rival_targets(self,i):
        """Count possible targets separately from a roster activation.

        A teammate can satisfy an otherself condition but never receives the
        debuff. Only draw conclusions for pure single-style effects. Other
        branches may have self benefits or a second set of eligible targets.
        """
        if self.shape=='alone':
            return None
        self.ctx.describe(i)
        effects = [e for b in self.ctx.branches.get(i,()) for e in b.get('effects',())]
        if not effects or not all(e.get('targetType') in (18,21) and
                (e.get('type') in (9,21) and e.get('rawValue',0)<0 or
                 e.get('type')==13 and e.get('rawValue',0)>0) for e in effects):
            return None
        styles = {e.get('targetValue') for e in effects}
        if len(styles)!=1 or not styles.issubset({1,2,3,4}):
            return None
        style = styles.pop()
        rivals = self.slots[self.allies:]
        known = fixed_counts(rivals)[style-1]
        slots = rivals.count(0)
        return dict(style=style,known=known,open=slots,
                    chance=1. if known else 1.-(1.-self.prior[style-1])**slots)

    def blocked(self, i):
        """Prove impossibility only from the stated lineup or a one-runner trial."""
        self.ctx.describe(i)
        if self.shape=='alone':
            return bool(self.ctx.metadata.get(str(i),{}).get('branches')) and not solo_possible(self.ctx,i)
        if not self.custom:
            return False
        if self.size!=DEFAULT_FIELD and self.impossible(i):
            return True
        text = self.ctx.text[i]
        if 'running_style_temptation_opponent_count_' in text and self.rule(i)==0.:
            return True
        return roster_probability(text,self.style,self.prior,self.slots)==0.

    def same_style(self, i):
        """Bounds for passives that count this strategy, including the runner."""
        self.ctx.describe(i)
        text = self.ctx.text[i]
        if self.shape=='alone' or 'running_style_count_same' not in text or '@' in text:
            return None
        count = 1+fixed_counts(self.slots)[self.style-1]
        for name,op,n in ATOM.findall(text):
            if name in ('running_style_count_same','running_style_count_same_rate'):
                need = threshold(int(n),self.size) if name.endswith('_rate') else int(n)
                return dict(minimum=count,maximum=count+self.slots.count(0),op=op,need=need)
        return None

    def chance(self,i,rate,isolated):
        """Blend matched pilot estimates with measured pack sensitivities."""
        if self.shape=='alone':
            return rate
        if not self.ctx.effect(i)['available']:
            return 0.
        if not self.ctx.describe(i)['traffic']:
            return clamp(rate)
        rule = self.rule(i)
        if rule is not None:
            return rule
        projected = self.project(i,isolated,self.shape)
        if (self.shape!='mixed' or self.known or self.size!=DEFAULT_FIELD
                or self.allies!=2 and profile(self.ctx,i)=='opponent_state'):
            return projected
        # The pilot estimates a balanced reference population. Tilt its
        # prior by the distance/surface mix. The second predictor also
        # knows the pressure on each style and the runner's rank bands.
        tilt = sum(self.mix[:2])-.5
        delta = self.reference(i,isolated,'front')-self.reference(i,isolated,'late')
        shift = self.relative(i,isolated,self.shape,self.strength)
        return .6*clamp(rate+tilt*delta+shift)+.4*projected
