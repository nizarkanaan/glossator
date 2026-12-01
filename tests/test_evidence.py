"""Two-agent evidence table (docs/design/specs/2026-11-20-evidence-table-design.md)."""
import csv
import io
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app/backend'))

from research import evidence  # noqa: E402

PAPERS = [{'title': 'Fallback across operators', 'year': 2020, 'doi': '10.5555/a',
           'abstract': 'We studied 1,200 emergency calls in 40 outages. Fallback succeeded in most of them.'},
          {'title': 'Recovery timing', 'year': 2021, 'doi': '10.5555/b', 'abstract': 'A simulation of recovery timing.'}]
COLS = evidence.columns([{'name': 'Sample size', 'instruction': 'How many calls.', 'numeric': True},
                         {'name': 'Study design', 'instruction': 'The kind of study.'}])


def table():
    t = evidence.start(COLS, PAPERS, 't0')
    for row in t['rows']:
        evidence.attach(row, None, COLS)
    return t


class ModelTests(unittest.TestCase):
    def test_columns_are_checked_and_get_unique_ids(self):
        cols = evidence.columns([{'name': 'Method', 'instruction': 'x'}, {'name': 'Method', 'instruction': 'y'}])
        self.assertEqual([c['id'] for c in cols], ['method', 'method-2'])
        for bad in ([], [{'name': '', 'instruction': 'x'}], [{'name': 'a', 'instruction': 'x'}] * 11, 'x'):
            with self.assertRaises(ValueError):
                evidence.columns(bad)

    def test_rows_come_from_cited_references_or_checked_papers(self):
        report = ('# R\n\nText [1] [2].\n\n## References\n\n1. A (2020). Fallback across operators. doi:10.5555/a\n'
                  '2. B (2021). Recovery timing in networks of many kinds. doi:10.5555/b\n3. Unknown.\n')
        corpus = {'papers': [{'paper': PAPERS[0], 'check': {'status': 'verified'}}, {'paper': PAPERS[1], 'check': None}]}
        self.assertEqual([p['title'] for p in evidence.rows_from('cited', report, corpus)],
                         ['Fallback across operators', 'Recovery timing'])
        self.assertEqual([p['title'] for p in evidence.rows_from('checked', None, corpus)], ['Fallback across operators'])
        with self.assertRaisesRegex(ValueError, 'Save a report first'):
            evidence.rows_from('cited', None, corpus)

    def test_each_provider_fills_its_own_values_with_quotes_from_the_source(self):
        t = table()
        out = evidence.record(t, 'claude', [
            {'row': 'r1', 'column': 'sample-size', 'value': '1,200', 'quote': 'We studied 1,200 emergency calls'},
            {'row': 'r1', 'column': 'study-design', 'value': 'Field study', 'quote': 'made up words'},
            {'row': 'r2', 'column': 'sample-size', 'value': 'not reported'},
            {'row': 'r9', 'column': 'x', 'value': 'v', 'quote': 'q'}], 't1')
        self.assertEqual(out['recorded'], 2)
        self.assertEqual([r['error'] for r in out['rejected']], ['The quote is not in the source text.', 'Unknown row or column.'])
        again = evidence.record(t, 'claude', [{'row': 'r1', 'column': 'sample-size', 'value': '1200', 'quote': '1,200'}], 't2')
        self.assertEqual(again['rejected'][0]['error'], 'You already filled this cell.')
        self.assertEqual(evidence.pending_rows(t, 'claude'), ['r1', 'r2'])  # Still missing cells in both rows.
        self.assertEqual(evidence.pending(t, 'claude', ['r1'])['rows'][0]['missing'], ['study-design'])

    def test_comparison_agree_check_disagree_not_reported_and_resolve(self):
        t = table()
        evidence.record(t, 'claude', [
            {'row': 'r1', 'column': 'sample-size', 'value': '1,200 ', 'quote': '1,200'},
            {'row': 'r1', 'column': 'study-design', 'value': 'Field study', 'quote': 'We studied'},
            {'row': 'r2', 'column': 'sample-size', 'value': 'Not reported'},
            {'row': 'r2', 'column': 'study-design', 'value': 'Simulation', 'quote': 'A simulation'}], 't1')
        evidence.record(t, 'codex', [
            {'row': 'r1', 'column': 'sample-size', 'value': '1200', 'quote': '1,200 emergency calls'},
            {'row': 'r1', 'column': 'study-design', 'value': 'Observational', 'quote': 'We studied'},
            {'row': 'r2', 'column': 'sample-size', 'value': 'not reported'},
            {'row': 'r2', 'column': 'study-design', 'value': 'simulation.', 'quote': 'simulation'}], 't2')
        cells = {(r['id'], c): v['status'] for r in evidence.public(t)['table']['rows'] for c, v in r['cells'].items()}
        self.assertEqual(cells, {('r1', 'sample-size'): 'check', ('r1', 'study-design'): 'disagree',
                                 ('r2', 'sample-size'): 'not_reported', ('r2', 'study-design'): 'agree'})
        evidence.resolve(t, 'r1', 'study-design', 'Field study (observational)', 't3')
        counts = evidence.counts(t)
        self.assertEqual((counts['resolved'], counts['disagree'], counts['check']), (1, 0, 1))
        rows = list(csv.reader(io.StringIO(evidence.to_csv(t))))
        self.assertEqual(rows[0], ['Paper', 'Sample size', 'Study design', 'Sample size status', 'Study design status',
                                   'Paper ID', 'Retraction status', 'Source type'])
        self.assertEqual(rows[1], ['Fallback across operators (2020)', '1,200', 'Field study (observational)', 'check', 'resolved',
                                   'doi:10.5555/a', 'unknown', 'abstract'])
        self.assertEqual(rows[2][1:3], ['Not reported', 'Simulation'])

    def test_numeric_review_exports_the_decision_and_preserves_both_extractions(self):
        t = table()
        for provider in ('claude', 'codex'):
            evidence.record(t, provider, [{'row': 'r1', 'column': 'sample-size',
                                           'value': '40', 'quote': '40 outages'}], 't1')
        cell = t['cells']['r1']['sample-size']
        for decision, expected_value, expected_status in (
                ('40', '40', 'resolved'), (None, '40', 'check'), ('1200', '1200', 'resolved')):
            evidence.resolve(t, 'r1', 'sample-size', decision, 't2')
            exported = list(csv.DictReader(io.StringIO(evidence.to_csv(t))))[0]
            self.assertEqual((exported['Sample size'], exported['Sample size status']),
                             (expected_value, expected_status))
            self.assertEqual([(v['value'], v['quote']) for v in cell['values'].values()],
                             [('40', '40 outages'), ('40', '40 outages')])

    def test_csv_neutralises_formulas(self):
        t = table()
        evidence.resolve(t, 'r1', 'study-design', '=HYPERLINK("x")', 't')
        self.assertEqual(list(csv.reader(io.StringIO(evidence.to_csv(t))))[1][2], '\'=HYPERLINK("x")')

    def test_export_identifies_papers_and_the_actual_source_available_for_extraction(self):
        papers = [dict(PAPERS[0], arxiv_id='2101.00001', retracted=True),
                  {'title': 'Preprint', 'arxiv_id': '2101.00002', 'abstract': 'A short abstract.'},
                  {'title': 'Indexed', 's2_id': 'abc42', 'retracted': False},
                  {'title': 'Waiting', 'openalex_id': 'W42'}, {'title': 'Unidentified'}]
        t = evidence.start(COLS, papers, 't0')
        evidence.attach(t['rows'][0], 'Our sample of emergency calls came from recorded outage events.', COLS)
        evidence.attach(t['rows'][1], None, COLS)
        evidence.attach(t['rows'][2], None, COLS)
        rows = list(csv.DictReader(io.StringIO(evidence.to_csv(t))))
        self.assertEqual([(r['Paper ID'], r['Retraction status'], r['Source type']) for r in rows],
                         [('doi:10.5555/a', 'retracted', 'full-text passages'),
                          ('arXiv:2101.00002', 'unknown', 'abstract'),
                          ('s2:abc42', 'not flagged by source', 'no readable text'),
                          ('openalex:W42', 'unknown', 'not yet examined'),
                          ('', 'unknown', 'not yet examined')])

    def test_export_keeps_custom_fields_distinct_from_paper_metadata(self):
        columns = evidence.columns([{'name': 'Source type', 'instruction': 'Classify the publication.'}])
        t = evidence.start(columns, PAPERS, 't0')
        evidence.resolve(t, 'r1', 'source-type', 'Technical report', 't1')
        [first, _] = list(csv.DictReader(io.StringIO(evidence.to_csv(t))))
        self.assertEqual(first['Source type'], 'Technical report')
        self.assertEqual(first['Source type (paper metadata)'], 'not yet examined')

    def test_legacy_export_uses_only_unambiguous_corpus_metadata(self):
        legacy = {'title': 'Boundary conditions', 'year': 2022, 'authors': ['R. Rao']}
        paper = dict(legacy, doi='10.5555/boundary')
        t = evidence.start(COLS, [legacy, paper], 't0')
        entries = [{'paper': dict(legacy, s2_id='exact'), 'check': {'status': 'verified'}},
                   {'paper': dict(paper, retracted=False), 'check': {'status': 'retracted'}},
                   {'paper': dict(legacy, doi='10.5555/other', authors=['L. Smith'], retracted=True)}]
        def exported(entries):
            return list(csv.DictReader(io.StringIO(evidence.to_csv(t, {'papers': entries}))))
        ambiguous, exact = exported(entries)
        self.assertEqual((ambiguous['Paper ID'], ambiguous['Retraction status']), ('', 'unknown'))
        self.assertEqual((exact['Paper ID'], exact['Retraction status']), ('doi:10.5555/boundary', 'retracted'))
        matched, conflicting = exported(entries[:1] + entries[2:])
        self.assertEqual((matched['Paper ID'], matched['Retraction status']), ('s2:exact', 'unknown'))
        self.assertEqual((conflicting['Paper ID'], conflicting['Retraction status']), ('doi:10.5555/boundary', 'unknown'))

    def test_new_rows_preserve_checker_only_retractions_without_bibliographic_ids(self):
        paper = {'title': 'A study published without identifiers'}
        corpus = {'papers': [{'paper': paper, 'check': {'status': 'retracted'}}]}
        report = '# Research\n\nA claim [1].\n\n## References\n\n1. A study published without identifiers.\n'
        for mode in ('cited', 'checked'):
            with self.subTest(mode=mode):
                papers = evidence.rows_from(mode, report, corpus)
                t = evidence.start(COLS, papers, 't0')
                [row] = list(csv.DictReader(io.StringIO(evidence.to_csv(t))))
                self.assertEqual(row['Retraction status'], 'retracted')
        self.assertNotIn('retracted', paper)

    def test_cited_export_keeps_the_retraction_for_the_exact_doi_in_the_report(self):
        title = 'Emergency call fallback across operators'
        corpus = {'papers': [
            {'paper': {'title': title, 'doi': '10.5555/fieldstudy', 'retracted': False}},
            {'paper': {'title': title + ' during outages', 'doi': '10.5555/field_study'},
             'check': {'status': 'retracted'}}]}
        report = '# R\n\nResult [1].\n\n## References\n\n1. A. **' + title + ' during outages**. doi:10.5555/field_study.\n'
        t = evidence.start(COLS, evidence.rows_from('cited', report, corpus), 't0')
        [row] = list(csv.DictReader(io.StringIO(evidence.to_csv(t, corpus))))
        self.assertEqual((row['Paper ID'], row['Retraction status']), ('doi:10.5555/field_study', 'retracted'))

    def test_older_arxiv_doi_can_be_enriched_with_its_publication_doi(self):
        preprint = {'title': 'Preprint', 'arxiv_id': '2202.00001', 'doi': '10.48550/arxiv.2202.00001'}
        t = evidence.start(COLS, [preprint], 't0')
        published = dict(preprint, doi='10.5555/published')
        corpus = {'papers': [{'paper': published, 'check': {'status': 'retracted'}}]}
        [row] = list(csv.DictReader(io.StringIO(evidence.to_csv(t, corpus))))
        self.assertEqual((row['Paper ID'], row['Retraction status']), ('doi:10.5555/published', 'retracted'))

    def test_new_snapshot_follows_its_exact_corpus_entry_when_the_paper_is_identified_later(self):
        entry = {'selection_id': '4' * 64, 'paper': {'title': 'Early title'}, 'check': {'status': 'verified'}}
        corpus = {'papers': [entry]}
        t = evidence.start(COLS, evidence.rows_from('checked', None, corpus), 't0')
        entry['paper'].update(title='Published title', doi='10.5555/new')
        entry['check']['status'] = 'retracted'
        [row] = list(csv.DictReader(io.StringIO(evidence.to_csv(t, corpus))))
        self.assertEqual((row['Paper'], row['Paper ID'], row['Retraction status']),
                         ('Early title', 'doi:10.5555/new', 'retracted'))


if __name__ == '__main__':
    unittest.main()
