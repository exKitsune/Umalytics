"""Teammate slots, opponent ownership and stage isolation."""
from pathlib import Path
from random import Random
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'desktop'))
from advisor_batch import team_ids
from advisor_context import RaceContext, field_profile
from advisor_optimizer import draw_lineup
from advisor_opponents import OpponentStudy
from advisor_partners import ally_slots, event_partners
from advisor_sampling import TeamDeck, partition
from career_advisor import matching_search
from test_advisor_transfer import runner, track


class PartnerTests(unittest.TestCase):
    def setUp(self):
        self.shop = dict(focal=runner(charaId=1),choices=[])
        self.teams = [[runner(style=j+1,charaId=j+1,owner=i) for j in range(3)] for i in range(32)]
        self.p = dict(goal='team',allies=['',''],field=True,course={'courseId':1})

    def test_slot_validation_and_saved_comparisons(self):
        self.assertEqual(ally_slots([], 'solo',{}),['',''])
        self.assertEqual(ally_slots(['v'], 'team',{'v':1}),['v',''])
        self.assertEqual(ally_slots(['','v'], 'loh',{'v':1}),['','v'])
        self.assertEqual(ally_slots([], 'trials',{}),[])
        self.assertEqual(ally_slots([], 'time',{}),[])
        for keys in (['missing'],['a',None],['a','',''],['',0]):
            with self.assertRaises(ValueError):
                ally_slots(keys,'team',{'a':1})
        prev = dict(phase='complete',params=dict(self.p,optimize=True))
        self.assertTrue(matching_search(prev,self.p))
        self.assertFalse(matching_search(prev,dict(self.p,allies=['','v'])))

    def test_borrowed_pair_is_intact_and_not_a_rival(self):
        for owners in partition(self.teams,77):
            deck = TeamDeck(owners,74)
            rng = Random(68)
            picks = event_partners(owners,self.shop,self.p,[],71)
            replay = event_partners(owners,self.shop,self.p,[],71)
            field = dict(teams=self.teams,meta={'courseId':1})
            study = OpponentStudy(field,self.p,self.shop)
            seen = set()
            for index in range(256):
                others,seed,settings = draw_lineup(rng,deck,picks,[],[],index)
                self.assertEqual(len(others),8)
                self.assertEqual({p['uma']['charaId'] for p in others[:2]},{2,3})
                owner = others[0]['uma']['owner']
                self.assertEqual(others[1]['uma']['owner'],owner)
                rivals = study.labels([(None,others,seed,settings)])
                self.assertNotIn(owner,rivals)
                self.assertEqual(others[:2],replay.draw([self.teams[i] for i in rivals]))
                seen.add(owner)
            self.assertEqual(seen,{t[0]['uma']['owner'] for t in owners})

    def test_single_pin_and_league_competitors(self):
        for slots in (['v',''],['','v']):
            fixed = runner(charaId=2)
            params = dict(self.p,goal='loh',allies=slots)
            picks = event_partners(self.teams,self.shop,params,[fixed],99)
            others,_,_ = draw_lineup(Random(59),self.teams[:1],picks,list(range(10)),[],0)
            self.assertIs(others[slots.index('v')],fixed)
            self.assertEqual(others[slots.index('')]['uma']['charaId'],3)
            self.assertEqual(others[2:5],self.teams[0])
            self.assertEqual(len(others),11)
            self.assertEqual(team_ids(12,params)[:6],(1,1,1,2,2,2))
        pinned = self.teams[0][1:]
        self.assertIs(event_partners(self.teams,self.shop,dict(self.p,allies=['a','b']),pinned,1),pinned)
        self.assertEqual(event_partners([],self.shop,dict(goal='trials',allies=[]),[],1),[])

    def test_model_uses_average_teammate_inputs(self):
        profile = field_profile(self.teams,{})
        focal = self.shop['focal']
        draws = [[runner(1),runner(2)],[runner(2),runner(2)]]
        ctx = RaceContext({},track(),dict(season=2),focal,[],profile)
        ctx.average_partners(focal,draws,profile)
        self.assertEqual(ctx.base['partners'],2)
        self.assertEqual(ctx.base['team_style'],1.5)
        self.assertAlmostEqual(ctx.base['expected_front'],profile['styles'][0]+.5)
        self.assertEqual(ctx.conditions['season'],2)
