"""Archive and delete tasks (docs/superpowers/specs/2026-11-20-archive-delete-design.md)."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app/backend'))
sys.path.insert(1, str(ROOT / 'tests'))

import tasks_api  # noqa: E402
from test_agent_service import ApplicationCase  # noqa: E402


class ArchiveDeleteTests(ApplicationCase):
    def setUp(self):
        super().setUp()
        self.app = self.open()

    def row(self, task_id):
        return next(r for r in self.app.handle('state', {})['research']['tasks'] if r['id'] == task_id)

    def set_state(self, task_id, state):
        with self.app.lock:
            self.app.store.task(task_id)['agent']['state'] = state

    def test_archive_and_restore_and_working_tasks_are_refused(self):
        task_id = self.create(self.app)
        self.assertFalse(self.row(task_id)['archived'])
        self.assertEqual(self.app.handle('task_archive', {'task_id': task_id, 'archived': True}), {'archived': True})
        self.assertTrue(self.row(task_id)['archived'])
        self.app.handle('task_archive', {'task_id': task_id, 'archived': False})
        self.assertFalse(self.row(task_id)['archived'])
        for state in ('running', 'paused_team', 'queued', 'waiting_lock'):  # A saved waiting_lock row counts as working.
            self.set_state(task_id, state)
            with self.assertRaisesRegex(ValueError, 'Stop this task first'):
                self.app.handle('task_archive', {'task_id': task_id, 'archived': True})
            with self.assertRaisesRegex(ValueError, 'Stop this task first'):
                self.app.handle('task_delete', {'task_id': task_id})
            self.assertTrue(self.app.handle('task_delete_check', {'task_id': task_id})['working'])
        with self.assertRaisesRegex(ValueError, 'archived must be true or false'):
            self.app.handle('task_archive', {'task_id': task_id, 'archived': 'yes'})

    def test_delete_check_and_delete_remove_the_task_its_subagents_and_their_folders(self):
        task_id = self.create(self.app)
        with self.app.lock:
            parent = self.app.store.task(task_id)
            import tasks
            child = tasks.child(parent, role='researcher', brief_text='Look.', provider='codex', model=None,
                                team_id='t1', member_id='m1')
            self.app.state['research']['tasks'][child['id']] = child
        folders = []
        for owner in (task_id, child['id']):
            for folder in (Path(self.app.events.root) / owner / 'outputs', self.app.storage / 'research-runs' / owner):
                folder.mkdir(parents=True, exist_ok=True)
                folders.append(folder.parent if folder.name == 'outputs' else folder)
        (Path(self.app.events.root) / task_id / 'outputs' / 'report.md').write_text('# R')
        check = self.app.handle('task_delete_check', {'task_id': task_id})
        self.assertEqual(check, {'working': False, 'subagents': 1, 'kind': 'research'})
        with self.assertRaisesRegex(ValueError, 'subagent belongs to'):
            self.app.handle('task_delete', {'task_id': child['id']})
        result = self.app.handle('task_delete', {'task_id': task_id, 'branches': 'delete'})  # An old UI argument is ignored.
        self.assertEqual(result, {'deleted': [task_id, child['id']]})
        public = self.app.handle('state', {})
        self.assertEqual(public['research']['tasks'], [])
        self.assertIsNone(public['research']['selected_task_id'])
        for folder in folders:
            self.assertFalse(folder.exists(), folder)
        self.assertFalse((self.app.storage / 'workspaces').exists())
        with self.assertRaisesRegex(ValueError, 'Unknown task'):
            self.app.handle('task_delete_check', {'task_id': task_id})
        self.assertTrue([r for r in self.audit.records if r['task_id'] == task_id], 'the audit log stays')

    def test_a_linked_folder_is_removed_never_followed(self):
        task_id = self.create(self.app)
        outside = self.root / 'outside'
        outside.mkdir()
        (outside / 'keep.txt').write_text('keep')
        runs = self.app.storage / 'research-runs'
        runs.mkdir(parents=True, exist_ok=True)
        (runs / task_id).symlink_to(outside)
        self.app.handle('task_delete', {'task_id': task_id})
        self.assertFalse((runs / task_id).exists() or (runs / task_id).is_symlink())
        self.assertEqual((outside / 'keep.txt').read_text(), 'keep')

    def test_bad_arguments(self):
        with self.assertRaisesRegex(ValueError, 'Missing task_id'):
            self.app.handle('task_delete', {})
        with self.assertRaisesRegex(ValueError, 'Unknown task'):
            self.app.handle('task_archive', {'task_id': 'nope', 'archived': True})

    def test_methods_are_in_the_swift_allowlist(self):
        swift = (ROOT / 'app/macos/main.swift').read_text()
        for method in tasks_api.METHODS:
            self.assertIn('"%s"' % method, swift)


if __name__ == '__main__':
    unittest.main()
