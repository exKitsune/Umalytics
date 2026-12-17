"""Reconstruct, replay and compare solo purchases against historical CM fields.

See docs/advisor-solo.md. Runs entirely offline. Supply the sealed snapshots
and the pinned reference worker. No field data is used to choose solo skills.
"""
import argparse
from contextlib import nullcontext
import csv
from copy import deepcopy
import importlib.util
from itertools import islice
from pathlib import Path
import random
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('training', ROOT/'scripts/retrain-advisor.py')
training = importlib.util.module_from_spec(spec)
spec.loader.exec_module(training)
sample = training.sample
offline = training.script('solo-artifacts').offline
from advisor_solo_context import course_limits
from advisor_time_trial import Trials, evaluate


ARCHIVE = ROOT/'docs/advisor-solo.csv'
DRAWS = 4096
SEARCH = 40000
EVAL_SEED = 2480920
SEARCH_SEED = 137621
EVENTS = range(16,24)
CASES = 48
METHODS = ('incumbent','frozen','tuned')


def read_cases(path,method=None):
    cases = {}
    with path.open('r',encoding='utf8',newline='') as stream:
        for row in csv.DictReader(stream):
            k = int(row['case'])
            if method and (row['method']!=method or k<1600):
                continue
            if k in cases:
                raise ValueError(f'Duplicate case {k}.')
            cases[k] = row
    return cases


def pool(args,event,refs,master):
    file = args.root/'fields'/f'cm{event}.json'
    if event in (16,17):
        file = args.withheld/('cm16-post.json' if event==16 else 'cm17.json')
    data = sample.read(file)
    course = sample.settings(event)
    if data['meta']['courseId']!=course['courseId']:
        raise ValueError(f'Course mismatch for CM{event}.')
    _,held,fresh,_ = sample.split(event,data,args.root/'historical')
    templates = sample.Templates(refs,compact_only=True)
    templates.load(held['teams'],course)
    entrants = sample.contestants(event,fresh,course,refs,master,False)
    for k,team,slot,shop in islice(entrants,CASES):
        yield k,shop,team[:slot]+team[slot+1:],course,held,templates


def choose(k,worker,refs,shop,course,master,seed,*,risk='balanced',strength='typical',shortlist=False):
    # This function receives no lineup, opponent metadata or deck.
    p = dict(course=course,locked=[],excluded=[],seed=seed,budget=SEARCH,
             searchMode='thorough',ids=[],goal='time',kind='custom',mood=5,stress=0,
             optimize=True,risk=risk,pack='mixed',strength=strength)
    career = dict(master['career'],aptitudes=master['localCatalog']['aptitudes'])
    trials = Trials(worker,refs,p,lambda n:None)
    try:
        start = perf_counter()
        rows,scores = evaluate(trials,shop,career,master['skills'],p,[],{},lambda *a:None)
        elapsed = perf_counter()-start
        if not 0<=SEARCH-trials.done<len(rows) or len(scores)!=p['search']['eligible']:
            raise ValueError(f'Incorrect race budget or skill coverage for {k}.')
        winner = next(r for r in rows if r['label']==p['buildOrder'][0])
        result = dict(case=k,pick=winner['ids'],params=p,done=trials.done,elapsed=elapsed,
                      native=trials.native,engine=worker.expected_engine_sha256)
        if shortlist:
            builds = {r['label']:r for r in rows}
            result['picks'] = [builds[label]['ids'] for label in p['buildOrder']]
            result['quickest'] = min(range(len(result['picks'])),
                                     key=lambda j:builds[p['buildOrder'][j]]['finishTime'])
        return result
    finally:
        trials.close()


def numbers(text):
    return list(map(int,text.split()))


def inventories(k,shop,picks,offered,master,baseline):
    focal,keys = {},{}
    for name,pick in picks.items():
        if (any(i not in offered for i in pick)
                or len(pick)!=len({offered[i]['group'] for i in pick})
                or sum(offered[i]['price'] for i in pick)>shop['budget']
                or any(offered[i].get('via') and offered[i]['via'] not in pick+shop['owned'] for i in pick)):
            raise ValueError(f'Illegal {name} checkout for {k}.')
        runner,_ = sample.evolution_plan(shop,pick,master['career'],master['skills'])
        key = tuple(sample.ids(runner))
        focal[key] = runner
        keys[name] = key
    if baseline is not None and list(keys['tuned'])!=numbers(baseline['raceSkills']):
        raise ValueError(f'Different evolution or inventory for {k}.')
    return focal,keys


def judge(k,ctx,course,mates,held,focal,keys,seed,n,*,tails=False):
    runtime,refs,templates = ctx
    p = dict(course=course,field=None,goal='solo',allies=[None,None],stress=0,
             role='ace',mood=5,randomMood=False,optimize=False,seed=seed,
             raceCount=max(5500,n*len(focal)))
    rng = random.Random(seed)
    deck = sample.TeamDeck(held['teams'],seed+338)
    races = sample.Races(runtime,refs,p,{},sample.metric,lambda:None,templates)
    scores = {key:[0,0,0,0,0.] for key in focal}
    order = list(focal)
    times = {key:[] for key in order} if tails else None
    try:
        for start in range(0,n,4096):
            tasks = [(runner,*draw) for j in range(start,min(start+4096,n))
                     for draw in [sample.draw_lineup(rng,deck,mates,[],(),j)]
                     for runner in focal.values()]
            for j,(won,place,_,tired,_,detail,_) in enumerate(races.resolve(races.submit(tasks),0)):
                score = scores[order[j%len(order)]]
                score[0] += place==0
                score[1] += won
                score[2] += place
                score[3] += tired
                score[4] += detail['seconds']
                if times is not None:
                    times[order[j%len(order)]].append(detail['seconds'])
        if sum(races.counts.values())!=n*len(focal):
            raise ValueError(f'Incomplete rematches for {k}.')
    finally:
        races.close()
    if times is not None:
        tenth = max(1,round(.1*n))
        for key,values in times.items():
            values.sort()
            scores[key].extend([sum(values[:tenth])/tenth,sum(values[-tenth:])/tenth])
    return {name:scores[key] for name,key in keys.items()}


def check_case(k,official,shop,held):
    if (int(official['budget'])!=shop['budget']
            or held['meta']['digest']!=official['digest']
            or len(held['teams'])!=int(official['held'])
            or int(official['card'])!=shop['focal']['uma']['cardId']):
        raise ValueError(f'Changed case or field for {k}.')


def run(args):
    reference = read_cases(ROOT/'docs/advisor-transfer.csv','final-solo')
    archive = read_cases(args.archive)
    expected = {e*100+j for e in args.events for j in range(1,CASES+1)}
    if args.cases:
        if not set(args.cases)<=expected:
            raise ValueError('Requested case is outside the selected panel.')
        expected = set(args.cases)
    current = offline(sample,args.root,args.bundle) if args.search else nullcontext()
    with offline(sample,args.root,args.judge) as (rt,refs,master), current as optimizer:
        print('Judge',rt.expected_engine_sha256,flush=True)
        if optimizer:
            print('Candidate',optimizer[0].expected_engine_sha256,flush=True)
        for e in sorted(set(k//100 for k in expected)):
            for k,shop,mates,course,held,templates in pool(args,e,refs,master):
                if k not in expected:
                    continue
                rec = archive[k]
                tuned = reference[k]
                check_case(k,tuned,shop,held)
                offered = {c['id']:dict(c) for c in shop['choices'] if not c['conflict']}
                course_limits(shop,refs.course_data[str(course['courseId'])],course,
                              master['skills'],definitions=refs.skill_data)
                offered.update({c['id']:c for c in shop['choices'] if c.get('via')})
                picks = dict(tuned=numbers(tuned['purchase']),incumbent=numbers(rec['incumbentPick']),
                             frozen=numbers(rec['frozenPick']))
                if optimizer:
                    candidate = choose(k,optimizer[0],refs,deepcopy(shop),course,master,args.seed+k)
                    if args.verify and (candidate['pick']!=picks['frozen']
                                        or candidate['done']!=int(rec['frozenRaces'])):
                        raise ValueError(f'Changed solo selection for {k}.')
                    picks['frozen'] = candidate['pick']
                    if args.output:
                        sample.write(args.output/'frozen'/f'{k}.json',candidate)
                focal,keys = inventories(k,shop,picks,offered,master,tuned)
                seed = args.rematch_seed+k
                wins = judge(k,(rt,refs,templates),course,mates,held,focal,keys,seed,args.draws)
                if args.rematch_seed==EVAL_SEED and args.draws==DRAWS:
                    for name in METHODS:
                        if name=='frozen' and optimizer and not args.verify:
                            continue
                        if ([wins[name][i] for i in (0,1,3)] !=
                                [int(rec[name+key]) for key in ('Wins','Team','Empty')]):
                            raise ValueError(f'Changed {name} results for {k}.')
                    if wins['tuned'][:2]!=[int(tuned['personal']),int(tuned['team'])]:
                        raise ValueError(f'Tuned rematches differ from original counts for {k}.')
                if args.output:
                    sample.write(args.output/'final'/f'{k}.json',
                                 dict(case=k,style=shop['focal']['strategy'],n=args.draws,seed=seed,
                                      picks=picks,wins=wins,engine=rt.expected_engine_sha256,
                                      held=held['meta']['digest']))
                expected.remove(k)
                print(k,{name:v[:2] for name,v in wins.items()},flush=True)
    if expected:
        raise ValueError(f'Missing cases {sorted(expected)}.')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path,help='Sealed Advisor training archive')
    p.add_argument('withheld',type=Path,help='Directory containing cm16-post.json and cm17.json')
    p.add_argument('--events',type=int,nargs='+',default=list(EVENTS),choices=EVENTS)
    p.add_argument('--cases',type=int,nargs='+')
    p.add_argument('--archive',type=Path,default=ARCHIVE)
    p.add_argument('--judge',type=Path,help='Reference bundle root, defaults to installed')
    p.add_argument('--search',action='store_true',help='Run solo search again before judging')
    p.add_argument('--bundle',type=Path,help='Candidate bundle root for --search')
    p.add_argument('--verify',action='store_true',help='Also require exact candidate reproduction')
    p.add_argument('--models',type=Path,help='Use a staged set of Custom exports for --search.')
    p.add_argument('--seed',type=int,default=SEARCH_SEED)
    p.add_argument('--draws',type=int,default=DRAWS)
    p.add_argument('--rematch-seed',type=int,default=EVAL_SEED)
    p.add_argument('--output',type=Path,help='New directory for per-case JSON files')
    args = p.parse_args()
    if args.draws<1 or args.output and args.output.exists():
        p.error('Expected positive draws and a new output directory.')
    if (args.bundle or args.models) and not args.search:
        p.error('--bundle and --models require --search.')
    with training.script('solo-artifacts').candidate(args.models):
        run(args)


if __name__=='__main__':
    main()
