"""Independent comparison of checkout choices when the expected field changes.

Run offline on the held public teams. Build choices share the same search
budget and cannot see a single rival. Their only extra input is a headcount
or a row of strategy codes. The actual evaluation uses full sandbox races.
"""
import argparse
from collections import Counter, defaultdict
from contextlib import ExitStack
from copy import deepcopy
from dataclasses import replace
import importlib.util
from itertools import islice
from hashlib import sha256
import math
from pathlib import Path
import random

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('solo',HERE/'replay-solo-advisor.py')
solo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(solo)
training = solo.training
sample = training.sample
from advisor_solo_context import course_limits
from advisor_batch import _canonical, prepare, WorkerPool, field_draws
from advisor_plans import planner
from advisor_time_trial import Trials, evaluate
import advisor_solo_rank


SIZES = (2,3,6,8,12,15,17,18)
EVENTS = tuple(range(18,24))
DRAWS = 512
PANELS = 24
METHODS = ('default','size','lineup')


def fresh(root,event,refs,master):
    data = sample.read(root/f'fields/cm{event}.json')
    course = sample.settings(event)
    if data['meta']['courseId']!=course['courseId']:
        raise ValueError(f'Changed CM{event} course.')
    _,held,unused,_ = sample.split(event,data,root/'historical')
    runners = sample.contestants(event,unused,course,refs,master,False)
    seen = set()
    for k,team,j,shop in islice(runners,120):
        seen.update(sample.signature(team))
    count = 0
    for _,team,slot,shop in runners:
        signatures = sample.signature(team)
        if seen.intersection(signatures):
            continue
        seen.update(signatures)
        k = 100*event+count+1
        n = SIZES[(event+count)%len(SIZES)]
        yield k,n,shop,course,team[:slot]+team[slot+1:],held['teams']
        count += 1
        if count==24:
            return
    raise ValueError(f'Too few additional CM{event} probes.')


def formations(k,n,mates,teams):
    """Resample intact rival teams matching the same trio of strategies.

    A partial final team uses the first slots of an independently shuffled
    trio. No team is drawn twice within a race.
    """
    rng = random.Random(6751371+k)
    allies = mates[:min(n-2,2)]
    rival_slots = n-1-len(allies)
    by_role = defaultdict(list)
    def shape(team):
        return tuple(sorted(p['strategy'] for p in team))
    for team in teams:
        by_role[shape(team)].append(team)
    pattern = []
    for team in rng.sample(teams,math.ceil(rival_slots/3)):
        trial = list(shape(team))
        rng.shuffle(trial)
        pattern.append(tuple(trial))
    counts = Counter(tuple(sorted(x)) for x in pattern)
    for j in range(PANELS):
        draws = {key:rng.sample(by_role[key],counts[key]) for key in sorted(counts)}
        rivals = []
        for group in pattern:
            picked = draws[tuple(sorted(group))].pop()
            by_style = defaultdict(list)
            for p in rng.sample(picked,len(picked)):
                by_style[p['strategy']].append(p)
            rivals.extend(by_style[s].pop() for s in group)
        others = allies+rivals[:rival_slots]
        seeds = [rng.randrange(1,2**31-1) for _ in range(DRAWS//PANELS+(j<DRAWS%PANELS))]
        yield others,len(allies),seeds


def choose(k,worker,refs,shop,course,master,method,slots,allies):
    params = dict(course=course,locked=[],excluded=[],seed=1217520+k,budget=solo.SEARCH,
        searchMode='thorough',ids=[],goal='time',kind='custom',mood=5,stress=0,
        optimize=True,risk='balanced',pack='mixed')
    if method!='default':
        params.update(fieldSize=1+len(slots),allyCount=allies)
    if method=='lineup':
        params.update(lineup=slots)
    career = dict(master['career'],aptitudes=master['localCatalog']['aptitudes'])
    sim = Trials(worker,refs,params,lambda n:None)
    try:
        rows,scores = evaluate(sim,deepcopy(shop),career,master['skills'],params,[],{},lambda *a:None)
        if not 0<=solo.SEARCH-sim.done<len(rows) or len(scores)!=params['search']['eligible']:
            raise ValueError(f'Invalid candidate coverage at {k}.')
        winner = next(row for row in rows if row['label']==params['buildOrder'][0])
        return dict(pick=winner['ids'],done=sim.done,model=params['soloModel'])
    finally:
        sim.close()


def rematch(worker,refs,pool,pairs,course,runner):
    times,wins,team,places = 0.,0,0,0
    total = 0
    for others,allies,seeds in pairs:
        n = len(others)+1
        gates = field_draws(seeds[0],n,5,False)['gates']
        players = [dict(r,id=str(i),team=1 if i<=allies else 2+(i-allies-1)//3,gate=gates[i],
                   mood=5,popularity=i+1,randomizeMood=False) for i,r in enumerate([runner,*others])]
        setup = dict(**course,participants=players,count=1,shuffleGates=False,seed=seeds[0],autoPopularity=True)
        cfg,_ = prepare(setup,refs)
        skills = {s['skillId']:refs.skill_data[s['skillId']] for r in cfg['horses'] for s in r['skills']}
        cfg.update(threads=6,seeds=seeds,skillData=skills,omitFrames=True,decisionTrace=False,
                   traceConservePower=False,retainAllFrames=False)
        for case in pool.sample(worker,_canonical(cfg)+b'\n',seeds):
            order = [row['finishOrder'] for row in case['results']]
            if sorted(order)!=list(range(n)):
                raise ValueError('Malformed field finish order.')
            wins += order[0]==0
            team += order.index(0)<=allies
            times += case['results'][0]['finishTimeRaw']
            places += order[0]+1
            total += 1
    if total!=DRAWS or not 0<times<401*DRAWS:
        raise ValueError('Missing field rematches.')
    return dict(wins=wins,team=team,time=times/total,place=places/total)


def check_results(raw,header):
    """Check completed trials on resume so a partial rerun cannot mix models."""
    if any(raw.get(key)!=value for key,value in header.items()) or set(raw.get('results',{}))!=set(METHODS):
        raise ValueError(f"Use a new output folder for probe {header['case']}.")
    for row in raw['results'].values():
        pick = row['pick']
        if (row['model']!=advisor_solo_rank.VERSION or not solo.SEARCH-2<=row['done']<=solo.SEARCH
                or not pick or len(pick)!=len(set(pick)) or not all(type(i)==int and i>0 for i in pick)
                or not 0<=row['wins']<=row['team']<=DRAWS
                or not 1<=row['place']<=header['size'] or not 0<row['time']<401):
            raise ValueError(f"Invalid field results at {header['case']}.")


def run(args):
    plan = training.read(args.plan)
    with ExitStack() as stack:
        reference,refs,master = stack.enter_context(solo.offline(sample,args.root,args.reference))
        rt,_,_ = stack.enter_context(solo.offline(sample,args.root,args.bundle))
        worker_hash = sha256(rt.engine_path.read_bytes()).hexdigest()
        ref_hash = sha256(reference.engine_path.read_bytes()).hexdigest()
        pool = WorkerPool()
        stack.callback(pool.close)
        worker = replace(rt,worker_protocol='json',retain_binary_frames=False,worker_pool=pool,decode_frames=False)
        for event in args.events:
            training.verify_event(args.root,event,plan['corpora'][str(event)])
            for k,n,shop,course,mates,teams in fresh(args.root,event,refs,master):
                if args.check:
                    continue
                dest = args.out/f'{k}.json'
                if args.cases and k not in args.cases:
                    continue
                pairs = list(formations(k,n,mates,teams))
                slots = [p['strategy'] for p in pairs[0][0]]
                if any([p['strategy'] for p in others]!=slots for others,_,_ in pairs):
                    raise ValueError('Opponent strategies changed.')
                allies = pairs[0][1]
                header = dict(case=k,cm=event,size=n,allies=allies,draws=DRAWS,panels=PANELS,
                            slots=slots,style=shop['focal']['strategy'],budget=shop['budget'],
                            worker=worker_hash,reference=ref_hash,source=plan['corpora'][str(event)])
                if dest.is_file():
                    check_results(sample.read(dest),header)
                    continue
                course_limits(shop,refs.course_data[str(course['courseId'])],course,master['skills'],definitions=refs.skill_data)
                buy = planner(shop,master['career'],master['skills']).checkout
                results,cache = {},{}
                for method in METHODS:
                    choice = choose(k,rt,refs,shop,course,master,method,slots,allies)
                    runner = buy(choice['pick'])[0]
                    key = tuple(sample.ids(runner))
                    if key not in cache:
                        cache[key] = rematch(worker,refs,pool,pairs,course,runner)
                    results[method] = dict(**choice,**cache[key])
                raw = dict(**header,results=results)
                check_results(raw,header)
                sample.write(dest,raw)
                print('Checked',k,n,flush=True)
            if args.check:
                print('Eligible',event,flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--reference',type=Path)
    p.add_argument('--bundle',type=Path)
    p.add_argument('--models',type=Path,help='Staged Custom model exports.')
    p.add_argument('--cases',type=int,nargs='+')
    p.add_argument('--events',type=int,nargs='+',default=EVENTS,choices=EVENTS)
    p.add_argument('--check',action='store_true')
    p.add_argument('--plan',type=Path,default=training.PLAN)
    args = p.parse_args()
    if args.out.resolve().is_relative_to(args.root.resolve()) or args.out.resolve().is_relative_to(HERE.parent/'desktop'):
        p.error('Keep results outside the archive and application.')
    with training.script('solo-artifacts').candidate(args.models):
        run(args)


if __name__=='__main__':
    main()
