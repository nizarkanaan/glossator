"""Scope schema, digest binding and the pure decide policy (scope.md) for research tasks, which have no project."""
import copy
import os
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app/backend'))

import scope  # noqa: E402

NOW = 1794393000.0
TASK = '8c1d' * 8


def base_scope():
    return {
        'v': 1, 'task_id': TASK, 'version': 3, 'projects': [],
        'commands': {'workspace': 'deny', 'allow': [['git', 'status']], 'deny': [['git', 'push']]},
        'network': {'default': 'ask', 'allow_hosts': ['pypi.org'], 'deny_hosts': []},
        'apps': [],
        'web_search': 'allow',
        'limits': {'token_budget': 250000, 'time_limit_s': 3600},
    }


def approval_for(document):
    return scope.approve(document, document['version'], scope.digest(document), now=NOW)


class Fixture(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(os.path.realpath(temp.name))
        self.home = self.base / 'home'
        self.app_data = self.home / 'Library/Application Support/Glossator'
        self.scratch = self.app_data / 'research-runs' / TASK
        for folder in (self.scratch, self.home / '.ssh', self.base / 'outside'):
            folder.mkdir(parents=True, exist_ok=True)
        self.scope = base_scope()
        self.scope['research'] = {'sources': {'crossref': 'ask', 'arxiv': 'allow', 'unpaywall': 'off'}}
        self.approval = approval_for(self.scope)

    def decide(self, request, document=None, approval='same'):
        document = self.scope if document is None else document
        approval = approval_for(document) if approval == 'same' else approval
        return scope.decide(document, approval, request, now=NOW, home=str(self.home), app_data=str(self.app_data))

    def assertDecision(self, result, decision, rule):
        self.assertEqual((result['decision'], result['rule']), (decision, rule), result)
        self.assertEqual(result['scope_version'], 3 if result['rule'] != 'approval.scope_unapproved' else result['scope_version'])
        if decision == 'ask':
            self.assertEqual(set(result['ask']), {'reason', 'title', 'detail', 'options', 'scope_patch',
                                                  'patched_scope_digest', 'request_digest'})
        else:
            self.assertIsNone(result['ask'])


SEARCH = {'category': 'web_search', 'query': 'python'}


def research(source='crossref', tool='research_search'):
    return {'category': 'research', 'source': source, 'tool': tool}


def command(argv=None, text=None, cwd=None, sandbox='workspace', network=False):
    return {'category': 'command', 'argv': argv, 'command': text, 'cwd': cwd or '/tmp',
            'sandbox': sandbox, 'network': network, 'project_id': None}


class ValidationTests(unittest.TestCase):
    def test_example_scope_is_valid_and_round_trips(self):
        document = base_scope()
        self.assertEqual(scope.validate(document), document)
        for keep in ('projects', 'commands', 'network', 'apps', 'web_search', 'limits'):
            self.assertIn(keep, scope.TOP_LEVEL_KEYS)  # Saved approvals bind to the digest of every key.

    def test_invalid_documents_raise_value_error(self):
        def mutate(change):
            document = base_scope()
            change(document)
            return document
        project = {'project_id': 'f03a' * 8, 'access': 'read', 'read': ['**'], 'write': [], 'deny': []}
        cases = {
            'unknown v': lambda d: d.update(v=2),
            'unknown key': lambda d: d.update(extra=1),
            'missing key': lambda d: d.pop('apps'),
            'missing projects': lambda d: d.pop('projects'),
            'version zero': lambda d: d.update(version=0),
            'version bool': lambda d: d.update(version=True),
            'a project': lambda d: d.update(projects=[project]),
            'projects not a list': lambda d: d.update(projects={}),
            'bad workspace': lambda d: d['commands'].update(workspace='yes'),
            'empty prefix': lambda d: d['commands'].update(allow=[[]]),
            'long prefix': lambda d: d['commands'].update(allow=[['x'] * 9]),
            'network allow default': lambda d: d['network'].update(default='allow'),
            'host with port': lambda d: d['network'].update(allow_hosts=['pypi.org:443']),
            'host uppercase': lambda d: d['network'].update(allow_hosts=['PyPI.org']),
            'host scheme': lambda d: d['network'].update(allow_hosts=['https://pypi.org']),
            'any app': lambda d: d.update(apps=[{'app': 'a', 'access': 'read', 'resources': 'all'}]),
            'apps not a list': lambda d: d.update(apps=None),
            'bad web search': lambda d: d.update(web_search='maybe'),
            'short time limit': lambda d: d['limits'].update(time_limit_s=59),
            'long time limit': lambda d: d['limits'].update(time_limit_s=86401),
            'bad budget': lambda d: d['limits'].update(token_budget=0),
        }
        for name, change in cases.items():
            with self.subTest(name), self.assertRaises(ValueError):
                scope.validate(mutate(change))
        with self.assertRaisesRegex(ValueError, 'no project files'):
            scope.validate(mutate(cases['a project']))
        with self.assertRaises(ValueError):
            scope.validate('not a dict')

    def test_saved_command_settings_stay_valid(self):
        # Commands never run, but a saved scope that allows or asks for them still validates, keeping its digest.
        for setting in ('allow', 'ask', 'deny'):
            document = base_scope()
            document['commands']['workspace'] = setting
            self.assertEqual(scope.validate(document), document)

    def test_project_defaults_are_gone(self):
        for name in ('default', 'project_default', 'glob_match', 'validate_pattern'):
            self.assertFalse(hasattr(scope, name), name)


class DigestAndEditTests(Fixture):
    def test_digest_is_canonical_and_covers_version(self):
        document = base_scope()
        reordered = dict(reversed(list(copy.deepcopy(document).items())))
        self.assertEqual(scope.digest(document), scope.digest(reordered))
        self.assertTrue(scope.digest(document).startswith('sha256:'))
        self.assertEqual(len(scope.digest(document)), 71)
        bumped = dict(document, version=4)
        self.assertNotEqual(scope.digest(document), scope.digest(bumped))
        self.assertEqual(scope.request_digest({'b': 1, 'a': 'é'}), scope.request_digest({'a': 'é', 'b': 1}))

    def test_approve_binds_exact_version_and_digest(self):
        approval = scope.approve(self.scope, 3, scope.digest(self.scope), now=NOW)
        self.assertEqual(approval, {'v': 1, 'scope_version': 3, 'scope_digest': scope.digest(self.scope),
                                    'approved_at': '2026-11-11T10:30:00.000Z', 'by': 'user'})
        self.assertTrue(scope.is_approved(self.scope, approval))
        with self.assertRaises(ValueError):
            scope.approve(self.scope, 2, scope.digest(self.scope), now=NOW)
        with self.assertRaises(ValueError):
            scope.approve(self.scope, 3, 'sha256:' + '0' * 64, now=NOW)

    def test_missing_or_stale_approval_pauses_whole_scope(self):
        for approval in (None, {}, dict(self.approval, scope_digest='sha256:' + '0' * 64),
                         dict(self.approval, scope_version=2), dict(self.approval, v=2)):
            with self.subTest(approval=approval):
                result = self.decide(SEARCH, approval=approval)
                self.assertEqual((result['decision'], result['rule']), ('ask', 'approval.scope_unapproved'))
                self.assertEqual(result['ask']['reason'], 'scope_unapproved')
                self.assertEqual(result['ask']['options'], [])

    def test_edit_increments_version_and_invalidates_approval(self):
        new = copy.deepcopy(self.scope)
        new['version'] = 99  # the UI never sets it; the backend replaces it
        new['web_search'] = 'deny'
        edited = scope.edit(self.scope, 3, new)
        self.assertEqual(edited['version'], 4)
        self.assertEqual(self.scope['version'], 3)
        result = self.decide(SEARCH, document=edited, approval=self.approval)
        self.assertEqual(result['rule'], 'approval.scope_unapproved')
        self.assertEqual(result['scope_version'], 4)
        self.assertEqual(result['scope_digest'], scope.digest(edited))
        self.assertTrue(scope.is_approved(edited, scope.approve(edited, 4, scope.digest(edited), now=NOW)))

    def test_edit_rejects_stale_base_task_change_and_project_files(self):
        with self.assertRaises(ValueError):
            scope.edit(self.scope, 2, copy.deepcopy(self.scope))
        with self.assertRaises(ValueError):
            scope.edit(self.scope, 3, dict(copy.deepcopy(self.scope), task_id='other'))
        with self.assertRaisesRegex(ValueError, 'no project files'):
            scope.edit(self.scope, 3, dict(copy.deepcopy(self.scope), projects=[{'project_id': 'p1'}]))
        narrowed = copy.deepcopy(self.scope)
        narrowed['limits']['time_limit_s'] = 120
        self.assertEqual(scope.edit(self.scope, 3, narrowed)['version'], 4)


class FileRequestTests(Fixture):
    def test_file_requests_are_refused_as_malformed(self):
        # Research tasks have no files: Claude gets no file tools and Codex file changes are declined before asking.
        for request in ({'category': 'file_read', 'project_id': None, 'path': str(self.scratch / 'a.txt')},
                        {'category': 'file_write', 'project_id': None, 'paths': [str(self.scratch / 'a.txt')]},
                        {'category': 'file_read', 'project_id': 'p1', 'path': 'src/a.py'}):
            with self.subTest(request=request):
                self.assertDecision(self.decide(request), 'deny', 'policy.invalid_request')


class CommandDecisionTests(Fixture):
    def test_normalize_argv(self):
        cases = [
            (['/usr/bin/git', 'status'], ['git', 'status']),
            (['env', '-i', 'A=1', 'B=2', 'nice', '-n', '5', 'timeout', '30', 'python3', '-V'], ['python3', '-V']),
            (['command', 'exec', 'nohup', 'time', 'caffeinate', 'xcrun', 'swift'], ['swift']),
            (['git', '-C', 'sub', '-c', 'core.pager=cat', '--no-pager', '-P', '--git-dir=.git', '--work-tree=.',
              '--exec-path=/x', 'log'], ['git', 'log']),
        ]
        for argv, expected in cases:
            with self.subTest(argv=argv):
                normalized = scope.normalize_argv(argv)
                self.assertEqual(normalized['argv'], expected)
                self.assertFalse(normalized['opaque'])
        self.assertEqual(scope.normalize_argv(['git', '-c', 'a=b', 'status'])['git_config'], ['a=b'])
        self.assertEqual(scope.normalize_argv(None, 'git status --short')['argv'], ['git', 'status', '--short'])
        for text in ('ls; rm x', 'a && b', 'a || b', 'a | b', 'a &', 'echo `id`', 'echo $(id)', 'a < b', 'a > b',
                     'a\nb', 'echo "unterminated'):
            with self.subTest(text=text):
                self.assertTrue(scope.normalize_argv(None, text)['opaque'])
        for argv in (['bash', '-c', 'ls'], ['sh', '-c', 'ls'], ['zsh', '-c', 'x'], ['python3', '-c', 'print(1)'],
                     ['node', '-e', '1'], ['perl', '-E', '1'], ['eval', 'ls'], ['xargs', 'rm'],
                     ['find', '.', '-exec', 'rm', '{}', ';'], ['/bin/bash', '-lc', 'ls']):
            with self.subTest(argv=argv):
                self.assertTrue(scope.normalize_argv(argv)['opaque'])
        self.assertEqual(scope.normalize_argv(['bash', '-c', 'sudo rm -rf /'])['inner'][:2], ['sudo', 'rm'])

    def test_every_command_is_refused_whatever_the_saved_settings_say(self):
        for setting in ('allow', 'ask', 'deny'):
            document = copy.deepcopy(self.scope)
            document['commands']['workspace'] = setting
            for request in (command(['git', 'status']), command(['python3', '-m', 'unittest'], cwd=str(self.scratch)),
                            command(None, 'ls | wc -l'), command(['git', 'status'], sandbox='escalated'),
                            command(['pip', 'install', 'x'], network=True)):
                with self.subTest(setting=setting, request=request):
                    result = self.decide(request, document=document)
                    self.assertDecision(result, 'deny', 'scope.default_deny')
                    self.assertEqual(result['reason'], 'Research tasks do not run commands.')

    def test_scope_deny_matches_anywhere(self):
        for argv in (['git', 'push'], ['/usr/bin/git', '-C', 'x', 'push', 'origin'], ['env', 'A=1', 'git', 'push'],
                     ['bash', '-c', 'cd x && git push']):
            with self.subTest(argv=argv):
                self.assertDecision(self.decide(command(argv)), 'deny', 'commands.deny[0]')
        self.assertDecision(self.decide(command(None, 'make && git push')), 'deny', 'commands.deny[0]')

    def test_always_deny_commands(self):
        cases = {
            'always_deny.keychain': [['security', 'find-generic-password'], ['/usr/bin/security', 'x'],
                                     ['env', 'security', 'dump-keychain'], ['bash', '-c', 'security list'],
                                     ['xargs', 'security']],
            'always_deny.privilege': [['sudo', 'ls'], ['su'], ['doas', 'x'], ['osascript', '-e', 'x'], ['launchctl', 'load'],
                                      ['csrutil', 'status'], ['spctl', '--status'], ['tccutil', 'reset'],
                                      ['systemsetup', '-x'], ['dscl', '.'], ['defaults', 'write', 'x', 'y', 'z'],
                                      ['nice', '-n', '1', 'sudo', 'ls'], ['sh', '-c', 'echo; sudo ls']],
            'always_deny.bypass': [['codex', '--dangerously-bypass-approvals-and-sandbox'], ['codex', '--yolo'],
                                   ['codex', '-s', 'danger-full-access'], ['claude', '--dangerously-skip-permissions'],
                                   ['claude', '--permission-mode', 'bypassPermissions'], ['codex', '-c', 'approval_policy=never'],
                                   ['codex', '--config', 'sandbox_mode=x'], ['codex', '-a', 'never'],
                                   ['codex', '--ask-for-approval', 'never'], ['codex', '--ask-for-approval=never'],
                                   ['git', '-c', 'x.y=approval-policy=never', 'status']],
            'always_deny.credentials': [['cat', '~/.ssh/id_rsa'], ['cat', 'src/.env'], ['cp', '{home}/.aws/credentials', 'x'],
                                        ['curl', '--netrc-file={home}/.netrc']],
            'always_deny.app_data': [['cat', '{app_data}/state.json'], ['ls', '{app_data}/research-runs']],
        }
        for rule, argvs in cases.items():
            for argv in argvs:
                argv = [a.replace('{home}', str(self.home)).replace('{app_data}', str(self.app_data)) for a in argv]
                with self.subTest(rule=rule, argv=argv):
                    self.assertDecision(self.decide(command(argv)), 'deny', rule)
                    self.assertDecision(self.decide(command(argv, sandbox='escalated')), 'deny', rule)
        self.assertDecision(self.decide(command(None, 'sudo ls')), 'deny', 'always_deny.privilege')
        self.assertDecision(self.decide(command(['defaults', 'read', 'x'])), 'deny', 'scope.default_deny')


class NetworkAndSearchTests(Fixture):
    def request(self, host='pypi.org'):
        return {'category': 'network', 'host': host, 'port': 443, 'via': 'command'}

    def test_on_off_network_asks_for_every_host(self):
        # PROVISIONAL(0B-5): the sandbox has on/off network only, so host lists do not apply to commands.
        for host in ('pypi.org', 'evil.example', None):
            with self.subTest(host=host):
                result = self.decide(self.request(host))
                self.assertDecision(result, 'ask', 'network.default')
                self.assertEqual(result['ask']['options'], ['allow_once', 'deny'])
                self.assertIsNone(result['ask']['scope_patch'])
        document = copy.deepcopy(self.scope)
        document['network']['default'] = 'deny'
        self.assertDecision(self.decide(self.request(None), document=document), 'deny', 'scope.default_deny')

    def test_per_host_rules_when_sandbox_supports_them(self):
        document = copy.deepcopy(self.scope)
        document['network'].update(allow_hosts=['pypi.org', '*.pythonhosted.org'], deny_hosts=['*.evil.test'])
        original = scope.network_per_host
        scope.network_per_host = lambda: True
        self.addCleanup(setattr, scope, 'network_per_host', original)
        self.assertDecision(self.decide(self.request('pypi.org'), document=document), 'allow', 'network.allow_hosts[0]')
        self.assertDecision(self.decide(self.request('files.pythonhosted.org'), document=document), 'allow', 'network.allow_hosts[1]')
        self.assertEqual(self.decide(self.request('pythonhosted.org'), document=document)['decision'], 'ask')
        self.assertDecision(self.decide(self.request('a.evil.test'), document=document), 'deny', 'network.deny_hosts[0]')
        result = self.decide(self.request('example.com'), document=document)
        self.assertDecision(result, 'ask', 'network.default')
        self.assertEqual(result['ask']['options'], ['allow_once', 'add_to_scope', 'deny'])
        self.assertEqual(result['ask']['scope_patch'], {'network': {'allow_hosts': ['example.com']}})

    def test_web_search_settings(self):
        self.assertDecision(self.decide(SEARCH), 'allow', 'web_search')
        for setting, expected in (('ask', 'ask'), ('deny', 'deny')):
            document = dict(copy.deepcopy(self.scope), web_search=setting)
            result = self.decide(SEARCH, document=document)
            self.assertEqual(result['decision'], expected)
        self.assertEqual(self.decide(SEARCH, document=dict(copy.deepcopy(self.scope), web_search='deny'))['rule'],
                         'scope.default_deny')


class McpDecisionTests(Fixture):
    def test_own_server_and_sharing_tools_are_denied(self):
        self.assertDecision(self.decide({'category': 'mcp', 'server': 'glossator', 'tool': 'scope_update'}),
                            'deny', 'always_deny.scope_self_edit')
        self.assertDecision(self.decide({'category': 'mcp', 'server': 'glossator', 'tool': 'read_page'}),
                            'deny', 'policy.invalid_request')
        self.assertDecision(self.decide({'category': 'mcp', 'server': 'other', 'tool': 'share_doc'}),
                            'deny', 'always_deny.sharing')

    def test_other_mcp_tools_always_ask(self):
        result = self.decide({'category': 'mcp', 'server': 'files', 'tool': 'read_file'})
        self.assertDecision(result, 'ask', 'always_ask.mcp')
        self.assertEqual((result['ask']['reason'], result['ask']['options']), ('mcp_tool', ['allow_once', 'deny']))


class MalformedRequestTests(Fixture):
    def test_malformed_requests_fail_closed_without_raising(self):
        for request in (None, {}, {'category': 'teleport'}, command(None, None), command([]), command(['ls', 5]),
                        command(['ls'], sandbox='nope'),
                        {'category': 'app', 'app': 'x', 'op': 'read', 'action': 'x.read', 'ref': 'x:page:1'},
                        {'category': 'network', 'host': 'a b', 'port': 1, 'via': 'command'},
                        {'category': 'web_search', 'query': 5}, {'category': 'mcp', 'server': '', 'tool': 'x'},
                        {'category': 'research', 'source': '', 'tool': 'x'}, command(['ls\x00'])):
            with self.subTest(request=request):
                result = self.decide(request)
                self.assertDecision(result, 'deny', 'policy.invalid_request')

    def test_safe_decide_turns_exceptions_into_policy_failed(self):
        result = scope.safe_decide(self.scope, self.approval, SEARCH, now=NOW, home=5)
        self.assertEqual((result['decision'], result['rule']), ('deny', 'policy.failed'))


class AnswerTests(Fixture):
    def ask_for_crossref(self):
        result = self.decide(research())
        self.assertDecision(result, 'ask', 'research.ask')
        return dict(result['ask'], ask_id='a1', request=research())

    def test_add_to_scope_amends_and_reapproves(self):
        ask = self.ask_for_crossref()
        self.assertEqual(ask['scope_patch'], {'research': {'sources': {'crossref': 'allow'}}})
        answer = {'ask_id': 'a1', 'decision': 'add_to_scope', 'request_digest': ask['request_digest'],
                  'scope_digest': ask['patched_scope_digest']}
        outcome = scope.apply_answer(self.scope, self.approval, ask, answer, now=NOW)
        self.assertEqual(outcome['change'], 'amended')
        self.assertTrue(outcome['run'])
        self.assertEqual(outcome['scope']['version'], 4)
        self.assertEqual(scope.digest(outcome['scope']), ask['patched_scope_digest'])
        self.assertTrue(scope.is_approved(outcome['scope'], outcome['approval']))
        self.assertEqual(outcome['scope']['research']['sources']['crossref'], 'allow')
        self.assertEqual(self.scope['version'], 3)
        again = scope.decide(outcome['scope'], outcome['approval'], research(), now=NOW)
        self.assertEqual(again['decision'], 'allow')

    def test_add_to_scope_rejects_changed_scope_or_digest(self):
        ask = self.ask_for_crossref()
        answer = {'ask_id': 'a1', 'decision': 'add_to_scope', 'request_digest': ask['request_digest'],
                  'scope_digest': ask['patched_scope_digest']}
        edited = scope.edit(self.scope, 3, dict(copy.deepcopy(self.scope), web_search='ask'))
        with self.assertRaises(ValueError):
            scope.apply_answer(edited, approval_for(edited), ask, answer, now=NOW)
        with self.assertRaises(ValueError):
            scope.apply_answer(self.scope, self.approval, ask, dict(answer, scope_digest='sha256:' + 'f' * 64), now=NOW)
        with self.assertRaises(ValueError):
            scope.apply_answer(self.scope, self.approval, ask, dict(answer, scope_digest=None), now=NOW)

    def test_answers_bind_request_digest_and_offered_options(self):
        ask = self.ask_for_crossref()
        good = {'ask_id': 'a1', 'decision': 'allow_once', 'request_digest': ask['request_digest']}
        outcome = scope.apply_answer(self.scope, self.approval, ask, good, now=NOW)
        self.assertEqual((outcome['run'], outcome['change'], outcome['scope'], outcome['approval']),
                         (True, None, self.scope, self.approval))
        denied = scope.apply_answer(self.scope, self.approval, ask, dict(good, decision='deny'), now=NOW)
        self.assertFalse(denied['run'])
        for bad in (dict(good, request_digest='sha256:' + '0' * 64), dict(good, ask_id='a2'),
                    dict(good, decision='text'), dict(good, decision='cancel')):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                scope.apply_answer(self.scope, self.approval, ask, bad, now=NOW)
        network = dict(self.decide({'category': 'network', 'host': 'pypi.org', 'port': 443, 'via': 'command'})['ask'],
                       ask_id='a1')
        with self.assertRaises(ValueError):
            scope.apply_answer(self.scope, self.approval, network,
                               {'ask_id': 'a1', 'decision': 'add_to_scope', 'request_digest': network['request_digest'],
                                'scope_digest': None}, now=NOW)

    def test_allow_once_needs_live_approval(self):
        ask = self.ask_for_crossref()
        edited = scope.edit(self.scope, 3, dict(copy.deepcopy(self.scope), web_search='ask'))
        with self.assertRaises(ValueError):
            scope.apply_answer(edited, None, ask, {'ask_id': 'a1', 'decision': 'allow_once',
                                                  'request_digest': ask['request_digest']}, now=NOW)

    def test_merge_patch_only_widens_hosts_and_sources(self):
        merged = scope.merge_patch(self.scope, {'network': {'allow_hosts': ['example.com']},
                                                'research': {'sources': {'crossref': 'allow'}}})
        self.assertEqual(merged['network']['allow_hosts'], ['pypi.org', 'example.com'])
        self.assertEqual(merged['research']['sources'], {'crossref': 'allow', 'arxiv': 'allow', 'unpaywall': 'off'})
        self.assertEqual((merged['apps'], merged['projects'], merged['version']), ([], [], 3))
        for patch in ({'version': 9}, {'limits': {'token_budget': 1}},
                      {'apps': [{'app': 'a', 'access': 'read', 'resources': 'all'}]},
                      {'projects': [{'project_id': 'p1', 'read': ['**']}]}, {'commands': {'allow': [['make']]}},
                      {'research': {'sources': {'unpaywall': 'allow'}}}):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                scope.merge_patch(self.scope, patch)


if __name__ == '__main__':
    unittest.main()
