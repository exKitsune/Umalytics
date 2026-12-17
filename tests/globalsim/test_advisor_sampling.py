"""Coverage, packet reconstruction and fixed-schedule inference."""
import json
import math
from pathlib import Path
import sys
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'desktop'))
from advisor_batch import Races
from advisor_interval import binomial_interval, paired_schedule_interval, schedule_interval
from advisor_sampling import CM_PILOT_BUDGET, ace_screen_size, cm_panel_size, partition, TeamDeck
from advisor_field import MAX_TEAMS, refresh
from globalsim_bridge.skill_catalog import GRANDMASTERS_SOURCE, GRANDMASTERS_HP_SOURCES
from globalsim_bridge.runtime import RuntimeConfig


class SamplingTests(unittest.TestCase):
    def test_old_caches_never_invent_or_misalign_performance(self):
        from advisor_field import validate_records
        cache = dict(teams=[[],[]],records=[[50,3,1,1,1],[50,1,1,1,1]])
        validate_records(cache)
        self.assertEqual(cache['records'],[[50,3,1,1,1],None])
        cache['records'].pop()
        validate_records(cache)
        self.assertNotIn('records',cache)
        validate_records(cache)
        self.assertNotIn('records',cache)

    def test_repeated_comparisons_cover_every_owner_without_panel_leak(self):
        from advisor_sampling import matched_pool
        from random import Random
        for size in (32,33,599,600,601):
            teams = list(range(size))
            for points in (False,True):
                pool = matched_pool(teams,4096,points,Random(14))
                self.assertEqual(len(pool),4096 if points else 8192)
                self.assertEqual(set(pool),set(teams))
                half = len(pool)//2
                self.assertTrue(set(pool[:half]).isdisjoint(pool[half:]))
                if not points:
                    self.assertTrue(all(x!=y for x,y in zip(pool[::2],pool[1::2])))
                self.assertEqual(pool,matched_pool(teams,4096,points,Random(14)))
                self.assertNotEqual(pool,matched_pool(teams,4096,points,Random(15)))

    def test_sparse_wins_protect_one_same_style_candidate_only(self):
        from advisor_screen import sparse_alternative
        group = [(1,),(2,),(202051,)]
        times = dict(zip(group,(101,100,90)))
        self.assertEqual(sparse_alternative(group,times,dict.fromkeys(group,1)),(2,))
        self.assertIsNone(sparse_alternative(group,times,dict.fromkeys(group,4)))

    def test_recovery_threshold_and_grouped_substitutions(self):
        from advisor_combinations import neighbors,recovery_packages
        def branch(heal=False,condition=''):
            effect = dict(type=9,targetType=1,rawValue=150) if heal else {}
            return dict(branches=[dict(condition=condition,effects=[effect])])
        # The unique cannot unlock itself. A heal on the receipt has
        # not yet been purchased. A locked heal counts once.
        shop = dict(owned=[100],focal=dict(uma=dict(skills=[dict(id=100),dict(id=5)])))
        metadata = {'100':branch(True,'activate_count_heal>=3&distance_rate>=50'),
                    **{str(i):branch(True) for i in range(1,6)}}
        choices = [dict(id=i,price=cost,group=g) for i,cost,g in
                   [(1,20,1),(2,30,1),(3,20,2),(4,35,3),(6,15,4),(7,15,5)]]
        values = {c['id']:1. for c in choices}
        by_id = {c['id']:c for c in choices}
        packages = list(recovery_packages(shop,[dict(id=5)],choices,metadata,75,values))
        self.assertTrue(any(set(ids)=={1,3,6,7} for ids in packages))
        self.assertTrue(any(set(ids)=={1,3,4} for ids in packages))
        self.assertTrue(all(len(set(ids)&{1,2,3,4})>=2 for ids in packages))
        replacements = list(neighbors((1,4),by_id,55,values|{2:5,3:3},set()))
        self.assertIn((2,3),replacements)
        for ids in packages+replacements:
            self.assertEqual(len({by_id[i]['group'] for i in ids}),len(ids))
            self.assertLessEqual(sum(by_id[i]['price'] for i in ids),55 if isinstance(ids,tuple) else 75)

    def test_guest_filters_pair_member_wins_and_team_wins_on_the_original_row(self):
        import advisor_guests as guests
        from advisor_field import record
        def runner(card,style=2,skills=(1,2)):
            uma = dict(cardId=card*100,charaId=card,stats=dict(speed=1510,wisdom=1000),
                       skills=[dict(id=i) for i in skills])
            return dict(uma=uma,strategy=style,debuffer=card==3,distance='S',surface='A',strategyAptitude='A')
        stats = record(dict(wins=72,n=200,memberWins=[6,66,0]))
        self.assertEqual(stats,[200,72,6,66,0])
        for invalid in (None,[6,66],[7,66,0],[6,66,False],[-1,73,0]):
            self.assertIsNone(record(dict(wins=72,n=200,memberWins=invalid)))
        teams = [[runner(1),runner(2),runner(3)],[runner(4),runner(5),runner(6)]]
        field = dict(meta=dict(digest='d'),teams=teams,records=[stats,None])
        def draw(**filters):
            return guests.draw(field,dict(field='d',filters=filters),0,None,None)[0]
        match = draw(style=2,personal=33,team=36,speed=1510,wisdom=950,skills=[1,2],races=200)
        self.assertEqual(match['count'],1)
        self.assertEqual(match['guest']['wins'],66)
        self.assertEqual(match['guest']['teamWins'],72)
        self.assertEqual(draw(style=6)['guest']['running'],2)
        self.assertEqual(draw(maximums=dict(personal=0))['guest']['style'],6)
        self.assertEqual(draw(maximums=dict(races=199))['count'],0)
        self.assertEqual(draw(maximums=dict(team=35.9))['count'],0)
        self.assertEqual(draw(maximums=dict(speed=1509))['count'],0)
        exact = dict(personal=33,team=36,races=200,speed=1510)
        self.assertEqual(draw(**exact,maximums=exact)['count'],1)
        self.assertEqual(draw(maximums=dict(team=36))['count'],3)
        self.assertEqual(draw(maximums=dict(speed=1510))['count'],6)
        for caps in (False, [], dict(speed=-3), dict(speed=10000), dict(style=6),
                     dict(wisdom=1.2), dict(team=101), dict(personal=None),dict(speed=True)):
            with self.assertRaises(ValueError):
                draw(maximums=caps)
        with self.assertRaises(ValueError):
            draw(speed=1500,maximums=dict(speed=1499))
        for bad in (dict(personal=33.1),dict(team=37),dict(speed=1511),dict(skills=[2,3]),dict(races=201)):
            self.assertEqual(draw(**bad),dict(count=0))
        for invalid in (dict(personal=-1),dict(team=101),dict(style=7),dict(skills=[True]),dict(races=1.5)):
            with self.assertRaises(ValueError):
                draw(**invalid)
        with self.assertRaises(ValueError):
            guests.draw(field,dict(field='stale',filters={}),0,None,None)
        self.assertEqual(guests.draw(field,dict(field='d',filters={}),1,2,1)[0]['count'],1)
        del field['records']
        self.assertEqual(draw(team=1)['count'],0)
        self.assertEqual(draw(maximums=dict(personal=0))['count'],0)
        self.assertEqual(draw(speed=1500)['count'],6)

    def test_guest_sliders_count_the_full_strategy_and_keep_fixed_scales(self):
        import advisor_guests as guests
        def runner(i):
            return dict(strategy=2,debuffer=i==2,uma=dict(charaId=i,stats=dict(speed=1400+i*100)))
        field = dict(meta=dict(digest='d'),teams=[[runner(1),runner(2),runner(3)],[runner(4)]],
                     records=[[50,50,0,5,45],None])
        body = dict(field='d',filters=dict(style=2,speed=2000),distributions=True)
        result,_ = guests.draw(field,body,1,None,None)
        self.assertEqual(result['count'],0)
        bars = result['distributions']
        self.assertEqual(bars['speed']['max'],1800)
        self.assertEqual(sum(bars['speed']['counts']),3)
        self.assertEqual(bars['speed']['counts'][-1],1)
        self.assertEqual(bars['personal']['counts'][0],1)
        self.assertEqual(bars['personal']['counts'][36],1)
        self.assertEqual(bars['team']['counts'][-1],2)
        self.assertEqual(bars['races']['max'],50)
        self.assertEqual(bars['races']['counts'][-1],2)
        debuff = guests.distributions(field,6)
        self.assertEqual(debuff['personal']['counts'][4],1)
        self.assertEqual(debuff['speed']['max'],1800)
        del field['records']
        self.assertFalse(any(guests.distributions(field,0)['team']['counts']))

    def test_guest_outside_initial_ui_sample_can_be_restored(self):
        import advisor_guests as guests
        def team(i):
            return [dict(strategy=2,distance='S',surface='A',strategyAptitude='A',uma=dict(
                cardId=100+i,charaId=i,stats=dict(power=i),skills=[])) for _ in range(3)]
        field = dict(meta=dict(digest='d'),teams=[team(i) for i in range(1201)])
        result,position = guests.draw(field,dict(field='d',filters=dict(power=1200)),1,2,3)
        self.assertEqual(result['count'],3)
        self.assertEqual(guests.locate(field,result['guest']['key']),position)
        self.assertIsNone(guests.locate(field,'guest-bad-1200-1'))
        self.assertIsNone(guests.locate(field,'guest-bad-9999999999-1'))

    def test_field_freshness_and_manifest_only_refresh(self):
        import advisor_field as field
        from datetime import datetime, timezone, timedelta
        now = datetime.now(timezone.utc)
        snapshot = dict(cmId='cm23',snapshotId='cm23-2026-12-12',raceInstanceId=800005,startTimeType=1,
                        meta=dict(course='Cup - Nakayama 2,000 m - Turf'), sourceSha256='a'*64)
        meta = dict(snapshot=snapshot['snapshotId'],source='a'*64,event='cm23',roles=True,sample=600,
                    available=14375,retrieved=(now-timedelta(days=2)).isoformat())
        self.assertFalse(field.fresh(meta))
        self.assertFalse(field.fresh(dict(meta,checkedAt='broken')))
        self.assertFalse(field.fresh(dict(meta,checkedAt=(now+timedelta(days=1)).isoformat())))
        self.assertFalse(field.sufficient(meta))
        self.assertFalse(field.sufficient(dict(meta,sample=16000,available=16085)))
        self.assertFalse(field.sufficient(dict(meta,sample=16085,available=16085,local=True)))
        meta.update(sample=14375)
        self.assertTrue(field.sufficient(meta))
        calls=[]
        def fetch(path):
            calls.append(path)
            return dict(snapshots=[snapshot])
        teams = []
        result = field.refresh({},fetch,cached=dict(meta=meta,teams=teams))
        self.assertEqual(calls,['manifest'])
        self.assertIs(result['teams'],teams)
        self.assertTrue(field.fresh(result['meta']))
        self.assertEqual(meta['retrieved'],result['meta']['retrieved'])

    def test_cached_skill_status_distinguishes_data_and_mechanics(self):
        from advisor_field import missing_skills
        from career_advisor import skill_availability
        counts = missing_skills(dict(missing={1:20,'2':3,3:2,'4':12,'5':1,'bad':4,'6':0,7:True}))
        self.assertEqual(counts,{'1':20,'2':3,'3':2,'4':12,'5':1})
        self.assertEqual(missing_skills({}),{})
        self.assertEqual(missing_skills({'missing':[]}),{})
        failures = {'1':'old error', '2':'Unsupported effect/target/scaling: (21, 7, 5, 0, 1)',
                    '3':'Unsupported condition: new_gate==1', '8':'other rejection'}
        self.assertEqual(skill_availability(counts, {'1':{}}, {'2':{},'4':{}}, failures),
                         {'1':'supported','2':'effect','3':'condition','4':'unavailable','5':'unknown'})
        self.assertEqual(skill_availability([1,2,4], {}, {'4':{}}, {}),
                         {'1':'unknown','2':'unknown','4':'unavailable'})

    def test_same_snapshot_recovers_missing_skills_on_catalog_update(self):
        import json
        import advisor_field as field
        source = dict(cmId='cm23',snapshotId='cm23-2026-12-12',raceInstanceId=800005,
                      meta=dict(course='Cup - Nakayama 2,000 m - Turf'),startTimeType=1,
                      sourceSha256='a'*64)
        calls = []
        def fetch(path):
            calls.append(path)
            if path=='manifest':
                return dict(snapshots=[source])
            rows = [dict(owner=dict(id=j+1),n=100,wins=j,memberWins=[0,0,j],members=[
                dict(rank=j,chara=k,racingStyle=2) for k in range(3)]) for j in range(66)]
            return dict(snapshotId=source['snapshotId'],totalTeams=len(rows),teams=rows)
        def member(row):
            skills = [dict(id=1)]
            if row['rank'] in (1,63):
                skills.append(dict(id=2))
            if row['rank']==63:
                skills.append(dict(id=3))
            return dict(uma=dict(cardId=row['chara'],rank=row['rank'],skills=skills))
        with patch.object(field,'member',member):
            definitions = {'1':{}}
            first = field.refresh(definitions,fetch)
            cache = json.loads(json.dumps(first))
            self.assertEqual(cache['meta']['missing'],{'2':2,'3':1})
            self.assertEqual(len(cache['teams']),64)
            self.assertFalse(field.needs_refresh(cache['meta']))
            calls.clear()
            same = field.refresh(dict(definitions,unrelated={}),fetch,cached=cache)
            self.assertEqual(calls,['manifest'])
            self.assertIs(same['teams'],cache['teams'])
            calls.clear()
            definitions['2'] = {}
            partial = field.refresh(definitions,fetch,cached=cache)
            self.assertEqual(len(calls),2)
            self.assertEqual(partial['meta']['missing'],{3:1})
            self.assertEqual(len(partial['teams']),65)
            self.assertEqual(partial['records'][1],[100,1,0,0,1])
            self.assertEqual(len(cache['teams']),64)
            calls.clear()
            field.refresh(definitions,fetch,cached=partial)
            self.assertEqual(calls,['manifest'])
            calls.clear()
            definitions['3'] = {}
            complete = field.refresh(definitions,fetch,cached=partial)
            self.assertEqual(len(calls),2)
            self.assertFalse(complete['meta']['missing'])
            self.assertEqual(len(complete['teams']),66)
            self.assertEqual([r[1] for r in complete['records']],list(range(66)))
            self.assertNotEqual(complete['meta']['digest'],first['meta']['digest'])
            calls.clear()
            field.refresh(definitions,fetch,cached=complete)
            self.assertEqual(calls,['manifest'])

    def test_manual_check_finds_a_later_historical_snapshot_even_inside_24_hours(self):
        from datetime import datetime, timezone
        import advisor_field as field
        from unittest.mock import Mock
        def source(stamp, digest):
            return dict(cmId='cm22',snapshotId='cm22-'+stamp,raceInstanceId=800001,startTimeType=1,
                        meta=dict(course='Cup - Tokyo 1,600 m - Dirt'),sourceSha256=digest*64)
        old=source('20261124','a')
        newer=source('2026-11-26','b')
        meta=dict(event='cm22',roles=True,available=200,sample=200,source='a'*64,
                  snapshot=old['snapshotId'],retrieved=datetime.now(timezone.utc).isoformat())
        self.assertFalse(field.needs_refresh(meta))
        self.assertTrue(field.needs_refresh(meta,manual=True))
        fetch=Mock(side_effect=[dict(snapshots=[old,newer]),InterruptedError()])
        with self.assertRaises(InterruptedError):
            field.refresh({},fetch,cached=dict(meta=meta,teams=[]),event='cm22')
        self.assertIn('cm22-2026-11-26/teams',fetch.call_args.args[0])
        with self.assertRaisesRegex(ValueError,'older'):
            field.refresh({},lambda _:dict(snapshots=[old]),event='cm22',
                          cached=dict(meta=dict(meta,snapshot=newer['snapshotId']),teams=[]))
        feed=field.PublicFeed(threading.Event(),threading.Event())
        with patch.object(field,'request',return_value=dict(snapshots=[newer])) as request:
            feed('manifest')
            feed('manifest')
            request.assert_called_once_with('manifest')

    def test_only_active_download_can_cancel_before_page_one(self):
        from career_advisor import Advisor
        advisor = Advisor(SimpleNamespace(data_dir='.',closed=threading.Event()))
        def load(refresh, request):
            self.assertTrue(refresh)
            self.assertEqual(advisor.dispatch('download',dict(id='previous',stop=True)),{})
            self.assertFalse(advisor.stop_download.is_set())
            self.assertEqual(advisor.dispatch('download',dict(id='new')),dict(id='new'))
            advisor.dispatch('download',dict(id='new',stop=True))
            self.assertTrue(advisor.stop_download.is_set())
            raise ValueError('Download stopped.')
        with patch.object(advisor,'load',side_effect=load):
            with self.assertRaisesRegex(ValueError,'Download stopped'):
                advisor.dispatch('refresh',dict(id='new'))
        self.assertEqual(advisor.dispatch('download',dict(id='new')),{})
        with patch.object(advisor,'load',return_value='done'):
            self.assertEqual(advisor.dispatch('refresh',dict(id='next')),'done')
            self.assertFalse(advisor.stop_download.is_set())
            self.assertIsNone(advisor.download)

    def test_compressed_feed_limits_and_identity_fallback(self):
        import gzip, io, advisor_field as field
        def response(data,encoding='gzip'):
            body=io.BytesIO(data)
            body.headers={'Content-Encoding':encoding}
            return body
        raw=b'{"teams":[]}'
        with patch.object(field,'MAX_PAGE_BYTES',128):
            self.assertEqual(field.read_page(response(raw,'identity')),{'teams':[]})
            self.assertEqual(field.read_page(response(gzip.compress(raw))),{'teams':[]})
            for body in (response(b'X'*129,'identity'),response(gzip.compress(b' '*150+raw)),
                         response(gzip.compress(raw)[:-2]),response(raw,'br')):
                with self.assertRaises(ValueError):
                    field.read_page(body)

    def test_feed_cancellation_pacing_and_retry_after(self):
        import advisor_field as field
        from urllib.error import HTTPError
        from unittest.mock import Mock
        cancel = Mock()
        cancel.wait.return_value=False
        feed = field.PublicFeed(cancel,threading.Event())
        with patch.object(field.time,'monotonic',return_value=100), patch.object(field,'request') as request:
            feed('manifest')
            feed('page')
            cancel.wait.assert_called_with(1)
            request.side_effect=HTTPError('url',429,'slow down',{'Retry-After':'180'},None)
            with self.assertRaises(HTTPError):
                feed('page')
            self.assertEqual(feed.retry_after,280)
            with self.assertRaises(ValueError):
                feed('manifest')
            self.assertEqual(request.call_count,3)
            feed.retry_after=0
            cancel.wait.return_value=True
            with self.assertRaises(InterruptedError):
                feed('manifest')
            self.assertEqual(request.call_count,3)

    def test_sweep_compares_every_team_and_keeps_halves_disjoint(self):
        from random import Random
        from advisor_sampling import comparison_pool, full_field_size
        for size in (32,33,34,35,599,600,14375,16000,16085,22858,MAX_TEAMS):
            owners = list(range(size))
            for points in (True,False):
                n = full_field_size(size,points)
                seats = 1 if points else 2
                pool = comparison_pool(owners,n,points,Random(7))
                self.assertEqual(set(pool),set(owners))
                self.assertEqual(len(pool),n*seats)
                self.assertEqual(n,(size+seats-1)//seats)
                self.assertEqual(pool,comparison_pool(owners,n,points,Random(7)))
                self.assertNotEqual(pool,comparison_pool(owners,n,points,Random(8)))
                mid = (n//2)*seats
                self.assertTrue(set(pool[:mid]).isdisjoint(pool[mid:]))
                if not points:
                    self.assertTrue(all(a!=b for a,b in zip(pool[::2],pool[1::2])))
        self.assertEqual(comparison_pool([],64,True,Random(7)),[])
        self.assertEqual(comparison_pool(owners,64,False,Random(7)),Random(7).sample(owners,128))
        with self.assertRaises(ValueError):
            comparison_pool(owners,MAX_TEAMS+1,True,Random(7))
        for size in (0,1,31,MAX_TEAMS+1):
            with self.assertRaises(ValueError):
                full_field_size(size,False)

    def test_purchase_check_shares_the_treatment_and_stays_within_budget(self):
        from advisor_optimizer import impact_sample_size
        for count in (1,2,15,29,100):
            for budget in (4096,20000,30000,40000):
                n = impact_sample_size(count,budget)
                self.assertLessEqual((count+1)*n,budget)
                if budget>4096:
                    self.assertGreater((count+1)*(n+1),budget)
                else:
                    self.assertLessEqual(n,128)
        for count,budget in ((0,4096),(101,4096),(2,20_000.),(1,40001),(2,0)):
            with self.assertRaises(ValueError):
                impact_sample_size(count,budget)

    def test_full_field_comparisons_use_balanced_bounded_packets(self):
        runtime = RuntimeConfig(Path('worker'),Path('.'),Path('.'),cancel_event=threading.Event(),
                                skill_catalog={'mechanicsSource':GRANDMASTERS_SOURCE})
        refs = SimpleNamespace(skill_data={},metadata={})
        params = dict(optimize=False,goal='team',raceCount=43128,field=True)
        races = Races(runtime,refs,params,{},None,lambda:None)
        self.addCleanup(races.close)
        races.header = b'{}'
        races.table = SimpleNamespace(packet=lambda:b'{}')
        races.encode = lambda i: str(i).encode()
        for n,expected in [(40960,[40960]),(43128,[21564,21564]),(100625,[33542,33542,33541])]:
            tasks = list(range(n))
            packets = list(races.packets(tasks))
            self.assertEqual([len(chunk) for _,chunk in packets],expected)
            self.assertEqual([i for payload,_ in packets for i in json.loads(payload)['advisorRaces']],tasks)

    def test_panel_separation_and_local_rank_balance(self):
        for size in (32,599,600,10799):
            owners = list(range(size))
            panels = partition(owners,72155)
            self.assertEqual(sorted(sum(panels,[])),owners)
            self.assertEqual(panels,partition(owners,72155))
            self.assertNotEqual(panels,partition(owners,72156))
            stride = 8 if size<=3000 else 4
            for panel in panels:
                self.assertEqual(len({i//stride for i in panel if i<size//stride*stride}),size//stride)
            self.assertEqual(len(panels[0]),{32:8,599:150,600:150,10799:5399}[size])

    def test_large_cm_reserves_a_majority_for_each_finalist(self):
        train,a,b = partition(list(range(10799)),34,wide=True)
        self.assertEqual([len(train),len(a),len(b)],[2700,4050,4049])
        self.assertTrue(set(a).isdisjoint(b) and set(train).isdisjoint(a+b))
        panels = [TeamDeck(a,42),TeamDeck(b,43)]
        for i in range(3660):
            panels[int(i>=1830)].take(2)
        self.assertEqual(sum(len(deck.seen) for deck in panels),7320)

    def test_variable_validation_panels_reserve_every_list_including_manual(self):
        for owners in (6001, 10799, 14375, 16000, 16085, 22858, MAX_TEAMS):
            for budget in (30000,40000):
                for count in (5,6,7):
                    size = cm_panel_size(owners,budget,CM_PILOT_BUDGET,count)
                    groups = partition(list(range(owners)),7,holdout=size)
                    train,left,right = groups
                    self.assertEqual(sorted(train+left+right),list(range(owners)))
                    self.assertEqual(len(left)+len(right),size)
                    self.assertLessEqual(abs(len(left)-len(right)),1)
                    for panel in groups:
                        self.assertLess(abs(sum(panel)/len(panel)-(owners-1)/2),9)
        self.assertEqual(cm_panel_size(14375,40000,CM_PILOT_BUDGET,5),10816)
        self.assertEqual(cm_panel_size(14375,40000,CM_PILOT_BUDGET,6),8869)
        with self.assertRaises(ValueError):
            partition([1,2,3,4,5],6,holdout=6)

    def test_compact_field_preserves_values_and_expands_older_requests_on_demand(self):
        from advisor_batch import Templates
        from career_shops import runner
        from copy import deepcopy
        refs = SimpleNamespace(skill_data={'7':dict(rarity=3),'9':dict(rarity=1)},
                               metadata={},course_data={'104':{}})
        settings = dict(courseId=104)
        def entrant(level):
            return runner(100101,[1000]*5,[dict(id=7,level=level),dict(id=9,level=1)],
                          2,['A']*3,1000,2)
        field = [[entrant(2),entrant(1),entrant(2)]]
        before = deepcopy(field)
        cache = Templates(refs,compact_only=True).load(field,settings)
        self.assertEqual(before,field)
        a,b,c = [v['uma']['skills'] for v in field[0]]
        self.assertIs(a[0],c[0])
        self.assertIsNot(a[0],b[0])
        self.assertIs(a[1],b[1])
        row = field[0][0]
        compact = cache.templates[id(row)]
        self.assertIsNone(compact[1])
        runtime = RuntimeConfig(Path('.'),Path('.'),Path('.'),cancel_event=threading.Event(),
                                skill_catalog={'mechanicsSource':GRANDMASTERS_SOURCE})
        params = dict(optimize=True,goal='solo',budget=20000,field=True)
        big = Races(runtime,refs,params,{},None,None,cache)
        small = Races(runtime,refs,dict(params,budget=2000),{},None,None,cache)
        self.addCleanup(big.close)
        self.addCleanup(small.close)
        self.assertIs(big.template(row,settings),compact)
        expanded = small.template(row,settings)
        self.assertEqual(expanded,Templates(refs).template(row,settings))
        self.assertIn(b'"skills":[',expanded[1])
        self.assertEqual(compact[3],expanded[3])
        self.assertIsNone(compact[1])
        self.assertEqual(before,field)

    def test_field_publish_validates_before_replacing_cached_teams(self):
        from career_advisor import publish_field
        from tempfile import TemporaryDirectory
        from hashlib import sha256
        refs = SimpleNamespace(skill_data={},fingerprint='catalog')
        settings = dict(courseId=104)
        stop,closed = threading.Event(),threading.Event()
        with TemporaryDirectory() as temp:
            path = Path(temp)/'prior.json'
            path.write_bytes(b'old')
            field = dict(teams=[[{}]],meta=dict(event='cm23'))
            with self.assertRaises(KeyError):
                publish_field(path,field,settings,refs,stop,closed)
            self.assertEqual(path.read_bytes(),b'old')
            field['teams'] = []
            with patch('career_advisor.MAX_FIELD_BYTES',10), self.assertRaises(ValueError):
                publish_field(path,field,settings,refs,stop,closed)
            self.assertEqual(path.read_bytes(),b'old')
            stop.set()
            with self.assertRaises(InterruptedError):
                publish_field(path,field,settings,refs,stop,closed)
            self.assertEqual(path.read_bytes(),b'old')
            stop.clear()
            templates,key = publish_field(path,field,settings,refs,stop,closed)
            self.assertIs(templates.refs,refs)
            self.assertEqual(json.loads(path.read_bytes()),field)
            self.assertEqual(key,('cm23',104,'catalog',sha256(path.read_bytes()).digest()))

    def test_complete_permutations_even_across_odd_boundaries(self):
        for size in (2,3,17,106,225):
            deck = TeamDeck(list(range(size)),23)
            draws = [deck.take(2) for _ in range(5*size)]
            self.assertTrue(all(a!=b for a,b in draws))
            flattened = sum(draws,[])
            for i in range(0,len(flattened),size):
                self.assertEqual(sorted(flattened[i:i+size]),list(range(size)))
            self.assertEqual(len(deck.seen),size)
        with self.assertRaises(ValueError):
            TeamDeck([1],9).take(2)

    def test_presets_resolve_by_event_then_compatible_course(self):
        from advisor_field import source_for, SOURCES
        def course(distance,band=3,surface=1):
            return dict(distance=distance,distanceType=band,surface=surface)
        courses = {'1':course(2000),'2':course(2200),'3':course(2100,3,2),'4':course(2400)}
        available = {'cm23':(1,1,''),'cm22':(2,3,''),'cm16-post':(3,1,''),'cm19':(4,2,'')}
        with patch.dict(SOURCES,available,clear=True):
            self.assertEqual(source_for(1,courses,'cm',16),'cm16-post')
            self.assertEqual(source_for(1,courses,'cm',23),'cm23')
            self.assertEqual(source_for(1,courses,'cm',22),'cm23')
            self.assertIsNone(source_for(3,courses,'trials'))
            self.assertEqual(source_for(4,courses,'loh',1),'cm19')
            self.assertIsNone(source_for(4,courses,'custom'))

    def test_switching_to_local_modes_keeps_only_validated_cm_data(self):
        import os
        from tempfile import TemporaryDirectory
        import career_advisor as ca
        from advisor_field import CONDITIONS
        course = CONDITIONS
        track = str(course['courseId'])
        refs = SimpleNamespace(fingerprint='catalog',skill_data={},course_data={track:dict(distance=2000,distanceType=3,surface=1)})
        runtime = SimpleNamespace(skill_catalog={})
        master = dict(skills={},career=dict(evolutions={'1':{}}))
        with TemporaryDirectory() as temp:
            root = Path(temp)
            (root/'cache').mkdir()
            service = SimpleNamespace(data_dir=root,closed=threading.Event(),
                sandbox=SimpleNamespace(installed=lambda:({'profile':'v77','artifact_sha256':'engine'},runtime)),
                veterans=SimpleNamespace(get=lambda:{}),
                game_race_data=SimpleNamespace(offline=master,read=lambda:master))
            advisor = ca.Advisor(service)
            cm = dict(kind='cm',goal='solo',number=23,course=course)
            path = advisor.dataset_path('cm23')
            meta = dict(event='cm23',count=0,digest=ca.fingerprint([]),snapshot='one')
            path.write_bytes(json.dumps(dict(meta=meta,teams=[])).encode())
            with (patch.object(ca,'references',return_value=refs),patch.object(ca,'recover',return_value=None),
                  patch.object(ca,'latest_open',return_value=None),patch.object(ca,'advisor_reference',return_value={'trials':{}}),
                  patch.object(ca,'schedules',return_value=[]),patch.dict(ca.advisor_field.SOURCES,{'cm23':(1,course['courseId'],'race')},clear=True),
                  patch.object(ca.advisor_field,'refresh',side_effect=AssertionError('Unexpected network access'))):
                state = advisor.load(False,request=cm)
                self.assertEqual(state['pool']['snapshot'],'one')
                compiled = advisor.templates
                self.assertIsNotNone(compiled)
                with patch.object(advisor,'dataset_path',side_effect=AssertionError('Unexpected CM cache lookup')):
                    for mode in [dict(kind='trials',goal='trials',category='Medium'),
                                 dict(kind='custom',goal='time'),dict(kind='custom',goal='team',auto=False)]:
                        body = dict(mode,course=course,event='cm23')
                        state = advisor.load(False,request=body)
                        self.assertEqual(state['event'],mode['kind'])
                        self.assertIsNone(state['pool'])
                        self.assertIsNone(advisor.templates)
                        self.assertIsNone(advisor.field)
                        self.assertEqual(state['guests'],[])
                        self.assertEqual(state['events'],[])
                        with self.assertRaises(ValueError):
                            advisor.load(True,request=body)
                        with self.assertRaises(ValueError):
                            advisor.load(False,document={},request=body)
                        with self.assertRaises(ValueError):
                            advisor.start(dict(body,n=32,role='debuffer'))
                advisor.load(False,request=cm)
                self.assertIs(advisor.templates,compiled)
                refs.fingerprint='updated'
                advisor.load(False,request=cm)
                self.assertIsNot(advisor.templates,compiled)
                stamp = path.stat()
                path.write_bytes(path.read_bytes().replace(b'one',b'two'))
                os.utime(path,ns=(stamp.st_atime_ns,stamp.st_mtime_ns))
                self.assertEqual(advisor.load(False,request=cm)['pool']['snapshot'],'two')
                path.write_bytes(b'invalid')
                self.assertIsNone(advisor.load(False,request=cm)['pool'])
                self.assertIsNone(advisor.prepared_field)

    def test_local_modes_keep_separate_search_histories(self):
        from career_advisor import Advisor,comparison_key
        advisor = Advisor(SimpleNamespace(data_dir='.',closed=threading.Event()))
        for kind,goal in [('cm','team'),('cm','time'),('trials','trials'),('custom','time')]:
            advisor.remember(dict(params=dict(shop='same',kind=kind,goal=goal)))
        self.assertEqual(len(advisor.recent),4)
        self.assertEqual(advisor.recent[comparison_key('same','team','cm')]['params']['goal'],'team')
        self.assertEqual(advisor.recent[comparison_key('same','time','custom')]['params']['kind'],'custom')

    def test_snapshot_budget_and_cancel_between_pages(self):
        manifest = dict(cmId='cm23',snapshotId='cm23-2026-12-12',raceInstanceId=800005,sourceSha256='a'*64,
                        startTimeType=1,meta=dict(course='CM23 - Nakayama 2,000 m - Turf'))
        def fetch(path):
            if path=='manifest':return dict(snapshots=[manifest])
            return dict(snapshotId=manifest['snapshotId'],totalTeams=size,teams=[{}]*100)
        for size,count in ((14377,144),(16085,161),(22858,229),(MAX_TEAMS+100,MAX_TEAMS//100)):
            calls = []
            def progress(i,n):
                calls.append((i,n))
                if i==1:raise InterruptedError()
            with self.assertRaises(InterruptedError):
                refresh({},fetch,progress=progress)
            self.assertEqual(calls,[(0,count),(1,count)])

    def test_rare_events_and_unequal_probability_bounds(self):
        for n in (1,5,32,128,4096):
            self.assertAlmostEqual(binomial_interval(0,n)[1],1-.025**(1/n),places=11)
            self.assertAlmostEqual(binomial_interval(n,n)[0],.025**(1/n),places=11)
            for k in (0,1,n//2,n-1,n):
                a,b = binomial_interval(k,n)
                l,h = schedule_interval(k,n,.05)
                self.assertTrue(l-1e-12<=a<=k/n<=b<=h+1e-12)
                self.assertAlmostEqual(l,1-schedule_interval(n-k,n,.05)[1],places=11)
        self.assertAlmostEqual(binomial_interval(5,10)[0],.1870860284473985,places=12)
        self.assertAlmostEqual(binomial_interval(5,10)[1],.8129139715526015,places=12)
        l,h = paired_schedule_interval([(True,True)]*200)
        self.assertLess(l,0)
        self.assertEqual(-l,h)

    def test_poisson_binomial_coverage(self):
        # Convolve a fixed, heterogeneous panel exactly, no Monte Carlo here.
        for probs in ([.01,.5,.94,.9]*12,[.001,.002,.3]*24,[0.,.9,1.]*20):
            mass = [1.]
            for p in probs:
                mass = [(1-p)*a+p*b for a,b in zip(mass+[0.],[0.]+mass)]
            truth = math.fsum(probs)/len(probs)
            coverage = 0.
            for k,prob in enumerate(mass):
                l,h = schedule_interval(k,len(probs),.05)
                if l<=truth<=h:coverage+=prob
            self.assertGreaterEqual(coverage,.95)

    def test_compact_request_roundtrip_and_packet_boundaries(self):
        runtime = RuntimeConfig(Path('worker'),Path('.'),Path('.'),cancel_event=threading.Event(),
                                skill_catalog={'mechanicsSource':GRANDMASTERS_SOURCE})
        refs = SimpleNamespace(skill_data={})
        batch = Races(runtime,refs,dict(course=dict(courseId=10504),mood=4,randomMood=True),{},None,None)
        self.addCleanup(batch.close)
        batch.threads = 1
        rivals = list(range(1,9))
        tasks = [(dict(k=i%3),rivals,324,None) for i in range(33)]
        def template(r,_):
            k = r['k'] if isinstance(r,dict) else r
            return r, b'{"card":%d'%k,False
        batch.template = template
        with patch('advisor_batch.prepare',return_value=({'x':1},None)):
            compact = [json.loads(p) for p,_ in batch.packets(tasks)]
            batch.compact=False
            legacy = [json.loads(p) for p,_ in batch.packets(tasks)]
        self.assertEqual(len(compact),3)
        for a,b in zip(compact,legacy):
            entries = a.pop('advisorParticipants')
            for row in a['advisorRaces']:
                row['horses'] = [entries[i] for i in row['horses']]
            self.assertEqual(a,b)

    def test_deep_panels_cover_and_balance_every_owner(self):
        for opts,expected in ((dict(broad=True),7199),(dict(wide=True),2700),
                              (dict(points_budget=30000),8639),(dict(points_budget=20000),5890)):
            owners = list(range(10799))
            train,left,right = partition(owners,19,**opts)
            self.assertEqual(sorted(train+left+right),owners)
            self.assertEqual(len(train),expected,opts)
            self.assertLessEqual(abs(len(left)-len(right)),1,opts)
            for part in train,left,right:
                self.assertLess(abs(sum(part)/len(part)-5399),6)
                self.assertNotEqual(part,partition(owners,20,**opts)[0])

    def test_rank_windows_are_uniform_even_at_the_edges(self):
        # Enumerate all rotations of one fixed set of offsets. No Monte Carlo tolerance.
        from collections import Counter
        from advisor_field import rank_pages
        counts = Counter()
        for offset in range(637):
            rng = SimpleNamespace(randrange=lambda _:offset,randint=lambda a,b:(a+b)//2)
            offsets = rank_pages(637,6,rng)
            ranks = {(start+i)%637 for start in offsets for i in range(100)}
            self.assertEqual(len(ranks),600)
            counts.update(ranks)
        self.assertEqual(len(counts),637)
        self.assertEqual(set(counts.values()),{600})

    def test_circular_page_restores_order_before_strong_filter(self):
        from urllib.parse import parse_qs,urlsplit
        manifest = dict(cmId='cm23',snapshotId='cm23-2026-12-12',raceInstanceId=800005,
                        sourceSha256='a'*64,startTimeType=1,meta=dict(course='CM23 - Nakayama 2,000 m - Turf'))
        calls = []
        def fetch(path):
            if path=='manifest':
                return dict(snapshots=[manifest])
            query = parse_qs(urlsplit(path).query)
            start = int(query['offset'][0])
            self.assertEqual(query['limit'],['100'])
            self.assertLessEqual(start+100,637)
            calls.append(start)
            teams = [dict(owner=dict(id=j+1),members=[
                dict(racingStyle=2,chara=k,rank=j) for k in range(3)]) for j in range(start,start+100)]
            return dict(snapshotId=manifest['snapshotId'],totalTeams=637,teams=teams)
        def member(row):
            return dict(uma=dict(cardId=row['chara'],rank=row['rank'],skills=[]))
        starts = [62,168,274,380,486,592]
        with patch('advisor_field.MAX_TEAMS',600),patch('advisor_field.rank_pages',return_value=starts),patch('advisor_field.member',member):
            result = refresh({},fetch)
        self.assertEqual(len(calls),7)
        self.assertEqual(result['meta']['sample'],600)
        self.assertEqual([t[0]['uma']['rank'] for t in result['teams']],
                         sorted((s+i)%637 for s in starts for i in range(100)))

    def test_full_snapshot_replaces_legacy_sample_and_includes_last_page(self):
        from urllib.parse import parse_qs,urlsplit
        manifest = dict(cmId='cm23',snapshotId='cm23-2026-12-12',raceInstanceId=800005,
                        sourceSha256='a'*64,startTimeType=1,meta=dict(course='CM23 - Nakayama 2,000 m - Turf'))
        calls = []
        def fetch(path):
            if path=='manifest':
                return dict(snapshots=[manifest])
            query = parse_qs(urlsplit(path).query)
            start = int(query['offset'][0])
            self.assertEqual(query['limit'],['100'])
            calls.append(start)
            teams = [dict(owner=dict(id=j+1),members=[
                dict(racingStyle=2,chara=k,rank=j) for k in range(3)])
                for j in range(start,min(637,start+100))]
            if truncated and start==600:
                teams.pop()
            return dict(snapshotId=manifest['snapshotId'],totalTeams=637,teams=teams)
        def member(row):
            return dict(uma=dict(cardId=row['chara'],rank=row['rank'],skills=[]))
        with patch('advisor_field.member',member):
            truncated = False
            legacy = dict(meta=dict(event='cm23',snapshot=manifest['snapshotId'],source='a'*64,
                                    roles=True,sample=600,available=637))
            result = refresh({},fetch,cached=legacy)
            self.assertEqual(calls,list(range(0,637,100)))
            self.assertEqual(result['meta']['sample'],637)
            self.assertEqual([t[0]['uma']['rank'] for t in result['teams']],list(range(637)))
            from advisor_field import from_pages, sufficient
            self.assertTrue(sufficient(result['meta']))
            pages=[dict(offset=i,**fetch('?limit=100&offset='+str(i))) for i in (0,106,212,318,424,530)]
            local=from_pages(dict(snapshot=manifest,pages=pages),{})
            self.assertTrue(local['meta']['local'])
            self.assertFalse(sufficient(local['meta']))
            self.assertEqual(len(local['teams']),600)
            truncated = True
            with self.assertRaisesRegex(ValueError,'Incomplete'):
                refresh({},fetch)

    def test_paired_bets_cover_heterogeneous_sign_probabilities(self):
        from collections import defaultdict
        from advisor_interval import paired_win_interval
        cases = [[(.05,.5),(.75,.02),(.3,.6),(0.,0.)]*6,
                 [(.99,.01),(0.,1.),(1.,0.)]*8,[(.001,.002)]*24]
        for probs in cases:
            mass = {(0,0):1.}
            for g,l in probs:
                update = defaultdict(float)
                for (u,d),p in mass.items():
                    update[u+1,d] += p*g
                    update[u,d+1] += p*l
                    update[u,d] += p*(1-g-l)
                mass = update
            truth = math.fsum(g-l for g,l in probs)/len(probs)
            for alpha in (.05,.005):
                coverage = 0
                for (up,down),prob in mass.items():
                    if prob<=0:
                        continue
                    l,h = paired_win_interval(up,down,len(probs),alpha)
                    reverse = paired_win_interval(down,up,len(probs),alpha)
                    self.assertEqual((l,h),(-reverse[1],-reverse[0]))
                    self.assertLessEqual(l,(up-down)/len(probs))
                    self.assertGreaterEqual(h,(up-down)/len(probs))
                    if l<=truth<=h:
                        coverage += prob
                self.assertGreaterEqual(coverage,1-alpha)
        l,h = paired_win_interval(578,268,2210,.0125)
        self.assertTrue(.09<l<.1 and .18<h<.19)
        for invalid in ((-1,0,1,.05),(1,1,1,.05),(1,1,2,1.)):
            with self.assertRaises(ValueError):
                paired_win_interval(*invalid)

    def test_busy_device_replays_exact_jobs_once_and_preserves_cpu_deadline(self):
        from globalsim_bridge.runtime import _WorkerFailure
        runtime = RuntimeConfig(Path('worker'),Path('.'),Path('.'),cancel_event=threading.Event(),
                                skill_catalog={'mechanicsSource':GRANDMASTERS_SOURCE})
        batch = Races(runtime,SimpleNamespace(skill_data={},metadata={}),
                      dict(optimize=True,goal='team',budget=20000,field=False),{},None,None)
        self.addCleanup(batch.close)
        payload = b'{"accelerate":true,"advisorRaces":[[31,45,2],[61,42,4]]}\n'
        response = (dict(gpuReady=True),)
        timeout = _WorkerFailure('TIMEOUT','busy')
        events = []
        batch.on_recovery = lambda:events.append('cpu')
        with patch('advisor_batch._run_worker',side_effect=[response,timeout,response,response]) as run:
            self.assertEqual(batch._request(payload,1),response)
            self.assertEqual(batch._request(payload,20000),response)
            self.assertEqual(batch._request(payload,4000),response)
        self.assertEqual(events,['cpu'])
        self.assertTrue(batch.recovering)
        for n,call in enumerate(run.call_args_list):
            config, sent = call.args
            self.assertIs(config.worker_pool,batch.pool)
            if n<2:
                self.assertLess(config.timeout_seconds,40)
                self.assertEqual(sent,payload)
            else:
                self.assertGreaterEqual(config.timeout_seconds,300)
                self.assertEqual(json.loads(sent),dict(json.loads(payload),advisorCpuOnly=True))
        for error in ('INVALID_OUTPUT','CANCELLED','ENGINE_PIN_MISMATCH','ENGINE_CLOSED'):
            batch.recovering = False
            with patch('advisor_batch._run_worker',side_effect=_WorkerFailure(error,error)) as run:
                with self.assertRaises(_WorkerFailure):
                    batch._request(payload,1)
                self.assertEqual(run.call_count,1)
                self.assertFalse(batch.recovering)
        with patch('advisor_batch._run_worker',side_effect=[timeout,timeout]) as run:
            with self.assertRaises(_WorkerFailure):
                batch._request(payload,1)
            self.assertEqual(run.call_count,2)
        batch.recovering = False
        runtime.cancel_event.set()
        with patch('advisor_batch._run_worker',side_effect=timeout) as run:
            with self.assertRaises(InterruptedError):
                batch._request(payload,1)
            self.assertEqual(run.call_count,1)
        runtime.cancel_event.clear()
        batch.gpu_ready = False
        with patch('advisor_batch._run_worker',return_value=response) as run:
            batch._request(payload,20000)
            run.assert_called_once_with(batch.runtime,payload)

    def test_small_submitted_panel_decodes_full_race_results(self):
        from concurrent.futures import Future
        from advisor_optimizer import metric
        runtime = RuntimeConfig(Path('worker'),Path('.'),Path('.'),cancel_event=threading.Event(),
                                skill_catalog={'mechanicsSource':GRANDMASTERS_SOURCE})
        params = dict(optimize=False,goal='solo',raceCount=5244,field=False)
        batch = Races(runtime,SimpleNamespace(skill_data={},metadata={}),params,{},metric,lambda:None)
        self.addCleanup(batch.close)
        self.assertFalse(batch.large)
        task = (dict(uma=dict(skills=[])),[{}]*8,123,None)
        race = dict(results=[2,0,1,3,4,5,6,7,8], activated=[5,5], empty=False, time=95.0, spurt=True)
        future = Future()
        future.set_result((dict(advisorResults=[race],accelerated=0,reference=1),))
        self.assertEqual(list(batch.resolve([(future,[task])],0,final=True)),
                         [(True,2,{5},False,0,dict(seconds=95.,spurt=True,ally=0),set())])
        self.assertEqual(batch.counts,dict(gpu=0,cpu=0,reference=1))

    def test_repeated_batches_keep_worker_until_final_submission(self):
        from concurrent.futures import Future
        runtime = RuntimeConfig(Path('worker'),Path('.'),Path('.'),cancel_event=threading.Event(),
                                skill_catalog={'mechanicsSource':GRANDMASTERS_SOURCE})
        refs = SimpleNamespace(skill_data={},metadata={})
        params = dict(optimize=True,goal='team',budget=20000,field=False)
        batch = Races(runtime,refs,params,{},None,lambda:None)
        self.addCleanup(batch.close)
        def submit(tasks):
            self.assertFalse(batch.pool.closed)
            future = Future()
            future.set_result((dict(advisorResults=[[0,2,[5,5],91.,2]]*len(tasks),
                                    accelerated=len(tasks),reference=0),))
            return [(future,tasks)]
        batch.submit = submit
        tasks = [({},[],j,None) for j in range(2)]
        for _ in range(3):
            result = list(batch.batch(tasks))
            self.assertTrue(result[0][0])
            self.assertEqual(result[0][2],{5})
            self.assertTrue(result[1][5]['spurt'])
            batch.io.submit(lambda:None).result()
            self.assertFalse(batch.pool.closed)
        list(batch.resolve(submit(tasks),1))
        batch.io.submit(lambda:None).result()
        self.assertFalse(batch.pool.closed)
        rows = list(batch.resolve(submit(tasks),1,final=True))
        self.assertEqual(len(rows),2)
        self.assertEqual(batch.counts,dict(gpu=10,cpu=0,reference=0))
        batch.io.submit(lambda:None).result()
        self.assertTrue(batch.pool.closed)

    def test_finish_hp_sidecar_must_match_packet_order_and_length(self):
        from concurrent.futures import Future
        runtime = RuntimeConfig(Path('worker'),Path('.'),Path('.'),cancel_event=threading.Event(),
                                skill_catalog={'mechanicsSource':GRANDMASTERS_SOURCE})
        params = dict(optimize=False,goal='solo',raceCount=40000,field=False)
        batch = Races(runtime,SimpleNamespace(skill_data={},metadata={}),params,{},None,lambda:None)
        self.addCleanup(batch.close)
        def readings(values):
            future = Future()
            future.set_result((dict(advisorResults=[[0,1,[],90.,0]]*2,accelerated=1,reference=1,
                                    advisorFinishHp=values),))
            return [r[5]['finishHp'] for r in batch.resolve([(future,[(None,[],5,None)]*2)],0)]
        self.assertEqual(readings([10000,0]),[10000,0])
        for bad in ([9],[1,-1],[True,0],[0,10001],[0,1.5],'99'):
            with self.assertRaises(ValueError):
                readings(bad)

    def test_compact_rush_flag_requires_a_requested_rematch_and_a_compatible_worker(self):
        from concurrent.futures import Future
        from globalsim_bridge.skill_catalog import GRANDMASTERS_TIER_SOURCES, GRANDMASTERS_RUSH_SOURCES
        cases = [(source,True,source in GRANDMASTERS_RUSH_SOURCES) for source in GRANDMASTERS_TIER_SOURCES]
        cases.append((GRANDMASTERS_SOURCE,False,False))
        for source,requested,enabled in cases:
            runtime = RuntimeConfig(Path('worker'),Path('.'),Path('.'),cancel_event=threading.Event(),
                                    skill_catalog={'mechanicsSource':source})
            refs = SimpleNamespace(skill_data={},metadata={})
            params = dict(optimize=False,rematch=requested,goal='team',raceCount=40000,field=False)
            batch = Races(runtime,refs,params,{},None,lambda:None)
            self.addCleanup(batch.close)
            self.assertEqual(batch.report_rush,enabled)
            self.assertEqual(batch.report_hp,source in GRANDMASTERS_HP_SOURCES)
            for flags in range(9):
                future = Future()
                future.set_result((dict(advisorResults=[[0,1,[6,6],90.,flags]],accelerated=0,reference=1),))
                results = batch.resolve([(future,[(None,[],5,None)])],0)
                if flags >= (8 if enabled else 4):
                    with self.assertRaises(ValueError):
                        list(results)
                    continue
                row, = results
                self.assertEqual(row[2],{6})
                self.assertEqual(row[3],bool(flags&1))
                self.assertEqual(row[5]['spurt'],bool(flags&2))
                self.assertEqual(row[5].get('rushed'),bool(flags&4) if enabled else None)

    def test_points_summary_matches_expanded_for_practice_allies(self):
        from concurrent.futures import Future
        from advisor_batch import outcome
        from advisor_optimizer import metric
        runtime = RuntimeConfig(Path('worker'),Path('.'),Path('.'),cancel_event=threading.Event(),
                                skill_catalog={'mechanicsSource':GRANDMASTERS_SOURCE})
        refs = SimpleNamespace(skill_data={'8':dict(rarity=1),'9':dict(rarity=2)},metadata={})
        runner = dict(uma=dict(skills=[dict(id=8,level=1),dict(id=9,level=1)]),strategy=2)
        task = (runner,[runner]*11,5,None)
        ranks = [6,4,7,5,0,8,10,11,1,2,3,9]
        raw = dict(start=.019,phases=[1,1,2],rush=1,penalty=2,activated=[8,8],
                   time=96.,results=ranks,empty=False,spurt=True)
        rates = {9:.625}
        for goal in ('trials','loh'):
            for allies in ([],[1],[1,2]):
                params = dict(optimize=True,goal=goal,budget=30000,field=True,allies=allies)
                batch = Races(runtime,refs,params,rates,metric,lambda:None)
                try:
                    expected = outcome(raw,task,params,refs.skill_data,rates,metric)
                    future = Future()
                    line = [*ranks[:3],4,[8,8],96.,2,.019,6,1,2]
                    future.set_result((dict(advisorResults=[line],accelerated=0,reference=1),))
                    got, = batch.resolve([(future,[task])],0)
                    self.assertEqual(got[:6],expected[:6])
                    self.assertEqual(set(got[6]),expected[6])
                    self.assertEqual(got[0],len(allies)==0)
                finally:
                    batch.close()

    def test_masked_control_uses_full_draws_but_removes_static_award(self):
        from concurrent.futures import Future
        from advisor_trials import activation_points
        from advisor_optimizer import metric
        runtime = RuntimeConfig(Path('.'),Path('.'),Path('.'),cancel_event=threading.Event(),
                                skill_catalog={'mechanicsSource':GRANDMASTERS_SOURCE})
        refs = SimpleNamespace(skill_data={'8':dict(rarity=1),'9':dict(rarity=2)},metadata={})
        skills = [dict(id=8,level=1),dict(id=9,level=1)]
        runner = dict(uma=dict(skills=skills),strategy=2)
        rates = {9:.625}
        params = dict(optimize=True,goal='trials',budget=20000,field=True,allies=[1,2])
        batch = Races(runtime,refs,params,rates,metric,lambda:None)
        self.addCleanup(batch.close)
        control = batch.omission(runner,9)
        self.assertIs(control['_draws'],runner)
        rivals = [runner]*11
        tasks = [(r,rivals,5,None) for r in (runner,control)]
        outcome = [6,4,7,4,[8,8],96.,2,.019,6,1,2]
        future = Future()
        future.set_result((dict(advisorResults=[outcome]*2,accelerated=2,reference=0),))
        full,masked = batch.resolve([(future,tasks)],2)
        for result,purchases in [(full,skills),(masked,skills[:1])]:
            self.assertEqual(result[5]['skills'],activation_points(purchases,{8},refs.skill_data,rates))
        self.assertGreater(full[4],masked[4])
        self.assertEqual(len(skills),2)

    def test_gates_and_moods_are_reproducible_and_separate(self):
        from advisor_batch import field_draws
        from random import Random
        for n in (9,12):
            seeds = [1,15,34567,2**31-2]
            for seed in seeds:
                random = field_draws(seed,n,1,True)
                self.assertEqual(random,field_draws(seed,n,5,True))
                fixed = field_draws(seed,n,4,False)
                self.assertEqual(fixed['moods'],[4]*n)
                gates = list(range(1,n+1))
                Random(seed^0x67617465).shuffle(gates)
                self.assertEqual(random['gates'],gates)
                self.assertEqual(fixed['gates'],gates)
                self.assertTrue(all(1<=m<=5 for m in random['moods']))

    def test_bonus_masks_and_cached_judging_match_direct_predicates(self):
        from advisor_batch import PopularityTable
        from sandbox_popularity import BonusCache,attributes,eligible,popularity_context
        expressions = ('', 'running_style==1&post_number<=4', 'ground_condition==2@post_number>8',
                       'season==1&rotation!=2', 'running_style>=3&track_id==10102', 'time==2&phase>=1')
        skills = {str(i):dict(popularityBonuses=[dict(stat=i%3+1,value=20+i)],
                                activateLot=bool(i%2),branches=[dict(condition=e,precondition='')])
                  for i,e in enumerate(expressions,1)}
        course = dict(distance=2000,surface=1,turn=1,raceTrackId=10102)
        p = dict(uma=dict(stats=dict(speed=1417,power=1130,stamina=782,wisdom=825),
                        skills=[dict(id=i) for i in [4,2,6,1,5,3]]),distance='A',surface='S')
        cache = BonusCache(skills)
        table = PopularityTable(skills)
        for weather,ground,season in ((2,1,1),(1,2,3),(2,1,1)):
            setup = dict(grade=100,ground=ground,season=season,weather=weather,time=2)
            table.course(setup,course)
            masks = table.tables[-1]
            for style in range(1,6):
                p['strategy'] = style
                for gate in range(1,13):
                    context = popularity_context(setup,course,style,gate)
                    pos = (context['running_style']-1)*12+gate-1
                    for sid,i,rows in table.bonuses:
                        self.assertEqual(bool((masks[i]>>pos)&1),eligible(expressions[sid-1],context))
                    self.assertEqual(attributes(p,setup,course,skills,4,gate,None),
                                     attributes(p,setup,course,skills,4,gate,None,cache))
        self.assertEqual(table.tables[0],table.tables[-1])

    def test_screen_uses_only_training_and_handles_flat_proxies(self):
        from advisor_screen import screen_values,select_builds
        order = [(i,) for i in range(8)]
        flat = [(j%2,95.) for _ in range(10) for j in range(8)]
        raw = {ids:10*(j%2) for j,ids in enumerate(order)}
        self.assertEqual(screen_values(order,flat),raw)
        with self.assertRaises(ValueError):
            screen_values(order,flat[:-1])
        biased = [(y,10.-i%8) for i,(y,_) in enumerate(flat)]
        self.assertEqual(screen_values(order,biased,True,True),raw)
        trial = [(True,1,{},False,10+i,{}) for i in range(8)]
        scores,selected,team,solo = select_builds(order,trial,'trials','ace')
        self.assertEqual(scores,selected)
        self.assertEqual(list(team.values()),[1]*8)
        self.assertEqual(list(solo.values()),[0]*8)

    def test_accelerated_optimizer_pairs_controls_and_uses_each_finalist_field(self):
        from advisor_optimizer import optimize

        # The synthetic runner can only win when the complete purchase
        # contains the synergy. A lower tier of skill 1 earns 800 on its own.
        choices = [dict(id=i,group=i,price=50,conflict=None,award=1200 if i==1 else 500)
                   for i in range(1,13)]
        shop = dict(choices=choices,pending=True,budget=200)
        def build(shop,ids,*_):
            learned = list(ids)
            if 1 not in ids:
                learned.append(99)
            return dict(uma=dict(skills=[dict(id=i,level=1) for i in learned])),[]
        def plan(ids):
            return build(shop,ids)
        plan.independent = frozenset(range(2,13))
        class Sim:
            large = True
            refs = SimpleNamespace(skill_data={str(i):dict(rarity=2 if i==1 else 1) for i in range(1,13)})
            def __init__(self):
                self.screens = []
                self.final = []
                self.prefix = 0
            def prime(self,tasks,prior=None):
                return (prior or [])+list(tasks)
            def submit(self,tasks,prefix=None):
                return (prefix or [])+list(tasks)
            def resolve(self,pending,pilot=None,*,final=False):
                if final:
                    self.final = pending
                    self.prefix = pilot
                else:
                    self.screens.append(pending)
                for runner,others,seed,settings in pending:
                    ids = {s['id'] for s in runner['uma']['skills']}
                    won = {1,2}<=ids
                    points = sum(800 if i==99 else 1200 if i==1 else 500 for i in ids)
                    detail = dict(seconds=90. if won else 95.,ally=2,skills=points)
                    yield won,0 if won else 7,ids,False,points if params['goal']=='trials' else int(won),detail,()
        for goal,budget in [('solo',20000),('team',30000),('solo',40000),('trials',20000),('loh',30000),('loh',40000)]:
            with self.subTest(goal=goal,budget=budget):
                sim = Sim()
                points = goal in ('trials','loh')
                params = dict(seed=41,goal=goal,budget=budget,ids=[],excluded=[12])
                teams = [[j]*3 for j in range(14375 if budget==40000 else 10799)]
                with patch('advisor_optimizer.planner',return_value=plan),patch('advisor_optimizer.evolution_plan',build):
                    variants,data,scores,n = optimize(sim,shop,{},{},params,teams,[],list(range(-12,0)) if points else [],
                                                      lambda *_:None)
                self.assertEqual(sum(map(len,sim.screens))+len(sim.final),budget)
                if not points:
                    self.assertEqual(len(sim.screens),2)
                    first,second = sim.screens
                    from itertools import groupby
                    def heats(packet):
                        return [list(group) for _,group in groupby(packet,key=lambda t:t[2])]
                    # Pilot groups share one treatment with up to five controls.
                    training = [block for block in heats(first) if len(block)>6]
                    refinement = heats(second)
                    seen = set()
                    for blocks in (training,refinement):
                        self.assertGreater(len(blocks),30)
                        self.assertTrue(all(len(block)==len(blocks[0]) for block in blocks))
                        self.assertTrue(all(t[1:]==block[0][1:] for block in blocks for t in block))
                        seen.update(id(t[0]) for t in blocks[0])
                    self.assertEqual(len(seen),next(iter(scores.values()))['builds'])
                    cap = {20000:4800,30000:9700,40000:14840}[budget]
                    self.assertEqual(ace_screen_size(budget),cap)
                    self.assertLessEqual(sum(map(len,training))+len(second),cap)
                self.assertEqual(len(variants),5)
                self.assertTrue(all(12 not in ids and cost==200 for _,ids,cost,_ in variants[1:]))
                self.assertEqual(set(scores),set(range(1,12)))
                if goal=='trials':
                    self.assertEqual(scores[1]['net'],400)
                    self.assertEqual(scores[1]['expected'],1200)
                elif not points:
                    self.assertTrue(any(sample[0][0] for sample in data))
                    self.assertGreater(scores[1]['score'],0)
                    self.assertEqual(scores[3]['score'],0)
                pilot = sim.final[:sim.prefix]
                controls = sum(sim.screens,[])+pilot
                for start,(focal,*field) in enumerate(controls):
                    if '_omit' not in focal:
                        continue
                    self.assertTrue(any(t[0] is focal['_draws'] and list(t[1:])==field
                                        for t in controls[max(0,start-5):start]))
                finalists = sim.final[sim.prefix:]
                self.assertEqual(n*len(variants),len(finalists))
                for i in range(0,len(finalists),len(variants)):
                    block = finalists[i:i+len(variants)]
                    self.assertTrue(all(t[1:]==block[0][1:] for t in block))
                def owners(tasks):
                    return {s for _,rivals,_,_ in tasks for s in rivals if s>=0}
                train = owners([*sum(sim.screens,[]),*pilot])
                check = owners(finalists)
                self.assertFalse(train&check)
                self.assertFalse(owners(finalists[:n//2*5])&owners(finalists[n//2*5:]))
                self.assertEqual(params['coverage'],dict(eligible=len(teams),training=len(train),finalists=len(check)))
                self.assertGreater(len(check)+len(train),6000)
                if budget==40000:
                    self.assertEqual(len(check)+len(train),len(teams))
                    if not points:
                        # Ace heats now reserve up to 14,840 races. The final
                        # fields must still cover the entire precommitted panel.
                        self.assertEqual(len(check),6785)
                        self.assertEqual(len(check),cm_panel_size(len(teams),budget,
                                         CM_PILOT_BUDGET,5,screen=ace_screen_size(budget)))
