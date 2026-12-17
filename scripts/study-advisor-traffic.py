"""Offline, paired Custom searches and traffic diagnostics. All output is private."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
from copy import deepcopy
import importlib.util
from itertools import islice, combinations
from statistics import mean
from unittest.mock import patch
from pathlib import Path
import random
from time import perf_counter

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('validation', HERE/'validate-solo-search.py')
validation = importlib.util.module_from_spec(spec)
spec.loader.exec_module(validation)
sample, solo, training = validation.sample, validation.solo, validation.training
from advisor_solo_context import SoloContext, course_limits
from advisor_plans import best_list
from advisor_solo_search import VERSION, Search
from advisor_search import validate_budget
from advisor_field import mismatch
from advisor_partners import event_partners

SEED = 281319
ARCHETYPES = ('pressure','kick','cover','tempo')
BALANCE = {
    'pressure': (0,0,55,0,80),
    'kick': (20,0,85,20,0),
    'cover': (0,120,0,25,0),
    'tempo': (60,0,0,50,20),
}


def random_shop(key,original,course,refs,master,archetype,*,overlap=False):
    """Hold SP fixed, vary the training focus and add plausible competing purchases."""
    rng = random.Random(SEED+key)
    shop = deepcopy(original)
    runner = shop['focal']
    track = refs.course_data[str(course['courseId'])]
    stats = runner['uma']['stats']
    for stat,boost in zip(('speed','stamina','power','guts','wisdom'),BALANCE[archetype]):
        stats[stat] = min(1700,max(300,stats[stat]+boost+rng.randint(-55,15)))
    ctx = SoloContext(master['skills'],track,course,runner)
    ctx.apply_course(5)
    groups = defaultdict(list)
    present = {c['id'] for c in shop['choices']}
    for sid, meta in master['career']['skills'].items():
        i = int(sid)
        if (not 200000<=i<300000 or not meta['cost'] or i in present or sid not in refs.skill_data
                or meta['rarity'] not in (1,2) or meta['order']<=0 or i==202051
                or mismatch(refs.skill_data[sid],runner['strategy'],track,course)):
            continue
        z = ctx.effect(i)
        if not z['available'] or z['rival_hp'] or z['rival_speed']:
            continue
        info = ctx.describe(i)
        if z['hp']>0:
            group = 'cover'
        elif z['accel']>0:
            group = 'kick'
        elif info['traffic'] and (z['velocity'] or z['instant']):
            group = 'pressure'
        elif z['velocity'] or z['instant'] or z['green_speed']:
            group = 'tempo'
        else:
            continue
        groups[group].append(i)
    extras = [i for i in groups['kick'] if ctx.describe(i)['traffic'] and ctx.effect(i)['late']] if overlap else []
    for group in ARCHETYPES:
        items = sorted(groups[group])
        extras.extend(rng.sample(items,min(len(items),5 if group==archetype else 2)))
    return validation.alternate_shop(shop,course,refs,master,refs.skill_data,extras=extras)


def discounts(shop,course,refs,master,key):
    """Price every tier through the real checkout, including prerequisite costs."""
    rng = random.Random(key+SEED)
    hints = {}
    for c in sorted(shop['choices'],key=lambda c:c['id']):
        c['hint'] = hints.setdefault((c['group'],c['gold']),rng.choice([0,0,1,1,2,3,4,5]))
    return sample.configure(shop,dict(budget=shop['budget']),master['career'],master['skills'],
                            refs.skill_data,course,refs.course_data[str(course['courseId'])])


def cases(args,refs,master):
    plan = training.read(HERE.parent/'docs/advisor-solo.json')
    events = sorted(map(int,plan['corpora']))
    banned = {sample.settings(e)['courseId'] for e in [*events,*plan['withheld']]}
    for ev in args.events:
        if ev not in (plan['withheld'] if args.panel=='held' else events):
            raise ValueError('Event is outside this panel.')
        ref = sample.settings(ev)
        track = refs.course_data[str(ref['courseId'])]
        pool = [i for i in sorted(map(int,refs.app_courses)) if i not in banned and
                all(refs.course_data[str(i)][k]==track[k] for k in ('surface','distanceType'))]
        rng = random.Random(SEED+ev+(82321 if args.panel=='discount' else 0))
        rng.shuffle(pool)
        path = (args.root/'fields'/f'cm{ev}.json' if ev in events else
                args.withheld/('cm16-post.json' if ev==16 else f'cm{ev}.json'))
        source = sample.read(path)
        _,held,fresh,probe = sample.split(ev,source,args.root/'historical')
        candidates = validation.entrants(ev,fresh if args.panel=='held' else probe,ref,refs,master,ev in events,args.root)
        start = {'held':54,'discount':40,'overlap':0}.get(args.panel,140)
        choices = [defaultdict(list) for _ in range(4)]
        for mates,shop in islice(candidates,start,140 if args.panel in ('overlap','discount') else None):
            focal = shop['focal']
            if focal['uma']['charaId'] in args.exclude:
                continue
            slot = focal['strategy']-1
            choices[slot][focal['uma']['cardId']].append((mates,shop))
        decks = []
        for choices_by_card in choices:
            deck = []
            while any(choices_by_card.values()):
                keys = sorted(choices_by_card)
                rng.shuffle(keys)
                deck.extend(choices_by_card[k].pop() for k in keys if choices_by_card[k])
            decks.append(deck)
        for j in range(args.count):
            style = (ev+j)%4
            if not decks[style]:
                style = max(range(4),key=lambda i:len(decks[i]))
            if not decks[style]:
                raise ValueError('Requested more runners than available in this panel.')
            mates,shop = decks[style].pop(0)
            key = ev*1000+j+1
            c = ref
            if args.panel in ('random','overlap','discount'):
                c = dict(courseId=pool[j%len(pool)],time=rng.choice([1,2,2,3]),grade=100,
                         season=rng.randint(1,4),weather=rng.randint(1,4),ground=rng.randint(1,4))
                kind = ARCHETYPES[(j+j//4)%4]
                if args.panel=='overlap':
                    key += 500
                if args.panel=='discount':
                    key += 700
                shop = random_shop(key,shop,c,refs,master,kind,overlap=args.panel!='random')
                if args.panel=='discount':
                    shop = discounts(shop,c,refs,master,key)
            else:
                kind = 'observed'
            course_limits(shop,refs.course_data[str(c['courseId'])],c,master['skills'],mood=5,definitions=refs.skill_data)
            yield key,c,shop,kind,mates,held['teams']


def search(rt,refs,master,key,course,shop,budget=40000):
    cfg = dict(course=course,locked=[],excluded=[],ids=[],goal='time',kind='custom',mood=5,
               stress=0,optimize=True,seed=SEED+key,budget=validate_budget(budget),
               searchMode='thorough' if budget==40000 else 'custom',
               risk='balanced',pack='mixed',strength='typical')
    career = dict(master['career'],aptitudes=master['localCatalog']['aptitudes'])
    trials = solo.Trials(rt,refs,cfg,lambda *a:None)
    try:
        start = perf_counter()
        rows,_ = solo.evaluate(trials,deepcopy(shop),career,master['skills'],cfg,[],{},lambda *a:None)
        if not 0<=budget-trials.done<len(rows):
            raise ValueError('Incomplete search.')
        builds = {r['label']:r for r in rows}
        return dict(seconds=perf_counter()-start,draws=trials.done,version=cfg['soloModel'],
                    builds=[builds[label] for label in cfg['buildOrder']],search=cfg['search'])
    finally:
        trials.close()


def alternative(shop,master,ctx,seed,theme):
    """A mechanically motivated build with a randomized SP tradeoff."""
    rng = random.Random(seed)
    choices = [v for v in shop['choices'] if not v['conflict'] and not v.get('via')]
    scores = {}
    for c in choices:
        i = c['id']
        f,z = ctx.describe(i),ctx.effect(i)
        bias = {'pressure':f['traffic'] and z['velocity']>0,'kick':z['accel']>0,
                'cover':z['hp']>0,'tempo':not f['traffic'] and z['velocity']>0}[theme]
        scores[i] = (.035+min(.15,max(0.,f['mechanical']))+.075*bias+.02*(not c['extra']))*rng.uniform(.6,1.25)
    return best_list(choices,shop['budget'],scores)


def common_purchases(left,right,offers,shop,career):
    """Keep shared purchases, including the shared portion of an upgrade."""
    other = {offers[i]['group']:i for i in right}
    shared = set()
    for i in left:
        j = other.get(offers[i]['group'])
        if j is not None:
            shared.add(i if i==j else min((i,j),key=lambda k:career['skills'][str(k)]['order']))
    # Remove dependent purchases whose prerequisites disappeared.
    while True:
        eligible = {i for i in shared if not (via:=offers[i].get('via')) or via in shared or via in shop['owned']}
        if eligible==shared:
            return sorted(shared)
        shared = eligible


def turns():
    return dict(starts=Counter(),gained=Counter(),lost=Counter(),winSkills=Counter(),lossSkills=Counter())


def record_turns(table,reference,candidate):
    """Count actual reversals on the same field, not just changes in time.

    Strata are defined on the reference, including for draws that never
    change winner. Flags on the two finishes are descriptive, not causes.
    """
    a,empty,spurt,ids = reference
    b,dry,full,changed = candidate
    group = ('first','second','third','fourth+')[min(3,a)]
    state = 'empty' if empty else 'reserve'
    table['starts'][group,state] += 1
    if (a==0)==(b==0):
        return
    gained = b==0
    result = table['gained' if gained else 'lost']
    result[group,state] += 1
    result['hp',('neither','candidate','reference','both')[2*empty+dry]] += 1
    result['spurt',('neither','candidate','reference','both')[2*spurt+full]] += 1
    win,loss = (changed,ids) if gained else (ids,changed)
    table['winSkills'].update(set(win)-set(loss))
    table['lossSkills'].update(set(loss)-set(win))


def turn_report(table):
    return {key:{'/'.join(k) if isinstance(k,tuple) else str(k):n for k,n in counts.items()}
            for key,counts in table.items()}


def judge(rt,refs,master,key,course,shop,teams,mates,prior,result,n,*,finalists_only=False,nominees=None):
    # Freeze the two recommendations before opening any held result. Keep the
    # same draw schedule even when both searches return the same purchase.
    ctx = SoloContext(master['skills'],refs.course_data[str(course['courseId'])],course,shop['focal'])
    ctx.apply_course(5)
    offers = {c['id']:c for c in shop['choices'] if not c.get('conflict')}
    picks = {tag:run['builds'][0]['ids'] for tag,run in [('before',prior),('after',result)]}
    if nominees is not None:
        picks.update(nominees)
    elif not finalists_only:
        for theme in ARCHETYPES:
            picks[theme] = alternative(shop,master,ctx,SEED*4+key,theme)
    if nominees is None and len(result['builds'])>1:
        picks['second'] = result['builds'][1]['ids']
        picks['common'] = common_purchases(picks['after'],picks['second'],offers,shop,master['career'])
    focal,keys = solo.inventories(key,shop,picks,offers,master,None)
    seed = 746325+key
    p = dict(course=course,field=None,goal='solo',allies=['',''],stress=0,role='ace',
             mood=5,randomMood=False,optimize=False,seed=seed,n=n,rematch=True,raceCount=max(5500,n*len(focal)))
    deck = sample.TeamDeck(teams,seed+338)
    partners = event_partners(teams,shop,p,[],seed+710)
    rng = random.Random(seed)
    sim = sample.Races(rt,refs,p,{},sample.metric,lambda:None,
                       sample.Templates(refs,compact_only=True),tier_metadata=master['skills'])
    try:
        group = sim.matched(list(focal.values()))
        if not sim.tier_draws or (len(group)>1 and '_rolls' not in group[0]):
            raise ValueError('Missing matched draws.')
        records = [dict(wins=0,team=0,empty=0,thin=0,active=Counter(),wonActive=Counter(),
                        mix=defaultdict(lambda:[0,0]),time=0.) for _ in group]
        index = {tag:list(focal).index(k) for tag,k in keys.items()}
        before,after = index['before'],index['after']
        flips = [0,0]
        # Split net wins into turning a loss into a win and giving up a win.
        # The reference build is fixed before drawing the first rival.
        swaps = {tag:[0,0] for tag in ('after','second')} if 'common' in index else {}
        contrasts = {'before→after':(before,after,turns())}
        for tag in swaps:
            contrasts['common→'+tag] = (index['common'],index[tag],turns())
        for start in range(0,n,2048):
            draws = [sample.draw_lineup(rng,deck,mates if i%2==0 else partners,[],(),i)
                     for i in range(start,min(start+2048,n))]
            stream = iter(sim.batch([(r,*draw) for draw in draws for r in group]))
            for others,_,_ in draws:
                leaders = sum(p['strategy'] in (1,2,5) for p in others)
                mix = 'front' if leaders>=5 else 'late' if leaders<=3 else 'even'
                results = []
                finishes = []
                for row in records:
                    won,place,ids,empty,_,detail,_ = next(stream)
                    win = place==0
                    row['wins'] += win
                    row['team'] += won
                    row['empty'] += empty
                    row['thin'] += detail['finishHp']<=300
                    row['mix'][mix][0] += 1
                    row['mix'][mix][1] += win
                    row['time'] += detail['seconds']
                    row['active'].update(ids)
                    if win:
                        row['wonActive'].update(ids)
                    results.append(win)
                    finishes.append((place,empty,detail['spurt'],ids))
                for left,right,table in contrasts.values():
                    record_turns(table,finishes[left],finishes[right])
                if results[before]!=results[after]:
                    flips[int(results[before])] += 1
                for tag,counts in swaps.items():
                    base = results[index['common']]
                    if results[index[tag]]!=base:
                        counts[int(base)] += 1
            if next(stream,None) is not None:
                raise ValueError('Unexpected results.')
        return dict(n=n,flips=flips,swaps=swaps,results={tag:records[i] for tag,i in index.items()},
                    reversals={key:turn_report(table) for key,(_,_,table) in contrasts.items()})
    finally:
        sim.close()


def loss_stage(run,pick):
    if pick in run['final']:
        return 'chosen' if pick==run['final'][0] else 'ranking'
    if not any(pick in heat for heat in run['heats']):
        return 'generation'
    return 'final cut' if pick in run['heats'][-1] else 'first cut'


def audit_runs(runs,panels,n):
    """Select on one panel and evaluate on the other, then reverse.

    The target is the strongest observed nomination, not a global optimum.
    Shared searches and opponents mean the unit of replication is the shop.
    """
    chosen = [run['final'][0] for run in runs]
    pairs = list(combinations(chosen,2))
    counts,loss = Counter(),Counter()
    for nominate,evaluate in (panels,panels[::-1]):
        winner = max(nominate,key=nominate.get)
        for run in runs:
            stage = loss_stage(run,winner)
            counts[stage] += 1
            loss[stage] += 100*(evaluate[winner]-evaluate[run['final'][0]])/(2*n*len(runs))
    return dict(stages=counts,gapPP=loss,agreement=mean(a==b for a,b in pairs),
                overlap=mean(2*len(set(a)&set(b))/max(1,len(a)+len(b)) for a,b in pairs),
                spreadPP=mean(50*abs(sum(p[a]-p[b] for p in panels))/n for a,b in pairs))


def audit_seeds(rt,refs,master,key,course,shop,teams,mates,repeats,n,budget=40000):
    runs = []
    heat = Search.heat
    def trace(self,keys,target):
        order = heat(self,keys,target)
        # Keep the eliminated prefix in the audit. Otherwise new neighbors
        # dropped by adaptive sampling look like generation misses.
        advanced = set(order)
        heats.append([tuple(sorted(ids)) for ids in order])
        heats[-1].extend(tuple(sorted(ids)) for ids in keys if ids not in advanced)
        return order
    for j in range(repeats):
        heats = []
        seed = key+32121*j
        with patch.object(Search,'heat',trace):
            result = search(rt,refs,master,seed,course,shop,budget)
        runs.append(dict(heats=heats,seed=SEED+seed,draws=result['draws'],
                         search=result['search'],seconds=result['seconds'],
                         final=[tuple(sorted(row['ids'])) for row in result['builds']]))
    pool = list(dict.fromkeys(ids for run in runs for ids in run['final'][:2]))
    nominees = {str(j):list(ids) for j,ids in enumerate(pool)}
    panels = []
    for arm in (0,1):
        fields = key+9571771+arm*137072
        match = judge(rt,refs,master,fields,course,shop,teams,mates,result,result,n,nominees=nominees)
        panels.append({ids:match['results'][str(j)]['wins'] for j,ids in enumerate(pool)})
    return dict(audit=audit_runs(runs,panels,n),runs=runs,pool=pool,wins=[list(p.values()) for p in panels])


def run(args):
    args.out.mkdir(exist_ok=True,parents=True)
    # Even unversioned experiments must not resume across code changes.
    code = sha256()
    for path in [Path(__file__),*sorted((HERE.parent/'desktop').glob('advisor_solo*.py')),
                 HERE.parent/'desktop/advisor_time_trial.py']:
        code.update(path.read_bytes())
    comparisons = []
    with solo.offline(sample,args.root,args.bundle) as (rt,refs,master):
        for key,course,shop,kind,mates,teams in cases(args,refs,master):
            dest = args.out/f'{args.panel}-{key}.json'
            stamp = dict(shop=sample.fingerprint(shop),engine=rt.expected_engine_sha256,course=course,kind=kind)
            prior = sample.read(args.compare/dest.name) if args.compare else None
            if prior and prior['stamp']!=stamp:
                raise ValueError('Cannot compare different inputs.')
            check = dict(code=code.hexdigest(),version=VERSION,budget=args.budget)
            if prior:
                check.update(draws=args.draws,control=prior['builds'][0]['ids'],winnersOnly=args.winners_only,
                             field=sample.fingerprint([teams,mates]))
            if args.seeds:
                check.update(seeds=args.seeds,draws=args.draws,field=sample.fingerprint([teams,mates]))
            if dest.exists():
                saved = sample.read(dest)
                if saved['stamp']!=stamp or saved.get('run')!=check:
                    raise ValueError('Mismatched input. Use a new output directory.')
                if prior:
                    comparisons.append(saved['check'])
                continue
            if args.seeds:
                audit = audit_seeds(rt,refs,master,key,course,shop,teams,mates,args.seeds,args.draws,args.budget)
                sample.write(dest,dict(stamp=stamp,run=check,**audit))
                print(key,audit['audit'],flush=True)
                continue
            result = search(rt,refs,master,key,course,shop,args.budget)
            result.update(stamp=stamp,run=check,style=shop['focal']['strategy'],card=shop['focal']['uma']['cardId'])
            if prior:
                result['control'] = prior['builds'][0]['ids']
                result['check'] = judge(rt,refs,master,key,course,shop,teams,mates,prior,result,args.draws,
                                        nominees={} if args.winners_only else None)
                comparisons.append(result['check'])
            sample.write(dest,result)
            print(key,kind,course['courseId'],result['style'],len(result['builds']),
                  round(result['seconds'],2),flush=True)
    if comparisons:
        print('Paired fields',paired_summary(comparisons))


def paired_summary(comparisons):
    """Weight each shop once. Repeated draws do not create new shops."""
    deltas = []
    gained = lost = 0
    transitions = {name:Counter() for name in ('starts','gained','lost')}
    for check in comparisons:
        n = check['n']
        before,after = (check['results'][k] for k in ('before','after'))
        up,down = check['flips']
        table = check['reversals']['before→after']
        if (n<=0 or sum(table['starts'].values())!=n or
                up-down!=after['wins']-before['wins']):
            raise ValueError('Unpaired race count.')
        for kind,target in transitions.items():
            target.update(table[kind])
        for kind,count in [('gained',up),('lost',down)]:
            counts = table[kind]
            for prefix in ('hp/','spurt/'):
                if sum(v for k,v in counts.items() if k.startswith(prefix))!=count:
                    raise ValueError('Incomplete reversal breakdown.')
        gained += up
        lost += down
        deltas.append([100*(after[k]-before[k])/n for k in ('wins','team','empty')])
    if not deltas:
        raise ValueError('No matching shops.')
    rng = random.Random(831193)
    # Resample whole paired shops, including all unchanged recommendations.
    boot = sorted(mean(d[0] for d in rng.choices(deltas,k=len(deltas))) for _ in range(4000))
    return dict(shops=len(deltas),gained=gained,lost=lost,
                deltaPP=dict(zip(('personal','team','empty'),map(mean,zip(*deltas,strict=True)),strict=True)),
                personalShopInterval=[boot[100],boot[3899]],reversals=transitions)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('withheld',type=Path)
    p.add_argument('bundle',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('panel',choices=['random','held','event','overlap','discount'])
    p.add_argument('events',type=int,nargs='+')
    p.add_argument('--count',type=int,default=4)
    p.add_argument('--exclude',type=int,nargs='*',default=[])
    p.add_argument('--compare',type=Path)
    p.add_argument('--winners-only',action='store_true',help='With --compare, race only the two top recommendations.')
    p.add_argument('--draws',type=int,default=4096)
    p.add_argument('--budget',type=int,default=40000,
                   help='Races per independent search, including all screening stages.')
    p.add_argument('--seeds',type=int,help='Trace 2–8 separate searches. Cross-check the top two from each on two fresh panels.')
    args = p.parse_args()
    if args.winners_only and not args.compare:
        p.error('Use --winners-only with --compare.')
    if args.seeds is not None and (not 2<=args.seeds<=8 or args.compare):
        p.error('Use 2–8 seeds without --compare.')
    try:
        validate_budget(args.budget)
    except ValueError as error:
        p.error(str(error))
    if min(args.draws,args.count)<1:
        p.error('Use positive sample counts.')
    run(args)
