"""Collect paired build outcomes from the training side of the CM split only.

First generate SP-legal candidates with no opponents. Freeze a diverse sample
before opening the field. Use a separate directory from the sealed CM archive.
"""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import importlib.util
from pathlib import Path
import random
from types import SimpleNamespace

import numpy as np

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('training', HERE/'retrain-advisor.py')
training = importlib.util.module_from_spec(spec)
spec.loader.exec_module(training)
sample = training.sample
offline = training.script('solo-artifacts').offline
read = training.read
from advisor_time_trial import Trials
from advisor_plans import best_list, forced_lists, planner
from advisor_ranking import trigger_sets
from advisor_search import eligible
from advisor_solo_search import observed
from advisor_solo_context import SoloContext
from advisor_personalize import proportional_tiers
from advisor_solo_value import averaged, estimate, priorities
from advisor_timing import packages


def observations(choices, checkout, budget, sim):
    """Frozen v1 proposal protocol. Match deletions in four legal contexts."""
    forms = {c['id']:c['evo'] or c['id'] for c in choices}
    rng = sim.random
    for step in range(4):
        todo = set(forms)
        while todo:
            order = rng.sample(choices,len(choices))
            if step%3!=1:
                order.sort(key=lambda c:c['id'] not in todo)
            first = rng.choice(sorted(todo))
            order.sort(key=lambda c:c['id']!=first)
            spare = budget
            used,ids = set(),[]
            for c in order:
                if c['group'] not in used and c['price']<=spare:
                    spare -= c['price']
                    used.add(c['group'])
                    ids.append(c['id'])
            ids.sort()
            seeds = sim.draws(40)
            runner = checkout(ids)[0]
            inv = sample.ids(runner)
            full = sim.race(runner,seeds)
            for i in sorted(todo.intersection(ids)):
                drop = checkout([j for j in ids if i!=j])[0]
                base = sim.race(drop,seeds)
                form = forms[i] if forms[i] in inv else i
                yield [i,form,inv,observed(form,full,base)]
                todo.remove(i)


def proposals(case,ctx,shop,choices,observed):
    """Several exact additive frontiers, joint triggers, and perturbations."""
    sp = shop['budget']
    by_id = {c['id']:c for c in choices}
    forms = {c['id']:c['evo'] or c['id'] for c in choices}
    estimates = defaultdict(list)
    for i,form,inv,obs in observed:
        estimates[i].append(estimate(ctx,form,inv,obs))
    stats = {i:averaged(items) for i,items in estimates.items()}
    adjusted = {}
    for i,x in stats.items():
        if not ctx.effect(forms[i])['available'] or not ctx.describe(forms[i])['traffic'] and not x.isolated:
            x = x._replace(value=0.,direct=0.,pace=0.,chance=0.,gain=0.)
        adjusted[i] = x
    weights = priorities(ctx,by_id,forms,adjusted,set())
    # Preserve the v1 experimental endpoints for reproducibility.
    for name,key in (('aim','speed'),('pkg','package'),('raw','solo')):
        weights[name] = weights.pop(key)
    owed = {}
    for i,x in adjusted.items():
        z = ctx.effect(forms[i])
        gated = z['triggers'] or z['start'] or z['late'] and z['accel']
        owed[i] = x.value-x.gain if not gated and not z['hp'] else 0.
    for group in proportional_tiers(by_id,forms,ctx.metadata,ctx,set()):
        slope = sum(k*owed[i] for i,k in group.items())/sum(k*k for k in group.values())
        for i,k in group.items():
            owed[i] += .58*(slope*k-owed[i])
    weights['owed'] = owed
    models = [weights[k] for k in ('pkg','model','pace')]
    profile = SimpleNamespace(ctx=ctx,by_id=by_id,form=forms,owned=shop['owned'],budget=sp,
        stats=shop['focal']['uma']['stats'],replaces=dict.fromkeys(by_id),
        activation_rate={i:x.chance for i,x in adjusted.items()},health={i:x.gain for i,x in adjusted.items()})
    seen = {}
    def keep(ids):
        if ids:
            seen[tuple(sorted(ids))] = None
    for model in models+[weights[k] for k in ('direct','aim','raw','mechanics')]:
        keep(best_list(choices,sp,model))
    for pack in packages(profile,models,32):
        keep(pack)
    for model in models:
        for ids in trigger_sets(shop,[],choices,ctx.metadata,sp,model):
            keep(ids)
    queue = [(sum(w[i] for i in ids),ids) for w in models[:2] for _,ids in forced_lists(choices,sp,w)]
    for _,ids in sorted(queue,reverse=True):
        keep(ids)
    rng = random.Random(3028+case)
    for _ in range(42):
        w = rng.choice([weights[k] for k in ('model','pkg','aim','pace')])
        keep(best_list(choices,sp,{i:x+rng.gauss(0,.009) for i,x in w.items()}))
    return list(seen)[:120],weights,stats


def select(case,rows):
    """Retain leaders under several hypotheses and diverse counterexamples."""
    def rank(fn):
        return sorted(range(len(rows)),key=lambda i:fn(rows[i]),reverse=True)
    ranks = [rank(fn) for fn in [
        lambda r:r['model'],lambda r:r['pkg'],lambda r:-r['mean'],
        lambda r:-r['mean']+r['adjust'],lambda r:-r['mean']+r['bonus'],
        lambda r:-r['mean']+r['location'],lambda r:-.45*r['mean']+.55*r['pkg']+.45*r['adjust'],
        lambda r:-r['fast']+r['adjust'],lambda r:-r['slow']+r['adjust']]]
    rng = random.Random(498323+case)
    selected = list(dict.fromkeys(h for v in zip(*ranks) for h in v))[:15]
    reserve = [i for i in range(len(rows)) if i not in selected]
    for _ in range(4):
        if not reserve:
            break
        def diversity(h):
            return min(len(set(rows[i]['ids'])^set(rows[h]['ids'])) for i in selected)
        j = max(rng.sample(reserve,min(18,len(reserve))),key=diversity)
        selected.append(j)
        reserve.remove(j)
    return selected+rng.sample(reserve,min(5,len(reserve)))


def candidates(sim,case,shop,ctx,checkout):
    choices = eligible(shop,[],[])[2]
    obs = list(observations(choices,checkout,shop['budget'],sim))
    lists,weights,stats = proposals(case,ctx,shop,choices,obs)
    seeds = sim.draws(128)
    rows = []
    for ids in lists:
        u = checkout(ids)[0]
        draws = sim.race(u,seeds)
        times = sorted(t[0] for t in draws)
        active = Counter(i for _,_,events in draws for i in events)
        when = Counter()
        for _,_,events in draws:
            when.update(events)
        rows.append(dict(ids=ids,inv=sample.ids(u),mean=sum(times)/128,fast=sum(times[:13])/13,
            slow=sum(times[-13:])/13,empty=sum(t[1] for t in draws)/128,sd=float(np.std(times)),
            active=active,when=when,**{key:sum(v[i] for i in ids) for key,v in weights.items()}))
    return dict(case=case,rows=rows,selected=select(case,rows),stats=stats,values=weights,observations=obs,done=sim.done)


def contrast(ctx,doc,number=12):
    """Select close substitutes before opening a field or reading outcomes.

    Every pair differs in recovery, opening speed or a rank condition. The
    first row anchors the seed sequence against the original 24 outcomes.
    """
    rows = doc['rows']
    forms = {i:form for i,form,_,_ in doc['observations']}
    def counts(i):
        skills = [forms[t] for t in rows[i]['ids']]
        effects = [ctx.effect(t) for t in skills]
        return (sum(z['hp'] for z in effects if z['hp'] and not z['velocity'] and not z['instant']),
                sum(ctx.describe(t)['rank_gate'] for t in skills),
                sum(bool(z['start'] or z['start_delay']) for z in effects),
                sum(bool(z['accel']) for z in effects))
    available = [i for i in range(len(rows)) if i not in doc['selected']]
    traits = [counts(i) for i in range(len(rows))]
    sets = [set(r['ids']) for r in rows]
    anchors = doc['selected'][:12]
    priority = sorted(range(len(rows)),key=lambda i:rows[i]['mean']-rows[i]['adjust']-.5*rows[i]['pkg'])
    order = {i:j for j,i in enumerate(priority)}
    chosen = [anchors[0]]
    for j in range(number):
        if not available:
            break
        axis = (0,1,0,2,0,3)[j%6]
        anchor = anchors[j%len(anchors)]
        def key(i):
            difference = traits[i][axis]-traits[anchor][axis]
            return (not difference,abs(difference)<(2 if axis==0 else 1),
                    len(sets[anchor]^sets[i])+.052*order[i],i)
        take = min(available,key=key)
        chosen.append(take)
        available.remove(take)
    return chosen


def lineups(teams,seed,mates,shape,n):
    """One reference matchup or two contrasting sets of complete public trios."""
    rng = random.Random(seed)
    deck = sample.TeamDeck(teams,seed+338)
    for j in range(n):
        if shape=='mixed':
            yield sample.draw_lineup(rng,deck,mates,[],(),j)
        else:
            # Rotate teammates too. Never split an opposing team.
            a,b = deck.take(2)
            pair = rng.sample(deck.take(1)[0],2)
            yield pair+a+b,rng.randrange(1,2**31-1),None


def panel(rt,refs,case,course,doc,teams,mates,templates,checkout,shape='mixed'):
    n = 352 if shape=='mixed' else 256
    seed = (7723010 if shape=='mixed' else 6600730)+case
    p = dict(course=course,field=None,goal='solo',allies=[None,None],stress=0,role='ace',
             mood=5,randomMood=False,optimize=False,seed=seed,raceCount=50000)
    races = sample.Races(rt,refs,p,{},sample.metric,lambda:None,templates)
    selected = doc['selected']
    runners = [checkout(doc['rows'][idx]['ids'])[0] for idx in selected]
    for u,idx in zip(runners,selected):
        if sample.ids(u)!=doc['rows'][idx]['inv']:
            raise ValueError('Skill inventory changed.')
    try:
        draws = list(lineups(teams,seed,mates,shape,n))
        tasks = [(runner,*draw) for draw in draws for runner in runners]
        actuations = [Counter() for _ in runners]
        rows = []
        for j,(won,place,active,tired,_,detail,_) in enumerate(races.resolve(races.submit(tasks),0,final=True)):
            actuations[j%len(runners)].update(active)
            rows.append((place==0,won,place,detail['seconds'],tired,detail['spurt'],detail['ally']))
        if sum(races.counts.values())!=n*len(runners):
            raise ValueError('Incomplete comparison.')
        data = np.asarray(rows).reshape(n,len(runners),7)
        clock = np.sort(data[:,:,3],axis=0)
        result = dict(case=case,count=n,outcomes=data.mean(axis=0).tolist(),fast=clock[:n//10].mean(axis=0).tolist(),
                      slow=clock[-n//10:].mean(axis=0).tolist(),selected=selected)
        if shape!='mixed':
            counts = Counter(1 if x['strategy']==5 else x['strategy'] for d in draws for x in d[0])
            result.update(active=actuations,mix=[counts[i]/(n*8) for i in range(1,5)])
        return result
    finally:
        races.close()


def pressure(team):
    return sum((0,1.,.5,-.5,-1.,1.)[p['strategy']] for p in team)


def load_proposals(path):
    """Use a frozen first stage for selecting training lists, independent of installed weights."""
    import advisor_solo_model as model
    training.script('solo-artifacts').load(path,model)


def alternate_shop(probe,case,course,refs,master,catalog):
    """Reuse the measured alternative pool. Leave the original SP and earned evolutions in place."""
    from advisor_solo_context import course_limits
    shop = sample.shop_for(case,probe['runner'],probe['course'],refs,master)
    if not shop:
        raise ValueError('Missing transfer shop.')
    chosen = {i for r in course['samples'] for i in r['targets']}
    career = master['career']
    skills = career['skills']
    chosen = {career['evolutions'].get(str(i),{}).get('gold',i) for i in chosen}
    ceilings = {}
    for i in chosen:
        c = skills[str(i)]
        g = c['group']
        ceilings[g] = max(ceilings.get(g,0),c['order'])
    tiers = sample.offered_tiers(career,set(),{(g,j):0 for g in ceilings for j in (1,2)},False,set(),set())
    rows = [dict(c,evo=None) for c in tiers if str(c['id']) in catalog and
            skills[str(c['id'])]['order']<=ceilings[c['group']]]
    setup = course['course']
    track = refs.course_data[str(setup['courseId'])]
    new = sample.configure(dict(shop,choices=rows),{},career,master['skills'],refs.skill_data,setup,track)
    course_limits(new,track,setup,master['skills'],definitions=refs.skill_data)
    new['choices'] = [c for c in new['choices'] if not c.get('via')]
    return new


def run(root,dest,step,plan,events,first,last,alternate=None,proposals=None,contrasts=False,bundle=None):
    if contrasts and step=='solo':
        raise ValueError('Contrasts reuse the original solo panel.')
    if proposals:
        load_proposals(proposals)
    if dest.resolve().is_relative_to(root.resolve()):
        raise ValueError('Use a fresh destination outside the sealed training archive.')
    if not events:
        events = sorted(map(int,plan['corpora']))
    if set(events)&set(plan['withheld']) or not set(events)<=set(map(int,plan['corpora'])):
        raise ValueError('Use only training events.')
    with offline(sample,root,bundle) as (rt,refs,master):
        engine = sha256(rt.engine_path.read_bytes()).hexdigest()
        print('Worker',engine,flush=True)
        for event in events:
            seal = plan['corpora'][str(event)]
            manifest = training.verify_event(root,event,seal)
            catalog = read(root/'datasets'/f'cm{event}'/'truth.json')
            course = manifest['course']
            if step!='solo':
                data = read(root/'fields'/f'cm{event}.json')
                train,_,_,_ = sample.split(event,data,root/'historical')
                teams = train['teams']
                templates = sample.Templates(refs,compact_only=True).load(teams,course)
                if step=='packs':
                    groups = dict(front=[t for t in teams if pressure(t)>=1.5],
                                  late=[t for t in teams if pressure(t)<=-1.5])
                    if min(map(len,groups.values()))<32:
                        raise ValueError('Not enough trios for both scenarios.')
            for j,k in enumerate(training.cases(event,manifest['aces']),1):
                if j<first or j>last:
                    continue
                target = dest/({'solo':'development','field':'outcomes','packs':'packs'}[step])/f'{k}.json'
                if contrasts:
                    target = dest/'contrast'/target.relative_to(dest)
                if target.exists():
                    prior = read(target)
                    if prior['case']!=k or step=='packs' and (prior['engine']!=engine or prior['seal']!=seal):
                        raise ValueError('Measurement mismatch.')
                    continue
                probe = read(root/'probes'/f'{k}.json')
                if alternate:
                    study = read(alternate/f'{k}.json')
                    if study['case']!=k or study['seal']!=seal or study['engine']!=engine:
                        raise ValueError('Mismatched study.')
                    course = study['course']
                    shop = alternate_shop(probe,k,study,refs,master,catalog)
                else:
                    shop = sample.shop_for(k,probe['runner'],course,refs,master)
                    if not shop or course!=probe['course']:
                        raise ValueError('Shop unavailable.')
                track = refs.course_data[str(course['courseId'])]
                checkout = planner(shop,master['career'],master['skills']).checkout
                if step=='solo':
                    ctx = SoloContext(master['skills'],track,course,shop['focal'])
                    sim = Trials(rt,refs,dict(course=course,seed=903011+k,mood=5,stress=0),lambda count:None)
                    try:
                        result = candidates(sim,k,shop,ctx,checkout)
                    finally:
                        sim.close()
                else:
                    doc = read(dest/'development'/f'{k}.json')
                    if doc['case']!=k:
                        raise ValueError('Wrong candidate source.')
                    if contrasts:
                        ctx = SoloContext(master['skills'],track,course,shop['focal'])
                        ctx.apply_course(5)
                        doc['selected'] = contrast(ctx,doc)
                    if step=='field':
                        result = panel(rt,refs,k,course,doc,teams,probe['mates'],templates,checkout)
                    else:
                        result = dict(case=k,seal=seal,engine=engine,
                                      **{key:panel(rt,refs,k,course,doc,g,[],templates,checkout,key)
                                         for key,g in groups.items()})
                if contrasts:
                    ref = read(dest/target.relative_to(dest/'contrast'))
                    panels = ((result,ref),) if step=='field' else ((result[t],ref[t]) for t in ('front','late'))
                    for new,old in panels:
                        if new['selected'][0]!=old['selected'][0] or new['outcomes'][0]!=old['outcomes'][0]:
                            raise ValueError(f'Unpaired contrast for {k}.')
                    result.update(engine=engine,seal=seal)
                if alternate:
                    result.update(course=course,seal=seal,engine=engine)
                sample.write(target,result)
                print(k,step,len(result.get('selected',())),flush=True)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('destination',type=Path)
    parser.add_argument('step',choices=['solo','field','packs'])
    parser.add_argument('--plan',type=Path,default=training.PLAN)
    parser.add_argument('--bundle',type=Path,help='Reference simulator bundle root')
    parser.add_argument('--events',nargs='+',type=int)
    parser.add_argument('--first',type=int,default=1)
    parser.add_argument('--last',type=int,default=99)
    parser.add_argument('--courses',type=Path,help='Use the extended course pool as the training shops.')
    parser.add_argument('--proposals',type=Path,help='Frozen first-stage estimator from fit-solo-advisor.')
    parser.add_argument('--contrasts',action='store_true',help='Rematch additional close substitutes on the original draws.')
    args = parser.parse_args()
    run(args.root,args.destination,args.step,read(args.plan),args.events,args.first,args.last,args.courses,args.proposals,args.contrasts,args.bundle)
