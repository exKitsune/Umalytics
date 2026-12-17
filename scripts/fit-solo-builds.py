"""Fit a small ridge regression on *within-runner* differences between builds.

Any absolute track/stats/skill inventory advantage cancels. Reproduce staged
choices and coefficients with the private archive described in the guide.
"""
import argparse
from hashlib import sha256
from itertools import product
from collections import Counter, defaultdict
from dataclasses import dataclass
import importlib.util
from pathlib import Path
import json

import numpy as np

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('training', HERE/'retrain-advisor.py')
training = importlib.util.module_from_spec(spec)
spec.loader.exec_module(training)
read = training.read
artifacts = training.script('solo-artifacts')
from advisor_solo_context import SoloContext
from advisor_solo_endurance import scenarios
from advisor_solo_pack import Pack
from advisor_solo_links import effects as linked_effects
from advisor_solo_value import (skill_terms, build_terms, conditions, estimate, averaged,
                                adjusted, priorities)


def projections(ctx, observations, pack):
    """Re-score frozen paired measurements using the same models as a new search.

    Never re-select the measured candidates. The paid inventories and their
    paired field outcomes are independent of this second stage.
    """
    groups = defaultdict(list)
    modes = defaultdict(Counter)
    for i,form,inventory,obs in observations:
        if inventory.count(form)!=1:
            raise ValueError('Mismatched purchase inventory.')
        reading = estimate(ctx,form,inventory,obs)
        groups[i].append(adjusted(ctx,pack,form,reading))
        modes[i].update([form])
    stats = {i:averaged(items) for i,items in groups.items()}
    forms = {i:m.most_common(1)[0][0] for i,m in modes.items()}
    choices = {i:dict(group=ctx.metadata[str(i)]['groupId'],forms=[i]) for i in forms}
    weights = priorities(ctx,choices,forms,stats,set())
    return forms,stats,weights


def extend(runs,results,pressure,folder,case,digest):
    """Join close substitute purchases on the exact same opponents and seeds."""
    paths = [folder/'contrast'/name/f'{case}.json' for name in ('outcomes','packs')]
    for path in paths:
        digest.update(sha256(json.dumps(read(path),sort_keys=True,separators=(',',':')).encode()).digest())
    mixed,extra = map(read,paths)
    if any(src['engine']!=pressure['engine'] or src['seal']!=pressure['seal'] or src['case']!=case
           for src in (mixed,extra)):
        raise ValueError('Missing or unpaired contrast metadata.')
    selected = mixed['selected']
    joined = runs['selected']+selected[1:]
    if (len(selected)!=13 or selected[0]!=runs['selected'][0] or len(set(joined))!=len(joined)
            or any(i<0 or i>=len(runs['rows']) for i in joined)):
        raise ValueError(f'Unpaired purchases for {case}.')
    for panel,new in [(results,mixed),*((pressure[k],extra[k]) for k in ('front','late'))]:
        if panel['count']!=new['count'] or new['selected']!=selected:
            raise ValueError('Mismatched contrast count or order.')
        keys = ('outcomes','slow','fast') if panel is results else ('outcomes','slow','fast','active')
        for name in keys:
            if new[name][0]!=panel[name][0] or len(new[name])!=len(selected):
                raise ValueError(f'Unmatched {name} control in {case}.')
            panel[name].extend(new[name][1:])
    runs['selected'] = joined


def measurements(folder,case,seal,source,selected,settings,digest):
    """Only attach readings replayed from the same checkout, course and seed schedule."""
    doc = read(folder/'sections'/f'{case}.json')
    required = dict(case=case,seal=seal,source=source,selected=selected,course=settings,n=128)
    if (any(doc.get(k)!=v for k,v in required.items()) or len(doc['samples'])!=len(selected)
            or any(len(s.get('times',[]))!=4 or len(s.get('width',[]))!=5 for s in doc['samples'])):
        raise ValueError(f'Unpaired solo readings for {case}.')
    digest.update(sha256(json.dumps(doc,sort_keys=True,separators=(',',':')).encode()).digest())
    return doc['samples']


def samples(root, folder, plan, *, alternate=False, contrasts=False, sections=False, swaps=None):
    digest = sha256()
    events = sorted(map(int,plan['corpora']))
    if len(events)<2 or set(events).intersection(plan['withheld']):
        raise ValueError('Expected independent training events.')
    banned = {training.sample.settings(e)['courseId'] for e in events+plan['withheld']}
    for event in events:
        manifest = training.verify_event(root,event,plan['corpora'][str(event)])
        source = root/'datasets'/f'cm{event}'
        catalog = read(source/'truth.json')
        tracks = read(source/'courses.json')
        for case in training.cases(event,manifest['aces']):
            probe = read(root/'probes'/f'{case}.json')
            paths = [folder/source/f'{case}.json' for source in ('development','outcomes','packs')]
            for path in paths:
                # The legacy worker returns events chronologically, the
                # compact packet in inventory order. Seal the measurements,
                # independent of object key order and platform newlines.
                digest.update(sha256(json.dumps(read(path),sort_keys=True,separators=(',',':')).encode()).digest())
            runs,results,pressure = map(read,paths)
            if pressure['case']!=case or pressure['seal']!=plan['corpora'][str(event)]:
                raise ValueError('Mismatched pressure data.')
            panels = [pressure[k] for k in ('front','late')]
            if any(panel['count']!=256 or panel['selected']!=runs['selected'] for panel in panels):
                raise ValueError('Mismatched pressure checkouts.')
            if (runs['case']!=case or results['case']!=case or results['selected']!=runs['selected']
                    or len(set(runs['selected']))!=len(runs['selected']) or results['count']!=352):
                raise ValueError(f'Inconsistent training builds for {case}.')
            if sections:
                source_key = sha256(json.dumps(runs,sort_keys=True,separators=(',',':')).encode()).hexdigest()
            if contrasts:
                extend(runs,results,pressure,folder,case,digest)
            settings,runner = probe['course'],probe['runner']
            if alternate:
                settings = runs['course']
                if (settings['courseId'] in banned or
                        any(r['course']!=settings or r['seal']!=plan['corpora'][str(event)] or
                            r['engine']!=pressure['engine'] for r in (runs,results,pressure))):
                    raise ValueError('Alternate panel mismatch.')
            elif any('course' in r for r in (runs,results,pressure)):
                raise ValueError('Expected the original historical panels.')
            health = measurements(folder,case,pressure['seal'],source_key,runs['selected'],settings,digest) if sections else None
            ctx = SoloContext(catalog,tracks[str(settings['courseId'])],settings,runner)
            ctx.apply_course(5)
            if swaps:
                path = swaps/('away' if alternate else 'core')/f'{case}.json'
                extra = read(path)
                worker = read(folder/'sections'/f'{case}.json')['engine']
                required = dict(tag=path.parent.name,course=settings,case=case,seal=pressure['seal'],
                                seed=86130570+case+1200*alternate,seedSolo=67351843+case+1100*alternate,
                                solo=40*128,n=384,engine=pressure['engine'],soloEngine=worker,source=source_key)
                if any(extra.get(k)!=v for k,v in required.items()):
                    raise ValueError(f'Mismatched exchange measurements for {case}.')
                digest.update(sha256(json.dumps(extra,sort_keys=True,separators=(',',':')).encode()).digest())
                runs['swaps'] = extra
            yield event,case,ctx,runner,runs,results,panels,health
    print('Build measurements SHA-256',digest.hexdigest())


@dataclass
class Panel:
    event: int
    alternate: bool
    swaps: bool
    blocks: list
    names: list
    scales: np.ndarray
    values: np.ndarray
    outputs: np.ndarray
    case: int
    context: dict
    anchors: tuple = ()

    def project(self,coef):
        # Keep the training set compact. Expand context interactions only
        # for the current normal equation block or project the weights first.
        matrix = coef.reshape(-1,len(self.names))
        return self.values@(self.scales[:len(matrix)]@matrix)


def exchanges(case,extra):
    rows = extra['rows']
    if len(rows)!=40 or len({tuple(sorted(r['ids'])) for r in rows})!=40:
        raise ValueError(f'Expected 40 distinct exchange builds for {case}.')
    for j,r in enumerate(rows):
        ref = r['swap']
        if ref is not None and (not 0<=ref<j or rows[ref]['swap'] is not None):
            raise ValueError(f'Missing exchange control in {case}.')
        if (len(r['split'])!=5 or len(r['width'])!=5 or r['split'][-1]!=r['metrics']['mean']
                or not np.all(np.diff(r['split'])>0) or not np.all(np.asarray(r['width'])>=0)):
            raise ValueError(f'Unexpected checkpoint measurements in {case}.')
    y = np.asarray(extra['outcomes'])
    fixed,rotating = map(np.asarray,(extra['fixed'],extra['rotating']))
    if (y.shape!=(40,9) or fixed.shape!=(40,7) or rotating.shape!=(40,7)
            or not np.allclose((fixed+rotating)/2,y[:,:7],rtol=0,atol=1e-10)):
        raise ValueError(f'Unpaired field observations for {case}.')
    return y[None]


def examples(root, folder, plan, *, alternate=False, contrasts=False, sections=False, swaps=None):
    aptitudes = read(HERE.parent/'src/data/grandmasters.json')['localCatalog']['aptitudes']
    inputs = samples(root,folder,plan,alternate=alternate,contrasts=contrasts,sections=sections,swaps=swaps)
    for event,case,ctx,runner,runs,results,panels,health in inputs:
        owned = [runner['uma']['skills'][0]['id']]
        pack = Pack(ctx,aptitudes,'mixed')
        forms,stats,weights = projections(ctx,runs['observations'],pack)
        scales = conditions(ctx,owned)
        for i in owned:
            ctx.describe(i)
        terms = {i:skill_terms(ctx,forms[i],s) if s.chance else {} for i,s in stats.items()}

        def vector(row,metrics):
            ids = row['ids']
            inventory = owned+[forms[i] for i in ids]
            if len(set(ids))!=len(ids) or sorted(row['inv'])!=sorted(inventory):
                raise ValueError(f'Incorrect checkout for {case}.')
            active = {forms[i]:stats[i].chance for i in ids}
            active.update({i:pack.infer(i,metrics['active'].get(i,0.)) for i in owned})
            totals = {name:sum(model[i] for i in ids) for name,model in weights.items()}
            vec = build_terms(ctx,inventory,active,[terms[i] for i in ids],metrics,totals)
            vec.update(linked_effects(ctx,inventory,metrics['active'],pack.mix))
            return vec

        def panel(vectors,y,extra=False):
            names = list(vectors[0])
            x = np.asarray([[row[name] for name in names] for row in vectors])
            if y.shape!=(1 if extra else 3,len(x),9) or not np.isfinite(x).all() or not np.isfinite(y).all():
                raise ValueError(f'Incorrect training features or labels for {case}.')
            anchors = tuple(r['swap'] for r in runs['swaps']['rows']) if extra else ()
            return Panel(event,alternate,extra,list(scales),names,np.array(list(scales.values())),x,y,
                         case,scenarios(ctx),anchors)

        vectors = []
        for index,j in enumerate(runs['selected']):
            r = runs['rows'][j]
            metrics = dict(r,active={int(i):v/128 for i,v in r['active'].items()},
                           when={int(i):t/r['active'][i]/r['mean'] for i,t in r['when'].items()})
            if health is not None:
                metrics['health'] = health[index]
            vectors.append(vector(r,metrics))
        y = np.array([np.column_stack([p['outcomes'],p['fast'],p['slow']]) for p in [results,*panels]])
        yield panel(vectors,y)
        if swaps:
            y = exchanges(case,runs['swaps'])
            vectors = []
            for row in runs['swaps']['rows']:
                metrics = row['metrics'].copy()
                for field in ('active','when'):
                    metrics[field] = {int(i):x for i,x in metrics[field].items()}
                metrics['health'] = dict(metrics['health'],times=row['split'][:4],width=row['width'])
                vectors.append(vector(row,metrics))
            yield panel(vectors,y,True)


def constrained_fit(gram,rhs,names):
    """Constrain four global terms without imposing bounds on other terms.

    Partial out the unconstrained coefficients once. The remaining four
    dimensional convex box problem has just 3**4 possible faces including
    the interior. This avoids an iterative optimizer and a tolerance choice.
    """
    limits = dict(mean=(.08,1.),fast=(.018,.5),slow=(.02,.5),empty=(-.5,-.01))
    indices = [names.index(key) for key in limits]
    # Context-specific timing slopes could reverse the sign outside the
    # training range, so keep only the global slope on these measurements.
    rest = [i for i in range(len(rhs)) if i%len(names) not in indices]
    cross = gram[np.ix_(rest,indices)]
    pooled = np.linalg.solve(gram[np.ix_(rest,rest)],np.column_stack([cross,rhs[rest]]))
    count = len(indices)
    matrix = gram[np.ix_(indices,indices)]-cross.T@pooled[:,:count]
    linear = rhs[indices]-cross.T@pooled[:,count]
    low,high = np.array(list(limits.values())).T
    best = float('inf')
    for where in product((-1,0,1),repeat=count):
        free = np.array(where)==0
        value = np.choose(np.array(where)+1,[low,0.,high])
        if free.any():
            value[free] = np.linalg.solve(matrix[np.ix_(free,free)],(linear-matrix@value)[free])
        if (value<low).any() or (value>high).any():
            continue
        cost = (.5*(matrix@value)-linear)@value
        if cost<best:
            best,slopes = cost,value
    answer = np.zeros_like(rhs)
    answer[indices] = slopes
    answer[rest] = pooled[:,count]-pooled[:,:count]@slopes
    return answer


def target(outputs):
    rate,team,place,time = outputs.T[:4]
    def normalized(p,floor):
        return p/max(floor,np.sqrt(p.mean()*(1-p.mean())))
    return (.78*normalized(rate,.13)+.05*normalized(team,.19)
            -.17*(.23*.08*place+.77*time))


def risk_target(panel,mode):
    """Tail labels are means over complete runs, not individual best seeds."""
    _,_,_,mean,empty,_,_,fast,slow = panel.T
    if mode=='reliable':
        return -.68*slow-.32*mean-.55*empty
    if mode=='upside':
        return -fast
    raise ValueError('Unknown priority.')


def labels(sample,mode):
    """Start with the measured field, then add front-heavy and late-heavy packs.

    The exchange panel already alternates between two teammate policies.
    Give each shop the same total weight, independent of the number of
    checkouts. Keep a floor on adverse examples even near the optimum.
    """
    def goal(row):
        if mode=='odds':
            p = .004+.992*row[:,0]
            return .25*np.log(p/(1-p))
        return target(row)
    profiles = sample.outputs
    mix = (1.,) if sample.swaps else (.62,.19,.19)
    center = sum(p*goal(y) for p,y in zip(mix,profiles,strict=True))
    if mode=='shape':
        score = .5*(target(profiles[1])-target(profiles[2]))
        weights = np.exp(np.clip((center-center.max())*8,-3,0))
    else:
        score = center
        weights = np.exp(np.clip((center-center.max())*12,-4,0))
        if mode in ('upside','reliable'):
            score = sum(p*risk_target(y,mode) for p,y in zip(mix,profiles,strict=True))
            weights = .8*weights/weights.mean()+.2
    return score,24*weights/weights.sum()


def moments(data,mode,width,transfer,swaps):
    """Accumulate one centered normal equation per event.

    Eliminate each shop's intercept before pooling. This prevents the
    model from learning that a particular runner or course is faster.
    Reuse the same matrices for all held-event fits.
    """
    regular = mode in ('standard','odds')
    ratio = .25 if regular else .5
    exchange = .35 if swaps and regular else 0.
    by_event = defaultdict(list)
    for panel in data:
        if panel.swaps and not exchange:
            continue
        by_event[panel.event].append(panel)
    for event,panels in by_event.items():
        size = width*len(panels[0].names)+1
        gram = np.zeros((size,size))
        for pos in range(0,len(panels),64):
            chunk = panels[pos:pos+64]
            design = np.empty((sum(len(r.values) for r in chunk),size))
            j = 0
            for panel in chunk:
                y,w = labels(panel,mode)
                if transfer:
                    w *= 2*(ratio if panel.alternate else 1)/(1+ratio)
                w *= (exchange if panel.swaps else 1)/(1+exchange)
                block = design[j:j+len(y)]
                block[:,-1] = y
                np.multiply(panel.values[:,None,:],panel.scales[None,:width,None],
                            out=block[:,:-1].reshape(len(y),width,-1))
                block -= np.average(block,axis=0,weights=w)
                block *= np.sqrt(w)[:,None]
                j += len(y)
            gram += design.T@design
        yield event,gram


def solve(matrix,names,mode):
    n = len(matrix)-1
    prior = np.zeros(n)
    anchor = dict(mean=.52,fast=.13,total_speed=.15,total_package=.17,total_adjust=.6)
    if mode=='reliable':
        anchor = dict(mean=.45,slow=.22,total_adjust=.6,empty=-.38)
    elif mode=='upside':
        anchor = dict(mean=.15,fast=.35,total_adjust=.6)
    for name,value in anchor.items():
        prior[names.index(name)] = value
    penalty = np.full(n,1. if mode=='shape' else .35 if mode in ('reliable','upside') else .17)
    penalty[len(names):] *= 3
    gram = matrix[:-1,:-1]+np.diag(penalty)
    rhs = matrix[:-1,-1]
    if mode!='shape':
        return constrained_fit(gram,rhs+penalty*prior,names)
    # Shape changes are relative. Partial out common timing slopes,
    # then discard them so no pressure setting can reverse their signs.
    coef = np.linalg.solve(gram,rhs)
    for key in ('mean','slow','fast','empty'):
        coef[names.index(key)::len(names)] = 0.
    return coef


def calibrate(data,mode,width,args):
    names = data[0].names
    parts = dict(moments(data,mode,width,args.transfer,args.swaps))
    total = sum(parts.values())
    full = solve(total,names,mode)
    held = {}
    if args.validate and mode!='shape':
        held = {e:solve(total-v,names,mode) for e,v in parts.items()}
    return full,held


def validate(data,mode,held):
    # Only the final regression holds out each event here. Use fresh
    # runners and unseen events to evaluate the complete search.
    parts = defaultdict(list)
    margins = defaultdict(list)
    for r in data:
        if r.swaps and mode!='balanced':
            continue
        y = r.outputs
        panel = y[0] if r.swaps else .62*y[0]+.19*(y[1]+y[2])
        estimate = r.project(held[r.event])
        if r.swaps:
            for j,k in enumerate(r.anchors):
                if k is None:
                    continue
                delta = estimate[j]-estimate[k]
                gap = abs(delta)
                band = 'close' if gap<.03 else 'slight' if gap<.06 else 'favored'
                agreement = (1+np.sign(delta*(panel[j,0]-panel[k,0])))/2
                margins[band].append((r.event,agreement))
        take = [r.values[:,r.names.index('mean')].argmax(),estimate.argmax()]
        result = np.column_stack([y[0,:,0],panel[:,[0,1,4,7,8]]])[take]
        key = ('transfer' if r.alternate else 'historical')+(' exchanges' if r.swaps else '')
        parts[key].append(result)
    for kind,rows in parts.items():
        print(mode,kind,'clock vs model (WR, mixed WR/team/exhausted/fast/slow)',np.mean(rows,axis=0).round(6))

    # Same thresholds as advisor_solo_search.verdict. These are aggregate
    # direction checks against noisy paired wins, not odds for any runner.
    for band,changes in margins.items():
        event,agreement = np.array(changes).T
        by_event = [agreement[event==e].mean() for e in set(event)]
        print('Exchange direction',band,len(agreement),'ties half',round(agreement.mean(),6),
              'event range',round(min(by_event),6),round(max(by_event),6))


def population(data,path,coef,plan):
    """Correct stamina tradeoffs against a range of rival power levels.

    Project out the frozen historical score. Only fit its residual, using
    relative outcomes for the same shop on the same course, with the same
    opponents and draws for all builds. Equal weight for each population
    prevents an era's prevalence from setting the default exhaustion cost.
    """
    from advisor_solo_value import DRIVER
    # Reproduce the in-app scorer exactly, including its export precision.
    coef = np.round(coef,8)
    study = training.script('sample-solo-competition')
    _,manifest = study.manifest(plan,path)
    if read(path/'competition/manifest.json')!=manifest:
        raise ValueError('Unexpected rival population in stamina training.')
    stamp = study.strength.roster.digest(manifest)
    names = [k for k in data[0].names if k.startswith('reserve_') or DRIVER.get(k)=='stamina']
    indices = [data[0].names.index(k) for k in names]
    gram = 5*np.eye(len(names))
    rhs = np.zeros(len(names))
    for panel in data:
        if not panel.swaps:
            continue
        file = Path('away' if panel.alternate else 'core')/f'{panel.case}.json'
        row = read(path/'competition'/file)
        raw = read(path/'switches'/file)
        y = study.validate(row,raw,int(panel.alternate),stamp)
        score = panel.project(coef)[row['keep']]
        w = np.exp(np.clip((score-score.max())*8,-3.,0.))
        w /= w.mean()
        p = .004+.992*y[:,:,0]
        goal = (.60*.25*np.log(p/(1-p))+.40*np.asarray([target(a) for a in y])).mean(0)-score
        v = panel.values[row['keep']][:,indices]
        v -= np.average(v,axis=0,weights=w)
        goal -= np.average(goal,weights=w)
        gram += v.T@(v*w[:,None])
        rhs += v.T@(goal*w)
    # Partial correction. Synthetic populations cannot reproduce every pack.
    values = .5*np.linalg.solve(gram,rhs)
    text = "    'population': {\n"
    text += ''.join(f"        {k!r}: {value:.8f},\n" for k,value in zip(names,values) if value)
    return text+'    },\n'


def tactics(data,path,coef,plan):
    """Measure within-shop changes as more debuffers enter the same contest.

    At every role count each checkout shares all draws and opponents. First
    difference across counts, then center within the shop. Never learn the
    absolute advantage of a strategy or reverse a measured time coefficient.
    """
    study = training.script('sample-solo-endurance')
    allowed = set('heal unseen healing hp spare_hp heal_speed late_health sustain missing chance backup heals spare '
                  'shape early_heal shields big_heal uncertain_heal extra_heal headroom spare_strength spare_gold '
                  'cover green_hp chain_risk'.split())
    names = [name for name in data[0].names if name in allowed or name.startswith('reserve_')]
    fields = list(data[0].context)
    indexes = [data[0].names.index(name) for name in names]
    n = len(fields)*len(names)
    gram = 10*np.eye(n)
    rhs = np.zeros(n)
    # Equal mass per shop. Downweight poor purchases but keep the
    # alternatives, including those outside the winner's neighborhood.
    prior = {}
    counts = Counter()
    for panel in data:
        if not panel.swaps:
            continue
        prefix = 'away' if panel.alternate else 'core'
        filename = f'{panel.case}.json'
        row = read(path/'resilience'/prefix/filename)
        raw = read(path/'switches'/prefix/filename)
        y = study.validate(row,raw,int(panel.alternate))
        groups = row['counts']
        if prior.setdefault(panel.event,groups)!=groups:
            raise ValueError('Unexpected change in training opponent distribution.')
        counts[panel.event] += 1
        selected = row['keep']
        score = panel.project(coef)[selected]
        w = np.exp(np.clip((score-score.max())*9,-3.,0.))
        w *= .5/w.mean()
        p = .004+.992*y[:,:,0]
        goal = .60*.25*np.log(p/(1-p))+.40*np.asarray([target(a) for a in y])
        slope = np.array([-.2,-.1,0.,.1,.2])@goal
        v = panel.values[selected][:,indexes]
        x = (v[:,None,:]*np.array([panel.context[k] for k in fields])[None,:,None]).reshape(len(v),n)
        x -= np.average(x,axis=0,weights=w)
        slope -= np.average(slope,weights=w)
        gram += x.T@(x*w[:,None])
        rhs += x.T@(slope*w)
    if sum(counts.values())*2!=len(data):
        raise ValueError('Use complete exchange panels for stamina training.')
    result = np.linalg.solve(gram,rhs).reshape(len(fields),-1)
    center = sum(2*counts[e]*(nums[1]+2*nums[2])/sum(nums) for e,nums in prior.items())/sum(counts.values())
    print('Stamina tradeoffs',sum(counts.values()),'shops',len(names),'terms',round(center,4),'mean rival debuffers')
    text = f"\nTACTICS = {{\n    'center': {center:.8f}, 'shrinkage': 0.85,\n"
    for name,values in zip(fields,result):
        text += f"    {name!r}: {{\n"
        text += ''.join(f"        {k!r}: {value:.8f},\n" for k,value in zip(names,values) if value)
        text += '    },\n'
    return text+population(data,path,coef,plan)+'}\n'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('folder',type=Path)
    parser.add_argument('--plan',type=Path,default=training.PLAN)
    parser.add_argument('--models',type=Path,help='Staged purchase, pressure and chain estimators.')
    parser.add_argument('--validate',action='store_true')
    parser.add_argument('--transfer',type=Path,help='Also fit paired purchases on alternate layouts.')
    parser.add_argument('--sections',action='store_true',help='Use paired solo checkpoint and stamina measurements.')
    parser.add_argument('--swaps',type=Path,help='Local exchange panels on the same historical and alternate shops.')
    parser.add_argument('--contrasts',action='store_true',help='Add matched substitute purchases on the historical courses.')
    dest = parser.add_mutually_exclusive_group(required=True)
    dest.add_argument('--check',action='store_true')
    dest.add_argument('--output',type=Path)
    args = parser.parse_args()
    if (not args.sections or not args.swaps or not args.transfer or not args.contrasts
            or args.swaps.resolve()!=(args.folder/'switches').resolve()):
        parser.error('Supply matching exchange, checkpoint, contrast and transfer panels for stamina training.')
    if args.models:
        artifacts.stage(args.models)
    plan = read(args.plan)
    data = list(examples(args.root,args.folder,plan,contrasts=args.contrasts,sections=args.sections,swaps=args.swaps))
    original = len(data)
    data.extend(examples(args.root,args.transfer,plan,alternate=True,sections=True,swaps=args.swaps))
    if len(data)!=2*original:
        raise ValueError('Expected pairs on original and alternate layouts.')
    blocks,names = data[0].blocks,data[0].names
    if any(p.blocks!=blocks or p.names!=names for p in data):
        raise ValueError('Inconsistent feature names.')
    model = '"""Relative build ordering. Generated by fit-solo-builds.py."""\n'
    for mode,label,width in [('balanced','BLOCKS',len(blocks)),('upside','UPSIDE',4),
                             ('reliable','RELIABLE',len(blocks)),('shape','SHAPE',4)]:
        if mode=='balanced':
            # Stabilized odds targets reward moves that turn long shots into
            # contenders. Keep a second estimate that also sees place and time.
            odds,folds = calibrate(data,'odds',width,args)
            base,cross = calibrate(data,'standard',width,args)
            coef = .60*odds+.40*base
            balanced = coef
            reference = {e:.60*folds[e]+.40*cross[e] for e in folds}
            held = reference
        else:
            coef,held = calibrate(data,mode,width,args)
            for e,v in held.items():
                score = reference[e].copy()
                score[:len(v)] += (.56 if mode=='upside' else .27)*v
                held[e] = score
        if held:
            validate(data,mode,held)
        model += f'\n{label} = {{\n'
        for key,weights in zip(blocks[:width],coef.reshape(width,len(names)),strict=True):
            model += f"    {key!r}: {{\n"
            model += ''.join(f"        {name!r}: {value:.8f},\n" for name,value in zip(names,weights) if value)
            model += '    },\n'
        model += '}\n'
    model += tactics(data,args.folder,balanced,plan)
    raw = model.encode('utf8')
    version = artifacts.version(raw,args.models or artifacts.DESKTOP)
    raw += f'\nVERSION = {version!r}\n'.encode('utf8')
    print(len(data),'panels',sum(len(x.values) for x in data),'builds',len(raw),'bytes',sha256(raw).hexdigest())
    if args.check:
        if raw!=(HERE.parent/'desktop/advisor_solo_rank.py').read_bytes().replace(b'\r\n',b'\n'):
            raise SystemExit('Refit differs from installed build weights.')
    else:
        args.output.write_bytes(raw)


if __name__=='__main__':
    main()
