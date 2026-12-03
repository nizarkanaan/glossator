"""Open one portable writing packet and audit draft text against its recorded evidence."""
import base64
import binascii
import io
import zipfile
import zlib

import experiment_runs
import result_comparisons
import run_exhibits
from research import experiment_plan, ideas, paragraph_audit


MAX_BYTES = 8 * 1024 * 1024
MAX_ARCHIVE_BYTES = 24 * 1024 * 1024
MAX_PACKET_RUNS = 9
MAP_NAME = 'evidence-map.json'
SCHEMA = 'glossator.writing-packet.v1'


def _require(condition):
    if not condition:
        raise ValueError('The writing packet has an incomplete or invalid evidence map.')


def _text(value, limit=16000):
    _require(isinstance(value, str) and len(value) <= limit)
    try:
        value.encode('utf-8')
    except UnicodeEncodeError:
        raise ValueError('Use a writing packet with valid UTF-8 text.') from None


def _literature(cells):
    _require(isinstance(cells, list) and len(cells) <= ideas.MAX_CELLS)
    for index, cell in enumerate(cells, 1):
        _require(isinstance(cell, dict) and cell.get('ref') == 'E%d' % index)
        _text(cell.get('title'))
        for key in ('paper_id', 'corpus_id', 'column', 'source_type', 'status', 'resolved',
                    'retraction', 'current_retraction', 'bibtex_key'):
            if cell.get(key) is not None:
                _text(cell[key])
        values = cell.get('values')
        _require(isinstance(values, list) and len(values) <= experiment_runs.MAX_ITEMS)
        for extraction in values:
            _require(isinstance(extraction, dict))
            _text(extraction.get('value'))
            for key in ('provider', 'quote'):
                if extraction.get(key) is not None:
                    _text(extraction[key])


def _run(record, prefix=''):
    _require(isinstance(record, dict))
    _text(record.get('imported_at'))
    items = record.get('measurements')
    _require(isinstance(items, list) and len(items) <= experiment_runs.MAX_ITEMS)
    measurements = []
    for index, item in enumerate(items, 1):
        expected = '%s.M%d' % (prefix, index) if prefix else 'M%d' % index
        _require(isinstance(item, dict) and item.get('ref') == expected)
        measurements.append({key: value for key, value in item.items() if key != 'ref'})
    run = {key: value for key, value in record.items() if key != 'imported_at'}
    run['measurements'] = measurements
    experiment_runs._validate_run(run)


def _exhibits(items, run, prefix='', seen_paths=None):
    if items is None:
        return
    _require(isinstance(items, list) and len(items) <= run_exhibits.MAX_EXHIBITS)
    by_ref = {item['ref']: item['output'] for item in run.get('measurements') or []}
    counts = {'figure': 0, 'table': 0}
    if seen_paths is None:
        seen_paths = set()
    for item in items:
        _require(isinstance(item, dict))
        kind = item.get('kind')
        _require(kind in ('figure', 'table'))
        counts[kind] += 1
        local_ref = ('F%d' if kind == 'figure' else 'T%d') % counts[kind]
        expected_ref = '%s.%s' % (prefix, local_ref) if prefix else local_ref
        _require(item.get('ref') == expected_ref)
        prefix_dir = 'figures/' if kind == 'figure' else 'tables/'
        path = item.get('path')
        _text(path, 255)
        _require(path.startswith(prefix_dir) and '/' not in path[len(prefix_dir):] and '..' not in path and '\x00' not in path)
        _require(path.lower() not in seen_paths)
        seen_paths.add(path.lower())
        _text(item.get('filename'), run_exhibits.FILENAME_LIMIT)
        sha = item.get('sha256')
        _require(isinstance(sha, str) and bool(run_exhibits.SHA256_HEX.fullmatch(sha)))
        size = item.get('bytes')
        _require(type(size) is int and 1 <= size <= run_exhibits.MAX_EXHIBIT_BYTES)
        caption = item.get('caption')
        _text(caption, run_exhibits.CAPTION_LIMIT)
        _require(bool(caption.strip()))
        refs = item.get('measurements')
        _require(isinstance(refs, list) and bool(refs) and len(refs) == len(set(refs)))
        expected_outputs = []
        for ref in refs:
            _require(isinstance(ref, str) and ref in by_ref)
            if by_ref[ref] not in expected_outputs:
                expected_outputs.append(by_ref[ref])
        _require(item.get('outputs') == expected_outputs)


def _runs(entries, primary_run):
    if entries is None:
        return
    _require(isinstance(entries, list) and 2 <= len(entries) <= MAX_PACKET_RUNS)
    seen_ids = set()
    seen_paths = set()
    for index, entry in enumerate(entries, 1):
        run_ref = 'R%d' % index
        _require(isinstance(entry, dict) and entry.get('ref') == run_ref)
        run = entry.get('run')
        _run(run, prefix=run_ref)
        _require(run['id'] not in seen_ids)
        seen_ids.add(run['id'])
        if index == 1:
            _require(run['id'] == primary_run['id'])
        review = entry.get('review')
        if review is not None:
            _require(isinstance(review, dict) and type(review.get('revision')) is int and review['revision'] > 0)
            _text(review.get('created_at'))
            result_comparisons._review_fields(review)
        _exhibits(entry.get('exhibits'), run, prefix=run_ref, seen_paths=seen_paths)


def _ledger(text):
    if not isinstance(text, str) or len(text) > MAX_BYTES:
        raise ValueError('Choose a writing packet with an evidence map up to 8 MiB.')
    try:
        _require(len(text.encode('utf-8')) <= MAX_BYTES)
        data = experiment_runs._decode(text)
    except ValueError:
        raise ValueError('The evidence map must contain valid UTF-8 JSON with unambiguous keys and precise values.') from None
    if not isinstance(data, dict) or data.get('schema') != SCHEMA:
        raise ValueError('Choose a Glossator v1 writing packet.')
    _text(data.get('question'))
    protocol, review = data.get('protocol'), data.get('review')
    _require(isinstance(protocol, dict) and isinstance(review, dict))
    _require(type(protocol.get('version')) is int and protocol['version'] > 0)
    _require(type(review.get('revision')) is int and review['revision'] > 0)
    for key in ('idea', 'task_id', 'brief_id', 'created_at'):
        _text(protocol.get(key))
    experiment_plan.validate_fields(protocol.get('fields'), complete=True)
    result_comparisons._review_fields(review)
    _literature(data.get('literature'))
    _run(data.get('run'))
    _exhibits(data.get('exhibits'), data.get('run'))
    _runs(data.get('runs'), data.get('run'))
    return data


def manuscript_packet_open(app, params):
    name, content = params.get('name'), params.get('archive_b64')
    if (set(params) != {'name', 'archive_b64'} or not isinstance(name, str)
            or not name.lower().endswith('.zip') or '/' in name or '\x00' in name
            or not isinstance(content, str) or len(content) > 4 * ((MAX_ARCHIVE_BYTES + 2) // 3)):
        raise ValueError('Select one writing packet ZIP up to 24 MiB.')
    _text(name, 255)
    try:
        raw = base64.b64decode(content, validate=True)
    except (ValueError, binascii.Error):
        raise ValueError('The selected writing packet could not be read.') from None
    if len(raw) > MAX_ARCHIVE_BYTES:
        raise ValueError('Select one writing packet ZIP up to 24 MiB.')
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            names = archive.namelist()
            if MAP_NAME not in names or len(names) != len(set(names)):
                raise ValueError('Choose a writing packet ZIP with one evidence-map.json.')
            member = archive.getinfo(MAP_NAME)
            if member.file_size > MAX_BYTES or member.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                raise ValueError('Choose a writing packet with a stored or deflated evidence map up to 8 MiB.')
            with archive.open(member) as stream:
                map_bytes = stream.read(MAX_BYTES + 1)
            _require(len(map_bytes) <= MAX_BYTES)
            text = map_bytes.decode('utf-8')
    except (OSError, RuntimeError, zipfile.BadZipFile, UnicodeDecodeError, zlib.error, EOFError):
        raise ValueError('The selected ZIP must contain a readable UTF-8 evidence-map.json.') from None
    ledger = _ledger(text)
    reply = {'packet_json': text, 'name': name, 'version': ledger['protocol']['version'], 'run_id': ledger['run']['id']}
    if ledger.get('runs'):
        reply['run_count'] = len(ledger['runs'])
    return reply


def manuscript_paragraph_audit(app, params):
    paragraph = params.get('paragraph')
    if (set(params) != {'paragraph', 'packet_json'} or not isinstance(paragraph, str)
            or not paragraph.strip() or len(paragraph) > 6000):
        raise ValueError('Enter a manuscript paragraph of 1 to 6,000 characters.')
    _text(paragraph, 6000)
    ledger = _ledger(params.get('packet_json'))
    return paragraph_audit.audit(ledger, paragraph)


def manuscript_draft_audit(app, params):
    name, draft_text = params.get('name'), params.get('draft_text')
    if (set(params) != {'name', 'draft_text', 'packet_json'} or not isinstance(name, str)
            or not name.lower().endswith(('.tex', '.md')) or '/' in name or '\\' in name or '\x00' in name
            or not isinstance(draft_text, str) or not draft_text.strip()):
        raise ValueError('Select one nonempty UTF-8 .tex or .md draft up to 512 KiB.')
    _text(name, 255)
    try:
        encoded = draft_text.encode('utf-8')
    except UnicodeEncodeError:
        raise ValueError('Use a UTF-8 manuscript draft.') from None
    if len(encoded) > paragraph_audit.MAX_DRAFT_BYTES:
        raise ValueError('Select one nonempty UTF-8 .tex or .md draft up to 512 KiB.')
    ledger = _ledger(params.get('packet_json'))
    kind = 'latex' if name.lower().endswith('.tex') else 'markdown'
    result = paragraph_audit.audit_draft(ledger, draft_text, kind=kind)
    return dict(result, name=name)


METHODS = {fn.__name__: fn for fn in (manuscript_packet_open, manuscript_paragraph_audit, manuscript_draft_audit)}
