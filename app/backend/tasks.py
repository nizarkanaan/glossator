"""Task rows: research tasks (Orchestrator tasks) and their subagents.

Every task is an agent task without a project (research/tasks.md), kept in the Research collection. Earlier versions
also had code tasks and tasks of the earlier modes (`review`, `python_fix`); those rows stay inside the saved
`projects` and are never shown or run. `migrate` and `imported` still build them for the version 2 migration.
"""
import hashlib
import json
from pathlib import Path
import re
import uuid

import budget
from runtime import registry

MODES = ('agent',)
# Agent task run states (events.md `status`); None means no turn has started yet. `waiting_lock` (a code task waiting
# for its project) no longer happens but stays valid, so saved rows that hold it still load.
AGENT_STATES = ('queued','starting','running','waiting_lock','paused_ask','paused_scope','paused_team','idle','cancelling',
                'completed','failed','cancelled','budget_exhausted','time_limit','interrupted')
# Agent providers and their models come from the provider registry (multi-provider/providers.md). Agent task rows
# saved before providers existed have no `provider`; they ran on Codex.
LEGACY_PROVIDER = 'codex'
SAVED_MODEL = re.compile(registry.MODEL_RE)
SAVED_EFFORT = re.compile(registry.EFFORT_RE)
# Saved run stages that ended; any other saved stage was cut off when an earlier version quit.
FINISHED_STAGES = ('completed','completed_unreviewed','accepted','needs_revision','blocked','failed','cancelled',
                   'interrupted','integrity_failed','budget_exhausted','awaiting_test_approval','ready_to_apply',
                   'applied','application_failed','recovery_required','abandoned')
# Agent task roles (orchestration.md): every new task is an Orchestrator task; subagents are child tasks with a
# team role. Every team role reads only.
ORCHESTRATOR = 'orchestrator'
TEAM_ROLES = ('researcher','reviewer','writer','citation_checker')
ROLES = (ORCHESTRATOR,)+TEAM_ROLES
ACCESS = ('read',)
MAX_BRIEF_CHARS = 6000
CHILD_FIELDS = ('parent_task_id','brief','access','team_id','member_id')
# research/tasks.md: every task is a research task, without a project (`project_id` null). Rows saved before kinds
# existed, and rows of kind `project`, were code tasks.
KIND = 'research'
READ_ONLY_TEAM = 'Team members only read: propose researcher, reviewer, writer or citation_checker members.'


def title(value):
    if not isinstance(value,str) or not value.strip() or len(value)>160:
        raise ValueError('Task title must contain 1–160 characters.')
    return value.strip()


def draft_text(value):
    if not isinstance(value,str) or len(value)>6000:
        raise ValueError('Task draft must be text of at most 6000 characters.')
    return value


def validate_mode(value):
    if value not in MODES:raise ValueError('Unknown task mode.')
    return value


def validate_provider(value):
    """A registered provider name."""
    if not isinstance(value,str) or value not in registry.names():
        raise ValueError('Choose a provider: '+', '.join(registry.names())+'.')
    return value


def validate_model(provider_name, value):
    """An optional model for `provider_name`, checked by the registry; None (or blank) means the provider's default."""
    if value is None:return None
    if not isinstance(value,str):raise ValueError('The model must be a model name.')
    value=value.strip()
    if not value:return None
    return registry.check_model(validate_provider(provider_name),value)


def validate_effort(provider_name, value):
    """An optional effort for `provider_name`, checked by the registry; None (or blank) means the provider's default."""
    if value is None:return None
    if not isinstance(value,str):raise ValueError('The effort must be an effort level.')
    value=value.strip()
    if not value:return None
    return registry.check_effort(validate_provider(provider_name),value)


def provider(task):
    """The provider an agent task runs on; agent tasks saved before providers existed run on Codex."""
    return task.get('provider',LEGACY_PROVIDER)


def kind(task):
    """'research' for a research task; 'project' for a code task row of an earlier version."""
    return 'research' if task.get('kind')==KIND else 'project'


def is_research(task):
    return kind(task)=='research'


def create(name='New agent task', *, provider=None, model=None, effort=None, token_budget=None):
    """A new Orchestrator research task. The scope (scope.md) is attached by the caller, which needs the task ID.

    `agent.project_id` is always None and `agent.workspaces` always empty: events, audit records and older readers
    keep those fields.
    """
    return {'id':uuid.uuid4().hex,'title':title(name),'mode':'agent','role':ORCHESTRATOR,'draft':'','kind':KIND,
            'token_budget':budget.validate(token_budget),'thread':[],'pending':None,'run_id':None,'run_ids':[],
            'error':'','error_status':None,'scope':None,'scope_approval':None,
            'provider':validate_provider(registry.DEFAULT_PROVIDER if provider is None else provider),
            'model':validate_model(registry.DEFAULT_PROVIDER if provider is None else provider,model),
            'effort':validate_effort(registry.DEFAULT_PROVIDER if provider is None else provider,effort),
            'agent':{'project_id':None,'state':None,'detail':'','reason':None,'turns':0,'active_s':0.0,'workspaces':{}}}


def role(task):
    """The task's role; agent tasks saved before the Orchestrator have none and run as plain agent tasks."""
    return task.get('role')


def brief(value):
    if not isinstance(value,str) or not value.strip() or len(value)>MAX_BRIEF_CHARS:
        raise ValueError('A subagent brief must contain 1–6,000 characters.')
    return value.strip()


def validate_access(value):
    if value not in ACCESS:raise ValueError(READ_ONLY_TEAM)
    return value


def child(parent, *, role, brief_text, provider, model, team_id, member_id, effort=None, access='read'):
    """A subagent row (orchestration.md): a normal agent task with the child fields. Scope is attached by the caller.
    Every member reads only."""
    if role not in TEAM_ROLES:raise ValueError(READ_ONLY_TEAM)
    text=brief(brief_text)
    label=role.replace('_',' ').capitalize()+': '+' '.join(text.split())
    task=create(label if len(label)<=160 else label[:159]+'…',provider=provider,model=model,effort=effort,
                token_budget=parent.get('token_budget'))
    task.update(role=role,brief=text,access=validate_access(access),parent_task_id=parent['id'],
                team_id=team_id,member_id=member_id)
    return task


def imported(name):
    """An earlier-mode review row for runs and plans migrated from schema version 2 (saved data, never shown)."""
    return {'id':uuid.uuid4().hex,'title':title(name),'mode':'review','specialist_limit':6,'draft':'',
            'token_budget':budget.DEFAULT_BUDGET,'thread':[],'pending':None,'run_id':None,'run_ids':[],'error':'','error_status':None}


def validate_agent(task):
    """Shape checks for the agent fields; scope contents are validated by scope.validate at the boundary."""
    agent=task.get('agent')
    if task.get('kind')!=KIND or not isinstance(agent,dict) or agent.get('project_id') is not None:raise ValueError()
    if agent.get('state') is not None and agent['state'] not in AGENT_STATES:raise ValueError()
    if type(agent.get('turns',0)) is not int or not isinstance(agent.get('workspaces',{}),dict):raise ValueError()
    if not isinstance(agent.get('active_s',0.0),(int,float)) or isinstance(agent.get('active_s'),bool):raise ValueError()
    validate_provider(provider(task))
    if task.get('role') is not None and task['role'] not in ROLES:raise ValueError()
    if task.get('parent_task_id') is not None:
        if task.get('role') not in TEAM_ROLES or task.get('access') not in ACCESS:raise ValueError()
        brief(task.get('brief'))
        if any(not isinstance(task.get(k),str) or not task[k] for k in ('parent_task_id','team_id','member_id')):raise ValueError()
    elif any(task.get(k) is not None for k in CHILD_FIELDS):raise ValueError()
    # A saved model only needs the registry's name shape: the runtime checks it against the provider at run time, so a
    # model a provider no longer offers fails that turn instead of hiding the whole saved task.
    model=task.get('model')
    if model is not None and (not isinstance(model,str) or not SAVED_MODEL.match(model)):raise ValueError()
    effort=task.get('effort')
    if effort is not None and (not isinstance(effort,str) or not SAVED_EFFORT.match(effort)):raise ValueError()
    if task.get('scope') is not None and not isinstance(task['scope'],dict):raise ValueError()
    if task.get('archived_at') is not None and not isinstance(task['archived_at'],str):raise ValueError()
    if task.get('scope_approval') is not None and not isinstance(task['scope_approval'],dict):raise ValueError()


def validate(task, identity):
    try:
        if not isinstance(task,dict) or task['id']!=identity:raise ValueError()
        validate_mode(task.get('mode'))
        validate_agent(task)
        title(task['title']);budget.validate(task.get('token_budget'));draft_text(task.get('draft',''))
        if not isinstance(task['thread'],list) or not isinstance(task['run_ids'],list):raise ValueError()
        for message in task['thread']:
            if (not isinstance(message,dict) or message.get('role') not in ('user','assistant')
                    or not isinstance(message.get('text'),str)):
                raise ValueError()
        if not isinstance(task.get('error',''),str):raise ValueError()
        status=task.get('error_status')
        if status is not None and (not isinstance(status,str) or status not in FINISHED_STAGES):raise ValueError()
        if any(not isinstance(r,str) or not r for r in task['run_ids']):raise ValueError()
        if task['run_id'] is not None and task['run_id'] not in task['run_ids']:raise ValueError()
        pending=task['pending']
        if pending is not None:
            if not isinstance(pending,dict) or not isinstance(pending.get('id'),str) or not pending['id'].strip():
                raise ValueError()
    except (KeyError,TypeError,ValueError):
        raise ValueError('Saved task is unavailable. Preserve app data before recovery.') from None
    return task


def selected(collection):
    """The selected task of a collection (`{tasks, selected_task_id}`), or None when none is selected."""
    if not isinstance(collection.get('tasks',{}),dict):
        raise ValueError('Saved task list is unavailable. Preserve app data before recovery.')
    identity=collection.get('selected_task_id')
    if identity is None:return None
    if not isinstance(identity,str):
        raise ValueError('Saved task selection is unavailable. Preserve app data before recovery.')
    return validate(collection.get('tasks',{}).get(identity),identity)


def fingerprint(plan):
    return hashlib.sha256(json.dumps(plan,sort_keys=True,separators=(',',':')).encode()).hexdigest()


# -- the version 2 migration ------------------------------------------------------------------------

def migrate(state, storage):
    """Move legacy ownership once; never rewrite approval or artifact contents. The rows it makes stay in the saved
    projects and are never shown."""
    state.update(version=3,active_task_id=None,error_task_id=None)
    for project in state['projects'].values():
        project.update(tasks={},selected_task_id=None,imported_plan_owners={},imported_plan_states={})
        run_owners={}
        for run_id in project['run_ids']:
            try:
                if not isinstance(run_id,str) or Path(run_id).name!=run_id:raise ValueError('Invalid run ID')
                run_path=storage/'runs'/run_id/'run.json'
                if run_path.resolve().parent!=storage/'runs'/run_id:raise ValueError('Relocated run')
                record=json.loads(run_path.read_text())
                goal=record.get('goal','Imported review') if isinstance(record,dict) else 'Imported review'
            except (OSError,ValueError):goal='Imported review'
            task=imported(goal[:160] if isinstance(goal,str) and goal.strip() else 'Imported review')
            task.update(run_id=run_id,run_ids=[run_id])
            project['tasks'][task['id']]=task;run_owners[run_id]=task
        pending=project['pending']
        pending_owner=None
        if pending:
            pending_owner=run_owners.get(pending.get('run_id')) if pending.get('kind')=='revision' else None
            if pending_owner is None:
                goal=pending.get('goal','Imported task')
                pending_owner=imported(goal[:160] if isinstance(goal,str) and goal.strip() else 'Imported task')
                project['tasks'][pending_owner['id']]=pending_owner
            pending_owner['pending']=pending
            project['imported_plan_owners'][pending['id']]={'task_id':pending_owner['id'],'fingerprint':fingerprint(pending)}
            project['imported_plan_states'][pending['id']]='live'
        selected_owner=pending_owner or run_owners.get(project['run_id'])
        project['selected_task_id']=selected_owner['id'] if selected_owner else None
        if state.get('active_project_id')==project['id']:
            active_owner=run_owners.get(state.get('active_run_id')) or pending_owner
            state['active_task_id']=active_owner['id'] if active_owner else None
        if state.get('error_project_id')==project['id']:
            state['error_task_id']=state['active_task_id'] or (selected_owner['id'] if selected_owner else None)
            error_owner=project['tasks'].get(state['error_task_id'])
            if error_owner and state.get('error'):
                error_owner.update(error=state['error'],error_status='failed')
        for entry in state['usage']:
            task=run_owners.get(entry.get('run_id'))
            if task and entry.get('project_id')==project['id']:
                if 'task_id' in entry:entry['assignment_id']=entry['task_id']
                entry['task_id']=task['id']
        project.update(run_id=None,run_ids=[],pending=None)
    return state
