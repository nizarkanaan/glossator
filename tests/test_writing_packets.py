"""One saved interpretation can travel with the sources of its literature and numerical claims."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock
import zipfile

from agent_fakes import FakeAudit, FakeRuntime
from test_experiment_plans import FIELDS
import service


class WritingPacketTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve() / 'app'
        self.app = service.Application(self.root, audit_api=FakeAudit(), runtime_factory=lambda _: FakeRuntime())
        self.addCleanup(self.app.scheduler.shutdown, 2)
        task = self.app.handle('agent_create', {'title': 'Two search tools',
                               'scope': self.app.scope.research_default()})['task_id']
        self.target = {'task_id': task, 'brief_id': 'a' * 32, 'version': 1, 'run_id': '1' * 12 + '4abc8123' + '9' * 12}
        self.folder = self.app.events.root / task
        self.corpus = self.folder / 'corpus.json'
        seed = {'selection_id': '1' * 64, 'paper': {'title': 'Shared queries', 'doi': '10.1234/example',
                'authors': ['A. Reader'], 'year': 2022, 'retracted': False},
                'check': {'status': 'verified', 'refs': ['doi:10.1234/example']}}
        other = {'selection_id': '2' * 64, 'paper': {'title': 'Private unrelated source', 'doi': '10.1234/unrelated'},
                 'check': {'status': 'verified', 'refs': ['doi:10.1234/unrelated']}}
        self.corpus.write_text(json.dumps({'v': 1, 'papers': [seed, other], 'unverified': []}))
        item = {'ref': 'E1', 'title': 'Shared queries', 'year': 2022, 'column': 'Baseline',
                'paper_id': 'doi:10.1234/example', 'corpus_id': seed['selection_id'], 'source_type': 'full-text passages',
                'retraction': 'not flagged by source', 'status': 'agree', 'resolved': None, 'sources': ['crossref'],
                'values': [{'provider': 'codex', 'value': 'identical queries', 'quote': 'Both arms used a shared query list.'}],
                'found': []}
        self.brief = self.folder / 'idea-briefs' / (self.target['brief_id'] + '.json')
        self.brief.parent.mkdir(exist_ok=True)
        self.brief.write_text(json.dumps({'id': self.target['brief_id'], 'question': 'Which tool retrieves more?',
                              'notes': 'Try both tools on paired queries.', 'revision': 2,
                              'evidence': [item, dict(item, ref='E2', column='Controls')]}))
        v = self.call('experiment_plan_save', revision=0, brief_revision=2, fields=FIELDS, freeze=True)['plan']['versions'][0]
        protocol = {k: v[k] for k in ('idea', 'fields', 'created_at', 'brief_revision')}
        self.protocol = dict(protocol, **{k: self.target[k] for k in ('task_id', 'brief_id', 'version')})
        self.run = {'id': self.target['run_id'], 'status': 'completed', 'data': 'paired', 'code': 'study.ipynb',
                    'settings': 'seed 7', 'summary': 'Matched observations.', 'outputs': ['results.csv#pair'],
                    'measurements': [{'name': 'Precision gain', 'value': 0, 'unit': 'points', 'output': 'results.csv#pair'}]}
        self.import_run(self.run)
        self.reply = {'ok': True}
        self.files = None
        self.staging = []
        self.app.bridge = Mock()
        self.app.bridge.save_panel.side_effect = self.panel

    def call(self, method, **params):
        return self.app.handle(method, dict(self.target, **params))

    def import_run(self, run):
        packet = {'schema': 'glossator.experiment-run.v1', 'protocol': self.protocol, 'run': run}
        self.call('experiment_run_import', record_json=json.dumps(packet))

    def review(self, **params):
        values = dict(assessment='mixed', decision='repeat', reason='Collect more paired queries.',
                      uncertainty='Small sample.', deviations='', revision=0)
        self.call('experiment_result_save', **dict(values, **params))

    def panel(self, source, name):
        self.assertTrue(name.endswith('.zip'))
        path = Path(source)
        self.assertEqual(path.parent, self.root)
        self.staging.append(path)
        with zipfile.ZipFile(path) as archive:
            self.files = {n: archive.read(n).decode('utf-8') for n in archive.namelist()}
        return self.reply

    def test_export_binds_frozen_idea_selected_run_latest_review_and_verified_paper(self):
        self.review(reason='Superseded draft explanation.')
        self.review(revision=1)
        sibling = dict(self.run, id='2' * 12 + '4abc8123' + '9' * 12, summary='Private sibling run.')
        self.import_run(sibling)
        brief = json.loads(self.brief.read_bytes())
        brief.update(notes='Private working idea edited later.', revision=3)
        self.brief.write_text(json.dumps(brief))
        original = {f: f.read_bytes() for f in self.folder.rglob('*') if f.is_file()}
        self.assertEqual(self.call('writing_packet_export', revision=2), {'saved': True})
        self.assertEqual(set(self.files), {'idea_sparse.md', 'experimental_log.md', 'evidence-map.json', 'references.bib'})
        self.assertIn('Both arms used a shared query list.', self.files['evidence-map.json'])
        self.assertIn('results.csv#pair', self.files['experimental_log.md'])
        self.assertIn('Collect more paired queries.', self.files['experimental_log.md'])
        self.assertIn('Try both tools on paired queries.', self.files['idea_sparse.md'])
        self.assertEqual(self.files['references.bib'].count('10.1234/example'), 1)
        body = '\n'.join(self.files.values())
        for unrelated in ('Private sibling run.', 'Private unrelated source', 'Private working idea edited later.',
                          'Superseded draft explanation.'):
            self.assertNotIn(unrelated, body)
        self.assertEqual(original, {f: f.read_bytes() for f in self.folder.rglob('*') if f.is_file()})
        self.assertFalse(self.staging[0].exists())

    def test_stale_missing_or_wrong_target_never_opens_the_save_panel(self):
        with self.assertRaisesRegex(ValueError, 'Save a review'):
            self.call('writing_packet_export', revision=1)
        self.review()
        for args in ({}, {'revision': True}, {'revision': 0}, {'revision': 2}, {'revision': 1, 'version': 2},
                     {'revision': 1, 'run_id': '2' * 12 + '4abc8123' + '9' * 12},
                     {'revision': 1, 'brief_id': 'b' * 32}, {'revision': 1, 'task_id': '../task'}):
            with self.subTest(args=args), self.assertRaises(ValueError):
                self.call('writing_packet_export', **args)
        self.assertFalse(self.staging)

    def test_bibliography_excludes_unverified_retracted_or_otherwise_unmatched_sources(self):
        self.review()
        data = json.loads(self.corpus.read_bytes())
        entry = data['papers'][0]
        for status, refs, flagged in [('unchecked', ['doi:10.1234/example'], False),
                                      ('verified', ['doi:10.1234/other'], False),
                                      ('verified', ['doi:10.1234/example'], True)]:
            with self.subTest(status=status, refs=refs, flagged=flagged):
                entry['check'].update(status=status, refs=refs)
                entry['paper']['retracted'] = flagged
                self.corpus.write_text(json.dumps(data))
                self.call('writing_packet_export', revision=1)
                self.assertNotIn('references.bib', self.files)
                self.assertIn('10.1234/example', self.files['evidence-map.json'])
                if flagged:
                    self.assertIn('retracted', self.files['evidence-map.json'])
        self.corpus.write_text('unreadable legacy corpus')
        self.call('writing_packet_export', revision=1)
        self.assertNotIn('references.bib', self.files)
        self.assertEqual(self.corpus.read_text(), 'unreadable legacy corpus')

    def test_failed_attempt_exports_without_following_its_output_reference(self):
        outside = self.root.parent / 'private.txt'
        outside.write_text('Never read or add this file.')
        failed = dict(self.run, id='2' * 12 + '4abc8123' + '9' * 12, status='failed', summary='Missing input.',
                      outputs=[str(outside)], measurements=[])
        self.import_run(failed)
        self.review(run_id=failed['id'])
        self.call('writing_packet_export', revision=1, run_id=failed['id'])
        self.assertIn('Missing input.', self.files['experimental_log.md'])
        self.assertIn(str(outside), self.files['experimental_log.md'])
        self.assertNotIn('Never read or add this file.', '\n'.join(self.files.values()))
        self.assertNotIn('Precision gain', '\n'.join(self.files.values()))

    def test_arxiv_identity_without_a_corpus_selection_id_can_recover_a_verified_entry(self):
        self.review()
        data = json.loads(self.corpus.read_bytes())
        record = data['papers'][0]
        record['paper']['arxiv_id'] = '2201.12345'
        record['check']['refs'] = ['arxiv:2201.12345']
        self.corpus.write_text(json.dumps(data))
        brief = json.loads(self.brief.read_bytes())
        for cell in brief['evidence']:
            cell.update(paper_id='arXiv:2201.12345', corpus_id=None)
        self.brief.write_text(json.dumps(brief))
        self.call('writing_packet_export', revision=1)
        self.assertEqual(self.files['references.bib'].count('2201.12345'), 1)
        self.assertNotIn('10.1234/example', self.files['references.bib'])

    def test_cancelled_or_failed_save_removes_the_staged_archive(self):
        self.review()
        self.reply = {'error': 'cancelled', 'ok': False}
        self.assertEqual(self.call('writing_packet_export', revision=1), {'saved': False})
        self.reply = {'ok': False, 'error': 'failed'}
        with self.assertRaises(ValueError):
            self.call('writing_packet_export', revision=1)
        self.assertFalse(any(path.exists() for path in self.staging))
