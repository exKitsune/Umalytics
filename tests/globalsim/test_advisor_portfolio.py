"""Deterministic checks for the shared proposal path and career notification."""
from itertools import combinations
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'desktop'))
from advisor_effort import Effort, reference
from advisor_plans import forced_lists
from advisor_portfolio import Portfolio, opportunity
from advisor_solo_endurance import shortfall
from service import Service, settings_default


class TestNotification(unittest.TestCase):
    def test_independent_choices_round_trip_on_first_poll(self):
        service = Service.__new__(Service)
        signal = dict(career='abcdef'*4,revision='a')
        service.advisor = NS(signal=lambda:signal)
        service.settings = settings_default()
        with tempfile.TemporaryDirectory() as folder:
            service.settings_path = Path(folder)/'settings.json'
            service.update_settings(dict(schemaVersion=1,collectionEnabled=True))
            self.assertEqual(service.career_notification(),dict(signal,openAdvisor=True,focus=False))
            for tab,focus in [(False,True),(True,True),(False,False),(True,False)]:
                service.update_settings(dict(openAdvisor=tab,focusOnCareerEnd=focus))
                saved = json.loads(service.settings_path.read_bytes())
                service.settings = settings_default()
                service.update_settings(saved,persist=False)
                self.assertEqual(service.career_notification(),dict(signal,openAdvisor=tab,focus=focus))
            for invalid in (dict(openAdvisor=1),dict(openAdvisor=None),dict(focusOnCareerEnd='true')):
                with self.assertRaises(ValueError):
                    service.update_settings(invalid)
            service.update_settings(dict(collectionEnabled=False))
            self.assertIsNone(service.career_notification())
            self.assertEqual(set(signal),{'career','revision'})


class TestProposals(unittest.TestCase):
    def test_full_cost_alternatives_match_brute_force(self):
        rows = [dict(id=i,group=g,price=c) for i,g,c in
                [(1,1,75),(2,1,200),(3,2,125),(4,3,90),(5,4,60),(6,5,450)]]
        values = {1:.11,2:.21,3:.12,4:.05,5:.01,6:.25}
        offers = dict(forced_lists(rows,290,values))
        self.assertNotIn(6,offers)
        self.assertEqual(offers[2],(2,4))
        self.assertEqual(offers[1],(1,3,4))
        for i,choice in offers.items():
            feasible = [sum(values[c['id']] for c in run)
                        for n in range(1,len(rows)+1) for run in combinations(rows,n)
                        if len({c['group'] for c in run})==n and i in [c['id'] for c in run]
                        and sum(c['price'] for c in run)<=290]
            self.assertIn(i,choice)
            self.assertAlmostEqual(sum(values[k] for k in choice),max(feasible))

    def test_recovery_trade_can_downgrade_another_group_to_pay_for_gold(self):
        options = [dict(id=i,group=g,price=price) for i,g,price in
                   [(1,1,100),(2,1,210),(3,2,130),(4,2,20),(5,3,500)]]
        portfolio = Portfolio.__new__(Portfolio)
        forms = {i:i for i in range(1,6)}
        portfolio.profile = NS(form=forms,replaces=dict.fromkeys(forms),budget=230,
                               by_id={c['id']:c for c in options})
        portfolio.rates = dict.fromkeys(forms,1.)
        effects = {1:1.5,2:5.5,5:7.}
        portfolio.ctx = NS(effect=lambda i:dict(hp=effects.get(i,0.)))
        values = {1:.02,2:.02,3:.08,4:.06,5:.2}
        plans = list(portfolio.recoveries((1,3),values,{}))
        self.assertIn((2,4),plans)
        self.assertTrue(all(2 in ids and 1 not in ids and 5 not in ids for ids in plans))
        self.assertNotIn((2,4),portfolio.recoveries((1,3),values,{(2,4)}))
        portfolio.rates[2] = .25
        self.assertEqual(list(portfolio.recoveries((1,3),values,{})),[])

    def test_discordant_fields_can_reopen_only_one_close_call(self):
        order = list(range(8))
        portfolio = Portfolio.__new__(Portfolio)
        portfolio.score = lambda i:[float(i>=5)]*6
        evidence = {j:(0,0) for j in order}
        evidence[5] = (255,255)
        tournament = NS(masks=evidence,draws=100)
        scores = {i:1-i*.003 for i in order}
        self.assertEqual(portfolio.reconsider(order,scores,tournament,5),[0,1,2,3,5])
        scores.update({i:.5 for i in order[5:]})
        self.assertEqual(portfolio.reconsider(order,scores,tournament,5),order[:5])
        self.assertEqual(opportunity(.5,.9,0),.5)
        self.assertGreater(opportunity(.5,.9,120),.85)

    def test_reference_ramp_cannot_gain_beyond_the_speed_cap(self):
        self.assertIsNone(reference(NS(),None,None,None))
        effort = Effort.__new__(Effort)
        effort.mid,effort.top,effort.accel = 18,22,.5
        self.assertAlmostEqual(effort.kick(.5,20),8.)
        self.assertEqual(effort.kick(.5,20),effort.kick(.5,4))
        self.assertEqual(effort.kick(.5,4,8),0)
        self.assertLess(effort.kick(.5,1),effort.kick(.5,2))

    def test_stamina_is_signed_and_recovery_uses_max_hp(self):
        effort = Effort.__new__(Effort)
        effort.distance,effort.max_hp,effort.factor = 2000,2500,.8
        effort.top,effort.mid,effort.accel = 22,20,.5
        effort.speed_stat,effort.guts = .02,1.1
        effort.cost = lambda v:v/20
        z = dict(available=True,velocity=0,instant=0,accel=0,green_speed=0,hp=5.5,
                 green_stamina=0,multi=False,duration=2)
        effort.ctx = NS(effect=lambda i:z,intervals={1:[(0,2000)]})
        g = dict(zone_entry=0,zone_random=True,zone_closing=.5)
        with patch('advisor_solo_geometry.geometry',return_value=g):
            self.assertEqual(effort.skill(1),(0.,5.5,.5))
            z.update(hp=-2)
            self.assertEqual(effort.skill(1)[1],-2)
            z.update(hp=0,green_stamina=50)
            self.assertAlmostEqual(effort.skill(1)[1],1.6)
            z.update(green_stamina=0,velocity=.3)
            self.assertEqual(effort.bounds(1),(0.,1.2))
            distance,hp,_ = effort.skill(1)
            self.assertAlmostEqual(distance,1.2*(1-44/2000))
            self.assertLess(hp,0)
            z.update(velocity=-.3)
            self.assertEqual(effort.bounds(1),(-1.2,0.))
            z.update(available=False)
            self.assertEqual(effort.skill(1),(0.,0.,0.))

    def test_field_risk_tiebreak_is_bounded_and_respects_role_count(self):
        import advisor_solo_endurance as endurance
        pack = NS(size=9,allies=2)
        metrics = dict(health={},active={},empty=0.)
        def check(count,mode='balanced'):
            return endurance.close_call(None,pack,[],metrics,count,mode)
        with patch.object(endurance,'exposure',return_value={}), patch.object(
                endurance,'risk',side_effect=lambda x,k,m:.02 if not k else .9) as predict:
            self.assertEqual(check(0),0.)
            predict.reset_mock()
            self.assertEqual(check(None),.005)
            self.assertEqual([args.args[1] for args in predict.call_args_list],[0,1])
            self.assertEqual(check(4,'upside'),.001)
            self.assertEqual(check(2,'reliable'),.009)
            pack.size = 3
            self.assertEqual(check(None),0.)

    def test_exhaustion_severity_and_priority(self):
        near = dict(critical=0,spent=1)
        early = dict(critical=.2,spent=19)
        self.assertLess(shortfall(near,'balanced'),shortfall(early,'balanced'))
        self.assertLess(shortfall(early,'upside'),shortfall(early,'balanced'))
        self.assertLess(shortfall(early,'balanced'),shortfall(early,'reliable'))
