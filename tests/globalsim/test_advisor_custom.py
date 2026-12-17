"""Manual and reviewed OCR inputs must stay independent of career receipts."""
from pathlib import Path
import sys
import unittest
import sqlite3

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'desktop'))
from advisor_custom import custom_shop
from advisor_plans import evolution_plan
from career_advisor import comparison_variants
from game_race_data import offline_projection
from sandbox_inputs import APTITUDE_KEYS


class CustomAdvisorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.master = offline_projection()
        cls.metadata = cls.master['skills']
        cls.career = cls.master['career']

    def setUp(self):
        self.uma = dict(cardId=100201,stats=dict(speed=1200,stamina=800,power=1000,guts=700,wisdom=900),
                        aptitudes=dict.fromkeys(APTITUDE_KEYS,'A'),skills=[dict(id=100021,level=5)])
        self.data = dict(uma=self.uma,strategy=1,fast=True,budget=196,rank=5,completed=[],
                         offers=[dict(id=200431,hint=1,white=3)])

    def shop(self,**changes):
        return custom_shop(dict(self.data,**changes),self.master,self.metadata)

    def plan(self,shop,ids,keep=()):
        return evolution_plan(shop,ids,self.career,self.metadata,keep)[0]['uma']['skills']

    def test_native_skills_follow_installed_rank_and_fallback(self):
        from contextlib import closing
        from master_metadata import outfit_skills, outfit_availability
        from career_shops import native_skills
        with closing(sqlite3.connect(':memory:')) as db:
            self.assertEqual(outfit_skills(db),{})
            self.assertEqual(outfit_availability(db),{})
            db.executescript("""
                CREATE TABLE card_data(id,available_skill_set_id);
                INSERT INTO card_data VALUES(100201,3),(900000,0);
                CREATE TABLE skill_upgrade_description(card_id,start_date);
                INSERT INTO skill_upgrade_description VALUES(100201,1720000000),(100201,1740000000),(900000,1730000000);
                CREATE TABLE available_skill_set(id,available_skill_set_id,skill_id,need_rank);
                INSERT INTO available_skill_set VALUES(1,3,200432,0),(2,3,200431,5),(3,4,200552,1);
            """)
            self.assertEqual(outfit_availability(db),{'100201':1720000000})
            career = dict(self.career,outfitSkills=outfit_skills(db))
        self.assertEqual(native_skills(career,100201,4),{200432})
        self.assertEqual(native_skills(career,100201,5),{200432,200431})
        self.assertEqual(len(native_skills(career,100101,5)),7)
        self.assertEqual(native_skills(career,9001,5),set())

    def test_chain_discounts_and_partial_upgrade(self):
        shop = self.shop()
        self.assertEqual({s['id']:s['price'] for s in shop['choices']},{200432:84,200431:196})
        self.assertEqual(self.plan(shop,[200431])[-1]['id'],200431)
        self.assertEqual(self.plan(self.shop(completed=[10020101]),[200431])[-1]['id'],100201111)
        self.uma['skills'].append(dict(id=200432,level=1))
        upgrade = self.shop(budget=112)
        self.assertEqual([(s['id'],s['price']) for s in upgrade['choices']],[(200431,112)])
        self.assertEqual(len(self.plan(upgrade,[200431])),2)

    def test_preview_earned_gold_and_missing_evidence(self):
        self.uma['skills'].append(dict(id=200431,level=1))
        shop = self.shop(offers=[],budget=0,completed=[10020101])
        def preview(s):
            runner,options = evolution_plan(s,[],self.career,self.metadata,shop['initialGold'],preview=True)
            self.assertEqual(runner['uma']['skills'],self.uma['skills'])
            return next(e for e in options if e['id']==100201111)
        held = preview(shop)
        self.assertTrue(held['owned'] and held['afterPurchase'])
        self.assertFalse(held['active'])
        self.assertFalse(preview(dict(shop,rank=1))['afterPurchase'])
        self.assertIsNone(preview(dict(shop,rank=None))['afterPurchase'])
        missing = preview(dict(shop,counters=[]))
        self.assertIsNone(missing['afterPurchase'])
        self.assertTrue(any(c['description'] and c['total_count']==0 for group in missing['requirements'] for c in group))

    def test_test_runner_without_a_purchase(self):
        shop = self.shop(offers=[],budget=0)
        self.assertFalse(shop['choices'])
        variants,_ = comparison_variants(shop,self.career,self.metadata,dict(ids=[],edits={},optimize=False),None,None)
        self.assertEqual([r[0] for r in variants],['Your plan'])
        self.assertEqual(variants[0][3]['uma']['skills'],self.uma['skills'])

    def test_imported_forms_survive_missing_or_satisfied_milestones(self):
        for sid,completed in [(100201111,[]),(200431,[10020101])]:
            self.uma['skills'][1:] = [dict(id=sid,level=1)]
            shop = self.shop(offers=[],completed=completed)
            self.assertEqual(self.plan(shop,[],shop['initialGold']),self.uma['skills'])
            self.assertEqual(self.plan(shop,[],[100201111])[-1]['id'],200431)
            self.assertEqual(self.plan(shop,[])[-1]['id'],100201111)
            with self.assertRaises(ValueError):
                self.shop()

    def test_reject_invalid_inputs(self):
        for change in [dict(rank=6),dict(budget=-1),dict(strategy=0),dict(fast=1),
                       dict(completed=[1]),dict(offers=[dict(id=200431,hint=6)]),
                       dict(offers=self.data['offers']*2),dict(uma=dict(self.uma,aptitudes={})),
                       dict(uma=dict(self.uma,skills=[dict(id=100011,level=5)]))]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.shop(**change)
