"""Single-runner time trials using the pinned worker's multi-seed protocol."""
from collections import Counter
from dataclasses import replace
from itertools import combinations
from statistics import NormalDist
import math
import os
import random

import advisor_search as design
import advisor_solo_search as custom
import advisor_solo_evidence as evidence
from advisor_solo_health import Health, TrialRows, RecoveryPanel
from advisor_solo_draws import matched
from advisor_ranking import trigger_sets
from advisor_transfer import traffic_swap
from advisor_combinations import recovery_packages
from advisor_comparison import Difference, fast_decile, finish_profiles, hp_profiles
from advisor_plans import planner, best_list
from advisor_settings import strategy
from globalsim_bridge.runtime import _canonical
from globalsim_bridge.skill_catalog import GRANDMASTERS_SOLO_SOURCES
from globalsim_bridge.worker_pool import WorkerPool
from sandbox_inputs import prepare

MAX_DRAIN_PERCENT = 30
CHUNK = 256


def stress_level(value):
    if type(value)!=int or not 0<=value<=MAX_DRAIN_PERCENT:
        raise ValueError(f'Choose a whole percentage from 0 to {MAX_DRAIN_PERCENT}.')
    return value


def summary(data,drain):
    """Validate the opt-in solo packet before using any of its measurements."""
    row = data.get('solo')
    if (type(data.get('nativeSolo'))!=bool or not isinstance(row,list) or
            len(row)<3 or len(row)%2!=1 or type(row[2])!=int or row[2]!=drain or
            type(row[0]) not in (float,int) or not 0<row[0]<=401 or type(row[1])!=bool):
        raise ValueError('Incomplete time trial.')
    events = {}
    for j in range(3,len(row),2):
        i,t = row[j],row[j+1]
        if (type(i)!=int or i<=0 or i in events or type(t) not in (int,float)
                or not 0<=t<=row[0]+.1):
            raise ValueError('Invalid solo activation.')
        events[i] = t
    return row[0],row[1],events


class Trials:
    """One process per job. A roll schedule never changes the equipped inventory."""
    def __init__(self,runtime,refs,params,update):
        self.pool = WorkerPool()
        self.runtime = replace(runtime,worker_protocol='json',decode_frames=False,retain_binary_frames=False)
        self.refs,self.params,self.update = refs,params,update
        self.done = self.native = 0
        self.compact = (getattr(runtime,'skill_catalog',None) or {}).get('mechanicsSource') in GRANDMASTERS_SOLO_SOURCES
        # A worker caches a full setup per sampling thread. The small native
        # solo jobs saturate well before the general CPU path on desktop.
        limit = 8 if self.compact and params.get('kind')=='custom' else 24
        self.threads = min(limit,os.cpu_count() or 1)
        self.random = random.Random(params['seed'])
        self.next = self.random.getrandbits(31)
        self.salt = self.random.getrandbits(31)

    def draws(self,n):
        # Xor shifts and odd multipliers permute the 31-bit seed space.
        # Mix the counter to avoid arithmetic patterns in the retail RNG.
        seeds = []
        while len(seeds)<n:
            x = self.next
            self.next = (x+1)&0x7fffffff
            x = ((x^(x>>16))*0x7feb352d)&0x7fffffff
            x = ((x^(x>>15)^self.salt)*0x846ca68b)&0x7fffffff
            x ^= x>>16
            if x!=0x7fffffff:
                seeds.append(x)
        return seeds

    def race(self,participant,seeds,stress=None):
        if self.runtime.cancel_event is not None and self.runtime.cancel_event.is_set():
            raise InterruptedError()
        p = dict(participant,team=None,gate=1,popularity=1,mood=self.params['mood'],randomizeMood=False)
        setup = dict(**self.params['course'],participants=[p],count=1,shuffleGates=False,seed=seeds[0])
        spec,_ = prepare(setup,self.refs)
        runner = spec['horses'][0]
        drain = stress_level(self.params['stress'] if stress is None else stress)
        if drain:
            spec['soloHpDrainPercent'] = drain
        # All predicates and effects come from the installed catalog.
        rolls = participant.get('_soloRolls') if self.compact else None
        if rolls:
            spec['soloRolls'] = rolls
            skills = {str(i):self.refs.skill_data[str(i)] for i in rolls}
        else:
            skills = {s['skillId']:self.refs.skill_data[s['skillId']] for s in runner['skills']}
        spec.update(threads=self.threads,seeds=seeds,skillData=skills,omitFrames=True,
                    decisionTrace=False,traceConservePower=False,retainAllFrames=False)
        if self.compact:
            spec['soloSummary'] = True
        replies = self.pool.sample(self.runtime,_canonical(spec)+b'\n',seeds)
        rows = TrialRows()
        for data in replies:
            if self.compact:
                rows.record(summary(data,drain),data)
                self.native += data['nativeSolo']
                continue
            # Older workers ignore unknown inputs. Never report an untreated
            # race as a stressed one, even on a mixed-version installation.
            if data.get('soloHpDrainPercent',0)!=drain:
                raise ValueError('Update the simulator to run a solo HP drain.')
            if len(data.get('results',()))!=1:
                raise ValueError('Expected a single runner.')
            result = data['results'][0]
            seconds = result['finishTimeRaw']
            empty = result['hpEmptyOnRace']
            if not math.isfinite(seconds) or seconds<=0 or type(empty)!=bool:
                raise ValueError('Incomplete time trial.')
            events = {}
            for event in data['skillEvents']:
                if type(event['skillId'])==int:
                    events.setdefault(event['skillId'],event['t'])
            rows.append((seconds,empty,events))
        self.done += len(rows)
        self.update(self.done)
        return rows

    def close(self):
        self.pool.close()


def shortlist(trials,shop,career,metadata,params,stage):
    """Estimate paired time savings in legal contexts, then race competing lists."""
    locked,excluded = params['locked'],params['excluded']
    fixed,left,choices = design.eligible(shop,locked,excluded)
    if not choices:
        raise ValueError('No additional skills fit. Compare your selection or adjust the rules.')
    rng,budget = trials.random,params['budget']
    by_id = {c['id']:c for c in choices}
    checkout = planner(shop,career,metadata).checkout
    coverage = design.Coverage(choices,left)
    report = params['search'] = design.describe(shop,locked,excluded)
    cap = design.candidate_limit(budget)
    candidates = {}
    model = design.PairModel()
    pilot = design.Coverage(choices,left)
    contexts = set()
    estimates = {sid:Difference() for sid in by_id}
    counts,active,evolved = Counter(),Counter(),Counter()
    def make(ids):
        return checkout(tuple(locked)+ids)[0]

    def add(ids):
        key = tuple(sorted(ids))
        if (key or locked) and key not in candidates and len(candidates)<cap:
            candidates[key] = make(key)
            coverage.observe(key)

    def fill(prefix,weight=None):
        pool = rng.sample(choices,len(choices))
        if weight:
            pool.sort(key=lambda c:weight(c['id']),reverse=True)
        result = []
        groups = set()
        spare = left
        for sid in [*prefix,*(c['id'] for c in pool)]:
            c = by_id[sid]
            if c['group'] not in groups and c['price']<=spare:
                result.append(sid)
                spare -= c['price']
                groups.add(c['group'])
        return tuple(sorted(result))

    stage('Measuring time saved by skills')
    # Split each omission across different legal inventories. One treatment
    # supplies the common draw for all its controls. Rebuild each checkout so
    # downgrades, lost evolutions and skill chains are part of the estimate.
    target = max(1,min(44,int((budget/20000)**.9*4)))
    target = min(target,max(1,budget//(len(choices)*16)))
    for _ in range(target):
        todo = set(by_id)
        while todo:
            ids = fill([rng.choice(sorted(todo))])
            pilot.observe(ids)
            contexts.add(ids)
            tested = todo.intersection(ids)
            todo.difference_update(tested)
            n = max(2,min(CHUNK,int(.30*budget/(target*len(choices)*1.45))))
            seeds = trials.draws(n)
            focal = make(ids)
            inventory = {s['id'] for s in focal['uma']['skills']}
            treatment = trials.race(focal,seeds)
            for sid in sorted(tested):
                dropped = make(tuple(i for i in ids if i!=sid))
                target_id = by_id[sid].get('evo')
                form = target_id if target_id in inventory else sid
                control = trials.race(dropped,seeds)
                for (full,_,events),(base,_,_) in zip(treatment,control):
                    counts[sid]+=1
                    active[sid]+=form in events
                    evolved[sid]+=form!=sid
                    estimates[sid].add(base-full,counts[sid])
                    model.record(sid,ids,base-full)
    model.train()
    weights = {sid:estimates[sid].avg for sid in by_id}
    prices = {sid:c['price'] for sid,c in by_id.items()}
    exhaustive = int(report['legal'])<=cap
    if exhaustive:
        for ids in design.enumerate_lists(design.groups(choices),left,cap):
            add(ids)
        if locked:
            add(())
    else:
        # Search around the estimate and both sides of its uncertainty, including packages
        # where recovery unlocks a unique. Keep room for unexplored pairs.
        for scale in (0.,-.9,.9):
            values = {sid:w+scale*estimates[sid].error(counts[sid]) for sid,w in weights.items()}
            add(best_list(choices,left,values))
        for pack in trigger_sets(shop,fixed,choices,metadata,left,weights):
            add(pack)
        for pack in recovery_packages(shop,fixed,choices,metadata,left,weights):
            add(pack)
        for ids in coverage.proposals(fill,weights,max(1,cap//3)):
            add(ids)
        for _ in range(3*cap):
            if len(candidates)>=.72*cap:
                break
            add(fill([],lambda i:(weights[i]+rng.gauss(0,.035+estimates[i].error(counts[i])))/max(1,prices[i])))
    if not candidates:
        raise ValueError('No legal time trial builds.')
    stage('Racing complete builds')
    def heat(keys,n):
        totals = dict.fromkeys(keys,0.)
        for start in range(0,n,CHUNK):
            seeds = trials.draws(min(CHUNK,n-start))
            for ids in keys:
                totals[ids]+=sum(x[0] for x in trials.race(candidates[ids],seeds))
        return sorted(keys,key=lambda ids:(totals[ids],sum(prices[i] for i in ids)))

    # Take top contenders into a second, independent elimination heat
    # alongside model proposals. The final reporting seeds stay untouched.
    order = heat(list(candidates),max(3,min(256,int(.15*budget/len(candidates)))))
    cut = max(3,len(order)//4)
    survivors = order[:cut]
    predictions = 0
    before = len(candidates)
    if not exhaustive:
        predictions,extra = design.exchange(order[:4],by_id,left,model,weights,set(candidates),min(300000,4*budget))
        for ids in extra:
            if len(candidates)>=cap:
                break
            old = len(candidates)
            add(ids)
            if len(candidates)>old:
                survivors.append(tuple(sorted(ids)))
    if len(survivors)>1:
        survivors = heat(survivors,max(3,min(512,int(.14*budget/len(survivors)))))
    result = []
    for ids in survivors[:3]:
        full = list(locked)+list(ids)
        result.append(('Build '+str(len(result)+1),full,sum(c['price'] for c in shop['choices'] if c['id'] in full),candidates[ids]))
    scores = {sid:dict(score=d.avg,se=d.error(counts[sid]),pairs=counts[sid],activated=active[sid],
                       evolvedPairs=evolved[sid],pairedBuilds=len(model.rows[sid]),builds=len(candidates),
                       tournamentBuilds=sum(sid in key for key in candidates),contexts=len(contexts))
              for sid,d in estimates.items()}
    report.update(limit=cap,pilotPairs=pilot.total-pilot.missing(),proposed=len(candidates)-before,
                  exhaustive=exhaustive,screened=len(candidates),skills=len(scores),feasiblePairs=coverage.total,
                  pairs=coverage.total-coverage.missing(),training=trials.done,model='interaction' if model.links else 'additive',
                  gain=model.gain,predictions=predictions)
    return result,scores


class PaceTarget:
    """Compare upside on the same draws without assuming a rival win time.

    Set one time for all finalists from a separate prefix. Count each pair's
    exclusive hits on the remaining draws. Never feed these into selection.
    """
    prefix = 128  # At most one CHUNK, independent of the requested race budget.

    def __init__(self):
        self.target = None
        self.hits = Counter()
        self.both = Counter()
        self.n = 0

    def add(self,batch):
        offset = 0
        if self.target is None:
            if len(batch[0])<self.prefix:
                raise ValueError('Incomplete pace target sample.')
            offset = self.prefix
            times = sorted(round(t*1000) for runs in batch for t,_,_ in runs[:offset])
            self.target = times[(len(times)-1)//4]
        for runs in zip(*batch,strict=True):
            if offset:
                offset -= 1
                continue
            self.n += 1
            hit = [i for i,(t,_,_) in enumerate(runs) if round(t*1000)<=self.target]
            self.hits.update(hit)
            self.both.update(combinations(hit,2))

    def compare(self,i,j):
        shared = self.both[min(i,j),max(i,j)]
        return dict(ms=self.target,n=self.n,both=shared,only=self.hits[i]-shared,other=self.hits[j]-shared)


def evaluate(trials,shop,career,metadata,params,variants,scores,stage):
    """Validate on unseen, matched draws. Keep only streaming paired moments."""
    search = None
    if params.get('kind')=='custom':
        search = custom.Search(trials,shop,career,metadata,params)
    if params['optimize']:
        if search:
            finalists,scores = search.shortlist(stage)
        else:
            finalists,scores = shortlist(trials,shop,career,metadata,params,stage)
        # Search on the current skill forms. Do not duplicate the same runner
        # just because the player already selected a recommended checkout.
        variants = finalists+[v for v in variants if v[0]=='Your plan' and v[1] and
                              not any(v[3]==a[3] for a in finalists)]
        report = params['search']
    else:
        variants = [v for v in variants if v[0]!='Keep SP']
    if not variants:
        raise ValueError('Choose skills to compare.')
    count = len(variants)
    stress = params['stress']
    seats = count*(2 if stress else 1)
    # Reuse a subset of the independent validation draws for every deletion.
    # These checks explain the final list and never influence the winner.
    controls = []
    audit = 0
    if search and params['optimize']:
        controls = list(evidence.comparisons(variants,shop,career,metadata,params.get('searchGold')))
        if controls:
            remaining = params['budget']-trials.done
            audit = min(CHUNK,int(.31*remaining/len(controls)),remaining//(seats+len(controls)))
            if audit<16:
                audit = 0
            report['explanation'] = audit*len(controls)
    n = (params['budget']-trials.done-audit*len(controls))//seats if params['optimize'] else params['n']
    if n<2:
        raise ValueError('Too few trial runs for comparison.')
    total = trials.done+n*seats+audit*len(controls)
    stage('Checking HP and finish times' if stress else 'Confirming finish times',total)
    times,empty,baseline,normal = [[0.]*count for _ in range(4)]
    activations = [Counter() for _ in variants]
    timings = [Counter() for _ in variants]
    finish_hp = [Counter() for _ in variants]
    finish_ms = [Counter() for _ in variants]
    panels = [[0.]*count for _ in range(2)]
    # Use one schedule for finalists and every control that reuses those
    # draws. A removal can restore a lower tier or change another evolution.
    compared = [v[3] for v in variants]
    if search:
        compared = matched(compared+([c[3] for c in controls] if audit else []))
    proof = []
    # Reuse the selected build's validation draws for all mid-race heals
    # in the shop. Buffer aggregate counts only, even at large budgets.
    amounts = {form.get('earlyHeal') for s in (scores or {}).values()
               for form in (s.get('forms') or {'base':s}).values()} if search else set()
    cover = [RecoveryPanel(amounts) for _ in variants]
    stamina = [Health() for _ in variants]
    untreated = [Health() for _ in variants]
    gaps = {(i,j):Difference() for i,j in combinations(range(count),2)}
    faster = [[0]*count for _ in range(count)] if search else None
    pace = PaceTarget() if search and count>=2 and n>=PaceTarget.prefix+256 else None
    for start in range(0,n,CHUNK):
        seeds = trials.draws(min(CHUNK,n-start))
        batch = []
        for i,focal in enumerate(compared[:count]):
            rows = trials.race(focal,seeds)
            batch.append(rows)
            finish_hp[i].update(getattr(rows,'finish_hp',()))
            if search:
                stamina[i].add(rows)
                cover[i].add(rows)
            if stress:
                control = trials.race(focal,seeds,0)
                if search:
                    untreated[i].add(control)
                for seconds,tired,_ in control:
                    baseline[i]+=seconds
                    normal[i]+=tired
            for k,(seconds,tired,events) in enumerate(rows):
                times[i]+=seconds
                finish_ms[i][round(seconds*1000)]+=1
                panels[int(start+k>=n//2)][i]-=seconds
                empty[i]+=tired
                activations[i].update(events.keys())
                timings[i].update(events)
        if pace:
            pace.add(batch)
        if audit and start==0:
            proof = [seeds[:audit],[r[:audit] for r in batch]]
        for (i,j),diff in gaps.items():
            for k,(one,two) in enumerate(zip(batch[i],batch[j])):
                delta = one[0]-two[0]
                diff.add(delta,start+k+1)
                if faster is not None:
                    faster[i][j] += delta<=-.01+1e-8
                    faster[j][i] += delta>=.01-1e-8
    leader = min(range(count),key=lambda i:(times[i],variants[i][2]))
    z = NormalDist().inv_cdf(1-.025/max(1,len(gaps)))
    rows = []
    for i,(label,ids,cost,focal) in enumerate(variants):
        row = dict(label=label,ids=ids,cost=cost,samples=n,value=-times[i]/n,finishTime=times[i]/n,
                   empty=int(empty[i]),matchups=[],lineup=[strategy(focal)],
                   evolved=[s['id'] for s in focal['uma']['skills'] if str(s['id']) in career['evolutions']],
                   activations={str(k):v for k,v in activations[i].items()},
                   triggerTime={str(k):t/activations[i][k] for k,t in timings[i].items()})
        if search:
            if stamina[i].n == n:
                row['health'] = stamina[i].result(n)
        if stress:
            row.update(normalTime=baseline[i]/n,normalEmpty=int(normal[i]))
            if untreated[i].n == n:
                row['normalHealth'] = untreated[i].result(n)
        if i!=leader:
            pair = gaps[tuple(sorted((i,leader)))]
            row['gap'] = dict(leader=variants[leader][0],delta=(times[i]-times[leader])/n,margin=z*pair.error(n))
        rows.append(row)
    if n>=100 or search:
        finish_profiles(rows,finish_ms,n)
        hp_profiles(rows,finish_hp,n)
    if params['optimize']:
        builds = [i for i,v in enumerate(variants) if v[0].startswith('Build ')]
        report.update(validation=seats*n,perBuild=n,agreement=design.panel_winners([[p[i] for i in builds] for p in panels]))
        if builds and params.get('kind')!='custom' and params.get('course') and getattr(trials,'refs',None) is not None:
            top = min(builds,key=lambda i:(times[i],variants[i][2]))
            track = trials.refs.course_data[str(params['course']['courseId'])]
            swap = traffic_swap(shop,rows[top],scores,metadata,params,track,planner(shop,career,metadata).checkout)
            if swap:
                rows[top]['traffic'] = swap
    if search:
        # Stream these counters while validating. All pairs get the same
        # simultaneous interval used for the gap to the fastest average.
        for (i,j),pair in gaps.items():
            for a,b,delta in ((i,j,pair.avg),(j,i,-pair.avg)):
                rows[a].setdefault('soloAgainst',{})[rows[b]['label']] = dict(
                    faster=faster[a][b],slower=faster[b][a],delta=delta,margin=z*pair.error(n))
                if pace:
                    rows[a]['soloAgainst'][rows[b]['label']]['pace'] = pace.compare(a,b)
        search.confirm(rows,variants)
        for row,(_,_,_,runner),panel in zip(rows,variants,cover,strict=True):
            row['advice'] = evidence.details(search,row,runner,scores)
            if result := panel.result(n):
                row['advice']['recovery'] = result
        if audit:
            stage('Checking why each purchase helps',total)
            for (j,i,form,_,changed,restored),changed_runner in zip(controls,compared[count:],strict=True):
                suggestion = rows[j]['advice']
                values = trials.race(changed_runner,proof[0])
                item = evidence.difference(i,form,changed,restored,proof[1][j],values,suggestion['links'],
                                           search,variants[j][3],changed_runner)
                search.explain_removal(variants[j],item,proof[1][j],values,changed_runner)
                suggestion.setdefault('checks',{})[str(i)] = item
                suggestion['checked'] = audit
                suggestion['empty'] = sum(t[1] for t in proof[1][j])
    if trials.done!=total:
        raise ValueError('Incomplete time trials.')
    return rows,scores
