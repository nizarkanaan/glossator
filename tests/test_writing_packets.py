"""One saved interpretation can travel with the sources of its literature and numerical claims."""
import base64
import hashlib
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
        self.archive_bytes = path.read_bytes()
        with zipfile.ZipFile(path) as archive:
            self.raw_files = {n: archive.read(n) for n in archive.namelist()}
            self.files = {n: data.decode('utf-8') for n, data in self.raw_files.items()
                          if n == 'figures/info.json' or not n.startswith(('figures/', 'tables/'))}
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
        self.assertEqual(set(self.files), {'idea_sparse.md', 'experimental_log.md', 'evidence-map.json',
                                           'references.bib', 'citation_map.json'})
        cmap = json.loads(self.files['citation_map.json'])
        self.assertEqual(set(cmap), {'glossator1'})
        self.assertEqual(cmap['glossator1']['paper_id'], 'doi:10.1234/example')
        self.assertIn('E1', cmap['glossator1']['refs'])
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
                self.assertNotIn('citation_map.json', self.files)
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

    def test_slicing_study_packet_includes_figure_linked_to_joint_row_and_opens_for_audit(self):
        slicing_run = dict(
            self.run,
            id='3' * 12 + '4abc8123' + '9' * 12,
            summary='Only two deterministic schedulers were evaluated. 20 of 20 met joint criterion.',
            data='synthetic traffic seeds',
            code='slicing_eval.ipynb (commit abc123)',
            settings='20 seeds, deterministic scheduler A vs B',
            outputs=['summary.csv#joint'],
            measurements=[{'name': 'Joint criterion', 'value': 20, 'unit': 'seeds', 'output': 'summary.csv#joint'}],
        )
        self.import_run(slicing_run)
        self.review(run_id=slicing_run['id'], assessment='supported', decision='advance',
                    reason='Both deterministic schedulers met the joint criterion across all 20 synthetic traffic seeds.')
        png = b'\x89PNG\r\n\x1a\n' + b'slicing-figure-payload'
        caption = 'Joint criterion satisfaction across 20 synthetic traffic seeds for two deterministic schedulers.'
        self.call('experiment_exhibit_add', run_id=slicing_run['id'], name='slicing-joint.png',
                  content_b64=base64.b64encode(png).decode('ascii'), caption=caption, measurements=['M1'])

        self.assertEqual(self.call('writing_packet_export', run_id=slicing_run['id'], revision=1), {'saved': True})
        self.assertIn('figures/slicing-joint.png', self.raw_files)
        self.assertEqual(self.raw_files['figures/slicing-joint.png'], png)
        info = json.loads(self.files['figures/info.json'])
        self.assertEqual(info[0]['name'], 'slicing-joint.png')
        self.assertEqual(info[0]['caption'], caption)

        # A coauthor opening the packet outside Glossator can find the figure, reproduce the 20 of 20 count,
        # and read from the caption that the study evaluated two deterministic schedulers on synthetic traffic.
        ledger = json.loads(self.files['evidence-map.json'])
        exhibit = ledger['exhibits'][0]
        self.assertEqual(exhibit['ref'], 'F1')
        self.assertEqual(exhibit['path'], 'figures/slicing-joint.png')
        self.assertEqual(exhibit['sha256'], hashlib.sha256(png).hexdigest())
        self.assertEqual(exhibit['measurements'], ['M1'])
        self.assertEqual(exhibit['outputs'], ['summary.csv#joint'])
        self.assertIn('two deterministic schedulers', exhibit['caption'])
        self.assertIn('synthetic traffic', exhibit['caption'])
        log = self.files['experimental_log.md']
        self.assertIn('figures/slicing-joint.png', log)
        self.assertIn('M1 · Joint criterion · 20 seeds · summary.csv#joint', log)
        self.assertIn('slicing_eval.ipynb (commit abc123)', log)
        self.assertIn('20 of 20 met joint criterion', log)
        self.assertIn(caption, log)

        # The exported packet with the figure still opens cleanly in the manuscript paragraph audit.
        opened = self.app.handle('manuscript_packet_open', {
            'name': 'slicing-packet.zip',
            'archive_b64': base64.b64encode(self.archive_bytes).decode('ascii'),
        })
        self.assertEqual(opened['run_id'], slicing_run['id'])
        audited = self.app.handle('manuscript_paragraph_audit', {
            'packet_json': opened['packet_json'],
            'paragraph': 'Two deterministic schedulers met joint criterion on 20 of 20 synthetic traffic seeds.',
        })
        self.assertEqual(audited['claims'][0]['status'], 'traced')
        self.assertEqual(audited['claims'][0]['sources'][0]['locator'], 'summary.csv#joint')

    def test_multi_run_export_bundles_sibling_runs_with_namespaced_ids_and_audits(self):
        self.review(reason='Primary run supported the prediction.')
        ablation = dict(
            self.run, id='2' * 12 + '4abc8123' + '9' * 12,
            summary='Ablation run measured a smaller gain.',
            outputs=['ablation.csv#pair'],
            measurements=[dict(name='Precision gain', value=1.2, unit='%', output='ablation.csv#pair')],
        )
        failed = dict(
            self.run, id='3' * 12 + '4abc8123' + '9' * 12,
            status='failed', summary='Negative control crashed on empty cache.',
            outputs=['control.log'], measurements=[],
        )
        self.import_run(ablation)
        self.import_run(failed)
        self.review(run_id=ablation['id'], assessment='mixed', decision='narrow', reason='Ablation had smaller effect.')
        png = b'\x89PNG\r\n\x1a\n' + b'multi-run-figure'
        self.call('experiment_exhibit_add', run_id=ablation['id'], name='ablation.png',
                  content_b64=base64.b64encode(png).decode('ascii'),
                  caption='Ablation precision gain across matched queries.', measurements=['M1'])

        for bad in ([self.run['id']], [ablation['id'], ablation['id']], ['not-a-run-id'], ['4' * 12 + '4abc8123' + '9' * 12]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.call('writing_packet_export', revision=1, extra_run_ids=bad)

        self.assertEqual(
            self.call('writing_packet_export', revision=1, extra_run_ids=[ablation['id'], failed['id']]),
            {'saved': True},
        )
        self.assertIn('figures/ablation.png', self.raw_files)
        ledger = json.loads(self.files['evidence-map.json'])
        self.assertEqual([r['ref'] for r in ledger['runs']], ['R1', 'R2', 'R3'])
        self.assertEqual(ledger['runs'][1]['exhibits'][0]['ref'], 'R2.F1')
        self.assertEqual(ledger['runs'][2]['review'], None)
        self.assertIn('## Side-by-side run summary', self.files['experimental_log.md'])

        opened = self.app.handle('manuscript_packet_open', {
            'name': 'multi-run.zip',
            'archive_b64': base64.b64encode(self.archive_bytes).decode('ascii'),
        })
        self.assertEqual(opened['run_count'], 3)
        audited = self.app.handle('manuscript_paragraph_audit', {
            'packet_json': opened['packet_json'],
            'paragraph': 'Precision gain was 1.2 % [R2.M1].',
        })
        self.assertEqual(audited['claims'][0]['status'], 'traced')
        self.assertEqual(audited['claims'][0]['sources'][0]['ref'], 'R2.M1')
        self.assertIn('ablation.csv#pair', audited['claims'][0]['sources'][0]['locator'])
        self.assertIn(ablation['id'][:8], audited['claims'][0]['sources'][0]['locator'])
