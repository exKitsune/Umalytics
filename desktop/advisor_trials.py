'''Team Trials course distribution and activation awards from the Global master.'''
from functools import lru_cache
from bisect import bisect
from itertools import accumulate
import random
import re

from career_shops import advisor_reference


class CourseOptions(list):
    """Immutable joint weather and going table used for every draw on one layout."""
    def __init__(self, rows):
        super().__init__(rows)
        self.cumulative = tuple(accumulate(weight for _, weight in self))

    def sample(self, seed):
        rng = random.Random(seed ^ 0x54524143)
        # Use Random.choices' exact weighted rounding, including its last bin.
        index = bisect(self.cumulative, rng.random() * float(self.cumulative[-1]), 0, len(self) - 1)
        return self[index][0]


def schedules(course,category=None,league=False):
    '''Cross each real layout with the joint weather/going table, never impossible pairs.'''
    if category is None and not league:
        return []
    data = advisor_reference()
    if category is not None:
        if league or not isinstance(category,str) or category not in data['trials'] or course['courseId'] not in data['trials'][category]:
            raise ValueError('Select a Team Trials distance.')
        layouts = data['trials'][category]
        course = dict(course,grade=100,time=2)
    else:
        layouts = [course['courseId']]
    return [CourseOptions((dict(course,courseId=cid,season=season,weather=weather,ground=going),weight)
             for season,weather,going,weight in data['conditions'] if category or season==course['season'])
            for cid in layouts]


def draw_course(schedule,index,seed):
    # Stratify by layout within each set of trials. Every pair sees the same draw.
    options = schedule[index%len(schedule)]
    if isinstance(options, CourseOptions):
        return options.sample(seed)
    return random.Random(seed^0x54524143).choices([c for c,_ in options],[w for _,w in options])[0]


@lru_cache(maxsize=1)
def awards():
    return {(rarity,level):points for kind,rarity,level,points in advisor_reference()['scores'] if kind==8}


def award(skill,definitions):
    rarity = definitions[str(skill['id'])]['rarity']
    level = min(skill['level'],10) if rarity in (3,4,5) else 0
    return awards().get((rarity,level),0)


def activation_points(skills,activated,definitions,rates=None):
    # Estimate one award per learned skill, including skills with repeat triggers.
    rates = rates or {}
    return sum(award(s,definitions)*rates.get(s['id'],int(s['id'] in activated)) for s in skills)


class TrialAwards:
    """Resolve awards once per legal checkout. Preserve skill ordering and
    floating-point additions, including fractional static expectations."""
    def __init__(self, definitions, rates):
        self.definitions = definitions
        self.rates = rates
        self.lists = {}
        self.weights = {}

    def score(self, skills, active, omit=None):
        token = id(skills)
        item = self.lists.get(token)
        if item is None:
            table = []
            for s in skills:
                sid = s['id']
                key = sid,s['level']
                row = self.weights.get(key)
                if row is None:
                    points = award(s,self.definitions)
                    fixed = sid in self.rates
                    row = sid, fixed, points*self.rates[sid] if fixed else points
                    self.weights[key] = row
                table.append(row)
            # Strong reference prevents id reuse between pilot and finalists.
            item = self.lists[token] = skills,tuple(table)
        # A paired deletion keeps the checkout's draw order. In particular,
        # remove its fractional passive award even when no trigger fired.
        return sum(points for sid,fixed,points in item[1] if sid!=omit and (fixed or sid in active))


@lru_cache(maxsize=1)
def event_scores():
    return {(kind,phase):points for kind,phase,_,points in advisor_reference()['scores'] if kind!=8}


def performance(start, phases, rush, penalty):
    """Count only phases awarded by Global, ignoring final spurt and finish."""
    table = event_scores()
    # Expanded checkouts carry a list. Compact checkouts use a bit per phase.
    middle,late = (bool(phases&2),bool(phases&4)) if isinstance(phases,int) else (1 in phases,2 in phases)
    return dict(start=table[7,1]*int(start < .02),
                middle=table[9,1]*int(middle),late=table[9,2]*int(late),
                rushed=table[5,0]*int(rush>0)+table[6,0]*penalty)


def profile(definition,style,schedule,tracks):
    '''Exact static eligibility. A dynamic predicate stays open until the race.'''
    def clauses(expression):
        return [[re.fullmatch(r'([a-z_]+)==(\d+)',token) for token in branch.split('&')]
                for branch in expression.split('@')] if expression else [[]]
    alternatives = [(clauses(a.get('precondition')),clauses(a.get('condition'))) for a in definition['alternatives']]
    fixed = not definition.get('wisdomCheck')
    possible = total = 0
    for options in schedule:
        track = tracks[str(options[0][0]['courseId'])]
        values = dict(rotation=track['turn'],running_style=style,ground_type=track['surface'],
                      track_id=track['raceTrackId'],distance_type=track['distanceType'],always=1,
                      is_basis_distance=int(track['distance']%400==0))
        for settings,weight in options:
            values.update(season=settings['season'],weather=settings['weather'],ground_condition=settings['ground'],
                          time=settings['time'],grade=settings['grade'])
            def allowed(m):
                nonlocal fixed
                if not m or m[1] not in values:
                    fixed = False
                    return True
                return values[m[1]]==int(m[2])
            if any(all(any(all(allowed(m) for m in branch) for branch in expr) for expr in alt) for alt in alternatives):
                possible += weight
            total += weight
    return possible/total,fixed


def fixed_rates(shop,definitions,schedule,tracks):
    # Remove sampling noise from the point award for deterministic passives.
    # Their effects still depend on the drawn race in the simulator.
    rates = {}
    ids = set(shop['owned']) | {c['id'] for c in shop['choices']} | {e['id'] for e in shop['options']}
    for sid in ids:
        definition = definitions.get(str(sid))
        if definition and not definition.get('wisdomCheck'):
            rate,fixed = profile(definition,shop['focal']['strategy'],schedule,tracks)
            if fixed:
                rates[sid] = rate
    return rates


def prepare_shop(shop,definitions,schedule,tracks):
    if not schedule or not shop:
        return shop
    memo = {}
    for c in shop['choices']:
        skill = c.get('forms',[c['id']])[0]
        definition = definitions.get(str(skill))
        if not definition:
            continue
        key = (definition.get('wisdomCheck'),tuple((a.get('precondition'),a.get('condition')) for a in definition['alternatives']))
        if key not in memo:
            memo[key] = profile(definition,shop['focal']['strategy'],schedule,tracks)
        coverage,fixed = memo[key]
        for evo in c.get('forms',[])[1:]:
            other = definitions.get(str(evo))
            if other:
                coverage = max(coverage,profile(other,shop['focal']['strategy'],schedule,tracks)[0])
                fixed = False
        c['conflict'] = None if coverage else c['conflict'] or 'Race'
        c['coverage'] = coverage
        c['fixed'] = fixed
        c['award'] = award(dict(id=skill,level=1),definitions)
    return shop
