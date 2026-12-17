"""Measure CM search changes on paired holdout fields. No live game or API access.

The standard panel matches the original transfer study. The discounts panel
uses different runners and synthetic pricing, ownership and teammate settings.
Budget is the exact price of the source inventory in both panels. Never choose
between purchases using a rematch outcome.
"""
import argparse
from collections import defaultdict
from copy import deepcopy
import csv
from importlib.util import module_from_spec, spec_from_file_location
from itertools import islice
from pathlib import Path
import random

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
spec = spec_from_file_location('pairing',ROOT/'scripts/validate-advisor-pairing.py')
pairing = module_from_spec(spec)
spec.loader.exec_module(pairing)
solo = pairing.solo
sample = solo.sample
from advisor_optimizer import optimize
from advisor_comparison import Comparison
from advisor_opponents import OpponentStudy
from advisor_partners import event_partners

# Per-event counts, search seed, rematch seed, archive name.
PANELS = {'standard': (solo.CASES,solo.SEARCH_SEED,solo.EVAL_SEED,'advisor-exchanges'),
          'discounts': (24,1924563,8349562,'advisor-exchanges-hints')}
DRAWS = solo.DRAWS
GOALS = ('runner','team')
METRICS = ('wins','squad','empty')
SHOP = ('case','style','sp','fast','learned','fixed','manual','locked','excluded','eligible')
STATS = ('training','perBuild','screened','swaps','pairs','feasible')
FIELDS = (*SHOP,'policy',*STATS,*(g+'_'+m for g in GOALS for m in (*METRICS,'pick')))


def reprice(k,source,course,refs,master):
    """Own up to two low tiers. Randomize hint by family and rarity."""
    rng = random.Random(PANELS['discounts'][1]*7+k)
    shop = deepcopy(source)
    career = master['career']
    offers = {c['id']:career['skills'][str(c['id'])] for c in shop['choices']}
    paid = sorted(c['id'] for c in shop['choices'] if not c['extra'])
    plain = [i for i in sorted(offers) if offers[i]['rarity']==1
             and any(offers[g]['group']==offers[i]['group'] for g in paid)]
    rng.shuffle(plain)
    early = []
    for i in sorted(plain,key=lambda x:x in paid):
        group = offers[i]['group']
        if (any(offers[g]['group']==group and offers[g]['order']>=offers[i]['order'] for g in paid)
                and all(offers[a]['group']!=group for a in early)):
            early.append(i)
        if len(early)==2:
            break
    if not early:
        raise ValueError(f'No purchasable lower tier for {k}.')
    shop['owned'].extend(early)
    shop['focal']['uma']['skills'].extend(dict(id=i,level=1) for i in early)
    paid = sorted(set(paid)-set(shop['owned']))
    fast = k//2%2==0
    hints = {}
    for i in sorted(offers):
        key = (offers[i]['group'],offers[i]['rarity'])
        # Draw once per offer, even if it shares an earlier discount.
        hints.setdefault(key,rng.choices(range(6),weights=(3,4,4,3,2,1))[0])
    tiers = sample.offered_tiers(career,set(shop['owned']),hints,fast,set(),set())
    choices = [dict(c,evo=None,extra=c['id'] not in paid) for c in tiers if c['id'] in offers]
    shop.update(fast=fast,budget=sum(c['price'] for c in choices if not c['extra']),choices=choices)
    shop = sample.configure(shop,{},career,master['skills'],refs.skill_data,
                            course,refs.course_data[str(course['courseId'])])
    by_id = {c['id']:c for c in shop['choices'] if not c['conflict']}
    if any(c['conflict']=='Unsupported' for c in shop['choices']):
        raise ValueError(f'Unsupported skill in {k}.')
    valid = sorted(i for i in paid if i in by_id)
    rng.shuffle(valid)
    rule = k%8
    locks = valid[:1] if rule in (0,3,4,7) else []
    alternatives = sorted(i for i in by_id if i not in paid
                          and all(by_id[t]['group']!=by_id[i]['group'] for t in locks))
    excluded = [rng.choice(alternatives)] if alternatives and rule in (0,1,6,7) else []
    manual = sorted(valid) if rule in (0,2,5,7) else []
    return shop,manual,locks,excluded


def entrants(stream,discounts,count):
    if not discounts:
        yield from islice(stream,count)
        return
    # Skip the entire development prefix. Reject repeated teammates too.
    seen = set()
    for _,team,_,_ in islice(stream,248):
        seen.update(sample.signature(team))
    for case,team,slot,shop in stream:
        sig = sample.signature(team)
        if seen.isdisjoint(sig):
            seen.update(sig)
            yield case,team,slot,shop
            count -= 1
            if not count:
                break


def controls():
    """Winners of the historical shared-ID draw panel, fixed before rematches."""
    groups = pairing.finalists()
    records = defaultdict(dict)
    with pairing.RANKING.open(encoding='utf8',newline='') as f:
        for r in csv.DictReader(f):
            records[int(r['case'])][r['order']] = r
    output = {}
    for k,group in groups.items():
        def pick(g):
            label = min('ABCD',key=lambda a:(-int(records[k][a][g]),int(group[a]['cost']),a))
            return solo.numbers(group[label]['purchase'])
        output[k] = {g:pick(g) for g in GOALS}
    return output


def search(ctx,shop,params,field,fixed,trades):
    rt,refs,master,templates = ctx
    p = deepcopy(params)
    runs = sample.Races(rt,refs,p,{},sample.metric,lambda:None,templates)
    try:
        if not runs.tier_draws:
            raise ValueError('Use a compact worker supporting matched tier checks.')
        runs.opponents = OpponentStudy(field,p,shop)
        _,panel,_,n = optimize(runs,deepcopy(shop),master['career'],master['skills'],p,
                              field['teams'],fixed,[],lambda *_:None,collect=Comparison,exchanges=trades)
        report = p['search']
        if (sum(runs.counts.values())!=solo.SEARCH or not report.get('sharedFinalists')
                or bool(report.get('finalistsOnly'))!=trades
                or report['training']+report['validation']!=solo.SEARCH):
            raise ValueError('Incompatible search mode or incomplete budget.')
        finalists = [r for r in panel.finish() if r['label'].startswith('Build ')]
        if len(finalists)!=4:
            raise ValueError('Expected four finalists.')
        choices = {}
        for g,key in zip(GOALS,('solo','team')):
            top = min(finalists,key=lambda r:(-r[key],r['cost'],r['label']))
            if set(p['locked'])-set(top['ids']) or set(p['excluded']).intersection(top['ids']):
                raise ValueError('Winner violates a purchase constraint.')
            choices[g] = top['ids']
        stats = dict(training=report['training'],perBuild=n,screened=report['screened'],
                     swaps=report.get('exchanges',0),pairs=report['pairs'],feasible=report['feasiblePairs'])
        return choices,stats,report['eligible']
    finally:
        runs.close()


def rows_for(data,picks,stats,outcomes):
    rows = []
    for policy,meta in stats.items():
        row = dict(data,policy=policy,**meta)
        for g in GOALS:
            key = (policy,g)
            row[g+'_pick'] = ' '.join(map(str,sorted(picks[key])))
            for name,index in zip(METRICS,(0,1,3)):
                row[g+'_'+name] = outcomes[key][index]
        rows.append(row)
    return rows


def run(args):
    discounts = args.panel=='discounts'
    count,seed,schedule,_ = PANELS[args.panel]
    reference = {} if discounts else controls()
    with solo.offline(sample,args.root,args.bundle) as (rt,refs,master):
        print('Worker',rt.expected_engine_sha256,flush=True)
        for event in solo.EVENTS:
            if not any(k//100==event for k in args.cases):
                continue
            path = args.root/'fields'/f'cm{event}.json'
            if event<18:
                path = args.withheld/('cm16-post.json' if event==16 else 'cm17.json')
            train,held,fresh,_ = sample.split(event,sample.read(path),args.root/'historical')
            course = sample.settings(event)
            fit = sample.Templates(refs,compact_only=True).load(train['teams'],course)
            test = sample.Templates(refs,compact_only=True).load(held['teams'],course)
            stream = sample.contestants(event,fresh,course,refs,master,False)
            for j,(_,team,slot,shop) in enumerate(entrants(stream,discounts,count),1):
                k = event*100+j
                if k not in args.cases:
                    continue
                ids,locks,excluded = [],[],[]
                if discounts:
                    shop,ids,locks,excluded = reprice(k,shop,course,refs,master)
                paid = sorted(c['id'] for c in shop['choices'] if not c['extra'])
                rebought = sample.evolution_plan(shop,paid,master['career'],master['skills'])[0]
                if (sorted(sample.ids(rebought))!=sorted(sample.ids(team[slot]))
                        or sum(c['price'] for c in shop['choices'] if c['id'] in paid)!=shop['budget']):
                    raise ValueError(f'Failed to re-create source inventory for {k}.')
                slots = (j-1)%3 if discounts else 2
                fixed = (team[:slot]+team[slot+1:])[:slots]
                params = dict(course=course,field=train['meta']['digest'],role='ace',mood=5,randomMood=False,
                              ids=ids,allies=[None]*slots+['']*(2-slots),event=f'cm{event}',stress=0,goal='solo',
                              seed=seed+k,budget=solo.SEARCH,searchMode='thorough',optimize=True,
                              locked=locks,excluded=excluded)
                data = dict(case=k,style=shop['focal']['strategy'],sp=shop['budget'],fast=int(shop['fast']),
                            learned=len(shop['owned'])-1,fixed=slots,manual=len(ids),locked=len(locks),excluded=len(excluded))
                picks,stats = {},{}
                if not discounts:
                    stats['shared'] = dict.fromkeys(STATS,'')
                    picks.update({('shared',g):p for g,p in reference[k].items()})
                for policy in ('tiers','trades'):
                    winners,stats[policy],eligible = search((rt,refs,master,fit),shop,params,train,fixed,policy=='trades')
                    if data.setdefault('eligible',eligible)!=eligible:
                        raise ValueError('Different shops across policies.')
                    picks.update({(policy,g):v for g,v in winners.items()})
                offers = {c['id']:c for c in shop['choices'] if not c['conflict']}
                focal,keys = solo.inventories(k,shop,picks,offers,master,None)
                allies = event_partners(held['teams'],shop,params,fixed,schedule+k)
                outcomes = solo.judge(k,(rt,refs,test),course,allies,held,focal,keys,schedule+k,DRAWS)
                print(k,{p:r[:2] for p,r in outcomes.items()},flush=True)
                yield from rows_for(data,picks,stats,outcomes)


def index(rows,panel,cases):
    required = {'tiers','trades'} if panel=='discounts' else {'shared','tiers','trades'}
    result = defaultdict(dict)
    reference = controls() if 'shared' in required else {}
    for raw in rows:
        r = {key:str(value) for key,value in raw.items()}
        k,policy = int(r['case']),r['policy']
        if k not in cases or policy not in required or policy in result[k]:
            raise ValueError(f'Unexpected policy or duplicate at {k}.')
        if any(any(prev[c]!=r[c] for c in SHOP) for prev in result[k].values()):
            raise ValueError(f'Mismatched shops at {k}.')
        if (not 1<=int(r['style'])<=4 or int(r['sp'])<=0 or int(r['eligible'])<1
                or int(r['fixed'])!=((k%100-1)%3 if panel=='discounts' else 2)
                or int(r['fast'])!=int(panel=='discounts' and k//2%2==0)
                or int(r['learned']) not in ((1,2) if panel=='discounts' else (0,))):
            raise ValueError(f'Bad shop data at {k}.')
        if policy=='shared':
            if any(r[c] for c in STATS):
                raise ValueError('Archived controls have no screening counts.')
        else:
            training,n,screened,swaps,pairs,feasible = (int(r[c]) for c in STATS)
            slots,remainder = divmod(solo.SEARCH-training,n)
            if (remainder or slots not in (4+(policy=='tiers'),5+(policy=='tiers'))
                    or min(n,screened,training)<1 or not 0<=pairs<=feasible
                    or not 0<=swaps<=min(screened,13 if policy=='trades' else 0)):
                raise ValueError(f'Invalid race allocation at {k}.')
        for g in GOALS:
            wins,team,empty = (int(r[g+'_'+m]) for m in METRICS)
            pick = solo.numbers(r[g+'_pick'])
            if (not 0<=wins<=team<=DRAWS or not 0<=empty<=DRAWS or not pick
                    or sorted(set(pick))!=pick or min(pick)<1):
                raise ValueError(f'Invalid result at {k}.')
            if policy=='shared' and sorted(reference[k][g])!=pick:
                raise ValueError(f'Different historical pick at {k}.')
            for prior in (*result[k].values(),r):
                for h in GOALS:
                    if (r[g+'_pick']==prior[h+'_pick']
                            and any(r[g+'_'+m]!=prior[h+'_'+m] for m in METRICS)):
                        raise ValueError(f'Identical purchases have different outcomes at {k}.')
        result[k][policy] = r
    if set(result)!=cases or any(set(v)!=required for v in result.values()):
        raise ValueError('Incomplete search panel.')
    return result


def summarize(result):
    keys = sorted(result)
    for policy in ('tiers','trades'):
        a = np.array([[int(result[k][policy][v]) for v in STATS] for k in keys])
        print(policy,len(a),'mean',dict(zip(STATS,np.round(a.mean(0),2).tolist())))
    def outcomes(policy):
        return np.array([[[int(result[k][policy][g+'_'+v]) for v in METRICS]
                          for g in GOALS] for k in keys])*100/DRAWS
    for policy in result[keys[0]]:
        print(policy,'Runner and Team picks, personal/team/exhaustion (%)',outcomes(policy).mean(0).round(4).tolist())
    for ref,next_ in (('shared','tiers'),('shared','trades'),('tiers','trades')):
        if ref not in result[keys[0]]:
            continue
        change = outcomes(next_)-outcomes(ref)
        rng = np.random.default_rng(121910)
        boot = np.zeros((20000,len(GOALS),len(METRICS)))
        changed = [sum(result[k][ref][g+'_pick']!=result[k][next_][g+'_pick'] for k in keys) for g in GOALS]
        print(ref,'to',next_,'different picks',changed)
        for event in solo.EVENTS:
            block = change[[k//100==event for k in keys]]
            if not len(block):
                continue
            boot += block[rng.integers(len(block),size=(len(boot),len(block)))].sum(1)
            print(' CM',event,'n',len(block),'target difference',np.diag(block.mean(0)).round(4).tolist())
        bounds = np.quantile(boot/len(change),[.025,.975],axis=0)
        print('Paired pp, mean / low / high',np.stack((change.mean(0),*bounds)).round(4).tolist())


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--panel',choices=PANELS,default='standard')
    for name in ('root','withheld','bundle','output','archive'):
        ap.add_argument('--'+name,type=Path)
    ap.add_argument('--cases',type=int,nargs='+',help='Reproduce selected panel IDs.')
    args = ap.parse_args()
    count,_,_,name = PANELS[args.panel]
    all_cases = {ev*100+i for ev in solo.EVENTS for i in range(1,count+1)}
    args.cases = set(args.cases or all_cases)
    if not args.cases or not args.cases<=all_cases:
        ap.error('Unknown case number for this panel.')
    if args.root and not args.withheld:
        ap.error('Supply --withheld for CM16 and CM17.')
    if args.output and (not args.root or args.output.exists()):
        ap.error('Supply a fresh --output path with --root.')
    rows = list(run(args)) if args.root else None
    if rows is not None:
        result = index(rows,args.panel,args.cases)
        if args.output:
            with args.output.open('x',encoding='utf8',newline='') as f:
                writer = csv.DictWriter(f,fieldnames=FIELDS,lineterminator='\n')
                writer.writeheader()
                writer.writerows(rows)
    if rows is None or args.archive:
        path = args.archive or ROOT/'docs'/(name+'.csv')
        with path.open(encoding='utf8',newline='') as f:
            archive = index(list(csv.DictReader(f)),args.panel,all_cases)
        subset = {k:archive[k] for k in args.cases}
        if rows is not None and result!=subset:
            raise ValueError('Replayed picks or outcomes differ from the archive.')
        result = subset
    summarize(result)


if __name__=='__main__':
    main()
