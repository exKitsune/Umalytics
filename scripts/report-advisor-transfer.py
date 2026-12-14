"""Paired cross-course Advisor results. Requires only the CSV and NumPy."""
from argparse import ArgumentParser
from collections import defaultdict
import csv
import json
from pathlib import Path

import numpy as np


ROOT = Path(__file__).resolve().parents[1]/'docs'
METHODS = ('original','moe','control-solo','control-team','final-solo','final-team')
N = 4096


def group(k):
    if k <= 200:
        return 'earlier'
    return 'unseen courses' if k//100 < 18 else 'fresh runners'


def load(path):
    data = defaultdict(dict)
    labels = {}
    with path.open(encoding='utf8',newline='') as f:
        for row in csv.DictReader(f):
            k,name = int(row['case']),row['method']
            if name in data[k] or name not in METHODS:
                raise ValueError(f'Invalid or duplicate method {k} {name}')
            results = int(row['personal']),int(row['team'])
            if not 0<=results[0]<=results[1]<=N:
                raise ValueError(f'Invalid win counts for {k}')
            signature = tuple(row[x] for x in ('cm','style','card','digest','budget','train','held','inactive'))
            if signature != labels.setdefault(k,signature):
                raise ValueError(f'Mismatched inputs for {k}')
            if not 0<=int(row['spent'])<=int(row['budget']):
                raise ValueError(f'Purchase exceeds budget for {k}')
            data[k][name] = row
    for k,rows in data.items():
        if set(METHODS)-{'moe'}-set(rows):
            raise ValueError(f'Incomplete internal comparison for {k}')
        seen = {}
        for row in rows.values():
            key = row['raceSkills']
            v = row['personal'],row['team']
            if v != seen.setdefault(key,v):
                raise ValueError(f'Duplicate build with different results in case {k}')
    return data


def interval(delta):
    """Paired percentile bootstrap over aces. Each archived ace gets one vote."""
    x = np.asarray(delta)
    rng = np.random.default_rng(137621)
    draws = np.concatenate([rng.choice(x,(500,len(x))).mean(1) for _ in range(40)])
    return np.array([x.mean(), *np.quantile(draws,[.025,.975])])


def rates(data,keys,name,goal):
    return np.array([int(data[k][name][goal])*100/N for k in keys])


def changes(leader, challenger):
    """Rows are the reference winner. Columns are the alternative winner."""
    if len(leader)!=len(challenger):
        raise ValueError('Both builds must play exactly the same draws.')
    matrix = [0]*9
    for a,b in zip(leader, challenger):
        if not 0<=a<=2 or not 0<=b<=2:
            raise ValueError('Unknown winner in the paired evaluation.')
        matrix[int(a)*3+int(b)] += 1
    return matrix


WINNERS = ('rival', 'ally', 'self')
COLUMNS = [a+'_'+b for a in WINNERS for b in WINNERS]
COMPARISONS = (
    ('control-solo', 'final-solo'), ('control-team', 'final-team'),
    ('final-solo', 'final-team'), ('original', 'final-solo'), ('original', 'final-team'),
    ('moe', 'final-solo'), ('moe', 'final-team'),
)


def transitions(path, data, require=True):
    """Cross-check row and column totals against independent rematch counts."""
    out = {}
    with path.open(newline='',encoding='utf8') as f:
        for row in csv.DictReader(f):
            k = int(row['case'])
            a,b = row['baseline'],row['challenger']
            if k not in data or (a,b) not in COMPARISONS or (k,a,b) in out:
                raise ValueError(f'Unexpected or duplicate paired result for case {k}')
            m = [int(row[name]) for name in COLUMNS]
            if sum(m)!=N or min(m)<0:
                raise ValueError(f'Invalid paired counters for case {k}')
            for method,counts in ((a,[sum(m[j:j+3]) for j in (0,3,6)]),
                                  (b,[sum(m[j::3]) for j in range(3)])):
                line = data[k][method]
                if (counts[2]!=int(line['personal']) or N-counts[0]!=int(line['team'])):
                    raise ValueError(f'Paired results disagree with totals for {k} {method}')
            if data[k][a]['raceSkills']==data[k][b]['raceSkills'] and sum(m[::4])!=N:
                raise ValueError(f'Identical builds changed winners in case {k}')
            out[k,a,b] = m
    expected = {(k,a,b) for k,rows in data.items() for a,b in COMPARISONS if a in rows and b in rows}
    if require and set(out)!=expected:
        raise ValueError('Missing comparisons in the winner breakdown.')
    return out


def summarize_changes(data, matrices, keys, label):
    """Report mechanisms and uncertainty conditional on the source rosters."""
    print(f'\n{label}, average changes per 1,000 matched draws')
    for a,b in COMPARISONS:
        changed = [k for k in keys if (k,a,b) in matrices
                   and data[k][a]['raceSkills']!=data[k][b]['raceSkills']]
        if not changed:
            continue
        x = np.array([matrices[k,a,b] for k in changed])
        m = x.mean(axis=0)*1000/N
        gain,loss = m[1]+m[2],m[3]+m[6]
        print(f'  {b} vs {a}, {len(changed)} changed builds, '
              f'team wins gained {gain:.2f}, lost {loss:.2f}, '
              f'self replaced ally {m[5]:.2f}, ally replaced self {m[7]:.2f}')
        if (a,b)==('final-solo','final-team'):
            personal = rates(data,changed,b,'personal')-rates(data,changed,a,'personal')
            team = rates(data,changed,b,'team')-rates(data,changed,a,'team')
            for title,delta in [('personal',personal),('team',team)]:
                center,lo,hi = interval(delta)
                print(f'    {title} on changed builds {center:+.3f} pp [{lo:+.3f}, {hi:+.3f}]')


def event_uncertainty(data, keys, a, b, goal):
    """Give every course one vote and resample entire courses.

    A few very similar matches can make an ace-level interval look too
    precise for transfer to a new event. Print both views and the sensitivity
    to removing a single course. Eight events still make a small sample.
    """
    groups = defaultdict(list)
    for k in keys:
        groups[data[k]['original']['cm']].append(k)
    if len(groups)<3:
        return
    gaps = np.array([np.mean(rates(data,ids,a,goal)-rates(data,ids,b,goal))
                     for _,ids in sorted(groups.items())])
    center,lo,hi = interval(gaps)
    omit = (gaps.sum()-gaps)/(len(gaps)-1)
    print(f'  {len(groups)} events, equal weight {center:+.3f} pp [{lo:+.3f}, {hi:+.3f}], '
          f'omit one [{omit.min():+.3f}, {omit.max():+.3f}], '
          f'positive on {np.sum(gaps>0)} events')


def validate_panel(data):
    """Catch omissions and invalid counters before making a claim."""
    expected = set(range(1,201)) | {cm*100+j for cm in range(16,24) for j in range(1,49)}
    if set(data)!=expected:
        raise ValueError('Unexpected runner IDs or missing cases in the published panel.')
    for k,rows in data.items():
        event = int(rows['original']['cm'])
        if (k>200 and k//100!=event) or not 16<=event<=23:
            raise ValueError(f'Mismatched event for case {k}')
        site = k<=200 or 1601<=k<=1612 or 1701<=k<=1712
        if site != ('moe' in rows):
            raise ValueError(f'Unexpected comparison coverage for case {k}')
        for name,row in rows.items():
            if (bool(row['externalWR']) != (name=='moe') or
                    row['externalWR'] and not 0<=float(row['externalWR'])<=100):
                raise ValueError(f'Unexpected site result for case {k}')
            if name=='original' and int(row['budget'])!=int(row['spent']):
                raise ValueError(f'Original inventory underfunded for case {k}')
            if name in ('original','moe'):
                continue
            n = int(row['searchRaces'])
            if not 2<=n<=40000 or not 0<=int(row['searchPersonal'])<=int(row['searchTeam'])<=n:
                raise ValueError(f'Invalid search counters for case {k}')
        for method in ('final','control'):
            runner,team = rows[method+'-solo'],rows[method+'-team']
            if (int(runner['searchPersonal'])<int(team['searchPersonal'])
                    or int(team['searchTeam'])<int(runner['searchTeam'])
                    or runner['searchRaces']!=team['searchRaces']):
                raise ValueError(f'Mismatched finalists in case {k}')


def show(data,keys,title,site=False,full=False):
    keys = sorted(k for k in keys if not site or 'moe' in data[k])
    if not keys:
        return
    other = ('moe','moe') if site else ('control-solo','control-team')
    print(f'\n{title}, {len(keys)} aces')
    if full:
        for name in METHODS:
            if name=='moe' and not site:
                continue
            p,t = (rates(data,keys,name,g).mean() for g in ('personal','team'))
            print(f'{name:16s} {p:7.3f} personal  {t:7.3f} team')
    for a,b,g in [('final-solo',other[0],'personal'),('final-team',other[1],'team'),
                  *([('final-team','final-solo','team')] if full else [])]:
        delta = rates(data,keys,a,g)-rates(data,keys,b,g)
        mean,lo,hi = interval(delta)
        n = np.sum(delta>0),np.sum(delta==0),np.sum(delta<0)
        print(f'{a} minus {b}, {g} {mean:+.3f} pp [{lo:+.3f}, {hi:+.3f}]   {n[0]}/{n[1]}/{n[2]}')
        if full:
            event_uncertainty(data,keys,a,b,g)
    if full:
        same = sum(data[k]['final-team']['purchase']==data[k]['final-solo']['purchase'] for k in keys)
        print(f'Same recommendation for both objectives on {same} aces.')


def stability(data,keys):
    for method,g in [('final-solo','personal'),('final-team','team'),
                     ('control-solo','personal'),('control-team','team')]:
        search = np.array([int(data[k][method]['search'+g.title()])*100/
                           int(data[k][method]['searchRaces']) for k in keys])
        error = search-rates(data,keys,method,g)
        print(f'{method:14s} search minus rematch {error.mean():+.3f} pp, '
              f'median absolute gap {np.median(abs(error)):.3f} pp')


def repeated_searches(data, path):
    """Measure volatility using identical evaluation races across independent searches."""
    from itertools import combinations
    groups = defaultdict(dict)
    outcomes = {}
    with path.open(encoding='utf8',newline='') as f:
        for row in csv.DictReader(f):
            k, goal, seed = int(row['case']), row['goal'], int(row['seed'])
            if k not in data or goal not in ('solo','team') or seed in groups[k,goal]:
                raise ValueError(f'Invalid repeat for case {k}')
            ref = data[k]['final-'+goal]
            ids = tuple(sorted(map(int,row['purchase'].split())))
            score, n = int(row['finalist']), int(row['n'])
            w, t = int(row['personal']), int(row['team'])
            cost = int(row['spent'])
            if not (0<=w<=t<=N and 0<=score<=n and 0<n<=40000 and 0<=cost<=int(ref['budget'])
                    and row['cm']==ref['cm'] and ids and len(set(ids))==len(ids)):
                raise ValueError(f'Invalid repeated result for case {k}')
            if outcomes.setdefault((k,ids),(w,t,cost)) != (w,t,cost):
                raise ValueError(f'Non-reproducible rematch for case {k}')
            if seed==137621+k and (ids!=tuple(sorted(map(int,ref['purchase'].split())))
                or [w,t,cost,n,score]!=[int(ref[name]) for name in
                    ('personal','team','spent','searchRaces','searchPersonal' if goal=='solo' else 'searchTeam')]):
                raise ValueError(f'First search disagrees with the main panel for case {k}')
            groups[k,goal][seed] = (set(ids),100*(w if goal=='solo' else t)/N,100*score/n)
    keys = {k for k,_ in groups}
    if len(keys)!=24:
        raise ValueError('Expected 24 repeated shops')
    for goal in ('solo','team'):
        measurements = []
        for k in sorted(keys):
            values = groups[k,goal]
            if set(values)!={137621+k+i*298211 for i in range(3)}:
                raise ValueError(f'Incomplete repeated searches for case {k}')
            for (a,x,s),(b,y,t) in combinations(values.values(),2):
                measurements.append((a==b,len(a & b)/len(a | b),abs(x-y),abs(s-t)))
        same, shared, gap, internal = np.array(measurements).T
        print(f'{goal} repeats, {len(keys)} aces, {len(gap)} dependent pairs. '
              f'{int(same.sum())} identical, mean intersection/union {shared.mean():.3f}. '
              f'Median absolute gaps in search {np.median(internal):.3f} pp and '
              f'rematch {np.median(gap):.3f} pp, rematch p90 {np.percentile(gap,90):.3f} pp, '
              f'{int((gap<=1).sum())} rematches within a point.')


def finalist_sensitivity(path, data, *, fresh=False, shops=None):
    """Check the locked set of four finalists on a separate set of draws."""
    cases = defaultdict(list)
    with path.open(encoding='utf8',newline='') as f:
        for row in csv.DictReader(f):
            k = int(row['case'])
            if k not in data or row['cm']!=data[k]['original']['cm'] or (k>200)!=fresh:
                raise ValueError('Unexpected finalist shop')
            cases[k].append(row)
    if fresh:
        if len(cases)!=384 or set(cases)!={k for k in data if k>200}:
            raise ValueError('Expected all 384 fresh shops')
    else:
        with (ROOT/'advisor-transfer-variants.csv').open(encoding='utf8',newline='') as f:
            development = {int(r['case']) for r in csv.DictReader(f)}
        if len(cases)!=84 or set(cases)!=development:
            raise ValueError('Expected the same 84 development shops')
    results = []
    for k,rows in sorted(cases.items()):
        rows.sort(key=lambda r:(int(r['cost']),r['order']))
        if (len(rows)!=4 or {r['order'] for r in rows}!=set('ABCD') or
                len({r['purchase'] for r in rows})!=4 or len({r['raceSkills'] for r in rows})!=4):
            raise ValueError(f'Incomplete finalist comparison {k}')
        solo,team,s2,t2,n = (np.array([int(r[key]) for r in rows]) for key in
                             ('personal','team','personal2','team2','n'))
        place = np.array([float(r['place']) for r in rows])
        time = np.array([float(r['time']) for r in rows])
        if not (all(r['variant']=='final' and 0<=int(r['cost'])<=int(data[k]['original']['budget'])
                    for r in rows) and np.all((1<=place)&(place<=9)) and
                np.all(np.isfinite(time)&(time>0)) and n[0]>=2 and
                np.all(n==n[0]) and np.all((0<=solo)&(solo<=team)&(team<=n)) and
                np.all((0<=s2)&(s2<=t2)&(t2<=8192))):
            raise ValueError(f'Invalid finalist counts {k}')
        for method,values in (('solo',solo),('team',team)):
            ref = data[k]['final-'+method]
            j = int(values.argmax())
            if any(ref[main]!=rows[j][key] for key,main in
                   [('cost','spent'),('n','searchRaces'),('personal','searchPersonal'),
                    ('team','searchTeam'),('purchase','purchase'),('raceSkills','raceSkills')]):
                raise ValueError(f'Search mismatch {k} {method}')
        if shops:
            catalog = {i:(price,form,why) for i,price,form,why in shops[k]['items']}
            owned = data[k]['original']['raceSkills'].split()[0]
            for r in rows:
                paid = list(map(int,r['purchase'].split()))
                keep = set(paid)
                if (len(paid)!=len(keep) or not keep.issubset(catalog) or
                        any(catalog[i][2] for i in paid) or sum(catalog[i][0] for i in paid)!=int(r['cost'])
                        or [owned]+[str(v[1]) for i,v in catalog.items() if i in keep]!=r['raceSkills'].split()):
                    raise ValueError(f'Invalid contender purchase for case {k}')
        metrics = [team,solo,team+solo*.5,-place,-time]
        order = [v.argmax() for v in metrics]
        results.append([(int(t2[i])-t2[order[0]],int(s2[i])-s2[order[0]],i!=order[0],
                         int(t2.max())-t2[i]) for i in order])
    label = 'fresh' if fresh else 'development'
    print(f'\nFinalist sensitivity, {len(cases)} {label} shops, 8,192 new draws each')
    for j,title in enumerate(('Team','Runner','Team + 0.5 × Runner','Average place','Average time')):
        team,runner,changed,regret = np.asarray(results)[:,j,:].T
        delta,lo,hi = interval(team*100/8192)
        print(f'{title} vs Team, {int(changed.sum())} picks changed, '
              f'team {delta:+.3f} [{lo:+.3f}, {hi:+.3f}] pp, '
              f'personal {runner.mean()*100/8192:+.3f} pp, '
              f'gap to highest measured team WR {regret.mean()*100/8192:.3f} pp')
        if fresh and j==2:
            for cm in range(16,24):
                keep = np.asarray([k//100==cm for k in sorted(cases)])
                print(f'  CM{cm} blend, {int(changed[keep].sum())} changed, '
                      f'team {team[keep].mean()*100/8192:+.3f} pp, '
                      f'personal {runner[keep].mean()*100/8192:+.3f} pp')
    for key,target in [('team','team2'),('personal','personal2')]:
        gaps = []
        for rows in cases.values():
            chosen = max(rows,key=lambda r:int(r[key]))
            high = max(int(r[target]) for r in rows)
            gaps.append((high-int(chosen[target]))*100/8192)
        print(f'{key} leader, still first or tied {sum(v==0 for v in gaps)}/{len(gaps)}, '
              f'within 0.5 pp {sum(v<=.5 for v in gaps)}, within 1 pp {sum(v<=1 for v in gaps)}, '
              f'mean gap {np.mean(gaps):.3f} pp, p90 {np.quantile(gaps,.9):.3f} pp')
    return cases


def team_compare(data, path, *, planned=()):
    """Check the second simulator's integer totals separately from GlobalSim."""
    by_ace = defaultdict(dict)
    rooms = {}
    expected = {'original','moe','final-solo','final-team'}
    with path.open(encoding='utf8',newline='') as f:
        for row in csv.DictReader(f):
            k, name = int(row['case']),row['method']
            if k not in data or name not in expected or name in by_ace[k] or name not in data[k]:
                raise ValueError(f'Invalid independent comparison for case {k}')
            ref = data[k][name]
            wins, left, right, total, gain, loss = (int(row[x]) for x in
                ('personal','ally1','ally2','team','gained','lost'))
            n, seed, slot = int(row['rooms']),int(row['seed']),int(row['slot'])
            if not (n==2000 and seed==9246300+k and 1<=slot<=4 and
                    row['cm']==ref['cm'] and row['raceSkills']==ref['raceSkills'] and
                    min(wins,left,right,gain,loss)>=0 and wins+left+right==total<=n and
                    gain<=total and loss<=n-total):
                raise ValueError(f'Mismatched rooms, skills or winners for case {k}')
            info = (row['raceSkills'],wins,left,right,gain,loss)
            if rooms.setdefault((k,slot),info)!=info:
                raise ValueError(f'Inconsistent team slot for case {k}')
            by_ace[k][name] = dict(solo=wins, team=total, gained=gain, lost=loss)
    missing = set(planned)-by_ace.keys()
    if missing:
        raise ValueError(f'Missing planned Team Compare cases {sorted(missing)}')
    for k, rows in by_ace.items():
        if set(rows)!=expected:
            raise ValueError(f'Missing independent results for case {k}')
        base = rows['original']
        if base['gained'] or base['lost'] or any(
                row['team']-base['team'] != row['gained']-row['lost'] for row in rows.values()):
            raise ValueError(f'Team switches do not sum to the reported result for case {k}')
    print(f'\nTeam Compare, {len(by_ace)} aces, {len(rooms)*2000:,} external races')
    for label,keys in [('Planned',sorted(k for k in by_ace if 1<=k<=5)),
                       ('Additional',sorted(k for k in by_ace if k>5)),
                       ('Combined',sorted(by_ace))]:
        if not keys:
            continue
        for method,target,g in [('final-solo','personal','solo'),('final-team','team','team')]:
            cross = np.asarray([(by_ace[k][method][g]-by_ace[k]['moe'][g])/20 for k in keys])
            local = rates(data,keys,method,target)-rates(data,keys,'moe',target)
            mean,lo,hi = interval(cross)
            print(f'{label}, {len(keys)} {target} paired gaps. Team Compare {mean:+.3f} '
                  f'[{lo:+.3f}, {hi:+.3f}] pp, GlobalSim {local.mean():+.3f} pp, '
                  f'same sign {int((cross*local>0).sum())}, opposite {int((cross*local<0).sum())}, '
                  f'tie in either {int((cross*local==0).sum())}.')
    return by_ace


def repeated_site(path, data):
    """Check whether a fresh stream reverses the comparison on the same 24 aces."""
    observed = {}
    expected = [(cm*100+i) for cm in (16,17) for i in range(1,13)]
    with path.open(encoding='utf8',newline='') as f:
        for r in csv.DictReader(f):
            k,name = int(r['case']),r['method']
            if (k not in expected or k not in data or name not in ('moe','final-solo','final-team')
                    or name not in data[k] or (k,name) in observed):
                raise ValueError('Unexpected shop or duplicate in the site replication.')
            ref = data[k][name]
            if (r['raceSkills']!=ref['raceSkills'] or r['cm']!=ref['cm'] or int(r['rooms'])!=8192
                    or int(r['seed'])!=2723480+k or not 0<=int(r['personal'])<=int(r['team'])<=8192):
                raise ValueError(f'Outcome or input mismatch for case {k}.')
            observed[k,name] = r
    if len(observed)!=3*len(expected):
        raise ValueError('Incomplete site replication.')
    for k in expected:
        same = {}
        for name in ('moe','final-solo','final-team'):
            row = observed[k,name]
            counts = (row['personal'],row['team'])
            if same.setdefault(row['raceSkills'],counts)!=counts:
                raise ValueError(f'Identical builds report different outcomes in {k}.')
    for name,stat in [('final-solo','personal'),('final-team','team')]:
        a = np.array([int(data[k][name][stat])-int(data[k]['moe'][stat]) for k in expected])
        b = np.array([int(observed[k,name][stat])-int(observed[k,'moe'][stat]) for k in expected])
        for draws,arr in ((8192,b),(12288,a+b)):
            mean,lo,hi = interval(100*arr/draws)
            print(f'Site replication, {draws} rooms, {stat} {mean:+.3f} [{lo:+.3f}, {hi:+.3f}] pp')


def inspect_shops(path, data):
    """Check SP costs and race forms without a copy of the full game archive."""
    shops = {}
    with path.open(encoding='utf8',newline='') as f:
        for r in csv.DictReader(f):
            k = int(r['case'])
            if k in shops or k not in data:
                raise ValueError(f'Unexpected shop {k}')
            original = data[k]['original']
            def ids(line):
                return list(map(int,line.split()))
            owned = ids(r['owned'])
            offers,prices,forms = (ids(r[name]) for name in ['offers','prices','forms'])
            reasons = r['conflicts'].split('|')
            stats = [int(r[name]) for name in ('speed','stamina','power','guts','wisdom')]
            grades = [r[name] for name in ('distance','surface','style')]
            if (any(r[name]!=original[name] for name in ('cm','card','budget')) or len(owned)!=1
                    or min(stats)<=0 or any(g not in ('A','S') for g in grades)
                    or len(offers)!=len(set(offers)) or len(forms)!=len(set(forms)) or min(prices)<0
                    or not len(offers)==len(prices)==len(forms)==len(reasons)):
                raise ValueError(f'Invalid shop metadata or prices for {k}')
            catalog = dict(zip(offers,zip(prices,forms,reasons)))
            for name,result in data[k].items():
                paid = ids(result['purchase'])
                keep = set(paid)
                if (len(paid)!=len(keep) or not keep.issubset(catalog)
                        or sum(catalog[i][0] for i in paid)!=int(result['spent'])
                        or owned+[v[1] for i,v in catalog.items() if i in keep]!=ids(result['raceSkills'])):
                    raise ValueError(f'Checkout mismatch for {name} in case {k}')
                inactive = sum(bool(catalog[i][2]) for i in paid)
                if ((name=='original' and inactive!=int(result['inactive'])) or
                        (name not in ('original','moe') and inactive)):
                    raise ValueError(f'Conflict mismatch for {name} in case {k}')
            shops[k] = dict(stats=stats,grades=grades,items=[
                [i,price,form,why] for i,(price,form,why) in catalog.items()])
    if shops.keys()!=data.keys():
        raise ValueError('Missing shops')
    print(f'Checked offers, costs and race forms for {len(shops)} shops')
    return shops


def viewer(destination, data, matrices, partial, external=None, shops=None, finalists=None):
    """One offline file, with no remote requests or account metadata."""
    import sys
    sys.path.insert(0, str(ROOT.parent/'desktop'))
    from advisor_interval import paired_win_interval
    metadata = json.loads((ROOT.parent/'public/data/metadata.json').read_bytes())

    def bounds(counts):
        # Compare both objectives for each pair on this ace. Round outwards.
        out = {}
        for key, plus, minus in (('solo', counts[2]+counts[5], counts[6]+counts[7]),
                                 ('team', counts[1]+counts[2], counts[3]+counts[6])):
            lo, hi = paired_win_interval(plus, minus, N, alpha=.05/(2*len(COMPARISONS)))
            out[key] = [int(np.floor(10000*lo))/100, int(np.ceil(10000*hi))/100]
        return out
    names = metadata['skillNames']
    rows, skills = [], set()
    for k, values in sorted(data.items()):
        original = values['original']
        outfit = int(original['card'])
        options = {}
        for key, line in values.items():
            ids = list(map(int, line['raceSkills'].split()))
            skills.update(ids)
            options[key] = dict(sp=int(line['spent']), skills=ids,
                                solo=int(line['personal']), team=int(line['team']))
            if shops:
                options[key]['purchases'] = list(map(int,line['purchase'].split()))
            if line['externalWR']:
                options[key]['site'] = float(line['externalWR'])
        bench = []
        for candidate in (finalists or {}).get(k,()):
            ids = list(map(int, candidate['raceSkills'].split()))
            skills.update(ids)
            bench.append(dict(order=candidate['order'], skills=ids,
                              **{s:int(candidate[s]) for s in ('cost','n','personal','team','personal2','team2')}))
        if shops:
            for offer,_,form,_ in shops[k]['items']:
                skills.update((offer,form))
        rows.append(dict(k=k, cm=int(original['cm']), style=original['style'], shop=(shops or {}).get(k),
                         name=metadata['characters'].get(str(outfit//100), f'#{outfit}'),
                         card=metadata['outfits'].get(str(outfit), ''),
                         incompatible=int(original['inactive']), budget=int(original['budget']),
                         builds=options, comparison=(external or {}).get(k), bench=bench,
                         ranges={a+'|'+b: bounds(matrices[k,a,b]) for a,b in COMPARISONS if (k,a,b) in matrices},
                         shifts={a+'|'+b: matrices[k,a,b] for a,b in COMPARISONS if (k,a,b) in matrices}))
    dataset = dict(rows=rows, runs=N, partial=partial,
                   names={i:names.get(str(i),str(i)) for i in sorted(skills)})
    payload = json.dumps(dataset, ensure_ascii=False, separators=(',', ':')).replace('<', r'\u003c')
    template = Path(__file__).with_name('advisor-results.html').read_text(encoding='utf8')
    if template.count('/*REPORT_DATA*/') != 1:
        raise ValueError('Expected one data placeholder.')
    destination.write_text(template.replace('/*REPORT_DATA*/', payload), encoding='utf8')


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--results',type=Path,default=ROOT/'advisor-transfer.csv')
    parser.add_argument('--details',action='store_true')
    parser.add_argument('--repeat',type=Path,help='Check the 24 fresh website purchases with a second seed stream')
    parser.add_argument('--html',type=Path,help='Write a self-contained comparison viewer')
    parser.add_argument('--shops',type=Path,help='Audit the shop for each ace and show prices and stats in the viewer')
    parser.add_argument('--finalists',type=Path,help='Judge all four finalists on development aces')
    parser.add_argument('--ranking',type=Path,help='Test the same four-way decision on fresh aces')
    parser.add_argument('--external',type=Path,help='Independent Team Compare rooms')
    parser.add_argument('--seeds',type=Path,help='Independent searches on the same shops')
    parser.add_argument('--changes',type=Path,help='Winner transition counts from the same rematches')
    parser.add_argument('--subset',action='store_true',help='Allow a partial panel for replay tests')
    args = parser.parse_args()
    data = load(args.results)
    if not args.subset:
        validate_panel(data)
    shops = inspect_shops(args.shops,data) if args.shops else None
    fresh = sorted(k for k in data if k>200)
    old = sorted(k for k in data if k<=200)
    unseen = [k for k in fresh if group(k)=='unseen courses']
    show(data,fresh,'Fresh test',full=True)
    show(data,unseen,'Courses excluded from training',full=True)
    show(data,old,'Earlier cases',full=True)
    show(data,old,'Earlier cases against uma.moe',site=True,full=True)
    show(data,fresh,'Fresh cases against uma.moe',site=True,full=True)
    if args.details:
        show(data,old+fresh,'All site cases including development',site=True,full=True)
    if fresh:
        stability(data,fresh)
    external = None
    if args.external:
        planned = () if args.subset else json.loads((ROOT/'advisor-transfer-plan.json').read_bytes())['siteCompare']
        external = team_compare(data,args.external,planned=planned)
    path = args.changes or args.results.with_name(args.results.stem+'-changes.csv')
    if args.html or not args.subset or args.changes or path.exists():
        matrices = transitions(path,data)
        summarize_changes(data,matrices,fresh,'Fresh aces')
        summarize_changes(data,matrices,old,'Earlier aces')
    finalists = {}
    if args.finalists:
        finalists.update(finalist_sensitivity(args.finalists,data,shops=shops))
    if args.ranking:
        finalists.update(finalist_sensitivity(args.ranking,data,fresh=True,shops=shops))
    if args.repeat:
        repeated_site(args.repeat,data)
    if args.seeds:
        repeated_searches(data,args.seeds)
    if args.html:
        viewer(args.html, data, matrices, args.subset, external, shops, finalists)
    if args.details:
        for label,scope in [('Fresh',fresh),('Earlier',old)]:
            clean = [k for k in scope if data[k]['original']['inactive']=='0']
            show(data,clean,label+' without incompatible originals')
            show(data,clean,label+' without incompatible originals against uma.moe',site=True)
            for by in ('cm','style'):
                for name in sorted({data[k]['original'][by] for k in scope}):
                    keys = [k for k in scope if data[k]['original'][by]==name]
                    show(data,keys,f'{label} {by} {name}')
                    show(data,keys,f'{label} {by} {name} against uma.moe',site=True)


if __name__ == '__main__':
    main()
