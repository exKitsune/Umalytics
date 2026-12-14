"""Offline archive guards should also run in CI without the model-fitting dependencies."""
import importlib.util
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location('training',ROOT/'scripts/retrain-advisor.py')
training = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(training)


class TrainingTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.plan = training.read(training.PLAN)

    def test_public_field_must_match_event_course_and_original_teams(self):
        teams = list(range(72))
        course = dict(courseId=10504)
        meta = dict(event='cm23',snapshot='cm23-2026-12-13',roles=True,courseId=10504,
                    sample=72,available=72,count=72,source='source',digest=training.fingerprint(teams))
        training.check_field(dict(meta=meta,teams=teams),23,course)
        for bad in (dict(courseId=10611),dict(snapshot='cm24-2027-01-11'),
                    dict(event='cm24'),dict(local=True),dict(available=73),dict(roles=False),
                    dict(count=71),dict(digest='changed')):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                training.check_field(dict(meta={**meta,**bad},teams=teams),23,course)

    def test_resume_does_not_replace_existing_inputs(self):
        training.record(self.root,'data',{3:[1,2]})
        training.record(self.root,'data',{3:[1,2]})
        with self.assertRaises(ValueError):
            training.record(self.root,'data',{3:[1,3]})
        target = self.root/'fields'/'fixed.json'
        training.pin(target,self.root/'data.json')
        training.pin(target,target)
        training.record(self.root,'other',[0])
        with self.assertRaises(ValueError):
            training.pin(target,self.root/'other.json')
        self.assertEqual(training.read(target),{'3':[1,2]})

    def test_paired_corpus_and_ledger_digest(self):
        plan = self.root/'plan.json'
        training.sample.write(plan,dict(acesPerEvent=1))
        with patch.object(training,'PLAN',plan):
            for name in training.event_files(23,1):
                training.sample.write(self.root/name,dict(case=5301,event=23,course={},samples=[{}]*5,
                                      draws=208 if name.startswith('probes') else 144))
            digest = training.seal(self.root,23,1)
            training.sample.write(self.root/'cm23.json',dict(event=23,aces=1,course={},sha256=digest))
            training.verify_event(self.root,23,digest)
            with self.assertRaisesRegex(ValueError,'digest'):
                training.verify_event(self.root,23,'wrong')
            (self.root/'measures/5301.json').write_bytes(b'{}')
            with self.assertRaisesRegex(ValueError,'digest'):
                training.verify_event(self.root,23,digest)

    def test_protected_events_and_stale_weights_rejected_before_fit(self):
        args = SimpleNamespace(root=self.root,command='fit',event=16)
        with self.assertRaisesRegex(ValueError,'withheld'):
            training.measure(args,self.plan)
        with self.assertRaisesRegex(ValueError,'weights'):
            training.stage(args,dict(self.plan,model='stale'))
        with self.assertRaisesRegex(ValueError,'newer'):
            training.stage(args,self.plan)
        with self.assertRaisesRegex(ValueError,'Held-out'):
            training.stage(SimpleNamespace(root=self.root,command='verify'),
                           dict(self.plan,corpora={**self.plan['corpora'],'16':'ignored'}))
