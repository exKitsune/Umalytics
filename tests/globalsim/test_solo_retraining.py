"""Model identity, safe staging, and exposure comparisons without ML dependencies."""
import importlib.util
from pathlib import Path
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'desktop'))


def script(name):
    spec = importlib.util.spec_from_file_location(name,ROOT/'scripts'/(name+'.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TestCustomTraining(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.artifacts = script('solo-artifacts')
        cls.retrain = script('retrain-solo')

    def test_field_turns_count_reversals_but_include_unchanged_starts(self):
        study = script('study-advisor-traffic')
        table = study.turns()
        win = (0,False,True,[2,4])
        miss = (1,True,False,[3,4])
        study.record_turns(table,win,miss)
        study.record_turns(table,miss,win)
        study.record_turns(table,miss,miss)
        study.record_turns(table,(6,False,True,[]),win)
        result = study.turn_report(table)
        self.assertEqual(result['starts'],{'first/reserve':1,'second/empty':2,'fourth+/reserve':1})
        self.assertEqual(result['lost']['hp/candidate'],1)
        self.assertEqual(result['gained']['spurt/candidate'],1)
        self.assertEqual(result['gained']['second/empty'],1)
        self.assertEqual(result['winSkills'],{'2':3,'4':1})
        self.assertEqual(result['lossSkills'],{'3':2})

    def test_shop_summary_preserves_unchanged_and_unequal_panels(self):
        study = script('study-advisor-traffic')
        def check(n,win):
            table = study.turns()
            for k in range(n):
                before = (1,True,False,[])
                study.record_turns(table,before,(0,False,True,[]) if k<win else before)
            return dict(n=n,results=dict(before=dict(wins=0,team=0,empty=n),
                        after=dict(wins=win,team=win,empty=n-win)),flips=[win,0],
                        reversals={'before→after':study.turn_report(table)})
        checks = [check(10,2),check(20,0)]
        result = study.paired_summary(checks)
        self.assertEqual(result['deltaPP'],dict(personal=10,team=10,empty=-10))
        self.assertEqual(result['gained'],2)
        self.assertEqual(result['personalShopInterval'],[0,20])
        checks[0]['reversals']['before→after']['gained'].pop('hp/reference')
        with self.assertRaisesRegex(ValueError,'Incomplete reversal'):
            study.paired_summary(checks)

    def test_traffic_comparison_keeps_the_shared_tier_and_only_legal_dependencies(self):
        shared = script('study-advisor-traffic').common_purchases
        offers = {1:dict(group=1),2:dict(group=1),3:dict(group=3,via=4),
                  4:dict(group=4),5:dict(group=5,via=3),6:dict(group=6)}
        career = dict(skills={'1':dict(order=2),'2':dict(order=1)})
        a,b = [1,3,4,5,6],[2,3,5,6]
        for x,y in ((a,b),(b,a)):
            self.assertEqual(shared(x,y,offers,dict(owned=[]),career),[2,6])
            self.assertEqual(shared(x,y,offers,dict(owned=[4]),career),[2,3,5,6])

    def test_release_ledger_seals_each_export_and_matches_search(self):
        import json
        import advisor_solo_rank as rank
        r = json.loads((ROOT/'docs/advisor-solo.json').read_bytes())
        self.assertEqual(r['search'],rank.VERSION)
        self.assertEqual(r['models'],{p:self.retrain.digest(ROOT/'desktop'/p) for p in self.retrain.EXPORTS})
        self.assertEqual(set(r['panels']),set(self.retrain.PANELS))
        self.assertFalse(set(map(int,r['corpora'])).intersection(r['withheld']))

    def test_every_table_affects_search_version(self):
        import advisor_solo_rank as rank
        exports = set(self.retrain.EXPORTS)
        self.assertEqual(exports,{key+'.py' for key in self.artifacts.HEADS}|{'advisor_solo_rank.py'})
        raw = (ROOT/'desktop/advisor_solo_rank.py').read_bytes().replace(b'\r\n',b'\n')
        body,marker,tail = raw.rpartition(b'\nVERSION = ')
        self.assertTrue(marker)
        self.assertEqual(tail,f'{rank.VERSION!r}\n'.encode())
        self.assertEqual(self.artifacts.version(body),rank.VERSION)
        for name,fields in self.artifacts.HEADS.items():
            with self.subTest(name=name):
                self.artifacts.tables(ROOT/'desktop'/(name+'.py'),fields)

    def test_candidate_scoped_even_if_trial_fails(self):
        import advisor_solo_search as search
        import advisor_solo_rank as rank
        import advisor_solo_field_model as fields
        import advisor_solo_endurance_model as health
        original = (rank.VERSION,search.VERSION,rank.BLOCKS,fields.FIELD,health.ENDURANCE)
        with tempfile.TemporaryDirectory() as folder:
            dest = Path(folder)
            for name,keys in self.artifacts.HEADS.items():
                (dest/(name+'.py')).write_text(''.join(f'{k} = {{}}\n' for k in sorted(keys)),encoding='utf8')
            content = b'BLOCKS = {}\nRELIABLE = {}\nUPSIDE = {}\nSHAPE = {}\nTACTICS = {}\n'
            version = self.artifacts.version(content,dest)
            full = content+f'\nVERSION = {version!r}\n'.encode()
            (dest/'advisor_solo_rank.py').write_bytes(full.replace(b'\n',b'\r\n'))
            with self.assertRaisesRegex(RuntimeError,'test abort'):
                with self.artifacts.candidate(dest) as key:
                    self.assertEqual((key,rank.VERSION,search.VERSION),(version,version,version))
                    self.assertEqual((rank.BLOCKS,fields.FIELD,health.ENDURANCE),({},{},{}))
                    raise RuntimeError('test abort')
            self.assertEqual((rank.VERSION,search.VERSION),original[:2])
            for a,b in zip((rank.BLOCKS,fields.FIELD,health.ENDURANCE),original[2:]):
                self.assertIs(a,b)
            (dest/'advisor_solo_field_model.py').write_bytes(b'FIELD = {"x":0}\nERROR = {}\n')
            with self.assertRaisesRegex(ValueError,'fingerprint'):
                with self.artifacts.candidate(dest):
                    self.fail('Accepted changed field model without a new version')

    def test_panel_seals_ignore_validation_and_normalize_line_endings(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            with self.assertRaisesRegex(ValueError,'Missing training input'):
                self.retrain.panel_seals(path)
            for panel in self.retrain.PANELS:
                (path/panel).mkdir()
                (path/panel/'sample.json').write_bytes(b'[1]\r\n')
            initial = self.retrain.panel_seals(path)
            self.assertEqual(initial['fields']['files'],1)
            (path/'fields/sample.json').write_bytes(b'[1]\n')
            (path/'validation-fields').mkdir()
            (path/'validation-fields/sample.json').write_bytes(b'[2]')
            self.assertEqual(self.retrain.panel_seals(path),initial)
            (path/'fields/sample.json').write_bytes(b'[2]\n')
            self.assertNotEqual(self.retrain.panel_seals(path),initial)

    def test_field_shift_scoring_uses_only_solo_times_for_selection(self):
        import numpy as np
        study = script('sample-solo-competition')
        rows = [dict(metrics=dict(zip(('mean','fast','slow'),values)))
                for values in [(97,96,100),(99,94,102),(98,97,99)]]
        roll,doc = dict(rows=rows),dict(keep=[1,2,0])
        outcomes = np.arange(3*3*9).reshape(3,3,9)
        picks,scores = study.selections(roll,doc,outcomes)
        self.assertEqual(picks.tolist(),[2,0,1])
        self.assertEqual(scores.shape,(3,3,3))
        self.assertEqual(scores[0,0].tolist(),[18,19,22])
        self.assertEqual(scores[2,1].tolist(),[54,55,58])
        self.assertEqual(study.selections(roll,doc,-outcomes)[0].tolist(),picks.tolist())
        rows[1]['metrics']['fast'] = 102
        with self.assertRaises(ValueError):
            study.selections(roll,doc,outcomes)

    def test_worker_pair_requires_the_frozen_game_rules(self):
        from types import SimpleNamespace
        compatible = script('validate-solo-search').compatible
        original = SimpleNamespace(course_data={'1':{'distance':1600}},skill_data={'1':'a'})
        worker = SimpleNamespace(course_data={'1':{'distance':1600},'2':{'distance':2200}},
                                 skill_data={'1':'a','2':'b'})
        compatible(original,worker)
        for key,data in [('course_data',{}),('course_data',{'1':{'distance':2000}}),
                         ('skill_data',{}),('skill_data',{'1':'z'})]:
            with self.subTest(key=key),self.assertRaises(ValueError):
                compatible(original,SimpleNamespace(**{**vars(worker),key:data}))

    def test_replay_replaces_only_the_optimizer_that_ran(self):
        from copy import deepcopy
        from csv import DictReader
        report = script('report-solo-validation')
        with (ROOT/'docs/advisor-solo-validation.csv').open(encoding='utf8',newline='') as stream:
            row = next(DictReader(stream))
        k = int(row['case'])
        raw = dict(case=k,course=dict(courseId=int(row['course'])),draws=int(row['draws']),
                   trials=40000,seed=5003271+k,rematch=6220102+k,picks={},wins={})
        for arm in report.ARMS:
            raw['picks'][arm] = list(map(int,row[arm+'Pick'].split()))
            wins,team,empty = (int(row[arm+i]) for i in report.METRICS)
            raw['wins'][arm] = [wins,team,0,empty,0]
        raw['picks']['candidate'] = [201101]
        raw['wins']['candidate'] = [77,115,0,33,0]
        before = deepcopy(row)
        for mode,field in [('custom','current'),('event','tuned')]:
            result = report.promoted(row,dict(raw,comparison=mode),mode)
            self.assertEqual(result[field+'Pick'],'201101')
            self.assertEqual([result[field+i] for i in report.METRICS],[77,115,33])
            for key,value in row.items():
                if key!='races' and not key.startswith(field):
                    self.assertEqual(result[key],value)
            if mode=='event':
                self.assertEqual(result['races'],row['races'])
        self.assertEqual(row,before)
        for bad in [raw,dict(raw,comparison='event',trials=39999),
                    dict(raw,comparison='event',rematch=0)]:
            with self.assertRaises(ValueError):
                report.promoted(row,bad,'event')
        raw['wins']['tuned'][0] += 1
        with self.assertRaises(ValueError):
            report.promoted(row,raw)

    def test_reject_computed_or_duplicate_exports(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'model.py'
            for expression in ('A = dict()','A = 0\nA = 1','import os','A = [v for v in []]','A = B = 0'):
                path.write_text(expression,encoding='utf8')
                with self.subTest(expression=expression),self.assertRaises(ValueError):
                    self.artifacts.literals(path)
