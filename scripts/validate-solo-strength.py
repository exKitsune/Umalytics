"""Do changes in assumed ability improve complete builds on real stronger fields?

One held-out runner per shop. Draw two opposing trios from matching tails
of *each* observed strategy/debuffer composition, preserving frequencies
and pairings. Only the event-specific reference sees its own training trios.
Neither ranks nor recorded results are inputs to the strength strata.
"""
import argparse
from collections import defaultdict
from copy import deepcopy
import csv
import importlib.util
from itertools import islice
from pathlib import Path
import random

import numpy as np

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('suite',HERE/'validate-solo-search.py')
suite = importlib.util.module_from_spec(spec)
spec.loader.exec_module(suite)
solo,sample,training = suite.solo,suite.sample,suite.training
art = training.script('solo-artifacts')
roster = training.script('sample-solo-roster')
from advisor_solo_context import random_gold

EVENT,SKIP,COUNT,DRAWS = 23,245,60,4096
LEVELS = ('weaker','stronger')
ARMS = ('typical',*LEVELS)
MEASURES = ('personal','team','empty')
COLUMNS = ('case','style','budget','offers','extra','draws','field','method','trials',*MEASURES,'pick')
ARCHIVE = HERE.parent/'docs/advisor-solo-strength.csv'


def strata(source,master):
    """Pair bottom and top quarters by rank within lineup. Ties use shuffled order."""
    evo = set(map(int,master['career']['evolutions']))
    def quality(team):
        values = [[sum(p['uma']['stats'].values()),len(sample.ids(p)),len(evo.intersection(sample.ids(p)))]
                  for p in team if not bool(p.get('debuffer'))]
        return np.mean(values,axis=0)
    teams = [team for team in source['teams'] if any(not bool(p.get('debuffer')) for p in team)]
    raw = np.array(list(map(quality,teams)))
    # An equal contribution from stats and skills, with a smaller credit for evolutions.
    score = ((raw-raw.mean(0))/np.maximum(raw.std(0),.01))@np.array([1,1,.5])
    groups = defaultdict(list)
    for i,team in enumerate(teams):
        groups[tuple(sorted((p['strategy'],bool(p.get('debuffer'))) for p in team))].append(i)
    indices = {k:[] for k in LEVELS}
    rng = random.Random(739021)
    for group in groups.values():
        rng.shuffle(group)
        group.sort(key=score.__getitem__)
        n = len(group)//4
        if n:
            indices['weaker'].extend(group[:n])
            indices['stronger'].extend(reversed(group[-n:]))
    output = {}
    for level,idx in indices.items():
        selected = [teams[i] for i in idx]
        print(level,len(idx),'teams. Mean ace stats, skills, evos',raw[idx].mean(0).round(3),flush=True)
        output[level] = dict(teams=selected,meta=dict(source['meta'],digest=sample.fingerprint(selected)))
    return output


def pool(args,refs,master):
    event = EVENT
    course = sample.settings(event)
    plan = training.read(training.PLAN)
    manifest = training.verify_event(args.root,event,plan['corpora'][str(event)])
    data = sample.read(args.root/'fields'/f'cm{event}.json')
    if data['meta']['digest']!=manifest['field'] or data['meta']['courseId']!=course['courseId']:
        raise ValueError('Field mismatch.')
    train,held,fresh,_ = sample.split(event,data,args.root/'historical')
    check = sample.read(args.corpus/'strength-catalog.json')
    if roster.digest(check)!=sample.read(args.corpus/'strength/manifest.json')['catalog']:
        raise ValueError('Different support card pool.')
    train,held = strata(train,master),strata(held,master)
    templates = sample.Templates(refs,compact_only=True)
    for f in (held,train):
        for group in f.values():
            templates.load(group['teams'],course)
    candidates = sample.contestants(event,fresh,course,refs,master,False)
    seen = set()
    for _,team,_,_ in islice(candidates,SKIP):
        seen.update(sample.signature(team))
    found = 0
    for _,team,slot,original in candidates:
        signs = sample.signature(team)
        if seen.intersection(signs):
            continue
        seen.update(signs)
        k = 1+found
        found += 1
        mates = team[:slot]+team[slot+1:]
        card = team[slot]['uma']['charaId']
        hints = {i for _,ch,ids in check['support']['offers'] if ch!=card for i in ids}
        native = suite.alternate_shop(original,course,refs,master,refs.skill_data)
        skills = master['career']['skills']
        viable = [i for i in sorted(hints-{o['id'] for o in native['choices']})
                  if str(i) in refs.skill_data and skills.get(str(i),{}).get('cost')
                  and skills[str(i)]['order']>0 and skills[str(i)]['rarity'] in (1,2)
                  and i!=202051 and not random_gold(master['skills'][str(i)])]
        # Independent extra offers, not a claim that one deck grants every hint.
        extras = random.Random(4171013+k).sample(viable,8)
        shop = suite.alternate_shop(original,course,refs,master,refs.skill_data,extras=extras)
        if not set(extras)<={o['id'] for o in shop['choices']}:
            raise ValueError(f'Missing extra options for {k}.')
        yield k,shop,mates,course,held,train,templates
        if found==COUNT:
            return
    raise ValueError('Too few distinct eligible runners.')


def collect(args):
    with art.offline(sample,args.root,args.bundle) as (rt,refs,master),art.candidate(args.models) as version:
        print('Version',version,rt.expected_engine_sha256,flush=True)
        for k,shop,mates,course,held,train,templates in pool(args,refs,master):
            if args.cases and k not in args.cases:
                continue
            path = args.study/f'{k}.json'
            seed,rematch = 2470358+k,36750989+k
            header = dict(case=k,version=version,seed=seed,rematch=rematch,draws=DRAWS,
                          inputs=roster.digest([shop,mates,course]),engine=rt.expected_engine_sha256,
                          fields=[f[m]['meta']['digest'] for f in (held,train) for m in LEVELS])
            if path.is_file():
                if sample.read(path)['header']!=header:
                    raise ValueError('Search inputs changed. Use a new folder.')
                continue
            offers = {c['id']:dict(c) for c in shop['choices'] if not c['conflict']}
            event_shop = deepcopy(shop)
            solo.course_limits(shop,refs.course_data[str(course['courseId'])],course,master['skills'],
                               definitions=refs.skill_data)
            offers.update({c['id']:c for c in shop['choices'] if c.get('via')})
            picks,done = {},{}
            for arm in ARMS:
                trial = solo.choose(k,rt,refs,deepcopy(shop),course,master,seed,strength=arm)
                picks[arm],done[arm] = trial['pick'],trial['done']
            rows = []
            for level in LEVELS:
                selected = dict(picks,tuned=suite.tuned(rt,refs,templates,master,EVENT,course,mates,
                                                      deepcopy(event_shop),train[level],seed))
                focal,keys = solo.inventories(k,shop,selected,offers,master,None)
                results = solo.judge(k,(rt,refs,templates),course,mates,held[level],focal,keys,rematch,DRAWS)
                for arm,(a,b,_,empty,_) in results.items():
                    rows.append(dict(case=k,style=shop['focal']['strategy'],budget=shop['budget'],
                        offers=len(offers),extra=8,draws=DRAWS,field=level,method=arm,
                        trials=done.get(arm,solo.SEARCH),personal=a,team=b,empty=empty,
                        pick=' '.join(map(str,selected[arm]))))
            sample.write(path,dict(header=header,rows=rows))
            print(k,len(set(tuple(q) for q in picks.values())),'different custom picks',flush=True)


def report(rows):
    stats,chosen,contexts = {},{},{}
    methods = (*ARMS,'tuned')
    expected = {(k,l,m) for k in range(1,COUNT+1) for l in LEVELS for m in methods}
    for r in rows:
        k,l,m = int(r['case']),r['field'],r['method']
        key = k,l,m
        context = [int(r[x]) for x in ('style','budget','offers','extra','draws')]
        ids = solo.numbers(r['pick'])
        a,b,t = [int(r[x]) for x in MEASURES]
        trials = int(r['trials'])
        if (key not in expected or contexts.setdefault(k,context)!=context or context[3:]!=[8,DRAWS]
                or context[0] not in range(1,5) or min(context[1:])<1
                or not 0<=a<=b<=DRAWS or not 0<=t<=DRAWS or not solo.SEARCH-16<trials<=solo.SEARCH
                or not ids or len(ids)!=len(set(ids)) or min(ids)<=0):
            raise ValueError(f'Invalid record {key}.')
        stats[key] = np.array([a,b,t])*100/DRAWS
        if m in ARMS and chosen.setdefault((k,m),set(ids))!=set(ids):
            raise ValueError('Custom must see the same field-blind inputs in both evaluations.')
        expected.remove(key)
    if expected:
        raise ValueError('Incomplete strength trial.')
    data = np.array([[[stats[k,l,m] for m in methods] for l in LEVELS] for k in sorted(contexts)])
    print('Personal, team, exhausted (%)',methods)
    own = np.array([data[:,i,i+1] for i in range(2)]).mean(0)
    for i,l in enumerate(LEVELS):
        print(l,data[:,i].mean(0).round(3),'changed',sum(chosen[k,l]!=chosen[k,'typical'] for k in contexts))
    draws = np.random.default_rng(497062).multinomial(COUNT,np.full(COUNT,1/COUNT),size=20000)/COUNT
    for name,baseline in [('typical',data[:,:,0].mean(1)),('opposite',data[:,[0,1],[2,1]].mean(1)),
                          ('tuned',data[:,:,3].mean(1))]:
        d = own-baseline
        print('Matching minus',name,d.mean(0).round(4),'paired runner 95%',
              np.quantile(draws@d,[.025,.975],axis=0).round(4))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('root','corpus','bundle','models','study','output'):
        p.add_argument('--'+name,type=Path)
    p.add_argument('--archive',type=Path,default=ARCHIVE)
    p.add_argument('--cases',type=int,nargs='+')
    args = p.parse_args()
    if args.root:
        if (not args.corpus or not args.study or any(args.study.resolve().is_relative_to(v.resolve())
                for v in (args.root,args.corpus,HERE.parent/'desktop'))):
            p.error('Choose a separate study folder and a sealed corpus.')
        collect(args)
        if args.cases:
            return
    if args.study:
        records = [sample.read(args.study/f'{k}.json') for k in range(1,COUNT+1)]
        if len({(d['header']['version'],d['header']['engine'],tuple(d['header']['fields'])) for d in records})!=1:
            raise ValueError('Do not pool results from different models, engines or populations.')
        rows = [r for d in records for r in d['rows']]
    else:
        with args.archive.open(encoding='utf8',newline='') as f:
            rows = list(csv.DictReader(f))
    report(rows)
    if args.output:
        with args.output.open('x',encoding='utf8',newline='') as f:
            writer = csv.DictWriter(f,COLUMNS,lineterminator='\n')
            writer.writeheader()
            writer.writerows(rows)


if __name__=='__main__':
    main()
