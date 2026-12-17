"""Re-price the 200 shops, optionally repeat 40k searches and matched field races offline."""
import argparse
from collections import defaultdict
import csv
import json
from pathlib import Path
import random
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'desktop'))
from advisor_batch import Races, Templates
from advisor_comparison import Comparison
from advisor_opponents import OpponentStudy
from advisor_optimizer import draw_lineup, metric, optimize
from advisor_plans import evolution_plan
from advisor_sampling import TeamDeck
from advisor_settings import configure
from career_shops import offered_tiers, fingerprint
from engine_skill_catalog import references
from service import Service


def rows(suffix=''):
    with (ROOT/'docs'/f'advisor-repurchase{suffix}.csv').open(encoding='utf8',newline='') as f:
        yield from csv.DictReader(f)


def numbers(text):
    return list(map(int,text.split()))


def field(source,historical,shops,cm):
    path = source/'cache/pisces.json' if cm==23 else historical/f'advisor-cm{cm}.json'
    data = json.loads(path.read_bytes())
    group = {k:int(s['trio']) for k,s in shops.items() if int(s['cm'])==cm}
    if {shops[k]['digest'] for k in group}!={fingerprint(data['teams'])}:
        raise ValueError(f'CM{cm} field has changed')
    used = set(group.values())
    # Preserve the original CM23 held-out draw across earlier experiments.
    before = {i for k,i in group.items() if k<=30} if cm==23 else used
    available = [j for j in range(len(data['teams'])) if j not in before]
    size = 8192 if cm==23 else len(available)//2
    held = set(random.Random(137621+4*cm).sample(available,size))
    if held&used or len(group)!=len(used):
        raise ValueError('Source teams must be unique and excluded from the holdout')
    train = [i for i in available if i not in held and i not in used]
    pool = dict(teams=[data['teams'][i] for i in train],meta=data['meta'],
                records=[data['records'][i] for i in train] if data.get('records') else [])
    return data['teams'],pool,[data['teams'][i] for i in sorted(held)]


def make_shop(k,s,focal,career,metadata,refs,course):
    native = [v for v in focal['uma']['skills'] if 100000<=v['id']<200000]
    owned = numbers(s['native'])
    if [v['id'] for v in native]!=owned or focal['uma']['cardId']!=int(s['outfit']):
        raise ValueError(f'Wrong source runner for {k}')
    paid = numbers(s['original'])
    ids = numbers(s['offers'])
    hints = {(career['skills'][str(i)]['group'],rarity):0 for i in ids for rarity in (1,2)}
    tiers = {c['id']:c for c in offered_tiers(career,set(),hints,False,set(),set())}
    choices = [dict(tiers[i],evo=None,extra=i not in paid) for i in ids]
    budget = sum(c['price'] for c in choices if not c['extra'])
    if budget!=int(s['budget']) or [c['price'] for c in choices]!=numbers(s['prices']):
        raise ValueError(f'Prices or budget changed for {k}')
    rules = [career['evolutions'][e] for e in s['evolutions'].split()]
    bare = dict(focal,uma=dict(focal['uma'],skills=native))
    shop = dict(practice=str(k),key=str(k),pending=True,fast=False,budget=budget,rank=5,
                choices=choices,focal=bare,owned=owned,counters=[],progress=[],
                proven=[g for rule in rules for g in rule['groups']])
    track = refs.course_data[str(course['courseId'])]
    shop = configure(shop,{},career,metadata,refs.skill_data,course,track)
    original,_ = evolution_plan(shop,paid,career,metadata)
    if sorted(v['id'] for v in original['uma']['skills'])!=sorted(v['id'] for v in focal['uma']['skills']):
        raise ValueError(f'Original skills did not round-trip for {k}')
    return shop


def search(k,mode,expected,ctx,params,train,mates,shop,master):
    runtime,refs,templates = ctx
    goal = mode.split('-')[1]
    p = dict(params,goal=goal,budget=40000,optimize=True,searchMode='thorough')
    races = Races(runtime,refs,p,{},metric,lambda:None,templates)
    try:
        if races.can_observe:
            races.opponents = OpponentStudy(train,p,shop)
        _,panel,_,_ = optimize(races,shop,master['career'],master['skills'],p,train['teams'],
                                mates,[],lambda *args:None,collect=Comparison,
                                joint_search=mode.startswith('new-'),adaptive=False,align_final=False)
        builds = sorted((r for r in panel.finish() if r['label'].startswith('Build ')),
                        key=lambda r:(-r['value'],r['cost']))
        count = sum(races.counts.values())
        actual = [(sorted(b['ids']),b['solo'],b['team']) for b in builds]
        target = [(numbers(b['purchase']),int(b['personal']),int(b['team'])) for b in expected]
        if count!=40000 or actual!=target:
            raise ValueError(f'Case {k} {mode} differed after {count} races')
        print(k,mode,count,'races, all finalists and win counts matched',flush=True)
    finally:
        races.close()


def replay(k,entries,ctx,params,shop,master,mates,held,run):
    runtime,refs,templates = ctx
    builds = {}
    prices = {o['id']:o for o in shop['choices']}
    for row in entries:
        chosen = numbers(row['purchase'])
        spent = sum(prices[i]['price'] for i in chosen)
        if (spent!=int(row['spent']) or spent>shop['budget'] or
                len({prices[i]['group'] for i in chosen})!=len(chosen)):
            raise ValueError(f"Illegal purchase {k} {row['method']}")
        f,_ = evolution_plan(shop,chosen,master['career'],master['skills'])
        if [v['id'] for v in f['uma']['skills']]!=shop['owned']+numbers(row['skills']):
            raise ValueError(f"Changed evolution {k} {row['method']}")
        builds.setdefault(row['skills'],f)
    if not run:
        return
    n,seed = 4096,1680920+k
    p = dict(params,goal='solo',optimize=False,seed=seed,raceCount=n*len(builds))
    races = Races(runtime,refs,p,{},metric,lambda:None,templates)
    try:
        deck = TeamDeck(held,seed+338)
        rng = random.Random(seed)
        tasks = [(f,*draw) for j in range(n)
                 for draw in [draw_lineup(rng,deck,mates,[],(),j)] for f in builds.values()]
        counts = [[0,0] for _ in builds]
        total = 0
        for j,(team,place,*_) in enumerate(races.resolve(races.submit(tasks),0)):
            result = counts[j%len(builds)]
            result[0] += int(place==0)
            result[1] += int(team)
            total += 1
        final = dict(zip(builds,counts))
        if total!=len(tasks) or any(final[r['skills']]!=[int(r['personal']),int(r['team'])] for r in entries):
            raise ValueError(f'Case {k} has different field outcomes')
        print(k,total,'rematch races, all win counts matched',flush=True)
    finally:
        races.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path,help='Desktop archive with cache/pisces.json, engine and catalog')
    parser.add_argument('--historical',type=Path,help='Directory with archived advisor-cm18.json through advisor-cm22.json')
    parser.add_argument('--cases',type=int,nargs='+',choices=range(1,201),metavar='ID')
    parser.add_argument('--search',nargs='+',choices=['old-solo','old-team','new-solo','new-team'],default=[])
    parser.add_argument('--replay',action='store_true',help='Check held-out win counts')
    args = parser.parse_args()
    shops = {int(s['case']):s for s in rows('-shops')}
    cases,expected = defaultdict(list),defaultdict(list)
    for row in rows():
        cases[int(row['case'])].append(row)
    for row in rows('-finalists'):
        expected[int(row['case']),row['method']].append(row)
    with tempfile.TemporaryDirectory(prefix='advisor-repurchase-') as folder:
        for name in ('data','engine-skill-catalogs'):
            if (args.source/name).is_dir():
                shutil.copytree(args.source/name,Path(folder)/name)
        app = Service(Path(folder),no_proxy=True)
        try:
            _,runtime = app.sandbox.installed()
            refs = references(runtime)
            master = app.game_race_data.read()
            current = None
            checks = 0
            for k in args.cases or shops:
                s = shops[k]
                cm = int(s['cm'])
                course = {i:int(s[i]) for i in ('courseId','weather','ground','season','time','grade')}
                if current!=cm:
                    teams,train,held = field(args.source,args.historical or args.source/'cache',shops,cm)
                    templates = Templates(refs,compact_only=True).load(teams,course) if cm==23 and (args.search or args.replay) else None
                    current = cm
                ctx = runtime,refs,templates
                team = teams[int(s['trio'])]
                z = int(s['slot'])
                mates = team[:z]+team[z+1:]
                shop = make_shop(k,s,team[z],master['career'],master['skills'],refs,course)
                params = dict(course=course,seed=int(s['searchSeed']),field=train['meta']['digest'],role='ace',
                              mood=5,randomMood=False,ids=[],allies=[None,None],event=f'cm{cm}',stress=0)
                if not cases[k]:
                    raise ValueError(f'No results for case {k}')
                replay(k,cases[k],ctx,params,shop,master,mates,held,args.replay)
                for mode in args.search:
                    search(k,mode,expected[k,mode],ctx,params,train,mates,shop,master)
                checks += 1
            print(checks,'original inventories and purchase prices verified')
        finally:
            app.shutdown(False)


if __name__=='__main__':
    main()
