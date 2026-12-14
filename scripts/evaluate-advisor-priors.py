"""Cross-event stress tests for purchase proposals before the first race."""
import argparse
import importlib.util
from pathlib import Path
from types import SimpleNamespace
import numpy as np

spec = importlib.util.spec_from_file_location('fit', Path(__file__).with_name('fit-advisor-purchases.py'))
fit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fit)
from advisor_personalize import Purchases


def opening(root, events):
    features, control, groups = [], [], []
    for _, src, defs, tracks, profile in fit.inputs(root,events):
        settings = src['course']
        runner = src['runner']
        context = fit.RaceContext(defs, tracks[str(settings['courseId'])], settings, runner,
                                  src['mates'], profile)
        # All other purchases are hidden, as in an empty repurchase shop.
        before = SimpleNamespace(ctx=context, stats=runner['uma']['stats'])
        for sample in src['samples']:
            before.form = {k: k for k in sample['targets']}
            owned = [k for k in sample['inventory'] if k not in before.form]
            assert len(owned) == 1
            groups.append(len(before.form))
            for sid in sample['targets']:
                rate = Purchases.activation(before, sid)
                v = context.features(sid, rate, owned)
                features.append(tuple(v.values()))
                control.append(fit.mechanics({'id': sid}, defs, context.style, rate))
    return np.array(features, np.float32), np.array(control), groups, list(v)


def crossval(train, test, available, groups, y, local=False):
    """Same rounding and numerical splits as the code the app executes."""
    x, names = train
    estimates = np.zeros(len(y))
    for event in sorted(set(groups)):
        held = groups == event
        model = fit.estimate(x[~held], y[~held], local)
        cols, trees = fit.encode(model, names)
        subset = test[held][:, [names.index(c) for c in cols]]
        values = np.zeros(len(subset))

        def visit(node, ids):
            if isinstance(node, list):
                left = subset[ids, node[0]] <= node[1]
                visit(node[2], ids[left])
                visit(node[3], ids[~left])
            else:
                values[ids] += node

        for tree in trees:
            visit(tree, np.arange(len(subset)))
        estimates[held] = values
    return estimates*available


def report(estimate, label, groups, reference, *, calibrated=True):
    # Each row is conditional on the other purchases present in one inventory.
    # The best labels are themselves noisy. Compare policies on the same labels.
    offset = 0
    rng = np.random.default_rng(702)
    values = []
    for n in groups:
        ix = slice(offset, offset+n)
        order = np.lexsort((rng.random(n), -estimate[ix]))
        y = label[ix][order]
        values.append([y[0], y[:5].mean(), y.mean(), np.argmax(y) < 5])
        offset += n
    assert offset == len(label)
    a, b, c, top = np.array(values).mean(axis=0)
    score = f'RMSE {100*np.mean((estimate-label)**2)**.5:5.3f}' if calibrated else 'rank only'
    print(f'{reference:21s} {score}, top 1 {100*a:5.3f}, top 5 {100*b:5.3f}, '
          f'mean {100*c:5.3f} pp, top 5 contains best {100*top:4.1f}%')


def context_check(base, measured, x, groups, y, target, current, cold, valid, initial):
    """Refit without a feature family on the same full-event splits.

    Removing direct inputs can leave proxies such as field performance in
    otherwise valid features. This is a sensitivity check, not a causal effect.
    """
    field = {'pace_gap','power_gap','stamina_gap','guts_gap','wit_gap','field_aptitude',
             'drain','n_debuff','expected_front','opposed','crowded','opponent_skills',
             'margin','recovery_fit'}
    course = {'distance','dirt','turn_count','straight_count','uphill','downhill',
              'surface_drag','accel_window','velocity_window','heal_at','heal_window',
              'power_time','travel','accel_fit','gain','passive_gain','timing_fit',
              'trigger_time','reserve','capacity','margin','recovery_fit','other_accel',
              'other_speed','scoring','chance'}
    team = {'partners','team_style','team_gap','team_skills','expected_front'}
    athlete = {'style','speed','stamina','power','guts','wit','capacity','reserve',
               'dist_grade','track_grade','style_grade','team_gap'}
    print('Context sensitivity by refit. Positive differences mean lower error with these features.')
    print('Inputs removed, current opening, cold-trained opening, measured RMSE change, events improved out of', len(set(groups)))
    def assess(training, test, cols, excluded, label, expected, local):
        keep = [j for j, name in enumerate(cols) if name not in excluded]
        new = crossval((training[:,keep], [cols[j] for j in keep]), test[:,keep],
                       np.ones(len(y)) if local else valid, groups, label, local)
        def rmse(x):
            return np.mean(x*x)**.5
        d = (rmse(new-label)-rmse(expected-label))*100
        n = sum(rmse((new-label)[groups==e])>rmse((expected-label)[groups==e]) for e in sorted(set(groups)))
        return f'{d:+.4f} pp ({n})'
    for tag, remove in [('Rival profile', field), ('Teammate profile', team),
                        ('Course and timing', course), ('Runner stats and direct context', athlete|team|field|course)]:
        print(tag, assess(base[0], x, base[1], remove, y, initial, False),
              assess(x, x, base[1], remove, y, cold, False),
              assess(measured[0], measured[0], measured[1], remove, target, current, True), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('inputs', type=Path)
    parser.add_argument('--events', nargs='+', type=int, required=True)
    parser.add_argument('--ablate', action='store_true', help='Refit without context inputs')
    args = parser.parse_args()
    events = set(args.events)
    base, measured, labels, groups = fit.dataset(args.inputs, events)
    x, raw, sizes, names = opening(args.inputs, events)
    assert names == base[1] and x.shape == base[0].shape
    valid = x[:, names.index('available')]
    solo, team, place = -labels[:, 1], -labels[:, 2], labels[:, 3]
    gain = np.clip(.62*labels[:, 8]+.38*labels[:, 4], -.22, .5)
    y = .59*solo+.41*team
    z = .62*gain+.031*place+.49*solo+.22*team
    w = crossval(base, x, valid, groups, y)
    g = crossval(base, x, valid, groups, z)
    print('Cold start, no SP prices or popularity. All other purchases hidden.')
    report(np.zeros_like(y), y, sizes, 'Random ranking', calibrated=False)
    report(raw*valid, y, sizes, 'Mechanical score', calibrated=False)
    report(w, y, sizes, 'Current win prior')
    report(.66*g+.11*raw*valid+.86*w, y, sizes, 'Combined rank score', calibrated=False)
    cold = crossval((x, names), x, valid, groups, y)
    report(cold, y, sizes, 'Cold-trained prior')
    print('Matched omissions, 144 pilot races per effect.')
    label = .65*solo+.35*team
    xx, columns = measured
    current = crossval(measured, xx, np.ones(len(xx)), groups, label, True)
    pilot = .65*xx[:, columns.index('win_delta')]+.35*xx[:, columns.index('team_delta')]
    report(pilot, label, sizes, 'Raw paired pilot')
    report(current, label, sizes, 'Fitted pilot')
    if args.ablate:
        context_check(base, measured, x, groups, y, label, current, cold, valid, w)
    for event in sorted(events):
        m = groups == event
        print('CM%d win prior, raw, fitted RMSE in pp' % event,
              *(round(100*float(np.mean((a[m]-b[m])**2)**.5), 4)
                for a, b in ((w, y), (pilot, label), (current, label))))


if __name__ == '__main__':
    main()
