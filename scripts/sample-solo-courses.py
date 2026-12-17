"""Generate transfer cases on other playable courses, using only training trios.

The ace and anonymous peers keep their original distance and surface grades.
These are controlled counterfactuals, not observations of actual events.
Do not open the fresh or held partitions to generate a checkout.
"""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import importlib.util
from pathlib import Path
import random

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('training', HERE/'retrain-advisor.py')
training = importlib.util.module_from_spec(spec)
spec.loader.exec_module(training)
sample = training.sample
offline = training.script('solo-artifacts').offline
pressure = training.script('sample-solo-builds').pressure
read = training.read
from advisor_field import mismatch
from advisor_plans import best_list
from advisor_solo_context import SoloContext, course_limits
from advisor_solo_search import observed, inventory
from advisor_time_trial import Trials
from career_shops import native_skills


def layouts(refs,plan):
    """Cycle through other tracks per distance, without turning reserves into training examples."""
    events=sorted(map(int,plan['corpora']))
    banned={sample.settings(e)['courseId'] for e in [*events,*plan['withheld']]}
    options=defaultdict(list)
    for i in sorted(map(int,refs.app_courses)):
        if i in banned:continue
        track=refs.course_data[str(i)]
        options[track['distanceType'],track['surface']].append(i)
    result={}
    groups=defaultdict(list)
    for e in events:
        c=refs.course_data[str(sample.settings(e)['courseId'])]
        groups[c['distanceType'],c['surface']].extend(training.cases(e,plan['acesPerEvent']))
    for key,ids in sorted(groups.items()):
        d,g=key
        take=options[key][:]
        for (dist,surface),v in options.items():
            if d==dist and surface!=g and (d,surface) not in groups:
                take.extend(v)
        if not take:
            raise ValueError('No alternative course for this class.')
        rng=random.Random(633046+d*47+g)
        rng.shuffle(ids)
        for j,k in enumerate(ids):
            if j%len(take)==0:
                rng.shuffle(take)
            cid=take[j%len(take)]
            season,weather,ground=rng.randint(1,4),rng.choice([1,1,1,2,2,3,4]),rng.choice([1,1,1,2,2,3,4])
            result[k]=dict(courseId=cid,time=rng.choice([1,2,2,2,3]),grade=100,season=season,weather=weather,ground=ground)
    return result

def supplemental(k,course,probe,refs,master,rng,catalog):
    """Broaden the shop with gated, recovery and other alternatives."""
    skills=master['career']['skills']
    defs=master['skills']
    track=refs.course_data[str(course['courseId'])]
    runner=probe['runner']
    style=runner['strategy']
    card=runner['uma']['cardId']
    s0=sample.shop_for(k,runner,probe['course'],refs,master)
    if not s0:
        raise ValueError('No historical shop for this runner.')
    shop=sample.configure(s0,{},master['career'],defs,refs.skill_data,course,track)
    course_limits(shop,track,course,defs,definitions=refs.skill_data)
    ctx=SoloContext(defs,track,course,shop['focal'])
    ctx.apply_course(5)
    own=set(shop['owned'])
    native=native_skills(master['career'],card,5)
    available=[]
    for key,m in skills.items():
        i=int(key)
        if key not in catalog or key not in refs.skill_data or not m.get('cost') or m['order']<=0 or m['rarity'] not in (1,2) or i in own or i==202051:continue
        if 900000<=i<1000000 and i//10%10000==card//100-1000:continue
        if mismatch(refs.skill_data[key],style,track,course):continue
        info=ctx.describe(i)
        z=ctx.effect(i)
        if not z['available'] or z['rival_hp'] or z['rival_speed']:continue
        if not any(z[s]>0 for s in ('velocity','instant','accel','hp','green_speed','green_stamina','green_power','green_guts','green_wit','lane','start_delay')):continue
        if any(typ in ctx.text[i] for typ in ('is_exist_chara_id','is_other_character_activate_advantage_skill','is_activate_other_skill_detail')):continue
        available.append(i)
    orig={r['id'] for r in shop['choices'] if not r['conflict'] and not r.get('via')}
    add=[i for i in sorted(available) if i not in orig]
    rng.shuffle(add)
    included=set()
    for i in sorted(orig):
        if i in available:included.add(i)
    included.update(i for i in native if i in available)
    for test,size in [(lambda i:ctx.effect(i)['hp']>0,3),
                      (lambda i:ctx.effect(i)['accel']>0 and ctx.describe(i)['rank_gate'],3),
                      (lambda i:ctx.describe(i)['contact'],3),
                      (lambda i:ctx.describe(i)['traffic'] and ctx.describe(i)['rivals'],2),
                      (lambda i:True,11)]:
        included.update([i for i in add if i not in included and test(i)][:size])
    hints={}
    cap={}
    for i in sorted(included):
        m=skills[str(i)]
        group=m['group']
        cap[group]=max(cap.get(group,0),m['order'])
        for j in (1,2):hints[group,j]=0
    rows=[dict(c,evo=None,extra=c['id'] not in orig) for c in sample.offered_tiers(master['career'],set(),hints,False,set(),set())
          if c['id'] in available and skills[str(c['id'])]['order']<=cap[c['group']]]
    shop=sample.configure(dict(shop,choices=rows),{},master['career'],defs,refs.skill_data,course,track)
    choices=[c for c in shop['choices'] if not c['conflict']]
    prices={c['id']:c['price']for c in choices}
    seen=Counter()
    for j in range(4):
        # diverse full contexts. First candidate uses original paid inventory where possible.
        vals={}
        for c in choices:
            i=c['id']
            m=ctx.effect(i);f=ctx.describe(i)
            v=.026+.64*min(.16,max(0.,f['mechanical']))+.02*(m['hp']>0)
            if j==0:v+=.068*int(not c['extra'])
            if j==1:v+=.05*(m['accel']>0)+.025*f['traffic']
            if j==2:v+=.09*(m['hp']>0)+.036*f['contact']
            if j>0:v*=1 if seen[i]==0 else .43 if seen[i]==1 else .3
            vals[i]=(v*rng.uniform(.4,1.45))*(max(1,prices[i])/170)**.55
        ids=best_list(choices,shop['budget'],vals)
        u=sample.evolution_plan(shop,ids,master['career'],defs)[0]
        targets=[i for i in inventory(u) if i not in own]
        if not targets:raise ValueError('No targets')
        seen.update(ids)
        yield u,targets

def study(rt,refs,master,probe,k,settings,train,groups,library,catalog):
    rng=random.Random(860517+k)
    trial=Trials(rt,refs,dict(course=settings,mood=5,stress=0,seed=734880+k),lambda _:None)
    n=160; pilots=48
    seed=5021887+k
    obs=[]
    params=dict(course=settings,field=None,goal='solo',allies=[None,None],stress=0,role='ace',mood=5,randomMood=False,
           optimize=False,seed=seed,raceCount=40000)
    sim=sample.Races(rt,refs,params,{},sample.metric,lambda:None,library)
    try:
        variants=list(supplemental(k,settings,probe,refs,master,rng,catalog))
        choices=['mixed','front','late','mixed']
        rng.shuffle(choices)
        tasks=[]
        samples=[]
        for j,(runner,ids) in enumerate(variants):
            shape=choices[j]
            source=train if shape=='mixed' else groups[shape]
            if len(source)<16:raise ValueError('Too few trios')
            rng2=random.Random(seed+8323*j)
            deck=sample.TeamDeck(source,seed+338+8323*j)
            forms=[runner]+[sim.omission(runner,i) for i in ids]
            pop=Counter()
            for x in range(n):
                mates=probe['mates'] if (shape=='mixed' and x%2==0) else rng2.sample(deck.take(1)[0],2)
                others,s,f=sample.draw_lineup(rng2,deck,mates,[],(),x)
                pop.update((1 if p['strategy']==5 else p['strategy']) for p in others)
                tasks.extend((u,others,s,f) for u in forms)
            samples.append(dict(shape=shape,mix=[pop[i]/(n*8) for i in range(1,5)]))
        pending=sim.submit(tasks)
        for meta,(u,targets) in zip(samples,variants,strict=True):
            seeds=trial.draws(pilots)
            full=trial.race(u,seeds)
            effects=[]
            for i in targets:
                other=dict(u,uma=dict(u['uma'],skills=[s for s in u['uma']['skills'] if s['id']!=i]))
                effects.append(observed(i,full,trial.race(other,seeds)))
            meta['observations']=effects
        results=sim.resolve(pending,0,final=True)
        for meta,(u,targets) in zip(samples,variants,strict=True):
            meta.update(sample.collect(results,u,targets,n,False))
        if next(results,None) is not None or sum(sim.counts.values())!=len(tasks):raise ValueError('Missing outcomes')
        return dict(case=k,seed=seed,count=len(tasks),solo=trial.done,course=settings,n=n,pilots=pilots,
                    samples=samples)
    finally:
        sim.close()
        trial.close()


def generate(root,destination,plan,events,first,last,bundle=None):
    if destination.resolve().is_relative_to(root.resolve()):
        raise ValueError('Keep new measurements outside the sealed archive.')
    train_events = set(map(int,plan['corpora']))
    if train_events.intersection(plan['withheld']) or set(events or ())-train_events:
        raise ValueError('Use only the training split.')
    with offline(sample,root,bundle) as (rt,refs,master):
        tracks = layouts(refs,plan)
        engine = sha256(rt.engine_path.read_bytes()).hexdigest()
        print(len(tracks),'runners on',len({s['courseId'] for s in tracks.values()}),'courses',engine,flush=True)
        for event in events or sorted(train_events):
            seal = plan['corpora'][str(event)]
            manifest = training.verify_event(root,event,seal)
            catalog = read(root/'datasets'/f'cm{event}'/'truth.json')
            data = read(root/'fields'/f'cm{event}.json')
            train,_,_,_ = sample.split(event,data,root/'historical')
            teams = train['teams']
            lib = sample.Templates(refs,compact_only=True).load(teams,manifest['course'])
            groups = dict(front=[t for t in teams if pressure(t)>=1.5],late=[t for t in teams if pressure(t)<=-1.5])
            for j,k in enumerate(training.cases(event,manifest['aces']),1):
                if j<first or j>last:
                    continue
                dest = destination/f'{k}.json'
                if dest.exists():
                    doc = read(dest)
                    if (doc['engine']!=engine or doc['seal']!=seal or doc['case']!=k or doc['course']!=tracks[k]):
                        raise ValueError(f'Unmatched course measurements for {k}.')
                    continue
                probe = read(root/'probes'/f'{k}.json')
                doc = study(rt,refs,master,probe,k,tracks[k],teams,groups,lib,catalog)
                doc.update(seal=seal,engine=engine)
                sample.write(dest,doc)
                print(k,doc['course']['courseId'],doc['count'],doc['solo'],flush=True)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('destination',type=Path)
    parser.add_argument('--plan',type=Path,default=training.PLAN)
    parser.add_argument('--bundle',type=Path,help='Reference simulator bundle root')
    parser.add_argument('--events',nargs='+',type=int)
    parser.add_argument('--first',type=int,default=1)
    parser.add_argument('--last',type=int,default=99)
    args = parser.parse_args()
    generate(args.root,args.destination,read(args.plan),args.events,args.first,args.last,args.bundle)
