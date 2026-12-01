"""Researcher-owned idea briefs, stored alongside a root task's evidence table."""
import json
from pathlib import Path
import time
import uuid

import orchestrator
from research import ideas
import scheduler


DECISIONS = ('undecided', 'advance', 'narrow', 'park', 'stop')
MAX_NOTES = 10_000


def _unlinked(*paths):
    if any(path.is_symlink() for path in paths):
        raise ValueError('A research task file was replaced by a link.')


def _location(app, task_id):
    if not isinstance(task_id, str) or not scheduler.IDENTIFIER.fullmatch(task_id):
        raise ValueError('Unknown task.')
    task = app.scheduler._research_root(task_id)
    root = Path(app.events.root)
    folder = root / task_id
    briefs = folder / 'idea-briefs'
    _unlinked(root, folder, briefs)
    return task, briefs


def _read(path):
    _unlinked(path)
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except FileNotFoundError:
        raise ValueError('Unknown research idea brief.') from None


def _open(app, params):
    task, folder = _location(app, params.get('task_id'))
    brief_id = params.get('brief_id')
    if not isinstance(brief_id, str) or not scheduler.BLOB_ID.fullmatch(brief_id):
        raise ValueError('Unknown research idea brief.')
    path = folder / (brief_id + '.json')
    return task, path, _read(path)


def _write(path, brief):
    _unlinked(path)
    path.parent.mkdir(exist_ok=True, parents=True)
    scheduler._write_file(path, json.dumps(brief, ensure_ascii=False, separators=(',', ':')))


def _corpus(app, task):
    folder = app.events.root / task['id']
    _unlinked(folder / 'corpus.json', folder / 'events.jsonl')
    # A missing or unreadable legacy corpus may be rebuilt from member events.
    for member in app.store.agent_tasks():
        if member.get('parent_task_id') == task['id']:
            directory = app.events._task_dir(member['id'])
            _unlinked(directory, directory / 'events.jsonl')
    return app.scheduler._corpus_load(task)


def _view(brief, corpus):
    public = {k: v for k, v in brief.items() if k not in ('attempt', 'created_at')}
    public['evidence'] = [dict(item, current_retraction=ideas.current_retraction(item, corpus))
                          for item in brief['evidence']]
    return public


def idea_briefs(app, params):
    with app.lock:
        _, folder = _location(app, params.get('task_id'))
        records = [_read(path) for path in folder.glob('*.json') if scheduler.BLOB_ID.fullmatch(path.stem)]
        records.sort(key=lambda record: record['created_at'], reverse=True)
        return {'briefs': [{'id': b['id'], 'question': b['question']} for b in records]}


def idea_brief_create(app, params):
    with app.lock:
        task, folder = _location(app, params.get('task_id'))
        question = params.get('question')
        _unlinked(folder.parent / 'evidence.json')
        corpus = _corpus(app, task)
        selected = ideas.snapshot(app.scheduler._table_load(task['id']), corpus,
                                  question, params.get('cells'), params.get('table_revision'))
        brief = {'id': uuid.uuid4().hex, 'created_at': time.time_ns(), 'question': question.strip(),
                 'evidence': selected, 'suggestions': '', 'generation': 'ready', 'generation_error': '',
                 'decision': 'undecided', 'notes': '', 'revision': 1}
        _write(folder / (brief['id'] + '.json'), brief)
        return {'brief': _view(brief, corpus)}


def _reply_text(app, task_id, blocks):
    parts = []
    for block in blocks:
        text = block.get('text')
        if block.get('truncated'):
            blob_id = block.get('blob_id')
            if not isinstance(blob_id, str) or not scheduler.BLOB_ID.fullmatch(blob_id):
                return '', 'The complete reply could not be read.'
            path = app.events.root / task_id / 'blobs' / blob_id
            _unlinked(path.parent, path)
            if not path.is_file() or path.stat().st_size > scheduler.MAX_BLOB_BYTES:
                return '', 'The complete reply could not be read.'
            text = app.events.blob(task_id, blob_id)['text']
        if isinstance(text, str) and text.strip():
            parts.append(text)
    if not parts:
        return '', 'The turn completed without a final assistant reply.'
    return '\n\n'.join(parts), ''


def _outcome(app, task_id, attempt, *, final_block_only=False):
    """Replay only this submission, up to its first terminal status. Later turns may already have finished."""
    after = attempt['after_seq']
    _unlinked(app.events.root / task_id / 'events.jsonl')
    turn_id = None
    blocks = {}
    error = ''
    while True:
        page = app.events.read(task_id, after, 1000)
        for event in page['events']:
            data = event['data']
            if event['kind'] == 'message' and data.get('role') == 'user':
                if data.get('client_id') != attempt['client_id']:
                    return '', 'Generation was interrupted.'
                turn_id = attempt['turn_id'] = event['turn_id']
            elif turn_id and event['turn_id'] == turn_id:
                if event['kind'] == 'message' and data.get('role') == 'assistant' and data.get('final') is True:
                    # Claude emits one item per text block. Codex sends deltas followed by the completed item.
                    # A repeated completion replaces that item in place. Anonymous events are separate blocks.
                    blocks[event['item_id'] or event['seq']] = data
                elif event['kind'] == 'error':
                    error = data.get('message') or ''
            elif turn_id and event['kind'] == 'status':
                state = data.get('state')
                if state in ('idle', 'completed'):
                    if final_block_only and blocks:
                        return _reply_text(app, task_id, (next(reversed(blocks.values())),))
                    return _reply_text(app, task_id, blocks.values())
                if state in scheduler.TERMINAL:
                    if state in ('failed', 'budget_exhausted', 'time_limit') and error:
                        return '', error
                    return '', 'Generation ended (%s).' % state.replace('_', ' ')
        if page['complete']:
            return '', 'Generation was interrupted.'
        after = page['events'][-1]['seq']


def _refresh(app, task, path, brief):
    if brief['generation'] != 'running':
        return
    run = app.scheduler._runs.get(task['id'])
    attempt = brief['attempt']
    if run and run.client_id == attempt['client_id']:
        return
    reply, error = _outcome(app, task['id'], attempt)
    brief.update(suggestions=reply, generation='failed' if error else 'completed', generation_error=error)
    _write(path, brief)


def idea_brief_get(app, params):
    with app.lock:
        task, path, brief = _open(app, params)
        _refresh(app, task, path, brief)
        return {'brief': _view(brief, _corpus(app, task))}


def idea_brief_generate(app, params):
    with app.lock:
        task, path, brief = _open(app, params)
        _refresh(app, task, path, brief)
        if brief['generation'] not in ('ready', 'failed'):
            raise ValueError('This brief already has an active or completed generation.')
        corpus = _corpus(app, task)
        prompt = ideas.prompt(brief['question'], _view(brief, corpus)['evidence'])
        task_id = task['id']
        _unlinked(path.parent.parent / 'blobs')
        attempt = {'client_id': 'idea-brief-' + uuid.uuid4().hex, 'after_seq': app.events.last_seq(task_id)}
        running = dict(brief, attempt=attempt, generation='running', generation_error='')
        # Record the binding before scheduling. After a crash, reads can recover the exact turn without resubmission.
        _write(path, running)
        try:
            app.scheduler.submit(task_id, prompt, attempt['client_id'], idea_turn=orchestrator.IdeaTurn())
        except ValueError:
            _write(path, brief)
            raise
        return {'brief': _view(running, corpus)}


def idea_brief_challenge(app, params):
    with app.lock:
        task, path, _ = _open(app, params)
        text = params.get('text')
        if not isinstance(text, str) or not text.strip() or len(text) > 6000:
            raise ValueError('The challenge must contain 1 to 6,000 characters.')
        _unlinked(path.parent.parent / 'events.jsonl', path.parent.parent / 'blobs')
        return app.scheduler.submit(task['id'], text, params.get('client_id'),
                                    idea_turn=orchestrator.IdeaTurn(orchestrator.IDEA_CHALLENGE_RULE))


def idea_brief_save(app, params):
    with app.lock:
        task, path, brief = _open(app, params)
        _refresh(app, task, path, brief)
        revision = params.get('revision')
        if type(revision) is not int or revision != brief['revision']:
            raise ValueError('This brief changed. Reopen it before saving your edits.')
        decision, notes = params.get('decision'), params.get('notes')
        if decision not in DECISIONS:
            raise ValueError('Choose a research decision.')
        if not isinstance(notes, str) or len(notes) > MAX_NOTES:
            raise ValueError('Keep researcher notes within 10,000 characters.')
        corpus = _corpus(app, task)
        brief.update(decision=decision, notes=notes, revision=revision + 1)
        _write(path, brief)
        return {'brief': _view(brief, corpus)}


METHODS = {handler.__name__: handler for handler in
           (idea_briefs, idea_brief_create, idea_brief_get, idea_brief_generate, idea_brief_challenge, idea_brief_save)}
