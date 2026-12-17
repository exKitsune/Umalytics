"""Course and checkout features for opponent-free recommendations.

There are no measured field inputs, runner or skill identifiers, track IDs,
opponent inventories or event indicators in the exported model inputs.
"""
from math import sqrt
from struct import Struct
import operator

from advisor_context import RaceContext, _available
from advisor_ranking import mechanics
from advisor_solo_windows import Windows, atoms, union
from sandbox_popularity import ATOM

# The retail worker draws a number in [0, 100), then checks <=60 and
# <=90. The raw value is a multiplier, not a maximum-HP change by itself.
# Mirror simulation/instrumentation/advisor/skills.h. Only the predictor
# uses the mean. The timed trials still draw the actual cost each time.
ROLL_FACTORS = {8,9}
RANDOM_SCALE = ((61,0.),(30,.02),(9,.04))
EXPECTED_SCALE = sum(p*x for p,x in RANDOM_SCALE)/100


def variable_cost(branches):
    costs = {e.get('rawValue',0) for b in branches for e in b.get('effects',())
             if e.get('targetType',1)==1 and e.get('type')==9 and e.get('rawValue',0)<0
             and e.get('valueUsage') in ROLL_FACTORS}
    if len(costs)==1:
        magnitude = -next(iter(costs))/100
        return [[p,round(magnitude*x,3)] for p,x in RANDOM_SCALE]
    return None


# The solo worker always starts the runner in gate one with popularity one.
# Distinguish that artifact from an ability that really works on every run.
CONTACT = ('blocked', 'near_', 'is_behind', 'surrounded', 'overtake', 'change_order',
           'compete_fight', 'bashin_diff', 'distance_diff', 'temptation_opponent')
GROUP = ('running_style_count_', 'same_skill_horse_count', 'is_exist_chara_id',
         'running_style_equal_', 'is_other_character')
ORDER = ('order', 'popularity', 'post_number')
FIELD = CONTACT + GROUP + ORDER


def clamp(x, low=0., high=1.):
    return min(high, max(low, x))


DEFAULT_FIELD = 9
MAX_FIELD = 18


def threshold(percent,size):
    """Match the worker's fraction, rounding halves upward, including zero."""
    return int((percent/100.)*size+.5)


def gate_names(cond,size=DEFAULT_FIELD):
    """Return semantic features for alternatives, never a hash of condition text."""
    values = {}
    for key,op,raw in ATOM.findall(cond):
        n = int(raw)
        if key in ('order', 'order_rate'):
            rank = threshold(n,size) if key=='order_rate' else n
            if op in ('<=','==','<'):
                values['last'] = max(values.get('last',0),rank-(op=='<'))
            if op in ('>=','==','>'):
                values['first'] = min(values.get('first',size+1),rank+(op=='>'))
        else:
            values[key] = n
    return values


COMPARE = {'>':operator.gt,'<':operator.lt,'<=':operator.le,'>=':operator.ge,
           '==':operator.eq,'!=':operator.ne}


_F32 = Struct('f')


def _single(x):
    return _F32.unpack(_F32.pack(x))[0]


def effective_stat(raw,mood):
    """Fixed-mood, unranked custom races use the worker's f32 base stat."""
    if type(mood)!=int or not 1<=mood<=5:
        raise ValueError('Choose a mood from Awful to Great.')
    base = raw-.5*max(0,raw-1200)
    multiplier = _single((10000+200*(mood-3))*_single(.0001))
    return int(clamp(_single(base*multiplier),1,2000))


def course_constraints(course,settings,runner,mood=5):
    """Extra conditions known at checkout. Keep all uncertain predicates."""
    known = dict(is_basis_distance=int(course['distance']%400==0),
                 running_style=1 if runner['strategy']==5 else runner['strategy'])
    if 'raceTrackId' in course:
        # These are the four tracks in the pinned worker's dirt-grade rule.
        known['is_dirtgrade'] = int(course['raceTrackId'] in (10101,10103,10104,10105))
    for key,source in [('rotation','turn'),('distance_type','distanceType'),
                       ('ground_type','surface'),('track_id','raceTrackId')]:
        if source in course:
            known[key] = course[source]
    for key in ('grade','weather','season','time','ground'):
        if key in settings:
            known['ground_condition' if key=='ground' else key] = settings[key]
    if 'power' in runner['uma']['stats']:
        known['base_power'] = effective_stat(runner['uma']['stats']['power'],mood)
    known['motivation'] = mood
    if 'slopes' in course:
        if not any(t['slope']>0 for t in course['slopes']):
            known['up_slope_random'] = 0
        if not any(t['slope']<0 for t in course['slopes']):
            known['down_slope_random'] = 0
    if 'corners' in course and not course['corners']:
        known.update(corner=0,corner_random=0,all_corner_random=0,is_finalcorner=0,
                     is_finalcorner_laterhalf=0,is_finalcorner_random=0)
    known['_layout'] = Windows(course)
    return known


def matches(clause,known):
    """Filter only deterministic predicates. Preserve all unknown conditions."""
    for name,op,n in atoms(clause):
        if name in known and not COMPARE[op](known[name],n):
            return False
        if name=='slope' and op=='==' and (
                n==1 and 'up_slope_random' in known or
                n==2 and 'down_slope_random' in known):
            return False
    return '_layout' not in known or bool(known['_layout'].region(clause))


def possible(branch,known):
    # A precondition may be met earlier than the activation itself. Never
    # intersect their spatial windows, only the terms in the same AND clause.
    return all(any(matches(c,known) for c in (branch.get(k) or '').split('@'))
               for k in ('precondition','condition'))


def feasible(branches,known):
    """Remove impossible OR arms as well as entire alternatives."""
    for b in branches:
        updated = {}
        for key in ('precondition','condition'):
            text = b.get(key) or ''
            keep = [v for v in text.split('@') if matches(v,known)]
            if not keep:
                break
            cleaned = '@'.join(keep)
            if cleaned!=text:
                updated[key] = cleaned
        else:
            yield dict(b,**updated) if updated else b


def random_gold(doc):
    """Effect type 37 can activate an otherwise unavailable gold skill."""
    return any(e.get('type')==37 for b in doc.get('branches',()) for e in b.get('effects',()))


def can_draw(doc):
    if doc.get('rarity') not in (2,6):
        return False
    rows = doc.get('branches',())
    return bool(rows and rows[0].get('rawDuration',-1)>=0 and rows[0].get('effects')
                and all(e.get('type',0)>5 and e['type']!=32 for e in rows[0]['effects']))


def course_limits(shop,track,course,metadata,mood=5,definitions=None):
    """Keep ineligible purchases visible in the editor, out of proposals."""
    if shop:
        known = course_constraints(track,course,shop['focal'],mood)
        # Ordinary conditions are not mandatory when another skill can
        # force the activation. Require the source in the actual purchase.
        via = next((i for i in shop.get('owned',()) if random_gold(metadata.get(str(i),{}))),None)
        if not via:
            via = next((c['id'] for c in shop['choices'] if not c['conflict']
                        and random_gold(metadata.get(str(c['id']),{}))),None)
        for c in shop['choices']:
            forms = c.get('forms') or [c['id']]
            branches = [metadata.get(str(i),{}).get('branches',()) for i in forms]
            if not c['conflict'] and all(bs and not any(possible(b,known) for b in bs) for bs in branches):
                c['conflict'] = 'Race conditions'
            if via and c['conflict'] and c['conflict']!='Unsupported' and any(
                    can_draw(metadata.get(str(i),{})) and
                    (definitions or {}).get(str(i),{}).get('isGeneralSkill',True) for i in forms):
                c.update(via=via,conflict=None)
    return shop


class SoloContext(RaceContext):
    """Reusable part of the offline / desktop feature contract."""
    def __init__(self, metadata, course, settings, runner, stress=0, field_size=DEFAULT_FIELD):
        if type(field_size)!=int or not 2<=field_size<=MAX_FIELD:
            raise ValueError(f'Choose a field size from 2 to {MAX_FIELD}, including your runner.')
        self.field_size = field_size
        empty = dict(stats=(0,)*5,styles=(0,)*5,skills=0,debuffers=0,drain=0,aptitude=0)
        super().__init__(metadata,course,settings,runner,(),empty)
        # Do not include placeholders, particularly differences from dummy foes.
        for k in list(self.base):
            if k.endswith('_gap') or k in ('field_aptitude','team_style','team_skills','expected_front',
                    'n_debuff','opposed','crowded','opponent_skills','partners'):
                del self.base[k]
        self.factors.update(dict.fromkeys(ROLL_FACTORS,EXPECTED_SCALE))
        self.base['drain'] = stress
        self.base['style'] = self.conditions['running_style']
        self.info = {}
        self.text = {}
        self.geometry = {}
        self.spatial = {}
        self.intervals = {}
        self.branches = {}
        self.known = None
        d = course['distance']
        turns = course.get('corners',())
        last = turns[-1] if turns else {}
        end = last.get('start',0)+last.get('length',0)
        self.base.update(last_turn=last.get('start',0)/d,run_in=(d-end)/d,
                         after_turn=clamp((end-d*2/3)/180,-1,1),
                         first_turn=turns[0]['start']/d if turns else 1.,
                         front=int(self.style in (1,5)),closer=int(self.style in (3,4)))

    def apply_course(self,mood):
        """Resolve catalog branches before evaluating any custom purchase."""
        self.known = course_constraints(self.course,{},dict(strategy=self.style,uma=dict(stats=self.base)),mood)
        self.known.update(self.conditions)
        self.effects.clear()
        self.info.clear()
        self.spatial.clear()
        self.intervals.clear()
        self.branches.clear()
        self.text.clear()
        self.geometry.clear()

    def effect(self,i):
        if self.known is not None and i not in self.effects:
            row = self.metadata.get(str(i),{})
            branches = row.get('branches',())
            kept = self.branches[i] = list(feasible(branches,self.known))
            self.intervals[i] = union(span for b in kept for c in (b.get('condition') or '').split('@')
                                      for span in self.known['_layout'].region(c))
            if kept!=list(branches):
                from advisor_context import _effect
                subset = {str(i):dict(row,branches=kept)}
                effect = _effect(i,subset,self.course,self.conditions,self.factors)
                effect['available'] = int(bool(kept))
                self.effects[i] = effect
        return super().effect(i)

    def describe(self, i):
        if i in self.info:
            return self.info[i]
        doc = self.metadata.get(str(i),{})
        effect = self.effect(i)
        branches = self.branches.get(i)
        if branches is None:
            branches = [b for b in doc.get('branches',()) if _available(b,self.conditions)]
        cond = '@'.join(b.get('precondition','')+'&'+b.get('condition','') for b in branches)
        self.text[i] = cond
        gates = gate_names(cond,self.field_size)
        self.geometry[i] = gates
        definitions = {str(i):dict(doc,branches=branches)} if self.known is not None else self.metadata
        prior = mechanics({'id':i},definitions,self.style,1.)*effect['available']
        def has(keys):
            return int(any(k in cond for k in keys))
        first, last = max(1,gates.get('first',1)),min(self.field_size,gates.get('last',self.field_size))
        info = dict(lottery=int(doc.get('activateLot',0)),mechanical=prior,
                    rarity=doc.get('rarity',0),trigger_min=first,trigger_max=last,
                    width=max(0,last-first+1),rank_gate=int('first' in gates or 'last' in gates),
                    traffic=has(FIELD),contact=has(CONTACT),roster=has(GROUP),
                    rivals=has(('popularity','post_number')),blocked=int('blocked' in cond),
                    move=has(('is_behind','overtake','change_order','compete_fight','is_move_lane')),
                    drafting=gates.get('infront_near_lane_time',0),
                    behind=gates.get('behind_near_lane_time',0),near=gates.get('near_count',0),
                    time_floor=gates.get('accumulatetime',0),
                    duration_fit=effect['velocity']*min(5.,effect['duration']),
                    approach=has(('is_finalcorner','is_last_straight','straight_front_type')),
                    lot=gates.get('random_lot',100)/100,
                    opening=has(('phase_random==0','phase_firsthalf_random==0','phase==0','phase<=1')),
                    acceleration=effect['accel']*min(3.,effect['duration']),
                    lane_speed=effect['velocity']*effect['lane'],
                    start_value=effect['start_delay']*self.base['front'])
        if self.known is not None and ('is_move_lane' in cond or 'lane_type' in cond):
            info.update(traffic=1,contact=1)
        self.info[i] = info
        return info

    def describe_list(self,i,inventory):
        v = self.features(i,1.,inventory)
        v.pop('drain')
        v['reserve'] -= self.base['drain']
        v.update(self.describe(i))
        if self.known is not None:
            from advisor_solo_geometry import interplay
            v.update(interplay(self,i,inventory))
        return v


def reading(times, empty, active, when, without, tired):
    """Matched deletion summaries. The only empirical inputs are single-runner trials."""
    n = len(times)
    total = sum(times)
    gain = (sum(without)-total)/n
    spreads = [a-b for a,b in zip(without,times)]
    dev = sqrt(max(0.,sum(x*x for x in spreads)/n-gain*gain))
    width = sqrt(sum((t-total/n)**2 for t in times)/n)
    return dict(isolated=active/n,at=when/max(1,active)*n/total,gain_s=clamp(gain,-.5,1.),
                consistency=dev,adjusted=clamp(gain/(.1+dev),-2.,2.),
                success=sum(x>.005 for x in spreads)/n,loss=sum(x<-.005 for x in spreads)/n,
                large=sum(x>.1 for x in spreads)/n,volatility=width,tired=empty/n,
                spent=(tired-empty)/n)
