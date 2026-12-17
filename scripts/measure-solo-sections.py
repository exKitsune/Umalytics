"""Replay the frozen training checkouts on a current worker for HP and splits.

This step needs no rival teams. Require identical solo finishes and fatigue
counts before joining the new telemetry to labels from the reference worker.
"""
import argparse
from hashlib import sha256
import importlib.util
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('training', HERE/'retrain-advisor.py')
training = importlib.util.module_from_spec(spec)
spec.loader.exec_module(training)
builds = training.script('sample-solo-builds')
sample = training.sample
read = training.read
from advisor_solo_health import Health
from advisor_plans import planner
from advisor_time_trial import Trials


def key(rows):
    return sha256(json.dumps(rows,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def readings(rt,refs,case,course,rows,selected,buy):
    n = 128
    # Replay the exact pilot schedule without spending any races on it.
    warmup = rows['done'] - n*len(rows['rows']) - 40*len(rows['observations'])
    if warmup <= 0 or warmup%40:
        raise ValueError('Unexpected solo pilot schedule.')
    trial = Trials(rt,refs,dict(course=course,seed=903011+case,stress=0,mood=5,kind='custom'),lambda _:None)
    try:
        trial.draws(warmup)
        seeds = trial.draws(n)
        samples = []
        for i in selected:
            row = rows['rows'][i]
            runner = buy(row['ids'])[0]
            if sample.ids(runner) != row['inv']:
                raise ValueError(f'Mismatched inventory in {case} checkout {i}.')
            races = trial.race(runner,seeds)
            if (len(races)!=n or sum(sorted(t for t,_,_ in races))/n!=row['mean']
                    or sum(e for _,e,_ in races)!=n*row['empty']):
                raise ValueError(f'Unpaired checkpoint draw in {case} checkout {i}.')
            result = Health().add(races).result(n)
            if not result or 'times' not in result:
                raise ValueError('Measurement requires the current solo worker with HP and splits.')
            samples.append(result)
        return samples
    finally:
        trial.close()


def collect(root,study,plan,bundle):
    if study.resolve().is_relative_to(root.resolve()):
        raise ValueError('Keep measurements outside the sealed archive.')
    events = sorted(map(int,plan['corpora']))
    if not events or set(events)&set(plan['withheld']):
        raise ValueError('Expected independent training events.')
    with builds.offline(sample,root,bundle) as (rt,refs,master):
        engine = sha256(rt.engine_path.read_bytes()).hexdigest()
        for event in events:
            seal = plan['corpora'][str(event)]
            manifest = training.verify_event(root,event,seal)
            catalog = read(root/'datasets'/f'cm{event}'/'truth.json')
            for j,k in enumerate(training.cases(event,manifest['aces']),1):
                probe = read(root/'probes'/f'{k}.json')
                for alternate in (False,True):
                    folder = study/'transfer' if alternate else study
                    file = f'{k}.json'
                    rows = read(folder/'development'/file)
                    if alternate:
                        course = read(study/'courses'/file)
                        if (course['case']!=k or course['seal']!=seal or
                                course['course']!=rows['course'] or course['engine']!=rows['engine']):
                            raise ValueError('Mismatched alternate study.')
                        params = course['course']
                        shop = builds.alternate_shop(probe,k,course,refs,master,catalog)
                        selected = rows['selected']
                    else:
                        params = probe['course']
                        shop = sample.shop_for(k,probe['runner'],params,refs,master)
                        contrast = read(study/'contrast'/'outcomes'/file)
                        if (contrast['case']!=k or contrast['seal']!=seal or
                                contrast['selected'][0]!=rows['selected'][0]):
                            raise ValueError('Unpaired alternate purchases.')
                        selected = rows['selected'] + contrast['selected'][1:]
                    if (rows['case']!=k or not shop or len(selected)!=len(set(selected))
                            or params!=manifest['course'] and not alternate):
                        raise ValueError('Unexpected solo panel.')
                    dest = folder/'sections'/file
                    meta = dict(case=k,course=params,engine=engine,seal=seal,selected=selected,
                                source=key(rows),n=128)
                    if dest.exists():
                        prior = read(dest)
                        if any(prior.get(k)!=v for k,v in meta.items()) or len(prior['samples'])!=len(selected):
                            raise ValueError(f'Inconsistent checkpoint manifest for {dest}.')
                        continue
                    buy = planner(shop,master['career'],master['skills']).checkout
                    samples = readings(rt,refs,k,params,rows,selected,buy)
                    sample.write(dest,dict(meta,samples=samples))
                if j==1 or j%8==0:
                    print('Verified both course panels through',k,flush=True)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=Path)
    cli.add_argument('study',type=Path)
    cli.add_argument('--plan',type=Path,default=training.PLAN)
    cli.add_argument('--bundle',type=Path)
    args = cli.parse_args()
    collect(args.root,args.study,read(args.plan),args.bundle)
