"""Measure the current Custom race search before adding a CM, then compare a staged set.

Only the event search sees allies and event opponents. Reuse the pre-update
runner selection and reference picks when testing a candidate. All picks get
paired rematches on the same held-out teams. Never change app weights.
"""
import argparse
from copy import deepcopy
import importlib.util
import json
from itertools import islice
from pathlib import Path

import numpy as np


HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('validate',HERE/'validate-solo-search.py')
validate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(validate)
solo,training,sample = validate.solo,validate.training,validate.sample
artifacts = training.script('solo-artifacts')
from advisor_solo_rank import VERSION


def report(rows):
    """Bootstrap whole runners. Personal, team and exhaustion changes are in points."""
    result = {}
    arms = ('tuned','current','candidate') if 'candidate' in rows[0]['wins'] else ('tuned','current')
    if any(set(r['wins'])!=set(arms) for r in rows):
        raise ValueError('Include the same arms in every comparison.')
    results = {arm:np.array([[r['wins'][arm][i]*100/r['draws'] for i in (0,1,3)] for r in rows]) for arm in arms}
    for j,arm in enumerate(arms):
        values = results[arm]
        result[arm] = dict(percent=values.mean(0).round(4).tolist())
        if j:
            for other in arms[:j]:
                delta = values-results[other]
                rng = np.random.default_rng(29013)
                ids = rng.integers(len(rows),size=(20000,len(rows)))
                ci = np.quantile(delta[ids].mean(1),[.025,.975],axis=0)
                result[arm]['vs_'+other] = dict(change=delta.mean(0).round(4).tolist(),
                    interval=ci.round(4).tolist(),same=sum(r['picks'][arm]==r['picks'][other] for r in rows))
    return result


def entrants(event,source,course,refs,master):
    seen = set()
    for k,team,slot,shop in sample.contestants(event,source,course,refs,master,False):
        signs = sample.signature(team)
        if seen.intersection(signs):
            continue
        seen.update(signs)
        yield k,shop,team[:slot]+team[slot+1:]


def check_baseline(previous,current):
    if previous['settings']!=current:
        raise ValueError('Use the exact same event, incumbent, trial counts and workers.')
    rows = previous['results']
    if (previous.get('candidate') or len(rows)!=current['aces'] or
            len({r['case'] for r in rows})!=len(rows) or any(set(r['picks'])!={'current','tuned'} for r in rows)):
        raise ValueError('Use a complete pre-update comparison as the baseline.')
    return rows


def run(args):
    event = args.event
    plan = training.read(training.PLAN)
    if event in plan['withheld']:
        raise ValueError('Never add a withheld event to training.')
    manifest = training.verify_event(args.root,event,plan['corpora'].get(str(event)))
    data = sample.read(args.root/f'fields/cm{event}.json')
    course = sample.settings(event)
    info = training.snapshot(event,data,course)
    if any(manifest[k]!=v for k,v in info.items()):
        raise ValueError('Measure the exact course and opponent snapshot first.')
    train,held,fresh,_ = sample.split(event,data,args.root/'historical')
    del data
    results = []
    with solo.offline(sample,args.root,args.judge) as ref,solo.offline(sample,args.root,args.bundle) as fast:
        worker,refs,master = ref
        # The two searches run on the same current worker. The pinned
        # reference still judges all builds on the same unseen schedules.
        validate.compatible(refs,fast[1])
        settings = dict(event=event,course=course,field=manifest['field'],source=manifest['sha256'],
            catalog=training.model_id(HERE.parent/'src/data/grandmasters.json'),
            incumbent=VERSION,tuned=training.model_id(training.LIVE),aces=args.aces,draws=args.draws,
            eventSearch='paired-tiers-and-swaps',
            trials=solo.SEARCH,worker=worker.expected_engine_sha256,custom=fast[0].expected_engine_sha256)
        prior = check_baseline(sample.read(args.before),settings) if args.before else None
        templates = sample.Templates(refs,compact_only=True).load(held['teams'],course)
        if prior is None:
            templates.load(train['teams'],course)
        candidates = entrants(event,fresh,course,refs,master)
        with artifacts.candidate(args.models) as key:
            for j,(k,shop,mates) in enumerate(islice(candidates,args.aces)):
                seed,rematch = 7819695+k,4772989+k
                header = dict(case=k,shop=training.sha(sample_json(shop)),seed=seed,rematch=rematch,draws=args.draws,
                              strategy=shop['focal']['strategy'],budget=shop['budget'])
                if prior is None:
                    known = validate.tuned(fast[0],refs,templates,master,event,course,mates,
                                           deepcopy(shop),train,seed,current=True)
                    picks = dict(tuned=known)
                else:
                    if any(prior[j][name]!=v for name,v in header.items()):
                        raise ValueError(f'Mismatch in the original shop or settings at {k}.')
                    picks = {name:prior[j]['picks'][name] for name in ('tuned','current')}
                offers = {c['id']:dict(c) for c in shop['choices'] if not c['conflict']}
                validate.course_limits(shop,refs.course_data[str(course['courseId'])],course,master['skills'],
                                       definitions=refs.skill_data)
                offers.update({c['id']:c for c in shop['choices'] if c.get('via')})
                result = solo.choose(k,fast[0],refs,shop,course,master,seed)
                if result['params']['soloModel']!=key:
                    raise ValueError('Staged candidate was not used.')
                picks['candidate' if prior else 'current'] = result['pick']
                focal,keys = solo.inventories(k,shop,picks,offers,master,None)
                wins = solo.judge(k,(worker,refs,templates),course,mates,held,focal,keys,rematch,args.draws)
                if prior and any(wins[name][:4]!=prior[j]['wins'][name][:4] for name in ('current','tuned')):
                    raise ValueError(f'Original rematches changed at {k}.')
                results.append(dict(header,picks=picks,wins=wins,trials=result['done']))
                print('Completed',j+1,'of',args.aces,flush=True)
    if len(results)!=args.aces:
        raise ValueError('Too few independent runners.')
    summary = report(results)
    sample.write(args.output,dict(settings=settings,results=results,candidate=key if prior else None,summary=summary))
    print('Personal wins, team wins, exhausted',summary)


def sample_json(shop):
    return json.dumps(shop,sort_keys=True,separators=(',',':')).encode()


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('event',type=int)
    parser.add_argument('output',type=Path)
    parser.add_argument('--bundle',type=Path,help='Current worker for Custom race and the CM optimizer')
    parser.add_argument('--judge',type=Path,help='Reference simulator for the rematches')
    parser.add_argument('--models',type=Path,help='Custom race candidate export folder')
    parser.add_argument('--before',type=Path,help='Pre-update comparison on the same event')
    parser.add_argument('--aces',type=int,default=48)
    parser.add_argument('--draws',type=int,default=4096)
    args = parser.parse_args()
    if bool(args.models)!=bool(args.before):
        parser.error('Use --models and --before together to compare with the pre-update baseline.')
    if not 1<=args.aces<=99 or not 1<=args.draws<=8192:
        parser.error('Choose 1–99 runners and 1–8,192 rematches per runner.')
    if args.output.exists() or any(args.output.resolve().is_relative_to(p.resolve()) for p in
                                   (args.root,HERE.parent/'desktop')):
        parser.error('Use a fresh file outside the archive and application.')
    run(args)
