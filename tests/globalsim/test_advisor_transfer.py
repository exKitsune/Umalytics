"""Transfer, budget and validation invariants for the purchase advisor."""
from itertools import combinations
from pathlib import Path
from random import Random
from types import SimpleNamespace
import json
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'desktop'))
from advisor_batch import Races
from advisor_context import RaceContext, field_profile
from advisor_personalize import MatchedEffects, predict, sampled
from advisor_plans import forced_lists
from advisor_search import eligible
from advisor_timing import nth_activation, trigger_times


def runner(style=2, speed=1450, skills=(), **kw):
    stats = dict(speed=speed,stamina=750,power=1150,guts=800,wisdom=1090)
    return dict(strategy=style,distance='S',strategyAptitude='A',surface='A',
                uma=dict(stats=stats,skills=[dict(id=i,level=1) for i in skills],**kw))


def definition(condition, kind=27, value=3500, usage=1, target=1):
    return dict(branches=[dict(condition=condition,rawDuration=15000,effects=[
        dict(type=kind,rawValue=value,targetType=target,valueUsage=usage)])])


def track(distance=2000):
    return dict(distance=distance,distanceType=3,turn=1,surface=1,raceTrackId=999,
                slopes=[],corners=[dict(start=900,length=490)],
                straights=[dict(start=0,end=900),dict(start=1390,end=distance)])


class ContextTests(unittest.TestCase):
    def test_force_each_tier_including_free_upgrades(self):
        rng = Random(451)
        for _ in range(90):
            shop = dict(budget=rng.randrange(2,22),choices=[
                dict(id=i,price=rng.randrange(10),group=rng.randrange(7),conflict=None)
                for i in range(1,12)])
            shop['choices'][0]['price'] = 1
            shop['choices'][-1]['conflict'] = 'Unsupported'
            _,budget,choices = eligible(shop,[1],[10])
            values = {c['id']:rng.uniform(-1.,1.) for c in choices}
            expect = {}
            for n in range(1,len(choices)+1):
                for row in combinations(choices,n):
                    if len({c['group'] for c in row})<n or sum(c['price'] for c in row)>budget:
                        continue
                    score = sum(values[c['id']] for c in row)
                    for c in row:
                        i = c['id']
                        expect[i] = max(score,expect.get(i,float('-inf')))
            candidates = dict(forced_lists(choices,budget,values))
            self.assertEqual(set(expect),set(candidates))
            for i,ids in candidates.items():
                self.assertIn(i,ids)
                self.assertFalse({1,10,11}.intersection(ids))
                self.assertAlmostEqual(sum(values[j] for j in ids),expect[i])
                rows = [shop['choices'][j-1] for j in ids]
                self.assertLessEqual(sum(r['price'] for r in rows),budget)
                self.assertEqual(len({s['group'] for s in rows}),len(ids))
                self.assertNotIn(shop['choices'][0]['group'],{s['group'] for s in rows})

    def test_track_and_team_inputs_ignore_identity(self):
        defs = {'91':definition('season==2&rotation==1'),
                '92':definition('season==3@post_number==5'),
                '93':definition('running_style==2&phase==2',31,4000),
                '94':definition('phase==1',9,-300,target=2),
                '95':definition('distance_rate_after_random==50',usage=12),
                '96':definition('always==1',usage=3)}
        pool = [[runner(1,1380,skills=[94]),runner(2),runner(3)] for _ in range(11)]
        profile = field_profile(pool,defs)
        self.assertEqual(profile['styles'][:3],[2,2,2])
        self.assertEqual(profile['drain'],6.)
        def create(focal,allies=(),p=profile):
            return RaceContext(defs,track(),dict(season=3),focal,allies,p)
        base = create(runner(cardId=5,fans=1200))
        self.assertEqual(base.effect(91)['available'],0)
        self.assertEqual(base.effect(92)['available'],1)
        self.assertEqual(base.effect(93)['accel_window'],.4)
        self.assertAlmostEqual(base.effect(95)['velocity'],.28)
        updated = create(runner(cardId=321,fans=160000),[runner(1),runner(3)])
        self.assertAlmostEqual(updated.effect(95)['velocity'],.42)
        self.assertGreater(updated.effect(96)['velocity'],base.effect(96)['velocity'])
        self.assertGreater(updated.base['expected_front'],base.base['expected_front'])
        other = create(runner(cardId=391,fans=1200))
        self.assertEqual(other.features(93,.85,[91,92]),base.features(93,.85,[91,92]))
        altered = create(runner(cardId=5,fans=1200),p=field_profile([[runner(1,1290)]*3],defs))
        self.assertNotEqual(altered.features(93,.85,[]),base.features(93,.85,[]))
        self.assertEqual(altered.base['drain'],0.)
        self.assertEqual(create(runner(3)).effect(93)['available'],0)
        self.assertEqual(base.effect(99999)['travel'],0.)

    def test_activation_order_and_carryover(self):
        early = trigger_times('phase==1&corner==0',track())
        fixed = trigger_times('remain_distance<=778&remain_distance>=776',track())
        self.assertAlmostEqual(early[0],1/6)
        self.assertEqual(fixed,(1-778/2000,))
        three = [(.7,(.4,)),(.8,(.6,)),(.9,(2/3,))]
        chance,fit = nth_activation(three,3,2000)
        self.assertAlmostEqual(chance,.7*.8*.9)
        self.assertAlmostEqual(fit,chance)
        self.assertEqual(nth_activation(three,4,2000),(0,0))
        self.assertAlmostEqual(nth_activation(three,2,2000)[0],.902)
        assured = [(1.,t) for _,t in three]
        self.assertLess(nth_activation(assured+[(1.,(.39,))],3,2000)[1],
                        nth_activation(assured,3,2000)[1])

    def test_observation_signs_and_exported_features(self):
        from advisor_estimator import GAIN,WINS,RACE,SCALED
        effects = MatchedEffects()
        effects.observe(37,91,(True,0,[91],False,1,dict(seconds=100.,spurt=True,ally=2)),
                        (False,3,[],True,0,dict(seconds=100.25,spurt=False,ally=4)))
        count,measure,base = effects.features(37)
        self.assertEqual(count,1)
        ctx = RaceContext({'91':definition('always==1')},track(),{},runner(),[],field_profile([],{}))
        x = ctx.features(91,measure[0],[])
        y = sampled(x,.05,base,measure)
        self.assertEqual((y['win_delta'],y['team_delta'],y['spurt_delta'],y['tired_delta']),(1,1,1,1))
        self.assertEqual((y['place_delta'],y['time_delta'],y['partner_delta']),(3,.25,2))
        for model,features in ((GAIN,x),(WINS,x),(RACE,y),(SCALED,y)):
            self.assertLess(abs(predict(model,features)),10)
            self.assertFalse(set(model['features'])&{'id','cardId','charaId','courseId','event','name'})

    def test_roll_margin_sign_and_draw_permutation(self):
        from advisor_ranking import finish_chances
        # The first runner wins her own close race, while the other loses.
        order = [(1,), (2,)]
        first = [(84.1,0,.12,.5), (84.35,1,-.13,.25)]
        second = [(83.9,1,.07,-.20), (84.25,2,-.28,-.55)]
        a,b = finish_chances(order, first+second)
        self.assertGreater(a[(1,)],0)
        self.assertGreater(b[(1,)],0)
        self.assertAlmostEqual(sum(a.values()),0.)
        self.assertAlmostEqual(sum(b.values()),0.)
        self.assertEqual((a,b),finish_chances(order[::-1], second[::-1]+first[::-1]))
        ally = [(84.,1,.2,-.5),(84.4,2,-.2,-.9)]
        _,team = finish_chances(order,ally)
        self.assertAlmostEqual(team[(1,)],team[(2,)])

    def test_heat_fallback_and_complete_results(self):
        from advisor_ranking import Tournament
        order = [(1,), (2,)]
        h = Tournament(True,shared=True)
        h.intensive,h.approx = True,{1:.08,2:.04}
        row = (True,0,(),False,1,dict(seconds=65.4))
        other = (False,3,(),False,0,dict(seconds=65.6))
        with self.assertRaises(ValueError):
            h.heat(order,[row,other,row])
        for _ in range(2):
            _,selection,teams,personal = h.heat(order,[row,other]*10)
            self.assertEqual(personal, {order[0]:10,order[1]:0})
            self.assertEqual(teams,personal)
            self.assertEqual(h.rank(order,selection),order)
        self.assertEqual(h.history[order[0]][4],20)

    def test_timing_is_specific_to_course_and_trigger(self):
        self.assertNotEqual(trigger_times('phase==1&corner==0',track()),
                            trigger_times('phase_random==1',track()))
        self.assertGreater(min(trigger_times('activate_count_end_after>=3',track())),5/6)
        both = [(1.,(.4,)),(1.,(.6,))]
        self.assertEqual(nth_activation(both,2,2000,2/3),(1.,1.))
        corners = track()
        corners['corners'] = [dict(start=200*i,length=140) for i in range(1,7)]
        seq = '@'.join(f'corner_random=={i}' for i in range(1,5))
        self.assertTrue(all(600<=z*2000<=740 for z in trigger_times(seq,corners)))

    def test_share_information_only_for_proportional_tiers(self):
        from advisor_personalize import proportional_tiers, pool_tiers
        defs = {str(i):definition('phase_random==1',value=v) for i,v in enumerate(
            (1500,3500,2500,4500,3000,5500),1)}
        defs['3']['branches'][0]['condition'] = 'phase_random==2'
        defs['4']['branches'][0]['effects'].append(dict(type=9,rawValue=150,targetType=1))
        ctx = RaceContext(defs,track(),{},runner(),[],field_profile([],defs))
        opts = {i:dict(id=i,group=7,forms=[i]) for i in range(1,7)}
        opts[6]['forms'].append(8)
        tiers = proportional_tiers(opts,{i:i for i in opts},defs,ctx,{5})
        self.assertEqual(tiers,[{1:1500,2:3500}])
        inputs = {1:.08,2:.04,3:.05}
        m = [inputs.copy() for _ in range(4)]
        pool_tiers(tiers,m,{1:90,2:86})
        self.assertEqual(m[3],inputs)
        self.assertLess(m[0][1],inputs[1])
        self.assertGreater(m[0][2],inputs[2])
        self.assertEqual(m[0][3],inputs[3])

    def test_contender_changes_only_one_close_alternative(self):
        from advisor_ranking import independent_contenders
        order = list(range(6))
        masks = {i:(15,15) for i in order}
        masks[4] = (240,240)
        scores = {i:.12-i*.001 for i in order}
        independent_contenders(order,scores,masks,128,4,.5)
        self.assertEqual(order[:4],[0,1,2,4])
        scores[4] = -.01
        independent_contenders(order,scores,masks,128,4,.5)
        self.assertEqual(order[:4],[0,1,2,3])
        self.assertEqual(sorted(order),list(range(6)))

    def test_runner_replacing_an_ally_is_not_an_extra_team_win(self):
        from advisor_comparison import Comparison
        def row(who,t,goal):
            return (bool(who),0 if who==2 else 3,(),False,int(bool(who) if goal=='team' else who==2),
                    dict(seconds=t,spurt=True),())
        # (challenger, leader) by winner. Repeat across a packet boundary.
        pairs = [(2,1),(1,2),(1,2),(2,0),(0,2),(0,2),(0,2),(1,0),(0,1),(2,2)]*10
        for mode in ('team','solo'):
            for reverse in (True,False):
                variants = [('Your plan',[],0,None),('Build A',[1],115,None)]
                if reverse:
                    variants.reverse()
                panel = Comparison(variants,100,mode)
                for start,end in [(0,37),(37,100)]:
                    panel.add((row(v,90+(j%10)*.001,mode)
                               for j,x in enumerate(pairs[start:end],start)
                               for v in (x[::-1] if reverse else x)),end-start)
                rows = {r['label']:r for r in panel.finish()}
                self.assertAlmostEqual(rows['Build A']['fastDecile'],90.)
                gap = rows['Your plan']['gap']
                self.assertEqual(gap['changes'],dict(won=10,lost=30,allyWon=10,allyLost=10,
                                                    fromAlly=10,toAlly=20))
                self.assertEqual((gap['gained'],gap['lost']),(20,40) if mode=='team' else (20,50))
                forward = panel.comparisons(int(reverse))['Build A']
                back = panel.comparisons(int(not reverse))['Your plan']
                self.assertEqual(forward['changes'],gap['changes'])
                self.assertEqual(back['changes'],dict(won=30,lost=10,allyWon=10,allyLost=10,
                                                     fromAlly=20,toAlly=10))
                for name,delta in [('personal',-.3),('team',-.2)]:
                    self.assertLess(forward[name][0],delta)
                    self.assertGreater(forward[name][1],delta)
                    self.assertEqual(forward[name],[-x for x in reversed(back[name])])

    def test_exhaustion_is_paired_across_packets_and_missing_flags_stay_unknown(self):
        from advisor_comparison import Comparison
        from advisor_interval import paired_win_interval
        def row(value):
            return False,3,(),value,0,dict(seconds=91.,spurt=False),()
        for goal in ('solo','team'):
            panel = Comparison([('Keep SP',[],0,None),('Your plan',[3],80,None),
                                ('Build A',[1],80,None),('Build B',[2],90,None)],120,goal)
            for lo,hi in ((0,7),(7,75),(75,120)):
                panel.add((row(flag) for i in range(lo,hi)
                           for flag in (False,i<10,5<=i<65,None if i==5 else False)),hi-lo)
            rows = panel.finish()
            self.assertEqual([r['empty'] for r in rows],[0,10,60,None])
            a = panel.comparisons(1)['Build A']
            b = panel.comparisons(2)['Your plan']
            self.assertEqual(a['exhaustion'],list(paired_win_interval(5,55,120,.05/3)))
            self.assertEqual(b['exhaustion'],[-x for x in reversed(a['exhaustion'])])
            self.assertLess(a['exhaustion'][1],0)
            self.assertNotIn('exhaustion',panel.comparisons(1)['Build B'])
            self.assertNotIn('exhaustion',panel.comparisons(3)['Your plan'])

    def test_conditioned_search_isolated_by_owner_and_checkout(self):
        """Even low-WR skills remain eligible and get matched controls.

        The synthetic runner wins only with the two linked skills together.
        Changing the ally can change the winner, without changing the team.
        """
        from unittest.mock import patch
        from advisor_optimizer import optimize
        from advisor_comparison import Comparison

        focal = runner(2,skills=[500],cardId=8301)
        teams = [[runner(2,1390+g,cardId=9700+j,group=g) for j in range(3)] for g in range(72)]
        mates = [runner(1,cardId=55),runner(3,cardId=56)]
        choices = [dict(id=i,group=1 if i==2 else i,price=100,forms=[i],conflict=None)
                   for i in range(1,18)]
        shop = dict(focal=focal,pending=True,budget=600,choices=choices,owned=[500])
        metadata = {str(i):definition('phase_random==1',value=1800) for i in range(1,18)}
        career = dict(evolutions={},skills={str(c['id']):dict(group=c['group']) for c in choices})
        def build(ids):
            return runner(2,skills=[500,*ids],cardId=8301),[]

        def experiment(goal,align=True,exchanges=True):
            class Engine:
                large = aligned = True
                refs = SimpleNamespace(course_data={'30':track()})
                matched = Races.matched
                def __init__(self):
                    self.draws = 0
                    self.validate = set()
                    self.rolls = set()
                    self.train = set()
                def submit(self, batch, prefix=None):
                    return batch
                def resolve(self, batch, skip=0, final=False):
                    for j,(p,others,seed,_) in enumerate(batch):
                        self.draws += 1
                        inventory = {s['id'] for s in p['uma']['skills']}
                        held = final and j>=skip
                        if held:
                            assert '_omit' not in p
                            assert ('_rolls' in p)==align
                            if align:
                                assert inventory<=set(json.loads(p['_rolls']))
                                self.rolls.add(p['_rolls'])
                        group = self.validate if held else self.train
                        group.update(r['uma']['group'] for r in others[2:])
                        won = {7,12}<=inventory
                        team = won or seed%3==0
                        place = 0 if won else 4
                        detail = dict(seconds=90+place*.1,spurt=True,ally=1,rival=.1 if won else -.1,partner=.2)
                        yield team,place,inventory,False,int(team if goal=='team' else won),detail,()
            engine = Engine()
            params = dict(seed=47,goal=goal,course=dict(courseId=30),budget=40000,
                          searchMode='thorough',ids=[],locked=[1],excluded=[3])
            with patch('advisor_optimizer.planner',return_value=build), \
                    patch('advisor_optimizer.evolution_plan',return_value=(focal,[])):
                variants,panel,scores,n = optimize(engine,shop,career,metadata,params,teams,mates,
                                                    [],lambda *_:None,collect=Comparison,align_final=align,
                                                    exchanges=exchanges)
            self.assertEqual(40000,engine.draws)
            self.assertEqual(params.get('matchedComparison',False),align)
            self.assertEqual(len(engine.rolls),int(align))
            self.assertTrue(all('_rolls' not in v[3] and '_draws' not in v[3] for v in variants))
            if align:
                self.assertEqual(json.loads(engine.rolls.pop()),
                                 sorted({s['id'] for v in variants for s in v[3]['uma']['skills']}))
            self.assertTrue(params['search']['conditioned'])
            self.assertTrue(params['search']['matchedDraws'])
            self.assertEqual(params['search']['seed'],47)
            self.assertEqual(params['search']['locked'],[1])
            self.assertEqual(params['search']['excluded'],[3])
            from advisor_comparison import inventory_key
            counts = params['search']['screening']
            builds = [v for v in variants if v[0].startswith('Build ')]
            self.assertEqual(len(builds),4)
            reinvest = align and exchanges
            self.assertEqual('Keep SP' in {r[0] for r in variants},not reinvest)
            self.assertEqual(params['search'].get('finalistsOnly',False),reinvest)
            self.assertEqual('exchanges' in params['search'],reinvest)
            self.assertEqual(params['search']['validation'],len(variants)*n)
            self.assertEqual(params['search']['training']+params['search']['validation'],40000)
            self.assertTrue(all(counts[inventory_key(v[3])]>0 for v in builds))
            self.assertLessEqual(sum(counts.values()),params['search']['training'])
            self.assertTrue(engine.train and engine.validate and engine.train.isdisjoint(engine.validate))
            self.assertEqual(set(scores),set(range(4,18)))
            self.assertTrue(all(s['pairs']>=2 for s in scores.values()))
            self.assertTrue(any({7,12}<=set(row[1]) for row in variants))
            for _,ids,price,_ in builds:
                self.assertLessEqual(price,shop['budget'])
                self.assertIn(1,ids)
                self.assertFalse({2,3}.intersection(ids))
            return [(r['ids'],r['solo'],r['team'],n) for r in panel.finish()]

        control = experiment('solo',False)
        self.assertEqual(experiment('solo',exchanges=False),control)
        updated = experiment('solo')
        self.assertEqual(experiment('team'),updated)
        self.assertGreaterEqual(updated[0][-1],control[0][-1])
        self.assertEqual(max(r[1] for r in updated),updated[0][-1])

    def test_search_log_counts_same_inventory_but_distinguishes_form_and_level(self):
        from advisor_comparison import inventory_key, screening_counts
        original = runner(skills=[120,170])
        changes = runner(skills=[170,120])
        changes['uma'].update(id='another',name='Not part of the index')
        evolved = runner(skills=[120,190])
        upgrade = runner(skills=[170,120])
        upgrade['uma']['skills'][0]['level'] = 5
        counts = screening_counts({(1,):30,(2,):17,(3,):0,(4,):47},
                                  {(1,):original,(2,):changes,(3,):evolved,(4,):upgrade})
        self.assertEqual(len(counts),2)
        self.assertEqual(counts[inventory_key(original)],47)
        self.assertEqual(inventory_key(original),inventory_key(changes))
        self.assertNotEqual(inventory_key(original),inventory_key(upgrade))
        self.assertNotIn(inventory_key(evolved),counts)
        self.assertNotIn('another',json.dumps(counts))

    def test_common_schedule_never_changes_real_inventory(self):
        entries = [runner(skills=[5,2,9]),runner(skills=[7,2])]
        result = Races.matched(SimpleNamespace(aligned=True),entries)
        self.assertTrue(all(json.loads(v['_rolls'])==[2,5,7,9] for v in result))
        self.assertIs(result[1]['_draws'],entries[1])
        self.assertEqual(result[0]['uma']['skills'],entries[0]['uma']['skills'])
        self.assertTrue(all('_rolls' not in v for v in entries))
        self.assertIs(Races.matched(SimpleNamespace(aligned=False),entries),entries)
        many = [runner(skills=range(j,j+100)) for j in (1,101)]
        self.assertIs(Races.matched(SimpleNamespace(aligned=True),many),many)


if __name__=='__main__':
    unittest.main()
