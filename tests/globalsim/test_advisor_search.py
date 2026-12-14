"""Exact purchase spaces, coverage, model safety and search schedules."""
import itertools
import json
from pathlib import Path
import random
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'desktop'))
import advisor_search as search
from advisor_optimizer import optimize
from globalsim_bridge.skill_catalog import GRANDMASTERS_SOURCE


def offer(sid,price=1,group=None):
    return dict(id=sid,price=price,group=sid if group is None else group,conflict=None)


class SearchTests(unittest.TestCase):
    def test_current_source_includes_catalog(self):
        lock = json.loads((ROOT/'simulation/source-lock.json').read_bytes())
        self.assertEqual(lock['preparedSourceSha256'],GRANDMASTERS_SOURCE)

    def test_space_against_enumeration(self):
        rng = random.Random(137)
        for _ in range(80):
            choices = [offer(i,rng.randrange(0,8),rng.randrange(7)) for i in range(rng.randrange(1,11))]
            budget = rng.randrange(1,21)
            expected = {tuple(c['id'] for c in row)
                        for n in range(1,len(choices)+1) for row in itertools.combinations(choices,n)
                        if len({c['group'] for c in row})==n and sum(c['price'] for c in row)<=budget}
            options = search.groups(choices)
            self.assertEqual(search.space(options,budget),len(expected))
            if len(expected)<=search.LIMIT:
                self.assertCountEqual(search.enumerate_lists(options,budget),expected)
        options = search.groups([offer(i) for i in range(120)])
        self.assertEqual(search.space(options,120),2**120-1)
        with self.assertRaises(ValueError):
            search.enumerate_lists(options,120)

    def test_locks_prices_and_tiers(self):
        shop = dict(budget=5,choices=[offer(1,3),offer(2,1,1),offer(3,2),offer(4,3),
                                    offer(5),dict(offer(6),conflict='Unsupported')])
        info = search.describe(shop,[1],[5])
        self.assertEqual((info['legal'],info['eligible']),('2',1))
        self.assertEqual(search.describe(shop,[],[])['legal'],'15')  # 5 singles, 8 pairs, 2 triples

    def test_pair_and_trigger_coverage(self):
        choices = [offer(1),offer(2,2,1),offer(3),offer(4),offer(5,3)]
        design = search.Coverage(choices,3)
        self.assertEqual(design.total,5)
        rows = list(design.proposals(lambda ids,_:tuple(ids),dict.fromkeys(design.bits,1.),10))
        self.assertEqual(design.missing(),0)
        self.assertFalse(design.unseen)
        self.assertTrue(all(sum(design.by_id[i]['price'] for i in row)<=3 for row in rows))
        self.assertTrue(all(not {1,2}.issubset(row) for row in rows))
        targeted = search.targeted_triples({3},{1,2,4,5},set(),set(),design.by_id,3,
                                           dict.fromkeys(design.bits,1.))
        self.assertEqual(targeted,[frozenset((3,1,4))])

    def test_held_out_interaction_and_fallback(self):
        model = search.PairModel()
        for _ in range(1000):
            model.record(1,(1,2),1.)
        model.train()
        self.assertFalse(model.links)
        self.assertEqual(len(model.rows[1]),1)
        for i in range(400):
            ids = (1,2,i+10) if i%2 else (1,3+i%4,i+10)
            model.record(1,ids,1. if 2 in ids else 0.)
        model.train()
        self.assertGreater(model.gain,0)
        _,links = model.terms({1:0.,2:0.})
        self.assertGreater(links[1][2],0)
        self.assertEqual(links[1][2],links[2][1])
        # Reverse the relationship across folds. A fit that saw the
        # validation fold's own responses would trust a spurious effect.
        model.rows.clear()
        for i in range(600):
            ids = (1,2,10+i) if i%2 else (1,10+i)
            model.record(1,ids,float((hash(ids)&1)^(i%2)))
        model.train()
        self.assertFalse(model.links)

    def test_single_predictive_partner_amid_noise(self):
        model = search.PairModel()
        rng = random.Random(169)
        for sid in range(1,36):
            for _ in range(110):
                ids = tuple(sorted({sid,*rng.sample(range(2,38),14)}))
                model.record(sid,ids,rng.gauss(0,.24)+int(sid==1 and 2 in ids))
        model.train()
        self.assertIn(2,model.links[1])
        self.assertLess(len(model.links),5)

    def test_quadratic_swaps(self):
        model = search.PairModel()
        model.links = {3:{4:(8.,.1)},4:{3:(8.,.1)}}
        model.gain = .1
        offers = [offer(1),offer(2),offer(3,1,1),offer(4),offer(5,3),offer(6)]
        choices = {c['id']:c for c in offers}
        values = {1:.8,2:.8,3:.3,4:.3,5:10.,6:.9}
        evaluated,ranked = search.exchange([(1,2)],choices,2,model,values,{(1,2)},100)
        self.assertGreater(evaluated,1)
        self.assertEqual(ranked[0],(3,4))
        self.assertTrue(all(5 not in ids and not {1,3}.issubset(ids) for ids in ranked))
        self.assertEqual(search.exchange([(1,2)],choices,2,model,values,set(),1)[0],1)

    def test_budgets_and_panels(self):
        self.assertEqual(search.schedule('quick',30000,None,100),20000)
        self.assertEqual(search.schedule('quick',30000,1000,30),4000)
        self.assertEqual(search.schedule('quick',30000,1e6,30),30000)
        self.assertEqual(search.schedule('balanced',30000,None,100),40000)
        self.assertEqual(search.schedule('fixed',8000,None,100),8000)
        with self.assertRaises(ValueError):
            search.schedule('other',30000,1000,100)
        rows = [('Keep SP',),('Build A',),('Build B',)]
        for values,result in [([1,1,1,1],'agree'),([1,1,0,0],'split'),([1,0,1,1],'tie')]:
            data = [[(0,0,0,0,v) for v in scores] for scores in
                    ([1]*4,values,[1-v for v in values])]
            self.assertEqual(search.agreement(rows,data),result)

    def test_every_partial_purchase_including_lock_only_is_raced(self):
        shop = dict(choices=[offer(i) for i in range(1,7)],pending=True,budget=4)
        def build(shop,ids,*_):
            return dict(uma=dict(skills=[dict(id=i) for i in ids])),[]
        tested = set()
        calls = []
        def batch(tasks):
            calls.append(len(tasks))
            for runner,*_ in tasks:
                ids = frozenset(s['id'] for s in runner['uma']['skills'])
                tested.add(ids)
                won = ids=={1,2}
                yield won,0 if won else 4,ids,False,int(won)
        params = dict(seed=13,goal='solo',budget=30000,ids=[1],locked=[1],excluded=[6],
                      searchMode='exhaustive')
        with patch('advisor_optimizer.evolution_plan',build),patch('advisor_optimizer.planner',return_value=lambda ids:build(shop,ids)):
            variants,data,_,_ = optimize(SimpleNamespace(batch=batch),shop,{},{},params,
                                         [[i] for i in range(80)],[],[],lambda *_:None)
        self.assertEqual(sum(calls),30000)
        self.assertEqual(params['search']['screened'],15)
        for n in range(4):
            for more in itertools.combinations(range(2,6),n):
                self.assertIn(frozenset((1,*more)),tested)
        self.assertTrue(any(row[0][0] for row in data))
        self.assertTrue(any(set(v[1])=={1,2} for v in variants))

    def test_free_form_budgets_and_scaling(self):
        self.assertEqual(search.MODES,('quick','thorough','custom'))
        self.assertEqual(search.schedule('thorough',2000,None,3),40000)
        for count in (2000,5501,9999,19000,20001,30293,40001,200003,1000000):
            self.assertEqual(search.schedule('custom',count,None,50),count)
        for count in (False,0,1999,2000.,'50000',None,2**31):
            with self.assertRaises(ValueError):
                search.schedule('custom',count,None,40)
        from advisor_sampling import cm_screen_size,CM_SCREEN_RACES
        for budget,value in CM_SCREEN_RACES.items():
            self.assertEqual(cm_screen_size(budget),value)
        for design in (search.candidate_limit,search.enumeration_limit,cm_screen_size):
            self.assertGreater(design(200000),design(40000))

    def test_odd_race_count_with_one_purchase(self):
        # Two alternatives and one available purchase. Never add a lone
        # unpaired race to one of the finalists to round off a custom run.
        shop = dict(budget=1,choices=[offer(1)],pending=True)
        def build(shop,ids,*_):
            return dict(uma=dict(skills=[dict(id=i) for i in ids])),[]
        def batch(tasks):
            for focal,others,seed,settings in tasks:
                calls.append(seed)
                yield (True,0,set(),False,1)
        for budget in (2001,7897,15001):
            calls = []
            params = dict(seed=7,budget=budget,searchMode='custom',ids=[],goal='solo')
            with patch('advisor_optimizer.evolution_plan',build),patch('advisor_optimizer.planner',return_value=lambda ids:build(shop,ids)):
                variants,data,_,n = optimize(SimpleNamespace(batch=batch),shop,{},{},params,[],[],[],lambda *_:None)
            self.assertEqual(len(calls),budget)
            self.assertEqual([len(t) for t in data],[n,n])
            self.assertEqual(calls[-2*n::2],calls[-2*n+1::2])
            self.assertEqual(params['search']['training']+params['search']['validation'],budget)

    def test_custom_scales_candidates_and_fresh_races_with_exact_accounting(self):
        from advisor_comparison import Comparison
        shop = dict(budget=6,choices=[dict(offer(i),award=500) for i in range(1,21)],pending=True)
        def build(shop,ids,*_):
            return dict(uma=dict(skills=[dict(id=i,level=1) for i in ids])),[]
        def plan(ids):
            return build(shop,ids)
        class Simulator:
            large = True
            refs = SimpleNamespace(skill_data={str(i):dict(rarity=1) for i in range(1,21)})
            def __init__(self):
                self.count = 0
                self.training = set()
                self.panels = [set(),set()]
                self.final_batches = 0
            def prime(self,tasks,prior=None):
                return (prior or [])+list(tasks)
            def submit(self,tasks,prefix=None):
                return (prefix or [])+list(tasks)
            def resolve(self,tasks,pilot=None,*,final=False):
                if pilot is not None:
                    self.final_batches += 1
                for i,(runner,rivals,seed,_) in enumerate(tasks):
                    self.count += 1
                    if pilot is None or i<pilot:
                        self.training.update(pid for pid in rivals if pid>=0)
                    else:
                        panel = int((self.count-1-expected_start[0])//5 >= expected_start[1]//2)
                        self.panels[panel].update(pid for pid in rivals if pid>=0)
                    ids = {s['id'] for s in runner['uma']['skills']}
                    won = {2,4}<=ids
                    detail = dict(ally=2,seconds=92.,spurt=True,skills=len(ids)*500)
                    yield won,0 if won else 4,ids,False,int(won),detail,()
        shared_panels = {}
        for goal in ('solo','team','loh','trials'):
            sizes = []
            for budget in (40000,200003):
                sim = Simulator()
                expected_start = [0,0]
                def collect(variants,n,mode):
                    self.assertEqual(len(variants),5)
                    expected_start[:] = [budget-n*5,n]
                    return Comparison(variants,n,mode)
                params = dict(goal=goal,budget=budget,ids=[],searchMode='custom',seed=33)
                with patch('advisor_optimizer.evolution_plan',build),patch('advisor_optimizer.planner',return_value=plan):
                    variants,summary,skills,n = optimize(sim,shop,{},{},params,[[j]*3 for j in range(601)],
                              [],[] if goal in ('solo','team') else list(range(-12,0)),lambda *_:None,collect=collect)
                rows = summary.finish()
                if goal in ('solo','team'):
                    self.assertTrue(params['search']['sharedFinalists'])
                    self.assertLessEqual(params['search']['reallocated'],6)
                    measured = [(r['ids'],r['solo'],r['team']) for r in rows]
                    self.assertEqual(shared_panels.setdefault(budget,measured),measured)
                else:
                    self.assertNotIn('sharedFinalists',params['search'])
                if goal=='team':
                    self.assertIn(params['search']['personalAnchor'],
                                  [v[1] for v in variants if v[0].startswith('Build ')])
                self.assertEqual(sim.count,budget)
                self.assertEqual(len(skills),20)
                self.assertEqual(params['search']['training']+params['search']['validation'],budget)
                self.assertTrue(sim.training.isdisjoint(set.union(*sim.panels)))
                self.assertTrue(sim.panels[0].isdisjoint(sim.panels[1]))
                self.assertTrue(all(sim.panels))
                self.assertTrue(all(r['samples']==n for r in rows))
                sizes.append((params['search']['screened'],n,min(s['pairs'] for s in skills.values())))
                if budget>40000:
                    self.assertGreater(sim.final_batches,1)
            for small,large in zip(*sizes):
                self.assertGreater(large,small)

    def test_streaming_equivalence_across_batch_and_panel_boundaries(self):
        from advisor_comparison import Comparison
        from career_advisor import summarize,matchup_table,finalist_gaps
        from statistics import mean,stdev
        rng = random.Random(43)
        variants = [(name,[i],i,None) for i,name in enumerate(('Keep SP','Your plan','Build A','Build B'))]
        for goal in ('team','solo','loh','trials'):
            def sample():
                place = rng.randrange(6)
                won = place==0 or rng.randrange(4)==0
                value = int(won) if goal=='team' else int(place==0) if goal=='solo' else rng.randrange(200)
                parts = dict(seconds=90+rng.random(),spurt=bool(rng.randrange(2)))
                if goal=='trials':
                    parts = dict(skills=value,middle=1000,start=0)
                return won,place,{1,2},False,value,parts,{(1,1,2),(2,3,4)}
            data = [[sample() for _ in range(117)] for _ in variants]
            expected = summarize(data,variants,0,scheduled=True)
            for i,row in enumerate(expected):
                row['value'] = mean(r[4] for r in data[i])
            finalist_gaps(expected,data,binary=goal in ('team','solo'))
            summary = Comparison(variants,117,goal)
            for start,end in ((0,33),(33,60),(60,117)):
                summary.add((row[j] for j in range(start,end) for row in data),end-start)
            self.assertEqual(summary.agreement(),search.agreement(variants,data))
            for i,row in enumerate(summary.finish()):
                for k,v in expected[i].items():
                    if k=='gap':
                        self.assertAlmostEqual(v['delta'],row[k]['delta'])
                        self.assertAlmostEqual(v['margin'],row[k]['margin'])
                        self.assertEqual(v.get('bounds'),row[k].get('bounds'))
                        self.assertEqual(v.get('gained'),row[k].get('gained'))
                        self.assertEqual(v.get('lost'),row[k].get('lost'))
                        self.assertEqual(v['leader'],row[k]['leader'])
                    else:
                        self.assertEqual(row[k],v)
                self.assertEqual(row['matchups'],matchup_table(data[i]))
                diff = [a[4]-b[4] for a,b in zip(data[i],data[0])]
                self.assertAlmostEqual(row['delta'],mean(diff))
                self.assertAlmostEqual(row['se'],stdev(diff)/len(diff)**.5)
                if goal=='trials':
                    self.assertEqual(row['breakdown']['skills'],row['value'])
                else:
                    self.assertAlmostEqual(row['finishTime'],mean(t[5]['seconds'] for t in data[i]))
                    self.assertEqual(row['fullSpurt'],sum(t[5]['spurt'] for t in data[i]))
            with self.assertRaises(ValueError):
                Comparison(variants,2,goal).add([],2)
