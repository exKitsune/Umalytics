"""Compare CM finalist precision on the same opponents with two draw policies.

Keep the four historical finalists fixed. Opening the saved comparison in the
client must never select a new purchase to take advantage of these results.
Report one observation per runner. Relative precision is the change in the
sampling variance of a win-rate difference, averaged over its six comparisons.
"""
from argparse import ArgumentParser
from collections import defaultdict
from csv import DictReader,DictWriter
from itertools import combinations,islice
from pathlib import Path
import random
import importlib.util

import numpy as np


HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('replay',HERE/'replay-solo-advisor.py')
solo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(solo)
sample = solo.sample

CASES = 8
DRAWS = 2048
SEED = 63451511
REPORT = HERE.parent/'docs/advisor-pairing.csv'
RANKING = HERE.parent/'docs/advisor-pairing-ranking.csv'
RANK_COLUMNS = ('case','order','draws','runner','team','earlyRunner','earlyTeam')
COLS = ('case','schedule','draws','runner','team','exhausted','varRunner','varTeam','varExhausted',
        'halfRunner','halfTeam','halfExhausted')


def finalists():
    panels = defaultdict(dict)
    with (HERE.parent/'docs/advisor-transfer-ranking.csv').open('r',encoding='utf8',newline='') as f:
        for row in DictReader(f):
            k = int(row['case'])
            if row['order'] in panels[k] or row['variant']!='final':
                raise ValueError('Duplicate or unknown comparison.')
            panels[k][row['order']] = row
    return panels


def compare(k,ctx,course,mates,held,group):
    rt,refs,templates = ctx
    params = dict(course=course,role='ace',field=None,mood=5,randomMood=False,
                  goal='solo',allies=[None,None],stress=0,optimize=False,
                  seed=SEED+k,raceCount=DRAWS*len(group))
    races = sample.Races(rt,refs,params,{},sample.metric,lambda:None,templates)
    try:
        aligned = races.matched(group)
        if not all('_rolls' in q for q in aligned):
            raise ValueError('Use a worker with compact CM draw schedules.')
        deck = sample.TeamDeck(held['teams'],params['seed']+17)
        rng = random.Random(params['seed'])
        tasks = [(p,*draw) for j in range(DRAWS)
                 for draw in [sample.draw_lineup(rng,deck,mates,[],(),j)]
                 for p in group+aligned]
        result = [(place==0,won,empty) for won,place,_,empty,*_ in races.batch(tasks)]
        if len(result)!=len(tasks) or sum(races.counts.values())!=len(tasks):
            raise ValueError(f'Missing draws at case {k}.')
        return np.asarray(result,dtype=float).reshape(DRAWS,2,len(group),3)
    finally:
        races.close()


def stats(k,results):
    """Within-runner sample variances, without treating pairs as independent."""
    for i,name in enumerate(('ordinary','aligned')):
        z = results[:,i]
        total = np.sum(z,axis=(0,1))
        d = np.stack([z[:,a]-z[:,b] for a,b in combinations(range(4),2)])
        spread = np.var(d,axis=1,ddof=1).mean(axis=0)
        err = np.abs(d[:,:DRAWS//2].mean(1)-d[:,DRAWS//2:].mean(1)).mean(0)
        yield dict(zip(COLS,(k,name,DRAWS,*map(int,total),*spread,*err),strict=True))


def run(args):
    panels = finalists()
    rows = []
    with solo.offline(sample,args.root,args.bundle) as (worker,refs,master):
        print('Worker',worker.expected_engine_sha256,flush=True)
        for event in solo.EVENTS:
            for k,shop,mates,course,held,templates in islice(solo.pool(args,event,refs,master),CASES):
                if set(panels[k])!=set('ABCD'):
                    raise ValueError(f'Missing fixed finalists at {k}.')
                picks = {key:solo.numbers(row['purchase']) for key,row in panels[k].items()}
                offers = {c['id']:c for c in shop['choices'] if not c.get('conflict')}
                focal,keys = solo.inventories(k,shop,picks,offers,master,None)
                if len(focal)!=4 or any(list(keys[label])!=solo.numbers(row['raceSkills'])
                                        for label,row in panels[k].items()):
                    raise ValueError(f'Different skill list at {k}.')
                inventories = [focal[keys[key]] for key in 'ABCD']
                rows.extend(stats(k,compare(k,(worker,refs,templates),course,mates,held,inventories)))
                print('Checked',k,flush=True)
    return rows


def summarize(rows):
    by_case = {}
    for row in rows:
        key = int(row['case']),row['schedule']
        values = np.array([float(row[t]) for t in COLS[3:]])
        if (key in by_case or int(row['draws'])!=DRAWS or not np.isfinite(values).all() or
                np.any(values<0) or max(values[:3])>DRAWS*4 or values[0]>values[1] or
                max(values[3:6])>1.01 or max(values[6:])>2):
            raise ValueError('Invalid pairing record.')
        values[:3] /= 4*DRAWS
        by_case[key] = values
    expected = [(100*cm+j,s) for cm in solo.EVENTS for j in range(1,CASES+1) for s in ('ordinary','aligned')]
    if set(by_case)!=set(expected):
        raise ValueError('Missing or unknown cases.')
    z = np.stack([by_case[k] for k in expected]).reshape(-1,2,9)
    raw,aligned = z.mean(0)
    print('Personal, team, exhaustion')
    print('Ordinary rates (%), variance, half-panel gap (pp)',(100*raw[:3]).round(4),raw[3:6].round(6),(100*raw[6:]).round(4))
    print('Aligned rates (%), variance, half-panel gap (pp)',(100*aligned[:3]).round(4),aligned[3:6].round(6),(100*aligned[6:]).round(4))
    print('Cases with smaller variance',np.sum(z[:,1,3:6]<z[:,0,3:6],axis=0),'of',len(z))
    rng = np.random.default_rng(7136152)
    boot = np.zeros((20000,2,9))
    for block in np.split(z,len(solo.EVENTS)):
        boot += block[rng.integers(0,CASES,size=(len(boot),CASES))].sum(1)
    boot /= len(z)
    delta = 100*(boot[:,1,:3]-boot[:,0,:3])
    print('Mean shift (pp)',(100*(aligned[:3]-raw[:3])).round(4),np.quantile(delta,[.025,.975],axis=0).round(4))
    ratio = 1-boot[:,1,3:6]/boot[:,0,3:6]
    print('Variance reduction (%)',(100*(1-aligned[3:6]/raw[3:6])).round(2),
          np.quantile(100*ratio,[.025,.975],axis=0).round(2))


def selection_panel(k,ctx,mates,course,train,panel,options):
    """Repeat only the independent final round of each archived search.

    Each A–D purchase was fixed by the original smaller training heats.
    The original seed fixes the partition, both opponent panels and gates.
    Retain the empty control in the draw union as the client does.
    """
    from advisor_sampling import TeamDeck, CM_PILOT_BUDGET, cm_panel_size, ace_screen_size, partition
    rt,refs,templates = ctx
    seed = solo.SEARCH_SEED+k
    n = int(panel['A']['n'])
    if {int(r['n']) for r in panel.values()}!={n} or set(panel)!=set('ABCD'):
        raise ValueError('Missing finalist results.')
    teams = train['teams']
    wide = len(teams)>6000
    screen = ace_screen_size(solo.SEARCH)
    reserved = cm_panel_size(len(teams),solo.SEARCH,CM_PILOT_BUDGET,5,screen=screen) if wide else 0
    _,left,right = partition(teams,seed,wide=wide,holdout=reserved)
    decks = [TeamDeck(group,seed^salt) for group,salt in ((left,0xCAFE),(right,0xBEEF))]
    rng = random.Random(seed^0xADE1)
    params = dict(course=course,field=train['meta']['digest'],role='ace',mood=5,randomMood=False,
                  goal='solo',allies=[None,None],stress=0,optimize=True,event=f'cm{k//100}',seed=seed,
                  budget=solo.SEARCH,searchMode='thorough',ids=[],locked=[],excluded=[])
    races = sample.Races(rt,refs,params,{},sample.metric,lambda:None,templates)
    try:
        aligned = races.matched(options)[1:]
        if not all('_rolls' in q for q in aligned):
            raise ValueError('Use a worker with compact CM draw schedules.')
        # Confirm the original numbers without alignment on the first
        # runner of every event before processing the other 47 runners.
        check = k%100==1
        jobs = aligned+options[1:] if check else aligned
        tasks = [(runner,*draw) for j in range(n)
                 for draw in [sample.draw_lineup(rng,decks[int(j>=n//2)],mates,[],(),j)]
                 for runner in jobs]
        values = [(place==0,won) for won,place,*_ in races.batch(tasks)]
        if len(values)!=len(tasks) or sum(races.counts.values())!=len(tasks):
            raise ValueError(f'Missing validation starts at case {k}.')
        z = np.asarray(values,dtype=int).reshape(n,len(jobs),2)
        total = z.sum(0)
        if check:
            expected = [[int(panel[a][m]) for m in ('personal','team')] for a in 'ABCD']
            if not np.array_equal(expected,total[4:]):
                raise ValueError(f'Finalist opponents changed at case {k}.')
        early = z[:n//2,:4].sum(0)
        return [dict(zip(RANK_COLUMNS,(k,label,n,*total[j],*early[j]),strict=True))
                for j,label in enumerate('ABCD')]
    finally:
        races.close()


def ranking(args):
    panels = finalists()
    rows = []
    with solo.offline(sample,args.root,args.bundle) as (worker,refs,master):
        print('Worker',worker.expected_engine_sha256,flush=True)
        for event in solo.EVENTS:
            path = args.root/f'fields/cm{event}.json'
            if event in (16,17):
                path = args.withheld/('cm16-post.json' if event==16 else 'cm17.json')
            data = sample.read(path)
            course = sample.settings(event)
            if data['meta']['courseId']!=course['courseId']:
                raise ValueError(f'Changed course at CM{event}.')
            train,_,fresh,_ = sample.split(event,data,args.root/'historical')
            templates = sample.Templates(refs,compact_only=True).load(train['teams'],course)
            entrants = sample.contestants(event,fresh,course,refs,master,False)
            for k,team,slot,shop in islice(entrants,solo.CASES):
                picks = {key:solo.numbers(r['purchase']) for key,r in panels[k].items()}
                offers = {c['id']:c for c in shop['choices'] if not c.get('conflict')}
                focal,keys = solo.inventories(k,shop,picks,offers,master,None)
                if len(focal)!=4 or any(list(keys[label])!=solo.numbers(r['raceSkills'])
                                        for label,r in panels[k].items()):
                    raise ValueError(f'Changed finalists at {k}.')
                keep = sample.evolution_plan(shop,[],master['career'],master['skills'])[0]
                group = [keep]+[focal[keys[key]] for key in 'ABCD']
                mates = team[:slot]+team[slot+1:]
                rows.extend(selection_panel(k,(worker,refs,templates),mates,course,train,panels[k],group))
                print('Replayed',k,flush=True)
    return rows


def summarize_ranking(rows):
    """Select by observed wins. Evaluate on the pre-existing 8,192-race rematches.

    The second column is a team selection experiment on these same Runner
    finalists. It does not measure a complete Team optimization.
    """
    panels = finalists()
    index = {}
    expected = {event*100+i for event in solo.EVENTS for i in range(1,solo.CASES+1)}
    if set(panels)!=expected or any(set(g)!=set('ABCD') for g in panels.values()):
        raise ValueError('Missing original finalists.')
    for r in rows:
        k,label = int(r['case']),r['order']
        key = k,label
        if key in index or k not in panels or label not in panels[k]:
            raise ValueError('Duplicate or unknown selection.')
        n = int(r['draws'])
        total = np.array([int(r[t]) for t in RANK_COLUMNS[3:5]])
        early = np.array([int(r[t]) for t in RANK_COLUMNS[5:]])
        half = n//2
        if (n<2 or n!=int(panels[k][label]['n']) or not 0<=early[0]<=early[1]<=half
                or not 0<=total[0]-early[0]<=total[1]-early[1]<=n-half):
            raise ValueError('Invalid finalist comparison.')
        index[key] = total
    if len(index)!=4*len(expected):
        raise ValueError('Incomplete selection study.')
    comparisons,changes,observed = [],[],[]
    for k in sorted(expected):
        g = panels[k]
        n = int(g['A']['n'])
        costs = [int(g[a]['cost']) for a in 'ABCD']
        def matrix(names):
            return np.array([[int(g[a][b]) for b in names] for a in 'ABCD'])
        ordinary = matrix(('personal','team'))/n
        aligned = np.stack([index[k,a] for a in 'ABCD'])/n
        held = matrix(('personal2','team2'))/8192.
        def best(table):
            return np.array([np.lexsort((np.arange(4),costs,-v))[0] for v in table.T])
        picks = [best(x) for x in (ordinary,aligned)]
        changes.append(picks[0]!=picks[1])
        comparisons.append([held[pick,np.arange(2)] for pick in picks])
        observed.append([x.max(0) for x in (ordinary,aligned)])
    rates = np.asarray(comparisons)*100
    diff = rates[:,1]-rates[:,0]
    rng = np.random.default_rng(531472)
    boot = np.zeros((20000,2))
    for event,block in zip(solo.EVENTS,np.split(diff,len(solo.EVENTS)),strict=True):
        boot += block[rng.integers(0,len(block),size=(len(boot),len(block)))].sum(1)
        print('CM',event,'paired difference (pp)',block.mean(0).round(4))
    print('Runner and team objectives on the same four finalists')
    print('Different picks',np.sum(changes,axis=0),'of',len(expected))
    print('Observed (%) ordinary then aligned',(np.mean(observed,axis=0)*100).round(4))
    print('Independent rematch (%)',rates.mean(0).round(4))
    print('Paired change (pp)',diff.mean(0).round(4),np.quantile(boot/len(diff),[.025,.975],axis=0).round(4))


def main():
    p = ArgumentParser(description=__doc__)
    for name in ('root','withheld','bundle','output'):
        p.add_argument('--'+name,type=Path)
    p.add_argument('--archive',type=Path)
    p.add_argument('--selection',action='store_true',help='Replay the original final rounds and judge the winners on independent races.')
    args = p.parse_args()
    if args.root and not args.withheld:
        p.error('Supply --withheld for CM16 and CM17.')
    if args.output and (not args.root or args.output.exists()):
        p.error('Use a new report file with --root.')
    report = args.archive or (RANKING if args.selection else REPORT)
    if args.root:
        rows = ranking(args) if args.selection else run(args)
    else:
        with report.open('r',encoding='utf8',newline='') as f:
            rows = list(DictReader(f))
    if args.selection:
        summarize_ranking(rows)
    else:
        summarize(rows)
    if args.output:
        with args.output.open('x',encoding='utf8',newline='') as f:
            writer = DictWriter(f,fieldnames=RANK_COLUMNS if args.selection else COLS,lineterminator='\n')
            writer.writeheader()
            writer.writerows(rows)


if __name__=='__main__':
    main()
