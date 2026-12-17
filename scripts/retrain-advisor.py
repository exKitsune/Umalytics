"""Maintain local CM measurements and stage reproducible Advisor candidates.

See docs/advisor-retraining.md. No network, game saves or model installation.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import platform
import shutil
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT/'docs/advisor-training.json'
LIVE = ROOT/'desktop/advisor_estimator.py'


def script(name):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(name+'.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


sample = script('sample-advisor-purchases')
from advisor_field import sufficient, SOURCES
from career_shops import fingerprint

read = sample.read


def sha(data):
    return hashlib.sha256(data).hexdigest()


def model_id(path):
    return sha(path.read_bytes().replace(b'\r\n', b'\n'))


def cases(event, n):
    return range((event+30)*100+1, (event+30)*100+n+1)


def event_files(event, count):
    for name in ('truth', 'courses'):
        yield f'datasets/cm{event}/{name}.json'
    yield f'datasets/profile{event}.json'
    for case in cases(event,count):
        for name in ('measures','probes'):
            yield f'{name}/{case}.json'


def seal(root, event, count):
    """A compact, portable digest over exact filenames and stored bytes."""
    h = hashlib.sha256()
    for name in event_files(event,count):
        h.update(name.encode()+b'\0'+hashlib.sha256((root/name).read_bytes()).digest())
    return h.hexdigest()


def verify_event(root, event, expected=None):
    manifest = read(root/f'cm{event}.json')
    n = manifest['aces']
    if manifest['event']!=event or n!=read(PLAN)['acesPerEvent']:
        raise ValueError(f'Incomplete CM{event} corpus')
    actual = seal(root,event,n)
    if actual!=manifest['sha256'] or expected and expected!=actual:
        raise ValueError(f'CM{event} measurement digest changed')
    for k in cases(event,n):
        a,b = (read(root/group/f'{k}.json') for group in ('probes','measures'))
        if (a['course']!=manifest['course'] or any(v['event']!=event or v['case']!=k or
                len(v['samples'])!=5 for v in (a,b)) or (a['draws'],b['draws'])!=(208,144)):
            raise ValueError(f'Invalid CM{event} measurement pair {k}')
    return manifest


def check_field(data, event, settings):
    meta = data['meta']
    key = f'cm{event}'
    if (not sufficient(meta) or meta['event']!=key or meta['courseId']!=settings['courseId']
            or meta['count']!=len(data['teams']) or not meta['snapshot'].startswith(key+'-')
            or not meta.get('source') or fingerprint(data['teams'])!=meta['digest']):
        raise ValueError(f'Expected the complete matching public CM{event} snapshot, with roles and original digest.')


def pin(path, source):
    if path.exists() and path.resolve()==source.resolve():
        return
    if not path.exists():
        path.parent.mkdir(parents=True,exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as tmp:
            with source.open('rb') as stream:
                shutil.copyfileobj(stream,tmp)
        Path(tmp.name).replace(path)
    elif sha(path.read_bytes())!=sha(source.read_bytes()):
        raise ValueError(f'{path} already holds different inputs. Use the pinned files or a new archive.')


def snapshot(event,data,course):
    check_field(data,event,course)
    meta = data['meta']
    return dict(event=event,course=course,snapshot=meta['snapshot'],source=meta['source'],
                teams=meta['count'],field=meta['digest'],aces=read(PLAN)['acesPerEvent'])


def freeze(root,event,meta):
    meta['sha256'] = seal(root,event,meta['aces'])
    if (root/f'cm{event}.json').exists() and read(root/f'cm{event}.json')!=meta:
        raise ValueError('Refusing to replace a frozen event.')
    sample.write(root/f'cm{event}.json',meta)
    verify_event(root,event)
    print(f"CM{event}  {meta['snapshot']}  {meta['sha256']}",flush=True)


def bootstrap(args,plan):
    """One-time import of the six original, already measured, public datasets."""
    root = args.root
    for event in range(18,24):
        field = sample.archive(args,event)
        data = read(field)
        meta = snapshot(event,data,sample.settings(event))
        pin(root/'fields'/f'cm{event}.json',field)
        if event!=23:
            old = f'advisor-cm{event}.json'
            pin(root/'historical'/old,args.historical/old)
        for name in event_files(event,meta['aces']):
            pin(root/name,args.legacy/name.replace(f'datasets/cm{event}/','datasets/'))
        wanted = plan['corpora'].get(str(event))
        if wanted and wanted!=seal(root,event,meta['aces']):
            raise ValueError(f'Unexpected original corpus for CM{event}')
        freeze(root,event,meta)


def record(root, name, data):
    path = root/(name+'.json')
    if path.exists():
        if read(path)!=json.loads(json.dumps(data)):
            raise ValueError(f'Input changed during resume: {name}. Use a fresh archive.')
    else:
        sample.write(path,data)


def measure(args,plan):
    event,root = args.event,args.root
    key = f'cm{event}'
    if event<=max(map(int,plan['corpora'])) or event in plan['withheld']:
        raise ValueError('Only append a new CM. Never reuse the withheld events.')
    if key not in SOURCES:
        raise ValueError(f'CM{event} has no registered opponent source. Verify the feed and preset first.')
    course = sample.settings(event)
    if course['courseId']!=SOURCES[key][1]:
        raise ValueError('Opponent source and course preset disagree.')
    pinned = root/'fields'/f'{key}.json'
    source = args.snapshot or (pinned if pinned.is_file() else args.source/'cache'/f'advisor-{key}.json')
    data = read(source)
    meta = snapshot(event,data,course)
    pin(pinned,source)
    if (root/f'{key}.json').exists():
        frozen = verify_event(root,event)
        if any(frozen[k]!=v for k,v in meta.items()):
            raise ValueError('Pinned snapshot or course differs from the frozen event.')
        print('Already measured',frozen)
        return
    train,held,fresh,probes = sample.split(event,data,root/'historical')
    with script('replay-advisor-transfer').offline(args.source) as (runtime,refs,master):
        meta.update(engine=sha(runtime.engine_path.read_bytes()),sampler=model_id(Path(sample.__file__)),
                    partitions=[len(v['teams']) for v in (train,held,fresh,probes)])
        record(root,f'progress/{key}',meta)
        for name,obj in [('truth',master['skills']),('courses',refs.course_data)]:
            record(root,f'datasets/{key}/{name}',obj)
        profile = sample.field_profile(train['teams'],master['skills'])
        profile['stats'] = list(profile['stats'])
        record(root,f'datasets/profile{event}',profile)
        templates = sample.Templates(refs,compact_only=True).load(train['teams'],course)
        entrants = sample.contestants(event,probes,course,refs,master,True)
        for k in cases(event,meta['aces']):
            entry = next(entrants,None)
            if not entry or entry[0]!=k:
                raise ValueError(f'Insufficient eligible runners for CM{event} case {k}')
            _,team,slot,shop = entry
            inputs = runtime,refs,templates,master,event,course,train,k,team,slot,shop
            p,q = root/'probes'/f'{k}.json',root/'measures'/f'{k}.json'
            if p.exists() and q.exists():
                a,b = read(p),read(q)
                if (a['runner']!=team[slot] or a['mates']!=team[:slot]+team[slot+1:] or
                        any(x.get('targets')!=y['targets'] or x.get('inventory')!=y['inventory']
                            for x,y in zip(b['samples'],a['samples'],strict=True))):
                    raise ValueError(f'Mismatched checkpoint for case {k}')
                continue
            labels = sample.sample(*inputs)
            pilot = sample.sample(*inputs,previous=labels)
            for a,b in zip(labels['samples'],pilot['samples'],strict=True):
                b.update(targets=a['targets'],inventory=a['inventory'])
            record(root,f'probes/{k}',labels)
            record(root,f'measures/{k}',pilot)
            print(key,k,labels['count']+pilot['count'],'races',flush=True)
    freeze(root,event,meta)


def stage(args,plan):
    root = args.root
    events = sorted(map(int,plan['corpora']))
    if model_id(LIVE)!=plan['model']:
        raise ValueError('Active weights disagree with the training ledger. Reconcile the model and ledger first.')
    if args.command=='fit':
        if args.event<=events[-1]:
            raise ValueError('Select a newer CM than the active model.')
        # Carry forward every sealed CM since the last promotion. An
        # unsuccessful candidate need not force skipping an entire event.
        pending = [n for n in range(events[-1]+1,args.event) if (root/f'cm{n}.json').is_file()]
        events.extend([*pending,args.event])
    if set(events)&set(plan['withheld']):
        raise ValueError('Held-out events must stay outside training.')
    manifests = [verify_event(root,e,plan['corpora'].get(str(e))) for e in events]
    for manifest in manifests:
        event = manifest['event']
        if str(event) in plan['corpora']:
            continue
        field = read(root/'fields'/f'cm{event}.json')
        meta = snapshot(event,field,sample.settings(event))
        if any(manifest[k]!=v for k,v in meta.items()):
            raise ValueError(f'CM{event} field or course changed after measurement.')
    expected = {k for e in events for k in cases(e,plan['acesPerEvent'])}
    for folder in ('probes','measures'):
        for path in (root/folder).glob('*.json'):
            obj = read(path)
            if obj['event'] in events and (obj['case'] not in expected or path.name!=str(obj['case'])+'.json'):
                raise ValueError(f'Unexpected measurement {path.name}')
    fit = script('fit-advisor-purchases')
    dataset = fit.dataset(root,set(events))
    model = fit.train(*dataset,True)
    print('Candidate SHA-256',sha(model))
    if args.command=='verify':
        if sha(model)!=plan['model']:
            if sha(fit.train(*dataset,False,legacy=True))!=plan['model']:
                raise ValueError('Refit differs from the released model.')
            print('Matched the older rounded export. New candidates use exact thresholds.')
        print('Reproduced the active model.')
        return
    folder = args.output.resolve()
    if folder.is_relative_to(LIVE.parent.resolve()) or folder.exists() and any(folder.iterdir()):
        raise ValueError('Use a fresh candidate directory outside desktop.')
    folder.mkdir(parents=True,exist_ok=True)
    (folder/LIVE.name).write_bytes(model)
    sample.write(folder/'candidate.json',dict(parent=plan['model'],model=sha(model),events=events,
        corpora={str(m['event']):m['sha256'] for m in manifests},withheld=plan['withheld'],
        acesPerEvent=plan['acesPerEvent'],python=platform.python_version(),numpy=fit.np.__version__,
        lightgbm=fit.lgb.__version__,fit=model_id(Path(fit.__file__))))
    print('Staged for comparison:',folder)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path,help='Local archive outside the working tree or under .cache')
    command = parser.add_subparsers(dest='command',required=True)
    init = command.add_parser('bootstrap',help='Import the archived 18–23 experiment once')
    for name in ('source','fields','historical','legacy'):
        init.add_argument(name,type=Path)
    for name in ('measure','fit','verify'):
        sub = command.add_parser(name)
        if name!='verify':
            sub.add_argument('event',type=int)
        if name=='measure':
            sub.add_argument('source',type=Path,help='Local Umalytics data directory')
            sub.add_argument('--snapshot',type=Path)
        elif name=='fit':
            sub.add_argument('output',type=Path)
    args = parser.parse_args()
    plan = read(PLAN)
    if args.command=='bootstrap':
        bootstrap(args,plan)
    elif args.command=='measure':
        measure(args,plan)
    else:
        stage(args,plan)


if __name__=='__main__':
    main()
