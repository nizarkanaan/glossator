"""The saved app state, `state.json`: its schema, the migrations from earlier versions, and its atomic writer.

Earlier versions kept projects and their code tasks under `projects`; that key stays in the schema (empty for new
data) and the migrations still fill it, so an older `state.json` keeps loading. Nothing shows or runs those rows.
"""
import copy
import json
from pathlib import Path
import uuid

import tasks


def save(path, value):
    """Write `value` to `path` (state.json) as indented JSON, atomically.

    The whole document goes to `<name>.tmp` beside it first and then replaces the old file in one rename, so a crash
    leaves either the old state or the new one, never half a file. A symlink at either name is refused, never followed.
    """
    path = Path(path)
    if path.is_symlink():
        raise ValueError('symlink output is not allowed')
    temporary = path.with_name(path.name + '.tmp')
    if temporary.is_symlink():
        raise ValueError('symlink temporary output is not allowed')
    temporary.write_text(json.dumps(value, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    temporary.replace(path)


def empty_state():
    return {'version':4, 'projects':{}, 'selected_project_id':None,
            'threads':{'workspace':[]}, 'active':None, 'active_project_id':None,
            'active_run_id':None, 'active_task_id':None, 'error_task_id':None, 'error':'', 'error_project_id':None, 'usage':[],
            'connection':{'ready':False,'message':'Not checked yet'}}


def new_project(source):
    """A project row of the version 1 migration (read-only saved data)."""
    identity = uuid.uuid4().hex
    return {'id':identity,'name':Path(source).name,'source_path':str(source),
            'context_path':'docs/PROJECT_CONTEXT.md','thread':[], 'pending':None,
            'run_id':None,'run_ids':[], 'tasks':{},'selected_task_id':None, 'brief':'','priority':'normal','next_action':''}


def load(storage):
    path = storage/'state.json'
    if not path.exists():
        return empty_state()
    raw = path.read_bytes()
    old = json.loads(raw)
    if old.get('version') == 4:
        return old
    if old.get('version') == 3:
        backup(storage,3,raw)
        return add_token_budgets(old)
    if old.get('version') == 2:
        backup(storage,2,raw)
        return add_token_budgets(tasks.migrate(old,storage))
    if old.get('version') != 1:
        raise ValueError('Unsupported state schema version. Saved data was not changed.')
    # Exclusive creation keeps the first original backup across interrupted migrations.
    try:
        with (storage/'state.v1-backup.json').open('xb') as original_backup:
            original_backup.write(raw)
    except FileExistsError:
        pass
    state = empty_state()
    for key in ('active','error','usage','connection'):
        if key in old:
            state[key] = copy.deepcopy(old[key])
    state['threads']['workspace'] = old['threads']['workspace']
    if old.get('project_path'):
        project = new_project(old['project_path'])
        project.update(thread=old['threads']['project'],pending=old.get('pending'),run_id=old.get('run_id'))
        if project['pending']:
            project['pending']['project_id'] = project['id']
        if project['run_id']:
            project['run_ids'] = [project['run_id']]
        state['projects'][project['id']] = project
        state['selected_project_id'] = project['id']
        if state['active']:
            state.update(active_project_id=project['id'],active_run_id=project['run_id'])
        if state['error']:
            state['error_project_id'] = project['id']
        for entry in state['usage']:
            if entry.get('run_id') in project['run_ids']:
                entry['project_id'] = project['id']
    state['version']=2
    backup(storage,2,json.dumps(state,ensure_ascii=False).encode())
    return add_token_budgets(tasks.migrate(state,storage))


def add_token_budgets(state):
    """Version 4: tasks that existed before budgets have none; usage history is kept as-is."""
    for project in state.get('projects',{}).values():
        saved=project.get('tasks') if isinstance(project,dict) else None
        for task in (saved.values() if isinstance(saved,dict) else ()):
            if isinstance(task,dict):task['token_budget']=None
    state['version']=4
    return state


def backup(storage, version, raw):
    try:
        with (storage/('state.v'+str(version)+'-backup.json')).open('xb') as output:
            output.write(raw)
    except FileExistsError:
        pass
