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


def draw(field, body, runner, other, other_team):
    if not field or body.get('field')!=field['meta']['digest']:
        raise ValueError('Reload the opponent field.')
    filters = body.get('filters')
    if not isinstance(filters,dict):
        raise ValueError('Invalid ace filters.')
    def minimum(key,maximum,decimal=False):
        value = filters.get(key,0)
        if type(value) not in ((int,float) if decimal else (int,)) or not 0<=value<=maximum:
            raise ValueError('Invalid minimum for '+key+'.')
        return value
    style = minimum('style',6)
    personal, team_rate = minimum('personal',100,True),minimum('team',100,True)
    races = minimum('races',10000000)
    stats = {k:minimum(k,9999) for k in STATS if filters.get(k) is not None}
    skills = filters.get('skills',[])
    if not isinstance(skills,list) or len(skills)>50 or not all(type(i) is int for i in skills):
        raise ValueError('Invalid skill filters.')
    skills = set(skills)
    records = field.get('records') or []
    matches = []
    for i,trio in enumerate(field['teams']):
        if i==other_team:
            continue
        record = records[i] if len(records)==len(field['teams']) else None
        if personal or team_rate or races:
            if not record or record[0]<races or record[1]*100<team_rate*record[0]:
                continue
        for slot,p in enumerate(trio):
            u = p['uma']
            if u['charaId'] in (runner,other) or (style and strategy(p)!=style):
                continue
            if personal and record[2+slot]*100<personal*record[0]:
                continue
            if any(u['stats'][k]<v for k,v in stats.items()):
                continue
            if skills and not skills.issubset(s['id'] for s in u['skills']):
                continue
            matches.append((i,slot))
    if not matches:
        return dict(count=0), None
    index = secrets.randbelow(len(matches))
    guest = describe(field,*matches[index])
    if len(matches)>1 and guest['key']==body.get('previous'):
        index = (index+1+secrets.randbelow(len(matches)-1))%len(matches)
        guest = describe(field,*matches[index])
    return dict(count=len(matches),guest=guest), matches[index]
