"""Tests for the in-app Manuscript Studio, venue templates, assistant drafting, and submission bundle export."""
import base64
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
from agent_fakes import FakeAudit, FakeRuntime, wait_for  # noqa: E402
from research import manuscript_templates  # noqa: E402


class ManuscriptTemplatesTests(unittest.TestCase):
    def test_all_six_templates_render_and_carry_over_prose(self):
        templates = manuscript_templates.list_templates()
        self.assertEqual([t['id'] for t in templates], list(manuscript_templates.TEMPLATE_ORDER))
        sections = manuscript_templates.default_sections('neurips_latex')
        for s in sections:
            if s['id'] == 'abstract':
                s['body'] = 'Cache warming lowered median latency.'
            elif s['id'] == 'method':
                s['body'] = 'We evaluate paired streams.'
            elif s['id'] == 'experiments':
                s['body'] = 'Median change was 4.2 ms [M1].'
        carried = manuscript_templates.default_sections('imrad_latex', sections)
        by_id = {s['id']: s['body'] for s in carried}
        self.assertEqual(by_id['abstract'], 'Cache warming lowered median latency.')
        self.assertEqual(by_id['methods'], 'We evaluate paired streams.')
        self.assertEqual(by_id['results'], 'Median change was 4.2 ms [M1].')

        for tid in manuscript_templates.TEMPLATE_ORDER:
            ms = {
                'template': tid,
                'title': 'Warming & Latency: 100% Matched',
                'authors': ['Ada Lovelace', 'Grace Hopper'],
                'sections': manuscript_templates.default_sections(tid, sections),
            }
            rendered = manuscript_templates.render_manuscript(ms, has_bibliography=True)
            if tid == 'markdown_preprint':
                self.assertIn('# Warming & Latency: 100% Matched', rendered)
                self.assertIn('## Abstract', rendered)
            else:
                self.assertIn('\\begin{document}', rendered)
                self.assertIn('\\begin{abstract}', rendered)
                self.assertIn('\\bibliography{references}', rendered)
                self.assertIn('Warming \\& Latency: 100\\% Matched', rendered)


class ManuscriptStudioIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.runtime = FakeRuntime()
        self.app = service.Application(self.root, audit_api=FakeAudit(), runtime_factory=lambda _: self.runtime)
        self.addCleanup(self.app.scheduler.shutdown, 5)

        self.task_id = self.app.handle('agent_create', {'title': 'Cache Warming Study'})['task_id']
        scope = self.app.handle('scope_get', {'task_id': self.task_id})
        self.app.handle('scope_approve', {
            'task_id': self.task_id,
            'scope_version': scope['scope']['version'],
            'scope_digest': scope['scope_digest'],
        })
        folder = Path(self.app.events.root) / self.task_id
        folder.mkdir(parents=True, exist_ok=True)
        # Seed verified corpus paper, evidence brief, frozen plan, two runs (with figure), and saved review.
        corpus_data = {
            'v': 1, 'updated_at': '2026-12-03T10:00:00Z', 'full': False, 'unverified': [],
            'papers': [{
                'selection_id': 'a' * 64,
                'paper': {
                    'v': 1, 'title': 'Query latency under warming', 'authors': ['Ada Lovelace'],
                    'year': 2021, 'venue': 'Systems Conf', 'doi': '10.5555/warm', 'arxiv_id': None,
                    's2_id': None, 'openalex_id': None, 'abstract': 'Warming reduced latency to 11 ms.',
                    'citation_count': 12, 'url': 'https://doi.org/10.5555/warm', 'oa_url': None,
                    'retracted': False, 'sources': ['crossref'],
                },
                'found': [{'tool': 'research_search', 'query': 'cache warming', 'member': 'Orchestrator', 'at': '2026-12-03T10:00:00Z'}],
                'check': {'status': 'verified', 'by': 'orchestrator', 'at': '2026-12-03T10:01:00Z', 'refs': ['doi:10.5555/warm']},
            }],
        }
        (folder / 'corpus.json').write_text(json.dumps(corpus_data), encoding='utf-8')
        self.brief_id = 'b' * 32
        brief = {
            'id': self.brief_id, 'created_at': 1, 'question': 'When does cache warming help?',
            'evidence': [{
                'ref': 'E1', 'title': 'Query latency under warming', 'year': 2021, 'paper_id': 'doi:10.5555/warm',
                'corpus_id': 'a' * 64, 'column': 'Latency', 'source_type': 'abstract', 'status': 'resolved',
                'retraction': 'not flagged by source', 'resolved': '11 ms', 'sources': ['crossref'],
                'values': [{'provider': 'claude', 'value': '11 ms', 'quote': 'Latency dropped to 11 ms.'}],
            }],
            'suggestions': '', 'generation': 'ready', 'generation_error': '',
            'decision': 'advance', 'notes': 'Compare warmed and cold caches on identical streams.', 'revision': 1,
        }
        (folder / 'idea-briefs').mkdir()
        (folder / 'idea-briefs' / (self.brief_id + '.json')).write_text(json.dumps(brief), encoding='utf-8')
        plan_fields = {
            'baseline': 'Cold cache', 'comparison': 'Matched 20 queries', 'prediction': 'Warming lowers latency.',
            'measurement': 'Median change in ms', 'stopping_rule': 'Stop after 20 pairs.', 'resources': '1 CPU-hr',
        }
        self.app.handle('experiment_plan_save', {
            'task_id': self.task_id, 'brief_id': self.brief_id, 'brief_revision': 1,
            'revision': 0, 'freeze': True, 'fields': plan_fields,
        })
        self.run1_id = '1' * 12 + '4abc8123' + 'a' * 12
        self.run2_id = '2' * 12 + '4abc8123' + 'b' * 12
        protocol = {
            'task_id': self.task_id, 'brief_id': self.brief_id, 'version': 1, 'brief_revision': 1,
            'created_at': self.app.handle('experiment_plan_get', {'task_id': self.task_id, 'brief_id': self.brief_id})['plan']['versions'][0]['created_at'],
            'idea': brief['notes'], 'fields': plan_fields,
        }
        for rid, val, out_ref, summary in (
            (self.run1_id, '4.2', 'metrics.csv#row=1', 'Main run completed.'),
            (self.run2_id, '1.8', 'ablation.csv#row=1', 'Ablation run completed.'),
        ):
            pkt = {'schema': 'glossator.experiment-run.v1', 'protocol': protocol, 'run': {
                'id': rid, 'status': 'completed', 'summary': summary, 'data': 'Queries v2',
                'code': 'bench.py', 'settings': '20 pairs', 'outputs': [out_ref],
                'measurements': [{'name': 'Median change', 'value': val, 'unit': 'ms', 'output': out_ref}],
            }}
            self.app.handle('experiment_run_import', {
                'task_id': self.task_id, 'brief_id': self.brief_id, 'version': 1, 'record_json': json.dumps(pkt),
            })
        self.app.handle('experiment_result_save', {
            'task_id': self.task_id, 'brief_id': self.brief_id, 'version': 1, 'run_id': self.run1_id,
            'revision': 0, 'assessment': 'supported', 'decision': 'advance',
            'reason': 'Warming lowered latency by 4.2 ms.', 'uncertainty': '', 'deviations': '',
        })
        png = b'\x89PNG\r\n\x1a\nfake-plot-bytes'
        self.app.handle('experiment_exhibit_add', {
            'task_id': self.task_id, 'brief_id': self.brief_id, 'version': 1, 'run_id': self.run1_id,
            'caption': 'Median latency change across 20 matched queries.',
            'measurements': ['M1'], 'name': 'latency.png', 'content_b64': base64.b64encode(png).decode('ascii'),
        })

        self.saved_bundle = None
        self.cancel_save = False

        class FakeBridge:
            def save_panel(_, path, suggested_name):
                if self.cancel_save:
                    return {'ok': False, 'error': 'cancelled'}
                self.saved_bundle = (suggested_name, Path(path).read_bytes())
                return {'ok': True}

        self.app.bridge = FakeBridge()

    def test_bind_edit_audit_suggest_and_export_submission_bundle(self):
        initial = self.app.handle('manuscript_get', {'task_id': self.task_id})
        self.assertIsNone(initial['manuscript'])
        self.assertEqual(len(initial['available']), 1)
        self.assertEqual(initial['available'][0]['run_id'], self.run1_id)
        self.assertEqual(len(initial['available'][0]['siblings']), 1)

        bound = self.app.handle('manuscript_bind', {
            'task_id': self.task_id, 'brief_id': self.brief_id, 'version': 1,
            'run_id': self.run1_id, 'revision': 1, 'extra_run_ids': [self.run2_id], 'template': 'neurips_latex',
        })
        ms = bound['manuscript']
        self.assertEqual((ms['revision'], ms['template'], ms['run_count']), (1, 'neurips_latex', 2))
        self.assertEqual([c['bibtex_key'] for c in bound['refs']['citations']], ['glossator1'])
        self.assertEqual([m['ref'] for m in bound['refs']['measurements']], ['R1.M1', 'R2.M1'])
        self.assertEqual([e['ref'] for e in bound['refs']['exhibits']], ['R1.F1'])

        sections = ms['sections']
        for sec in sections:
            if sec['id'] == 'experiments':
                sec['body'] = (
                    'Latency dropped to 11 ms \\cite{glossator1}.\n'
                    'Median change was 4.2 ms [R1.M1].\n'
                    'Median change was 1.8 ms [R2.M1].\n'
                    '\\includegraphics{figures/latency.png}\n'
                )
        saved = self.app.handle('manuscript_save', {
            'task_id': self.task_id, 'revision': 1, 'title': 'Warming Queries at Scale',
            'authors': ['Ada Lovelace'], 'sections': sections,
        })
        self.assertEqual(saved['manuscript']['revision'], 2)
        self.assertEqual(saved['audit']['summary']['traced'], 3)
        self.assertEqual(saved['audit']['summary']['needs_review'], 0)
        self.assertEqual(saved['audit']['summary']['figures_checked'], 1)
        self.assertEqual(saved['audit']['summary']['missing_figures'], 0)

        # Stale revision is rejected.
        with self.assertRaises(ValueError):
            self.app.handle('manuscript_save', {
                'task_id': self.task_id, 'revision': 1, 'title': 'Stale', 'authors': [], 'sections': sections,
            })

        # Protected assistant section draft runs read-only and returns an audited suggestion.
        reply_text = json.dumps({'body': 'Latency dropped to 11 ms \\cite{glossator1}.'})
        def fake_turn(session, prompt, ctx):
            ctx.emit('message', {'role': 'assistant', 'text': reply_text, 'final': True})
            return {'status': 'completed', 'usage': None, 'error': None}
        self.runtime.script = fake_turn
        started = self.app.handle('manuscript_section_suggest', {
            'task_id': self.task_id, 'revision': 2, 'section_id': 'abstract', 'mode': 'draft',
        })
        self.assertEqual(started['suggestion']['status'], 'running')
        wait_for(lambda: self.app.handle('manuscript_get', {'task_id': self.task_id})['suggestion']['status'] != 'running',
                 timeout=10, message='manuscript section suggestion')
        settled = self.app.handle('manuscript_get', {'task_id': self.task_id})['suggestion']
        self.assertEqual(settled['status'], 'completed')
        self.assertEqual(settled['section_id'], 'abstract')
        self.assertIn('glossator1', settled['body'])
        self.assertEqual(settled['audit_summary']['traced'], 1)
        self.assertEqual(settled['audit_summary']['needs_review'], 0)

        # Export submission bundle ZIP.
        exported = self.app.handle('manuscript_export_bundle', {'task_id': self.task_id, 'revision': 2})
        self.assertEqual(exported['saved'], True)
        self.assertEqual(exported['entry_file'], 'main.tex')
        name, raw = self.saved_bundle
        self.assertEqual(name, 'warming-queries-at-scale-submission-bundle.zip')
        out_zip = self.root / 'bundle.zip'
        out_zip.write_bytes(raw)
        with zipfile.ZipFile(out_zip) as archive:
            names = set(archive.namelist())
            self.assertEqual(names, {'main.tex', 'references.bib', 'citation_map.json',
                                     'figures/latency.png', 'figures/info.json',
                                     'audit-summary.json', 'README-compile.md'})
            tex = archive.read('main.tex').decode('utf-8')
            self.assertIn('\\title{Warming Queries at Scale}', tex)
            self.assertIn('\\bibliography{references}', tex)
            self.assertIn('\\includegraphics{figures/latency.png}', tex)

        self.cancel_save = True
        self.assertEqual(
            self.app.handle('manuscript_export_bundle', {'task_id': self.task_id, 'revision': 2}),
            {'saved': False},
        )


if __name__ == '__main__':
    unittest.main()
