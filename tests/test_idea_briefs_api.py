"""Research idea briefs through the same task and runtime entry points as the app."""
from pathlib import Path
import json
import sys
import tempfile
import threading
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app/backend'))

import service
from agent_fakes import FakeAudit, FakeRuntime, wait_for
from research import evidence


class IdeaBriefsTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data = Path(tmp.name).resolve() / 'Glossator'
        self.runtime = FakeRuntime()
        self.open_app()
        scope = self.app.scope.research_default()
        created = self.app.handle('agent_create', {'title': 'Study', 'scope': scope})
        self.task = created['task_id']
        self.app.handle('scope_approve', {'task_id': self.task, 'scope_version': 1, 'scope_digest': created['scope_digest']})
        cols = evidence.columns([{'name': 'Finding', 'instruction': 'What happened?'}])
        self.table = evidence.start(cols, [{'title': 'Pilot study', 'doi': '10.5555/pilot', 'abstract': 'Participants improved.'}], 't0')
        evidence.attach(self.table['rows'][0], '', cols)
        evidence.record(self.table, 'claude', [{'row': 'r1', 'column': 'finding', 'value': 'Improvement',
                                              'quote': 'Participants improved.'}], 't1')
        self.app.scheduler._table_save(self.task, self.table)

    def open_app(self):
        self.app = service.Application(self.data, audit_api=FakeAudit(), runtime_factory=lambda _: self.runtime)
        self.addCleanup(self.app.scheduler.shutdown, 2)

    def call(self, method, **params):
        return self.app.handle(method, dict(task_id=self.task, **params))

    def create(self):
        self.assertIn('idea_brief_create', self.app.extensions)
        result = self.call('idea_brief_create', question='Does the effect persist?', cells=[{'row': 'r1', 'column': 'finding'}],
                           table_revision=self.call('task_table')['table']['revision'])
        self.brief_id = result['brief']['id']
        return result['brief']

    def brief(self):
        return self.call('idea_brief_get', brief_id=self.brief_id)['brief']

    def enable_research_source(self):
        scope = self.call('scope_get')['scope']
        scope['research']['sources']['crossref'] = 'allow'
        changed = self.call('scope_update', base_version=scope['version'], scope=scope)
        self.call('scope_approve', scope_version=changed['scope']['version'], scope_digest=changed['scope_digest'])

    def test_generation_preserves_saved_outputs_and_the_normal_provider_conversation(self):
        self.enable_research_source()
        self.create()
        self.app.scheduler.research_dispatch = lambda call, name, args: {'references': [], 'checked_at': 'now'}
        folder = self.app.events.root / self.task
        outputs = folder / 'outputs'
        outputs.mkdir()
        saved = {'report.md': b'# Existing review', 'references.bib': b'% Existing references',
                 'evidence.csv': b'Paper,Finding\nPilot,Improvement\n'}
        for name, content in saved.items():
            (outputs / name).write_bytes(content)
        evidence_before = (folder / 'evidence.json').read_bytes()
        replacement = ('# New report\n\n' + 'The checked pilot reports improvements [1]. ' * 5
                       + '\n\n## References\n1. Pilot study. 2020.')
        contexts = []
        denied = []

        def answer(session, text, ctx):
            contexts.append((session, {tool['name'] for tool in ctx.tools()}, ctx.instructions))
            if text != 'Before':
                ctx.call_tool('verify_citations', {'references': ['Pilot study']})
                try:
                    ctx.call_tool('save_report', {'markdown': replacement})
                except ValueError as error:
                    denied.append(str(error))
            ctx.emit('message', {'role': 'assistant', 'text': 'Check follow-up durations [E1].', 'final': True})
            return {'status': 'completed', 'usage': None, 'error': None}

        self.runtime.script = answer
        self.call('agent_message', text='Before', client_id='before')
        wait_for(lambda: self.task not in self.app.scheduler._runs)
        self.call('idea_brief_generate', brief_id=self.brief_id)
        wait_for(lambda: self.task not in self.app.scheduler._runs)
        self.assertEqual((outputs / 'report.md').read_bytes(), saved['report.md'])
        self.assertEqual((outputs / 'references.bib').read_bytes(), saved['references.bib'])
        self.assertEqual((outputs / 'evidence.csv').read_bytes(), saved['evidence.csv'])
        self.assertEqual((folder / 'evidence.json').read_bytes(), evidence_before)
        self.assertEqual(denied, ['Unknown tool.'])
        self.assertEqual(self.brief()['suggestions'], 'Check follow-up durations [E1].')
        self.call('agent_message', text='After', client_id='idea-brief-' + 'a' * 32)
        wait_for(lambda: self.task not in self.app.scheduler._runs)
        before, idea, after = contexts
        self.assertIs(before[0], after[0])
        self.assertIsNot(before[0], idea[0])
        self.assertTrue(idea[0].closed)
        self.assertNotIn('save_report', idea[2])
        self.assertIn('verify_citations', idea[1])
        self.assertEqual(before[1] - idea[1], {'save_report', 'table_pending', 'record_table_cells',
                                                'claims_pending', 'record_claim_support'})
        self.assertEqual(before[1:], after[1:])
        self.assertEqual((outputs / 'report.md').read_text(), replacement)

    def test_approved_idea_team_and_followup_have_brief_only_tools(self):
        self.enable_research_source()
        self.create()
        child_tools = []
        child_sessions = []
        def team(session, text, ctx):
            if ctx.task_id == self.task:
                proposal = ctx.call_tool('propose_team', {'summary': 'Compare two readings.',
                                         'members': [{'role': 'researcher', 'brief': 'Read the evidence.'}]})
                ids = {'team_id': proposal['team_id']}
                ctx.call_tool('wait_for', dict(ids, timeout_s=5))
                ctx.call_tool('message_member', dict(ids, member_id='m1', text='Check the rival.'))
                ctx.call_tool('wait_for', dict(ids, timeout_s=5))
            else:
                child_sessions.append(session)
                child_tools.append({tool['name'] for tool in ctx.tools()})
            ctx.emit('message', {'role': 'assistant', 'text': 'A rival explanation [E1].', 'final': True})
            return {'status': 'completed', 'usage': None, 'error': None}

        self.runtime.script = team
        self.call('idea_brief_generate', brief_id=self.brief_id)
        get_proposals = lambda: [e['data'] for e in self.app.events.read(self.task, 0)['events'] if e['kind'] == 'team_proposed']
        wait_for(get_proposals)
        self.assertEqual(child_tools, [])
        self.call('team_answer', team_id=get_proposals()[0]['team_id'], decision='approve')
        wait_for(lambda: self.task not in self.app.scheduler._runs)
        self.assertEqual(self.brief()['generation'], 'completed')
        self.assertEqual(len(child_tools), 2)
        self.assertIs(child_sessions[0], child_sessions[1], 'The follow-up must retain the approved member’s first reading.')
        wait_for(lambda: all(s.closed for s in self.runtime.sessions))
        for tools in child_tools:
            self.assertIn('verify_citations', tools)
            self.assertTrue(tools.isdisjoint({'save_report', 'table_pending', 'record_table_cells',
                                              'claims_pending', 'record_claim_support'}))

    def test_saved_brief_challenge_is_a_protected_conversation_turn(self):
        self.enable_research_source()
        original = self.create()
        folder = self.app.events.root / self.task / 'outputs'
        folder.mkdir()
        (folder / 'report.md').write_text('# Original report')
        turns = []

        def challenge(session, text, ctx):
            tools = {tool['name'] for tool in ctx.tools()}
            with self.assertRaisesRegex(ValueError, 'Unknown tool'):
                ctx.call_tool('save_report', {'markdown': text})
            turns.append((text, tools, ctx.instructions))
            ctx.emit('message', {'role': 'assistant', 'text': 'The earlier trial challenges this idea.', 'final': True})
            return {'status': 'completed', 'usage': None, 'error': None}

        self.runtime.script = challenge
        text = 'Challenge my research idea: a longer follow-up changes the result.'
        params = {'brief_id': self.brief_id, 'text': text, 'client_id': 'challenge-click'}
        for invalid in [dict(brief_id='1' * 32), dict(text=''), dict(text='x' * 6001)]:
            with self.subTest(invalid=tuple(invalid)), self.assertRaises(ValueError):
                self.call('idea_brief_challenge', **dict(params, **invalid))
        self.assertEqual(self.runtime.turns, [])
        submitted = self.call('idea_brief_challenge', **params)
        self.assertEqual(submitted['task_id'], self.task)
        wait_for(lambda: self.task not in self.app.scheduler._runs)
        self.assertEqual(len(turns), 1)
        prompt, tools, instructions = turns[0]
        self.assertEqual(prompt, text)
        self.assertIn('verify_citations', tools)
        self.assertTrue(tools.isdisjoint({'save_report', 'claims_pending', 'record_claim_support',
                                          'table_pending', 'record_table_cells'}))
        self.assertIn('challenge', instructions.lower())
        self.assertNotIn('[E1]', instructions)
        self.assertNotIn('save_report', instructions)
        self.assertEqual((folder / 'report.md').read_text(), '# Original report')
        self.assertEqual(self.brief(), original)
        messages = [e['data'] for e in self.app.events.read(self.task, 0)['events'] if e['kind'] == 'message']
        self.assertIn('challenge-click', [m.get('client_id') for m in messages])
        self.assertIn('The earlier trial challenges this idea.', [m.get('text') for m in messages])
        scope = self.call('scope_get')['scope']
        scope['limits']['time_limit_s'] = 180
        self.call('scope_update', base_version=scope['version'], scope=scope)
        with self.assertRaisesRegex(ValueError, 'Approve'):
            self.call('idea_brief_challenge', **params)

    def test_snapshot_and_human_decision_survive_replacement_and_restart(self):
        original = self.create()
        self.assertEqual(self.call('idea_briefs')['briefs'], [{'id': self.brief_id, 'question': original['question']}])
        self.assertEqual(original['generation'], 'ready')
        self.assertEqual(original['suggestions'], '')
        self.assertEqual(original['evidence'][0]['values'][0]['quote'], 'Participants improved.')
        saved = self.call('idea_brief_save', brief_id=self.brief_id, revision=original['revision'],
                          decision='narrow', notes='Measure the six-month outcome.')['brief']
        for changes in [dict(revision=original['revision']), dict(notes='x' * 100_001), dict(decision='invented')]:
            params = dict(revision=saved['revision'], notes='', decision='park')
            with self.subTest(changes=tuple(changes)), self.assertRaises(ValueError):
                self.call('idea_brief_save', brief_id=self.brief_id, **dict(params, **changes))
        self.app.scheduler._table_save(self.task, evidence.start([], [], 't2'))
        self.app.scheduler.shutdown(2)
        self.open_app()
        self.assertEqual(self.brief(), saved)
        self.assertEqual(self.runtime.turns, [])

    def test_generation_binds_to_one_reply_even_after_another_turn_and_restart(self):
        self.create()
        release = threading.Event()
        self.addCleanup(release.set)
        complete_answer = 'Hypothesis [E1]. ' * 4500

        def answer(session, text, ctx):
            release.wait(2)
            reply = 'Unrelated answer.' if text == 'Later message' else complete_answer
            ctx.emit('message', {'role': 'assistant', 'text': reply, 'final': True})
            return {'status': 'completed', 'usage': {'input_tokens': 20, 'output_tokens': 10}, 'error': None}

        self.runtime.script = answer
        generated = self.call('idea_brief_generate', brief_id=self.brief_id)['brief']
        self.assertEqual(generated['generation'], 'running')
        with self.assertRaises(ValueError):
            self.call('idea_brief_generate', brief_id=self.brief_id)
        release.set()
        wait_for(lambda: self.task not in self.app.scheduler._runs)
        self.app.scheduler.submit(self.task, 'Later message', 'other')
        wait_for(lambda: self.task not in self.app.scheduler._runs)
        self.app.scheduler.shutdown(2)
        self.open_app()
        self.assertEqual(self.brief()['generation'], 'completed')
        self.assertEqual(self.brief()['suggestions'], complete_answer)
        with self.assertRaises(ValueError):
            self.call('idea_brief_generate', brief_id=self.brief_id)
        self.assertEqual(len(self.runtime.turns), 2)

    def test_partial_reply_from_failed_turn_is_never_presented_as_suggestions(self):
        self.create()

        def fail(session, text, ctx):
            ctx.emit('message', {'role': 'assistant', 'text': 'An unfinished answer.', 'final': True})
            return {'status': 'failed', 'usage': None, 'error': 'Failed fixture'}

        self.runtime.script = fail
        self.call('idea_brief_generate', brief_id=self.brief_id)
        wait_for(lambda: self.task not in self.app.scheduler._runs)
        for _ in range(2):
            brief = self.brief()
            self.assertEqual((brief['generation'], brief['suggestions']), ('failed', ''))
        self.assertEqual(len(self.runtime.turns), 1)

    def test_multiblock_reply_keeps_complete_text_once_per_item_in_order(self):
        self.create()
        first = 'Evidence [E1]. ' * 5000
        last = 'Next check [E1]. ' * 4500

        def multipart(session, text, ctx):
            ctx.emit('message_delta', {'role': 'assistant', 'text_delta': 'Evi'}, item_id='first')
            ctx.emit('message', {'role': 'assistant', 'final': True, 'text': first}, item_id='first')
            ctx.emit('message', {'role': 'assistant', 'final': True, 'text': first}, item_id='first')
            ctx.emit('reasoning', {'text': 'Private reasoning'}, item_id='thought')
            ctx.emit('message', {'role': 'assistant', 'final': True, 'text': 'Rival explanation.'})
            ctx.emit('message', {'role': 'assistant', 'final': True, 'text': last}, item_id='last')
            return {'status': 'completed', 'usage': {'input_tokens': 5, 'output_tokens': 10}, 'error': None}

        self.runtime.script = multipart
        self.call('idea_brief_generate', brief_id=self.brief_id)
        wait_for(lambda: self.task not in self.app.scheduler._runs)
        self.assertEqual(self.brief()['suggestions'], '\n\n'.join([first, 'Rival explanation.', last]))

    def test_new_corpus_warning_is_on_reopened_evidence_and_in_explicit_retry(self):
        brief = self.create()
        path = self.app.events.root / self.task / 'corpus.json'
        path.write_text(json.dumps({'v': 1, 'papers': [{'paper': self.table['rows'][0]['paper'],
                            'found': [], 'check': {'status': 'retracted'}}], 'unverified': []}))
        reopened = self.brief()['evidence'][0]
        self.assertEqual(reopened['retraction'], brief['evidence'][0]['retraction'])
        self.assertEqual(reopened['current_retraction'], 'retracted')
        self.assertEqual(self.runtime.turns, [])
        scope = self.call('scope_get')['scope']
        scope['limits']['token_budget'] = 1
        self.call('scope_update', base_version=scope['version'], scope=scope)
        with self.assertRaisesRegex(ValueError, 'Approve'):
            self.call('idea_brief_generate', brief_id=self.brief_id)
        self.assertEqual(self.brief()['generation'], 'ready')
        new = self.call('scope_get')
        self.call('scope_approve', scope_version=new['scope']['version'], scope_digest=new['scope_digest'])
        self.call('idea_brief_generate', brief_id=self.brief_id)
        wait_for(lambda: self.task not in self.app.scheduler._runs)
        failed = self.brief()
        self.assertEqual(failed['generation'], 'failed')
        self.assertIn('budget', failed['generation_error'].lower())
        self.assertEqual(self.runtime.turns, [])
        scope = self.call('scope_get')['scope']
        scope['limits']['token_budget'] = None
        self.call('scope_update', base_version=scope['version'], scope=scope)
        new = self.call('scope_get')
        self.call('scope_approve', scope_version=new['scope']['version'], scope_digest=new['scope_digest'])
        self.call('idea_brief_generate', brief_id=self.brief_id)
        wait_for(lambda: self.task not in self.app.scheduler._runs)
        self.assertEqual(self.brief()['generation'], 'completed')
        self.assertEqual(len(self.runtime.turns), 1)
        self.assertIn('retracted', self.runtime.turns[0][1])

    def test_task_isolation_and_link_replacements(self):
        self.create()
        created = self.app.handle('agent_create', {'title': 'Other', 'scope': self.app.scope.research_default()})
        with self.assertRaises(ValueError):
            self.app.handle('idea_brief_get', {'task_id': created['task_id'], 'brief_id': self.brief_id})
        self.app.store.task(created['task_id'])['parent_task_id'] = self.task
        with self.assertRaises(ValueError):
            self.app.handle('idea_briefs', {'task_id': created['task_id']})
        for brief_id in ('../../state', '../../state.json', '../' + self.brief_id, None):
            with self.subTest(brief_id=brief_id), self.assertRaises(ValueError):
                self.call('idea_brief_get', brief_id=brief_id)
        file = self.app.events.root / self.task / 'idea-briefs' / (self.brief_id + '.json')
        target = self.data / 'separate.json'
        file.rename(target)
        file.symlink_to(target)
        original = target.read_bytes()
        with self.assertRaises(ValueError):
            self.call('idea_brief_save', brief_id=self.brief_id, revision=1, decision='stop', notes='changed')
        self.assertEqual(target.read_bytes(), original)

    def test_brief_opens_when_table_was_replaced_by_a_link(self):
        original = self.create()
        table = self.app.events.root / self.task / 'evidence.json'
        other = self.data / 'outside-the-task.json'
        other.write_text('Never load as evidence')
        table.unlink()
        table.symlink_to(other)
        self.assertEqual(self.brief(), original)
        with self.assertRaises(ValueError):
            self.call('idea_brief_create', question='Repeat?', cells=[{'row': 'r1', 'column': 'finding'}],
                      table_revision='old')

    def test_interrupted_run_keeps_human_edits_and_sibling_brief_after_relaunch(self):
        untouched = self.create()
        running = self.create()
        self.assertNotEqual(running['id'], untouched['id'])

        def until_shutdown(session, text, ctx):
            ctx.emit('message', {'role': 'assistant', 'text': 'Looking into this.', 'final': True})
            session.interrupted.wait(3)
            return {'status': 'cancelled', 'usage': None, 'error': None}

        self.runtime.script = until_shutdown
        self.call('idea_brief_generate', brief_id=self.brief_id)
        wait_for(lambda: len(self.runtime.turns) == 1)
        self.call('idea_brief_save', brief_id=self.brief_id, revision=running['revision'],
                  decision='park', notes='Waiting for the comparison study.')
        self.app.scheduler.shutdown(2)
        self.open_app()
        interrupted = self.brief()
        self.assertEqual((interrupted['generation'], interrupted['suggestions']), ('failed', ''))
        self.assertIn('interrupted', interrupted['generation_error'].lower())
        self.assertEqual((interrupted['notes'], interrupted['decision']), ('Waiting for the comparison study.', 'park'))
        self.assertEqual(self.call('idea_brief_get', brief_id=untouched['id'])['brief'], untouched)
        self.assertEqual(len(self.runtime.turns), 1)
