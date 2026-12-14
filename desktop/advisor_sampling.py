"""Balanced owner exposure with independent training and comparison streams."""
from random import Random
from advisor_field import MAX_TEAMS


def full_field_size(owners, points):
    """One intact enemy trio in points formats, two in CM."""
    if not 32 <= owners <= MAX_TEAMS:
        raise ValueError('Choose a dataset with at least 32 eligible teams.')
    return owners if points else (owners+1)//2


def matched_pool(teams, n, points, rng):
    """Keep the two replication panels disjoint even on small snapshots.

    If more than one pass is needed, reshuffle each half independently and
    reroll the race seed every time. Repeat opponents are not new owners.
    """
    width = 1 if points else 2
    if not teams or width*n<=len(teams)+(not points):
        return comparison_pool(teams,n,points,rng)
    if len(teams)<32 or not 32<=n<=8192:
        raise ValueError('Choose a valid comparison and at least 32 teams.')
    order = rng.sample(teams,len(teams))
    split = len(order)//2
    pool = []
    for group,count in ((order[:split],n//2),(order[split:],n-n//2)):
        deck = TeamDeck(group,rng.getrandbits(64))
        for _ in range(count):
            pool.extend(deck.take(width))
    return pool


def comparison_pool(teams, n, points, rng):
    """Shared, shuffled opponents for a fixed list comparison.

    With an odd CM field the last rival needs a partner. Redraw uniformly
    from earlier teams in that half to keep both reporting panels disjoint.
    No two opponents in a single race can have the same owner.
    """
    if not teams:
        return []
    count = n if points else 2*n
    pool = rng.sample(teams, min(count,len(teams)))
    if count>len(teams):
        if points or count!=len(teams)+1 or n<3:
            raise ValueError('Too few eligible teams for the comparison.')
        pool.append(pool[rng.randrange(2*(n//2),len(pool)-1)])
    return pool


# Fix this allocation before the skill pilot or any validation races.
# Deep CM splits this cap between the initial heat and new substitutions.
# A smaller candidate set redirects unused races to independent validation.
CM_SCREEN_RACES = {20000:4800,30000:5400,40000:6240}
CM_PILOT_BUDGET = 16000


def cm_screen_size(budget):
    # Keep the calibrated small schedules. Beyond 40k put a quarter of
    # additional races into the tournament, with a bounded working set.
    if budget<30000:
        return 4800+(budget-20000)*600//10000
    if budget<40000:
        return 5400+(budget-30000)*840//10000
    return min(160000,6240+(budget-40000)//4)


def ace_screen_size(budget):
    # Spend part of the extra budget on joint purchase changes, keeping
    # a strict cap so that more races still increase independent validation.
    return cm_screen_size(budget)+min(20000,max(0,budget-20000)*43//100)


def cm_panel_size(owners, budget, pilot_budget, variants, *, screen=None):
    """Precommit the validation size before seeing any results.

    Aim to use the entire held-out panel once, allowing for the pilot,
    the largest permitted screen, and two opponents per CM race. Limit
    the training pool to what the purchase tests can realistically use.
    A manual or recorded comparison also needs every one of these fields.
    """
    if screen is None:
        screen = cm_screen_size(budget)
    validation = budget - int(.42*pilot_budget) - screen
    slots = 2 * (validation//variants)
    # With many owners the pilot splits shared treatments over fresh
    # fields. Every extra field costs one additional treatment. Solve for
    # T when T training races and (owners/2 - T) races per list cover the
    # available owners. Budget separately for omissions and evo controls.
    controls = int((.29/1.35 + .06)*pilot_budget)
    deficit = (owners+1)//2*variants + controls + screen - budget
    needed = 2*max(0,(deficit+variants-2)//(variants-1))
    training = min(2*(budget//7),max(owners//8,owners-slots,needed))
    return owners-training


def partition(teams, seed, *, wide=False, broad=False, points_budget=0, holdout=0):
    """Split nearby ranks before sampling, retaining random ownership per panel.

    Small pools give most owners to validation. With thousands of owners,
    training can also use thousands of distinct pairs. For long CM runs
    reserve enough owners for both matched comparison panels. A points race
    takes one rival trio, with the same opponents on every finalist.
    Match the owner split to how many trios each stage can use.
    """
    rng = Random(seed ^ 0x2046_C0DE)
    panels = [], [], []
    if holdout:
        size = len(teams)
        if not 4<=holdout<size-1:
            raise ValueError('Invalid validation panel size.')
        # Systematic allocation with a uniform starting point and a local
        # shuffle. Every rank, including an incomplete last block, has the
        # same inclusion probability. Alternate validation seats to balance
        # both panels even when the requested count is odd.
        phase = rng.randrange(size)
        side = rng.choice((1,2))
        for i in range(0,size,12):
            block = teams[i:i+12]
            rng.shuffle(block)
            for team in block:
                phase += holdout
                if phase >= size:
                    phase -= size
                    panels[side].append(team)
                    side = 3-side
                else:
                    panels[0].append(team)
        return panels
    stride = 4 if len(teams)>3000 and not wide else 8
    order = (0,1,2,0) if stride==4 else (0,1,2,0,1,2,1,2)
    if broad:
        stride,order = 6,(0,1,0,0,2,0)
    if 20000<=points_budget<30000:
        stride,order = 11,(0,1,0,2,0,1,0,2,0,1,0)
    if points_budget>=30000:
        stride,order = 10,(0,0,1,0,0,0,0,2,0,0)
    for i in range(0,len(teams),stride):
        block = teams[i:i+stride]
        rng.shuffle(block)
        for slot,team in zip(order,block):
            if slot and 20000<=points_budget<30000 and i//stride%2:
                slot = 3-slot
            panels[slot].append(team)
    return panels


class TeamDeck:
    """Consume each owner once per permutation, including odd-sized pools."""
    def __init__(self,teams,seed):
        self.teams = teams
        self.rng = Random(seed)
        self.remaining = []
        self.seen = set()

    def __bool__(self):
        return bool(self.teams)

    def take(self,count):
        if count not in (1,2) or count>len(self.teams):
            raise ValueError('Insufficient teams for this race.')
        chosen = []
        while len(chosen)<count:
            if not self.remaining:
                self.remaining = list(range(len(self.teams)))
                self.rng.shuffle(self.remaining)
                if chosen and self.remaining[-1] in chosen:
                    # Only a pair can straddle two passes. Choose uniformly
                    # from all the other teams for the second seat.
                    j = self.rng.randrange(len(self.teams)-1)
                    self.remaining[j],self.remaining[-1] = self.remaining[-1],self.remaining[j]
            chosen.append(self.remaining.pop())
        self.seen.update(chosen)
        return [self.teams[i] for i in chosen]
