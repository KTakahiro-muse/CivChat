import json, os, subprocess, unittest
from pathlib import Path
from unittest import mock
import local_llm
import innovation_selection as selection

ROWS = [dict(name='a', idea='a', circumstances='a'),
        dict(name='b', idea='b', circumstances='b'), dict(no_idea='none')]


def cfg(**kw):
    base = local_llm.resolve_config(source='gemini')
    base.update(kw)
    return base


def fake_proc(payload, returncode=0):
    return subprocess.CompletedProcess(args=[], returncode=returncode,
                                       stdout=json.dumps(payload), stderr='')


class Config(unittest.TestCase):
    def test_gemini_source_resolution(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            c = local_llm.resolve_config(source='gemini')
            self.assertEqual(c['source'], 'gemini')
            self.assertEqual(c['gemini_model'], 'gemini-3.1-flash-lite')
            self.assertEqual(c['gemini_helper'], local_llm.GEMINI_HELPER)
        with mock.patch.dict(os.environ, {'CIVCHAT_LLM_SOURCE': 'gemini',
                                          'CIVCHAT_GEMINI_MODEL': 'gemini-x'}, clear=True):
            c = local_llm.resolve_config()
            self.assertEqual(c['source'], 'gemini')
            self.assertEqual(c['gemini_model'], 'gemini-x')
        with self.assertRaises(ValueError):
            local_llm.resolve_config(source='bogus')

    def test_check_available_gemini(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            helper = Path(d, 'gemini.py'); helper.write_bytes(b'x')
            local_llm.check_available(cfg(gemini_helper=helper))
        with self.assertRaises(ValueError) as ctx:
            local_llm.check_available(cfg(gemini_helper=Path('/no/such/gemini.py')))
        self.assertIn('gemini helper', str(ctx.exception))

    def test_local_default_unchanged(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            c = local_llm.resolve_config()
            self.assertEqual(c['source'], 'local')
            self.assertEqual(c['model'], local_llm.DEFAULT_MODEL)


class Chat(unittest.TestCase):
    def test_success_returns_text_and_records_usage(self):
        payload = {'status': 200, 'text': json.dumps(ROWS),
                   'usageMetadata': {'promptTokenCount': 10, 'candidatesTokenCount': 5,
                                     'totalTokenCount': 15}}
        with mock.patch.object(local_llm.subprocess, 'run', return_value=fake_proc(payload)) as run:
            b = local_llm.GeminiBackend(cfg())
            text = b.chat([{'role': 'user', 'content': 'PROMPT'}])
        self.assertEqual(json.loads(text), ROWS)
        args = run.call_args.args[0]
        self.assertIn('generate', args)
        self.assertIn('gemini-3.1-flash-lite', args)
        self.assertEqual(b.records[0]['usage']['totalTokenCount'], 15)
        self.assertEqual(b.records[0]['prompt'], 'PROMPT')
        self.assertEqual(b.records[0]['model'], 'gemini-3.1-flash-lite')

    def test_code_fence_is_stripped(self):
        payload = {'status': 200, 'text': '```json\n' + json.dumps(ROWS) + '\n```',
                   'usageMetadata': {}}
        with mock.patch.object(local_llm.subprocess, 'run', return_value=fake_proc(payload)):
            b = local_llm.GeminiBackend(cfg())
            self.assertEqual(json.loads(b.chat([{'role': 'user', 'content': 'x'}])), ROWS)

    def test_failure_raises_and_is_recorded(self):
        payload = {'status': 503, 'error': {'status': 'UNAVAILABLE'}}
        with mock.patch.object(local_llm.subprocess, 'run', return_value=fake_proc(payload)):
            b = local_llm.GeminiBackend(cfg())
            with self.assertRaises(ValueError):
                b.chat([{'role': 'user', 'content': 'x'}])
        self.assertEqual(b.records[0]['status'], 503)
        self.assertIn('error', b.records[0])

    def test_log_file_written(self):
        import tempfile
        payload = {'status': 200, 'text': '[]', 'usageMetadata': {'totalTokenCount': 3}}
        with tempfile.TemporaryDirectory() as d:
            log = Path(d, 'log.jsonl')
            with mock.patch.object(local_llm.subprocess, 'run', return_value=fake_proc(payload)):
                b = local_llm.GeminiBackend(cfg(), log_path=log)
                b.chat([{'role': 'user', 'content': 'x'}])
            lines = log.read_text(encoding='utf-8').strip().split('\n')
            self.assertEqual(len(lines), 1)
            rec = json.loads(lines[0])
            self.assertEqual(rec['model'], 'gemini-3.1-flash-lite')
            self.assertEqual(rec['response'], '[]')


class GenerateIntegration(unittest.TestCase):
    def test_generate_accepts_gemini_output(self):
        payload = {'status': 200, 'text': json.dumps(ROWS), 'usageMetadata': {}}
        with mock.patch.object(local_llm.subprocess, 'run', return_value=fake_proc(payload)):
            b = local_llm.GeminiBackend(cfg())
            self.assertEqual(local_llm.generate(b, {'id': '1'}), ROWS)

    def test_generate_falls_back_after_failures(self):
        payload = {'status': 429, 'error': {'status': 'RESOURCE_EXHAUSTED'}}
        with mock.patch.object(local_llm.subprocess, 'run', return_value=fake_proc(payload)):
            b = local_llm.GeminiBackend(cfg())
            self.assertIsNone(local_llm.generate(b, {'id': '1'}))
        rows = local_llm.fallback_rows('gemini failed')
        selection.validate_candidates(rows)


NORMAL = [dict(name='a', idea='a', circumstances='a'),
          dict(name='b', idea='b', circumstances='b')]


class NormalizeCandidates(unittest.TestCase):
    def test_mixed_form_a_uses_reason(self):
        rows = NORMAL + [dict(name='no_idea', reason='余裕がなかった')]
        out = local_llm.normalize_candidates(rows)
        self.assertEqual(out, NORMAL + [{'no_idea': '余裕がなかった'}])
        selection.validate_candidates(out)

    def test_mixed_form_b_uses_idea_as_reason(self):
        rows = NORMAL + [dict(name='no_idea', idea='今は手が離せない',
                              circumstances='市場が混んでいた')]
        out = local_llm.normalize_candidates(rows)
        self.assertEqual(out, NORMAL + [{'no_idea': '今は手が離せない'}])
        selection.validate_candidates(out)

    def test_mixed_form_b_degenerate_idea_rescued_by_circumstances(self):
        for bad in ('null', 'no_idea', 'なし', '考えなし'):
            rows = NORMAL + [dict(name='no_idea', idea=bad,
                                  circumstances='考える余裕がなかった')]
            out = local_llm.normalize_candidates(rows)
            self.assertEqual(out, NORMAL + [{'no_idea': '考える余裕がなかった'}], bad)
            selection.validate_candidates(out)

    def test_mixed_form_all_degenerate_rejected(self):
        rows = NORMAL + [dict(name='no_idea', idea='null', circumstances='なし')]
        with self.assertRaises(ValueError):
            local_llm.normalize_candidates(rows)
        rows = NORMAL + [dict(name='no_idea', reason='考えなし')]
        with self.assertRaises(ValueError):
            local_llm.normalize_candidates(rows)

    def test_canonical_no_idea_and_normal_rows_untouched(self):
        rows = NORMAL + [dict(no_idea='none')]
        self.assertEqual(local_llm.normalize_candidates(rows), rows)
        plain = [dict(name='x', idea='null', circumstances='y'),
                 dict(name='y', idea='b', circumstances='b'), dict(no_idea='r')]
        self.assertEqual(local_llm.normalize_candidates(plain), plain)

    def test_generate_normalizes_gemini_output(self):
        mixed = NORMAL + [dict(name='no_idea', reason='余裕がなかった')]
        payload = {'status': 200, 'text': json.dumps(mixed), 'usageMetadata': {}}
        with mock.patch.object(local_llm.subprocess, 'run', return_value=fake_proc(payload)):
            b = local_llm.GeminiBackend(cfg())
            self.assertEqual(local_llm.generate(b, {'id': '1'}),
                             NORMAL + [{'no_idea': '余裕がなかった'}])

    def test_generate_gives_up_on_unsalvageable_mixed_form(self):
        mixed = NORMAL + [dict(name='no_idea', idea='null', circumstances='no_idea')]
        payload = {'status': 200, 'text': json.dumps(mixed), 'usageMetadata': {}}
        with mock.patch.object(local_llm.subprocess, 'run', return_value=fake_proc(payload)):
            b = local_llm.GeminiBackend(cfg())
            self.assertIsNone(local_llm.generate(b, {'id': '1'}))

    def test_local_path_is_not_normalized(self):
        class Fake:
            def chat(self, messages, schema=None):
                return json.dumps(NORMAL + [dict(name='no_idea', reason='r')])
        self.assertIsNone(local_llm.generate(Fake(), {'id': '1'}))

    def test_gemini_prompt_embeds_canonical_no_idea_example(self):
        row = {'id': '1', 'name': 'n', 'engine_materials': [], 'instructions': 'i'}
        gemini_prompt = local_llm.propose_prompt(row, gemini=True)[0]['content']
        self.assertIn('{"no_idea": "reason"}', gemini_prompt)
        self.assertIn('Never write "no_idea" as the "name" value', gemini_prompt)
        local_prompt = local_llm.propose_prompt(row)[0]['content']
        self.assertNotIn('Never write "no_idea"', local_prompt)


class RealHelperIntegration(unittest.TestCase):
    """Environment-dependent: needs the real gemini helper on this machine.

    Skipped where the helper is not installed (e.g. CI runners); the
    portable behaviour of check_available is covered by Config above.
    """

    @unittest.skipUnless(local_llm.GEMINI_HELPER.is_file(),
                         'requires the local gemini helper')
    def test_real_helper_passes_check_available(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            local_llm.check_available(local_llm.resolve_config(source='gemini'))


if __name__ == '__main__':
    unittest.main()
