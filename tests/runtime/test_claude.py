"""Claude Code runtime adapter, against a fake `claude` CLI (no real CLI, sign-in, model call or network)."""
import importlib.util
import json
import os
from pathlib import Path
import shlex
import socket
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / 'app' / 'backend') not in sys.path:
    # Appended, not prepended, so the tests folder keeps priority under discovery.
    sys.path.append(str(ROOT / 'app' / 'backend'))


def _load_adapter():
    # Under `discover -s tests` the name `runtime` is this test package, so load the adapter by path.
    path = ROOT / 'app' / 'backend' / 'runtime' / 'claude.py'
    spec = importlib.util.spec_from_file_location('glossator_runtime_claude', str(path))
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


claude = _load_adapter()

FAKE = Path(__file__).resolve().parent / 'fixtures' / 'claude' / 'fake_claude.py'
MODEL = claude.DEFAULT_MODEL


def assistant_text(text, message_id='msg_1'):
    return {'emit': {'type': 'assistant', 'parent_tool_use_id': None, 'session_id': 's1',
                     'message': {'id': message_id, 'role': 'assistant', 'model': '$MODEL',
                                 'content': [{'type': 'text', 'text': text}]}}}


def model_usage(model='$MODEL', inp=100, out=20, read=1000, create=50):
    return {model: {'inputTokens': inp, 'outputTokens': out, 'cacheReadInputTokens': read,
                    'cacheCreationInputTokens': create, 'costUSD': 0.5, 'webSearchRequests': 0}}


def result(subtype='success', is_error=False, usage=None, **extra):
    message = {'type': 'result', 'subtype': subtype, 'is_error': is_error, 'session_id': 's1', 'num_turns': 1,
               'result': 'done', 'total_cost_usd': 0.5, 'permission_denials': [],
               'usage': {'input_tokens': 100, 'cache_creation_input_tokens': 50, 'cache_read_input_tokens': 1000,
                         'output_tokens': 20},
               'modelUsage': model_usage() if usage is None else usage}
    message.update(extra)
    return {'emit': message}


INIT = {'init': {}}


def simple_turn(text='Hello.'):
    return [INIT, assistant_text(text), result()]


class FakeContext:
    """A research run context (scheduler.RunContext): read-only, working in the task's empty scratch folder."""

    def __init__(self, root, decisions=None, model=None):
        self.task_id = 'task1'
        self.turn_id = 't-1'
        self.research_only = True
        self.access = 'read'
        self.scratch = self.primary_workspace = str(root / 'scratch')
        os.makedirs(self.primary_workspace, exist_ok=True)
        self.scope = {'version': 1}
        self.model = model
        self.cancel = threading.Event()
        self.decisions = decisions or {}
        self.authorized = []
        self.events = []
        self.tool_calls = []
        self.tool_list = []
        self.lock = threading.Lock()

    def tools(self):
        return list(self.tool_list)

    def authorize(self, request, call_id):
        with self.lock:
            self.authorized.append((request, call_id))
        if getattr(self, 'on_authorize', None):
            self.on_authorize(request)
        decision = self.decisions.get(request['category'], 'allow')
        return {'decision': decision, 'rule': 'fake.' + decision, 'reason': '', 'scope_version': 1,
                'scope_digest': 'sha256:x'}

    def emit(self, kind, data, *, turn_id=None, item_id=None):
        json.dumps(data)  # Events must be JSON.
        with self.lock:
            self.events.append((kind, data, item_id))

    def orchestrate(self, name, arguments):
        with self.lock:
            self.tool_calls.append((name, arguments))
        return {'ok': True, 'result': {'title': 'Example item'}}

    def report_usage(self, usage):
        pass

    def report_limits(self, raw):
        self.limits = getattr(self, 'limits', []) + [raw]

    def kinds(self):
        return [kind for kind, _, _ in self.events]


class FakeBridge:
    """Stands in for 2A's `mcp_bridge.start(tools)`: a token-checked unix socket the fake CLI calls.

    Like the real bridge, it runs each call through the bound target's `orchestrate(name, arguments)`.
    """
    TOKEN = 'tok-' + 'f' * 32
    made = 0

    def __init__(self, root, tools):
        FakeBridge.made += 1
        self.path = str(root / ('bridge-%d.sock' % FakeBridge.made))
        self.tools = tools
        self.ctx = None
        self.bound = []
        self.stopped = False
        self.server = {'name': 'glossator', 'command': sys.executable, 'args': ['-I', '/fake/mcp_bridge.py'],
                       'env': {'GLOSSATOR_MCP_SOCKET': self.path, 'GLOSSATOR_MCP_TOKEN': self.TOKEN,
                               'FAKE_TOOLS': ','.join(t['name'] for t in tools)}}
        self.listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.listener.bind(self.path)
        self.listener.listen(4)
        threading.Thread(target=self.serve, daemon=True).start()

    def serve(self):
        while True:
            try:
                conn, _ = self.listener.accept()
            except OSError:
                return
            data = b''
            while not data.endswith(b'\n'):
                chunk = conn.recv(65536)
                if not chunk:
                    break
                data += chunk
            call = json.loads(data)
            if call.get('token') != self.TOKEN or self.ctx is None:
                reply = {'ok': False, 'error': {'code': 'invalid_request', 'message': 'not bound'}}
            else:
                reply = self.ctx.orchestrate(call['name'], call['arguments'])
            conn.sendall((json.dumps(reply) + '\n').encode())
            conn.close()

    def bind(self, ctx):
        self.ctx = ctx
        self.bound.append(ctx)

    def unbind(self):
        self.ctx = None

    def stop(self):
        self.stopped = True
        self.listener.close()


class ClaudeCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(os.path.realpath(self.tmp.name))
        self.log = self.root / 'log.jsonl'
        self.bridges = []

    def runtime(self, scenario, bridge=False, **options):
        path = self.root / 'scenario.json'
        path.write_text(json.dumps(scenario))
        binary = self.root / 'bin' / 'claude'
        binary.parent.mkdir(exist_ok=True)
        binary.write_text('#!/bin/sh\nexec %s %s %s %s "$@"\n' % tuple(
            shlex.quote(str(p)) for p in (sys.executable, FAKE, path, self.log)))
        binary.chmod(0o755)
        def factory(tools):
            made = FakeBridge(self.root, tools)
            self.bridges.append(made)
            return made
        if not options.pop('real_bridge', False):
            options['bridge_factory'] = factory
        options.setdefault('interrupt_grace_s', 1.0)
        app = options.pop('app', object())
        return claude.ClaudeRuntime(app, binary=str(binary), **options)

    def entries(self):
        if not self.log.exists():
            return []
        return [json.loads(line) for line in self.log.read_text().splitlines()]

    def launches(self):
        return [e for e in self.entries() if 'launch' in e]

    def main_launches(self):
        return [e for e in self.launches() if e['launch'][:2] != ['auth', 'status']]

    def stdin(self):
        return [e['stdin'] for e in self.entries() if 'stdin' in e]

    def answers(self):
        return [e['answer'] for e in self.entries() if 'answer' in e]

    def turn(self, scenario, ctx=None, text='Summarise the notes.', bridge=False, **options):
        ctx = ctx or FakeContext(self.root)
        if bridge:
            ctx.tool_list = [{'name': 'example_get', 'effect': 'read', 'input_schema': {}}]
        runtime = self.runtime(scenario, bridge=bridge, **options)
        session = runtime.open(ctx)
        self.addCleanup(session.close)
        return session, ctx, session.run_turn(text, ctx)


class LaunchTests(ClaudeCase):
    def test_flags_are_explicit_and_never_bypass(self):
        os.environ['ANTHROPIC_API_KEY'] = 'sk-should-never-pass'
        self.addCleanup(os.environ.pop, 'ANTHROPIC_API_KEY', None)
        session, ctx, outcome = self.turn({'turns': [simple_turn()]})
        self.assertEqual(outcome['status'], 'completed', outcome)
        launch = self.main_launches()[0]
        args = launch['launch']
        for flag in ('-p', '--verbose', '--restricted', '--strict-mcp-config', '--disable-slash-commands',
                     '--no-session-persistence'):
            self.assertIn(flag, args)
        # Claude Code 2.1.325's --safe-mode also drops --mcp-config servers, which removes the bridge tools.
        self.assertNotIn('--safe-mode', args)
        pairs = {args[i]: args[i + 1] for i in range(len(args) - 1)}
        self.assertEqual(pairs['--input-format'], 'stream-json')
        self.assertEqual(pairs['--output-format'], 'stream-json')
        self.assertEqual(pairs['--model'], 'claude-sonnet-5-5')
        self.assertEqual(pairs['--permission-mode'], 'manual')
        self.assertEqual(pairs['--permission-prompt-tool'], 'stdio')
        self.assertEqual(pairs['--permission-prompts'], 'host')
        self.assertEqual(pairs['--setting-sources'], '')
        self.assertEqual((pairs['--tools'], claude.TOOLS), ('', ()))  # No built-in tool at all.
        self.assertNotIn('--add-dir', args)
        settings = json.loads(pairs['--settings'])
        self.assertTrue(settings['disableAllHooks'])
        self.assertEqual(settings['permissions']['allow'], [])
        self.assertEqual(settings['permissions']['ask'], ['mcp__glossator'])
        self.assertFalse(settings['sandbox']['autoAllowBashIfSandboxed'])
        self.assertFalse(settings['sandbox']['allowUnsandboxedCommands'])
        joined = ' '.join(args)
        for bad in ('dangerously', 'bypassPermissions', '--bare', 'dontAsk', '--resume', '--continue',
                    '--fallback-model', 'setup-token'):
            self.assertNotIn(bad, joined)
        self.assertNotIn('--mcp-config', args)  # No Glossator tools in this context, so no bridge.
        self.assertEqual(launch['cwd'], ctx.primary_workspace)
        self.assertNotEqual(launch['pgid'], os.getpgid(0))  # Own process group.
        for entry in self.launches():
            env = entry['env']
            self.assertNotIn('ANTHROPIC_API_KEY', env)
            # /bin/sh and Python's locale coercion add the extras below; nothing else reaches the CLI.
            shell = {'PWD', 'SHLVL', '_', '__CF_USER_TEXT_ENCODING', 'OLDPWD', 'LC_CTYPE'}
            self.assertTrue(set(env) - shell <= set(claude.ENV_ALLOWLIST), env.keys())
        self.assertEqual(set(claude.child_env()), {k for k in claude.ENV_ALLOWLIST if k in os.environ})

    def test_each_session_gets_its_own_tmpdir_in_its_scratch_folder(self):
        ctx = FakeContext(self.root)
        self.turn({'turns': [simple_turn()]}, ctx=ctx)
        tmp = os.path.join(ctx.primary_workspace, '.glossator', 'tmp')
        self.assertEqual(self.main_launches()[0]['env']['TMPDIR'], tmp)
        self.assertTrue(os.path.isdir(tmp))
        self.turn({'turns': [simple_turn()]}, ctx=ctx)  # A second launch reuses it.
        self.assertEqual(self.main_launches()[1]['env']['TMPDIR'], tmp)
        self.assertFalse(os.path.exists(os.path.join(ctx.primary_workspace, '.git')))
        # `claude auth status` keeps the user's own TMPDIR.
        auth = [e for e in self.launches() if e['launch'][:2] == ['auth', 'status']][0]
        self.assertNotEqual(auth['env'].get('TMPDIR'), tmp)

    def test_command_sandbox_denies_reads_of_credentials_and_app_data(self):
        # Claude's command sandbox lets commands read any file unless told otherwise, so a command (a script, a
        # glob) could read the app-owned Codex token or other tasks' folders. The same paths the Codex profile
        # denies are passed as sandbox.filesystem.denyRead; the task's own scratch folder stays readable.
        data = self.root / 'data'
        own = data / 'research-runs' / 'task1'
        for path in (own, data / 'research-runs' / 'task2', data / 'codex-home', data / 'tasks', data / 'audit'):
            path.mkdir(parents=True)
        (data / 'state.json').write_text('{}')
        ctx = FakeContext(self.root)
        ctx.scratch = ctx.primary_workspace = str(own)
        app = mock.Mock(storage=str(data))
        _, _, outcome = self.turn({'turns': [simple_turn()]}, ctx=ctx, app=app)
        self.assertEqual(outcome['status'], 'completed', outcome)
        args = self.main_launches()[0]['launch']
        settings = json.loads(args[args.index('--settings') + 1])
        denied = settings['sandbox']['filesystem']['denyRead']
        home = os.environ['HOME']
        for path in (data / 'codex-home', data / 'state.json', data / 'tasks', data / 'audit',
                     data / 'research-runs' / 'task2'):
            self.assertIn(str(path), denied)
        for name in ('.ssh', '.aws', '.codex', '.config/gh', 'Library/Keychains'):
            self.assertIn(os.path.join(home, name), denied)
        self.assertIn(os.path.join(home, '.claude', '.credentials.json'), denied)
        self.assertNotIn(os.path.join(home, '.claude'), denied)  # The CLI's own shell snapshots live there.
        for path in denied:
            self.assertFalse(str(own) == path or str(own).startswith(path + os.sep), path)

    def test_command_sandbox_denies_credentials_without_app_data(self):
        _, _, outcome = self.turn({'turns': [simple_turn()]})
        self.assertEqual(outcome['status'], 'completed', outcome)
        args = self.main_launches()[0]['launch']
        denied = json.loads(args[args.index('--settings') + 1])['sandbox']['filesystem']['denyRead']
        self.assertIn(os.path.join(os.environ['HOME'], '.ssh'), denied)

    def test_scratch_tmp_never_follows_links(self):
        # The backend's own scratch writes stay inside the task's folder: every folder must be a real folder.
        outside = self.root / 'outside'
        outside.mkdir()
        (outside / 'target').write_text('keep\n')
        cases = {}
        folder = self.root / 'scratch-link'
        folder.mkdir()
        (folder / '.glossator').symlink_to(outside, target_is_directory=True)
        cases['.glossator is a symlink'] = folder
        folder = self.root / 'tmp-link'
        (folder / '.glossator').mkdir(parents=True)
        (folder / '.glossator' / 'tmp').symlink_to(outside, target_is_directory=True)
        cases['.glossator/tmp is a symlink'] = folder
        folder = self.root / 'tmp-file'
        (folder / '.glossator').mkdir(parents=True)
        (folder / '.glossator' / 'tmp').write_text('not a folder')
        cases['.glossator/tmp is a file'] = folder
        for label, folder in cases.items():
            with self.subTest(label):
                with self.assertRaises(OSError):
                    claude.scratch_tmp(str(folder))
                self.assertEqual(sorted(p.name for p in outside.iterdir()), ['target'])
                self.assertEqual((outside / 'target').read_text(), 'keep\n')

    def test_unsafe_scratch_folder_fails_the_turn_before_launch(self):
        ctx = FakeContext(self.root)
        outside = self.root / 'outside'
        outside.mkdir()
        os.symlink(str(outside), os.path.join(ctx.primary_workspace, '.glossator'))
        _, _, outcome = self.turn({'turns': [simple_turn()]}, ctx=ctx)
        self.assertEqual(outcome['status'], 'failed')
        self.assertEqual(outcome['error']['code'], 'workspace_failed')
        self.assertEqual(self.main_launches(), [])
        self.assertEqual(list(outside.iterdir()), [])

    def test_cli_reports_manual_mode_as_default(self):
        _, _, outcome = self.turn({'turns': [simple_turn()]})
        self.assertEqual(outcome['status'], 'completed', outcome)  # The fake reports "default", like 2.1.322.
        self.assertEqual(claude.REPORTED_PERMISSION_MODES, ('manual', 'default'))

    def test_initialize_then_user_message(self):
        self.turn({'turns': [simple_turn()]}, text='Hello there')
        sent = self.stdin()
        self.assertEqual(sent[0]['type'], 'control_request')
        self.assertEqual(sent[0]['request']['subtype'], 'initialize')
        self.assertEqual(sent[1]['type'], 'user')
        self.assertEqual(sent[1]['message'], {'role': 'user', 'content': [{'type': 'text', 'text': 'Hello there'}]})

    def test_model_from_context(self):
        ctx = FakeContext(self.root, model='claude-opus-5-5')
        _, _, outcome = self.turn({'turns': [simple_turn()]}, ctx=ctx)
        self.assertEqual(outcome['status'], 'completed', outcome)
        args = self.main_launches()[0]['launch']
        self.assertEqual(args[args.index('--model') + 1], 'claude-opus-5-5')

    def test_effort_from_context_or_the_default(self):
        for effort, wanted in (('high', 'high'), (None, 'low')):
            with self.subTest(effort=effort):
                ctx = FakeContext(self.root)
                ctx.effort = effort
                _, _, outcome = self.turn({'turns': [simple_turn()]}, ctx=ctx)
                self.assertEqual(outcome['status'], 'completed', outcome)
                args = self.main_launches()[-1]['launch']
                self.assertEqual(args[args.index('--effort') + 1], wanted)

    def test_effort_change_restarts_the_process(self):
        ctx = FakeContext(self.root)
        ctx.effort = 'low'
        runtime = self.runtime({'turns': [simple_turn(), simple_turn(), simple_turn()]})
        session = runtime.open(ctx)
        self.addCleanup(session.close)
        self.assertEqual(session.run_turn('one', ctx)['status'], 'completed')
        self.assertEqual(session.run_turn('same', ctx)['status'], 'completed')
        self.assertEqual(len(self.main_launches()), 1)  # Same effort keeps the process.
        ctx.effort = 'max'
        self.assertEqual(session.run_turn('two', ctx)['status'], 'completed')
        launches = self.main_launches()
        self.assertEqual(len(launches), 2)
        args = launches[1]['launch']
        self.assertEqual(args[args.index('--effort') + 1], 'max')

    def test_unknown_model_fails_before_launch(self):
        for model in ('sonnet', 'claude-sonnet-4-5', 'gpt-6'):
            self.log.unlink(missing_ok=True)
            ctx = FakeContext(self.root, model=model)
            _, _, outcome = self.turn({'turns': [simple_turn()]}, ctx=ctx)
            self.assertEqual(outcome['status'], 'failed')
            self.assertEqual(outcome['error']['code'], 'runtime_unavailable')
            self.assertEqual(self.main_launches(), [])

    def test_bridge_config_is_the_only_mcp(self):
        session, ctx, outcome = self.turn({'turns': [simple_turn()]}, bridge=True)
        self.assertEqual(outcome['status'], 'completed', outcome)
        args = self.main_launches()[0]['launch']
        path = args[args.index('--mcp-config') + 1]
        self.assertIn('--strict-mcp-config', args)
        self.assertNotIn(FakeBridge.TOKEN, ' '.join(args))  # The token stays out of argv.
        logged = [e for e in self.entries() if 'mcp_config' in e][0]
        self.assertEqual(logged['mode'], '0o600')
        server = logged['mcp_config']['mcpServers']['glossator']
        self.assertEqual(list(logged['mcp_config']['mcpServers']), ['glossator'])
        self.assertEqual(server['type'], 'stdio')
        self.assertEqual(server['args'], ['-I', '/fake/mcp_bridge.py'])
        self.assertEqual(server['env']['GLOSSATOR_MCP_TOKEN'], FakeBridge.TOKEN)
        self.assertEqual(self.bridges[0].tools, ctx.tool_list)  # Only the context's Glossator tools.
        self.assertEqual([target.ctx for target in self.bridges[0].bound], [ctx])
        self.assertIsNone(self.bridges[0].ctx)  # Unbound after the turn.
        session.close()
        self.assertTrue(self.bridges[0].stopped)
        self.assertFalse(os.path.exists(path))

    def test_bridge_files_live_in_denied_app_data(self):
        data = self.root / 'data'
        data.mkdir()
        app = mock.Mock(storage=str(data))
        session, ctx, outcome = self.turn({'turns': [simple_turn()]}, bridge=True, app=app)
        self.assertEqual(outcome['status'], 'completed', outcome)
        args = self.main_launches()[0]['launch']
        run = os.path.realpath(str(data / 'run'))
        self.assertTrue(args[args.index('--mcp-config') + 1].startswith(run + os.sep))
        self.assertIn(run, json.loads(args[args.index('--settings') + 1])['sandbox']['filesystem']['denyRead'])
        bridge = claude.ClaudeRuntime(app).bridge_factory([{'name': 'example_get', 'effect': 'read'}])
        self.addCleanup(bridge.stop)
        self.assertTrue(bridge.path.startswith(run + os.sep), bridge.path)

    def test_a_session_without_tools_has_no_bridge(self):
        ctx = FakeContext(self.root)
        _, _, outcome = self.turn({'turns': [simple_turn()]}, ctx=ctx)
        self.assertEqual(outcome['status'], 'completed', outcome)
        self.assertEqual(self.bridges, [])
        self.assertNotIn('--mcp-config', self.main_launches()[0]['launch'])

    def test_a_session_never_gets_file_tools_even_when_asked_for_write(self):
        ctx = FakeContext(self.root)
        ctx.access = 'write'
        _, _, outcome = self.turn({'turns': [simple_turn()]}, ctx=ctx, bridge=True)
        self.assertEqual(outcome['status'], 'completed', outcome)
        self.assertEqual([t['name'] for t in self.bridges[0].tools], ['example_get'])

    def test_research_session_without_a_project_has_no_builtin_or_file_tools(self):
        # research/tasks.md: a task without a project starts in its empty scratch folder with Glossator's tools only.
        data = self.root / 'data'
        scratch = data / 'research-runs' / 'task1'
        for path in (scratch, data / 'tasks', data / 'research-runs' / 'task2'):
            path.mkdir(parents=True)
        ctx = FakeContext(self.root)
        ctx.scratch = ctx.primary_workspace = str(scratch)
        ctx.access = 'write'  # Even a write context stays read-only without a project.
        ctx.tool_list = [{'name': 'research_search', 'effect': 'read', 'input_schema': {}}]
        app = mock.Mock(storage=str(data))
        _, _, outcome = self.turn({'turns': [simple_turn()]}, ctx=ctx, app=app)
        self.assertEqual(outcome['status'], 'completed', outcome)
        launch = self.main_launches()[0]
        args = launch['launch']
        pairs = {args[i]: args[i + 1] for i in range(len(args) - 1)}
        self.assertEqual(pairs['--tools'], '')
        settings = json.loads(pairs['--settings'])
        self.assertEqual(settings['permissions']['ask'], ['mcp__glossator'])
        self.assertEqual([t['name'] for t in self.bridges[0].tools], ['research_search'])
        self.assertEqual(launch['cwd'], str(scratch))
        self.assertIn('This research task has no project', pairs['--system-prompt'])
        denied = settings['sandbox']['filesystem']['denyRead']
        self.assertNotIn(str(scratch), denied)
        self.assertIn(str(data / 'tasks'), denied)
        self.assertIn(str(data / 'research-runs' / 'task2'), denied)

    def test_bridge_calls_go_through_call_tool(self):
        ctx = FakeContext(self.root)
        calls = []
        ctx.call_tool = lambda name, arguments: calls.append((name, arguments)) or {'ok': True}
        session = self.runtime({'turns': []}).open(ctx)
        self.addCleanup(session.close)
        target = claude._BridgeTarget(session, ctx)
        self.assertEqual(target.call_tool('research_paper', {'id': 'x'}), {'ok': True})
        self.assertEqual(calls, [('research_paper', {'id': 'x'})])

class AuthTests(ClaudeCase):
    def test_only_claude_ai_subscription_runs(self):
        for method in ('api_key', 'api_key_helper', 'oauth_token', 'third_party', 'none'):
            self.log.unlink(missing_ok=True)
            auth = {'exit': 0, 'stdout': json.dumps({'loggedIn': True, 'authMethod': method, 'email': 'x@y.z'})}
            _, ctx, outcome = self.turn({'auth': auth, 'turns': [simple_turn()]})
            self.assertEqual(outcome['status'], 'failed', method)
            self.assertEqual(outcome['error']['code'], 'runtime_unavailable')
            self.assertIn('Claude subscription', outcome['error']['message'])
            self.assertNotIn('x@y.z', json.dumps(outcome))
            self.assertEqual(self.main_launches(), [])
            self.assertEqual(ctx.events, [])

    def test_signed_out_or_garbled_status_fails(self):
        for auth in ({'exit': 1, 'stdout': json.dumps({'loggedIn': False, 'authMethod': 'none'})},
                     {'exit': 0, 'stdout': 'not json'},
                     {'exit': 0, 'stdout': json.dumps(['claude.ai'])}):
            self.log.unlink(missing_ok=True)
            _, _, outcome = self.turn({'auth': auth, 'turns': [simple_turn()]})
            self.assertEqual(outcome['status'], 'failed')
            self.assertEqual(outcome['error']['code'], 'runtime_unavailable')
            self.assertEqual(self.main_launches(), [])

    def test_auth_is_rechecked_each_turn(self):
        runtime = self.runtime({'turns': [simple_turn(), simple_turn()]})
        ctx = FakeContext(self.root)
        session = runtime.open(ctx)
        self.addCleanup(session.close)
        self.assertEqual(session.run_turn('one', ctx)['status'], 'completed')
        self.assertEqual(session.run_turn('two', ctx)['status'], 'completed')
        auth = [e for e in self.launches() if e['launch'][:2] == ['auth', 'status']]
        self.assertEqual(len(auth), 2)
        self.assertEqual(len(self.main_launches()), 1)  # One process holds the conversation.

    def test_missing_binary(self):
        runtime = claude.ClaudeRuntime(object(), binary=str(self.root / 'nope'))
        ctx = FakeContext(self.root)
        outcome = runtime.open(ctx).run_turn('hi', ctx)
        self.assertEqual(outcome['status'], 'failed')
        self.assertEqual(outcome['error']['code'], 'runtime_unavailable')


class SignInTests(ClaudeCase):
    """`auth_status` and `begin_sign_in` (multi-provider/providers.md): the user's own `claude` login."""

    def status(self, auth):
        binary = self.runtime({'auth': auth}).binary
        with mock.patch.object(claude, 'find_claude', lambda: binary):
            return claude.ClaudeRuntime.auth_status(object())

    def test_signed_in_with_subscription(self):
        status = self.status({'exit': 0, 'stdout': json.dumps({'loggedIn': True, 'authMethod': 'claude.ai',
                                                                'email': 'person@example.com', 'orgId': 'org-1'})})
        self.assertEqual(status, {'provider': 'claude', 'state': 'signed_in', 'account': 'Claude subscription',
                                  'detail': 'Claude Code is signed in with your Claude subscription.'})
        self.assertNotIn('example.com', json.dumps(status))

    def test_signed_out_other_method_and_errors(self):
        self.assertEqual(self.status({'exit': 1, 'stdout': json.dumps({'loggedIn': False})})['state'], 'signed_out')
        self.assertEqual(self.status({'exit': 1, 'stdout': 'Not logged in'})['state'], 'signed_out')
        other = self.status({'exit': 0, 'stdout': json.dumps({'loggedIn': True, 'authMethod': 'api_key'})})
        self.assertEqual(other['state'], 'signed_out')
        self.assertIn('claude auth login', other['detail'])
        self.assertNotIn('api_key', json.dumps(other))
        self.assertEqual(self.status({'exit': 0, 'stdout': 'garbled'})['state'], 'error')

    def test_missing_cli(self):
        with mock.patch.object(claude, 'find_claude', lambda: None):
            self.assertEqual(claude.ClaudeRuntime.auth_status(object())['state'], 'missing_cli')
            with self.assertRaises(ValueError):
                claude.ClaudeRuntime.begin_sign_in(object())

    def test_sign_in_is_a_terminal_instruction(self):
        binary = self.runtime({}).binary
        with mock.patch.object(claude, 'find_claude', lambda: binary):
            started = claude.ClaudeRuntime.begin_sign_in(object())
        self.assertEqual(started['kind'], 'terminal')
        self.assertEqual(started['command'], 'claude auth login')
        self.assertEqual(started['provider'], 'claude')
        self.assertEqual(self.launches(), [])  # Nothing is run for the user.


class TurnTests(ClaudeCase):
    def test_message_events_and_usage(self):
        _, ctx, outcome = self.turn({'turns': [simple_turn('I read the notes.')]})
        self.assertEqual(outcome, {'status': 'completed', 'error': None, 'usage': {
            'input_tokens': 100, 'cache_creation_input_tokens': 50, 'cache_read_input_tokens': 1000,
            'output_tokens': 20}})
        messages = [data for kind, data, _ in ctx.events if kind == 'message']
        self.assertEqual(messages, [{'role': 'assistant', 'text': 'I read the notes.', 'final': True}])
        self.assertNotIn('cost', json.dumps(outcome).lower())

    def test_usage_sums_models_and_falls_back(self):
        self.assertEqual(claude.turn_usage({'modelUsage': {'a': {'inputTokens': 1, 'outputTokens': 2,
                                                                 'cacheReadInputTokens': 3, 'cacheCreationInputTokens': 4},
                                                           'b': {'inputTokens': 10, 'outputTokens': 20,
                                                                 'cacheReadInputTokens': 30, 'cacheCreationInputTokens': 40}}}),
                         {'input_tokens': 11, 'output_tokens': 22, 'cache_read_input_tokens': 33,
                          'cache_creation_input_tokens': 44})
        fallback = {'input_tokens': 1, 'output_tokens': 2, 'cache_read_input_tokens': 3, 'cache_creation_input_tokens': 4}
        self.assertEqual(claude.turn_usage({'usage': dict(fallback, server_tool_use={'web_search_requests': 2})}), fallback)
        for bad in ({}, {'modelUsage': {'a': {'inputTokens': 1}}}, {'modelUsage': {'a': {'inputTokens': -1, 'outputTokens': 2,
                    'cacheReadInputTokens': 3, 'cacheCreationInputTokens': 4}}},
                    {'modelUsage': {'a': {'inputTokens': 1.5, 'outputTokens': 2, 'cacheReadInputTokens': 3,
                                          'cacheCreationInputTokens': 4}}},
                    {'modelUsage': []}, {'usage': {'input_tokens': 1, 'output_tokens': True,
                                                   'cache_read_input_tokens': 0, 'cache_creation_input_tokens': 0}}):
            self.assertIsNone(claude.turn_usage(bad), bad)

    def test_cumulative_model_usage_is_charged_per_turn(self):
        def totals(inp, out, read, create):
            return model_usage(inp=inp, out=out, read=read, create=create)
        scenario = {'turns': [[INIT, assistant_text('one'), result(usage=totals(80, 40, 1000, 50))],
                              [assistant_text('two'), result(usage=totals(90, 45, 1500, 50))]]}
        ctx = FakeContext(self.root)
        runtime = self.runtime(scenario)
        session = runtime.open(ctx)
        self.addCleanup(session.close)
        first = session.run_turn('one', ctx)
        second = session.run_turn('two', ctx)
        self.assertEqual(first['usage'], {'input_tokens': 80, 'output_tokens': 40, 'cache_read_input_tokens': 1000,
                                          'cache_creation_input_tokens': 50})
        self.assertEqual(second['usage'], {'input_tokens': 10, 'output_tokens': 5, 'cache_read_input_tokens': 500,
                                           'cache_creation_input_tokens': 0})

    def test_turn_usage_takes_the_growth_or_falls_back_to_the_turn(self):
        previous = {'input_tokens': 80, 'output_tokens': 40, 'cache_read_input_tokens': 0, 'cache_creation_input_tokens': 0}
        message = {'modelUsage': {'m': {'inputTokens': 90, 'outputTokens': 45, 'cacheReadInputTokens': 0,
                                        'cacheCreationInputTokens': 0}},
                   'usage': {'input_tokens': 10, 'output_tokens': 5, 'cache_read_input_tokens': 0,
                             'cache_creation_input_tokens': 0}}
        self.assertEqual(claude.turn_usage(message, previous)['input_tokens'], 10)
        # A total that shrank (a new process the session did not see) falls back to the turn's own usage.
        shrunk = dict(previous, input_tokens=500)
        self.assertEqual(claude.turn_usage(message, shrunk), message['usage'])

    def test_error_result_fails_with_usage(self):
        _, _, outcome = self.turn({'turns': [[INIT, result('error_max_turns', True)]]})
        self.assertEqual(outcome['status'], 'failed')
        self.assertEqual(outcome['error']['code'], 'runtime_exited')
        self.assertEqual(outcome['usage']['output_tokens'], 20)

    def test_other_model_in_usage_fails_closed(self):
        usage = dict(model_usage(), **model_usage('claude-haiku-5-5', 1, 1, 0, 0))
        _, _, outcome = self.turn({'turns': [[INIT, result(usage=usage)]]})
        self.assertEqual(outcome['status'], 'failed')
        self.assertEqual(outcome['error']['code'], 'runtime_protocol')
        self.assertEqual(outcome['usage']['input_tokens'], 101)  # Spent tokens are still reported.

    def test_reasoning_event(self):
        thinking = {'emit': {'type': 'assistant', 'parent_tool_use_id': None, 'session_id': 's1',
                             'message': {'id': 'm', 'role': 'assistant', 'model': '$MODEL',
                                         'content': [{'type': 'thinking', 'thinking': 'Check the notes first.'}]}}}
        _, ctx, outcome = self.turn({'turns': [[INIT, thinking, result()]]})
        self.assertEqual(outcome['status'], 'completed', outcome)
        self.assertIn(('reasoning', {'text': 'Check the notes first.'}), [(k, d) for k, d, _ in ctx.events])

    def test_item_ids_stay_unique_after_a_restart(self):
        # Every session numbers its items from 1, so the turn id keeps a restarted task's next reply from
        # reusing msg_1 and replacing the first reply in the conversation.
        first = FakeContext(self.root)
        first.turn_id = 'u1'
        self.turn({'turns': [simple_turn('one')]}, ctx=first)
        thinking = {'emit': {'type': 'assistant', 'parent_tool_use_id': None, 'session_id': 's1',
                             'message': {'id': 'm', 'role': 'assistant', 'model': '$MODEL',
                                         'content': [{'type': 'thinking', 'thinking': 'Check the notes first.'}]}}}
        second = FakeContext(self.root)
        second.turn_id = 'u2'
        self.turn({'turns': [[INIT, thinking, assistant_text('two'), result()]]}, ctx=second)
        self.assertEqual([i for c in (first, second) for k, _, i in c.events if k in ('message', 'reasoning')],
                         ['msg_u1_1', 'rs_u2_1', 'msg_u2_2'])

    def test_ignored_and_retry_messages(self):
        steps = [INIT, {'emit': {'type': 'system', 'subtype': 'api_retry', 'attempt': 1}},
                 {'emit': {'type': 'rate_limit_event', 'rate_limit_info': {'status': 'allowed'}}},
                 assistant_text('ok'), result()]
        _, ctx, outcome = self.turn({'turns': [steps]})
        self.assertEqual(outcome['status'], 'completed', outcome)
        self.assertNotIn('rate_limit', json.dumps(ctx.events))
        self.assertEqual(ctx.limits, [{'status': 'allowed'}])  # Forwarded for the sidebar, never an event.

    def test_cancel_before_turn_does_not_launch(self):
        ctx = FakeContext(self.root)
        ctx.cancel.set()
        _, _, outcome = self.turn({'turns': [simple_turn()]}, ctx=ctx)
        self.assertEqual(outcome['status'], 'cancelled')
        self.assertEqual(self.main_launches(), [])

    def test_unknown_control_request_is_refused(self):
        steps = [INIT, {'control': {'subtype': 'request_user_dialog', 'title': 'x'}}, assistant_text('ok'), result()]
        _, _, outcome = self.turn({'turns': [steps]})
        self.assertEqual(outcome['status'], 'completed', outcome)
        answer = [e['control_answer'] for e in self.entries() if 'control_answer' in e][0]
        self.assertEqual(answer['subtype'], 'error')


class PermissionTests(ClaudeCase):
    def ask(self, tool, tool_input, tool_use_id='toolu_1', **extra):
        return {'ask': dict({'tool_name': tool, 'input': tool_input, 'tool_use_id': tool_use_id}, **extra)}

    def test_builtin_tools_are_never_offered_or_allowed(self):
        # A research session has no built-in tool: asking for one, a file tool or an Glossator tool that this
        # session was not given fails the turn, with nothing authorized.
        for tool, tool_input in (('Read', {'file_path': 'a.md'}), ('Bash', {'command': 'ls'}),
                                 ('WebSearch', {'query': 'x'}), ('Edit', {'file_path': 'a', 'old_string': 'a',
                                                                          'new_string': 'b'}),
                                 ('mcp__glossator__write_file', {'file_path': 'a', 'content': 'x'})):
            with self.subTest(tool=tool):
                self.log.unlink(missing_ok=True)
                _, ctx, outcome = self.turn({'turns': [[INIT, self.ask(tool, tool_input), result()]]}, bridge=True)
                self.assertEqual((outcome['status'], outcome['error']['code']), ('failed', 'runtime_protocol'))
                self.assertEqual((ctx.authorized, ctx.tool_calls), ([], []))
                self.assertFalse([a for a in self.answers() if a['behavior'] == 'allow'])  # Refused at its tool_use.
        self.assertFalse(hasattr(claude, 'FILE_TOOLS') or hasattr(claude, 'READ_ONLY_COMMANDS'))

    def test_role_instructions_are_added_to_the_system_prompt(self):
        ctx = FakeContext(self.root)
        ctx.instructions = 'You are the Orchestrator of an Glossator task.\nRoles: researcher (read)'
        _, ctx, outcome = self.turn({'turns': [[INIT, result()]]}, ctx=ctx)
        self.assertEqual(outcome['status'], 'completed', outcome)
        prompt = dict(zip(self.main_launches()[0]['launch'], self.main_launches()[0]['launch'][1:]))['--system-prompt']
        self.assertTrue(prompt.startswith('You are an agent working inside Glossator'))
        self.assertIn('This research task has no project', prompt)
        self.assertTrue(prompt.endswith('\n\n' + ctx.instructions))

    def test_unknown_tool_is_denied(self):
        steps = [INIT, self.ask('WebFetch', {'url': 'https://example.com'}), result()]
        _, ctx, outcome = self.turn({'turns': [steps]})
        self.assertEqual(outcome['status'], 'failed')
        self.assertEqual(outcome['error']['code'], 'runtime_protocol')
        self.assertEqual(ctx.authorized, [])

    def test_bridge_tool_runs_through_orchestrate(self):
        steps = [INIT, self.ask('mcp__glossator__example_get', {'ref': 'item-1'}, 'toolu_7', no_result=True),
                 {'mcp_call': {'name': 'example_get', 'arguments': {'ref': 'item-1'}, 'tool_use_id': 'toolu_7'}},
                 assistant_text('ok'), result()]
        _, ctx, outcome = self.turn({'turns': [steps]}, bridge=True)
        self.assertEqual(outcome['status'], 'completed', outcome)
        self.assertEqual(ctx.authorized, [])  # orchestrate authorizes bridge calls itself.
        self.assertEqual(ctx.tool_calls, [('example_get', {'ref': 'item-1'})])
        self.assertEqual(self.answers()[0], {'behavior': 'allow', 'updatedInput': {'ref': 'item-1'}})
        self.assertEqual(ctx.kinds(), ['message'])  # RunContext.orchestrate emits bridge call events.
        replies = [e['mcp_reply'] for e in self.entries() if 'mcp_reply' in e]
        self.assertEqual(replies, [{'ok': True, 'result': {'title': 'Example item'}}])

    def test_bridge_call_without_permission_prompt_fails_turn(self):
        # call_tool still authorized the call itself; the unanswered tool_result then fails the turn.
        steps = [INIT, {'mcp_call': {'name': 'example_get', 'arguments': {'ref': 'item-1'},
                                     'tool_use_id': 'toolu_x'}}, result()]
        _, ctx, outcome = self.turn({'turns': [steps]}, bridge=True)
        self.assertEqual(outcome['status'], 'failed')
        self.assertEqual(outcome['error']['code'], 'runtime_protocol')


class ProtocolTests(ClaudeCase):
    def assertProtocol(self, steps, bridge=False):
        session, ctx, outcome = self.turn({'turns': [steps]}, bridge=bridge)
        self.assertEqual(outcome['status'], 'failed', outcome)
        self.assertEqual(outcome['error']['code'], 'runtime_protocol')
        pid = self.main_launches()[0]['pid']
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and alive(pid):
            time.sleep(0.02)
        self.assertFalse(alive(pid))
        return ctx

    def test_malformed_lines(self):
        self.assertProtocol([INIT, {'raw': 'not json'}])
        self.log.unlink()
        self.assertProtocol([INIT, {'raw': '[1, 2]'}])
        self.log.unlink()
        self.assertProtocol([INIT, {'emit': {'type': 'mystery'}}])
        self.log.unlink()
        self.assertProtocol([INIT, {'emit': {'type': 'assistant', 'message': 'x'}}])
        self.log.unlink()
        self.assertProtocol([INIT, {'emit': {'type': 'result', 'subtype': 'success'}}])

    def test_init_is_checked(self):
        for override in ({'tools': ['Agent']}, {'tools': ['Read']}, {'model': 'claude-haiku-5-5'},
                         {'permissionMode': 'bypassPermissions'}, {'permissionMode': 'acceptEdits'},
                         {'permissionMode': 'dontAsk'}, {'permissionMode': None}, {'mcp_servers': [{'name': 'other', 'status': 'connected'}]}):
            self.log.unlink(missing_ok=True)
            self.assertProtocol([{'init': override}, assistant_text('x'), result()])

    def test_init_required_before_work(self):
        self.assertProtocol([assistant_text('x'), result()])

    def test_bridge_server_must_connect(self):
        self.assertProtocol([{'init': {'mcp_servers': [{'name': 'glossator', 'status': 'failed'}]}}, result()], bridge=True)

    def test_subagent_and_unexpected_tool_use(self):
        sub = assistant_text('x')
        sub['emit']['parent_tool_use_id'] = 'toolu_9'
        self.assertProtocol([INIT, sub])
        self.log.unlink()
        use = {'emit': {'type': 'assistant', 'parent_tool_use_id': None, 'session_id': 's1',
                        'message': {'id': 'm', 'role': 'assistant', 'model': '$MODEL',
                                    'content': [{'type': 'tool_use', 'id': 't', 'name': 'Agent', 'input': {}}]}}}
        self.assertProtocol([INIT, use])

    def test_tool_result_without_authorization(self):
        self.assertProtocol([INIT, {'emit': {'type': 'user', 'parent_tool_use_id': None, 'session_id': 's1',
                                             'message': {'role': 'user', 'content': [
                                                 {'type': 'tool_result', 'tool_use_id': 'toolu_z', 'content': 'x'}]}}}])

    def test_output_cap(self):
        self.assertProtocol([INIT, {'spam': claude.MAX_TURN_OUTPUT_BYTES + 10000}])

    def test_process_exit_mid_turn(self):
        _, _, outcome = self.turn({'turns': [[INIT, {'exit': 3}]]})
        self.assertEqual(outcome['status'], 'failed')
        self.assertEqual(outcome['error']['code'], 'runtime_exited')
        self.assertIsNone(outcome['usage'])

    def test_initialize_refused(self):
        _, _, outcome = self.turn({'init_fail': True, 'turns': [simple_turn()]})
        self.assertEqual(outcome['status'], 'failed')
        self.assertEqual(outcome['error']['code'], 'runtime_protocol')

    def test_new_process_after_failure(self):
        runtime = self.runtime({'turns': [[INIT, {'raw': 'garbage'}]]})
        ctx = FakeContext(self.root)
        session = runtime.open(ctx)
        self.addCleanup(session.close)
        self.assertEqual(session.run_turn('one', ctx)['error']['code'], 'runtime_protocol')
        self.assertEqual(session.run_turn('two', ctx)['status'], 'failed')  # Fresh process; its turn 0 again fails.
        self.assertEqual(len(self.main_launches()), 2)


def alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    try:  # A zombie is not alive.
        waited, _ = os.waitpid(pid, os.WNOHANG)
        return waited == 0
    except ChildProcessError:
        return True
    return True


class StopTests(ClaudeCase):
    def start(self, steps, **options):
        runtime = self.runtime({'turns': [steps]}, **options)
        ctx = FakeContext(self.root)
        session = runtime.open(ctx)
        self.addCleanup(session.close)
        box = {}
        thread = threading.Thread(target=lambda: box.update(outcome=session.run_turn('go', ctx)))
        thread.start()
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and not any(e.get('stdin', {}).get('type') == 'user' for e in self.entries()):
            time.sleep(0.02)
        time.sleep(0.1)
        return session, ctx, thread, box

    def test_interrupt_ends_turn_with_usage(self):
        session, ctx, thread, box = self.start([INIT, {'wait_interrupt': True}])
        session.interrupt()
        thread.join(5)
        self.assertFalse(thread.is_alive())
        self.assertEqual(box['outcome']['status'], 'cancelled')
        self.assertEqual(box['outcome']['usage']['input_tokens'], 5)
        sent = [m for m in self.stdin() if m.get('type') == 'control_request']
        self.assertEqual(sent[-1]['request']['subtype'], 'interrupt')

    def test_interrupt_without_result_kills_after_grace(self):
        session, ctx, thread, box = self.start([INIT, {'ignore_interrupt': True}], interrupt_grace_s=0.3)
        session.interrupt()
        thread.join(5)
        self.assertFalse(thread.is_alive())
        self.assertEqual(box['outcome'], {'status': 'cancelled', 'usage': None, 'error': None})
        pid = self.main_launches()[0]['pid']
        time.sleep(0.3)
        self.assertFalse(alive(pid))

    def test_kill_stops_process_group(self):
        session, ctx, thread, box = self.start([INIT, {'hang': True}])
        pid = self.main_launches()[0]['pid']
        session.kill()
        thread.join(5)
        self.assertFalse(thread.is_alive())
        self.assertEqual(box['outcome']['status'], 'cancelled')
        time.sleep(0.2)
        self.assertFalse(alive(pid))
        with self.assertRaises(ProcessLookupError):
            os.killpg(pid, 0)

    def test_cancel_event_interrupts(self):
        session, ctx, thread, box = self.start([INIT, {'wait_interrupt': True}])
        ctx.cancel.set()
        thread.join(5)
        self.assertEqual(box['outcome']['status'], 'cancelled')

    def test_close_ends_process(self):
        runtime = self.runtime({'turns': [simple_turn()]})
        ctx = FakeContext(self.root)
        session = runtime.open(ctx)
        session.run_turn('hi', ctx)
        pid = self.main_launches()[0]['pid']
        session.close()
        time.sleep(0.2)
        self.assertFalse(alive(pid))
        session.close()  # Idempotent.
        outcome = session.run_turn('again', ctx)
        self.assertEqual(outcome['status'], 'failed')


if __name__ == '__main__':
    unittest.main()
