"""Fit the probability of reaching zero HP, conditional on an expected field.

Use organizer-controlled paired races at 0–4 debuffers and the variable-size
roster study. Hold out each event as a group when measuring forecast error.
No complete field, actual opponent abilities or IDs are features.
"""
import argparse
from collections import Counter
from hashlib import sha256
import importlib.util
from itertools import chain
from pathlib import Path

import lightgbm as lgb
import numpy as np

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('training',HERE/'retrain-advisor.py')
training = importlib.util.module_from_spec(spec)
spec.loader.exec_module(training)
read = training.read
artifacts = training.script('solo-artifacts')
study = training.script('sample-solo-endurance')
fields = training.script('sample-solo-fields')
exporter = training.script('fit-advisor-purchases')

import advisor_solo_field_model
from advisor_solo_context import SoloContext
from advisor_solo_endurance import exposure
from advisor_solo_pack import Pack


APTITUDES = read(HERE.parent/'src/data/grandmasters.json')['localCatalog']['aptitudes']


def features(ctx,pack,inv,met):
    if not met['health'] or len(met['health'].get('width',()))!=5:
        raise ValueError('Missing checkpoint measurements.')
    rates = {int(k):v for k,v in met['active'].items()}
    if any(k not in inv or not 0<=v<=1 for k,v in rates.items()) or not 0<=met['empty']<=1:
        raise ValueError('Incorrect activation or exhaustion rate.')
    return exposure(ctx,pack,inv,rates,met['health'],met['empty'])


def exchanges(root,folder,plan):
    h = sha256()
    for idx,tag in enumerate(('core','away')):
        for event in sorted(map(int,plan['corpora'])):
            if event in plan['withheld']:
                raise ValueError('Use only training events.')
            seal = plan['corpora'][str(event)]
            manifest = training.verify_event(root,event,seal)
            catalog = read(root/f'datasets/cm{event}/truth.json')
            tracks = read(root/f'datasets/cm{event}/courses.json')
            for case in training.cases(event,manifest['aces']):
                probe = read(root/f'probes/{case}.json')
                data = read(folder/'switches'/tag/f'{case}.json')
                r = read(folder/'resilience'/tag/f'{case}.json')
                target = read(folder/'courses'/f'{case}.json')['course'] if idx else probe['course']
                if (data['seal']!=seal or data['case']!=case or data['tag']!=tag or data['course']!=target
                        or len(data['rows'])!=study.swaps.COUNT):
                    raise ValueError(f'Mismatched endurance sample for {case}.')
                outcomes = study.validate(r,data,idx)
                h.update(bytes.fromhex(fields.roster.digest(r)))
                ctx = SoloContext(catalog,tracks[str(target['courseId'])],target,probe['runner'])
                pack = Pack(ctx,APTITUDES,'mixed')
                for j,i in enumerate(r['keep']):
                    row = data['rows'][i]
                    metrics = row['metrics']
                    metrics['health']['width'] = row['width']
                    x = features(ctx,pack,row['inv'],metrics)
                    for count,panel in enumerate(outcomes):
                        yield dict(x,exposure=count),panel[j,4],1.,event,False
    print('Pressure panels SHA-256',h.hexdigest(),flush=True)


def variable_features(key,j,r,doc,defs,n,control):
    if (doc['key']!=key or doc['j']!=j or doc['seed']!=r['seed'] or len(doc['data'])!=4
            or doc['solo']['active']!={k:v/n for k,v in r['solo'].items()}):
        raise ValueError('Roster sample changed or missing control.')
    fields.validate(control,j,key,r)
    course = r['course']
    inv = fields.sample.ids(r['runner'])
    for panel,proof in zip(doc['data'],control['rows'],strict=True):
        if (any(panel[k]!=proof[k] for k in ('n','ally','shape','mix'))
                or len(panel['obs'])!=fields.PANELS):
            raise ValueError('Different field used for stamina observations.')
        ctx = SoloContext(defs['skills'],defs['courses'][str(course['courseId'])],course,r['runner'],0,panel['n'])
        pack = Pack(ctx,APTITUDES,panel['shape'],None,panel['ally'])
        x = features(ctx,pack,inv,doc['solo'])
        counts,empty = Counter(),Counter()
        for k,value in panel['obs']:
            if (type(k)!=int or not 0<=k<=x['rivals'] or type(value)!=int or not 0<=value<=fields.DRAWS):
                raise ValueError('Invalid endurance counts.')
            counts[k] += fields.DRAWS
            empty[k] += value
        for count,total in counts.items():
            yield dict(x,exposure=count),empty[count]/total,4*total/study.PANEL,r['event'],True


def variable(folder,plan):
    meta,defs,rows = fields.samples(folder/'kits',plan)
    source = folder/'extra-stamina'
    stamp = read(source/'manifest.json')
    reference = folder/'fields'
    expected = {key+'.json' for key,r in rows[fields.FIRST:]}|{'manifest.json'}
    if (len(stamp['engine'])!=64 or stamp!=fields.manifest(meta,rows,stamp['engine'])
            or stamp!=read(reference/'manifest.json') or {p.name for p in source.glob('*.json')}!=expected):
        raise ValueError('Use only the training partition and the same roster study.')
    h = sha256()
    for key,j,r in sorted((key,j,r) for j,(key,r) in enumerate(rows) if j>=fields.FIRST):
        record = read(source/(key+'.json'))
        h.update(bytes.fromhex(fields.roster.digest(record)))
        control = read(reference/(key+'.json'))
        yield from variable_features(key,j,r,record,defs,meta['solo'],control)
    print('Variable pressure SHA-256',h.hexdigest(),flush=True)


def arrays(rows):
    names = None
    x,labels,weights,events,alt = [],[],[],[],[]
    for record,y,w,e,other in rows:
        names = names or list(record)
        if names!=list(record) or not 0<=y<=1 or w<=0:
            raise ValueError('Invalid endurance data.')
        x.append(list(record.values()))
        labels.append(y)
        weights.append(w)
        events.append(e)
        alt.append(other)
    values = np.asarray(x,dtype=np.float64)
    if not np.isfinite(values).all() or len(set(events))<2 or set(alt)!={False,True}:
        raise ValueError('Missing training groups or nonfinite features.')
    return names,values,np.asarray(labels),np.asarray(weights),np.asarray(events),np.asarray(alt)


def train(x,names,y,w):
    # Binomial deviance on aggregate counts. More dedicated debuffers can
    # increase the predicted risk or leave it unchanged, never reduce it.
    increases = {'empty','critical','exposure','distance_lost'}
    decreases = {'spare','skip','margin','full','adjusted','gap'}
    signs = [int(k in increases)-int(k in decreases) for k in names]
    params = dict(objective='cross_entropy',num_leaves=16,max_depth=6,learning_rate=.12,
                  min_data_in_leaf=40,feature_fraction=.92,lambda_l2=2.,bagging_fraction=.86,bagging_freq=2,
                  monotone_constraints=signs,deterministic=True,num_threads=3,force_col_wise=True,
                  seed=4678,max_bin=90,verbosity=-1)
    return lgb.train(params,lgb.Dataset(x,label=y,weight=w),num_boost_round=140)


def fit(names,x,y,w,events,alt):
    observed = x[:,names.index('empty')]
    counts = x[:,names.index('exposure')]
    estimate = np.zeros_like(y)
    errors = {}
    for event in sorted(set(events)):
        test = events==event
        model = train(x[~test],names,y[~test],w[~test])
        estimate[test] = model.predict(x[test],num_threads=3)
    if not np.isfinite(estimate).all() or np.any((estimate<0)|(estimate>1)):
        raise ValueError('Invalid exhaustion probabilities.')
    for name,mask in [('standard',~alt),('variable',alt)]:
        def mae(pred):
            return float(np.average(np.abs(pred[mask]-y[mask]),weights=w[mask]))
        errors[name] = round(mae(estimate),3)
        # The pooled estimate understates errors at high pressure on
        # variable-size fields. These are held-event predictions, grouped
        # before any exposure to the independent validation panels.
        by_count = []
        for k in range(5):
            group = mask & (counts==k)
            if np.sum(group)<100:
                by_count.append(errors[name])
            else:
                by_count.append(round(float(np.average(abs(estimate[group]-y[group]),weights=w[group])),3))
        errors[name+'_by_count'] = by_count
        print(name,'by count',by_count,flush=True)
        print(name,int(mask.sum()),'MAE solo vs field',round(mae(observed),5),round(mae(estimate),5),flush=True)
    model = train(x,names,y,w)
    features,trees = exporter.verified(model,names,x,raw_score=True)
    text = '"""Field exhaustion. Generated by fit-solo-endurance.py."""\n'
    text += '\nENDURANCE = {\n    "features": '+repr(features)+',\n    "trees": [\n'
    text += ''.join('        '+repr(tree)+',\n' for tree in trees)+'    ],\n}\n'
    text += '\nERROR = '+repr(errors)+'\n'
    return text.encode('utf8')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('study',type=Path)
    p.add_argument('--plan',type=Path,default=training.PLAN)
    p.add_argument('--models',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    args = p.parse_args()
    artifacts.stage(args.models)
    artifacts.load(args.models/'advisor_solo_field_model.py',advisor_solo_field_model)
    plan = read(args.plan)
    rows = chain(exchanges(args.root,args.study,plan),variable(args.study,plan))
    raw = fit(*arrays(rows))
    print(len(raw),'bytes',sha256(raw).hexdigest())
    args.output.write_bytes(raw)


if __name__=='__main__':
    main()
