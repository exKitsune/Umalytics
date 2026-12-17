"""Compare the same legal checkouts in three paired populations.

Use the existing sealed exchange panels. Set opponents' stats relative to
the focal runner, without drawing a team from an event. Each condition has
the same outfits, strategies, gates and draws. Influence of support cards
and evolutions is a controlled shift, not an exact deck reconstruction.
"""
import argparse
from collections import Counter
import importlib.util
from pathlib import Path
import random

import numpy as np

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('contrast',HERE/'sample-solo-endurance.py')
contrast = importlib.util.module_from_spec(spec)
spec.loader.exec_module(contrast)
sample,training,swaps = contrast.sample,contrast.training,contrast.swaps
read = sample.read
strength = training.script('sample-solo-strength')
art = training.script('solo-artifacts')

N = 192
SHAPES = strength.LEVELS


def play(runtime,refs,row,teams,people,seed):
    rng = random.Random(seed)
    params = dict(course=row['course'],field=None,goal='solo',allies=[None,None],stress=0,role='ace',mood=5,
                  randomMood=False,optimize=False,seed=seed,raceCount=N*len(SHAPES)*len(people))
    races = sample.Races(runtime,refs,params,{},sample.metric,lambda:None)
    try:
        tasks = []
        freq = Counter()
        for _ in range(N):
            a,b,c = rng.sample(range(len(teams[0])),3)
            mates = rng.sample(range(3),2)
            draw = rng.randrange(1,2**31-1)
            for j,t in enumerate(teams):
                others = [t[a][i] for i in mates]+t[b]+t[c]
                if not j:
                    freq.update(p['strategy'] for p in others)
                tasks.extend((runner,others,draw,None) for runner in people)
        rows = []
        for won,place,_,empty,_,detail,_ in races.resolve(races.submit(tasks),0,final=True):
            rows.append((place==0,won,place,detail['seconds'],empty,detail['spurt'],detail['ally']))
        if sum(races.counts.values())!=len(tasks):
            raise ValueError('Incomplete relative strength check.')
        z = np.asarray(rows).reshape(N,len(SHAPES),len(people),7)
        times = np.sort(z[:,:,:,3],0)
        y = np.concatenate([z.mean(0),times[:N//10].mean(0)[...,None],times[-(N//10):].mean(0)[...,None]],2)
        return dict(mix=[freq[s]/(N*8) for s in range(1,5)],outcomes=y.tolist())
    finally:
        races.close()


def metadata(roll,idx,stamp):
    return dict(stamp=stamp,case=roll['case'],course=roll['course'],source=swaps.fingerprint(roll),
                seed=14508532+idx*70000+roll['case'],keep=contrast.contrast(roll))


def validate(doc,roll,idx,stamp):
    expected = metadata(roll,idx,stamp)
    y = np.asarray(doc['outcomes'])
    mix = doc['mix']
    if (any(doc.get(k)!=v for k,v in expected.items()) or len(mix)!=4 or not np.isfinite(mix).all() or min(mix)<0
            or abs(sum(mix)-1)>1e-7 or y.shape!=(3,contrast.COUNT,9) or not np.isfinite(y).all()
            or (y[:,:,0]<0).any() or (y[:,:,0]>y[:,:,1]).any() or (y[:,:,1]>1).any()
            or (y[:,:,4]<0).any() or (y[:,:,4]>1).any() or (y[:,:,7]>y[:,:,3]).any()
            or (y[:,:,3]>y[:,:,8]).any() or (y[:,:,3]<=0).any()
            or abs(y[:,:,[0,1,4]]*N-np.rint(y[:,:,[0,1,4]]*N)).max()>1e-7):
        raise ValueError(f'Invalid competition study at {roll["case"]}.')
    return y


def manifest(plan,study):
    pool = read(study/'strength-catalog.json')
    previous = read(study/'strength/manifest.json')
    digest = strength.roster.digest(pool)
    if previous['catalog']!=digest or previous['events']!=plan['corpora']:
        raise ValueError('Use the same support cards and opponents as the activation study.')
    return pool,dict(schema=1,events=plan['corpora'],engine=previous['engine'],catalog=digest,
                     n=N,count=contrast.COUNT,order=list(SHAPES),source=strength.roster.digest(previous))


def selections(roll,doc,y):
    """Select the fastest mean, best tenth and worst tenth using only the solo draws."""
    scores = np.array([[roll['rows'][i]['metrics'][k] for k in ('mean','fast','slow')] for i in doc['keep']])
    if not np.isfinite(scores).all() or (scores[:,1]>scores[:,0]).any() or (scores[:,0]>scores[:,2]).any():
        raise ValueError('Expected sorted solo time summaries.')
    chosen = scores.argmin(axis=0)
    return chosen,y[:,chosen,:][:,:,[0,1,4]]


def report(args):
    """Re-use development panels without fitting a predictor or launching a worker."""
    plan = read(args.plan)
    output = args.study/'competition'
    _,header = manifest(plan,args.study)
    if read(output/'manifest.json')!=header:
        raise ValueError('Competition panels do not match the roster, engine or collection protocol.')
    stamp = strength.roster.digest(header)
    groups,counts = [],np.zeros(3,int)
    for event in sorted(map(int,plan['corpora'])):
        if event in plan['withheld']:
            raise ValueError('Use only training events.')
        seal = plan['corpora'][str(event)]
        source = training.verify_event(args.root,event,seal)
        group = []
        for case in training.cases(event,source['aces']):
            paired = []
            for j,tag in enumerate(('core','away')):
                roll = read(args.study/'switches'/tag/f'{case}.json')
                if roll['case']!=case or roll['tag']!=tag or roll['seal']!=seal:
                    raise ValueError('Mismatched runner or course sample.')
                doc = read(output/tag/f'{case}.json')
                chosen,observed = selections(roll,doc,validate(doc,roll,j,stamp))
                counts += chosen[[0,0,1]]!=chosen[[1,2,2]]
                paired.append(observed)
            group.append(np.mean(paired,axis=0))
        groups.append(np.stack(group))
    # Keep both tracks, all populations and all policies for a runner together.
    z = np.concatenate(groups)*100
    print('Runners',len(z),'panels',2*len(z),'starts',len(z)*2*N*len(SHAPES)*contrast.COUNT)
    print('Changed purchases, mean vs best tenth, mean vs worst tenth, best vs worst',counts.tolist())
    print('Personal, team, exhausted (%). Columns are mean, best tenth and worst tenth selections.')
    for setting,values in zip(SHAPES,z.mean(0),strict=True):
        print(setting,values.T.round(4).tolist())
    def contrast_draws(data):
        # Upside versus consistency as the whole field changes strength.
        gap = data[:,:,1]-data[:,:,2]
        return np.concatenate([gap,(gap[:,2]-gap[:,0])[:,None]],axis=1)
    point = contrast_draws(z).mean(0)
    rng = np.random.default_rng(724614)
    draws = np.zeros((20000,*point.shape))
    for g in groups:
        scores = contrast_draws(g)*100
        for i in range(0,len(draws),500):
            idx = rng.integers(len(g),size=(500,len(g)))
            draws[i:i+500] += scores[idx].sum(1)/len(z)
    limits = np.quantile(draws,[.025,.975],axis=0)
    print('Best tenth minus worst tenth, paired difference and pointwise 95% interval (pp)')
    for k,name in enumerate((*SHAPES,'stronger minus weaker')):
        print(name,np.stack([point[k],*limits[:,k]],axis=1).round(4).tolist())


def collect(args):
    plan = read(args.plan)
    output = args.study/'competition'
    output.mkdir(parents=True,exist_ok=True)
    pool,header = manifest(plan,args.study)
    events = args.events or sorted(map(int,plan['corpora']))
    with art.offline(sample,args.root,args.bundle) as (rt,refs,master):
        population = strength.Population(master,refs,pool)
        if header['engine']!=rt.expected_engine_sha256:
            raise ValueError('Use the same worker as the activation study.')
        path = output/'manifest.json'
        if (path.exists() and read(path)!=header or
                not path.exists() and any(output.rglob('*.json'))):
            raise ValueError('Competition measurements changed. Use a fresh study directory.')
        if not path.exists():
            sample.write(path,header)
        stamp = strength.roster.digest(header)
        for event in events:
            if str(event) not in plan['corpora'] or event in plan['withheld']:
                raise ValueError('Use only training events.')
            seal = plan['corpora'][str(event)]
            source = training.verify_event(args.root,event,seal)
            catalog = read(args.root/f'datasets/cm{event}/truth.json')
            for j,case in enumerate(training.cases(event,source['aces']),1):
                if not args.first<=j<=args.last:
                    continue
                probe = read(args.root/f'probes/{case}.json')
                for idx,tag in enumerate(('core','away')):
                    path = output/tag/f'{case}.json'
                    roll = read(args.study/'switches'/tag/f'{case}.json')
                    if roll['case']!=case or roll['seal']!=seal or roll['tag']!=tag:
                        raise ValueError('Mismatched runner or course sample.')
                    if path.is_file():
                        validate(read(path),roll,idx,stamp)
                        continue
                    info = metadata(roll,idx,stamp)
                    if idx:
                        raw = read(args.study/'courses'/f'{case}.json')
                        shop = swaps.builds.alternate_shop(probe,case,raw,refs,master,catalog)
                    else:
                        shop = sample.shop_for(case,probe['runner'],probe['course'],refs,master)
                    buy = swaps.planner(shop,master['career'],master['skills']).checkout
                    runners = [buy(roll['rows'][i]['ids'])[0] for i in info['keep']]
                    if any(sample.ids(r)!=roll['rows'][i]['inv'] for r,i in zip(runners,info['keep'],strict=True)):
                        raise ValueError('Rebuilt purchases differ from the study.')
                    row = dict(course=roll['course'],runner=probe['runner'],seed=info['seed']+11371)
                    groups = population.populate(row)
                    result = play(rt,refs,row,groups,runners,info['seed'])
                    doc = dict(info,**result)
                    validate(doc,roll,idx,stamp)
                    sample.write(path,doc)
                    if j==1 or j%4==0:
                        print(case,tag,np.mean(doc['outcomes'],axis=1)[:,0].round(3),flush=True)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('study',type=Path)
    p.add_argument('--plan',type=Path,default=training.PLAN)
    p.add_argument('--bundle',type=Path)
    p.add_argument('--events',nargs='+',type=int)
    p.add_argument('--first',type=int,default=1)
    p.add_argument('--last',type=int,default=10**6)
    p.add_argument('--report',action='store_true',help='Audit and summarize a complete competition study offline.')
    args = p.parse_args()
    if any((args.study/'competition').resolve().is_relative_to(k.resolve()) for k in (args.root,HERE.parent/'desktop')):
        p.error('Keep measurements separate from the source archive and application.')
    if args.report:
        if args.events or args.first!=1 or args.last!=10**6:
            p.error('--report requires the complete study.')
        report(args)
    else:
        collect(args)
