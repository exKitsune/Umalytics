"""Learn how traffic changes trigger counts, conditional on the checkout.

Use frozen whole inventories. All co-purchases and actual solo activations
are visible. Other runners' inventories and field activations are labels only.
"""
import argparse
from collections import Counter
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
sample = training.sample
roster = training.script('sample-solo-roster')
read = sample.read
from advisor_solo_context import SoloContext, random_gold
from advisor_solo_links import PHASES, features, dependencies


def observations(root,folder,plan,alternate):
    events = sorted(map(int,plan['corpora']))
    if not events or set(events)&set(plan['withheld']):
        raise ValueError('Expected training events only.')
    banned = {sample.settings(e)['courseId'] for e in events+plan['withheld']}
    seal = sha256()
    for e in events:
        key = plan['corpora'][str(e)]
        manifest = training.verify_event(root,e,key)
        source = root/'datasets'/f'cm{e}'
        catalog = read(source/'truth.json')
        tracks = read(source/'courses.json')
        for case in training.cases(e,manifest['aces']):
            probe = read(root/'probes'/f'{case}.json')
            sets = read(folder/'development'/f'{case}.json')
            doc = read(folder/'packs'/f'{case}.json')
            seal.update(bytes.fromhex(roster.digest(doc)))
            seal.update(bytes.fromhex(roster.digest(sets)))
            course = sets.get('course',probe['course'])
            if (doc['case']!=case or doc['seal']!=key or sets['case']!=case
                    or alternate and (course['courseId'] in banned or doc['course']!=course)
                    or not alternate and course!=probe['course']):
                raise ValueError('Incorrect course or training inventory.')
            ctx = SoloContext(catalog,tracks[str(course['courseId'])],course,probe['runner'])
            ctx.apply_course(5)
            for j,r in enumerate(sets['selected']):
                row = sets['rows'][r]
                if any(random_gold(catalog[str(i)]) for i in row['inv']):
                    continue
                solo = {int(i):n/128 for i,n in row['active'].items()}
                for shape in ('front','late'):
                    block = doc[shape]
                    if block['count']!=256 or block['selected']!=sets['selected']:
                        raise ValueError('Inconsistent pack study.')
                    yield (ctx,row['inv'],solo,tuple(block['mix']),e,shape,
                          {int(i):n/256 for i,n in block['active'][j].items()},case)
    print('Complete study SHA-256',seal.hexdigest(),flush=True)


def kits(folder,plan):
    # Collapse the per-skill iterator into one entry per measured inventory.
    from itertools import groupby
    for (_,key,shape),group in groupby(roster.panels(folder,plan),key=lambda r:r[5:]):
        rows = list(group)
        ctx,_,_,_,mix,event,_,_ = rows[0]
        ids = [r[1] for r in rows]
        if any(random_gold(ctx.metadata[str(i)]) for i in ids):
            continue
        yield ctx,ids,{r[1]:r[2] for r in rows},mix,event,shape,{r[1]:r[3] for r in rows},key


def dataset(root,folder,transfer,panel,plan):
    sources = [observations(root,folder,plan,False)]
    if transfer:
        sources.append(observations(root,transfer,plan,True))
    if panel:
        sources.append(kits(panel,plan))
    inputs,outputs,events,parts,tags,groups = [],[],[],[],[],[]
    names = None
    for segment,source in enumerate(sources):
        for ctx,inv,solo,mix,event,shape,active,runner in source:
            for link in dependencies(ctx,inv):
                target = link['target']
                if link['phase'] not in PHASES or link.get('boost') or not ctx.effect(target)['available']:
                    continue
                row = features(ctx,link,solo,mix)
                names = names or list(row)
                if list(row)!=names or len(mix)!=4 or min(mix)<0 or abs(sum(mix)-1)>1e-6:
                    raise ValueError('Invalid prerequisites or profile.')
                inputs.append(list(row.values()))
                outputs.append(active.get(target,0.))
                events.append(event)
                parts.append(segment)
                tags.append(link['phase'])
                groups.append((segment,runner,target,shape))
        print(segment,len(inputs),'cumulative chain measurements',flush=True)
    count = Counter(groups)
    weights = np.array([1/count[k]**.52 for k in groups])
    weights /= weights.mean()
    return (np.asarray(inputs,np.float32),np.asarray(outputs),np.asarray(events),np.asarray(parts),
            np.array(tags),names,weights)


def fit(x,y,weight):
    cfg = dict(objective='regression',learning_rate=.085,num_leaves=11,max_depth=6,lambda_l2=1.6,
               min_data_in_leaf=24,feature_fraction=.91,seed=87502,bagging_fraction=.90,bagging_freq=2,
               num_threads=4,deterministic=True,force_col_wise=True,max_bin=79,verbosity=-1)
    if not np.isfinite(x).all() or not np.isfinite(y).all() or min(y)<0 or max(y)>1:
        raise ValueError('Invalid chain measurement.')
    return lgb.train(cfg,lgb.Dataset(x,label=y,weight=weight),num_boost_round=120)


def export(x,y,folds,parts,tags,names,weights):
    observed = x[:,names.index('own')]
    result = np.zeros_like(y)
    for e in sorted(set(folds)):
        pick = folds==e
        result[pick] = np.clip(fit(x[~pick],y[~pick],weights[~pick]).predict(x[pick],num_threads=4),0,1)
    def report(name,mask):
        def error(z):
            return round(float(np.mean((z[mask]-y[mask])**2)**.5),5)
        avg = round(float(np.mean(abs(result[mask]-y[mask]))),3)
        print(name,int(mask.sum()),'solo and estimated RMSE',error(observed),error(result),'MAE',avg)
        return avg
    errors = {str(k):report(k,tags==k) for k in sorted(set(tags))}
    for k in sorted(set(parts)):
        report('Segment '+str(k),parts==k)
    report('All',folds==folds)
    columns,trees = codec.verified(fit(x,y,weights),names,x)
    text = '"""Traffic effects on activation chains. Generated by fit-solo-links.py."""\n'
    text += '\nCHAIN = {\n    "features": '+repr(columns)+',\n    "trees": [\n'
    text += ''.join('        '+repr(t)+',\n' for t in trees)+'    ],\n}\n'
    text += '\nERROR = '+repr(errors)+'\n'
    return text.encode('utf8')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('folder',type=Path)
    parser.add_argument('--transfer',type=Path)
    parser.add_argument('--roster',type=Path)
    parser.add_argument('--plan',type=Path,default=training.PLAN)
    dest = parser.add_mutually_exclusive_group(required=True)
    dest.add_argument('--check',action='store_true')
    dest.add_argument('--output',type=Path)
    args = parser.parse_args()
    raw = export(*dataset(args.root,args.folder,args.transfer,args.roster,read(args.plan)))
    print(len(raw),'bytes',sha256(raw).hexdigest())
    if args.check:
        if raw!=(HERE.parent/'desktop/advisor_solo_chain_model.py').read_bytes().replace(b'\r\n',b'\n'):
            raise SystemExit('Refit differs from installed chain model.')
    else:
        args.output.write_bytes(raw)
