"""Measure the precision of tier upgrades on fixed full-field CM draws.

Choose four priceable tier changes per shop, holding the rest of each
inventory fixed. Compare stable slots for every ID with a shared slot for
matching tiers. Only per-shop aggregates and the tested IDs leave the replay.
"""
import argparse
from collections import defaultdict
import csv
from itertools import islice
from pathlib import Path
import random

import numpy as np

from importlib.util import module_from_spec, spec_from_file_location

ROOT = Path(__file__).resolve().parents[1]
spec = spec_from_file_location('replay',ROOT/'scripts/replay-solo-advisor.py')
solo = module_from_spec(spec)
spec.loader.exec_module(solo)
sample = solo.sample
from advisor_plans import best_list, planner

CASES, FAMILIES, DRAWS = 16, 4, 1024
MEASURES = ('runner','team','empty','seconds','trigger')
STATS = ('change','variance','splitGap')
HEADER = ('case','pairs','draws','policy',*(s+'_'+m for s in STATS for m in MEASURES))
SCALE = np.array([100,100,100,1000,100])
REPORT = ROOT/'docs/advisor-tier-pairing.csv'


def purchases(k,shop,master):
    rng = random.Random(k+601120841)
    offers = {c['id']:c for c in shop['choices'] if not c.get('conflict')}
    groups = defaultdict(list)
    for i,c in offers.items():
        groups[c['group']].append(i)

    def rule(i):
        s = master['skills'][str(i)]
        return s['activateLot'],[(v.get('condition'),v.get('precondition')) for v in s['branches']]

    # These are ordinary tier upgrades. A single possible form can
    # already be an evolution, whose actual activation conditions differ.
    eligible = []
    for ids in groups.values():
        tiers = sorted(ids,key=lambda i:offers[i]['price'])
        if (len(tiers)>=2 and rule(tiers[0])==rule(tiers[-1])
                and all(list(offers[i]['forms'])==[i] for i in tiers)):
            eligible.append(tiers)
    rng.shuffle(eligible)
    pairs,entries = [],[]
    buy = planner(shop,master['career'],master['skills']).checkout
    for g in eligible:
        left = shop['budget']-max(offers[i]['price'] for i in g)
        others = [c for i,c in offers.items() if i not in g]
        values = {c['id']:.2+rng.random()*.12+int(not c.get('extra')) for c in others}
        fixed = best_list(others,left,values)
        pair = (g[0],g[-1])
        checkouts = [buy(tuple(sorted([i,*fixed])))[0] for i in pair]
        low,high = (set(sample.ids(r)) for r in checkouts)
        if low-high!={pair[0]} or high-low!={pair[1]}:
            continue
        pairs.append(pair)
        entries.extend(checkouts)
        if len(pairs)==FAMILIES:
            break
    if len(pairs)!=FAMILIES:
        raise ValueError(f'Missing tier changes at case {k}.')
    return entries,pairs


def measure(k,races,entries,pairs,mates,held):
    import json
    metadata = races.tier_metadata
    for policy in ('flat','tiers'):
        races.tier_metadata = None if policy=='flat' else metadata
        builds = races.matched(entries)
        slots = json.loads(builds[0]['_rolls'])
        grouped = [v for v in slots if isinstance(v,list)]
        if policy=='flat' and grouped or policy=='tiers' and any(
                not any(a in g and b in g for g in grouped) for a,b in pairs):
            raise ValueError(f'Different skill alignment at case {k}.')
        seed = races.params['seed']
        deck = sample.TeamDeck(held['teams'],seed^0x8EC)
        rng = random.Random(seed)
        tasks = [(p,*draw) for j in range(DRAWS)
                 for draw in [sample.draw_lineup(rng,deck,mates,[],(),j)] for p in builds]
        view = [(pos==0,won,empty,detail['seconds'],pairs[(i%len(builds))//2][i%2] in active)
                for i,(won,pos,active,empty,_,detail,_) in enumerate(races.batch(tasks))]
        data = np.array(view).reshape(DRAWS,FAMILIES,2,len(MEASURES))
        diff = data[:,:,1]-data[:,:,0]
        gap = abs(diff[:DRAWS//2].mean(0)-diff[DRAWS//2:].mean(0))
        yield record(k,pairs,policy,diff.mean(0),diff.var(0,ddof=1),gap)


def record(k,pairs,policy,*values):
    names = ' '.join(f'{a}/{b}' for a,b in pairs)
    return dict(zip(HEADER,(k,names,DRAWS,policy,*np.mean(values,axis=1).ravel()),strict=True))


def run(args):
    with solo.offline(sample,args.root,args.bundle) as (runtime,refs,master):
        print('Worker',runtime.expected_engine_sha256,flush=True)
        for event in solo.EVENTS:
            for k,shop,mates,course,held,templates in islice(solo.pool(args,event,refs,master),CASES):
                entries,pairs = purchases(k,shop,master)
                params = dict(course=course,role='ace',field=None,mood=5,randomMood=False,goal='solo',
                              raceCount=DRAWS*len(entries),allies=[None,None],stress=0,optimize=False,
                              seed=27419883+k)
                races = sample.Races(runtime,refs,params,{},sample.metric,lambda:None,templates,
                                     tier_metadata=master['skills'])
                try:
                    yield from measure(k,races,entries,pairs,mates,held)
                finally:
                    races.close()
                print('Checked',k,flush=True)


def summarize(rows):
    groups,stats = {},{}
    for row in rows:
        k = int(row['case'])
        key = k,row['policy']
        pairs = tuple(tuple(map(int,p.split('/'))) for p in row['pairs'].split())
        values = np.array([float(row[c]) for c in HEADER[4:]]).reshape(len(STATS),len(MEASURES))
        if (int(row['draws'])!=DRAWS or key in stats or len(pairs)!=FAMILIES
                or any(len(p)!=2 for p in pairs) or len({i for p in pairs for i in p})!=2*FAMILIES
                or groups.setdefault(k,pairs)!=pairs or not np.isfinite(values).all()
                or values[1:].min()<0 or abs(values[0,[0,1,2,4]]).max()>1
                or values[1,[0,1,2,4]].max()>1.01 or values[2,[0,1,2,4]].max()>2):
            raise ValueError(f'Invalid tier comparison at {key}.')
        stats[key] = values
    expected = [(ev*100+j,mode) for ev in solo.EVENTS for j in range(1,CASES+1) for mode in ('flat','tiers')]
    if set(stats)!=set(expected):
        raise ValueError('Missing or unknown cases.')
    z = np.stack([stats[key] for key in expected]).reshape(-1,2,len(STATS),len(MEASURES))
    print(len(groups),'shops,',len(groups)*FAMILIES,'upgrades,',len(set(p for g in groups.values() for p in g)),'distinct')
    print('Personal win, team win, exhaustion, time (ms), activation')
    avg = z.mean(0)
    print('Mean change (pp or ms)',(avg[:,0]*SCALE).round(4))
    print('Variance',avg[:,1].round(6))
    print('Half-panel gap (pp or ms)',(avg[:,2]*SCALE).round(4))
    rng = np.random.default_rng(7930511)
    boot = np.zeros((10000,*avg.shape))
    for block in np.split(z,len(solo.EVENTS)):
        boot += block[rng.integers(0,len(block),size=(len(boot),len(block)))].sum(1)
    boot /= len(z)
    for i,name in enumerate(('Rate shift (pp or ms)','Variance reduction (%)','Half-panel gap reduction (%)')):
        def compare(a,b):
            return (b-a)*SCALE if i==0 else 100*(1-b/a)
        result = compare(avg[0,i],avg[1,i])
        ci = np.quantile(compare(boot[:,0,i],boot[:,1,i]),[.025,.975],axis=0)
        print(name,result.round(4),ci.round(4))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('root','withheld','bundle','archive','output'):
        p.add_argument('--'+name,type=Path)
    args = p.parse_args()
    if args.root and (args.archive or not args.withheld):
        p.error('Use --root and --withheld together for fresh data, or --archive to audit a report.')
    if args.output and (not args.root or args.output.exists()):
        p.error('Specify an unused file for a new run.')
    if args.root:
        rows = list(run(args))
    else:
        with (args.archive or REPORT).open('r',encoding='utf8',newline='') as src:
            rows = list(csv.DictReader(src))
    summarize(rows)
    if args.output:
        with args.output.open('x',encoding='utf8',newline='') as f:
            out = csv.DictWriter(f,fieldnames=HEADER,lineterminator='\n')
            out.writeheader()
            out.writerows(rows)


if __name__=='__main__':
    main()
