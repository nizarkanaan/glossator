"""Researcher interpretations stay attached to an imported attempt and its frozen plan."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import tempfile
import threading
import unittest
import uuid

from test_experiment_plans import FIELDS
from agent_fakes import FakeAudit, FakeRuntime
import service


class ResultComparisonTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.data = Path(temp.name) / 'app'
        self.open_app()
        task = self.app.handle('agent_create', {'title': 'Search on held-out questions',
                               'scope': self.app.scope.research_default()})['task_id']
        self.folder = self.app.events.root / task
        brief_id = 'a' * 32
        self.target = {'task_id': task, 'brief_id': brief_id, 'version': 1, 'run_id': uuid.uuid4().hex}
        self.brief = self.folder / 'idea-briefs' / (brief_id + '.json')
        self.brief.parent.mkdir(parents=True)
        self.brief.write_text(json.dumps({'id': brief_id, 'notes': 'Compare search tools.',
                                          'decision': 'advance', 'revision': 1}))
        frozen = self.call('experiment_plan_save', fields=FIELDS, freeze=True, revision=0, brief_revision=1)
        version = frozen['plan']['versions'][0]
        self.protocol = {key: version[key] for key in ('fields', 'idea', 'created_at', 'brief_revision')}
        self.protocol.update(task_id=task, brief_id=brief_id, version=1)
        self.run = {'id': self.target['run_id'], 'status': 'completed', 'summary': 'No observed difference.',
                    'data': '20 held-out queries', 'code': 'pilot v1', 'settings': 'paired',
                    'outputs': ['outcomes.csv#delta'], 'measurements': [
                        {'name': 'Paired difference', 'value': 0, 'unit': 'points', 'output': 'outcomes.csv#delta'}]}
        self.stored = self.import_run(self.run)

    def open_app(self):
        self.app = service.Application(self.data, audit_api=FakeAudit(), runtime_factory=lambda _: FakeRuntime())
        self.addCleanup(self.app.scheduler.shutdown, 2)

    def call(self, method, **changes):
        return self.app.handle(method, dict(self.target, **changes))

    def import_run(self, run):
        packet = {'schema': 'glossator.experiment-run.v1', 'protocol': self.protocol, 'run': run}
        return self.call('experiment_run_import', record_json=json.dumps(packet))['run']

    def save(self, **changes):
        fields = dict(revision=0, assessment='not_supported', decision='narrow',
                      reason='The predicted gain was absent.', uncertainty='Small sample.', deviations='')
        return self.call('experiment_result_save', **dict(fields, **changes))

    def test_reopen_preserves_the_frozen_prediction_output_reference_and_earlier_reason(self):
        old_files = {p: p.read_bytes() for p in self.folder.rglob('*.json')}
        initial = self.call('experiment_result_get')
        self.assertEqual(initial, {'protocol': self.protocol, 'run': self.stored, 'reviews': []})
        first = self.save()['reviews'][0]
        self.assertEqual(first['revision'], 1)
        self.assertEqual(first['assessment'], 'not_supported')
        self.assertEqual(first['reason'], 'The predicted gain was absent.')
        self.assertEqual(first['uncertainty'], 'Small sample.')
        self.assertEqual(first['decision'], 'narrow')
        self.assertTrue(first['created_at'])
        self.call('experiment_plan_save', fields=dict(FIELDS, prediction='A different prediction.'),
                  freeze=True, revision=1, brief_revision=1)
        plan_file = self.folder / 'experiment-plans' / self.brief.name
        old_files[plan_file] = plan_file.read_bytes()
        updated = self.save(revision=1, assessment='inconclusive', decision='repeat',
                            reason='Repeat with separated assignments.', deviations='Reader order was imbalanced.')
        self.open_app()
        self.assertEqual(self.call('experiment_result_get'), updated)
        self.assertEqual(updated['protocol'], self.protocol)
        self.assertEqual(updated['run'], self.stored)
        self.assertEqual(updated['reviews'][0], first)
        self.assertEqual([x['revision'] for x in updated['reviews']], [1, 2])
        self.assertEqual(updated['reviews'][1]['deviations'], 'Reader order was imbalanced.')
        self.assertEqual(self.call('experiment_run_list')['runs'], [self.stored])
        for path, raw in old_files.items():
            self.assertEqual(path.read_bytes(), raw, path)

    def test_failed_attempt_with_no_measurements_can_have_its_own_decision(self):
        failed = dict(self.run, id=uuid.uuid4().hex, status='failed', summary='Corpus unavailable.',
                      outputs=['attempt.log'], measurements=[])
        self.import_run(failed)
        result = self.save(run_id=failed['id'], assessment='inconclusive', decision='stop',
                           reason='Recover missing data before proceeding.')
        self.assertEqual(result['run']['measurements'], [])
        self.assertEqual(result['run']['outputs'], ['attempt.log'])
        self.assertEqual(result['reviews'][0]['decision'], 'stop')
        self.assertEqual(self.call('experiment_result_get')['reviews'], [])

    def test_only_an_imported_run_of_the_selected_version_can_be_reviewed(self):
        self.call('experiment_plan_save', fields=FIELDS, freeze=True, revision=1, brief_revision=1)
        for params in ({'version': 2}, {'run_id': uuid.uuid4().hex}, {'run_id': '../another-run'},
                       {'run_id': None}, {'brief_id': 'b' * 32}, {'task_id': 'missing-task'}):
            with self.subTest(params=params):
                with self.assertRaises(ValueError):
                    self.save(**params)
                with self.assertRaises(ValueError):
                    self.call('experiment_result_get', **params)
        self.assertEqual(self.call('experiment_result_get')['reviews'], [])

    def test_reject_incomplete_or_invalid_researcher_input_without_creating_a_review(self):
        for changes in ({'reason': ' \n'}, {'assessment': 'automatic'}, {'decision': 'publish'},
                        {'uncertainty': 4}, {'deviations': 'a' * 4001}, {'reason': '\ud800'}, {'revision': False}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.save(**changes)
        self.assertEqual(self.call('experiment_result_get')['reviews'], [])

    def test_simultaneous_edits_and_replayed_requests_cannot_duplicate_a_decision(self):
        start = threading.Barrier(2)
        def submit(reason):
            start.wait(timeout=5)
            try:
                return self.save(reason=reason)['reviews'][0]
            except ValueError:
                return None
        with ThreadPoolExecutor(max_workers=2) as workers:
            winners = [r for r in workers.map(submit, ['Judgment A', 'Judgment B']) if r]
        self.assertEqual(len(winners), 1)
        with self.assertRaises(ValueError):
            self.save(reason=winners[0]['reason'])
        self.assertEqual(self.call('experiment_result_get')['reviews'], winners)

    def test_unreadable_history_cannot_be_overwritten_or_followed_outside_the_task(self):
        self.save()
        record_dir = self.folder / 'experiment-runs' / self.target['brief_id'] / '1' / 'reviews'
        path = record_dir / (self.target['run_id'] + '.json')
        path.write_text('{"v":1,"reviews":[{}]}')
        with self.assertRaises(ValueError):
            self.save(revision=1)
        self.assertEqual(path.read_text(), '{"v":1,"reviews":[{}]}')
        path.unlink()
        outside = self.data.parent / 'external'
        outside.write_text('keep')
        path.symlink_to(outside)
        with self.assertRaises(ValueError):
            self.call('experiment_result_get')
        with self.assertRaises(ValueError):
            self.save()
        self.assertEqual(outside.read_text(), 'keep')
