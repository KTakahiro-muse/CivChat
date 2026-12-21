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
        # B4: every entry carries an occurrence_id on top of the fields above.
        self.assertIsInstance(entry.pop('occurrence_id'), int)
        self.assertEqual(entry, expected)
        stored = dict(w['residual_log'][0])
        self.assertIsInstance(stored.pop('occurrence_id'), int)
        self.assertEqual(stored, expected)
        # B5: the returned entry is a copy; mutating it must not rewrite
        # the stored record.
        entry['payload']['a'] = 999
        self.assertEqual(w['residual_log'][0]['payload']['a'], 1)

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
        # append returns copies (B5), so classification is applied to the
        # stored record itself, as the classification path does.
        w['residual_log'][0]['classified_as'] = 'deferred'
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

    def test_failed_batch_sidecar_absorbs_once_and_clears_on_commit(self):
        entry = residuals.new_entry(
            {'period': 7}, site='creation_gate', kind='validation_failed',
            ref={'request_id': '7:a'}, reason='invalid answer row',
            payload={'answer': {}})
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(residuals.record_failed_batch(root, [entry]), 1)
            self.assertEqual(residuals.failed_entries(root), [entry])
            w = {'period': 7}
            self.assertEqual(residuals.absorb_failed(root, w), 1)
            self.assertEqual(residuals.absorb_failed(root, w), 0)
            self.assertEqual(w['residual_log'], [entry])
            self.assertEqual(residuals.clear_failed(root, w), 1)
            self.assertEqual(residuals.failed_entries(root), [])
            self.assertFalse(residuals.failed_path(root).exists())

    def test_identical_residuals_from_separate_attempts_are_not_merged(self):
        # B4: same site/kind/ref/reason/payload/period from two independent
        # attempts must stay two entries; only a re-absorb of the very same
        # sidecar lines is deduplicated.
        def make():
            return residuals.new_entry(
                {'period': 7, 'seed': 3}, site='creation_gate',
                kind='validation_failed', ref={'request_id': '7:a'},
                reason='invalid answer row', payload={'answer': {}})

        first, second = make(), make()
        self.assertNotEqual(first['occurrence_id'], second['occurrence_id'])
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(residuals.record_failed_batch(root, [first, second]), 2)
            w = {'period': 7}
            self.assertEqual(residuals.absorb_failed(root, w), 2)
            self.assertEqual(residuals.absorb_failed(root, w), 0)
            self.assertEqual(len(residuals.entries(w)), 2)

    def test_readers_detect_payload_tampering(self):
        # B5: a stored entry whose payload no longer matches its digest
        # must fail loudly on read instead of being handed out as-is.
        w = {'period': 1}
        residuals.append(w, site='validation', kind='validation_failed',
                         ref={}, reason='理由', payload={'items': []})
        w['residual_log'][0]['payload']['items'].append('tampered')
        with self.assertRaises(ValueError):
            residuals.entries(w)

    def test_torn_final_sidecar_line_keeps_intact_entries(self):
        # B6: a crash mid-append leaves a partial last line; the intact
        # entries before it must remain readable and absorbable.
        entry = residuals.new_entry(
            {'period': 7}, site='creation_gate', kind='validation_failed',
            ref={'request_id': '7:a'}, reason='invalid answer row',
            payload={'answer': {}})
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            residuals.record_failed_batch(root, [entry])
            with residuals.failed_path(root).open('a', encoding='utf-8') as stream:
                stream.write('{"period": 7, "site": "crea')
            self.assertEqual(residuals.failed_entries(root), [entry])
            w = {'period': 7}
            self.assertEqual(residuals.absorb_failed(root, w), 1)

    def test_corrupt_middle_sidecar_line_still_raises(self):
        # B6: only the tail may be torn; corruption in the middle is a
        # real error and must not be silently skipped.
        entry = residuals.new_entry(
            {'period': 7}, site='creation_gate', kind='validation_failed',
            ref={'request_id': '7:a'}, reason='invalid answer row',
            payload={'answer': {}})
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            residuals.record_failed_batch(root, [entry])
            path = residuals.failed_path(root)
            lines = path.read_text(encoding='utf-8').splitlines()
            path.write_text('not json\n' + lines[0] + '\n', encoding='utf-8')
            with self.assertRaises(ValueError):
                residuals.failed_entries(root)

    def test_apply_validation_failure_persists_and_latest_is_unchanged(self):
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
            marker = (root / 'LATEST').read_bytes()
            answers = {
                first['id']: {'answer': dict(name='着想', idea='案', circumstances='経緯'),
                              'record_only': '実行方法が未確定'},
                second['id']: {'answer': {'name': '不足'}},
            }
            with self.assertRaises(ValueError):
                batch_creation.apply(root, w, physics, answers)
            self.assertEqual((root / 'LATEST').read_bytes(), marker)
            pending = residuals.failed_entries(root)
            self.assertEqual(len(pending), 1)
            self.assertEqual(pending[0]['site'], 'creation_gate')
            self.assertEqual(pending[0]['kind'], 'validation_failed')
            self.assertEqual(pending[0]['ref'], {'request_id': second['id']})
            self.assertEqual(pending[0]['payload'], answers[second['id']])
            self.assertTrue(pending[0]['reason'])
            saved, saved_physics = play.read(root)
            self.assertEqual(residuals.entries(saved), pending)
            play.commit(root, saved, saved_physics)
            self.assertEqual(residuals.failed_entries(root), [])
            reread, _ = play.read(root)
            self.assertEqual(residuals.entries(reread), pending)
