"""Suggest a single traffic exchange alongside (never inside) solo timing."""
import hashlib
import json
from advisor_history import TRAFFIC


def estimate(form, metadata, style, course, distance):
    if form not in TRAFFIC:
        return None
    digest,rows = TRAFFIC[form]
    definition = metadata.get(str(form),{}).get('branches',[])
    payload = json.dumps(definition,sort_keys=True,separators=(',',':')).encode()
    if hashlib.sha256(payload).hexdigest()[:16]!=digest:
        return None
    # Favor nearby distances and require multiple other courses. A large
    # sample on one course must not swamp these between-course checks.
    observations = []
    for track,meters,strategy,builds,n,active,seconds,wins,places,team in rows:
        if strategy!=style or track==course or abs(meters-distance)>800 or builds<2:
            continue
        weight = min(6,builds)/(1+((meters-distance)/400)**2)
        observations.append((weight,seconds/n,wins/n,active,n,builds))
    count = len(observations)
    if count<3 or sum(r[5] for r in observations)<12:
        return None
    if sum(r[2]>0 for r in observations)*3<2*count or sum(r[1]>0 for r in observations)*3<2*count:
        return None
    denom = sum(r[0] for r in observations)
    seconds = sum(r[0]*r[1] for r in observations)/denom
    wins = sum(r[0]*r[2] for r in observations)/denom
    if wins<.006 or seconds<.018:
        return None
    return dict(courses=count,activation=sum(r[3] for r in observations)/sum(r[4] for r in observations),
                seconds=seconds)


def traffic_swap(shop, row, scores, metadata, params, track, checkout):
    """Respect rules and never silently lose a recovery, evolution or locked tier."""
    offers = {c['id']:c for c in shop['choices'] if not c['conflict'] and c['id'] not in params['excluded']}
    taken = set(row['ids'])
    spare = shop['budget']-row['cost']
    if taken-offers.keys():
        return None
    def heal(i):
        return any(e['type']==9 and e.get('rawValue',0)>0 and e.get('targetType')==1
                   for form in offers[i].get('forms') or [i]
                   for b in metadata.get(str(form),{}).get('branches',())
                   for e in b.get('effects',()))
    def value(i):
        return scores[i]['score'] if i in scores and scores[i]['activated'] else 0.
    def changes():
        yield [],[],0,0.
        for i in sorted(taken-set(params['locked'])):
            if heal(i) or offers[i].get('evo') in row['evolved']:
                continue
            old = offers[i]
            yield [i],[],old['price'],value(i)
            for j,c in offers.items():
                if c['group']==old['group'] and c['price']<old['price']:
                    yield [i],[j],old['price']-c['price'],value(i)-value(j)
    best = None
    options = list(changes())
    for sid,score in scores.items():
        if sid in taken or sid not in offers or score['activated']:
            continue
        c = offers[sid]
        forms = c.get('forms') or [sid]
        if len(forms)!=1:
            continue
        prior = estimate(forms[0],metadata,shop['focal']['strategy'],params['course']['courseId'],track['distance'])
        if prior is None:
            continue
        for removed,lower,refund,cost in options:
            left = spare+refund-c['price']
            if left<0 or cost>prior['seconds']:
                continue
            after = sorted(taken.difference(removed).union(lower,[sid]))
            if len({offers[i]['group'] for i in after})!=len(after):
                continue
            merit = (prior['seconds']-cost,-left)
            if best and merit<=best[0]:
                continue
            focal = checkout(after)[0]
            inventory = {s['id'] for s in focal['uma']['skills']}
            if forms[0] not in inventory or not set(row['evolved'])<=inventory:
                continue
            best = merit,dict(ids=after,added=[sid]+lower,removed=removed,cost=shop['budget']-left,
                              courses=prior['courses'],activation=prior['activation'])
    return best[1] if best else None
