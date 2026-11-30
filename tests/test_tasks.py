"""Task storage: research tasks and their subagents, damaged saved rows, and the non-destructive version 2 migration."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app/backend'))
sys.path.insert(0,str(Path(__file__).resolve().parent))

import projects
import tasks
from service import Application


class NoProvider:
    """Loading and showing saved tasks never reaches a provider or a sign-in."""

    def __getattr__(self, name):
        raise AssertionError('Unexpected provider access: ' + name)


def earlier(title, **fields):
    task = tasks.imported(title)
    task.update(fields)
    return task


class TaskStorageTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name).resolve()

    def app(self, storage=None):
        app=Application(storage or self.base/'data', provider=NoProvider())
        self.addCleanup(app.scheduler.shutdown, 5)
        return app

    def seeded(self, *saved, selected=None):
        """The Research collection holding the given saved rows, persisted and reopened."""
        app=self.app()
        research=app.state['research']
        for task in saved:research['tasks'][task['id']]=task
        research.update(selected_task_id=selected,selected=True);app.persist()
        return self.app(app.storage)

    def write_run(self, storage, record):
        folder=storage/'runs'/record['id'];folder.mkdir(parents=True)
        (folder/'run.json').write_text(json.dumps(record))
        return folder/'run.json'

    def test_new_tasks_are_research_agent_tasks_only(self):
        task=tasks.create('Find it')
        self.assertEqual((task['mode'],task['kind'],task['provider'],task['agent']['project_id']),
                         ('agent','research','claude',None))
        self.assertEqual(tasks.MODES,('agent',))
        tasks.validate(task,task['id'])
        for kwargs in (dict(mode='review'),dict(project_id='p1'),dict(kind='project')):
            with self.subTest(kwargs=kwargs),self.assertRaises(TypeError):tasks.create('Find it',**kwargs)
        app=self.app()
        for method in ('create_task','update_task','chat','start_plan','start_review','start_change','approve_checks',
                       'apply_changes','revise_run','accept_report','select_run','source','save_sources','list_sources'):
            with self.subTest(method=method):
                with self.assertRaisesRegex(ValueError,'Unknown method'):app.handle(method,{'project_id':None})

    def test_effort_is_stored_validated_and_optional_on_saved_tasks(self):
        task=tasks.create('t',provider='claude',model=None,effort='high')
        self.assertEqual(task['effort'],'high')
        tasks.validate(task,task['id'])
        self.assertIsNone(tasks.create('t')['effort'])
        self.assertIsNone(tasks.validate_effort('claude','  '))
        with self.assertRaises(ValueError):tasks.validate_effort('claude','turbo')
        old=tasks.create('t');old.pop('effort')
        tasks.validate(old,old['id'])
        bad=dict(task,effort='Bad Value')
        with self.assertRaises(ValueError):tasks.validate(bad,bad['id'])
        parent=tasks.create('t')
        child=tasks.child(parent,role='researcher',brief_text='b',provider='claude',model=None,effort='max',
                          team_id='t1',member_id='m1')
        self.assertEqual(child['effort'],'max')

    def test_new_tasks_are_orchestrator_tasks_and_subagents_are_child_rows(self):
        parent=tasks.create('Related work',token_budget=90000)
        self.assertEqual(parent['role'],'orchestrator')
        self.assertIsNone(parent.get('parent_task_id'))
        child=tasks.child(parent,role='writer',brief_text='  Summarise the papers.  ',provider='claude',
                          model='claude-sonnet-5-5',team_id='t1',member_id='m2')
        self.assertEqual({k:child[k] for k in ('parent_task_id','role','brief','provider','model','access','team_id','member_id')},
                         {'parent_task_id':parent['id'],'role':'writer','brief':'Summarise the papers.','provider':'claude',
                          'model':'claude-sonnet-5-5','access':'read','team_id':'t1','member_id':'m2'})
        self.assertEqual((child['title'],child['token_budget'],child['agent']['project_id'],child['mode'],child['kind']),
                         ('Writer: Summarise the papers.',90000,None,'agent','research'))
        self.assertNotEqual(child['id'],parent['id'])
        tasks.validate(child,child['id'])
        paused=dict(parent,agent=dict(parent['agent'],state='paused_team'))
        tasks.validate(paused,parent['id'])
        legacy=dict(parent);legacy.pop('role')
        tasks.validate(legacy,parent['id'])  # Agent tasks saved before the Orchestrator still load.
        for bad in (dict(child,role='orchestrator'),dict(child,access='admin'),dict(child,access='write'),dict(child,brief=''),
                    dict(child,member_id=None),dict(child,role='implementer'),dict(parent,role='boss'),dict(parent,team_id='t1')):
            with self.assertRaises(ValueError):tasks.validate(bad,bad['id'])
        for kwargs in (dict(role='orchestrator'),dict(role='implementer'),dict(role='tester'),dict(access='write'),
                       dict(access='none'),dict(brief_text='x'*6001)):
            arguments=dict(role='reviewer',brief_text='b',provider='codex',model=None,team_id='t',member_id='m1')
            arguments.update(kwargs)
            with self.subTest(kwargs=kwargs),self.assertRaises(ValueError):tasks.child(parent,**arguments)
        self.assertEqual(len(tasks.child(parent,role='writer',brief_text='w'*300,provider='codex',model=None,
                                         team_id='t',member_id='m1')['title']),160)

    def test_v2_migration_moves_runs_and_exact_revision_approval_into_saved_rows(self):
        storage=self.base/'data';storage.mkdir()
        project=projects.new_project(self.base/'source')
        runs=[]
        for i in range(2):
            run_id='review-'+'%012d'%i
            self.write_run(storage,{'id':run_id,'goal':'Old goal '+str(i),'stage':'completed','events':[],'results':{}})
            runs.append(run_id)
        pending={'id':'original-approval','kind':'revision','run_id':runs[0],'artifact_id':'unchanged','goal':'Revise','project_id':project['id']}
        project.update(run_ids=list(runs),run_id=runs[1],pending=pending,thread=[{'role':'user','text':'General history'}])
        project.pop('tasks',None);project.pop('selected_task_id',None)
        state=projects.empty_state();state.update(version=2,projects={project['id']:project},selected_project_id=project['id'])
        original=json.dumps(state).encode();(storage/'state.json').write_bytes(original)
        before=[(storage/'runs'/r/'run.json').read_bytes() for r in runs]
        app=self.app(storage);public=app.public()
        self.assertEqual(public['version'],4)
        self.assertEqual((public['research']['tasks'],public['task_id'],public['projects']),([],None,[]))  # Never shown.
        saved=app.state['projects'][project['id']]
        self.assertEqual(saved['run_ids'],[]);self.assertIsNone(saved['pending'])
        self.assertEqual(saved['thread'],project['thread'])  # Kept in the saved state, never shown.
        self.assertEqual(sorted(t['title'] for t in saved['tasks'].values()),['Old goal 0','Old goal 1'])
        self.assertTrue(all(t['mode']=='review' and t['token_budget'] is None for t in saved['tasks'].values()))
        task=saved['tasks'][saved['selected_task_id']]
        self.assertEqual((task['pending'],task['run_ids']),(pending,[runs[0]]))
        self.assertEqual(saved['imported_plan_owners']['original-approval']['task_id'],task['id'])
        self.assertEqual((storage/'state.v2-backup.json').read_bytes(),original)
        reopened=self.app(storage)
        self.assertEqual(reopened.state['projects'],app.state['projects'])
        self.assertEqual((storage/'state.v2-backup.json').read_bytes(),original)
        self.assertEqual([(storage/'runs'/r/'run.json').read_bytes() for r in runs],before)  # Runs are never rewritten.

    def test_migration_isolates_malformed_historical_run_metadata(self):
        storage=self.base/'data';storage.mkdir();project=projects.new_project(self.base/'source')
        run=self.write_run(storage,{'id':'review-000000000001'})
        run.write_text('[]')
        project.update(run_ids=['review-000000000001'],run_id='review-000000000001')
        state=projects.empty_state();state.update(version=2,projects={project['id']:project},selected_project_id=project['id'])
        (storage/'state.json').write_text(json.dumps(state))
        app=self.app(storage)
        (task,)=app.state['projects'][project['id']]['tasks'].values()
        self.assertEqual(task['title'],'Imported review')
        self.assertEqual(run.read_text(),'[]')

    def test_malformed_task_stays_saved_and_other_tasks_remain_usable(self):
        healthy=tasks.create('Healthy')
        raw={'id':'broken','title':['invalid'],'mode':'agent','private':'preserve'}
        app=self.seeded(healthy,copy.deepcopy(raw),selected=healthy['id'])
        self.assertEqual(app.state['research']['tasks']['broken'],raw)
        self.assertEqual(app.public()['task_id'],healthy['id'])
        rows={t['id']:t for t in app.public()['research']['tasks']}
        self.assertEqual((rows['broken']['status'],rows['broken']['title']),('unavailable','Unavailable saved task'))
        self.assertEqual(rows[healthy['id']]['status'],'draft')
        with self.assertRaises(ValueError):app.handle('select_task',{'task_id':'broken'})
        with self.assertRaises(ValueError):app.handle('task_events',{'task_id':'broken','after_seq':0})

    def test_reopened_malformed_fields_are_isolated_without_rewriting(self):
        invalid = [{'error':None}, {'error':False}, {'error':[]}, {'error_status':7}, {'error_status':False},
                   {'error_status':[]}, {'error_status':''}, {'error_status':'invented'}, {'thread':[None]},
                   {'thread':['message']}, {'thread':[{}]}, {'thread':[{'role':'user','text':None}]},
                   {'thread':[{'role':7,'text':'Text'}]}, {'thread':[{'role':'system','text':'Text'}]},
                   {'thread':[{'role':'assistant'}]}, {'mode':'invented'}, {'mode':'review'}, {'kind':'project'},
                   {'kind':None}, {'title':''}, {'token_budget':'lots'}]
        for index, malformed in enumerate(invalid):
            with self.subTest(malformed=malformed):
                healthy=tasks.create('Healthy task');broken=tasks.create('Malformed task')
                broken.update(id='broken',**copy.deepcopy(malformed))
                storage=self.base/('saved-'+str(index))
                app=self.app(storage)
                app.state['research']['tasks'].update({healthy['id']:healthy,'broken':copy.deepcopy(broken)})
                app.state['research'].update(selected_task_id='broken',selected=True);app.persist()
                reopened=self.app(storage)
                public=reopened.public()
                rows={t['id']:t['status'] for t in public['research']['tasks']}
                self.assertEqual((rows['broken'],rows[healthy['id']]),('unavailable','draft'))
                self.assertIsNone(public['task'])
                self.assertIn('unavailable',public['error'])
                self.assertEqual(reopened.handle('select_task',{'task_id':healthy['id']})['task']['title'],'Healthy task')
                self.assertIsNone(reopened.handle('select_task',{'task_id':None})['task'])
                saved=json.loads((storage/'state.json').read_text())
                self.assertEqual(saved['research']['tasks']['broken'],broken)
                self.assertEqual(reopened.state['research']['tasks']['broken'],broken)

    def test_old_optional_fields_and_finished_statuses_remain_usable(self):
        task=tasks.create('Old task')
        for field in ('draft','error','error_status'):task.pop(field)
        raw=copy.deepcopy(task)
        app=self.seeded(task,selected=task['id'])
        self.assertEqual(app.public()['research']['tasks'][0]['status'],'draft')
        self.assertEqual(app.state['research']['tasks'][task['id']],raw)
        saved=app.state['research']['tasks'][task['id']]
        for status in (None,*tasks.FINISHED_STAGES):
            with self.subTest(status=status):
                saved.update(error='Saved failure',error_status=status);app.persist()
                restored=self.app(app.storage)
                self.assertEqual(restored.public()['research']['tasks'][0]['status'],'draft')
                self.assertEqual(restored.public()['task']['title'],'Old task')

    def test_malformed_selected_task_reference_remains_isolated(self):
        app=self.app()
        app.state['research'].update(selected_task_id=['not a task ID'],selected=True);app.persist()
        app=self.app(app.storage)
        self.assertIn('unavailable',app.public()['error'])
        self.assertEqual(app.state['research']['selected_task_id'],['not a task ID'])
        self.assertIsNone(app.public()['task_id'])
        app.handle('select_task',{'task_id':None})
        self.assertEqual(app.public()['error'],'')

    def test_interaction_active_at_quit_is_cleared_without_touching_saved_rows(self):
        for pending in ({'id':[]},{},{'id':''},{'id':'kept','goal':'Old proposal'}):
            with self.subTest(pending=pending):
                storage=self.base/('active-'+str(len(list(self.base.glob('active-*')))))
                task=earlier('Old task',pending=copy.deepcopy(pending))
                app=self.app(storage);project=projects.new_project(self.base/'source')
                project['tasks'][task['id']]=task;project['pending']={'id':'keep-general','goal':'General proposal'}
                app.state['projects'][project['id']]=project
                app.state.update(selected_project_id=project['id'],active='Orchestrator',active_project_id=project['id'],
                                 active_task_id=task['id'],active_run_id='run-x')
                app.persist();raw=copy.deepcopy(task)
                restored=self.app(storage)
                self.assertIsNone(restored.public()['active'])
                self.assertEqual((restored.state['active_task_id'],restored.state['active_run_id']),(None,None))
                self.assertEqual(restored.state['projects'][project['id']]['tasks'][task['id']],raw)
                self.assertEqual(restored.state['projects'][project['id']]['pending'],{'id':'keep-general','goal':'General proposal'})
                self.assertEqual(restored.public()['error'],'')


class ResearchTaskRowTests(unittest.TestCase):
    """research/tasks.md: every task is a research task, without a project; every team role reads only."""

    def test_roles_are_read_roles_with_the_citation_checker(self):
        self.assertEqual(tasks.TEAM_ROLES,('researcher','reviewer','writer','citation_checker'))
        self.assertEqual(tasks.ACCESS,('read',))
        self.assertFalse(hasattr(tasks,'WRITE_ROLES'))

    def test_code_task_rows_are_not_tasks(self):
        task=tasks.create('T')
        code=dict(task,kind='project',agent=dict(task['agent'],project_id='p1'))
        self.assertEqual(tasks.kind(code),'project')
        with self.assertRaises(ValueError):tasks.validate(code,code['id'])
        legacy=dict(task);legacy.pop('kind')  # Rows saved before kinds existed were code tasks.
        self.assertEqual(tasks.kind(legacy),'project')
        with self.assertRaises(ValueError):tasks.validate(legacy,legacy['id'])

    def test_research_tasks_have_no_project(self):
        task=tasks.create('Related work')
        self.assertEqual((task['kind'],task['agent']['project_id'],task['agent']['workspaces']),('research',None,{}))
        tasks.validate(task,task['id'])
        self.assertTrue(tasks.is_research(task))
        for bad in (dict(task,kind='project'),dict(task,kind='other'),dict(task,agent=dict(task['agent'],project_id='p1'))):
            with self.assertRaises(ValueError):tasks.validate(bad,bad['id'])

    def test_children_read_only(self):
        parent=tasks.create('Related work')
        child=tasks.child(parent,role='citation_checker',brief_text='Check',provider='codex',model=None,
                          team_id='t',member_id='m1')
        self.assertEqual((child['kind'],child['agent']['project_id'],child['access']),('research',None,'read'))
        tasks.validate(child,child['id'])
        for role,access in (('implementer','write'),('researcher','write'),('tester','read')):
            with self.subTest(role=role,access=access),self.assertRaisesRegex(ValueError,'only read'):
                tasks.child(parent,role=role,brief_text='b',provider='claude',model=None,access=access,team_id='t',member_id='m1')


if __name__ == '__main__':
    unittest.main()
