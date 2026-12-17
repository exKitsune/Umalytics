"""Refit Advisor proposal models from paired, event-separated training runs.

The desktop app imports only the exported trees. Training dependencies are
optional. Use --check to test that the checked-out model can be reproduced
without changing the app. No requests leave this machine.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
import lightgbm as lgb

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'desktop'))

from advisor_context import RaceContext
from advisor_personalize import sampled
from advisor_ranking import mechanics


def read(path):
    return json.loads(path.read_bytes())


def inputs(root, allowed):
    """Read legacy flat archives and sealed per-event corpora in the same order."""
    catalogs = {}
    for candidate in sorted((root/'probes').glob('*.json')):
        probe = read(candidate)
        event = probe['event']
        if event not in allowed:
            continue
        if event not in catalogs:
            folder = root/'datasets'/f'cm{event}'
            if not folder.is_dir():
                folder = root/'datasets'
            catalogs[event] = (read(folder/'truth.json'), read(folder/'courses.json'),
                               read(root/'datasets'/f'profile{event}.json'))
        yield candidate, probe, *catalogs[event]


def dataset(root, allowed):
    """Keep event, runner and skill identifiers out of the feature matrix."""
    features, observed, labels, groups = [], [], [], []
    total = 0
    seen = set()
    for candidate, probe, defs, tracks, profile in inputs(root,allowed):
        event = probe['event']
        comparison = read(root/'measures'/candidate.name)
        if (probe['case'] in seen or probe['case'] != comparison['case']
                or comparison['event'] != event or probe['case']//100 != event + 30
                or len(probe['samples']) != 5
                or probe['draws'] != 208 or comparison['draws'] != 144):
            raise ValueError(f'Unmatched inputs for {candidate.name}')
        seen.add(probe['case'])
        settings = probe['course']
        ctx = RaceContext(defs, tracks[str(settings['courseId'])], settings,
                          probe['runner'], probe['mates'], profile)
        count = 0
        for expected, pilot in zip(probe['samples'], comparison['samples'], strict=True):
            targets = expected['targets']
            if (pilot.get('targets',targets)!=targets or pilot.get('inventory',expected['inventory'])!=expected['inventory']
                    or len(pilot['base'])!=7 or any(len(v)!=18 for v in pilot['stats'])
                    or any(len(v)!=12 for v in expected['stats'])):
                raise ValueError(f'Misaligned pilot or invalid measurements for {candidate.name}')
            count += len(targets) + 1
            if (not targets or len(expected['inventory']) != len(targets) + 1
                    or len(set(expected['inventory'])) != len(expected['inventory'])
                    or not set(targets).issubset(expected['inventory']) or len(set(targets)) != len(targets)):
                raise ValueError('Each purchase must be present exactly once.')
            for i, value, measured in zip(targets, expected['stats'], pilot['stats'], strict=True):
                local = ctx.features(i, measured[0], expected['inventory'])
                prior = mechanics({'id': i}, defs, ctx.style, measured[0])
                full = sampled(local, prior, pilot['base'], measured)
                # Never use even the activation frequency from the label draws.
                features.append(tuple(local.values()))
                observed.append(tuple(full.values()))
                labels.append(value)
                groups.append(event)
        for source in (probe, comparison):
            if source['count'] != count * source['draws']:
                raise ValueError(f'Incomplete measurements for {candidate.name}')
            total += source['count']
    if set(groups) != allowed or len(allowed) < 2:
        raise ValueError('At least two complete training events are required.')
    print(f'{len(seen):,} runners, {len(labels):,} paired effects from {total:,} races.')
    return ((np.asarray(features, np.float32), list(local)),
            (np.asarray(observed, np.float32), list(full)),
            np.array(labels), np.asarray(groups))


def estimate(x, y, local):
    if not np.isfinite(x).all() or not np.isfinite(y).all():
        raise ValueError('Invalid training measurements.')
    params = dict(objective='regression', learning_rate=.065, num_leaves=11 if local else 13,
                  max_depth=6, lambda_l2=5, min_data_in_leaf=46, feature_fraction=.85, seed=702,
                  bagging_fraction=.82, bagging_freq=2, num_threads=3, deterministic=True,
                  max_bin=75, verbosity=-1, force_col_wise=True)
    return lgb.train(params, lgb.Dataset(x, label=y), num_boost_round=115 if local else 110)


def encode(booster, names, *, legacy=False):
    """Numeric split or leaf. No pickled objects or native runtime dependency."""
    used = [i for i, n in enumerate(booster.feature_importance()) if n]

    def visit(node):
        if 'leaf_value' in node:
            return round(node['leaf_value'], 8)
        if node['decision_type'] != '<=':
            raise ValueError('Only numeric splits are supported.')
        # Splits at -1e-35 intentionally separate a missing marker (-1)
        # from a real zero. Rounding to -0.0 sends every zero the wrong way.
        threshold = node['threshold']
        if legacy:
            threshold = round(threshold, 8)
        return [used.index(node['split_feature']), threshold,
                visit(node['left_child']), visit(node['right_child'])]

    return [names[i] for i in used], [visit(t['tree_structure']) for t in booster.dump_model()['tree_info']]


def verified(booster, names, x, *, raw_score=False):
    """Compare the actual client evaluator against the native model on every row."""
    from advisor_personalize import predict
    features, trees = encode(booster, names)
    model = dict(features=features, trees=trees)
    rows = x[:, [names.index(k) for k in features]]
    actual = np.fromiter((predict(model, dict(zip(features, row.tolist()))) for row in rows),
                         dtype=float, count=len(x))
    expected = booster.predict(x, num_threads=3, raw_score=raw_score)
    gap = float(np.max(np.abs(actual-expected)))
    # Only leaf rounding is permitted. Reject even a single branch mismatch.
    if not np.isfinite(gap) or gap>len(trees)*5.01e-9:
        raise ValueError(f'Export differs from the fitted model by {gap}.')
    print('Verified', len(x), 'predictions, max error', round(gap, 10), flush=True)
    return features, trees


def train(base, measured, labels, groups, validate, *, legacy=False):
    # Time and placement are low-variance signals. Flip the sign of wins
    # since the worker stores the control outcome minus treatment.
    solo = -labels[:, 1]
    team = -labels[:, 2]
    place = labels[:, 3]
    gain = np.clip(.62*labels[:, 8] + .38*labels[:, 4], -.22, .5)
    clipped = np.clip(.7*labels[:, 8] + .3*labels[:, 4], -.3, .5)
    targets = {
        'GAIN': (base, .62*gain + .031*place + .49*solo + .22*team),
        'WINS': (base, .59*solo + .41*team),
        'RACE': (measured, .65*solo + .35*team),
        'SCALED': (measured, .58*solo + .28*team + .036*clipped + .007*place),
    }
    text = '"""Small regression trees for purchase proposals. Generated offline."""\n'
    for key, (source, y) in targets.items():
        x, columns = source
        local = source is measured
        if validate:
            pred = np.full_like(y, np.nan)
            for event in sorted(set(groups)):
                mask = groups == event
                model = estimate(x[~mask], y[~mask], local)
                pred[mask] = model.predict(x[mask], num_threads=3)
                print(key, 'CM', event, 'RMSE', round(float(np.mean((pred[mask]-y[mask])**2)**.5), 6))
            if not np.isfinite(pred).all():
                raise ValueError('Incomplete held-out predictions.')
            print(key, 'overall RMSE', round(float(np.mean((pred-y)**2)**.5), 6))
            if key == 'RACE':
                pilot = .65*x[:, columns.index('win_delta')] + .35*x[:, columns.index('team_delta')]
                print('Raw pilot RMSE', round(float(np.mean((pilot-y)**2)**.5), 6))
        model = estimate(x, y, local)
        if legacy:
            columns, trees = encode(model, columns, legacy=True)
        else:
            columns, trees = verified(model, columns, x)
        text += '\n'+key+' = {\n    "features": '+repr(columns)+',\n    "trees": [\n'
        text += ''.join('        '+repr(t)+',\n' for t in trees) + '    ],\n}\n'
    return text.encode('utf8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('inputs', type=Path)
    parser.add_argument('--events', nargs='+', type=int, required=True)
    parser.add_argument('--validate', action='store_true', help='Hold out each entire event in turn')
    dest = parser.add_mutually_exclusive_group(required=True)
    dest.add_argument('--check', action='store_true')
    dest.add_argument('--output', type=Path)
    args = parser.parse_args()
    data = dataset(args.inputs, set(args.events))
    model = train(*data, args.validate)
    print('Model SHA-256', hashlib.sha256(model).hexdigest())
    if args.check:
        if model != (ROOT/'desktop'/'advisor_estimator.py').read_bytes().replace(b'\r\n', b'\n'):
            # Previously published trees remain reproducible during migration.
            if train(*data, False, legacy=True) != (ROOT/'desktop'/'advisor_estimator.py').read_bytes().replace(b'\r\n', b'\n'):
                raise SystemExit('Model differs from the installed version.')
            print('Matched the older rounded export. New candidates use exact thresholds.')
    else:
        args.output.write_bytes(model)


if __name__ == '__main__':
    main()
