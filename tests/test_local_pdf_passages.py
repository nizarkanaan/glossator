"""Tests for local PDF attachment, full-text passage reading, and paywalled Claim Check / Evidence Table support."""
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app/backend'))
sys.path.insert(0, str(ROOT / 'tests'))

import scheduler  # noqa: E402
import service  # noqa: E402
from agent_fakes import FakeAudit, FakeRuntime, wait_for  # noqa: E402
from research import fulltext as research_fulltext  # noqa: E402


PAYWALLED_BIB = r"""
@article{paywall2024,
  title = {Closed-Access Thermal Latency in Datacenters},
  author = {Ada Example and Bo Sample},
  journal = {Paywalled Systems Journal},
  year = {2024},
  doi = {10.5555/paywalled.2024},
  abstract = {We study thermal throttling across production clusters.}
}
"""

PAYWALLED_PDF_TEXT = (
    '1. Introduction\n'
    'Datacenter thermal throttling degrades tail latency under sustained burst loads.\n\n'
    '2. Experimental Setup\n'
    'We evaluated 64 dual-socket servers over a 14-day production trace with ambient cooling at 24C.\n\n'
    '3. Results\n'
    'Our adaptive fan-curve controller reduced p99 tail latency by 37.4% compared to the baseline '
    'while keeping peak die temperature below 78C across all 64 nodes.\n'
)


def _no_network_fulltext(*_args, **_kwargs):
    raise AssertionError('Local PDF path must not trigger network fulltext fetching')


class LocalPdfPassagesTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.runtime = FakeRuntime()
        self.audit = FakeAudit()
        self.app = service.Application(
            self.root,
            audit_api=self.audit,
            runtime_factory=lambda _: self.runtime,
        )
        self.addCleanup(self.app.scheduler.shutdown, 2)
        self.app.scheduler.fulltext = _no_network_fulltext
        self.task_id = self.app.handle('agent_create', {
            'title': 'Paywalled datacenter study',
            'provider': 'codex',
        })['task_id']
        # Approve scope so research tools and runs can execute.
        got = self.app.handle('scope_get', {'task_id': self.task_id})
        self.app.handle('scope_approve', {
            'task_id': self.task_id,
            'scope_version': got['scope']['version'],
            'scope_digest': got['scope_digest'],
        })
        imported = self.app.handle('corpus_import_bibtex', {
            'task_id': self.task_id,
            'name': 'paywalled.bib',
            'bibtex_text': PAYWALLED_BIB,
        })
        self.entry = imported['corpus']['papers'][0]
        self.selection_id = self.entry['selection_id']
        self.paper = self.entry['paper']

    def test_attach_and_remove_local_pdf_updates_corpus_cache_and_audit(self):
        attached = self.app.handle('corpus_pdf_attach', {
            'task_id': self.task_id,
            'selection_id': self.selection_id,
            'name': 'paywall2024.pdf',
            'pdf_text': PAYWALLED_PDF_TEXT,
        })
        self.assertEqual(attached['local_pdf']['filename'], 'paywall2024.pdf')
        self.assertGreater(attached['local_pdf']['chars'], 100)
        self.assertEqual(attached['corpus']['papers'][0]['local_pdf']['filename'], 'paywall2024.pdf')

        cached = self.root / 'tasks' / self.task_id / 'fulltext' / (research_fulltext.cache_key(self.paper) + '.txt')
        self.assertTrue(cached.is_file())
        self.assertIn('37.4%', cached.read_text(encoding='utf-8'))

        # Audit records the attach without leaking raw paper text.
        attach_audit = [r for r in self.audit.records
                        if r.get('kind') == 'action' and (r.get('request') or {}).get('action') == 'corpus_pdf_attach']
        self.assertEqual(len(attach_audit), 1)
        self.assertNotIn('37.4%', str(attach_audit[0]))

        # Remove cleans up both metadata and cached text.
        removed = self.app.handle('corpus_pdf_remove', {
            'task_id': self.task_id,
            'selection_id': self.selection_id,
        })
        self.assertEqual(removed['selection_id'], self.selection_id)
        self.assertNotIn('local_pdf', removed['corpus']['papers'][0])
        self.assertFalse(cached.exists())
        remove_audit = [r for r in self.audit.records
                        if r.get('kind') == 'action' and (r.get('request') or {}).get('action') == 'corpus_pdf_remove']
        self.assertEqual(len(remove_audit), 1)

    def test_attach_and_remove_validation_rejects_bad_inputs(self):
        for bad in (
            {'task_id': self.task_id},
            {'task_id': self.task_id, 'selection_id': 'short', 'name': 'a.pdf', 'pdf_text': 'ok'},
            {'task_id': self.task_id, 'selection_id': self.selection_id, 'name': 'a.txt', 'pdf_text': 'ok'},
            {'task_id': self.task_id, 'selection_id': self.selection_id, 'name': '../a.pdf', 'pdf_text': 'ok'},
            {'task_id': self.task_id, 'selection_id': self.selection_id, 'name': 'a.pdf', 'pdf_text': '   \n\t  '},
            {'task_id': self.task_id, 'selection_id': '0' * 64, 'name': 'a.pdf', 'pdf_text': 'ok'},
        ):
            with self.assertRaises(ValueError):
                self.app.handle('corpus_pdf_attach', bad)
        for bad_rm in (
            {'task_id': self.task_id},
            {'task_id': self.task_id, 'selection_id': 'not-hex'},
            {'task_id': self.task_id, 'selection_id': '0' * 64},
        ):
            with self.assertRaises(ValueError):
                self.app.handle('corpus_pdf_remove', bad_rm)

    def test_research_passages_tool_reads_attached_pdf_and_falls_back_to_abstract(self):
        seen = {}

        def script(_session, _text, ctx):
            # Before PDF is attached: falls back to abstract.
            seen['before'] = ctx.call_tool('research_passages', {
                'id': self.selection_id,
                'query': 'thermal throttling clusters',
                'limit': 2,
            })
            # Attach local PDF mid-test and query again by DOI.
            self.app.handle('corpus_pdf_attach', {
                'task_id': self.task_id,
                'selection_id': self.selection_id,
                'name': 'paywall2024.pdf',
                'pdf_text': PAYWALLED_PDF_TEXT,
            })
            seen['after'] = ctx.call_tool('research_passages', {
                'id': self.paper['doi'],
                'query': 'p99 tail latency adaptive fan-curve',
                'limit': 3,
            })
            try:
                seen['missing'] = ctx.call_tool('research_passages', {'id': '10.5555/nonexistent', 'query': 'latency'})
            except ValueError as err:
                seen['missing'] = {'error': str(err)}
            return {'text': 'Done.'}

        self.runtime.script = script
        self.app.handle('agent_message', {'task_id': self.task_id, 'text': 'Read passages'})
        wait_for(lambda: self.app.store.task(self.task_id)['agent']['state'] in scheduler.TERMINAL + ('idle',),
                 message='passages turn finished')

        self.assertEqual(seen['before']['source'], 'abstract_only')
        self.assertIn('thermal throttling', seen['before']['passages'][0])

        self.assertEqual(seen['after']['source'], 'local_pdf')
        self.assertEqual(seen['after']['filename'], 'paywall2024.pdf')
        self.assertTrue(any('37.4%' in p for p in seen['after']['passages']))
        self.assertEqual(seen['missing']['error']['code'], 'invalid_request')
        self.assertIn('No matching paper', seen['missing']['error']['message'])

    def test_claims_pending_and_table_pending_use_attached_pdf_without_network(self):
        # Attach local PDF to paywalled paper (no arxiv_id, no oa_url).
        self.app.handle('corpus_pdf_attach', {
            'task_id': self.task_id,
            'selection_id': self.selection_id,
            'name': 'paywall2024.pdf',
            'pdf_text': PAYWALLED_PDF_TEXT,
        })
        # Save a report citing this paywalled paper as [1].
        report = (
            '# Thermal Latency\n\n'
            'Adaptive fan curves reduce p99 tail latency by 37.4% across 64 servers [1].\n\n'
            '## References\n\n'
            '[1] Ada Example, Bo Sample (2024). Closed-Access Thermal Latency in Datacenters. '
            'https://doi.org/10.5555/paywalled.2024\n'
        )
        out_dir = self.root / 'tasks' / self.task_id / 'outputs'
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / 'report.md').write_text(report, encoding='utf-8')
        # Start Claim Check and Evidence Table on this paywalled paper.
        self.app.handle('claims_start', {'task_id': self.task_id})
        self.app.handle('table_start', {
            'task_id': self.task_id,
            'rows': 'selected',
            'paper_ids': [self.selection_id],
            'columns': [{
                'id': 'latency_drop',
                'name': 'Tail latency reduction',
                'instruction': 'Extract the reported p99 tail latency reduction and server count.',
                'numeric': False,
            }],
        })

        seen = {}

        def script(_session, _text, ctx):
            seen['claims'] = ctx.call_tool('claims_pending', {})
            seen['table'] = ctx.call_tool('table_pending', {})
            return {'text': 'Checked.'}

        self.runtime.script = script
        self.app.handle('agent_message', {'task_id': self.task_id, 'text': 'Check claims and table'})
        wait_for(lambda: self.app.store.task(self.task_id)['agent']['state'] in scheduler.TERMINAL + ('idle',),
                 message='claims and table turn finished')

        claim_source = seen['claims']['claims'][0]['source']
        self.assertEqual(claim_source['kind'], 'full text')
        self.assertIn('37.4%', claim_source['text'])

        table_source = seen['table']['rows'][0]['source']
        self.assertEqual(table_source['kind'], 'full text')
        self.assertIn('37.4%', table_source['text'])


if __name__ == '__main__':
    unittest.main()
