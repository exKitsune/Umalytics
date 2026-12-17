"""Record independent solo observations for sealed field interventions.

This offline development step is the only place runner inventories are joined
to the training archive. No opponent data or archived outcomes go to Trials.
"""
import argparse
from hashlib import sha256
import importlib.util
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('training', HERE/'retrain-advisor.py')
training = importlib.util.module_from_spec(spec)
spec.loader.exec_module(training)
sample = training.sample
offline = training.script('solo-artifacts').offline
from advisor_time_trial import Trials

DRAWS = 96


def observed(sim, doc):
    runner = doc['runner']
    inventory = {s['id']:s for s in runner['uma']['skills']}
    result = []
    for pair in doc['samples']:
        skills = [inventory.get(i, dict(id=i,level=1)) for i in pair['inventory']]
        def race(drop=None):
            u = dict(runner['uma'], skills=[s for s in skills if s['id']!=drop])
            return sim.race(dict(runner,uma=u), seeds)
        seeds = sim.draws(DRAWS)
        full = race()
        effects = []
        for i in pair['targets']:
            control = race(i)
            effects.append(dict(skill=i,active=sum(i in r[2] for r in full),
                when=sum(r[2].get(i,0.) for r in full),
                without=[r[0] for r in control],empty=sum(r[1] for r in control)))
        result.append(dict(full=[r[0] for r in full],empty=sum(r[1] for r in full),effects=effects))
    return result


def measure(root,dest,plan,bundle=None):
    events = [int(e) for e in plan['corpora']]
    if set(events)&set(plan['withheld']):
        raise ValueError('Validation events cannot be measured for training.')
    if dest.resolve().is_relative_to(root.resolve()):
        raise ValueError('Keep new measurements outside the sealed archive.')
    with offline(sample,root,bundle) as (rt,refs,master):
        engine = sha256(rt.engine_path.read_bytes()).hexdigest()
        print('Solo worker',engine,flush=True)
        for event in events:
            seal = plan['corpora'][str(event)]
            manifest = training.verify_event(root,event,seal)
            catalog = root/'datasets'/f'cm{event}'
            truth = training.read(catalog/'truth.json')
            courses = training.read(catalog/'courses.json')
            if refs.course_data[str(manifest['course']['courseId'])]!=courses[str(manifest['course']['courseId'])]:
                raise ValueError('Course changed.')
            opts = dict(course=manifest['course'],seed=1,stress=0,mood=5)
            sim = Trials(rt,refs,opts,lambda done:None)
            try:
                for k in training.cases(event,manifest['aces']):
                    doc = training.read(root/'probes'/f'{k}.json')
                    seed = 4820700+k
                    path = dest/f'{k}.json'
                    header = dict(event=event,case=k,engine=engine,seed=seed,draws=DRAWS,corpus=seal)
                    if path.exists():
                        cached = training.read(path)
                        if cached['header']!=header or len(cached['rows'])!=len(doc['samples']):
                            raise ValueError(f'Incompatible measurements for {k}')
                        continue
                    for row in doc['samples']:
                        for i in row['inventory']:
                            if truth[str(i)]['branches']!=master['skills'][str(i)]['branches']:
                                raise ValueError(f'Changed skill definition for {i}')
                    # Reuse the authenticated worker, with a separate seed stream per runner.
                    import random
                    source = random.Random(seed)
                    sim.next,sim.salt = source.getrandbits(31),source.getrandbits(31)
                    previous = sim.done
                    rows = observed(sim,doc)
                    expected = DRAWS*sum(1+len(r['targets']) for r in doc['samples'])
                    if sim.done-previous!=expected:
                        raise ValueError('Incomplete solo pilot')
                    sample.write(path,dict(header=header,rows=rows))
                    print(k,expected,sim.done,flush=True)
            finally:
                sim.close()


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('destination',type=Path)
    parser.add_argument('--plan',type=Path,default=training.PLAN)
    parser.add_argument('--bundle',type=Path,help='Reference simulator bundle root')
    args = parser.parse_args()
    measure(args.root,args.destination,training.read(args.plan),args.bundle)
