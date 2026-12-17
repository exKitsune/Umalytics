"""Check activation estimates on kits reserved from the field size fit.

The base model has seen these kits at nine runners. The size correction has
never seen them. Judge it on fresh lineups and seeds. Never use these trials
to train it or to choose a threshold. Compare against the same base model
using the same rank rules at the requested headcount.
"""
import argparse
from collections import Counter, defaultdict
from dataclasses import replace
from hashlib import sha256
import importlib.util
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('fields',HERE/'sample-solo-fields.py')
fields = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fields)
sample = fields.sample
from advisor_personalize import predict
from advisor_solo_context import SoloContext, can_draw, clamp, random_gold
from advisor_solo_density import adjust
from advisor_solo_pack import Pack, pressure_features, profile
import advisor_solo_pressure as pressure

# The first 180 were used to prototype the estimator. Hold back the next 260.
START = fields.START_VALIDATION
INTACT = (6,9,15,18)
SIZES = (2,3,4,6,8,9,13,15,17,18)


def conditions(row,j,n):
    # Keep all three runners on each rival team in the same order for
    # multiples of three. Vary teammate count for the other sizes.
    if n in INTACT:
        return 2,row['seed']+n*251601,8,8,False
    return min(n-2,j%3),row['seed']+n*47162369,10,6,True


def measure(args,meta,rows,plan):
    folder = args.study/'opportunities'
    if folder.resolve().is_relative_to(args.root.resolve()):
        raise ValueError('Keep checks outside of the training archive.')
    with fields.roster.offline(sample,args.root,args.bundle) as (rt,refs,master):
        if fields.roster.digest(master['skills'])!=meta['skills'] or fields.roster.digest(refs.course_data)!=meta['courses']:
            raise ValueError('Use the probe catalog.')
        stamp = manifest(meta,rows,sha256(rt.engine_path.read_bytes()).hexdigest())
        header = folder/'manifest.json'
        if header.is_file() and sample.read(header)!=stamp or not header.is_file() and any(folder.glob('*.json')):
            raise ValueError('Use a fresh folder when changing the worker or inputs.')
        sample.write(header,stamp)
        pool = fields.WorkerPool()
        worker = replace(rt,worker_protocol='json',retain_binary_frames=False,worker_pool=pool,decode_frames=False)
        try:
            groups = fields.roster.collect_teams(args.root,plan)
            for j,(key,row) in enumerate(rows[START:fields.FIRST],START):
                path = folder/f'{key}.json'
                if path.is_file():
                    continue
                panels = []
                for n in SIZES:
                    ally,seed,count,draws,shuffle = conditions(row,j,n)
                    panel = fields.simulate(worker,refs,pool,groups[row['event']],row,n,'mixed',ally,seed,
                                            panels=count,draws=draws,shuffle=shuffle)
                    panels.append(panel)
                sample.write(path,dict(key=key,j=j,seed=row['seed'],rows=panels))
                if j%10==0:
                    print('Verified',j-START+1,flush=True)
        finally:
            pool.close()


def manifest(meta,rows,engine):
    header = fields.manifest(meta,rows,engine)
    return dict(version=1,roster=header['roster'],catalog=header['catalog'],engine=engine,
                start=START,end=fields.FIRST,sizes=list(SIZES),intact=list(INTACT))


def observed(meta,rows,folder):
    header = sample.read(folder/'manifest.json')
    if manifest(meta,rows,header['engine'])!=header:
        raise ValueError('Mismatched holdout or field size protocol.')
    for j,(key,row) in enumerate(rows[START:fields.FIRST],START):
        doc = sample.read(folder/f'{key}.json')
        if (doc['key']!=key or doc['j']!=j or doc['seed']!=row['seed'] or len(doc['rows'])!=len(SIZES)):
            raise ValueError(f'Incomplete probe for {key}.')
        for panel,n in zip(doc['rows'],SIZES):
            ally,_,count,draws,_ = conditions(row,j,n)
            fields.check_panel(panel,key,row,n,'mixed',ally,count,draws)
            yield row,panel


def opportunities(row,panel,defs,aptitudes,draws):
    course = row['course']
    runner = row['runner']
    catalog = defs['skills']
    n = panel['n']
    ctx = SoloContext(catalog,defs['courses'][str(course['courseId'])],course,runner,0,n)
    pack = Pack(ctx,aptitudes,'mixed',None,panel['ally'])
    ids = sample.ids(runner)
    forced = any(random_gold(catalog[str(i)]) for i in ids)
    for i in ids:
        if (not ctx.effect(i)['available'] or not ctx.describe(i)['traffic'] or ctx.effect(i)['triggers']
                or forced and can_draw(catalog[str(i)]) or pack.rule(i) is not None):
            continue
        y = panel['active'].get(str(i),0)/panel['draws']
        isolated = row['solo'].get(str(i),0)/draws
        for which,mix in (('Auto',pack.mix),('Known proportions',tuple(panel['mix']))):
            f = pressure_features(ctx,i,isolated,mix,True,pack.slots,mix)
            base = clamp(predict(pressure.PRESSURE,f))
            new = adjust(f,profile(ctx,i),base,n,pack.allies)
            if which=='Auto' and abs(pack.project(i,isolated,'mixed')-new)>1e-9:
                raise ValueError('Audit does not match the current client.')
            yield which,y,base,new


def report(meta,defs,rows,folder):
    aptitudes = sample.read(HERE.parent/'src/data/grandmasters.json')['localCatalog']['aptitudes']
    stats = defaultdict(Counter)
    trials = 0
    for row,panel in observed(meta,rows,folder):
        n = panel['n']
        trials += panel['draws']
        for which,y,base,new in opportunities(row,panel,defs,aptitudes,meta['solo']):
            for size in ([n,'outside 9'] if n!=9 else [n]):
                c = stats[which,size]
                c['count'] += 1
                for label,p in [('before',base),('after',new)]:
                    if not 0<=p<=1:
                        raise ValueError('Invalid activation probability.')
                    c[label] += (p-y)**2
                    c[label+'abs'] += abs(p-y)
                    c[label+'bias'] += p-y
    print('Full races',trials,'kits',fields.FIRST-START)
    for which in ('Auto','Known proportions'):
        for n in (*SIZES,'outside 9'):
            c = stats[which,n]
            values = []
            for name in ('before','after'):
                count = c['count']
                values.append([round(100*x,3) for x in (math.sqrt(c[name]/count),
                                                        c[name+'abs']/count,c[name+'bias']/count)])
            print(which,n,c['count'],'RMSE/MAE/bias',*values)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('study',type=Path)
    p.add_argument('--plan',type=Path,default=fields.training.PLAN)
    p.add_argument('--bundle',type=Path)
    p.add_argument('--models',type=Path)
    p.add_argument('--measured',action='store_true',help='Read existing observations without running any races.')
    args = p.parse_args()
    plan = sample.read(args.plan)
    meta,defs,rows = fields.samples(args.study/'kits',plan)
    if not args.measured:
        measure(args,meta,rows,plan)
    with fields.training.script('solo-artifacts').candidate(args.models) as key:
        print('Search',key)
        report(meta,defs,rows,args.study/'opportunities')
