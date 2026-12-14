"""Summarize paired changes per ace. Requires only the published CSVs and NumPy."""
import csv
from pathlib import Path
from collections import Counter, defaultdict

import numpy as np


ROOT = Path(__file__).resolve().parents[1]/'docs'
MAIN = ('original','moe','old-solo','old-team','new-solo','new-team')


def load(suffix=''):
    with (ROOT/f'advisor-repurchase{suffix}.csv').open(encoding='utf8',newline='') as file:
        yield from csv.DictReader(file)


def interval(delta):
    """Paired bootstrap across runners, conditional on this mixture of courses."""
    x = np.asarray(delta)
    rng = np.random.default_rng(137621)
    draws = np.concatenate([rng.choice(x,(500,len(x))).mean(axis=1) for _ in range(40)])
    return x.mean(),*np.quantile(draws,[.025,.975])


def measure(shops,results,external=False):
    measure = {}
    for k,rows in results.items():
        obs = {}
        for name,row in rows.items():
            assert row['budget']==shops[k]['budget']
            prices = dict(zip(shops[k]['offers'].split(),map(int,shops[k]['prices'].split())))
            spent = sum(prices[i] for i in row['purchase'].split())
            assert spent==int(row['spent'])<=int(row['budget'])
            if name=='original':
                assert spent==int(row['budget']) and row['purchase']==shops[k]['original']
            if external:
                if not row['rooms']:
                    continue
                assert row['rooms']=='2000' and int(row['externalSeed'])==8206400+k
                assert row['skills']==rows[row['externalSource']]['skills']
                rates = [float(row['externalPersonal']),float(row['externalTeam'])]
            else:
                assert int(row['fieldSeed'])==1680920+k and row['races']=='4096'
                rates = [int(row['personal'])*100/4096,int(row['team'])*100/4096]
            assert 0<=rates[0]<=rates[1]<=100
            obs[name] = np.array(rates)
        if obs:
            measure[k] = obs
    return measure


def show(data,keys,title,extended=False):
    if not keys:
        return
    print(f'\n{title} ({len(keys)} aces, personal / team %)')
    names = MAIN+('old-solo-by-team','old-team-by-solo','steady','prior') if extended else MAIN
    for name in names:
        if all(name in data[k] for k in keys):
            p,t = np.mean([data[k][name] for k in keys],axis=0)
            print(f'  {name:18s} {p:7.3f} {t:7.3f}')
    contrasts = [('old-team','old-solo',1),('new-team','new-solo',1),
                 ('new-solo','old-solo',0),('new-team','old-team',1),
                 ('new-solo','moe',0),('new-team','moe',1)]
    if extended:
        contrasts.extend([('old-solo-by-team','old-solo',1),('old-team','old-solo-by-team',1),
                          ('old-team-by-solo','old-solo',1),('old-team','old-team-by-solo',1),
                          ('new-solo','old-solo',1),('new-team','old-team',0),
                          ('steady','new-team',1),('new-solo','moe',1),('new-team','moe',0)])
    for left,right,j in contrasts:
        diff = np.array([data[k][left][j]-data[k][right][j] for k in keys
                         if left in data[k] and right in data[k]])
        if len(diff)!=len(keys):
            continue
        mean,low,high = interval(diff)
        label = 'team' if j else 'personal'
        print(f'  {left} minus {right} {label} {mean:+.3f} [{low:+.3f}, {high:+.3f}] pp'
              f' ({sum(diff>0)}/{sum(diff==0)}/{sum(diff<0)} higher/tied/lower)')


def diagnostics(shops,results,keys):
    evidence = {}
    menus = defaultdict(set)
    counts = Counter()
    for r in load('-finalists'):
        k = int(r['case'])
        assert int(r['training'])+int(r['validation'])==int(r['search'])==40000
        menus[k,r['method']].add(r['purchase'])
        evidence[k,r['method'],r['purchase']] = r
        if r['method']=='new-solo' and r['rank']=='1':
            counts[int(r['reallocated'])] += 1
    sets = Counter()
    for k in keys:
        assert len(menus[k,'new-solo'])==4 and menus[k,'new-solo']==menus[k,'new-team']
        sets[len(menus[k,'old-solo']&menus[k,'old-team'])] += 1
    print('Shared old finalists',dict(sorted(sets.items())),'reallocations',dict(counts))
    for version in ('old','new'):
        agree = sum(results[k][version+'-solo']['skills']==results[k][version+'-team']['skills'] for k in keys)
        print(version,'identical choices',agree)
    for version in ('old-solo','old-team','new-solo'):
        team = {'old-solo':'old-solo-by-team','old-team':'old-team','new-solo':'new-team'}[version]
        runner = {'old-solo':'old-solo','old-team':'old-team-by-solo','new-solo':'new-solo'}[version]
        switches = []
        for k in keys:
            a,b = results[k][team],results[k][runner]
            if a['skills']==b['skills']:
                continue
            left = evidence[k,version,a['purchase']]
            right = evidence[k,version,b['purchase']]
            assert left['samples']==right['samples']
            switches.append(((int(left['team'])-int(right['team']))*100/int(left['samples']),
                             (int(a['team'])-int(b['team']))*100/4096))
        if switches:
            choice,replay = np.mean(switches,axis=0)
            print(version,len(switches),f'switches, team margin {choice:+.3f} pp at selection, {replay:+.3f} pp on replay')
    totals = defaultdict(lambda:np.zeros((3,3),dtype=int))
    for r in load('-outcomes'):
        k = int(r['case'])
        m = np.array([[int(r[a+b]) for b in 'LAR'] for a in 'LAR'])
        left,right = r['comparison'].split(' vs ')
        for row,axis in ((results[k][left],0),(results[k][right],1)):
            t,p = int(row['team']),int(row['personal'])
            assert list(m.sum(axis=axis))==[4096-t,t-p,p]
        totals[r['comparison']] += m
    for name,m in totals.items():
        gain,loss = sum(m[0,1:]),sum(m[1:,0])
        print(f'{name}  gained {gain}  lost {loss}  ally to ace {m[1,2]}  ace to ally {m[2,1]}')
    print('Subgroup    N   old T-R   new T-R   team gain   runner gain')
    for key in ('cm','style','debuffers'):
        for value in sorted({results[k]['original'][key] for k in keys}):
            sub = [k for k in keys if results[k]['original'][key]==value]
            def rate(method,col='team'):
                return np.mean([int(results[k][method][col]) for k in sub])*100/4096
            print(f'{key+value:11} {len(sub):3} {rate("old-team")-rate("old-solo"):+8.3f}'
                  f' {rate("new-team")-rate("new-solo"):+8.3f}  {rate("new-team")-rate("old-team"):+9.3f}'
                  f' {rate("new-solo","personal")-rate("old-solo","personal"):+10.3f}')


def by_character(shops,results):
    """Sensitivity to repeated characters, preserving all of their races together."""
    for a,b,metric in (('old-team','old-solo','team'),('new-team','new-solo','team'),
                       ('new-team','old-team','team'),('new-solo','old-solo','personal'),
                       ('new-team','moe','team'),('new-solo','moe','personal')):
        groups = defaultdict(list)
        for k,entry in results.items():
            if b in entry:
                groups[shops[k]['name']].append((int(entry[a][metric])-int(entry[b][metric]))*100/4096)
        values = np.array([[sum(g),len(g)] for g in groups.values()])
        rng = np.random.default_rng(137621)
        draw = values[rng.integers(len(groups),size=(20000,len(groups)))].sum(axis=1)
        lo,hi = np.quantile(draw[:,0]/draw[:,1],[.025,.975])
        print(f'By character ({len(groups)}) {a} minus {b}, {metric} [{lo:+.3f}, {hi:+.3f}] pp')


def main():
    shops = {int(x['case']):x for x in load('-shops')}
    results = defaultdict(dict)
    for row in load():
        k = int(row['case'])
        assert row['method'] not in results[k]
        results[k][row['method']] = row
    keys = sorted(results)
    assert keys==sorted(shops)==list(range(1,201))
    assert len({(row['cm'],row['trio']) for row in shops.values()})==len(keys)
    assert all(set(MAIN)-{'moe'}<=set(results[k]) for k in keys)
    budgets = [int(shops[k]['budget']) for k in keys]
    print(len(keys),'aces',min(budgets),np.mean(budgets),max(budgets),'SP')
    print(sum(4096*len({r['skills'] for r in group.values()}) for group in results.values()),'rematch races')
    diagnostics(shops,results,keys)
    by_character(shops,results)
    local = measure(shops,results)
    external = measure(shops,results,True)
    show(local,keys,'GlobalSim',True)
    for cm23 in (True,False):
        group = [k for k in keys if (shops[k]['cm']=='23')==cm23]
        show(local,group,'CM23' if cm23 else 'CM18–22')
    show(local,[k for k in keys if not shops[k]['incompatible']],'No incompatible original skills')
    show(local,[k for k in keys if shops[k]['incompatible']],'At least one incompatible original skill')
    common = [k for k in keys if 'moe' in local[k]]
    if common!=keys:
        show(local,common,'GlobalSim with uma.moe purchases')
        show(local,[k for k in common if shops[k]['cm']!='23'],'Matched CM18–22 with uma.moe purchases')
    if external:
        show(external,sorted(external),'uma.moe Team Compare')
        if sorted(external)!=keys:
            show(local,sorted(external),'Same cases on GlobalSim')


if __name__=='__main__':
    main()
