"""Summarize paired finalist rematches. Repetitions of one runner are not independent aces."""
import argparse
import csv
from collections import defaultdict
import json
from pathlib import Path

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
ARMS = ('first','current','tuned')
METRICS = ('Wins','Team','Empty')
COLS = ('case','cm','course','style','budget','draws','races')
STUDIES = (('sealed',384,4096),('travel',222,2048))


def measured(folder):
    records = []
    for panel,count,draws in STUDIES:
        files = sorted((folder/panel/'match-v3').glob('*.json'))
        if len(files)!=count:
            raise ValueError(f'Missing {panel} observations.')
        for path in files:
            raw = json.loads(path.read_bytes())
            if (draws!=raw['draws'] or str(raw['case'])!=path.stem or
                    raw['seed']!=raw['case']+(6220102 if panel=='sealed' else 6789012)):
                raise ValueError(f'Inconsistent judging configuration for {path.name}.')
            record = {key:raw[key] for key in COLS[:-1]}
            record['course'] = raw['course']['courseId']
            for arm,name in zip(ARMS,('first','exact','tuned')):
                candidate = json.loads((folder/panel/name/path.name).read_bytes())
                if (candidate['case']!=raw['case'] or candidate['pick']!=raw['picks'][name]
                        or candidate['budget']!=raw['budget'] or candidate['style']!=raw['style']
                        or not 39998<=candidate['done']<=40000):
                    raise ValueError(f'Inconsistent selection for {arm} on {path.name}.')
                if arm=='current':
                    record['races'] = candidate['done']
                record[arm+'Pick'] = ' '.join(map(str,candidate['pick']))
                for metric,j in zip(METRICS,(0,1,3)):
                    record[arm+metric] = raw['wins'][name][j]
            records.append(record)
    return records


def promoted(rec, raw, comparison='custom'):
    """Verify all three reference replays before replacing only the requested arm."""
    if comparison not in ('event','custom') or raw.get('comparison','custom')!=comparison:
        raise ValueError('Wrong comparison for this candidate panel.')
    k = int(rec['case'])
    alternate = k>10000
    if (raw['case']!=k or raw['draws']!=int(rec['draws']) or raw['course']['courseId']!=int(rec['course'])
            or raw['seed']!=(5588227 if alternate else 5003271)+k
            or raw['rematch']!=(6789012 if alternate else 6220102)+k
            or not (40000 if comparison=='event' else 39998)<=raw['trials']<=40000):
        raise ValueError(f'Changed settings for {k}.')
    for arm in ARMS:
        if (raw['picks'][arm]!=list(map(int,rec[arm+'Pick'].split())) or
                [raw['wins'][arm][j] for j in (0,1,3)]!=[int(rec[arm+m]) for m in METRICS]):
            raise ValueError(f'Changed {arm} rematch for {k}.')
    name = 'tuned' if comparison=='event' else 'current'
    record = dict(rec)
    if name=='current':
        record['races'] = raw['trials']
    record[name+'Pick'] = ' '.join(map(str,raw['picks']['candidate']))
    for metric,j in zip(METRICS,(0,1,3)):
        record[name+metric] = raw['wins']['candidate'][j]
    return record


def candidates(folder, baseline, comparison='custom'):
    rows = load(baseline)
    if {p.name for p in folder.glob('*.json')}!={r['case']+'.json' for r in rows}:
        raise ValueError('Use the complete candidate panel.')
    records = []
    versions = set()
    for row in rows:
        raw = json.loads((folder/(row['case']+'.json')).read_bytes())
        versions.add((raw['model'],raw.get('worker'),raw.get('judge')))
        records.append(promoted(row,raw,comparison))
    if len(versions)!=1:
        raise ValueError('Mixed candidate models or simulator versions.')
    print('Candidate',*versions.pop())
    return records


def validate(rows):
    expected = {e*100+j for e in range(16,24) for j in range(49,97)}
    cases = {int(row['case']) for row in rows}
    by_course = defaultdict(int)
    for r in rows:
        k = int(r['case'])
        cm = int(r['cm'])
        n = int(r['draws'])
        travel = k>10000
        if (n!=(2048 if travel else 4096) or cm!=(k%10000)//100 or cm not in range(18 if travel else 16,24)
                or not 39998<=int(r['races'])<=40000 or int(r['style']) not in range(1,5)
                or not 1<=int(r['budget'])<=100000):
            raise ValueError(f'Unexpected trial for {k}.')
        if travel:
            by_course[int(r['course'])] += 1
        for arm in ARMS:
            chosen = list(map(int,r[arm+'Pick'].split()))
            if not chosen or len(chosen)!=len(set(chosen)) or min(chosen)<1:
                raise ValueError(f'Invalid checkout for {k}.')
            personal,team,empty = (int(r[arm+key]) for key in METRICS)
            if not (0<=personal<=team<=n and 0<=empty<=n):
                raise ValueError(f'Invalid counts for {k}.')
    if (len(cases)!=len(rows) or {k for k in cases if k<10000}!=expected
            or len(by_course)!=111 or set(by_course.values())!={2}):
        raise ValueError('Use the complete paired panels.')
    return rows


def load(path):
    with path.open(encoding='utf8',newline='') as f:
        return validate(list(csv.DictReader(f)))


def rate_matrix(rows):
    return np.asarray([[[int(r[arm+key])*100/int(r['draws']) for key in METRICS]
                        for arm in ARMS] for r in rows])


def intervals(rows,repeat):
    """CM panel resamples aces within event. Transfer resamples whole courses."""
    rng = np.random.default_rng(130516)
    x = rate_matrix(rows)
    delta = x[:,1:2,:]-x[:,[0,2],:]
    scores = np.zeros((repeat,6))
    if all(int(r['case'])>10000 for r in rows):
        groups = defaultdict(list)
        for i,r in enumerate(rows):
            groups[int(r['course'])].append(i)
        paired = np.array([delta[groups[key]].sum(axis=0) for key in sorted(groups)])
        strata = [paired]
    else:
        events = np.array([int(r['cm']) for r in rows])
        strata = [delta[events==e] for e in sorted(set(events))]
    for a in strata:
        m = len(a)
        weights = rng.multinomial(m,np.full(m,1/m),size=repeat)
        scores += weights@a.reshape(m,6)
    return np.quantile(scores.reshape(repeat,2,3)/len(rows),[.025,.975],axis=0)


def report(label,rows,repeat=0):
    x = rate_matrix(rows)
    print(label,len(x),'personal/team/empty',dict(zip(ARMS,x.mean(0).round(3).tolist())))
    if not repeat:
        return
    lo,hi = intervals(rows,repeat)
    for j,k in enumerate((0,2)):
        gain = x[:,1]-x[:,k]
        sign = np.sign(gain[:,0])
        counts = [int((sign==s).sum()) for s in (1,0,-1)]
        print('  vs',ARMS[k],gain.mean(0).round(3),'95%',lo[j].round(3),hi[j].round(3),'W/T/L',counts)
        events = np.array([int(r['cm']) for r in rows])
        leave_out = [gain[events!=e,0].mean() for e in sorted(set(events)) if np.any(events!=e)]
        if leave_out:
            print('  leave-one-event-out range',np.round([min(leave_out),max(leave_out)],3))


FIELD_ARMS = ('default','size','lineup')
FIELD_SIZES = (2,3,6,8,12,15,17,18)
FIELD_INFO = ('case','cm','size','allies','slots','style','budget','draws')
FIELD_METRICS = ('wins','team','time','place')


def field_records(folder):
    seals = set()
    for path in sorted(folder.glob('*.json')):
        raw = json.loads(path.read_bytes())
        if int(path.stem)!=raw['case'] or raw['panels']!=24 or set(raw['results'])!=set(FIELD_ARMS):
            raise ValueError('Invalid field report.')
        record = {k:raw[k] for k in FIELD_INFO}
        record['slots'] = ' '.join(map(str,raw['slots']))
        for name in FIELD_ARMS:
            result = raw['results'][name]
            seals.add((raw['worker'],raw['reference'],result['model']))
            if not 39998<=result['done']<=40000:
                raise ValueError('Unexpected search budget.')
            for key in FIELD_METRICS:
                record[name+'_'+key] = result[key]
            record[name+'_pick'] = ' '.join(map(str,result['pick']))
        yield record
    if len(seals)!=1:
        raise ValueError('Use one model, worker and reference for the full field check.')


def check_fields(rows):
    expected = {100*e+j:FIELD_SIZES[(e+j-1)%8] for e in range(18,24) for j in range(1,25)}
    if len(rows)!=len(expected) or {int(r['case']):int(r['size']) for r in rows}!=expected:
        raise ValueError('Expected 144 probes across six events and eight sizes.')
    for r in rows:
        n = int(r['size'])
        slots = list(map(int,r['slots'].split()))
        if (int(r['cm'])!=int(r['case'])//100 or int(r['draws'])!=512 or int(r['allies'])!=min(n-2,2)
                or len(slots)!=n-1 or not all(i in range(1,6) for i in slots)
                or not 1<=int(r['style'])<=5 or not 1<=int(r['budget'])<=100000):
            raise ValueError('Invalid probe or incomplete lineup.')
        for name in FIELD_ARMS:
            pick = list(map(int,r[name+'_pick'].split()))
            if (not pick or min(pick)<1 or len(set(pick))!=len(pick)
                    or not 0<=int(r[name+'_wins'])<=int(r[name+'_team'])<=512
                    or not 1<=float(r[name+'_place'])<=n or not 0<float(r[name+'_time'])<401):
                raise ValueError('Invalid checkout or rematch.')
    return rows


def field_report(rows,repeats):
    # Resample matched runner outcomes within event. Do not give large
    # fields or repeated seeds more weight. Each size occurs 3x per event.
    x = np.asarray([[[float(r[name+'_'+key]) for key in FIELD_METRICS]
                     for name in FIELD_ARMS] for r in rows])
    x *= np.asarray([100/512,100/512,1000,1])
    print('Expected field',len(x),'personal/team/ms/place',
          dict(zip(FIELD_ARMS,x.mean(axis=0).round(3).tolist())))
    events = np.asarray([int(r['cm']) for r in rows])
    sizes = np.asarray([int(r['size']) for r in rows])
    for j,k in ((1,0),(2,0),(2,1)):
        delta = x[:,j]-x[:,k]
        rng = np.random.default_rng(2211764)
        scores = np.zeros((repeats,len(FIELD_METRICS)))
        for event in sorted(set(events)):
            subset = delta[events==event]
            m = len(subset)
            scores += rng.multinomial(m,np.full(m,1/m),size=repeats)@subset
        lo,hi = np.quantile(scores/len(delta),[.025,.975],axis=0)
        changed = sum(set(r[FIELD_ARMS[j]+'_pick'].split())!=set(r[FIELD_ARMS[k]+'_pick'].split()) for r in rows)
        print(FIELD_ARMS[j],'vs',FIELD_ARMS[k],delta.mean(0).round(3),'95%',lo.round(3),hi.round(3),
              'different builds',changed,'W/T/L',[int((np.sign(delta[:,0])==d).sum()) for d in (1,0,-1)])
        for label,column in [('size',sizes),('event',events)]:
            print(label,{int(v):delta[column==v].mean(0).round(3).tolist() for v in sorted(set(column))})


PRESSURE_INFO = ('case','cm','course','style','budget','draws','debuffers')
PRESSURE_ARMS = ('auto','specified')
PRESSURE_METRICS = ('personal','team','empty','timed','estimate','done')


def pressure_records(folder):
    imports = set()
    for p in sorted(folder.glob('*.json')):
        raw = json.loads(p.read_bytes())
        row = {k:raw[k] for k in PRESSURE_INFO}
        if (p.stem!=f'{raw["case"]}-{raw["debuffers"]}' or set(raw['results'])!=set(PRESSURE_ARMS)
                or raw['seed']!=6554138+raw['case']+raw['debuffers']*100000):
            raise ValueError('Malformed endurance measurement.')
        for label in PRESSURE_ARMS:
            arm = raw['results'][label]
            imports.add((raw['model'],raw['worker'],raw['reference']))
            if arm['model']!=raw['model'] or arm['estimates'][raw['debuffers']]!=arm['estimate']:
                raise ValueError('Different model or wrong debuffer count.')
            row.update({label+'_'+key:arm[key] for key in PRESSURE_METRICS})
            row[label+'_pick'] = ' '.join(map(str,arm['pick']))
        yield row
    if len(imports)!=1:
        raise ValueError('Use the same models and reference simulator throughout the test.')


def check_pressure(rows):
    keys = set()
    for r in rows:
        k = int(r['case'])
        count = int(r['debuffers'])
        keys.add((k,count))
        if (k//100!=int(r['cm']) or int(r['draws'])!=4096 or not 1<=int(r['style'])<=4
                or not 0<int(r['budget'])<=100000):
            raise ValueError('Invalid endurance setup.')
        for label in PRESSURE_ARMS:
            pick = list(map(int,r[label+'_pick'].split()))
            if (not pick or len(set(pick))!=len(pick) or min(pick)<1 or
                    not 39998<=int(r[label+'_done'])<=40000 or
                    not 0<=int(r[label+'_personal'])<=int(r[label+'_team'])<=4096 or
                    not 0<=int(r[label+'_empty'])<=4096 or
                    any(not 0<=float(r[label+'_'+key])<=1 for key in ('estimate','timed'))):
                raise ValueError('Incomplete pressure rematch.')
    expected = {(100*e+j,3*((e+j+(j-1)//4)%2)) for e in range(18,24) for j in range(1,21)}
    expected.update((100*e+j,2) for e in range(18,24) for j in range(1,9))
    if keys!=expected or len(rows)!=len(expected):
        raise ValueError('Expected 120 primary and 48 secondary pressure cases.')
    return rows


def pressure_report(rows,repeats):
    # Do not combine the secondary observation of the same runner with
    # its primary measurement and bootstrap the rows as independent.
    for label,levels in [('primary',(0,3)),('none',(0,)),('three',(3,)),('secondary',(2,))]:
        records = [r for r in rows if int(r['debuffers']) in levels]
        x = np.asarray([[[float(r[arm+'_'+key]) for key in PRESSURE_METRICS[:5]]
                         for arm in PRESSURE_ARMS] for r in records])
        x *= np.array([100/4096]*3+[100.]*2)
        errors = abs(x[:,:,3:]-x[:,:,2,None])
        print(label,len(x),'personal/team/empty/timed/forecast',x.mean(0).round(3))
        print('Error of solo vs field exhaustion',errors.mean(0).round(3))
        d = x[:,1,:3]-x[:,0,:3]
        rng = np.random.default_rng(724198)
        scores = np.zeros((repeats,3))
        cm = np.asarray([int(r['cm']) for r in records])
        conditions = np.asarray([int(r['debuffers']) for r in records])
        for event in sorted(set(cm)):
            for count in levels:
                subset = d[(cm==event)&(conditions==count)]
                m = len(subset)
                scores += rng.multinomial(m,np.full(m,1/m),size=repeats)@subset
        ci = np.quantile(scores/len(d),[.025,.975],axis=0)
        changes = sum(set(r['auto_pick'].split())!=set(r['specified_pick'].split()) for r in records)
        print('Specified vs Auto',d.mean(0).round(3),'95%',ci.round(3),'changed',changes)
        print('By event',{int(e):d[cm==e].mean(0).round(3).tolist() for e in sorted(set(cm))})


def main():
    p = argparse.ArgumentParser(description=__doc__)
    source = p.add_mutually_exclusive_group()
    source.add_argument('--from-study',type=Path)
    source.add_argument('--from-candidate',type=Path,help='Complete --candidate results from validate-solo-search.py')
    source.add_argument('--from-event',type=Path,help='Complete --event-candidate results from validate-solo-search.py')
    p.add_argument('--baseline',type=Path,default=ROOT/'docs/advisor-solo-validation.csv')
    p.add_argument('--archive',type=Path)
    kind = p.add_mutually_exclusive_group()
    kind.add_argument('--fields',action='store_true',help='Use the separate field-size study and archive.')
    kind.add_argument('--pressure',action='store_true',help='Use the rival debuffer study and archive.')
    p.add_argument('--repeats',type=int,default=20000)
    args = p.parse_args()
    if args.repeats<1:
        p.error('Use at least one bootstrap replicate.')
    filename = 'advisor-solo-endurance.csv' if args.pressure else 'advisor-solo-fields.csv' if args.fields else 'advisor-solo-validation.csv'
    candidate = args.from_candidate or args.from_event
    if candidate and (args.fields or args.pressure or not args.archive
                      or args.archive.resolve()==args.baseline.resolve()):
        p.error('Supply a separate --archive for the event and alternate course comparison.')
    args.archive = args.archive or ROOT/'docs'/filename
    if args.fields or args.pressure:
        check,generate,summarize = ((check_fields,field_records,field_report) if args.fields else
                                    (check_pressure,pressure_records,pressure_report))
        if args.from_study:
            rows = check(list(generate(args.from_study)))
            with args.archive.open('w',encoding='utf8',newline='') as stream:
                writer = csv.DictWriter(stream,fieldnames=list(rows[0]),lineterminator='\n')
                writer.writeheader()
                writer.writerows(rows)
        with args.archive.open(encoding='utf8',newline='') as stream:
            summarize(check(list(csv.DictReader(stream))),args.repeats)
        return
    if args.from_study or candidate:
        comparison = 'event' if args.from_event else 'custom'
        records = validate(candidates(candidate,args.baseline,comparison) if candidate else measured(args.from_study))
        columns = [*COLS,*[a+k for a in ARMS for k in (*METRICS,'Pick')]]
        with args.archive.open('w',encoding='utf8',newline='') as stream:
            writer = csv.DictWriter(stream,fieldnames=columns,lineterminator='\n')
            writer.writeheader()
            writer.writerows(records)
    rows = load(args.archive)
    direct = [r for r in rows if int(r['case'])<10000]
    alt = [r for r in rows if int(r['case'])>10000]
    report('Event courses',direct,args.repeats)
    report('Unseen events',[r for r in direct if int(r['cm'])<18],args.repeats)
    report('Fresh runners on training events',[r for r in direct if int(r['cm'])>=18],args.repeats)
    report('Alternate courses',alt,args.repeats)
    for source in (direct,alt):
        for col in ('cm','style'):
            for v in sorted(set(r[col] for r in source)):
                report(f'{col} {v}',[r for r in source if r[col]==v])


if __name__=='__main__':
    main()
