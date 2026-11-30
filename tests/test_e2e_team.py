"""End to end: a research task's Orchestrator proposes a mixed team, the user approves, both members run in parallel.

Everything is real except the two CLIs: the backend `Application` with its scheduler, scope engine, audit log,
provider registry, runtimes and MCP bridge all run as in the app, against the fake `claude` and `codex` CLIs in
`tests/runtime/fixtures/`. No model call, no sign-in, no network.

The flow (orchestration.md): New research question -> Orchestrator session on Claude (routing.orchestrator) ->
`propose_team` (a Claude writer and a Codex reviewer, both the routing defaults, both read-only) -> the user approves
-> both children run at once, each in its own empty scratch folder -> the reviewer's file change is declined without
asking, shown as a denied card and kept in the audit log -> `wait_for` returns both reports wrapped as untrusted content -> the Orchestrator synthesises. Every run is
charged to the root task by its own provider's rule.
"""
import json
import os
from pathlib import Path
import shlex
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app/backend'))
sys.path.insert(0, str(ROOT / 'tests'))

import service  # noqa: E402
import codex_auth  # noqa: E402
from runtime import claude, codex  # noqa: E402
from agent_fakes import wait_for  # noqa: E402

FIXTURES = ROOT / 'tests' / 'runtime' / 'fixtures'
TEAM = {'summary': 'Summarise the question and review the summary.',
        'members': [{'role': 'writer', 'brief': 'Summarise what is known about attention.'},
                    {'role': 'reviewer', 'brief': 'Review the summary for unsupported claims.'}]}


def claude_result(inp, out):
    usage = {'input_tokens': inp, 'cache_creation_input_tokens': 0, 'cache_read_input_tokens': 0, 'output_tokens': out}
    return {'emit': {'type': 'result', 'subtype': 'success', 'is_error': False, 'session_id': 's1', 'num_turns': 1,
                     'usage': usage, 'modelUsage': {'$MODEL': {'inputTokens': inp, 'outputTokens': out,
                                                               'cacheReadInputTokens': 0, 'cacheCreationInputTokens': 0,
                                                               'costUSD': 0.01}}}}


def claude_text(text):
    return {'emit': {'type': 'assistant', 'parent_tool_use_id': None, 'session_id': 's1',
                     'message': {'id': 'msg_' + str(abs(hash(text))), 'role': 'assistant', 'model': '$MODEL',
                                 'content': [{'type': 'text', 'text': text}]}}}


def bridged(name, arguments, tool_use_id):
    """The CLI asks permission for an Glossator tool, then calls it over MCP (the real bridge)."""
    return [{'ask': {'tool_name': 'mcp__glossator__' + name, 'input': arguments, 'tool_use_id': tool_use_id,
                     'no_result': True}},
            {'mcp_call': {'name': name, 'arguments': arguments, 'tool_use_id': tool_use_id}}]


def codex_item(kind, item):
    return {'notify': 'item/' + kind, 'params': {'threadId': '$thread', 'turnId': '$turn', 'item': item}}


class EndToEndTeamTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(os.path.realpath(tmp.name))
        self.marks = self.root / 'marks'
        self.marks.mkdir()
        self.claude_log = self.root / 'claude.jsonl'
        self.codex_log = self.root / 'codex.jsonl'
        self.write_scenarios()
        bin_dir = self.root / 'bin'
        bin_dir.mkdir()
        self.claude_bin = self.wrapper(bin_dir / 'claude', FIXTURES / 'claude' / 'fake_claude.py',
                                       self.root / 'claude.json', self.claude_log)
        self.codex_bin = self.wrapper(bin_dir / 'codex', FIXTURES / 'codex' / 'fake_app_server.py',
                                      self.root / 'codex.json', self.codex_log)
        for patcher in (mock.patch.object(claude, 'find_claude', lambda: str(self.claude_bin)),
                        mock.patch.object(codex, 'find_binary', lambda: str(self.codex_bin))):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.addCleanup(codex_auth.cancel_all)
        self.messages = []
        self.app = service.Application(self.root / 'data', emit=self.messages.append, interrupt_grace_s=0.5)
        self.addCleanup(self.app.scheduler.shutdown, 10)

    @staticmethod
    def wrapper(path, script, scenario, log):
        path.write_text('#!/bin/sh\nexec %s %s %s %s "$@"\n' % tuple(
            shlex.quote(str(p)) for p in (sys.executable, script, scenario, log)))
        path.chmod(0o755)
        return path

    def write_scenarios(self):
        writer_started, reviewer_started = str(self.marks / 'writer'), str(self.marks / 'reviewer')
        orchestrator = [
            {'init': {}},
            claude_text('I will ask a small team to do this.'),
            *bridged('propose_team', TEAM, 'toolu_propose'),
            *bridged('wait_for', {'team_id': '$team_id', 'timeout_s': 60}, 'toolu_wait'),
            claude_text('Synthesis: the writer summarised; the reviewer found no unsupported claim.'),
            claude_result(400, 60)]
        writer = [
            {'init': {}},
            {'touch': writer_started},
            {'wait_file': reviewer_started},  # Both members must be running at once.
            claude_text('Summary: attention lets a model weigh every token against every other.'),
            claude_result(300, 40)]
        (self.root / 'claude.json').write_text(json.dumps({'by_prompt': [
            {'contains': 'You are the Orchestrator', 'turns': [orchestrator]},
            {'contains': 'This research task has no project', 'turns': [writer]}]}))
        change = {'path': '$cwd/notes.md', 'kind': {'type': 'add', 'move_path': None}, 'diff': 'notes\n'}
        reviewer = [
            {'touch': reviewer_started},
            {'wait_file': writer_started},
            codex_item('started', {'type': 'fileChange', 'id': 'f1', 'changes': [change], 'status': 'inProgress'}),
            {'request': 'item/fileChange/requestApproval',
             'params': {'threadId': '$thread', 'turnId': '$turn', 'itemId': 'f1', 'startedAtMs': 1}},
            codex_item('completed', {'type': 'fileChange', 'id': 'f1', 'changes': [change], 'status': 'declined'}),
            codex_item('started', {'type': 'agentMessage', 'id': 'm1', 'text': ''}),
            codex_item('completed', {'type': 'agentMessage', 'id': 'm1',
                                     'text': 'Review: the summary is supported. I could not change files.'}),
            {'notify': 'thread/tokenUsage/updated', 'params': {'threadId': '$thread', 'turnId': '$turn', 'tokenUsage': {
                'total': {'totalTokens': 700, 'inputTokens': 500, 'cachedInputTokens': 0, 'cacheWriteInputTokens': 0,
                          'outputTokens': 200, 'reasoningOutputTokens': 0},
                'last': {'totalTokens': 700, 'inputTokens': 500, 'cachedInputTokens': 0, 'cacheWriteInputTokens': 0,
                         'outputTokens': 200, 'reasoningOutputTokens': 0},
                'modelContextWindow': 100000}}},
            {'complete': 'completed'}]
        (self.root / 'codex.json').write_text(json.dumps({'turns': [reviewer]}))

    # -- helpers --------------------------------------------------------------------------------------

    def call(self, method, params):
        return self.app.handle(method, params)

    def events(self, task_id, kind=None):
        found = self.call('task_events', {'task_id': task_id, 'after_seq': 0, 'limit': 1000})['events']
        return [e for e in found if kind is None or e['kind'] == kind]

    def state(self, task_id):
        with self.app.lock:
            return self.app.store.task(task_id)['agent'].get('state')

    def logged(self, path):
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

    # -- the run ---------------------------------------------------------------------------------------

    def test_orchestrator_team_runs_in_parallel_and_reads_only(self):
        task_id = self.call('agent_create', {'project_id': None, 'kind': 'research', 'title': 'Attention'})['task_id']
        with self.app.lock:
            parent = self.app.store.task(task_id)
            self.assertEqual((parent['role'], parent['provider'], parent['kind']), ('orchestrator', 'claude', 'research'))
        scope = self.call('scope_get', {'task_id': task_id})
        self.call('scope_approve', {'task_id': task_id, 'scope_version': scope['scope']['version'],
                                    'scope_digest': scope['scope_digest']})
        self.call('agent_message', {'task_id': task_id, 'text': 'Summarise attention and have it reviewed.'})

        wait_for(lambda: self.events(task_id, 'team_proposed'), timeout=20, message='team proposed')
        proposal = self.events(task_id, 'team_proposed')[0]['data']
        self.assertEqual(self.state(task_id), 'paused_team')
        self.assertEqual([(m['role'], m['provider'], m['access'], m['default']) for m in proposal['members']],
                         [('writer', 'claude', 'read', True), ('reviewer', 'codex', 'read', True)])
        self.assertEqual(self.call('team_answer', {'task_id': task_id, 'team_id': proposal['team_id'],
                                                   'decision': 'approve'}), {'status': 'approved'})
        wait_for(lambda: self.state(task_id) in ('idle', 'failed'), timeout=60, message='orchestrator done')
        self.assertEqual(self.state(task_id), 'idle', self.events(task_id, 'error'))

        with self.app.lock:
            children = {t['role']: t for t in self.app.store.agent_tasks() if t.get('parent_task_id') == task_id}
        writer, reviewer = children['writer'], children['reviewer']
        rows = {row['id']: row for row in self.app.public()['research']['tasks']}
        self.assertEqual((rows[task_id]['role'], rows[task_id]['parent_task_id']), ('orchestrator', None))
        self.assertEqual({rows[c['id']]['parent_task_id'] for c in children.values()}, {task_id})
        self.assertEqual((writer['provider'], writer['access'], self.state(writer['id'])), ('claude', 'read', 'idle'))
        self.assertEqual((reviewer['provider'], reviewer['access'], self.state(reviewer['id'])), ('codex', 'read', 'idle'))
        for task in (parent, writer, reviewer):
            self.assertIsNone(task['agent']['project_id'])
            self.assertTrue((self.app.storage / 'research-runs' / task['id']).is_dir())
        self.assertFalse((self.app.storage / 'workspaces').exists())

        # Every Claude session ran with no built-in tools; the Orchestrator added its instructions.
        launches = [e['launch'] for e in self.logged(self.claude_log) if 'launch' in e and e['launch'][0] == '-p']
        flags = [dict(zip(a, a[1:])) for a in launches]
        self.assertEqual(len(flags), 2)
        self.assertEqual({f['--tools'] for f in flags}, {''})
        self.assertNotIn('--add-dir', [a for launch in launches for a in launch])
        orchestrator_prompt = next(f['--system-prompt'] for f in flags if 'You are the Orchestrator' in f['--system-prompt'])
        self.assertIn('- reviewer: codex, model default', orchestrator_prompt)
        writer_prompt = next(f['--system-prompt'] for f in flags if 'You are the Orchestrator' not in f['--system-prompt'])
        self.assertIn('This research task has no project', writer_prompt)
        self.assertNotIn('edit_file', writer_prompt)
        # The reviewer ran Codex in the read-only sandbox, with the research developer instructions.
        start = next(e['in']['params'] for e in self.logged(self.codex_log)
                     if 'in' in e and e['in'].get('method') == 'thread/start')
        self.assertEqual(start['permissions'], 'glossator-read')
        self.assertEqual(start['cwd'], str(self.app.storage / 'research-runs' / reviewer['id']))
        self.assertIn('read-only', start['developerInstructions'])
        self.assertNotIn('Orchestrator', start['developerInstructions'])

        # Both members ran at once: each waited for the other's start mark, so neither timed out.
        self.assertFalse([e for e in self.logged(self.claude_log) + self.logged(self.codex_log) if 'timeout' in e])

        # The reviewer's file change was declined without asking anyone; nothing was written. The refusal shows as a
        # denied card and stays in the audit log like any refused action.
        replies = [e['in'] for e in self.logged(self.codex_log) if 'in' in e and 'method' not in e['in']]
        self.assertIn({'decision': 'decline'}, [r.get('result') for r in replies])
        self.assertFalse(self.events(reviewer['id'], 'ask'))
        scratch = self.app.storage / 'research-runs' / reviewer['id']
        [card] = [e['data'] for e in self.events(reviewer['id'], 'tool_call') if e['data']['category'] == 'file_write']
        self.assertEqual((card['call_id'], card['input'], card['decision']['decision'], card['decision']['rule']),
                         ('f1', {'paths': [os.path.realpath(scratch / 'notes.md')]}, 'deny', 'access.read'))
        [result] = [e['data'] for e in self.events(reviewer['id'], 'tool_result') if e['data']['call_id'] == 'f1']
        self.assertEqual(result['status'], 'denied')
        [record] = [r for r in self.app.audit.log.read(task_id=reviewer['id'])
                    if (r.get('request') or {}).get('category') == 'file_write']
        self.assertEqual((record['kind'], record['call_id'], record['decision'], record['rule'], record['project_id']),
                         ('decision', 'f1', 'deny', 'access.read', None))
        self.assertEqual(record['request'], {'category': 'file_write', 'project_id': None,
                                             'paths': [os.path.realpath(scratch / 'notes.md')]})
        self.assertFalse(list(scratch.glob('notes.md')))

        # Reports came back to the Orchestrator wrapped as untrusted content; it then synthesised.
        replies = [e['mcp_reply'] for e in self.logged(self.claude_log) if 'mcp_reply' in e]
        waited = replies[-1]['content'][0]['text']
        self.assertTrue(waited.startswith('<untrusted-content>'))
        self.assertIn('Summary: attention lets a model weigh', waited)
        self.assertIn('Review: the summary is supported.', waited)
        finished = {e['data']['member_id']: e['data'] for e in self.events(task_id, 'subagent_finished')}
        self.assertEqual(set(finished), {writer['member_id'], reviewer['member_id']})
        self.assertNotIn('diff_summary', finished[writer['member_id']])
        last = [e['data']['text'] for e in self.events(task_id, 'message') if e['data']['role'] == 'assistant'][-1]
        self.assertTrue(last.startswith('Synthesis:'))

        # One budget: every run is charged to the root task, by its own provider's rule.
        with self.app.lock:
            entries = [e for e in self.app.state['usage'] if e.get('task_id') == task_id]
        # A child's entry names it as `source_task_id`; the root's own entries leave it out.
        charged = sorted((e['provider'], e.get('source_task_id', task_id), e['charge_kind'], e['charge'])
                         for e in entries)
        self.assertEqual(charged, sorted([('claude', task_id, 'reported', 460),
                                          ('claude', writer['id'], 'reported', 340),
                                          ('codex', reviewer['id'], 'reported', 700)]))
        self.assertEqual(self.call('state', {})['task']['tokens']['used'], 1500)


if __name__ == '__main__':
    unittest.main()
