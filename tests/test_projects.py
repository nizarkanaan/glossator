"""The saved state: its atomic writer and the migrations from earlier versions, which still fill `projects`."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app/backend'))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from service import Application
import projects
import tasks


class NoProvider:
    def status(self):
        return {'ready': True, 'message': 'Test connection'}

    def __getattr__(self, name):
        raise AssertionError('Unexpected provider access: ' + name)


class SaveTests(unittest.TestCase):
    """`projects.save`, the state.json writer: atomic, readable JSON, and never through a symlink."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()

    def test_save_writes_indented_json_and_replaces_the_old_file_whole(self):
        path = self.root / 'state.json'
        projects.save(path, {'version': 4, 'note': 'Größe'})
        self.assertEqual(path.read_text(encoding='utf-8'), '{\n  "version": 4,\n  "note": "Größe"\n}\n')
        projects.save(path, {'version': 4})
        self.assertEqual(json.loads(path.read_text()), {'version': 4})
        self.assertEqual(sorted(p.name for p in self.root.iterdir()), ['state.json'])  # The temporary file is gone.

    def test_a_failed_write_leaves_the_old_state(self):
        path = self.root / 'state.json'
        projects.save(path, {'version': 4, 'kept': True})
        with self.assertRaises(TypeError):
            projects.save(path, {'version': 4, 'bad': object()})
        self.assertEqual(json.loads(path.read_text()), {'version': 4, 'kept': True})

    def test_symlinks_are_refused_never_followed(self):
        target = self.root / 'elsewhere.json'
        target.write_text('outside')
        link = self.root / 'state.json'
        link.symlink_to(target)
        with self.assertRaisesRegex(ValueError, 'symlink'):
            projects.save(link, {'version': 4})
        link.unlink()
        (self.root / 'state.json.tmp').symlink_to(target)
        with self.assertRaisesRegex(ValueError, 'symlink'):
            projects.save(link, {'version': 4})
        self.assertEqual(target.read_text(), 'outside')
        self.assertFalse(link.exists())

    def test_the_application_saves_through_it(self):
        storage = self.root / 'data'
        app = Application(storage, provider=NoProvider())
        self.addCleanup(app.scheduler.shutdown, 5)
        app.state['marker'] = 'saved'
        app.persist()
        self.assertEqual(json.loads((storage / 'state.json').read_text())['marker'], 'saved')


class MigrationTests(unittest.TestCase):
    """Versions 1 to 3 still load: their projects and earlier tasks move into `projects`, kept and never shown."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.source = self.base / 'source'

    def open(self, storage):
        app = Application(storage, provider=NoProvider())
        self.addCleanup(app.scheduler.shutdown, 5)
        return app

    def test_v1_migration_preserves_backup_threads_plan_and_usage(self):
        storage=self.base/'legacy'; storage.mkdir()
        run_id='pilot-000000000001'
        (storage/'runs'/run_id).mkdir(parents=True)
        (storage/'runs'/run_id/'run.json').write_text(json.dumps({'id':run_id,'goal':'Review the evidence','stage':'researcher'}))
        legacy={'version':1,'project_path':str(self.source),'threads':{'workspace':[{'role':'user','text':'Workspace history'}],'project':[{'role':'user','text':'Private history'}]},'pending':{'id':'kept','goal':'Review'},'run_id':run_id,'active':None,'error':'','usage':[{'role':'Researcher','run_id':run_id,'tokens':{}}],'connection':{'ready':True,'message':'Connected'}}
        original=json.dumps(legacy).encode(); (storage/'state.json').write_bytes(original)
        app=self.open(storage)
        public=app.public()
        self.assertEqual(public['version'],4)
        self.assertEqual((public['projects'],public['research']['tasks'],public['task']),([],[],None))  # Never shown.
        (project,)=app.state['projects'].values()
        self.assertEqual(app.state['selected_project_id'],project['id'])
        self.assertEqual(app.state['threads']['workspace'],legacy['threads']['workspace'])  # Kept, no longer shown.
        self.assertEqual(project['thread'],legacy['threads']['project'])
        self.assertTrue(all(t['token_budget'] is None for t in project['tasks'].values()))
        run_task=next(t for t in project['tasks'].values() if run_id in t['run_ids'])
        self.assertEqual((run_task['run_id'],run_task['title']),(run_id,'Review the evidence'))
        self.assertEqual(project['tasks'][project['selected_task_id']]['pending'],{'id':'kept','goal':'Review','project_id':project['id']})
        self.assertTrue((storage/'state.v2-backup.json').exists())
        self.assertEqual((storage/'state.v1-backup.json').read_bytes(),original)
        saved=json.loads((storage/'state.json').read_text())
        self.assertEqual(saved['projects'],app.state['projects'])
        self.open(storage)
        self.assertEqual((storage/'state.v1-backup.json').read_bytes(),original)
        self.assertEqual(app.state['usage'][0]['project_id'],project['id'])

    def test_unknown_schema_does_not_overwrite_state(self):
        storage=self.base/'future';storage.mkdir()
        original='{"version":999,"important":"preserve me"}'
        (storage/'state.json').write_text(original)
        with self.assertRaisesRegex(ValueError,'version|schema'):
            Application(storage,provider=NoProvider())
        self.assertEqual((storage/'state.json').read_text(),original)

    def test_v3_migration_adds_null_budgets_once_and_preserves_usage(self):
        storage=self.base/'v3';storage.mkdir()
        project=projects.new_project(self.source)
        task=tasks.imported('Existing task');task.pop('token_budget');project['tasks'][task['id']]=task;tid=task['id']
        state=projects.empty_state();state.update(version=3,projects={project['id']:project},selected_project_id=project['id'])
        state['usage'].append({'role':'Orchestrator','task_id':tid,'project_id':project['id'],'tokens':{'input_tokens':10,'output_tokens':2}})
        original=json.dumps(state).encode();(storage/'state.json').write_bytes(original)
        migrated=self.open(storage)
        self.assertEqual(migrated.state['version'],4)
        self.assertIsNone(migrated.state['projects'][project['id']]['tasks'][tid]['token_budget'])
        self.assertEqual((storage/'state.v3-backup.json').read_bytes(),original)
        self.assertEqual(migrated.state['usage'][-1]['tokens'],{'input_tokens':10,'output_tokens':2})
        self.assertEqual(migrated.public()['research']['tasks'],[])
        self.open(storage)
        self.assertEqual((storage/'state.v3-backup.json').read_bytes(),original)

    def test_a_fresh_state_keeps_the_projects_key(self):
        state=projects.empty_state()
        self.assertEqual((state['version'],state['projects'],state['selected_project_id']),(4,{},None))
        storage=self.base/'fresh'
        app=self.open(storage)
        self.assertEqual(json.loads((storage/'state.json').read_text())['projects'],{})
        self.assertFalse(hasattr(projects,'register') or hasattr(projects,'update') or hasattr(projects,'selected'))


if __name__ == '__main__':
    unittest.main()
