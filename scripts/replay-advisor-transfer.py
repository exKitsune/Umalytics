"""Verify and replay the archived cross-event Advisor experiment offline.

Read the same pinned fields used to generate training examples, then verify
the pre-declared evaluation split, the SP ledger and the published results.
No personal save, credential or API request is needed.
"""
import argparse
from collections import defaultdict
from contextlib import contextmanager
import csv
from importlib.util import module_from_spec, spec_from_file_location
from itertools import islice
from pathlib import Path
import random
import shutil
import sys
import tempfile


def script(name):
    spec = spec_from_file_location(name, Path(__file__).with_name(name+'.py'))
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


summary = script('report-advisor-transfer')
sample = script('sample-advisor-purchases')
old = script('replay-advisor-repurchase')
from advisor_comparison import Comparison
from advisor_opponents import OpponentStudy
from advisor_optimizer import optimize


def inputs(args, event, archived, refs, master):
    course = sample.settings(event)
    data = sample.read(sample.archive(args, event))
    train, held, fresh, _ = sample.split(event, data, args.historical)
    if course['courseId'] != data['meta']['courseId']:
        raise ValueError(f'Unexpected course for CM{event}')
    if 18 <= event <= 23:
        teams, original_train, _ = old.field(args.source, args.historical, archived, event)
        for k, record in archived.items():
            if int(record['cm']) != event:
                continue
            team = teams[int(record['trio'])]
            slot = int(record['slot'])
            shop = old.make_shop(k, record, team[slot], master['career'], master['skills'], refs, course)
            yield k, team, slot, shop, original_train if event == 23 else train, held, course
    new = sample.contestants(event, fresh, course, refs, master, False)
    for k, team, slot, shop in islice(new, 48):
        yield k, team, slot, shop, train, held, course


def legal(k, shop, master, selected, check):
    offered = {c['id']:c for c in shop['choices']}
    result = {}
    if len({r['method'] for r in selected}) != len(selected):
        raise ValueError(f'Duplicate method for case {k}')
    original = next(r for r in selected if r['method']=='original')
    inactive = sum(bool(offered[i]['conflict']) for i in old.numbers(original['purchase']))
    for row in selected:
        ids = old.numbers(row['purchase'])
        if (len({offered[i]['group'] for i in ids})!=len(ids)
                or int(row['inactive'])!=inactive
                or int(row['spent'])>shop['budget']
                or row['method'] not in ('original','moe') and any(offered[i]['conflict'] for i in ids)):
            raise ValueError(f'Invalid purchase or conflict count for case {k}')
        if sum(offered[i]['price'] for i in ids) != int(row['spent']):
            raise ValueError(f'Purchase price changed for case {k}')
        focal, _ = sample.evolution_plan(shop, ids, master['career'], master['skills'])
        key = tuple(sample.ids(focal))
        if list(key) != old.numbers(row['raceSkills']):
            raise ValueError(f'Race skills changed for case {k}')
        if row['method'] == 'original' and (sorted(key) != sorted(sample.ids(check))
                                              or int(row['spent']) != shop['budget']):
            raise ValueError(f'Case {k} cannot recover its source inventory')
        result.setdefault(key, focal)
    return result


def replay(k, rows, builds, ctx, params, mates, held, matrices, *, secondary=False):
    runtime, refs, templates = ctx
    n, seed = (8192, 2723480+k) if secondary else (4096, 2480920+k)
    p = dict(params, goal='solo', optimize=False, seed=seed, raceCount=max(5500, n*len(builds)))
    races = sample.Races(runtime, refs, p, {}, sample.metric, lambda: None, templates)
    deck = sample.TeamDeck(held['teams'], seed+338)
    rng = random.Random(seed)
    try:
        counts = [[0, 0] for _ in builds]
        wins = [bytearray() for _ in builds]
        for start in range(0,n,4096):
            tasks = [(focal, *draw) for j in range(start,min(start+4096,n))
                     for draw in [sample.draw_lineup(rng, deck, mates, [], (), j)]
                     for focal in builds.values()]
            for j, (won, place, *_) in enumerate(races.resolve(races.submit(tasks), 0)):
                wins[j%len(builds)].append(2 if place==0 else int(won))
                score = counts[j%len(builds)]
                score[0] += int(place == 0)
                score[1] += int(won)
        final = dict(zip(builds, counts))
        paired = dict(zip(builds, wins))
        masks = {r['method']:paired[tuple(old.numbers(r['raceSkills']))] for r in rows}
        for a,b in (() if secondary else summary.COMPARISONS):
            if a in masks and b in masks and summary.changes(masks[a],masks[b])!=matrices[k,a,b]:
                raise ValueError(f'Case {k} changed its paired outcomes for {a} and {b}.')
        for row in rows:
            key = tuple(old.numbers(row['raceSkills']))
            if final[key] != [int(row['personal']), int(row['team'])]:
                raise ValueError(f'Case {k} changed its rematch wins for {row["method"]}')
        if sum(races.counts.values()) != n*len(builds):
            raise ValueError(f'Incomplete rematch for case {k}')
    finally:
        races.close()


def search(k, rows, ctx, params, mates, shop, train, master, adaptive, finalists=()):
    runtime, refs, templates = ctx
    p = dict(params, goal='solo', optimize=True, seed=137621+k, budget=40000, searchMode='thorough')
    races = sample.Races(runtime, refs, p, {}, sample.metric, lambda: None, templates)
    try:
        if not races.can_observe or adaptive and not races.aligned:
            raise ValueError('Replay requires the matching Advisor simulator bundle.')
        races.opponents = OpponentStudy(train, p, shop)
        _, panel, _, _ = optimize(races, shop, master['career'], master['skills'], p, train['teams'],
                                  mates, [], lambda *args: None, collect=Comparison, adaptive=adaptive, align_final=False)
        builds = [r for r in panel.finish() if r['label'].startswith('Build ')]
        method = 'final' if adaptive else 'control'
        if sum(races.counts.values()) != 40000:
            raise ValueError(f'Case {k} did not use the entire search allowance.')
        if adaptive and finalists:
            for row in finalists:
                b = next(r for r in builds if r['label']=='Build '+row['order'])
                if (sorted(b['ids'])!=sorted(old.numbers(row['purchase'])) or
                        any(b[name]!=int(row[key]) for name,key in
                            [('cost','cost'),('samples','n'),('solo','personal'),('team','team')]) or
                        abs(b['mean']-float(row['place']))>1e-8 or
                        abs(b['finishTime']-float(row['time']))>1e-8):
                    raise ValueError(f'Case {k} changed a finalist.')
        for goal in ('solo', 'team'):
            target = next(r for r in rows if r['method'] == method+'-'+goal)
            best = min(builds, key=lambda r: (-r[goal], r['cost'], r['label']))
            if (sorted(best['ids']) != sorted(old.numbers(target['purchase']))
                    or best['solo'] != int(target['searchPersonal'])
                    or best['team'] != int(target['searchTeam'])
                    or best['samples'] != int(target['searchRaces'])):
                raise ValueError(f'Case {k} changed its {method} {goal} recommendation.')
    finally:
        races.close()


@contextmanager
def offline(source):
    with tempfile.TemporaryDirectory(prefix='advisor-replay-') as tmp:
        for name in ('data', 'engine-skill-catalogs'):
            if (source/name).is_dir():
                shutil.copytree(source/name, Path(tmp)/name)
        app = sample.Service(Path(tmp), no_proxy=True)
        try:
            _, runtime = app.sandbox.installed()
            yield runtime, sample.references(runtime), app.game_race_data.read()
        finally:
            app.shutdown(False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('fields', type=Path)
    parser.add_argument('--historical', type=Path, required=True)
    parser.add_argument('--cases', type=int, nargs='+')
    parser.add_argument('--search', nargs='+', choices=['control', 'final'], default=[])
    parser.add_argument('--replay', action='store_true')
    parser.add_argument('--changes', type=Path)
    parser.add_argument('--repeat', type=Path,help='Replay second-seed site checks instead of the primary rematch')
    parser.add_argument('--finalists', type=Path, nargs='+',
                        help='Also check published four-way comparisons for these cases.')
    parser.add_argument('--results', type=Path, default=sample.ROOT/'docs/advisor-transfer.csv')
    args = parser.parse_args()
    archive = {int(r['case']):r for r in old.rows('-shops')}
    rows = defaultdict(list)
    with args.results.open(encoding='utf8', newline='') as f:
        for row in csv.DictReader(f):
            rows[int(row['case'])].append(row)
    ranking = defaultdict(list)
    for panel in args.finalists or []:
        with panel.open(encoding='utf8', newline='') as f:
            for row in csv.DictReader(f):
                ranking[int(row['case'])].append(row)
    if args.finalists and (not ranking or not set(ranking).issubset(rows)):
        raise ValueError('No matching finalist comparisons.')
    repeated = defaultdict(list)
    if args.repeat:
        summary.repeated_site(args.repeat,summary.load(args.results))
        with args.repeat.open(encoding='utf8',newline='') as f:
            for row in csv.DictReader(f):
                repeated[int(row['case'])].append(row)
    matrices = None
    if args.replay and not repeated:
        path = args.changes or args.results.with_name(args.results.stem+'-changes.csv')
        matrices = summary.transitions(path,summary.load(args.results))
    todo = set(args.cases or repeated or ranking or rows)
    if args.repeat and not todo.issubset(repeated):
        raise ValueError('No second-seed data for the requested case.')
    if args.finalists and not todo.issubset(ranking):
        raise ValueError('Missing requested finalist comparisons.')
    if not todo or not todo.issubset(rows):
        raise ValueError('Select cases with published results.')
    events = {int(rows[k][0]['cm']) for k in todo}
    with offline(args.source) as (runtime, refs, master):
        for event in sorted(events):
            templates = None
            for k, team, slot, shop, train, held, course in inputs(args, event, archive, refs, master):
                if k not in todo:
                    continue
                if any(r['digest'] != held['meta']['digest'] or int(r['budget']) != shop['budget']
                       or int(r['train']) != len(train['teams']) or int(r['held']) != len(held['teams'])
                       for r in rows[k]):
                    raise ValueError(f'Dataset or price changed in case {k}')
                if not templates and (args.replay or args.search):
                    templates = sample.Templates(refs, compact_only=True)
                    templates.load(train['teams'], course)
                    templates.load(held['teams'], course)
                ctx = runtime, refs, templates
                mates = team[:slot]+team[slot+1:]
                if any(int(r['card']) != team[slot]['uma']['cardId'] for r in rows[k]):
                    raise ValueError(f'Outfit changed for case {k}')
                if any(r['style'] != ('Nige','Senko','Sashi','Oikomi')[team[slot]['strategy']-1] for r in rows[k]):
                    raise ValueError(f'Strategy changed for case {k}')
                params = dict(course=course, field=train['meta']['digest'], role='ace', mood=5, randomMood=False,
                              ids=[], allies=[None, None], event=f'cm{event}', stress=0)
                builds = legal(k, shop, master, rows[k], team[slot])
                if args.replay and repeated:
                    subset = {tuple(old.numbers(row['raceSkills'])) for row in repeated[k]}
                    check = {key:v for key,v in builds.items() if key in subset}
                    replay(k, repeated[k], check, ctx, params, mates, held, None, secondary=True)
                elif args.replay:
                    replay(k, rows[k], builds, ctx, params, mates, held, matrices)
                if k in ranking:
                    final = ranking[k]
                    if (len(final)!=4 or {r['order'] for r in final}!=set('ABCD') or
                            any(int(r['cm'])!=event or r['variant']!='final' for r in final)):
                        raise ValueError(f'Invalid shortlist in case {k}')
                    base = next(r for r in rows[k] if r['method']=='original')
                    more = [dict(r, method=r['order'], spent=r['cost'], inactive=base['inactive'],
                                 personal=r['personal2'], team=r['team2']) for r in final]
                    checked = legal(k, shop, master, [base,*more], team[slot])
                    group = {tuple(old.numbers(r['raceSkills'])) for r in more}
                    if len(group)!=4:
                        raise ValueError(f'Repeated finalist in case {k}')
                    if args.replay:
                        choices = {key:value for key,value in checked.items() if key in group}
                        replay(k, more, choices, ctx, params, mates, held, None, secondary=True)
                for method in args.search:
                    search(k, rows[k], ctx, params, mates, shop, train, master, method=='final',
                           ranking.get(k,()))
                print('Verified', k, 'CM', event, len(builds), 'distinct builds', flush=True)
                todo.remove(k)
    if todo:
        raise ValueError(f'Cases missing from original inputs {sorted(todo)}')


if __name__ == '__main__':
    main()
