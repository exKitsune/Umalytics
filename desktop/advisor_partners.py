"""Sample event teammates once per draw, before generating any build variants."""
from random import Random


def ally_slots(keys, goal, roster):
    """An empty CM/League seat rotates. Trials and time trials keep their NPC rules."""
    if not isinstance(keys,list) or len(keys)>2 or any(type(k)!=str for k in keys):
        raise ValueError('Invalid teammate selection.')
    rotating = goal in ('solo','team','loh')
    if any(k not in roster for k in keys if k or not rotating):
        raise ValueError('A teammate is unavailable. Choose another runner or clear that slot.')
    return keys+['']*(2-len(keys)) if rotating else keys


class EventPartners:
    """Borrow the remaining members of one real team after replacing one or two slots.

    A source trio cannot simultaneously be a rival. Sampling is independent
    of the race RNG and uses only the owners in this stage's panel.
    """
    def __init__(self,teams,focal,slots,fixed,seed):
        if len(teams)<3:
            raise ValueError('Broaden the filters to sample teammates from more teams.')
        self.teams = teams
        self.rng = Random(seed ^ 0xDE5A47)
        self.fixed = fixed
        self.first = bool(slots[0])
        self.exclude = {p['uma']['charaId'] for p in [focal,*fixed]}

    def draw(self,rivals):
        # Sampling by index keeps ownership uniform even in a large field.
        # Avoid comparing complete inventories inside the hot loop.
        for _ in range(16):
            source = self.rng.choice(self.teams)
            if all(source is not opponent for opponent in rivals):
                break
        else:
            available = [t for t in self.teams if all(t is not r for r in rivals)]
            if not available:
                raise ValueError('No independent team can fill the open slots.')
            source = self.rng.choice(available)
        pool = [p for p in source if p['uma']['charaId'] not in self.exclude]
        if len({p['uma']['charaId'] for p in pool})!=len(pool) or len(pool)<2-len(self.fixed):
            raise ValueError('Invalid team in the selected dataset. Reload the event.')
        if self.fixed:
            guest = self.rng.choice(pool)
            return [self.fixed[0],guest] if self.first else [guest,self.fixed[0]]
        return self.rng.sample(pool,2)


def event_partners(teams,shop,params,fixed,seed):
    slots = params.get('allies',())
    if '' not in slots:
        return fixed
    if len(slots)!=2 or len(fixed)+slots.count('')!=2:
        raise ValueError('Invalid teammate slots.')
    return EventPartners(teams,shop['focal'],slots,fixed,seed)
