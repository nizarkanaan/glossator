"""Saved-state compatibility: a `state.json` written while Glossator still had projects and code tasks keeps loading.

The saved file holds a project with a code task, a write subagent and rows of the earlier modes, routing that names
the code roles, and research tasks beside them. The research tasks show and run as before, with their approvals
still bound to unchanged scope digests; the project rows are kept exactly as saved and are never shown or run.
"""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app/backend'))
sys.path.insert(0, str(ROOT / 'tests'))

import routing  # noqa: E402
import scope  # noqa: E402
import service  # noqa: E402
from agent_fakes import FakeAudit, FakeRuntime, wait_for  # noqa: E402

PROJECT = 'f03a' * 8
CODE = 'c0de' * 8
IMPLEMENTER = 'beef' * 8
REVIEW = 'a11d' * 8
FIX = 'f1c5' * 8
RESEARCH = '5eed' * 8
CHECKER = 'c4ec' * 8
STUCK = '57cc' * 8
APPROVED_AT = '2026-11-28T09:00:00.000Z'


def code_scope(task_id):
    """A code task's scope as earlier versions saved it."""
    return {'v': 1, 'task_id': task_id, 'version': 1,
            'projects': [{'project_id': PROJECT, 'access': 'write', 'read': ['**'], 'write': ['**'], 'deny': []}],
            'commands': {'workspace': 'allow', 'allow': [['make', 'test']], 'deny': []},
            'network': {'default': 'deny', 'allow_hosts': [], 'deny_hosts': []}, 'apps': [], 'web_search': 'deny',
            'limits': {'token_budget': None, 'time_limit_s': 3600}}


def research_scope(task_id):
    return {'v': 1, 'task_id': task_id, 'version': 2, 'projects': [],
            'commands': {'workspace': 'deny', 'allow': [], 'deny': []},
            'network': {'default': 'deny', 'allow_hosts': [], 'deny_hosts': []}, 'apps': [], 'web_search': 'deny',
            'limits': {'token_budget': 250000, 'time_limit_s': 3600},
            'research': {'sources': {'crossref': 'allow', 'arxiv': 'allow', 'unpaywall': 'off', 'fulltext': 'ask'}}}


def approved(document):
    return {'v': 1, 'scope_version': document['version'], 'scope_digest': scope.digest(document),
            'approved_at': APPROVED_AT, 'by': 'user'}


def agent_row(task_id, title, *, kind, project_id, state, role='orchestrator', provider='claude', **extra):
    document = research_scope(task_id) if kind == 'research' else code_scope(task_id)
    row = {'id': task_id, 'title': title, 'mode': 'agent', 'role': role, 'draft': '', 'kind': kind,
           'token_budget': document['limits']['token_budget'], 'thread': [], 'pending': None, 'run_id': None,
           'run_ids': [], 'error': '', 'error_status': None, 'scope': document, 'scope_approval': approved(document),
           'provider': provider, 'model': None, 'effort': None,
           'agent': {'project_id': project_id, 'state': state, 'detail': '', 'reason': None, 'turns': 1,
                     'active_s': 12.5, 'workspaces': {}}}
    row.update(extra)
    return row


def legacy_row(task_id, title, mode):
    return {'id': task_id, 'title': title, 'mode': mode, 'specialist_limit': 6, 'draft': '', 'token_budget': None,
            'thread': [{'role': 'user', 'text': 'Review the evidence'}], 'pending': None, 'run_id': 'review-1',
            'run_ids': ['review-1'], 'error': 'Stopped early', 'error_status': 'interrupted'}


def saved_state():
    code = agent_row(CODE, 'Fix the parser', kind='project', project_id=PROJECT, state='waiting_lock')
    code['agent']['workspaces'] = {PROJECT: {'path': '/tmp/gone/clone', 'branch': 'glossator/task-c0dec0de',
                                             'base_commit': 'b6bd066', 'target_branch': 'glossator/task-c0dec0de'}}
    implementer = agent_row(IMPLEMENTER, 'Implementer: Fix it', kind='project', project_id=PROJECT, state='idle',
                            role='implementer', access='write', brief='Fix it.', parent_task_id=CODE,
                            team_id='t1', member_id='m1')
    research = agent_row(RESEARCH, 'Related work', kind='research', project_id=None, state='idle')
    checker = agent_row(CHECKER, 'Citation checker: Check', kind='research', project_id=None, state='completed',
                        role='citation_checker', provider='codex', access='read', brief='Check.',
                        parent_task_id=RESEARCH, team_id='t2', member_id='m1')
    stuck = agent_row(STUCK, 'Quit mid-run', kind='research', project_id=None, state='waiting_lock')
    project = {'id': PROJECT, 'name': 'parser', 'source_path': '/Users/someone/parser', 'context_path': 'README.md',
               'thread': [], 'pending': None, 'run_id': None, 'run_ids': [], 'brief': 'Parser fixes',
               'priority': 'high', 'next_action': 'Merge', 'selected_task_id': CODE,
               'tasks': {CODE: code, IMPLEMENTER: implementer, REVIEW: legacy_row(REVIEW, 'Compare sources', 'review'),
                         FIX: legacy_row(FIX, 'Fix value', 'python_fix')}}
    return {'version': 4, 'projects': {PROJECT: project}, 'selected_project_id': PROJECT,
            'threads': {'workspace': []}, 'active': None, 'active_project_id': None, 'active_run_id': None,
            'active_task_id': None, 'error_task_id': None, 'error': '', 'error_project_id': None,
            'connection': {'ready': True, 'message': 'Connected'},
            'usage': [{'id': 'u1', 'task_id': CODE, 'project_id': PROJECT, 'provider': 'claude', 'charge_kind': 'reported',
                       'charge': 900},
                      {'id': 'u2', 'task_id': RESEARCH, 'project_id': None, 'provider': 'claude',
                       'charge_kind': 'reported', 'charge': 1200}],
            'research': {'tasks': {RESEARCH: research, CHECKER: checker, STUCK: stuck}, 'selected_task_id': None,
                         'selected': False},
            'routing': {'v': 1, 'orchestrator': {'provider': 'codex', 'model': 'gpt-6-sol', 'effort': 'high'},
                        'roles': {'researcher': {'provider': 'claude', 'model': None, 'effort': None},
                                  'implementer': {'provider': 'claude', 'model': None, 'effort': None},
                                  'reviewer': {'provider': 'codex', 'model': None, 'effort': None},
                                  'tester': {'provider': 'claude', 'model': None, 'effort': None},
                                  'writer': {'provider': 'claude', 'model': None, 'effort': None},
                                  'citation_checker': {'provider': 'codex', 'model': None, 'effort': None}}},
            'scheduler_settings': {'max_running': 3}, 'display': {'detail': 'detailed'}}


class SavedStateTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data = Path(tmp.name).resolve() / 'data'
        self.data.mkdir()
        self.saved = saved_state()
        (self.data / 'state.json').write_text(json.dumps(self.saved))
        self.runtime = FakeRuntime()
        self.audit = FakeAudit()

    def open(self):
        app = service.Application(self.data, scope_api=scope, audit_api=self.audit,
                                  runtime_factory=lambda task_id: self.runtime, interrupt_grace_s=0.2)
        self.addCleanup(app.scheduler.shutdown, 5)
        return app

    def test_research_tasks_load_and_run_beside_saved_code_tasks(self):
        app = self.open()
        public = app.handle('state', {})
        self.assertEqual(public['version'], 4)
        self.assertEqual(public['projects'], [])
        rows = {r['id']: r for r in public['research']['tasks']}
        self.assertEqual(set(rows), {RESEARCH, CHECKER, STUCK})
        self.assertEqual((rows[RESEARCH]['status'], rows[RESEARCH]['scope_approved']), ('idle', True))
        self.assertEqual((rows[CHECKER]['parent_task_id'], rows[CHECKER]['role']), (RESEARCH, 'citation_checker'))
        self.assertEqual(rows[STUCK]['status'], 'interrupted')  # A saved waiting_lock row is recovered like others.
        self.assertEqual(public['research']['task_count'], 2)
        shown = json.dumps(public)
        for hidden in (CODE, IMPLEMENTER, REVIEW, FIX, PROJECT, 'Fix the parser', 'Compare sources'):
            self.assertNotIn(hidden, shown)
        self.assertEqual((public['display']['detail'], public['scheduler']['max_running']), ('detailed', 3))

        # The saved approval still binds: the scope digest did not change, so the task runs without re-approval.
        selected = app.handle('select_task', {'task_id': RESEARCH})
        self.assertEqual((selected['task_id'], selected['task']['agent']['scope_approved']), (RESEARCH, True))
        self.assertEqual(selected['task']['tokens']['used'], 1200)
        scope_reply = app.handle('scope_get', {'task_id': RESEARCH})
        self.assertEqual(scope_reply['scope_digest'], self.saved['research']['tasks'][RESEARCH]['scope_approval']['scope_digest'])
        self.assertEqual(app.handle('agent_message', {'task_id': RESEARCH, 'text': 'Continue.', 'client_id': None}),
                         {'state': 'starting', 'position': None})
        wait_for(lambda: app.handle('state', {})['task']['agent']['state'] == 'idle', message='research turn')
        self.assertEqual(self.runtime.turns, [(RESEARCH, 'Continue.')])
        events = app.handle('task_events', {'task_id': RESEARCH, 'after_seq': 0})['events']
        self.assertTrue(events and all(e['project_id'] is None for e in events))
        self.assertTrue((self.data / 'research-runs' / RESEARCH).is_dir())
        self.assertFalse((self.data / 'workspaces').exists())

        # The saved routing keeps the user's choices; the code roles are dropped, not a reason to reset.
        current = routing.current(app.state)
        self.assertEqual(current['orchestrator'], {'provider': 'codex', 'model': 'gpt-6-sol', 'effort': 'high'})
        self.assertEqual(current['roles']['researcher']['provider'], 'claude')
        self.assertEqual(set(current['roles']), set(routing.ROLES))
        created = app.handle('agent_create', {'project_id': None, 'kind': 'research', 'title': 'New question'})
        with app.lock:
            self.assertEqual(app.store.task(created['task_id'])['provider'], 'codex')  # routing.orchestrator

        # Code tasks are not tasks any more: nothing can open, run, archive or delete them.
        for method, params in (('task_events', {'task_id': CODE, 'after_seq': 0}),
                               ('agent_message', {'task_id': CODE, 'text': 'go', 'client_id': None}),
                               ('scope_get', {'task_id': IMPLEMENTER}), ('select_task', {'task_id': REVIEW}),
                               ('task_archive', {'task_id': CODE, 'archived': True}),
                               ('task_delete', {'task_id': CODE})):
            with self.subTest(method=method), self.assertRaisesRegex(ValueError, 'Unknown task'):
                app.handle(method, params)

    def test_saved_projects_and_routing_are_kept_exactly_through_saves_and_restarts(self):
        app = self.open()
        app.handle('select_task', {'task_id': RESEARCH})
        app.handle('agent_create', {'project_id': None, 'kind': 'research', 'title': 'Another'})
        app.scheduler.shutdown(5)
        written = json.loads((self.data / 'state.json').read_text())
        self.assertEqual(written['projects'], self.saved['projects'])
        self.assertEqual(written['selected_project_id'], PROJECT)
        self.assertEqual(written['routing'], self.saved['routing'])  # Saved as is until the user changes it.
        self.assertEqual(written['usage'][:2], self.saved['usage'])
        self.assertEqual(written['research']['tasks'][RESEARCH]['scope'], self.saved['research']['tasks'][RESEARCH]['scope'])
        again = self.open()
        self.assertEqual(again.handle('state', {})['task_id'], written['research']['selected_task_id'])
        self.assertEqual(again.state['projects'], self.saved['projects'])
        # Saving routing from Settings drops the code roles for good and keeps the rest.
        checked = again.handle('routing_update', {'routing': copy.deepcopy(self.saved['routing'])})
        self.assertEqual(set(checked['roles']), set(routing.ROLES))
        self.assertEqual(json.loads((self.data / 'state.json').read_text())['routing'], checked)


if __name__ == '__main__':
    unittest.main()
