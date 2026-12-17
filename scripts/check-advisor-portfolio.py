"""Offline paired 40k search comparison. See docs/advisor-portfolio.md.

Record purchases with one checkout, then evaluate another against those
purchases. The baseline file is private. The output has no runner identities.
"""
import argparse
from copy import deepcopy
import csv
import importlib.util
import json
import random
from itertools import islice
from pathlib import Path
import sys

spec = importlib.util.spec_from_file_location('validation',Path(__file__).with_name('validate-solo-search.py'))
validation = importlib.util.module_from_spec(spec)
spec.loader.exec_module(validation)
sample,solo,training = validation.sample,validation.solo,validation.training
from advisor_solo_context import SoloContext, course_limits
from advisor_effort import reference


def cases(args,refs,master):
    plan = training.read(args.plan)
    for event in args.events:
        if event not in plan['withheld'] or str(event) in plan['corpora']:
            raise ValueError('Use a withheld event only.')
        course = sample.settings(event)
        name = 'cm16-post.json' if event==16 else f'cm{event}.json'
        data = sample.read(args.withheld/name)
        if data['meta']['courseId']!=course['courseId']:
            raise ValueError('Snapshot and course disagree.')
        train,held,fresh,probe = sample.split(event,data,args.root/'historical')
        pre = sample.Templates(refs,compact_only=True).load(train['teams'],course) if args.mode=='cm' else None
        post = sample.Templates(refs,compact_only=True).load(held['teams'],course)
        reserve = args.panel!='fresh'
        offset = (112 if args.panel=='last' else 80) if reserve else (184 if event==17 else 288)
        start = (460 if args.panel=='last' else 420) if reserve else offset
        if args.panel=='alternatives':
            offset,start = 130,630
        source = validation.entrants(event,probe if reserve else fresh,course,refs,master,False,args.root)
        group = list(islice(source,offset,offset+args.count))
        if len(group)!=args.count:
            raise ValueError(f'Insufficient distinct entrants at CM{event}.')
        for index,(mates,shop) in enumerate(group,1):
            yield event,event*1000+start+index,shop,mates,course,train,held,pre,post


def mechanics(refs,master,k,shop,course):
    """Report first-order numbers for every available form. No races."""
    runner = shop['focal']
    ctx = SoloContext(master['skills'],refs.course_data[str(course['courseId'])],course,runner)
    ctx.apply_course(5)
    effort = reference(refs,ctx,runner,5)
    if effort is None:
        raise ValueError('A simulator with HP parameters is required.')
    for c in shop['choices']:
        if c.get('conflict'):
            continue
        for i in c.get('forms') or [c['id']]:
            metres,hp,late = effort.skill(i)
            low,high = effort.bounds(i)
            yield [k,i,c['price'],round(effort.stamina,2),round(effort.margin,3),
                   round(hp,3),round(low,3),round(high,3),round(metres,3),round(late,3)]


def alternatives(rt,refs,post,master,key,course,mates,held,shop,offers,previous,current,quickest):
    """Compare both ordered lists on identical held draws, including tier rolls."""
    n = 4096
    names = [[prefix+str(i) for i in range(len(group))]
             for prefix,group in (('a',previous),('b',current))]
    purchases = dict(zip(names[0]+names[1],previous+current,strict=True))
    focal,keys = solo.inventories(key,shop,purchases,offers,master,None)
    seed = 746325+key
    p = dict(course=course,field=None,goal='solo',allies=[None,None],stress=0,role='ace',
             mood=5,randomMood=False,optimize=False,seed=seed,n=n,rematch=True,raceCount=n*len(focal))
    rng = random.Random(seed)
    deck = sample.TeamDeck(held['teams'],seed+338)
    races = sample.Races(rt,refs,p,{},sample.metric,lambda:None,post,tier_metadata=master['skills'])
    totals = {k:[[0,0,0],[0,0,0]] for k in focal}
    order = list(focal)
    try:
        group = races.matched(list(focal.values()))
        if not races.tier_draws or (len(group)>1 and '_rolls' not in group[0]):
            raise ValueError('This replay needs matched tier draws.')
        for half in range(2):
            tasks = [(runner,*draw) for j in range(half*n//2,(half+1)*n//2)
                     for draw in [sample.draw_lineup(rng,deck,mates,(),(),j)] for runner in group]
            for index,(won,place,_,empty,*_) in enumerate(races.batch(tasks)):
                row = totals[order[index%len(group)]][half]
                row[0] += place==0
                row[1] += won
                row[2] += empty
        if len(deck.seen)!=n*2 or sum(races.counts.values())!=n*len(group):
            raise ValueError('Incomplete held panel.')
    finally:
        races.close()
    def score(label,h,j=0):
        return totals[keys[label]][h][j]
    def split(group):
        return sum(score(max(group,key=lambda k:score(k,h)),1-h) for h in range(2))
    return [n,len(previous),len(current),
            *[score(g[0],0,j)+score(g[0],1,j) for j in range(3) for g in names],
            *map(split,names),sum(score(names[1][quickest],h) for h in range(2)) if quickest is not None else '']


def run(args):
    # The second reserved slice begins 32 entrants after the first one.
    lists = args.panel=='alternatives'
    limit = 28 if lists else 32 if args.panel=='reserve' else 50
    if args.count<1 or args.count>limit or len(set(args.events))!=len(args.events):
        raise ValueError(f'Use 1 to {limit} cases per event and distinct events.')
    frozen = sample.read(args.compare) if args.compare else {}
    records = {}
    writer = csv.writer(sys.stdout,lineterminator='\n')
    if args.mechanics:
        writer.writerow(['case','form','sp','effectiveStamina','marginPct','netHpPct',
                         'minOneCastM','maxOneCastM','expectedCastM','lateShare'])
    if args.compare and lists:
        writer.writerow(['case','panel','mode','draws','priorCount','newCount','beforePersonal','afterPersonal',
                         'beforeTeam','afterTeam','beforeEmpty','afterEmpty','beforeSplitPick','afterSplitPick',
                         'fastestAveragePersonal'])
    elif args.compare:
        writer.writerow(['case','event','mode','draws','oldWins','newWins','oldTeam','newTeam','oldEmpty','newEmpty'])
    with solo.offline(sample,args.root,args.bundle) as (rt,refs,master):
        for event,k,shop,mates,course,train,held,pre,post in cases(args,refs,master):
            if args.mechanics:
                writer.writerows(mechanics(refs,master,k,shop,course))
                continue
            seed = 678330+k
            stamp = dict(shop=sample.fingerprint(shop),field=train['meta']['digest'],mode=args.mode,
                         seed=seed,engine=rt.expected_engine_sha256,course=course,panel=args.panel)
            if args.compare and frozen.get(str(k),{}).get('stamp')!=stamp:
                raise ValueError(f'Changed inputs at {k}.')
            offers = {c['id']:c for c in shop['choices'] if not c.get('conflict')}
            original = deepcopy(shop) if lists else None
            quickest = None
            if args.mode=='cm':
                pick = validation.tuned(rt,refs,pre,master,event,course,mates,deepcopy(shop),train,seed,current=True,shortlist=lists)
            else:
                course_limits(shop,refs.course_data[str(course['courseId'])],course,master['skills'],
                              mood=5,definitions=refs.skill_data)
                offers.update({c['id']:c for c in shop['choices'] if c.get('via')})
                result = solo.choose(k,rt,refs,shop,course,master,seed,shortlist=lists)
                pick = result['picks'] if lists else result['pick']
                quickest = result.get('quickest')
            if args.record:
                records[str(k)] = dict(stamp=stamp,pick=pick)
                continue
            # Saved checkouts enter only after the new search has finished.
            if lists:
                counts = alternatives(rt,refs,post,master,k,course,mates,held,original,offers,
                                      frozen[str(k)]['pick'],pick,quickest)
                writer.writerow([k,'development' if k%1000<643 else 'fresh',args.mode,*counts])
                continue
            purchases = dict(old=frozen[str(k)]['pick'],new=pick)
            focal,keys = solo.inventories(k,shop,purchases,offers,master,None)
            judge = 746325+k
            scores = solo.judge(k,(rt,refs,post),course,mates,held,focal,keys,judge,4096)
            writer.writerow([k,event,args.mode,4096,*[scores[key][j] for j in (0,1,3) for key in purchases]])
    if args.record:
        with args.record.open('x',encoding='utf8') as out:
            json.dump(records,out,separators=(',',':'))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('withheld',type=Path)
    p.add_argument('--plan',type=Path,default=training.PLAN)
    p.add_argument('--bundle',type=Path,required=True)
    p.add_argument('--events',type=int,nargs='+',default=[16,17])
    p.add_argument('--count',type=int,required=True)
    p.add_argument('--panel',choices=['fresh','reserve','last','alternatives'],default='fresh')
    p.add_argument('--mode',choices=['cm','custom'],required=True)
    action = p.add_mutually_exclusive_group(required=True)
    action.add_argument('--record',type=Path)
    action.add_argument('--compare',type=Path)
    action.add_argument('--mechanics',action='store_true',help='Print the flat-course reference without racing.')
    run(p.parse_args())
