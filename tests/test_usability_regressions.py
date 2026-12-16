"""Regression tests for DBLP anti-bot handling, real corpus auditing, PRISMA-S status,
candidate duplicate hints, claim-check context/cross-study cues, and carry-forward provider inheritance.
"""
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app' / 'backend'))

import audit as audit_module  # noqa: E402
import service  # noqa: E402
from research import cache, claims, corpus, dblp, http, prisma_log, records  # noqa: E402
from tests.research import fakes  # noqa: E402


class FakeRuntime:
    def start(self, request):
        raise RuntimeError('not used')


class UsabilityBackendRegressionsTests(unittest.TestCase):
    def test_dblp_anubis_202_html_raises_antibot_blocked_and_resilient_json(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        transport = fakes.FakeTransport()
        clock = fakes.FakeClock()
        web = http.Http(transport=transport, clock=clock, sleep=clock.sleep)
        store = cache.Cache(Path(tmp.name) / 'cache')
        src = dblp.Source(http=web, credentials=fakes.FakeCredentials({}), cache=store, clock=clock)

        anubis_html = (
            b'<!doctype html><html lang="en"><head><title>Making sure you&#39;re not a bot!</title>'
            b'<script id="anubis_challenge" type="application/json">{}</script></head><body></body></html>'
        )
        transport.add(
            'dblp.org', '/search/publ/api',
            (202, {'content-type': 'text/html; charset=utf-8'}, anubis_html),
            times=1,
        )
        with self.assertRaises(http.AntiBotBlocked) as caught:
            src.search('spaced repetition', limit=5)
        self.assertEqual(caught.exception.code, 'blocked')
        self.assertIn('anti-bot', str(caught.exception).lower())

        # Resilient parsing when DBLP returns non-standard author/title/ee shapes in JSON.
        transport.add(
            'dblp.org', '/search/publ/api',
            fakes.reply(body={
                'result': {
                    'hits': {
                        'hit': {
                            'info': {
                                'title': {'text': 'Spacing Effects in Learning.'},
                                'authors': ['Nicholas J. Cepeda'],
                                'year': '2008',
                                'venue': {'text': 'PsychSci'},
                                'doi': {'text': '10.1111/j.1467-9280.2008.02209.x'},
                                'ee': {'text': 'https://doi.org/10.1111/j.1467-9280.2008.02209.x'},
                            }
                        }
                    }
                }
            }),
        )
        papers = src.search('spacing effects', limit=5)
        self.assertEqual(len(papers), 1)
        self.assertEqual(papers[0]['title'], 'Spacing Effects in Learning')
        self.assertEqual(papers[0]['authors'], ['Nicholas J. Cepeda'])
        self.assertEqual(papers[0]['doi'], '10.1111/j.1467-9280.2008.02209.x')

    def test_real_audit_log_accepts_all_corpus_actions_and_carry_forward_inherits_provider(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        real_audit = audit_module.AuditLog(root / 'audit')
        app = service.Application(root, audit_api=real_audit, runtime_factory=lambda _: FakeRuntime())
        self.addCleanup(app.scheduler.shutdown, 2)

        created = app.handle('agent_create', {'title': 'Codex Study', 'provider': 'codex', 'model': 'gpt-5'})
        task_id = created['task_id']
        bib = (
            '@article{cepeda2008,\n'
            '  author = {Cepeda, Nicholas J. and Vul, Edward and Rohrer, Doug and Wixted, John T. and Pashler, Harold},\n'
            '  title = {Spacing effects in learning: A temporal ridgeline of optimal retention},\n'
            '  journal = {Psychological Science},\n'
            '  year = {2008},\n'
            '  doi = {10.1111/j.1467-9280.2008.02209.x}\n'
            '}\n'
        )
        imp = app.handle('corpus_import_bibtex', {'task_id': task_id, 'name': 'cepeda.bib', 'bibtex_text': bib})
        sel_id = imp['corpus']['papers'][0]['selection_id']

        # None of these should raise "Audit records need a known actor and kind."
        app.handle('corpus_pdf_attach', {
            'task_id': task_id, 'selection_id': sel_id, 'name': 'cepeda2008.pdf',
            'pdf_text': 'Optimal gap increases with retention interval across 1354 participants.',
        })
        app.handle('corpus_screen', {'task_id': task_id, 'selection_id': sel_id, 'decision': 'include'})
        carried = app.handle('corpus_carry_forward', {
            'task_id': task_id, 'paper_ids': [sel_id], 'title': 'Follow-up Codex Study',
        })
        self.assertEqual(carried['provider'], 'codex')
        self.assertEqual(carried['model'], 'gpt-5')
        child_row = app.store.task(carried['task_id'])
        self.assertEqual(child_row['provider'], 'codex')
        self.assertEqual(child_row['model'], 'gpt-5')

        # Explicit provider override works too.
        carried_claude = app.handle('corpus_carry_forward', {
            'task_id': task_id, 'paper_ids': [sel_id], 'title': 'Explicit Claude Study', 'provider': 'claude',
        })
        self.assertEqual(carried_claude['provider'], 'claude')
        self.assertEqual(app.store.task(carried_claude['task_id'])['provider'], 'claude')

        app.handle('corpus_pdf_remove', {'task_id': task_id, 'selection_id': sel_id})
        self.assertEqual(real_audit.verify(), [])

    def test_prisma_log_marks_attempted_failed_databases_accurately(self):
        task = {'id': 't1', 'title': 'Spacing Review'}
        scope = {'research': {'sources': {'openalex': 'allow', 'dblp': 'allow', 'ieee_xplore': 'off'}}}
        events = [
            {'seq': 1, 'at': '2026-12-15T10:00:00Z', 'kind': 'tool_call',
             'data': {'category': 'research', 'call_id': 'c1', 'tool': 'research_search',
                      'input': {'query': 'spacing effects'}}},
            {'seq': 2, 'at': '2026-12-15T10:00:02Z', 'kind': 'tool_result',
             'data': {'call_id': 'c1', 'status': 'ok',
                      'output': {'text': json.dumps({
                          'searched': ['openalex'],
                          'skipped': [
                              {'source': 'dblp', 'reason': 'blocked'},
                              {'source': 'ieee_xplore', 'reason': 'off'},
                          ],
                          'papers': [{'title': 'Spacing effects in learning', 'year': 2008}],
                      })}}},
        ]
        log = prisma_log.build_log(task, scope, [('Orchestrator', events)], {'papers': [], 'unverified': []})
        by_src = {db['source']: db for db in log['databases']}
        self.assertTrue(by_src['openalex']['queried'])
        self.assertEqual(by_src['openalex']['status'], 'succeeded')
        self.assertTrue(by_src['dblp']['queried'])
        self.assertEqual(by_src['dblp']['status'], 'failed')
        self.assertEqual(by_src['dblp']['failed_calls'], 1)
        self.assertEqual(by_src['dblp']['failure_reasons'], ['blocked'])
        self.assertFalse(by_src['ieee_xplore']['queried'])
        self.assertEqual(by_src['ieee_xplore']['status'], 'not_queried')

        md = prisma_log.to_markdown(log)
        self.assertIn('| DBLP | Attempted (1 failed: blocked by anti-bot check) | allow |', md)
        self.assertIn('| IEEE Xplore | No (off in scope) | off |', md)

    def test_candidate_duplicate_flags_noisy_s2_record_without_merging_or_breaking_exact_dedup(self):
        verified = records.make(
            'crossref',
            title='Spacing effects in learning: A temporal ridgeline of optimal retention',
            authors=['Nicholas J. Cepeda', 'Edward Vul', 'Doug Rohrer'],
            year=2008,
            doi='10.1111/j.1467-9280.2008.02209.x',
        )
        noisy_s2 = records.make(
            'semantic_scholar',
            title='Spacing effects in learning: A temporal ridgeline of optimal retention (PDF Reprint)',
            authors=[],
            year=2008,
            doi=None,
        )
        unrelated = records.make(
            'crossref',
            title='Retrieval practice produces more learning than elaborative studying',
            authors=['Jeffrey D. Karpicke', 'Janell R. Blunt'],
            year=2011,
            doi='10.1126/science.1199327',
        )
        self.assertFalse(records.same_paper(verified, noisy_s2))
        self.assertTrue(records.possible_duplicate(verified, noisy_s2))
        self.assertFalse(records.possible_duplicate(verified, unrelated))

        c = corpus.empty()
        corpus.add_papers(c, [verified, noisy_s2, unrelated], {'tool': 'research_search', 'query': 'spacing'})
        c['papers'][0]['check'] = {'status': 'verified', 'by': 'orchestrator', 'at': '2026-12-15T10:00:00Z', 'refs': []}
        corpus.ensure_selection_ids(c, 'task-1')
        corpus.annotate_possible_duplicates(c)

        self.assertEqual(len(c['papers']), 3)
        self.assertNotIn('possible_duplicate_of', c['papers'][0])
        self.assertIn('possible_duplicate_of', c['papers'][1])
        self.assertEqual(c['papers'][1]['possible_duplicate_of']['doi'], '10.1111/j.1467-9280.2008.02209.x')
        self.assertTrue(c['papers'][1]['possible_duplicate_of']['verified'])
        self.assertNotIn('possible_duplicate_of', c['papers'][2])

    def test_claims_retain_preceding_context_flag_cross_study_and_report_source_counts(self):
        report = (
            '# Spacing Report\n\n'
            'Participants waited 7 days between sessions. That corresponds to a 168-hour lag [1]. '
            'Effect sizes varied across studies depending on retention interval [1, 2].\n\n'
            '## References\n'
            '1. Cepeda et al. (2008). Spacing effects in learning. doi:10.1111/j.1467-9280.2008.02209.x\n'
            '2. Karpicke & Blunt (2011). Retrieval practice. doi:10.1126/science.1199327\n'
        )
        c = {
            'papers': [
                {'paper': {'title': 'Spacing effects in learning', 'doi': '10.1111/j.1467-9280.2008.02209.x',
                           'abstract': 'Optimal lag depends on retention interval.'}},
                {'paper': {'title': 'Retrieval practice', 'doi': '10.1126/science.1199327',
                           'abstract': 'Retrieval practice improves recall.'}},
            ]
        }
        started = claims.start(report, c, '2026-12-15T10:00:00Z')
        self.assertEqual(len(started['claims']), 3)
        # First claim retains preceding sentence with "7 days" numerical context.
        self.assertEqual(started['claims'][0].get('context'), 'Participants waited 7 days between sessions.')
        # Multi-citation / cross-study claims are flagged.
        self.assertTrue(started['claims'][1].get('cross_study'))
        self.assertTrue(started['claims'][2].get('cross_study'))

        # Simulate one claim upgraded to full text and verify source_counts accuracy.
        started['claims'][0]['source_kind'] = 'full text'
        pend = claims.pending(started)
        self.assertEqual(pend['claims'][0]['context'], 'Participants waited 7 days between sessions.')
        self.assertTrue(pend['claims'][1]['cross_study'])
        self.assertEqual(pend['claims'][1]['other_refs_in_sentence'], [2])
        self.assertEqual(pend['source_counts'], {'full_text': 1, 'abstract': 2, 'none': 0})


if __name__ == '__main__':
    unittest.main()
