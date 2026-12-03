"""Render portable writing materials from one reviewed idea, protocol and run. No file I/O."""
import json
import re


# Ordinary prose wraps in a Markdown reader. For identifiers, multiline passages or markup,
# use an indented literal block so a recorded value cannot introduce links, HTML or headings.
PLAIN_PROSE = re.compile(r"[^\W\d_][\w ,.?!;'%’()–—-]*")


def _block(value):
    text = str(value)
    if PLAIN_PROSE.fullmatch(text) and '_' not in text and 'www.' not in text.lower():
        return '> ' + text
    return '\n'.join('    ' + line for line in text.splitlines())


def _field(parts, label, value):
    parts.extend(['**' + label + '**', _block(value if value not in (None, '') else 'Not recorded.')])


def _idea(question, cells, protocol):
    parts = ['# Research idea']
    _field(parts, 'Question behind the brief', question)
    _field(parts, 'Chosen idea from the frozen protocol', protocol['idea'])
    _field(parts, 'Prediction', protocol['fields']['prediction'])
    parts += ['## Literature behind the idea',
              'Use each E identifier to find the paper, extracted values and recorded passages in `evidence-map.json`. '
              'Each passage belongs to the extraction directly above it. Check the original text before citing a correction.']
    if not cells:
        parts.append('No evidence cells were recorded in this brief.')
    for cell in cells:
        parts.append('### ' + cell['ref'])
        _field(parts, 'Paper', cell['title'])
        _field(parts, 'Paper identifier', cell['paper_id'] or cell['corpus_id'])
        if cell['year'] is not None:
            _field(parts, 'Year', cell['year'])
        _field(parts, 'Reviewed field', cell['column'])
        _field(parts, 'Source material for this row', cell['source_type'])
        if cell['sources']:
            _field(parts, 'Source databases', ', '.join(cell['sources']))
        _field(parts, 'Extraction status', cell['status'])
        _field(parts, 'Retraction status when selected', cell['retraction'])
        _field(parts, 'Current recorded retraction status', cell['current_retraction'])
        if 'retracted' in (cell['retraction'], cell['current_retraction']):
            parts.append('A source flagged this paper as retracted. Use it as context only.')
        if cell['bibtex_key']:
            _field(parts, 'Citation key in references.bib', cell['bibtex_key'])
        else:
            parts.append('No verified bibliography entry was included for this paper.')
        if cell['resolved'] is not None:
            _field(parts, 'Value recorded by the researcher', cell['resolved'])
        if not cell['values']:
            parts.append('No source passage was recorded for this cell.')
        for number, extraction in enumerate(cell['values'], 1):
            parts.append('#### Extraction ' + str(number))
            _field(parts, 'Extractor', extraction['provider'])
            _field(parts, 'Extracted value', extraction['value'])
            if extraction['quote']:
                _field(parts, 'Recorded passage', extraction['quote'])
            else:
                parts.append('No source passage was recorded for this extraction.')
    return '\n\n'.join(parts) + '\n'


def _archive_path(kind, filename, used):
    folder = 'figures' if kind == 'figure' else 'tables'
    base, dot, ext = filename.rpartition('.')
    if not dot:
        base, ext = filename, ''
    candidate = folder + '/' + filename
    index = 2
    while candidate.lower() in used:
        candidate = '%s/%s-%d.%s' % (folder, base, index, ext) if ext else '%s/%s-%d' % (folder, base, index)
        index += 1
    used.add(candidate.lower())
    return candidate


def _table_cell(value, limit=120):
    """Sanitize a value for a Markdown table cell so untrusted text stays inline plain text."""
    text = ' '.join(str(value or '').split())
    text = text.replace('|', '\\|').replace('<', '').replace('>', '').replace('`', "'").replace('[', '(').replace(']', ')')
    if len(text) > limit:
        text = text[:limit - 1].rstrip() + '…'
    return text or '—'


def _append_run_body(parts, run, review, exhibits, *, sublevel=False):
    h_sec = '### ' if sublevel else '## '
    h_item = '#### ' if sublevel else '### '
    for key, label in (('id', 'Run ID'), ('status', 'Status'), ('imported_at', 'Imported on'),
                       ('summary', 'Reported outcome'), ('data', 'Data'), ('code', 'Code'),
                       ('settings', 'Settings')):
        _field(parts, label, run[key])
    parts += [h_sec + 'Measurements',
              'Match each M identifier to its measurement in `evidence-map.json`. '
              'Use the exact output reference to locate the observation in the experiment workspace.']
    if not run['measurements']:
        parts.append('No measurements were reported for this attempt.')
    by_ref = {}
    for measurement in run['measurements']:
        by_ref[measurement['ref']] = measurement
        parts.append(h_item + measurement['ref'])
        _field(parts, 'Measurement', measurement['name'])
        value = str(measurement['value'])
        if measurement['unit']:
            value += ' ' + measurement['unit']
        _field(parts, 'Reported value', value)
        _field(parts, 'Output reference', measurement['output'])
    if run['outputs']:
        parts.append(h_sec + 'Recorded outputs')
        parts.extend(_block(output) for output in run['outputs'])
    if exhibits:
        parts += [h_sec + 'Figures and tables',
                  'Match each F or T identifier to its file in this packet and its entry in `evidence-map.json`. '
                  'Follow each linked M identifier to the measurement and output reference above.']
        for exhibit in exhibits:
            parts.append(h_item + exhibit['ref'])
            _field(parts, 'Kind', 'Figure' if exhibit['kind'] == 'figure' else 'Table')
            _field(parts, 'File', exhibit['path'])
            _field(parts, 'SHA-256', exhibit['sha256'])
            _field(parts, 'Caption', exhibit['caption'])
            linked = []
            for ref in exhibit['measurements']:
                metric = by_ref[ref]
                amount = str(metric['value']) + (' ' + metric['unit'] if metric['unit'] else '')
                linked.append('%s · %s · %s · %s' % (ref, metric['name'], amount, metric['output']))
            _field(parts, 'Linked measurements', '\n'.join(linked))
    parts.append(h_sec + 'Researcher’s saved interpretation')
    if review is None:
        parts.append('No saved review was recorded for this run.')
    else:
        _field(parts, 'Review revision', review['revision'])
        _field(parts, 'Saved on', review['created_at'])
        _field(parts, 'Assessment', review['assessment'].replace('_', ' ').capitalize())
        _field(parts, 'Decision', review['decision'].capitalize())
        for key, label in (('reason', 'Reason'), ('uncertainty', 'Uncertainty'), ('deviations', 'Protocol deviations')):
            _field(parts, label, review[key])


def _log(protocol, run, review, exhibits=(), runs_ledger=None):
    parts = ['# Experimental log']
    _field(parts, 'Frozen protocol version', protocol['version'])
    _field(parts, 'Protocol frozen on', protocol['created_at'])
    for key, label in (('baseline', 'Baseline'), ('comparison', 'Comparison and controls'),
                       ('prediction', 'Prediction'), ('measurement', 'Measurement and success criterion'),
                       ('stopping_rule', 'Stopping rule'), ('resources', 'Resource budget')):
        _field(parts, label, protocol['fields'][key])
    if not runs_ledger:
        parts.append('## Recorded attempt')
        _append_run_body(parts, run, review, exhibits, sublevel=False)
        return '\n\n'.join(parts) + '\n'
    parts.append('## Side-by-side run summary')
    parts.append('Use namespaced identifiers (`R1.M1`, `R2.M1`, `R1.F1`) to cite measurements and exhibits from a specific run.')
    rows = [
        '| Run | Run ID | Status | Measurements | Review | Summary |',
        '| --- | --- | --- | --- | --- | --- |',
    ]
    for entry in runs_ledger:
        r = entry['run']
        rev = entry.get('review')
        metrics = '; '.join(
            '%s: %s%s' % (m['name'], m['value'], ' ' + m['unit'] if m['unit'] else '')
            for m in r['measurements'][:4]
        )
        if len(r['measurements']) > 4:
            metrics += ' (+%d more)' % (len(r['measurements']) - 4)
        rev_text = (
            '%s · %s (r%d)' % (rev['assessment'].replace('_', ' ').capitalize(), rev['decision'].capitalize(), rev['revision'])
            if rev else 'Not reviewed'
        )
        rows.append('| %s | %s | %s | %s | %s | %s |' % (
            entry['ref'],
            _table_cell(r['id'][:12], 32),
            _table_cell(r['status'], 24),
            _table_cell(metrics, 140),
            _table_cell(rev_text, 60),
            _table_cell(r['summary'], 120),
        ))
    parts.append('\n'.join(rows))
    for index, entry in enumerate(runs_ledger):
        heading = '## Run %s (Primary)' % entry['ref'] if index == 0 else '## Run %s' % entry['ref']
        parts.append(heading)
        _append_run_body(parts, entry['run'], entry.get('review'), entry.get('exhibits') or (), sublevel=True)
    return '\n\n'.join(parts) + '\n'


def _citation_map(literature, citation_meta=None):
    """Build PaperOrchestra-compatible citation_map.json entries keyed by verified BibTeX key."""
    meta = citation_meta or {}
    entries = {}
    for cell in literature:
        key = cell.get('bibtex_key')
        if not key or 'retracted' in (cell.get('retraction'), cell.get('current_retraction')):
            continue
        entry = entries.get(key)
        if entry is None:
            extra = meta.get(key) or {}
            entry = {
                'title': cell['title'],
                'year': cell['year'],
                'paper_id': cell['paper_id'],
                'authors': list(extra.get('authors') or []),
                'venue': extra.get('venue') or '',
                'abstract': extra.get('abstract') or '',
                'refs': [],
                'quotes': [],
                'sources': [],
            }
            entries[key] = entry
        if cell['ref'] not in entry['refs']:
            entry['refs'].append(cell['ref'])
        for source in cell.get('sources') or []:
            if source not in entry['sources']:
                entry['sources'].append(source)
        for extraction in cell.get('values') or []:
            quote = (extraction.get('quote') or '').strip()
            if quote and quote not in entry['quotes']:
                entry['quotes'].append(quote)
    return entries


def _pack_exhibits(exhibits, by_ref, used_paths, attachments, prefix=''):
    records = []
    counts = {'figure': 0, 'table': 0}
    for item in exhibits:
        kind = item['kind']
        counts[kind] += 1
        local_ref = ('F%d' if kind == 'figure' else 'T%d') % counts[kind]
        ref = '%s.%s' % (prefix, local_ref) if prefix else local_ref
        path = _archive_path(kind, item['filename'], used_paths)
        refs = [('%s.%s' % (prefix, mref) if prefix else mref) for mref in item['measurements']]
        outputs = []
        for mref in refs:
            output = by_ref[mref]['output']
            if output not in outputs:
                outputs.append(output)
        record = {'ref': ref, 'kind': kind, 'path': path, 'filename': item['filename'],
                  'sha256': item['sha256'], 'bytes': item['bytes'], 'caption': item['caption'],
                  'measurements': refs, 'outputs': outputs}
        records.append(record)
        attachments[path] = item['content']
    return records


def packet_files(question, evidence, protocol, run, review, bibliography, exhibits=(), citation_meta=None, extra_runs=()):
    """Render fixed archive members with distinct IDs for paper evidence, run measurements and exhibits."""
    literature = []
    for number, item in enumerate(evidence, 1):
        cell = {key: item.get(key) for key in ('title', 'year', 'paper_id', 'corpus_id', 'column', 'source_type',
                                               'status', 'resolved', 'retraction', 'current_retraction', 'bibtex_key')}
        cell['ref'] = 'E%d' % number
        cell['sources'] = item.get('sources') or []
        cell['values'] = [{key: extraction.get(key) for key in ('provider', 'value', 'quote')}
                          for extraction in item.get('values', [])]
        literature.append(cell)
    measured_run = dict(run, measurements=[dict(item, ref='M%d' % number)
                                           for number, item in enumerate(run['measurements'], 1)])
    by_ref = {item['ref']: item for item in measured_run['measurements']}
    attachments = {}
    used_paths = {'idea_sparse.md', 'experimental_log.md', 'evidence-map.json', 'references.bib', 'citation_map.json'}
    exhibit_records = _pack_exhibits(exhibits, by_ref, used_paths, attachments)

    runs_ledger = None
    if extra_runs:
        seen_ids = {run['id']}
        r1_run = dict(run, measurements=[dict(item, ref='R1.M%d' % number)
                                         for number, item in enumerate(run['measurements'], 1)])
        r1_exhibits = [
            dict(rec, ref='R1.' + rec['ref'], measurements=['R1.' + m for m in rec['measurements']])
            for rec in exhibit_records
        ]
        runs_ledger = [{'ref': 'R1', 'run': r1_run, 'review': review, 'exhibits': r1_exhibits}]
        for index, extra in enumerate(extra_runs, 2):
            er = extra['run']
            if er['id'] in seen_ids:
                raise ValueError('Each run in a multi-run writing packet must be distinct.')
            seen_ids.add(er['id'])
            run_ref = 'R%d' % index
            ns_run = dict(er, measurements=[dict(item, ref='%s.M%d' % (run_ref, n))
                                            for n, item in enumerate(er['measurements'], 1)])
            ns_by_ref = {item['ref']: item for item in ns_run['measurements']}
            ns_exhibits = _pack_exhibits(extra.get('exhibits') or (), ns_by_ref, used_paths, attachments, prefix=run_ref)
            runs_ledger.append({'ref': run_ref, 'run': ns_run, 'review': extra.get('review'), 'exhibits': ns_exhibits})

    ledger = {'schema': 'glossator.writing-packet.v1', 'question': question, 'protocol': protocol,
              'literature': literature, 'run': measured_run, 'review': review}
    if exhibit_records:
        ledger['exhibits'] = exhibit_records
    if runs_ledger:
        ledger['runs'] = runs_ledger
    files = {'idea_sparse.md': _idea(question, literature, protocol),
             'experimental_log.md': _log(protocol, measured_run, review, exhibit_records, runs_ledger=runs_ledger),
             'evidence-map.json': json.dumps(ledger, indent=2, ensure_ascii=False, allow_nan=False) + '\n'}
    if bibliography:
        files['references.bib'] = bibliography
        cmap = _citation_map(literature, citation_meta)
        if cmap:
            files['citation_map.json'] = json.dumps(cmap, indent=2, ensure_ascii=False, allow_nan=False) + '\n'
    if runs_ledger:
        figures_info = [
            {'name': rec['path'].split('/', 1)[1], 'caption': rec['caption'], 'ref': rec['ref'],
             'run_ref': entry['ref'], 'measurements': rec['measurements'], 'outputs': rec['outputs']}
            for entry in runs_ledger for rec in entry['exhibits'] if rec['kind'] == 'figure'
        ]
    else:
        figures_info = [
            {'name': rec['path'].split('/', 1)[1], 'caption': rec['caption'], 'ref': rec['ref'],
             'measurements': rec['measurements'], 'outputs': rec['outputs']}
            for rec in exhibit_records if rec['kind'] == 'figure'
        ]
    if figures_info:
        files['figures/info.json'] = json.dumps(figures_info, indent=2, ensure_ascii=False, allow_nan=False) + '\n'
    files.update(attachments)
    return files
