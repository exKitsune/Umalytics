"""Offline reproduction of the CM23 search experiments. Requires the archived dataset."""
import argparse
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
from advisor_field import CONDITIONS
from advisor_opponents import OpponentStudy
from advisor_optimizer import optimize, metric
from advisor_plans import best_list, evolution_plan
from advisor_settings import configure
from career_shops import offered_tiers, fingerprint
from engine_skill_catalog import references
from service import Service


def refit(order, ledger, families, by_id, budget, seen, count, team):
    """Learn residuals on complete lists and rebuy under the SP constraint.

    Within-heat centering removes field difficulty. Fit all substitutions
    jointly to avoid crediting one endpoint for its expensive companions.
    Strong shrinkage keeps sparse tiers close to the paired omission prior.
    """
    if len(order)<8 or len(by_id)>128:
        return
    prior,local,attack,_ = families
    base = {i:.24*prior[i]+.51*local[i]+.25*attack[i] for i in by_id}
    # Each row already includes the average offset of returning anchors.
    n = len(order)
    weights = []
    target = []
    features = {i:[] for i in by_id}
    for j,ids in enumerate(order):
        solo,group,seconds,rank,draws = ledger[ids]
        weights.append(min(2.,draws/100))
        outcome = (.48*solo-.67*seconds-.058*rank)/draws
        if team:
            outcome += .32*group/draws
        target.append(outcome-sum(base[i] for i in ids))
        for i in ids:
            features[i].append(j)
    total = sum(weights)
    def center():
        mu = sum(v*w for v,w in zip(target,weights))/total
        for j in range(n):
            target[j] -= mu
    values = base.copy()
    for _ in range(7):
        center()
        for i,rows in features.items():
            if not rows:
                continue
            correction = (sum(target[j]*weights[j] for j in rows)-5*(values[i]-base[i]))/(5+sum(weights[j] for j in rows))
            values[i] += correction
            for j in rows:
                target[j] -= correction
    # Seek several distant combinations by changing the price of
    # retaining a skill that has already been selected by this model.
    choices = list(by_id.values())
    explored = set()
    used = dict.fromkeys(by_id,0.)
    for j in range(count*2):
        w = {i:val-used[i] for i,val in values.items()}
        ids = tuple(sorted(best_list(choices,budget,w)))
        if not ids:
            break
        for i in ids:
            used[i] += .003
        if ids not in seen and ids not in explored:
            yield ids
            explored.add(ids)
            if len(explored)==count:
                break


def premium(tournament,models,by_id,budget,seen,leaders):
    """Propose expensive alternatives to groups of cheap skills, regardless of their names."""
    prior,local,attack,_ = models
    anchor = leaders[0]
    # Give preference to useful upgrades absent from the current leaders.
    values = {i:.45*prior[i]+.35*local[i]+.20*attack[i] for i in by_id}
    held = {by_id[i]['group']:i for i in anchor}
    def marginal(i):
        c = by_id[i]
        prev = held.get(c['group'])
        gain = values[i]-values.get(prev,0)
        cost = c['price']-(by_id[prev]['price'] if prev else 0)
        exposure = sum(i in ids for ids in leaders[:6])
        return gain-.00012*cost-.004*exposure
    options = sorted((i for i,c in by_id.items() if c['gold'] and i not in anchor),
                     key=marginal,reverse=True)[:6]
    # Force a pair, then refill the remaining budget. Reward retained skills
    # so the original build remains a useful control for the trial.
    def purchases():
        used = set()
        adjusted = {i:v+.024*(i in anchor) for i,v in values.items()}
        pairs = [(a,b) for j,a in enumerate(options) for b in options[j+1:]
                 if by_id[a]['group']!=by_id[b]['group']]
        for a,b in sorted(pairs,key=lambda p:sum(map(marginal,p)),reverse=True):
            groups = {by_id[a]['group'],by_id[b]['group']}
            remaining = budget-by_id[a]['price']-by_id[b]['price']
            if remaining<0:
                continue
            rest = [c for c in by_id.values() if c['group'] not in groups]
            ids = tuple(sorted([a,b]+best_list(rest,remaining,adjusted)))
            if ids not in used and ids not in seen:
                used.add(ids)
                yield ids
                if len(used)==6:
                    return
    return 3,purchases()


def proposals(tournament,models,by_id,budget,seen,leaders):
    # Replace the third local anchor with up to six global proposals.
    history = tournament.history
    return 2,refit(list(history),history,models,by_id,budget,seen,6,tournament.team)


def blended(row):
    return row['team']+.7*(row['solo']-row['samples']*(.15*row['finishTime']+.03*row['mean']))


def table(name,method=None):
    with (ROOT/'docs'/f'advisor-{name}.csv').open(encoding='utf8',newline='') as f:
        return {int(r['Case']):r for r in csv.DictReader(f) if not method or r['Method']==method}


def make_shop(case,shop,focal,career,metadata,refs):
    unique = [s for s in focal['uma']['skills'] if 100000<=s['id']<200000]
    owned = [s['id'] for s in unique]
    original = {s['id'] for s in focal['uma']['skills']}
    evos = [career['evolutions'][v] for v in shop['Evolutions'].split()]
    paid = original|{v['gold'] for v in evos}
    ids = [int(i) for i in shop['Offers'].split()]
    hints = {(career['skills'][str(i)]['group'],r):0 for i in ids for r in (1,2)}
    tiers = {v['id']:v for v in offered_tiers(career,set(),hints,False,set(),set())}
    choices = [dict(tiers[i],evo=None,extra=i not in paid) for i in ids]
    bare = dict(focal,uma=dict(focal['uma'],skills=unique))
    shop = dict(practice=str(case),pending=True,budget=3200,fast=False,rank=5,choices=choices,
                owned=owned,focal=bare,counters=[],proven=[g for rule in evos for g in rule['groups']],
                progress=[],key=str(case))
    track = refs.course_data[str(CONDITIONS['courseId'])]
    return configure(shop,{},career,metadata,refs.skill_data,CONDITIONS,track)


def check(case,mode,shop,mates,train,runtime,refs,templates,master,expected):
    goal = 'solo' if mode in ('Runner','premium') else 'team'
    refine = {'variant':proposals,'premium':premium}.get(mode)
    p = dict(course=CONDITIONS,goal=goal,seed=137621+case,budget=40000,searchMode='thorough',
             field=train['meta']['digest'],mood=5,randomMood=False,role='ace',optimize=True,
             ids=[],allies=[None,None],event='cm23',stress=0)
    races = Races(runtime,refs,p,{},metric,lambda:None,templates)
    try:
        if races.can_observe:
            races.opponents = OpponentStudy(train,p,shop)
        _,panel,_,_ = optimize(races,shop,master['career'],master['skills'],p,train['teams'],mates,[],
                                lambda *args:None,collect=Comparison,
                                refine_proposals=refine,joint_search=False,align_final=False)
        rows = sorted((r for r in panel.finish() if r['label'].startswith('Build ')),
                      key=lambda r:(-r['value'],r['cost']))
        count = sum(races.counts.values())
    finally:
        races.close()
    leaders = {mode:rows[0]}
    if mode=='variant':
        leaders['blend'] = max(rows,key=blended)
    for method,row in leaders.items():
        runner,_ = evolution_plan(shop,row['ids'],master['career'],master['skills'])
        ids = ' '.join(str(s['id']) for s in runner['uma']['skills'] if s['id'] not in shop['owned'])
        if count!=40000 or ids!=expected[method][case]['Skill IDs']:
            raise ValueError(f'Case {case} {method} differs after {count} races. Got {ids}')
    print(case,mode,count,'races,',p['search']['screened'],'builds, purchases matched',flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path)
    parser.add_argument('--cases',type=int,nargs='+',default=[54],metavar='ID',choices=range(1,101))
    parser.add_argument('--methods',nargs='+',choices=('Runner','Team','variant','premium'),default=['Team','variant'])
    args = parser.parse_args()
    data = json.loads((args.source/'cache/pisces.json').read_bytes())
    digest = '4971a23d98b4788e0587a43624b754a26e4eac9ed854dd8d233cb73f14724992'
    if fingerprint(data['teams'])!=digest or data['meta']['digest']!=digest:
        raise SystemExit('Use the archived December 13 CM23 field.')
    shops = table('shops')
    expected = {g:table('cross-engine',g) for g in ('Runner','Team')}
    expected.update({g:table('experiments',g) for g in ('variant','blend','premium')})
    sources = {k:int(v['Source trio index']) for k,v in expected['Runner'].items()}
    original = {v for k,v in sources.items() if k<=30}
    available = [i for i in range(len(data['teams'])) if i not in original]
    held = set(random.Random(137713).sample(available,8192))
    if held.intersection(sources.values()):
        raise ValueError('A source team leaked into the evaluation field.')
    def training(exclude):
        use = [i for i in available if i not in held and i not in exclude]
        return dict(meta=data['meta'],teams=[data['teams'][i] for i in use],
                    records=[data['records'][i] for i in use] if data.get('records') else [])
    before,after = training(original),training(set(sources.values()))
    with tempfile.TemporaryDirectory(prefix='advisor-refit-') as folder:
        for name in ('data','engine-skill-catalogs'):
            if (args.source/name).is_dir():
                shutil.copytree(args.source/name,Path(folder)/name)
        app = Service(Path(folder),no_proxy=True)
        try:
            _,runtime = app.sandbox.installed()
            refs = references(runtime)
            master = app.game_race_data.read()
            templates = Templates(refs,compact_only=True).load(data['teams'],CONDITIONS)
            for case in args.cases:
                trio = data['teams'][sources[case]]
                slot = int(expected['Runner'][case]['Source runner index'])
                shop = make_shop(case,shops[case],trio[slot],master['career'],master['skills'],refs)
                for mode in args.methods:
                    if mode=='premium' and case not in expected[mode]:
                        parser.error('The gold-pair experiment covers Pace Chasers only.')
                    train = before if case<=30 and mode in ('Runner','Team') else after
                    check(case,mode,shop,trio[:slot]+trio[slot+1:],train,runtime,refs,templates,master,expected)
        finally:
            app.shutdown(False)


if __name__=='__main__':
    main()
