"""Repeat Custom on development shops with and without stable initial draws.

Each control gets the same budget, proposals, fitted coefficients and seed
policy. Rematches use the reference engine, original allies and unseen teams.
Use this report to detect sampling noise, not as an independent transfer test.
"""
import argparse
from contextlib import ExitStack
from copy import deepcopy
import csv
import importlib.util
from itertools import islice
from pathlib import Path
from unittest.mock import patch

import numpy as np

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('solo',HERE/'replay-solo-advisor.py')
solo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(solo)
import advisor_time_trial as timing

REPORT = HERE.parent/'docs/advisor-solo-stability.csv'
METHODS = ('ordinary','matched')
EVENTS = range(18,24)
STARTS = (137621,629984)
CASES = 8
COLS = ('case','arm','seed','draws','wins','team','exhausted','pick')


def repeat(k,worker,refs,shop,course,master):
    answers = {}
    for arm in METHODS:
        with ExitStack() as scope:
            if arm=='ordinary':
                for mod in (timing,timing.custom,timing.evidence):
                    scope.enter_context(patch.object(mod,'matched',lambda runners:runners))
            for base in STARTS:
                answers[arm,base] = solo.choose(k,worker,refs,deepcopy(shop),course,master,base+k)
    return answers


def experiment(args):
    # The mixed-field purchase decision never receives mates or teams.
    sample = solo.sample
    records = []
    with solo.offline(sample,args.root,args.judge) as (rt,refs,master), solo.offline(
            sample,args.root,args.bundle) as (worker,_,_):
        print('Search',worker.expected_engine_sha256,'judge',rt.expected_engine_sha256,flush=True)
        for event in EVENTS:
            for k,shop,mates,course,held,templates in islice(solo.pool(args,event,refs,master),CASES):
                offered = {c['id']:dict(c) for c in shop['choices'] if not c['conflict']}
                solo.course_limits(shop,refs.course_data[str(course['courseId'])],course,
                                   master['skills'],definitions=refs.skill_data)
                offered.update({c['id']:c for c in shop['choices'] if c.get('via')})
                trials = repeat(k,worker,refs,shop,course,master)
                picks = {key:x['pick'] for key,x in trials.items()}
                focal,keys = solo.inventories(k,shop,picks,offered,master,None)
                wins = solo.judge(k,(rt,refs,templates),course,mates,held,focal,keys,solo.EVAL_SEED+k,solo.DRAWS)
                for (arm,base),pick in picks.items():
                    a,b,_,t,_ = wins[arm,base]
                    records.append((k,arm,base+k,solo.DRAWS,a,b,t,' '.join(map(str,pick))))
                print('Measured',k,flush=True)
    return records


def series(records):
    expected = {(e*100+j,arm,seed+e*100+j) for e in EVENTS for j in range(1,CASES+1)
                for arm in METHODS for seed in STARTS}
    groups = {}
    for row in records:
        case,arm,seed,n,personal,team,hits,skills = row
        k = int(case)
        p,q,r = map(int,(personal,team,hits))
        ids = solo.numbers(skills)
        key = (k,arm,int(seed))
        if (key not in expected or int(n)!=solo.DRAWS or not 0<=p<=q<=solo.DRAWS
                or not 0<=r<=solo.DRAWS or not ids or min(ids)<=0 or len(set(ids))!=len(ids)):
            raise ValueError(f'Invalid or duplicate row at {key}.')
        expected.remove(key)
        groups[key] = (set(ids),np.array([p,q,r])*100/solo.DRAWS)
    if expected:
        raise ValueError('Missing repeat measurements.')
    result = []
    for k in sorted({key[0] for key in groups}):
        arms = []
        for arm in METHODS:
            (a,x),(b,y) = [groups[k,arm,seed+k] for seed in STARTS]
            arms.append([float(a==b),200*len(a&b)/(len(a)+len(b)),abs(x[0]-y[0]),*((x+y)*.5)])
        result.append(arms)
    return np.array(result)


def report(data):
    rng = np.random.default_rng(8645333)
    changes = data[:,1]-data[:,0]
    # Treat the two runs as one runner and keep the event weights fixed.
    results = np.zeros((20000,changes.shape[1]))
    for block in np.split(changes,len(EVENTS)):
        results += block[rng.integers(0,len(block),size=(len(results),len(block)))].sum(axis=1)
    bounds = np.percentile(results/len(changes),[2.5,97.5],axis=0)
    print('Full agreement (count), shared skills (%), absolute personal WR gap (pp), personal/team/exhausted (%)')
    for name,group in zip(METHODS,data.transpose(1,0,2),strict=True):
        print(name,int(group[:,0].sum()),group[:,1:].mean(axis=0).round(4))
    print('Matched minus ordinary (excluding agreement count)',changes.mean(axis=0)[1:].round(4),
          'paired 95% interval',bounds[:,1:].round(4))


def read(path):
    with path.open(encoding='utf8',newline='') as stream:
        reader = csv.reader(stream)
        if next(reader)!=list(COLS):
            raise ValueError('Unexpected stability report format.')
        return list(reader)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,help='Repeat from this training archive instead of reading the report.')
    parser.add_argument('--bundle',type=Path,help='Current worker for Custom search')
    parser.add_argument('--judge',type=Path,help='Reference worker for rematches')
    parser.add_argument('--models',type=Path,help='Staged Custom model exports.')
    parser.add_argument('--archive',type=Path,default=REPORT)
    parser.add_argument('--output',type=Path,help='Write a new CSV without changing the baseline.')
    args = parser.parse_args()
    if not args.root and (args.bundle or args.judge or args.output or args.models):
        parser.error('Supply --root to repeat the measurements.')
    if args.output and args.output.exists():
        parser.error('Use a new path for the replay.')
    with solo.training.script('solo-artifacts').candidate(args.models):
        records = read(args.archive) if not args.root else experiment(args)
    report(series(records))
    if args.output:
        with args.output.open('x',encoding='utf8',newline='') as stream:
            writer = csv.writer(stream,lineterminator='\n')
            writer.writerow(COLS)
            writer.writerows(records)
    elif args.root and sorted(read(args.archive))!=sorted([list(map(str,r)) for r in records]):
        raise ValueError('Selections or outcomes changed from the reference.')


if __name__=='__main__':
    main()
