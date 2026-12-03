"""Tests for Zotero/BibTeX reading-list import and PRISMA-S systematic-review search logs."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app/backend'))
sys.path.insert(0, str(ROOT / 'tests'))

import service  # noqa: E402
from agent_fakes import FakeAudit, FakeRuntime  # noqa: E402
from research import bibtex_import, prisma_log  # noqa: E402


SAMPLE_ZOTERO_BIB = r"""
@comment{Exported by Zotero Better BibTeX}
@string{neurips = "Advances in Neural Information Processing Systems"}

@inproceedings{vaswani2017attention,
  title = {{Attention} Is All You Need},
  author = {Vaswani, Ashish and Shazeer, Noam and {Google Brain}},
  booktitle = neurips,
  year = {2017},
  doi = {https://doi.org/10.48550/arXiv.1706.03762},
  abstract = {The dominant sequence transduction models are based on complex recurrent or convolutional networks.},
  url = {https://arxiv.org/abs/1706.03762}
}

@article{muller2022cache,
  title = {Warming {\"U}ber-Caches for {SQL} Workloads},
  author = {M{\"u}ller, Clara and O'Connor, Liam and others},
  journaltitle = {Journal of Systems \& Storage},
  date = {2022-05-14},
  doi = {10.5555/cache.2022},
  url = {http://insecure.example/ignore-me}
}

@misc{preprint2024,
  title = {Deterministic Slicing Benchmarks},
  author = {Kanaan, Nizar},
  eprint = {2401.01234v2},
  archivePrefix = {arXiv},
  year = 2024
}

@misc{empty_entry,
  note = {No title or identifier, should be skipped.}
}
"""


class BibtexImportParserTests(unittest.TestCase):
    def test_parses_zotero_bibtex_macros_diacritics_authors_and_identifiers(self):
        parsed = bibtex_import.parse('\ufeff' + SAMPLE_ZOTERO_BIB)
        self.assertEqual(parsed['parsed'], 3)
        self.assertEqual(parsed['skipped'], 1)
        first, second, third = parsed['papers']

        self.assertEqual(first['title'], 'Attention Is All You Need')
        self.assertEqual(first['authors'], ['Ashish Vaswani', 'Noam Shazeer', 'Google Brain'])
        self.assertEqual(first['venue'], 'Advances in Neural Information Processing Systems')
        self.assertEqual(first['year'], 2017)
        self.assertEqual(first['doi'], '10.48550/arxiv.1706.03762')
        self.assertEqual(first['arxiv_id'], '1706.03762')
        self.assertEqual(first['sources'], ['bibtex_import'])
        self.assertIn('sequence transduction', first['abstract'])

        self.assertEqual(second['title'], 'Warming Über-Caches for SQL Workloads')
        self.assertEqual(second['authors'], ['Clara Müller', "Liam O'Connor"])
        self.assertEqual(second['venue'], 'Journal of Systems & Storage')
        self.assertEqual(second['year'], 2022)
        self.assertEqual(second['doi'], '10.5555/cache.2022')
        # Plain http URL is dropped; falls back to https DOI link.
        self.assertEqual(second['url'], 'https://doi.org/10.5555/cache.2022')

        self.assertEqual(third['arxiv_id'], '2401.01234')
        self.assertEqual(third['url'], 'https://arxiv.org/abs/2401.01234')

    def test_rejects_empty_or_oversized_bibtex(self):
        for bad in ('', '   ', 'x' * (bibtex_import.MAX_BIBTEX_BYTES + 1)):
            with self.assertRaises(ValueError):
                bibtex_import.parse(bad)


class PrismaLogBuilderTests(unittest.TestCase):
    def test_builds_prisma_s_log_from_events_search_metadata_and_imports(self):
        task = {'id': 'task-sr', 'title': 'Systematic review of cache warming'}
        scope = {'research': {'sources': {'openalex': 'allow', 'arxiv': 'allow', 'ieee_xplore': 'off', 'fulltext': 'ask'}}}
        p1 = {'title': 'Paper One', 'doi': '10.5555/one', 'year': 2022, 'sources': ['openalex']}
        p2 = {'title': 'Paper Two', 'doi': '10.5555/two', 'year': 2023, 'sources': ['arxiv']}
        root_events = [
            {'seq': 1, 'at': '2026-12-03T10:00:00Z', 'kind': 'tool_call', 'data': {
                'call_id': 'res_1', 'category': 'research', 'tool': 'research_search',
                'input': {'tool': 'research_search', 'query': 'cache warming | <script>'},
            }},
            {'seq': 2, 'at': '2026-12-03T10:00:02Z', 'kind': 'tool_result', 'data': {
                'call_id': 'res_1', 'status': 'ok',
                'output': {'text': json.dumps({
                    'papers': [p1, p2], 'searched': ['openalex', 'arxiv'],
                    'skipped': [{'source': 'ieee_xplore', 'reason': 'off'}],
                }), 'truncated': False},
            }},
        ]
        child_events = [
            {'seq': 1, 'at': '2026-12-03T10:01:00Z', 'kind': 'tool_call', 'data': {
                'call_id': 'res_2', 'category': 'research', 'tool': 'research_citations',
                'input': {'tool': 'research_citations', 'id': '10.5555/one'},
            }},
            {'seq': 2, 'at': '2026-12-03T10:01:02Z', 'kind': 'tool_result', 'data': {
                'call_id': 'res_2', 'status': 'ok',
                'output': {'text': json.dumps({'papers': [p2], 'source': 'openalex', 'skipped': []}), 'truncated': False},
            }},
        ]
        search_log = [
            {'call_id': 'res_1', 'year_from': 2020, 'year_to': 2025, 'limit': 20, 'returned': 2},
            {'call_id': 'res_2', 'direction': 'references', 'limit': 10, 'returned': 1},
        ]
        corpus_data = {
            'v': 1, 'full': False, 'incomplete': 0, 'unverified': [],
            'papers': [
                {'paper': p1, 'found': [{'tool': 'research_search', 'query': 'cache warming', 'member': 'Orchestrator', 'at': '2026-12-03T10:00:02Z'}],
                 'check': {'status': 'verified'}},
                {'paper': p2, 'found': [{'tool': 'research_search', 'query': 'cache warming', 'member': 'Orchestrator', 'at': '2026-12-03T10:00:02Z'}],
                 'check': None},
                {'paper': {'title': 'Imported Paper', 'doi': '10.5555/imp', 'sources': ['bibtex_import']},
                 'found': [{'tool': 'bibtex_import', 'query': 'zotero.bib', 'member': 'Imported', 'at': '2026-12-03T10:05:00Z'}],
                 'check': None},
            ],
        }
        log = prisma_log.build_log(
            task, scope, [('Orchestrator', root_events), ('Researcher', child_events)], corpus_data,
            search_log=search_log, exported_at='2026-12-03T10:10:00Z',
        )
        self.assertEqual(log['schema'], 'glossator.prisma-s-log.v1')
        self.assertEqual(log['date_range'], {'earliest': '2026-12-03T10:00:00Z', 'latest': '2026-12-03T10:01:00Z'})
        self.assertEqual(log['searches'][0]['year_from'], 2020)
        self.assertEqual(log['searches'][0]['year_to'], 2025)
        self.assertEqual(log['searches'][0]['limit'], 20)
        self.assertEqual(log['citation_chasing'][0]['direction'], 'references')
        self.assertEqual(log['imports'], [{'filename': 'zotero.bib', 'at': '2026-12-03T10:05:00Z', 'records': 1}])
        dedup = log['deduplication']
        self.assertEqual(dedup['total_search_calls'], 1)
        self.assertEqual(dedup['total_citation_chasing_calls'], 1)
        self.assertEqual(dedup['records_returned_before_dedup'], 3)
        self.assertEqual(dedup['imported_records'], 1)
        self.assertEqual(dedup['unique_papers_in_corpus'], 3)
        self.assertEqual(dedup['duplicates_removed_estimate'], 1)
        self.assertEqual(dedup['verified_papers'], 1)

        md = prisma_log.to_markdown(log)
        self.assertIn('# PRISMA-S Search Log', md)
        self.assertIn('OpenAlex', md)
        self.assertIn('IEEE Xplore', md)
        self.assertIn('years 2020–2025; limit 20', md)
        self.assertIn('zotero.bib', md)
        self.assertNotIn('<script>', md)


class LibraryApiIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.app = service.Application(self.root, audit_api=FakeAudit(), runtime_factory=lambda _: FakeRuntime())
        self.addCleanup(self.app.scheduler.shutdown, 2)
        self.task_id = self.app.handle('agent_create', {'title': 'Cache Warming Review'})['task_id']
        self.saved_zip = None
        self.staging_paths = []
        self.cancel_save = False

        class FakeBridge:
            def save_panel(_, path, suggested_name):
                self.staging_paths.append(Path(path))
                if self.cancel_save:
                    return {'ok': False, 'error': 'cancelled'}
                self.saved_zip = (suggested_name, Path(path).read_bytes())
                return {'ok': True}

        self.app.bridge = FakeBridge()

    def test_bibtex_import_merges_into_corpus_unverified_and_exports_prisma_zip(self):
        first = self.app.handle('corpus_import_bibtex', {
            'task_id': self.task_id, 'name': 'zotero.bib', 'bibtex_text': SAMPLE_ZOTERO_BIB,
        })
        self.assertEqual((first['parsed'], first['imported'], first['merged'], first['skipped']), (3, 3, 0, 1))
        self.assertEqual(len(first['corpus']['papers']), 3)
        self.assertTrue(all(p['check'] is None for p in first['corpus']['papers']))
        self.assertTrue(all(p.get('selection_id') for p in first['corpus']['papers']))

        # Re-importing the same reading list deduplicates without duplicating papers.
        second = self.app.handle('corpus_import_bibtex', {
            'task_id': self.task_id, 'name': 'zotero.bib', 'bibtex_text': SAMPLE_ZOTERO_BIB,
        })
        self.assertEqual((second['imported'], second['merged']), (0, 3))
        self.assertEqual(len(second['corpus']['papers']), 3)

        # Exporting PRISMA-S log writes a ZIP with Markdown + JSON and removes the staging file.
        exported = self.app.handle('prisma_log_export', {'task_id': self.task_id})
        self.assertEqual(exported['saved'], True)
        self.assertEqual(exported['unique_papers'], 3)
        self.assertEqual(exported['imported_records'], 3)
        self.assertFalse(self.staging_paths[0].exists())
        name, raw = self.saved_zip
        self.assertEqual(name, 'cache-warming-review-prisma-s-log.zip')
        with zipfile.ZipFile(Path(self.tmp.name) / 'check.zip', 'w') as _:
            pass
        (Path(self.tmp.name) / 'out.zip').write_bytes(raw)
        with zipfile.ZipFile(Path(self.tmp.name) / 'out.zip') as archive:
            self.assertEqual(set(archive.namelist()), {'prisma-s-log.md', 'prisma-s-log.json'})
            data = json.loads(archive.read('prisma-s-log.json').decode('utf-8'))
            md = archive.read('prisma-s-log.md').decode('utf-8')
        self.assertEqual(data['schema'], 'glossator.prisma-s-log.v1')
        self.assertEqual(data['imports'][0]['filename'], 'zotero.bib')
        self.assertEqual(data['imports'][0]['records'], 3)
        self.assertIn('zotero.bib', md)

        # Cancelled save panel returns saved: False cleanly.
        self.cancel_save = True
        self.assertEqual(self.app.handle('prisma_log_export', {'task_id': self.task_id}), {'saved': False})

    def test_rejects_bad_bibtex_inputs(self):
        for bad in (
            {'task_id': self.task_id, 'name': 'notes.txt', 'bibtex_text': SAMPLE_ZOTERO_BIB},
            {'task_id': self.task_id, 'name': '../zotero.bib', 'bibtex_text': SAMPLE_ZOTERO_BIB},
            {'task_id': self.task_id, 'name': 'empty.bib', 'bibtex_text': '@comment{nothing here}'},
            {'task_id': 'no-such-task', 'name': 'zotero.bib', 'bibtex_text': SAMPLE_ZOTERO_BIB},
        ):
            with self.subTest(bad=bad['name']), self.assertRaises(ValueError):
                self.app.handle('corpus_import_bibtex', bad)

    def test_corpus_screening_prisma_2020_flow_and_carry_forward_with_pdfs(self):
        imported = self.app.handle('corpus_import_bibtex', {
            'task_id': self.task_id, 'name': 'zotero.bib', 'bibtex_text': SAMPLE_ZOTERO_BIB,
        })
        papers = imported['corpus']['papers']
        s0, s1, s2 = papers[0]['selection_id'], papers[1]['selection_id'], papers[2]['selection_id']

        # Attach a local PDF to the first paper.
        self.app.handle('corpus_pdf_attach', {
            'task_id': self.task_id,
            'selection_id': s0,
            'name': 'attention.pdf',
            'pdf_text': 'Full text of Attention Is All You Need with transformer architecture details.',
        })

        # Screen s0 as include, s1 as exclude with reason, leave s2 unscreened.
        inc = self.app.handle('corpus_screen', {
            'task_id': self.task_id, 'selection_id': s0, 'decision': 'include',
        })
        self.assertEqual(inc['screening']['decision'], 'include')
        exc = self.app.handle('corpus_screen', {
            'task_id': self.task_id, 'selection_id': s1, 'decision': 'exclude', 'reason': 'No SQL baseline',
        })
        self.assertEqual(exc['screening']['decision'], 'exclude')
        self.assertEqual(exc['screening']['reason'], 'No SQL baseline')

        # PRISMA export reflects PRISMA 2020 screening counts and exclusion reasons.
        exported = self.app.handle('prisma_log_export', {'task_id': self.task_id})
        self.assertEqual((exported['included'], exported['excluded']), (1, 1))
        _, raw = self.saved_zip
        (Path(self.tmp.name) / 'screened.zip').write_bytes(raw)
        with zipfile.ZipFile(Path(self.tmp.name) / 'screened.zip') as archive:
            data = json.loads(archive.read('prisma-s-log.json').decode('utf-8'))
            md = archive.read('prisma-s-log.md').decode('utf-8')
        self.assertEqual(data['screening']['records_screened'], 2)
        self.assertEqual(data['screening']['included'], 1)
        self.assertEqual(data['screening']['excluded'], 1)
        self.assertEqual(data['screening']['unscreened'], 1)
        self.assertEqual(data['screening']['fulltext_attached'], 1)
        self.assertEqual(data['screening']['exclusion_reasons'], [{'reason': 'No SQL baseline', 'count': 1}])
        self.assertIn('## 5. PRISMA 2020 screening and inclusion flow', md)
        self.assertIn('No SQL baseline', md)

        # Reject invalid paper_ids without creating an orphaned task.
        before_count = len(list(self.app.store.agent_tasks()))
        with self.assertRaises(ValueError):
            self.app.handle('corpus_carry_forward', {
                'task_id': self.task_id, 'paper_ids': ['0' * 64], 'title': 'Should Not Exist',
            })
        self.assertEqual(len(list(self.app.store.agent_tasks())), before_count)

        # Carry s0 (with attached local PDF) and s2 into a follow-up research study.
        carried = self.app.handle('corpus_carry_forward', {
            'task_id': self.task_id, 'paper_ids': [s0, s2], 'title': 'Follow-up Transformer Study',
        })
        self.assertEqual(carried['carried'], 2)
        dst_corpus = self.app.handle('task_corpus', {'task_id': carried['task_id']})
        self.assertEqual(len(dst_corpus['papers']), 2)
        self.assertEqual(dst_corpus['papers'][0]['found'][0]['tool'], 'carry_forward')
        self.assertEqual(dst_corpus['papers'][0]['local_pdf']['filename'], 'attention.pdf')
        # Verify the fulltext file was copied into the new task's folder.
        ft_files = list((self.root / 'tasks' / carried['task_id'] / 'fulltext').glob('*.txt'))
        self.assertEqual(len(ft_files), 1)
        self.assertIn('transformer architecture', ft_files[0].read_text(encoding='utf-8'))

        # Resetting screening to unscreened removes the screening key.
        cleared = self.app.handle('corpus_screen', {
            'task_id': self.task_id, 'selection_id': s1, 'decision': 'unscreened',
        })
        self.assertIsNone(cleared['screening'])


if __name__ == '__main__':
    unittest.main()
