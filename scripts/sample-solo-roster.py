"""Exercise rare and conditional skills on the current Global roster, offline.

This panel directly measures activation, including each outfit's native skills
and its own unique. It is independent of purchase selection and never measures
win rates. Synthetic kits are probes, not assumptions about real ownership.
"""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import random

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('training', HERE/'retrain-advisor.py')
training = importlib.util.module_from_spec(spec)
spec.loader.exec_module(training)
sample = training.sample
offline = training.script('solo-artifacts').offline
pressure = training.script('sample-solo-builds').pressure
from advisor_solo_context import SoloContext, random_gold, can_draw, FIELD
from advisor_time_trial import Trials
from career_shops import native_skills


SHAPES = ('mixed','front','late')
FIELD_DRAWS = 128
SOLO_DRAWS = 64
KITS = 24


def courses(plan,refs):
    events = sorted(map(int,plan['corpora']))
    keep = defaultdict(list)
    banned = {sample.settings(e)['courseId'] for e in events+plan['withheld']}
    for i in sorted(map(int,refs.app_courses)):
        if i not in banned:
            t = refs.course_data[str(i)]
            keep[t['distanceType'],t['surface']].append(i)
    return keep


def collect_teams(root,plan):
    events = sorted(map(int,plan['corpora']))
    if not events or set(events).intersection(plan['withheld']):
        raise ValueError('Expected training events only.')
    teams = {}
    for e in events:
        manifest = training.verify_event(root,e,plan['corpora'][str(e)])
        data = sample.read(root/'fields'/f'cm{e}.json')
        training.check_field(data,e,manifest['course'])
        if manifest['field']!=data['meta']['digest']:
            raise ValueError(f'Wrong CM{e} snapshot.')
        train = sample.split(e,data,root/'historical')[0]['teams']
        groups = dict(mixed=train, front=[t for t in train if pressure(t)>=1.5],
                      late=[t for t in train if pressure(t)<=-1.5])
        if min(map(len,groups.values()))<8:
            raise ValueError(f'Insufficient style variation in CM{e}.')
        teams[e] = groups
    return teams


def runner(card,grades,j,rng,tracks):
    def select(choices):
        suitable = [i for i,x in enumerate(choices,1) if x==min(choices)]
        return suitable[j//2%len(suitable)]
    style = select(grades[6:])
    cls = select(grades[2:6])
    surface = select(grades[:2])
    options = tracks[cls,surface]
    if not options:
        raise ValueError(f'No independent course for {card}.')
    course = dict(courseId=rng.choice(options),weather=rng.choice([1,1,2,3,4]),season=rng.randint(1,4),
                  time=rng.choice([1,2,2,3]),ground=rng.choice([1,1,2,3,4]),grade=100)
    stats = dict(speed=rng.randrange(1380,1651),stamina=[505,644,853,1106][cls-1]+rng.randrange(-120,190),
                 power=rng.randrange(900,1411),guts=rng.randrange(430,1111),wisdom=rng.randrange(755,1301))
    uma = dict(id='runner',name=str(card),memo='',charaId=card//100,cardId=card,stats=stats,skills=[],
               fans=360000,careerWins=10)
    return course,dict(uma=uma,strategy=style,distance=rng.choice(['A','S']),surface='A',strategyAptitude='A')


def outfit(master,card):
    """Only this outfit's own highest unique, native skills and replacements."""
    career = master['career']
    meta = master['skills']
    known = master['localCatalog']['skillOwners']
    unique = max((int(i) for i,ids in known.items() if card in ids),key=lambda i:meta[str(i)]['rarity'])
    native = native_skills(career,card,5)
    cap = {}
    for i in sorted(native,key=lambda i:(career['skills'][str(i)]['order'],i)):
        cap[meta[str(i)]['groupId']] = i
    evolutions = {e['gold']:int(i) for i,e in career['evolutions'].items() if e['card']==card}
    if not set(evolutions)<=set(cap.values()):
        raise ValueError(f'Unknown evolution source for {card}.')
    return unique,cap,evolutions


def equip(master,refs,ctx,card,j,rng,seen):
    """Oversample low-coverage skills. Never overlap tiers or legacy uniques."""
    unique,cap,evolutions = outfit(master,card)
    core = [unique]+[evolutions.get(i,i) if j%2 else i for i in cap.values()]
    meta = master['skills']
    occupied = set(cap)
    candidates = []
    for key,s in sorted(master['career']['skills'].items()):
        if not s.get('cost') or s['order']<=0 or s['rarity'] not in (1,2) or key not in refs.skill_data:
            continue
        i = int(key)
        if s['group'] in occupied or i==202051 or random_gold(meta[key]):
            continue
        if 900000<=i<1000000 and i//10%10000==card//100-1000:
            continue
        if not ctx.effect(i)['available']:
            continue
        ctx.describe(i)
        if 300000<=i<400000 or 'is_exist_chara_id' in ctx.text[i]:
            continue
        # Keep sampling independent of the fitted predictor's definition of
        # traffic. Lane movement is an encounter but a fixed lane is not.
        exposure = any(k in ctx.text[i] for k in (*FIELD,'is_move_lane'))
        w = (1. if exposure else .20)/(1+seen[i])**.55
        candidates.append((rng.expovariate(w),i,s['group']))
    for _,i,group in sorted(candidates):
        if group not in occupied:
            core.append(i)
            occupied.add(group)
            if len(core)>=20:
                break
    if len(set(core))!=len(core) or any(str(i) not in refs.skill_data for i in core):
        raise ValueError(f'Update the engine for card {card}.')
    seen.update(core)
    return [dict(id=i,level=5 if i==unique else 1) for i in core]


def layout(root,plan,refs,master):
    """Round-robin the training events by distance. Defer all held assessments."""
    tracks = courses(plan,refs)
    events = sorted(map(int,plan['corpora']))
    baseline = {e:refs.course_data[str(sample.settings(e)['courseId'])] for e in events}
    seen = Counter()
    covered = defaultdict(list)
    for key,grades in sorted(master['localCatalog']['aptitudes'].items()):
        card = int(key)
        for j in range(KITS):
            seed = 85211300+131*card+j
            rng = random.Random(seed)
            course,p = runner(card,grades,j,rng,tracks)
            track = refs.course_data[str(course['courseId'])]
            ctx = SoloContext(master['skills'],track,course,p)
            ctx.apply_course(5)
            p['uma']['skills'] = equip(master,refs,ctx,card,j,rng,seen)
            def difference(e):
                return (abs(baseline[e]['distanceType']-track['distanceType']),
                        int(baseline[e]['surface']!=track['surface']))
            nearest = min(map(difference,events))
            event = rng.choice([e for e in events if difference(e)==nearest])
            covered[course['courseId']].append(dict(j=j,seed=seed,event=event,course=course,runner=p))
    print('Kits',sum(map(len,covered.values())),'layouts',len(covered),'unique skill forms',len(seen),flush=True)
    return covered


def measure(rt,refs,groups,lib,entry):
    p,course,seed = entry['runner'],entry['course'],entry['seed']
    options = dict(course=course,goal='solo',optimize=False,raceCount=40000,seed=seed,stress=0,
                   field=None,role='ace',mood=5,randomMood=False,allies=[None,None])
    field = sample.Races(rt,refs,options,{},sample.metric,lambda:None,lib)
    solo = Trials(rt,refs,options,lambda _:None)
    try:
        tasks,observations = [],{}
        for j,shape in enumerate(SHAPES):
            rng = random.Random(seed*3+j)
            pop = Counter()
            for _ in range(FIELD_DRAWS):
                a,b,c = rng.sample(groups[shape],3)
                others = rng.sample(a,2)+b+c
                pop.update(1 if q['strategy']==5 else q['strategy'] for q in others)
                tasks.append((p,others,rng.randrange(1,2**31-1),None))
            observations[shape] = dict(mix=[pop[i]/(FIELD_DRAWS*8) for i in range(1,5)])
        pending = field.submit(tasks)
        alone = solo.race(p,solo.draws(SOLO_DRAWS))
        counts = Counter(i for _,_,triggers in alone for i in triggers)
        result = field.resolve(pending,0,final=True)
        for s in SHAPES:
            act = Counter()
            for _ in range(FIELD_DRAWS):
                act.update(next(result)[2])
            observations[s]['active'] = act
        if next(result,None) is not None or sum(field.counts.values())!=len(tasks):
            raise ValueError('Incomplete lineup.')
        return dict(entry,panels=observations,solo=counts)
    finally:
        solo.close()
        field.close()


def digest(doc):
    return sha256(json.dumps(doc,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def run(root,dest,bundle,plan,first,last):
    if dest.resolve().is_relative_to(root.resolve()):
        raise ValueError('Keep observations separate from sealed data.')
    with offline(sample,root,bundle) as (rt,refs,master):
        kits = layout(root,plan,refs,master)
        teams = collect_teams(root,plan)
        meta = dict(version=1,events=plan['corpora'],engine=sha256(rt.engine_path.read_bytes()).hexdigest(),
                    skills=digest(master['skills']),courses=digest(refs.course_data),
                    count=FIELD_DRAWS,solo=SOLO_DRAWS)
        manifest = dict(meta,ids=sorted(kits),kits=sum(map(len,kits.values())))
        header = dest/'manifest.json'
        if header.exists() and sample.read(header)!=manifest:
            raise ValueError('Use a new directory for this roster.')
        sample.write(header,manifest)
        sample.write(dest/'definitions.json',dict(skills=master['skills'],courses=refs.course_data))
        for number,(cid,entries) in enumerate(sorted(kits.items()),1):
            if number<first or number>last:
                continue
            path = dest/f'{cid}.json'
            if path.exists():
                data = sample.read(path)
                if data['header']!=meta or data['kits']!=digest(entries) or len(data['rows'])!=len(entries):
                    raise ValueError('Roster changed during measurement.')
                continue
            # The compact templates retain only this layout's participants.
            lib = sample.Templates(refs,compact_only=True)
            rows = [measure(rt,refs,teams[item['event']],lib,item) for item in entries]
            sample.write(path,dict(header=meta,kits=digest(entries),rows=rows))
            print(number,cid,len(entries),flush=True)


def panels(folder,plan):
    """Revalidate ownership and independent layout coverage before fitting."""
    header = sample.read(folder/'manifest.json')
    spec = sample.read(folder/'definitions.json')
    if (header['events']!=plan['corpora'] or set(map(int,header['events']))&set(plan['withheld']) or
            header['version']!=1 or header['skills']!=digest(spec['skills']) or header['courses']!=digest(spec['courses'])
            or header['count']!=FIELD_DRAWS or header['solo']!=SOLO_DRAWS):
        raise ValueError('Roster seal mismatch.')
    banned = {sample.settings(e)['courseId'] for e in [*map(int,header['events']),*plan['withheld']]}
    career = sample.read(HERE.parent/'src/data/grandmasters.json')['career']
    meta = spec['skills']
    keys = set()
    seal = sha256()
    for cid in header['ids']:
        path = folder/f'{cid}.json'
        raw = sample.read(path)
        seal.update(bytes.fromhex(digest(raw)))
        sign = {k:v for k,v in header.items() if k not in ('ids','kits')}
        entries = [{k:v for k,v in r.items() if k not in ('panels','solo')} for r in raw['rows']]
        if cid in banned or raw['header']!=sign or digest(entries)!=raw['kits']:
            raise ValueError('Unmatched probe layouts.')
        for row in raw['rows']:
            p = row['runner']
            card = p['uma']['cardId']
            key = (card,row['j'])
            inv = sample.ids(p)
            if (key in keys or row['course']['courseId']!=cid or len(set(inv))!=len(inv)
                    or str(row['event']) not in header['events'] or set(row['panels'])!=set(SHAPES)):
                raise ValueError('Invalid runner or sample.')
            keys.add(key)
            for i in inv:
                if meta[str(i)]['rarity']==6 and career['evolutions'][str(i)]['card']!=card:
                    raise ValueError('Evolution does not belong to this outfit.')
            ctx = SoloContext(meta,spec['courses'][str(cid)],row['course'],p)
            ctx.apply_course(5)
            forced = any(random_gold(meta[str(i)]) for i in inv)
            for shape,block in row['panels'].items():
                mix = tuple(block['mix'])
                if len(mix)!=4 or min(mix)<0 or abs(sum(mix)-1)>1e-6:
                    raise ValueError('Invalid field composition.')
                for i in inv:
                    alone = row['solo'].get(str(i),0)/SOLO_DRAWS
                    active = block['active'].get(str(i),0)/FIELD_DRAWS
                    if not (0<=alone<=1 and 0<=active<=1):
                        raise ValueError('Invalid activation rate.')
                    if forced and can_draw(meta[str(i)]):
                        continue
                    if not ctx.effect(i)['available']:
                        if alone or active:
                            raise ValueError(f'Unexpected activation on layout {cid} for skill {i}.')
                        continue
                    yield ctx,i,alone,active,mix,row['event'],key,shape
    if len(keys)!=header['kits'] or len(keys)!=KITS*len({c for c,j in keys}):
        raise ValueError('Incomplete roster.')
    print('Roster SHA-256',seal.hexdigest(),len(keys),'kits',flush=True)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('destination',type=Path)
    parser.add_argument('--plan',type=Path,default=training.PLAN)
    parser.add_argument('--bundle',type=Path,help='Optional local checkout containing a complete installed simulator.')
    parser.add_argument('--first',type=int,default=1)
    parser.add_argument('--last',type=int,default=9999)
    args = parser.parse_args()
    run(args.root,args.destination,args.bundle,sample.read(args.plan),args.first,args.last)
