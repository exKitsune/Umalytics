"""Offline time trial design, validation and cache isolation."""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import random
import sys
import threading
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'desktop'))
import advisor_time_trial as trial
import career_advisor as advisor


def checkout(ids):
    return dict(strategy=2,uma=dict(skills=[dict(id=i) for i in ids])),[]


class Synthetic:
    def __init__(self):
        self.random=random.Random(14)
        self.done=0
        self.next=1
        self.samples=[]

    def draws(self,n):
        self.next+=n
        return list(range(self.next-n,self.next))

    def race(self,focal,seeds,stress=None):
        self.done+=len(seeds)
        ids=tuple(s['id'] for s in focal['uma']['skills'])
        self.samples.append((ids,seeds,stress))
        return [(100+seed%7/10-sum(ids)/100-(stress==0),stress!=0 and 3 not in ids,
                 {k:12. for k in ids}) for seed in seeds]


class TimeTrialTests(unittest.TestCase):
    def test_matched_seeds_stress_and_timing(self):
        sim=Synthetic()
        variants=[('Build 1',[3],100,checkout([3])[0]),('Your plan',[1],100,checkout([1])[0])]
        params=dict(stress=3,n=311,optimize=False)
        rows,_=trial.evaluate(sim,{},dict(evolutions={}),{},params,variants,{},lambda *_:None)
        self.assertEqual(sim.done,4*311)
        for i in (0,4):
            self.assertTrue(all(sim.samples[j][1]==sim.samples[i][1] for j in range(i+1,i+4)))
        self.assertTrue(set(sim.samples[0][1]).isdisjoint(sim.samples[4][1]))
        first,second=rows
        self.assertEqual([r['empty'] for r in rows],[0,311])
        self.assertEqual(second['normalEmpty'],0)
        self.assertAlmostEqual(first['finishTime']-first['normalTime'],1)
        self.assertGreater(first['value'],second['value'])
        self.assertAlmostEqual(second['gap']['delta'],.02)
        self.assertLess(second['gap']['margin'],1e-10)
        self.assertEqual(first['triggerTime'],{'3':12.})
        self.assertEqual(first['activations'],{'3':311})
        self.assertNotIn('team',first)

    def test_budget_and_legal_coverage_across_shop_sizes(self):
        for size,budget in [(3,2000),(34,20000),(100,2000),(34,40000)]:
            with self.subTest(size=size,budget=budget):
                sim=Synthetic()
                choices=[dict(id=i,group=i,price=10,conflict=None) for i in range(1,size+1)]
                shop=dict(choices=choices,budget=40)
                params=dict(budget=budget,locked=[1],excluded=[2],stress=0,optimize=True)
                with patch.object(trial,'planner',return_value=SimpleNamespace(checkout=checkout)):
                    rows,scores=trial.evaluate(sim,shop,dict(evolutions={}),{},params,[],{},lambda *_:None)
                self.assertEqual(set(scores),set(range(3,size+1)))
                self.assertTrue(all(s['pairs']>=2 for s in scores.values()))
                self.assertTrue(all(1 in ids and 2 not in ids and len(ids)<=4 for ids,_,_ in sim.samples))
                self.assertLessEqual(sim.done,budget)
                self.assertLess(budget-sim.done,len(rows))
                self.assertEqual(len(rows),min(size-1,3))
                self.assertEqual(params['search']['exhaustive'],size==3)
                self.assertEqual(params['search']['validation'],len(rows)*rows[0]['samples'])
                self.assertEqual(params['search']['model'],'additive')
                self.assertTrue(all('normalTime' not in r for r in rows))

    def test_stress_preserves_real_runner_and_evolution_inputs(self):
        for percent in (0,1,3,6,30):
            self.assertEqual(trial.stress_level(percent),percent)
        for invalid in (True,31,50,100,200,-1,0.5,'3'):
            with self.assertRaises(ValueError):
                trial.stress_level(invalid)
        config=SimpleNamespace(cancel_event=None)
        spec={'horses':[{'stamina':632,'skills':[]}]}
        with patch.object(trial,'replace',return_value=config), patch.object(trial,'prepare',return_value=(spec,None)):
            t=trial.Trials(config,None,dict(seed=2,course={},mood=5,stress=3),lambda n:None)
            self.addCleanup(t.close)
            result=dict(results=[dict(finishTimeRaw=95,hpEmptyOnRace=False)],skillEvents=[])
            with patch.object(t.pool,'sample',return_value=[result]):
                with self.assertRaisesRegex(ValueError,'Update the simulator'):
                    t.race({},[9])
                result['soloHpDrainPercent']=3
                self.assertEqual(t.race({},[9]),[(95,False,{})])
        self.assertEqual(spec['soloHpDrainPercent'],3)
        self.assertEqual(spec['horses'][0]['stamina'],632)

    def test_fast_decile_ties_and_small_samples(self):
        self.assertAlmostEqual(trial.fast_decile({94000:3,95000:20,96000:77},100),94.7)
        self.assertAlmostEqual(trial.fast_decile({94500:2},2),94.5)

    def test_seed_schedule_is_reproducible_distinct_and_chunk_independent(self):
        config=SimpleNamespace()
        with patch.object(trial,'replace',return_value=config):
            a,b=[trial.Trials(config,None,dict(seed=4879),None) for _ in range(2)]
        try:
            samples=a.draws(10000)
            self.assertEqual(samples,b.draws(123)+b.draws(9877))
            self.assertEqual(len(set(samples)),10000)
            self.assertTrue(all(0<=s<2**31-1 for s in samples))
        finally:
            a.close()
            b.close()

    def test_cannot_reuse_results_across_modes_or_stress_levels(self):
        standard=dict(shop='runner',goal='solo',optimize=True)
        solo=dict(standard,goal='time',stress=0)
        previous=dict(phase='complete',params=solo)
        self.assertTrue(advisor.matching_search(previous,solo))
        self.assertFalse(advisor.matching_search(previous,dict(solo,stress=3)))
        self.assertFalse(advisor.matching_search(previous,standard))
        service=advisor.Advisor(SimpleNamespace(data_dir='.',closed=threading.Event()))
        service.remember(dict(params=standard))
        service.remember(previous)
        self.assertEqual(len(service.recent),2)
        with self.assertRaises(ValueError):
            service.start(dict(goal='time',kind='custom',n=32,allies=[]))
        service.time_trial=True
        with self.assertRaises(ValueError):
            service.start(dict(goal='time',kind='custom',n=32,allies=['guest']))
