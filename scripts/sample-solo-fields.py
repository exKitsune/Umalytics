"""Measure the effect of field size without shipping fields or creating online rivals.

Use the sandbox replay path for all sizes, including those outside the accelerated
nine- and twelve-runner batch formats. No private roster or end-of-career records.
"""
from collections import Counter
from dataclasses import replace
from hashlib import sha256
import argparse
import importlib.util
import json
import math
from pathlib import Path
import random

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('roster',HERE/'sample-solo-roster.py')
roster = importlib.util.module_from_spec(spec)
spec.loader.exec_module(roster)
training = roster.training
sample = roster.sample

from advisor_batch import _canonical, prepare, WorkerPool, field_draws

PANELS = 10
DRAWS = 6
# The first 440 probes are reserved for development and independent size checks.
START_VALIDATION = 180
FIRST = 440


def simulate(rt,refs,pool,groups,row,n,shape,ally,seed,*,panels=PANELS,draws=DRAWS,shuffle=True,fatigue=None):
    rng=random.Random(seed)
    pop,act,gates = Counter(),Counter(),Counter()
    for _ in range(panels):
        ts=rng.sample(groups[shape],1+math.ceil((n-1-ally)/3))
        teammates=rng.sample(ts[0],ally)
        rivals=[rng.sample(t,3) for t in ts[1:]] if shuffle else ts[1:]
        others=teammates+sum(rivals,[])[:n-1-ally]
        pop.update(1 if q['strategy']==5 else q['strategy'] for q in others)
        seeds=[rng.randrange(1,2**31-1) for _ in range(draws)]
        draw=field_draws(seeds[0],n,5,False)
        participants=[dict(r,id=str(i),team=1 if i<=ally else 2+(i-ally-1)//3,gate=draw['gates'][i],mood=5,
            popularity=i+1,randomizeMood=False)for i,r in enumerate([row['runner'],*others])]
        setup=dict(**row['course'],participants=participants,count=1,shuffleGates=False,seed=seeds[0],autoPopularity=True)
        spec,actual=prepare(setup,refs)
        gates[actual['gates'][0]]+=1
        skills={s['skillId']:refs.skill_data[s['skillId']] for r in spec['horses'] for s in r['skills']}
        spec.update(threads=4,seeds=seeds,skillData=skills,omitFrames=True,
                decisionTrace=False,traceConservePower=False,retainAllFrames=False)
        cases=pool.sample(rt,_canonical(spec)+b'\n',seeds)
        if len(cases)!=draws:
            raise ValueError('Incomplete field size sample.')
        exhausted = 0
        for case in cases:
            if len(case['results'])!=n:
                raise ValueError('Wrong field size.')
            act.update(set(e['skillId'] for e in case['skillEvents'] if e['horseIndex']==0 and type(e['skillId'])==int))
            if fatigue is not None:
                empty = case['results'][0].get('hpEmptyOnRace')
                if type(empty)!=bool:
                    raise ValueError('Missing stamina telemetry.')
                exhausted += empty
        if fatigue is not None:
            fatigue.append([sum(bool(r.get('debuffer')) for r in others[ally:]),exhausted])
    return dict(active=act,mix=[pop[k]/((n-1)*panels) for k in range(1,5)],
                draws=panels*draws,n=n,panels=panels,gates=gates,shape=shape,ally=ally)


def schedule(row,idx):
    rng=random.Random(row['seed']+178591498)
    shape=['mixed','mixed','front','late'][idx%4]
    for ns in ((2,3,4,5),(6,7,8,10),(11,12,13,14),(15,16,17,18)):
        n=rng.choice(ns)
        ally=rng.randint(0,min(2,n-2))
        yield n,shape,ally,rng.randrange(1,2**31-1)


def samples(kits,plan):
    meta = sample.read(kits/'manifest.json')
    definitions = sample.read(kits/'definitions.json')
    if (meta['version']!=1 or meta['events']!=plan['corpora'] or set(map(int,meta['events']))&set(plan['withheld'])
            or meta['count']!=roster.FIELD_DRAWS or meta['solo']!=roster.SOLO_DRAWS
            or roster.digest(definitions['skills'])!=meta['skills'] or roster.digest(definitions['courses'])!=meta['courses']):
        raise ValueError('Different field size catalog or training archive.')
    rows = []
    banned = {sample.settings(e)['courseId'] for e in [*map(int,meta['events']),*plan['withheld']]}
    if set(meta['ids'])&banned or len(set(meta['ids']))!=len(meta['ids']):
        raise ValueError('Reserved or duplicate course in field sample.')
    for cid in sorted(meta['ids']):
        data = sample.read(kits/f'{cid}.json')
        if data['header']!={k:v for k,v in meta.items() if k not in ('ids','kits')}:
            raise ValueError('Mixed input panels.')
        inputs = [{k:v for k,v in row.items() if k not in ('panels','solo')} for row in data['rows']]
        if (roster.digest(inputs)!=data['kits'] or any(row['course']['courseId']!=cid
                or str(row['event']) not in meta['events'] for row in data['rows'])):
            raise ValueError('Probe contents changed.')
        rows.extend((f'{cid}-{j}',row) for j,row in enumerate(data['rows']))
    if len(rows)!=meta['kits'] or len(rows)<=FIRST:
        raise ValueError('Incomplete field size probes.')
    random.Random(5146).shuffle(rows)
    return meta,definitions,rows


def check_panel(panel,key,r,n,shape,ally,panels=PANELS,draws=DRAWS):
    equipped = set(map(str,sample.ids(r['runner'])))
    if (panel['n']!=n or panel['shape']!=shape or panel['ally']!=ally
            or panel['panels']!=panels or panel['draws']!=panels*draws
            or len(panel['mix'])!=4 or not all(0<=v<=1 for v in panel['mix']) or abs(sum(panel['mix'])-1)>1e-6
            or sum(panel['gates'].values())!=panels or any(not 1<=int(g)<=n for g in panel['gates'])
            or any(type(v)!=int or v<1 for v in panel['gates'].values())
            or any(i not in equipped or type(v)!=int or not 0<=v<=panels*draws for i,v in panel['active'].items())):
        raise ValueError(f'Unexpected field assignments for {key}.')


def validate(doc,j,key,r):
    if (doc['key']!=key or doc['j']!=j or doc['seed']!=r['seed'] or len(doc['rows'])!=4):
        raise ValueError(f'Field size measurements refer to another runner at {key}.')
    for panel,(n,shape,ally,_) in zip(doc['rows'],schedule(r,j)):
        check_panel(panel,key,r,n,shape,ally)


def manifest(meta,rows,engine):
    """Bind observations to their runner order and the worker that raced them.

    The two phases can use different worker builds when the catalog is
    identical. Reusing an existing folder with a different seal is forbidden.
    """
    roster_key = roster.digest([(key,r['seed']) for key,r in rows])
    return dict(version=1,roster=roster_key,catalog=roster.digest(meta),engine=engine,
                first=FIRST,panels=PANELS,draws=DRAWS,count=len(rows)-FIRST)


def stamina(rt,refs,row,n):
    """One-runner control with the same activation counts as the roster study."""
    from advisor_solo_search import summary
    from advisor_time_trial import Trials
    trial = Trials(rt,refs,dict(course=row['course'],seed=row['seed'],stress=0,mood=5,kind='custom'),lambda _:None)
    try:
        solo = summary(trial.race(row['runner'],trial.draws(n)))
    finally:
        trial.close()
    if not solo['health'] or solo['active']!={int(k):v/n for k,v in row['solo'].items()}:
        raise ValueError('Control differs from the roster measurements.')
    return solo


def collect(args,*,reserved=False):
    plan = sample.read(args.plan)
    dest = args.study/('validation-fields' if reserved else 'fields')
    start,stop = (START_VALIDATION,FIRST) if reserved else (FIRST,None)
    if dest.resolve().is_relative_to(args.root.resolve()):
        raise ValueError('Keep observations separate from sealed data.')
    meta,_,rows = samples(args.study/'kits',plan)
    fatigue = args.study/('fatigue-validation' if reserved else 'extra-stamina')
    if fatigue.resolve().is_relative_to(args.root.resolve()):
        raise ValueError('Keep fatigue observations separate from the archive.')
    with roster.offline(sample,args.root,args.bundle) as (rt,refs,master):
        if roster.digest(master['skills'])!=meta['skills'] or roster.digest(refs.course_data)!=meta['courses']:
            raise ValueError('Use the same catalog as the roster measurements.')
        seal = manifest(meta,rows,sha256(rt.engine_path.read_bytes()).hexdigest())
        if reserved:
            seal.update(first=start,count=stop-start)
        header = dest/'manifest.json'
        if header.is_file() and sample.read(header)!=seal or not header.is_file() and any(dest.glob('*.json')):
            raise ValueError('Use a fresh directory when changing field samples or worker.')
        sample.write(header,seal)
        if args.stamina:
            previous = fatigue/header.name
            if (previous.is_file() and sample.read(previous)!=seal
                    or not previous.is_file() and any(fatigue.glob('*.json'))):
                raise ValueError('Use a fresh directory when changing stamina samples or worker.')
            sample.write(previous,seal)
        groups = roster.collect_teams(args.root,plan)
        pool = WorkerPool()
        runtime = replace(rt,worker_protocol='json',retain_binary_frames=False,worker_pool=pool,decode_frames=False)
        try:
            for j,(key,row) in enumerate(rows):
                if (j<max(args.first,start) or stop is not None and j>=stop
                        or args.last is not None and j>args.last):
                    continue
                path = dest/(key+'.json')
                extra = fatigue/path.name
                if not path.exists() or args.stamina and not extra.exists():
                    blocks,stats = [],[]
                    for op in schedule(row,j):
                        obs = [] if args.stamina else None
                        block = simulate(runtime,refs,pool,groups[row['event']],row,*op,fatigue=obs)
                        blocks.append(block)
                        if args.stamina:
                            stats.append(dict(n=block['n'],ally=block['ally'],shape=block['shape'],mix=block['mix'],obs=obs))
                    doc = dict(key=key,j=j,seed=row['seed'],rows=blocks)
                    if not path.exists():
                        sample.write(path,doc)
                    elif sample.read(path)!=json.loads(json.dumps(doc)):
                        raise ValueError('Field draw changed while adding stamina data.')
                    if args.stamina and not extra.exists():
                        solo = stamina(rt,refs,row,meta['solo'])
                        sample.write(extra,dict(key=key,j=j,seed=row['seed'],data=stats,solo=solo))
                validate(sample.read(path),j,key,row)
                if j%20==0:
                    print(j,len(rows),key,flush=True)
        finally:
            pool.close()


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('study',type=Path)
    p.add_argument('--plan',type=Path,default=training.PLAN)
    p.add_argument('--bundle',type=Path)
    p.add_argument('--stamina',action='store_true',help='Collect endurance readings on the same races.')
    p.add_argument('--first',type=int,default=FIRST)
    p.add_argument('--last',type=int)
    collect(p.parse_args())
