"""User-selected figures and tables stay attached to one imported run and linked to its measurements."""
import base64
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
import uuid

from agent_fakes import FakeAudit, FakeRuntime
import run_exhibits
import service
from test_experiment_plans import FIELDS


PNG = b'\x89PNG\r\n\x1a\n' + b'\x00' * 32
PDF = b'%PDF-1.4\n%%EOF\n'
JPG = b'\xff\xd8\xff\xe0' + b'\x00' * 16
SVG = b'<svg xmlns="http://www.w3.org/2000/svg"><rect width="10" height="10"/></svg>'
CSV = b'row,met,total\njoint,20,20\n'


class RunExhibitsTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.data = Path(temp.name) / 'app'
        self.open_app()
        task = self.app.handle('agent_create', {'title': 'RAN slicing study',
                               'scope': self.app.scope.research_default()})['task_id']
        self.folder = self.app.events.root / task
        brief_id = 'a' * 32
        self.target = {'task_id': task, 'brief_id': brief_id, 'version': 1, 'run_id': uuid.uuid4().hex}
        brief = self.folder / 'idea-briefs' / (brief_id + '.json')
        brief.parent.mkdir(parents=True)
        brief.write_text(json.dumps({'id': brief_id, 'notes': 'Compare two schedulers.', 'revision': 1}))
        frozen = self.call('experiment_plan_save', fields=FIELDS, freeze=True, revision=0, brief_revision=1)
        version = frozen['plan']['versions'][0]
        self.protocol = {key: version[key] for key in ('fields', 'idea', 'created_at', 'brief_revision')}
        self.protocol.update(task_id=task, brief_id=brief_id, version=1)
        self.run = {'id': self.target['run_id'], 'status': 'completed',
                    'summary': '20 of 20 seeds met joint criterion.',
                    'data': '20 synthetic traffic seeds', 'code': 'slicing.ipynb', 'settings': 'seed 1..20',
                    'outputs': ['summary.csv#joint', 'summary.csv#delay'],
                    'measurements': [
                        {'name': 'Joint criterion', 'value': '20 of 20', 'unit': 'seeds', 'output': 'summary.csv#joint'},
                        {'name': 'Delay criterion', 'value': '20 of 20', 'unit': 'seeds', 'output': 'summary.csv#delay'},
                    ]}
        self.import_run(self.run)

    def open_app(self):
        self.app = service.Application(self.data, audit_api=FakeAudit(), runtime_factory=lambda _: FakeRuntime())
        self.addCleanup(self.app.scheduler.shutdown, 2)

    def call(self, method, **changes):
        return self.app.handle(method, dict(self.target, **changes))

    def import_run(self, run):
        packet = {'schema': 'glossator.experiment-run.v1', 'protocol': self.protocol, 'run': run}
        return self.call('experiment_run_import', record_json=json.dumps(packet))['run']

    def add_exhibit(self, name='slicing joint.png', content=PNG, caption='Two deterministic schedulers on synthetic traffic.',
                    measurements=('M1',), **extra):
        params = dict(name=name, content_b64=base64.b64encode(content).decode('ascii'),
                      caption=caption, measurements=list(measurements))
        params.update(extra)
        return self.call('experiment_exhibit_add', **params)

    def test_add_update_remove_and_reopen_figures_and_tables(self):
        self.assertEqual(self.call('experiment_exhibit_list'), {'exhibits': []})
        added_fig = self.add_exhibit()
        fig = added_fig['exhibit']
        self.assertEqual(fig['ref'], 'F1')
        self.assertEqual(fig['kind'], 'figure')
        self.assertEqual(fig['filename'], 'slicing-joint.png')
        self.assertEqual(fig['sha256'], hashlib.sha256(PNG).hexdigest())
        self.assertEqual(fig['bytes'], len(PNG))
        self.assertEqual(fig['measurements'], ['M1'])

        added_tbl = self.add_exhibit(name='summary.csv', content=CSV, caption='Summary rows.', measurements=['M1', 'M2'])
        tbl = added_tbl['exhibit']
        self.assertEqual(tbl['ref'], 'T1')
        self.assertEqual(tbl['kind'], 'table')
        self.assertEqual([e['ref'] for e in added_tbl['exhibits']], ['F1', 'T1'])

        updated = self.call('experiment_exhibit_update', exhibit_id=fig['id'],
                            caption='Revised caption for two deterministic schedulers.', measurements=['M1', 'M2'])
        self.assertEqual(updated['exhibit']['caption'], 'Revised caption for two deterministic schedulers.')
        self.assertEqual(updated['exhibit']['measurements'], ['M1', 'M2'])

        # Restart app and verify persistence and isolation from a sibling run.
        self.open_app()
        listed = self.call('experiment_exhibit_list')['exhibits']
        self.assertEqual([e['id'] for e in listed], [fig['id'], tbl['id']])
        self.assertEqual(listed[0]['caption'], 'Revised caption for two deterministic schedulers.')

        sibling = dict(self.run, id=uuid.uuid4().hex)
        self.import_run(sibling)
        self.assertEqual(self.call('experiment_exhibit_list', run_id=sibling['id']), {'exhibits': []})

        removed = self.call('experiment_exhibit_remove', exhibit_id=fig['id'])
        self.assertEqual([e['id'] for e in removed['exhibits']], [tbl['id']])
        blob = self.folder / 'experiment-runs' / self.target['brief_id'] / '1' / 'exhibits' / self.target['run_id'] / (fig['id'] + '.bin')
        self.assertFalse(blob.exists())

    def test_accepts_all_supported_figure_and_table_formats(self):
        for name, content, kind in (
            ('chart.pdf', PDF, 'figure'),
            ('photo.jpg', JPG, 'figure'),
            ('diagram.svg', SVG, 'figure'),
            ('table.tsv', b'a\tb\n1\t2\n', 'table'),
            ('table.tex', b'\\begin{tabular}{cc}1&2\\end{tabular}\n', 'table'),
            ('table.md', b'| a | b |\n|---|---|\n| 1 | 2 |\n', 'table'),
        ):
            with self.subTest(name=name):
                res = self.add_exhibit(name=name, content=content)
                self.assertEqual(res['exhibit']['kind'], kind)

    def test_rejects_invalid_files_captions_measurements_and_failed_runs(self):
        for name, content in (
            ('fake.png', b'not a png'),
            ('fake.pdf', b'not a pdf'),
            ('fake.jpg', b'not a jpg'),
            ('fake.svg', b'<html>no svg</html>'),
            ('bad.csv', b'\xff\xfe'),
            ('nul.csv', b'a,b\x00\n'),
            ('script.sh', b'echo hi'),
            ('../escape.png', PNG),
            ('empty.png', b''),
            ('huge.png', PNG + b'x' * run_exhibits.MAX_EXHIBIT_BYTES),
        ):
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.add_exhibit(name=name, content=content)

        for kwargs in (
            {'caption': '   '},
            {'caption': 'x' * (run_exhibits.CAPTION_LIMIT + 1)},
            {'measurements': []},
            {'measurements': ['M3']},
            {'measurements': ['M1', 'M1']},
            {'measurements': ['E1']},
            {'content_b64': 'not-base64!'},
        ):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                self.add_exhibit(**kwargs)

        failed = dict(self.run, id=uuid.uuid4().hex, status='failed', summary='Missing file.',
                      outputs=['run.log'], measurements=[])
        self.import_run(failed)
        with self.assertRaisesRegex(ValueError, 'measurement'):
            self.add_exhibit(run_id=failed['id'])

    def test_rejects_more_than_max_exhibits_and_symlink_manifest(self):
        for i in range(run_exhibits.MAX_EXHIBITS):
            self.add_exhibit(name='fig-%d.png' % i)
        with self.assertRaisesRegex(ValueError, 'Attach up to'):
            self.add_exhibit(name='overflow.png')

        manifest = self.folder / 'experiment-runs' / self.target['brief_id'] / '1' / 'exhibits' / self.target['run_id'] / 'manifest.json'
        outside = self.data.parent / 'external.json'
        outside.write_text('{"v":1,"exhibits":[]}')
        manifest.unlink()
        manifest.symlink_to(outside)
        with self.assertRaises(ValueError):
            self.call('experiment_exhibit_list')
