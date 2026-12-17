"""Paired skill effects, full-build tournaments and independent validation."""
from collections import Counter
from functools import lru_cache
from itertools import islice
import advisor_search as search
import advisor_ranking as ranking
from advisor_trials import activation_points, award, draw_course
from advisor_interval import paired_win_interval
from advisor_screen import select_builds, sparse_alternative
from advisor_comparison import Comparison, LineupSplits, RaceConditions, screening_counts, finish_profiles, hp_profiles
from advisor_combinations import neighbors, recovery_packages
from advisor_sampling import CM_PILOT_BUDGET, cm_screen_size, ace_screen_size, TeamDeck, cm_panel_size, partition
import random
from statistics import mean, stdev

from advisor_partners import EventPartners, event_partners
from advisor_plans import best_list, evolution_plan, planner, propose
from career_shops import advisor_reference, runner

LOH = (100,60,40,30,20,10,10,10,10,10,10,10)


def metric(goal, order, activated, skills, definitions, rates=None):
    if goal=='loh':
        return sum(LOH[i] for i in order[:3])
    if goal=='trials':
        return activation_points(skills,activated,definitions,rates)
    return int(order[0]==0) if goal=='solo' else int(order.index(0)<3)


def practice_npcs(course, definitions, minimum=6):
    # Use actual NPC loadouts as stand-ins. Never label these as event opponents.
    surface = course['surface']+7
    distance = course['distanceType']-1
    def suitability(row):
        return (row['grades'][surface]+row['grades'][distance],row['stats'][0])
    pool = {}
    for row in sorted(advisor_reference()['npcs'],key=suitability,reverse=True):
        if row['mob'] in pool or any(str(i) not in definitions for i,_ in row['skills']):
            continue
        g = row['grades']
        style = max(range(4),key=lambda i:g[4+i])
        pool[row['mob']] = runner(row['mob']*100+1,row['stats'],[dict(id=i,level=l) for i,l in row['skills']],
                                  style+1,['GFEDCBAS'[g[i]-1] for i in (distance,surface,4+style)],0,0)
    if len(pool)<minimum:
        raise ValueError('Too few supported practice runners.')
    return list(pool.values())[:max(10,minimum+2)]


def draw_lineup(rng,source,mates,npcs,schedule,index):
    count = 1 if npcs else 2
    rivals = (source.take(count) if isinstance(source,TeamDeck) else rng.sample(source,count)) if source else []
    allies = mates.draw(rivals) if isinstance(mates,EventPartners) else mates
    others = allies + [p for team in rivals for p in team]
    if npcs:
        others += rng.sample(npcs,11-len(others))
    seed = rng.randrange(1,2**31-1)
    settings = draw_course(schedule,index,seed) if schedule else None
    return others,seed,settings


def shortlist(standings, totals, choices):
    # Preserve the winner. Favor different skill groups over minor tier
    # variations when choosing the other lists for independent validation.
    primary,alternates = [],[]
    groups = set()
    for ids in sorted(standings,key=lambda k:(-totals[k],sum(choices[i]['price'] for i in k))):
        signature = frozenset(choices[i]['group'] for i in ids)
        (alternates if signature in groups else primary).append(ids)
        groups.add(signature)
    return primary+alternates


def targets_rivals(choice,metadata):
    return any(e.get('targetType',1)>1 and (e.get('rawValue',0)<0 or e.get('type')==13)
               for sid in choice.get('forms',[choice['id']])
               for branch in metadata.get(str(sid),{}).get('branches',[])
               for e in branch.get('effects',[]))


def field_estimates(choices,shop,career,learning,teams,role='ace'):
    """Suggest purchases using the training owners only. Higher tiers
    also count as evidence for the lower tier in the same skill chain."""
    style = shop.get('focal',{}).get('strategy')
    weights = {id(t):1.5-i/len(teams) for i,t in enumerate(teams)}
    by_group = {}
    skills = career.get('skills',{})
    for c in choices:
        by_group.setdefault(c['group'],[]).append(c['id'])
    total = 0
    outfit_total = 0
    outfit_counts = dict.fromkeys((c['id'] for c in choices),0.)
    counts = dict.fromkeys((c['id'] for c in choices),0.)
    if style:
        for team in learning:
            for p in team:
                if bool(p.get('debuffer'))!=(role=='debuffer'):
                    continue
                if p['strategy']!=style and role=='ace':
                    continue
                weight = weights[id(team)]*(1 if p['strategy']==style else .25)
                total += weight
                same = p['uma']['cardId']==shop['focal']['uma']['cardId']
                if same:
                    outfit_total += weight
                for s in p['uma']['skills']:
                    sid = career['evolutions'].get(str(s['id']),{}).get('gold',s['id'])
                    row = skills.get(str(sid))
                    if not row:
                        continue
                    for i in by_group.get(row['group'],()):
                        if i==sid:
                            counts[i]+=weight
                            if same:
                                outfit_counts[i]+=weight
                        elif skills[str(i)]['order']<row['order']:
                            counts[i]+=.55*weight
    # Shrink the outfit-specific rates towards all runners of this style.
    return {i:(outfit_counts[i]+40*value/(total+16))/(outfit_total+40) for i,value in counts.items()}


def launch_packages(choices,metadata):
    """Candidate clusters only. The simulator decides whether they activate."""
    early, starters, finish = set(),set(),set()
    mid, chain, speed, passive = set(),set(),{},{}
    for c in choices:
        sid = c['id']
        for branch in (b for form in c.get('forms',[sid])
                       for b in metadata.get(str(form),{}).get('branches',[])):
            types = {e['type'] for e in branch.get('effects',[]) if e.get('targetType')==1}
            condition = branch.get('condition','')
            if 'activate_count_middle>=' in condition or 'activate_count_all>=' in condition:
                chain.add(sid)
            if 'phase_random==1' in condition or 'phase==1&' in condition:
                mid.add(sid)
            # Approximate target speed x duration for proposals only. A
            # conditional second branch must not count the effect twice.
            gain = max((e.get('rawValue',0) for e in branch.get('effects',[])
                        if e['type'] in (22,27) and e.get('targetType')==1),default=0)
            speed[sid] = max(speed.get(sid,0),gain*branch.get('rawDuration',0)/1e8)
            if 'activate_count_start>=' in condition:
                early.add(sid)
            elif 10 in types or (branch.get('rawDuration')==-1 and types.intersection((1,2,3,4,5))):
                starters.add(sid)
                if 10 not in types:
                    passive[sid] = sum(e.get('rawValue',0) for e in branch['effects']
                                       if e['type'] in (1,2,3,4,5) and e.get('targetType')==1)/1e6
            if 31 in types and any(t in condition for t in ('phase>=2','phase==2','phase_firsthalf_random==2')):
                finish.add(sid)
    return early,starters,finish,mid,chain,speed,passive


def omission(row,after,base,evos,sid):
    before = {s['id'] for s in base['uma']['skills']}
    target = next((e['id'] for e in evos if e['active'] and e['gold']==sid),sid)
    if before==after-{target}:
        base = dict(base,_draws=row,_omit=target)
    return base,before,target


def rematch(races,variants,params,teams,partners,n):
    """New paired fields for exactly two completed CM checkouts.

    Both directions use the same discordances. Never combine these fresh
    draws with the sample used to choose the pair or change its ranking.
    """
    if len(variants)!=2 or params['goal'] not in ('solo','team') or len(teams)<2:
        raise ValueError('Choose two different CM builds with available opponents.')
    results = Comparison(variants,n,params['goal'])
    if not results.changes:
        raise ValueError('Choose two finalists to rematch.')
    runners = races.matched([v[3] for v in variants])
    style,other = map(LineupSplits.style,runners)
    splits = LineupSplits(roles=bool(params.get('rivalRoles')),strategy=style if style==other else None)
    results.watch(races,variants,params)
    conditions = RaceConditions()
    rng = random.Random(params['seed'])
    deck = TeamDeck(teams,params['seed'] ^ 0xBD69)
    # Hold only one block of fields in memory. The opponent permutation,
    # rotating teammates and paired intervals span block boundaries.
    while results.done<n:
        count = min(4096,n-results.done)
        tasks = []
        for j in range(results.done,results.done+count):
            lineup = draw_lineup(rng,deck,partners,(),(),j)
            tasks.extend((p,*lineup) for p in runners)
        stream = races.batch(tasks)
        if splits.roles or splits.strategy:
            # Both builds face the same two teammates and six opponents.
            stream = splits.observe((tasks[i][1] for i in range(0,len(tasks),2)),stream)
        results.add(conditions.observe(stream),count)
    # Compare shared skills at identical levels, separate from purchases.
    first,second = ({s['id']:s.get('level',1) for s in v[3]['uma']['skills']} for v in variants)
    changed = first.keys() ^ second.keys()
    shared = {sid for sid in first.keys() & second.keys() if first[sid]==second[sid]}
    rows = []
    for i,row in enumerate(results.rows):
        fields = ('label','samples','solo','team','empty')
        out = dict(against=results.comparisons(i),**{k:row[k] for k in fields})
        if row['activations'] is not None:
            out['activations'] = {str(s):row['activations'][s] for s in changed & (first,second)[i].keys()}
        rows.append(out)
    result = dict(rows=rows,teams=len(deck.seen),matchedRolls='_rolls' in runners[0],
                  conditions=conditions.report(),otherPlaces=conditions.other_places)
    finish_profiles(rows,results.times,n)
    hp_profiles(rows,results.remaining,n)
    shifts = conditions.shared_activations(shared,results.rows)
    if shifts:
        result['sharedActivations'] = shifts
    if results.windows:
        result['spurtWindows'] = results.windows.report()
    result.update(splits.tables())
    return result


def compare_evolution(races,params,teams,mates,npcs,schedule,ordinary,evolved,n):
    """Hold purchases, mood, gates, opponent trios and course fixed within pairs."""
    rng = random.Random(params['seed'])
    schedule = rng.sample(schedule,len(schedule)) if schedule else []
    runners = (ordinary,evolved)
    if getattr(races,'aligned',False):
        runners = races.matched(runners)
    deck = TeamDeck(teams,params['seed'] ^ 0xE761)
    fields = [draw_lineup(rng,deck,mates,npcs,schedule,i) for i in range(n)]
    results = list(races.batch([(p,*field) for field in fields for p in runners]))
    if len(results)!=n*2:
        raise ValueError('Incomplete form comparison.')
    stats = {}
    metrics = {'personal':lambda r:100*int(r[1]==0),'team':lambda r:100*int(r[0])}
    if params['goal'] in ('loh','trials'):
        metrics['points'] = lambda r:r[4]
    for key,read in metrics.items():
        base = [read(r) for r in results[::2]]
        after = [read(r) for r in results[1::2]]
        gains = [v-u for u,v in zip(base,after)]
        stats[key] = dict(gold=mean(base),evolved=mean(after),delta=mean(gains),se=stdev(gains)/n**.5,
                          gained=sum(x>0 for x in gains),lost=sum(x<0 for x in gains))
        # The probabilities can vary by field, including when a shuffled
        # opponent deck spans several passes. Report each metric separately.
        if key!='points':
            interval = paired_win_interval(stats[key]['gained'],stats[key]['lost'],n)
            stats[key]['bounds'] = [100*v for v in interval]
    return dict(n=n,stats=stats,teams=len(deck.seen))


def impact_sample_size(purchases, budget):
    """Reserve one full treatment for every set of purchase omissions."""
    if type(budget)!=int or budget not in (4096,20000,30000,40000) or not 1<=purchases<=100:
        raise ValueError('Choose a valid skill check budget and list.')
    n = budget//(purchases+1)
    return min(128,n) if budget==4096 else n


def explain_list(races,shop,career,metadata,params,teams,mates,npcs,schedule,ids,budget=4096):
    """Measure each purchase in one fixed list on the same fresh draws."""
    rng = random.Random(params['seed'])
    plan = planner(shop,career,metadata)
    row,evos = plan(ids)
    after = {s['id'] for s in row['uma']['skills']}
    runners = [row]
    targets = []
    for sid in ids:
        base,_ = plan([i for i in ids if i!=sid])
        control,before,target = omission(row,after,base,evos,sid)
        runners.append(control)
        targets.append((sid,target,sorted(after-before-{target})))
    if getattr(races,'aligned',False):
        # A downgrade or a lost evolution changes the effective inventory.
        # Give every actual control the same draw schedule, including the
        # simpler omissions. Keep the old ghost controls for older workers.
        forms = [{k:v for k,v in runner.items() if k not in ('_omit','_draws')} for runner in runners]
        matched = races.matched(forms)
        if '_rolls' in matched[0]:
            runners = matched
    # Bound the separate, on-demand check even on very large shops.
    n = impact_sample_size(len(ids),budget)
    if schedule:
        schedule = rng.sample(schedule,len(schedule))
    deck = TeamDeck(teams,params['seed'] ^ 0xE761)
    fields = [draw_lineup(rng,deck,mates,npcs,schedule,i) for i in range(n)]
    results = list(races.batch([(runner,*field) for field in fields for runner in runners]))
    if len(results)!=n*len(runners):
        raise ValueError('Incomplete purchase check.')
    full = results[::len(runners)]
    scale = 100 if params['goal'] in ('solo','team') else 1
    items = []
    for j,(sid,target,changed) in enumerate(targets,1):
        without = results[j::len(runners)]
        gains = [(a[4]-b[4])*scale for a,b in zip(full,without)]
        items.append(dict(id=sid,form=target,changed=changed,value=mean(gains),se=stdev(gains)/n**.5,
                          without=mean(r[4] for r in without)*scale,active=sum(target in r[2] for r in full)))
        if scale==100:
            up,down = sum(x>0 for x in gains),sum(x<0 for x in gains)
            bounds = paired_win_interval(up,down,n,.05/len(ids))
            items[-1].update(gained=up,lost=down,bounds=[100*x for x in bounds])
    return dict(n=n,teams=len(deck.seen),full=mean(r[4] for r in full)*scale,items=sorted(items,key=lambda r:-r['value']))


def optimize(races,shop,career,metadata,params,teams,mates,npcs,progress,schedule=(),rates=None,*,
             collect=None,refine_proposals=None,joint_search=True,adaptive=True,align_final=True,
             exchanges=True):
    """Learn local substitution values, then race whole, interacting purchases."""
    rates = rates or {}
    rng = random.Random(params['seed'])
    budget = search.validate_budget(params['budget'])
    scale = search.breadth(budget)
    accelerated = bool(getattr(races, 'large', False))
    if getattr(races,'tier_draws',False):
        # Archived search replays also retain the original screening rolls.
        races.tier_metadata = metadata if align_final else None
    # Smaller CM jobs can share a packet for the pilot and validation.
    # Deep searches use paired effects before the second training heat.
    concurrent = accelerated and params['goal'] in ('solo','team')
    # Spend most of the additional budget on independent validation.
    wide = budget>=30000 and len(teams)>6000 and not npcs
    deep_cm = concurrent and budget>=20000
    # The pilot retains legal inventories until their controls finish.
    # Limit its resident size independently of streamed validation.
    if deep_cm:
        pilot_budget = min(120000, CM_PILOT_BUDGET+max(0,budget-40000)*2//5)
    elif wide:
        pilot_budget = min(120000,20000+(budget-30000)*3//10)
    else:
        pilot_budget = min(budget,80000)
    recorded = not shop.get('pending') and not shop.get('modified')
    plans = 5 + recorded + bool(params['ids'])
    # Allocate the extra CM budget to racing legal moves, with a separate
    # panel for the final win rates. Points and debuffers keep their own screens.
    ace_search = deep_cm and params.get('role','ace')=='ace'
    screen = ace_screen_size(budget) if ace_search else cm_screen_size(budget)
    holdout = cm_panel_size(len(teams),budget,pilot_budget,plans,screen=screen) if wide and concurrent else 0
    broad = concurrent and 20000<=budget<30000 and len(teams)>6000
    spread_points = accelerated and bool(npcs) and budget>=20000 and len(teams)>6000
    training,left,right = partition(teams,params['seed'],wide=wide,broad=broad,holdout=holdout,
                                    points_budget=budget if spread_points and budget<=40000 else 0)
    learning = TeamDeck(training,params['seed'] ^ 0xAE34)
    fixed_mates = mates
    mates = event_partners(training,shop,params,fixed_mates,params['seed'] ^ 0xAE34)
    # A separate stream for each role keeps the comparison seeds independent
    # of how many candidates, mutations and pilot draws survived.
    def final_schedule(n):
        final_rng = random.Random(params['seed'] ^ 0xADE1)
        panels,partners = [],[]
        for group,salt in ((left,0xCAFE),(right,0xBEEF)):
            seed = params['seed'] ^ salt
            panels.append(TeamDeck(group,seed))
            partners.append(event_partners(group,shop,params,fixed_mates,seed))
        def draws():
            for i in range(n):
                side = int(i>=n//2)
                yield draw_lineup(final_rng,panels[side],partners[side],npcs,schedule,i)
        return draws(),panels
    def final_fields(n):
        if budget>40000:
            return None
        fields,panels = final_schedule(n)
        return list(fields),sum(len(d.seen) for d in panels)
    fields_ready = None
    if schedule:
        schedule = rng.sample(schedule,len(schedule))
    locked = params.get('locked',[])
    excluded = params.get('excluded',[])
    fixed,remaining,choices = search.eligible(shop,locked,excluded)
    report = search.describe(shop,locked,excluded)
    params['search'] = report
    mode = params.get('searchMode','fixed')
    enumeration = search.LIMIT if mode=='exhaustive' else search.enumeration_limit(budget)
    exact = int(report['legal'])<=enumeration
    if mode=='exhaustive' and int(report['legal'])>search.LIMIT:
        raise ValueError('Too many purchases for exhaustive search.')
    report.update(exhaustive=exact,rounds=1,limit=enumeration)
    refine = deep_cm and not exact and (budget>40000 or budget==40000 and mode in ('custom','thorough'))
    reserve = min(21000,1400+max(0,budget-40000)//24) if refine else 0
    if ace_search and refine:
        reserve = min(32000,5200+max(0,budget-40000)//16)
    screen_cap = screen-reserve if deep_cm else 0
    if not choices:
        raise ValueError('No additional skills fit. Compare your selection or adjust the filters.')
    by_id = {c['id']:c for c in choices}
    goal = params['goal']
    percent = goal in ('team','solo')
    plan = planner(shop,career,metadata)
    independent = getattr(plan,'independent',()) if accelerated else ()
    masked_control = getattr(races,'omission',None) if accelerated else None
    role = params.get('role','ace')
    usage = field_estimates(choices,shop,career,training,teams,role) if goal!='trials' else {}
    def prior(c):
        if goal=='trials':
            return c['award']*c.get('coverage',1)
        # A proposal, never a bonus on a measured win rate. Native evolutions
        # can be rare in the field simply because they are outfit-specific.
        return (.04+usage[c['id']]+(.28 if c.get('evo') in c.get('forms',[]) else 0))*(c['price']/180)**.65
    weights = {c['id']:prior(c) for c in choices}
    # Reserve space on both sides of a strategy change. A pace average
    # alone penalizes high-variance runners even when they win more often.
    split = 202051 in by_id and shop.get('focal',{}).get('strategy')==1
    def seeds(values):
        yield best_list(choices,remaining,values)
        if split:
            others = [c for c in choices if c['group']!=by_id[202051]['group']]
            yield [202051]+best_list(others,remaining-by_id[202051]['price'],values)
            yield best_list(others,remaining,values)
    checkout = getattr(plan,'checkout',plan)
    @lru_cache(maxsize=1400)
    def make(ids):
        return checkout(tuple(locked)+ids)
    def draw(source,index):
        return draw_lineup(rng,source,mates,npcs,schedule,index)
    def fill(preferred,weight=None,avoid=None):
        # Build to saturation, preserving one endpoint per group.
        picked = {}
        left = remaining
        options = rng.sample(choices,len(choices))
        if weight:
            options.sort(key=lambda c:weight(c['id']),reverse=True)
        for sid in [*preferred,*(c['id'] for c in options)]:
            c = by_id.get(sid)
            if sid==avoid or not c or c['group'] in picked or c['price']>left:
                continue
            picked[c['group']] = c
            left -= c['price']
        return tuple(sorted(c['id'] for c in picked.values()))

    # Each full race is the treatment for several paired omissions. Preserve
    # the initialization rolls only when dropping a single endpoint leaves
    # every other skill unchanged. Upgrades and evolution dependencies need
    # two independently reconstructed legal inventories.
    fraction = .35 if spread_points else (.23 if budget<=3000 else .29)
    pilot_limit = int((.61 if spread_points else .55)*budget)
    pairs = max(2,int(fraction*pilot_budget/(1.35*len(choices))))
    jobs = []
    comparisons = []
    samples = {sid:[] for sid in by_id}
    # Keep the search pooled. Only the shop needs a split by the form
    # actually equipped on each run. Reuse the pilot's observation tuples.
    form_samples,form_builds = {},{}
    quota = dict.fromkeys(by_id,pairs)
    draw_index = 0
    contexts = set()
    tested = {sid:set() for sid in by_id}
    evo_choices = {sid for sid,c in by_id.items() if c.get('evo') and
                   (c['evo'] in c.get('forms',()) or c['evo'] in shop.get('keepGold',()))}

    cut = 0
    pilot = None
    # A fresh field for an already-budgeted contrast costs one extra
    # treatment race. Reuse the inventory and split the omissions evenly
    # before any score is observed. Keep the first pilot and screen intact.
    def spread_contrasts():
        nonlocal draw_index
        if not accelerated or budget<20000 or not training:
            return
        owners = len(training) if npcs else (len(training)+1)//2
        if spread_points:
            target = min(owners,int(.30*budget))
        else:
            target = min(owners,budget//(5 if broad else 7))
        # Do not displace high-precision evolution tests or allow the
        # purchase pilot to consume more than its share of the race budget.
        extra = min(target-draw_index,(pilot_limit if spread_points else budget//2)-len(jobs))
        if extra<=0:
            return
        groups = {}
        for i,(_,_,j,_) in enumerate(comparisons):
            if j>=cut:
                groups.setdefault(j,[]).append(i)
        extra_rng = random.Random(params['seed'] ^ 0xD5A1)
        # Randomize within each order of reuse. This avoids giving the
        # first skills in a catalog preferential access to new fields.
        order = list(groups)
        extra_rng.shuffle(order)
        moved = {}
        while extra:
            changed = False
            for j in order:
                indices = groups[j]
                if len(indices)<=1:
                    continue
                pos = indices.pop(extra_rng.randrange(len(indices)))
                k = comparisons[pos][3]
                field = draw_lineup(extra_rng,learning,mates,npcs,schedule,draw_index)
                draw_index += 1
                moved[k] = (jobs[j][0],*field),(jobs[k][0],*field)
                extra -= 1
                changed = True
                if extra==0:
                    break
            if not changed:
                break
        # Keep each treatment next to its controls. Preserve the original
        # comparison order for aggregation and the residual budget lottery.
        if moved:
            old = jobs[cut:]
            del jobs[cut:]
            keep = {}
            for k,task in enumerate(old,cut):
                if k not in moved:
                    keep[k] = len(jobs)
                    jobs.append(task)
            for i,(sid,target_id,j,k) in enumerate(comparisons):
                if k in moved:
                    comparisons[i] = sid,target_id,len(jobs),len(jobs)+1
                    jobs.extend(moved[k])
                elif j>=cut:
                    comparisons[i] = sid,target_id,keep[j],keep[k]
        # A small shop without any eligible evolutions can run out
        # of shared controls before all assigned owners get a turn.
        # Replicate complete pairs in random order, without consulting
        # their outcomes or taking races from the validation reserve.
        repeat = min(extra,(pilot_limit-len(jobs))//2)
        if repeat>0 and spread_points:
            pool = comparisons.copy()
            for _ in range(repeat):
                if not pool:
                    pool = comparisons.copy()
                idx = extra_rng.randrange(len(pool))
                pool[idx],pool[-1] = pool[-1],pool[idx]
                sid,target_id,j,k = pool.pop()
                field = draw_lineup(extra_rng,learning,mates,npcs,schedule,draw_index)
                draw_index += 1
                comparisons.append((sid,target_id,len(jobs),len(jobs)+1))
                jobs.extend(((jobs[j][0],*field),(jobs[k][0],*field)))

    pilot_design = search.Coverage(choices,remaining)
    inventories = {}
    model = search.PairModel()
    predictive = deep_cm and not exact
    model_ready = False
    available = bool(adaptive and teams and params.get('course') and
                     hasattr(getattr(races,'refs',None),'course_data'))
    shared = joint_search and ace_search and predictive and (refine or available) and refine_proposals is None
    tournament = ranking.Tournament(goal=='team',shared=shared) if predictive and ace_search else None
    pilot_signals = ranking.Pilot() if tournament else None

    context = None
    if available and shared:
        from advisor_personalize import Purchases
        context = Purchases(shop,career,metadata,params,races,training,fixed_mates,by_id,locked,usage,remaining,make)
        opening = context.before()
        report['conditioned'] = True
        report['matchedDraws'] = bool(getattr(races,'aligned',False))
        tournament.intensive = True
        tournament.approx = opening
        # Force less popular endpoints into realistic affordable contexts.
        # Build a small bank of competing SP-feasible inventories, then fill
        # around the forced group. No variant uses validation opponents.
        guided_openers = context.starts(opening,rng,scale)
        # Invest in well measured, affordable joint builds. Keep both
        # the pilot and a full comparison panel inside the requested budget.
        pairs = max(pairs,min(int(360*scale**.5),int(.125*min(200000,budget)/len(by_id))))
        quota = dict.fromkeys(by_id,pairs)
        reserve = min(screen//2,max(5680,reserve)) if refine else 0
        screen_cap = screen-reserve

    # The paired collector compares every finalist directly. On a full
    # CM ace search, reinvest the empty checkout's share in screening,
    # while preserving its skill roll slots and historical replay support.
    finalists_only = bool(exchanges and context and collect and align_final and refine)
    extra_screen = 0
    def design():
        nonlocal draw_index, cut, pilot, extra_screen
        cancel = getattr(getattr(races,'runtime',None),'cancel_event',None)
        while max(quota.values()):
            if cancel is not None and cancel.is_set():
                raise InterruptedError()
            order = [i for i in quota if quota[i]]
            rng.shuffle(order)
            order.sort(key=quota.get,reverse=True)
            first = order[0]
            # Sample close substitutions as well as unrelated contexts.
            if pilot_design.left[first] and quota[first]%3==0:
                ids = fill(pilot_design.pack(first,by_id))
            elif context and quota[first]%4==1 and first in context.completions:
                ids = context.completions[first]
            elif context and quota[first]%5:
                basis = rng.choice(guided_openers)
                ids = fill([first,*basis],lambda i:opening[i]*rng.uniform(.7,1.3)/max(1,by_id[i]['price']))
            elif quota[first]%3:
                ids = fill([first],lambda i:weights[i]*rng.uniform(.5,1.5)/max(1,by_id[i]['price']))
            else:
                ids = fill([first])
            if accelerated and not concurrent and not cut and len(jobs)>=600 and max(quota.values())<=pairs-2:
                cut = len(jobs)
                pilot = races.submit(jobs)
            if ids not in contexts:
                pilot_design.observe(ids)
                contexts.add(ids)
            row,evos = make(ids)
            if predictive:
                inventories[id(row)] = ids
            after = {s['id'] for s in row['uma']['skills']}
            field = draw(learning,draw_index)
            draw_index+=1
            j = len(jobs)
            jobs.append((row,*field))
            for sid in [first]+[i for i in order if i!=first and i in ids][:(5 if context else 4)]:
                if sid in independent:
                    target = next((e['id'] for e in evos if e['active'] and e['gold']==sid),sid)
                    if target not in after:
                        raise ValueError('Missing purchase in paired list.')
                    if masked_control:
                        base = masked_control(row,target)
                    else:
                        inventory = [s for s in row['uma']['skills'] if s['id']!=target]
                        base = dict(row,uma=dict(row['uma'],skills=inventory),_draws=row,_omit=target)
                else:
                    base,_ = make(tuple(i for i in ids if i!=sid))
                    base,_,target = omission(row,after,base,evos,sid)
                tested[sid].add(ids)
                if by_id[sid].get('evo'):
                    form_builds.setdefault((sid,target),set()).add(ids)
                comparisons.append((sid,target,j,len(jobs)))
                jobs.append((base,*field))
                quota[sid]-=1
        # A shop-wide pilot alone gives each skill very few paired outcomes.
        # Reserve a bounded fraction for the outfit's available evolutions,
        # sampling independent training fields across varied full purchases.
        # Reuse the pilot's legal inventories and omission controls.
        priority_pairs = {}
        for sid,target,j,k in comparisons:
            choice = by_id[sid]
            evo = choice.get('evo')
            if evo and (evo in choice.get('forms',()) or evo in shop.get('keepGold',())):
                priority_pairs.setdefault(sid,[]).append((target,jobs[j][0],jobs[k][0]))
        extra = min(int(.12*pilot_budget),max(0,int((.46 if spread_points else .42)*pilot_budget)-len(jobs)))
        if priority_pairs:
            for sid,options in priority_pairs.items():
                for _ in range(extra//(2*len(priority_pairs))):
                    target,full,base = rng.choice(options)
                    field = draw(learning,draw_index)
                    draw_index+=1
                    comparisons.append((sid,target,len(jobs),len(jobs)+1))
                    jobs.extend(((full,*field),(base,*field)))
        spread_contrasts()
        if context:
            # Protect the independent fields before allocating heat repeats.
            nonlocal screen,screen_cap,reserve
            final_min = max((len(left)+len(right)+1)//2*plans,int(.41*budget))
            screen = min(screen,max(int(.26*budget),budget-final_min-len(jobs)))
            if finalists_only:
                # Leave at least 120 additional races to absorb whole-heat
                # rounding. Keep the original opener and the last heat.
                extra_screen = min(4300,max(0,(budget-screen-len(jobs))//plans-120))
                screen += extra_screen
            reserve = min(reserve,screen//2)
            screen_cap = screen-reserve
        if len(jobs)>pilot_limit:
            raise ValueError('Select a larger race budget for this shop.')

    if not concurrent or deep_cm:
        design()

    # Run a small, balanced first pass in deep searches. Its candidates
    # enter the regular tournament, without ever using a validation owner.
    def estimate(rows,report=True):
        scores = {}
        for sid,observations in rows.items():
            if len(observations)<2:
                continue
            gains,activated,active,net,expected,times = zip(*observations)
            stats = dict(score=mean(gains),se=stdev(gains)/len(gains)**.5,pairs=len(gains),activated=sum(activated))
            if goal=='trials':
                stats['rate'] = mean(active)
                stats['expected'] = mean(expected)
                stats['net'] = mean(net)
            if percent:
                stats['seconds'] = mean(times)
            if percent and report:
                up,down = sum(x>0 for x in gains),sum(x<0 for x in gains)
                stats.update(gained=up,lost=down,
                             bounds=[100*x for x in paired_win_interval(up,down,len(gains))])
            scores[sid] = stats
        return scores

    @lru_cache(maxsize=512)
    def points_for(sid):
        return award(dict(id=sid,level=1),races.refs.skill_data)

    def learn(start,end,results=None):
        if results is None:
            results = races.batch(jobs[start:end])
        # One treatment precedes its omission controls. Splitting groups
        # across new fields can reorder the pairs in the design, so index
        # by control position and retain only the current treatment result.
        controls = [None]*(end-start)
        for pair in comparisons:
            if start<=pair[3]<end:
                controls[pair[3]-start] = pair
        group = full = None
        for index,(control,base) in enumerate(zip(controls,results,strict=True),start):
            if control is None:
                group,full = index,base
                continue
            sid,target,j,_ = control
            if j!=group:
                raise ValueError('Incomplete purchase comparison.')
            diff = (full[4]-base[4])*(100 if percent else 1)
            if predictive and not model_ready:
                y = diff/100
                if pilot_signals:
                    y = pilot_signals.add(sid,full,base)
                    if context:
                        context.observed.observe(sid,target,full,base)
                elif goal=='solo' and sid!=202051 and len(full)>5:
                    y += 1.5*max(-.35,min(.35,base[5]['seconds']-full[5]['seconds']))
                model.record(sid,inventories[id(jobs[j][0])],y)
            active = rates.get(target,int(target in full[2]))
            expected = net = 0.
            if goal=='trials':
                # Upgrade costs depend on the actual previous tier. Include
                # any other skill that changes form on this exact checkout.
                expected = active*points_for(target)
                net = full[5]['skills']-base[5]['skills']
            samples[sid].append((diff,target in full[2],active,net,expected,
                                 base[5]['seconds']-full[5]['seconds'] if percent and len(full)>5 else 0))
            if by_id[sid].get('evo'):
                form_samples.setdefault((sid,target),[]).append(samples[sid][-1])

    progress('Testing skill combinations',0,len(jobs) or budget)
    candidates = {}
    def add(ids):
        if ids and ids not in candidates:
            candidates[ids] = make(ids)[0]
    def seed_lists(values):
        for ids in seeds(values):
            add(fill(ids,avoid=202051 if split and 202051 not in ids else None))
    seed_lists(weights)
    if context:
        seed_lists(opening)
        for basket in guided_openers[:9]:
            add(tuple(sorted(basket)))
        for tilt in (.24,-.24):
            seed_lists({i:v*(max(1,by_id[i]['price'])/180)**tilt for i,v in opening.items()})
    # Give rival-targeting combinations a place in the tournament even
    # when the training sample has few comparable debuffers.
    if role=='debuffer':
        boost = 250 if goal=='trials' else .65
        seed_lists({c['id']:weights[c['id']]+boost*targets_rivals(c,metadata) for c in choices})

    # One count per contender per heat, never per draw. Preserve enough
    # information for a subsequent My Build comparison to answer whether
    # that exact configuration was tested, even when an evolution changed.
    screen_draws = Counter()
    def account(order,n):
        if percent and n:
            for ids in order:
                screen_draws[ids] += n

    def heat(order,draws):
        account(order,len(draws))
        totals = dict.fromkeys(order,0.)
        selection = dict(totals)
        team,solo = dict.fromkeys(order,0),dict.fromkeys(order,0)
        tasks = [(candidates[ids],*v) for v in draws for ids in order]
        for i,result in enumerate(races.batch(tasks)):
            ids = order[i%len(order)]
            totals[ids]+=result[4]
            team[ids]+=int(result[0])
            solo[ids]+=int(result[1]==0)
            # Break sparse win signals with placement only in early heats.
            # For a debuffer backing a team, use the leading teammate.
            rank = result[5]['ally'] if goal=='team' and role=='debuffer' else result[1]
            bonus = (8-rank)*(.035 if goal=='solo' else .012) if percent else 0
            selection[ids]+=result[4]+bonus
        return totals,selection,team,solo

    def preview_standings(ordered,values,team,solo,n,stage):
        plans = [dict(ids=list(locked)+list(ids),cost=shop['budget']-remaining+sum(by_id[i]['price'] for i in ids),
                      value=values[ids]/n,samples=n,team=team[ids],solo=solo[ids],evolved=[s['id'] for s in candidates[ids]['uma']['skills']
                          if str(s['id']) in career.get('evolutions',{})]) for ids in ordered[:3]]
        progress(stage,0,len(jobs),0,budget,plans)
    spent = 0 if accelerated else len(jobs)
    if budget>=8000 and not accelerated:
        counts = dict.fromkeys(by_id,0)
        previous = -1
        for sid,_,j,_ in comparisons:
            if j!=previous and j>=600 and min(counts.values())>=2:
                cut=j
                break
            counts[sid]+=1
            previous = j
    queued = cut
    prefix = None
    if pilot:
        # Overlap preparing the next pilot rows with its first results.
        # Do not carry a packet-local dictionary across the intervening heat.
        queued = min(len(jobs),cut+480)
        prefix = races.prime(jobs[cut:queued])
    if cut:
        learn(0,cut,races.resolve(pilot) if pilot else None)
        for _,ids in propose(choices,estimate(samples),remaining):
            add(fill(ids))
    if cut and not accelerated:
        for _ in range(12):
            if len(candidates)>=8:
                break
            add(fill([]))
        count = min(48,max(1,(int(.60*budget)-spent)//len(candidates)))
        order = list(candidates)
        count = max(2,count-count%2)
        totals,_,team,solo = heat(order,[draw(learning,i) for i in range(count)])
        spent+=count*len(order)
        preview_standings(shortlist(order,totals,by_id),totals,team,solo,count,'Refining skill estimates')
    scores = {}
    if cut and accelerated:
        scores = estimate(samples)
        spent += cut
    if not accelerated:
        learn(cut,len(jobs))
        scores = estimate(samples)
        for _,ids in propose(choices,scores,remaining):
            add(fill(ids))
    # Mix measured effects with the field proposal. A single changed win
    # should not wipe out an entire cluster of correlated skills.
    def guided(i):
        s = scores[i]
        if goal=='trials':
            return .75*s['net']+.25*weights[i]
        chance = s['score']/(s['se']+(3 if percent else 4))
        pace = max(-1,min(1,s.get('seconds',0)*7)) if goal=='solo' and i!=202051 else 0
        return weights[i]+.22*chance+.25*pace
    guide = {i:guided(i) for i in by_id} if scores else weights
    if scores:
        seed_lists(guide)
    # Test the observed native package on both sides of a strategy fork.
    # A sparse pilot may otherwise discard all combinations of the two.
    if evo_choices:
        boost = max(weights.values())+1
        seed_lists({i:v+(boost if i in evo_choices else 0) for i,v in guide.items()})
    families = [guide]
    combo = None
    # Try packages of opening triggers and late acceleration.
    if percent or (accelerated and goal=='loh'):
        early,starters,finish,mid,chain,speed,passive = launch_packages(choices,metadata)
        if early or finish:
            package = {i:v+.45*(i in early)+.31*(i in starters and bool(early))+
                       .50*(i in finish) for i,v in weights.items()}
            seed_lists(package)
            attack = {i:v+.30*(i in finish)+.18*(i in starters and bool(early)) for i,v in guide.items()}
            seed_lists(attack)
            families.extend([attack, package])
        if chain and mid:
            # Explore a second family that trades pure popularity for
            # mid-race triggers and skills that depend on activation counts.
            combo = {i:.5*v+.55*(i in early or i in finish)+passive.get(i,0)*bool(early)+
                     .48*(i in chain)+speed.get(i,0)*(.95 if i in mid else .48) for i,v in weights.items()}
            seed_lists(combo)
            families.append(combo)
            if accelerated:
                # Vary the cost penalty to trade tiers and starters for
                # activation chains without breaking the SP constraint.
                for exponent in (-.5,-.25,.5):
                    seed_lists({i:v*(max(1,by_id[i]['price'])/180)**exponent for i,v in combo.items()})
            # Try to retain the outfit's evolution paths on tight budgets.
            native = [i for i,c in by_id.items() if c.get('evo') in c.get('forms',[])]
            if native:
                add(fill(native,lambda i:combo[i]/max(1,by_id[i]['price'])))
    # Reprice the whole list around each of the most popular endpoints.
    for i in sorted(weights,key=weights.get,reverse=True)[:5]:
        complement = [c for c in choices if c['group']!=by_id[i]['group']]
        seed = best_list(complement,remaining-by_id[i]['price'],guide)
        add(fill([i,*seed]))
    def mutate(i):
        return (guide[i]+rng.gauss(0,130 if goal=='trials' else .21))/max(1,by_id[i]['price'])
    def priority(i):
        s = scores[i]
        return (s['score']+rng.gauss(0,max(.001,s['se'])))/max(1,by_id[i]['price'])
    limit = search.candidate_limit(budget)
    if exact:
        lists = search.enumerate_lists(search.groups(choices),remaining,enumeration)
        if fixed:
            lists.append(())
        candidates = {ids:make(ids)[0] for ids in lists}
    elif accelerated:
        limit = 20 if deep_cm else int(20*scale)
        for j in range(limit*3):
            if len(candidates)>=limit:
                break
            # Alternate direct substitutions and randomized full purchases.
            family = families[j%len(families)]
            pick = [rng.choice(choices)['id']] if j%2 else []
            if j%7==6:
                add(fill(pick))
            else:
                power = rng.uniform(.55,1.15)
                add(fill(pick,lambda i:(family[i]+rng.gauss(0,130 if goal=='trials' else .23))/max(1,by_id[i]['price'])**power))
        if percent and budget>=20000 and combo:
            # Reserve a few full checkouts for evolutions inside a trigger
            # chain. A price penalty alone can otherwise suppress every
            # such combination. No proposal receives a scoring bonus.
            boost = 1+max(combo.values())
            front = {i:v+.2*(i in finish)+.12*(i in mid)-.2*(i in passive)
                     for i,v in combo.items()}
            # Include richer as well as cheaper tiers. The same native
            # purchase can unlock a stronger chain in either direction.
            def reprice(power):
                return {i:v*(max(1,by_id[i]['price'])/180)**power for i,v in combo.items()}
            for values in (combo,front,reprice(.18),reprice(-.18)):
                if len(candidates)>=26:
                    break
                seed_lists({i:v+boost*(i in evo_choices) for i,v in values.items()})
            if len(candidates)<24:
                seed_lists({i:v-.5*passive.get(i,0)+.18*(i in starters and i not in passive)
                            for i,v in combo.items()})
    else:
        for i in range(limit*3):
            if len(candidates)>=limit:
                break
            if i%5<3:
                add(fill([rng.choice(choices)['id']] if i%2 else [],mutate))
            else:
                add(fill([rng.choice(choices)['id']],priority if i%5==3 else None))
    if deep_cm and not exact:
        # Explore beyond popular endpoints even on outfits without a chain.
        # Keep the additive weights out of the two race-based rankings.
        package = {i:.48*v+speed.get(i,0)*(.96 if i in mid else .72)+
                   .6*(i in finish)+.45*(i in early or i in chain)+
                   .38*(i in evo_choices)+passive.get(i,0)*.55
                   for i,v in weights.items()}
        seed_lists(package)
        for ids in recovery_packages(shop,fixed,choices,metadata,remaining,package):
            add(fill(ids,package.get))
        for _ in range(12):
            if len(candidates)>=32:
                break
            seed_lists({i:v+rng.gauss(0,.19) for i,v in package.items()})
    triples = []
    if predictive:
        target = min(int(.60*screen_cap)//40,int(max(38,min(80,len(choices)+1))*scale))
        if refine:
            target = max(target,int(46*scale))
        triples = search.targeted_triples(early,starters,chain,mid,by_id,remaining,package,scale)
        room = min(int(3*scale),max(0,target-len(candidates)-3))
        for group in triples:
            if room<=0:
                break
            if not any(group.issubset(row) for row in candidates):
                add(fill(sorted(group),package.get))
                room -= 1
        design_rows = search.Coverage(choices,remaining)
        for ids in candidates:
            design_rows.observe(ids)
        for ids in design_rows.proposals(fill,package,target-len(candidates)):
            add(ids)
        # Pair coverage can saturate long before a larger search fills.
        # Mix purchase priorities and force up to two random skills
        # before filling the remaining budget.
        if refine:
            priorities = families+[package]
            for k in range(6*target):
                if len(candidates)>=target:
                    break
                family = priorities[k%len(priorities)]
                force = rng.sample(list(by_id),min(len(by_id),k%3))
                power = rng.uniform(.35,1.15)
                add(fill(force,lambda i:(family[i]+rng.gauss(0,.19))/max(1,by_id[i]['price'])**power))
    elif budget>=8000 and not exact:
        # Points and smaller searches have only one screen. Fill uncovered
        # endpoints and pairs without increasing its allocation of races.
        design_rows = search.Coverage(choices,remaining)
        for ids in candidates:
            design_rows.observe(ids)
        for ids in design_rows.proposals(fill,guide,min(int(10*scale),len(choices)) if scale>1 else min(10,len(choices)//4)):
            add(ids)
    study = getattr(races,'opponents',None) if percent and not exact else None
    if study:
        if shared:
            study.shared_ace = True
        study.fit(training,choices,history=True)
        if not predictive:
            study.fit(training,choices)
        for ids in study.suggest(choices,remaining,guide,candidates,1 if predictive else 2):
            add(ids)
    if scale>1 and not exact:
        # If almost everything fits, all greedy proposals can coincide.
        # Explore deliberate omissions too, including harmful triggers.
        if not predictive:
            target = limit
        initial = list(candidates)
        for k in range(4*target):
            if len(candidates)>=target:
                break
            anchor = initial[k%len(initial)]
            if len(anchor)>1:
                drop = set(rng.sample(anchor,rng.randint(1,min(4,len(anchor)-1))))
                add(tuple(i for i in anchor if i not in drop))
    standings = list(candidates)
    checked = set(standings)
    if accelerated:
        # Deep CM shares a dispatch between the screen and the omission
        # pilot. Both can inform the next proposals, neither sees validation.
        if deep_cm:
            fraction = (.217 if refine else .32) if context else .38 if tournament else 1 if exact else .60
            count = max(2,min(int(300*scale), int(fraction*(screen_cap-extra_screen))//len(standings)))
        else:
            count = min(84 if percent else int(42*scale), max(8, int((.092 if budget<=40000 else .13)*budget)//len(standings)))
        count -= count % 2
        draws = [draw(learning,j) for j in range(count)]
        draw_index += count
        rosters = [candidates[ids] for ids in standings]
        if context and getattr(races,'aligned',False):
            rosters = races.matched(rosters)
        tasks = [(runner,*field) for field in draws for runner in rosters]
        account(standings,count)
        pending = races.submit(tasks+jobs if deep_cm else tasks)
        spent += len(tasks)
        if concurrent and not deep_cm:
            design()
        if not deep_cm and budget<=40000:
            prefix = races.prime(jobs[queued:],prefix)
        # Generate the independent schedule during the screen. A tied manual
        # or recorded list can change the number of distinct checkouts. In
        # that case regenerate from the same held-out streams after ranking.
        if npcs and budget<=40000:
            size = 1+recorded+bool(params['ids'])+min(4,len(standings))
            expected,tail = divmod(budget-spent-len(jobs)+cut,size)
            fields_ready = final_fields(expected-int(tail==1))
        results = races.resolve(pending)
        times = dict.fromkeys(standings,0.) if deep_cm and goal=='solo' else None
        if tournament:
            totals,selection,team,solo = tournament.heat(standings,islice(results,len(tasks)))
            standings = tournament.rank(standings,selection)
        else:
            totals,selection,team,solo = select_builds(standings,islice(results,len(tasks)),goal,role,times)
            standings = shortlist(standings,selection,by_id)
        preview_standings(standings,totals,team,solo,count,'Ranking complete builds')
        if deep_cm:
            cut = len(jobs)
            learn(0,cut,results)
            spent += cut
            scores = estimate(samples,report=False)
        if tournament:
            model.train()
            model_ready = True
            models = (context.after(pilot_signals,scores,standings) if context else
                      pilot_signals.estimates(by_id,scores,metadata,shop.get('focal',{}).get('strategy'),usage))
            _,local,attack,_ = models
            if study:
                study.fit(training,choices)
            target = int((43 if context else 48)*scale)
            if not refine:
                target = int(18+30*(budget-20000)/20000)
            anchors = standings[:int(9*scale**.5)]
            proposals,evaluated = ranking.suggest(shop,fixed,choices,metadata,remaining,models,model,
                                                  anchors,candidates,rng,target,scale,fill)
            portfolio = None
            if context:
                tournament.approx = {i:.15*models[0][i]+.3*models[1][i]+.35*models[2][i]+.20*models[3][i]
                                     for i in by_id}
                probes0 = context.intensive(models,anchors,rng,int(21*scale**.5))
                extra = [ids for ids in context.funded(models,anchors,int(14*scale))
                         if ids not in candidates]
                report['packages'] = len(extra)
                candidates_extra = [ids for ids in probes0 if ids not in candidates]
                substitutions = [ids for ids in context.substitutions(models,anchors) if ids not in candidates]
                alternatives = [ids for ids in context.decisive(models) if ids not in candidates]
                proposed = [*extra,*alternatives,*candidates_extra[:10],*substitutions[:int(9*scale)],
                            *proposals,*candidates_extra,*substitutions]
                proposals = list(dict.fromkeys(proposed))[:target]
                if extra_screen>=1300:
                    from advisor_exchanges import propose as trade_offers
                    swaps = trade_offers(context,models,anchors,params['ids'],
                                         set(candidates)|set(proposals),min(13,extra_screen//260))
                    report['exchanges'] = len(swaps)
                    proposals.extend(swaps)
                if refine and len(by_id)<=128 and remaining<=8500:
                    from advisor_portfolio import from_field
                    portfolio = from_field(context,models,races.refs,params)
                    if portfolio:
                        seats = min(len(proposals)//4,int(7*scale**.5))
                        plans_new = portfolio.propose(candidates,seats)
                        distinct = [x for x in plans_new if x not in proposals]
                        if distinct:
                            # Replace seats, never spend the finalist panel.
                            # Keep funded packages and the manual exchanges.
                            end = max(0,len(proposals)-report.get('exchanges',0))
                            start = max(0,end-len(distinct))
                            proposals[start:end] = distinct[:end-start]
                        report['mechanical'] = len(plans_new)
                        report['priced'] = len(portfolio.cache)
            for ids in proposals:
                add(ids)
            if study:
                for ids in study.suggest(choices,remaining,local,candidates,int(2*scale**.5)):
                    add(ids)
                    proposals.append(ids)
            report.update(predictions=evaluated,proposed=len(proposals),
                          model='interaction' if model.links else 'additive',gain=round(model.gain,6))
            # Carry the whole leading group and its strongest personal build.
            # A short last heat used to erase the earlier race evidence.
            first_spend = len(tasks)
            batches = [(anchors+proposals,screen_cap-first_spend)]
            if reserve:
                if context:
                    batches.append((None,reserve))
                else:
                    batches.extend([(None,reserve*3//5),(None,reserve-reserve*3//5)])
            for step,(order,allocation) in enumerate(batches):
                if step:
                    order = standings[:min(len(standings),int((8 if context else 12 if step==1 else 7)*scale**.5))]
                    if portfolio and step==1:
                        adjusted = portfolio.reconsider(standings,selection,tournament,len(order))
                        report['rescued'] = int(order!=adjusted)
                        order = adjusted
                    if step==1:
                        # Re-open the neighborhood of the actual winners.
                        # These exchanges can undo an unnecessary downgrade.
                        # Offline experiments can substitute a proposal source here.
                        # It sees only the tournament, never the validation outcomes.
                        anchors_to_expand = 3
                        if shared:
                            before = len(order)
                            for ids in ranking.reallocate(tournament,models,by_id,remaining,candidates,order):
                                if context and len(order)-before>=4:
                                    break
                                add(ids)
                                order.append(ids)
                            report['reallocated'] = len(order)-before
                            report['proposed'] += len(order)-before
                            if len(order)-before>=2:
                                anchors_to_expand = 1 if context else 2
                        elif refine_proposals is not None:
                            anchors_to_expand,extra = refine_proposals(
                                tournament,models,by_id,remaining,candidates,order[:])
                            for ids in extra:
                                add(ids)
                                order.append(ids)
                                report['proposed'] += 1
                        for anchor in order[:anchors_to_expand]:
                            for family in (local,attack):
                                challenger = next(neighbors(anchor,by_id,remaining,family,candidates),None)
                                if challenger:
                                    add(challenger)
                                    order.append(challenger)
                                    report['proposed'] += 1
                if len(order)<2:
                    break
                count = min(int(900*scale),allocation//len(order))
                count -= count%2
                if count<2:
                    break
                checked.update(order)
                report['rounds'] += 1
                draws = [draw(learning,draw_index+j) for j in range(count)]
                draw_index += count
                rosters = [candidates[ids] for ids in order]
                if context and getattr(races,'aligned',False):
                    rosters = races.matched(rosters)
                second = [(runner,*field) for field in draws for runner in rosters]
                account(order,count)
                pending = races.submit(second)
                spent += len(second)
                if step==len(batches)-1:
                    expected,tail = divmod(budget-spent,plans-int(finalists_only))
                    fields_ready = final_fields(expected-int(tail==1))
                totals,selection,team,solo = tournament.heat(order,races.resolve(pending))
                standings = tournament.rank(order,selection)
                preview_standings(standings,totals,team,solo,count,'Testing substitutions')
            if shared:
                report['sharedFinalists'] = True
            if tournament.team:
                report['personalAnchor'] = list(locked)+list(tournament.anchor)
        elif predictive:
            model.train()
            model_ready = True
            alternative = sparse_alternative(standings,times,solo) if times else None
            measured = {i:guided(i) for i in by_id}
            blended = {i:package[i]+measured[i]-weights[i] for i in by_id}
            anchors = max(6,int(6*scale**.5))
            evaluated,proposals = search.exchange(standings[:anchors],by_id,remaining,model,blended,
                                                  candidates,int(125000*scale) if refine else 45000)
            first_size = len(candidates)
            for ids in proposals[:int(40*scale)]:
                add(fill(ids,blended.get))
                if len(candidates)>=first_size+int(4*scale):
                    break
            report.update(predictions=evaluated,proposed=len(candidates)-first_size,
                          model='interaction' if model.links else 'additive',gain=round(model.gain,6))
            seed_lists(measured)
            seed_lists(blended)
            for ids in recovery_packages(shop,fixed,choices,metadata,remaining,blended):
                add(fill(ids,blended.get))
            # Exchange one or two endpoints around each of the leading
            # lists. A cheap downgrade can finance a second skill or tier.
            for family in (blended,measured):
                for anchor in standings[:int(3*scale**.5)]:
                    before = len(candidates)
                    for ids in neighbors(anchor,by_id,remaining,family,candidates):
                        add(fill(ids,family.get))
                        if len(candidates)>=before+int(2*scale**.5):
                            break
            guided_by_rivals = []
            if study:
                study.fit(training,choices)
                for ids in study.suggest(choices,remaining,blended,candidates,int(2*scale**.5)-len(study.proposed)):
                    add(ids)
                    guided_by_rivals.append(ids)
            seats = int(min(24,max(16,len(choices)//3))*scale)
            # Cross high-ranked lists. Keep a diverse set of winners
            # from the first heat for head-to-head races on new fields.
            if scale>1:
                for k in range(4*seats):
                    if len(candidates)>=first_size+seats or len(standings)<2:
                        break
                    a,b = rng.sample(standings[:anchors],2)
                    keep = [i for i in a if i in b or rng.random()<.55]
                    add(fill(keep+[i for i in b if i not in a and rng.random()<.5],blended.get))
            challengers = guided_by_rivals+[ids for ids in candidates if ids not in checked and ids not in guided_by_rivals]
            if challengers or refine and len(standings)>4:
                leader = standings[0]
                survivors = standings[:anchors]
                if alternative is not None and alternative not in survivors:
                    survivors[-1] = alternative
                report['rounds'] += 1
                order = survivors+challengers[:seats]
                checked.update(order)
                count = min(int(384*scale),(screen_cap-len(tasks))//len(order))
                count -= count%2
                draws = [draw(learning,draw_index+j) for j in range(count)]
                draw_index += count
                second = [(candidates[ids],*field) for field in draws for ids in order]
                account(order,count)
                pending = races.submit(second)
                spent += len(second)
                # Preparing the independent draws overlaps the second heat.
                # A duplicate changes the finalist count, in which case
                # regenerate from the same independent stream below.
                expected,tail = divmod(budget-spent,plans)
                fields_ready = final_fields(expected-int(tail==1))
                times = dict.fromkeys(order,0.) if times else None
                totals,selection,team,solo = select_builds(order,races.resolve(pending),goal,role,times)
                standings = shortlist(order,selection,by_id)
                alternative = sparse_alternative(standings,times,solo) if times else None
                # Preserve the first winner and at most one sparse-signal
                # alternative without displacing the two new leaders.
                protected = {leader,alternative}
                for ids in (leader,alternative):
                    if ids is not None and ids not in standings[:4]:
                        index = 2 if standings[3] in protected else 3
                        source = standings.index(ids)
                        standings[source],standings[index] = standings[index],ids
                preview_standings(standings,totals,team,solo,count,'Testing substitutions')
                if refine:
                    # Keep this sequential stopping rule strictly on training
                    # fields. Saved races roll into the paired final comparison.
                    for step in range(2):
                        if standings[0]==leader and (scale==1 or step>0):
                            break
                        leader = standings[0]
                        order = standings[:min(16,int(7*scale**.5))]
                        count = reserve//(2*len(order))
                        draws = [draw(learning,draw_index+j) for j in range(count)]
                        draw_index += count
                        account(order,count)
                        extra = [(candidates[ids],*field) for field in draws for ids in order]
                        totals,selection,team,solo = select_builds(order,races.resolve(races.submit(extra)),goal,role)
                        spent += len(extra)
                        standings = shortlist(order,selection,by_id)
                        report['rounds'] += 1
        prepared = len(jobs) if deep_cm or budget<=40000 else queued
        # Count all reserved pilot rows, including those still waiting to be encoded.
        spent += len(jobs)-cut
    else:
        history = {}
        report['rounds'] = 0
        # Keep at least a third of all races for the independent final comparison.
        # Large pools reward additional independent finalist fields. Keep
        # all search draws and all final draws disjoint even in this mode.
        train_fraction = .39 if wide else .54 if len(teams)>3000 and budget>=20000 else .64
        sweep = min(160000,max(0,int(train_fraction*budget)-spent))
        for stage,fraction in enumerate((.45,.30,.25)):
            if len(standings)<=4:
                break
            count = int(sweep*fraction)//len(standings)
            count -= count%2
            if count<2:
                break
            report['rounds'] += 1
            progress('Racing full builds · round '+str(stage+1),0,spent)
            fields = [draw(learning,spent+k) for k in range(count)]
            totals,selection,team,solo = heat(standings,fields)
            spent+=count*len(standings)
            # Carry previous heats forward. Center on the heat to account for
            # unusually easy or hard draws when comparing new crossover builds.
            center = sum(selection.values())/len(standings)
            for ids in standings:
                total,seen = history.get(ids,(0,0))
                total += selection[ids]-center
                history[ids] = total,seen+count
                selection[ids] = total/(seen+count)
            if stage==2:
                standings = shortlist(standings,selection,by_id)
            else:
                standings.sort(key=lambda k:(-selection[k],sum(by_id[i]['price'] for i in k)))
            if split:
                other = next((ids for ids in standings if (202051 in ids)!=(202051 in standings[0])),None)
                if other:
                    standings.remove(other)
                    standings.insert(min(3,len(standings)),other)
            standings=standings[:max(4,len(standings)//(3 if stage<2 else 2))]
            if stage==0 or budget>=8000:
                preview_standings(standings,totals,team,solo,count,'Ranking complete builds')
            if stage<2 and not exact:
                # Cross the survivors. Mutations can trade a cluster of skills for
                # another, including a combination that newly unlocks an evolution.
                survivors = standings.copy()
                for _ in range(len(survivors)*3):
                    if len(standings)>=len(survivors)*1.5:
                        break
                    a,b = rng.sample(survivors,2)
                    keep = [sid for sid in a if sid in b or rng.random()<.45]
                    incoming = [sid for sid in b if sid not in a and rng.random()<.55]
                    ids = fill(keep+incoming,mutate if rng.random()<.75 else priority)
                    if ids in checked:
                        continue
                    add(ids)
                    standings.append(ids)
                    checked.add(ids)
    finalists = standings[:4]
    if finalists_only and tournament and tournament.masks and budget>=40000:
        from advisor_finalists import cm_options
        finalists = cm_options(standings,selection,tournament,budget-spent,
                                int(recorded)+int(bool(params['ids'])))
    variants = []
    def include(label,ids,focal):
        signature = {s['id'] for s in focal['uma']['skills']}
        if any({s['id'] for s in p[3]['uma']['skills']}==signature for p in variants):
            return
        cost = sum(c['price'] for c in shop['choices'] if c['id'] in ids)
        variants.append((label,list(ids),cost,focal))
    if not shop.get('pending') and not shop.get('modified'):
        include('Recorded',[c['id'] for c in shop['choices'] if c['recorded']],shop['focal'])
    include('Keep SP',[],evolution_plan(shop,[],career,metadata)[0])
    if params['ids'] and set(params['ids']) not in [set(locked)|set(ids) for ids in finalists]:
        include('Your plan',params['ids'],evolution_plan(shop,params['ids'],career,metadata)[0])
    for i,ids in enumerate(finalists):
        include('Build '+chr(65+i),locked+list(ids),candidates[ids])
    control = None
    if finalists_only and len(variants)>=3:
        control = next((v for v in variants if v[0]=='Keep SP'),None)
        if control is not None:
            variants.remove(control)
            report['finalistsOnly'] = True
    # Keep the reporting panel paired. Spend the remainder on a fresh
    # replication of preselected pilot contrasts, independent of their score.
    n, residual = divmod(budget-spent,len(variants))
    if residual==1 and n>2:
        n -= 1
        residual += len(variants)
    # Odd budgets with one mutually exclusive group and an even number
    # of finalists cannot be tiled with whole pairs. Give one fresh field
    # to the rival study, never an unmatched observation to a finalist.
    if residual%2 and len(variants)%2==0 and len({j for _,_,j,_ in comparisons})==len(comparisons):
        task = jobs[rng.choice(comparisons)[2]][0]
        if len(list(races.batch([(task,*draw(learning,draw_index))])))!=1:
            raise ValueError('Incomplete training field.')
        draw_index += 1
        spent += 1
        residual -= 1
    if residual>=2:
        start = len(jobs)
        blocks = {}
        for sid,target,j,k in comparisons:
            blocks.setdefault(j,[]).append((sid,target,k))
        multi = any(len(group)>1 for group in blocks.values())
        if residual%2 and not multi and len(variants)%2:
            n -= 1
            residual += len(variants)
        while residual>=2:
            # Three races can share one treatment and two omissions.
            count = 2 if residual==3 and multi else 1
            j = rng.choice([k for k,g in blocks.items() if len(g)>=count])
            field = draw(learning,draw_index)
            draw_index += 1
            full = len(jobs)
            jobs.append((jobs[j][0],*field))
            for sid,target,k in rng.sample(blocks[j],count):
                comparisons.append((sid,target,full,len(jobs)))
                jobs.append((jobs[k][0],*field))
            residual -= count+1
        if not accelerated:
            learn(start,len(jobs))
            scores = estimate(samples)
        spent += len(jobs)-start
    if n<2 or spent+n*len(variants)!=budget:
        raise ValueError('Unable to allocate the full comparison budget.')
    progress('Validating finalists',0,spent,0,budget)
    # A single seeded stream spans the packet boundary, even when the
    # boundary cuts through the middle of a reporting panel.
    if fields_ready and len(fields_ready[0])==n:
        fields,exposure = fields_ready
        stream,panels = iter(fields),None
    else:
        stream,panels = final_schedule(n)
    data = collect(variants,n,goal) if collect else [[] for _ in variants]
    if isinstance(data,Comparison):
        data.watch(races,variants,params)
    width = len(variants)
    # Match the whole reporting panel, including manual and baseline
    # checkouts, once across all worker packets. Never add unequipped
    # skills to the inventory. Archived searches can replay the old draws.
    contenders = [v[3] for v in variants]
    if percent and align_final and getattr(races,'aligned',False):
        # Preserve the initial roll slots of any replaced owned tiers,
        # without equipping or racing the empty purchase.
        if control is not None:
            contenders = races.matched([control[3],*contenders])[1:]
        else:
            contenders = races.matched(contenders)
        params['matchedComparison'] = '_rolls' in contenders[0]
    # Bound the packet in whole fields. A worker packet accepts at most
    # 40,960 races even when the number of finalists does not divide it.
    capacity = 40960//width
    packets = (n+capacity-1)//capacity
    size = (n+packets-1)//packets
    for start in range(0,n,size):
        count = min(size,n-start)
        fields = list(islice(stream,count))
        tasks = [(runner,*field) for field in fields for runner in contenders]
        if accelerated:
            if start==0:
                outcomes = races.resolve(races.submit(jobs[prepared:]+tasks,prefix),len(jobs)-cut,final=count==n)
                learn(cut,len(jobs),islice(outcomes,len(jobs)-cut))
                scores = estimate(samples)
            else:
                outcomes = races.resolve(races.submit(tasks),0,final=start+count==n)
        else:
            outcomes = races.batch(tasks)
        if collect:
            if percent and isinstance(data,Comparison):
                data.add(outcomes,count,fields=fields,roles=params.get('rivalRoles',False))
            else:
                data.add(outcomes,count)
        else:
            for i,result in enumerate(outcomes):
                data[i%width].append(result)
            if any(len(row)!=start+count for row in data):
                raise ValueError("Incomplete comparison panel.")
    if teams:
        if panels is not None:
            exposure = sum(len(d.seen) for d in panels)
        params['coverage'] = dict(eligible=len(teams),training=len(learning.seen),finalists=exposure)
    report.update(validation=n*width,training=spent,perBuild=n)
    if percent:
        # The last comparison has its own fresh seed and may change the
        # constraints. Keep the original search inputs with its diagnostics.
        report.update(seed=params['seed'],ids=params['ids'],locked=locked,excluded=excluded,
                      screening=screening_counts(screen_draws,candidates))
    for (sid,target),observations in form_samples.items():
        scores[sid].setdefault('forms',{})
        scores[sid].setdefault('evolvedPairs',0)
        if target!=sid:
            scores[sid]['evolvedPairs'] += len(observations)
    for (sid,target),part in estimate(form_samples).items():
        part['pairedBuilds'] = len(form_builds[sid,target])
        scores[sid]['forms'][str(target)] = part
    coverage = search.Coverage(choices,remaining)
    for ids in checked:
        coverage.observe(ids)
    if exact and len(checked)!=int(report['legal']):
        raise ValueError('Incomplete exhaustive screen.')
    report.update(screened=len(checked),skills=len(choices)-len(coverage.unseen),
                  pairs=coverage.total-coverage.missing(),feasiblePairs=coverage.total,
                  pilotPairs=pilot_design.total-pilot_design.missing(),
                  triples=sum(any(g.issubset(ids) for ids in checked) for g in triples),
                  targeted=len(triples),agreement=data.agreement() if collect else search.agreement(variants,data))
    for sid,stats in scores.items():
        stats.update(builds=len(checked),contexts=len(contexts),pairedBuilds=len(tested[sid]),
                     tournamentBuilds=sum(sid in ids for ids in checked))
    return variants, data, scores, n
