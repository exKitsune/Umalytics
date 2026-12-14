"""Paired CM23 summaries from the saved build comparisons. Requires NumPy."""
import csv
from collections import defaultdict
from pathlib import Path
import numpy as np

DOCS = Path(__file__).resolve().parents[1]/'docs'


def load(name):
    cases = defaultdict(dict)
    with (DOCS/name).open(encoding='utf8',newline='') as handle:
        for row in csv.DictReader(handle):
            group = cases[int(row['Case'])]
            if row['Method'] in group:
                raise ValueError('Duplicate result')
            group[row['Method']] = row
    if sorted(cases)!=list(range(1,101)):
        raise ValueError('Missing cases')
    return cases


def rate(row,metric,site=False):
    if site:
        return float(row[f'uma.moe {metric} %'])
    return 100*int(row[f'Fresh {metric} wins'])/int(row['Fresh races'])


def summary(values,groups=None):
    """Keep both lists and any aces from the same batch together in every draw."""
    x = np.array(values).round(9)
    idx = np.arange(len(x)) if groups is None else np.unique(groups,return_inverse=True)[1]
    totals = np.bincount(idx,weights=x)
    sizes = np.bincount(idx)
    picks = np.random.default_rng(7359).integers(len(totals),size=(30000,len(totals)))
    draws = totals[picks].sum(axis=1)/sizes[picks].sum(axis=1)
    lo,hi = np.quantile(draws,[.025,.975])
    return (f'{x.mean():+.3f} [{lo:+.3f}, {hi:+.3f}] pp  '
            f'{(x>0).sum()}/{(x==0).sum()}/{(x<0).sum()} ahead/tied/behind')


def difference(data,subset,metric,method,control,site=False):
    return np.array([rate(data[k][method],metric,site)-rate(data[k][control],metric,site) for k in subset])


def main():
    data = load('advisor-cross-engine.csv')
    experiments = load('advisor-experiments.csv')
    methods = ('uma.moe','Runner','Team')
    for case,rows in data.items():
        if set(rows)!=set(methods) or len({r['Team Compare seed'] for r in rows.values()})!=1:
            raise ValueError(f'Unmatched case {case}')
        for row in rows.values():
            if int(row['SP'])>3200 or int(row['Fresh races'])!=8192 or int(row['uma.moe rooms'])!=2000:
                raise ValueError(f'Inconsistent budget in case {case}')
    for subset in (range(1,31),range(31,101),range(1,101)):
        print(f'Cases {subset[0]}–{subset[-1]}')
        batches = [data[k]['Runner']['Team Compare seed'] for k in subset]
        for site in (False,True):
            for g in methods:
                averages = [np.mean([rate(data[k][g],m,site) for k in subset]) for m in ('personal','team')]
                print('Team Compare' if site else 'GlobalSim',g,'personal/team',*(f'{v:.4f}%' for v in averages))
        for method,metric in [('Runner','personal'),('Team','team')]:
            a,b = [difference(data,subset,metric,method,'uma.moe',site) for site in (False,True)]
            print(method,'GlobalSim',summary(a))
            print(method,'Team Compare',summary(b,batches))
            print('Change in advantage',summary(b-a,batches))
            if len(subset)==100:
                characters = [data[k]['Runner']['Runner'] for k in subset]
                print('Character grouping',summary(a,characters),summary(b,characters))
                print('Correlation',round(np.corrcoef(a,b)[0,1],3))
                for style in dict.fromkeys(data[k][method]['Strategy'] for k in subset):
                    choose = [data[k][method]['Strategy']==style for k in subset]
                    print(style,round(a[choose].mean(),3),round(b[choose].mean(),3))
        for m in ('variant','blend'):
            print(m,summary(difference(experiments,subset,'team',m,'current')))
    subset = range(31,101)
    for m in ('personal','robust','mixture','pace'):
        metric,base = ('personal','Runner') if m=='pace' else ('team','Team')
        delta = [rate(experiments[k][m],metric)-rate(data[k][base],metric) for k in subset]
        print(m,summary(delta))
    for method,metric in (('uma.moe','personal'),('Runner','personal'),('Team','team')):
        rows = [v[method] for v in data.values()]
        estimates = np.array([float(r[f'Optimizer {metric} %']) for r in rows])
        print(method,'average estimate',round(estimates.mean(),3),'mean absolute gaps',
              *(round(abs(estimates-[rate(r,metric,site) for r in rows]).mean(),3) for site in (False,True)))
    for start in (1,31):
        pacers = [k for k in data if k>=start and data[k]['Runner']['Strategy']=='Pace Chaser']
        print('Gold pairs',len(pacers),summary(difference(experiments,pacers,'personal','premium','matched Runner search')))
    changed = [k for k in subset if 'faster finish' in experiments[k]]
    print('Changed lists only',summary(difference(experiments,changed,'personal','faster finish','matched Runner',True)))


if __name__=='__main__':
    main()
