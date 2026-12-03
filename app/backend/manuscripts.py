"""In-app Manuscript Studio: bind reviewed evidence, edit sections, audit live, and export submission bundles."""
import json
from pathlib import Path
import re
import tempfile
import zipfile

import experiment_plans
import experiment_runs
import idea_briefs
import manuscript_drafting
import manuscript_review
import result_comparisons
import run_exhibits
import scheduler
import writing_packets
from research import manuscript_templates, paragraph_audit, writing_packet
from timeutil import iso_time


def _folder(app, task_id):
    if not isinstance(task_id, str) or not scheduler.IDENTIFIER.fullmatch(task_id):
        raise ValueError('Unknown task.')
    task = app.scheduler._research_root(task_id)
    root = Path(app.events.root)
    task_dir = root / task_id
    folder = task_dir / 'manuscript'
    idea_briefs._unlinked(root, task_dir, folder)
    return task, folder


def _slug(title):
    return re.sub(r'[^a-z0-9]+', '-', (title or '').lower()).strip('-')[:60].strip('-') or 'manuscript'


def _available_sources(app, task):
    """List reviewed runs (grouped with sibling runs of the same frozen version) available to bind."""
    task_id = task['id']
    briefs_dir = Path(app.events.root) / task_id / 'idea-briefs'
    idea_briefs._unlinked(briefs_dir)
    if not briefs_dir.is_dir():
        return []
    items = []
    for brief_path in sorted(briefs_dir.glob('*.json')):
        if not scheduler.BLOB_ID.fullmatch(brief_path.stem):
            continue
        try:
            brief = idea_briefs._read(brief_path)
            _, plan = experiment_plans._load(brief_path)
        except (OSError, ValueError):
            continue
        for version in plan.get('versions') or []:
            number = version.get('number')
            if type(number) is not int or number < 1:
                continue
            run_dir = Path(app.events.root) / task_id / 'experiment-runs' / brief['id'] / str(number)
            if run_dir.is_symlink() or not run_dir.is_dir():
                continue
            runs = []
            for run_path in sorted(run_dir.glob('*.json')):
                if not experiment_runs.RUN_ID.fullmatch(run_path.stem):
                    continue
                try:
                    run = experiment_runs._read_run(run_path)
                    reviews = result_comparisons._history(run_dir / 'reviews' / (run['id'] + '.json'))
                except (OSError, ValueError):
                    continue
                runs.append((run, reviews[-1] if reviews else None))
            runs.sort(key=lambda pair: (pair[0]['imported_at'], pair[0]['id']), reverse=True)
            for run, latest in runs:
                if latest is None:
                    continue
                siblings = [
                    {'id': other['id'], 'status': other['status'], 'summary': other['summary']}
                    for other, _ in runs if other['id'] != run['id']
                ]
                items.append({
                    'brief_id': brief['id'],
                    'question': brief['question'],
                    'version': number,
                    'run_id': run['id'],
                    'run_status': run['status'],
                    'run_summary': run['summary'],
                    'revision': latest['revision'],
                    'assessment': latest['assessment'],
                    'decision': latest['decision'],
                    'siblings': siblings,
                })
    return items


def _build_bound_packet(app, task_id, binding):
    """Build the exact writing packet files and ledger for a validated binding. Caller holds app.lock."""
    target = {
        'task_id': task_id,
        'brief_id': binding['brief_id'],
        'version': binding['version'],
        'run_id': binding['run_id'],
    }
    history_path, comparison = result_comparisons._open(app, target)
    if not comparison['reviews']:
        raise ValueError('Save a review on this run before binding it to a manuscript.')
    review = comparison['reviews'][-1]
    revision = binding.get('revision')
    if type(revision) is not int or revision != review['revision']:
        raise ValueError('The saved review changed. Re-select the latest review revision before binding.')
    task, brief_path, brief = idea_briefs._open(app, target)
    saved = writing_packets._saved_corpus(brief_path.parent.parent, task['id'])
    cells, bibliography, citation_meta = writing_packets._sources(brief['evidence'], saved)
    protocol, run = comparison['protocol'], comparison['run']
    run_dir = history_path.parent.parent
    exhibits = run_exhibits.load_for_export(run_dir, run)
    extra_ids = binding.get('extra_run_ids') or None
    extra_runs = writing_packets._extra_runs(run_dir, run['id'], extra_ids)
    files = writing_packet.packet_files(
        brief['question'], cells, protocol, run, review, bibliography, exhibits,
        citation_meta=citation_meta, extra_runs=extra_runs,
    )
    ledger = json.loads(files['evidence-map.json'])
    return files, ledger


def _quick_refs(ledger, fmt):
    citations = []
    seen_bib = set()
    for cell in ledger.get('literature') or []:
        key = cell.get('bibtex_key')
        if not key or key in seen_bib or 'retracted' in (cell.get('retraction'), cell.get('current_retraction')):
            continue
        seen_bib.add(key)
        pid = cell.get('paper_id') or ''
        if fmt == 'latex':
            insert = '\\cite{%s}' % key
        elif pid.startswith('doi:'):
            insert = '[%s](https://doi.org/%s)' % (cell.get('title') or cell['ref'], pid[4:])
        elif pid.startswith('arXiv:'):
            insert = '[%s](https://arxiv.org/abs/%s)' % (cell.get('title') or cell['ref'], pid[6:])
        else:
            insert = '[%s]' % cell['ref']
        citations.append({
            'ref': cell['ref'],
            'bibtex_key': key,
            'title': cell.get('title') or '',
            'year': cell.get('year'),
            'insert': insert,
        })

    measurements = []
    exhibits = []
    if ledger.get('runs'):
        for entry in ledger['runs']:
            for m in entry['run'].get('measurements') or []:
                amount = str(m['value']) + (' ' + m['unit'] if m['unit'] else '')
                measurements.append({
                    'ref': m['ref'],
                    'name': m['name'],
                    'amount': amount,
                    'output': m['output'],
                    'run_status': entry['run']['status'],
                    'insert': '%s was %s [%s].' % (m['name'], amount, m['ref']),
                })
            for ex in entry.get('exhibits') or []:
                exhibits.append(_exhibit_ref(ex, fmt))
    else:
        for m in (ledger.get('run') or {}).get('measurements') or []:
            amount = str(m['value']) + (' ' + m['unit'] if m['unit'] else '')
            measurements.append({
                'ref': m['ref'],
                'name': m['name'],
                'amount': amount,
                'output': m['output'],
                'run_status': ledger['run']['status'],
                'insert': '%s was %s [%s].' % (m['name'], amount, m['ref']),
            })
        for ex in ledger.get('exhibits') or []:
            exhibits.append(_exhibit_ref(ex, fmt))
    return {'citations': citations, 'measurements': measurements, 'exhibits': exhibits}


def _exhibit_ref(ex, fmt):
    if fmt == 'latex' and ex['kind'] == 'figure':
        insert = (
            '\\begin{figure}[t]\n\\centering\n'
            '\\includegraphics[width=\\linewidth]{%s}\n'
            '\\caption{%s}\n\\end{figure}'
        ) % (ex['path'], ex['caption'])
    elif fmt == 'markdown' and ex['kind'] == 'figure':
        insert = '![%s](%s) [%s]' % (ex['caption'], ex['path'], ex['ref'])
    else:
        insert = '%s [%s]' % (ex['caption'], ex['ref'])
    return {'ref': ex['ref'], 'kind': ex['kind'], 'path': ex['path'], 'caption': ex['caption'], 'insert': insert}


def _audit_manuscript(manuscript, ledger, *, has_bibliography=False):
    tpl = manuscript_templates.get_template(manuscript['template'])
    has_text = any((s.get('body') or '').strip() for s in manuscript.get('sections') or ())
    if not has_text:
        return {
            'format': tpl['format'],
            'sections': [],
            'figures': [],
            'summary': {'total_claims': 0, 'traced': 0, 'needs_review': 0, 'figures_checked': 0, 'missing_figures': 0},
        }
    source = manuscript_templates.render_manuscript(manuscript, has_bibliography=has_bibliography)
    return paragraph_audit.audit_draft(ledger, source, kind=tpl['format'])


def _load(folder):
    path = folder / 'manuscript.json'
    idea_briefs._unlinked(path)
    if not path.exists():
        return None
    record = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(record, dict) or record.get('v') != 1:
        raise ValueError('The saved manuscript has an unsupported format.')
    return record


def _save(folder, record):
    path = folder / 'manuscript.json'
    idea_briefs._write(path, record)


def _public_view(app, task, folder, manuscript, files, ledger):
    tpl = manuscript_templates.get_template(manuscript['template'])
    has_bib = 'references.bib' in files
    audit = _audit_manuscript(manuscript, ledger, has_bibliography=has_bib)
    sug = manuscript_drafting.suggestion(app, task, folder, ledger)
    referee = manuscript_review.referee_status(app, task, folder)
    rebuttals = manuscript_review.load_rebuttals(folder)
    rebuttal_draft = manuscript_review.rebuttal_draft_status(app, task, folder, ledger)
    rival = manuscript_review.pick_rival_provider(app, task)
    return {
        'manuscript': manuscript,
        'audit': audit,
        'refs': _quick_refs(ledger, tpl['format']),
        'suggestion': sug,
        'referee': referee,
        'rival_provider': rival['provider'],
        'rebuttals': rebuttals,
        'rebuttal_draft': rebuttal_draft,
        'available': _available_sources(app, task),
        'templates': manuscript_templates.list_templates(),
    }


def manuscript_get(app, params):
    with app.lock:
        task, folder = _folder(app, params.get('task_id'))
        available = _available_sources(app, task)
        templates = manuscript_templates.list_templates()
        record = _load(folder)
        if record is None:
            rival = manuscript_review.pick_rival_provider(app, task)
            return {
                'manuscript': None,
                'audit': None,
                'refs': None,
                'suggestion': {'status': 'idle', 'section_id': None, 'body': None, 'error': '',
                               'manuscript_revision': None, 'audit_summary': None},
                'referee': {'status': 'idle', 'provider': None, 'model': None, 'manuscript_revision': None,
                            'report': None, 'error': '', 'created_at': None},
                'rival_provider': rival['provider'],
                'rebuttals': {'v': 1, 'items': []},
                'rebuttal_draft': {'status': 'idle', 'item_id': None, 'response': None, 'error': '',
                                   'audit_summary': None},
                'available': available,
                'templates': templates,
            }
        files, ledger = _build_bound_packet(app, task['id'], record['binding'])
        return _public_view(app, task, folder, record, files, ledger)


def manuscript_bind(app, params):
    with app.lock:
        task, folder = _folder(app, params.get('task_id'))
        template_id = params.get('template') or 'neurips_latex'
        manuscript_templates.get_template(template_id)
        extra_ids = params.get('extra_run_ids') or []
        binding = {
            'brief_id': params.get('brief_id'),
            'version': params.get('version'),
            'run_id': params.get('run_id'),
            'revision': params.get('revision'),
            'extra_run_ids': extra_ids,
        }
        files, ledger = _build_bound_packet(app, task['id'], binding)
        existing = _load(folder)
        sections = manuscript_templates.default_sections(template_id, existing['sections'] if existing else None)
        title = existing['title'] if existing else (task.get('title') or ledger.get('question') or 'Untitled Manuscript')
        authors = existing['authors'] if existing else []
        revision = (existing['revision'] + 1) if existing else 1
        record = {
            'v': 1,
            'revision': revision,
            'updated_at': iso_time(app.scheduler.clock()),
            'template': template_id,
            'title': title[:manuscript_templates.MAX_TITLE_CHARS],
            'authors': authors,
            'sections': sections,
            'binding': binding,
            'run_count': len(ledger['runs']) if ledger.get('runs') else 1,
        }
        _save(folder, record)
        manuscript_drafting.clear(folder)
        return _public_view(app, task, folder, record, files, ledger)


def manuscript_save(app, params):
    with app.lock:
        task, folder = _folder(app, params.get('task_id'))
        existing = _load(folder)
        if existing is None:
            raise ValueError('Bind a reviewed run before saving the manuscript.')
        revision = params.get('revision')
        if type(revision) is not int or revision != existing['revision']:
            raise ValueError('The manuscript changed. Reload it before saving.')
        template_id = params.get('template') or existing['template']
        manuscript_templates.get_template(template_id)
        title, authors, sections = manuscript_templates.validate_manuscript_fields(
            params.get('title'), params.get('authors', []), params.get('sections'),
        )
        if template_id != existing['template'] and params.get('sections') is None:
            sections = manuscript_templates.default_sections(template_id, existing['sections'])
        files, ledger = _build_bound_packet(app, task['id'], existing['binding'])
        record = dict(
            existing,
            revision=revision + 1,
            updated_at=iso_time(app.scheduler.clock()),
            template=template_id,
            title=title,
            authors=authors,
            sections=sections,
        )
        _save(folder, record)
        return _public_view(app, task, folder, record, files, ledger)


def manuscript_section_suggest(app, params):
    with app.lock:
        task, folder = _folder(app, params.get('task_id'))
        existing = _load(folder)
        if existing is None:
            raise ValueError('Bind a reviewed run before drafting a section.')
        revision = params.get('revision')
        if type(revision) is not int or revision != existing['revision']:
            raise ValueError('Save your manuscript edits before requesting an assistant draft.')
        section_id = params.get('section_id')
        section = next((s for s in existing['sections'] if s['id'] == section_id), None)
        if section is None:
            raise ValueError('Select a valid manuscript section.')
        mode = params.get('mode') or 'draft'
        if mode not in ('draft', 'revise'):
            raise ValueError('Choose draft or revise mode.')
        files, ledger = _build_bound_packet(app, task['id'], existing['binding'])
        flagged = []
        if mode == 'revise' and section['body'].strip():
            tpl = manuscript_templates.get_template(existing['template'])
            try:
                sec_audit = paragraph_audit.audit_draft(ledger, section['body'], kind=tpl['format'])
                for sec in sec_audit.get('sections') or []:
                    for claim in sec.get('claims') or []:
                        if claim.get('status') != 'traced':
                            flagged.append({'text': claim['text'], 'reason': claim['reason']})
                for fig in sec_audit.get('figures') or []:
                    if fig.get('status') != 'matched':
                        flagged.append({'figure': fig['path'], 'reason': fig['reason']})
            except ValueError:
                flagged = []
        sug = manuscript_drafting.start(
            app, task, folder, existing, section, ledger, mode=mode, flagged_claims=flagged,
        )
        return {'suggestion': sug}


def manuscript_export_bundle(app, params):
    with app.lock:
        task, folder = _folder(app, params.get('task_id'))
        existing = _load(folder)
        if existing is None:
            raise ValueError('Bind a reviewed run and write your manuscript before exporting.')
        revision = params.get('revision')
        if type(revision) is not int or revision != existing['revision']:
            raise ValueError('The saved manuscript changed before export. Save or reload and try again.')
        files, ledger = _build_bound_packet(app, task['id'], existing['binding'])
        tpl = manuscript_templates.get_template(existing['template'])
        has_bib = 'references.bib' in files
        source = manuscript_templates.render_manuscript(existing, has_bibliography=has_bib)
        audit = _audit_manuscript(existing, ledger, has_bibliography=has_bib)
        readme = manuscript_templates.compile_readme(existing, has_bibliography=has_bib)
        entry_file = tpl['entry_file']
        suggested = '%s-submission-bundle.zip' % _slug(existing['title'])
    save = getattr(getattr(app, 'bridge', None), 'save_panel', None)
    if not callable(save):
        raise ValueError('Exporting needs the Glossator app window.')
    bundle = {
        entry_file: source,
        'audit-summary.json': json.dumps(audit, indent=2, ensure_ascii=False, allow_nan=False) + '\n',
        'README-compile.md': readme,
    }
    for key in ('references.bib', 'citation_map.json', 'figures/info.json'):
        if key in files:
            bundle[key] = files[key]
    for member, content in files.items():
        if member.startswith(('figures/', 'tables/')) and member not in bundle:
            bundle[member] = content
    with tempfile.NamedTemporaryFile(dir=app.storage, prefix='.submission-', suffix='.zip') as staged:
        with zipfile.ZipFile(staged, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
            for member, content in bundle.items():
                archive.writestr(member, content)
        staged.flush()
        answer = save(str(Path(staged.name).absolute()), suggested)
    if answer is True or isinstance(answer, dict) and answer.get('ok') is True:
        return {'saved': True, 'entry_file': entry_file, 'summary': audit['summary']}
    if isinstance(answer, dict) and answer.get('error') == 'cancelled':
        return {'saved': False}
    raise ValueError('Glossator could not save the submission bundle. Try exporting again.')


def manuscript_referee_start(app, params):
    """Run a rival-provider pre-submission Referee Report against the saved manuscript and Corpus."""
    with app.lock:
        task, folder = _folder(app, params.get('task_id'))
        existing = _load(folder)
        if existing is None:
            raise ValueError('Bind a reviewed run before requesting a referee report.')
        revision = params.get('revision')
        if type(revision) is not int or revision != existing['revision']:
            raise ValueError('Save your manuscript edits before requesting a referee report.')
        files, ledger = _build_bound_packet(app, task['id'], existing['binding'])
        has_bib = 'references.bib' in files
        audit = _audit_manuscript(existing, ledger, has_bibliography=has_bib)
        corpus = app.scheduler._corpus_load(task)
        ref = manuscript_review.start_referee(
            app, task, folder, existing, ledger, corpus, audit['summary'], iso_time(app.scheduler.clock()),
        )
        return {'referee': ref}


def manuscript_rebuttal_save(app, params):
    """Add or update one reviewer comment + audited author response in the Rebuttal Studio."""
    with app.lock:
        task, folder = _folder(app, params.get('task_id'))
        existing = _load(folder)
        if existing is None:
            raise ValueError('Bind a reviewed run before adding rebuttal items.')
        _, ledger = _build_bound_packet(app, task['id'], existing['binding'])
        store, item = manuscript_review.save_rebuttal_item(
            folder, ledger,
            item_id=params.get('item_id'),
            reviewer=params.get('reviewer') or '',
            comment=params.get('comment') or '',
            response=params.get('response') or '',
            status=params.get('status'),
            at=iso_time(app.scheduler.clock()),
        )
        return {'rebuttals': store, 'item': item}


def manuscript_rebuttal_delete(app, params):
    """Delete one rebuttal item from the Rebuttal Studio."""
    with app.lock:
        _, folder = _folder(app, params.get('task_id'))
        if _load(folder) is None:
            raise ValueError('No manuscript is bound for this task.')
        store = manuscript_review.delete_rebuttal_item(folder, params.get('item_id'))
        return {'rebuttals': store}


def manuscript_rebuttal_draft(app, params):
    """Run a protected read-only assistant turn to draft an audited rebuttal for one referee comment."""
    with app.lock:
        task, folder = _folder(app, params.get('task_id'))
        existing = _load(folder)
        if existing is None:
            raise ValueError('Bind a reviewed run before drafting a rebuttal.')
        item_id = params.get('item_id')
        store = manuscript_review.load_rebuttals(folder)
        item = next((x for x in store['items'] if x.get('id') == item_id), None)
        if item is None:
            raise ValueError('Select a saved referee comment before drafting a rebuttal.')
        _, ledger = _build_bound_packet(app, task['id'], existing['binding'])
        draft = manuscript_review.start_rebuttal_draft(app, task, folder, existing, ledger, item)
        return {'rebuttal_draft': draft}


def manuscript_rebuttal_export(app, params):
    """Export the point-by-point Rebuttal Letter as Markdown through the macOS save panel."""
    with app.lock:
        _, folder = _folder(app, params.get('task_id'))
        existing = _load(folder)
        if existing is None:
            raise ValueError('Bind a reviewed run before exporting a rebuttal.')
        store = manuscript_review.load_rebuttals(folder)
        markdown = manuscript_review.render_rebuttal_markdown(existing, store)
        suggested = 'rebuttal-%s.md' % _slug(existing['title'])
        count = len(store['items'])
    save = getattr(getattr(app, 'bridge', None), 'save_panel', None)
    if not callable(save):
        raise ValueError('Exporting needs the Glossator app window.')
    with tempfile.NamedTemporaryFile(dir=app.storage, prefix='.rebuttal-', suffix='.md', mode='w', encoding='utf-8') as staged:
        staged.write(markdown)
        staged.flush()
        answer = save(str(Path(staged.name).absolute()), suggested)
    if answer is True or isinstance(answer, dict) and answer.get('ok') is True:
        return {'saved': True, 'items': count, 'filename': suggested}
    if isinstance(answer, dict) and answer.get('error') == 'cancelled':
        return {'saved': False}
    raise ValueError('Glossator could not save the rebuttal letter. Try exporting again.')


METHODS = {
    fn.__name__: fn
    for fn in (
        manuscript_get, manuscript_bind, manuscript_save, manuscript_section_suggest, manuscript_export_bundle,
        manuscript_referee_start, manuscript_rebuttal_save, manuscript_rebuttal_delete,
        manuscript_rebuttal_draft, manuscript_rebuttal_export,
    )
}
