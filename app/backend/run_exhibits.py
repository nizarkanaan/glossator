"""User-selected figures and tables attached to one imported experiment run."""
import base64
import binascii
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import uuid

import experiment_runs
import idea_briefs
from timeutil import iso_time


FIGURE_EXTS = frozenset({'.png', '.pdf', '.svg', '.jpg', '.jpeg'})
TABLE_EXTS = frozenset({'.csv', '.tsv', '.tex', '.md'})
ALLOWED_EXTS = FIGURE_EXTS | TABLE_EXTS
MAX_EXHIBITS = 12
MAX_EXHIBIT_BYTES = 4 * 1024 * 1024
CAPTION_LIMIT = 4000
FILENAME_LIMIT = 120
EXHIBIT_ID = re.compile(r'[0-9a-f]{32}')
SHA256_HEX = re.compile(r'[0-9a-f]{64}')
MEASUREMENT_REF = re.compile(r'M([1-9][0-9]*)')


def _safe_filename(name):
    if (not isinstance(name, str) or not name or len(name) > FILENAME_LIMIT
            or '/' in name or '\\' in name or '\x00' in name or '..' in name):
        raise ValueError('Choose a figure or table file with a valid filename.')
    try:
        name.encode('utf-8')
    except UnicodeEncodeError:
        raise ValueError('Use valid Unicode in the figure or table filename.') from None
    ext = Path(name).suffix.lower()
    if ext not in ALLOWED_EXTS:
        raise ValueError('Choose a PNG, PDF, SVG, JPEG figure or a CSV, TSV, TeX or Markdown table.')
    kind = 'figure' if ext in FIGURE_EXTS else 'table'
    stem = Path(name).stem
    cleaned = re.sub(r'[^A-Za-z0-9._-]+', '-', stem).strip('.-') or kind
    max_stem = FILENAME_LIMIT - len(ext)
    return kind, ext, cleaned[:max_stem] + ext


def _validate_bytes(ext, raw):
    if not isinstance(raw, (bytes, bytearray)) or not raw or len(raw) > MAX_EXHIBIT_BYTES:
        raise ValueError('Choose a nonempty figure or table file up to 4 MiB.')
    data = bytes(raw)
    if ext == '.png' and not data.startswith(b'\x89PNG\r\n\x1a\n'):
        raise ValueError('The selected PNG file is not a valid PNG image.')
    if ext == '.pdf' and not data.startswith(b'%PDF-'):
        raise ValueError('The selected PDF file is not a valid PDF document.')
    if ext in ('.jpg', '.jpeg') and not data.startswith(b'\xff\xd8\xff'):
        raise ValueError('The selected JPEG file is not a valid JPEG image.')
    if ext in ('.svg', '.csv', '.tsv', '.tex', '.md'):
        try:
            text = data.decode('utf-8')
        except UnicodeDecodeError:
            raise ValueError('Text-based figures and tables must use valid UTF-8.') from None
        if '\x00' in text:
            raise ValueError('Text-based figures and tables cannot contain null bytes.')
        if ext == '.svg' and '<svg' not in text.lower():
            raise ValueError('The selected SVG file does not contain an SVG element.')
    return data


def _validate_caption(caption):
    if not isinstance(caption, str) or not caption.strip() or len(caption) > CAPTION_LIMIT:
        raise ValueError('Enter a caption of 1 to %d characters.' % CAPTION_LIMIT)
    try:
        caption.encode('utf-8')
    except UnicodeEncodeError:
        raise ValueError('Use valid Unicode in the caption.') from None
    return caption.strip()


def _validate_measurements(refs, run):
    count = len(run.get('measurements') or [])
    if not count:
        raise ValueError('A figure or table must link to at least one measurement from this run.')
    if not isinstance(refs, list) or not refs or len(refs) > count:
        raise ValueError('Link the figure or table to at least one measurement from this run.')
    seen = set()
    ordered = []
    for ref in refs:
        if not isinstance(ref, str):
            raise ValueError('Select valid measurements from this run.')
        match = MEASUREMENT_REF.fullmatch(ref)
        if not match:
            raise ValueError('Select valid measurements from this run.')
        index = int(match.group(1))
        if index < 1 or index > count or ref in seen:
            raise ValueError('Select distinct measurements that belong to this run.')
        seen.add(ref)
        ordered.append(ref)
    return ordered


def _open_run(app, params):
    protocol, directory = experiment_runs._origin(app, params)
    run_id = params.get('run_id')
    if not isinstance(run_id, str) or not experiment_runs.RUN_ID.fullmatch(run_id):
        raise ValueError('Select an imported run of this protocol version.')
    run = experiment_runs._read_run(directory / (run_id + '.json'))
    exhibits_dir = directory / 'exhibits' / run_id
    idea_briefs._unlinked(directory / 'exhibits', exhibits_dir)
    return protocol, run, exhibits_dir


def _validate_entry(entry, run):
    if not isinstance(entry, dict):
        raise ValueError('The saved figures manifest is invalid.')
    exhibit_id = entry.get('id')
    if not isinstance(exhibit_id, str) or not EXHIBIT_ID.fullmatch(exhibit_id):
        raise ValueError('The saved figures manifest has an invalid exhibit ID.')
    kind, _, filename = _safe_filename(entry.get('filename'))
    if entry.get('kind') != kind or entry.get('filename') != filename:
        raise ValueError('The saved figures manifest has an invalid filename or kind.')
    sha = entry.get('sha256')
    size = entry.get('bytes')
    if (not isinstance(sha, str) or not SHA256_HEX.fullmatch(sha)
            or type(size) is not int or not 1 <= size <= MAX_EXHIBIT_BYTES):
        raise ValueError('The saved figures manifest has invalid file metadata.')
    caption = _validate_caption(entry.get('caption'))
    measurements = _validate_measurements(entry.get('measurements'), run)
    created_at = entry.get('created_at')
    if not isinstance(created_at, str) or not created_at:
        raise ValueError('The saved figures manifest is missing a timestamp.')
    return {'id': exhibit_id, 'kind': kind, 'filename': filename, 'sha256': sha,
            'bytes': size, 'caption': caption, 'measurements': measurements, 'created_at': created_at}


def _manifest_path(exhibits_dir):
    path = exhibits_dir / 'manifest.json'
    idea_briefs._unlinked(exhibits_dir, path)
    return path


def _load_manifest(exhibits_dir, run):
    path = _manifest_path(exhibits_dir)
    try:
        raw = json.loads(path.read_text(encoding='utf-8'))
    except FileNotFoundError:
        return []
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        raise ValueError('The saved figures manifest could not be read.') from None
    if (not isinstance(raw, dict) or type(raw.get('v')) is not int or raw['v'] != 1
            or not isinstance(raw.get('exhibits'), list) or len(raw['exhibits']) > MAX_EXHIBITS):
        raise ValueError('The saved figures manifest has an unsupported format.')
    entries = []
    seen = set()
    for item in raw['exhibits']:
        entry = _validate_entry(item, run)
        if entry['id'] in seen:
            raise ValueError('The saved figures manifest contains duplicate IDs.')
        seen.add(entry['id'])
        entries.append(entry)
    return entries


def _write_blob(path, data):
    idea_briefs._unlinked(path.parent, path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix='.exhibit-', suffix='.tmp')
    try:
        with os.fdopen(fd, 'wb') as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _present(entries):
    counts = {'figure': 0, 'table': 0}
    presented = []
    for entry in entries:
        kind = entry['kind']
        counts[kind] += 1
        ref = ('F%d' if kind == 'figure' else 'T%d') % counts[kind]
        presented.append(dict(entry, ref=ref))
    return presented


def load_for_export(directory, run):
    exhibits_dir = directory / 'exhibits' / run['id']
    idea_briefs._unlinked(directory / 'exhibits', exhibits_dir)
    entries = _load_manifest(exhibits_dir, run)
    loaded = []
    for entry in entries:
        blob = exhibits_dir / (entry['id'] + '.bin')
        idea_briefs._unlinked(blob)
        if not blob.is_file():
            raise ValueError('An attached figure or table file is missing from this run.')
        with blob.open('rb') as handle:
            data = handle.read(MAX_EXHIBIT_BYTES + 1)
        if len(data) != entry['bytes'] or hashlib.sha256(data).hexdigest() != entry['sha256']:
            raise ValueError('An attached figure or table file does not match its saved record.')
        loaded.append(dict(entry, content=data))
    return loaded


def experiment_exhibit_list(app, params):
    with app.lock:
        _, run, exhibits_dir = _open_run(app, params)
        return {'exhibits': _present(_load_manifest(exhibits_dir, run))}


def experiment_exhibit_add(app, params):
    content_b64 = params.get('content_b64')
    if not isinstance(content_b64, str) or len(content_b64) > 4 * ((MAX_EXHIBIT_BYTES + 2) // 3):
        raise ValueError('Choose a nonempty figure or table file up to 4 MiB.')
    kind, ext, filename = _safe_filename(params.get('name'))
    try:
        raw = base64.b64decode(content_b64, validate=True)
    except (ValueError, binascii.Error):
        raise ValueError('The selected figure or table file could not be read.') from None
    data = _validate_bytes(ext, raw)
    caption = _validate_caption(params.get('caption'))
    with app.lock:
        _, run, exhibits_dir = _open_run(app, params)
        measurements = _validate_measurements(params.get('measurements'), run)
        entries = _load_manifest(exhibits_dir, run)
        if len(entries) >= MAX_EXHIBITS:
            raise ValueError('Attach up to %d figures or tables per run.' % MAX_EXHIBITS)
        exhibit_id = uuid.uuid4().hex
        entry = {'id': exhibit_id, 'kind': kind, 'filename': filename,
                 'sha256': hashlib.sha256(data).hexdigest(), 'bytes': len(data),
                 'caption': caption, 'measurements': measurements,
                 'created_at': iso_time(app.scheduler.clock())}
        _write_blob(exhibits_dir / (exhibit_id + '.bin'), data)
        entries.append(entry)
        idea_briefs._write(_manifest_path(exhibits_dir), {'v': 1, 'exhibits': entries})
        presented = _present(entries)
        return {'exhibit': presented[-1], 'exhibits': presented}


def experiment_exhibit_update(app, params):
    exhibit_id = params.get('exhibit_id')
    if not isinstance(exhibit_id, str) or not EXHIBIT_ID.fullmatch(exhibit_id):
        raise ValueError('Select an attached figure or table to edit.')
    caption = _validate_caption(params.get('caption'))
    with app.lock:
        _, run, exhibits_dir = _open_run(app, params)
        measurements = _validate_measurements(params.get('measurements'), run)
        entries = _load_manifest(exhibits_dir, run)
        target = None
        for index, entry in enumerate(entries):
            if entry['id'] == exhibit_id:
                entries[index] = dict(entry, caption=caption, measurements=measurements)
                target = index
                break
        if target is None:
            raise ValueError('The selected figure or table is no longer attached to this run.')
        idea_briefs._write(_manifest_path(exhibits_dir), {'v': 1, 'exhibits': entries})
        presented = _present(entries)
        return {'exhibit': presented[target], 'exhibits': presented}


def experiment_exhibit_remove(app, params):
    exhibit_id = params.get('exhibit_id')
    if not isinstance(exhibit_id, str) or not EXHIBIT_ID.fullmatch(exhibit_id):
        raise ValueError('Select an attached figure or table to remove.')
    with app.lock:
        _, run, exhibits_dir = _open_run(app, params)
        entries = _load_manifest(exhibits_dir, run)
        remaining = [entry for entry in entries if entry['id'] != exhibit_id]
        if len(remaining) == len(entries):
            raise ValueError('The selected figure or table is no longer attached to this run.')
        idea_briefs._write(_manifest_path(exhibits_dir), {'v': 1, 'exhibits': remaining})
        blob = exhibits_dir / (exhibit_id + '.bin')
        try:
            if not blob.is_symlink():
                blob.unlink()
        except FileNotFoundError:
            pass
        return {'exhibits': _present(remaining)}


METHODS = {fn.__name__: fn for fn in (
    experiment_exhibit_list, experiment_exhibit_add, experiment_exhibit_update, experiment_exhibit_remove
)}
