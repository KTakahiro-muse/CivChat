import hashlib
import json
from pathlib import Path
import tempfile
import unittest

import adaptive
import batch_creation
import engine
import local_llm
import play
import residuals
from test_v60 import API, fixture


class Fake:
    def __init__(self, *responses):
        self.responses = iter(responses)

    def chat(self, messages, **kwargs):
        return next(self.responses)


class Residuals(unittest.TestCase):
    def test_append_copies_ref_and_payload_and_digests_canonical_json(self):
        w = {'period': 4}
        ref = {'request_id': ['4:a']}
        payload = {'z': ['着想'], 'a': 1}
        entry = residuals.append(w, site='creation_gate', kind='record_only',
                                 ref=ref, reason='未実装', payload=payload)
        ref['request_id'].clear()
        payload['z'].clear()
        expected = dict(
            period=4, site='creation_gate', kind='record_only',
            ref={'request_id': ['4:a']}, reason='未実装',
            payload={'z': ['着想'], 'a': 1}, classified_as=None,
            payload_digest=hashlib.sha256('{"a":1,"z":["着想"]}'.encode('utf-8')).hexdigest(),
        )
        self.assertEqual(entry, expected)
        self.assertEqual(w['residual_log'], [expected])

    def test_readers_return_deep_copies(self):
        w = {'period': 1}
        self.assertEqual(residuals.entries(w), [])
        self.assertNotIn('residual_log', w)
        first, second = [
            residuals.append(w, site=site, kind=kind, ref={}, reason='理由',
                             payload={'items': []})
            for site, kind in [('creation_gate', 'deferred'),
                               ('validation', 'validation_failed')]
        ]
        first['classified_as'] = 'deferred'
        for read, expected in [
            (lambda: residuals.entries(w), [first, second]),
            (lambda: residuals.by_site(w, 'creation_gate'), [first]),
            (lambda: residuals.unclassified(w), [second]),
        ]:
            result = read()
            self.assertEqual(result, expected)
            result[0]['payload']['items'].append('changed')
            self.assertEqual(expected[0]['payload']['items'], [])

    def test_generate_collects_parse_and_validation_errors(self):
        failed = []
        self.assertEqual(local_llm.ATTEMPTS, 2)
        self.assertIsNone(local_llm.generate(Fake('not json', '[{}]'), {}, failures=failed))
        self.assertEqual([f['content'] for f in failed], ['not json', [{}]])
        for operation, failure in zip((lambda: json.loads('not json'),
                                       lambda: local_llm.selection.validate_candidates([{}])),
                                      failed):
            with self.assertRaises(ValueError) as ctx:
                operation()
            self.assertEqual(failure['error'], str(ctx.exception))

        rows = [{'no_idea': reason} for reason in ('理由1', '理由2', '理由3')]
        failed = []
        self.assertEqual(local_llm.generate(Fake(json.dumps(rows)), {}, failures=failed), rows)
        self.assertEqual(failed, [])

    def test_apply_records_creation_gate_residuals(self):
        base = fixture()
        w = engine.init(40001, 44)
        physics, _ = engine.step(w, None, novelty=False)
        w.update(evolution_version=1, reform_version=1,
                 request=None, reports=[{}], choices=[], responses=[], runner='CivChatLive1')
        adaptive.configure(w, timing='immediate')
        template = base['requests'][0]
        w['requests'] = []
        w['pending_actors'] = {}
        for actor in w['main_ids'][:2]:
            rid = f'1:{actor}'
            view = dict(w['actors'][actor], cash=0)
            w['requests'].append(dict(template, id=rid, actor=actor, view=view))
            w['pending_actors'][actor] = rid

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            adaptive.prepare(w, physics, API, root)
            first, second = w['requests']
            w['request'] = play.request(w, first, adaptive.decision(w, first), [first['gate_reason']])
            play.commit(root, w, physics)
            answers = {
                first['id']: {'answer': dict(name='着想', idea='案', circumstances='経緯'),
                              'record_only': '実行方法が未確定'},
                second['id']: {'defer': '追加情報が必要'},
            }
            result = batch_creation.apply(root, w, physics, answers)
            self.assertEqual([r['status'] for r in result['results']], ['recorded_only', 'deferred'])
            saved, _ = play.read(root)
            entries = residuals.entries(saved)
            self.assertEqual(len(entries), 2)
            for response, reason_key, kind, entry, live_entry in zip(
                w['responses'], ('record_only', 'defer'), ('record_only', 'deferred'),
                entries, w['residual_log'],
            ):
                request = response['request']
                rid = request['subject']['id']
                self.assertEqual(entry['ref'], {'request_id': rid, 'batch': request['batch']})
                self.assertEqual(entry['site'], 'creation_gate')
                self.assertEqual(entry['kind'], kind)
                self.assertEqual(entry['reason'], answers[rid][reason_key])
                self.assertEqual(entry['payload'], answers[rid])
                self.assertIsNot(live_entry['payload'], answers[rid])
