"""The audit reads only the evidence map of a user-selected portable writing packet."""
import base64
import io
import json
from pathlib import Path
import tempfile
import unittest
import warnings
import zipfile

from agent_fakes import FakeAudit, FakeRuntime
from research.writing_packet import packet_files
import service
from test_experiment_plans import FIELDS


def fixture_map():
    protocol = dict(task_id='other-installation', brief_id='b' * 32, version=1, brief_revision=2,
                    created_at='2026-12-01T12:00:00Z', idea='Measure the labeled cases.', fields=FIELDS)
    paper = dict(title='A traceable study', paper_id='doi:10.1234/trace', column='Result', source_type='full text',
                 status='agreed', retraction='unknown', values=[dict(provider='fake', value='12', quote=None)])
    run = dict(id='1' * 12 + '4abc8123' + '9' * 12, status='completed', imported_at='2026-12-01T15:00:00Z',
               summary='Processed the records.', code='fixture.py', data='observations', settings='',
               outputs=['table.csv#r2'],
               measurements=[dict(name='Distance', value='0.00010000', unit='km', output='table.csv#r2')])
    review = dict(revision=1, created_at='2026-12-01T18:00:00Z', assessment='inconclusive', decision='repeat',
                  reason='Small sample.', uncertainty='', deviations='')
    return packet_files('Which records differ?', [paper], protocol, run, review, '')['evidence-map.json']


def encode_archive(members):
    buf = io.BytesIO()
    with warnings.catch_warnings(), zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as archive:
        warnings.simplefilter('ignore', UserWarning)
        for name, content in members:
            archive.writestr(name, content)
    return base64.b64encode(buf.getvalue()).decode('ascii')


class ManuscriptPacketTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.app = service.Application(self.root, audit_api=FakeAudit(), runtime_factory=lambda _: FakeRuntime())
        self.addCleanup(self.app.scheduler.shutdown, 2)
        self.text = fixture_map()

    def choose(self, pairs):
        return self.app.handle('manuscript_packet_open', {'name':'Example.ZIP', 'archive_b64':encode_archive(pairs)})

    def test_select_one_map_preserves_raw_precision_and_does_not_write_to_task_storage(self):
        original = {p:p.read_bytes() for p in self.root.rglob('*') if p.is_file()}
        response = self.choose([('idea_sparse.md', 'Not read into the response.'), ('evidence-map.json', self.text)])
        self.assertEqual(response, {'name':'Example.ZIP', 'packet_json':self.text, 'version':1,
                                    'run_id':json.loads(self.text)['run']['id']})
        self.assertEqual(original, {p:p.read_bytes() for p in self.root.rglob('*') if p.is_file()})

    def test_missing_ambiguous_and_oversized_maps_are_rejected(self):
        for members in ([], [('folder/evidence-map.json', self.text)],
                        [('evidence-map.json', self.text), ('evidence-map.json', self.text)],
                        [('evidence-map.json', b' ' * (8*1024*1024 + 1))], [('evidence-map.json', b'\xff')], [('evidence-map.json', '{ broken')]):
            with self.subTest(names=[m[0] for m in members]), self.assertRaisesRegex(ValueError, 'packet|map|ZIP'):
                self.choose(members)

    def test_invalid_bytes_and_unselected_paths_are_rejected(self):
        for params in ({}, {'path': 'example.zip'}, {'name': 'sample.zip', 'archive_b64': '@'},
                       {'name':'dir/sample.zip', 'archive_b64':encode_archive([('evidence-map.json', self.text)])}):
            with self.subTest(params=list(params)), self.assertRaisesRegex(ValueError, 'ZIP|packet'):
                self.app.handle('manuscript_packet_open', params)

    def test_audit_revalidates_ledger_instead_of_trusting_a_client(self):
        original = json.loads(self.text)
        for key, value in (('schema', 'unknown'), ('literature', [dict(original['literature'][0], ref='M1')]),
                           ('run', dict(original['run'], measurements=[dict(original['run']['measurements'][0], output='absent')])),
                           ('review', dict(original['review'], reason=[])), ('protocol', {})):
            text = json.dumps(dict(original, **{key:value}))
            with self.subTest(key=key):
                with self.assertRaises(ValueError):
                    self.choose([('evidence-map.json',text)])
                with self.assertRaises(ValueError):
                    self.app.handle('manuscript_paragraph_audit', {'packet_json':text, 'paragraph':'Opening sentence.'})
        for text in (self.text.replace('"schema":', '"schema":"unknown","schema":', 1),
                     self.text.replace('"0.00010000"', '9007199254740993', 1)):
            with self.assertRaises(ValueError):
                self.choose([('evidence-map.json',text)])

    def test_valid_audit_works_with_no_local_project_or_quote(self):
        for paragraph in ('', '   ', 'x' * 6001):
            with self.assertRaisesRegex(ValueError, 'paragraph|characters'):
                self.app.handle('manuscript_paragraph_audit', {'packet_json':self.text, 'paragraph':paragraph})
        old = json.loads(self.text)
        del old['literature'][0]['values'][0]['quote']
        result = self.app.handle('manuscript_paragraph_audit', {'packet_json':json.dumps(old),
                                                                'paragraph':'A different study was larger.'})
        self.assertEqual(result['claims'][0]['status'], 'needs_review')

    def test_accepts_valid_exhibits_and_rejects_malformed_exhibits(self):
        base = json.loads(self.text)
        valid = {'ref': 'F1', 'kind': 'figure', 'path': 'figures/plot.png', 'filename': 'plot.png',
                 'sha256': 'a' * 64, 'bytes': 128, 'caption': 'Plot of distance.',
                 'measurements': ['M1'], 'outputs': ['table.csv#r2']}
        packet = json.dumps(dict(base, exhibits=[valid]))
        opened = self.choose([('evidence-map.json', packet), ('figures/plot.png', b'\x89PNG\r\n\x1a\n')])
        self.assertEqual(opened['version'], 1)
        for bad in (
            dict(valid, ref='F2'),
            dict(valid, path='../evil.png'),
            dict(valid, path='tables/plot.png'),
            dict(valid, measurements=['M9']),
            dict(valid, outputs=['wrong.csv']),
            dict(valid, caption='   '),
            dict(valid, sha256='not-hex'),
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.choose([('evidence-map.json', json.dumps(dict(base, exhibits=[bad])))])

    def test_manuscript_draft_audit_accepts_tex_and_md_and_rejects_invalid_inputs(self):
        tex = r'\section{Results}' + '\nDistance was 0.00010000 km.\n'
        res = self.app.handle('manuscript_draft_audit', {
            'packet_json': self.text, 'name': 'paper.tex', 'draft_text': tex,
        })
        self.assertEqual(res['name'], 'paper.tex')
        self.assertEqual(res['format'], 'latex')
        self.assertEqual(res['summary']['traced'], 1)
        for bad in (
            {'packet_json': self.text, 'name': 'paper.txt', 'draft_text': 'Hello.'},
            {'packet_json': self.text, 'name': '../paper.tex', 'draft_text': 'Hello.'},
            {'packet_json': self.text, 'name': 'paper.md', 'draft_text': '   '},
            {'packet_json': self.text, 'name': 'paper.md', 'draft_text': 'a' * (512 * 1024 + 1)},
            {'packet_json': '{}', 'name': 'paper.md', 'draft_text': 'Hello.'},
        ):
            with self.subTest(bad=bad['name']), self.assertRaises(ValueError):
                self.app.handle('manuscript_draft_audit', bad)

    def test_accepts_valid_multi_run_packets_and_rejects_malformed_runs(self):
        base = json.loads(self.text)
        r1 = dict(base['run'], measurements=[dict(base['run']['measurements'][0], ref='R1.M1')])
        r2_id = '9' * 12 + '4abc8123' + 'a' * 12
        r2 = dict(base['run'], id=r2_id, measurements=[dict(base['run']['measurements'][0], ref='R2.M1')])
        valid_runs = [
            {'ref': 'R1', 'run': r1, 'review': base['review'], 'exhibits': []},
            {'ref': 'R2', 'run': r2, 'review': None, 'exhibits': []},
        ]
        opened = self.choose([('evidence-map.json', json.dumps(dict(base, runs=valid_runs)))])
        self.assertEqual(opened['run_count'], 2)
        dup_id = [
            {'ref': 'R1', 'run': r1, 'review': base['review'], 'exhibits': []},
            {'ref': 'R2', 'run': dict(r2, id=r1['id']), 'review': None, 'exhibits': []},
        ]
        bad_ref = [
            {'ref': 'R1', 'run': r1, 'review': base['review'], 'exhibits': []},
            {'ref': 'R2', 'run': dict(r2, measurements=[dict(base['run']['measurements'][0], ref='M1')]),
             'review': None, 'exhibits': []},
        ]
        for bad_runs in ([valid_runs[0]], dup_id, bad_ref):
            with self.subTest(bad_runs=len(bad_runs)), self.assertRaises(ValueError):
                self.choose([('evidence-map.json', json.dumps(dict(base, runs=bad_runs)))])
