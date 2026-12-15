"""Exercise collector writes, career signals, legacy upgrades and comparison restoration."""
from pathlib import Path
import json
import sys
import tempfile
import threading
from types import SimpleNamespace
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/'desktop'),str(ROOT/'scripts/proxy')]
from career_advisor import Advisor, VERSION, matched_comparison, saved_selection
from career_projection import compact, save_shop, read_shop, SHOP
from career_shops import VENUS, fingerprint, recover, latest_open
from game_race_data import offline_projection


class CareerReconnectTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.master = offline_projection()
        cls.career = cls.master['career']

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cache = Path(tmp.name)/'cache'
        (self.cache/'responses').mkdir(parents=True)
        self.service = SimpleNamespace(data_dir=Path(tmp.name),closed=threading.Event(),
                                       game_race_data=SimpleNamespace(read=lambda:self.master))
        self.z = dict(turn=78,playing_state=5,state=3,scenario_id=5,card_id=100101,start_time=100,single_mode_chara_id=2,
                      speed=1200,power=980,stamina=812,wiz=761,guts=620,skill_point=135,fans=90000,
                      proper_distance_middle=8,proper_ground_turf=7,proper_running_style_nige=7,
                      skill_array=[dict(skill_id=100101,level=1)],race_running_style=1,
                      chara_effect_id_array=[],skill_tips_array=[dict(group_id=20001,rarity=1,level=3)],
                      skill_upgrade_info_array=[dict(condition_id=i,total_count=2,current_count=1) for i in (1,2)])
        self.history = [dict(result_rank=i,irrelevant='unused') for i in (1,4,1)]
        self.trace = self.cache/'api-trace.jsonl'

    def capture(self, route='load', history=None, **changes):
        payload = dict(data=dict(chara_info=dict(self.z,**changes),race_history=history))
        save_shop(self.cache,payload,VENUS+route)

    def legacy(self, route, n):
        meta = dict(route=VENUS+route,status=200,at=f'2026-12-01T00:00:0{n}+00:00')
        name = f'20261201T00000{n}-0000000{n}.json'
        payload = dict(data=dict(chara_info=self.z,race_history=self.history))
        (self.cache/'responses'/name).write_text(json.dumps(dict(meta,body=compact(payload,meta['route']))))
        with self.trace.open('a') as f:
            f.write(json.dumps(dict(meta,file=name))+'\n')

    def test_reopen_same_shop_preserves_draft_key_and_signal(self):
        self.capture('race_end',self.history,playing_state=4)
        self.capture('check_event')
        advisor = Advisor(self.service)
        before = advisor.signal()
        shop = recover(self.cache,self.career)
        self.assertEqual(before['revision'],shop['key'])
        self.capture(skill_upgrade_info_array=self.z['skill_upgrade_info_array'][::-1])
        self.assertEqual(advisor.signal(),before)
        self.assertEqual(Advisor(self.service).signal(),before)
        self.assertEqual(recover(self.cache,self.career)['key'],shop['key'])
        for edit in [dict(skill_point=134),dict(speed=1199),dict(chara_effect_id_array=[7]),
                     dict(skill_tips_array=[dict(group_id=20001,rarity=1,level=2)]),
                     dict(skill_upgrade_info_array=[])]:
            self.capture(**edit)
            self.assertEqual(advisor.signal()['career'],before['career'])
            self.assertNotEqual(advisor.signal()['revision'],before['revision'])
        self.capture(skill_point=0)
        self.assertTrue(advisor.signal()['evolving'])
        self.assertTrue(recover(self.cache,self.career)['evolving'])

    def test_upgrade_with_only_load_reuses_exact_history_and_legacy_comparison(self):
        self.legacy('race_end',1)
        self.legacy('check_event',2)
        old = recover(self.cache,self.career)
        legacy_key = fingerprint({k:v for k,v in old.items() if k not in ('key','career')})[:24]
        params = dict(shop=legacy_key,version=VERSION)
        saved = dict(phase='complete',params=params,rows=[],identity=fingerprint([params,[],{}]))
        self.capture()
        raw = (self.cache/SHOP).read_bytes()
        current = recover(self.cache,self.career)
        self.assertEqual(current['key'],old['key'])
        self.assertEqual(current['focal']['uma']['careerWins'],2)
        self.assertEqual(Advisor(self.service).signal()['revision'],old['key'])
        restored = matched_comparison(saved,self.cache,current)
        self.assertEqual(restored['params']['shop'],current['key'])
        self.assertEqual(restored['identity'],fingerprint([restored['params'],[],{}]))
        self.assertEqual(saved['params']['shop'],legacy_key)
        self.assertIsNone(matched_comparison(dict(saved,rows=[{}]),self.cache,current))
        self.assertEqual((self.cache/SHOP).read_bytes(),raw)
        self.capture(skill_point=120)
        changed = recover(self.cache,self.career)
        self.assertEqual(changed['budget'],120)
        self.assertIsNone(matched_comparison(saved,self.cache,changed))
        self.capture(start_time=101)
        self.assertIsNone(recover(self.cache,self.career))
        self.assertIsNone(Advisor(self.service).signal())
        self.capture(history=self.history,start_time=101)
        other = recover(self.cache,self.career)
        self.assertNotEqual(other['key'],old['key'])
        self.assertIsNone(matched_comparison(saved,self.cache,other))

    def test_no_history_does_not_reuse_another_career_or_guess_wins(self):
        self.legacy('race_end',1)
        self.legacy('finish',2)
        self.capture()
        self.assertIsNotNone(latest_open(self.cache))
        self.assertIsNone(recover(self.cache,self.career))
        self.trace.unlink()
        self.capture(history=[dict(result_rank=1),dict(invalid=0)])
        self.assertIsNone(recover(self.cache,self.career))
        self.assertIsNone(Advisor(self.service).signal())
        self.capture(history=self.history)
        self.capture()
        self.assertEqual(recover(self.cache,self.career)['focal']['uma']['careerWins'],2)
        self.assertNotIn('unused',(self.cache/SHOP).read_text())

    def test_history_survives_bounded_rollover(self):
        self.capture('check_event',playing_state=4)
        self.capture('race_end',self.history)
        self.capture('check_event')
        original = Advisor(self.service).signal()
        for i in range(50):
            self.capture('load' if i%2 else 'check_event')
        self.assertLessEqual(len(read_shop(self.cache/SHOP)),40)
        self.assertEqual(Advisor(self.service).signal(),original)
        self.assertEqual(recover(self.cache,self.career)['focal']['uma']['careerWins'],2)

    def test_selection_only_recovery_validates_cost_groups_and_teammates(self):
        params = dict(shop='shop',ids=[1],allies=['same','gone'],locked=[1],excluded=[2],seed=1234)
        shop = dict(budget=90,choices=[dict(id=i,group=1,price=90,conflict=None) for i in (1,2)])
        result = saved_selection(params,shop,{'same':{}})
        self.assertEqual(result['ids'],[1])
        self.assertEqual(result['allies'],['same',''])
        self.assertNotIn('seed',result)
        self.assertIsNone(saved_selection(dict(params,locked=[]),dict(shop,budget=80),{}))
        self.assertIsNone(saved_selection(dict(params,ids=[1,2],excluded=[]),dict(shop,budget=500),{}))
        self.assertIsNone(saved_selection(dict(params,ids=[99],locked=[]),shop,{}))
