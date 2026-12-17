"""No worker, game, or network required to exercise the Custom decision path."""
from itertools import combinations
from pathlib import Path
import random
import sys
from types import SimpleNamespace
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'desktop'))
import advisor_solo_evidence as evidence
import advisor_solo_search as solo
import advisor_solo_proposals as proposals
import advisor_solo_links as links
from advisor_solo_position import traffic_shifts, opportunity
import advisor_solo_space as space
import advisor_solo_value as value
import advisor_time_trial as trial
from advisor_custom import custom_shop
from advisor_settings import configure
from advisor_solo_context import SoloContext, course_constraints, course_limits, effective_stat, possible
from advisor_solo_pack import Pack, affinities, positions, preferences, roster_probability, popularity_probability, lineup, spread
from career_advisor import matching_search, comparison_variants
from game_race_data import offline_projection
from sandbox_inputs import APTITUDE_KEYS


TRACK = dict(raceTrackId=10005,surface=1,turn=1,distance=1600,distanceType=2,
             corners=[dict(start=600,length=300),dict(start=900,length=250)],
             straights=[dict(start=0,end=600),dict(start=1150,end=1600)],slopes=[])
COURSE = dict(courseId=123,season=2,weather=1,time=2,ground=1,grade=100)


def params(**kwargs):
    return dict(dict(kind='custom',goal='time',mood=5,stress=0,course=COURSE,
                     seed=2971,optimize=True,budget=40000,locked=[],excluded=[]),**kwargs)


class Runs:
    """A fixed three-recovery dependency with an exactly known interaction."""
    def __init__(self):
        self.refs = SimpleNamespace(course_data={'123':TRACK})
        self.random = random.Random(8769)
        self.done = self.next = 0
        self.calls = []

    def draws(self,n):
        self.next += n
        return range(self.next-n,self.next)

    def race(self,runner,seeds,stress=None):
        if not 1<=len(seeds)<=512:
            raise ValueError('Worker packet size exceeded.')
        ids = set(solo.inventory(runner))
        self.calls.append((ids,seeds,stress))
        self.done += len(seeds)
        events = {i:1. for i in ids if i not in (110061,900201,201631)}
        if 110061 in ids and {200352,200382,201571}<=ids:
            events[110061] = 49.
        gain = .35*(110061 in events)+.03*(200432 in ids)+.08*(200431 in ids)+.11*(100201111 in ids)
        return [(90+seed%5/10-gain,stress!=0 and 200352 not in ids,events) for seed in seeds]


class SoloProtocolTests(unittest.TestCase):
    def test_recovery_panel_counts_only_observed_full_spurt_deficits(self):
        from advisor_solo_health import RecoveryPanel
        rows = trial.TrialRows()
        rows.health = [(5,-1),(-.5,-1),(-2,-1),(-8,40)]
        rows.extend([(80,False,{})]*3+[(90,True,{})])
        panel = RecoveryPanel([5.5,1.5,1.5,None])
        panel.add(rows[:2])
        self.assertEqual(panel.result(4),{})
        panel.add(rows[2:])
        self.assertEqual(panel.result(4),dict(n=4,short=3,amounts=[
            dict(hp=1.5,covered=1,useful=.875),dict(hp=5.5,covered=2,useful=2.)]))
        old = RecoveryPanel([5.5])
        old.add(list(rows))
        self.assertEqual(old.result(4),{})

    def test_recovery_requires_fixed_early_self_heal_and_a_clean_control(self):
        from advisor_solo_health import early_recovery
        heal = dict(type=9,targetType=1,rawValue=550)
        effect = dict(hp=5.5,multi=0)
        ctx = SimpleNamespace(effect=lambda _:effect,intervals={1:[(300,900)]},
            course=TRACK,branches={1:[dict(effects=[heal])]})
        self.assertEqual(early_recovery(ctx,1),5.5)
        rows = trial.TrialRows()
        rows.extend([(80,False,{}),(80,False,{})])
        rows.health = [(6,-1),(3,-1)]
        control = rows[:]
        control.health = [(1,-1),(-2,-1)]
        for changed,restored in (([],[]),([2],[]),([],[3])):
            check = evidence.Removal(1,1,changed,restored,[],ctx)
            check.add(rows,control)
            item = check.finish()
            if changed or restored:
                self.assertNotIn('recovery',item)
            else:
                self.assertEqual(item['recovery']['short'],1)
        for key,val in [('valueUsage',8),('targetType',2),('additionalActivateType',1),('rawValue',150)]:
            ctx.branches[1] = [dict(effects=[{**heal,key:val}])]
            self.assertIsNone(early_recovery(ctx,1))
        ctx.branches[1] = [dict(effects=[heal])]
        effect['multi'] = 1
        self.assertIsNone(early_recovery(ctx,1))
        effect['multi'] = 0
        ctx.intervals[1] = [(900,1500)]
        self.assertIsNone(early_recovery(ctx,1))

    def test_best_alternatives_match_every_grouped_purchase_in_value_order(self):
        # Include tied and negative values, a free skill and two tiers.
        rows = [dict(id=i,group=g,price=c) for i,g,c in
                [(7,1,2),(9,1,3),(2,2,1),(5,3,0),(3,4,4),(6,5,10)]]
        values = {7:2.,9:3.,2:1.,5:0.,3:-1.,6:9.}
        for budget in range(7):
            expected = set()
            for size in range(len(rows)+1):
                for subset in combinations(rows,size):
                    if sum(c['price'] for c in subset)<=budget and len({c['group'] for c in subset})==size:
                        expected.add(tuple(sorted(c['id'] for c in subset)))
            actual = list(proposals.alternatives(rows,budget,values))
            self.assertEqual(set(actual),expected)
            self.assertEqual(len(actual),len(expected))
            scores = [sum(values[i] for i in ids) for ids in actual]
            self.assertEqual(scores,sorted(scores,reverse=True))

    def test_current_heat_can_revise_a_pilot_without_learning_the_baseline(self):
        prior = {1:.05,2:.03,3:.02,4:.01}
        scores = {(1,2):-.02,(1,3):.04,(1,2,3):.03,(1,):0.}
        fitted = proposals.fitted(scores,prior)
        shifted = proposals.fitted({k:v-90 for k,v in scores.items()},prior)
        self.assertEqual((fitted[1],fitted[4]),(.05,.01))
        self.assertGreater(fitted[3],fitted[2])
        self.assertGreater(prior[2],prior[3])
        for i,v in fitted.items():
            self.assertAlmostEqual(v,shifted[i])

    def test_roll_schedule_is_shared_without_equipping_placeholders(self):
        a,b = [dict(uma=dict(skills=[dict(id=i) for i in bag])) for bag in ((99,1,11),(1,3,99))]
        x,y = trial.matched([a,b])
        self.assertIs(x['_soloRolls'],y['_soloRolls'])
        self.assertEqual(y['_soloRolls'],[1,3,11,99])
        self.assertEqual((solo.inventory(x),solo.inventory(y)),([99,1,11],[1,3,99]))
        self.assertNotIn('_soloRolls',a)
        self.assertNotIn('_soloRolls',b)
        self.assertEqual(trial.matched([a]),[a])

    def test_checked_compact_packet(self):
        raw = dict(nativeSolo=True,solo=[82.31,False,3,200352,1.23,15,0.])
        self.assertEqual(trial.summary(raw,3),(82.31,False,{200352:1.23,15:0.}))
        self.assertEqual(trial.summary(dict(nativeSolo=False,solo=[90,True,3]),3),(90,True,{}))
        for payload in (None,[],[82,False,3,7],[float('nan'),False,3],[True,False,3],
                        [82,False,4],[82,True,3,7,1,7,5],[82,False,3,7,140],
                        [82,0,3],[82,False,3,7,float('inf')]):
            with self.subTest(payload=payload),self.assertRaises(ValueError):
                trial.summary(dict(raw,solo=payload),3)
        with self.assertRaises(ValueError):
            trial.summary(dict(raw,nativeSolo=1),3)

    def test_matched_target_is_frozen_and_reverses_without_counting_the_prefix(self):
        benchmark = trial.PaceTarget()
        def block(*times):
            return [(t,False,{}) for t in times]
        prefix = block(*([80.]*64+[81.]*64))
        benchmark.add([prefix+block(79.,81.),prefix+block(80.,79.)])
        benchmark.add([block(80.,81.,79.),block(80.2,81.,82.)])
        self.assertEqual(benchmark.compare(0,1),dict(ms=80000,n=5,both=1,only=2,other=1))
        self.assertEqual(benchmark.compare(1,0),dict(ms=80000,n=5,both=1,only=1,other=2))

    def test_adaptive_blocks_match_one_pass_including_tail_and_activation_time(self):
        rows = trial.TrialRows()
        for k in range(141):
            rows.record((85.+k/100,k%4==0,{1:3.} if k%2 else {2:4.}),
                        dict(finishHp=k*5,reserve=2.,emptyAt=29. if k%4==0 else -1.,
                             splits=[2.,3.,4.,5.]))
        acc = solo.Measurements().add(rows[:93])
        self.assertIn('thin',acc.metrics(True))
        self.assertEqual(acc.add(rows[93:]).metrics(True),solo.summary(rows,curves=True))

    def test_close_contenders_protect_specialists_and_ignore_distant_outliers(self):
        keys = list(range(54))
        scores = {i:-.003*i for i in keys}
        summary = {k:dict(mean=1,fast=1,slow=1,empty=.1) for k in keys}
        summary[11]['fast'] = .9
        summary[12]['empty'] = 0.
        summary[26]['fast'] = .7
        narrow = solo.close_contenders(keys,scores,summary,{})
        self.assertIn(11,narrow)
        self.assertIn(12,narrow)
        self.assertNotIn(26,narrow)
        self.assertLess(len(narrow),len(solo.close_contenders(keys,scores,summary,{2:.05})))
        self.assertEqual(len(solo.close_contenders(keys,dict.fromkeys(keys,0.),summary,{})),32)

    def test_adaptive_heat_preserves_roll_slots_and_obeys_budget(self):
        fake = SimpleNamespace(previous_heat=(100,{}),params=dict(budget=40000,search={}),
            pack=SimpleNamespace(shape='mixed'),prices={},portfolio=None,contenders={},
            candidates={},precision=lambda v:v,score=lambda k,r,m:-m['mean'])
        keys = [(i,) for i in range(20)]
        fake.prices = {k[0]:1 for k in keys}
        fake.candidates = {k:dict(uma=dict(skills=[dict(id=k[0])])) for k in keys}
        calls = []
        seeds = iter(range(5000))
        def race(runner,block):
            i = runner['uma']['skills'][0]['id']
            self.assertEqual(runner['_soloRolls'],list(range(20)))
            calls.append((i,block))
            return [(70.+i*.01,False,{})]*len(block)
        fake.trials = SimpleNamespace(race=race,draws=lambda n:[next(seeds) for _ in range(n)])
        keep = solo.Search.heat(fake,keys,3000)
        self.assertLess(len(keep),len(keys))
        self.assertEqual(set(keep),set(fake.previous_heat[1]))
        self.assertLessEqual(sum(len(s) for i,s in calls),3000)
        self.assertFalse(set(calls[0][1]).intersection(calls[-1][1]))
        self.assertEqual(len(calls),len(keys)+len(keep))
        self.assertGreater(fake.previous_heat[0],150)
        self.assertEqual(fake.params['search']['refined'],len(keep))
        self.assertLessEqual(fake.previous_heat[0],512)
        # A small shop can hit the worker limit on the very first block.
        # Keep all builds and send the balance to fresh confirmation.
        calls.clear()
        seeds = iter(range(512))
        fake.params['search'] = {}
        full = solo.Search.heat(fake,keys,512*len(keys))
        self.assertEqual(len(full),len(keys))
        self.assertNotIn('refined',fake.params['search'])
        self.assertEqual(len(calls),len(keys))
        self.assertEqual(fake.previous_heat[0],512)

    def test_solo_finish_reserve_keeps_zero_and_slices(self):
        rows = trial.TrialRows()
        for v in (0,60,10000):
            rows.record((90.,False,{}),dict(finishHp=v))
        self.assertEqual(rows[:2].finish_hp,[0,60])
        for value in (True,1.5,10001,-2,None):
            with self.assertRaises(ValueError):
                rows.record((90.,False,{}),dict(finishHp=value))

    def test_first_spurt_budget_and_empty_location(self):
        rows = trial.TrialRows()
        for margin,left in [(0.,59.9),(3.,-1.),(-2.,60.),(-3.,0.)]:
            rows.record((80.,left>=0,{}),dict(reserve=margin,emptyAt=left))
        merged = trial.Health().add(rows[:1]).add(rows[1:]).result(4)
        self.assertEqual(merged,solo.summary(rows)['health'])
        self.assertEqual((merged['full'],merged['critical'],merged['late']),(.5,.25,.5))
        self.assertAlmostEqual(merged['margin'],-.5)
        self.assertAlmostEqual(merged['gap'],-1.25)
        self.assertIsNone(trial.Health().add(rows).result(5))
        self.assertIsNone(solo.summary(list(rows))['health'])
        other = trial.TrialRows()
        for _ in rows:
            other.record((81.,True,{}),dict(reserve=-2.,emptyAt=137.))
        removal = evidence.Removal(1,1,[1],[],[])
        removal.add(rows[:2],other[:2])
        removal.add(rows[2:],other[2:])
        result = removal.finish()
        self.assertEqual((result['fullSpurt'],result['withoutSpurt']),(2,0))
        self.assertEqual((result['earlyEmpty'],result['withoutEarly']),(1,4))

    def test_elapsed_splits_pair_the_same_draw_and_stream(self):
        full, control = trial.TrialRows(), trial.TrialRows()
        for j in range(4):
            for rows, shift in [(full,0.),(control,.04)]:
                rows.record((96.+j+shift,False,{}),
                            dict(reserve=3.,emptyAt=-1,splits=[8.,40.+j-shift,64.+j,80.+shift]))
        health = trial.Health().add(full[:3]).add(full[3:]).result(4)
        self.assertEqual(health['times'], [8.,41.5,65.5,80.])
        self.assertEqual(health['width'], [0.,1.25**.5,1.25**.5,0.,1.25**.5])
        test = evidence.Removal(1,1,[],[],[])
        test.add(full[:2],control[:2])
        test.add(full[2:],control[2:])
        delta = test.finish()
        points = delta['checkpoints']
        self.assertEqual(len(points),4)
        for point,expected in zip(points,[0.,-.04,0.,.04]):
            self.assertAlmostEqual(point['value'],expected)
            self.assertAlmostEqual(point['se'],0.)
        self.assertAlmostEqual(delta['value'],.04)
        missing = evidence.Checkpoints()
        missing.add(full,control[:2])
        missing.add(full[2:],list(control[2:]))
        self.assertEqual(missing.result(4),{})

    def test_invalid_or_missing_solo_splits(self):
        for sequence in [[],None,{},[8.,20.,40.],[-1,20.,40.,60.],[False,20.,40.,60.],
                         [8.,20.,20.,60.],[8.,20.,2.,60.],[8.,20.,40.,80.],
                         [8.,20.,float('nan'),60.],[8.,20.,40.,float('inf')]]:
            with self.subTest(sequence=sequence), self.assertRaisesRegex(ValueError,'checkpoint'):
                trial.TrialRows().record((80.,False,{}),dict(splits=sequence))
        rows = trial.TrialRows()
        rows.record((80.,False,{}),dict(reserve=0.,emptyAt=-1))
        self.assertNotIn('times',trial.Health().add(rows).result(1))

    def test_invalid_or_missing_stamina_readings(self):
        rows = trial.TrialRows()
        for invalid in [dict(reserve=0),dict(emptyAt=-1),dict(reserve=1000,emptyAt=-1),
                        dict(reserve=float('nan'),emptyAt=-1),dict(reserve=0,emptyAt=False),
                        dict(reserve=2,emptyAt=-.2),dict(reserve=1,emptyAt=0)]:
            with self.assertRaises(ValueError):
                rows.record((79.,False,{}),invalid)
        rows.record((79.,False,{}),{})
        self.assertEqual(len(rows),1)
        self.assertIsNone(trial.Health().add(rows).result(1))

    def test_repeat_search_only_reuses_purchases_for_unchanged_rules(self):
        from career_advisor import repeat_candidates
        p = params(keepGold=[11],locked=[2],excluded=[8],buildOrder=['Build B','Build A','Build C'])
        saved = dict(phase='complete',params=p,rows=[dict(label='Build '+k,ids=[2,i]) for k,i in zip('ABC',[1,3,4])])
        self.assertEqual(repeat_candidates(saved,dict(p,seed=18)),[[2,3],[2,1]])
        for change in (dict(locked=[]),dict(excluded=[7]),dict(keepGold=[]),dict(budget=80000),
                       dict(course={}),dict(fieldSize=6),dict(optimize=False),dict(kind='cm')):
            self.assertEqual(repeat_candidates(saved,dict(p,**change)),[])
        self.assertFalse(repeat_candidates(dict(saved,params=dict(p,optimize=False)),p))

    def test_different_race_settings_never_match(self):
        p = params(pack='mixed',risk='balanced',soloModel=solo.VERSION)
        saved = dict(phase='complete',params=p)
        self.assertTrue(matching_search(saved,p))
        for edit in (dict(strength='stronger'),dict(debuffers=0),dict(debuffers=1),dict(lineup=[1]+[0]*7),dict(fieldSize=12),dict(allyCount=1),dict(pack='alone'),dict(risk='upside'),dict(soloModel='old'),dict(stress=1),dict(kind='cm')):
            self.assertFalse(matching_search(saved,dict(p,**edit)))
        for pack,risk in [('no','balanced'),('front',0),([],None)]:
            with self.assertRaises(ValueError):
                preferences(pack,risk)

    def test_stamina_pressure_never_counts_allies_or_fixed_hp_hits(self):
        for options in [dict(debuffers=-1),dict(debuffers=5),dict(debuffers=True),dict(debuffers=1.5),
                        dict(debuffers='1'),dict(pack='alone',debuffers=0),dict(stress=1,debuffers=1),
                        dict(fieldSize=4,allyCount=2,debuffers=2)]:
            with self.subTest(options=options),self.assertRaisesRegex(ValueError,'debuffer'):
                solo.settings(params(**options))
        for count in [0,1,4]:
            p = params(debuffers=count)
            solo.settings(p)
            self.assertEqual(count,p['debuffers'])
        unknown = params(debuffers=None)
        solo.settings(unknown)
        self.assertNotIn('debuffers',unknown)

    def test_relative_strength_setting(self):
        for value in (None,True,{},0,'Strong','default'):
            with self.subTest(value=value),self.assertRaises(ValueError):
                solo.settings(params(strength=value))
        for options,expected in [(params(strength=v),v) for v in ('weaker','typical','stronger')]+[
                (params(pack='alone',strength='stronger'),'typical'),(params(),'typical')]:
            solo.settings(options)
            self.assertEqual(options['strength'],expected)

    def test_fixed_and_partial_pack_calculation(self):
        prior = (.25,)*4
        all_set = (5,1,1,2,2,2,3,4)
        self.assertEqual(roster_probability('running_style_count_same_rate>=40',1,prior,all_set),1.)
        self.assertEqual(roster_probability('running_style_count_same<=1',1,prior,all_set),0.)
        # One of two Auto slots must be a front runner and the other an end closer.
        slots = (1,2,3,3,3,3,0,0)
        condition = 'running_style_count_nige_otherself>=2&running_style_count_oikomi_otherself>=1'
        self.assertAlmostEqual(roster_probability(condition,1,prior,slots),.125)
        self.assertAlmostEqual(roster_probability('running_style_count_same<=1',4,prior,slots),.75**2)
        self.assertAlmostEqual(roster_probability('post_number==8',2,prior,slots),2/9)
        for phase in spread(1,prior,slots):
            self.assertAlmostEqual(sum(phase),1)
        self.assertLess(positions('order==1',1,prior,(1,)*8),positions('order==1',1,prior,(4,)*8))
        for invalid in [[],[1]*9,0,[True]+[0]*7,[None]*8,'00000000',[6]*8,[-1]*8,[[0]]*8]:
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                lineup(invalid)
        for pack,slots in [('alone',[1]*8),('mixed',[0]*8)]:
            opt=params(pack=pack,lineup=slots)
            solo.settings(opt)
            self.assertNotIn('lineup',opt)

    def test_expected_field_uses_actual_posts_rank_rounding_and_counts(self):
        from advisor_solo_pack import field_settings, posts, feasible_ranks, post_count
        self.assertEqual(posts(6),(1,2,3,4,5,6))
        self.assertEqual(posts(9),(1,2,3,4,5,6,7,8,8))
        self.assertEqual(posts(12),(1,2,3,4,5,5,6,6,7,7,8,8))
        self.assertEqual(posts(18),(1,1,2,2,3,3,4,4,5,5,6,6,7,7,7,8,8,8))
        self.assertEqual(field_settings(2),(2,0))
        self.assertEqual(field_settings(12),(12,2))
        self.assertEqual(field_settings(6,0),(6,0))
        for size in range(2,19):
            for peers in (lineup(None,size),tuple([1,5,2,3,4,0][j%6] for j in range(size-1))):
                mix=(.25,)*4
                for p in spread(1,mix,peers):
                    self.assertEqual(len(p),size)
                    self.assertAlmostEqual(sum(p),1.)
                self.assertAlmostEqual(positions('order_rate<=50',2,mix,peers),
                                      positions('order<='+str((size+1)//2),2,mix,peers))
                self.assertAlmostEqual(popularity_probability('popularity==1',size),1/size)
                self.assertEqual(len(peers),size-1)
                post='post_number==7'
                self.assertAlmostEqual(roster_probability(post,1,mix,peers),posts(size).count(7)/size)
                self.assertEqual(post_count(post,size),posts(size).count(7))
            self.assertAlmostEqual(roster_probability('running_style_count_same<=1',2,mix,lineup(None,size)),.75**(size-1))
        self.assertFalse(feasible_ranks('order>=3&order_rate<=40',6))
        self.assertTrue(feasible_ranks('order>=3&order_rate<=40',7))
        self.assertTrue(feasible_ranks('order>=3&order_rate<=40@unknown==1',2))
        self.assertFalse(feasible_ranks('near_count>=3',3))
        self.assertFalse(feasible_ranks('order_rate_in20_continue==1',2))
        for opt in [dict(fieldSize=i) for i in (None,1,19,3.4,True,'12')]+[
                dict(fieldSize=3,allyCount=2),dict(allyCount=-1),dict(allyCount=3),
                dict(allyCount=False),dict(fieldSize=12,lineup=[2]*8)]:
            with self.subTest(opt=opt), self.assertRaises(ValueError):
                solo.settings(params(**opt))

    def test_setup_preview_matches_live_strategy_estimates(self):
        from advisor_solo_pack import field_preview,expected
        grades = {'a':list('AGAAGGAGGG'),'b':list('AGAAAGGAAG')}
        preview = field_preview(TRACK,grades)
        self.assertEqual(preview['outfits'],2)
        self.assertEqual(set(preview['profiles']),{'mixed','front','late'})
        ctx = SimpleNamespace(course=TRACK,known={},base={'style':2},field_size=5)
        for shape,mix in preview['profiles'].items():
            self.assertAlmostEqual(sum(mix),1)
            for slots in ((0,0,0,0),(5,1,3,0),(1,5,2,4)):
                pack = Pack(ctx,grades,shape,slots,1)
                self.assertEqual(expected(slots,mix),pack.mix)

    def test_aptitudes_and_rank_boundaries(self):
        viable = list('AGAAGGAGGG')
        unsuitable = list('GAAGGGGGGA')
        count,mix = affinities(TRACK,dict(a=viable,b=unsuitable,c='bad',d=['A']))
        self.assertEqual(count,2)
        self.assertGreater(mix[0],mix[3])
        self.assertAlmostEqual(sum(mix),1.)
        self.assertEqual(affinities(TRACK,{}),(0,(.25,)*4))
        band = positions('order_rate<=40',1,mix)
        self.assertAlmostEqual(band,positions('order<=4',1,mix))
        self.assertAlmostEqual(band,positions('order<=4@order<=3',1,mix))
        self.assertLess(positions('order<=4',4,mix),band)
        self.assertEqual(positions('order>9',1,mix),0)

    def test_combinations_do_not_assume_activations_are_certain(self):
        self.assertEqual(links.at_least([1.,1.],3),0)
        self.assertEqual(links.at_least([],0),1)
        self.assertAlmostEqual(links.at_least([.8,.5,.1],2),.45)
        self.assertAlmostEqual(links.at_least([1.,.6,.6,.6],3),.648)

    def test_joint_roster_conditions(self):
        mix = (.25,)*4
        def prob(cond):
            return roster_probability(cond,1,mix)
        self.assertAlmostEqual(prob('running_style_count_same==1'),.75**8)
        self.assertAlmostEqual(prob('running_style_count_nige_otherself==0'),.75**8)
        self.assertAlmostEqual(prob('post_number==8'),2/9)
        self.assertAlmostEqual(prob('post_number==1@post_number==1'),1/9)
        self.assertAlmostEqual(prob('post_number>=7&running_style_count_same==1'),.75**8/3)
        self.assertAlmostEqual(prob('running_style_count_sashi_otherself==0&running_style_count_senko_otherself==0'),.5**8)
        self.assertIsNone(prob('phase==1@post_number==2'))

    def test_popularity_branches_share_the_same_lottery(self):
        self.assertAlmostEqual(popularity_probability('popularity>=4'),2/3)
        self.assertAlmostEqual(popularity_probability(
            'popularity<=3&random_lot==15@popularity>=4&random_lot==30'),.25)
        self.assertAlmostEqual(popularity_probability(
            'popularity<=6&random_lot==30@popularity>=4&random_lot==60'),.5)
        self.assertIsNone(popularity_probability('order_rate<=40&popularity<=3'))
        self.assertIsNone(popularity_probability('popularity<=3@phase==2'))

    def test_budgeted_capacity_including_upgrades(self):
        rng = random.Random(1050)
        for _ in range(32):
            rows = [dict(id=i,group=i//2,price=rng.randint(1,10)) for i in range(10)]
            n = rng.randint(0,4)
            money = rng.randint(5,22)
            upgrades = {0,1}
            expected = {tuple(r['id'] for r in group)
                for size in range(1,6) for group in combinations(rows,size)
                if len({r['group'] for r in group})==size
                and sum(r['group'] not in upgrades for r in group)<=n
                and sum(r['price'] for r in group)<=money}
            self.assertEqual(set(space.lists(rows,money,n,upgrades)),expected)
            self.assertEqual(int(space.space(rows,money,n,upgrades,[])['legal']),len(expected))
            self.assertEqual(int(space.space(rows,money,n,upgrades,[1])['legal']),1+len(expected))
        big = [dict(id=i,group=i,price=25) for i in range(360)]
        self.assertTrue(space.space(big,99999,99,{},[])['atLeast'])
        self.assertEqual(space.coverage(big,99999,1,{}).total,0)
        self.assertEqual(space.coverage(big[:4],99999,1,{0}).total,3)

    def test_mood_sensitive_power_thresholds(self):
        # Each boundary matches the first Power that activated Solid Steps
        # in the pinned worker, from Awful through Great.
        for mood,minimum in enumerate((1042,1021,1000,981,962),1):
            self.assertLess(effective_stat(minimum-1,mood),1000)
            self.assertGreaterEqual(effective_stat(minimum,mood),1000)
        self.assertEqual(effective_stat(1301,3),1250)
        with self.assertRaises(ValueError):
            effective_stat(1190,True)
        runner = dict(strategy=1,uma=dict(stats=dict(power=962)))
        great = course_constraints(TRACK,COURSE,runner,5)
        normal = course_constraints(TRACK,COURSE,runner,3)
        self.assertTrue(possible(dict(condition='base_power>=1000&motivation==5'),great))
        self.assertFalse(possible(dict(condition='base_power>=1000'),normal))

    def test_known_course_rules_keep_alternatives(self):
        runner = dict(strategy=1,uma=dict(stats=dict(power=1050)))
        known = course_constraints(dict(TRACK,corners=[]),COURSE,runner)
        for clause in ('running_style==2','slope==1','up_slope_random==1','is_basis_distance==0',
                       'is_dirtgrade==1','weather>1','corner!=0','is_finalcorner==1','base_power>=1200'):
            self.assertFalse(possible(dict(condition=clause),known))
            self.assertTrue(possible(dict(condition=clause+'@running_style==1&order==2'),known))
            self.assertFalse(possible(dict(condition='order==1',precondition=clause),known))
        self.assertTrue(possible(dict(condition='new_predicate==3'),known))

    def test_drivers_sum_to_the_decision_and_risk_is_monotone(self):
        weights = dict(mean=.4,fast=.1,slow=.2,empty=-.3,ready=.2,other=.5)
        mean = dict(mean=91,fast=90,slow=92,empty=.12)
        for pack in ('mixed','alone'):
            for risk in ('reliable','balanced','upside'):
                def score(m):
                    terms = dict(mean=-m['mean'],fast=-m['fast'],slow=-m['slow']*.4,
                                 empty=m['empty']*.4,ready=.2,other=.5)
                    x = value.contributions(m,pack,risk,terms,weights)
                    v = value.utility(m,pack,risk,terms,weights)
                    self.assertAlmostEqual(sum(x.values()),v)
                    return v
                for key in mean:
                    self.assertLessEqual(score(dict(mean,**{key:mean[key]+.07})),score(mean))
                if risk=='reliable':
                    self.assertLess(score(dict(mean,empty=.2)),score(mean))
                elif risk=='upside':
                    self.assertGreater(score(dict(mean,fast=89)),score(mean))
        self.assertEqual(value.reasons(dict(mean=.2,lead=.5),dict(mean=.4,lead=.3)),['lead'])


class SoloCheckoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.master = offline_projection()
        cls.metadata = cls.master['skills']
        cls.career = dict(cls.master['career'],aptitudes=cls.master['localCatalog']['aptitudes'])

    def shop(self,offers=(200352,200382,201571),budget=500,learned=(),suzuka=False,completed=(),skip=()):
        card,unique = (100201,100021) if suzuka else (100602,110061)
        uma = dict(cardId=card,stats=dict(speed=1400,stamina=625,power=1100,guts=580,wisdom=1134),
                   aptitudes=dict.fromkeys(APTITUDE_KEYS,'A'),
                   skills=[dict(id=unique,level=5)]+[dict(id=i,level=1) for i in learned])
        source = dict(uma=uma,strategy=1,fast=False,budget=budget,rank=5,completed=list(completed),
                      offers=[dict(id=i,hint=0,white=0) for i in offers])
        shop = custom_shop(source,self.master,self.metadata)
        # The shop preparation only reads the alternatives of an engine definition.
        definitions = {i:dict(alternatives=v['branches']) for i,v in self.metadata.items()}
        return configure(shop,{},self.career,self.metadata,definitions,COURSE,TRACK,skip)

    def evaluate(self,shop,options):
        sim = Runs()
        rows,scores = trial.evaluate(sim,shop,self.career,self.metadata,options,[],{},lambda *_:None)
        self.assertLessEqual(sim.done,options['budget'])
        self.assertLess(options['budget']-sim.done,2*len(rows))
        self.assertTrue(all(row['samples']>=2 for row in rows))
        self.assertTrue(all(row['cost']<=shop['budget'] for row in rows))
        return sim,rows,scores

    def test_stamina_tie_requires_two_consistent_signals_at_each_exposure(self):
        health = dict(full=.98,width=[.1]*5)
        slower = dict(label='L',samples=1024,health=health,empty=65,fastDecile=80.,medianTime=81.,slowDecile=82.)
        quicker = dict(slower,label='Q',empty=30,fastDecile=79.99,medianTime=80.99,slowDecile=81.97,
                       soloAgainst={'L':dict(delta=-.021,margin=.008)})
        def check(candidate=quicker,second=.31,count=None):
            def risk(label):
                return dict(count=count,estimates=[.58,.61] if label=='L' else [.44,second],errors=[.05,.08])
            return solo.reserve_tiebreak(slower,candidate,risk)
        self.assertIsNone(check())
        self.assertEqual(check(count=0),dict(against='L',gain=21,reduction=14,count=0,checks=1))
        self.assertEqual(check(count=1)['reduction'],30)
        for change in (dict(health=None),dict(empty=66),dict(slowDecile=82.01),dict(samples=64),
                       dict(health=dict(health,full=.96)),dict(soloAgainst={'L':dict(delta=-.02,margin=.03)})):
            self.assertIsNone(check(dict(quicker,**change),count=0))
        def risk(label):
            return dict(count=None,estimates=[.68,.61] if label=='L' else [.44,.4],errors=[.05,.08])
        self.assertEqual(solo.reserve_tiebreak(slower,quicker,risk),
                         dict(against='L',gain=21,reduction=21,count=None,checks=2))

    def test_only_resolve_close_calls_with_matched_pace_and_diminishing_returns(self):
        slow = dict(label='A',ids=[1,2],fastDecile=89.,p10=89.5,medianTime=90.,
                    p90=90.5,slowDecile=91.,empty=10,samples=1000)
        pair = dict(delta=-.03,margin=.01,faster=680,slower=235)
        fast = dict(slow,label='B',ids=[1,3],fastDecile=88.97,p10=89.46,medianTime=89.95,
                    p90=90.47,slowDecile=90.98,soloAgainst={'A':pair})
        measured = {2:(.08,.04)}
        self.assertTrue(solo.pace_tiebreak(slow,fast,measured))
        for estimates in ({},{1:(.12,.03)},{2:(.04,.03)},measured | {3:(.08,.05)}):
            self.assertFalse(solo.pace_tiebreak(slow,fast,estimates))
        for change in (dict(p10=89.5),dict(slowDecile=91.1),dict(empty=21),dict(samples=125),
                       dict(soloAgainst={}),dict(soloAgainst={'A':dict(pair,margin=.04)}),
                       dict(soloAgainst={'A':dict(pair,faster=510)})):
            self.assertFalse(solo.pace_tiebreak(slow,fast | change,measured))

    def test_no_acceleration_rechecks_for_small_budgets_empty_tracks_or_one_build(self):
        for shape,budget,n in [('mixed',20000,2),('alone',40000,2),('mixed',40000,1)]:
            stub = SimpleNamespace(pack=SimpleNamespace(shape=shape),params={'budget':budget})
            report = {}
            solo.Search.recheck_acceleration(stub,[(1,),(2,)][:n],report,{})
            self.assertNotIn('accelerationRaces',report)

    def test_pace_reprices_only_eligible_traffic_gates_in_automatic_mixed_fields(self):
        kit = self.shop(suzuka=True)
        ctx = SoloContext(self.metadata,TRACK,COURSE,kit['focal'])
        ctx.apply_course(5)
        aptitudes = self.career['aptitudes']
        pack = Pack(ctx,aptitudes,'mixed')
        gates = [900201,900071,201591,200271,201611]
        inv = gates+[100021,200331,201031,201041,200011,201601]
        rates = dict.fromkeys(inv,1.)
        self.assertFalse(traffic_shifts(ctx,pack,gates,rates))
        delta = traffic_shifts(ctx,pack,inv,rates)
        self.assertGreater(delta[900201],0)  # must lead
        self.assertLess(delta[900071],0)     # must stay back
        self.assertLess(delta[201591],0)     # multiple nearby runners
        self.assertNotIn(200271,delta)       # exact roster gate
        self.assertNotIn(201611,delta)       # activation chain
        self.assertEqual(delta,traffic_shifts(ctx,pack,inv,rates | {900201:0.}))
        for other in [Pack(ctx,aptitudes,'front'),Pack(ctx,aptitudes,'late'),Pack(ctx,aptitudes,'alone'),
                      Pack(ctx,aptitudes,'mixed',[2]+[0]*7)]:
            self.assertFalse(traffic_shifts(ctx,other,inv,rates))
        small = SoloContext(self.metadata,TRACK,COURSE,kit['focal'],0,6)
        self.assertFalse(traffic_shifts(small,Pack(small,aptitudes,'mixed'),inv,rates))
        self.assertEqual(opportunity(0.,.14),0.)
        self.assertEqual(opportunity(1.,-.11),1.)
        self.assertTrue(0<opportunity(.01,-.06)<.01)
        self.assertTrue(.99<opportunity(.99,.14)<1.)

    def test_strength_moves_lead_skill_but_preserves_fixed_rules_and_solo_timings(self):
        kit = self.shop(offers=(900201,200352,201641,200492,200331))
        for size in (2,9,18):
            ctx = SoloContext(self.metadata,TRACK,COURSE,kit['focal'],0,size)
            scenarios = [Pack(ctx,self.career['aptitudes'],'mixed',strength=key)
                         for key in ('weaker','typical','stronger')]
            for i in (200352,200331,201641):
                observed = [p.infer(i,.8) for p in scenarios]
                self.assertEqual(len(set(observed)),1)
                if i!=201641:
                    self.assertEqual(observed[0],.8)
            for pack in scenarios:
                self.assertTrue(0.<=pack.infer(200492,0.)<=1.)
                self.assertTrue(0.<=pack.infer(900201,.8)<=1.)
            if size==9:
                for lead in ([p.infer(900201,.8) for p in scenarios],[p.chance(900201,.3,.8) for p in scenarios]):
                    self.assertGreater(lead[0],lead[1])
                    self.assertGreater(lead[1],lead[2])

    def test_own_hp_cost_never_counts_as_a_recovery(self):
        shop = self.shop(offers=(202032,200352))
        ctx = SoloContext(self.metadata,TRACK,COURSE,shop['focal'])
        ctx.apply_course(5)
        self.assertIn('spendsHp',evidence.tags(ctx,202032))
        self.assertNotIn('recover',evidence.tags(ctx,202032))
        self.assertFalse(links.contributes(ctx,202032,110061,'heal'))
        self.assertTrue(links.contributes(ctx,200352,110061,'heal'))

    def test_random_stamina_modifiers_use_rolled_costs(self):
        shop = self.shop(offers=(202032,))
        ctx = SoloContext(self.metadata,TRACK,COURSE,shop['focal'])
        ctx.apply_course(5)
        for skill in (202031,202032,104901111):
            self.assertAlmostEqual(ctx.effect(skill)['hp'],-.96)
        self.assertAlmostEqual(ctx.effect(202392)['hp'],-4.)
        self.assertAlmostEqual(ctx.effect(200352)['hp'],1.5)
        _,rows,_ = self.evaluate(shop,params())
        info = next(r['advice']['skills']['202032'] for r in rows if 202032 in r['ids'])
        self.assertEqual(info['costRolls'],[[61,0.],[30,2.],[9,4.]])
        self.assertEqual(info['hpCost'],.96)

    def test_contributors_must_fit_the_deadline_and_whether_the_count_is_optional(self):
        ctx = SoloContext(self.metadata,TRACK,COURSE,self.shop()['focal'])
        ctx.apply_course(5)
        inv = [110151,200012,200432,201601,201611,201571,200352,200382,110061,200491]
        links = {t['target']:t for t in evidence.dependencies(ctx,inv)}
        self.assertTrue(links[110151]['boost'])
        self.assertEqual(links[110151]['need'],7)
        self.assertNotIn('boost',links[110061])
        self.assertCountEqual(links[110061]['sources'],[201571,200352,200382])
        self.assertIn(200012,links[201601]['sources'])
        self.assertNotIn(201571,links[201601]['sources'])
        self.assertNotIn(200432,links[201611]['sources'])
        self.assertIn(201571,links[201611]['sources'])
        self.assertNotIn(200491,links[201611]['sources'])
        dirt = SoloContext(self.metadata,dict(TRACK,surface=2),COURSE,self.shop()['focal'])
        dirt.apply_course(5)
        crystal = evidence.dependencies(dirt,[202291,201571,200352])[0]
        self.assertEqual(crystal['sources'],[200352])

    def test_another_cast_must_overlap_the_final_corner(self):
        ctx = SoloContext(self.metadata,TRACK,COURSE,self.shop()['focal'])
        ctx.apply_course(5)
        # The run-in, the start, 777 m remaining and the first straight
        # are outside the relevant section of this 1600 m course.
        inv = [920011,200012,200432,201571,200352,200382,200512,900201,200362]
        link, = links.dependencies(ctx,inv)
        self.assertEqual((link['phase'],link['target']),('coincident',920011))
        self.assertCountEqual(link['sources'],[200352,900201])
        # This interaction has its own timing rule. A predictor trained
        # on ordinary skill counts cannot estimate it.
        self.assertEqual(links.forecast(ctx,[link],{},(.25,)*4),{})
        short = SoloContext(self.metadata,dict(TRACK,corners=TRACK['corners'][:1]),COURSE,self.shop()['focal'])
        short.apply_course(5)
        self.assertFalse(links.dependencies(short,inv))

    def test_role_count_only_changes_the_stamina_terms(self):
        for priority in ('balanced','upside','reliable'):
            shop = self.shop()
            fields = {'risk':priority,'fieldSize':9,'allyCount':2}
            def search(**changes):
                return solo.Search(Runs(),shop,self.career,self.metadata,params(**fields,**changes))
            default = search()
            self.assertEqual(search(debuffers=None).weights,default.weights)
            levels = [search(debuffers=i) for i in range(5)]
            self.assertNotEqual(levels[0].weights,levels[-1].weights)
            for field in levels:
                self.assertEqual(field.describe(),default.describe())
                for key in ('slow','mean','fast','empty'):
                    self.assertEqual(default.weights[key],field.weights[key])
            for key in default.weights:
                self.assertAlmostEqual(levels[2].weights[key],(levels[0].weights[key]+levels[4].weights[key])/2)

    def test_exhaustion_is_separate_from_the_timing_data(self):
        from advisor_solo_health import Health,TrialRows
        for field,n,settings in [(9,5,dict(debuffers=0)),(3,2,{}),(18,5,dict(debuffers=4)),
                                (9,0,dict(stress=3)),(9,0,dict(pack='alone'))]:
            shop = self.shop()
            runner = shop['focal']
            search = solo.Search(Runs(),shop,self.career,self.metadata,params(fieldSize=field,**settings))
            data = TrialRows()
            data.extend([(91.,False,{}),(93.,True,{})])
            data.health = [(5.,-1.),(-1.,62.)]
            data.splits = [(15.,30.,62.,74.),(15.,31.,63.,75.)]
            row = dict(ids=[],label='My Build',activations={},samples=64,empty=32)
            self.assertNotIn('endurance',evidence.details(search,row,runner,{}))
            row['health'] = Health().add(data).result(2)
            info = evidence.details(search,row,runner,{})
            self.assertEqual(row['empty'],32)
            if not n:
                self.assertNotIn('endurance',info)
                continue
            record = info['endurance']
            self.assertEqual(record['count'],settings.get('debuffers'))
            rates = record['estimates']
            self.assertEqual(len(rates),n)
            self.assertEqual(rates,sorted(rates))
            self.assertTrue(all(0<=x<=1 for x in rates))
            self.assertEqual(len(record['errors']),n)
            self.assertGreater(record['typicalError'],0.)
            self.assertEqual(record['typicalError'],record['errors'][record['count']]
                             if 'debuffers' in settings else max(record['errors']))

    def test_front_and_closer_pack_weights_leave_neutral_and_time_slopes_alone(self):
        ctx = SoloContext(self.metadata,TRACK,COURSE,self.shop()['focal'])
        ctx.apply_course(5)
        for priority in ('balanced','reliable','upside'):
            neutral,front,late = [value.coefficients(ctx,[110061],priority,k) for k in ('mixed','front','late')]
            self.assertNotEqual(front,neutral)
            for key,weight in neutral.items():
                self.assertAlmostEqual((front[key]+late[key])/2,weight)
            for key in ('mean','fast','slow','empty'):
                self.assertEqual(front[key],neutral[key])
                self.assertEqual(late[key],neutral[key])

    def test_priorities_compose_monotone_tail_models_without_extra_races(self):
        shop = self.shop()
        for style in range(1,6):
            ctx = SoloContext(self.metadata,TRACK,COURSE,dict(shop['focal'],strategy=style))
            ctx.apply_course(5)
            for owned in ([],[110061],[110091]):
                base = value.coefficients(ctx,owned,'balanced')
                for risk in ('balanced','reliable','upside'):
                    weights = value.coefficients(ctx,owned,risk)
                    for field in ('mean','fast','slow'):
                        self.assertGreater(weights[field],0.)
                    self.assertLess(weights['empty'],0.)
                    if risk=='reliable':
                        self.assertLess(weights['empty'],base['empty'])
                        self.assertGreater(weights['slow'],base['slow'])
                    if risk=='upside':
                        self.assertGreater(weights['fast'],base['fast'])
                    summary = dict(mean=85.,fast=84.,slow=86.,empty=.25)
                    terms = dict(mean=-85.,fast=-84.,slow=-.4*86,empty=.1,chain_active=.05)
                    factors = value.contributions(summary,'mixed',risk,terms,weights)
                    self.assertAlmostEqual(sum(factors.values()),value.utility(summary,'mixed',risk,terms,weights))
        for pack in ('alone','mixed'):
            counts = []
            for priority in ('balanced','upside','reliable'):
                p = params(risk=priority,pack=pack)
                sim,rows,_ = self.evaluate(shop,p)
                # Unequal checkout lengths use a different number of
                # matched omissions. Leave only an incomplete final block.
                self.assertLess(p['budget']-sim.done,len(rows))
                counts.append(p['search']['training'])
            self.assertEqual(len(set(counts)),1)

    def test_estimated_chains_need_actual_support_and_follow_whole_inventory(self):
        ctx = SoloContext(self.metadata,TRACK,COURSE,self.shop()['focal'])
        ctx.apply_course(5)
        bag = [110061,200352,200382,201571]
        link, = links.dependencies(ctx,bag)
        observed = dict.fromkeys(bag,.9)
        mixture = (.25,)*4
        self.assertGreater(links.probability(ctx,link,observed,mixture),.6)
        missing, = links.dependencies(ctx,bag[:2])
        self.assertEqual(links.probability(ctx,missing,{},mixture),0.)
        benefit, = links.dependencies(ctx,[110151,200352])
        self.assertEqual(links.forecast(ctx,[benefit],observed,mixture),{})
        _,rows,_ = self.evaluate(self.shop(),params())
        full = next(r for r in rows if len(r['ids'])==3)
        detail = full['advice']['skills']['110061']
        self.assertTrue(detail['chain'])
        self.assertGreater(detail['opportunity'],.6)
        self.assertAlmostEqual(detail['front'],detail['late'],delta=.2)
        self.assertEqual(full['activations']['110061'],full['samples'])

    def test_paired_purchase_explanation_and_budget(self):
        p = params(pack='alone',stress=3)
        shop = self.shop()
        sim,rows,scores = self.evaluate(shop,p)
        self.assertTrue(p['search']['exhaustive'])
        self.assertEqual(p['search']['legal'],'7')
        self.assertEqual(len(scores),3)
        self.assertEqual(p['search']['explanation']+p['search']['training']+p['search']['validation'],sim.done)
        winner = next(r for r in rows if r['label']==p['buildOrder'][0])
        self.assertEqual(winner['cost'],500)
        self.assertEqual(winner['advice']['reasons'],['mean'])
        proof = winner['advice']
        self.assertEqual(proof['links'][0]['target'],110061)
        self.assertCountEqual(proof['links'][0]['sources'],winner['ids'])
        self.assertTrue(all('opportunity' not in a for a in proof['skills'].values()))
        for item in proof['checks'].values():
            self.assertEqual((item['faster'],item['slower']),(proof['checked'],0))
            self.assertAlmostEqual(item['value'],.35)
            self.assertTrue(item['favored'])
            self.assertEqual(item['drivers'],['mean'])
            self.assertEqual(item['links'],[dict(target=110061,withSkill=proof['checked'],without=0,clear=True)])
        self.assertEqual(winner['normalEmpty'],0)
        self.assertIn('slowDecile',winner)
        self.assertNotIn('team',winner)

    def test_manual_comparison_keeps_original_pick_and_uses_fresh_matched_counts(self):
        initial = params(pack='alone',ids=[],edits={})
        shop = self.shop()
        _,rows,scores = self.evaluate(shop,initial)
        labels = initial['buildOrder']
        winner = next(r for r in rows if r['label']==labels[0])
        other = next(r for r in rows if r['label']==labels[1])
        self.assertEqual(winner['soloAgainst'][other['label']]['faster'],winner['samples'])
        self.assertEqual(other['soloAgainst'][winner['label']]['slower'],winner['samples'])
        self.assertAlmostEqual(winner['soloAgainst'][other['label']]['delta'],-.35)
        previous = dict(rows=rows,scores=scores,params=initial,phase='complete',identity='shop-a')
        p = params(pack='alone',soloModel=solo.VERSION,ids=[200382],optimize=False,n=120,edits={})
        solo.settings(p)
        variants,old = comparison_variants(shop,self.career,self.metadata,p,previous,'shop-a')
        replay,_ = trial.evaluate(Runs(),shop,self.career,self.metadata,p,variants,old,lambda *_:None)
        head = next(r for r in replay if r['label']==labels[0])
        self.assertEqual(p['buildOrder'],labels)
        self.assertEqual(head['advice']['reasons'],winner['advice']['reasons'])
        self.assertEqual(head['advice']['comparisons'],{label:['mean'] for label in labels[1:]})
        self.assertTrue(head['advice']['original'])
        self.assertNotIn('checks',head['advice'])
        self.assertEqual(head['samples'],120)
        self.assertEqual(head['soloAgainst'][labels[1]]['faster'],120)
        self.assertNotIn('pace',head['soloAgainst'][labels[1]])
        for r in replay:
            for match in r['soloAgainst'].values():
                self.assertLessEqual(match['slower']+match['faster'],r['samples'])

    def test_sensitivity_compares_finalists_without_changing_the_search(self):
        for setup in (dict(fieldSize=3,allyCount=1,risk='reliable'),
                      dict(fieldSize=18,allyCount=0,risk='upside',debuffers=3),
                      dict(fieldSize=5,allyCount=1,risk='balanced',stress=8)):
            p = params(**setup)
            sim,rows,_ = self.evaluate(self.shop(),p)
            selected,second = p['buildOrder'][:2]
            original = next(r for r in rows if r['label']==selected)
            other = next(r for r in rows if r['label']==second)
            expected = original['advice']['fieldAgainst'][second]
            v = expected['scenarios']
            self.assertEqual(set(v['pack']),{'mixed','front','late'})
            self.assertEqual(v['pack'][p.get('pack','mixed')]['edge'],expected['edge'])
            self.assertEqual(set(v['priority']),{'balanced','reliable','upside'})
            self.assertEqual(v['priority'][p['risk']]['edge'],expected['edge'])
            if setup.get('stress'):
                self.assertNotIn('debuffers',v)
            else:
                cap = min(4,p['fieldSize']-p['allyCount']-1)
                self.assertEqual(set(v['debuffers']),{'auto',*map(str,range(cap+1))})
                self.assertEqual(v['debuffers'][str(p.get('debuffers','auto'))]['edge'],expected['edge'])
            reverse = other['advice']['fieldAgainst'][selected]['scenarios']
            for key,table in v.items():
                for setting,value in table.items():
                    self.assertEqual(reverse[key][setting]['edge'],
                                     {'here':'other','other':'here','close':'close'}[value['edge']])
            self.assertEqual(sim.done,p['search']['validation']+p['search']['training']+p['search']['explanation'])
            self.assertTrue(all(p[key]==value for key,value in setup.items()))

    def test_same_model_for_repeated_field_comparisons_no_additional_draws(self):
        import json
        initial = params(ids=[],edits={},fieldSize=6,allyCount=1,lineup=[1,3,1,2,0],risk='reliable')
        shop = self.shop()
        _,rows,scores = self.evaluate(shop,initial)
        labels = initial['buildOrder']
        self.assertEqual(len(initial['pilot']),3)
        head = next(r for r in rows if r['label']==labels[0])
        self.assertIn('fieldAgainst',head['advice'])
        previous = dict(rows=rows,scores=scores,params=initial,phase='complete',identity='first')
        for j in range(2):
            saved = json.loads(json.dumps(previous))
            p = params(locked=[200382],ids=[200382],excluded=[200352] if j else [],edits={},
                       optimize=False,n=256,fieldSize=6,allyCount=1,lineup=[1,3,1,2,0],risk='reliable')
            solo.settings(p)
            variants,old = comparison_variants(shop,self.career,self.metadata,p,saved,saved['identity'])
            sim = Runs()
            replay,_ = trial.evaluate(sim,shop,self.career,self.metadata,p,variants,old,lambda *_:None)
            self.assertEqual(sim.done,len(replay)*p['n'])
            self.assertEqual(p['buildOrder'],labels)
            self.assertEqual(p['pilotRules']['locked'],[])
            self.assertEqual(p['pilotRules']['excluded'],[])
            winner = next(r for r in replay if r['label']==labels[0])
            plan = next(r for r in replay if r['label']=='Your plan')
            primary = winner['advice']['fieldAgainst']
            for other in labels[1:]:
                self.assertEqual(primary[other],head['advice']['fieldAgainst'][other])
            self.assertEqual(primary['Your plan']['edge'],'here')
            self.assertEqual(plan['advice']['fieldAgainst'][labels[0]]['edge'],'other')
            self.assertNotIn('fieldAgainst',p['originalReasons'][labels[0]])
            previous = dict(rows=replay,scores=old,params=p,phase='complete',identity=str(j))

    def test_original_tiers_survive_manual_downgrade_and_upgrade(self):
        evo,gold = 100201111,200431
        for keep,now in (([],[evo]),([evo],[])):
            def offers(skip):
                return self.shop((gold,200352,200382),budget=500,suzuka=True,completed=[10020101],
                                 learned=[200432],skip=skip)
            initial = params(ids=[],edits={},keepGold=keep)
            _,rows,scores = self.evaluate(offers(keep),initial)
            split = scores[gold]['forms']
            self.assertNotIn('fieldRank',scores[gold])
            self.assertIn('fieldRank',split[str(gold if keep else evo)])
            self.assertEqual(set(split),{str(gold if keep else evo)})
            part = next(iter(split.values()))
            for key in ('pairs','activated','pairedBuilds','score','se'):
                self.assertEqual(part[key],scores[gold][key])
            previous = dict(rows=rows,scores=scores,params=initial,phase='complete',identity='first')
            p = params(locked=[gold],ids=[gold],edits={},keepGold=now,optimize=False,n=128)
            solo.settings(p)
            shop = offers(now)
            variants,old = comparison_variants(shop,self.career,self.metadata,p,previous,'first')
            sim = Runs()
            sim.refs.skill_data = {i:dict(alternatives=v['branches']) for i,v in self.metadata.items()}
            results,_ = trial.evaluate(sim,shop,self.career,self.metadata,p,variants,old,lambda *_:None)
            my = next(r for r in results if r['label']=='Your plan')
            baseline = next(r for r in results if r['label'].startswith('Build ') and gold in r['ids'])
            self.assertEqual(bool(my['evolved']),not now)
            self.assertEqual(bool(baseline['evolved']),not keep)
            self.assertTrue(my['advice']['skills'][str(gold if now else evo)]['locked'])
            self.assertNotIn('locked',baseline['advice']['skills'][str(gold if keep else evo)])
            self.assertEqual(my['advice']['fieldAgainst'][baseline['label']],dict(edge='missing'))
            self.assertEqual(shop['keepGold'],now)
            model = evidence.field_model(sim,shop,self.career,self.metadata,p,128)
            self.assertEqual(model.by_id[gold]['forms'],[gold if keep else evo])
            self.assertIsNone(evidence.field_model(sim,shop,self.career,self.metadata,dict(p,soloModel='old'),128))

    def test_comparison_requires_observed_purchases_and_consistent_locks(self):
        shop = self.shop()
        initial = params(locked=[200352],excluded=[201571])
        self.evaluate(shop,initial)
        sim = Runs()
        model = solo.Search(sim,shop,self.career,self.metadata,dict(initial,optimize=False))
        self.assertTrue(model.restore())
        self.assertEqual(set(model.per_form),{(200382,200382)})
        for ids in ([200382],[200352,201571]):
            self.assertIsNone(model.compare_factors(ids,model.checkout(ids)[0],{}))
        self.assertEqual(solo.verdict(None,dict(mean=1)),dict(edge='missing'))
        self.assertEqual(solo.verdict(dict(mean=.09),dict(mean=.095))['edge'],'close')
        self.assertTrue(solo.verdict(dict(traffic=.045),dict(mean=.002))['slight'])
        self.assertFalse(solo.verdict(dict(traffic=.1),dict(mean=.002))['slight'])

    def test_combination_and_replacement_use_original_model_without_changing_budget(self):
        shop = self.shop()
        p = params()
        self.evaluate(shop,p)
        sim = Runs()
        ids = [200352,200382,201571]
        result = evidence.pair(sim,shop,self.career,self.metadata,ids,ids[:2],128,p)
        self.assertEqual(result['field']['edge'],'here')
        self.assertEqual(sim.done,4*128)
        swap = evidence.replacement(sim,shop,self.career,self.metadata,p,ids[:2],[200382,201571],256)
        self.assertIn(swap['field']['edge'],('here','other','close'))
        self.assertEqual(sim.done,4*128+2*256)
        self.assertNotIn('field',evidence.pair(sim,shop,self.career,self.metadata,ids,ids[:2],32,p))
        self.assertNotIn('field',evidence.pair(sim,shop,self.career,self.metadata,ids,ids[:2],128,params()))
        self.assertEqual(sim.done,4*128+2*256+4*(32+128))
        result = evidence.check(sim,shop,self.career,self.metadata,p,ids,512)
        self.assertTrue(all(item['field']['edge']=='here' for item in result['items']))
        self.assertEqual(sim.done,4*128+2*256+4*(32+128)+512*4)

    def test_every_matched_comparison_uses_the_exact_union_of_form_ids(self):
        class Capture(Runs):
            def __init__(self):
                super().__init__()
                self.panels = {}
            def race(self,runner,seeds,stress=None):
                actual = set(solo.inventory(runner))
                rolls = tuple(runner.get('_soloRolls',[]))
                panel = self.panels.setdefault(seeds[0],[set(),[]])
                panel[0].update(actual)
                panel[1].append(rolls)
                return super().race(runner,seeds,stress)
        sim = Capture()
        ids = [200352,200382,201571]
        shop = self.shop((*ids,200431),budget=690,learned=(200432,))
        p = params()
        evidence.pair(sim,shop,self.career,self.metadata,ids,ids,153,p)
        evidence.replacement(sim,shop,self.career,self.metadata,p,ids,[200352,200431],257)
        evidence.check(sim,shop,self.career,self.metadata,p,[*ids,200431],257)
        trial.evaluate(sim,shop,self.career,self.metadata,p,[],{},lambda *_:None)
        combined = False
        for actual,schedules in sim.panels.values():
            if len(schedules)==1:
                continue
            for schedule in schedules:
                self.assertEqual(tuple(sorted(actual)),schedule)
            combined |= {200431,200432}<=actual
        self.assertTrue(combined)

    def test_count_effects_follow_restored_tiers_and_the_twenty_skill_cap(self):
        ids = [200352,200382,200431]
        shop = self.shop((*ids,201571),budget=900,learned=(200432,210282))
        p = params()
        context = SoloContext(self.metadata,TRACK,COURSE,shop['focal'])
        observed = {210282,*range(20)}
        self.assertEqual(evidence.count_change(context,observed|{40},observed),{})
        self.assertEqual(evidence.count_change(context,observed,observed-{1}),
                         dict(countChange=dict(targets=[210282],before=20,after=19)))
        checked = evidence.check(Runs(),shop,self.career,self.metadata,p,ids,130)
        by_id = {r['id']:r for r in checked['items']}
        self.assertNotIn('countChange',by_id[200431])
        self.assertEqual(by_id[200352]['countChange'],dict(targets=[210282],before=4,after=3))
        together = evidence.pair(Runs(),shop,self.career,self.metadata,ids,ids,32,p)
        self.assertEqual(together['countChange'],dict(targets=[210282],before=2,after=4))
        exchange = evidence.replacement(Runs(),shop,self.career,self.metadata,p,ids,[200431,201571],64)
        self.assertEqual(exchange['countChange'],dict(targets=[210282],before=4,after=5))

    def test_stamina_scenarios_use_matched_controls_for_skills_swaps_and_groups(self):
        from unittest.mock import patch
        from advisor_solo_health import TrialRows
        class Measured(Runs):
            def race(self,runner,seeds,stress=None):
                rows = TrialRows()
                for t,empty,events in super().race(runner,seeds,stress):
                    rows.record((t,empty,events),dict(splits=[12.,25.,48.,66.],
                                reserve=-8 if empty else 2,emptyAt=90 if empty else -1))
                return rows
        p = params(debuffers=2)
        shop = self.shop((200352,200382,201571,200432),budget=500)
        ids = [200352,200382,201571]
        def risk(features,count,model):
            return .05+.04*count+.6*features['empty']
        with patch('advisor_solo_endurance.risk',risk):
            checked = evidence.check(Measured(),shop,self.career,self.metadata,p,ids,384)
            swapped = evidence.replacement(Measured(),shop,self.career,self.metadata,p,ids,[200352,200432],384)
            paired = evidence.pair(Measured(),shop,self.career,self.metadata,ids,[200352,200382],384,p)
            proof = {row['id']:row.get('exhaustion') for row in checked['items']}
            removal = dict(count=2,before=.13,after=.73)
            self.assertEqual(proof[200352],removal)
            self.assertIsNone(proof[200382])
            self.assertEqual(swapped['exhaustion'],removal)
            self.assertEqual(paired['exhaustion'],dict(count=2,before=.73,after=.13))
            for value in (params(pack='alone'),params(stress=3)):
                result = evidence.check(Measured(),shop,self.career,self.metadata,value,ids,128)
                self.assertTrue(all('exhaustion' not in e for e in result['items']))
            rows,_ = trial.evaluate(Measured(),shop,self.career,self.metadata,p,[],{},lambda *_:None)
            winners = [r for r in rows if 200352 in r['ids'] and 'checks' in r['advice']]
            self.assertTrue(winners)
            self.assertTrue(all(r['advice']['checks']['200352']['exhaustion']==removal for r in winners))

    def test_affordable_swap_replays_both_builds_and_records_changed_triggers(self):
        sim = Runs()
        shop = self.shop((200352,200382,201571,200432),budget=500)
        ids = [200352,200382,201571]
        out = evidence.replacement(sim,shop,self.career,self.metadata,params(),ids,[200352,200432],2048)
        self.assertEqual(sim.done,4096)
        self.assertEqual(out['forms'],[200352,200432])
        self.assertAlmostEqual(out['value'],-.32)
        self.assertEqual(out['links'],[dict(target=110061,before=2048,after=0)])
        self.assertEqual(out['outcomes'][1]['empty'],2048)
        self.assertTrue(all(sim.calls[i][1]==sim.calls[i+1][1] for i in range(0,len(sim.calls),2)))
        self.assertEqual(ids,[200352,200382,201571])
        for p,swap in [(params(),[200352,123]),(params(),[True,200432]),(params(),[200352,200382]),
                       (params(locked=[200352]),[200352,200432]),(params(excluded=[200432]),[200352,200432])]:
            with self.subTest(swap=swap),self.assertRaises(ValueError):
                evidence.replacement(sim,shop,self.career,self.metadata,p,ids,swap,100)
        self.assertEqual(sim.done,4096)

    def test_swap_checks_replacements_and_rejects_duplicate_tiers(self):
        shop = self.shop((200431,200352,200382),budget=540,suzuka=True,completed=[10020101])
        sim = Runs()
        change = evidence.replacement(sim,shop,self.career,self.metadata,params(),[200432],[200432,200431],64)
        self.assertEqual(change['forms'],[200432,100201111])
        self.assertEqual(change['lost']+change['gained'],[])
        with self.assertRaises(ValueError):
            evidence.replacement(sim,shop,self.career,self.metadata,params(),[200432,200352],[200352,200431],64)
        with self.assertRaises(ValueError):
            evidence.replacement(sim,dict(shop,budget=100),self.career,self.metadata,params(),[200432],[200432,200431],64)

    def test_linked_timing_uses_paired_activations_only(self):
        report = evidence.Timing([10,20,30])
        for j in range(50):
            report.add({10:j+1,20:3,30:5},{10:j+3,20:3.01})
        report.add({10:259},{})
        report.add({},{10:1})
        self.assertEqual(report.summary(10),dict(together=50,seconds=25.5,shift=2.))
        self.assertEqual(report.summary(20),{})
        self.assertEqual(report.summary(30),{})

    def test_matched_risk_does_not_count_tiny_differences(self):
        trial = evidence.Removal(1,1,[],[],[])
        trial.add([(99.,0,{})]*5,[(t,0,{}) for t in (99.,98.99,99.01,98.999,99.009)])
        result = trial.finish()
        self.assertEqual((result['faster'],result['slower']),(1,1))

    def test_pack_effects_are_separate_from_solo_interactions(self):
        # Long Shot cannot trigger on an empty track. In a full race it can
        # supply the missing third activation for Groundwork.
        class Solo(Runs):
            def race(self,*a,**kwargs):
                return [(t,hp,{i:v for i,v in events.items() if i not in (200302,201601)})
                        for t,hp,events in super().race(*a,**kwargs)]
        shop = self.shop((200012,200432,200302,201601,200492),budget=2000)
        ids = [200012,200432,200302,201601]
        for pack in ('mixed','alone'):
            options = params(pack=pack)
            checked = evidence.check(Solo(),shop,self.career,self.metadata,options,ids,256)
            result = next(r for r in checked['items'] if r['id']==200302)
            self.assertEqual(result['active'],0)
            together = evidence.pair(Solo(),shop,self.career,self.metadata,ids,[200432,200302],128,options)
            self.assertEqual(together['links'],[])
            swap = evidence.replacement(Solo(),shop,self.career,self.metadata,options,ids,[200302,200492],128)
            self.assertEqual(swap['links'],[])
            for item,slot in ((result,0),(together,3),(swap,0)):
                if pack=='alone':
                    self.assertFalse(item.get('packLinks'))
                else:
                    link, = item['packLinks']
                    self.assertEqual(link['target'],201601)
                    self.assertGreater(link['opportunities'][slot],.15)
                    self.assertTrue(all(v==0. for j,v in enumerate(link['opportunities']) if j!=slot))
            self.assertEqual('opportunity' in swap['outcomes'][1],pack!='alone')

    def test_indirect_position_estimates_track_the_sign_and_do_not_change_counters(self):
        # Artificial checkpoint gain from Concentration. The target never
        # fires on an empty track, and isn't an explicit activation chain.
        from advisor_solo_health import TrialRows
        class Solo(Runs):
            def race(self,runner,*a,**kwargs):
                rows = TrialRows()
                rows.extend(super().race(runner,*a,**kwargs))
                gain = .12 if 200431 in solo.inventory(runner) else 0.
                rows.splits = [[t-gain for t in (8.,32.,54.,70.)]]*len(rows)
                return rows
        shop = self.shop((200431,200012,200352,900201),budget=2000)
        ids = [200431,200012,900201]
        def estimates(n=256,pack='mixed'):
            options = params(pack=pack)
            checks = evidence.check(Solo(),shop,self.career,self.metadata,options,ids,n)
            item = next(r for r in checks['items'] if r['id']==200431)
            pair = evidence.pair(Solo(),shop,self.career,self.metadata,ids,ids[:2],n,options)
            swap = evidence.replacement(Solo(),shop,self.career,self.metadata,options,ids,[200431,200352],n)
            for result in (item,pair,swap):
                self.assertFalse(result['links'])
                self.assertFalse(result.get('packLinks'))
            return [r.get('positionLinks') or [] for r in (item,pair,swap)]
        check,combo,swap = estimates()
        self.assertEqual([v[0]['kind'] for v in (check,combo,swap)],['lead']*3)
        self.assertEqual([v[0]['target'] for v in (check,combo,swap)],[900201]*3)
        self.assertGreater(check[0]['change'],0)
        self.assertGreater(combo[0]['change'],0)
        self.assertLess(swap[0]['change'],0)
        self.assertFalse(any(estimates(n=64)))
        self.assertFalse(any(estimates(pack='alone')))

    def test_later_gains_cannot_support_an_earlier_position_requirement(self):
        from advisor_solo_position import changes, eligible
        ctx = SoloContext(self.metadata,TRACK,COURSE,self.shop()['focal'])
        ctx.apply_course(5)
        pack = Pack(ctx,self.career['aptitudes'],'mixed')
        self.assertTrue(eligible(ctx,pack,900201))
        self.assertFalse(eligible(ctx,pack,201601))
        self.assertFalse(eligible(ctx,pack,110061))
        before = {900201}
        moments = [dict(value=.12,se=0.) for _ in range(4)]
        self.assertFalse(changes(ctx,pack,before,before|{200492},{},{200492:192},256,moments))
        self.assertFalse(changes(ctx,pack,before,before|{200431},{},{200431:192},256,None))
        noisy = [dict(value=.12,se=.12) for _ in range(4)]
        self.assertFalse(changes(ctx,pack,before,before|{200431},{},{200431:192},256,noisy))

    def test_linked_trigger_evidence_requires_paired_support(self):
        # Both totals move by four points. Only one has all changes
        # in the same direction when compared draw by draw.
        changes = evidence.TriggerChanges([5,6,7],2)
        for j in range(1000):
            before = {5,6,7} if j<520 else set()
            after = ({5} if j>=520 else set())|({6} if j<480 else set())|({7} if j<500 else set())
            changes.add([before,after])
        self.assertFalse(changes.clear(5,[520,480],1000))
        self.assertTrue(changes.clear(6,[520,480],1000))
        self.assertFalse(changes.clear(7,[520,500],1000))

    def test_unrelated_changes_do_not_explain_a_combination(self):
        class Accidental(Runs):
            def race(self,runner,*a,**kwargs):
                result = super().race(runner,*a,**kwargs)
                if 200352 in solo.inventory(runner):
                    for _,_,events in result:
                        events.pop(200432,None)
                return result
        ids = [200352,200382,201571,200432]
        result = evidence.pair(Accidental(),self.shop(ids,budget=1000),self.career,self.metadata,
                               ids,ids[:2],128,params())
        self.assertEqual([row['target'] for row in result['links']],[110061])

    def test_pair_effect_is_separate_from_two_individual_time_savings(self):
        sim,shop = Runs(),self.shop()
        ids = [200352,200382,201571]
        data = evidence.pair(sim,shop,self.career,self.metadata,ids,ids[:2],1024,params())
        self.assertEqual(sim.done,4096)
        self.assertAlmostEqual(data['joint'],.35)
        self.assertAlmostEqual(data['synergy'],.35)
        self.assertLess(data['se'],1e-10)
        self.assertEqual(data['links'],[dict(target=110061,counts=[0,0,0,1024])])
        for j in range(0,len(sim.calls),4):
            self.assertEqual(len({s for _,s,_ in sim.calls[j:j+4]}),1)
        for pair in ([200352,200352],[200352,True],[200352],[200352,42],'no'):
            with self.assertRaises(ValueError):
                evidence.pair(sim,shop,self.career,self.metadata,ids,pair,1024,params())

    def test_three_recoveries_and_an_unrelated_purchase_share_only_the_interaction(self):
        # All three recoveries are essential. The fourth purchase adds a
        # fixed 30 ms and should receive none of the third-recovery bonus.
        ids = [200352,200382,201571,200432]
        shop = self.shop(ids,budget=1000)
        for choices in (ids[:3],ids,ids[::-1]):
            trials = Runs()
            size = evidence.combinations_count(choices)
            n = 4096//size
            result = evidence.pair(trials,shop,self.career,self.metadata,ids,choices,n,params())
            self.assertEqual(trials.done,4096)
            self.assertEqual(result['n'],n)
            self.assertEqual(len(result['variants']),size)
            self.assertAlmostEqual(result['joint'],.38 if size==16 else .35)
            self.assertAlmostEqual(result['synergy'],.35)
            self.assertAlmostEqual(sum(r['value'] for r in result['credits']),result['joint'])
            for i,part in zip(choices,result['credits'],strict=True):
                self.assertAlmostEqual(part['value'],.03 if i==200432 else .35/3)
                self.assertAlmostEqual(part['last'],.03 if i==200432 else .35)
                self.assertLess(part['se'],1.e-11)
            link, = result['links']
            self.assertEqual(link['target'],110061)
            self.assertEqual(link['counts'][-1],n)
            self.assertEqual(link['counts'][0],0)
            self.assertTrue(all(v['fast']<=v['time']<=v['slow'] for v in result['variants']))
            for j in range(0,len(trials.calls),size):
                self.assertEqual(len({s for _,s,_ in trials.calls[j:j+size]}),1)
        for invalid in (ids+[200012,200022,200032],ids+[ids[0]],ids[:2]+[ids[1]],ids[:2]+[False],[],None):
            with self.assertRaises(ValueError):
                evidence.combinations_count(invalid)

    def test_competitive_effect_of_adding_a_skill_last_and_combining_purchases(self):
        # A pair adds 0.2 only when a third support is also present.
        # The fourth is redundant with the first even on a bare inventory.
        def result(k):
            return dict(triggers=.2*int(k&7==7),mean=-.24*int(k&9==9)+.3*k.bit_count())
        changes = evidence.interactions([result(k) for k in range(16)],{10:1,12:2,13:4,16:8})
        self.assertEqual(changes,[dict(pair=[0,3],boost=False,driver='mean'),
                                  dict(pair=[0,1],boost=True,driver='triggers',withOthers=[2])])
        # The interaction still exists without either of two alternative
        # supports. Neither should be named as necessary.
        changes = evidence.interactions([dict(triggers=.15*bool(k&3==3 and k&12)) for k in range(16)],
                                        {10:1,12:2,13:4,16:8})
        self.assertEqual(changes[0],dict(pair=[0,1],boost=True,driver='triggers'))
        changes = evidence.interactions([dict(triggers=.36*int(k&23==23)) for k in range(64)],
                                        {3:1,2:2,1:4,4:8,5:16,6:32})
        self.assertEqual(sorted(changes[0]['pair']+changes[0]['withOthers']),[0,1,2,4])
        self.assertEqual(evidence.interactions([dict(kit=.5*k.bit_count()) for k in range(8)],{1:1,2:2,3:4}),[])
        ids = [200352,200382,201571,200432,200492,200012]
        shop = self.shop(ids,budget=2000)
        p = params()
        self.evaluate(shop,p)
        sim = Runs()
        out = evidence.pair(sim,shop,self.career,self.metadata,ids,ids,64,p)
        self.assertEqual(sim.done,4096)
        self.assertEqual([r['field']['edge'] for r in out['credits']],['here']*3+['close']*3)
        self.assertEqual(out['interactions'][0]['driver'],'triggers')
        self.assertTrue(out['interactions'][0]['boost'])
        p['pilot'] = [entry for entry in p['pilot'] if entry[0]!=200352]
        out = evidence.pair(sim,shop,self.career,self.metadata,ids,ids[:3],128,p)
        self.assertNotIn('interactions',out)
        self.assertEqual(out['field']['edge'],'missing')

    def test_six_supports_use_a_fixed_budget_with_matched_arms(self):
        ids = [200352,200382,201571,200432,200492,200012]
        shop = self.shop(ids,budget=2000)
        sim = Runs()
        self.assertEqual(evidence.combinations_count(ids),64)
        result = evidence.pair(sim,shop,self.career,self.metadata,ids,ids,312,params())
        self.assertEqual(sim.done,19968)
        self.assertEqual(len(result['variants']),64)
        self.assertEqual(max(len(seeds) for _,seeds,_ in sim.calls),64)
        self.assertAlmostEqual(result['joint'],.38)
        self.assertAlmostEqual(result['synergy'],.35)
        self.assertAlmostEqual(sum(r['value'] for r in result['credits']),result['joint'])
        self.assertAlmostEqual(result['credits'][5]['value'],0.)
        self.assertEqual(result['links'][0]['counts'][-1],312)

    def test_streamed_deep_check_matches_one_panel(self):
        ids = [200352,200382,201571]
        sim,shop = Runs(),self.shop()
        report = evidence.check(sim,shop,self.career,self.metadata,params(),ids,619)
        self.assertEqual(sim.done,619*4)
        self.assertEqual(max(len(s) for _,s,_ in sim.calls),256)
        self.assertEqual(report['n'],619)
        for item in report['items']:
            self.assertAlmostEqual(item['value'],.35)
            self.assertEqual(item['links'][0]['withSkill'],619)

    def test_upgrades_retain_paired_effect_without_counting_owned_opportunities(self):
        shop = self.shop(offers=(200351,200431),learned=(200352,200432))
        search = solo.Search(Runs(),shop,self.career,self.metadata,params())
        ctx = search.ctx
        self.assertEqual(search.replaces,{200351:200352,200431:200432})
        for i,old in search.replaces.items():
            self.assertTrue(value.same_trigger(ctx,old,i))
            baseline = search.prior(i,old)
            prior = search.prior(i,i)
            self.assertAlmostEqual(prior.mechanical,ctx.describe(i)['mechanical']-baseline.mechanical)
            measured = value.Estimate(.1,.2,.3,.83,.075,.81,prior.mechanical)
            delta = value.upgrade_terms(ctx,i,measured,old,baseline)
            for field in ('full','uncond','qualification','healing','starts','jump'):
                self.assertAlmostEqual(delta[field],0.,msg=(i,field))
            self.assertEqual(delta['est'],.1)
            self.assertEqual(delta['solo'],.075)
            self.assertAlmostEqual(delta['raw'],.83*prior.mechanical)
            if i==200351:
                self.assertAlmostEqual(delta['heal'],(ctx.effect(i)['hp']-ctx.effect(old)['hp'])*.02*.83)
            else:
                self.assertGreater(delta['burst'],0.)
                self.assertAlmostEqual(delta['burst'],.083*(ctx.effect(i)['start_delay']-ctx.effect(old)['start_delay']))
        # Reusing the measured chance would be wrong for a different trigger.
        self.assertFalse(value.same_trigger(ctx,200432,200351))
        different = value.upgrade_terms(ctx,200431,measured,200352,search.prior(200351,200352))
        self.assertAlmostEqual(different['heal'],-ctx.effect(200352)['hp']*.02*search.prior(200351,200352).chance)

    def test_fresh_search_recombines_purchases_and_balances_its_budget(self):
        shop = self.shop((200252,200262,200282,200302,201591,201631,200352,200382,
                          201571,200431,200012,200492,200881,200871,201641),budget=1170)
        def run(budget):
            p = params(budget=budget,locked=[200352],excluded=[200382])
            sim,rows,scores = self.evaluate(shop,p)
            report = p['search']
            self.assertNotIn('retested',report)
            self.assertEqual(report['training']+report['validation']+report['explanation'],sim.done)
            self.assertGreater(report['recombined'],0)
            self.assertLessEqual(report['screened'],report['limit'])
            self.assertTrue(all(s['builds']==report['screened'] for s in scores.values()))
            self.assertTrue(all(200352 in r['ids'] and 200382 not in r['ids'] for r in rows))
            self.assertLessEqual(len(rows),10)
            self.assertEqual(report['limit'],solo.design.candidate_limit(budget)+report['recombined'])
            return report
        small = run(40000)
        large = run(400000)
        self.assertGreater(large['screened'],small['screened'])
        self.assertGreater(large['perBuild'],small['perBuild'])

    def test_repeat_candidates_are_screened_for_legality_and_do_not_change_budget(self):
        shop = self.shop((200431,200352,200382),budget=650)
        p = params(locked=[200352],excluded=[200382])
        search = solo.Search(Runs(),shop,self.career,self.metadata,p)
        report = dict(legal=500)
        search.params['retest'] = [[200352,200382],[200352,200431,200432]]
        search.revisit(report)
        self.assertFalse(search.candidates)
        search.params['retest'] = [[200432],[200352,200432]]
        search.revisit(report)
        self.assertEqual(list(search.candidates),[(200432,)])
        self.assertEqual(report['retested'],1)
        self.assertNotIn('retest',search.params)
        self.assertEqual(search.trials.done,0)

    def test_legal_upgrades_locks_and_exclusions(self):
        shop = self.shop((200431,200352,200382),budget=320,suzuka=True,completed=[10020101],learned=[200432])
        p = params(locked=[200352],excluded=[200382])
        sim,rows,scores = self.evaluate(shop,p)
        self.assertEqual(set(scores),{200431})
        self.assertEqual(scores[200431]['form'],100201111)
        self.assertEqual(rows[0]['evolved']+rows[1]['evolved'],[100201111])
        self.assertTrue(all(200382 not in ids for ids,_,_ in sim.calls))
        for ids,_,_ in sim.calls:
            self.assertEqual(len({200432,200431,100201111}.intersection(ids)),1)
        proof = next(r for r in rows if r['evolved'])['advice']
        self.assertEqual(proof['checks']['200431']['restored'],[200432])
        self.assertEqual(proof['skills']['100201111']['purchase'],200431)
        shop['keepGold'] = [100201111]
        _,rows,scores = self.evaluate(shop,params(locked=[200352],excluded=[200382]))
        self.assertEqual(scores[200431]['form'],200431)
        self.assertFalse(any(r['evolved'] for r in rows))

    def test_empty_track_and_partial_lineup_keep_supported_options(self):
        shop = self.shop((910601,200841,200302,200352,201591),budget=2400)
        def search(mode='alone',**kw):
            return solo.Search(Runs(),shop,self.career,self.metadata,params(pack=mode,**kw))
        result = search()
        self.assertEqual(set(result.by_id),{200352})
        self.assertEqual(set(result.params['expectation']['blocked']),{910601,200841,200302,201591})
        self.assertIn(200841,search('mixed',lineup=[2]*7+[0]).by_id)
        self.assertNotIn(200841,search('mixed',lineup=[2]*8).by_id)
        self.assertNotIn(200841,search('mixed',lineup=[5]+[2]*7).by_id)
        self.assertIn(200841,search('mixed',lineup=[2]*7+[5]).by_id)
        self.assertIn(910601,search(optimize=False).by_id)
        self.assertIn(200302,search(locked=[200302]).owned)
        # One of the unavailable passives can still supply an evolution
        # counter without having to activate during the race.
        req = dict(total_count=2,current_count=1,description='Obtain at least 2 passive skills')
        shop['options'] = [dict(id=88,gold=110061,met=False,requirements=[[req]])]
        self.assertIn(200302,search().by_id)
        shop['keepGold'] = [88]
        self.assertNotIn(200302,search().by_id)

    def test_one_runner_can_still_use_a_forced_traffic_gold(self):
        shop = self.shop((910071,201592,200352),budget=1500)
        def search(**kw):
            return solo.Search(Runs(),shop,self.career,self.metadata,params(pack='alone',**kw))
        result = search()
        self.assertEqual(result.required,{201592:910071})
        self.assertNotIn(201591,result.by_id)
        self.assertNotIn(201592,search(excluded=[910071]).by_id)
        self.assertIn(201592,search(locked=[910071]).by_id)
        builds,_ = result.shortlist(lambda *_:None)
        for _,ids,_,_ in builds:
            self.assertTrue(201592 not in ids or 910071 in ids)

    def test_field_size_changes_candidates_and_explanations(self):
        shop=self.shop((200252,200262,200282,200302,201591,201631,200352),budget=675)
        options=params(fieldSize=3,allyCount=0)
        small=solo.Search(Runs(),shop,self.career,self.metadata,options)
        for i in (200262,200302,201591,201631):
            self.assertNotIn(i,small.by_id)
            self.assertIn(i,options['expectation']['blocked'])
            self.assertTrue(small.pack.blocked(i))
        self.assertEqual(small.pack.rule(200252),1.)
        self.assertEqual(small.pack.rule(200262),0.)
        self.assertEqual(small.pack.same_style(200282)['need'],1)
        self.assertEqual(small.pack.same_style(200282)['maximum'],3)
        self.assertEqual(small.pack.rule(200282),1.)
        large=params(fieldSize=12,allyCount=1,lineup=[5]+[2]*10)
        result=solo.Search(Runs(),shop,self.career,self.metadata,large)
        self.assertEqual(result.pack.same_style(200282)['need'],5)
        self.assertEqual(result.pack.rule(200791),0.)
        head=solo.Search(Runs(),shop,self.career,self.metadata,params(fieldSize=12,allyCount=0,lineup=large['lineup']))
        self.assertNotEqual(head.pack.rule(200791),0.)
        self.assertAlmostEqual(result.pack.rule(200252),3/12)
        self.assertAlmostEqual(result.pack.rule(200262),6/12)
        _,rows,_=self.evaluate(shop,params(fieldSize=12,locked=[200252,200262]))
        for r in rows:
            notes=r['advice']['skills']
            self.assertEqual(notes['200252']['posts'],[3,12])
            self.assertEqual(notes['200262']['posts'],[6,12])
            self.assertEqual(notes['200262']['fieldSize'],12)
            self.assertEqual(notes['200262']['opportunity'],.5)
        self.assertIn(201591,result.by_id)

    def test_setup_counts_and_blocked_skills_match_search_for_the_lineup(self):
        from career_advisor import Advisor
        view = SimpleNamespace(event='custom',course=COURSE,track=TRACK,career=self.career,metadata=self.metadata)
        shop = self.shop((200252,200262,200302,200881,200352,200382),budget=675)
        counts = []
        for size,allies,slots in [(2,0,[5]),(6,1,[2,5,1,4,4]),(9,2,[0]*8),(18,2,[0]*17)]:
            opts = params(fieldSize=size,allyCount=allies,lineup=slots)
            preview = Advisor.purchase_space(view,shop,[],[200382],opts)
            result = solo.Search(Runs(),shop,self.career,self.metadata,dict(opts,excluded=[200382]))
            self.assertEqual(preview,result.describe())
            self.assertEqual(preview['eligible'],len(result.by_id))
            self.assertEqual(preview.get('blocked',[]),result.params['expectation'].get('blocked',[]))
            counts.append(int(preview['legal']))
        self.assertLess(counts[0],counts[-1])
        for kwargs in (dict(fieldSize=1),dict(fieldSize=9,allyCount=3),dict(mood=False),dict(lineup=[0])):
            with self.subTest(kwargs=kwargs),self.assertRaises(ValueError):
                Advisor.purchase_space(view,shop,[],[],kwargs)

    def test_debuff_activating_on_a_teammate_does_not_harm_that_teammate(self):
        def option(**kwargs):
            return params(fieldSize=6,allyCount=2,lineup=[2,3,5,1,4],**kwargs)
        shop = self.shop((200871,200881,200851,200352,200382),budget=600)
        result = solo.Search(Runs(),shop,self.career,self.metadata,option())
        self.assertGreater(result.pack.rule(200881),.5)
        self.assertEqual(result.pack.rival_targets(200881),dict(style=2,known=0,open=0,chance=0.))
        self.assertNotIn(200881,result.by_id)
        self.assertNotIn(200871,result.by_id)
        self.assertIn(200851,result.by_id)
        self.assertEqual(result.pack.rival_targets(200851),dict(style=1,known=2,open=0,chance=1.))
        self.assertIsNone(result.pack.rival_targets(910301))
        auto = solo.Search(Runs(),shop,self.career,self.metadata,params(fieldSize=6,lineup=[2,3,0,0,4]))
        self.assertIn(200871,auto.by_id)
        info = auto.pack.rival_targets(200871)
        self.assertEqual((info['known'],info['open']),(0,2))
        self.assertAlmostEqual(info['chance'],1-(1-auto.pack.prior[1])**2)
        _,rows,_ = self.evaluate(shop,option(locked=[200881]))
        for row in rows:
            self.assertIn(200881,row['ids'])
            self.assertEqual(row['advice']['skills']['200881']['rivalTargets']['chance'],0.)
            self.assertGreater(row['advice']['skills']['200881']['opportunity'],0.)

    def test_untargeted_debuff_can_still_help_an_activation_counter(self):
        p = params(fieldSize=6,allyCount=2,lineup=[2,3,5,1,4])
        shop = self.shop((200871,200352,200382,201612),budget=800)
        search = solo.Search(Runs(),shop,self.career,self.metadata,p)
        self.assertIn(200871,search.trigger_only)
        search.add([200871,200352])
        self.assertIn((200352,),search.candidates)
        search.add([200871,200352,201612])
        self.assertIn(tuple(sorted([200871,200352,201612])),search.candidates)

    def test_specific_strategies_condition_the_opportunity_estimate(self):
        shop = self.shop((200272,200282,200352,200382),budget=500)
        ctx = SoloContext(self.metadata,TRACK,COURSE,shop['focal'])
        slots = [5,1,1,2,2,2,3,4]
        packs = [Pack(ctx,self.career['aptitudes'],label,slots) for label in ('mixed','front','late')]
        self.assertEqual(len({pack.direction() for pack in packs}),1)
        for pack in packs:
            self.assertEqual(pack.mix,(3/8,3/8,1/8,1/8))
            self.assertEqual(pack.infer(200272,1),0.)
            self.assertEqual(pack.infer(200282,0),1.)
            self.assertEqual(pack.same_style(200282),dict(minimum=4,maximum=4,need=4,op='>='))
        no_rival = Pack(ctx,{},'mixed',[5,1,2,2,2,3,3,4])
        self.assertEqual(no_rival.rule(200791),0.)
        opts=params(lineup=slots)
        _,rows,scores=self.evaluate(shop,opts)
        self.assertEqual(opts['expectation']['known'],8)
        self.assertEqual(opts['expectation']['blocked'],[200272])
        self.assertNotIn(200272,scores)
        self.assertFalse(any(200272 in row['ids'] for row in rows))
        locked = params(lineup=slots,locked=[200272])
        _,fixed,_ = self.evaluate(shop,locked)
        self.assertTrue(all(200272 in row['ids'] for row in fixed))
        self.assertEqual(scores[200282]['opportunity'],1.)
        self.assertTrue(any('200282' in row['advice']['skills'] for row in rows if 'advice' in row))

    def test_rare_shared_passive_keeps_its_probability_but_not_the_full_stat_bonus(self):
        shop = self.shop((201641,201631),budget=350,suzuka=True)
        search = solo.Search(Runs(),shop,self.career,self.metadata,params())
        search.measure()
        self.assertIn(201631,search.shared)
        self.assertNotIn(201641,search.shared)
        rate = search.shared[201631]
        self.assertGreater(rate,0)
        self.assertLess(rate,.0001)
        self.assertEqual(evidence.rounded_chance(rate),rate)
        self.assertEqual(evidence.rounded_chance(0),0)
        data = solo.summary([(82.,False,{})]*4)
        runner = search.make((201631,))
        before = search.score((),search.make(()),data)
        after = search.score((201631,),runner,data)
        raw = sum(search.base_factors((201631,),runner,data).values())
        self.assertAlmostEqual(after-before,(raw-before)*rate)
        self.assertAlmostEqual(before,after,places=6)

    def test_field_ranks_compare_forms_cost_and_distinct_builds(self):
        # Repeated observations with one checkout are one vote.
        changes = {(1,1):{(1,):[.08,.06],(1,4):[.07]},
                   (1,11):{(1,2):[.05]},(2,2):{(1,2):[.06]},
                   (3,3):{(3,):[-.06]},(4,4):{(1,4):[.07]},
                   (5,5):{(5,):[.005],(2,5):[-.001]}}
        stats = dict(solo.field_ranks(changes,{1:200,2:50,3:100,4:0,5:10}))
        gold = stats[1,1]
        self.assertEqual((gold['total'],gold['rank'],gold['perSP'],gold['priced']),(6,1,2,5))
        self.assertEqual((gold['builds'],gold['better'],gold['worse']),(2,2,0))
        self.assertEqual(stats[4,4]['rank'],1)
        self.assertIsNone(stats[4,4]['perSP'])
        self.assertEqual(stats[2,2]['perSP'],1)
        self.assertEqual(stats[1,11]['rank'],4)
        self.assertEqual(stats[3,3]['edge'],'other')
        self.assertEqual(stats[5,5]['edge'],'close')
        self.assertEqual(stats[5,5]['better'],0)

    def test_rank_reporting_does_not_consume_races_or_enable_extra_proposals(self):
        shop = self.shop((900201,201641,201631,200431),budget=410,suzuka=True)
        results = []
        for compare in (False,True):
            trials = Runs()
            search = solo.Search(trials,shop,self.career,self.metadata,params(pack='mixed'))
            scores = search.measure(compare)
            results.append((scores,trials.done))
            self.assertEqual(search.marginals is not None,compare)
        self.assertEqual(results[0],results[1])
        self.assertIn('fieldRank',results[0][0][900201])
        single = solo.Search(Runs(),shop,self.career,self.metadata,params(pack='alone')).measure()
        self.assertFalse(any('fieldRank' in v for v in single.values()))

    def test_estimated_traffic_is_not_added_to_solo_activations(self):
        shop = self.shop((900201,201641,201631,200431),budget=410,suzuka=True)
        _,rows,scores = self.evaluate(shop,params(pack='late'))
        self.assertEqual(scores[900201]['activated'],0)
        self.assertGreater(scores[900201]['opportunity'],0.)
        self.assertGreater(scores[900201]['fieldRank']['builds'],0)
        self.assertLessEqual(scores[900201]['fieldRank']['builds'],scores[900201]['pairedBuilds'])
        for row in rows:
            if 900201 in row['ids']:
                self.assertNotIn('900201',row['activations'])
                self.assertGreater(row['advice']['skills']['900201']['opportunity'],0.)
        self.assertGreater(scores[201641]['opportunity'],.2)
        self.assertLess(scores[201631]['opportunity'],.01)
        ctx = SoloContext(self.metadata,TRACK,COURSE,shop['focal'])
        pack = Pack(ctx,self.career['aptitudes'],'mixed')
        self.assertGreater(pack.outfits,0)
        self.assertAlmostEqual(sum(pack.mix),1)
        self.assertTrue(0<=pack.chance(900201,.5,.9)<=1)

    def test_fixed_solo_popularity_is_removed_from_pack_odds(self):
        ctx = SoloContext(self.metadata,TRACK,COURSE,self.shop()['focal'])
        for shape in ('mixed','front','late'):
            pack = Pack(ctx,self.career['aptitudes'],shape)
            self.assertAlmostEqual(pack.infer(200301,0.),2/3)
            self.assertAlmostEqual(pack.infer(202441,.30),.5)
            self.assertAlmostEqual(pack.chance(202442,.95,.15),.25)
            self.assertIsNone(pack.rule(100471))
            self.assertFalse(ctx.describe(100661)['roster'])
        self.assertEqual(Pack(ctx,{},'alone').infer(200301,0.),0.)

    def test_really_large_minimum_budget_does_not_fabricate_tests(self):
        shop = self.shop()
        shop['choices'] = [dict(id=500000+i,price=100,group=50000+i,recorded=False,conflict=None,evo=None)
                           for i in range(455)]
        shop['budget'] = 100
        p = params(pack='alone',budget=2000)
        sim,rows,scores = self.evaluate(shop,p)
        report = p['search']
        self.assertEqual(report['legal'],'455')
        self.assertEqual(report['eligible'],455)
        self.assertLess(len(scores),report['eligible'])
        self.assertTrue(all(s['pairs']>=2 for s in scores.values()))
        self.assertEqual(report['skills'],len(scores))
        self.assertFalse(report['exhaustive'])
        self.assertTrue(all(len(ids)<=2 for ids,_,_ in sim.calls))

    def test_overlapping_course_windows_and_separate_preconditions(self):
        context = course_constraints(TRACK,COURSE,self.shop()['focal'])
        self.assertTrue(possible(dict(condition='corner!=0&phase>=2'),context))
        self.assertFalse(possible(dict(condition='corner!=0&phase==3'),context))
        self.assertTrue(possible(dict(condition='corner!=0&phase==3@corner==0&phase==1'),context))
        self.assertTrue(possible(dict(precondition='phase==0',condition='phase==3'),context))
        self.assertFalse(possible(dict(condition='is_finalcorner==1&distance_rate<=40'),context))
        self.assertFalse(possible(dict(condition='remain_distance<=300&corner!=0'),context))
        self.assertTrue(possible(dict(condition='remain_distance<=300&corner==0'),context))
        ctx = SoloContext(self.metadata,TRACK,COURSE,self.shop()['focal'])
        ctx.apply_course(5)
        ctx.describe(900201)
        self.assertEqual(ctx.intervals[900201],((1600*2/3,1150),))

    def test_random_gold_respects_its_source_and_constraints(self):
        shop = self.shop((910071,200651,200352),budget=1500)
        course_limits(shop,TRACK,COURSE,self.metadata)
        gold = next(c for c in shop['choices'] if c['id']==200651)
        self.assertEqual(gold['via'],910071)
        self.assertIsNone(gold['conflict'])
        choice = {c['id']:c for c in shop['choices']}
        self.assertTrue(choice[200652]['conflict'])
        without = space.eligible(shop,[],[910071])[2]
        self.assertFalse(any(c['id']==200651 for c in without))
        self.assertEqual(space.describe(shop,[],[],self.career)['legal'],'5')
        poor = dict(shop,budget=gold['price']+choice[910071]['price']-1)
        self.assertFalse(any(c['id']==200651 for c in space.eligible(poor,[],[])[2]))
        p = params()
        sim,rows,scores = self.evaluate(shop,p)
        self.assertEqual(p['search']['screened'],5)
        self.assertIn(200651,scores)
        self.assertTrue(all(200651 not in row['ids'] or 910071 in row['ids'] for row in rows))
        ctx = SoloContext(self.metadata,TRACK,COURSE,shop['focal'])
        ctx.apply_course(5)
        self.assertIn(dict(target=200651,phase='randomGold',need=1,sources=[910071]),
                      evidence.dependencies(ctx,[910071,200651]))
        options = space.with_room(shop['choices'],1,set(),[])
        self.assertNotIn(200651,[c['id'] for c in options])
        all_gold = {str(200651):dict(isGeneralSkill=False)}
        shop = self.shop((910071,200651),budget=1500)
        course_limits(shop,TRACK,COURSE,self.metadata,definitions=all_gold)
        self.assertTrue(next(c['conflict'] for c in shop['choices'] if c['id']==200651))

    def test_course_block_keeps_evolvable_alternative(self):
        shop = self.shop((200431,),suzuka=True,completed=[10020101])
        items = dict(choices=[dict(id=1,conflict=None,forms=[1,2]),dict(id=3,conflict=None)],
                     focal=shop['focal'])
        meta = {str(k):dict(branches=[dict(condition=x)]) for k,x in
                enumerate(('slope==1','order==1','running_style==2'),1)}
        course_limits(items,TRACK,COURSE,meta)
        self.assertIsNone(items['choices'][0]['conflict'])
        self.assertIsNotNone(items['choices'][1]['conflict'])


if __name__=='__main__':
    unittest.main()
