"""Test staged weights, or compare rotating and fixed teammates on the same shops.

Default: a 40k search per arm and 4,096 fresh rematches with the original
teammates. Each search supplies both personal and team picks from shared
finalists. No network, local saves, or live weight changes.
"""
import argparse
import ast
from contextlib import contextmanager
import importlib.util
from itertools import islice
from pathlib import Path
import random
import sys
import time

import numpy as np

spec = importlib.util.spec_from_file_location('training',Path(__file__).with_name('retrain-advisor.py'))
training = importlib.util.module_from_spec(spec)
spec.loader.exec_module(training)
replay = training.script('replay-advisor-transfer')
sample = training.sample
import advisor_estimator
from advisor_partners import event_partners


@contextmanager
def weights(folder):
    """Only read the four literal tree tables from a candidate export."""
    if folder is None:
        yield
        return
    path = folder/training.LIVE.name
    meta = training.read(folder/'candidate.json')
    if meta['parent']!=training.model_id(training.LIVE) or meta['model']!=training.model_id(path):
        raise ValueError('Candidate or installed weights changed.')
    values = {}
    for node in ast.parse(path.read_text(encoding='utf8')).body:
        if isinstance(node,ast.Assign):
            values[node.targets[0].id] = ast.literal_eval(node.value)
    if set(values)!={'GAIN','WINS','SCALED','RACE'}:
        raise ValueError('Invalid candidate model.')
    old = {key:getattr(advisor_estimator,key) for key in values}
    try:
        vars(advisor_estimator).update(values)
        yield
    finally:
        vars(advisor_estimator).update(old)


def search(ctx,master,train,params,shop,mates,case):
    runtime,refs,templates = ctx
    p = dict(params,seed=137621+case,optimize=True,budget=40000,searchMode='thorough')
    races = sample.Races(runtime,refs,p,{},sample.metric,lambda:None,templates)
    start = time.monotonic()
    try:
        races.opponents = replay.OpponentStudy(train,p,shop)
        _,panel,_,_ = replay.optimize(races,shop,master['career'],master['skills'],p,train['teams'],
                                      mates,[],lambda *args:None,collect=replay.Comparison)
        if sum(races.counts.values())!=40000 or not p['search'].get('sharedFinalists') or not p['search'].get('conditioned'):
            raise ValueError(f'CM search did not produce the shared 40k adaptive panel for {case}')
        finalists = [b for b in panel.finish() if b['label'].startswith('Build ')]
        return {goal:min(finalists,key=lambda b:(-b[goal],b['cost'],b['label']))['ids']
                for goal in ('solo','team')},round(time.monotonic()-start,3)
    finally:
        races.close()


def rematch(ctx,master,held,p,shop,mates,case,picks,n):
    runtime,refs,templates = ctx
    seed = 2480920+case
    rng = random.Random(seed)
    deck = sample.TeamDeck(held['teams'],seed+338)
    builds = {}
    available = {c['id']:c for c in shop['choices'] if not c['conflict']}
    for offer in picks.values():
        ids = tuple(sorted(offer))
        if (not set(ids)<=available.keys() or len({available[i]['group'] for i in ids})!=len(ids)
                or sum(available[i]['price'] for i in ids)>shop['budget']):
            raise ValueError('Invalid purchase')
        builds[ids] = sample.evolution_plan(shop,offer,master['career'],master['skills'])[0]
    partners = event_partners(held['teams'],shop,p,mates,seed)
    check = dict(p,seed=seed,optimize=False,raceCount=n*len(builds))
    races = sample.Races(runtime,refs,check,{},sample.metric,lambda:None,templates)
    counts = {ids:[0,0] for ids in builds}
    try:
        for start in range(0,n,2048):
            tasks = [(focal,*draw) for j in range(start,min(n,start+2048))
                     for draw in [sample.draw_lineup(rng,deck,partners,[],(),j)] for focal in builds.values()]
            scores = list(counts.values())
            for j,(won,place,*_) in enumerate(races.batch(tasks)):
                scores[j%len(scores)][0] += int(place==0)
                scores[j%len(scores)][1] += int(won)
        if sum(races.counts.values())!=n*len(builds):
            raise ValueError('Incomplete rematch')
        return {key:counts[tuple(sorted(ids))] for key,ids in picks.items()}
    finally:
        races.close()


def summary(rows):
    report = {}
    for i,goal in enumerate(('solo','team')):
        a,b = ('control-'+goal,'test-'+goal)
        delta = np.array([(r['wins'][b][i]-r['wins'][a][i])*100/r['n'] for r in rows])
        boot = np.random.default_rng(701).choice(delta,(10000,len(delta))).mean(axis=1)
        report[goal] = dict(changePP=round(float(delta.mean()),4),
            intervalPP=np.quantile(boot,[.025,.975]).round(4).tolist(),
            identical=sum(sorted(r['picks'][a])==sorted(r['picks'][b]) for r in rows))
    report['seconds'] = np.mean([r['seconds'] for r in rows],axis=0).round(3).tolist()
    return report


def run(args):
    event = args.event
    course = sample.settings(event)
    field = sample.read(args.root/'fields'/f'cm{event}.json')
    training.check_field(field,event,course)
    manifest = sample.read(args.root/f'cm{event}.json')
    if (field['meta']['digest']!=manifest['field'] or course!=manifest['course']
            or field['meta']['source']!=manifest['source']):
        raise ValueError('The benchmark must use the frozen event field and course.')
    train,held,fresh,_ = sample.split(event,field,args.root/'historical')
    if args.output.exists():
        raise ValueError('Choose a fresh output file.')
    results = []
    with replay.offline(args.source) as (runtime,refs,master):
        inputs = dict(event=event,field=field['meta']['digest'],mode=args.mode,
                      model=training.model_id(training.LIVE),engine=training.sha(runtime.engine_path.read_bytes()),
                      candidate=training.model_id(args.candidate/training.LIVE.name) if args.candidate else None,
                      aces=args.aces,search=40000,draws=args.draws)
        ctx = runtime,refs,sample.Templates(refs,compact_only=True).load(train['teams']+held['teams'],course)
        cases = sample.contestants(event,fresh,course,refs,master,False)
        for k,team,slot,shop in islice(cases,args.aces):
            original = team[:slot]+team[slot+1:]
            opts = dict(course=course,field=inputs['field'],role='ace',mood=5,randomMood=False,
                        goal='solo',ids=[],allies=[None,None],event=f'cm{event}',stress=0)
            rotating = dict(opts,allies=['',''])
            picks,seconds = {},[]
            for label in ('control','test'):
                rotate = args.mode=='rotating' or (args.mode=='transfer' and label=='test')
                with weights(args.candidate if label=='test' else None):
                    offers,elapsed = search(ctx,master,train,rotating if rotate else opts,shop,
                                            [] if rotate else original,k)
                seconds.append(elapsed)
                picks.update({label+'-'+g:ids for g,ids in offers.items()})
            rotate = args.mode=='rotating'
            wins = rematch(ctx,master,held,rotating if rotate else opts,shop,
                           [] if rotate else original,k,picks,args.draws)
            results.append(dict(case=k,style=team[slot]['strategy'],budget=shop['budget'],
                                picks=picks,wins=wins,n=args.draws,seconds=seconds))
            print(k,wins,seconds,flush=True)
            sample.write(args.output,dict(inputs=inputs,rows=results,complete=len(results)==args.aces))
        if len(results)!=args.aces:
            raise ValueError('Not enough fresh cases')
        stats = summary(results)
        sample.write(args.output,dict(inputs=inputs,rows=results,complete=True,summary=stats))
        print(stats,flush=True)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('source',type=Path)
    parser.add_argument('event',type=int)
    parser.add_argument('output',type=Path)
    parser.add_argument('--mode',choices=('fixed','rotating','transfer'),default='fixed',
                        help='transfer compares rotating search to fixed search with actual teammates in rematches')
    parser.add_argument('--candidate',type=Path)
    parser.add_argument('--aces',type=int,default=48)
    parser.add_argument('--draws',type=int,default=4096)
    args = parser.parse_args()
    if (args.mode=='transfer')!=(args.candidate is None):
        parser.error('Use --candidate for fixed and rotating modes only.')
    if not 1<=args.aces<=99 or not 128<=args.draws<=65536 or args.output.suffix!='.json':
        parser.error('Use 1–99 aces, 128–65536 draws and a .json output.')
    run(args)
