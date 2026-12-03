"""Portable writing materials trace extractions and measurements to their recorded sources."""
import copy
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app/backend'))

from research.writing_packet import packet_files


class WritingPacketFormatTests(unittest.TestCase):
    def setUp(self):
        self.protocol = dict(task_id='task', brief_id='brief', version=2, brief_revision=3,
                             created_at='2026-12-01T12:10:00Z', idea='Test warmed and cold caches.',
                             fields=dict(baseline='Cold cache', comparison='Use the same queries.',
                                         prediction='Warming reduces latency.', measurement='Median delay',
                                         stopping_rule='Stop after 20 queries.', resources='One CPU-hour'))
        self.cells = [dict(ref='E1', title='Query latency', year=2021, paper_id='doi:10.5/example',
                           corpus_id='paper-key', column='Median latency', source_type='abstract', status='resolved',
                           retraction='unknown', current_retraction='not flagged by source', resolved='12 ms',
                           values=[dict(provider='first', value='11 ms', quote='Latency dropped to 11 ms.'),
                                   dict(provider='second', value='9 ms', quote='The minimum was 9 ms.')],
                           bibtex_key='glossator1', sources=['crossref'], found=[dict(query='Private discovery query')])]
        self.run = dict(id='run-2', status='completed', summary='Paired measurements finished.',
                        data='Queries v2', code='Notebook v1', settings='20 matched pairs',
                        imported_at='2026-12-01T15:00:00Z', outputs=['metrics.csv#row=A', 'metrics.csv#row=B'],
                        measurements=[dict(name='Median change', value='0.0000', unit='ms', output='metrics.csv#row=A'),
                                      dict(name='Cache misses', value=0, unit='', output='metrics.csv#row=B')])
        self.review = dict(revision=2, assessment='not_supported', decision='repeat',
                           reason='The predicted improvement was absent.', uncertainty='Wide dispersion.',
                           deviations='One machine was replaced.', created_at='2026-12-01T16:00:00Z')
        self.bib = '@misc{glossator1, title={Query latency}}\n'

    def packet(self):
        return packet_files('When does warming help?', self.cells, self.protocol, self.run, self.review, self.bib)

    def test_literature_records_separate_the_correction_from_both_source_passages(self):
        packet = self.packet()
        self.assertEqual(set(packet), {'idea_sparse.md', 'experimental_log.md', 'evidence-map.json',
                                       'references.bib', 'citation_map.json'})
        ledger = json.loads(packet['evidence-map.json'])
        self.assertEqual(ledger['schema'], 'glossator.writing-packet.v1')
        self.assertEqual(ledger['literature'][0]['resolved'], '12 ms')
        self.assertEqual(ledger['literature'][0]['values'], self.cells[0]['values'])
        self.assertEqual(ledger['literature'][0]['paper_id'], 'doi:10.5/example')
        self.assertEqual(ledger['literature'][0]['bibtex_key'], 'glossator1')
        self.assertEqual(ledger['literature'][0]['sources'], ['crossref'])
        self.assertNotIn('Private discovery query', ''.join(packet.values()))
        self.assertEqual(packet['references.bib'], self.bib)
        cmap = json.loads(packet['citation_map.json'])
        self.assertEqual(set(cmap), {'glossator1'})
        self.assertEqual(cmap['glossator1']['title'], 'Query latency')
        self.assertEqual(cmap['glossator1']['year'], 2021)
        self.assertEqual(cmap['glossator1']['paper_id'], 'doi:10.5/example')
        self.assertEqual(cmap['glossator1']['refs'], ['E1'])
        self.assertEqual(cmap['glossator1']['quotes'], ['Latency dropped to 11 ms.', 'The minimum was 9 ms.'])
        self.assertEqual(cmap['glossator1']['sources'], ['crossref'])
        idea = packet['idea_sparse.md']
        for value in ('E1', '12 ms', 'Latency dropped to 11 ms.', 'The minimum was 9 ms.',
                      'doi:10.5/example', 'glossator1', 'evidence-map.json', self.protocol['idea']):
            self.assertIn(value, idea)

    def test_numerical_results_keep_their_type_and_exact_row_and_review(self):
        originals = copy.deepcopy((self.protocol, self.run, self.review))
        packet = self.packet()
        ledger = json.loads(packet['evidence-map.json'])
        self.assertEqual(ledger['protocol'], self.protocol)
        self.assertEqual(ledger['review'], self.review)
        measurements = ledger['run']['measurements']
        self.assertEqual(measurements, [dict(self.run['measurements'][0], ref='M1'),
                                        dict(self.run['measurements'][1], ref='M2')])
        self.assertEqual((self.protocol, self.run, self.review), originals)
        log = packet['experimental_log.md']
        first, second = log.split('### M1')[1].split('### M2')
        for value in ('Median change', '0.0000', 'ms', 'metrics.csv#row=A'):
            self.assertIn(value, first)
        self.assertIn('metrics.csv#row=B', second)
        for value in ('run-2', 'Stop after 20 queries.', 'The predicted improvement was absent.',
                      'One machine was replaced.', 'Wide dispersion.', 'evidence-map.json'):
            self.assertIn(value, log)

    def test_failed_run_missing_passages_and_retraction_are_explicit(self):
        self.cells[0].update(current_retraction='retracted', bibtex_key=None, resolved=None,
                             values=[dict(provider='first', value='Not reported', quote=None)])
        self.bib = ''
        self.run.update(status='failed', measurements=[], outputs=['failure.log'])
        packet = self.packet()
        self.assertNotIn('references.bib', packet)
        self.assertNotIn('citation_map.json', packet)
        self.assertIn('retracted', packet['idea_sparse.md'])
        self.assertIn('No source passage', packet['idea_sparse.md'])
        self.assertIn('No verified bibliography entry', packet['idea_sparse.md'])
        self.assertIn('No measurements', packet['experimental_log.md'])
        self.assertIn('failure.log', packet['experimental_log.md'])

    def test_arbitrary_markdown_in_source_text_stays_literal(self):
        specimen = 'Quoted text\r\n\r\n```\n![figure](https://example.invalid/img)\n</pre><img src=x>\n~~~'
        self.cells[0]['values'][0]['quote'] = specimen
        packet = self.packet()
        self.assertEqual(json.loads(packet['evidence-map.json'])['literature'][0]['values'][0]['quote'], specimen)
        for line in ('```', '![figure](https://example.invalid/img)', '</pre><img src=x>', '~~~'):
            self.assertIn('\n    ' + line + '\n', packet['idea_sparse.md'])
            self.assertNotIn('\n' + line + '\n', packet['idea_sparse.md'])

    def test_figures_and_tables_travel_in_the_packet_with_linked_measurements_and_safe_captions(self):
        png = b'\x89PNG\r\n\x1a\nfake-png-bytes'
        csv = b'row,count\njoint,20\n'
        exhibits = [
            dict(kind='figure', filename='plot.png', sha256='a' * 64, bytes=len(png), content=png,
                 caption='Two deterministic schedulers on synthetic traffic.', measurements=['M1']),
            dict(kind='figure', filename='plot.png', sha256='b' * 64, bytes=len(png), content=png,
                 caption='Second plot\n# Not a heading\n<img src=x>', measurements=['M1', 'M2']),
            dict(kind='table', filename='summary.csv', sha256='c' * 64, bytes=len(csv), content=csv,
                 caption='Summary counts by row.', measurements=['M2']),
        ]
        packet = packet_files('When does warming help?', self.cells, self.protocol, self.run, self.review, self.bib, exhibits)
        self.assertEqual(packet['figures/plot.png'], png)
        self.assertEqual(packet['figures/plot-2.png'], png)
        self.assertEqual(packet['tables/summary.csv'], csv)
        figures_info = json.loads(packet['figures/info.json'])
        self.assertEqual([(f['name'], f['ref']) for f in figures_info], [('plot.png', 'F1'), ('plot-2.png', 'F2')])
        self.assertEqual(figures_info[0]['caption'], 'Two deterministic schedulers on synthetic traffic.')
        self.assertEqual(figures_info[0]['measurements'], ['M1'])
        ledger = json.loads(packet['evidence-map.json'])
        self.assertEqual([e['ref'] for e in ledger['exhibits']], ['F1', 'F2', 'T1'])
        self.assertEqual([e['path'] for e in ledger['exhibits']], ['figures/plot.png', 'figures/plot-2.png', 'tables/summary.csv'])
        self.assertEqual(ledger['exhibits'][0]['outputs'], ['metrics.csv#row=A'])
        self.assertEqual(ledger['exhibits'][1]['outputs'], ['metrics.csv#row=A', 'metrics.csv#row=B'])
        log = packet['experimental_log.md']
        self.assertIn('## Figures and tables', log)
        self.assertIn('### F1', log)
        self.assertIn('figures/plot.png', log)
        self.assertIn('Two deterministic schedulers on synthetic traffic.', log)
        self.assertIn('M1 · Median change · 0.0000 ms · metrics.csv#row=A', log)
        self.assertIn('### T1', log)
        self.assertIn('tables/summary.csv', log)
        self.assertIn('\n    # Not a heading\n', log)
        self.assertNotIn('\n# Not a heading\n', log)

    def test_multi_run_packet_namespaces_ids_renders_summary_table_and_stays_v1_compatible(self):
        png = b'\x89PNG\r\n\x1a\nfake-png-bytes'
        ablation = dict(
            id='run-ablation-2', status='completed', summary='Ablation without prefetching | <raw>.',
            data='Queries v2', code='Notebook v1', settings='Prefetch off',
            imported_at='2026-12-01T15:30:00Z', outputs=['ablation.csv#row=1'],
            measurements=[dict(name='Median change', value='1.5', unit='ms', output='ablation.csv#row=1')],
        )
        failed = dict(
            id='run-failed-3', status='failed', summary='Negative control timed out.',
            data='Queries v2', code='Notebook v1', settings='Cold timeout',
            imported_at='2026-12-01T15:45:00Z', outputs=['timeout.log'], measurements=[],
        )
        r1_exhibit = [dict(kind='figure', filename='plot.png', sha256='a' * 64, bytes=len(png), content=png,
                           caption='Main run latency plot.', measurements=['M1'])]
        r2_exhibit = [dict(kind='figure', filename='plot.png', sha256='b' * 64, bytes=len(png), content=png,
                           caption='Ablation latency plot.', measurements=['M1'])]
        r2_review = dict(revision=1, assessment='mixed', decision='narrow', reason='Smaller effect without prefetch.',
                         uncertainty='', deviations='', created_at='2026-12-01T16:15:00Z')
        packet = packet_files(
            'When does warming help?', self.cells, self.protocol, self.run, self.review, self.bib,
            r1_exhibit, extra_runs=[
                {'run': ablation, 'review': r2_review, 'exhibits': r2_exhibit},
                {'run': failed, 'review': None, 'exhibits': []},
            ],
        )
        ledger = json.loads(packet['evidence-map.json'])
        self.assertEqual(ledger['schema'], 'glossator.writing-packet.v1')
        # Backwards-compatible v1 top-level primary run & exhibit refs.
        self.assertEqual(ledger['run']['measurements'][0]['ref'], 'M1')
        self.assertEqual(ledger['exhibits'][0]['ref'], 'F1')
        # Namespaced multi-run records.
        self.assertEqual([r['ref'] for r in ledger['runs']], ['R1', 'R2', 'R3'])
        self.assertEqual([m['ref'] for m in ledger['runs'][0]['run']['measurements']], ['R1.M1', 'R1.M2'])
        self.assertEqual([m['ref'] for m in ledger['runs'][1]['run']['measurements']], ['R2.M1'])
        self.assertEqual(ledger['runs'][0]['exhibits'][0]['ref'], 'R1.F1')
        self.assertEqual(ledger['runs'][0]['exhibits'][0]['measurements'], ['R1.M1'])
        self.assertEqual(ledger['runs'][1]['exhibits'][0]['ref'], 'R2.F1')
        self.assertEqual(ledger['runs'][1]['exhibits'][0]['path'], 'figures/plot-2.png')
        self.assertEqual(ledger['runs'][2]['review'], None)
        info = json.loads(packet['figures/info.json'])
        self.assertEqual([(f['run_ref'], f['ref'], f['name']) for f in info],
                         [('R1', 'R1.F1', 'plot.png'), ('R2', 'R2.F1', 'plot-2.png')])
        log = packet['experimental_log.md']
        self.assertIn('## Side-by-side run summary', log)
        self.assertIn('| R1 |', log)
        self.assertIn('| R2 |', log)
        self.assertIn('| R3 |', log)
        self.assertIn('Not reviewed', log)
        self.assertIn('## Run R1 (Primary)', log)
        self.assertIn('## Run R2', log)
        self.assertIn('#### R1.M1', log)
        self.assertIn('#### R2.M1', log)
        self.assertIn('#### R2.F1', log)
        self.assertNotIn('<raw>', log.split('## Run R1', 1)[0])
