"""Optional Hermes experiment runner round-trips completed and failed runs through Glossator v1."""
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import Mock

from agent_fakes import FakeAudit, FakeRuntime
import service
from test_experiment_plans import FIELDS


ROOT = Path(__file__).resolve().parents[1]
RUNNER_PATH = ROOT / 'scripts/hermes/glossator-experiment-runner/scripts/run_experiment.py'
SKILL_PATH = ROOT / 'scripts/hermes/glossator-experiment-runner/SKILL.md'


def _load_runner():
    spec = importlib.util.spec_from_file_location('hermes_run_experiment', RUNNER_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ANALYSIS_SCRIPT = """
import argparse, csv, json
from pathlib import Path

p = argparse.ArgumentParser()
p.add_argument('--run-dir', required=True, type=Path)
p.add_argument('--data', required=True, type=Path)
p.add_argument('--settings', required=True, type=Path)
p.add_argument('--protocol', required=True, type=Path)
args = p.parse_args()

rows = list(csv.DictReader(args.data.open(encoding='utf-8')))
if not rows or 'joint' not in rows[0]:
    raise SystemExit('Corrupted input CSV: missing required "joint" column.')
count = sum(int(r['joint']) for r in rows)
summary_csv = args.run_dir / 'summary.csv'
summary_csv.write_text(f'id,name,value,unit\\njoint,Joint criterion,{count},traces\\n', encoding='utf-8')
rel = 'runs/' + args.run_dir.name + '/summary.csv#id=joint'
(args.run_dir / 'result.json').write_text(json.dumps({
    'summary': f'Deterministic offline replay finished; {count}/{len(rows)} met joint criterion.',
    'outputs': [rel],
    'measurements': [{'name': 'Joint criterion', 'value': count, 'unit': 'traces', 'output': rel}],
}), encoding='utf-8')
"""


class HermesRunnerTests(unittest.TestCase):
    def setUp(self):
        self.runner = _load_runner()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.app = service.Application(self.base / 'app', audit_api=FakeAudit(), runtime_factory=lambda _: FakeRuntime())
        self.addCleanup(self.app.scheduler.shutdown, 2)
        task = self.app.handle('agent_create', {'title': 'Hermes slicing benchmark',
                               'scope': self.app.scope.research_default()})['task_id']
        self.target = {'task_id': task, 'brief_id': 'a' * 32, 'version': 1}
        brief = self.app.events.root / task / 'idea-briefs' / (self.target['brief_id'] + '.json')
        brief.parent.mkdir(parents=True)
        brief.write_text(json.dumps({'id': self.target['brief_id'], 'notes': 'Compare two schedulers.', 'revision': 1}))
        self.app.handle('experiment_plan_save', dict(self.target, revision=0, brief_revision=1, fields=FIELDS, freeze=True))
        self.workspace = self.base / 'workspace'
        self.workspace.mkdir()
        self.script = self.workspace / 'analyze.py'
        self.script.write_text(ANALYSIS_SCRIPT, encoding='utf-8')
        self.data = self.workspace / 'paired.csv'
        self.data.write_text('trace,joint\n' + '\n'.join(f'{i},1' for i in range(20)) + '\n', encoding='utf-8')
        self.settings = self.workspace / 'settings.json'
        self.settings.write_text('{"traces": 20}\n', encoding='utf-8')

    def export_planned(self, filename: str) -> Path:
        dest = self.workspace / filename
        def save_panel(src, _name):
            shutil.copyfile(src, dest)
            return {'ok': True}
        self.app.bridge = Mock()
        self.app.bridge.save_panel.side_effect = save_panel
        self.assertEqual(self.app.handle('experiment_run_export', self.target), {'saved': True})
        return dest

    def test_completed_run_reproduces_metric_records_skill_provenance_and_imports_into_glossator(self):
        planned = self.export_planned('planned-ok.json')
        returned = self.workspace / 'completed-ok.json'
        record = self.runner.run_experiment(
            planned, self.workspace, self.script, self.data, self.settings, returned,
            runner_label='hermes-agent-eval',
        )
        self.assertEqual(record['run']['status'], 'completed')
        self.assertEqual(record['run']['measurements'][0]['value'], 20)
        skill_sha = hashlib.sha256(SKILL_PATH.read_bytes()).hexdigest()
        self.assertIn(f'skill glossator-experiment-runner@1.0.0 (SHA-256 {skill_sha})', record['run']['code'])
        self.assertIn('runner hermes-agent-eval', record['run']['code'])
        self.assertIn(hashlib.sha256(self.data.read_bytes()).hexdigest(), record['run']['data'])

        imported = self.app.handle('experiment_run_import', dict(self.target, record_json=returned.read_text(encoding='utf-8')))
        self.assertFalse(imported['duplicate'])
        self.assertEqual(imported['run']['status'], 'completed')
        self.assertEqual(imported['run']['measurements'][0]['value'], 20)

        # Re-running the same planned run ID is refused (no silent retry/overwrite).
        with self.assertRaisesRegex(ValueError, 'already exists'):
            self.runner.run_experiment(planned, self.workspace, self.script, self.data, self.settings, returned)

    def test_missing_and_corrupted_inputs_return_diagnosable_failed_runs_that_import_cleanly(self):
        # 1. Missing input file
        planned_missing = self.export_planned('planned-missing.json')
        out_missing = self.workspace / 'failed-missing.json'
        rec_missing = self.runner.run_experiment(
            planned_missing, self.workspace, self.script, self.workspace / 'absent.csv', self.settings, out_missing,
        )
        self.assertEqual(rec_missing['run']['status'], 'failed')
        self.assertEqual(rec_missing['run']['measurements'], [])
        self.assertIn('missing required data file', rec_missing['run']['summary'])
        self.assertTrue((self.workspace / rec_missing['run']['outputs'][0]).is_file())
        imp1 = self.app.handle('experiment_run_import', dict(self.target, record_json=out_missing.read_text(encoding='utf-8')))
        self.assertEqual(imp1['run']['status'], 'failed')

        # 2. Corrupted input CSV causing script failure
        bad_csv = self.workspace / 'corrupted.csv'
        bad_csv.write_text('trace,wrong_col\n0,1\n', encoding='utf-8')
        planned_bad = self.export_planned('planned-bad.json')
        out_bad = self.workspace / 'failed-bad.json'
        rec_bad = self.runner.run_experiment(
            planned_bad, self.workspace, self.script, bad_csv, self.settings, out_bad,
        )
        self.assertEqual(rec_bad['run']['status'], 'failed')
        self.assertEqual(rec_bad['run']['measurements'], [])
        self.assertIn('Corrupted input CSV', rec_bad['run']['summary'])
        log_text = (self.workspace / rec_bad['run']['outputs'][0]).read_text(encoding='utf-8')
        self.assertIn('Corrupted input CSV', log_text)
        imp2 = self.app.handle('experiment_run_import', dict(self.target, record_json=out_bad.read_text(encoding='utf-8')))
        self.assertEqual(imp2['run']['status'], 'failed')

        listed = self.app.handle('experiment_run_list', self.target)['runs']
        self.assertEqual(len(listed), 2)
