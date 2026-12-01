"""A frozen protocol travels to an external workspace and its returned attempts stay in app data."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import Mock
import uuid

from test_experiment_plans import FIELDS
import service
from agent_fakes import FakeAudit, FakeRuntime


class ExperimentRunTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.data = Path(temp.name).resolve() / 'app'
        self.runtime = FakeRuntime()
        self.open_app()
        self.task = self.app.handle('agent_create', {'title': 'Reading pilot',
                                    'scope': self.app.scope.research_default()})['task_id']
        self.task_dir = self.app.events.root / self.task
        self.brief_id = '7' * 32
        self.brief = self.task_dir / 'idea-briefs' / (self.brief_id + '.json')
        self.brief.parent.mkdir(parents=True, exist_ok=True)
        self.brief.write_text(json.dumps({'id': self.brief_id, 'notes': 'Compare search on the same queries.',
                                          'revision': 2, 'question': 'Does the index help?'}))
        self.packets = []
        self.staging = []
        self.app.bridge = Mock()
        self.app.bridge.save_panel.side_effect = self.copy_packet

    def open_app(self):
        self.app = service.Application(self.data, audit_api=FakeAudit(), runtime_factory=lambda _: self.runtime)
        self.addCleanup(self.app.scheduler.shutdown, 2)

    def call(self, method, **params):
        return self.app.handle(method, dict({'task_id': self.task, 'brief_id': self.brief_id, 'version': 1}, **params))

    def freeze(self, revision=0, **changes):
        return self.call('experiment_plan_save', brief_revision=2, revision=revision, freeze=True,
                         fields=dict(FIELDS, **changes))['plan']['versions'][-1]

    def copy_packet(self, source, name):
        self.assertTrue(name.endswith('.json'))
        path = Path(source)
        self.assertIn(self.data, path.parents)
        self.staging.append(path)
        self.packets.append(json.loads(path.read_text(encoding='utf-8')))
        return {'ok': True}

    def export(self, **params):
        self.assertEqual(self.call('experiment_run_export', **params), {'saved': True})
        return self.packets[-1]

    def complete(self, packet):
        packet['run'].update(status='completed', summary='No difference on the retained queries.',
                             data='held-out-set v1', code='pilot.ipynb at 1abc', settings='seed 42',
                             outputs=['results/paired.csv'], measurements=[
                                 {'name': 'paired difference', 'value': 0, 'unit': '%', 'output': 'results/paired.csv'}])
        return packet

    def submit(self, packet, **params):
        return self.call('experiment_run_import', record_json=json.dumps(packet, ensure_ascii=False), **params)

    def test_packet_and_two_attempts_survive_relaunch_and_later_versions(self):
        first = self.freeze()
        frozen = self.task_dir / 'experiment-plans' / (self.brief_id + '.json')
        originals = {self.brief: self.brief.read_bytes()}
        for name in ['outputs/report.md', 'outputs/references.bib', 'evidence.json']:
            path = self.task_dir / name
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(b'existing research')
            originals[path] = path.read_bytes()
        completed = self.export()
        self.assertEqual(completed['schema'], 'glossator.experiment-run.v1')
        self.assertEqual(completed['protocol'], {'task_id': self.task, 'brief_id': self.brief_id, 'version': 1,
                         'created_at': first['created_at'], 'brief_revision': 2, 'idea': first['idea'], 'fields': FIELDS})
        self.assertEqual(completed['run']['status'], 'planned')
        self.assertEqual(completed['run']['measurements'], [])
        self.assertEqual(uuid.UUID(completed['run']['id']).version, 4)
        self.assertFalse(self.staging[-1].exists())
        failure = self.export()
        self.assertNotEqual(completed['run']['id'], failure['run']['id'])
        self.freeze(1, baseline='Another search tool')
        originals[frozen] = frozen.read_bytes()
        self.complete(completed)
        done = self.submit(completed)
        self.assertFalse(done['duplicate'])
        self.assertEqual(done['run']['measurements'], completed['run']['measurements'])
        self.assertTrue(done['run']['imported_at'])
        failure['run'].update(status='failed', summary='Missing held-out data.', outputs=['logs/error.txt'])
        failed = self.submit(failure)
        self.assertFalse(failed['duplicate'])
        self.app.scheduler.shutdown(2)
        self.open_app()
        self.assertEqual(self.submit(failure), {'run': failed['run'], 'duplicate': True})
        self.assertCountEqual(self.call('experiment_run_list')['runs'], [done['run'], failed['run']])
        self.assertEqual(self.call('experiment_run_list', version=2)['runs'], [])
        self.assertEqual({p: p.read_bytes() for p in originals}, originals)
        self.assertEqual(self.runtime.turns, [])

    def test_import_rejects_changed_origin_wrong_version_and_non_frozen_targets(self):
        with self.assertRaisesRegex(ValueError, 'frozen'):
            self.export()
        self.freeze()
        packet = self.complete(self.export())
        self.freeze(1)
        for changes in ({'idea': 'changed'}, {'fields': dict(FIELDS, prediction='changed')},
                        {'brief_revision': 2.0}, {'version': True}, {'task_id': 'other'},
                        {'brief_id': '9' * 32}, {'created_at': 'earlier'}, {'extra': 'ignored?'}):
            changed = dict(packet, protocol=dict(packet['protocol'], **changes))
            with self.subTest(changes=changes), self.assertRaisesRegex(ValueError, 'protocol'):
                self.submit(changed)
        for version in (2, True, '1', -1, 8):
            with self.subTest(version=version), self.assertRaises(ValueError):
                self.submit(packet, version=version)
        self.assertEqual(self.call('experiment_run_list')['runs'], [])

    def test_reimport_is_idempotent_even_concurrently_and_collisions_never_change_history(self):
        self.freeze()
        packet = self.complete(self.export())
        start = threading.Barrier(2)
        def submit():
            start.wait(timeout=3)
            return self.submit(packet)
        with ThreadPoolExecutor(2) as pool:
            futures = [pool.submit(submit) for _ in range(2)]
            results = [f.result(timeout=6) for f in futures]
        self.assertCountEqual([r['duplicate'] for r in results], [False, True])
        saved = results[0]['run']
        packet['run']['summary'] = 'Different observations under the same ID.'
        with self.assertRaisesRegex(ValueError, 'different|already'):
            self.submit(packet)
        self.assertEqual(self.call('experiment_run_list')['runs'], [saved])

    def test_rejects_ambiguous_oversize_and_untraceable_observations_without_partial_saves(self):
        self.freeze()
        packet = self.complete(self.export())
        measurement = packet['run']['measurements'][0]
        for edits in ({'id': '../other'}, {'status': 'planned'}, {'status': 'skipped'}, {'summary': ' '},
                      {'settings': {}}, {'outputs': 'file'}, {'measurements': []}, {'id': 24},
                      {'measurements': [dict(measurement, output='missing.csv')]},
                      {'measurements': [dict(measurement, value=True)]}, {'measurements': [dict(measurement, value=float('nan'))]},
                      {'measurements': [dict(measurement, unit=None)]}, {'data': chr(0xd800)}):
            with self.subTest(edits=repr(edits)[:90]), self.assertRaises(ValueError):
                self.submit(dict(packet, run=dict(packet['run'], **edits)))
        encoded = json.dumps(packet)
        for text in (encoded.replace('"status":', '"status":"failed","status":'),
                     encoded.replace('"value": 0', '"value": 1e9999'), '['*2000+']'*2000,
                     '日' * (256*1024//3 + 1), '{}', '/tmp/result.json', '{ "missing":'):
            with self.subTest(size=len(text)), self.assertRaises(ValueError):
                self.call('experiment_run_import', record_json=text)
        self.assertEqual(self.call('experiment_run_list')['runs'], [])
        self.assertFalse((self.task_dir / 'experiment-runs').exists())

    def test_exact_measurements_cross_the_native_and_browser_number_boundary(self):
        self.freeze()
        packet = self.complete(self.export())
        encoded = json.dumps(packet)
        for literal in ('9007199254740993', '-9007199254740992', '9' * 400,
                        '9007199254740993.0', '9.007199254740993e15'):
            text = encoded.replace('"value": 0', '"value": ' + literal)
            with self.subTest(literal=literal[:23]), self.assertRaisesRegex(ValueError, 'quote|Quote'):
                self.call('experiment_run_import', record_json=text)
        measurement = packet['run']['measurements'][0]
        packet['run']['measurements'] = [dict(measurement, value=value) for value in
                                         ('9007199254740993', 2**53-1, 6.022e23, 1.25e-36)]
        imported = self.submit(packet)['run']
        self.assertEqual(imported['measurements'], packet['run']['measurements'])

    def test_full_size_run_with_compact_numbers_reopens_and_deduplicates(self):
        self.freeze()
        packet = self.complete(self.export())
        run = packet['run']
        run['settings'] = ''
        measurement = dict(run['measurements'][0], value='REPLACE_WITH_COMPACT_NUMBER')
        run['measurements'] = [measurement] * 256

        def encode():
            return json.dumps(packet, ensure_ascii=False, separators=(',', ':')).replace(
                '"REPLACE_WITH_COMPACT_NUMBER"', '1e15')

        limit = 256 * 1024
        # Fill valid references first, then use settings for the remaining bytes.
        while limit - len(encode().encode('utf-8')) > 16000:
            run['outputs'].append('results/' + str(len(run['outputs'])) + '-' + 'x' * 1800)
        run['settings'] = 'x' * (limit - len(encode().encode('utf-8')))
        text = encode()
        self.assertEqual(len(text.encode('utf-8')), limit)
        saved = self.call('experiment_run_import', record_json=text)['run']
        self.assertGreater(len(json.dumps(saved, ensure_ascii=False, separators=(',', ':')).encode('utf-8')),
                           limit + 1024)
        self.app.scheduler.shutdown(2)
        self.open_app()
        self.assertEqual(self.call('experiment_run_list')['runs'], [saved])
        self.assertEqual(self.call('experiment_run_import', record_json=text), {'run': saved, 'duplicate': True})

    def test_save_panel_cancel_or_failure_cleans_staging_and_does_not_hold_app_lock(self):
        self.freeze()
        def cancelled(source, name):
            with ThreadPoolExecutor(1) as pool:
                def acquire():
                    if not self.app.lock.acquire(timeout=0.3):
                        return False
                    self.app.lock.release()
                    return True
                self.assertTrue(pool.submit(acquire).result())
            self.copy_packet(source, name)
            return {'ok': False, 'error': 'cancelled'}
        self.app.bridge.save_panel.side_effect = cancelled
        self.assertEqual(self.call('experiment_run_export'), {'saved': False})
        self.assertFalse(self.staging[-1].exists())
        def failed(source, name):
            self.copy_packet(source, name)
            return {'ok': False, 'error': 'failed'}
        self.app.bridge.save_panel.side_effect = failed
        with self.assertRaises(ValueError):
            self.call('experiment_run_export')
        self.assertFalse(self.staging[-1].exists())
        self.assertEqual(self.call('experiment_run_list')['runs'], [])

    def test_run_storage_links_and_task_mismatch_are_refused_without_following_paths(self):
        self.freeze()
        packet = self.complete(self.export())
        root = self.task_dir / 'experiment-runs'
        elsewhere = self.data.parent / 'outside'
        elsewhere.mkdir()
        root.symlink_to(elsewhere)
        with self.assertRaisesRegex(ValueError, 'link'):
            self.submit(packet)
        with self.assertRaisesRegex(ValueError, 'link'):
            self.call('experiment_run_list')
        self.assertEqual(list(elsewhere.iterdir()), [])
        root.unlink()
        other = self.app.handle('agent_create', {'title': 'Other', 'scope': self.app.scope.research_default()})['task_id']
        with self.assertRaises(ValueError):
            self.submit(packet, task_id=other)
        self.assertFalse(root.exists())


if __name__ == '__main__':
    unittest.main()
