"""Fit compact, opponent-free Advisor estimates from sealed offline measurements."""
import argparse
from hashlib import sha256
import importlib.util
from pathlib import Path

import lightgbm as lgb
import numpy as np

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('training', HERE/'retrain-advisor.py')
training = importlib.util.module_from_spec(spec)
spec.loader.exec_module(training)
codec = training.script('fit-advisor-purchases')
forest = training.script('solo-forest')
from advisor_solo_context import SoloContext, reading


def dataset(root, observations, plan, spatial=False):
    """One row per skill deletion. Use the runner and inventory without field statistics or IDs."""
    read = training.read
    events = sorted(map(int,plan['corpora']))
    if len(events)<2 or set(events).intersection(plan['withheld']):
        raise ValueError('Need at least two training events and no reserved events.')
    rows,labels,base,groups = [],[],[],[]
    names = None
    digest = sha256()
    binaries = set()
    for event in events:
        seal = plan['corpora'][str(event)]
        manifest = training.verify_event(root,event,seal)
        folder = root/'datasets'/f'cm{event}'
        defs, tracks = read(folder/'truth.json'),read(folder/'courses.json')
        for k in training.cases(event,manifest['aces']):
            probe = read(root/'probes'/f'{k}.json')
            more = read(root/'measures'/f'{k}.json')
            settings = probe['course']
            ctx = SoloContext(defs,tracks[str(settings['courseId'])],settings,probe['runner'])
            if spatial:
                ctx.apply_course(5)
            draws = probe['draws']+more['draws']
            share = probe['draws']/draws
            if observations is None:
                pilots = [None]*len(probe['samples'])
            else:
                path = observations/f'{k}.json'
                raw = read(path)
                h = raw['header']
                if (h['case']!=k or h['event']!=event or h['corpus']!=seal or h['seed']!=4820700+k
                        or h['draws']!=96):
                    raise ValueError('Unmatched solo pilot.')
                digest.update(sha256(path.read_bytes().replace(b'\r\n',b'\n')).digest())
                binaries.add(h['engine'])
                pilots = raw['rows']
            if (probe['event']!=event or more['case']!=k or probe['case']!=k or more['event']!=event
                    or probe['draws']!=208 or more['draws']!=144 or len(probe['samples'])!=5):
                raise ValueError(f'Unmatched training observations for {k}.')
            for p,m,trial in zip(probe['samples'],more['samples'],pilots,strict=True):
                inventory,targets = p['inventory'],p['targets']
                if m.get('targets',targets)!=targets or m.get('inventory',inventory)!=inventory:
                    raise ValueError('Misaligned purchases.')
                effects = trial['effects'] if trial else [None]*len(targets)
                for sid,a,b,obs in zip(targets,p['stats'],m['stats'],effects,strict=True):
                    features = ctx.describe_list(sid,inventory)
                    if obs:
                        if (obs['skill']!=sid or len(trial['full'])!=h['draws'] or len(obs['without'])!=h['draws']
                                or not 0<=obs['active']<=h['draws']):
                            raise ValueError('Misaligned solo readings.')
                        features.update(reading(trial['full'],trial['empty'],obs['active'],obs['when'],
                                                obs['without'],obs['empty']))
                    if not names:
                        names = list(features)
                    if names!=list(features):
                        raise ValueError('Unstable feature order.')
                    rows.append(tuple(features.values()))
                    labels.append([u*share+v*(1-share) for u,v in zip(a,b[:12],strict=True)])
                    base.append([u*share+v*(1-share) for u,v in zip(p['base'],m['base'],strict=True)])
                    groups.append(event)
        print('CM',event,len(rows),'cumulative paired purchases',flush=True)
    if len(binaries)>1:
        raise ValueError('Multiple solo workers in one training archive.')
    if observations:
        print('Solo observations SHA-256',digest.hexdigest(),binaries,flush=True)
    return np.asarray(rows,np.float32),names,np.array(labels),np.array(base),np.array(groups)


def course_probes(root,folder,plan):
    """No new subjects. Each alternate layout belongs to the original event fold."""
    digest = sha256()
    read = training.read
    engines,courses = set(),set()
    total = 0
    banned = {training.sample.settings(e)['courseId'] for e in
              [*map(int,plan['corpora']),*plan['withheld']]}
    if set(map(int,plan['corpora'])).intersection(plan['withheld']):
        raise ValueError('Training and withheld events overlap.')
    for event in sorted(map(int,plan['corpora'])):
        seal = plan['corpora'][str(event)]
        catalog = root/'datasets'/f'cm{event}'
        defs,tracks = read(catalog/'truth.json'),read(catalog/'courses.json')
        for k in training.cases(event,plan['acesPerEvent']):
            path = folder/f'{k}.json'
            doc = read(path)
            digest.update(sha256(path.read_bytes().replace(b'\r\n',b'\n')).digest())
            engines.add(doc['engine'])
            course = doc['course']
            cid = course['courseId']
            courses.add(cid)
            count = sum(1+len(r['targets']) for r in doc['samples'])
            if (cid in banned or doc['case']!=k or doc['seal']!=seal or doc['seed']!=5021887+k
                    or doc['n']!=160 or doc['pilots']!=48 or len(doc['samples'])!=4
                    or doc['solo']!=count*48 or doc['count']!=count*160):
                raise ValueError(f'Mismatched course probes for {k}.')
            original = read(root/'probes'/path.name)
            if tracks[str(cid)]['distanceType']!=tracks[str(original['course']['courseId'])]['distanceType']:
                raise ValueError('Unexpected distance class.')
            ctx = SoloContext(defs,tracks[str(cid)],course,original['runner'])
            ctx.apply_course(5)
            for r in doc['samples']:
                inv = r['inventory']
                if (len(set(inv))!=len(inv) or not set(r['targets'])<=set(inv)
                        or len(r['base'])!=7 or len(r['mix'])!=4 or min(r['mix'])<0 or abs(sum(r['mix'])-1)>1e-6):
                    raise ValueError('Invalid training checkout.')
                for i,obs,y in zip(r['targets'],r['observations'],r['stats'],strict=True):
                    if len(y)!=12 or not 0<=y[0]<=1 or not 0<=obs['isolated']<=1:
                        raise ValueError('Inconsistent transfer data.')
                    total += 1
                    yield event,ctx,r,i,obs,y
    if len(engines)!=1:
        raise ValueError('Course study requires a single worker.')
    print('Transfer observations SHA-256',digest.hexdigest(),engines,len(courses),'layouts',total,'samples',flush=True)


def transfers(root,folder,plan,names):
    rows,labels,base,groups = [],[],[],[]
    for event,ctx,r,i,obs,y in course_probes(root,folder,plan):
        features = ctx.describe_list(i,r['inventory'])
        features.update(obs)
        if names!=list(features):
            raise ValueError('Inconsistent transfer features.')
        rows.append(tuple(features.values()))
        labels.append(y)
        base.append(r['base'])
        groups.append(event)
    return np.asarray(rows,np.float32),np.array(labels),np.array(base),np.array(groups)


def estimate(x,y,activation):
    if not np.isfinite(x).all() or not np.isfinite(y).all():
        raise ValueError('Invalid training measurements.')
    params = dict(objective='regression',learning_rate=.083,num_leaves=13,max_depth=6,lambda_l2=2.5,
                  min_data_in_leaf=27 if activation else 38,feature_fraction=.84,seed=782,
                  bagging_fraction=.87,bagging_freq=2,num_threads=4,deterministic=True,
                  max_bin=79,verbosity=-1,force_col_wise=True)
    return lgb.train(params,lgb.Dataset(x,label=y),num_boost_round=105 if activation else 144)


def train(x,names,y,base,events,validate=False,original=None,only=None):
    # The historical worker stores control minus treatment for wins.
    personal,team = -y[:,1],-y[:,2]
    def scaled(gain,win):
        p = win-.5*gain
        return gain/(.075+np.sqrt(np.maximum(.001,p*(1-p))))
    pace = np.clip(.66*y[:,8]+.34*y[:,4],-.20,.43)
    change = scaled(personal,base[:,0])
    support = scaled(team,base[:,1])
    targets = dict(ACTIVE=y[:,0],
                   VALUE=.68*change+.12*support+.24*pace+.018*y[:,3],
                   DIRECT=2.55*personal+.55*team,
                   TIME=.76*pace+.051*y[:,3])
    text = '"""Offline estimates for single-runner trials. Generated by fit-solo-advisor.py."""\n'
    for key,target in targets.items():
        active = key=='ACTIVE'
        if only is not None and key not in only:
            continue
        # Keep the original proposal model when regenerating the frozen
        # measurement panels, independent of the model being evaluated.
        wide = not active and only is not None and 'ACTIVE' not in only
        def fit(rows,labels):
            return forest.train(rows,labels,key) if wide else estimate(rows,labels,active)
        if validate:
            hold = np.zeros_like(target)
            for event in sorted(set(events)):
                mask = events==event
                learner = fit(x[~mask],target[~mask])
                hold[mask] = learner.predict(x[mask],num_threads=4)
                err = np.mean((hold[mask]-target[mask])**2)**.5
                print(key,'CM',event,'RMSE',round(float(err),6),flush=True)
            print(key,'overall RMSE',round(float(np.mean((hold-target)**2)**.5),6),
                  'correlation',round(float(np.corrcoef(hold,target)[0,1]),5),flush=True)
            if original:
                for name,region in (('original',slice(None,original)),('transfer',slice(original,None))):
                    gap = hold[region]-target[region]
                    print(key,name,'RMSE',round(float(np.mean(gap*gap)**.5),6),
                          'correlation',round(float(np.corrcoef(hold[region],target[region])[0,1]),5),flush=True)
        learner = fit(x,target)
        if wide:
            features,trees = codec.encode(learner,names)
            text += forest.export(key,forest.verify(learner,features,trees,names,x))
            continue
        features,trees = codec.verified(learner,names,x)
        text += '\n'+key+' = {\n    "features": '+repr(features)+',\n    "trees": [\n'
        text += ''.join('        '+repr(t)+',\n' for t in trees)+'    ],\n}\n'
    return text.encode('utf8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('--observations',type=Path)
    parser.add_argument('--courses',type=Path,help='Add matched purchases from alternate courses.')
    parser.add_argument('--activation-only',action='store_true',
        help='Use the wider course set for activation rates and the historical purchases for value.')
    parser.add_argument('--plan',type=Path,default=training.PLAN)
    parser.add_argument('--validate',action='store_true')
    dest = parser.add_mutually_exclusive_group(required=True)
    dest.add_argument('--check',action='store_true')
    dest.add_argument('--output',type=Path)
    args = parser.parse_args()
    plan = training.read(args.plan)
    if args.activation_only and not args.courses:
        parser.error('Expected --courses for --activation-only.')
    if args.activation_only:
        historical = dataset(args.root,args.observations,plan)
    x,names,y,b,g = dataset(args.root,args.observations,plan,spatial=bool(args.courses))
    original = None
    if args.courses:
        if not args.observations:
            raise ValueError('Matched solo observations are required for transfer.')
        more,labels,base,groups = transfers(args.root,args.courses,plan,names)
        original = len(y)
        x,y,b,g = np.vstack([x,more]),np.vstack([y,labels]),np.vstack([b,base]),np.r_[g,groups]
    if args.activation_only:
        model = train(x,names,y,b,g,args.validate,original,only={'ACTIVE'})
        values = train(*historical,validate=args.validate,only={'DIRECT','VALUE','TIME'})
        model += values[values.index(b'\n')+1:]
    else:
        model = train(x,names,y,b,g,args.validate,original)
    print(len(model),'bytes',sha256(model).hexdigest())
    if args.check:
        if model!=(HERE.parent/'desktop/advisor_solo_model.py').read_bytes().replace(b'\r\n',b'\n'):
            raise SystemExit('Refit differs from installed solo estimator.')
    else:
        args.output.write_bytes(model)


if __name__=='__main__':
    main()
