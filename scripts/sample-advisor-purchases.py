"""Make an offline training corpus from archived public CM snapshots.

This uses the installed local simulator, never the live API or player saves.
Training runners, search trios, evaluation runners and evaluation trios are
disjoint within each event. The earlier 200 repurchase cases stay separate.
"""
import argparse
import csv
import json
from pathlib import Path
import random
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'desktop'))
from advisor_batch import Races, Templates
from advisor_context import field_profile
from advisor_optimizer import draw_lineup, metric
from advisor_plans import evolution_plan
from advisor_sampling import TeamDeck
from advisor_settings import configure
from career_shops import PRACTICE_OFFERS, STYLE_OFFERS, fingerprint, offered_tiers
from engine_skill_catalog import references
from service import Service


def read(file):
    return json.loads(file.read_bytes())


def write(file, obj):
    file.parent.mkdir(exist_ok=True, parents=True)
    staging = file.with_suffix('.pending')
    staging.write_text(json.dumps(obj, separators=(',', ':'), ensure_ascii=False), encoding='utf8')
    staging.replace(file)


def ids(p):
    return [s['id'] for s in p['uma']['skills']]


def signature(team):
    return tuple(sorted((p['uma']['cardId'], tuple(sorted(p['uma']['stats'].items())),
                         p['strategy'], tuple(sorted(ids(p)))) for p in team))


def checked_partitions(train, held, fresh, probes):
    """Catch duplicate lineups and copied builds before learning or testing.

    The public snapshots lack a reliable permanent player identifier. Match
    outfit, strategy, stat line and inventory, even in a different trio.
    """
    seen = set()
    for part in (train, held, fresh, probes):
        entrants = set()
        for team in part['teams']:
            for entry in signature(team):
                if entry in seen:
                    raise ValueError('Duplicated build across event partitions.')
                entrants.add(entry)
        seen.update(entrants)
    return train, held, fresh, probes


def split(event, data, historical):
    """Reproduce the archived splits. Never fit on the sealed opponents."""
    rng = random.Random(170451+event)
    teams = data['teams']
    if data['meta']['digest'] != fingerprint(teams):
        raise ValueError('Team digest does not match the snapshot.')
    excluded = set()
    if event == 23:
        # The earliest matched experiment sampled its 8,192 opponents
        # before the remaining seventy aces were drawn. Preserve that set.
        with (ROOT/'docs/advisor-repurchase-shops.csv').open(encoding='utf8', newline='') as f:
            rows = [r for r in csv.DictReader(f) if int(r['cm']) == event]
        if {r['digest'] for r in rows} != {data['meta']['digest']}:
            raise ValueError('The historical CM23 split requires the original snapshot.')
        first = {int(r['trio']) for r in rows if int(r['case']) <= 30}
        used = {int(r['trio']) for r in rows}
        available = [i for i in range(len(teams)) if i not in first]
        valid = set(random.Random(137621+event*4).sample(available, 8192))
        if valid & used:
            raise ValueError('Repurchase cases overlap the reference panel.')
        pool = [i for i in available if i not in valid and i not in used]
        rng.shuffle(pool)
        fresh, probes, train = pool[:500], pool[500:1200], pool[1200:]
    else:
        if 18 <= event <= 22:
            old = read(historical/f'advisor-cm{event}.json')
            excluded = {signature(t) for t in old['teams']}
        pool = []
        for i, t in enumerate(teams):
            key = signature(t)
            if key not in excluded:
                pool.append(i)
                excluded.add(key)
        rng.shuffle(pool)
        count = min(600, len(pool)//8)
        n = min(8192, (len(pool)-2*count)//2)
        fresh, probes = pool[:count], pool[count:2*count]
        valid, train = pool[2*count:2*count+n], pool[2*count+n:]
    if len(train) < 32 or not fresh or not probes or len(valid) < 32:
        raise ValueError('Too few distinct teams for independent training and validation.')
    def subset(index):
        return dict(teams=[teams[i] for i in index], meta=data['meta'],
                    records=[data['records'][i] for i in index] if data.get('records') else [])
    return checked_partitions(subset(sorted(train)), subset(sorted(valid)), subset(fresh), subset(probes))


def shop_for(case, p, course, refs, master):
    """Reprice the original inventory with zero hints and add alternatives."""
    career, meta = master['career'], master['skills']
    skills = career['skills']
    u = p['uma']
    original = set(ids(p))
    native = [s for s in u['skills'] if 100000 <= s['id'] < 200000]
    if len(native) != 1 or native[0]['level'] != 5 or 202051 in original:
        return None
    evo = {career['evolutions'][str(i)]['gold']: i for i in original if str(i) in career['evolutions']}
    paid = original - set(evo.values()) - {native[0]['id']} | set(evo)
    if not all(skills.get(str(i), {}).get('cost') for i in paid):
        return None
    track = refs.course_data[str(course['courseId'])]
    extras = set(PRACTICE_OFFERS+STYLE_OFFERS[p['strategy']-1])
    extras.update((200022, 200032, 200182, 200962, 200382, 201611, 202531, 201571, 200212, 201661, 200492))
    extras.update(((201012, 201022), (201032, 201042), (201102, 201112), (201172, 201182))[track['distanceType']-1])
    offers = paid | {i for i in extras if skills.get(str(i), {}).get('cost')}
    floors = {}
    for i in offers:
        definition = skills[str(i)]
        group = definition['group']
        floors[group] = max(floors.get(group, 0), definition['order'])
    hints = {(g, r): 0 for g in floors for r in (1, 2)}
    choices = [dict(c, evo=None, extra=c['id'] not in paid)
               for c in offered_tiers(career, set(), hints, False, set(), set())
               if skills[str(c['id'])]['order'] <= floors[c['group']]]
    if not offers <= {c['id'] for c in choices} or len({c['group'] for c in choices if not c['extra']}) != len(paid):
        return None
    focal = dict(p, uma=dict(u, skills=native))
    shop = dict(practice=str(case), pending=True, fast=False, rank=5, key=str(case),
                budget=sum(c['price'] for c in choices if not c['extra']), choices=choices,
                owned=ids(focal), focal=focal, counters=[], progress=[],
                proven=[g for i in evo.values() for g in career['evolutions'][str(i)]['groups']])
    shop = configure(shop, {}, career, meta, refs.skill_data, course, track)
    bought = evolution_plan(shop, list(paid), career, meta)[0]
    if set(ids(bought)) != original or any(c['conflict'] == 'Unsupported' for c in shop['choices']):
        return None
    if len({meta[str(evo.get(c['id'], c['id']))]['name'] for c in choices}) != len(choices):
        return None
    return shop


def contestants(event, pool, course, refs, master, training):
    by_style = {i: [] for i in range(1, 5)}
    for team in pool['teams']:
        for j, p in enumerate(team):
            if (p.get('debuffer') or p['strategy'] not in by_style or len(ids(p)) < 13 or
                    not all(p[key] in ('A', 'S') for key in ('distance', 'surface', 'strategyAptitude'))):
                continue
            by_style[p['strategy']].append((team, j, p))
    used = set()
    while any(by_style.values()):
        for candidates in by_style.values():
            while candidates:
                team, j, p = candidates.pop()
                if id(team) in used:
                    continue
                k = (event+30*training)*100+len(used)+1
                shop = shop_for(k, p, course, refs, master)
                if shop:
                    used.add(id(team))
                    yield k, team, j, shop
                    break


def inventories(p, shop, rng, master):
    # Keep these draws interleaved with the first field stream so the
    # schedule remains replayable from the runner's seed alone.
    yield p
    choices = [c for c in shop['choices'] if not c['conflict']]
    for i in range(1, 5):
        def score(c):
            types = {e['type'] for b in master['skills'][str(c['forms'][0])]['branches'] for e in b['effects']}
            weight = 1 if c['extra'] else 1.55
            if 9 in types:
                weight *= (0, 0, 5, .15, 1)[i]
            if 31 in types:
                weight *= (0, 1, 1, .65, 1.7)[i]
            return weight*rng.uniform(.35, 1.65)
        ranked = sorted(((score(c), c['id'], c) for c in choices), reverse=True)
        left = shop['budget']*(1 if i != 3 else .84)
        taken, pick = set(), []
        for value, sid, c in ranked:
            if c['group'] not in taken and value > 0 and c['price'] <= left:
                taken.add(c['group'])
                left -= c['price']
                pick.append(sid)
        yield evolution_plan(shop, pick, master['career'], master['skills'])[0]


def collect(results, p, targets, n, pilot):
    import numpy as np
    values = np.zeros((n, len(targets)+1, 7), np.float32 if pilot else np.float64)
    casts = np.zeros((n, len(targets)), np.uint8)
    for b in range(n):
        for j in range(len(targets)+1):
            team, place, active, empty, solo, detail, _ = next(results)
            if j == 0:
                casts[b] = [sid in active for sid in targets]
            values[b, j] = [solo, team, place, detail['seconds'], detail['spurt'], empty, detail['ally']]
    delta = values[:, 1:] - values[:, :1]
    clipped = np.clip(delta[:, :, 3], -.48, .48)
    columns = [casts.mean(axis=0), delta.mean(axis=0), clipped.mean(axis=0), clipped.std(axis=0),
               np.mean(delta[:, :, 0]**2, axis=0), np.mean(delta[:, :, 1]**2, axis=0)]
    if pilot:
        columns.extend((np.mean(delta[:, :, 2]**2, axis=0), np.mean(np.abs(delta[:, :, 3]), axis=0),
                        *(np.mean(v, axis=0) for v in (clipped > 0, clipped < 0, clipped > .1, clipped < -.1))))
    row = dict(base=values[:, 0].mean(axis=0).tolist(), stats=np.column_stack(columns).tolist())
    if not pilot:
        row.update(inventory=ids(p), targets=targets)
    return row


def sample(runtime, refs, templates, master, event, course, train, case, team, slot, shop, previous=None):
    pilot = previous is not None
    n = 144 if pilot else 208
    seed = (910200 if pilot else 731900)+case
    rng = random.Random(seed)
    deck = TeamDeck(train['teams'], seed+(43821 if pilot else 781))
    p = team[slot]
    mates = team[:slot]+team[slot+1:]
    params = dict(course=course, goal='solo', optimize=False, raceCount=45000, seed=seed, stress=0,
                  field=None, role='ace', mood=5, randomMood=False, allies=[None, None])
    races = Races(runtime, refs, params, {}, metric, lambda: None, templates)
    try:
        variants, tasks = [], []
        if pilot:
            by_id = {s['id']: s for s in p['uma']['skills']}
            candidates = (dict(p, uma=dict(p['uma'], skills=[
                by_id.get(i, dict(id=i, level=1)) for i in row['inventory']])) for row in previous['samples'])
        else:
            candidates = inventories(p, shop, rng, master)
        for candidate in candidates:
            targets = [i for i in ids(candidate) if i not in shop['owned']]
            forms = [candidate]+[races.omission(candidate, i) for i in targets]
            for j in range(n):
                draw = draw_lineup(rng, deck, mates, [], (), j)
                tasks.extend((runner, *draw) for runner in forms)
            variants.append((candidate, targets))
        results = races.resolve(races.submit(tasks), 0, final=True)
        samples = [collect(results, candidate, targets, n, pilot) for candidate, targets in variants]
        if next(results, None) is not None or sum(races.counts.values()) != len(tasks):
            raise ValueError('Incomplete paired measurement.')
    finally:
        races.close()
    doc = dict(case=case, event=event, draws=n, samples=samples, count=len(tasks))
    if not pilot:
        doc.update(runner=p, mates=mates, course=course)
    return doc


def archive(args, event):
    if event == 23:
        return args.source/'cache/pisces.json'
    return args.fields/('cm16-post.json' if event == 16 else f'cm{event}.json')


def settings(event):
    preset = next(p for p in read(ROOT/'src/sandbox/event-presets.json')['events']
                  if p['number'] == event and p['kind'] == 'cm')
    return dict(time=preset.get('time') or 2, grade=100,
                **{key: preset[key] for key in ('courseId', 'weather', 'ground', 'season')})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path, help='Local desktop archive containing data, catalogs and CM23')
    parser.add_argument('fields', type=Path, help='Full archived CM fields as cm18.json, cm19.json etc.')
    parser.add_argument('output', type=Path)
    parser.add_argument('--historical', type=Path, required=True, help='Original repurchase panels, advisor-cm18.json etc.')
    parser.add_argument('--events', type=int, nargs='+', required=True)
    parser.add_argument('--limit', type=int, default=88)
    parser.add_argument('--check', action='store_true', help='Compare against existing measurements without writing')
    args = parser.parse_args()
    if not 1 <= args.limit <= 99:
        parser.error('Use between 1 and 99 training runners per event.')
    with tempfile.TemporaryDirectory(prefix='advisor-purchases-') as tmp:
        for name in ('data', 'engine-skill-catalogs'):
            if (args.source/name).is_dir():
                shutil.copytree(args.source/name, Path(tmp)/name)
        app = Service(Path(tmp), no_proxy=True)
        try:
            _, runtime = app.sandbox.installed()
            refs = references(runtime)
            master = app.game_race_data.read()
            def record(folder, name, value):
                path = args.output/folder/(str(name)+'.json')
                if args.check:
                    if read(path) != value:
                        raise ValueError(f'Different inputs or results for {name} in {folder}.')
                else:
                    write(path, value)
            record('datasets', 'truth', master['skills'])
            record('datasets', 'courses', refs.course_data)
            for event in args.events:
                course = settings(event)
                data = read(archive(args, event))
                if data['meta']['courseId'] != course['courseId']:
                    raise ValueError(f'Course mismatch for CM{event}')
                train, _, _, pool = split(event, data, args.historical)
                profile = field_profile(train['teams'], master['skills'])
                profile['stats'] = list(profile['stats'])
                record('datasets', f'profile{event}', profile)
                templates = Templates(refs, compact_only=True).load(train['teams'], course)
                selected = contestants(event, pool, course, refs, master, True)
                for index in range(args.limit):
                    selected_case = next(selected, None)
                    if selected_case is None:
                        raise ValueError(f'CM{event} only has {index} eligible training runners.')
                    k, team, slot, shop = selected_case
                    inputs = runtime, refs, templates, master, event, course, train, k, team, slot, shop
                    labels = sample(*inputs)
                    pilot = sample(*inputs, previous=labels)
                    record('probes', k, labels)
                    record('measures', k, pilot)
                    print(event, k, labels['count']+pilot['count'], 'races', flush=True)
        finally:
            app.shutdown(False)


if __name__ == '__main__':
    main()
