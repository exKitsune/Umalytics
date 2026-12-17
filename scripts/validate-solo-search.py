"""Rebuild and verify two independent custom race comparisons.

The published runner IDs are case numbers within a deterministic shuffle.
The field model never receives a team, a player identifier or a field digest.
"""
import argparse
from collections import Counter, defaultdict
from contextlib import nullcontext
from copy import deepcopy
import csv
import importlib.util
from itertools import islice
from pathlib import Path
import random

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
spec = importlib.util.spec_from_file_location('solo',HERE/'replay-solo-advisor.py')
solo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(solo)
sample = solo.sample
training = solo.training
from advisor_comparison import Comparison
from advisor_opponents import OpponentStudy
from advisor_optimizer import optimize
from advisor_solo_context import course_limits
from career_shops import native_skills, offered_tiers


def entrants(event,source,course,refs,master,alternate,root):
    """Do not reuse previous tests or the training probes as focal runners."""
    stream = sample.contestants(event,source,course,refs,master,alternate)
    seen = set()
    skip = 88 if alternate else 48
    for k,team,slot,_ in islice(stream,skip):
        if alternate:
            frozen = sample.read(root/'probes'/f'{k}.json')['runner']
            uma = team[slot]
            if (uma['uma']['cardId']!=frozen['uma']['cardId'] or sample.ids(uma)!=sample.ids(frozen)):
                raise ValueError(f'Changed training split at {k}.')
        seen.update(sample.signature(team))
    for _,team,slot,shop in stream:
        signs = sample.signature(team)
        if any(r in seen for r in signs):
            continue
        seen.update(signs)
        yield team[:slot]+team[slot+1:],shop


def schedule(refs,plan,alternate):
    if not alternate:
        return {e:[(100*e+i,sample.settings(e)) for i in range(49,97)] for e in solo.EVENTS}
    # Frozen source pools for this diagnostic only. Other races use these
    # real runners with their original stats, skills, grades and teammates.
    skip = {sample.settings(e)['courseId'] for e in [*map(int,plan['corpora']),*plan['withheld']]}
    jobs = defaultdict(list)
    counts = Counter()
    for cid in sorted(map(int,refs.app_courses)):
        if cid in skip:
            continue
        t = refs.course_data[str(cid)]
        pool = {1:[21],2:[22] if t['surface']==2 else [18],3:[19,23],4:[20]}[t['distanceType']]
        for rep in (0,1):
            event = pool[rep%len(pool)]
            counts[event] += 1
            case = 10000+100*event+counts[event]
            rng = random.Random(492271+case)
            settings = dict(time=rng.choice([2,2,2,1,3]),grade=100,courseId=cid,
                season=rng.randint(1,4),weather=rng.choice([1,1,1,2,2,3,4]),
                ground=rng.choice([1,1,1,2,2,3,4]))
            jobs[event].append((case,settings))
    if len(jobs)!=6 or sum(map(len,jobs.values()))!=222:
        raise ValueError('Use the pinned 111 alternate layouts for this comparison.')
    return jobs


def alternate_shop(original,setup,refs,master,catalog,*,extras=()):
    """Restore native offers without changing the zero-hint checkout budget."""
    track = refs.course_data[str(setup['courseId'])]
    career = master['career']
    skills = career['skills']
    native = native_skills(career,original['focal']['uma']['cardId'],5)
    first = {t['id'] for t in original['choices']}
    keep = {int(i) for i in native if str(i) in catalog and str(i) in refs.skill_data
            and str(i) in skills and skills[str(i)]['cost']}
    cap = defaultdict(int)
    for i in keep|first|set(extras):
        s = skills[str(i)]
        cap[s['group']] = max(cap[s['group']],s['order'])
    hints = {(g,r):0 for g in cap for r in (1,2)}
    candidates = offered_tiers(career,set(),hints,False,native,set())
    offers = [dict(o,evo=None,extra=o['id'] not in first) for o in candidates
              if skills[str(o['id'])]['order']<=cap[o['group']] and str(o['id']) in refs.skill_data]
    if not first<={o['id'] for o in offers}:
        raise ValueError('Alternate shop dropped an offer.')
    return sample.configure(dict(original,choices=offers),{},career,master['skills'],refs.skill_data,setup,track)


def tuned(rt,refs,templates,master,event,course,mates,shop,train,seed,*,current=False,shortlist=False):
    p = dict(course=course,field=train['meta']['digest'],role='ace',mood=5,randomMood=False,
             ids=[],allies=[None,None],event=f'cm{event}',stress=0,goal='solo',optimize=True,
             seed=seed,budget=solo.SEARCH,searchMode='thorough',locked=[],excluded=[])
    sim = sample.Races(rt,refs,p,{},sample.metric,lambda:None,templates)
    try:
        if not sim.can_observe or not sim.aligned or current and not sim.tier_draws:
            raise ValueError('Use a compatible CM worker, including tier draws for the current search.')
        sim.opponents = OpponentStudy(train,p,shop)
        _,panel,_,_ = optimize(sim,shop,master['career'],master['skills'],p,train['teams'],
            mates,[],lambda *a:None,collect=Comparison,adaptive=True,align_final=current)
        rows = [r for r in panel.finish() if r['label'].startswith('Build ')]
        if sum(sim.counts.values())!=solo.SEARCH:
            raise ValueError('Race budget mismatch.')
        ordered = sorted(rows,key=lambda r:(-r['solo'],r['cost'],r['label']))
        return [r['ids'] for r in ordered] if shortlist else ordered[0]['ids']
    finally:
        sim.close()


def cases(args,refs,master,alternate,plan):
    for event,group in sorted(schedule(refs,plan,alternate).items()):
        if args.cases and not any(k in args.cases for k,_ in group):
            continue
        file = args.root/'fields'/f'cm{event}.json'
        if event in (16,17):
            file = args.withheld/('cm16-post.json' if event==16 else 'cm17.json')
        data = sample.read(file)
        course = sample.settings(event)
        if data['meta']['courseId']!=course['courseId']:
            raise ValueError(f'Course mismatch for CM{event}.')
        if str(event) in plan['corpora']:
            manifest = training.verify_event(args.root,event,plan['corpora'][str(event)])
            if data['meta']['digest']!=manifest['field']:
                raise ValueError('Field seal mismatch.')
        train,held,fresh,probe = sample.split(event,data,args.root/'historical')
        templates = sample.Templates(refs,compact_only=True)
        templates.load(held['teams'],course)
        if args.tuned or args.event_candidate:
            templates.load(train['teams'],course)
        if alternate:
            catalog = sample.read(args.root/f'datasets/cm{event}/truth.json')
        source = entrants(event,probe if alternate else fresh,course,refs,master,alternate,args.root)
        for k,settings in group:
            mates,shop = next(source)
            if args.cases and k not in args.cases:
                continue
            shop.update(key=str(k),practice=str(k))
            if alternate:
                shop = alternate_shop(shop,settings,refs,master,catalog)
            yield event,k,shop,mates,settings,train,held,templates


def compatible(reference,candidate):
    if (any(candidate.skill_data.get(k)!=v for k,v in reference.skill_data.items())
            or any(candidate.course_data.get(k)!=v for k,v in reference.course_data.items())):
        raise ValueError('Use the same course and skill definitions as the reference judge.')


def replay(args,alternate,archive,ref,optimizer):
    rt,refs,master = ref
    plan = training.read(args.plan)
    seen = set()
    for event,k,shop,mates,course,train,held,templates in cases(args,refs,master,alternate,plan):
        rec = archive[k]
        seed = (5588227 if alternate else 5003271)+k
        draws = 2048 if alternate else 4096
        if (int(rec['cm'])!=event or int(rec['budget'])!=shop['budget'] or int(rec['draws'])!=draws
                or int(rec['course'])!=course['courseId'] or int(rec['style'])!=shop['focal']['strategy']):
            raise ValueError(f'Runner, settings or SP mismatch at {k}.')
        picks = {arm:solo.numbers(rec[arm+'Pick']) for arm in ('first','current','tuned')}
        if args.event_candidate:
            # Keep the archived reference and the Custom search fixed.
            # Reuse its catalog to avoid introducing new skills or outfits.
            picks['candidate'] = tuned(optimizer[0],refs,templates,master,event,course,mates,
                                       deepcopy(shop),train,seed,current=True)
        if args.tuned and tuned(rt,refs,templates,master,event,course,mates,deepcopy(shop),train,seed)!=picks['tuned']:
            raise ValueError(f'Changed event selection at {k}.')
        offers = {c['id']:dict(c) for c in shop['choices'] if not c['conflict']}
        course_limits(shop,refs.course_data[str(course['courseId'])],course,master['skills'],definitions=refs.skill_data)
        offers.update({c['id']:c for c in shop['choices'] if c.get('via')})
        if optimizer and not args.event_candidate:
            result = solo.choose(k,optimizer[0],refs,shop,course,master,seed)
            if args.candidate:
                picks['candidate'] = result['pick']
            elif result['pick']!=picks['current'] or result['done']!=int(rec['races']):
                raise ValueError(f'Changed custom selection at {k}.')
        focal,keys = solo.inventories(k,shop,picks,offers,master,None)
        rematch = (6789012 if alternate else 6220102)+k
        wins = solo.judge(k,(rt,refs,templates),course,mates,held,focal,keys,rematch,draws)
        for name in picks:
            if name!='candidate' and ([wins[name][i] for i in (0,1,3)]!=
                    [int(rec[name+s]) for s in ('Wins','Team','Empty')]):
                raise ValueError(f'Changed rematches for {name} at {k}.')
        if args.candidate or args.event_candidate:
            if args.event_candidate:
                model = training.model_id(training.LIVE)
                trials = solo.SEARCH
            else:
                model = result['params']['soloModel']
                trials = result['done']
            folder = args.candidate or args.event_candidate
            sample.write(folder/f'{k}.json',dict(case=k,wins=wins,picks=picks,draws=draws,
                model=model,trials=trials,course=course,seed=seed,rematch=rematch,
                worker=optimizer[0].expected_engine_sha256,judge=rt.expected_engine_sha256,
                comparison='event' if args.event_candidate else 'custom'))
        seen.add(k)
        print('Verified',k,flush=True)
    return seen


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('withheld',type=Path)
    p.add_argument('--plan',type=Path,default=training.PLAN)
    p.add_argument('--judge',type=Path,help='Pinned reference simulator checkout')
    p.add_argument('--bundle',type=Path,help='Worker for the optimizer being measured')
    p.add_argument('--cases',type=int,nargs='+')
    p.add_argument('--models',type=Path,help='Use staged Custom race exports for --candidate or --verify.')
    p.add_argument('--archive',type=Path,default=ROOT/'docs/advisor-solo-validation.csv')
    p.add_argument('--tuned',action='store_true',help='Repeat the archived event searches on the reference worker')
    action = p.add_mutually_exclusive_group()
    action.add_argument('--verify',action='store_true',help='Verify the custom search as well as the rematches')
    action.add_argument('--candidate',type=Path,help='Evaluate a new version and save paired results')
    action.add_argument('--event-candidate',type=Path,help='Compare the current event search against the frozen results')
    args = p.parse_args()
    folder = args.candidate or args.event_candidate
    if folder and any(folder.resolve().is_relative_to(x.resolve()) for x in
                              (args.root,args.withheld,ROOT/'desktop')):
        p.error('Save results outside the archive and application.')
    if args.models and not (args.candidate or args.verify):
        p.error('Use --candidate or --verify to run staged exports.')
    if folder and folder.exists() and (not folder.is_dir() or any(folder.iterdir())):
        p.error('Choose a fresh output directory.')
    archive = solo.read_cases(args.archive)
    expected = set(args.cases or archive)
    current = solo.offline(sample,args.root,args.bundle) if args.verify or folder else nullcontext()
    staged = training.script('solo-artifacts').candidate(args.models)
    with solo.offline(sample,args.root,args.judge) as ref,current as optimizer,staged:
        if optimizer:
            compatible(ref[1],optimizer[1])
        seen = set()
        for alternate in (False,True):
            seen.update(replay(args,alternate,archive,ref,optimizer))
        if seen!=expected:
            raise ValueError('Missing, duplicate or unrecognized validation cases.')


if __name__=='__main__':
    main()
