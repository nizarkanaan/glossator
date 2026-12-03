"""Systematic-review & library workflows: Zotero/BibTeX reading-list import and PRISMA-S search logs."""
import json
from pathlib import Path
import re
import tempfile
import zipfile

from research import bibtex_import, prisma_log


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
    if answer is True or isinstance(answer, dict) and answer.get('ok') is True:
        return {
            'saved': True,
            'searches': dedup['total_search_calls'],
            'unique_papers': dedup['unique_papers_in_corpus'],
            'imported_records': dedup['imported_records'],
        }
    if isinstance(answer, dict) and answer.get('error') == 'cancelled':
        return {'saved': False}
    raise ValueError('Glossator could not save the PRISMA-S search log. Try exporting again.')


METHODS = {
    'corpus_import_bibtex': corpus_import_bibtex,
    'prisma_log_export': prisma_log_export,
}
