"""Check Balanced, Consistent and High roll on separate runners in real fields.

The three Custom searches see exactly the same shop, conditions and budget.
Only the priority changes. Compare the complete picks on new seeds against
held-out teams. Report tail times for the fast and slow tenths in traffic.
"""
import argparse
import csv
from copy import deepcopy
import importlib.util
from itertools import islice
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('solo',HERE/'replay-solo-advisor.py')
solo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(solo)
sample = solo.sample
artifacts = solo.training.script('solo-artifacts')

SKIP = 204
COUNT = 20
ARMS = ('balanced','reliable','upside')
DRAWS = 4096
ARCHIVE = HERE.parent/'docs/advisor-solo-priorities.csv'
COLS = ('case','cm','course','style','budget','draws','priority','trials','personal','team','empty',
        'average','fast','slow','pick')


def entrants(args,event,refs,master):
    path = args.root/f'fields/cm{event}.json'
    if event in (16,17):
        path = args.withheld/('cm16-post.json' if event==16 else 'cm17.json')
    else:
        plan = solo.training.read(solo.training.PLAN)
        solo.training.verify_event(args.root,event,plan['corpora'][str(event)])
    data = sample.read(path)
    course = sample.settings(event)
    if data['meta']['courseId']!=course['courseId']:
        raise ValueError(f'Course mismatch at CM{event}.')
    _,held,fresh,_ = sample.split(event,data,args.root/'historical')
    del data
    candidates = sample.contestants(event,fresh,course,refs,master,False)
    seen = set()
    for _,team,_,_ in islice(candidates,SKIP):
        seen.update(sample.signature(team))
    found = 0
    for _,team,slot,shop in candidates:
        signs = sample.signature(team)
        if seen.intersection(signs):
            continue
        seen.update(signs)
        found += 1
        yield event*100+found,shop,team[:slot]+team[slot+1:],course,held
        if found==COUNT:
            return
    raise ValueError(f'Too few additional CM{event} contestants.')


def collect(args):
    with solo.offline(sample,args.root,args.judge) as (rt,refs,master),solo.offline(
            sample,args.root,args.bundle) as (worker,_,_),artifacts.candidate(args.models) as version:
        for event in solo.EVENTS:
            library = None
            for k,shop,mates,course,held in entrants(args,event,refs,master):
                header = dict(case=k,cm=event,style=shop['focal']['strategy'],course=course['courseId'],
                    budget=shop['budget'],draws=DRAWS,seed=77159409+k,rematch=54172602+k,field=held['meta']['digest'],
                    model=version,worker=worker.expected_engine_sha256,judge=rt.expected_engine_sha256)
                path = args.study/f'{k}.json'
                if path.is_file():
                    saved = sample.read(path)
                    if any(saved.get(key)!=v for key,v in header.items()):
                        raise ValueError('Use a new study folder when the model or inputs change.')
                    continue
                if library is None:
                    library = sample.Templates(refs,compact_only=True).load(held['teams'],course)
                solo.course_limits(shop,refs.course_data[str(course['courseId'])],course,
                                   master['skills'],definitions=refs.skill_data)
                offered = {c['id']:c for c in shop['choices'] if not c['conflict']}
                trials = {arm:solo.choose(k,worker,refs,deepcopy(shop),course,master,header['seed'],risk=arm)
                          for arm in ARMS}
                picks = {m:r['pick'] for m,r in trials.items()}
                focal,keys = solo.inventories(k,shop,picks,offered,master,None)
                wins = solo.judge(k,(rt,refs,library),course,mates,held,focal,keys,header['rematch'],DRAWS,tails=True)
                result = {}
                for arm,values in wins.items():
                    a,b,_,empty,total,fast,slow = values
                    result[arm] = dict(priority=arm,personal=a,team=b,empty=empty,trials=trials[arm]['done'],
                        average=round(total/DRAWS,8),fast=round(fast,8),slow=round(slow,8),
                        pick=' '.join(map(str,picks[arm])))
                sample.write(path,dict(header,results=result))
                print('Measured',k,len(focal),'distinct picks',flush=True)


def read(args):
    if not args.study:
        with args.archive.open(encoding='utf8',newline='') as f:
            yield from csv.DictReader(f)
        return
    if args.root:
        collect(args)
    versions = set()
    for event in solo.EVENTS:
        for k in range(event*100+1,event*100+COUNT+1):
            raw = sample.read(args.study/f'{k}.json')
            versions.add((raw['worker'],raw['judge'],raw['model']))
            if (raw['case']!=k or raw['cm']!=event or raw['seed']!=77159409+k
                    or raw['rematch']!=54172602+k or set(raw['results'])!=set(ARMS)):
                raise ValueError(f'Changed conditions for {k}.')
            for arm in ARMS:
                current = dict(raw,**raw['results'][arm])
                yield {key:current[key] for key in COLS}
    if len(versions)!=1:
        raise ValueError('Mixed versions in priority report.')


def results(rows):
    remaining = {(e*100+j,arm) for e in solo.EVENTS for j in range(1,COUNT+1) for arm in ARMS}
    stats,inputs,selection = {},{},{}
    for row in rows:
        k,arm = int(row['case']),row['priority']
        key = k,arm
        condition = tuple(int(row[c]) for c in COLS[1:6])
        ids = solo.numbers(row['pick'])
        p,q,r = [int(row[name]) for name in ('personal','team','empty')]
        mean,fast,slow = [float(row[name]) for name in ('average','fast','slow')]
        if (key not in remaining or k//100!=condition[0] or condition[-1]!=DRAWS
                or inputs.setdefault(k,condition)!=condition or not 39998<=int(row['trials'])<=40000
                or not ids or min(ids)<1 or len(ids)!=len(set(ids)) or not 0<fast<=mean<=slow<=401
                or not 0<=p<=q<=DRAWS or not 0<=r<=DRAWS):
            raise ValueError(f'Invalid record for {key}.')
        remaining.remove(key)
        stats[key] = [p*100/DRAWS,q*100/DRAWS,r*100/DRAWS,mean*1000,fast*1000,slow*1000]
        selection[key] = set(ids)
    if remaining:
        raise ValueError('Missing priority results.')
    data = np.array([[stats[k,m] for m in ARMS] for k in sorted(inputs)])
    print('Equal runner weights. Personal wins, team wins and exhaustion in %. Mean, fastest and slowest tenths in ms.')
    print(ARMS,len(inputs),data.mean(0).round(4))
    for j,arm in enumerate(ARMS[1:],1):
        delta = data[:,j]-data[:,0]
        rng = np.random.default_rng(9601515)
        draws = np.zeros((20000,delta.shape[1]))
        for group in np.split(delta,len(solo.EVENTS)):
            draws += rng.multinomial(COUNT,np.full(COUNT,1/COUNT),size=len(draws))@group
        changed = sum(selection[k,arm]!=selection[k,ARMS[0]] for k in inputs)
        print(arm,'changed',changed,'vs balanced',delta.mean(0).round(4),
              'paired 95%',np.quantile(draws/len(inputs),[.025,.975],axis=0).round(4))
        print('Event deltas',delta.reshape(len(solo.EVENTS),COUNT,-1).mean(1).round(3))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path)
    p.add_argument('--withheld',type=Path)
    p.add_argument('--bundle',type=Path)
    p.add_argument('--judge',type=Path)
    p.add_argument('--models',type=Path)
    p.add_argument('--study',type=Path)
    p.add_argument('--archive',type=Path,default=ARCHIVE)
    p.add_argument('--output',type=Path)
    args = p.parse_args()
    if args.root and (not args.withheld or not args.study or any(
            args.study.resolve().is_relative_to(f.resolve()) for f in (args.root,HERE.parent/'desktop'))):
        p.error('Supply withheld events and a study folder outside the archive and application.')
    if not args.root and any((args.withheld,args.bundle,args.judge,args.models)):
        p.error('Supply --root for a new replay.')
    if args.output and (not args.study or args.output.exists()):
        p.error('Use a new output path and a complete study.')
    rows = list(read(args))
    results(rows)
    if args.output:
        with args.output.open('x',encoding='utf8',newline='') as f:
            writer = csv.DictWriter(f,COLS,lineterminator='\n')
            writer.writeheader()
            writer.writerows(rows)


if __name__=='__main__':
    main()
