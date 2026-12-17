"""Paired stress tests of stronger and weaker opponents, without remaking careers.

Use only the public roster, legitimately published hint sources and aggregate
statistics from the development split. The three variants share their outfits,
strategies, weather, gates and seeds. Gold acquisition, attainable SP and evo
requirements are *not* simulated. These are probes of ability conditions.
"""
from collections import Counter, defaultdict
from hashlib import sha256
import argparse
import importlib.util
import json
from pathlib import Path
import random
import sqlite3
import time

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('roster',HERE/'sample-solo-roster.py')
roster = importlib.util.module_from_spec(spec)
spec.loader.exec_module(roster)
sample = roster.sample
training = roster.training
fields = training.script('sample-solo-fields')
from advisor_solo_context import SoloContext, random_gold
from game_race_data import master_candidates


DRAWS = 128
LEVELS = ('weaker','similar','stronger')
STATS = ('speed','stamina','power','guts','wisdom')
# Headroom in (raw) stats, independent of the latest scenario's exact caps.
SHIFT = (62,68,94,96,70)


def sources(cutoff):
    """Count unique support cards per hint, excluding unreleased cards."""
    path = next(p for p in master_candidates() if p.is_file())
    with sqlite3.connect(path.as_uri()+'?mode=ro&immutable=1',uri=True) as db:
        rows = db.execute('''SELECT s.id,s.chara_id,h.hint_value_1 FROM support_card_data s
            JOIN single_mode_hint_gain h ON s.id=h.support_card_id
            WHERE s.start_date<=? AND h.hint_gain_type=0 ORDER BY s.id,h.hint_value_1''',(cutoff,))
        data = defaultdict(set)
        for card,chara,hint in rows:
            data[card,chara].add(hint)
        released = db.execute('SELECT COUNT(*) FROM support_card_data WHERE start_date<=?',(cutoff,)).fetchone()[0]
        scenario = db.execute('''SELECT id,max_speed,max_stamina,max_pow,max_guts,max_wiz
            FROM single_mode_scenario WHERE start_date<=? ORDER BY start_date DESC LIMIT 1''',(cutoff,)).fetchone()
    db.close()
    return dict(scenario=list(scenario),released=released,offers=[[c,ch,sorted(v)]for (c,ch),v in data.items()])


def catalog(root,plan,support):
    """Historical counts are a soft prior for individual abilities only.

    Average equally over events within a distance class. No event, account,
    opponent IDs, names or strategy usage frequencies are predictor inputs.
    """
    counts = defaultdict(Counter)
    samples = Counter()
    for e in sorted(map(int,plan['corpora'])):
        if e in plan['withheld']:
            raise ValueError('Held-out event in the strength study.')
        course = training.verify_event(root,e,plan['corpora'][str(e)])['course']
        layout = sample.read(root/'datasets'/f'cm{e}'/'courses.json')[str(course['courseId'])]
        band = layout['distanceType']
        raw = sample.read(root/'fields'/f'cm{e}.json')
        training.check_field(raw,e,course)
        teams = sample.split(e,raw,root/'historical')[0]['teams']
        by_style = defaultdict(Counter)
        n = Counter()
        for team in teams:
            for p in team:
                if p.get('debuffer'):
                    continue
                style = p['strategy']
                n[style] += 1
                by_style[style].update(sample.ids(p))
        for style,freq in by_style.items():
            for tag in (f'{band}-{style}',f'0-{style}'):
                samples[tag] += 1
                for i,x in freq.items():
                    counts[tag][i] += x/n[style]
        del teams,raw
    common = {k:{str(i):round(v/samples[k],6) for i,v in sorted(c.items()) if v/samples[k]>.002}
              for k,c in sorted(counts.items())}
    return dict(support=support,common=common)


def ability_group(master):
    groups = {int(i):v['groupId'] for i,v in master['skills'].items()}
    for key,item in master['career']['evolutions'].items():
        groups[int(key)] = groups[item['gold']]
    return groups


def statline(p,jitter,level):
    base = p['uma']['stats']
    return {name:max(100,min(2000,round(base[name]+gap+step*level)))
            for name,gap,step in zip(STATS,jitter,SHIFT,strict=True)}


class Population:
    def __init__(self,master,refs,source):
        self.master,self.refs,self.source = master,refs,source
        self.meta = master['skills']
        self.groups = ability_group(master)
        self.outfits = {int(card):roster.outfit(master,int(card)) for card in master['localCatalog']['aptitudes']}
        self.rosters = {}
        self.pool = {}
        self.costs = []
        for k,s in sorted(master['career']['skills'].items()):
            i = int(k)
            if (not s.get('cost') or s['order']<=0 or s['rarity'] not in (1,2)
                    or k not in refs.skill_data or i==202051 or 300000<=i<400000 or random_gold(self.meta[k])):
                continue
            self.costs.append(i)
        self.support = defaultdict(list)
        for _,chara,hints in source['support']['offers']:
            for i in hints:
                self.support[chara].append(i)
        self.hint = Counter(i for row in self.support.values() for i in row)

    def suitable(self,track,style):
        key = (track['distanceType'],track['surface'],style)
        if key not in self.rosters:
            rows = []
            for k,ap in sorted(self.master['localCatalog']['aptitudes'].items()):
                if len(ap)!=10:
                    continue
                # Smaller penalty for trainable grades on narrow dirt rosters.
                fit = [ap[key[0]+1],ap[key[1]-1],ap[style+5]]
                rows.append((sum(max(0,ord(q)-65) for q in fit),int(k)))
            cut = sorted(rows)[min(9,len(rows)-1)][0]
            self.rosters[key] = [i for weakness,i in sorted(rows) if weakness<=max(cut,1)]
        return self.rosters[key]

    def offers(self,course,p,track):
        style = p['strategy']
        key = (course['courseId'],style)
        if key in self.pool:
            return self.pool[key]
        # Opponent inventories are selected for the layout. Do not optimize
        # them against the test subject's abilities or weather.
        ctx = SoloContext(self.meta,track,dict(course,season=1,time=2,weather=1,ground=1),p)
        ctx.apply_course(5)
        common = self.source['common']
        usage = common.get(f"{track['distanceType']}-{style}",common.get(f'0-{style}',{}))
        weights = []
        for i in self.costs:
            if not ctx.effect(i)['available']:
                continue
            ctx.describe(i)
            if 'is_exist_chara_id' in ctx.text[i] or 'running_style==5' in ctx.text[i]:
                continue
            # Available abilities unseen in any old dataset retain support.
            # Smooth the impact of older popular choices.
            prior = .006+.003*min(6,self.hint[i])**.5
            w = (prior+usage.get(str(i),0.))**.78
            weights.append((i,w))
        self.pool[key] = weights
        return weights

    def prepare(self,focal,course,style,used,rng):
        track = self.refs.course_data[str(course['courseId'])]
        choices = [c for c in self.suitable(track,style) if c//100 not in used]
        card = rng.choice(choices)
        used.add(card//100)
        unique,cap,evo = self.outfits[card]
        uma = dict(id='probe',name=str(card),memo='',cardId=card,charaId=card//100,
                   fans=360000,careerWins=10,skills=[],stats=focal['uma']['stats'])
        other = dict(uma=uma,strategy=style,distance=rng.choice(('A','S')),surface='A',strategyAptitude='A')
        weights = self.offers(course,other,track)
        occupied = {self.groups[unique]}
        ids = [unique]
        order = [(rng.expovariate(w),i) for i,w in weights]
        order.extend((rng.random()*4,i) for i in cap.values() if str(i) in self.refs.skill_data)
        for _,i in sorted(order):
            if self.groups[i] in occupied or 900000<=i<1000000 and i//10%10000==card//100-1000:
                continue
            if 200000<=i<300000 and self.meta[str(i)]['rarity']==1 and i not in cap.values():
                if self.hint[i] and self.hint[i]==self.support[card//100].count(i):
                    continue
            occupied.add(self.groups[i])
            ids.append(i)
            if len(ids)>=29:
                break
        order = sorted(evo,key=lambda _:rng.random())
        count = rng.randint(18,22)
        jitter = [rng.gauss(0.,sd) for sd in (55,72,90,110,85)]
        rows = []
        for level in (-1,0,1):
            n = count+level*4
            inv = set(order[:level+1])
            skills = [dict(id=evo[i] if i in inv else i,level=5 if i==unique else 1) for i in ids[:n]]
            rows.append(dict(other,uma=dict(uma,stats=statline(focal,jitter,level),skills=skills)))
        return rows

    def populate(self,row):
        rng = random.Random(514003+row['seed'])
        # Vary the share of strategies while keeping exact rosters paired.
        mix = [rng.gammavariate(1.8,1.) for _ in range(4)]
        teams = [[],[],[]]
        for j in range(32):
            used = set()
            rivals = [self.prepare(row['runner'],row['course'],style,used,rng)
                       for style in rng.choices([1,2,3,4],weights=mix,k=3)]
            for level,trio in enumerate(zip(*rivals,strict=True)):
                teams[level].append(list(trio))
        return teams


def measure(rt,refs,row,teams):
    seed = row['seed']+380011
    rng = random.Random(seed)
    opts = dict(course=row['course'],goal='solo',optimize=False,raceCount=40000,seed=seed,stress=0,
                field=None,role='ace',mood=5,randomMood=False,allies=[None,None])
    field = sample.Races(rt,refs,opts,{},sample.metric,lambda:None)
    try:
        tasks = []
        pop = Counter()
        for _ in range(DRAWS):
            a,b,c = rng.sample(range(len(teams[0])),3)
            allies = rng.sample(range(3),2)
            draw = rng.randrange(1,2**31-1)
            for arm,t in enumerate(teams):
                others = [t[a][j] for j in allies]+t[b]+t[c]
                if not arm:
                    pop.update(p['strategy'] for p in others)
                tasks.append((row['runner'],others,draw,None))
        counts = [Counter() for _ in LEVELS]
        finish = [0]*3
        drained = [0]*3
        for j,(_,place,events,tired,*_) in enumerate(field.resolve(field.submit(tasks),0,final=True)):
            counts[j%3].update(events)
            finish[j%3] += place
            drained[j%3] += int(tired)
        if sum(field.counts.values())!=len(tasks):
            raise ValueError('Incomplete measurements.')
        return dict(mix=[pop[i]/(DRAWS*8) for i in range(1,5)],active=counts,finish=finish,empty=drained)
    finally:
        field.close()


def run(args):
    with roster.offline(sample,args.root,args.bundle) as (rt,refs,master):
        plan = sample.read(args.plan)
        meta,defs,rows = fields.samples(args.study/'kits',plan)
        if (roster.digest(master['skills'])!=meta['skills'] or roster.digest(refs.course_data)!=meta['courses']):
            raise ValueError('Roster and study catalog must match.')
        folder = args.study/('strength-check' if args.reserve else 'strength')
        if folder.resolve().is_relative_to(args.root.resolve()):
            raise ValueError('Never store probes in the sealed archive.')
        folder.mkdir(exist_ok=True,parents=True)
        prior = args.study/'strength-catalog.json'
        if not prior.is_file():
            support = sources(args.as_of or int(time.time()))
            sample.write(prior,catalog(args.root,plan,support))
        source = sample.read(prior)
        if args.as_of and source['support']!=sources(args.as_of):
            raise ValueError('Support card availability changed. Choose a fresh study.')
        pop = Population(master,refs,source)
        header = dict(schema=1,events=meta['events'],engine=sha256(rt.engine_path.read_bytes()).hexdigest(),
                      roster=roster.digest(meta),catalog=roster.digest(source),n=DRAWS,
                      start=0 if args.reserve else fields.FIRST,stop=fields.FIRST if args.reserve else len(rows))
        stamp = folder/'manifest.json'
        if (stamp.is_file() and sample.read(stamp)!=header or not stamp.is_file() and any(folder.glob('*.json'))):
            raise ValueError('Strength inputs changed. Choose a fresh study.')
        sample.write(stamp,header)
        print('Measuring',header['stop']-header['start'],'kits using',source['support']['released'],'support cards',flush=True)
        for j in range(header['start'],header['stop']):
            key,row = rows[j]
            dest = folder/(key+'.json')
            if dest.is_file():
                continue
            teams = pop.populate(row)
            data = measure(rt,refs,row,teams)
            sample.write(dest,dict(j=j,key=key,seed=row['seed'],**data))
            if j%20==0 or j+1==header['stop']:
                print(j,key,data['finish'],flush=True)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('study',type=Path)
    p.add_argument('--bundle',type=Path)
    p.add_argument('--plan',type=Path,default=training.PLAN)
    p.add_argument('--as-of',type=int)
    p.add_argument('--reserve',action='store_true')
    run(p.parse_args())
