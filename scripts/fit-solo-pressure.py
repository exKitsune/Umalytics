"""Fit pack sensitivity on disjoint historical trios from the training pools.

Aggregate within runner and ability. An ability that appeared in all 24 lists
does not get 24 times the fit weight of one found in a single list.
"""
import argparse
from collections import Counter,defaultdict
from hashlib import sha256
import importlib.util
from pathlib import Path

import lightgbm as lgb
import numpy as np

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('training', HERE/'retrain-advisor.py')
training = importlib.util.module_from_spec(spec)
spec.loader.exec_module(training)
read = training.read
codec = training.script('fit-advisor-purchases')
forest = training.script('solo-forest')
from advisor_solo_context import SoloContext
from advisor_solo_pack import pressure_features, roster_probability, profile
from sandbox_popularity import ATOM


def shared_rates(root,plan):
    """Learn just two possession rates for count-based roster conditions."""
    rates = defaultdict(list)
    for event in sorted(map(int,plan['corpora'])):
        if event in plan['withheld']:
            raise ValueError('Do not train on a withheld race.')
        catalog = read(root/'datasets'/f'cm{event}'/'truth.json')
        rules = {}
        for key,row in catalog.items():
            for b in row.get('branches',()):
                for name,_,raw in ATOM.findall(b.get('condition','')):
                    if name=='same_skill_horse_count':
                        rules[int(key)] = 'unique' if raw=='1' else 'common'
        source = read(root/'fields'/f'cm{event}.json')
        train,_,_,_ = training.sample.split(event,source,root/'historical')
        counts = Counter(s['id'] for trio in train['teams'] for runner in trio for s in runner['uma']['skills']
                         if s['id'] in rules)
        for i,kind in rules.items():
            rates[kind].append((counts[i]+1)/(len(train['teams'])*3+2))
    return {k:round(sum(v)/len(v),6) for k,v in sorted(rates.items())}


def dataset(root,folder,plan,courses=None,roster=None):
    digest = sha256()
    workers = set()
    events = sorted(map(int,plan['corpora']))
    if len(events)<2 or set(events).intersection(plan['withheld']):
        raise ValueError('Use training events only.')
    x,y,folds,kinds,directions = [],[],[],[],[]
    names = None
    for event in events:
        seal = plan['corpora'][str(event)]
        manifest = training.verify_event(root,event,seal)
        catalog = read(root/'datasets'/f'cm{event}'/'truth.json')
        settings = manifest['course']
        track = read(root/'datasets'/f'cm{event}'/'courses.json')[str(settings['courseId'])]
        for case in training.cases(event,manifest['aces']):
            path = folder/'packs'/f'{case}.json'
            raw = read(path)
            digest.update(sha256(path.read_bytes().replace(b'\r\n',b'\n')).digest())
            workers.add(raw['engine'])
            if raw['case']!=case or raw['seal']!=seal:
                raise ValueError('Pack corpus mismatch.')
            runner = read(root/'probes'/f'{case}.json')['runner']
            ctx = SoloContext(catalog,track,settings,runner)
            if courses or roster:
                ctx.apply_course(5)
            trial = read(folder/'development'/f'{case}.json')
            groups = defaultdict(list)
            for j,h in enumerate(trial['selected']):
                row = trial['rows'][h]
                for form in row['inv']:
                    if ctx.describe(form)['traffic'] and roster_probability(ctx.text[form],ctx.style,(.25,)*4) is None:
                        groups[form].append((j,row['active'].get(str(form),0)/128))
            for shape in ('front','late'):
                block = raw[shape]
                mix = tuple(block['mix'])
                if (block['count']!=256 or block['selected']!=trial['selected'] or len(mix)!=4
                        or len(block['active'])!=len(block['selected']) or abs(sum(mix)-1)>1e-6 or min(mix)<0):
                    raise ValueError('Mismatched activation profile.')
                for form,entries in groups.items():
                    observed = [block['active'][j].get(str(form),0)/block['count'] for j,_ in entries]
                    if not 0<=min(observed)<=max(observed)<=1:
                        raise ValueError('Invalid activation count.')
                    solo = sum(a for _,a in entries)/len(entries)
                    row = pressure_features(ctx,form,solo,mix,bool(roster))
                    names = names or list(row)
                    if list(row)!=names:
                        raise ValueError('Feature order changed.')
                    x.append(list(row.values()))
                    y.append(sum(observed)/len(observed))
                    folds.append(event)
                    kinds.append(profile(ctx,form))
                    directions.append(shape)
    if len(workers)!=1:
        raise ValueError('Use a single worker for both pressure studies.')
    print('Pack measurements SHA-256',digest.hexdigest(),workers)
    historical = len(x)
    if courses:
        read_courses = training.script('fit-solo-advisor').course_probes
        for event,ctx,r,i,obs,measures in read_courses(root,courses,plan):
            if not ctx.describe(i)['traffic'] or roster_probability(ctx.text[i],ctx.style,(.25,)*4) is not None:
                continue
            row = pressure_features(ctx,i,obs['isolated'],tuple(r['mix']),bool(roster))
            if names!=list(row):
                raise ValueError('Contrasting field features differ.')
            x.append(list(row.values()))
            y.append(measures[0])
            folds.append(event)
            kinds.append(profile(ctx,i))
            directions.append(r['shape'])
    transfer = len(x)
    if roster:
        candidate = training.script('sample-solo-roster')
        for ctx,i,alone,active,mix,event,key,shape in candidate.panels(roster,plan):
            if not ctx.describe(i)['traffic'] or roster_probability(ctx.text[i],ctx.style,(.25,)*4) is not None:
                continue
            row = pressure_features(ctx,i,alone,mix,True)
            if names!=list(row):
                raise ValueError('Inconsistent roster feature order.')
            x.append(list(row.values()))
            y.append(active)
            folds.append(event)
            kinds.append(profile(ctx,i))
            directions.append(shape)
    print('Activation profiles',len(x),'over',len(names),'features',flush=True)
    return (np.asarray(x,np.float32),np.asarray(y),np.array(folds),names,historical,transfer,
            np.array(kinds),np.array(directions))


def fit(x,y,weights=None):
    config = dict(objective='regression',learning_rate=.082,num_leaves=12,max_depth=6,
        min_data_in_leaf=24,lambda_l2=1.5,feature_fraction=.86,bagging_fraction=.86,bagging_freq=2,
        seed=26281,deterministic=True,num_threads=4,max_bin=72,verbosity=-1,force_col_wise=True)
    if weights is not None:
        return forest.train(x,y,'PRESSURE',weights)
    return lgb.train(config,lgb.Dataset(x,label=y),num_boost_round=130)


def export(x,y,e,names,historical,transfer,kinds,directions,validate):
    extended = transfer<len(y)
    weights = None
    if extended:
        # More observations per outfit than per historical runner. Preserve
        # the calibration on complete, realistic inventories.
        weights = np.ones(len(y))
        weights[transfer:] = min(.8,1.6*transfer/(len(y)-transfer))
    errors = {}
    if validate or extended:
        out = np.zeros_like(y)
        for event in sorted(set(e)):
            held = e==event
            out[held] = np.clip(fit(x[~held],y[~held],None if weights is None else weights[~held]).predict(x[held],num_threads=4),0,1)
            print('CM',event,'opportunity RMSE',round(float(np.mean((out[held]-y[held])**2)**.5),5))
        for name,guess in [('unadjusted solo',x[:,names.index('isolated')]),('estimated pack',out)]:
            print(name,'RMSE',round(float(np.mean((guess-y)**2)**.5),6),
                  'correlation',round(float(np.corrcoef(guess,y)[0,1]),5),len(y),'observations')
        if historical<len(y):
            for name,which in [('historic',slice(0,historical)),('other courses',slice(historical,transfer)),
                               ('roster',slice(transfer,None))]:
                if not len(out[which]):
                    continue
                print(name,'RMSE',round(float(np.mean((out[which]-y[which])**2)**.5),6),
                      'correlation',round(float(np.corrcoef(out[which],y[which])[0,1]),5),len(y[which]))
        if extended:
            # Typical absolute error groups, never confidence intervals for
            # individual skills. Coarsen them to avoid implying high precision.
            for name in sorted(set(kinds)):
                subset = kinds==name
                if np.sum(subset)<120:
                    continue
                by_collection = []
                for first,last in [(0,historical),(historical,transfer),(transfer,len(y))]:
                    mask = subset[first:last]
                    if mask.sum()>=40:
                        by_collection.append(np.mean(np.abs(out[first:last][mask]-y[first:last][mask])))
                if by_collection:
                    errors[str(name)] = round(float(np.mean(by_collection)),2)
            print('Held group errors',errors)
            for shape in sorted(set(directions)):
                mask = directions==shape
                print(shape,int(mask.sum()),'held MAE',round(float(np.mean(abs(out[mask]-y[mask]))),5))
    learner = fit(x,y,weights)
    lines = '"""Estimated opportunity in contrasting race shapes. Generated by fit-solo-pressure.py."""\n'
    if extended:
        model = forest.verify(learner,*codec.encode(learner,names),names,x)
        model['conditions'] = True
        lines += forest.export('PRESSURE',model)
        lines += '\nTYPICAL_ERROR = '+repr(errors)+'\n'
    else:
        features,trees = codec.verified(learner,names,x)
        lines += '\nPRESSURE = {\n    "features": '+repr(features)+',\n    "trees": [\n'
        lines += ''.join('        '+repr(t)+',\n' for t in trees)+'    ],\n}\n'
    return lines.encode('utf8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('folder',type=Path)
    parser.add_argument('--plan',type=Path,default=training.PLAN)
    parser.add_argument('--validate',action='store_true')
    parser.add_argument('--courses',type=Path)
    parser.add_argument('--roster',type=Path)
    dest = parser.add_mutually_exclusive_group(required=True)
    dest.add_argument('--check',action='store_true')
    dest.add_argument('--output',type=Path)
    args = parser.parse_args()
    plan = read(args.plan)
    raw = export(*dataset(args.root,args.folder,plan,args.courses,args.roster),args.validate)
    raw += ('\nSHARED = '+repr(shared_rates(args.root,plan))+'\n').encode('utf8')
    print(len(raw),'bytes',sha256(raw).hexdigest())
    if args.check:
        if raw!=(HERE.parent/'desktop/advisor_solo_pressure.py').read_bytes().replace(b'\r\n',b'\n'):
            raise SystemExit('Refit differs from installed pack model.')
    else:
        args.output.write_bytes(raw)


if __name__=='__main__':
    main()
