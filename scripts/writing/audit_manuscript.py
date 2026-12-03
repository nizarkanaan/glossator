#!/usr/bin/env python3
"""Audit a LaTeX or Markdown manuscript draft against a Glossator writing packet.

Read-only terminal bridge for PaperOrchestra, headless Codex, and manual drafting pipelines.
Runs Glossator's exact `research.paragraph_audit.audit_draft` engine and `manuscript_audits`
packet validator without modifying the packet, the draft, or Glossator's application data.
"""
import argparse
import io
import json
import os
from pathlib import Path
import stat
import sys
import zipfile
import zlib

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / 'app' / 'backend'
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import manuscript_audits  # noqa: E402
from research import paragraph_audit  # noqa: E402


def _read_regular_file(path, limit, label):
    target = Path(path)
    flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0)
    try:
        fd = os.open(str(target), flags)
    except OSError as exc:
        raise ValueError('Could not open %s (%s): %s' % (label, target.name, exc.strerror or exc)) from None
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise ValueError('%s must be a regular file.' % label.capitalize())
        if info.st_size > limit:
            raise ValueError('%s exceeds the %d-byte limit.' % (label.capitalize(), limit))
        chunks = []
        total = 0
        while True:
            chunk = os.read(fd, min(65536, limit + 1 - total))
            if not chunk:
                break
            chunks.append(chunk)
            total += len(chunk)
            if total > limit:
                raise ValueError('%s exceeds the %d-byte limit.' % (label.capitalize(), limit))
    finally:
        os.close(fd)
    return b''.join(chunks)


def load_ledger(packet_path):
    """Load and validate a Glossator writing packet ZIP (or unpacked evidence-map.json)."""
    target = Path(packet_path)
    lower = target.name.lower()
    if lower == manuscript_audits.MAP_NAME:
        raw = _read_regular_file(target, manuscript_audits.MAX_BYTES, 'evidence map')
        try:
            text = raw.decode('utf-8')
        except UnicodeDecodeError:
            raise ValueError('The evidence map must contain valid UTF-8 text.') from None
        return manuscript_audits._ledger(text)
    if not lower.endswith('.zip'):
        raise ValueError('Select a writing packet .zip (or an unpacked evidence-map.json).')
    raw = _read_regular_file(target, manuscript_audits.MAX_ARCHIVE_BYTES, 'writing packet ZIP')
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            names = archive.namelist()
            if manuscript_audits.MAP_NAME not in names or len(names) != len(set(names)):
                raise ValueError('Choose a writing packet ZIP with one evidence-map.json.')
            member = archive.getinfo(manuscript_audits.MAP_NAME)
            if (member.file_size > manuscript_audits.MAX_BYTES
                    or member.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)):
                raise ValueError('Choose a writing packet with a stored or deflated evidence map up to 8 MiB.')
            with archive.open(member) as stream:
                map_bytes = stream.read(manuscript_audits.MAX_BYTES + 1)
            if len(map_bytes) > manuscript_audits.MAX_BYTES:
                raise ValueError('Choose a writing packet with an evidence map up to 8 MiB.')
            text = map_bytes.decode('utf-8')
    except (OSError, RuntimeError, zipfile.BadZipFile, UnicodeDecodeError, zlib.error, EOFError):
        raise ValueError('The selected ZIP must contain a readable UTF-8 evidence-map.json.') from None
    return manuscript_audits._ledger(text)


def load_draft(draft_path, fmt='auto'):
    """Read a UTF-8 .tex or .md draft up to MAX_DRAFT_BYTES and resolve its format."""
    target = Path(draft_path)
    raw = _read_regular_file(target, paragraph_audit.MAX_DRAFT_BYTES, 'manuscript draft')
    try:
        text = raw.decode('utf-8')
    except UnicodeDecodeError:
        raise ValueError('Use a UTF-8 manuscript draft.') from None
    if not text.strip():
        raise ValueError('The manuscript draft is empty.')
    resolved = fmt
    if resolved == 'auto':
        lower = target.name.lower()
        if lower.endswith('.tex'):
            resolved = 'latex'
        elif lower.endswith('.md'):
            resolved = 'markdown'
    return text, resolved


def audit_files(packet_path, draft_path, *, fmt='auto'):
    """Validate the writing packet and audit the manuscript draft with Glossator's engine."""
    ledger = load_ledger(packet_path)
    draft_text, resolved_fmt = load_draft(draft_path, fmt=fmt)
    result = paragraph_audit.audit_draft(ledger, draft_text, kind=resolved_fmt)
    return ledger, result


def _claim_refs(claim):
    refs = []
    for item in claim.get('sources') or []:
        ref = item.get('ref')
        if ref and ref not in refs:
            refs.append(ref)
    return refs


def format_report(ledger, result, *, packet_name, draft_name, needs_review_only=False):
    """Render a concise human-readable audit report."""
    summary = result['summary']
    run_count = len(ledger['runs']) if ledger.get('runs') else 1
    run_info = ('%d runs, primary %s' % (run_count, ledger['run']['id'])) if run_count > 1 else ('run %s' % ledger['run']['id'])
    lines = [
        'Glossator manuscript audit',
        'Draft: %s (%s)' % (draft_name, result['format']),
        'Packet: %s (protocol v%s, %s)' % (packet_name, ledger['protocol']['version'], run_info),
        'Summary: %d traced, %d needs review (%d total) | Figures: %d/%d matched (%d missing)' % (
            summary['traced'],
            summary['needs_review'],
            summary['total_claims'],
            summary['figures_checked'] - summary['missing_figures'],
            summary['figures_checked'],
            summary['missing_figures'],
        ),
    ]
    figures = result.get('figures') or []
    visible_figs = [f for f in figures if not needs_review_only or f['status'] != 'matched']
    if visible_figs:
        lines.append('')
        lines.append('Figures in draft:')
        for fig in visible_figs:
            tag = 'MATCHED' if fig['status'] == 'matched' else 'MISSING'
            ref = ' (%s)' % fig['ref'] if fig.get('ref') else ''
            lines.append('  [%s] %s%s — %s' % (tag, fig['path'], ref, fig['reason']))
    for section in result.get('sections') or []:
        claims = [c for c in section['claims'] if not needs_review_only or c['status'] != 'traced']
        if not claims:
            continue
        lines.append('')
        lines.append('## %s' % section['title'])
        for claim in claims:
            tag = 'TRACED' if claim['status'] == 'traced' else 'NEEDS REVIEW'
            refs = _claim_refs(claim)
            ref_suffix = ' [%s]' % ', '.join(refs) if refs else ''
            lines.append('  [%s]%s %s' % (tag, ref_suffix, claim['text']))
            if claim.get('reason'):
                lines.append('    -> %s' % claim['reason'])
            for warning in claim.get('warnings') or []:
                lines.append('    ! %s' % warning)
    return '\n'.join(lines) + '\n'


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog='audit_manuscript.py',
        description='Audit a .tex or .md manuscript draft against a Glossator writing packet ZIP.',
    )
    parser.add_argument('packet', help='Path to writing-packet-*.zip (or unpacked evidence-map.json).')
    parser.add_argument('draft', help='Path to the manuscript draft (.tex or .md).')
    parser.add_argument('--format', choices=('auto', 'latex', 'markdown'), default='auto',
                        help='Draft format (default: inferred from file extension or content).')
    parser.add_argument('--json', action='store_true', dest='as_json',
                        help='Emit machine-readable JSON instead of a text report.')
    parser.add_argument('--needs-review-only', action='store_true',
                        help='In text mode, show only claims that need review and missing figures.')
    parser.add_argument('--strict', action='store_true',
                        help='Exit with code 1 when any claim needs review or any figure is missing.')
    args = parser.parse_args(argv)
    try:
        ledger, result = audit_files(args.packet, args.draft, fmt=args.format)
    except ValueError as exc:
        sys.stderr.write('Error: %s\n' % exc)
        return 2
    packet_name = Path(args.packet).name
    draft_name = Path(args.draft).name
    if args.as_json:
        payload = dict(result, packet=packet_name, draft=draft_name,
                       version=ledger['protocol']['version'], run_id=ledger['run']['id'],
                       run_count=len(ledger['runs']) if ledger.get('runs') else 1)
        sys.stdout.write(json.dumps(payload, indent=2, ensure_ascii=False) + '\n')
    else:
        sys.stdout.write(format_report(ledger, result, packet_name=packet_name, draft_name=draft_name,
                                       needs_review_only=args.needs_review_only))
    summary = result['summary']
    if args.strict and (summary['needs_review'] > 0 or summary['missing_figures'] > 0):
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
