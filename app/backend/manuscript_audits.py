"""Open one portable writing packet and audit draft text against its recorded evidence."""
import base64
import binascii
import io
import zipfile
import zlib

import experiment_runs
import result_comparisons
from research import experiment_plan, ideas, paragraph_audit


MAX_BYTES = 8 * 1024 * 1024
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


def _run(record):
    _require(isinstance(record, dict))
    _text(record.get('imported_at'))
    items = record.get('measurements')
    _require(isinstance(items, list) and len(items) <= experiment_runs.MAX_ITEMS)
    measurements = []
    for index, item in enumerate(items, 1):
        _require(isinstance(item, dict) and item.get('ref') == 'M%d' % index)
        measurements.append({key: value for key, value in item.items() if key != 'ref'})
    run = {key: value for key, value in record.items() if key != 'imported_at'}
    run['measurements'] = measurements
    experiment_runs._validate_run(run)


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
    return data


def manuscript_packet_open(app, params):
    name, content = params.get('name'), params.get('archive_b64')
    if (set(params) != {'name', 'archive_b64'} or not isinstance(name, str)
            or not name.lower().endswith('.zip') or '/' in name or '\x00' in name
            or not isinstance(content, str) or len(content) > 4 * ((MAX_BYTES + 2) // 3)):
        raise ValueError('Select one writing packet ZIP up to 8 MiB.')
    _text(name, 255)
    try:
        raw = base64.b64decode(content, validate=True)
    except (ValueError, binascii.Error):
        raise ValueError('The selected writing packet could not be read.') from None
    if len(raw) > MAX_BYTES:
        raise ValueError('Select one writing packet ZIP up to 8 MiB.')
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
    return {'packet_json': text, 'name': name, 'version': ledger['protocol']['version'], 'run_id': ledger['run']['id']}


def manuscript_paragraph_audit(app, params):
    paragraph = params.get('paragraph')
    if (set(params) != {'paragraph', 'packet_json'} or not isinstance(paragraph, str)
            or not paragraph.strip() or len(paragraph) > 6000):
        raise ValueError('Enter a manuscript paragraph of 1 to 6,000 characters.')
    _text(paragraph, 6000)
    ledger = _ledger(params.get('packet_json'))
    return paragraph_audit.audit(ledger, paragraph)


METHODS = {fn.__name__: fn for fn in (manuscript_packet_open, manuscript_paragraph_audit)}
