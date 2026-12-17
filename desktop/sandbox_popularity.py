"""Custom-race popularity from the race mechanics document, reviewed 2026-11-02.

https://docs.google.com/document/d/15VzW9W2tXBBTibBRbZ8IVpW6HaMX8H0RP03kq6Az7Xg
This predicts setup popularity, never replaces a captured race's recorded ranks.
"""
import math
import re
from functools import lru_cache
import operator

SPEED = dict(zip('SABCDEFG', (1.05, 1, .9, .8, .6, .4, .2, .1)))
ACCEL = dict(zip('SABCDEFG', (1, 1, 1, 1, 1, .6, .5, .4)))
GROUND = dict(zip('SABCDEFG', (1.05, 1, .9, .8, .7, .5, .3, .1)))
STATIC = {'distance_type', 'ground_type', 'rotation', 'track_id', 'ground_condition',
          'season', 'weather', 'time', 'grade', 'is_basis_distance', 'running_style', 'post_number'}
ATOM = re.compile(r'([a-z][a-z0-9_]*)(==|!=|>=|<=|>|<)(-?\d+)')


@lru_cache(maxsize=4096)
def static_checks(expression):
    ops = {'==':operator.eq,'!=':operator.ne,'>=':operator.ge,'<=':operator.le,'>':operator.gt,'<':operator.lt}
    return tuple(tuple((key,ops[op],int(raw)) for key,op,raw in ATOM.findall(clause) if key in STATIC)
                 for clause in (expression or '').split('@'))


def eligible(expression, context):
    # Dynamic conditions never gate popularity. Compile static terms once.
    for clause in static_checks(expression):
        for key,test,threshold in clause:
            if not test(context[key],threshold):
                break
        else:
            return True
    return False


def standardize(values):
    mean = sum(values) / len(values)
    sd = math.sqrt(sum((v-mean)**2 for v in values) / len(values))
    return [50 + 10*(v-mean)/sd if sd > 1e-10 else 50 for v in values]


class BonusCache:
    """Compile the immutable part of popularity skills once per catalog.

    A typical course change leaves most skills untouched. Index dynamic
    skills by just the static conditions they actually mention. Never cache
    a runner's Wit roll, ordered bonus additions, motivation or aptitudes.
    """
    def __init__(self, skills):
        self.fixed = {}
        self.dynamic = {}
        for key, skill in skills.items():
            if 'popularityBonuses' not in skill:
                continue
            rows = tuple((r['stat']-1, r['value'], skill.get('activateLot'))
                         for r in skill['popularityBonuses'] if 1 <= r['stat'] <= 3)
            branches = skill.get('branches') or ()
            tests = [(b.get('condition',''), b.get('precondition','')) for b in branches]
            inputs = {name for pair in tests for part in pair for clause in static_checks(part)
                      for name,_,_ in clause}
            if not rows or not inputs:
                self.fixed[int(key)] = rows
            else:
                self.dynamic[int(key)] = operator.itemgetter(*sorted(inputs)), tests, rows, {}

    def lookup(self, sid, context):
        if sid not in self.dynamic:
            raise ValueError(f"Popularity data unavailable for skill {sid}.")
        select, tests, rows, memo = self.dynamic[sid]
        key = select(context)
        result = memo.get(key)
        if result is None:
            result = rows if any(eligible(a, context) and eligible(b, context) for a,b in tests) else ()
            memo[key] = result
        return result


def popularity_context(setup,course,style,gate):
    return {'distance_type': course.get('distanceType', 1 if course['distance'] <= 1400 else 2 if course['distance'] <= 1800 else 3 if course['distance'] <= 2400 else 4),
        'ground_type': course['surface'], 'rotation': course['turn'], 'track_id': course['raceTrackId'],
        'ground_condition': setup['ground'], 'season': setup['season'], 'weather': setup['weather'],
        'time': setup['time'], 'grade': setup['grade'], 'is_basis_distance': int(course['distance'] % 400 == 0),
        'running_style': 1 if style == 5 else style, 'post_number': gate}


def attributes(p, setup, course, skills, mood, gate, aptitude, bonuses=None):
    raw = p['uma']['stats']
    bonus = [0., 0., 0.]
    context = popularity_context(setup, course, p['strategy'], gate)
    chance = max(.2, 1 - 90 / max(1, raw['wisdom']))
    if isinstance(bonuses, BonusCache):
        fixed = bonuses.fixed
        for equipped in p['uma']['skills']:
            sid = equipped['id']
            rows = fixed.get(sid)
            if rows is None:
                rows = bonuses.lookup(sid, context)
            for j, value, lottery in rows:
                bonus[j] += value * (chance if lottery else 1)
    else:
        # Sandbox calls also allow a one-context map (course, weather, style and gate).
        if bonuses is None:
            bonuses = {}
        for equipped in p['uma']['skills']:
            sid = equipped['id']
            rows = bonuses.get(sid)
            if rows is None:
                skill = skills.get(str(sid))
                if not skill or 'popularityBonuses' not in skill:
                    raise ValueError(f"Popularity data unavailable for skill {sid}.")
                branches = skill.get('branches')
                rows = ()
                if skill['popularityBonuses'] and (not branches or any(
                        eligible(b.get('condition', ''), context) and eligible(b.get('precondition', ''), context)
                        for b in branches)):
                    rows = tuple((r['stat']-1, r['value'], skill.get('activateLot'))
                                 for r in skill['popularityBonuses'] if 1 <= r['stat'] <= 3)
                bonuses[sid] = rows
            for j, value, lottery in rows:
                bonus[j] += value * (chance if lottery else 1)
    grades = aptitude(p, course) if aptitude else p
    motivation = 1 + (mood-3)*.02
    speed = (raw['speed']+bonus[0])*motivation*SPEED[grades['distance']]
    stamina = (raw['stamina']+bonus[1])*motivation
    power = (raw['power']+bonus[2])*motivation*ACCEL[grades['distance']]*GROUND[grades['surface']]
    return speed, stamina, power


def judge(attributes, guts, wisdom):
    speed, stamina, power = attributes
    return speed*math.sqrt(guts), stamina*guts**.8*wisdom**.6, power*math.sqrt(wisdom)


def rank_judges(raw_judges, gates, roster=None):
    judges = [standardize([r[j] for r in raw_judges]) for j in range(3)]
    # Stable gate order resolves exact score ties without drawing extra RNG.
    ranks = []
    for scores in judges:
        positions = [0]*len(raw_judges)
        for rank,idx in enumerate(sorted(range(len(raw_judges)),key=lambda i:(-scores[i],gates[i],i)),1):
            positions[idx] = rank
        ranks.append(positions)
    totals = []
    # Multiplication order is significant when two runners nearly tie.
    bonus = (0, 2, 1, .5, .2, .2) + (0,)*len(raw_judges)
    for i, (x,y,z) in enumerate(zip(*judges)):
        high = x>70 or y>70 or z>70
        a = x**(1 if x>55 else .8 if high else x-54) + bonus[ranks[0][i]]
        b = y**(1 if y>55 else .8 if high else y-54) + bonus[ranks[1][i]]
        c = z**(1 if z>55 else .8 if high else z-54) + bonus[ranks[2][i]]
        totals.append(a*b*c)
    order = sorted(range(len(totals)), key=lambda i: (-totals[i], gates[i], i))
    places = [0]*len(order)
    for rank, i in enumerate(order, 1):
        places[i] = rank
    if roster is None:
        return places
    return [dict(id=p['id'], score=totals[i], judges=[s[i] for s in judges], rank=places[i])
            for i, p in enumerate(roster)]


def calculate(setup, course, skills, moods=None, gates=None, aptitude=None, bonuses=None):
    roster = setup['participants']
    if not roster:
        return []
    moods = moods or [setup.get('moodOverride', {}).get('mood', p['mood']) for p in roster]
    gates = gates or [p['gate'] for p in roster]
    guts = standardize([p['uma']['stats']['guts'] for p in roster])
    wisdom = standardize([p['uma']['stats']['wisdom'] for p in roster])
    raw_judges = []
    for i, p in enumerate(roster):
        stats = attributes(p,setup,course,skills,moods[i],gates[i],aptitude,bonuses)
        raw_judges.append(judge(stats,guts[i],wisdom[i]))
    return rank_judges(raw_judges,gates,roster)
