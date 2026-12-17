"""Test how much a known number of rival debuffers helps a Custom build.

Freeze the model before running these cases. Match the exact shop, search
budget and seeds. Only the rematch receives two allies and real opponents.
Case numbers are local to this study. Skip the other validation panels.
"""
import argparse
from collections import Counter
from copy import deepcopy
import importlib.util
from itertools import islice
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('fields',HERE/'validate-solo-fields.py')
fields = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fields)
training,solo,sample = fields.training,fields.solo,fields.sample
study = training.script('sample-solo-endurance')
artifacts = training.script('solo-artifacts')
from advisor_time_trial import Trials, evaluate


DRAWS = 4096
EVENTS = range(18,24)
COUNT = 20
EXTRA = 8
SKIP = 168
ARMS = ('auto','specified')


def entrants(root,event,refs,master,plan):
    manifest = training.verify_event(root,event,plan['corpora'][str(event)])
    data = sample.read(root/f'fields/cm{event}.json')
    course = sample.settings(event)
    if (event in plan['withheld'] or data['meta']['digest']!=manifest['field']
            or data['meta']['courseId']!=course['courseId']):
        raise ValueError('Use the original pressure panels.')
    _,held,fresh,_ = sample.split(event,data,root/'historical')
    del data
    candidates = sample.contestants(event,fresh,course,refs,master,False)
    used = set()
    # Filter on all three runners to keep a different team's copy of
    # an already inspected runner from entering the pressure check.
    for _,team,_,_ in islice(candidates,SKIP):
        used.update(sample.signature(team))
    found = 0
    for _,team,slot,shop in candidates:
        sigs = sample.signature(team)
        if used.intersection(sigs):
            continue
        used.update(sigs)
        found += 1
        k = event*100+found
        shop.update(key=str(k),practice=str(k))
        # Balance 0/3 within each group of four strategies in each event.
        # Shift the assignment between groups so it can't follow a strategy.
        count = 3*((event+found+(found-1)//4)%2)
        yield k,shop,team[:slot]+team[slot+1:],course,held,[count]+([2] if found<=EXTRA else [])
        if found==COUNT:
            return
    raise ValueError(f'Too few untested contestants at CM{event}.')


def choose(k,rt,refs,shop,course,master,count):
    p = dict(course=course,locked=[],excluded=[],seed=9392120+k,budget=solo.SEARCH,searchMode='thorough',
             ids=[],goal='time',kind='custom',mood=5,stress=0,optimize=True,risk='balanced',pack='mixed')
    if count is not None:
        p['debuffers'] = count
    career = dict(master['career'],aptitudes=master['localCatalog']['aptitudes'])
    trials = Trials(rt,refs,p,lambda n:None)
    try:
        rows,scores = evaluate(trials,deepcopy(shop),career,master['skills'],p,[],{},lambda *a:None)
        if not 0<=solo.SEARCH-trials.done<len(rows) or len(scores)!=p['search']['eligible']:
            raise ValueError(f'Invalid search at {k}.')
        top = next(row for row in rows if row['label']==p['buildOrder'][0])
        evidence = top['advice']['endurance']
        if evidence['count']!=count:
            raise ValueError('Wrong rival pressure setting.')
        return dict(pick=top['ids'],done=trials.done,model=p['soloModel'],
                    timed=top['empty']/top['samples'],estimates=evidence['estimates'])
    finally:
        trials.close()


def check(row,header):
    if set(row['results'])!=set(ARMS) or any(row.get(k)!=v for k,v in header.items()):
        raise ValueError('Use a fresh output directory after changing the setup.')
    for arm in row['results'].values():
        pick = arm['pick']
        if (arm['model']!=header['model'] or not solo.SEARCH-2<=arm['done']<=solo.SEARCH
                or not pick or len(pick)!=len(set(pick)) or not all(type(i)==int and i>0 for i in pick)
                or not 0<=arm['personal']<=arm['team']<=DRAWS or not 0<=arm['empty']<=DRAWS
                or not 0<=arm['timed']<=1 or not 0<=arm['estimate']<=1):
            raise ValueError(f'Invalid endurance trial at {header["case"]}.')


def run(args):
    root = args.root
    plan = training.read(args.plan)
    with solo.offline(sample,root,args.reference) as (rt,refs,master),solo.offline(sample,root,args.bundle) as fast, \
            artifacts.candidate(args.models) as model:
        for event in EVENTS:
            if args.cases and not any(k//100==event for k in args.cases):
                continue
            library = None
            sizes = Counter()
            for k,shop,mates,course,held,levels in entrants(root,event,refs,master,plan):
                sizes.update(levels)
                if args.cases and k not in args.cases:
                    continue
                if library is None:
                    groups = study.groups(held['teams'])
                    library = sample.Templates(refs,compact_only=True).load(held['teams'],course)
                if args.check:
                    continue
                offered = {c['id']:dict(c) for c in shop['choices'] if not c['conflict']}
                fields.course_limits(shop,refs.course_data[str(course['courseId'])],course,master['skills'],
                                     definitions=refs.skill_data)
                offered.update({c['id']:c for c in shop['choices'] if c.get('via')})
                auto = None
                for count in levels:
                    path = args.out/f'{k}-{count}.json'
                    seed = 6554138+k+count*100000
                    header = dict(case=k,debuffers=count,cm=event,course=course['courseId'],style=shop['focal']['strategy'],
                                  budget=shop['budget'],draws=DRAWS,model=model,seed=seed,worker=fast[0].expected_engine_sha256,
                                  reference=rt.expected_engine_sha256,source=study.swaps.fingerprint(shop))
                    if path.is_file():
                        check(sample.read(path),header)
                        continue
                    if auto is None:
                        auto = choose(k,fast[0],refs,shop,course,master,None)
                    requested = choose(k,fast[0],refs,shop,course,master,count)
                    builds = {name:dict(r,estimate=r['estimates'][count]) for name,r in zip(ARMS,[auto,requested])}
                    picks = {key:row['pick'] for key,row in builds.items()}
                    focal,keys = solo.inventories(k,shop,picks,offered,master,None)
                    rivals = [study.DECKS[count]]
                    measured = study.rematch((rt,refs,library),course,groups,mates,list(focal.values()),seed,DRAWS,rivals)[0]
                    lookup = dict(zip(focal,measured))
                    for key,row in builds.items():
                        stats = lookup[keys[key]]
                        row.update(personal=round(stats[0]*DRAWS),team=round(stats[1]*DRAWS),empty=round(stats[4]*DRAWS))
                    raw = dict(header,results=builds)
                    check(raw,header)
                    sample.write(path,raw)
                    print(k,count,flush=True)
            if sizes!=Counter({0:COUNT//2,3:COUNT//2,2:EXTRA}):
                raise ValueError('Unbalanced pressure tests.')
            print('CM',event,'verified',sizes,flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--plan',type=Path,default=training.PLAN)
    p.add_argument('--reference',type=Path)
    p.add_argument('--bundle',type=Path)
    p.add_argument('--models',type=Path)
    p.add_argument('--cases',type=int,nargs='+')
    p.add_argument('--check',action='store_true',help='Check splits and team counts without choosing or racing a build.')
    args = p.parse_args()
    if args.cases and not set(args.cases)<={100*e+j for e in EVENTS for j in range(1,COUNT+1)}:
        p.error('Choose a case in the pressure panel.')
    if any(args.out.resolve().is_relative_to(k.resolve()) for k in (args.root,HERE.parent/'desktop')):
        p.error('Write observations separately from the training set and the application.')
    run(args)


if __name__=='__main__':
    main()
