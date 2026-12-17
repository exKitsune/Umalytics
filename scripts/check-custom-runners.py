"""Exercise all playable outfits in Custom race without using opponent data.

Run just the eligibility and omission checks by default. --search runs
each full optimization and validates the checkout and explanations.
"""
import argparse
from collections import Counter
import importlib.util
from pathlib import Path
import random
from statistics import median
import time

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('roster',HERE/'sample-solo-roster.py')
roster = importlib.util.module_from_spec(spec)
spec.loader.exec_module(roster)
from advisor_custom import custom_shop
from advisor_plans import planner
from advisor_settings import constraints, configure
from advisor_solo_context import course_limits, SoloContext
from advisor_solo_search import Search, inventory
from advisor_solo_endurance import MAX_DEBUFFERS
from advisor_time_trial import Trials, evaluate
from sandbox_inputs import APTITUDE_KEYS


def fixture(master,refs,card,index,tracks):
    """Vary settings, price, unlocks, ownership and rules independently of the search."""
    rng = random.Random(2737411+card*31+index)
    career = master['career']
    grades = master['localCatalog']['aptitudes'][str(card)]
    course,runner = roster.runner(card,grades,index,rng,tracks)
    track = refs.course_data[str(course['courseId'])]
    unique,offers,evo = roster.outfit(master,card)
    skills = career['skills']
    metadata = master['skills']
    ctx = SoloContext(metadata,track,course,runner)
    mood = 1+index%5
    ctx.apply_course(mood)
    owned = [dict(id=unique,level=index%6+1)]
    uma = dict(cardId=card,stats=runner['uma']['stats'],fans=300000,skills=owned,
               aptitudes=dict(zip(APTITUDE_KEYS,grades)))
    levels = {}
    for key,skill in skills.items():
        i = int(key)
        if (not skill.get('cost') or skill['order']<=0 or skill['rarity'] not in (1,2) or key not in refs.skill_data
                or i==202051 or 300000<=i<400000 or 900000<=i<1000000 and i//10%10000==card//100-1000):
            continue
        levels.setdefault(skill['group'],[]).append(i)
    for row in levels.values():
        row.sort(key=lambda i:skills[str(i)]['order'])
    pool = [g for g,row in levels.items() if g not in offers and ctx.effect(row[0])['available']]
    for g in rng.sample(pool,min(len(pool),23+index%10)):
        offers[g] = rng.choice(levels[g])
    if index%3==0:
        for g in rng.sample(sorted(set(levels)-set(offers)),4):
            offers[g] = levels[g][0]
    learned = set()
    for g,k in list(offers.items()):
        if g in levels and levels[g].index(k)>0 and rng.random()<.33:
            learned.add(g)
            owned.append(dict(id=levels[g][0],level=1))
    for g in rng.sample(sorted(offers),index%7):
        if offers[g] not in evo and g not in learned:
            owned.append(dict(id=offers.pop(g),level=1))
    choices = [dict(id=i,hint=rng.randint(0,5),white=rng.randint(0,5)) for i in offers.values()]
    done = sorted({k for r in career['evolutions'].values() if r['card']==card
                   for group in r['groups'] for k in group if rng.random()<.65})
    data = dict(uma=uma,budget=rng.randrange(750,2700),offers=choices,strategy=runner['strategy'],
                rank=5,fast=bool(index%2),completed=done)
    shop = custom_shop(data,master,refs.skill_data)
    skip = [v for v in evo.values() if rng.random()<.17]
    shop = configure(shop,{},career,metadata,refs.skill_data,course,track,skip)
    course_limits(shop,track,course,metadata,mood,refs.skill_data)
    n = index%17+2
    options = dict(course=course,locked=[],excluded=[],stress=[0,0,1,3,6][index%5],mood=mood,
        seed=rng.randrange(1,2**30),kind='custom',optimize=True,ids=[],goal='time',fieldSize=n,
        allyCount=min(n-2,(index//3)%3),risk=['balanced','reliable','upside'][index%3],
        pack=['mixed','mixed','front','late'][index//2%4],budget=40000,searchMode='thorough')
    if not options['stress'] and index%2:
        options['debuffers'] = min((index//3)%5,n-1-options['allyCount'],MAX_DEBUFFERS)
    if index%4:
        options['lineup'] = [rng.randrange(1,6) if index%4==3 or rng.random()<.44 else 0 for _ in range(n-1)]
    eligible = [c for c in shop['choices'] if not c['conflict'] and not c.get('via') and c['price']<data['budget']*.33]
    rng.shuffle(eligible)
    groups = set()
    for c in eligible:
        if len(options['locked'])<index%3 and c['group'] not in groups:
            options['locked'].append(c['id'])
            groups.add(c['group'])
        elif len(options['excluded'])<index%4:
            options['excluded'].append(c['id'])
    constraints(shop,options['locked'],options['locked'],options['excluded'])
    return shop,options


def validate(trial,shop,p,metadata,career,search):
    buy = planner(shop,career,metadata).checkout
    if not search:
        query = Search(trial,shop,career,metadata,p)
        plan,_ = query.plan()
        for ids,tests in plan:
            for dropped in (None,*tests):
                row = buy(tuple(p['locked'])+tuple(k for k in ids if k!=dropped))[0]
                if len(inventory(row))>100:
                    raise ValueError('Overfilled inventory.')
        if set().union(*(set(r[1]) for r in plan))!=set(query.by_id):
            raise ValueError('Missing omission pilot.')
        return Counter(eligible=len(query.by_id))
    rows,scores = evaluate(trial,shop,career,metadata,p,[],{},lambda *a:None)
    if not p['budget']-6<=trial.done<=p['budget'] or len(scores)!=p['search']['eligible']:
        raise ValueError('Budget or pilot coverage changed.')
    cards = {c['id']:c for c in shop['choices']}
    if not rows or sorted(p['buildOrder'])!=sorted(r['label'] for r in rows):
        raise ValueError('Incomplete ranking.')
    for row in rows:
        ids = row['ids']
        paid = buy(ids)[0]
        if (not set(p['locked'])<=set(ids) or set(p['excluded']).intersection(ids)
                or set(p['expectation'].get('blocked',())).intersection(ids)
                or not sum(cards[i]['price'] for i in ids)==row['cost']<=shop['budget']
                or len({cards[i]['group'] for i in ids})!=len(ids)):
            raise ValueError('Illegal checkout.')
        field = row['advice'].get('endurance')
        if p['stress'] or row['samples']<64:
            if field is not None:
                raise ValueError('Double-counted stamina drain or insufficient timing evidence.')
        else:
            limit = min(MAX_DEBUFFERS,p['fieldSize']-p['allyCount']-1)
            values = field['estimates']
            if (field['count']!=p.get('debuffers') or len(values)!=limit+1 or sorted(values)!=values
                    or not all(0<=v<=1 for v in values) or not 0<field['typicalError']<1):
                raise ValueError('Invalid field pressure estimates.')
        facts = row['advice']['skills']
        if ({int(i) for i in facts}!=set(inventory(paid)) or len(row['advice']['checks'])!=len(ids)
                or any(not 0<=v<=row['samples'] for v in row['activations'].values())
                or any(not 0<=x.get('opportunity',0)<=1 for x in facts.values())
                or not row['fastDecile']<=row['finishTime']+.001<=row['slowDecile']+.002 or not row.get('health')):
            raise ValueError('Missing or invalid build evidence.')
    winner = next(r for r in rows if r['label']==p['buildOrder'][0])
    return Counter(eligible=len(scores),recommendations=len(rows),evolved=bool(winner['evolved']),
                   trials=trial.done,screened=p['search']['screened'])


def run(args):
    plan = roster.sample.read(args.plan)
    with roster.offline(roster.sample,args.root,args.bundle) as (worker,refs,master):
        tracks = roster.courses(plan,refs)
        totals = Counter()
        times = []
        seen = set()
        aptitudes = master['localCatalog']['aptitudes']
        career = dict(master['career'],aptitudes=aptitudes)
        for idx,card in enumerate(sorted(map(int,aptitudes))):
            if args.cards and card not in args.cards:
                continue
            shop,p = fixture(master,refs,card,idx,tracks)
            sim = Trials(worker,refs,p,lambda n:None)
            start = time.perf_counter()
            try:
                totals.update(validate(sim,shop,p,master['skills'],career,args.search))
            except Exception as error:
                raise RuntimeError(f'Failed on outfit {card}.') from error
            finally:
                sim.close()
            times.append(time.perf_counter()-start)
            totals.update(dict(outfits=1,fast=shop['fast'],locks=bool(p['locked']),excluded=bool(p['excluded']),
                               drain=bool(p['stress']),pressure='debuffers' in p,lineups='lineup' in p))
            seen.add(p['fieldSize'])
            if idx%10==0:
                print('Checked',idx,card,flush=True)
        if not times or args.cards and set(args.cards)-set(map(int,aptitudes)):
            raise ValueError('Unknown outfit.')
        print(dict(totals),'field sizes',sorted(seen),'median seconds',round(median(times),3))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('--plan',type=Path,default=roster.training.PLAN)
    parser.add_argument('--bundle',type=Path)
    parser.add_argument('--search',action='store_true')
    parser.add_argument('--cards',type=int,nargs='+')
    run(parser.parse_args())
