"""User-driven file exchange for external experiments tied to an immutable protocol."""
from decimal import Decimal, InvalidOperation
import json
import math
from pathlib import Path
import re
import tempfile
import uuid

import experiment_plans
import idea_briefs
from timeutil import iso_time


SCHEMA = 'glossator.experiment-run.v1'
MAX_BYTES = 256 * 1024
MAX_ITEMS = 256
# Compact serialization can lengthen each scientific literal (e.g. 1e15 to 1000000000000000.0).
# Only measurement values can be numbers in the stored run. Allow 32 bytes per value plus import metadata.
MAX_STORED_BYTES = MAX_BYTES + MAX_ITEMS * 32 + 1024
MAX_SAFE_INTEGER = 2**53 - 1  # Exact JSON integers supported by the WebView.
RUN_ID = re.compile(r'[0-9a-f]{12}4[0-9a-f]{3}[89ab][0-9a-f]{15}')
RUN_KEYS = {'id', 'status', 'summary', 'data', 'code', 'settings', 'outputs', 'measurements'}
INSTRUCTIONS = (
    'Run the study in your own workspace. Keep schema, protocol and run.id unchanged. '
    'Edit run: set status to "completed" or "failed" and summarize the outcome or failure in summary. '
    'Use data, code and settings for input versions, notebook or script revision, and parameters. '
    'List output references such as "results/paired.csv" in outputs. Each measurement is an object '
    'with name, value (finite number or text), unit ("" for unitless), and output matching one of those '
    'references, for example {"name":"paired difference","value":0,"unit":"%","output":"results/paired.csv"}. '
    'Quote whole numbers outside ±9007199254740991 and high-precision values as text to retain exact digits. '
    'A completed run needs a measurement; a failed run may have none. Import the edited JSON on this '
    'frozen version. Export a new file for each retry. Glossator records output references as text.'
)


def _origin(app, params):
    task, brief_path, _ = idea_briefs._open(app, params)
    version = params.get('version')
    _, plan = experiment_plans._load(brief_path)
    if type(version) is not int or not 1 <= version <= len(plan['versions']):
        raise ValueError('Select an existing frozen protocol version.')
    frozen = plan['versions'][version - 1]
    if frozen['number'] != version:
        raise ValueError('The frozen protocol version could not be read.')
    protocol = {key: frozen[key] for key in ('brief_revision', 'idea', 'fields', 'created_at')}
    protocol.update(task_id=task['id'], brief_id=brief_path.stem, version=version)
    root = brief_path.parent.parent / 'experiment-runs'
    directory = root / brief_path.stem / str(version)
    idea_briefs._unlinked(root, directory.parent, directory)
    return protocol, directory


def experiment_run_export(app, params):
    with app.lock:
        protocol, _ = _origin(app, params)
    save = getattr(getattr(app, 'bridge', None), 'save_panel', None)
    if not callable(save):
        raise ValueError('Exporting needs the Glossator app window.')
    run_id = uuid.uuid4().hex
    run = {'id': run_id, 'status': 'planned', 'summary': '', 'data': '', 'code': '', 'settings': '',
           'outputs': [], 'measurements': []}
    packet = {'schema': SCHEMA, 'protocol': protocol, 'run': run, 'instructions': INSTRUCTIONS}
    name = 'experiment-v%d-%s.json' % (protocol['version'], run_id[:8])
    # Each open panel keeps its own immutable source file until Swift finishes copying or cancels.
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=app.storage,
                                     prefix='.experiment-', suffix='.json') as file:
        json.dump(packet, file, ensure_ascii=False, indent=2, allow_nan=False)
        file.write('\n')
        file.flush()
        answer = save(str(Path(file.name).absolute()), name)
    if answer is True or isinstance(answer, dict) and answer.get('ok') is True:
        return {'saved': True}
    if isinstance(answer, dict) and answer.get('error') == 'cancelled':
        return {'saved': False}
    raise ValueError('Glossator could not save the experiment file. Try exporting again.')


def _unique_keys(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError('Duplicate JSON keys.')
    return result


def _invalid_number(_):
    raise ValueError('Nonfinite JSON number.')


def _integer(literal):
    # Bound digit count before conversion, including on older system Python installations.
    if len(literal.lstrip('-')) <= 16:
        number = int(literal)
        if abs(number) <= MAX_SAFE_INTEGER:
            return number
    raise ValueError('Quote integer values outside ±9007199254740991 as text to keep all digits.')


def _float(literal):
    number = float(literal)
    if not math.isfinite(number):
        raise ValueError('Use finite measurement values.')
    if number == 0 or abs(number) > MAX_SAFE_INTEGER:
        # Preserve the reported digits: a scientific value such as 6.022e23 still round-trips,
        # while 9007199254740993.0 silently becomes 9007199254740992.0 in the WebView.
        try:
            if Decimal(literal) == Decimal(str(number)):
                return number
        except InvalidOperation:
            pass
        raise ValueError('Quote this precise measurement as text to keep the original value.')
    return number


def _decode(text):
    try:
        return json.loads(text, object_pairs_hook=_unique_keys, parse_constant=_invalid_number,
                          parse_int=_integer, parse_float=_float)
    except (json.JSONDecodeError, RecursionError):
        raise ValueError('Use a valid JSON run file.') from None


def _packet(text):
    if not isinstance(text, str) or len(text) > MAX_BYTES or len(text.encode('utf-8')) > MAX_BYTES:
        raise ValueError('Select a UTF-8 JSON run file up to 256 KiB.')
    packet = _decode(text)
    if (not isinstance(packet, dict) or packet.get('schema') != SCHEMA
            or set(packet) - {'schema', 'protocol', 'run', 'instructions'}):
        raise ValueError('This file is not a supported Glossator experiment run.')
    return packet


def _text(value, label, *, required=True, limit=16000):
    if not isinstance(value, str) or len(value) > limit or (required and not value.strip()):
        raise ValueError('Check the run’s %s (text, up to %d characters).' % (label, limit))
    try:
        value.encode('utf-8')
    except UnicodeEncodeError:
        raise ValueError('Use valid Unicode in the run’s %s.' % label) from None


def _items(value, label):
    if not isinstance(value, list) or len(value) > MAX_ITEMS:
        raise ValueError('Use a list of up to 256 %s.' % label)
    return value


def _validate_run(run):
    if not isinstance(run, dict) or set(run) != RUN_KEYS:
        raise ValueError('Keep the run fields from the exported template.')
    if not isinstance(run['id'], str) or not RUN_ID.fullmatch(run['id']):
        raise ValueError('Keep the run ID from the exported template.')
    if run['status'] not in ('completed', 'failed'):
        raise ValueError('Set the run status to completed or failed before importing.')
    _text(run['summary'], 'outcome or failure summary')
    for key in ('code', 'data', 'settings'):
        _text(run[key], key, required=False)
    outputs = _items(run['outputs'], 'output references')
    for output in outputs:
        _text(output, 'output reference', limit=2000)
    measurements = _items(run['measurements'], 'measurements')
    if run['status'] == 'completed' and not measurements:
        raise ValueError('A completed run needs at least one measurement linked to an output.')
    for item in measurements:
        if not isinstance(item, dict) or set(item) != {'name', 'value', 'unit', 'output'}:
            raise ValueError('Each measurement needs a name, value, unit and output reference.')
        _text(item['name'], 'measurement name', limit=500)
        _text(item['unit'], 'measurement unit', required=False, limit=200)
        value = item['value']
        if isinstance(value, str):
            _text(value, 'measurement value')
        elif type(value) is not int and (type(value) is not float or not math.isfinite(value)):
            raise ValueError('Use a finite number or nonempty text for each measurement value.')
        if not isinstance(item['output'], str) or item['output'] not in outputs:
            raise ValueError('List the output referenced by each measurement in run.outputs.')


def _canonical(value):
    # Normal dictionary equality would treat true and 1.0 as identical to an integer version.
    try:
        return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)
    except (ValueError, RecursionError):
        raise ValueError('The record contains an invalid protocol or measurement.') from None


def _read_run(path):
    idea_briefs._unlinked(path)
    if not path.is_file():
        raise ValueError('A stored run record could not be read.')
    with path.open('rb') as handle:
        raw = handle.read(MAX_STORED_BYTES + 1)
    if len(raw) > MAX_STORED_BYTES:
        raise ValueError('A stored run record exceeds the size limit.')
    record = _decode(raw.decode('utf-8'))
    if not isinstance(record, dict) or record.get('id') != path.stem or not isinstance(record.get('imported_at'), str):
        raise ValueError('A stored run record is invalid.')
    _validate_run({k: v for k, v in record.items() if k != 'imported_at'})
    return record


def experiment_run_import(app, params):
    packet = _packet(params.get('record_json'))
    with app.lock:
        protocol, directory = _origin(app, params)
        if _canonical(packet.get('protocol')) != _canonical(protocol):
            raise ValueError('The file does not match this frozen protocol. Check its task, brief and version.')
        run = packet.get('run')
        _validate_run(run)
        path = directory / (run['id'] + '.json')
        idea_briefs._unlinked(path)
        if path.exists():
            stored = _read_run(path)
            if _canonical(run) != _canonical({k: v for k, v in stored.items() if k != 'imported_at'}):
                raise ValueError('This ID already belongs to a different run record. Export a new file for a new attempt.')
            return {'run': stored, 'duplicate': True}
        stored = dict(run, imported_at=iso_time(app.scheduler.clock()))
        idea_briefs._write(path, stored)
        return {'run': stored, 'duplicate': False}


def experiment_run_list(app, params):
    with app.lock:
        _, directory = _origin(app, params)
        runs = [_read_run(path) for path in directory.glob('*.json') if RUN_ID.fullmatch(path.stem)]
        runs.sort(key=lambda run: (run['imported_at'], run['id']), reverse=True)
        return {'runs': runs}


METHODS = {f.__name__: f for f in (experiment_run_export, experiment_run_import, experiment_run_list)}
