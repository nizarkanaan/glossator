"""A paragraph is traced to the exact writing-packet rows, without consulting external sources."""
import copy
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app/backend'))
from research.paragraph_audit import audit, audit_draft
from research.writing_packet import packet_files


class ParagraphAuditTests(unittest.TestCase):
    def setUp(self):
        self.quote = 'Study X achieves 43.2% usage reduction as compared to the rule-based solution'
        self.cell = dict(ref='E1', title='Study X', paper_id='doi:10.example/x', corpus_id='entry',
                         column='Reported gain', current_retraction='unknown', retraction='unknown', resolved=None,
                         values=[dict(value='43.2', quote=self.quote, provider='first')])
        self.rows = [
            dict(ref='M1', name='First threshold', value=7, unit='traces', output='table.csv#id=resource'),
            dict(ref='M2', name='Both thresholds and service requirements on the same trace',
                 value=7, unit='traces', output='table.csv#id=joint'),
            dict(ref='M3', name='Median delay', value='0.0000', unit='ms', output='bins.csv#delay'),
        ]
        self.ledger = dict(literature=[self.cell], run=dict(id='run', status='completed', summary=(
            'A simulation with deterministic proxies and synthetic traffic. 7/9 met the composite criterion '
            '(reference: 8/9). No trained policy was evaluated.'), measurements=self.rows, settings='No training.',
            data='Paired synthetic slot traces.'),
            review=dict(uncertainty='Only deterministic schedulers were evaluated on synthetic traffic.'),
            protocol=dict(fields=dict(prediction='Trained policies will meet the threshold on 8 of 9 traces.')))

    def check(self, claim, expected, ref=None):
        row, = audit(self.ledger, claim)['claims']
        self.assertEqual(row['status'], expected, (claim, row))
        if ref:
            self.assertEqual(row['sources'][0]['ref'], ref)
        return row

    def test_untagged_literature_paraphrase_and_joint_count_find_distinct_original_sources(self):
        paragraph = ('Study X reported a 43.2% usage reduction against the rule-based baseline. '
                     'The deterministic schedulers met the joint criterion on 7 of 9 synthetic traces.')
        unchanged = copy.deepcopy(self.ledger)
        lit, measured = audit(self.ledger, paragraph)['claims']
        self.assertEqual([lit['status'], measured['status']], ['traced', 'traced'])
        self.assertEqual(lit['sources'][0]['detail'], self.quote)
        self.assertEqual(lit['sources'][0]['locator'], self.cell['paper_id'])
        self.assertEqual(measured['sources'][0]['ref'], 'M2')
        self.assertEqual(measured['sources'][0]['locator'], 'table.csv#id=joint')
        self.assertIn('7 traces', measured['sources'][0]['detail'])
        self.assertIn('7/9 met the composite criterion', measured['sources'][0]['detail'])
        self.assertIn('Only deterministic schedulers were evaluated on synthetic traffic.', measured['sources'][0]['detail'])
        self.assertEqual(unchanged, self.ledger)

    def test_partial_support_false_attribution_and_plan_targets_require_review(self):
        for claim in (
            'The trained policies met the joint criterion on 7 of 9 synthetic traces [M2].',
            'The deterministic schedulers met the joint criterion on 8 of 9 synthetic traces [M2].',
            'The deterministic schedulers met the joint criterion on 7 of 7 synthetic traces [M2].',
            'The deterministic schedulers missed the joint criterion on 7 of 9 synthetic traces [M2].',
            'The deterministic schedulers met the joint criterion on 7 of 9 production traces [M2].',
            'The deterministic schedulers met the joint criterion on 7 of 9 synthetic users [M2].',
            'The deterministic schedulers met the joint criterion on 7 of 9 synthetic traces and improved fairness [M2].',
            'The joint criterion was met on 7 of 9 synthetic traces [M1].',
        ):
            with self.subTest(claim=claim): self.check(claim, 'needs_review')
        changed = self.check('The trained policies met the joint criterion on 7 of 9 synthetic traces.', 'needs_review', 'M2')
        self.assertIn('trained', changed['reason'].lower())

    def test_explicit_refs_need_grounding_and_do_not_resolve_arbitrary_equality(self):
        row = self.check('Median delay was 0.0000 ms [M3].', 'traced', 'M3')
        self.assertIn('0.0000 ms', row['sources'][0]['detail'])
        for claim in ('Median delay was 0.0000 seconds [M3].', 'Median delay was 3 ms [M3].',
                      'Average delay was 0.0000 ms [M3].', 'No change [M3].', 'It was 7.',
                      'First threshold was -7 traces.', 'First threshold was >7 traces.',
                      'Median delay was 0.0000 ms [M99].', 'Median delay was 0.0000 ms [19].'):
            with self.subTest(claim=claim): self.check(claim, 'needs_review')

    def test_ratio_cannot_be_assigned_to_an_input_incidental_method_or_subset(self):
        self.ledger['review']['uncertainty'] = 'Only two deterministic schedulers were evaluated on synthetic traffic.'
        for subject in ('The traffic', 'The scheduler', 'A deterministic scheduler', 'The static baseline'):
            with self.subTest(subject=subject):
                self.check(subject + ' met the joint criterion on 7 of 9 synthetic traces.', 'needs_review')
        self.check('The deterministic schedulers met the joint criterion on 7 of 9 synthetic traces.', 'traced', 'M2')
        self.ledger['run']['summary'] = ('The static baseline failed every trace. We tested the adaptive scheduler '
                                         'on synthetic traffic. 7/9 met the composite criterion.')
        self.ledger['review']['uncertainty'] = ''
        self.check('The static baseline met the joint criterion on 7 of 9 synthetic traces.', 'needs_review', 'M2')
        self.check('7 of 9 static traces met the joint criterion.', 'needs_review', 'M2')
        self.check('7 of 9 synthetic traces met the joint criterion.', 'traced', 'M2')
        self.ledger['review']['uncertainty'] = ('Only the static baseline was evaluated. '
                                                'Only the adaptive scheduler was tested.')
        self.check('The static baseline met the joint criterion on 7 of 9 synthetic traces.', 'needs_review', 'M2')

    def test_partial_criterion_name_does_not_bind_a_different_observation(self):
        self.ledger['run']['summary'] = '7/9 met the joint accuracy criterion.'
        self.check('7 of 9 traces met the joint accuracy criterion.', 'needs_review', 'M2')

    def test_literature_reversals_and_unsafe_or_missing_passages_stay_flagged(self):
        for text in ('Study X reported a 43.2% usage increase against the rule-based baseline.',
                     'Study Y reported a 43.2% usage reduction against the rule-based baseline.',
                     'Study X reported a 43.2% usage reduction against the neural baseline.',
                     'Study X reported a 43.2% usage reduction against the rule-based baseline and lowered emissions.',
                     'Study X did not achieve a 43.2% usage reduction against the rule-based baseline.'):
            with self.subTest(text=text): self.check(text, 'needs_review')
        self.cell['current_retraction'] = 'retracted'
        self.check(self.quote + ' [E1].', 'needs_review', 'E1')
        self.cell['current_retraction'] = 'unknown'
        self.cell['resolved'] = 'Excluded'
        self.check(self.quote + ' [E1].', 'needs_review', 'E1')
        self.cell['resolved'] = None
        self.cell['values'][0]['quote'] = None
        self.check(self.quote + ' [E1].', 'needs_review', 'E1')

    def test_failed_attempts_and_multiple_matching_rows_do_not_receive_trace_verdict(self):
        self.rows.append(dict(self.rows[2], ref='M4', output='other.csv'))
        self.check('Median delay was 0.0000 ms.', 'needs_review')
        self.ledger['run']['status'] = 'failed'
        self.check('Median delay was 0.0000 ms [M3].', 'needs_review', 'M3')

    def test_numeric_precision_unit_case_and_scientific_qualifiers_have_meaning(self):
        self.rows[2].update(name='Output power', value=5, unit='mW')
        self.check('Output power was 5 mW.', 'traced')
        for example in ('Output power was 5 MW.', 'Output power was .5 mW.', 'Output power was ±5 mW.',
                        'Output power was 5–9 mW.', 'Output power was 5% mW.'):
            with self.subTest(example=example): self.check(example, 'needs_review')
        self.cell['values'][0]['quote'] = 'The system consumed 5 mW/s.'
        self.check('The system consumed 5 mW/s.', 'traced')
        self.check('The system consumed 5 MW/s.', 'needs_review')
        self.check('The system consumed 5 mW/S.', 'needs_review')

    def test_waiting_or_disputed_cells_require_review_even_with_a_passage(self):
        for status in ('waiting', 'disagree', 'not_reported'):
            with self.subTest(status=status):
                self.cell['status'] = status
                self.check(self.quote, 'needs_review', 'E1')

    def test_numeral_led_sentences_are_audited_individually(self):
        p = self.quote + '. 7 of 9 synthetic traces met the joint criterion.'
        self.assertEqual([c['status'] for c in audit(self.ledger, p)['claims']], ['traced', 'traced'])

    def test_reject_empty_overlong_and_excessively_fragmented_input(self):
        for paragraph in (None, '', ' ', 'a' * 6001, 'A. ' * 1000):
            with self.subTest(length=len(paragraph or '')), self.assertRaises(ValueError):
                audit(self.ledger, paragraph)

    def test_exhibit_captions_trace_figure_and_table_claims_and_enforce_exclusions(self):
        self.ledger['exhibits'] = [
            dict(ref='F1', kind='figure', path='figures/tradeoff.png', filename='tradeoff.png',
                 caption='Resource-first reduced PRB allocation by 14.1% across synthetic traces. Only deterministic proxies ran.',
                 measurements=['M2'], outputs=['table.csv#id=joint']),
            dict(ref='T1', kind='table', path='tables/summary.csv', filename='summary.csv',
                 caption='Summary counts across all 9 synthetic traces.',
                 measurements=['M1', 'M2'], outputs=['table.csv#id=resource', 'table.csv#id=joint']),
        ]
        traced = self.check('Figure 1 shows Resource-first reduced PRB allocation by 14.1% across synthetic traces.', 'traced', 'F1')
        self.assertIn('figures/tradeoff.png', traced['sources'][0]['locator'])
        self.assertIn('table.csv#id=joint', traced['sources'][0]['locator'])
        self.check('Summary counts across all 9 synthetic traces [T1].', 'traced', 'T1')
        # Paraphrased mention of Figure 1 surfaces F1 for review rather than losing it.
        suggested = self.check('Figure 1 compares deterministic proxies on synthetic traces.', 'needs_review', 'F1')
        self.assertIn('tradeoff.png', suggested['sources'][0]['label'])
        # Excluded subject still flags needs_review even with [F1].
        excluded = self.check('Trained policies reduced PRB allocation by 14.1% [F1].', 'needs_review', 'F1')
        self.assertIn('trained', excluded['reason'].lower())
        # Unknown exhibit ref is rejected.
        self.check('Figure 9 shows something [F9].', 'needs_review')

    def test_markdown_doi_and_latex_cite_resolve_to_packet_literature_and_flag_unknowns(self):
        self.cell['bibtex_key'] = 'glossator1'
        self.ledger['literature'].append(dict(self.cell, ref='E2', column='Evaluation',
                                              values=[dict(value='testbed', quote='Evaluated on a testbed.', provider='first')]))
        self.check('Study X achieves 43.2% usage reduction as compared to the rule-based solution ([Author, 2021](https://doi.org/10.example/x)).',
                   'traced', 'E1')
        self.check(r'Study X achieves 43.2% usage reduction as compared to the rule-based solution \cite{glossator1}.',
                   'traced', 'E1')
        self.check(r'Evaluated on a testbed \citep{glossator1}.', 'traced', 'E2')
        # Partial match still surfaces E1 without claiming the author-year label is an unknown ref.
        partial = self.check('Study X used 43.2% fewer resources than a rule-based baseline ([Author, 2021](https://doi.org/10.example/x)).',
                             'needs_review', 'E1')
        self.assertNotIn('Reference outside', partial['reason'])
        # Unknown DOI and unknown BibTeX key are flagged as outside the packet.
        for bad in (
            'Study X achieves 43.2% usage reduction ([Other, 2025](https://doi.org/10.9999/missing)).',
            r'Study X achieves 43.2% usage reduction \cite{unknown2025}.',
        ):
            with self.subTest(bad=bad):
                row = self.check(bad, 'needs_review')
                self.assertIn('Reference outside the selected packet', row['reason'])

    def test_full_latex_and_markdown_draft_audit_checks_sections_citations_and_figures(self):
        self.cell['bibtex_key'] = 'glossator1'
        self.ledger['exhibits'] = [
            dict(ref='F1', kind='figure', path='figures/tradeoff.png', filename='tradeoff.png',
                 caption='Only deterministic schedulers ran on synthetic traffic.',
                 measurements=['M2'], outputs=['table.csv#id=joint']),
        ]
        tex = r"""
\documentclass{article}
\usepackage{graphicx}
\begin{document}
% This comment should not be audited: 99% fabricated gain.
\section{Prior Context}
\textbf{Study X} achieves 43.2\% usage reduction as compared to the rule-based solution \cite{glossator1}.
\section{Results}
The deterministic schedulers met the joint criterion on 7 of 9 synthetic traces.
\begin{figure}[ht]
  \includegraphics[width=0.9\linewidth]{figures/tradeoff.png}
  \includegraphics{figures/missing_plot.pdf}
  \caption{Only deterministic schedulers ran on synthetic traffic.}
\end{figure}
\end{document}
"""
        res = audit_draft(self.ledger, tex, kind='latex')
        self.assertEqual(res['format'], 'latex')
        self.assertEqual([s['title'] for s in res['sections']], ['Prior Context', 'Results'])
        self.assertEqual(res['summary']['traced'], 3)
        self.assertEqual(res['summary']['needs_review'], 0)
        self.assertEqual(res['summary']['figures_checked'], 2)
        self.assertEqual(res['summary']['missing_figures'], 1)
        self.assertEqual([f['status'] for f in res['figures']], ['matched', 'missing'])
        self.assertEqual(res['figures'][0]['ref'], 'F1')
        self.assertNotIn('99%', str(res))

        md = ('# Background\n'
              '**Study X** achieves 43.2% usage reduction as compared to the rule-based solution '
              '([Author, 2021](https://doi.org/10.example/x)).\n\n'
              '## Findings\n'
              'The trained policies met the joint criterion on 7 of 9 synthetic traces.\n')
        md_res = audit_draft(self.ledger, md, kind='markdown')
        self.assertEqual(md_res['format'], 'markdown')
        self.assertEqual([s['title'] for s in md_res['sections']], ['Background', 'Findings'])
        self.assertEqual(md_res['sections'][0]['claims'][0]['status'], 'traced')
        self.assertEqual(md_res['sections'][1]['claims'][0]['status'], 'needs_review')
        self.assertIn('trained', md_res['sections'][1]['claims'][0]['reason'].lower())

        with self.assertRaisesRegex(ValueError, '500 sentences'):
            audit_draft(self.ledger, 'A simple sentence. ' * 501, kind='markdown')

    def test_multi_run_packet_traces_to_exact_run_and_flags_ambiguous_or_failed_runs(self):
        png = b'\x89PNG\r\n\x1a\nfake-bytes'
        protocol = dict(
            task_id='task', brief_id='brief', version=1, brief_revision=1,
            created_at='2026-12-02T09:00:00Z', idea='Compare warming strategies.',
            fields=dict(baseline='Cold', comparison='Matched', prediction='Faster',
                        measurement='Latency', stopping_rule='20 queries', resources='1 CPU-hr'),
        )
        review = dict(revision=1, assessment='supported', decision='advance', reason='Observed gain.',
                      uncertainty='', deviations='', created_at='2026-12-02T13:00:00Z')
        r1 = dict(
            id='1' * 12 + '4abc8123' + 'a' * 12, status='completed',
            summary='Main experiment completed.', data='Queries v2', code='run.py', settings='Main',
            imported_at='2026-12-02T10:00:00Z', outputs=['main.csv#r1'],
            measurements=[dict(name='Median latency', value='10', unit='ms', output='main.csv#r1')],
        )
        r2 = dict(
            id='2' * 12 + '4abc8123' + 'b' * 12, status='completed',
            summary='Ablation completed.', data='Queries v2', code='run.py', settings='Ablation',
            imported_at='2026-12-02T11:00:00Z', outputs=['ablation.csv#r1'],
            measurements=[dict(name='Median latency', value='10', unit='ms', output='ablation.csv#r1'),
                          dict(name='Tail latency', value='24', unit='ms', output='ablation.csv#r1')],
        )
        r3 = dict(
            id='3' * 12 + '4abc8123' + 'c' * 12, status='failed',
            summary='Failed control run.', data='Queries v2', code='run.py', settings='Failed',
            imported_at='2026-12-02T12:00:00Z', outputs=['failed.csv#r1'],
            measurements=[dict(name='Error rate', value='5', unit='%', output='failed.csv#r1')],
        )
        r1_ex = [dict(kind='figure', filename='main.png', sha256='a' * 64, bytes=len(png), content=png,
                      caption='Main latency distribution across matched queries.', measurements=['M1'])]
        r2_ex = [dict(kind='figure', filename='ablation.png', sha256='b' * 64, bytes=len(png), content=png,
                      caption='Ablation latency distribution across matched queries.', measurements=['M1'])]
        files = packet_files(
            'When does warming help?', [], protocol, r1, review, '',
            r1_ex, extra_runs=[
                {'run': r2, 'review': None, 'exhibits': r2_ex},
                {'run': r3, 'review': None, 'exhibits': []},
            ],
        )
        multi = json.loads(files['evidence-map.json'])
        ambiguous = audit(multi, 'Median latency was 10 ms.')['claims'][0]
        self.assertEqual(ambiguous['status'], 'needs_review')
        self.assertIn('More than one packet entry', ambiguous['reason'])

        exact_r2 = audit(multi, 'Median latency was 10 ms [R2.M1].')['claims'][0]
        self.assertEqual(exact_r2['status'], 'traced')
        self.assertEqual(exact_r2['sources'][0]['ref'], 'R2.M1')
        self.assertIn('ablation.csv#r1', exact_r2['sources'][0]['locator'])
        self.assertIn('R2', exact_r2['sources'][0]['locator'])

        failed_claim = audit(multi, 'Error rate was 5 % [R3.M1].')['claims'][0]
        self.assertEqual(failed_claim['status'], 'needs_review')
        self.assertIn('attempt failed', failed_claim['reason'].lower())

        tex = (
            '\\section{Experiments}\n'
            'Median latency was 10 ms [R1.M1].\n'
            'Tail latency was 24 ms [R2.M2].\n'
            '\\includegraphics{figures/main.png}\n'
            '\\includegraphics{figures/ablation.png}\n'
            '\\caption{Ablation latency distribution across matched queries.}\n'
        )
        draft = audit_draft(multi, tex, kind='latex')
        self.assertEqual(draft['summary']['missing_figures'], 0)
        self.assertEqual([(f['ref'], f['status']) for f in draft['figures']],
                         [('R1.F1', 'matched'), ('R2.F1', 'matched')])
        self.assertEqual(draft['summary']['needs_review'], 0)
        self.assertEqual(draft['summary']['traced'], 3)
