"""Export one saved result review and the evidence behind it through the native save panel."""
import json
from pathlib import Path
import tempfile
import zipfile

import experiment_runs
import idea_briefs
import result_comparisons
import run_exhibits
from research import corpus, evidence, ideas, writing_packet
from scheduler import _record_bibtex


MAX_EXTRA_RUNS = 8


def _saved_corpus(folder, task_id):
    # Export is read-only. The scheduler's legacy recovery path can rebuild and save this cache.
    path = folder / 'corpus.json'
    idea_briefs._unlinked(path)
    if not path.is_file():
        return None
    try:
        saved = corpus.load(json.loads(path.read_text(encoding='utf-8')))
    except (FileNotFoundError, UnicodeDecodeError, json.JSONDecodeError):
        return None
    if saved is not None:
        corpus.ensure_selection_ids(saved, task_id)
    return saved


def _sources(items, saved):
    matches = [(item, ideas.corpus_match(item, saved)) for item in items]
    entries = {}
    citation_meta = {}
    cells = []
    withdrawn = {entry.get('selection_id') for item, entry in matches if item.get('retraction') == 'retracted'}
    for item, entry in matches:
        retraction = evidence.retraction_status({}, entry)
        cell = dict(item, current_retraction=retraction, bibtex_key=None)
        cells.append(cell)
        identifier = item.get('paper_id') or ''
        kind, _, identity = identifier.partition(':')
        field = {'doi': 'doi', 'arXiv': 'arxiv_id'}.get(kind)
        reference_id = kind.lower() + ':' + identity
        paper = entry.get('paper') or {}
        check = entry.get('check') or {}
        selected = entry.get('selection_id')
        # A Corpus entry can merge several bibliographic identities. Only cite a concrete one
        # that appears both in the selected cell and among the checker's confirmed references.
        if (not selected or selected in withdrawn or retraction == 'retracted' or not field or not identity
                or paper.get(field) != identity or check.get('status') != 'verified'
                or reference_id not in (check.get('refs') or [])):
            continue
        if selected not in entries:
            index = len(entries) + 1
            key = 'glossator%d' % index
            # The other identifier may have been added by a later Corpus merge.
            citation = dict(paper, doi=None, arxiv_id=None)
            citation[field] = identity
            entries[selected] = (key, _record_bibtex(citation, index))
            citation_meta[key] = {
                'authors': [a for a in (paper.get('authors') or []) if isinstance(a, str) and a.strip()],
                'venue': paper.get('venue') if isinstance(paper.get('venue'), str) else '',
                'abstract': paper.get('abstract') if isinstance(paper.get('abstract'), str) else '',
            }
        cell['bibtex_key'] = entries[selected][0]
    return cells, '\n\n'.join(bib for _, bib in entries.values()), citation_meta


def _extra_runs(run_dir, primary_id, raw_ids):
    if raw_ids is None:
        return []
    if not isinstance(raw_ids, list) or len(raw_ids) > MAX_EXTRA_RUNS:
        raise ValueError('Include up to %d additional runs from this protocol version.' % MAX_EXTRA_RUNS)
    seen = {primary_id}
    extras = []
    for run_id in raw_ids:
        if not isinstance(run_id, str) or not experiment_runs.RUN_ID.fullmatch(run_id):
            raise ValueError('Select valid imported runs from this protocol version.')
        if run_id in seen:
            raise ValueError('Choose distinct additional runs (excluding the primary run).')
        seen.add(run_id)
        extra_run = experiment_runs._read_run(run_dir / (run_id + '.json'))
        reviews = result_comparisons._history(run_dir / 'reviews' / (run_id + '.json'))
        extras.append({
            'run': extra_run,
            'review': reviews[-1] if reviews else None,
            'exhibits': run_exhibits.load_for_export(run_dir, extra_run),
        })
    return extras


def writing_packet_export(app, params):
    with app.lock:
        history_path, comparison = result_comparisons._open(app, params)
        if not comparison['reviews']:
            raise ValueError('Save a review before exporting the writing packet.')
        review = comparison['reviews'][-1]
        revision = params.get('revision')
        if type(revision) is not int or revision != review['revision']:
            raise ValueError('The saved review changed before the writing packet could be exported.')
        task, path, brief = idea_briefs._open(app, params)
        saved = _saved_corpus(path.parent.parent, task['id'])
        cells, bibliography, citation_meta = _sources(brief['evidence'], saved)
        protocol, run = comparison['protocol'], comparison['run']
        run_dir = history_path.parent.parent
        exhibits = run_exhibits.load_for_export(run_dir, run)
        extra_runs = _extra_runs(run_dir, run['id'], params.get('extra_run_ids'))
        question = brief['question']
    save = getattr(getattr(app, 'bridge', None), 'save_panel', None)
    if not callable(save):
        raise ValueError('Exporting needs the Glossator app window.')
    files = writing_packet.packet_files(question, cells, protocol, run, review, bibliography, exhibits,
                                        citation_meta=citation_meta, extra_runs=extra_runs)
    if extra_runs:
        name = 'writing-packet-v%d-%s-plus%d-r%d.zip' % (protocol['version'], run['id'][:8], len(extra_runs), revision)
    else:
        name = 'writing-packet-v%d-%s-r%d.zip' % (protocol['version'], run['id'][:8], revision)
    with tempfile.NamedTemporaryFile(dir=app.storage, prefix='.writing-', suffix='.zip') as staged:
        with zipfile.ZipFile(staged, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
            for member, content in files.items():
                archive.writestr(member, content)
        staged.flush()
        answer = save(str(Path(staged.name).absolute()), name)
    if answer is True or isinstance(answer, dict) and answer.get('ok') is True:
        return {'saved': True}
    if isinstance(answer, dict) and answer.get('error') == 'cancelled':
        return {'saved': False}
    raise ValueError('Glossator could not save the writing packet. Try exporting again.')


METHODS = {'writing_packet_export': writing_packet_export}
