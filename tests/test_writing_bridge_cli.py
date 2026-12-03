"""Tests for the standalone PaperOrchestra/headless-Codex writing bridge CLI."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app/backend'))
sys.path.insert(0, str(ROOT / 'scripts/writing'))

from research.writing_packet import packet_files  # noqa: E402
import audit_manuscript  # noqa: E402

CLI = ROOT / 'scripts' / 'writing' / 'audit_manuscript.py'


def _sample_packet_files():
    protocol = dict(
        task_id='task-bridge',
        brief_id='brief-1',
        version=2,
        brief_revision=1,
        created_at='2026-12-02T12:00:00Z',
        idea='Compare warmed and cold caches on identical query streams.',
        fields=dict(
            baseline='Cold cache',
            comparison='Run both arms on the same 20 queries.',
            prediction='Warming reduces median latency.',
            measurement='Median latency change',
            stopping_rule='Stop after 20 paired queries.',
            resources='One CPU-hour',
        ),
    )
    cells = [dict(
        ref='E1',
        title='Query latency under warming',
        year=2021,
        paper_id='doi:10.5/example',
        corpus_id='paper-key',
        column='Median latency',
        source_type='abstract',
        status='resolved',
        retraction='unknown',
        current_retraction='not flagged by source',
        resolved='11 ms',
        values=[dict(provider='first', value='11 ms', quote='Latency dropped to 11 ms.')],
        bibtex_key='glossator1',
        sources=['crossref'],
    )]
    run = dict(
        id='a' * 12 + '4abc8123' + 'b' * 12,
        status='completed',
        summary='Paired cache measurements completed.',
        data='Queries v2',
        code='bench.py',
        settings='20 matched pairs',
        imported_at='2026-12-02T14:00:00Z',
        outputs=['metrics.csv#row=A'],
        measurements=[dict(name='Median change', value='4.2', unit='ms', output='metrics.csv#row=A')],
    )
    review = dict(
        revision=1,
        assessment='supported',
        decision='advance',
        reason='Warming lowered median latency by 4.2 ms.',
        uncertainty='Low variance across pairs.',
        deviations='None.',
        created_at='2026-12-02T15:00:00Z',
    )
    bib = '@article{glossator1,\n  title={Query latency under warming},\n  year={2021}\n}\n'
    png = b'\x89PNG\r\n\x1a\nfake-png-bytes'
    exhibits = [dict(
        kind='figure',
        filename='latency.png',
        sha256='a' * 64,
        bytes=len(png),
        content=png,
        caption='Median latency change across 20 matched pairs.',
        measurements=['M1'],
    )]
    citation_meta = {
        'glossator1': {
            'authors': ['Ada Lovelace'],
            'venue': 'Systems Workshop',
            'abstract': 'Warming reduced median query latency to 11 ms.',
        }
    }
    return packet_files(
        'When does cache warming help?',
        cells,
        protocol,
        run,
        review,
        bib,
        exhibits,
        citation_meta=citation_meta,
    )


def _write_zip(path, files):
    with zipfile.ZipFile(path, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
        for name, content in files.items():
            archive.writestr(name, content)


class WritingBridgeCliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.files = _sample_packet_files()
        self.packet_zip = self.root / 'writing-packet-v2-run-brid-r1.zip'
        _write_zip(self.packet_zip, self.files)

    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, str(CLI), *args],
            capture_output=True,
            text=True,
            check=False,
        )

    def test_packet_includes_citation_map_with_authors_venue_and_abstract(self):
        cmap = json.loads(self.files['citation_map.json'])
        self.assertEqual(cmap['glossator1']['authors'], ['Ada Lovelace'])
        self.assertEqual(cmap['glossator1']['venue'], 'Systems Workshop')
        self.assertEqual(cmap['glossator1']['abstract'], 'Warming reduced median query latency to 11 ms.')
        self.assertEqual(cmap['glossator1']['refs'], ['E1'])
        self.assertEqual(cmap['glossator1']['quotes'], ['Latency dropped to 11 ms.'])

    def test_cli_audits_latex_draft_with_json_and_strict_exit_codes(self):
        clean_tex = self.root / 'clean.tex'
        clean_tex.write_text(
            '\\section{Results}\n'
            'Latency dropped to 11 ms \\cite{glossator1}.\n'
            '\\begin{figure}[t]\n'
            '\\includegraphics[width=\\linewidth]{figures/latency.png}\n'
            '\\caption{Median latency change across 20 matched pairs.}\n'
            '\\end{figure}\n',
            encoding='utf-8',
        )
        proc = self.run_cli(str(self.packet_zip), str(clean_tex), '--json', '--strict')
        self.assertEqual(proc.returncode, 0, proc.stderr)
        payload = json.loads(proc.stdout)
        self.assertEqual(payload['format'], 'latex')
        self.assertEqual(payload['version'], 2)
        self.assertEqual(payload['run_id'], 'a' * 12 + '4abc8123' + 'b' * 12)
        self.assertEqual(payload['summary']['needs_review'], 0)
        self.assertEqual(payload['summary']['missing_figures'], 0)
        self.assertEqual(payload['summary']['figures_checked'], 1)
        self.assertEqual(payload['figures'][0]['status'], 'matched')

        flagged_tex = self.root / 'flagged.tex'
        flagged_tex.write_text(
            '\\section{Results}\n'
            'Latency dropped to 11 ms \\cite{glossator1}.\n'
            'Accuracy jumped by 99 percent \\cite{hallucinated2026}.\n'
            '\\includegraphics{figures/missing_plot.png}\n',
            encoding='utf-8',
        )
        proc = self.run_cli(str(self.packet_zip), str(flagged_tex), '--strict', '--needs-review-only')
        self.assertEqual(proc.returncode, 1)
        self.assertIn('[MISSING] figures/missing_plot.png', proc.stdout)
        self.assertIn('[NEEDS REVIEW]', proc.stdout)
        self.assertIn('hallucinated2026', proc.stdout)
        self.assertNotIn('[TRACED]', proc.stdout)

    def test_cli_audits_markdown_draft_and_unpacked_evidence_map(self):
        evidence_map = self.root / 'evidence-map.json'
        evidence_map.write_text(self.files['evidence-map.json'], encoding='utf-8')
        draft_md = self.root / 'draft.md'
        draft_md.write_text(
            '# Findings\n\n'
            'Latency dropped to 11 ms [E1].\n',
            encoding='utf-8',
        )
        proc = self.run_cli(str(evidence_map), str(draft_md), '--strict')
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn('Draft: draft.md (markdown)', proc.stdout)
        self.assertIn('[TRACED] [E1]', proc.stdout)

    def test_cli_rejects_bad_zip_missing_files_and_symlinks_with_exit_code_2(self):
        draft_md = self.root / 'draft.md'
        draft_md.write_text('# Findings\n\nLatency dropped to 11 ms.\n', encoding='utf-8')

        bad_zip = self.root / 'corrupt.zip'
        bad_zip.write_bytes(b'not a zip archive')
        self.assertEqual(self.run_cli(str(bad_zip), str(draft_md)).returncode, 2)

        missing = self.root / 'does-not-exist.zip'
        self.assertEqual(self.run_cli(str(missing), str(draft_md)).returncode, 2)

        link = self.root / 'link.md'
        os.symlink(draft_md, link)
        proc = self.run_cli(str(self.packet_zip), str(link))
        self.assertEqual(proc.returncode, 2)
        self.assertIn('Error:', proc.stderr)

    def test_cli_audits_multi_run_packet_zip(self):
        base = json.loads(self.files['evidence-map.json'])
        r1 = {k: v for k, v in base['run'].items() if k != 'measurements'}
        r1['measurements'] = [{k: v for k, v in m.items() if k != 'ref'} for m in base['run']['measurements']]
        r2 = dict(
            r1, id='b' * 12 + '4abc8123' + 'c' * 12, summary='Ablation run.',
            outputs=['ablation.csv#row=B'],
            measurements=[dict(name='Ablation change', value='1.8', unit='ms', output='ablation.csv#row=B')],
        )
        multi_files = packet_files(
            base['question'], [], base['protocol'], r1, base['review'], '',
            extra_runs=[{'run': r2, 'review': None, 'exhibits': []}],
        )
        multi_zip = self.root / 'multi-run.zip'
        _write_zip(multi_zip, multi_files)
        draft = self.root / 'multi.md'
        draft.write_text('# Results\n\nAblation change was 1.8 ms [R2.M1].\n', encoding='utf-8')
        proc = self.run_cli(str(multi_zip), str(draft), '--json', '--strict')
        self.assertEqual(proc.returncode, 0, proc.stderr)
        payload = json.loads(proc.stdout)
        self.assertEqual(payload['run_count'], 2)
        self.assertEqual(payload['summary']['traced'], 1)
        self.assertEqual(payload['summary']['needs_review'], 0)
        self.assertEqual(payload['sections'][0]['claims'][0]['sources'][0]['ref'], 'R2.M1')


if __name__ == '__main__':
    unittest.main()
