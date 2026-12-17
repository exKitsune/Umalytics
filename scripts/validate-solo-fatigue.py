"""Test stamina estimates on reserved variable fields, without re-fitting.

For each kit and size group, group the six races per lineup by its count
of dedicated opposing debuffers. Weight the absolute error for each group
by its number of starts. Compare to the solo exhaustion frequency as well
as a forecast that ignores the count. Only report counts the UI supports.
"""
from collections import defaultdict
import argparse
import importlib.util
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('fit',HERE/'fit-solo-endurance.py')
fit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fit)
fields = fit.fields
read = fit.read

import advisor_solo_endurance_model as stamina
from advisor_solo_endurance import MAX_DEBUFFERS, risk


def checks(study,plan):
    meta,defs,rows = fields.samples(study/'kits',plan)
    start,end = fields.START_VALIDATION,fields.FIRST
    data,controls = study/'fatigue-validation',study/'validation-fields'
    stamp = read(data/'manifest.json')
    seal = dict(fields.manifest(meta,rows,stamp['engine']),first=start,count=end-start)
    names = {key+'.json' for key,row in rows[start:end]}|{'manifest.json'}
    if (len(stamp['engine'])!=64 or stamp!=seal or read(controls/'manifest.json')!=seal
            or any({p.name for p in d.glob('*.json')}!=names for d in (data,controls))):
        raise ValueError('Expected only reserved field measurements from the same worker.')
    for j,(key,row) in enumerate(rows[start:end],start):
        doc = read(data/(key+'.json'))
        control = read(controls/(key+'.json'))
        yield from fit.variable_features(key,j,row,doc,defs,meta['solo'],control)


def report(records):
    groups = defaultdict(list)
    excluded = 0
    for x,y,weight,_,_ in records:
        n = round(weight*fit.study.PANEL/4)
        k = x['exposure']
        size = x['size']
        if k>MAX_DEBUFFERS:
            excluded += n
            continue
        model = risk(x,k,stamina.ENDURANCE)
        # A one-debuffer reference ignores the actual opposing count.
        # This diagnostic is separate from the range displayed in Auto.
        one = risk(x,1,stamina.ENDURANCE)
        band = '2–5' if size<=5 else '6–10' if size<=10 else '11–14' if size<=14 else '15–18'
        for label in ('Overall','Runners '+band,'Debuffers '+str(k)):
            groups[label].append((n,y,x['empty'],one,model))
    expected = (fields.FIRST-fields.START_VALIDATION)*4*fields.PANELS*fields.DRAWS
    if sum(r[0] for r in groups['Overall'])+excluded!=expected:
        raise ValueError('Incomplete variable-field observations.')
    print('Excluded starts above the selectable count:',excluded)
    print('Group,Starts,Observed,Estimated,Solo MAE,One debuffer MAE,Field MAE')
    for key,rows in groups.items():
        starts = sum(r[0] for r in rows)
        scores = [sum(r[0]*r[i] for r in rows)/starts for i in (1,4)]
        scores.extend(sum(r[0]*abs(r[1]-r[i]) for r in rows)/starts for i in (2,3,4))
        print(key,starts,*(f'{100*v:.2f}' for v in scores),sep=',')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('study',type=Path)
    p.add_argument('--plan',type=Path,default=fit.training.PLAN)
    p.add_argument('--bundle',type=Path)
    p.add_argument('--models',type=Path)
    p.add_argument('--measured',action='store_true',help='Reuse the reserved measurements.')
    args = p.parse_args()
    if not args.measured:
        args.stamina,args.first,args.last = True,fields.START_VALIDATION,None
        fields.collect(args,reserved=True)
    with fit.artifacts.candidate(args.models) as key:
        print('Search',key)
        report(checks(args.study,read(args.plan)))


if __name__=='__main__':
    main()
