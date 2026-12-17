"""Local random ace draws. Only the selected runner crosses the UI boundary."""
from functools import lru_cache
import secrets
from advisor_settings import strategy
from career_shops import fingerprint

STATS = ('speed','stamina','power','guts','wisdom')


@lru_cache(maxsize=4)
def bootstrap(size):
    return frozenset(j*size//1200 for j in range(1200)) if size>1200 else frozenset(range(size))


def describe(field, team, slot):
    p = field['teams'][team][slot]
    u = p['uma']
    records = field.get('records') or []
    record = records[team] if len(records)==len(field['teams']) else None
    key = 'guest-'+fingerprint(p)[:24]
    # The location allows us to restore a pick outside the bootstrap sample
    # without hashing every runner in a large field on each UI refresh.
    size = len(field['teams'])
    if team not in bootstrap(size):
        key += f'-{team}-{slot}'
    result = dict(key=key,team=team,cardId=u['cardId'],charaId=u['charaId'],style=strategy(p),
                  running=p['strategy'],distance=p['distance'],surface=p['surface'],stats=u['stats'],
                  aptitude=p['strategyAptitude'],skills=len(u['skills']))
    if record:
        result.update(races=record[0],wins=record[2+slot],teamWins=record[1])
    return result


def locate(field, key):
    parts = key.split('-') if isinstance(key,str) else []
    if len(parts)==4 and parts[0]=='guest' and parts[2].isascii() and parts[2].isdigit() and len(parts[2])<=8:
        team = int(parts[2])
        if team<len(field['teams']) and parts[3] in ('0','1','2'):
            slot = int(parts[3])
            if describe(field,team,slot)['key']==key:
                return team,slot
    return None


def distributions(field, style):
    """Stable scales across strategies, counts before applying minimums or teammate exclusions."""
    teams = field['teams']
    records = field.get('records') or []
    max_races = max((r[0] for r in records if r), default=0) if len(records)==len(teams) else 0
    # Use a common scale for the five stats. Send only binned counts to the picker.
    peak = max((max(p['uma']['stats'].values(), default=0) for t in teams for p in t), default=0)
    stat_scale = min(9999, max(100, (peak+99)//100*100))
    scales = dict.fromkeys(STATS, stat_scale)
    scales.update(personal=100, team=100, races=min(10000000, max(1,max_races)))
    bins = 40
    counts = {k:[0]*bins for k in scales}
    for i,trio in enumerate(teams):
        record = records[i] if len(records)==len(teams) else None
        for slot,p in enumerate(trio):
            if style and strategy(p)!=style:
                continue
            for k,value in p['uma']['stats'].items():
                if k in counts:
                    counts[k][min(bins-1, max(0, value*bins//stat_scale))] += 1
            if record:
                n = record[0]
                counts['personal'][min(bins-1, record[2+slot]*bins//n)] += 1
                counts['team'][min(bins-1, record[1]*bins//n)] += 1
                counts['races'][min(bins-1, n*bins//scales['races'])] += 1
    return {k:dict(max=scales[k], counts=v) for k,v in counts.items()}


def match_filter(filters):
    if not isinstance(filters,dict):
        raise ValueError('Invalid ace filters.')
    caps = filters.get('maximums',{})
    if not isinstance(caps,dict) or not caps.keys() <= {*STATS,'personal','team','races'}:
        raise ValueError('Invalid ace limits.')

    def bounds(key,limit,decimal=False):
        low,high = filters.get(key,0),caps.get(key,limit)
        types = (int,float) if decimal else (int,)
        if type(low) not in types or type(high) not in types or not 0<=low<=high<=limit:
            raise ValueError('Invalid range for '+key+'.')
        return low,high

    style,_ = bounds('style',6)
    personal = bounds('personal',100,True)
    team_rate = bounds('team',100,True)
    races = bounds('races',10000000)
    record_filter = any(filters.get(k) or k in caps for k in ('personal','team','races'))
    stats = [(k,*bounds(k,9999)) for k in STATS if k in filters or k in caps]
    skills = filters.get('skills',[])
    if not isinstance(skills,list) or len(skills)>50 or not all(type(i) is int for i in skills):
        raise ValueError('Invalid skill filters.')
    skills = set(skills)
    def matches(field, runner=None, other=None, other_team=None, first_only=False):
        records = field.get('records') or []
        for i,trio in enumerate(field['teams']):
            if i==other_team:
                continue
            record = records[i] if len(records)==len(field['teams']) else None
            if record_filter:
                if not record or not races[0]<=record[0]<=races[1]:
                    continue
                if not team_rate[0]<=record[1]*100/record[0]<=team_rate[1]:
                    continue
            for slot,p in enumerate(trio):
                u = p['uma']
                if u['charaId'] in (runner,other) or (style and strategy(p)!=style):
                    continue
                if record_filter and not personal[0]<=record[2+slot]*100/record[0]<=personal[1]:
                    continue
                if stats and any(not lo<=u['stats'][k]<=hi for k,lo,hi in stats):
                    continue
                if skills and not skills.issubset(s['id'] for s in u['skills']):
                    continue
                yield i,slot
                if first_only:
                    break
    return matches


def draw(field, body, runner, other, other_team):
    if not field or body.get('field')!=field['meta']['digest']:
        raise ValueError('Reload the opponent field.')
    filters = body.get('filters')
    matches = list(match_filter(filters)(field, runner, other, other_team))
    style = filters.get('style',0)
    result = dict(count=len(matches))
    if body.get('distributions') is True:
        result['distributions'] = distributions(field,style)
    if not matches:
        return result, None
    index = secrets.randbelow(len(matches))
    guest = describe(field,*matches[index])
    if len(matches)>1 and guest['key']==body.get('previous'):
        index = (index+1+secrets.randbelow(len(matches)-1))%len(matches)
        guest = describe(field,*matches[index])
    result['guest'] = guest
    return result, matches[index]
