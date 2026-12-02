"""A paragraph is traced to the exact writing-packet rows, without consulting external sources."""
import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app/backend'))
from research.paragraph_audit import audit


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
