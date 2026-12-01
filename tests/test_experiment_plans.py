"""A researcher's versioned experiment plans, in isolated temporary app data."""
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app/backend'))

import service
from agent_fakes import FakeAudit, FakeRuntime


FIELDS = {
    'baseline': 'Compare against each reader’s usual search, with the same corpus and time.',
    'comparison': 'Pair by question. Balance order, blind judges and hold search time fixed.',
    'prediction': 'If the index helps, held-out questions should be answered more often.',
    'measurement': 'Use the paired difference in correct answers. Look for at least 5 points.',
    'stopping_rule': 'Stop after all 20 preselected questions, even if the difference is small.',
    'resources': 'Use the existing public collection, two readers and one hour each.',
}


class ExperimentPlanTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data = Path(tmp.name).resolve() / 'Glossator'
        self.runtime = FakeRuntime()
        self.open_app()
        self.task = self.app.handle('agent_create', {'title': 'Library search',
                                                     'scope': self.app.scope.research_default()})['task_id']
        self.task_dir = self.app.events.root / self.task
        self.brief_id = '1' * 32
        self.brief_file = self.task_dir / 'idea-briefs' / (self.brief_id + '.json')
        self.brief_file.parent.mkdir(parents=True, exist_ok=True)
        self.chosen = 'Compare a small curated index with usual literature search.'
        self.brief_file.write_text(json.dumps({'id': self.brief_id, 'created_at': 1,
                                              'question': 'Can researchers find a useful paper sooner?',
                                              'evidence': [{'ref': 'E1', 'paper_id': 'doi:10.5555/index'}],
                                              'suggestions': '', 'generation': 'ready', 'generation_error': '',
                                              'decision': 'advance', 'notes': self.chosen, 'revision': 3}))
        self.folder = self.task_dir / 'experiment-plans'
        self.plan_file = self.folder / (self.brief_id + '.json')

    def open_app(self):
        self.app = service.Application(self.data, audit_api=FakeAudit(), runtime_factory=lambda _: self.runtime)
        self.addCleanup(self.app.scheduler.shutdown, 2)

    def get(self, **changes):
        return self.app.handle('experiment_plan_get', dict({'task_id': self.task, 'brief_id': self.brief_id}, **changes))

    def save(self, **changes):
        params = {'task_id': self.task, 'brief_id': self.brief_id, 'brief_revision': 3, 'revision': 0,
                  'fields': FIELDS, 'freeze': False}
        return self.app.handle('experiment_plan_save', dict(params, **changes))['plan']

    def choose(self, notes):
        brief = json.loads(self.brief_file.read_text())
        brief.update(notes=notes, revision=brief['revision'] + 1)
        self.brief_file.write_text(json.dumps(brief))
        return brief['revision']

    def test_legacy_brief_opens_without_writing_or_starting_a_turn(self):
        self.assertIn('experiment_plan_get', self.app.extensions)
        before = self.brief_file.read_bytes()
        opened = self.get()
        self.assertEqual(opened['plan'], {'revision': 0, 'draft': None, 'versions': []})
        self.assertEqual(opened['suggestion']['status'], 'idle')
        self.assertFalse(self.folder.exists())
        self.assertEqual(self.brief_file.read_bytes(), before)
        self.assertEqual(self.runtime.turns, [])

    def test_partial_draft_relaunch_freeze_and_revise_without_touching_sources(self):
        self.assertIn('experiment_plan_save', self.app.extensions)
        originals = {self.brief_file: self.brief_file.read_bytes()}
        for filename in ('outputs/report.md', 'outputs/references.bib', 'outputs/evidence.csv', 'evidence.json', 'claims.json'):
            path = self.task_dir / filename
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(b'{}')
            originals[path] = path.read_bytes()
        partial = dict(FIELDS, stopping_rule='', measurement='Measure\non paired questions.')
        draft = self.save(fields=partial)
        self.assertEqual(draft['draft'], {'brief_revision': 3, 'idea': self.chosen, 'fields': partial})
        self.assertEqual(draft['versions'], [])
        with self.assertRaises(ValueError):
            self.save(fields=partial, revision=draft['revision'], freeze=True)
        self.assertEqual(self.get()['plan'], draft)
        self.app.scheduler.shutdown(2)
        self.open_app()
        self.assertEqual(self.get()['plan'], draft)
        frozen = self.save(revision=draft['revision'], freeze=True)
        first = frozen['versions'][0]
        self.assertTrue(first['created_at'])
        self.assertEqual((first['number'], first['idea'], first['fields']), (1, self.chosen, FIELDS))
        self.assertIsNone(frozen['draft'])
        revised = self.save(revision=frozen['revision'], fields=dict(FIELDS, baseline='Randomized active comparator'), freeze=True)
        self.assertEqual(revised['versions'][0], first)
        self.assertEqual(revised['versions'][1]['number'], 2)
        self.assertEqual(self.get()['plan'], revised)
        self.assertEqual({p: p.read_bytes() for p in originals}, originals)
        self.assertEqual(self.runtime.turns, [])

    def test_stale_drafts_require_explicit_rebinding_to_current_chosen_idea(self):
        draft = self.save()
        latest = self.choose('Different hypothesis about screening.')
        with self.assertRaisesRegex(ValueError, 'idea|brief'):
            self.save(revision=draft['revision'], freeze=True)
        with self.assertRaisesRegex(ValueError, 'idea'):
            self.save(revision=draft['revision'], brief_revision=latest, freeze=True)
        self.assertEqual(self.get()['plan'], draft)
        rebound = self.save(revision=draft['revision'], brief_revision=latest, rebase=True)
        self.assertEqual(rebound['draft']['idea'], 'Different hypothesis about screening.')
        self.assertEqual(rebound['draft']['brief_revision'], latest)
        with self.assertRaisesRegex(ValueError, 'plan'):
            self.save(revision=draft['revision'], brief_revision=latest, freeze=True, rebase=True)
        self.choose('  ')
        with self.assertRaisesRegex(ValueError, 'chosen idea'):
            self.save(revision=rebound['revision'], brief_revision=latest + 1, rebase=True)
        self.assertEqual(self.get()['plan'], rebound)

    def test_decision_only_change_keeps_draft_and_frozen_versions_keep_older_idea(self):
        draft = self.save()
        self.choose(self.chosen)
        frozen = self.save(revision=draft['revision'], brief_revision=4, freeze=True)
        self.assertEqual(frozen['versions'][0]['brief_revision'], 4)
        self.choose('Try index coverage as a rival explanation.')
        later = self.save(revision=frozen['revision'], brief_revision=5, freeze=True)
        self.assertEqual(later['versions'][0], frozen['versions'][0])
        self.assertEqual(later['versions'][1]['idea'], 'Try index coverage as a rival explanation.')

    def test_surrounding_whitespace_allows_freezing_exact_current_chosen_idea(self):
        draft = self.save()
        padded = '\ufeff\t' + self.chosen + '\u00a0\n'
        latest = self.choose(padded)
        frozen = self.save(revision=draft['revision'], brief_revision=latest, freeze=True)
        self.assertEqual(frozen['versions'][0]['idea'], padded)
        self.assertEqual(frozen['versions'][0]['brief_revision'], latest)

    def test_unavailable_assistant_record_keeps_manual_draft_and_versions_accessible(self):
        version = self.save(freeze=True)
        plan = self.save(revision=version['revision'])
        sidecar = self.brief_file.with_suffix('.plan-suggestion.json')
        outside = self.data.parent / 'other-suggestion'
        outside.write_text(json.dumps({'status': 'completed', 'fields': FIELDS, 'error': '', 'brief_revision': 3}))
        damaged_states = {'linked': None, 'truncated': '{', 'missing keys': '{}',
                          'missing fields': json.dumps({'status': 'completed', 'fields': None,
                                                       'error': '', 'brief_revision': 3})}
        for damaged, content in damaged_states.items():
            with self.subTest(damaged=damaged):
                if damaged == 'linked':
                    sidecar.symlink_to(outside)
                else:
                    sidecar.write_text(content)
                result = self.get()
                self.assertEqual(result['plan'], plan)
                self.assertEqual(result['suggestion']['status'], 'failed')
                self.assertIsNone(result['suggestion']['fields'])
                self.assertTrue(result['suggestion']['error'])
                if damaged == 'linked':
                    with self.assertRaisesRegex(ValueError, 'link'):
                        self.app.handle('experiment_plan_suggest', {
                            'task_id': self.task, 'brief_id': self.brief_id, 'brief_revision': 3})
                    self.assertTrue(sidecar.is_symlink())
            sidecar.unlink()
        self.assertEqual(self.runtime.turns, [])

    def test_invalid_field_or_revision_types_never_modify_a_plan(self):
        existing = self.save()
        initial = self.plan_file.read_bytes()
        for changes in ({'fields': 3}, {'fields': dict(FIELDS, extra='bad')}, {'fields': {'baseline': 'weak'}},
                        {'fields': dict(FIELDS, baseline=0)}, {'fields': dict(FIELDS, resources='x' * 3001)},
                        {'fields': dict(FIELDS, stopping_rule=' \n'), 'freeze': True},
                        {'freeze': 'yes'}, {'rebase': 1}, {'revision': True}, {'brief_revision': 3.0}):
            with self.subTest(changes=list(changes)), self.assertRaises(ValueError):
                self.save(**dict({'revision': existing['revision']}, **changes))
            self.assertEqual(self.plan_file.read_bytes(), initial)

    def test_two_freezes_of_same_revision_can_create_only_one_version(self):
        start = threading.Barrier(2)
        outcomes = []
        def freeze():
            start.wait()
            try:
                outcomes.append(self.save(freeze=True))
            except ValueError:
                outcomes.append(None)
        threads = [threading.Thread(target=freeze) for _ in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(5)
        self.assertEqual(len(outcomes), 2)
        self.assertEqual(outcomes.count(None), 1)
        self.assertEqual(len(self.get()['plan']['versions']), 1)

    def test_open_requires_owning_task_and_rejects_links_for_both_reads_and_writes(self):
        other = self.app.handle('agent_create', {'title': 'Other task', 'scope': self.app.scope.research_default()})
        for changes in ({'task_id': other['task_id']}, {'brief_id': '../escape'}, {'task_id': '../outside'}):
            with self.assertRaises(ValueError):
                self.get(**changes)
        originals = self.data.parent / 'somewhere-else'
        originals.mkdir()
        external = originals / (self.brief_id + '.json')
        external.write_text('do not change')
        self.folder.symlink_to(originals)
        for action in (self.get, self.save):
            with self.assertRaisesRegex(ValueError, 'link'):
                action()
        self.folder.unlink()
        self.folder.mkdir()
        self.plan_file.symlink_to(external)
        for action in (self.get, self.save):
            with self.assertRaisesRegex(ValueError, 'link'):
                action()
        self.assertEqual(external.read_text(), 'do not change')
