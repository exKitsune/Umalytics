import json
from pathlib import Path
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'desktop'))
from advisor_opponents import OpponentStudy, effects
from advisor_batch import Races
from globalsim_bridge.runtime import RuntimeConfig
from globalsim_bridge.skill_catalog import GRANDMASTERS_SOURCE, GRANDMASTERS_PREVIOUS_SOURCE


def participant(*ids,style=2):
    return dict(strategy=style,distance='A',surface='A',strategyAptitude='A',
                uma=dict(cardId=1001,skills=[dict(id=i) for i in ids],
                         stats=dict(speed=1500,stamina=800,power=1200,guts=800,wisdom=1200)))


def setup(goal='solo',count=4):
    teams = [[participant(5 if i%4<2 else 6,7),participant(7,style=1),participant(10,style=3)]
             for i in range(count)]
    field = dict(meta=dict(courseId=1),teams=teams,
                 records=[[100,70,50,20,0] if i%4<2 else [100,70,20,50,0] for i in range(count)])
    params = dict(goal=goal,allies=[] if goal=='trials' else [1,2],course=dict(courseId=1))
    choices = [dict(id=i,group=i,price=1,forms=[i]) for i in (5,6,7)]
    return field,params,dict(focal=participant(),choices=choices)


def results(token,n=1,wins=0):
    return [token,[n,wins,wins,3*n,4*n,90000*n,600*n,40000*n,0,n,0],
            [n,0,wins,5*n,6*n,91000*n,1600*n,40000*n,0,0],
            [n,0,wins,6*n,1*n,91100*n,1700*n,40000*n,0,n]]


class RivalTests(unittest.TestCase):
    def test_merge_preserves_slot_counts_and_owner_weight(self):
        f,p,s = setup()
        teams = f['teams']
        study = OpponentStudy(f,p,s)
        def draw(i,j):
            return None,[None,None]+teams[i]+teams[j],7,None
        first,second = draw(0,2),draw(1,2)
        self.assertEqual(json.loads(b'{'+study.packet([first,second])[:-1]+b'}')['advisorObserve'],[3,0,2,1,2])
        study.consume(dict(advisorObservations=[results(2),results(0,1,1)]),[first])
        study.consume(dict(advisorObservations=[results(2,9),results(1,9)]),[second]*9)
        report = study.report(10)
        self.assertEqual((report['starts'],report['teams'],report['matched']),(60,3,3))
        five = next(r for r in report['skills'] if r['id']==5)
        self.assertEqual((five['runners'],five['active'],five['solo'],five['team'],five['historical']),(2,10,.5,.5,.7))
        self.assertEqual(next(r for r in report['skills'] if r['id']==7)['active'],0)
        self.assertEqual(next(r for r in report['styles'] if r['style']==2)['rank'],3)
        self.assertNotIn('cardId',json.dumps(report))
        with self.assertRaises(ValueError):
            study.report(11)

    def test_points_ignore_fillers_and_fail_on_malformed_summary(self):
        f,p,s = setup('trials')
        study = OpponentStudy(f,p,s)
        chunk = [(None,f['teams'][2]+[None]*8,4,None)]
        self.assertEqual(study.labels(chunk),[2])
        broken = results(2)
        broken[1][-1] = 2
        for rows in ([],[results(1)],[results(2,3)],[broken],[results(2),results(2)]):
            with self.assertRaises(ValueError):
                study.consume(dict(advisorObservations=rows),chunk)
        study.consume(dict(advisorObservations=[results(2)]),chunk)
        study.fit(f['teams'],s['choices'],history=True)
        report = study.report(1)
        self.assertEqual(report['starts'],3)
        self.assertEqual(report['sources'],{})
        self.assertTrue(all(v['historical'] is None for v in report['skills']))

    def test_historical_and_simulated_training_are_isolated(self):
        f,p,s = setup(count=400)
        study = OpponentStudy(f,p,s)
        train = f['teams'][:200]
        for i in range(400):
            win = (i%4<2)==(i<200)
            study.observed[i] = results(i,5,5*win)[1:]
        study.fit(train,s['choices'],history=True)
        study.fit(train,s['choices'])
        for source in study.sources.values():
            self.assertEqual(source['runners'],200)
            self.assertGreater(source['signals']['5'],0)
            self.assertLess(source['signals']['6'],0)
            self.assertEqual(source['owners']['5'],100)
            self.assertNotIn('7',source['signals'])
        proposals = list(study.suggest(s['choices'],1,{5:.1,6:.12,7:.09},set(),1))
        self.assertEqual(proposals,[(5,)])
        self.assertEqual(list(study.suggest(s['choices'],1,{5:.1,6:.12,7:.09},{(5,)},0)),[])
        # Team record is constant despite different member wins.
        team = OpponentStudy(f,dict(p,goal='team'),s)
        team.fit(train,s['choices'],history=True)
        self.assertFalse(team.sources['history']['signals'])
        other = OpponentStudy(f,dict(p,course=dict(courseId=2)),s)
        other.fit(train,s['choices'],history=True)
        self.assertFalse(other.sources)
        # Conditional and evolved forms never inherit gold statistics.
        s['choices'][0]['forms'] = [5,50]
        s['choices'][1]['forms'] = [60]
        study.fit(train,s['choices'])
        self.assertEqual(study.sources['simulation']['signals'],{})

    def test_pairs_need_four_cells_and_two_agreeing_folds(self):
        def fold(sign,n=40):
            return [(sign*int(x==y),9,(1,),{i for i,v in [(5,x),(6,y)] if v})
                    for x in range(2) for y in range(2) for _ in range(n)]
        singles,pairs = effects([fold(1),fold(1)])
        self.assertFalse(singles)
        self.assertEqual(pairs[0][1:],(5,6))
        self.assertEqual(effects([fold(1),fold(-1)]),({},[]))
        self.assertFalse(effects([fold(1),fold(1,11)])[1])
        self.assertFalse(effects([fold(1)[:-40],fold(1)])[1])

    def test_slow_device_switches_remaining_job_without_retry(self):
        def new(source):
            rt = RuntimeConfig(Path('worker'),Path('.'),Path('.'),skill_catalog={'mechanicsSource':source})
            b = Races(rt,SimpleNamespace(skill_data={},metadata={}),
                      dict(optimize=True,goal='solo',budget=30000),{},None,None)
            self.addCleanup(b.close)
            return b
        self.assertFalse(new(GRANDMASTERS_PREVIOUS_SOURCE).can_observe)
        b = new(GRANDMASTERS_SOURCE)
        self.assertTrue(b.can_observe)
        b.observe_speed((dict(accelerated=6500,gpuReady=True,reference=0),8.),10000)
        b.observe_speed((dict(accelerated=0,gpuReady=True,reference=0),.6),2000)
        self.assertTrue(b.prefer_cpu)
        with patch('advisor_batch._run_worker') as run:
            b._request(b'{"advisorObserve":[3,1,2]}',18000)
            run.assert_called_once()
            self.assertEqual(json.loads(run.call_args.args[1]),dict(advisorCpuOnly=True,advisorObserve=[3,1,2]))
        self.assertFalse(new(GRANDMASTERS_SOURCE).prefer_cpu)
