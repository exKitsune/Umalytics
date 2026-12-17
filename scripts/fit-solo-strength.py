"""Estimate how a change of relative field strength moves an activation rate.

Fit *differences* on identical courses, rosters and seeds. Only an explicitly
chosen weaker or stronger field invokes this second estimate. An uncertain
field keeps the original mixed expectation. Validate on held course groups.
"""
import argparse
import importlib.util
from pathlib import Path

import lightgbm as lgb
import numpy as np


HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('training', HERE/'retrain-advisor.py')
training = importlib.util.module_from_spec(spec)
spec.loader.exec_module(training)
probe = training.script('sample-solo-strength')
artifacts = training.script('solo-artifacts')
codec = training.script('fit-advisor-purchases')
from advisor_solo_context import SoloContext, random_gold, can_draw, clamp
from advisor_solo_pack import Pack, profile, pressure_features
from advisor_personalize import predict
import advisor_solo_pressure


def samples(study,plan,reserve=False):
    folder = study/('strength-check' if reserve else 'strength')
    m = training.read(folder/'manifest.json')
    meta,defs,rows = probe.fields.samples(study/'kits',plan)
    start,stop = (0,probe.fields.FIRST) if reserve else (probe.fields.FIRST,len(rows))
    source = training.read(study/'strength-catalog.json')
    # Roster and strength workers may differ by tracing protocol. Keep the
    # catalog identical and seal the strength worker separately.
    if (len(m.get('engine',''))!=64 or any(i not in '0123456789abcdef' for i in m['engine'])
            or m!=dict(schema=1,events=meta['events'],engine=m['engine'],roster=probe.roster.digest(meta),
                catalog=probe.roster.digest(source),n=probe.DRAWS,start=start,stop=stop)
            or {path.stem for path in folder.glob('*.json')}!={key for key,_ in rows[start:stop]}|{'manifest'}):
        raise ValueError('Incomplete or mixed strength probes.')
    for j in range(start,stop):
        key,row = rows[j]
        data = training.read(folder/(key+'.json'))
        course = row['course']
        lineup = row['runner']
        skills = probe.sample.ids(lineup)
        if (data['j']!=j or data['seed']!=row['seed'] or data['key']!=key or len(data['mix'])!=4
                or min(data['mix'])<0 or abs(sum(data['mix'])-1.)>1e-6
                or len(data['active'])!=3 or any(int(i) not in skills or not 0<=n<=probe.DRAWS
                    for v in data['active'] for i,n in v.items())):
            raise ValueError('Invalid strength observation.')
        ctx = SoloContext(defs['skills'],defs['courses'][str(course['courseId'])],course,lineup)
        pack = Pack(ctx,{},'mixed')
        mix = tuple(data['mix'])
        random = any(random_gold(ctx.metadata[str(i)]) for i in skills)
        for i in skills:
            if (not ctx.effect(i)['available'] or not ctx.describe(i)['traffic'] or ctx.effect(i)['triggers']
                    or pack.rule(i) is not None or random and can_draw(ctx.metadata[str(i)])):
                continue
            feats = pressure_features(ctx,i,row['solo'].get(str(i),0)/meta['solo'],mix,True,pack.slots,mix)
            rate = clamp(predict(advisor_solo_pressure.PRESSURE,feats))
            rates = [v.get(str(i),0)/probe.DRAWS for v in data['active']]
            for direction in (-1,1):
                yield dict(feats,forecast=rate,strength=direction),rates[1+direction],rates[1],profile(ctx,i),course['courseId'],j


def dataset(study,plan,reserve=False):
    x,y,anchor,tags,courses,runners = [],[],[],[],[],[]
    names = None
    for f,actual,base,kind,course,j in samples(study,plan,reserve):
        names = names or list(f)
        if names!=list(f):
            raise ValueError('Feature names changed.')
        x.append(list(f.values()))
        y.append(actual)
        anchor.append(base)
        tags.append(kind)
        courses.append(course)
        runners.append(j)
    if not names:
        raise ValueError('Missing strength probes.')
    return np.asarray(x,np.float32),np.array(y),np.array(anchor),np.array(tags),np.array(courses),np.array(runners),names


def train(x,y,leaves=72,rounds=440,seed=9285):
    cfg = dict(objective='regression',learning_rate=.071,num_leaves=leaves,max_depth=8,
               min_data_in_leaf=24,lambda_l2=2.,feature_fraction=.86,bagging_fraction=.90,bagging_freq=2,
               seed=seed,deterministic=True,num_threads=4,max_bin=112,verbosity=-1,force_col_wise=True)
    return lgb.train(cfg,lgb.Dataset(x,label=y),num_boost_round=rounds)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('study',type=Path)
    p.add_argument('--plan',type=Path,default=training.PLAN)
    p.add_argument('--models',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    args = p.parse_args()
    plan = training.read(args.plan)
    for k,v in plan['corpora'].items():
        training.verify_event(args.root,int(k),v)
    artifacts.load(args.models/'advisor_solo_pressure.py',advisor_solo_pressure)
    x,y,base,kind,course,runner,names = dataset(args.study,plan)
    target = y-base
    estimates = np.zeros_like(y)
    fold = course%6
    for value in sorted(set(fold)):
        test = fold==value
        fitted = train(x[~test],target[~test])
        estimates[test] = fitted.predict(x[test],num_threads=4)
    print('Paired changes on held courses',len(y),'RMSE constant vs adjusted',
          np.sqrt(np.mean(target**2)),np.sqrt(np.mean((estimates-target)**2)),flush=True)
    learner = train(x,target)
    forest = training.script('solo-forest')
    model = forest.verify(learner,*codec.encode(learner,names),names,x)
    text = '"""Paired changes under weaker and stronger fields. Generated by fit-solo-strength.py."""\n'
    text += forest.export('STRENGTH',model)
    args.output.write_bytes(text.encode('utf8'))


if __name__=='__main__':
    main()
