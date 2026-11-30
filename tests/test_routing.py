"""Routing defaults (docs/superpowers/specs/multi-provider/providers.md, "Routing defaults")."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / 'app' / 'backend') not in sys.path:
    sys.path.append(str(ROOT / 'app' / 'backend'))

import routing  # noqa: E402
from runtime import registry  # noqa: E402


class RoutingTests(unittest.TestCase):
    def test_defaults_match_the_contract(self):
        self.assertEqual(routing.ROLES, ('researcher', 'reviewer', 'writer', 'citation_checker'))
        self.assertFalse(hasattr(routing, 'WRITE_ROLES'))
        self.assertEqual(routing.DEFAULT_ROUTING, {
            'v': 1, 'orchestrator': {'provider': 'claude', 'model': None, 'effort': None},
            'roles': {'researcher': {'provider': 'codex', 'model': None, 'effort': None},
                      'reviewer': {'provider': 'codex', 'model': None, 'effort': None},
                      'writer': {'provider': 'claude', 'model': None, 'effort': None},
                      'citation_checker': {'provider': 'codex', 'model': None, 'effort': None}}})
        self.assertEqual(routing.validate(routing.DEFAULT_ROUTING), routing.DEFAULT_ROUTING)

    def test_missing_roles_are_completed_from_the_defaults(self):
        saved = routing.default()
        del saved['roles']['citation_checker']
        saved['roles']['writer'] = {'provider': 'codex', 'model': None}
        checked = routing.validate(saved)
        self.assertEqual(checked['roles']['citation_checker'], {'provider': 'codex', 'model': None, 'effort': None})
        self.assertEqual(checked['roles']['writer'], {'provider': 'codex', 'model': None, 'effort': None})
        self.assertEqual(routing.current({'routing': saved})['roles']['writer']['provider'], 'codex')
        self.assertEqual(list(checked['roles']), list(routing.ROLES))

    def test_current_falls_back_to_defaults(self):
        self.assertEqual(routing.current({}), routing.DEFAULT_ROUTING)
        self.assertEqual(routing.current({'routing': 'damaged'}), routing.DEFAULT_ROUTING)
        saved = routing.default()
        saved['roles']['writer'] = {'provider': 'codex', 'model': 'gpt-5.5'}
        self.assertEqual(routing.current({'routing': saved})['roles']['writer'], {'provider': 'codex', 'model': 'gpt-5.5', 'effort': None})
        result = routing.current({})
        result['roles']['writer']['provider'] = 'codex'
        self.assertEqual(routing.DEFAULT_ROUTING['roles']['writer']['provider'], 'claude')  # Never shared.

    def test_validate_returns_a_clean_copy(self):
        value = routing.default()
        value['roles']['writer']['model'] = 'claude-opus-5-5'
        checked = routing.validate(value)
        self.assertEqual(checked['roles']['writer'], {'provider': 'claude', 'model': 'claude-opus-5-5', 'effort': None})
        self.assertIsNot(checked, value)
        json.dumps(checked)
        # v may be omitted; it is always written.
        del value['v']
        self.assertEqual(routing.validate(value)['v'], 1)

    def test_validate_refuses_bad_shapes(self):
        def changed(edit):
            value = routing.default()
            edit(value)
            return value
        bad = [
            None, [], 'x',
            changed(lambda v: v.update(v=2)),
            changed(lambda v: v.update(extra=1)),
            changed(lambda v: v.pop('orchestrator')),
            changed(lambda v: v.update(roles=[])),
            changed(lambda v: v['roles'].update(writer={'provider': 'gemini', 'model': None})),
            changed(lambda v: v['roles'].update(writer={'provider': 'claude', 'model': 'sonnet'})),
            changed(lambda v: v['roles'].update(writer={'provider': 'codex', 'model': 'a b'})),
            changed(lambda v: v['roles'].update(writer={'provider': 'codex'})),
            changed(lambda v: v['roles'].update(writer={'provider': 'codex', 'model': None, 'x': 1})),
            changed(lambda v: v['roles'].update(writer='codex')),
            changed(lambda v: v.update(orchestrator={'provider': 'nope', 'model': None})),
        ]
        for value in bad:
            with self.subTest(value=value), self.assertRaises(ValueError):
                routing.validate(value)

    def test_a_provider_without_write_takes_every_role(self):
        record = dict(registry.get('codex'), name='readonly', title='Read only',
                      capabilities={'write': False, 'web_search': True, 'approvals': True})
        registry.register(record)
        self.addCleanup(registry.unregister, 'readonly')
        value = routing.default()
        for role in routing.ROLES:
            value['roles'][role] = {'provider': 'readonly', 'model': None}
        self.assertEqual({r: c['provider'] for r, c in routing.validate(value)['roles'].items()},
                         dict.fromkeys(routing.ROLES, 'readonly'))

    def test_saved_routing_with_code_roles_drops_them_and_keeps_the_rest(self):
        # Routing saved while Glossator had code tasks names implementer and tester (even with a provider that is
        # gone or a malformed entry); they are dropped unchecked, and the user's other choices stay.
        saved = {'v': 1, 'orchestrator': {'provider': 'codex', 'model': 'gpt-6-sol', 'effort': 'high'},
                 'roles': {'researcher': {'provider': 'claude', 'model': 'claude-opus-5-5', 'effort': None},
                           'implementer': {'provider': 'gone', 'model': None, 'effort': None},
                           'reviewer': {'provider': 'codex', 'model': None, 'effort': None},
                           'tester': 'garbled',
                           'writer': {'provider': 'codex', 'model': None},
                           'painter': {'provider': 'claude', 'model': None}}}
        checked = routing.validate(saved)
        self.assertEqual(list(checked['roles']), list(routing.ROLES))
        self.assertEqual(checked['orchestrator'], {'provider': 'codex', 'model': 'gpt-6-sol', 'effort': 'high'})
        self.assertEqual(checked['roles']['researcher'], {'provider': 'claude', 'model': 'claude-opus-5-5', 'effort': None})
        self.assertEqual(checked['roles']['writer'], {'provider': 'codex', 'model': None, 'effort': None})
        self.assertEqual(checked['roles']['citation_checker'], routing.DEFAULT_ROUTING['roles']['citation_checker'])
        self.assertEqual(routing.current({'routing': saved}), checked)  # Not reset to the defaults.

    def test_routing_without_effort_loads_with_none(self):
        old = {'v': 1, 'orchestrator': {'provider': 'claude', 'model': 'claude-opus-5-5'},
               'roles': {r: {'provider': 'codex', 'model': 'gpt-6-sol'} for r in routing.ROLES}}
        clean = routing.validate(old)
        self.assertIsNone(clean['orchestrator']['effort'])
        self.assertEqual(clean['roles']['researcher'], {'provider': 'codex', 'model': 'gpt-6-sol', 'effort': None})

    def test_effort_is_kept_and_checked(self):
        value = routing.default(); value['orchestrator']['effort'] = 'high'; value['roles']['researcher']['effort'] = 'xhigh'
        self.assertEqual(routing.validate(value)['orchestrator']['effort'], 'high')
        value['orchestrator']['effort'] = 'turbo'
        with self.assertRaisesRegex(ValueError, 'Claude effort'):
            routing.validate(value)

    def test_unknown_entry_keys_are_refused(self):
        value = routing.default(); value['orchestrator']['temperature'] = 1
        with self.assertRaises(ValueError):
            routing.validate(value)


if __name__ == '__main__':
    unittest.main()
