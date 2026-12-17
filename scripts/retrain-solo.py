"""Rebuild Custom race models offline. See docs/advisor-solo.md for the study design.

A fresh study is resumable. Refit an existing one without a simulator with
--fit-only. No files in the active application or source archive are replaced.
"""
import argparse
from hashlib import sha256
from importlib.metadata import version
import json
import os
from pathlib import Path
import subprocess
import sys
import time


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DESKTOP = ROOT/'desktop'
PLAN = ROOT/'docs/advisor-training.json'
EXPORTS = ('advisor_solo_model.py','advisor_solo_pressure.py','advisor_solo_chain_model.py',
           'advisor_solo_position_model.py','advisor_solo_field_model.py','advisor_solo_endurance_model.py',
           'advisor_solo_strength_model.py','advisor_solo_rank.py')


PANELS = ('training','courses','kits','transfer','development','outcomes','packs','contrast',
          'sections','switches','fields','resilience','extra-stamina','strength','competition')


def panel_seals(study):
    """Describe training inputs only. Do not publish runners, IDs or local paths."""
    output = {}
    for name in PANELS:
        tree = study/name
        h = sha256()
        size = count = 0
        for path in sorted(tree.rglob('*.json'),key=lambda p:p.relative_to(tree).as_posix()):
            if not path.resolve().is_relative_to(tree.resolve()):
                raise ValueError('Unexpected linked input in '+name)
            data = path.read_bytes().replace(b'\r\n',b'\n')
            h.update(path.relative_to(tree).as_posix().encode('utf8')+b'\0')
            h.update(sha256(data).digest())
            size += len(data)
            count += 1
        if not count:
            raise ValueError('Missing training input in '+name)
        output[name] = dict(files=count,bytes=size,sha256=h.hexdigest())
    return output


def digest(path):
    return sha256(path.read_bytes().replace(b'\r\n',b'\n')).hexdigest()


def checked_plan(path):
    plan = json.loads(path.read_bytes())
    events = sorted(map(int,plan['corpora']))
    if len(events)<2 or set(events)&set(plan['withheld']):
        raise ValueError('Expected disjoint training and withheld events.')
    return plan


def record(path,value):
    if path.exists() and json.loads(path.read_bytes())!=value:
        raise ValueError(f'{path.name} differs. Choose a fresh study directory.')
    path.write_text(json.dumps(value,indent=2,sort_keys=True)+'\n',encoding='utf8')


def run(args):
    root = args.archive.resolve()
    study = args.study.resolve()
    plan_path = args.plan.resolve()
    plan = checked_plan(plan_path)
    if (study.is_relative_to(root) or study.is_relative_to(DESKTOP)
            or any((study/p).resolve().is_relative_to(root) for p in
                   (*PANELS,'models'))):
        raise ValueError('Choose a new study outside the sealed archive and application.')
    models = study/'models'
    if models.resolve().is_relative_to(DESKTOP):
        raise ValueError('Stage the candidate separately.')
    if args.fit_only and not (study/'training').is_dir():
        raise ValueError('Missing measurements for --fit-only.')
    descriptor = dict(corpora=plan['corpora'],withheld=plan['withheld'],catalog=digest(ROOT/'src/data/grandmasters.json'),
                      versions={k:version(k) for k in ('numpy','lightgbm')})
    if not args.fit_only:
        if study.exists() and any(study.iterdir()) and not (study/'collection.json').exists():
            raise ValueError('Start in a fresh study directory or use --fit-only for an existing study.')
        for key,bundle in [('reference',args.reference),('bundle',args.bundle)]:
            base = bundle.resolve() if bundle else ROOT
            descriptor[key] = digest(base/'simulation/installed-bundles.json')
        study.mkdir(exist_ok=True,parents=True)
        collection = study/'collection.json'
        saved = json.loads(collection.read_bytes()) if collection.exists() else {}
        descriptor['cutoff'] = args.as_of or saved.get('cutoff') or int(time.time())
        record(collection,descriptor)
    elif (study/'collection.json').exists():
        prior = json.loads((study/'collection.json').read_bytes())
        if 'cutoff' in prior:
            descriptor['cutoff'] = prior['cutoff']
        if any(prior.get(k)!=v for k,v in descriptor.items()):
            raise ValueError('Use the original plan, catalog and training environment.')
    models.mkdir(exist_ok=True,parents=True)
    env = dict(os.environ,OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',OMP_NUM_THREADS='1',PYTHONUTF8='1')
    ref = ['--bundle',args.reference.resolve()] if args.reference else []
    bundle = ['--bundle',args.bundle.resolve()] if args.bundle else []
    proposal = study/'measured.py'
    courses = study/'courses'
    training = study/'training'
    kits = study/'kits'
    transfer = study/'transfer'
    def step(script,*params):
        print('Running',script,*params,flush=True)
        cmd = [sys.executable,'-B',HERE/(script+'.py'),root,*params,'--plan',plan_path]
        subprocess.run(cmd,cwd=ROOT,env=env,check=True)
    if not args.fit_only:
        step('measure-solo-advisor',training,*ref)
        step('fit-solo-advisor','--observations',training,'--output',proposal)
        record(study/'proposals.json',dict(model=digest(proposal)))
        step('sample-solo-courses',courses,*ref)
        for dest,options in [(study,[]),(transfer,['--courses',courses])]:
            for panel in ('solo','field','packs'):
                step('sample-solo-builds',dest,panel,'--proposals',proposal,*options,*ref)
        for panel in ('field','packs'):
            step('sample-solo-builds',study,panel,'--contrasts',*ref)
        step('sample-solo-roster',kits,*bundle)
        step('sample-solo-fields',study,'--stamina',*bundle)
        step('measure-solo-sections',study,*bundle)
        step('sample-solo-strength',study,'--as-of',str(descriptor['cutoff']),*bundle)
    first,pressure,links,position,field,endurance,strength,rank = [models/p for p in EXPORTS]
    step('fit-solo-advisor','--observations',training,'--courses',courses,
         '--activation-only','--validate','--output',first)
    step('fit-solo-pressure',study,'--courses',courses,'--roster',kits,'--validate','--output',pressure)
    step('fit-solo-strength',study,'--models',models,'--output',strength)
    step('fit-solo-links',study,'--transfer',transfer,'--roster',kits,'--output',links)
    step('fit-solo-position',study,'--models',models,'--output',position)
    step('fit-solo-fields',study,'--models',models,'--output',field)
    if not args.fit_only:
        reference = ['--reference',args.reference.resolve()] if args.reference else []
        step('sample-solo-swaps',study,'--models',models,*reference,*bundle)
        step('sample-solo-endurance',study,*ref)
        step('sample-solo-competition',study,*bundle)
    step('fit-solo-endurance',study,'--models',models,'--output',endurance)
    step('fit-solo-builds',study,'--models',models,'--transfer',transfer,'--contrasts','--sections',
         '--swaps',study/'switches','--validate','--output',rank)
    exports = {p:digest(models/p) for p in EXPORTS}
    from ast import literal_eval
    content = (models/EXPORTS[-1]).read_text(encoding='utf8')
    sample = json.loads(next((study/'switches/core').glob('*.json')).read_bytes())
    workers = dict(reference=sample['engine'],solo=sample['soloEngine'],
                   fields=json.loads((study/'fields/manifest.json').read_bytes())['engine'],
                   strength=json.loads((study/'strength/manifest.json').read_bytes())['engine'])
    summary = dict(descriptor,models=exports,panels=panel_seals(study),workers=workers,
                   support=digest(study/'strength-catalog.json'),
                   search=literal_eval(content.rsplit('\nVERSION = ',1)[1].strip()))
    (models/'report.json').write_text(json.dumps(summary,indent=2,sort_keys=True)+'\n',encoding='utf8')
    for p,h in exports.items():
        print(p,h)
    if args.check:
        failed = [p for p in EXPORTS if digest(DESKTOP/p)!=exports[p]]
        if failed:
            raise SystemExit('Candidate differs from installed exports in '+', '.join(failed))
        print('All Custom models reproduce the installed exports.')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('archive',type=Path,help='Sealed CM training archive')
    p.add_argument('study',type=Path,help='Isolated directory for measurements and staged models')
    p.add_argument('--plan',type=Path,default=PLAN)
    p.add_argument('--fit-only',action='store_true',help='Reuse existing measurements without opening any simulator')
    p.add_argument('--reference',type=Path,help='Pinned simulator checkout for sealed historical and alternate panels')
    p.add_argument('--bundle',type=Path,help='Current simulator checkout for the roster intervention')
    p.add_argument('--as-of',type=int,help='UTC release cutoff in seconds for the support card pool')
    p.add_argument('--check',action='store_true',help='Require all exports to match the application byte for byte')
    args = p.parse_args()
    if args.fit_only and (args.reference or args.bundle or args.as_of is not None):
        p.error('--fit-only uses no simulator or live support cards.')
    if args.as_of is not None and args.as_of<=0:
        p.error('Provide a positive Unix timestamp for the cutoff.')
    run(args)


if __name__=='__main__':
    main()
