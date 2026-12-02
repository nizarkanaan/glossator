"""A researcher's review history for one imported run of a frozen experiment plan."""
import json

import experiment_runs
import idea_briefs
from timeutil import iso_time


ASSESSMENTS = ('supported', 'mixed', 'not_supported', 'inconclusive')
DECISIONS = ('advance', 'narrow', 'repeat', 'stop')
NOTE_LIMIT = 4000


def _review_fields(params):
    assessment, decision = params.get('assessment'), params.get('decision')
    if assessment not in ASSESSMENTS:
        raise ValueError('Choose how the observed results compare with the prediction.')
    if decision not in DECISIONS:
        raise ValueError('Choose a next step for this idea.')
    review = {'assessment': assessment, 'decision': decision}
    for key in ('reason', 'uncertainty', 'deviations'):
        value = params.get(key, '')
        if not isinstance(value, str) or len(value) > NOTE_LIMIT:
            raise ValueError('Keep the %s within %d characters.' % (key, NOTE_LIMIT))
        if key == 'reason' and not value.strip():
            raise ValueError('Record a reason for this decision.')
        try:
            value.encode('utf-8')
        except UnicodeEncodeError:
            raise ValueError('Use valid Unicode in the %s.' % key) from None
        review[key] = value
    return review


def _history(path):
    idea_briefs._unlinked(path.parent, path)
    try:
        saved = json.loads(path.read_text(encoding='utf-8'))
    except FileNotFoundError:
        return []
    if (not isinstance(saved, dict) or type(saved.get('v')) is not int or saved['v'] != 1
            or not isinstance(saved.get('reviews'), list)):
        raise ValueError('The saved result comparison has an unsupported format.')
    for number, entry in enumerate(saved['reviews'], 1):
        if (not isinstance(entry, dict) or type(entry.get('revision')) is not int or entry['revision'] != number
                or not isinstance(entry.get('created_at'), str) or not entry['created_at']
                or not {'uncertainty', 'deviations'} <= entry.keys()):
            raise ValueError('The saved result comparison history is incomplete.')
        _review_fields(entry)
    return saved['reviews']


def _open(app, params):
    protocol, directory = experiment_runs._origin(app, params)
    run_id = params.get('run_id')
    if not isinstance(run_id, str) or not experiment_runs.RUN_ID.fullmatch(run_id):
        raise ValueError('Select an imported run of this protocol version.')
    filename = run_id + '.json'
    run = experiment_runs._read_run(directory / filename)
    history_path = directory / 'reviews' / filename
    return history_path, {'protocol': protocol, 'run': run, 'reviews': _history(history_path)}


def experiment_result_get(app, params):
    with app.lock:
        _, comparison = _open(app, params)
        return comparison


def experiment_result_save(app, params):
    with app.lock:
        path, comparison = _open(app, params)
        reviews = comparison['reviews']
        revision = params.get('revision')
        if type(revision) is not int or revision != len(reviews):
            raise ValueError('This comparison changed. Reload it before saving your decision.')
        review = _review_fields(params)
        review.update(revision=revision + 1, created_at=iso_time(app.scheduler.clock()))
        reviews.append(review)
        idea_briefs._write(path, {'v': 1, 'reviews': reviews})
        return comparison


METHODS = {handler.__name__: handler for handler in (experiment_result_get, experiment_result_save)}
