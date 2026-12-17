"""Summarize the matched solo panel. Optional export of anonymized trial totals.

Use only runner-level observations. Each runner sees the same field draws
for all competing checkouts. Resample within CM to keep event weights fixed.
"""
import argparse
from collections import defaultdict
import csv
import json
from pathlib import Path

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
EVENTS = range(16,24)
COUNT = 48
METHODS = ('incumbent','frozen','tuned')


def partition(k):
    if k//100 in (16,17):
        return 'unseen'
    return 'development' if k%100<=8 else 'fresh'


def export(root,output,prior=None):
    baselines = {int(r['case']):r for r in load(prior)} if prior else {}
    def read(name,k):
        return json.loads((root/name/f'{k}.json').read_bytes())

    rows = []
    with (ROOT/'docs/advisor-transfer.csv').open(encoding='utf8',newline='') as stream:
        records = {int(r['case']):r for r in csv.DictReader(stream) if r['method']=='final-solo'}
    for cm in EVENTS:
        for j in range(1,COUNT+1):
            k = cm*100+j
            sample = read('final',k)
            reference = records[k]
            if (sample['case']!=k or sample['seed']!=2480920+k or sample['n']!=4096
                    or sample['held']!=reference['digest']
                    or sample['wins']['tuned'][:2]!=[int(reference['personal']),int(reference['team'])]
                    or sample['picks']['tuned']!=list(map(int,reference['purchase'].split()))):
                raise ValueError(f'Incorrect reference for {k}.')
            r = dict(case=k,cm=cm,split=partition(k),style=reference['style'],budget=reference['budget'],
                     draws=sample['n'])
            for name in METHODS:
                wins,team,_,empty,_ = sample['wins'][name]
                r.update({name+'Wins':wins,name+'Team':team,name+'Empty':empty})
                if name=='tuned':
                    continue
                if name=='incumbent' and baselines:
                    previous = baselines[k]
                    if (sample['picks'][name]!=list(map(int,previous['incumbentPick'].split())) or
                            any(int(previous[name+m])!=r[name+m] for m in ('Wins','Team','Empty'))):
                        raise ValueError(f'Changed incumbent for {k}.')
                    r.update(incumbentRaces=previous['incumbentRaces'],incumbentPick=previous['incumbentPick'])
                    continue
                selection = read(name,k)
                settings = selection['params']
                if (selection['case']!=k or settings['seed']!=137621+k or settings['budget']!=40000
                        or not 39998<=selection['done']<=40000 or settings['mood']!=5 or settings['stress']
                        or selection['pick']!=sample['picks'][name] or not selection['pick']):
                    raise ValueError(f'Unmatched checkout for {k}, {name}.')
                r.update({name+'Races':selection['done'],name+'Pick':' '.join(map(str,selection['pick']))})
            rows.append(r)
    with output.open('w',encoding='utf8',newline='') as stream:
        writer = csv.DictWriter(stream,fieldnames=list(rows[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def rates(rows):
    return np.asarray([[[int(r[m+c])*100/int(r['draws']) for c in ('Wins','Team','Empty')]
                         for m in METHODS] for r in rows])


def bootstrap(rows,repeats):
    """Paired bootstrap of runner-level percentage point deltas by event."""
    grouped = defaultdict(list)
    for r in rows:
        grouped[int(r['cm'])].append(r)
    rng = np.random.default_rng(310716)
    samples = np.zeros((repeats,2,3))
    for cm in sorted(grouped):
        group = rates(grouped[cm])
        changes = group[:,1:2]-group[:,[0,2]]
        # Multinomial resampling avoids allocating repetitions x races.
        weights = rng.multinomial(len(group),np.full(len(group),1/len(group)),size=repeats)
        samples += (weights@changes.reshape(len(group),6)).reshape(repeats,2,3)
    return np.quantile(samples/len(rows),[.025,.975],axis=0)


def report(label,rows,repeats=0):
    x = rates(rows)
    center = x.mean(axis=0)
    print(label,len(x),'personal/team/empty',dict(zip(METHODS,center.round(3).tolist())))
    if not repeats:
        return
    low,high = bootstrap(rows,repeats)
    for i,j in enumerate((0,2)):
        delta = x[:,1]-x[:,j]
        print('  vs',METHODS[j],delta.mean(axis=0).round(3),'95% CI',low[i].round(3),high[i].round(3),
              'personal W/T/L',[(s==np.sign(delta[:,0])).sum().item() for s in (1,0,-1)])
        events = np.asarray([int(r['cm']) for r in rows])
        if len(set(events))>1:
            loo = np.asarray([delta[events!=e].mean(axis=0) for e in sorted(set(events))])
            print('  leave one CM out',loo.min(axis=0).round(3),loo.max(axis=0).round(3))


def load(path):
    with path.open(encoding='utf8',newline='') as stream:
        rows = list(csv.DictReader(stream))
    with (ROOT/'docs/advisor-transfer.csv').open(encoding='utf8',newline='') as stream:
        reference = {int(r['case']):r for r in csv.DictReader(stream) if r['method']=='final-solo'}
    cases = {e*100+j for e in EVENTS for j in range(1,COUNT+1)}
    for r in rows:
        k = int(r['case'])
        n = int(r['draws'])
        if (k not in cases or k//100!=int(r['cm']) or r['split']!=partition(k) or n!=4096
                or any(not (0<=int(r[m+'Wins'])<=int(r[m+'Team'])<=n and 0<=int(r[m+'Empty'])<=n) for m in METHODS)):
            raise ValueError(f'Invalid case {k}.')
        ref = reference[k]
        if (any(r[key]!=ref[key] for key in ('style','budget'))
                or r['tunedWins']!=ref['personal'] or r['tunedTeam']!=ref['team']
                or any(not 39998<=int(r[m+'Races'])<=40000 or not r[m+'Pick']
                       or len(set(r[m+'Pick'].split()))!=len(r[m+'Pick'].split())
                       for m in ('incumbent','frozen'))):
            raise ValueError(f'Invalid reference or purchase record for {k}.')
        cases.remove(k)
    if cases:
        raise ValueError('Incomplete panel.')
    return rows


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--csv',type=Path,default=ROOT/'docs/advisor-solo.csv')
    p.add_argument('--export',type=Path,help='Study folder containing final, frozen and incumbent subfolders')
    p.add_argument('--baseline',type=Path,help='Reuse the archived incumbent after verifying its picks and counts')
    p.add_argument('--repeats',type=int,default=20000)
    args = p.parse_args()
    if args.baseline and (not args.export or args.baseline.resolve()==args.csv.resolve()):
        p.error('Supply --export and a separate --csv path.')
    if args.export:
        export(args.export,args.csv,args.baseline)
    rows = load(args.csv)
    blind = [r for r in rows if r['split']!='development']
    report('Validation',blind,args.repeats)
    for split in ('unseen','fresh','development'):
        report(split,[r for r in rows if r['split']==split],args.repeats)
    for cm in EVENTS:
        report('CM'+str(cm),[r for r in blind if int(r['cm'])==cm])
    for style in sorted({r['style'] for r in blind}):
        report(style,[r for r in blind if r['style']==style])
    report('Full panel including development',rows,args.repeats)


if __name__=='__main__':
    main()
