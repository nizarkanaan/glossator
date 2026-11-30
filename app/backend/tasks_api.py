"""Archive and delete tasks (docs/superpowers/specs/2026-11-20-archive-delete-design.md).

A working task is never archived or deleted. Deleting removes the task, its subagents and everything Glossator stored
for them inside app data: their events and outputs and their scratch folders. Usage records and the audit log stay.
"""
import shutil
from pathlib import Path

import time

from timeutil import iso_time

# `waiting_lock` no longer happens; a saved row that holds it still counts as working.
BUSY = ('queued', 'starting', 'running', 'waiting_lock', 'cancelling', 'paused_ask', 'paused_scope', 'paused_team')
WORKING = 'Stop this task first. A working task, or one waiting on you, cannot be archived or deleted.'


def _root_task(app, task_id):
    """The root agent task and the dict that holds it. Under app.lock."""
    if not isinstance(task_id, str) or not task_id:
        raise ValueError('Missing task_id.')
    task = app.store.task(task_id)
    if task.get('mode') != 'agent':
        raise ValueError('Only agent tasks can be archived or deleted.')
    if task.get('parent_task_id'):
        raise ValueError('Archive or delete the task this subagent belongs to.')
    return task, app.store.collection(task)


def _family(app, root):
    """The root task and its subagents. Under app.lock."""
    return [root] + [t for t in app.store.agent_tasks() if t.get('parent_task_id') == root['id']]


def _working(app, family):
    runs = getattr(app.scheduler, '_runs', {})
    return any(t['id'] in runs or (t.get('agent') or {}).get('state') in BUSY for t in family)


def task_archive(app, params):
    """`{task_id, archived}` -> `{archived}`. Archive hides a task from its mode's groups; restore brings it back."""
    archived = params.get('archived')
    if not isinstance(archived, bool):
        raise ValueError('archived must be true or false.')
    with app.lock:
        root, _ = _root_task(app, params.get('task_id'))
        if archived and _working(app, _family(app, root)):
            raise ValueError(WORKING)
        if archived:
            root['archived_at'] = iso_time(time.time())
        else:
            root.pop('archived_at', None)
        app.store.changed(root['id'])
    return {'archived': archived}


def task_delete_check(app, params):
    """`{task_id}` -> what deleting would remove: `{working, subagents, kind}`."""
    with app.lock:
        root, _ = _root_task(app, params.get('task_id'))
        family = _family(app, root)
        return {'working': _working(app, family), 'subagents': len(family) - 1, 'kind': root['kind']}


def _remove(folder, root):
    """Remove `folder` if it is a real directory inside `root`; links are removed, never followed."""
    folder, root = Path(folder), Path(root).resolve()
    if folder.is_symlink():
        folder.unlink()
        return
    if folder.is_dir() and root in folder.resolve().parents:
        shutil.rmtree(folder)


def task_delete(app, params):
    """`{task_id}` -> `{deleted}`: the IDs of the task and its subagents. Permanent."""
    with app.lock:
        root, _ = _root_task(app, params.get('task_id'))
        family = _family(app, root)
        if _working(app, family):
            raise ValueError(WORKING)
        ids = [t['id'] for t in family]
        for task in family:
            app.store.collection(task).pop(task['id'], None)
        research = app.state.get('research') or {}
        if research.get('selected_task_id') in ids:
            research['selected_task_id'] = None
        cache = getattr(app.scheduler, '_bibtex', None)
        if isinstance(cache, dict):
            cache.pop(root['id'], None)
        app.store.changed(root['id'])
    seq = getattr(app.events, '_seq', None)
    for task_id in ids:
        if isinstance(seq, dict):
            seq.pop(task_id, None)
        _remove(Path(app.events.root) / task_id, app.storage)
        _remove(app.storage / 'research-runs' / task_id, app.storage)
    return {'deleted': ids}


METHODS = {'task_archive': task_archive, 'task_delete_check': task_delete_check, 'task_delete': task_delete}
