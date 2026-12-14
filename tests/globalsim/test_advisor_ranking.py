"""Advisor search signals, independent comparisons and transfer safeguards."""
import hashlib
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'desktop'))
from advisor_comparison import Comparison, close_runner_alternative
from advisor_ranking import Tournament, mechanics, reallocate, trigger_sets
from advisor_transfer import estimate, traffic_swap


def offer(i, group=None, price=100):
    return dict(id=i, group=group or i, price=price, conflict=None)


def result(place, team, seconds=94):
    return team,place,[],False,int(team),dict(seconds=seconds,spurt=True),()


HEAL = dict(effects=[dict(type=9,targetType=1,rawValue=150)])
TRIGGER = dict(condition='activate_count_heal>=3')


class RankingTests(unittest.TestCase):
    def test_trigger_credits_owned_and_fixed_but_not_two_tiers(self):
        metadata = {str(i):dict(branches=[HEAL]) for i in range(1,6)}
        metadata['6'] = dict(branches=[TRIGGER])
        choices = [offer(3),offer(4,3),offer(6)]
        values = {3:1,4:2,6:0}
        def groups(fixed,budget):
            return list(trigger_sets(dict(owned=[1]),fixed,choices,metadata,budget,values))
        self.assertFalse(groups([],300))
        self.assertFalse(groups([offer(2)],199))
        self.assertEqual({tuple(sorted(x)) for x in groups([offer(2)],200)},{(4,6)})
        # A runner's native unique can impose the same requirement at no SP cost.
        builds = trigger_sets(dict(owned=[1,6]),[offer(2)],choices[:2],metadata,100,values)
        self.assertEqual({tuple(x) for x in builds},{(4,)})

    def test_activation_and_alternative_branches_use_the_effective_form(self):
        c = dict(offer(1),forms=[2])
        boost = dict(rawDuration=30000,effects=[dict(type=22,rawValue=3500,targetType=1)])
        catalog = {'2':dict(branches=[boost])}
        base = mechanics(c,catalog,1,1.)
        self.assertGreater(base,0)
        catalog['2']['branches'].append(boost)
        self.assertEqual(mechanics(c,catalog,1,.5),base/2)
        self.assertEqual(mechanics(c,catalog,1,0),0)

    def test_personal_contender_survives_the_team_cut(self):
        event = Tournament(True)
        ids = list(range(5))
        group = [result(1,True)]*4+[result(2,False,93.5)]
        _,scores,_,_ = event.heat(ids,group*100)
        self.assertEqual(event.anchor,4)
        self.assertLess(scores[4],scores[0])
        self.assertIn(4,event.rank(ids,scores)[:3])
        event.heat(ids,[result(2,False)]*5)
        self.assertEqual(event.anchor,4)
        with self.assertRaises(ValueError):
            event.heat(ids,group[:-1])

    def test_shared_screen_keeps_both_objectives_and_reports_raw_wins(self):
        order = [(i,) for i in range(6)]
        heat = [result(0,True)]*2+[result(1,True),result(1,False),
                                   result(2,False,91),result(3,True)]
        joint = []
        for goal in (True,False):
            event = Tournament(goal,shared=True)
            _,scores,team,personal = event.heat(order,heat*20)
            joint.append(event.rank(order,scores))
            self.assertEqual((team[(2,)],personal[(2,)]),(20,0))
            self.assertEqual((team[(0,)],personal[(0,)]),(20,20))
            self.assertIn(event.anchor,joint[-1][:4])
            self.assertIn(max(order,key=event.group.get),joint[-1][:4])
        self.assertEqual(*joint)

    def test_reallocation_reprices_tiers_and_ignores_duplicates(self):
        offers = {i:offer(i) for i in range(1,12)}
        offers[10] = dict(offer(10,1,180),gold=True)
        offers[11] = offer(11,2,50)
        values = {i:.20 if i==10 else .05 for i in offers}
        t = Tournament(False,shared=True)
        seen = {(i,) for i in range(1,10)}
        leaders = [(1,2,3)]
        def propose():
            return list(reallocate(t,[values]*4,offers,300,seen,leaders))
        self.assertFalse(propose())
        t.heat(sorted(seen),[result(2,False)]*len(seen)*50)
        rows = propose()
        self.assertTrue(any(10 in ids for ids in rows))
        self.assertTrue(any(11 in ids for ids in rows))
        self.assertLessEqual(len(rows),6)
        self.assertEqual(len(set(rows)),len(rows))
        self.assertTrue(seen.isdisjoint(rows))
        for ids in rows:
            self.assertLessEqual(sum(offers[i]['price'] for i in ids),300)
            self.assertEqual(len({offers[i]['group'] for i in ids}),len(ids))
        offers.update({i:offer(i) for i in range(12,130)})
        self.assertFalse(propose())

    def test_faster_close_alternative_leaves_wins_unchanged(self):
        lead = dict(label='Build D',cost=3200,samples=4000,solo=424,finishTime=95.,mean=3.8)
        alt = dict(lead,label='Build B',solo=420,finishTime=94.98,mean=3.73,
                   gap=dict(leader='Build D',bounds=[-.02,.018]))
        rows = [alt,lead,dict(alt,label='Your plan',solo=460)]
        pick = close_runner_alternative(rows)
        self.assertEqual(pick['label'],'Build B')
        self.assertEqual(pick['wins'],4)
        self.assertAlmostEqual(pick['seconds'],.02)
        self.assertEqual([v['solo'] for v in rows],[420,424,460])
        for patch in [dict(samples=100),dict(solo=400),dict(finishTime=95.1),dict(mean=4.),
                      dict(gap=dict(leader='Build D',bounds=[-.02,-.001])),
                      dict(gap=dict(leader='Your plan',bounds=[-.01,.02]))]:
            self.assertIsNone(close_runner_alternative([dict(alt,**patch),lead]))
        self.assertIsNone(close_runner_alternative([dict(lead,solo=6),dict(alt,solo=5)]))
        self.assertIsNone(close_runner_alternative([dict(lead,gap={}),alt]))

    def test_close_alternative_requires_a_small_gap_and_meaningful_gain(self):
        lead = dict(label='Build C',cost=3000,samples=4000,solo=400,finishTime=95.,mean=3.8)
        other = dict(lead,label='Build B',finishTime=94.9,mean=3.7,solo=388,
                     gap=dict(leader='Build C',bounds=[-.01,.01]))
        for edits in [dict(solo=387),dict(finishTime=94.999,mean=3.799),dict(gap={})]:
            self.assertIsNone(close_runner_alternative([lead,dict(other,**edits)]))
        self.assertEqual(close_runner_alternative([lead,other])['wins'],12)
        tie = dict(other,solo=400,cost=3100)
        self.assertEqual(close_runner_alternative([tie,lead])['wins'],0)

    def test_team_does_not_credit_wins_taken_from_a_teammate(self):
        other = [result(0,True),result(3,False),result(1,True),result(4,False)]
        leader = [result(1,True),result(0,True),result(2,False),result(1,True)]
        panel = Comparison([('Build '+str(i),[i],100,None) for i in range(3)],4,'team')
        panel.add((r for a,b in zip(other,leader) for r in (a,b,a)),4)
        rows = panel.finish()
        for row in (rows[0],rows[2]):
            gap = row['gap']
            self.assertEqual((gap['gained'],gap['lost']),(1,2))
            self.assertEqual(gap['leader'],'Build 1')
            self.assertAlmostEqual(gap['delta'],-.25)


class TrafficTests(unittest.TestCase):
    def test_historical_estimate_excludes_current_course_and_changed_skills(self):
        rows = [(i,2000,2,4,100,75,4,2,1,1) for i in range(4)]
        digest = hashlib.sha256(b'[]').hexdigest()[:16]
        with patch('advisor_transfer.TRAFFIC',{1:(digest,rows)}):
            self.assertIsNone(estimate(1,{},2,0,3000))
            self.assertIsNone(estimate(1,{},3,0,2000))
            self.assertIsNone(estimate(1,{'1':dict(branches=[HEAL])},2,0,2000))
            self.assertEqual(estimate(1,{},2,0,2000),dict(courses=3,activation=.75,seconds=.04))
            rows.pop()
            self.assertIsNone(estimate(1,{},2,0,2000))

    @patch('advisor_transfer.estimate',return_value=dict(courses=4,activation=.6,seconds=.05))
    def test_swap_cannot_drop_a_required_tier_or_recovery(self,_):
        shop = dict(budget=200,choices=[offer(1,price=200),offer(2,1),offer(3)],focal=dict(strategy=2))
        row = dict(cost=200,ids=[1],evolved=[])
        params = dict(locked=[],excluded=[],course=dict(courseId=3))
        scores = {1:dict(activated=10,score=.06),2:dict(activated=5,score=.05),3:dict(activated=0,score=0)}
        def checkout(ids):
            return dict(uma=dict(skills=[dict(id=i) for i in ids])),[]
        def suggest(metadata=None):
            return traffic_swap(shop,row,scores,metadata or {},params,dict(distance=2000),checkout)
        self.assertEqual(suggest()['ids'],[2,3])
        self.assertEqual(row['ids'],[1])
        params['locked'] = [1]
        self.assertIsNone(suggest())
        params.update(locked=[],excluded=[3])
        self.assertIsNone(suggest())
        params.update(excluded=[])
        self.assertIsNone(suggest({'1':dict(branches=[HEAL])}))
        row['evolved'] = [900]
        self.assertIsNone(suggest())


if __name__=='__main__':
    unittest.main()
