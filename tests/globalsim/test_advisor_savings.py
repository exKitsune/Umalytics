"""Cost comparisons must preserve race effects and evolution progress."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'desktop'))
from advisor_savings import same_boosts


def speed(trigger,amount):
    effect = dict(type=27,target=1,modifier=amount,valueUsage=1,additionalActivate=0)
    alt = dict(condition=trigger,baseDuration=30000,durationUsage=1,
               precondition='',cooldown=5000000,effects=[effect])
    return dict(rarity=1,isGeneralSkill=True,priority=0,wisdomCheck=1,alternatives=[alt])


class SavingsTests(unittest.TestCase):
    def setUp(self):
        self.track = dict(distanceType=3)
        self.shop = dict(owned=[12,22],focal=dict(strategy=4,uma=dict(cardId=5)),
                         choices=[dict(id=11,group=1,price=91),dict(id=21,group=2,price=71)])
        self.career = dict(skills={str(i):dict(group=i//10) for i in (11,12,21,22)},evolutions={})
        self.metadata = {str(i):dict(rarity=1,tagIds=[104 if i<20 else 203,401],
                                     popularityBonuses=[dict(stat=1,value=20 if i%2==0 else 30)])
                         for i in (11,12,21,22)}
        self.defs = {str(i):speed(('running_style==4' if i<20 else 'distance_type==3')+
                                  '&straight_random==1',2500 if i%2 else 1500) for i in (11,12,21,22)}

    def pairs(self):
        return same_boosts(self.shop,self.career,self.metadata,self.defs,self.track)

    def test_matches_two_equal_upgrades_only_on_the_right_course(self):
        before = deepcopy([self.shop,self.career,self.metadata,self.defs])
        self.assertEqual(self.pairs(),[(11,21)])
        self.assertEqual([self.shop,self.career,self.metadata,self.defs],before)
        self.track['distanceType'] = 4
        self.assertEqual(self.pairs(),[])
        self.track['distanceType'] = 3
        self.shop['focal']['strategy'] = 3
        self.assertEqual(self.pairs(),[])

    def test_prices_and_learned_steps(self):
        self.shop['owned'] = [12]
        self.assertEqual(self.pairs(),[])
        self.shop['owned'] = []
        self.assertEqual(self.pairs(),[(11,21)])
        self.shop['choices'][0]['price'] = 71
        self.assertEqual(self.pairs(),[])
        self.shop['choices'][0]['price'] = 60
        self.assertEqual(self.pairs(),[(21,11)])
        self.shop['choices'][1]['conflict'] = 'Unsupported'
        self.assertEqual(self.pairs(),[])

    def test_both_steps_must_agree(self):
        for tier in ('11','12'):
            data = self.defs[tier]['alternatives'][0]
            for change in (dict(condition='all_corner_random==1'),dict(precondition='order==1'),
                           dict(condition='straight_random==1@order==2'),dict(cooldown=4000000),
                           dict(baseDuration=20000),dict(effects=data['effects']*2)):
                with self.subTest(tier=tier,change=change),patch.dict(data,change):
                    self.assertEqual(self.pairs(),[])
            with patch.dict(self.defs[tier],wisdomCheck=0):
                self.assertEqual(self.pairs(),[])
            with patch.dict(self.metadata[tier],popularityBonuses=[]):
                self.assertEqual(self.pairs(),[])
            with patch.dict(data['effects'][0],modifier=1250):
                self.assertEqual(self.pairs(),[])

    def test_offer_reload_with_saved_ranking_still_uses_skill_metadata(self):
        from tempfile import TemporaryDirectory
        from types import SimpleNamespace
        import threading
        import career_advisor as ca

        course = ca.advisor_field.CONDITIONS
        event = 'cm23'
        track = str(course['courseId'])
        refs = SimpleNamespace(skill_data=self.defs,course_data={track:dict(self.track,surface=1,distance=2000)})
        runtime = SimpleNamespace(skill_catalog={})
        self.career['evolutions']['51'] = dict(card=5,gold=31,groups=[])
        master = dict(skills=self.metadata,career=self.career)
        shop = dict(self.shop,key='key',options=[])
        body = dict(kind='cm',goal='solo',number=23,course=course)
        with TemporaryDirectory() as temp:
            service = SimpleNamespace(data_dir=Path(temp),closed=threading.Event(),
                sandbox=SimpleNamespace(installed=lambda:({'profile':'v77','artifact_sha256':'engine'},runtime)),
                veterans=SimpleNamespace(get=lambda:{}),
                game_race_data=SimpleNamespace(offline=master,read=lambda:master))
            advisor = ca.Advisor(service)
            saved = dict(phase='done',params=dict(body,shop=shop['key'],event=event,engine='engine',
                         field=None,snapshot=None,source=None,allies=['','']))
            with (patch.object(ca,'references',return_value=refs),
                  patch.object(ca,'recover',return_value=shop),
                  patch.object(ca,'configure',side_effect=lambda *args:dict(shop)),
                  patch.object(ca,'schedules',return_value=[]),
                  patch.object(ca,'advisor_reference',return_value=dict(trials={})),
                  patch.object(advisor,'read_field',return_value=None),
                  patch.object(ca,'matched_comparison',side_effect=lambda obj,*_:obj),
                  patch.dict(ca.advisor_field.SOURCES,{event:(1,course['courseId'],'race')},clear=True)):
                self.assertEqual(advisor.load(False,request=body)['shop']['sameBoosts'],[(11,21)])
                saved['params']['catalog'] = advisor.catalog
                advisor.remember(saved)
                reply = advisor.load(False,request=body)
                self.assertIs(reply['status'],saved)
                self.assertEqual(reply['shop']['sameBoosts'],[(11,21)])

    def test_never_trade_away_evolution_credit(self):
        self.career['evolutions']['51'] = dict(card=5,gold=31,groups=[[7]])
        self.shop['choices'].append(dict(id=31,group=3,price=210,evo=51))
        text = {'7':'Obtain at least 4 End Closer skills'}
        with patch('advisor_savings.advisor_reference',return_value={'descriptions':text}):
            # Both upgrade paths keep the original number of matching skills.
            self.assertEqual(self.pairs(),[(11,21)])
            self.shop['owned'] = []
            self.assertEqual(self.pairs(),[])
            text['7'] = 'Obtain at least 2 future skills'
            self.assertEqual(self.pairs(),[])
            text.clear()
            self.assertEqual(self.pairs(),[])


if __name__=='__main__':
    unittest.main()
