"""Affordable Custom checkouts, including the engine's 100-skill limit."""
from functools import lru_cache

import advisor_search as design
from advisor_plans import qualifies
from advisor_solo_context import can_draw, random_gold


CAP = 10**12


def inventory_groups(skills,career):
    groups = {}
    for i in skills:
        gold = career['evolutions'].get(str(i),{}).get('gold',i)
        group = career['skills'].get(str(gold),{}).get('group')
        if group is not None:
            groups[group] = i
    return groups


def prerequisites(choices,owned):
    return {c['id']:c['via'] for c in choices if c.get('via') and c['via'] not in owned}


def eligible(shop,locked,excluded):
    fixed,left,choices = design.eligible(shop,locked,excluded)
    required = prerequisites(choices,set(shop['owned'])|set(locked))
    if required:
        prices = {c['id']:c['price'] for c in choices}
        choices = [c for c in choices if c['id'] not in required or
                   c['price']+prices.get(required[c['id']],left+1)<=left]
    return fixed,left,choices


def with_room(choices,capacity,replacing,owned):
    options = {c['id']:c for c in choices if capacity or c['group'] in replacing}
    def fits(c):
        via = c.get('via')
        if not via or via in owned:
            return True
        source = options.get(via)
        return bool(source and c['group']!=source['group'] and
                    int(c['group'] not in replacing)+int(source['group'] not in replacing)<=capacity)
    return [c for c in options.values() if fits(c)]


def targetless(pack,forms):
    """Only a fully specified rival lineup can prove there is no target."""
    if not pack.known or 0 in pack.slots[pack.allies:]:
        return False
    return all((targets:=pack.rival_targets(i)) is not None and not targets['known'] for i in forms)


def linked_source(pack,forms,others):
    """An activation can increment a counter even if the effect hits nobody."""
    from advisor_solo_links import dependencies
    for target in others:
        if target in forms:
            continue
        pack.ctx.describe(target)
        text = pack.ctx.text[target]
        if 'activate_count_' not in text and 'is_activate_any_skill' not in text:
            continue
        for entry in dependencies(pack.ctx,[target,*forms]):
            if entry['target']==target and entry['sources'] and entry['phase']!='randomGold':
                return True
    return False


def lineup_choices(shop,pack,choices,owned,budget,capacity,existing):
    """Exclude deterministic misses only in the automatic search.

    Manual lists remain valid. Keep a purchase that can satisfy an outstanding
    evolution counter or be activated by a random gold draw. A purchasable
    source needs its own SP and slot in every checkout using that exception.
    """
    metadata = pack.ctx.metadata
    # Only count requirements for an evolution still reachable from
    # this shop. A missing career milestone cannot be bought with SP.
    candidates = {form for c in choices for form in c.get('forms') or [c['id']]}
    support = {step['description'] for opt in shop.get('options',())
               if opt['id'] not in shop.get('keepGold',()) and not opt.get('met')
               and (opt['id'] in candidates or opt.get('gold') in owned)
               and all(any(check.get('total_count',0)>0 and (
                       check.get('current_count',0)>=check['total_count'] or
                       check.get('description','').startswith('Obtain ')) for check in group)
                       for group in opt.get('requirements',()))
               for group in opt.get('requirements',()) for step in group
               if step.get('current_count',0)<step.get('total_count',0)
               and step.get('description','').startswith('Obtain ')}
    by = {c['id']:c for c in choices}
    source = next((i for i in [*owned,*by] if random_gold(metadata.get(str(i),{}))),None)
    result = []
    for c in choices:
        i = c['id']
        forms = c.get('forms') or [i]
        if targetless(pack,forms):
            if (any(qualifies(text,i,metadata) for text in support) or
                    any(not pack.blocked(form) for form in forms) and linked_source(pack,forms,candidates|set(owned))):
                result.append(dict(c,triggerOnly=True))
        elif c.get('via') or any(not pack.blocked(form) for form in forms):
            result.append(c)
        elif any(qualifies(text,i,metadata) for text in support):
            result.append(c)
        elif source and any(can_draw(metadata.get(str(form),{})) for form in forms):
            if source in owned or by[source]['price']+c['price']<=budget:
                result.append(dict(c,via=source))
    return with_room(result,capacity,existing,owned)


def space(choices,budget,capacity,replacing,fixed,required=None):
    """Bound work on catalog-sized shops. Count the locked-only case once.

    Each group can spend no SP or choose one terminal price. An upgrade
    replacing a learned tier doesn't consume another inventory slot. Keep
    exact counts for ordinary shops. Label a lower bound for huge ones.
    """
    if capacity<0:
        raise ValueError('A build can contain up to 100 distinct skills.')
    allowed = [c for c in choices if capacity or c['group'] in replacing]
    if required:
        # Split the count on owning the trigger. A missing prerequisite
        # cannot make a nominally affordable purchase useful on its own.
        source = next(iter(required.values()))
        normal = [c for c in allowed if c['id']!=source and required.get(c['id'])!=source]
        free = space(normal,budget,capacity,replacing,fixed)
        trigger = next((c for c in allowed if c['id']==source),None)
        total = int(free['legal'])
        if trigger:
            rest = [c for c in allowed if c['group']!=trigger['group']]
            room = capacity-int(trigger['group'] not in replacing)
            total += int(space(rest,budget-trigger['price'],room,replacing,True)['legal'])
        return dict(legal=str(min(CAP,total)),eligible=len(allowed),limit=design.LIMIT,atLeast=total>=CAP)
    groups = {}
    for c in allowed:
        groups.setdefault(c['group'],[]).append(c['price'])
    options = sorted((int(k not in replacing),tuple(sorted(g))) for k,g in groups.items())
    costs = sorted(min(g) for size,g in options if size)
    fits = sum(costs[:capacity+1])>budget or len(costs)<=capacity
    huge = len(options)>95
    if fits and not huge:
        count = design.space(design.groups(allowed),budget)+bool(fixed)
        return dict(legal=str(count),eligible=len(allowed),limit=design.LIMIT)
    # At a trillion checkouts the UI only needs a trustworthy lower bound.
    # Try affordable alternatives first and stop once the bound is proved.
    options.sort(key=lambda item:min(item[1]))
    ceiling = CAP+1
    @lru_cache(maxsize=8192)
    def count(start,left,slots):
        n = 1
        for j in range(start,len(options)):
            room,prices = options[j]
            if prices[0]>left:
                break
            if room>slots:
                continue
            for price in prices:
                if price>left:
                    break
                n += count(j+1,left-price,slots-room)
                if n>=ceiling:
                    return ceiling
        return n

    value = count(0,budget,capacity)-int(not fixed)
    count.cache_clear()
    return dict(legal=str(min(CAP,value)),eligible=len(allowed),limit=design.LIMIT,
                atLeast=value>=CAP)


def describe(shop,locked,excluded,career):
    fixed,left,choices = eligible(shop,locked,excluded)
    prior = inventory_groups(shop['owned'],career)
    capacity = 100-len(shop['owned'])-sum(c['group'] not in prior for c in fixed)
    owned = set(shop['owned'])|set(locked)
    choices = with_room(choices,capacity,prior,owned)
    return space(choices,left,capacity,prior,fixed,prerequisites(choices,owned))


def lists(choices,budget,capacity,replacing,required=None):
    """Called only when the space above is small enough to enumerate."""
    if required:
        source = next(iter(required.values()))
        c = next(c for c in choices if c['id']==source)
        normal = [v for v in choices if v['id']!=source and v['id'] not in required]
        rest = [v for v in choices if v['group']!=c['group']]
        free = lists(normal,budget,capacity,replacing)
        more = lists(rest,budget-c['price'],capacity-int(c['group'] not in replacing),replacing)
        return [*free,(source,),*(tuple(sorted((source,*ids))) for ids in more)]
    options = {}
    for c in choices:
        options.setdefault(c['group'],[]).append((c['id'],c['price']))
    rows = [((),budget,capacity)]
    for group,tiers in options.items():
        room = int(group not in replacing)
        rows += [(ids+(i,),left-cost,n-room) for i,cost in tiers for ids,left,n in rows
                 if n>=room and left>=cost]
    return [tuple(sorted(ids)) for ids,_,_ in rows[1:]]


def coverage(choices,budget,capacity,replacing,required=None):
    result = design.Coverage(choices,budget)
    if capacity==1:
        upgrades = sum(result.bits[c['id']] for c in choices if c['group'] in replacing)
        for c in choices:
            if c['group'] not in replacing:
                result.left[c['id']] &= upgrades
    if required:
        for i,via in required.items():
            for j in result.bits:
                if j in (i,via):
                    continue
                picks = [result.by_id[k] for k in (i,via,j)]
                if (sum(c['price'] for c in picks)>budget or len({c['group'] for c in picks})<3 or
                        sum(c['group'] not in replacing for c in picks)>capacity):
                    result.left[i] &= ~result.bits[j]
                    result.left[j] &= ~result.bits[i]
    result.total = result.missing()
    return result
