import json, os, tempfile, unittest
from pathlib import Path
from unittest import mock
import local_llm
import innovation_selection as selection

ROWS = [dict(name='a', idea='a', circumstances='a'),
        dict(name='b', idea='b', circumstances='b'), dict(no_idea='none')]


def make_q(rid, status='pending', frozen=False, active=True):
    view = {'name': 'N', 'location': 'L', 'cash': 3, 'occupation': 'fisher',
            'age': 30, 'life': {'goal': 'g'}, 'skills': {'sail': 0.5}}
    if active:
        view['engine_materials'] = {'items': [{'kind': 'belief', 'value': {'claim': 'x'}}]}
    q = {'id': rid, 'status': status, 'view': view}
    if frozen:
        q['candidate_selection'] = {'candidates': ROWS, 'selected_index': 0}
    return q


class Config(unittest.TestCase):
    def test_argument_beats_env_beats_default(self):
        with mock.patch.dict(os.environ, {'CIVCHAT_LLM_MODEL': '/env/model.gguf',
                                          'CIVCHAT_LLAMA_SERVER': '/env/llama-server'}, clear=True):
            cfg = local_llm.resolve_config('/arg/model.gguf', None)
            self.assertEqual(cfg['model'], Path('/arg/model.gguf'))
            self.assertEqual(cfg['server'], Path('/env/llama-server'))
            cfg = local_llm.resolve_config()
            self.assertEqual(cfg['model'], Path('/env/model.gguf'))
        with mock.patch.dict(os.environ, {}, clear=True):
            cfg = local_llm.resolve_config()
            self.assertEqual(cfg['model'], local_llm.DEFAULT_MODEL)
            self.assertEqual(cfg['server'], local_llm.DEFAULT_SERVER)
            self.assertEqual(cfg['port'], 18123)

    def test_check_available_reports_missing_paths(self):
        cfg = dict(model=Path('/no/such/model.gguf'), server=Path('/no/such/llama-server'))
        with self.assertRaises(ValueError) as ctx:
            local_llm.check_available(cfg)
        self.assertIn('/no/such/model.gguf', str(ctx.exception))
        with tempfile.TemporaryDirectory() as d:
            model = Path(d, 'm.gguf'); model.write_bytes(b'x')
            cfg = dict(model=model, server=Path('/no/such/llama-server'))
            with self.assertRaises(ValueError) as ctx:
                local_llm.check_available(cfg)
            self.assertIn('llama-server', str(ctx.exception))
            server = Path(d, 'llama-server'); server.write_bytes(b'x')
            local_llm.check_available(dict(model=model, server=server))


class Targets(unittest.TestCase):
    def test_split_todo_and_frozen(self):
        w = {'requests': [make_q('1'), make_q('2', frozen=True),
                          make_q('3', active=False), make_q('4', status='held'),
                          make_q('5', status='ready_semantic')]}
        todo, frozen = local_llm.targets(w)
        self.assertEqual([q['id'] for q in todo], ['1', '5'])
        self.assertEqual(frozen, {'2': ROWS})

    def test_request_row_mirrors_dump(self):
        row = local_llm.request_row(make_q('9'))
        self.assertEqual(row['id'], '9')
        self.assertEqual(row['job'], 'fisher')
        self.assertEqual(row['goal'], 'g')
        self.assertEqual(row['engine_materials'], [{'kind': 'belief', 'value': {'claim': 'x'}}])
        self.assertEqual(row['instructions'], selection.PROPOSE)


class Generate(unittest.TestCase):
    def test_valid_output_accepted(self):
        class Fake:
            def chat(self, messages, **kw):
                return json.dumps(ROWS)
        self.assertEqual(local_llm.generate(Fake(), {'id': '1'}), ROWS)

    def test_invalid_output_gives_up_and_fallback_is_valid(self):
        class Fake:
            def chat(self, messages, **kw):
                return 'not json'
        self.assertIsNone(local_llm.generate(Fake(), {'id': '1'}))
        rows = local_llm.fallback_rows('boom')
        selection.validate_candidates(rows)
        self.assertTrue(all(set(r) == {'no_idea'} for r in rows))


class AutoProposeSkips(unittest.TestCase):
    def test_no_gate_or_no_targets_leaves_world_untouched(self):
        cfg = local_llm.resolve_config('/no/such/model.gguf', '/no/such/llama-server')
        self.assertIsNone(local_llm.auto_propose(Path('.'), {'requests': []}, None, cfg))
        w = {'request': {'subject': {'id': '3'}}, 'requests': [make_q('3', active=False)]}
        self.assertIsNone(local_llm.auto_propose(Path('.'), w, None, cfg))


if __name__ == '__main__':
    unittest.main()
