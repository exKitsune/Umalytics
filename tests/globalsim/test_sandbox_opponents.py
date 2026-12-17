"""Synthetic snapshots exercise the same picker, schedule and replay paths as CM teams."""
from copy import deepcopy
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from test_sandbox import setup, references
import sandbox_inputs as inputs
import sandbox_opponents as opponents
from globalsim_bridge.cache_storage import summary_bytes
from sandbox_service import public_summary
from skill_automation import skill_targets


class Opponents(TestCase):
    def setUp(self):
        self.setup = setup()
        self.setup.update(autoPopularity=True,count=10)
        self.source = dict(event='cm23',digest='a'*64)
        self.rule = dict(self.source,mode='mixed',filters={})
        self.setup['teams'] = [dict(id=0,name='Mine'),dict(id=1,name='One',rotation=self.rule),
                               dict(id=2,name='Two',rotation=self.rule)]
        for i,p in enumerate(self.setup['participants']):
            p['team'] = i//3
        self.refs = references()
        self.refs.course_data['101'].update(turn=1,raceTrackId=10001)
        self.refs.metadata['popularitySkills'] = {
            '11':dict(popularityBonuses=[dict(stat=1,value=40)],branches=[dict(condition='running_style==1')]),
            '22':dict(popularityBonuses=[])}
        teams = []
        for i in range(6):
            trio = []
            for j in range(3):
                uma = deepcopy(self.setup['participants'][j]['uma'])
                uma['stats']['speed'] = 900+i*100+j
                uma['cardId'] += 100*(3*i+j)
                uma['charaId'] = uma['cardId']//100
                if j==2:
                    uma['skills'] = [dict(id=22,level=3)]
                trio.append(dict(uma=uma,strategy=1 if j<2 else 3,surface='A',distance='B',strategyAptitude='S'))
            teams.append(trio)
        self.field = dict(teams=teams,records=[[100,60-i,20,20,20-i] for i in range(6)])
        self.prepared = opponents.TeamPool(SimpleNamespace(field=self.field,pool=self.source))
        self.value = inputs.setup(self.setup)

    def draws(self,value,seeds=None):
        with patch.object(opponents,'load',return_value=self.prepared) as load:
            result = opponents.schedule(None,value,self.refs,seeds)
            load.assert_called_once()
            return result

    def test_pool_validation_without_native_packets(self):
        from advisor_batch import Templates
        settings = {'courseId':101}
        teams = self.field['teams']
        templates = Templates(self.refs).load(deepcopy(teams),settings,encode=False)
        self.assertFalse(templates.templates)
        for invalid in (dict(strategy=9), dict(surface='Z'),
                        dict(uma=dict(teams[0][0]['uma'],skills=[dict(id=999999,level=1)]))):
            modified = deepcopy(teams)
            modified[-1][-1].update(invalid)
            for encode in (False,True):
                with self.assertRaises(ValueError):
                    Templates(self.refs).load(modified,settings,encode=encode)

    def test_preload_joins_run_and_invalidates_changed_local_data(self):
        from career_advisor import Advisor
        with TemporaryDirectory() as folder:
            sandbox=SimpleNamespace(installed=lambda:(None,None))
            advisor=Advisor(SimpleNamespace(data_dir=Path(folder),closed=threading.Event(),sandbox=sandbox))
            path=advisor.dataset_path('cm23')
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(b'first')
            reading,release=threading.Event(),threading.Event()
            def read(*args,**kwargs):
                self.assertFalse(kwargs['encode'])
                reading.set()
                self.assertTrue(release.wait(5))
                return self.prepared
            with (patch.object(advisor,'read_field',side_effect=read) as load,
                  patch.object(opponents,'references',return_value=self.refs),
                  patch.object(opponents.advisor_field,'refresh') as download,
                  ThreadPoolExecutor(2) as workers):
                pending=workers.submit(advisor.dispatch,'simulator-preload',dict(events=['cm22','cm23','cm23']))
                self.assertTrue(reading.wait(5))
                running=workers.submit(opponents.schedule,advisor,self.value,self.refs)
                release.set()
                self.assertEqual(pending.result(),dict(ready=['cm23']))
                self.assertEqual(running.result(),self.draws(self.value))
                load.assert_called_once()
                path.write_bytes(b'new snapshot')
                load.side_effect=ValueError('bad snapshot')
                self.assertEqual(opponents.preload(advisor,['cm23']),dict(ready=[]))
                with self.assertRaisesRegex(ValueError,'incompatible'):
                    opponents.schedule(advisor,self.value,self.refs)
                with self.assertRaises(ValueError):
                    opponents.preload(advisor,['../../invalid'])
                download.assert_not_called()
                self.assertIsNone(advisor.prepared_field)

    def test_filters_match_one_member_and_count_whole_teams_once(self):
        def search(mode='mixed',**filters):
            return opponents.matches(self.field,dict(mode=mode,filters=filters))
        self.assertEqual(search('strong',style=1),[0,1,2])
        self.assertEqual(search('reserve',style=1,speed=1300),[4,5])
        self.assertEqual(search(style=1,skills=[22]),[])
        self.assertEqual(search(style=3,skills=[22],team=56,maximums=dict(personal=16)),[4])
        self.field['records'][4] = None
        self.assertEqual(search(races=50,maximums=dict(team=56)),[5])
        with self.assertRaises(ValueError):
            search(speed=1400,maximums=dict(speed=1200))

    def test_deterministic_distinct_trios_and_fixed_exclusion(self):
        self.value['teams'][0]['pick'] = dict(self.source,index=1)
        self.value['teams'][1]['rotation']['mode'] = 'strong'
        draws = self.draws(self.value)
        self.assertEqual(draws,self.draws(self.value))
        self.assertGreater(len({draw['6']['sourceIndex'] for draw in draws}),1)
        for draw in draws:
            a,b = draw['3']['sourceIndex'],draw['6']['sourceIndex']
            self.assertIn(a,(0,2))
            self.assertNotIn(b,(1,a))
            self.assertEqual([r['sourceIndex'] for r in draw.values()],[a]*3+[b]*3)
        self.assertEqual(skill_targets(self.value),[('0',11),('1',11),('2',11)])

    def test_reject_stale_or_impossible_rotation(self):
        with self.assertRaisesRegex(ValueError,'snapshot'):
            self.draws(dict(self.value,teams=[dict(id=1,name='One',rotation=dict(self.rule,digest='b'*64))]))
        for t in self.value['teams'][1:]:
            t['rotation']['filters'] = dict(speed=1400)
        with self.assertRaisesRegex(ValueError,'distinct'):
            self.draws(self.value)
        self.setup['participants'][4]['team'] = None
        with self.assertRaisesRegex(ValueError,'reserved'):
            inputs.setup(self.setup)

    def test_paired_draws_and_cached_inputs_equal_independent_preparation(self):
        alternate = deepcopy(self.value['participants'][0]['uma'])
        alternate['stats']['speed'] += 20
        self.value.update(variations=dict(participantId='0',builds=[alternate]))
        seeds = list(range(10,20))
        draws = self.draws(self.value,seeds)
        prepared = inputs.PreparedInputs(self.value,self.refs,seeds)
        for i in range(20):
            draw = draws[i%10]
            view = opponents.apply_draw(prepared.setup_for(i),draw)
            actual = prepared.prepare(i,view)
            expected = inputs.prepare(opponents.apply_draw(self.value,draw),self.refs,i,seeds)
            self.assertEqual(actual,expected)
            self.assertEqual(actual[0]['horses'][3]['distanceAptitude'],'B')
            self.assertEqual(actual[0]['horses'][5]['skills'][0]['level'],3)

    def test_public_progress_omits_private_builds(self):
        draw = self.draws(self.value)[0]
        row = public_summary(summary_bytes(dict(_draw=draw,runners=[dict(id='0'),dict(id='4')])))
        self.assertNotIn('_draw',row)
        self.assertEqual(row['runners'][0],dict(id='0'))
        self.assertEqual(row['runners'][1]['cardId'],draw['4']['uma']['cardId'])
