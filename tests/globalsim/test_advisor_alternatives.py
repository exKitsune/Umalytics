"""Screening choices and held-out comparisons, independent of game data."""
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'desktop'))
from advisor_comparison import FieldSplits, median_finish, fast_decile, finish_profiles, hp_profiles, Comparison
from advisor_finalists import cm_options, custom_options
from advisor_solo_endurance import corroborated_loss


class Alternatives(unittest.TestCase):
    def test_finish_hp_preserves_zero_and_exact_three_percent_boundary(self):
        a,b = {},{}
        hist = [{0:1,1:1,299:1,300:1,301:1,10000:1},{0:6}]
        hp_profiles([a,b],hist,6)
        x,y = a['hpBins'],b['hpBins']
        self.assertEqual((x['median'],x['lowCount'],x['p10'],x['p90']),(2.995,4,0,100))
        self.assertEqual((x['width'],x['counts'][0],x['counts'][3],x['counts'][4]),(100,1,2,1))
        self.assertEqual((sum(x['counts']),y['counts'][0]),(6,6))
        self.assertEqual(x['width'],y['width'])
        a,b = {},{}
        hp_profiles([a,b],[hist[0],{0:5}],6)
        self.assertFalse(a or b)
        hp_profiles([a,b],[{0:6}]*2,6)
        self.assertEqual(b['hpBins']['counts'],[6])

    def test_speed_vs_changed_results_follow_the_selected_goal(self):
        variants = [('Build A',[],0,None),('Build B',[],0,None)]
        for goal in ('solo','team'):
            panel = Comparison(variants,100,goal)
            def run(place,t):
                return True,place,set(),False,int(goal=='team' or place==0),dict(spurt=True,seconds=t,finishHp=55),()
            panel.add([run(0,90.),run(1,90.1),run(1,90.2),run(1,90.1)]*40,80)
            panel.add([run(1,90.),run(1,90.009)]*20,20)
            flips = 40 if goal=='solo' else 0
            self.assertEqual(panel.comparisons(0)['Build B']['pace'],[40,40,flips,0])
            self.assertEqual(panel.comparisons(1)['Build A']['pace'],[40,40,0,flips])
            self.assertEqual(panel.remaining[0],{55:100})

    def test_curve_challenger_needs_all_deciles_and_a_comparable_reserve(self):
        keys = [(i,) for i in range(5)]
        values = dict(zip(keys,[1.,.999,.998,.97,.91]))
        metrics = {k:dict(mean=90.,fast=89.,slow=91.,empty=0.,thin=.1,deciles=[90.]*9) for k in keys}
        prices = {k[0]:120 for k in keys}
        def select():
            return custom_options(keys,values,metrics,[],prices,4)
        metrics[keys[-1]]['deciles']=[88.]*9
        metrics[keys[3]]['deciles']=[89.96]*8+[90.]
        self.assertEqual(select(),keys[:3])
        metrics[keys[3]]['deciles'][-1]=89.96
        self.assertEqual(select(),keys[:4])
        metrics[keys[3]]['thin']=.22
        self.assertEqual(select(),keys[:3])

    def test_peak_and_typical_finish_are_robust_to_a_single_outlier(self):
        times = {105000:1,90500:2,91100:6,95500:7,89000:1,90900:3}
        self.assertEqual(median_finish(times,20),91.1)
        self.assertEqual(fast_decile(times,20),89.75)
        self.assertEqual(median_finish({91000:2,93000:2},4),92.)
        self.assertEqual(median_finish({90000:4,92000:5},9),92.)
        with self.assertRaises(ValueError):
            median_finish(times,21)

    def test_common_histograms_count_outliers_even_when_median_is_unchanged(self):
        times = [{90500:1,91001:8,94000:1},{91000:10}]
        a,b = {},{}
        finish_profiles([a,b],times,10)
        for r in (a,b):
            self.assertLessEqual(len(r['finishBins']['counts']),128)
            self.assertEqual(sum(r['finishBins']['counts']),10)
            self.assertEqual(r['finishBins']['start'],90500)
        self.assertEqual(a['finishBins']['width'],b['finishBins']['width'])
        self.assertEqual(a['finishBins']['counts'][-1],1)
        self.assertEqual((a['p10'],a['medianTime'],a['p90']),(90.5,91.001,91.001))
        self.assertEqual(b['p10'],b['p90'])

    def test_keep_distinct_competitive_builds_within_confirmation_budget(self):
        keys = list(range(8))
        scores = {i:-i*.001 for i in keys}
        scores[7] = -.08
        # 4 duplicates the first, 5 and 6 share exactly the same results.
        heat = SimpleNamespace(team=False,draws=100,masks={i:(v,0) for i,v in
            enumerate((0,255,511,1023,0,63<<16,63<<16,63<<25))})
        self.assertEqual(cm_options(keys,scores,heat,2700*5,1),keys[:4])
        self.assertEqual(cm_options(keys,scores,heat,2700*9,0),[0,1,2,3,5])
        self.assertEqual(keys,list(range(8)))
        heat.team = True
        self.assertEqual(cm_options(keys,scores,heat,2700*9,0),keys[:4])
        heat.team = False
        heat.draws = 50
        self.assertEqual(cm_options(keys,scores,heat,2700*9,0),keys[:4])

    def test_field_specialist_must_be_plausible_in_base_case(self):
        keys = [(i,) for i in range(6)]
        values = dict(zip(keys,[1.,.999,.998,.997,.98,.8]))
        metrics = {k:dict(mean=90.,fast=89.,slow=91.,empty=0.) for k in keys}
        prices = {k[0]:120 for k in keys}
        panel = {k:dict(traffic=v) for k,v in zip(keys,[1.,1.,1.,1.,1.07,1.5])}
        self.assertEqual(custom_options(keys,values,metrics,[panel],prices,3),keys[:3])
        self.assertEqual(custom_options(keys,values,metrics,[panel],prices,4),keys[:3]+[keys[4]])
        self.assertEqual(custom_options(keys,values,metrics,[],prices,6),keys[:4])
        prices[4] = 1
        values[keys[4]] = .985
        self.assertEqual(custom_options(keys,values,metrics,[],prices,6),keys[:4])

    def test_runner_and_team_splits_ignore_both_allies_and_reverse(self):
        allies = [dict(strategy=4,debuffer=True)]*2
        early = allies+[dict(strategy=i) for i in (5,2,1,1,3,4)]
        late = allies+[dict(strategy=i,debuffer=i==3) for i in (1,2,3,3,4,4)]
        for personal,roles in ((True,True),(False,False)):
            rows = FieldSplits()
            for _ in range(100):
                rows.add(early,[(1,0),(1,2)],[(0,1)],personal,roles)
                rows.add(late,[(0,4),(1,0)],[(0,1)],personal,roles)
            result = rows.compare(0,1,200)
            self.assertEqual(result['front'],[100,100*personal,0,0,100])
            self.assertEqual(rows.compare(1,0,200)['late'],[100,100,0,0,100*personal])
            if roles:
                self.assertEqual(result['several'],result['late'])
                self.assertEqual(result['none'],result['front'])
            else:
                self.assertNotIn('none',result)
            self.assertFalse(rows.compare(0,1,201))
            rows.add(early[2:],[],[],personal,roles)
            self.assertFalse(rows.compare(0,1,200))

    def test_small_groups_are_hidden(self):
        split = FieldSplits()
        split.counts.update(front=99,late=300)
        self.assertFalse(split.compare(0,1,399))

    def test_balanced_endurance_discount_tapers_with_early_fades_and_field_risk(self):
        def loss(distance,rate=.2,empty=.1,priority='balanced'):
            return corroborated_loss(rate,empty,priority,
                dict(spent=distance*empty,critical=empty if distance>=60 else 0.))
        self.assertLess(loss(1),loss(45))
        self.assertLess(loss(45),loss(95))
        self.assertAlmostEqual(loss(95),.042)
        self.assertAlmostEqual(loss(1,1),.042)
        self.assertLess(loss(1),loss(1,.8))
        self.assertLessEqual(loss(5),loss(5,empty=.3))
        self.assertEqual(loss(100,0.),0.)
        for mode in ('reliable','upside'):
            self.assertEqual(loss(1,priority=mode),loss(100,priority=mode))

    def test_extra_stamina_cost_requires_two_indicators_and_is_bounded(self):
        for rate,empty in ((0.,.4),(.8,.01),(.01,.2)):
            self.assertEqual(corroborated_loss(rate,empty,'reliable'),0.)
        for risk,cap in [('upside',.008),('balanced',.042),('reliable',.06)]:
            self.assertAlmostEqual(corroborated_loss(.035,.9,risk),cap/2)
            self.assertAlmostEqual(corroborated_loss(.9,.035,risk),cap/2)
            self.assertAlmostEqual(corroborated_loss(1.,1.,risk),cap)
