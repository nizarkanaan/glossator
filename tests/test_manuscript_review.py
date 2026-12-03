"""Tests for Rival-Provider Peer Review (Referee Report) and audited Rebuttal Studio (v3 Horizon 3)."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app/backend'))
sys.path.insert(0, str(ROOT / 'tests'))

import manuscript_review  # noqa: E402
import service  # noqa: E402
from agent_fakes import FakeAudit, FakeRuntime, wait_for  # noqa: E402


VALID_REFEREE_JSON = json.dumps({
    'overall_recommendation': 'weak_accept',
    'summary': 'The cache warming study is cleanly executed with deterministic replay, though an extra cold-start baseline would strengthen the conclusions.',
    'scores': {
        'soundness': {'score': 4, 'rationale': 'Paired measurements and replay protocol are solid.'},
        'novelty_vs_corpus': {'score': 3, 'rationale': 'Incremental over Lovelace (2021) but adds latency breakdown.'},
        'protocol_fidelity': {'score': 5, 'rationale': 'Draft matches the frozen protocol and recorded runs.'},
        'baselines_and_ablation': {'score': 3, 'rationale': 'Missing a cold-start LRU ablation under burst traffic.'},
    },
    'critiques': [
        {
            'id': 'C1',
            'severity': 'major',
            'target_section': 'Experiments',
            'reference': 'M1',
            'comment': 'Only median latency (4.2 ms) is discussed; please clarify whether p99 was measured.',
            'suggestion': 'Add a sentence explicitly noting p99 scope or limitation in Experiments.',
        },
        {
            'id': 'C2',
            'severity': 'minor',
            'target_section': 'Related Work',
            'reference': 'E1',
            'comment': 'Contrast your warming interval with Lovelace (2021).',
            'suggestion': 'Cite Lovelace (2021) and compare the 11 ms baseline directly.',
        },
    ],
})


class ManuscriptReviewTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.runtimes = {'claude': FakeRuntime(), 'codex': FakeRuntime()}
        self.runtimes['claude'].name = 'claude'
        self.runtimes['codex'].name = 'codex'
        self.requested_providers = []

        def factory(task_id):
            provider = self.app.store.task(task_id).get('provider') or 'codex'
            self.requested_providers.append(('task', provider))
            return self.runtimes[provider]

        def for_provider(provider):
            self.requested_providers.append(('override', provider))
            return self.runtimes[provider]

        factory.for_provider = for_provider

        self.app = service.Application(self.root, audit_api=FakeAudit(), runtime_factory=factory)
        self.addCleanup(self.app.scheduler.shutdown, 5)

        self.task_id = self.app.handle('agent_create', {
            'title': 'Cache Warming Study',
            'provider': 'claude',
        })['task_id']
        scope = self.app.handle('scope_get', {'task_id': self.task_id})
        self.app.handle('scope_approve', {
            'task_id': self.task_id,
            'scope_version': scope['scope']['version'],
            'scope_digest': scope['scope_digest'],
        })
        folder = Path(self.app.events.root) / self.task_id
        folder.mkdir(parents=True, exist_ok=True)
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
        brief_id = 'b' * 32
        brief = {
            'id': brief_id, 'created_at': 1, 'question': 'Does cache warming cut median latency?',
            'evidence': [{
                'ref': 'E1', 'title': 'Query latency under warming', 'year': 2021, 'paper_id': 'doi:10.5555/warm',
                'corpus_id': 'a' * 64, 'column': 'Latency', 'source_type': 'abstract', 'status': 'resolved',
                'retraction': 'not flagged by source', 'resolved': '11 ms', 'sources': ['crossref'],
                'values': [{'provider': 'claude', 'value': '11 ms', 'quote': 'Warming reduced latency to 11 ms.'}],
            }],
            'suggestions': '', 'generation': 'ready', 'generation_error': '',
            'decision': 'advance', 'notes': 'Compare warmed and cold caches on identical streams.', 'revision': 1,
        }
        (folder / 'idea-briefs').mkdir()
        (folder / 'idea-briefs' / (brief_id + '.json')).write_text(json.dumps(brief), encoding='utf-8')
        plan_fields = {
            'baseline': 'Cold cache', 'comparison': 'Matched 20 queries', 'prediction': 'Warming lowers latency.',
            'measurement': 'Median change in ms', 'stopping_rule': 'Stop after 20 pairs.', 'resources': '1 CPU-hr',
        }
        self.app.handle('experiment_plan_save', {
            'task_id': self.task_id, 'brief_id': brief_id, 'brief_revision': 1,
            'revision': 0, 'freeze': True, 'fields': plan_fields,
        })
        run_id = '1' * 12 + '4abc8123' + '9' * 12
        protocol = {
            'task_id': self.task_id, 'brief_id': brief_id, 'version': 1, 'brief_revision': 1,
            'created_at': self.app.handle('experiment_plan_get', {'task_id': self.task_id, 'brief_id': brief_id})['plan']['versions'][0]['created_at'],
            'idea': brief['notes'], 'fields': plan_fields,
        }
        pkt = {'schema': 'glossator.experiment-run.v1', 'protocol': protocol, 'run': {
            'id': run_id, 'status': 'completed', 'summary': 'Warm cache lowered median latency by 4.2 ms.',
            'data': 'Queries v2', 'code': 'bench.py', 'settings': '20 pairs', 'outputs': ['metrics.csv#row=1'],
            'measurements': [{'name': 'Median change', 'value': '4.2', 'unit': 'ms', 'output': 'metrics.csv#row=1'}],
        }}
        self.app.handle('experiment_run_import', {
            'task_id': self.task_id, 'brief_id': brief_id, 'version': 1, 'record_json': json.dumps(pkt),
        })
        self.app.handle('experiment_result_save', {
            'task_id': self.task_id, 'brief_id': brief_id, 'version': 1, 'run_id': run_id,
            'revision': 0, 'assessment': 'supported', 'decision': 'advance',
            'reason': 'Warming lowered latency by 4.2 ms.', 'uncertainty': '', 'deviations': '',
        })

        bound = self.app.handle('manuscript_bind', {
            'task_id': self.task_id,
            'brief_id': brief_id,
            'version': 1,
            'run_id': run_id,
            'revision': 1,
            'template': 'markdown_preprint',
        })
        self.ms = bound['manuscript']
        sections = [dict(s) for s in self.ms['sections']]
        for s in sections:
            if s['id'] == 'results':
                s['body'] = 'Median change was 4.2 ms [M1].'
        saved = self.app.handle('manuscript_save', {
            'task_id': self.task_id,
            'revision': self.ms['revision'],
            'template': self.ms['template'],
            'title': 'Cache Warming Under Paired Streams',
            'authors': ['Ada Lovelace'],
            'sections': sections,
        })
        self.ms = saved['manuscript']

    def test_rival_provider_referee_report_runs_on_opposite_provider_and_persists(self):
        # Task is on claude -> rival reviewer must be codex.
        self.assertEqual(manuscript_review.pick_rival_provider(self.app, self.app.store.task(self.task_id))['provider'], 'codex')

        seen_ctx = {}

        def codex_script(_session, _text, ctx):
            seen_ctx['model'] = ctx.model
            ctx.emit('message', {'role': 'assistant', 'text': VALID_REFEREE_JSON, 'final': True})
            return {'status': 'completed', 'usage': None, 'error': None}

        self.runtimes['codex'].script = codex_script
        started = self.app.handle('manuscript_referee_start', {
            'task_id': self.task_id,
            'revision': self.ms['revision'],
        })
        self.assertEqual(started['referee']['status'], 'running')
        self.assertEqual(started['referee']['provider'], 'codex')
        wait_for(lambda: self.app.handle('manuscript_get', {'task_id': self.task_id})['referee']['status'] != 'running',
                 message='referee report settled')

        view = self.app.handle('manuscript_get', {'task_id': self.task_id})
        ref = view['referee']
        self.assertEqual(ref['status'], 'completed')
        self.assertEqual(ref['provider'], 'codex')
        self.assertEqual(ref['report']['overall_recommendation'], 'weak_accept')
        self.assertEqual(ref['report']['scores']['soundness']['score'], 4)
        self.assertEqual(len(ref['report']['critiques']), 2)
        self.assertIn(('override', 'codex'), self.requested_providers)
        self.assertIsNone(seen_ctx['model'])

    def test_rebuttal_crud_deterministic_audit_draft_and_markdown_export(self):
        # Add a referee comment with a traced response and an unsupported claim.
        added = self.app.handle('manuscript_rebuttal_save', {
            'task_id': self.task_id,
            'reviewer': 'Reviewer 1',
            'comment': 'Please confirm the median latency drop.',
            'response': 'Median change was 4.2 ms [M1]. We also saw 99.9% throughput gain.',
        })
        item = added['item']
        self.assertEqual(item['status'], 'drafted')
        summary = item['audit']['summary']
        self.assertGreaterEqual(summary['traced'], 1)
        self.assertGreaterEqual(summary['needs_review'], 1)

        # Assistant rebuttal draft runs in a read-only turn and audits the proposed response.
        reply = json.dumps({'response': 'Median change was 4.2 ms [M1]. Prior work reported 11 ms [E1].'})

        def claude_script(_session, _text, ctx):
            ctx.emit('message', {'role': 'assistant', 'text': reply, 'final': True})
            return {'status': 'completed', 'usage': None, 'error': None}

        self.runtimes['claude'].script = claude_script
        draft = self.app.handle('manuscript_rebuttal_draft', {
            'task_id': self.task_id,
            'item_id': item['id'],
        })
        self.assertEqual(draft['rebuttal_draft']['status'], 'running')
        wait_for(lambda: self.app.handle('manuscript_get', {'task_id': self.task_id})['rebuttal_draft']['status'] != 'running',
                 message='rebuttal draft settled')
        view = self.app.handle('manuscript_get', {'task_id': self.task_id})
        rd = view['rebuttal_draft']
        self.assertEqual(rd['status'], 'completed')
        self.assertIn('4.2 ms', rd['response'])
        self.assertGreaterEqual(rd['audit_summary']['traced'], 1)

        # Export rebuttal Markdown through save panel.
        saved_files = []

        class FakeBridge:
            def save_panel(_, path, suggested):
                saved_files.append((suggested, Path(path).read_text(encoding='utf-8')))
                return {'ok': True}

        self.app.bridge = FakeBridge()
        exp = self.app.handle('manuscript_rebuttal_export', {'task_id': self.task_id})
        self.assertTrue(exp['saved'])
        self.assertEqual(exp['items'], 1)
        self.assertTrue(saved_files[0][0].startswith('rebuttal-'))
        self.assertIn('# Response to Reviewers', saved_files[0][1])
        self.assertIn('## Reviewer 1', saved_files[0][1])
        self.assertIn('Deterministic claim audit summary:', saved_files[0][1])

        # Delete removes the item.
        after_del = self.app.handle('manuscript_rebuttal_delete', {
            'task_id': self.task_id,
            'item_id': item['id'],
        })
        self.assertEqual(after_del['rebuttals']['items'], [])


if __name__ == '__main__':
    unittest.main()
