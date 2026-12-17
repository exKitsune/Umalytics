"""Spurt reserve, distance left at exhaustion and elapsed time along the course.

The usual (seconds, empty, events) rows stay usable with older workers. Keep
the extra readings only for the current seed block, never the entire search.
"""


def section_terms(health, terms):
    """Context for two otherwise similar checkouts.

    Count how often the spurt budget was affordable as well as how much
    stamina was missing. A recovery that never fires alone is less valuable
    in a build that already has a cushion. The four cumulative timestamps
    separate an early advantage from the same gain late on the course.
    A previous worker can supply none of these extra readings.
    """
    if not health:
        return {}
    margin = health['margin']
    missing = terms.get('unseen',0.)
    spare = min(1.,max(0.,(margin-1.)/3.))
    lean = min(1.,max(0.,(3.-margin)/3.))
    values = dict(
        full=health['full']*.31, earloss=health['spent']*.004, critical=health['critical']*.5,
        near=health['vulnerable']*.18, nearer=health['skip']*.18, room=health['spare']*.19,
        mu=min(5.,max(-6.,margin))*.04, short=health['gap']*.048,
        overuse=(terms.get('heal',0.)-missing)*spare, extra_backup=missing*spare,
        missing_est=missing*lean, corrected=min(6.,max(-6.,margin+missing/.02))*.035)
    out = {'reserve_'+k:v for k,v in values.items()}
    if 'times' in health:
        out.update({'split'+str(j):-t for j,t in enumerate(health['times'])})
    return out


class TrialRows(list):
    def __init__(self):
        super().__init__()
        self.health = []
        self.finish_hp = []
        self.splits = []

    def record(self, result, packet):
        if 'finishHp' in packet:
            hp = packet['finishHp']
            if type(hp) not in (float,int) or not 0<=hp<=10000 or int(hp)!=hp:
                raise ValueError('Invalid solo finish HP.')
            self.finish_hp.append(int(hp))
        if 'splits' in packet:
            splits = packet['splits']
            if (not isinstance(splits, list) or len(splits) != 4
                    or not all(type(x) in (float, int) for x in splits)
                    or not 0 < splits[0] < splits[1] < splits[2] < splits[3] < result[0]):
                raise ValueError('Invalid solo checkpoint readings.')
            self.splits.append(splits)
        if 'reserve' in packet or 'emptyAt' in packet:
            margin = packet.get('reserve')
            distance = packet.get('emptyAt')
            if (type(margin) not in (int, float) or not -1000 <= margin <= 100
                    or type(distance) not in (int, float)
                    or not (distance == -1 or 0 <= distance <= 5000)
                    or (distance >= 0) != result[1]):
                raise ValueError('Invalid solo stamina reading.')
            self.health.append((margin, distance))
        self.append(result)

    def __getitem__(self, key):
        result = super().__getitem__(key)
        if isinstance(key, slice):
            part = TrialRows()
            part.extend(result)
            part.finish_hp = self.finish_hp[key]
            part.health = self.health[key]
            part.splits = self.splits[key]
            return part
        return result


def early_recovery(ctx, form):
    """Fixed HP percent that can be compared with the first spurt budget.

    Require an unambiguous, single mid-race heal. Never extrapolate costs,
    rolls, conditional amounts, repeat casts or late recoveries. The geometry
    filter allows an extra ten metres for the end of a phase.
    """
    z = ctx.effect(form)
    if z['hp'] <= 0 or z.get('multi') or not ctx.branches.get(form):
        return
    regions = ctx.intervals.get(form)
    distance = ctx.course['distance']
    if not regions or regions[0][0] < distance/6 or regions[-1][1] > distance*2/3+10:
        return
    for branch in ctx.branches.get(form, ()):
        heals = [e for e in branch.get('effects', ()) if e.get('type') == 9 and e.get('targetType',1) == 1]
        if (len(heals) != 1 or heals[0].get('valueUsage',1) != 1
                or heals[0].get('levelUsage',1) != 1 or heals[0].get('additionalActivateType',0)
                or abs(heals[0].get('rawValue',0)/100-z['hp']) > 1e-6):
            return
    return round(z['hp'], 3)


class RecoveryPanel:
    """Stream the share of first-spurt deficits a nominal heal could cover.

    The denominator includes comfortable runs. Partial coverage counts toward
    expected useful HP but never toward a full spurt. No race traces retained.
    """
    def __init__(self, amounts):
        self.amounts = {hp:[0,0.] for hp in amounts if hp}
        self.n = self.short = 0

    def add(self, rows):
        if not self.amounts:
            return
        for margin,_ in getattr(rows,'health',()):
            self.n += 1
            if margin < 0:
                self.short += 1
                for hp,stats in self.amounts.items():
                    stats[0] += -margin <= hp
                    stats[1] += min(-margin,hp)

    def result(self, n):
        if self.n != n or not self.amounts or not n:
            return {}
        return dict(n=n,short=self.short,amounts=[
            dict(hp=hp,covered=count,useful=round(total/n,5))
            for hp,(count,total) in sorted(self.amounts.items())])


class Health:
    """Normalize only after merging all chunks, including partial final ones."""
    def __init__(self):
        self.n = self.full = self.critical = self.late = 0
        self.margin = self.spent = self.gap = 0.
        self.vulnerable = self.skip = self.spare = 0
        self.timed = 0
        self.at = [0.] * 5
        self.m2 = [0.] * 5

    def add(self, rows):
        for margin, distance in getattr(rows, 'health', ()):
            self.n += 1
            self.full += margin >= 0
            self.margin += margin
            self.gap += min(0., margin)
            self.vulnerable += 0 <= margin < 2
            self.skip += margin >= 1
            self.spare += margin >= 3
            if distance >= 0:
                self.spent += distance
                self.critical += distance >= 60
                self.late += distance < 60
        for splits, (time, _, _) in zip(getattr(rows, 'splits', ()), rows):
            self.timed += 1
            for i, t in enumerate((*splits, time)):
                d = t - self.at[i]
                self.at[i] += d / self.timed
                self.m2[i] += d * (t - self.at[i])
        return self

    def result(self, n):
        if not n or self.n != n:
            return None
        out = dict(margin=self.margin/n, full=self.full/n, gap=self.gap/n,
                   critical=self.critical/n, late=self.late/n, spent=self.spent/n,
                   vulnerable=self.vulnerable/n, skip=self.skip/n, spare=self.spare/n)
        if self.timed == n:
            out.update(times=self.at[:4], width=[(max(0., x)/n)**.5 for x in self.m2])
        return out
