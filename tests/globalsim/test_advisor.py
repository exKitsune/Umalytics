from pathlib import Path
import threading
from types import SimpleNamespace
import json
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/'desktop'),str(ROOT/'scripts/proxy')]
from advisor_field import member, mismatch
from career_advisor import summarize
from career_shops import eligibility, price, pending, VENUS
from career_projection import compact
from game_race_data import offline_projection
from response_archive import Archive


class AdvisorTest(unittest.TestCase):
    def test_discounted_prerequisite_and_upgrade(self):
        career = dict(evolutions={},skills={
            '11':dict(group=1,order=1,cost=101,rarity=1),
            '12':dict(group=1,order=2,cost=132,rarity=2)})
        before = dict(skill_point=200,skill_array=[],chara_effect_id_array=[7],
                      skill_tips_array=[dict(group_id=1,rarity=1,level=5)])
        after = dict(skill_point=32,skill_array=[dict(skill_id=12)])
        choices,fast = price(before,after,career)
        self.assertTrue(fast)
        self.assertEqual(choices[-1]['price'],168)
        before['skill_array'] = [dict(skill_id=11)]
        with self.assertRaises(ValueError):
            price(before,after,career)
        after['skill_point'] = 82
        self.assertEqual(price(before,after,career)[0][0]['price'],118)

    def test_eligibility_distinguishes_missing_and_unmet(self):
        rule = dict(card=10,rank=3,groups=[[1,2],[3]])
        career = dict(evolutions={'9':rule})
        progress = [dict(condition_id=2,total_count=1,current_count=1)]
        z = dict(card_id=10,talent_level=3,skill_upgrade_info_array=progress)
        self.assertIsNone(eligibility(9,z,career))
        progress.append(dict(condition_id=3,total_count=4,current_count=1))
        self.assertFalse(eligibility(9,z,career))
        progress[1]['current_count']=4
        self.assertTrue(eligibility(9,z,career))
        z['talent_level']=2
        self.assertFalse(eligibility(9,z,career))

    def test_offline(self):
        data = offline_projection()
        career = data['career']
        self.assertEqual(len(career['evolutions']),238)
        self.assertEqual(career['evolutions']['108501111']['gold'],202541)
        self.assertEqual(career['evolutions']['106802111']['gold'],200541)
        self.assertEqual(data['racePrograms']['2224'],910224)
        self.assertEqual(career['programs']['2725']['name'],'WBC')
        self.assertTrue(all(career['skills'][str(v['gold'])]['cost'] for v in career['evolutions'].values()))

    def test_practice_keeps_unique_and_recomputes_observed_evolutions(self):
        from advisor_plans import evolution_plan, planner
        from career_shops import practice_shop
        ref = offline_projection()
        career = ref['career']
        row = dict(card_id=106802, running_style=1, fans=90000, wins=8, talent_level=5,
                   speed=1200, stamina=850, power=1100, guts=700, wiz=900, proper_distance_middle=8,
                   proper_running_style_nige=7, proper_ground_turf=7, skill_array=[
                       dict(skill_id=i,level=4 if i==110681 else 1)
                       for i in (110681,106802211,106802111,201271)])
        before = json.dumps(row)
        shop = practice_shop('test',row,career)
        self.assertEqual(json.dumps(row),before)
        self.assertEqual(shop['owned'],[110681])
        self.assertFalse(shop['fast'])
        self.assertEqual(shop['budget'],3200)
        self.assertTrue(all(c['hint']==0 and c['price']==c['base'] for c in shop['choices']))
        self.assertTrue(any(c['extra'] for c in shop['choices']))
        calc = planner(shop,career,ref['skills'])
        for ids in ([],[200541],[200531,200541,201271,201252,201242]):
            direct = evolution_plan(shop,ids,career,ref['skills'])
            self.assertEqual(calc(ids),direct)
            self.assertEqual(direct[0]['uma']['skills'][0],dict(id=110681,level=4))
            self.assertEqual(sum(c['active'] for c in direct[1]),2 if len(ids)==5 else 0)

    def test_training_prior_excludes_validation_and_debuffers(self):
        from advisor_optimizer import field_estimates
        def runner(i,**extra):
            return dict(strategy=1,uma=dict(cardId=100201,skills=[dict(id=i)]),**extra)
        choices = [dict(id=i,group=i) for i in (1,2)]
        career = dict(skills={str(i):dict(group=i,order=1) for i in (1,2)},evolutions={'3':dict(gold=1)})
        teams = [[runner(3),runner(2,debuffer=True)],[runner(2)]]
        prior = field_estimates(choices,dict(focal=runner(1)),career,teams[:1],teams)
        self.assertGreater(prior[1],0)
        self.assertEqual(prior[2],0)
        debuff = field_estimates(choices,dict(focal=runner(1)),career,teams[:1],teams,'debuffer')
        self.assertEqual(debuff[1],0)
        self.assertGreater(debuff[2],0)

    def test_debuffer_proposals_see_secondary_and_evolved_effects(self):
        from advisor_optimizer import targets_rivals
        meta = {'1':dict(branches=[dict(effects=[dict(type=21,targetType=1,rawValue=-50)])]),
                '2':dict(branches=[dict(effects=[dict(type=27,targetType=1,rawValue=50),
                                                 dict(type=21,targetType=9,rawValue=-100)])])}
        self.assertFalse(targets_rivals(dict(id=1),meta))
        self.assertTrue(targets_rivals(dict(id=1,forms=[1,2]),meta))

    def test_compare_requires_same_race_context_but_allows_new_purchase_rules(self):
        from career_advisor import matching_search
        old = dict(shop='a',allies=['b','c'],field='field',goal='team',optimize=True,edits={},locked=[5])
        manual = dict(old,optimize=False,role='ace',locked=[],excluded=[5],n=32,ids=[12])
        saved = dict(phase='complete',params=old)
        self.assertTrue(matching_search(saved,manual))
        for change in (dict(role='debuffer'),dict(shop='b'),dict(allies=['d','e']),dict(field='other'),
                       dict(goal='solo'),dict(edits=dict(strategy=2)),dict(course={})):
            self.assertFalse(matching_search(saved,dict(manual,**change)))
        self.assertFalse(matching_search(dict(saved,params=manual),manual))
        self.assertTrue(matching_search(dict(saved,params=dict(manual,buildOrder=['Build B'])),manual))

    def test_manual_comparisons_keep_finalists_numbers_and_scores(self):
        from career_advisor import comparison_variants
        from unittest.mock import patch
        shop = dict(pending=True,choices=[dict(id=i,recorded=False,price=50) for i in (1,2,3)])
        saved = dict(phase='complete',identity='first',params=dict(optimize=True,edits={},budget=40000,
            search=dict(seed=47,screening={'key':38})),
            scores={'1':dict(score=5)},rows=[
                dict(label='Build A',ids=[1],cost=50,value=.2),
                dict(label='Build B',ids=[2],cost=50,value=.3),
                dict(label='Your plan',ids=[3],cost=50,value=.5)])
        params = dict(optimize=False,edits={},ids=[1,3],locked=[3],excluded=[2])
        with patch('career_advisor.evolution_plan',lambda shop,ids,*_: (set(ids),[])):
            variants,scores = comparison_variants(shop,{},{},params,saved,'first')
            self.assertEqual(scores,saved['scores'])
            self.assertEqual([v[:3] for v in variants],[
                ('Keep SP',[],0),('Build A',[1],50),('Build B',[2],50),('Your plan',[1,3],100)])
            self.assertEqual(params['buildOrder'],['Build B','Build A'])
            # New race draws reverse the standings. Reusing Build A should
            # focus its existing card and retain both original build numbers.
            saved.update(params=params,identity='second')
            saved['rows'][0]['value'] = .4
            next_plan = dict(optimize=False,edits={},ids=[1])
            with self.assertRaises(ValueError):
                comparison_variants(shop,{},{},next_plan,saved,'first')
            variants,scores = comparison_variants(shop,{},{},next_plan,saved,'second')
            self.assertEqual([v[0] for v in variants],['Keep SP','Build A','Build B'])
            self.assertEqual(next_plan['buildOrder'],['Build B','Build A'])
            self.assertEqual(next_plan['search'],dict(seed=47,screening={'key':38}))

    def test_team_win_counts_practice_teammates_in_their_actual_slots(self):
        from advisor_batch import team_ids
        for n in range(3):
            params = dict(allies=['a']*n,field=True)
            ids = team_ids(12,params)
            self.assertEqual(ids.count(1),3)
            self.assertEqual(ids[1+n:4+n],(2,2,2))
            self.assertEqual(team_ids(12,dict(params,field=False))[:3],(1,1,1))
            self.assertEqual(team_ids(9,params)[:4],(1,1,1,2))

    def test_strategy_split_survives_early_heats(self):
        from advisor_optimizer import optimize
        from advisor_settings import strategy
        from unittest.mock import patch
        choices = [dict(id=i,group=i,price=50,conflict=None) for i in [202051,*range(1,15)]]
        shop = dict(choices=choices,pending=True,budget=200,focal=dict(strategy=1))
        def build(shop,ids,*_):
            return dict(strategy=1,uma=dict(skills=[dict(id=i) for i in ids])),[]
        def batch(tasks):
            for focal,_,_,_ in tasks:
                won = strategy(focal)==5
                yield won,0 if won else 7,set(),False,int(won),dict(seconds=100),set()
        params = dict(seed=18,goal='solo',budget=3000,ids=[])
        with patch('advisor_optimizer.evolution_plan',build), patch('advisor_optimizer.planner',return_value=lambda ids:build(shop,ids)):
            variants,data,scores,n = optimize(SimpleNamespace(batch=batch),shop,{},{},params,[],[],[],lambda *_:None)
        self.assertEqual({strategy(v[3]) for v in variants[1:]},{1,5})
        self.assertTrue(all(len(r)==n for r in data))
        self.assertEqual(scores[202051]['score'],100)

    def test_impact_uses_paired_draws_and_rechecks_other_evolutions(self):
        from advisor_optimizer import explain_list
        from unittest.mock import patch
        def plan(ids):
            inventory = [99 if i==1 and 2 in ids else i for i in ids]
            return dict(uma=dict(skills=[dict(id=i) for i in inventory])),[dict(gold=1,id=99,active=99 in inventory)]
        def batch(tasks):
            self.assertEqual(len(tasks),384)
            for start in range(0,len(tasks),3):
                full,first,second = tasks[start:start+3]
                self.assertEqual(full[1:],first[1:])
                self.assertEqual(full[1:],second[1:])
                self.assertEqual(first[0]['_omit'],99)
                self.assertNotIn('_omit',second[0])
                yield True,0,{99},False,1
                yield False,1,set(),False,0
                yield False,1,set(),False,0
        with patch('advisor_optimizer.planner',return_value=plan):
            stats = explain_list(SimpleNamespace(batch=batch),{},{},{},dict(goal='solo',seed=5),[],[],[],[],[1,2])
        self.assertEqual(stats['n'],128)
        self.assertEqual(stats['full'],100)
        self.assertEqual(stats['items'][0]['active'],128)
        self.assertEqual(stats['items'][1]['changed'],[99])
        self.assertEqual(stats['items'][1]['value'],100)
        self.assertEqual((stats['items'][0]['gained'],stats['items'][0]['lost']),(128,0))

    def test_impact_counts_team_wins_changed_by_a_purchase(self):
        from advisor_optimizer import explain_list
        from unittest.mock import patch
        def plan(ids):
            return dict(uma=dict(skills=[dict(id=i) for i in ids])),[]
        def batch(tasks):
            # One extra team win, two lost and an unchanged team win
            # when the focal runner wins in place of a teammate.
            for i in range(len(tasks)//2):
                for won,place in ((i in (0,3),0),(i in (1,2,3),1)):
                    yield won,place,set(),False,int(won)
        with patch('advisor_optimizer.planner',return_value=plan):
            stats = explain_list(SimpleNamespace(batch=batch),{},{},{},dict(goal='team',seed=6),[],[],[],[],[7])
        item = stats['items'][0]
        self.assertEqual((item['gained'],item['lost']),(1,2))
        self.assertEqual(item['value'],-100/stats['n'])
        self.assertEqual(item['value'],stats['full']-item['without'])

    def test_evolution_pairs_hold_everything_else_fixed(self):
        from advisor_optimizer import compare_evolution
        gold,evolved = object(),object()
        def batch(tasks):
            self.assertEqual(len(tasks),64)
            for i in range(0,len(tasks),2):
                a,b = tasks[i:i+2]
                self.assertEqual((a[0],b[0]),(gold,evolved))
                self.assertEqual(a[1:],b[1:])
                yield True,1,set(),False,10
                yield True,0,set(),False,30
        result = compare_evolution(SimpleNamespace(batch=batch),dict(seed=7,goal='loh'),
                                   [[1,2,3]],[4,5],list(range(10)),[],gold,evolved,32)
        self.assertEqual(result['stats']['personal']['delta'],100)
        self.assertEqual(result['stats']['personal']['gained'],32)
        self.assertEqual(result['stats']['team']['delta'],0)
        low,high = result['stats']['team']['bounds']
        self.assertLess(low,0)
        self.assertGreater(high,0)
        self.assertEqual(result['stats']['points']['delta'],20)
        self.assertNotIn('bounds',result['stats']['points'])

    def test_finalist_uncertainty_compares_against_highest_objective(self):
        from career_advisor import finalist_gaps
        rows = [dict(label=label,cost=100,value=value) for label,value in
                [('Keep SP',.9),('Build A',.45),('Build B',.5),('Your plan',.2)]]
        outcomes = [[(None,None,None,None,int(j<r['value']*20)) for j in range(20)] for r in rows]
        finalist_gaps(rows,outcomes)
        self.assertNotIn('gap',rows[0])
        self.assertNotIn('gap',rows[2])
        self.assertEqual(rows[1]['gap']['leader'],'Build B')
        self.assertAlmostEqual(rows[1]['gap']['delta'],-.05)
        self.assertGreater(rows[1]['gap']['margin'],.05)

    def test_projection(self):
        body = dict(data=dict(chara_info=dict(turn=78,card_id=123,viewer_id=1234),junk=1))
        self.assertEqual(compact(body,VENUS+'gain_skills'),dict(data=dict(chara_info=dict(turn=78,card_id=123))))
        body['data']['chara_info']['turn']=77
        self.assertIsNone(compact(body,VENUS+'gain_skills'))

    def test_minimal_capture_is_bounded_and_replaces_the_previous_career(self):
        from career_projection import save_shop, read_shop, SHOP
        from career_shops import shop_events, latest_open
        z = dict(turn=78,card_id=100101,single_mode_chara_id=1,start_time='2026-01-02',
                 skill_array=[dict(skill_id=1,level=3,extra='secret')],chara_effect_id_array=[1,7,9],
                 skill_tips_array=[dict(group_id=2,rarity=1,level=3,unneeded='secret')],
                 skill_upgrade_info_array=[dict(condition_id=7,current_count=1,total_count=2,other='secret')],
                 playing_state=5,skill_point=200)
        with tempfile.TemporaryDirectory() as tmp:
            cache=Path(tmp)
            body=dict(data=dict(chara_info=z,other='secret',race_history=[dict(result_rank=1,other='secret')]))
            save_shop(cache,body,'/unrelated')
            self.assertFalse(list(cache.iterdir()))
            save_shop(cache,body,VENUS+'race_end')
            original=latest_open(cache)
            save_shop(cache,body,VENUS+'race_end')
            self.assertEqual(original,latest_open(cache))
            for i in range(55):
                z['skill_point']=i
                save_shop(cache,body,VENUS+'check_event')
            rows=shop_events(cache)
            self.assertEqual(len(rows),2)
            self.assertEqual(rows[0]['body']['data']['race_history'],[dict(result_rank=1)])
            self.assertEqual(rows[-1]['body']['data']['chara_info']['chara_effect_id_array'],[7])
            self.assertNotIn('secret',json.dumps(rows))
            z['single_mode_chara_id']=2
            save_shop(cache,body,VENUS+'race_end')
            self.assertEqual(len(read_shop(cache/SHOP)),1)
            self.assertNotEqual(latest_open(cache)['career'],original['career'])
            self.assertEqual(list(cache.iterdir()),[cache/SHOP])

    def test_open_shop_requires_same_career_win_history(self):
        z = dict(turn=78,playing_state=5,card_id=100101,start_time=1,single_mode_chara_id=2,
                 speed=1200,power=980,stamina=812,wiz=761,guts=620,skill_point=135,fans=90000,
                 proper_distance_middle=8,proper_ground_turf=7,proper_running_style_nige=7,
                 skill_array=[dict(skill_id=100101,level=1)],race_running_style=1,
                 chara_effect_id_array=[],skill_tips_array=[dict(group_id=20001,rarity=1,level=3)])
        career = offline_projection()['career']
        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp)
            (cache/'responses').mkdir()
            events = []
            for i,route in enumerate(('race_end','check_event')):
                row = dict(route=VENUS+route,at='2026-12-01T00:00:00+00:00',status=200)
                info = dict(chara_info=z,race_history=[dict(result_rank=1),dict(result_rank=4)])
                name = f'20261201T000000-0000000{i}.json'
                events.append(dict(row,file=name))
                (cache/'responses'/name).write_text(json.dumps(dict(row,body=compact(dict(data=info),row['route']))))
            from career_shops import recover
            self.assertIsNone(recover(cache,career))
            (cache/'api-trace.jsonl').write_text(json.dumps(events[-1])+'\n')
            self.assertIsNone(recover(cache,career))
            (cache/'api-trace.jsonl').write_text(''.join(json.dumps(e)+'\n' for e in events))
            self.assertIsNone(pending(cache,events[1:],career))
            shop = pending(cache,events,career)
            self.assertTrue(shop['pending'])
            self.assertEqual(recover(cache,career),shop)
            self.assertEqual(shop['budget'],135)
            self.assertEqual(shop['focal']['uma']['careerWins'],1)
            self.assertFalse(any(c['recorded'] for c in shop['choices']))
            self.assertIsNone(pending(cache,events+[dict(route=VENUS+'finish')],career))

    def test_opponents(self):
        raw = dict(card=100101,chara=1001,stats=[1200]*5,skills=[[202051,1]],racingStyle=5,
                   aptitudes=['S','A','B'],fanCount=111111,singleModeWinCount=14,owner='secret')
        row = member(raw)
        self.assertEqual((row['distance'],row['surface'],row['strategyAptitude']),('S','A','B'))
        self.assertEqual((row['strategy'],row['uma']['careerWins']),(1,14))
        self.assertNotIn('secret',str(row))
        with self.assertRaises(ValueError):
            member(dict(raw,fanCount=None))
        with self.assertRaises(ValueError):
            member(dict(raw,skills=[[1,1]]))

    def test_course_filter(self):
        def conflict(c):
            return mismatch(dict(alternatives=[dict(condition=c)]),1)
        self.assertEqual(conflict('ground_condition==2@ground_condition==3@ground_condition==4'),'Going')
        self.assertIsNone(conflict('ground_condition==1@ground_condition==3'))
        self.assertEqual(conflict('distance_type==2&phase==1'),'Distance')
        self.assertIsNone(conflict('rotation==1'))

    def test_paired_bounds(self):
        wins = (True,0,{1},False)
        losses = (False,5,set(),True)
        rows = summarize([[wins,losses]*8,[losses,wins]*8],[('Recorded',[1],1,None),('Keep',[],0,None)],0)
        self.assertEqual((rows[1]['gained'],rows[1]['lost']),(8,8))
        self.assertLess(rows[1]['interval'][0],0)
        self.assertGreater(rows[1]['interval'][1],0)
        self.assertEqual(rows[1]['activations'],{'1':8})

    def test_recovery_and_clear_are_separate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            service = SimpleNamespace(data_dir=root,inbox=root/'races',library_changed=lambda:None)
            service.inbox.mkdir()
            responses = root/'cache/responses'
            responses.mkdir(parents=True)
            t = dict(route=VENUS+'venus_race_start',status=200,at='2026-12-03T11:12:13+00:00')
            body = dict(data=dict(venus_data_set=dict(race_scenario='SYNTHETIC_CAREER',
                race_start_info=dict(program_id=2224,random_seed=123,race_horse_data=[dict(frame_order=1)]))))
            file = '20261203T111213-abcdef01.json'
            archive = responses/file
            archive.write_text(json.dumps(dict(t,body=body)))
            (responses/'unrelated.json').write_text('unrelated')
            (root/'cache/api-trace.jsonl').write_text(json.dumps(dict(t,file=file))+'\n')
            from career_projection import save_shop, SHOP
            save_shop(root/'cache',dict(data=dict(chara_info=dict(turn=78,start_time=1,card_id=1,single_mode_chara_id=2))),VENUS+'check_event')
            a = Archive(service)
            status = a.dispatch(dict(action='scan'))
            self.assertEqual(status['missing'],1)
            with self.assertRaises(ValueError):
                a.dispatch(dict(action='clear',confirm='clear',revision='old'))
            self.assertEqual(a.dispatch(dict(action='recover',confirm='recover',revision=status['revision']))['affected'],1)
            self.assertTrue(archive.exists())
            next_scan = a.dispatch(dict(action='scan'))
            self.assertEqual(next_scan['missing'],0)
            a.dispatch(dict(action='clear',confirm='clear',revision=next_scan['revision']))
            self.assertEqual(len(list(service.inbox.iterdir())),1)
            self.assertFalse(archive.exists())
            self.assertFalse((root/'cache'/SHOP).exists())
            self.assertTrue((responses/'unrelated.json').exists())

    def test_automatic_career_and_awakening(self):
        from career_shops import AUTO, FREE, latest_open
        from advisor_plans import evolution_plan
        ref = offline_projection()
        career = ref['career']
        z = dict(turn=78,playing_state=1,state=3,card_id=100402,start_time=1,single_mode_chara_id=2,
                 speed=630,power=500,stamina=600,wiz=630,guts=610,skill_point=1500,fans=30000,
                 proper_distance_middle=6,proper_ground_turf=7,proper_running_style_nige=7,
                 skill_array=[dict(skill_id=110041,level=4)],race_running_style=1,
                 chara_effect_id_array=[],skill_tips_array=[],talent_level=5,
                 skill_upgrade_info_array=[dict(condition_id=10040204,total_count=2,current_count=2),
                                           dict(condition_id=10040205,total_count=2,current_count=0)])
        source = dict(data=dict(end_info=dict(chara_info=z,private='secret'),
            progress_log_info=dict(race_history_array=[dict(race_history=dict(result_rank=i)) for i in (1,1,3)])))
        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp)
            (cache/'responses').mkdir()
            events = []
            def save(payload,route):
                row = dict(route=route,at='2026-12-11T00:00:00+00:00',status=200)
                name = f'20261211T000000-0000000{len(events)}.json'
                events.append(dict(row,file=name))
                (cache/'responses'/name).write_text(json.dumps(dict(row,body=payload)))
                with (cache/'api-trace.jsonl').open('a') as f:
                    f.write(json.dumps(events[-1])+'\n')
            from career_projection import save_shop
            from career_shops import recover
            from career_advisor import Advisor
            live = cache/'isolated'
            save_shop(live/'cache',source,AUTO)
            service = SimpleNamespace(data_dir=live,closed=threading.Event(),
                                      game_race_data=SimpleNamespace(read=lambda:dict(career=career)))
            advisor = Advisor(service)
            self.assertFalse(advisor.signal()['evolving'])
            self.assertTrue(recover(live/'cache',career)['pending'])
            save_shop(live/'cache',dict(data=dict(chara_info=dict(z,skill_point=0))),FREE+'gain_skills')
            self.assertTrue(advisor.signal()['evolving'])
            self.assertTrue(recover(live/'cache',career)['evolving'])
            compacted = compact(source,AUTO)
            self.assertNotIn('secret',str(compacted))
            save(compacted,AUTO)
            initial = latest_open(cache)
            shop = pending(cache,events,career)
            self.assertEqual(shop['focal']['uma']['careerWins'],2)
            self.assertTrue({200681,201082}.issubset({c['id'] for c in shop['choices']}))
            def ids(selected,skip=()):
                build,changes = evolution_plan(shop,selected,career,ref['skills'],skip)
                return {s['id'] for s in build['uma']['skills']}
            self.assertIn(200681,ids([200681]))
            from advisor_settings import configure
            adjusted = configure(shop,{},career,ref['skills'],{}, {},{})
            forms = {c['id']:c['forms'] for c in adjusted['choices']}
            self.assertEqual(forms[200681],[200681,100402211])
            self.assertEqual(forms[201281],[201281])
            self.assertIn(100402211,ids([200681,201082]))
            def preview(selection):
                _,changes = evolution_plan(shop,selection,career,ref['skills'],preview=True)
                return next(e for e in changes if e['gold']==200681)
            before = preview([201082])
            self.assertFalse(before['met'] or before['owned'] or before['active'])
            self.assertTrue(before['afterPurchase'])
            self.assertTrue(any(c.get('projected_count')==2 for g in before['requirements'] for c in g))
            self.assertFalse(preview([200682])['afterPurchase'])  # A white and its replacement only count once.
            self.assertTrue(preview([200681,201082])['active'])
            self.assertIn(200681,ids([200681,201082],[100402211]))
            from advisor_plans import planner
            from career_advisor import evolution_variants, comparison_variants
            with self.assertRaises(ValueError):
                configure(shop,{},career,ref['skills'],{}, {},{},[123])
            declined = configure(shop,{},career,ref['skills'],{}, {},{},[100402211])
            self.assertEqual(next(c['forms'] for c in declined['choices'] if c['id']==200681),[200681])
            selected = [200681,201082]
            gold,upgraded = evolution_variants(declined,selected,career,ref['skills'],100402211)
            self.assertEqual(planner(declined,career,ref['skills'])(selected)[0],gold)
            self.assertEqual(planner(adjusted,career,ref['skills'])(selected)[0],upgraded)
            self.assertNotEqual(gold,upgraded)
            with self.assertRaises(ValueError):
                evolution_variants(adjusted,[200681],career,ref['skills'],100402211)
            prior = dict(phase='complete',identity='search',params=dict(optimize=True,edits={}),
                         rows=[dict(label='Build A',ids=selected,cost=0,value=.2)])
            params = dict(optimize=False,edits={},ids=selected,keepGold=[100402211])
            variants,_ = comparison_variants(declined,career,ref['skills'],params,prior,'search')
            self.assertEqual([v[0] for v in variants],['Keep SP','Build A','Your plan'])
            self.assertEqual([v[3] for v in variants[1:]],[upgraded,gold])
            self.assertEqual(params['searchGold'],[])
            with self.assertRaises(ValueError):
                ids([200681,200682])
            save(dict(data=dict(chara_info=dict(z,skill_point=470))),FREE+'gain_skills')
            self.assertEqual(initial['career'],latest_open(cache)['career'])
            self.assertNotEqual(initial['revision'],latest_open(cache)['revision'])
            save(dict(data=dict(chara_info=dict(z,skill_point=0))),FREE+'gain_skills')
            self.assertIsNone(latest_open(cache))
            self.assertIsNone(pending(cache,events,career))
            self.assertTrue(latest_open(cache,include_evolutions=True)['evolving'])
            self.assertTrue(pending(cache,events,career,include_evolutions=True)['evolving'])
            save(compacted,AUTO)
            save(dict(data={}),FREE+'finish')
            self.assertIsNone(latest_open(cache))

    def test_group_knapsack_and_points(self):
        from advisor_plans import best_list
        from advisor_optimizer import metric
        choices = [dict(id=i,group=g,price=p) for i,g,p in [(1,1,7),(2,1,5),(3,2,5),(4,3,8)]]
        self.assertEqual(best_list(choices,10,{1:5,2:4,3:4,4:6}),[2,3])
        self.assertEqual(best_list(choices,12,{1:5,2:4,3:1,4:1}),[1,3])
        order = [2,1,0,3,4,5,6,7,8,9,10,11]
        self.assertEqual(metric('loh',order,set(),[],{}),200)
        self.assertEqual(metric('team',order,set(),[],{}),1)
        self.assertEqual(metric('solo',order,set(),[],{}),0)
        skills = [dict(id=i,level=1) for i in range(1,5)]
        definitions = {str(i+1):dict(rarity=r) for i,r in enumerate((1,2,6,5))}
        self.assertEqual(metric('trials',order,{1,2,3,4},skills,definitions),500+1200+1200+2000)

    def test_course_specific_conflicts(self):
        course = dict(distanceType=2,turn=2,surface=2,raceTrackId=10006)
        conditions = dict(ground=3,weather=4,season=4)
        self.assertFalse(mismatch(dict(alternatives=[dict(condition='distance_type==2&season==4&rotation==2')]),1,course,conditions))
        self.assertEqual(mismatch(dict(alternatives=[dict(condition='ground_type==1')]),1,course,conditions),'Surface')

    def test_what_if_prices_do_not_change_receipt(self):
        from advisor_settings import configure
        from career_shops import runner
        career = dict(evolutions={},skills={
            '11':dict(group=1,order=1,cost=101,rarity=1),
            '12':dict(group=1,order=2,cost=99,rarity=1),
            '13':dict(group=1,order=3,cost=132,rarity=2)})
        state = dict(skill_point=400,skill_array=[],chara_effect_id_array=[],
                     skill_tips_array=[dict(group_id=1,rarity=2,level=2)])
        choices,_ = price(state,state,career,preview=True)
        focal = runner(100101,[800]*5,[dict(id=1,level=1)],1,['A']*3,9000,2)
        focal['uma']['aptitudes'] = dict.fromkeys('turf dirt short mile middle long front pace late end'.split(),'B')
        focal['uma']['aptitudes']['pace'] = 'S'
        focal['aptitudeOverrides'] = {}
        for c in choices:
            c['evo'] = None
        original = dict(budget=400,owned=[1],focal=focal,choices=choices,fast=False)
        def change(**edits):
            return configure(original,edits,career,{}, {},{}, {})
        adjusted = change(fast=True,strategy=2,budget=280,stats={'speed':1450},fans=50000)
        self.assertEqual([c['price'] for c in adjusted['choices']],[90,179,271])
        self.assertEqual(adjusted['focal']['uma']['stats']['speed'],1450)
        self.assertEqual(adjusted['focal']['strategyAptitude'],'S')
        self.assertEqual(adjusted['focal']['uma']['fans'],50000)
        self.assertEqual(original['focal']['uma']['stats']['speed'],800)
        self.assertEqual(change()['choices'][-1]['price'],305)
        for invalid in (dict(budget=-1),dict(fast=1),dict(stats={'power':0}),dict(hints={'1-1':5}),
                        dict(hints={'1-2':6}),dict(strategy=7),dict(aptitudes={'pace':'Z'})):
            with self.assertRaises(ValueError):
                change(**invalid)

    def test_opponent_styles_intersect_rank_band_without_splitting_teams(self):
        from advisor_settings import opponents
        def team(style,runaway=False):
            return [dict(strategy=style,uma=dict(skills=[dict(id=202051)] if runaway else []))]*3
        teams = [team(1,True),team(2),team(1),team(2)]
        self.assertEqual(opponents(teams,'strong',5),teams[:1])
        self.assertEqual(opponents(teams,'strong',1),[])
        self.assertEqual(opponents(teams,'reserve',2),teams[-1:])
        self.assertEqual(opponents(teams,'mixed',0),teams)
        with self.assertRaises(ValueError):
            opponents(teams,'mixed',7)

    def test_locked_search_and_excluded_tiers(self):
        from advisor_settings import constraints
        from advisor_optimizer import optimize
        from unittest.mock import patch
        choices = [dict(id=i,group=g,price=p,conflict=None) for i,g,p in [(1,1,50),(2,1,60),(3,2,50),(4,3,45),(5,4,60)]]
        shop = dict(choices=choices,pending=True,budget=100)
        constraints(shop,[1],[1],[3])
        for lock,exclude in [([1,2],[]),([1,5],[]),([1],[1]),([23],[])]:
            with self.assertRaises(ValueError):
                constraints(shop,lock,lock,exclude)
        def build(shop,ids,*_):
            return dict(uma=dict(skills=[dict(id=i) for i in ids])),[]
        def batch(tasks):
            for focal,_,_,_ in tasks:
                yield (False,1,set(),False,len(focal['uma']['skills']))
        params = dict(seed=77,goal='team',skip=[],budget=2000,ids=[1],locked=[1],excluded=[3])
        with patch('advisor_optimizer.evolution_plan',build), patch('advisor_optimizer.planner',return_value=lambda ids:build(shop,ids)):
            variants,_,scores,_ = optimize(SimpleNamespace(batch=batch),shop,{},{},params,
                [[i] for i in range(80)],[],[],lambda *_:None)
        self.assertEqual(set(scores),{4})
        self.assertEqual([sorted(v[1]) for v in variants],[[],[1],[1,4]])

    def test_trials_schedule_and_passive_values(self):
        from advisor_trials import schedules, draw_course, profile, activation_points
        from career_shops import advisor_reference
        data = advisor_reference()
        self.assertEqual({k:len(v) for k,v in data['trials'].items()},
                         dict(Sprint=17,Mile=17,Medium=21,Long=12,Dirt=16))
        course = dict(courseId=10903,season=2,weather=1,ground=1,time=2,grade=100)
        schedule = schedules(course,'Mile')
        self.assertEqual({draw_course(schedule,i,13)['courseId'] for i in range(17)},set(data['trials']['Mile']))
        self.assertTrue(all(c['season']==4 for options in schedule for c,_ in options if c['weather']==4))
        self.assertTrue(all(c['ground']<3 for options in schedule for c,_ in options if c['weather']==1))
        league = schedules(course,league=True)
        self.assertEqual({(c['season'],c['courseId']) for c,_ in league[0]},{(2,10903)})
        self.assertGreater(len(league[0]),1)
        with self.assertRaises(ValueError):
            schedules(course,'Sprint')
        tracks = {str(i):dict(turn=1,raceTrackId=10001,surface=1,distanceType=2,distance=1600)
                  for i in data['trials']['Mile']}
        def check(expression,lot=0):
            d = dict(wisdomCheck=lot,alternatives=[dict(condition=expression)])
            return profile(d,2,schedule,tracks)
        self.assertEqual(check('season==1@season==5'),(.4,True))
        self.assertEqual(check('ground_condition==1'),(.77402,True))
        self.assertEqual(check('running_style==3'),(0,True))
        self.assertEqual(check('is_basis_distance==1&weather==4'),(.01,True))
        self.assertEqual(check('distance_type==2&order>=3',1),(1,False))
        self.assertEqual(check('running_style==2',1),(1,False))
        self.assertEqual(check('order==1'),(1,False))
        skills = [dict(id=1,level=1),dict(id=2,level=1),dict(id=3,level=4)]
        definitions = {'1':dict(rarity=1),'2':dict(rarity=6),'3':dict(rarity=5)}
        self.assertEqual(activation_points(skills,[2,2,3],definitions,{1:.4}),200+1200+2400)

    def test_trials_objective_excludes_finish_and_prices_upgrades(self):
        from advisor_optimizer import metric,draw_lineup
        from advisor_plans import propose
        import random
        for finish in (0,1,11):
            self.assertEqual(metric('trials',[finish],set(),[],{}),0)
        choices = [dict(id=1,group=1,price=60),dict(id=2,group=2,price=60)]
        scores = {1:dict(score=10,se=2,net=0),2:dict(score=2,se=2,net=200)}
        self.assertEqual(propose(choices,scores,60)[0],('Activation points',[2]))
        for teams in ([],[[1,2,3]]):
            for mates in ([],[4],[4,5]):
                args = (teams,mates,list(range(10,23)),[],1)
                line = draw_lineup(random.Random(100),*args)
                self.assertEqual(len(set(line[0])),11)
                self.assertEqual(line,draw_lineup(random.Random(100),*args))

    def test_stadium_score_boundaries(self):
        from advisor_trials import performance
        self.assertEqual(performance(.019999,[1,1,2,3,4],1,3),
                         dict(start=1000,middle=1000,late=1000,rushed=-800))
        self.assertEqual(performance(.02,[3,4],0,0),dict(start=0,middle=0,late=0,rushed=0))
        self.assertEqual(performance(.05,[2],1,0),dict(start=0,middle=0,late=1000,rushed=-500))

    def test_debuffer_role_and_repeated_rival_trio(self):
        from advisor_batch import outcome
        from advisor_optimizer import metric
        from advisor_settings import opponents, strategy
        from career_advisor import matchup_table
        raw = dict(card=100101,chara=1001,stats=[1200]*5,skills=[[200431,1]],racingStyle=3,
                   style=6,aptitudes=['S','A','B'],fanCount=111111,singleModeWinCount=14)
        debuffer = member(raw)
        front = member(dict(raw,racingStyle=1,style=1))
        self.assertEqual((strategy(debuffer),debuffer['strategy']),(6,3))
        team = [front,debuffer,front]
        self.assertEqual(opponents([team],'mixed',6),[team])
        self.assertEqual(opponents([team],'mixed',3),[])
        spec = dict(activated=[],empty=False,time=96.4,spurt=True,results=[1,0,*range(2,9)])
        params = dict(allies=['a','b'],goal='team',field=True)
        result = outcome(spec,(front,[front,front]+team+team[::-1],1,None),params,{},{},metric)
        self.assertEqual(matchup_table([result]),[dict(styles=(1,1,6),n=1,team=1,solo=0,points=1)])
        with self.assertRaises(ValueError):
            member(dict(raw,style=7))

    def test_shortlist_prefers_lower_cost_tie_and_different_groups(self):
        from advisor_optimizer import shortlist
        choices = {1:dict(group=1,price=50),2:dict(group=1,price=100),3:dict(group=2,price=90)}
        scores = {(2,):5,(1,):5,(3,):4}
        self.assertEqual(shortlist(list(scores),scores,choices),[(1,),(3,),(2,)])
        scores[2,] = 6
        self.assertEqual(shortlist(list(scores),scores,choices)[0],(2,))

    def test_evolution_receives_extra_pairs_without_inflating_impact(self):
        from advisor_optimizer import optimize
        from unittest.mock import patch
        # Extra races must not become a score bonus. Make the evolution
        # actively harmful on every draw, and compare the same gold purchase.
        for keep in ([],[101]):
            choices = [dict(id=i,group=i,price=50,conflict=None) for i in range(1,17)]
            choices[0].update(evo=101,forms=[1] if keep else [101])
            shop = dict(choices=choices,pending=True,budget=200,keepGold=keep)
            def build(shop,ids,*_):
                active = bool(1 in ids and not keep)
                skills = [dict(id=101 if i==1 and active else i) for i in ids]
                return dict(uma=dict(skills=skills)),[dict(id=101,gold=1,active=active)]
            def batch(tasks):
                for focal,_,_,_ in tasks:
                    skills = {s['id'] for s in focal['uma']['skills']}
                    won = 101 not in skills
                    yield (won,0 if won else 5,skills,False,int(won))
            params = dict(seed=14,goal='solo',budget=3000,ids=[])
            with patch('advisor_optimizer.evolution_plan',build), patch('advisor_optimizer.planner',return_value=lambda ids:build(shop,ids)):
                variants,_,scores,n = optimize(SimpleNamespace(batch=batch),shop,{},{},params,
                    [[i] for i in range(80)],[],[],lambda *_:None)
            self.assertGreater(scores[1]['pairs'],scores[2]['pairs'])
            self.assertEqual(scores[1]['score'],0 if keep else -100)
            self.assertEqual(scores[1]['evolvedPairs'],0 if keep else scores[1]['pairs'])
            self.assertEqual(set(scores[1]['forms']),{'1' if keep else '101'})
            part = next(iter(scores[1]['forms'].values()))
            for key in ('score','pairs','se','gained','lost','bounds','pairedBuilds'):
                self.assertEqual(part[key],scores[1][key])
            self.assertGreaterEqual(n*len(variants),params['budget']//3)

    def test_combination_search_separates_learning_and_validation(self):
        from advisor_optimizer import optimize
        from unittest.mock import patch
        # Neither skill contributes anything by itself. A synthetic race
        # awards a win only to their joint purchase.
        choices = [dict(id=i,group=i if i!=9 else 8,price=50,conflict=None) for i in range(1,10)]
        shop = dict(choices=choices,pending=True,budget=150)
        batches = []
        def build(shop,ids,*_):
            return dict(uma=dict(skills=[dict(id=i) for i in ids])),[]
        def batch(tasks):
            batches.append(tasks)
            for focal,_,_,_ in tasks:
                skills = {s['id'] for s in focal['uma']['skills']}
                won = {1,2}<=skills
                yield (won,0 if won else 5,skills,False,int(won))
        params = dict(seed=41,goal='team',budget=8000,ids=[])
        previews = []
        with patch('advisor_optimizer.evolution_plan',build), patch('advisor_optimizer.planner',return_value=lambda ids:build(shop,ids)):
            variants,data,scores,n = optimize(SimpleNamespace(batch=batch),shop,{},{},params,
                [[i] for i in range(80)],[],[],lambda *args:previews.append(args[-1]) if len(args)==6 else None)
        self.assertTrue(previews)
        self.assertLessEqual(sum(map(len,batches)),8000)
        self.assertGreaterEqual(n*len(variants),8000//3)
        self.assertTrue(any(v[0][0] for v in data))
        self.assertTrue(all(p['solo']==p['team']==p['value']*p['samples'] for preview in previews for p in preview))
        self.assertTrue(all(p['cost']==150 for preview in previews for p in preview))
        self.assertEqual(len(variants),5)
        for _,ids,cost,_ in variants[1:]:
            self.assertEqual(cost,150)
            self.assertFalse({8,9}<=set(ids))
        self.assertEqual(set(scores),set(range(1,10)))
        self.assertGreater(scores[1]['score'],0)
        self.assertEqual(scores[3]['score'],0)
        self.assertGreater(scores[1]['pairedBuilds'],1)
        self.assertGreater(scores[1]['tournamentBuilds'],1)
        self.assertTrue(any('_omit' in task[0] for task in batches[0]))
        learning = {p for tasks in batches[:-1] for _,rivals,_,_ in tasks for p in rivals}
        heldout = {p for _,rivals,_,_ in batches[-1] for p in rivals}
        self.assertTrue(heldout and learning.isdisjoint(heldout))
        for start in range(0,len(batches[-1]),len(variants)):
            group = batches[-1][start:start+len(variants)]
            self.assertTrue(all(task[1:]==group[0][1:] for task in group))
