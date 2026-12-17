"""Matched rematches with zero to four debuffers in the two rival teams.

Each build comes from the sealed exchange panel. Choose contrasting builds
using their single-runner measurements, never the rematch results. Reuse
the same seeds, allies, and opposing trios where the role counts allow it.
"""
import argparse
import importlib.util
from pathlib import Path
import random

import numpy as np

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('swaps',HERE/'sample-solo-swaps.py')
swaps = importlib.util.module_from_spec(spec)
spec.loader.exec_module(swaps)
training, sample, read = swaps.training, swaps.sample, swaps.read
from advisor_plans import planner


DECKS = ((0,0),(0,1),(0,2),(1,2),(2,2))
PANEL = 192
COUNT = 16


def contrast(roll):
    """Keep all anchors, fast, slow, and fragile examples. Spread the rest out."""
    rows = roll['rows']
    ids = [set(r['inv']) for r in rows]
    ms = [r['metrics'] for r in rows]
    starts = [j for j,r in enumerate(rows) if r['swap'] is None]
    for dim,scale in [('mean',1),('fast',1),('slow',1),('critical',-1),('margin',-1),('margin',1),('spare',-1)]:
        starts.append(min(range(len(ms)),key=lambda i:scale*ms[i].get(dim,ms[i]['health'].get(dim))))
    keep = list(dict.fromkeys(starts))
    def point(m):
        h = m['health']
        return [h['full'],h['spare'],h['vulnerable'],h['critical'],
                min(9.,max(-7.,h['margin']))/5,m['empty'],m['mean'],m['fast']]
    points = np.asarray([point(m) for m in ms])
    delta = ((points[:,None]-points[None,:])**2).sum(2)
    delta += .016*np.array([[len(a^b) for a in ids] for b in ids])
    while len(keep)<COUNT:
        keep.append(int(delta[:,keep].min(1).argmax()))
    if len(set(keep))!=COUNT:
        raise ValueError('Expected distinct purchases on each endurance panel.')
    return keep


def groups(teams):
    rivals = [[t for t in teams if sum(bool(p.get('debuffer')) for p in t)==c] for c in range(3)]
    if min(map(len,rivals))<2:
        raise ValueError('Need at least two intact teams at each pressure level.')
    return rivals


def draws(teams,seed,n,mates,levels):
    rng = random.Random(seed)
    decks = [sample.TeamDeck(ts,seed+303+idx) for idx,ts in enumerate(teams)]
    for _ in range(n):
        pairs = [d.take(2) for d in decks]
        draw = rng.randrange(1,2**31-1)
        for a,b in levels:
            yield mates+pairs[a][0]+pairs[b][1],draw,None


def rematch(ctx,course,teams,mates,runners,seed,n=PANEL,levels=DECKS):
    rt,refs,templates = ctx
    params = dict(course=course,field=None,goal='solo',allies=[None,None],stress=0,role='ace',mood=5,
                  randomMood=False,optimize=False,seed=seed,raceCount=max(5500,n*len(runners)*len(levels)))
    sim = sample.Races(rt,refs,params,{},sample.metric,lambda:None,templates)
    try:
        if not sim.fast:
            raise ValueError('Use the pinned advisor worker for competition rematches.')
        tasks = [(runner,*draw) for draw in draws(teams,seed,n,mates,levels) for runner in runners]
        rows = []
        for won,place,_,tired,_,detail,_ in sim.resolve(sim.submit(tasks),0,final=True):
            rows.append((place==0,won,place,detail['seconds'],tired,detail['spurt'],detail['ally']))
        if sum(sim.counts.values())!=len(tasks):
            raise ValueError('Incomplete field results.')
        z = np.asarray(rows).reshape(n,len(levels),len(runners),7)
        times = np.sort(z[:,:,:,3],0)
        return np.concatenate([z.mean(0),times[:n//10].mean(0)[...,None],times[-(n//10):].mean(0)[...,None]],2)
    finally:
        sim.close()


def metadata(roll,index,counts):
    seed = 825300+roll['case']+index*1300
    return dict(course=roll['course'],keep=contrast(roll),case=roll['case'],seed=seed,seal=roll['seal'],engine=roll['engine'],
                source=swaps.fingerprint(roll),n=PANEL,decks=[list(k) for k in DECKS],counts=counts)


def validate(record,roll,index):
    counts = record['counts']
    if (len(counts)!=3 or any(type(n)!=int or n<2 for n in counts)
            or any(record.get(k)!=v for k,v in metadata(roll,index,counts).items())):
        raise ValueError(f'Unexpected lineup or different source in {roll["case"]}.')
    y = np.asarray(record['outcomes'])
    if (y.shape!=(len(DECKS),COUNT,9) or not np.isfinite(y).all()
            or (y[:,:,0]>y[:,:,1]).any() or (y[:,:,0]<0).any() or (y[:,:,1]>1).any()
            or (y[:,:,4]<0).any() or (y[:,:,4]>1).any() or (y[:,:,3]<=0).any()
            or abs(y[:,:,[0,1,4]]*PANEL-np.rint(y[:,:,[0,1,4]]*PANEL)).max()>1e-7):
        raise ValueError(f'Incomplete or invalid rematches for {roll["case"]}.')
    return y


def collect(args):
    plan = read(args.plan)
    events = args.events or sorted(map(int,plan['corpora']))
    with swaps.builds.offline(sample,args.root,args.bundle) as (rt,refs,master):
        for event in events:
            if str(event) not in plan['corpora'] or event in plan['withheld']:
                raise ValueError('Use only training events.')
            seal = plan['corpora'][str(event)]
            manifest = training.verify_event(args.root,event,seal)
            catalog = read(args.root/f'datasets/cm{event}/truth.json')
            data = read(args.root/f'fields/cm{event}.json')
            if data['meta']['digest']!=manifest['field']:
                raise ValueError('Field snapshot changed.')
            train = sample.split(event,data,args.root/'historical')[0]['teams']
            del data
            rivals = groups(train)
            counts = list(map(len,rivals))
            lib = sample.Templates(refs,compact_only=True).load(train,manifest['course'])
            for j,case in enumerate(training.cases(event,manifest['aces']),1):
                if not args.first<=j<=args.last:
                    continue
                probe = read(args.root/f'probes/{case}.json')
                for index,tag in enumerate(('core','away')):
                    dst = args.study/'resilience'/tag/f'{case}.json'
                    roll = read(args.study/'switches'/tag/f'{case}.json')
                    if (roll['case']!=case or roll['tag']!=tag or roll['engine']!=rt.expected_engine_sha256
                            or roll['seal']!=seal):
                        raise ValueError('Use the original checkout panel and worker.')
                    if dst.is_file():
                        old = read(dst)
                        validate(old,roll,index)
                        if old['counts']!=counts:
                            raise ValueError('Training teams changed.')
                        continue
                    info = metadata(roll,index,counts)
                    if index:
                        raw = read(args.study/'courses'/f'{case}.json')
                        shop = swaps.builds.alternate_shop(probe,case,raw,refs,master,catalog)
                    else:
                        shop = sample.shop_for(case,probe['runner'],probe['course'],refs,master)
                    buy = planner(shop,master['career'],master['skills']).checkout
                    runners = [buy(roll['rows'][i]['ids'])[0] for i in info['keep']]
                    if any(sample.ids(r)!=roll['rows'][i]['inv'] for r,i in zip(runners,info['keep'])):
                        raise ValueError('Purchased inventory changed.')
                    y = rematch((rt,refs,lib),roll['course'],rivals,probe['mates'],runners,info['seed'])
                    sample.write(dst,dict(info,outcomes=y.tolist()))
                    if j==1 or j%4==0:
                        print(case,tag,flush=True)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('study',type=Path)
    p.add_argument('--plan',type=Path,default=training.PLAN)
    p.add_argument('--bundle',type=Path,help='Pinned reference worker for the exchange panels')
    p.add_argument('--events',type=int,nargs='+')
    p.add_argument('--first',type=int,default=1)
    p.add_argument('--last',type=int,default=10**6)
    args = p.parse_args()
    if any((args.study/'resilience').resolve().is_relative_to(k.resolve()) for k in (args.root,HERE.parent/'desktop')):
        p.error('Keep measurements separate from the source archive and application.')
    collect(args)
