"""`task_outputs` and `task_output_save` (research/tasks.md "Outputs"), with a fake save-panel bridge."""
import csv
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app/backend'))
sys.path.insert(0, str(ROOT / 'tests'))

import service
import outputs_api
from agent_fakes import FakeAudit, FakeRuntime


class FakeBridge:
    def __init__(self, answer=True):
        self.answer = answer
        self.calls = []

    def deliver(self, message):
        pass

    def save_panel(self, path, suggested_name):
        self.calls.append((path, suggested_name))
        return self.answer


class OutputsTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(os.path.realpath(tmp.name))
        self.app = service.Application(self.root / 'data', audit_api=FakeAudit(),
                                       runtime_factory=lambda task_id: FakeRuntime(), interrupt_grace_s=0.2)
        self.addCleanup(self.app.scheduler.shutdown, 5)
        self.app.bridge = FakeBridge()
        with self.app.lock:
            self.app.state['research']['tasks']['r1'] = {
                'id': 'r1', 'title': 'Related work: Attention!', 'mode': 'agent', 'kind': 'research', 'draft': '',
                'token_budget': 1000, 'thread': [], 'pending': None, 'run_id': None, 'run_ids': [], 'error': '',
                'error_status': None, 'role': 'orchestrator', 'provider': 'claude', 'model': None,
                'scope': dict(self.app.scope.research_default(token_budget=1000), task_id='r1'), 'scope_approval': None,
                'agent': {'project_id': None, 'state': 'idle', 'detail': '', 'reason': None, 'turns': 1,
                          'active_s': 0.0, 'workspaces': {}}}
        scope = self.app.handle('scope_get', {'task_id': 'r1'})
        self.app.handle('scope_approve', {'task_id': 'r1', 'scope_version': scope['scope']['version'],
                                          'scope_digest': scope['scope_digest']})
        self.folder = self.root / 'data' / 'tasks' / 'r1' / 'outputs'

    def write(self, name, text):
        self.folder.mkdir(parents=True, exist_ok=True)
        (self.folder / name).write_text(text)

    def test_methods_are_registered(self):
        self.assertIn('task_outputs', self.app.extensions)
        self.assertIn('task_output_save', self.app.extensions)
        self.assertIn('task_output_read', self.app.extensions)

    def legacy_corpus(self):
        path = self.folder.parent / 'corpus.json'
        path.parent.mkdir(parents=True, exist_ok=True)
        papers = [{'title': 'A paper with no identifier', 'year': 2015},
                  {'title': 'An unrelated paper', 'doi': '10.5555/skip'},
                  {'title': 'Reference study', 'doi': '10.5555/keep'}]
        path.write_text(json.dumps({'v': 1, 'papers': [{'paper': paper, 'found': [], 'check': None}
                                                      for paper in papers], 'unverified': []}))
        return path

    def test_compare_exact_corpus_selection_without_a_report_or_check(self):
        path = self.legacy_corpus()
        original = path.read_bytes()
        entries = self.app.handle('task_corpus', {'task_id': 'r1'})['papers']
        self.assertTrue(all(e.get('selection_id') for e in entries), 'Every retrieved paper must be selectable.')
        selected = [entries[2]['selection_id'], entries[0]['selection_id']]
        self.assertEqual(path.read_bytes(), original)
        self.assertEqual(entries, self.app.handle('task_corpus', {'task_id': 'r1'})['papers'])
        params = {'task_id': 'r1', 'columns': [{'name': 'Design', 'instruction': 'Study design.'}],
                  'rows': 'selected', 'paper_ids': selected}
        table = self.app.handle('table_start', params)['table']
        self.assertEqual([r['paper']['title'] for r in table['rows']], ['Reference study', 'A paper with no identifier'])
        self.app.handle('table_resolve', {'task_id': 'r1', 'row': 'r1', 'column': 'design', 'value': 'Survey'})
        saved = (path.parent / 'evidence.json').read_bytes()
        for bad in ([], selected * 2, [selected[0], 'gone'], [7], [entries[0]['paper']], selected * 26, None):
            with self.subTest(paper_ids=bad), self.assertRaises(ValueError):
                self.app.handle('table_start', dict(params, paper_ids=bad))
        with self.assertRaises(ValueError):
            self.app.handle('table_start', dict(params, rows='checked'))
        self.assertEqual((path.parent / 'evidence.json').read_bytes(), saved)

    def test_comparison_waits_for_paused_root_or_member(self):
        path = self.legacy_corpus()
        entries = self.app.handle('task_corpus', {'task_id': 'r1'})['papers']
        self.assertIn('selection_id', entries[0])
        args = {'task_id': 'r1', 'rows': 'selected', 'paper_ids': [e['selection_id'] for e in entries[:2]],
                'columns': [{'name': 'Finding', 'instruction': 'Main finding.'}]}
        self.app.handle('table_start', args)
        prior = (path.parent / 'evidence.json').read_bytes()
        tasks = self.app.state['research']['tasks']
        root = tasks['r1']
        root['agent']['state'] = 'paused_team'
        with self.assertRaisesRegex(ValueError, 'Wait'):
            self.app.handle('table_start', dict(args, paper_ids=args['paper_ids'][:1]))
        root['agent']['state'] = 'idle'
        tasks['child'] = dict(root, id='child', parent_task_id='r1', agent=dict(root['agent'], state='paused_ask'))
        with self.assertRaisesRegex(ValueError, 'Wait'):
            self.app.handle('table_start', dict(args, paper_ids=args['paper_ids'][:1]))
        self.assertEqual((path.parent / 'evidence.json').read_bytes(), prior)

    def test_comparison_preserves_existing_decisions_when_scope_was_edited(self):
        path = self.legacy_corpus()
        entries = self.app.handle('task_corpus', {'task_id': 'r1'})['papers']
        args = {'task_id': 'r1', 'rows': 'selected', 'paper_ids': [e['selection_id'] for e in entries[:2]],
                'columns': [{'name': 'Design', 'instruction': 'Study design.'}]}
        self.app.handle('table_start', args)
        self.app.handle('table_resolve', {'task_id': 'r1', 'row': 'r1', 'column': 'design', 'value': 'Survey'})
        prior = (path.parent / 'evidence.json').read_bytes()
        doc = self.app.handle('scope_get', {'task_id': 'r1'})['scope']
        doc['limits']['time_limit_s'] = 120
        self.app.handle('scope_update', {'task_id': 'r1', 'base_version': doc['version'], 'scope': doc})
        with self.assertRaisesRegex(ValueError, 'scope'):
            self.app.handle('table_start', dict(args, paper_ids=args['paper_ids'][1:]))
        self.assertEqual((path.parent / 'evidence.json').read_bytes(), prior)

    def test_selected_title_only_paper_carries_its_checker_retraction_into_the_csv(self):
        path = self.legacy_corpus()
        corpus = json.loads(path.read_text())
        entry = corpus['papers'][0]
        entry['paper'].pop('year')
        entry['check'] = {'status': 'retracted'}
        path.write_text(json.dumps(corpus))
        params = {'task_id': 'r1'}
        paper = self.app.handle('task_corpus', params)['papers'][0]
        self.app.handle('table_start', dict(params, rows='selected', paper_ids=[paper['selection_id']],
                                            columns=[{'name': 'Setting', 'instruction': 'Setting of the study.'}]))
        self.app.handle('table_export', params)
        output = self.app.handle('task_output_read', dict(params, name='evidence.csv'))
        [row] = csv.DictReader(io.StringIO(output['text']))
        self.assertEqual(row['Retraction status'], 'retracted')
        self.assertEqual(row['Paper ID'], '')

    def test_lists_known_outputs_only(self):
        self.assertEqual(self.app.handle('task_outputs', {'task_id': 'r1'}), {'outputs': []})
        self.write('report.md', '# Report')
        self.write('references.bib', '@misc{a}')
        self.write('notes.txt', 'other')
        outputs = self.app.handle('task_outputs', {'task_id': 'r1'})['outputs']
        self.assertEqual([(o['name'], o['kind'], o['bytes']) for o in outputs],
                         [('report.md', 'report', 8), ('references.bib', 'bibtex', 8)])
        self.assertTrue(outputs[0]['updated_at'].endswith('Z'))
        with self.assertRaisesRegex(ValueError, 'Unknown task'):
            self.app.handle('task_outputs', {'task_id': 'nope'})

    def test_save_goes_through_the_save_panel(self):
        self.write('references.bib', '@misc{a}')
        self.assertEqual(self.app.handle('task_output_save', {'task_id': 'r1', 'name': 'references.bib'}), {'saved': True})
        self.assertEqual(self.app.bridge.calls, [(str(self.folder / 'references.bib'), 'related-work-attention.bib')])
        self.app.bridge.answer = {'ok': False, 'error': 'cancelled'}
        self.assertEqual(self.app.handle('task_output_save', {'task_id': 'r1', 'name': 'references.bib'}), {'saved': False})

    def test_save_refuses_unknown_missing_and_linked_files(self):
        for name in ('../state.json', 'notes.txt', None):
            with self.assertRaisesRegex(ValueError, 'Unknown output'):
                self.app.handle('task_output_save', {'task_id': 'r1', 'name': name})
        with self.assertRaisesRegex(ValueError, 'does not exist'):
            self.app.handle('task_output_save', {'task_id': 'r1', 'name': 'report.md'})
        outside = self.root / 'outside.md'
        outside.write_text('private')
        self.folder.mkdir(parents=True)
        os.symlink(str(outside), str(self.folder / 'report.md'))
        with self.assertRaises(ValueError):
            self.app.handle('task_output_save', {'task_id': 'r1', 'name': 'report.md'})
        self.assertEqual(self.app.bridge.calls, [])

    def test_read_returns_text_capped_at_one_mebibyte(self):
        self.write('report.md', '# Report\n\nDeep learning.')
        self.assertEqual(self.app.handle('task_output_read', {'task_id': 'r1', 'name': 'report.md'}),
                         {'name': 'report.md', 'kind': 'report', 'text': '# Report\n\nDeep learning.', 'truncated': False})
        self.write('references.bib', 'x' * (outputs_api.MAX_READ_BYTES + 10))
        read = self.app.handle('task_output_read', {'task_id': 'r1', 'name': 'references.bib'})
        self.assertEqual((read['kind'], len(read['text']), read['truncated']), ('bibtex', outputs_api.MAX_READ_BYTES, True))
        for name in ('../state.json', 'notes.txt'):
            with self.assertRaisesRegex(ValueError, 'Unknown output'):
                self.app.handle('task_output_read', {'task_id': 'r1', 'name': name})
        (self.folder / 'report.md').unlink()
        outside = self.root / 'outside.md'
        outside.write_text('private')
        os.symlink(str(outside), str(self.folder / 'report.md'))
        with self.assertRaises(ValueError):
            self.app.handle('task_output_read', {'task_id': 'r1', 'name': 'report.md'})

    def test_save_without_the_app_window(self):
        self.write('report.md', 'x')
        self.app.bridge = None
        with self.assertRaisesRegex(ValueError, 'app window'):
            self.app.handle('task_output_save', {'task_id': 'r1', 'name': 'report.md'})

    def test_suggested_names(self):
        self.assertEqual(outputs_api.suggested_name('', 'report.md'), 'research.md')
        self.assertEqual(outputs_api.suggested_name('Über ../../etc', 'references.bib'), 'ber-etc.bib')


if __name__ == '__main__':
    unittest.main()
