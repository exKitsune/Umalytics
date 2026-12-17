"""Paired legal skill exchanges on training runners only.

Select five contrasting anchor builds with no opponents. Probe small
substitutions around them, varying the types of effects exchanged. Alternate
fixed and rotating teammates. Every checkout sees the same draws.
"""
import argparse
from collections import Counter
from hashlib import sha256
import importlib.util
from itertools import islice
import json
from pathlib import Path
import random

import numpy as np

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('training', HERE/'retrain-advisor.py')
training = importlib.util.module_from_spec(spec)
spec.loader.exec_module(training)
sample = training.sample
builds = training.script('sample-solo-builds')
fit = training.script('fit-solo-builds')
read = training.read
from advisor_combinations import neighbors
from advisor_plans import best_list, planner
from advisor_search import eligible
from advisor_solo_context import SoloContext
from advisor_solo_pack import Pack
from advisor_solo_search import inventory, summary
from advisor_time_trial import Trials

COUNT = 40
SOLO = 128
FIELD = 384


def role(ctx,form):
    z = ctx.effect(form)
    f = ctx.describe(form)
    if z['hp']>0:
        return 'heal'
    if z['hp']<0:
        return 'spend'
    if z['start_delay'] or z['accel_start']:
        return 'launch'
    if z['at_front'] or f['rank_gate']:
        return 'position'
    if f['contact']:
        return 'contact'
    if z['accel']:
        return 'accelerate'
    if z['green_speed']+z['green_wit']+z['green_power']+z['green_stamina']:
        return 'stats'
    return 'other'


def candidates(shop,ctx,pack,record,index,case):
    _,sp,choices = eligible(shop,[],[])
    forms,_,values = fit.projections(ctx,record['observations'],pack)
    by = {c['id']:c for c in choices if c['id'] in forms}
    if set(by)!=set(forms):
        raise ValueError('Missing offers.')
    rng = random.Random(427306+case+index*701)
    anchors = []
    def add(picks):
        ids = tuple(sorted(picks))
        if ids and ids not in anchors:
            if (not set(ids)<=set(by) or len(ids)!=len({by[i]['group'] for i in ids})
                    or sum(by[i]['price'] for i in ids)>sp):
                raise ValueError('Invalid anchor checkout.')
            anchors.append(ids)
    keys = ('model','pace','package','speed','direct','solo')
    for key in keys:
        add(best_list(choices,sp,values[key]))
    for key in ('direct','pace','package','speed'):
        for h in range(4):
            bid = {}
            for i in by:
                f,z = ctx.describe(forms[i]),ctx.effect(forms[i])
                factor = (.05,.40,1.,1.45)[h] if z['hp']>0 else 1.
                if z['at_front'] or f['contact']:
                    factor *= (1.4,.85,.7,1.15)[h]
                if z['accel'] or z['start_delay']:
                    factor *= (.9,1.35,1.1,.82)[h]
                bid[i] = factor*values[key][i]+rng.gauss(0,.005)
            add(best_list(choices,sp,bid))
    if not anchors:
        raise ValueError(f'Missing anchor builds for {case}.')

    # Maximize the distance from the closest previously selected anchor.
    use = [anchors[0]]
    while len(use)<min(5,len(anchors)):
        use.append(max(anchors,key=lambda ids:min(len(set(ids)^set(a)) for a in use)))
    selected = dict.fromkeys(use)
    roles = {i:role(ctx,form) for i,form in forms.items()}
    seen,wants = Counter(),Counter()
    while len(selected)<COUNT:
        start = len(selected)
        for a in use:
            bid = values[rng.choice(keys[:5])]
            weights = {i:bid[i]+rng.gauss(0.,.008) for i in by}
            def value(ids):
                changed = set(ids)^set(a)
                groups = {roles[i] for i in changed}
                upgrade = len({by[i]['group'] for i in changed})<len(changed)
                effect = sum(weights[i] for i in set(ids)-set(a))-sum(weights[i] for i in set(a)-set(ids))
                return (effect+.044*sum(1/(1+seen[i]) for i in changed)/len(changed)**.5
                        +.042*sum(1/(1+wants[g]) for g in sorted(groups))+.032*upgrade)
            options = islice(neighbors(a,by,sp,weights,selected),64)
            alt = max(options,key=value,default=None)
            if alt is not None:
                changes = set(alt)^set(a)
                seen.update(changes)
                wants.update(roles[i] for i in changes)
                selected[alt] = a
            if len(selected)>=COUNT:
                break
        if start==len(selected):
            raise ValueError(f'Only {start} distinct exchanges for {case}.')
    return [(ids,None if a is None else use.index(a)) for ids,a in selected.items()]


def check(trials,runners,proposed):
    seeds = trials.draws(SOLO)
    obs = []
    for (picks,swap),runner in zip(proposed,runners,strict=True):
        rows = trials.race(runner,seeds)
        measure = summary(rows)
        if not measure['health'] or 'times' not in measure['health']:
            raise ValueError('Current worker must report checkpoints and spurt margin.')
        measure['health'].pop('times')
        measure['health'].pop('width')
        times = np.asarray([(*points,r[0]) for points,r in zip(rows.splits,rows,strict=True)])
        obs.append(dict(ids=picks,swap=swap,inv=inventory(runner),metrics=measure,
                        split=times.mean(0).tolist(),width=times.std(0).tolist()))
    return obs


def races(rt,refs,course,teams,mates,templates,runners,seed):
    params = dict(course=course,field=None,goal='solo',allies=[None,None],stress=0,role='ace',mood=5,
                  randomMood=False,optimize=False,seed=seed,raceCount=FIELD*len(runners))
    sim = sample.Races(rt,refs,params,{},sample.metric,lambda:None,templates)
    try:
        rng = random.Random(seed)
        deck = sample.TeamDeck(teams,seed+338)
        tasks = []
        for j in range(FIELD):
            pair = mates if j%2==0 else rng.sample(deck.take(1)[0],2)
            draw = sample.draw_lineup(rng,deck,pair,[],(),j)
            tasks.extend((runner,*draw) for runner in runners)
        rows = []
        active = [Counter() for _ in runners]
        for h,(won,place,events,tired,_,detail,_) in enumerate(sim.resolve(sim.submit(tasks),0,final=True)):
            active[h%len(runners)].update(events)
            rows.append((place==0,won,place,detail['seconds'],tired,detail['spurt'],detail['ally']))
        if sum(sim.counts.values())!=len(tasks):
            raise ValueError('Incomplete field results.')
        z = np.asarray(rows).reshape(FIELD,len(runners),7)
        times = np.sort(z[:,:,3],0)
        y = np.column_stack([z.mean(0),times[:FIELD//10].mean(0),times[-(FIELD//10):].mean(0)])
        return dict(outcomes=y.tolist(),active=active,fixed=z[::2].mean(0).tolist(),rotating=z[1::2].mean(0).tolist())
    finally:
        sim.close()


def fingerprint(doc):
    return sha256(json.dumps(doc,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def collect(args,rt,refs,master,worker,local):
    plan = read(args.plan)
    events = args.events or sorted(map(int,plan['corpora']))
    if any(str(e) not in plan['corpora'] or e in plan['withheld'] for e in events):
        raise ValueError('Use only training events.')
    for event in events:
        seal = plan['corpora'][str(event)]
        verified = training.verify_event(args.root,event,seal)
        source = read(args.root/'fields'/f'cm{event}.json')
        train = sample.split(event,source,args.root/'historical')[0]['teams']
        del source
        catalog = read(args.root/f'datasets/cm{event}/truth.json')
        lib = sample.Templates(refs,compact_only=True).load(train,verified['course'])
        for j,case in enumerate(training.cases(event,verified['aces']),1):
            if not args.first<=j<=args.last:
                continue
            name = f'{case}.json'
            probe = read(args.root/'probes'/name)
            for idx,tag in enumerate(('core','away')):
                dest = args.out/tag/name
                folder = args.study/'transfer' if idx else args.study
                doc = read(folder/'development'/name)
                if idx:
                    study = read(args.study/'courses'/name)
                    course = study['course']
                    shop = builds.alternate_shop(probe,case,study,refs,master,catalog)
                else:
                    course = probe['course']
                    shop = sample.shop_for(case,probe['runner'],course,refs,master)
                if doc['case']!=case or doc.get('course',probe['course'])!=course:
                    raise ValueError('Mismatched development panel.')
                seed = 86130570+case+idx*1200
                solo = 67351843+case+1100*idx
                meta = dict(seed=seed,seedSolo=solo,engine=rt.expected_engine_sha256,
                            soloEngine=worker.expected_engine_sha256,source=fingerprint(doc),
                            case=case,course=course,seal=seal,tag=tag,solo=SOLO*COUNT,n=FIELD)
                ctx = SoloContext(catalog,refs.course_data[str(course['courseId'])],course,probe['runner'])
                ctx.apply_course(5)
                pack = Pack(ctx,master['localCatalog']['aptitudes'],'mixed')
                proposals = candidates(shop,ctx,pack,doc,idx,case)
                if dest.exists():
                    prior = read(dest)
                    expected = [(list(ids),swap) for ids,swap in proposals]
                    if (any(prior.get(k)!=v for k,v in meta.items())
                            or [(r['ids'],r['swap']) for r in prior['rows']]!=expected):
                        raise ValueError('Use a fresh directory for revised exchange panels.')
                    continue
                buy = planner(shop,master['career'],master['skills']).checkout
                runners = [buy(ids)[0] for ids,_ in proposals]
                trial = Trials(worker,local,dict(course=course,seed=solo,stress=0,mood=5,kind='custom'),lambda _:None)
                try:
                    obs = check(trial,runners,proposals)
                finally:
                    trial.close()
                result = races(rt,refs,course,train,probe['mates'],lib,runners,seed)
                sample.write(dest,dict(meta,rows=obs,**result))
                if j%4==0 or j==1:
                    print(tag,case,len(obs),flush=True)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=Path)
    cli.add_argument('study',type=Path)
    cli.add_argument('--plan',type=Path,default=training.PLAN)
    cli.add_argument('--models',type=Path,required=True)
    cli.add_argument('--reference',type=Path,help='Simulator checkout for paired field labels')
    cli.add_argument('--bundle',type=Path,help='Current worker for solo measurements')
    cli.add_argument('--out',type=Path)
    cli.add_argument('--events',type=int,nargs='+')
    cli.add_argument('--first',type=int,default=1)
    cli.add_argument('--last',type=int,default=10**6)
    args = cli.parse_args()
    args.out = args.out or args.study/'switches'
    if any(args.out.resolve().is_relative_to(p.resolve()) for p in (args.root,HERE.parent/'desktop')):
        cli.error('Store measurements separately from the source archive and client.')
    fit.artifacts.stage(args.models)
    with builds.offline(sample,args.root,args.reference) as (rt,refs,master):
        with builds.offline(sample,args.root,args.bundle) as (worker,local,_):
            collect(args,rt,refs,master,worker,local)


if __name__=='__main__':
    main()
