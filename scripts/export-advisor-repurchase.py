"""Regenerate public uma.moe build codes from archived events without making requests."""
import argparse
import base64
import csv
import gzip
import json
from pathlib import Path
import sys
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'desktop'))
from career_shops import fingerprint


def pack(obj):
    return base64.b64encode(gzip.compress(json.dumps(obj,separators=(',',':')).encode(),mtime=0)).decode()


def runner(entry,course,skills=None,shop=False):
    u = entry['uma']
    level = next((s['level'] for s in u['skills'] if 100000<=s['id']<200000),1)
    ids = [str(s['id']) for s in u['skills']] if skills is None else skills
    ap = ['A']*10
    ap[course['distanceType']-1] = entry['distance']
    ap[3+entry['strategy']] = entry['strategyAptitude']
    ap[7+int(course['surface'])] = entry['surface']
    # These two import formats use different running-style spellings.
    names = ('Nige','Senko','Sashi','Oikomi') if shop else ('Nige','Senkou','Sasi','Oikomi')
    style = 'Oonige' if '202051' in ids else names[entry['strategy']-1]
    return dict(outfitId=str(u['cardId']),**u['stats'],strategy=style,distanceAptitude=entry['distance'],
                surfaceAptitude=entry['surface'],strategyAptitude=entry['strategyAptitude'],aptitudes=ap,
                skills=ids,uniqueLv=level,mood=2,fans=u['fans'])


def inputs(k,row,team,course,results):
    slot = int(row['slot'])
    focal = team[slot]
    mates = team[:slot]+team[slot+1:]
    case = dict(version=1,courseId=int(row['courseId']),
                racedef={key:int(row[key]) for key in ('ground','weather','season','time')})
    native = [row['native']]
    seed = int(row['searchSeed'])
    budget = int(row['budget'])
    u = runner(focal,course,native,True)
    u.update(sp=budget,fastLearner=False)
    ap = u['aptitudes']
    stat = {key:str(value) for key,value in focal['uma']['stats'].items()}
    stat.update(runningStyle=u['strategy'],motivation='5',distanceAptitudes=ap[:4],
                styleAptitudes=ap[4:8],groundAptitudes=ap[8:],fans=str(u['fans']))
    trainee = dict(id=str(uuid.uuid5(uuid.NAMESPACE_URL,'benchmark-'+str(k))),name=row['name'],
                   trainee=stat,cardId=int(row['outfit']),
                   skills=[dict(skillId=int(native[0]),level=u['uniqueLv'])])
    original = next(r for r in results if r['method']=='original')
    forms = dict(zip(row['original'].split(),original['skills'].split(),strict=True))
    offers = [forms.get(i,i) for i in row['offers'].split()]
    setup = dict(offers=[dict(skillId=int(i),hint=0) for i in offers],budget=str(budget),
                 fastLearner=False,mode='cm',ttGoal='points',tracks={},seed=str(seed),
                 debuffs=dict(count='0',percent='1'),uma=trainee,fans=str(u['fans']))
    code = dict(case,seed=seed,mode='cm',uma1=u,chartSkills=offers,hintLevels={},
                page=dict(tab='build',setup=setup))
    yield 'optimizer',pack(code)
    yield 'allies',pack(dict(case,uma1=runner(mates[0],course),uma2=runner(mates[1],course)))
    for r in results:
        if r['method'] in ('original','moe','old-solo','old-team','new-solo','new-team'):
            yield r['method'],pack(dict(case,uma1=runner(focal,course,native+r['skills'].split())))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('field',type=Path,help='Archived JSON file for this event')
    parser.add_argument('case',type=int,choices=range(1,201),metavar='ID')
    args = parser.parse_args()
    def rows(suffix):
        with (ROOT/f'docs/advisor-repurchase{suffix}.csv').open(encoding='utf8',newline='') as f:
            return [r for r in csv.DictReader(f) if int(r['case'])==args.case]
    row, = rows('-shops')
    field = json.loads(args.field.read_bytes())
    if fingerprint(field['teams'])!=row['digest']:
        raise ValueError('This case requires '+row['archive'])
    team = field['teams'][int(row['trio'])]
    courses = json.loads((ROOT/'public/data/courses.json').read_bytes())
    course = courses[row['courseId']]
    print(f"Case {args.case} · {row['name']} · {row['budget']} SP · {team[int(row['slot'])]['uma']['fans']} fans")
    print('2,000 shared rooms, seed',8206400+args.case)
    for name,code in inputs(args.case,row,team,course,rows('')):
        print(name,code)


if __name__=='__main__':
    main()
