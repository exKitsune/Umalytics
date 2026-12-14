"""Select full CM builds on matched fields. These estimates never enter the report."""
from math import isfinite


def screen_values(order, rows, team=False, debuffer=False):
    """Shrink noisy win rates using a measured, within-strategy association.

    Each row holds the objective and one auxiliary measurement on the same
    race. Center within field and strategy so a fast-paced race or a change
    to Runaway cannot make a purchase look better by itself. Estimate the
    noise covariance of the arm means from repeated fields, including the
    covariance between a win and the auxiliary on that field.
    """
    k = len(order)
    if not k or not rows or len(rows) % k:
        raise ValueError('Incomplete training fields.')
    n = len(rows)//k
    if team and debuffer:
        return {key: sum(v for v, _ in rows[i::k]) for i, key in enumerate(order)}
    groups = {}
    for j, ids in enumerate(order):
        groups.setdefault(202051 in ids, []).append(j)

    y, x = [0.] * k, [0.] * k
    observed = [0.] * k
    yy = yx = 0.
    for start in range(0, len(rows), k):
        field = rows[start:start+k]
        for group in groups.values():
            my = sum(field[j][0] for j in group)/len(group)
            mx = sum(field[j][1] for j in group)/len(group)
            for j in group:
                win, aux = field[j]
                observed[j] += win
                dy, dx = win-my, aux-mx
                y[j] += dy
                x[j] += dx
                yy += dy*dy
                yx += dy*dx
    original = dict(zip(order, observed))
    if n < 8 or k-len(groups) < 4:
        return original

    # Between-list second moments of the estimated effects, scaled by n².
    syy = sum(a*a for a in y)
    syx = sum(a*b for a,b in zip(y,x))
    sxx = sum(b*b for b in x)
    det = syy*sxx-syx*syx
    if not isfinite(det) or det <= max(1e-10, .001*syy*sxx):
        return original
    # Cross-field products exclude same-field noise. The first row of
    # B(B+V)^-1 predicts the win effect from the two noisy observations.
    byy = max(0., n*(syy-yy)/(n-1))
    byx = n*(syx-yx)/(n-1)
    primary = (byy*sxx-byx*syx)/det
    auxiliary = (byx*syy-byy*syx)/det
    if byy <= 0 or byx <= 0 or auxiliary <= 0:
        return original
    primary = min(1., max(.28, primary))
    # Limit the influence of a noisy proxy in a small shop.
    auxiliary = min(auxiliary, 1.05 if team else .72)
    return {ids: observed[j]+(primary-1)*y[j]+auxiliary*x[j] for j,ids in enumerate(order)}


def sparse_alternative(order, times, wins):
    """Preserve one time-based hypothesis when wins are scarce.

    A different running style can trade mean time against win probability.
    Keep comparisons within style and let fresh races adjudicate the list.
    """
    if not order or sum(wins.values())>=4*len(order):
        return None
    group = [ids for ids in order if (202051 in ids)==(202051 in order[0])]
    return min(group,key=times.get)


def select_builds(order, results, goal, role, times=None):
    """Only training uses the auxiliary. Never reward debuffers for own wins."""
    n = len(order)
    wins = [0]*n
    team = [0]*n
    solo = [0]*n
    adjust = goal=='solo' or (goal=='team' and role!='debuffer')
    observations = []
    for i, result in enumerate(results):
        j = i % n
        won, place, _, _, value, detail = result[:6]
        if times is not None:
            times[order[j]] += detail['seconds']
        wins[j] += value
        team[j] += int(won)
        solo[j] += int(place==0)
        if adjust:
            aux = -detail['seconds'] if goal=='solo' else float(place==0) - .4*detail['seconds']
            observations.append((value, aux))
    totals = dict(zip(order,wins))
    selection = screen_values(order, observations, goal=='team') if adjust else totals
    return totals, selection, dict(zip(order,team)), dict(zip(order,solo))
