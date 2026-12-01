"""Researcher-edited drafts and immutable experiment protocol versions for a saved idea."""
import json

import experiment_plan_drafting
import idea_briefs
from research.experiment_plan import validate_fields
from timeutil import iso_time

# Match the editor's String.trim() when comparing ideas, retaining the original text in snapshots.
EDITOR_WHITESPACE = (' \t\n\v\f\r\u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005'
                     '\u2006\u2007\u2008\u2009\u200a\u2028\u2029\u202f\u205f\u3000\ufeff')


def _load(brief_path):
    parent = brief_path.parent.parent / 'experiment-plans'
    path = parent / brief_path.name
    idea_briefs._unlinked(parent, path)
    try:
        record = json.loads(path.read_text(encoding='utf-8'))
    except FileNotFoundError:
        return path, {'revision': 0, 'draft': None, 'versions': []}
    if not isinstance(record, dict) or record.get('v') != 1:
        raise ValueError('This experiment plan has an unsupported format.')
    return path, {key: record[key] for key in ('revision', 'draft', 'versions')}


def experiment_plan_get(app, params):
    with app.lock:
        task, brief_path, _ = idea_briefs._open(app, params)
        _, plan = _load(brief_path)
        try:
            suggestion = experiment_plan_drafting.suggestion(app, task, brief_path)
            if suggestion['status'] == 'completed':
                validate_fields(suggestion['fields'], complete=True)
        except (OSError, ValueError, KeyError, TypeError, RecursionError):
            # An unreadable assistant record or turn history must not hide the researcher's plan.
            suggestion = {'status': 'failed', 'fields': None, 'brief_revision': None,
                          'error': 'The saved assistant draft could not be read. You can still edit your plan.'}
        return {'plan': plan, 'suggestion': suggestion}


def experiment_plan_save(app, params):
    with app.lock:
        _, brief_path, brief = idea_briefs._open(app, params)
        path, plan = _load(brief_path)
        revision = params.get('revision')
        if type(revision) is not int or revision != plan['revision']:
            raise ValueError('The experiment plan changed. Reload it before saving.')
        brief_revision = params.get('brief_revision')
        if type(brief_revision) is not int or brief_revision != brief['revision']:
            raise ValueError('The idea brief changed. Review its current chosen idea before saving.')
        idea = brief['notes']
        chosen = idea.strip(EDITOR_WHITESPACE)
        if not chosen:
            raise ValueError('Save your chosen idea in the brief before planning an experiment.')

        freeze = params.get('freeze')
        rebase = params.get('rebase', False)
        if type(freeze) is not bool or type(rebase) is not bool:
            raise ValueError('Choose whether to save a draft or freeze a version.')
        if plan['draft'] and plan['draft']['idea'].strip(EDITOR_WHITESPACE) != chosen and not rebase:
            raise ValueError('The chosen idea changed. Review the saved draft and confirm that it fits the current idea.')

        fields = validate_fields(params.get('fields'), complete=freeze)
        draft = {'idea': idea, 'brief_revision': brief_revision, 'fields': fields}
        if freeze:
            version = dict(draft, number=len(plan['versions']) + 1, created_at=iso_time(app.scheduler.clock()))
            plan['versions'].append(version)
            plan['draft'] = None
        else:
            plan['draft'] = draft
        plan['revision'] += 1
        idea_briefs._write(path, dict(v=1, **plan))
        return {'plan': plan}


METHODS = {handler.__name__: handler for handler in (experiment_plan_get, experiment_plan_save,
                                                     experiment_plan_drafting.experiment_plan_suggest)}
