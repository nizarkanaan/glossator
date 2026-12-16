"""Systematic-review & library workflows: Zotero/BibTeX reading-list import and PRISMA-S search logs."""
import json
from pathlib import Path
import re
import tempfile
import zipfile

from research import bibtex_import, fulltext, prisma_log


_SELECTION_ID_RE = re.compile(r'^[0-9a-f]{64}$')


def _slug(title):
    return re.sub(r'[^a-z0-9]+', '-', (title or '').lower()).strip('-')[:60].strip('-') or 'research'


def corpus_import_bibtex(app, params):
    """Import a user-selected .bib reading list into a research task's Corpus."""
    if not isinstance(params, dict) or set(params) != {'task_id', 'name', 'bibtex_text'}:
        raise ValueError('Select one BibTeX (.bib) file for this research task.')
    task_id, name, text = params.get('task_id'), params.get('name'), params.get('bibtex_text')
    if (not isinstance(task_id, str) or not task_id
            or not isinstance(name, str) or not name.lower().endswith('.bib')
            or len(name) > 255 or '/' in name or '\\' in name or '\x00' in name):
        raise ValueError('Select one UTF-8 BibTeX (.bib) file up to 2 MiB.')
    try:
        name.encode('utf-8')
    except UnicodeEncodeError:
        raise ValueError('Select one UTF-8 BibTeX (.bib) file up to 2 MiB.') from None
    parsed = bibtex_import.parse(text)
    if parsed['parsed'] == 0:
        raise ValueError('No readable BibTeX entries were found in this file.')
    result = app.scheduler.corpus_import(task_id, parsed['papers'], name)
    return dict(result, parsed=parsed['parsed'], skipped=parsed['skipped'], name=name)


def prisma_log_export(app, params):
    """Export a PRISMA-S search log ZIP (Markdown + JSON) through the native save panel."""
    if not isinstance(params, dict) or set(params) != {'task_id'}:
        raise ValueError('Select a research task to export its PRISMA-S search log.')
    log = app.scheduler.prisma_log(params['task_id'])
    save = getattr(getattr(app, 'bridge', None), 'save_panel', None)
    if not callable(save):
        raise ValueError('Exporting needs the Glossator app window.')
    markdown = prisma_log.to_markdown(log)
    payload = json.dumps(log, indent=2, ensure_ascii=False, allow_nan=False) + '\n'
    suggested = _slug(log['task'].get('title')) + '-prisma-s-log.zip'
    with tempfile.NamedTemporaryFile(dir=app.storage, prefix='.prisma-', suffix='.zip') as staged:
        with zipfile.ZipFile(staged, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr('prisma-s-log.md', markdown)
            archive.writestr('prisma-s-log.json', payload)
        staged.flush()
        answer = save(str(Path(staged.name).absolute()), suggested)
    dedup = log['deduplication']
    scr = log.get('screening') or {}
    if answer is True or isinstance(answer, dict) and answer.get('ok') is True:
        return {
            'saved': True,
            'searches': dedup['total_search_calls'],
            'unique_papers': dedup['unique_papers_in_corpus'],
            'imported_records': dedup['imported_records'],
            'included': scr.get('included', 0),
            'excluded': scr.get('excluded', 0),
        }
    if isinstance(answer, dict) and answer.get('error') == 'cancelled':
        return {'saved': False}
    raise ValueError('Glossator could not save the PRISMA-S search log. Try exporting again.')


def corpus_pdf_attach(app, params):
    """Attach PDFKit-extracted text from a user-selected local PDF to one Corpus paper."""
    if not isinstance(params, dict) or set(params) != {'task_id', 'selection_id', 'name', 'pdf_text'}:
        raise ValueError('Select one PDF file to attach to this paper.')
    task_id = params.get('task_id')
    selection_id = params.get('selection_id')
    name = params.get('name')
    pdf_text = params.get('pdf_text')
    if (not isinstance(task_id, str) or not task_id
            or not isinstance(selection_id, str) or not _SELECTION_ID_RE.fullmatch(selection_id)
            or not isinstance(name, str) or not name.lower().endswith('.pdf')
            or len(name) > 255 or '/' in name or '\\' in name or '\x00' in name
            or not isinstance(pdf_text, str) or len(pdf_text) > fulltext.MAX_TEXT):
        raise ValueError('Select one readable PDF file with extractable text.')
    try:
        name.encode('utf-8')
        pdf_text.encode('utf-8')
    except UnicodeEncodeError:
        raise ValueError('Select one readable PDF file with valid UTF-8 text.') from None
    return app.scheduler.corpus_pdf_attach(task_id, selection_id, name, pdf_text)


def corpus_pdf_remove(app, params):
    """Detach an attached local PDF from one Corpus paper."""
    if not isinstance(params, dict) or set(params) != {'task_id', 'selection_id'}:
        raise ValueError('Select a Corpus paper to remove its attached PDF.')
    task_id, selection_id = params.get('task_id'), params.get('selection_id')
    if not isinstance(task_id, str) or not task_id or not isinstance(selection_id, str) or not _SELECTION_ID_RE.fullmatch(selection_id):
        raise ValueError('Select a valid Corpus paper.')
    return app.scheduler.corpus_pdf_remove(task_id, selection_id)


def corpus_screen(app, params):
    """Record a PRISMA 2020 screening decision (include/exclude/unscreened + optional reason) on one Corpus paper."""
    if not isinstance(params, dict) or not {'task_id', 'selection_id', 'decision'}.issubset(params) or set(params) - {'task_id', 'selection_id', 'decision', 'reason'}:
        raise ValueError('Select a Corpus paper and screening decision.')
    task_id, selection_id = params.get('task_id'), params.get('selection_id')
    decision = params.get('decision')
    reason = params.get('reason', '')
    if (not isinstance(task_id, str) or not task_id
            or not isinstance(selection_id, str) or not _SELECTION_ID_RE.fullmatch(selection_id)
            or decision not in ('unscreened', 'include', 'exclude')
            or not isinstance(reason, str) or len(reason) > 240):
        raise ValueError('Provide a valid paper, decision, and short exclusion reason.')
    return app.scheduler.corpus_screen(task_id, selection_id, decision, reason)


def corpus_carry_forward(app, params):
    """Create a follow-up research task pre-populated with selected Corpus papers (and any attached local PDFs)."""
    allowed = {'task_id', 'paper_ids', 'title', 'provider', 'model', 'effort'}
    if not isinstance(params, dict) or not {'task_id', 'paper_ids', 'title'}.issubset(params) or set(params) - allowed:
        raise ValueError('Select papers and enter a title for the follow-up study.')
    task_id = params.get('task_id')
    paper_ids = params.get('paper_ids')
    title = params.get('title')
    if (not isinstance(task_id, str) or not task_id
            or not isinstance(title, str) or not title.strip() or len(title.strip()) > 200
            or not isinstance(paper_ids, list) or not (1 <= len(paper_ids) <= 50)
            or any(not isinstance(pid, str) or not _SELECTION_ID_RE.fullmatch(pid) for pid in paper_ids)):
        raise ValueError('Select 1 to 50 Corpus papers and enter a title up to 200 characters.')
    # Verify source task and selected paper IDs before creating a follow-up task.
    with app.scheduler.lock:
        src_task = app.store.task(task_id)
        if src_task.get('parent_task_id'):
            raise ValueError('Only research tasks have a corpus.')
        src_corpus = app.scheduler._corpus_load(src_task)
        available = {p.get('selection_id') for p in src_corpus['papers'] if p.get('selection_id')}
        if any(pid not in available for pid in paper_ids):
            raise ValueError('One of the selected papers is no longer in this task’s Corpus.')
        src_provider = src_task.get('provider')
        src_model = src_task.get('model')
        src_effort = src_task.get('effort')
    create_params = {'title': title.strip()}
    if params.get('provider'):
        create_params['provider'] = params['provider']
        if 'model' in params:
            create_params['model'] = params.get('model')
        if params.get('effort'):
            create_params['effort'] = params['effort']
    elif src_provider:
        # Inherit the parent study's provider/model/effort instead of silently switching providers.
        create_params['provider'] = src_provider
        if src_model is not None:
            create_params['model'] = src_model
        if src_effort is not None:
            create_params['effort'] = src_effort
    created = app.handle('agent_create', create_params)
    new_task_id = created['task_id']
    res = app.scheduler.corpus_carry_forward(task_id, new_task_id, paper_ids)
    return {
        'task_id': new_task_id,
        'carried': res['carried'],
        'title': title.strip(),
        'provider': create_params.get('provider'),
        'model': create_params.get('model'),
    }


METHODS = {
    'corpus_import_bibtex': corpus_import_bibtex,
    'prisma_log_export': prisma_log_export,
    'corpus_pdf_attach': corpus_pdf_attach,
    'corpus_pdf_remove': corpus_pdf_remove,
    'corpus_screen': corpus_screen,
    'corpus_carry_forward': corpus_carry_forward,
}
