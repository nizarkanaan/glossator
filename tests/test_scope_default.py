"""`scope_default`: the starting scope for a new research task (README coordinator ruling, research/tasks.md).

Uses the real scope engine; the runtime is a fake. No provider, network or Keychain.
"""
from pathlib import Path
import json
import re
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app/backend'))
sys.path.insert(0, str(ROOT / 'tests'))

import service
import scope
from agent_fakes import FakeAudit, FakeRuntime


class FakeProvider:
    def status(self):
        return {'ready': True, 'message': 'fake'}


class ServiceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        self.audit = FakeAudit()
        self.app = service.Application(root / 'data', provider=FakeProvider(), scope_api=scope, audit_api=self.audit,
                                       runtime_factory=lambda task_id: FakeRuntime(), interrupt_grace_s=0.2)
        self.addCleanup(self.app.scheduler.shutdown, 5)

    def test_method_returns_a_valid_research_document_without_creating_a_task(self):
        before = json.dumps(self.app.state, sort_keys=True, default=str)
        for params in ({'project_id': None, 'kind': 'research'}, {}):
            with self.subTest(params=params):
                result = self.app.handle('scope_default', params)
                self.assertEqual(set(result), {'scope'})
                document = result['scope']
                self.assertIs(scope.validate(document), document)
                self.assertEqual((document['projects'], document['apps'], document['web_search']), ([], [], 'deny'))
                self.assertEqual(document['commands'], {'workspace': 'deny', 'allow': [], 'deny': []})
                self.assertEqual(document['network'], {'default': 'deny', 'allow_hosts': [], 'deny_hosts': []})
                self.assertEqual(document['limits'], {'token_budget': None, 'time_limit_s': scope.DEFAULT_TIME_LIMIT_S})
                self.assertEqual((document['v'], document['version'], document['task_id']), (1, 1, scope.DRAFT_TASK_ID))
                self.assertEqual(document['research']['sources']['crossref'], 'allow')
        self.assertEqual(json.dumps(self.app.state, sort_keys=True, default=str), before, 'nothing is created')
        self.assertEqual(self.audit.records, [])

    def test_a_project_or_another_kind_is_refused(self):
        for params in ({'project_id': 'ghost'}, {'project_id': 7}, {'kind': 'project'}):
            with self.subTest(params=params), self.assertRaises(ValueError):
                self.app.handle('scope_default', params)

    def test_default_round_trips_through_agent_create(self):
        document = self.app.handle('scope_default', {'project_id': None, 'kind': 'research'})['scope']
        created = self.app.handle('agent_create', {'project_id': None, 'kind': 'research', 'title': 'Q',
                                                   'scope': document})
        stored = self.app.handle('scope_get', {'task_id': created['task_id']})
        self.assertEqual(stored['scope']['task_id'], created['task_id'])
        self.assertEqual(stored['scope']['research'], document['research'])
        self.assertIsNone(stored['scope_approval'])
        self.assertEqual(stored['scope_digest'], created['scope_digest'])

    def test_routed_on_the_agent_pool_and_allowed_by_the_shell(self):
        self.assertIn('scope_default', service.AGENT_METHODS)
        swift = (ROOT / 'app/macos/main.swift').read_text()
        allowed = re.search(r'let allowedMethods: Set<String> = \[(.*?)\]', swift, re.S).group(1)
        self.assertIn('"scope_default"', allowed)


if __name__ == '__main__':
    unittest.main()
