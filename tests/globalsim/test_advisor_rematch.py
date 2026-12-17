"""Fresh head-to-head CM checks must never replace a finished search."""
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import sys
import threading
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'desktop'))
import career_advisor as core
from advisor_optimizer import explain_list, rematch
from advisor_batch import Races


def entrant(*ids):
    return dict(uma=dict(skills=[dict(id=i) for i in ids]))


class RematchTests(unittest.TestCase):
    def test_last_spurt_failures_use_the_whole_window_and_the_correct_build(self):
        from advisor_windows import SpurtWindows
        cond = 'distance_type==3&is_lastspurt==1&corner==0&order_rate>=20&order_rate<=60'
        skill = dict(wisdomCheck=1,alternatives=[dict(condition=cond)])
        refs = SimpleNamespace(skill_data={'5':skill,'6':skill,'7':dict(skill,alternatives=[
            dict(condition=cond,precondition='phase==1')]),'8':dict(skill,alternatives=skill['alternatives']*2)},
            course_data={'42':dict(distanceType=3)})
        sim = SimpleNamespace(report_windows=True,refs=refs)
        variants = [('Build A',[],0,entrant(6,7,8)),('Build B',[],0,entrant(5))]
        params = dict(course=dict(courseId=42))
        tracker = SpurtWindows(sim,variants,params)
        self.assertEqual(sim.spurt_watch,[5,6])
        def outcome(place,reading,skills=()):
            return (True,place,skills,False,0,dict(spurtRanks=reading),())
        stream = []
        for ranks,state,hit,place in [(1,1,False,0),(32|64,2,False,8),(1|16,2,False,0),
                (2,1,True,0),(0,1,False,1),(1|64,1,False,3),(16,1,True,1)]:
            stream.extend((outcome(place,ranks|(state<<11),[6] if hit else []),outcome(int(place==0),1<<9)))
        stream.extend((outcome(0,None),outcome(1,0)))
        for pair in zip(stream[::2],stream[1::2],strict=True):
            tracker.observe(pair)
        b,a = tracker.report()
        self.assertEqual((a['first'],a['last'],a['samples'],a['active'],a['gained'],a['lost']),(2,5,7,2,1,1))
        self.assertEqual((a['ahead'],a['aheadWins'],a['behind'],a['behindWins'],a['wit'],a['other'],a['noStraight']),
                         (1,1,1,0,1,1,1))
        self.assertEqual((b['id'],b['label'],b['noStraight']),(5,'Build B',7))
        refs.course_data['42']['distanceType'] = 4
        self.assertEqual(SpurtWindows(sim,variants,params).rows,[])
        self.assertEqual(sim.spurt_watch,[])
        sim.report_windows = False
        self.assertEqual(SpurtWindows(sim,variants,params).rows,[])


    def test_only_exclusive_tiers_with_equal_conditions_share_a_lottery(self):
        # The game master knows newer skills that the older reference lacks.
        catalog = {str(i):dict(groupId=(901 if i==7 else 762)) for i in range(1,8)}
        definitions = {str(i):dict(wisdomCheck=int(i!=6),alternatives=[
            dict(precondition='phase>=1' if i==4 else '',condition='corner_random==%d'%(2 if i==5 else 1),
                 effects=[dict(modifier=i*100)])]) for i in range(1,9)}
        a,b,c = entrant(1,7),entrant(3,7),entrant(2,4,5,6,7,8)
        initial = deepcopy([a,b,c])
        runner = SimpleNamespace(aligned=True,tier_draws=True,tier_metadata=catalog,
                                 refs=SimpleNamespace(skill_data=definitions))
        rows = Races.matched(runner,[a,b,c])
        self.assertEqual({row['_rolls'] for row in rows},{b'[[1,2,3],4,5,6,7,8]'})
        self.assertEqual([a,b,c],initial)
        self.assertIs(rows[1]['_draws'],b)
        self.assertEqual([r['uma'] for r in rows],[r['uma'] for r in initial])
        # Coexistence, unknown catalogs and old workers retain flat slots.
        self.assertEqual(Races.matched(runner,[a,entrant(1,3)])[0]['_rolls'],b'[1,3,7]')
        runner.tier_draws = False
        self.assertEqual(Races.matched(runner,[b,a])[0]['_rolls'],b'[1,3,7]')
        runner.tier_draws,runner.tier_metadata = True,None
        self.assertEqual(Races.matched(runner,[a,b])[0]['_rolls'],b'[1,3,7]')
        wide = [entrant(*range(1,101)),entrant(*range(101,194))]
        self.assertIs(Races.matched(runner,wide),wide)

    def test_new_trials_span_blocks_in_both_directions(self):
        n = 4098
        events = []
        fields = []
        def batch(tasks):
            events.append(len(tasks))
            for a,b in zip(tasks[::2],tasks[1::2],strict=True):
                self.assertEqual(a[1:],b[1:])
                self.assertEqual(a[0]['_rolls'],b[0]['_rolls'])
                self.assertNotEqual(a[1][0],a[1][1])
                fields.append(tuple(a[1]))
                # First: focal instead of a partner. Last: rival instead of focal.
                for winner in ((2,1) if len(fields)==1 else (0,2) if len(fields)==n else (0,0)):
                    yield (bool(winner),0 if winner==2 else 4,set(),winner==1,int(winner==2),
                           dict(spurt=True,seconds=100.),())
        engine = SimpleNamespace(batch=batch,matched=lambda rows:Races.matched(SimpleNamespace(aligned=True),rows))
        variants = [('Your plan',[1],100,entrant(1,9)),('Build B',[2],100,entrant(2,9))]
        result = rematch(engine,variants,dict(goal='solo',seed=5),[[i] for i in range(7)],[],n)
        self.assertEqual(events,[8192,4])
        self.assertEqual(len(set(sum(fields[:4],())[:7])),7)
        self.assertEqual((result['teams'],result['matchedRolls']),(7,True))
        a,b = result['rows']
        self.assertEqual([a['solo'],a['team'],a['empty'],b['solo'],b['team'],b['empty']],[1,1,0,1,2,1])
        self.assertEqual(a['samples'],n)
        # The two win changes were against fifth-place finishes.
        self.assertEqual(result['otherPlaces'],[[0,0,0,1,0,0,0,0]]*2)
        self.assertEqual(a['against']['Build B']['changes']['fromAlly'],1)
        self.assertEqual(a['against']['Build B']['changes']['lost'],1)
        self.assertEqual(b['against']['Your plan']['changes']['toAlly'],1)
        self.assertEqual(b['against']['Your plan']['changes']['won'],1)
        for metric in ('personal','team','exhaustion'):
            a1,a2 = a['against']['Build B'][metric]
            b1,b2 = b['against']['Your plan'][metric]
            self.assertAlmostEqual(a1,-b2)
            self.assertAlmostEqual(a2,-b1)

    def test_changed_wins_group_by_the_other_finish_in_order(self):
        variants = [('Build A',[1],100,entrant(1)),('Build B',[2],100,entrant(2))]
        def batch(tasks):
            for places in [(0,0),(1,0),(0,8),(2,3),(0,1),(0,1),(0,5)]:
                for place in places:
                    yield place==0,place,(),False,int(place==0),dict(spurt=True,seconds=90.),()
        result = rematch(SimpleNamespace(batch=batch,matched=lambda x:x),variants,
                         dict(goal='solo',seed=23),[[1],[2]],[],7)
        self.assertEqual(result['otherPlaces'],[[2,0,0,0,1,0,0,1],[1,0,0,0,0,0,0,0]])
        self.assertEqual([row['solo'] for row in result['rows']],[5,2])

    def test_rematch_counts_only_opposing_roles_and_preserves_winner_totals(self):
        # Teams contribute zero, one, or two opposing debuffers.
        teams = [[dict(debuffer=j<i) for j in range(3)] for i in (0,0,0,1,1,2,2)]
        partners = [dict(debuffer=True)]*2
        variants = [('Build A',[1],100,entrant(1)),('Your plan',[2],100,entrant(2))]
        seen = []
        def batch(tasks):
            for a,b in zip(tasks[::2],tasks[1::2],strict=True):
                count = sum(p['debuffer'] for p in a[1][2:])
                seen.append(min(2,count))
                for win,team,hp in ((not count,count<2,count>=2),(count==1,True,False)):
                    yield team,0 if win else 2,(),hp,int(win),dict(spurt=True,seconds=90.),()
        engine = SimpleNamespace(batch=batch,matched=lambda rows:rows)
        args = dict(goal='solo',seed=51,rivalRoles=True)
        result = rematch(engine,variants,args,teams,partners,4101)
        groups = result['byDebuffers']
        self.assertEqual([g['debuffers'] for g in groups],[0,1,2])
        self.assertEqual([g['samples'] for g in groups],[seen.count(i) for i in range(3)])
        for i,row in enumerate(result['rows']):
            for k,name in (('personal','solo'),('team','team'),('exhaustion','empty')):
                self.assertEqual(sum(g[k][i] for g in groups),row[name])
        self.assertGreater(groups[0]['personal'][2],0)
        self.assertLess(groups[1]['personal'][3],0)
        self.assertGreater(groups[2]['exhaustion'][2],0)
        self.assertNotIn('byDebuffers',rematch(engine,variants,dict(args,rivalRoles=False),teams,partners,64))
        self.assertEqual(rematch(engine,variants,args,teams[:3],partners,64)['byDebuffers'],[])

    def test_rematch_keeps_changed_activations_and_reliable_condition_counts(self):
        variants = [('Build A',[1],100,entrant(1,7)),('Your plan',[2],100,entrant(2,7))]
        def batch(tasks):
            for i in range(len(tasks)//2):
                for side in (0,1):
                    detail = dict(spurt=not side,seconds=91.,rushed=bool(side))
                    yield False,2,{7} if side or i%2 else {1,7},False,0,detail,()
        def compare(callback):
            return rematch(SimpleNamespace(batch=callback,matched=lambda rows:rows),variants,
                           dict(goal='team',seed=61),[[1],[2]],[],4100)
        result = compare(batch)
        self.assertEqual([r['activations'] for r in result['rows']],[{'1':2050},{'2':0}])
        counts = result['conditions']
        self.assertEqual(counts['rushed'][:2],[0,4100])
        self.assertEqual(counts['spurt'][:2],[4100,0])
        self.assertLess(counts['rushed'][3],0)
        self.assertGreater(counts['spurt'][2],0)
        def missing(tasks):
            for row in batch(tasks):
                if len(tasks)<8192:
                    row[5].pop('rushed')
                yield row
        self.assertNotIn('rushed',compare(missing)['conditions'])

    def test_shared_activation_shifts_span_blocks_and_ignore_unrelated_or_unknown_skills(self):
        first,second = entrant(1,3,4,5,6,7),entrant(2,3,4,5,6,7)
        second['uma']['skills'][-1]['level'] = 2
        variants = [('Build A',[1],100,first),('Your plan',[2],100,second)]
        def batch(tasks):
            for i in range(len(tasks)//2):
                # Skill 3 changes in both directions, 4 is one-sided and 5
                # has one extra activation. Skill 6 never activates.
                a = {1,3,5,7} if i%4!=3 else {1,7}
                b = {2,4,5} if i%4!=3 else {2,3,4}
                if i==0 and len(tasks)<8192:
                    b.discard(5)
                for ids in (a,b):
                    yield False,2,ids,False,0,dict(spurt=True,seconds=91.),()
        def check(emit):
            return rematch(SimpleNamespace(batch=emit,matched=lambda rows:rows),variants,
                           dict(goal='solo',seed=61),[[1],[2]],[],4100)
        from advisor_interval import paired_win_interval
        report = check(batch)
        shifts = report['sharedActivations']
        self.assertEqual(set(shifts),{'3','4'})
        self.assertEqual(shifts['3'],[3075,1025,*paired_win_interval(3075,1025,4100,.05/4)])
        self.assertEqual(shifts['4'][:2],[0,4100])
        self.assertLess(shifts['4'][3],0)
        self.assertEqual([r['activations'] for r in report['rows']],[{'1':4100},{'2':4100}])
        def incomplete(tasks):
            for i,row in enumerate(batch(tasks)):
                yield (*row[:2],None,*row[3:]) if i==1 and len(tasks)<8192 else row
        self.assertNotIn('sharedActivations',check(incomplete))

    def test_grouped_outcomes_do_not_treat_missing_hp_as_safe(self):
        from advisor_comparison import LineupSplits
        check = LineupSplits(roles=True)
        rows = [(True,0,(),False),(False,3,(),None)]*2
        fields = [[{}]*8,[{}]*2+[dict(debuffer=True)]*6]
        self.assertEqual(list(check.observe(fields,rows)),rows)
        self.assertTrue(all('exhaustion' not in g for g in check.report()))
        for counts,values in [(fields[:1],rows),(fields,rows[:3])]:
            with self.assertRaises(ValueError):
                list(check.observe(counts,values))

    def test_rematch_splits_by_base_strategy_including_teammates_and_roles(self):
        from advisor_comparison import LineupSplits
        blank = [dict(strategy=2)]*8
        fields = []
        for count in (0,1,2):
            for position in (None,0,5):
                field = [dict(v,debuffer=2<=j<2+count) for j,v in enumerate(blank)]
                if position is not None:
                    field[position]['strategy'] = 5 if position==0 else 1
                fields.append(field)
        rows = [(True,0,(),True),(False,4,(),False)]*len(fields)
        splits = LineupSplits(roles=True,strategy=1)
        self.assertEqual(list(splits.observe(fields,rows)),rows)
        report = splits.tables()
        self.assertEqual(report['strategy'],1)
        self.assertEqual([g['samples'] for g in report['byStrategy']],[3,6])
        self.assertEqual([g['samples'] for g in report['byDebuffers']],[3,3,3])
        self.assertEqual([g['samples'] for g in report['byLineup']],[1,2]*3)
        for dataset in ('byStrategy','byLineup','byDebuffers'):
            for item in report[dataset]:
                for name in ('personal','team','exhaustion'):
                    self.assertEqual(item[name][:2],[item['samples'],0])
        # Role information can be absent. An incomplete field cannot be
        # inferred to contain zero other runners using a given strategy.
        splits = LineupSplits(strategy=1)
        list(splits.observe(fields,rows))
        self.assertEqual(set(splits.tables()),{'strategy','byStrategy'})
        list(splits.observe([blank[:-1]],rows[:2]))
        self.assertEqual(splits.tables(),{})

    def test_rematch_splits_match_counts_across_worker_packets(self):
        teams = [[dict(strategy=s,debuffer=i==0 and s==4) for i in range(3)] for s in (1,3,4,2,3)]
        variants = [('Build A',[1],100,dict(entrant(1),strategy=4)),
                    ('Your plan',[2],100,dict(entrant(2),strategy=4))]
        def batch(tasks):
            for a,b in zip(tasks[::2],tasks[1::2],strict=True):
                shared = any(p['strategy']==4 for p in a[1])
                for win in (shared,not shared):
                    yield win,0 if win else 4,(),False,int(win),dict(spurt=True,seconds=90.),()
        engine = SimpleNamespace(batch=batch,matched=lambda rows:rows)
        def draw(partners):
            return rematch(engine,variants,dict(goal='team',seed=50,rivalRoles=True),teams,partners,4102)
        groups = draw([dict(strategy=2)]*2)
        self.assertEqual(len(groups['byLineup']),2)
        self.assertEqual(sum(g['samples'] for g in groups['byStrategy']),4102)
        alone,company = groups['byStrategy']
        self.assertFalse(alone['shared'])
        self.assertTrue(company['shared'])
        self.assertEqual(alone['personal'][:2],[0,alone['samples']])
        self.assertEqual(company['personal'][:2],[company['samples'],0])
        self.assertNotIn('byStrategy',draw([dict(strategy=4)]*2))
        variants[0][3]['strategy'] = 3
        self.assertNotIn('byStrategy',draw([dict(strategy=2)]*2))

    def test_impact_shares_rolls_even_when_one_upgrade_disappears(self):
        def plan(ids):
            return entrant(*([31] if 1 in ids else [30]),*([21] if 2 in ids else [])),[]
        def batch(tasks):
            a,b,c = [task[0] for task in tasks[:3]]
            self.assertEqual(a['_rolls'],b['_rolls'])
            self.assertEqual(a['_rolls'],c['_rolls'])
            self.assertNotIn('_omit',c)
            self.assertEqual(b['_draws'],entrant(30,21))
            self.assertEqual(c['_draws'],entrant(31))
            for _ in tasks:
                yield False,3,(),False,0
        engine = SimpleNamespace(batch=batch,aligned=True)
        engine.matched = lambda rows:Races.matched(engine,rows)
        with patch('advisor_optimizer.planner',return_value=plan):
            result = explain_list(engine,{},{},{},dict(goal='solo',seed=5),[],[],[],[],[1,2])
        self.assertEqual(len(result['items']),2)

    def setUp(self):
        @dataclass
        class Runtime:
            cancel_event: object = None
        a = self.a = core.Advisor.__new__(core.Advisor)
        a.stop = threading.Event()
        a.mutex,a.download_lock = threading.Lock(),threading.Lock()
        a.thread,a.rematch_progress = None,None
        tags = dict(event='cm',catalog='catalog',course={},engine='abc')
        p = dict(**tags,kind='cm',goal='solo',field='digest',source='snap',snapshot=3,shop='current',
                 edits={},keepGold=[90],searchGold=[],allies=['x','y'],fieldMode='mixed',style=0)
        a.status = dict(phase='complete',identity='done',params=p,rows=[
            dict(label='Your plan',ids=[10],cost=90,evolved=[]),
            dict(label='Build C',ids=[10],cost=90,evolved=[90])])
        a.bundle,a.templates,a.career,a.metadata = dict(artifact_sha256='abc'),SimpleNamespace(refs=None),dict(evolutions={'90':{}}),{}
        a.event,a.catalog,a.course = p['event'],p['catalog'],p['course']
        a.field = dict(meta=dict(digest='digest',snapshot=3,source='snap'),teams=[[entrant(i)] for i in range(100,132)])
        a.service = SimpleNamespace(sandbox=SimpleNamespace(installed=lambda bundle:(None,Runtime())),closed=threading.Event())
        a.umas = dict(x=entrant(2),y=entrant(3))
        a.configured = lambda *args:dict(choices=[dict(id=10,price=90)])
        self.body = dict(identity='done',id='one',labels=['Build C','Your plan'])
        self.plan = lambda *args,skip:(entrant(10 if skip else 90),[])

    def test_only_current_saved_cm_rows_and_exact_evolutions_are_valid(self):
        a,b = self.a,self.body
        for invalid in (dict(id=''),dict(identity='stale'),dict(labels=['Build C','Build C']),
                        dict(labels=['Your plan','Recorded']),dict(labels=['Build A','Build C'])):
            with self.assertRaises(ValueError),patch.object(core,'evolution_plan',self.plan):
                a.dispatch('rematch',{**b,**invalid})
        before = deepcopy(a.status)
        for key,value in (('kind','custom'),('field','another'),('source',None),('engine','x'),
                          ('allies',['x','z']),('goal','trials'),('searchGold',[90])):
            a.status = deepcopy(before)
            a.status['params'][key] = value
            with self.assertRaises(ValueError),patch.object(core,'evolution_plan',self.plan):
                a.dispatch('rematch',b)
        self.assertIsNone(a.rematch_progress)

    def test_preserves_original_and_uses_each_finalists_evolution_choice(self):
        a = self.a
        before = deepcopy(a.status)
        def execute(races,variants,params,teams,partners,n):
            self.assertEqual([v[3] for v in variants],[entrant(90),entrant(10)])
            self.assertEqual(n,20000)
            self.assertEqual(params['raceCount'],2*n)
            self.assertEqual([a.umas['x'],a.umas['y']],partners)
            self.assertEqual(a.dispatch('rematch-progress',dict(id='old',stop=True)),{})
            self.assertFalse(a.stop.is_set())
            self.assertEqual(a.dispatch('rematch-progress',dict(id='one'))['total'],2*n)
            return {'ok':True}
        with patch.object(core,'Races') as engine,patch.object(core,'evolution_plan',self.plan),patch.object(core,'rematch',execute):
            self.assertEqual(a.dispatch('rematch',self.body),{'ok':True})
            engine.return_value.close.assert_called_once()
        self.assertEqual(a.status,before)
        self.assertIsNone(a.rematch_progress)
        self.assertEqual(a.dispatch('rematch-progress',dict(id='one',stop=True)),{})
        self.assertFalse(a.stop.is_set())

    def test_cancel_and_failure_clean_up_without_touching_result(self):
        a = self.a
        before = deepcopy(a.status)
        def execute(*_):
            a.dispatch('rematch-progress',dict(id='one',stop=True))
            self.assertTrue(a.stop.is_set())
            raise failure
        for failure in (InterruptedError(),core._WorkerFailure('CANCELLED','Analysis was interrupted')):
            with patch.object(core,'Races') as engine,patch.object(core,'evolution_plan',self.plan),patch.object(core,'rematch',execute):
                with self.assertRaisesRegex(ValueError,'stopped'):
                    a.dispatch('rematch',self.body)
                engine.return_value.close.assert_called_once()
        self.assertEqual(a.status,before)
        self.assertIsNone(a.rematch_progress)
