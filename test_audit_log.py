"""Tests for the external audit log format (unit N2, design 6.1).

The named tests follow the external side of the record invariants of
design 6.5: round trip, compression independence, RNG independence,
old-version expansion, order preservation, dependency preservation
and gate replay. The remaining tests pin the formalization itself:
immutable dictionaries, separated version identifiers, the expanded
events hash and the immutable experiment-conditions document.
"""

import random
import tempfile
import unittest
from pathlib import Path

import audit_log
import gate_log


EVENTS = [
    {'id': 1, 'period': 4, 'kind': 'payment', 'payer': 'BACKGROUND',
     'payee': 'N0001', 'cents': 1200, 'reason': 'wage'},
    {'id': 2, 'period': 4, 'kind': 'activity', 'actor': 'N0001',
     'activity': 'production', 'hours': 6, 'successes': 3},
    {'id': 3, 'period': 4, 'kind': 'institution_join',
     'actor': 'N0002', 'institution': 'ordinary:7'},
    {'id': 4, 'period': 5, 'kind': 'exchange', 'actor': 'N0001',
     'peer': 'N0002', 'accepted': True, 'relation': 'acquaintance'},
    {'id': 5, 'period': 5, 'kind': 'institution_revision',
     'institution': 'ordinary:7', 'version': 'world-rev-3',
     'note': '世界内の版は監査ログでは不透明'},
]

DICTIONARY = (
    '{"id":,"period":,"kind":"payment","payer":"BACKGROUND","payee":"N0000",'
    '"cents":,"reason":,"actor":"N0000","peer":"N0000","activity":"production",'
    '"kind":"activity","kind":"exchange","kind":"institution_join",'
    '"institution":"ordinary:","kind":"institution_revision","version":'
).encode('utf-8')


def make_registry():
    registry = audit_log.DictionaryRegistry()
    return registry, registry.register(DICTIONARY)


class DictionaryRegistryTests(unittest.TestCase):
    def test_register_is_idempotent_and_immutable(self):
        registry, ident = make_registry()
        self.assertEqual(registry.register(DICTIONARY), ident)
        self.assertEqual(len(registry), 1)
        revised = registry.register(DICTIONARY + b'"kind":"sale",')
        self.assertNotEqual(revised, ident)
        self.assertEqual(len(registry), 2)
        # The old entry still resolves to the old bytes.
        self.assertEqual(registry.resolve(ident), DICTIONARY)

    def test_document_round_trip_and_tamper(self):
        registry, ident = make_registry()
        registry.register(b'extra', base=ident)
        clone = audit_log.DictionaryRegistry.from_document(registry.document())
        self.assertEqual(clone.registry_hash(), registry.registry_hash())
        self.assertEqual(clone.resolve(ident), DICTIONARY)
        document = registry.document()
        entry = next(iter(document['dictionaries'].values()))
        entry['content_b64'] = entry['content_b64'][:-4] + 'AAAA'
        with self.assertRaises(ValueError):
            audit_log.DictionaryRegistry.from_document(document)

    def test_unknown_base_and_missing_entry(self):
        registry = audit_log.DictionaryRegistry()
        with self.assertRaises(ValueError):
            registry.register(b'x', base='nope')
        with self.assertRaises(ValueError):
            registry.resolve('nope')


class RoundTripTests(unittest.TestCase):
    """Design 6.5: round trip (往復変換)."""

    def test_round_trip_all_methods(self):
        registry, ident = make_registry()
        for method in audit_log.METHODS:
            record = audit_log.compress_events(
                EVENTS, registry, ident, executor_version='exec-1',
                method=method)
            self.assertEqual(audit_log.expand_events(record, registry),
                             EVENTS)

    def test_round_trip_empty(self):
        record = audit_log.compress_events(
            [], executor_version='exec-1', method='generic')
        self.assertEqual(audit_log.expand_events(record), [])

    def test_expanded_hash_matches_record(self):
        registry, ident = make_registry()
        record = audit_log.compress_events(
            EVENTS, registry, ident, executor_version='exec-1')
        self.assertEqual(record['expanded_events_hash'],
                         audit_log.expanded_events_hash(EVENTS))
        self.assertEqual(record['event_count'], len(EVENTS))


class CompressionIndependenceTests(unittest.TestCase):
    """Design 6.5: compression independence (圧縮独立性) and RNG
    independence (乱数独立性). The choice of compression method --
    or of packing the same events into different records -- changes
    nothing about the expanded sequence, and neither compression nor
    expansion consumes randomness."""

    def test_methods_expand_identically(self):
        registry, ident = make_registry()
        expanded = []
        for method in audit_log.METHODS:
            record = audit_log.compress_events(
                EVENTS, registry, ident, executor_version='exec-1',
                method=method)
            expanded.append(audit_log.expand_events(record, registry))
        self.assertEqual(expanded[0], expanded[1])
        self.assertEqual(expanded[1], expanded[2])
        self.assertEqual(
            audit_log.digest(expanded[0]), audit_log.digest(EVENTS))

    def test_packing_does_not_change_events_or_ids(self):
        registry, ident = make_registry()
        whole = audit_log.compress_events(
            EVENTS, registry, ident, executor_version='exec-1')
        halves = [audit_log.compress_events(part, registry, ident,
                                            executor_version='exec-1')
                  for part in (EVENTS[:2], EVENTS[2:])]
        rebuilt = [event for record in halves
                   for event in audit_log.expand_events(record, registry)]
        self.assertEqual(rebuilt, audit_log.expand_events(whole, registry))
        self.assertEqual([e['id'] for e in rebuilt], [1, 2, 3, 4, 5])

    def test_rng_independence(self):
        registry, ident = make_registry()
        state = random.getstate()
        record = audit_log.compress_events(
            EVENTS, registry, ident, executor_version='exec-1',
            method='dictionary')
        audit_log.expand_events(record, registry)
        self.assertEqual(random.getstate(), state)
        dedicated = random.Random(40001)
        before = dedicated.getstate()
        audit_log.expand_events(record, registry)
        self.assertEqual(dedicated.getstate(), before)


class OldVersionTests(unittest.TestCase):
    """Design 6.5: old-version expansion (旧版解凍). After a
    dictionary is revised, records written under the old dictionary
    still expand, because the old definition stays in the registry
    and the record names it by identifier."""

    def test_old_dictionary_record_still_expands(self):
        registry, old = make_registry()
        record = audit_log.compress_events(
            EVENTS, registry, old, executor_version='exec-1',
            method='dictionary')
        new = registry.register(DICTIONARY + b'"kind":"sale","mode":')
        new_events = [dict(e, kind='sale') if e['kind'] == 'exchange' else e
                      for e in EVENTS]
        new_record = audit_log.compress_events(
            new_events, registry, new, executor_version='exec-2',
            method='dictionary')
        self.assertEqual(audit_log.expand_events(record, registry), EVENTS)
        self.assertEqual(audit_log.expand_events(new_record, registry),
                         new_events)
        self.assertEqual(record['dictionary'], old)
        self.assertEqual(new_record['dictionary'], new)


class OrderPreservationTests(unittest.TestCase):
    """Design 6.5: order preservation (順序保存). Expansion returns
    the recorded sequence as recorded; the compressor neither sorts
    nor renumbers."""

    def test_recorded_order_is_preserved(self):
        shuffled = [EVENTS[3], EVENTS[0], EVENTS[4], EVENTS[1], EVENTS[2]]
        registry, ident = make_registry()
        record = audit_log.compress_events(
            shuffled, registry, ident, executor_version='exec-1')
        expanded = audit_log.expand_events(record, registry)
        self.assertEqual(expanded, shuffled)
        self.assertEqual([e['id'] for e in expanded], [4, 1, 5, 2, 3])


class DependencyPreservationTests(unittest.TestCase):
    """Design 6.5: dependency preservation (依存関係保存). A
    dictionary built on other dictionaries resolves through the
    whole chain at expansion time."""

    def test_layered_dictionary_round_trip(self):
        registry = audit_log.DictionaryRegistry()
        base = registry.register(b'{"id":,"period":,"kind":"payment",')
        middle = registry.register(b'"payer":"BACKGROUND",', base=base)
        top = registry.register(b'"payee":"N0000","cents":', base=middle)
        self.assertEqual(
            registry.resolve(top),
            b'{"id":,"period":,"kind":"payment",'
            b'"payer":"BACKGROUND","payee":"N0000","cents":')
        record = audit_log.compress_events(
            EVENTS, registry, top, executor_version='exec-1',
            method='dictionary')
        self.assertEqual(audit_log.expand_events(record, registry), EVENTS)

    def test_missing_base_breaks_resolution(self):
        registry = audit_log.DictionaryRegistry()
        base = registry.register(b'base')
        top = registry.register(b'top', base=base)
        document = registry.document()
        del document['dictionaries'][base]
        with self.assertRaises(ValueError):
            audit_log.DictionaryRegistry.from_document(document)
        with self.assertRaises(ValueError):
            registry.resolve(top + 'x')


class GateReplayTests(unittest.TestCase):
    """Design 6.5: gate replay (関門再生). A gate decision sequence
    carried through the audit log expands to the identical sequence,
    and the replay cursor consumes it under the same contexts, in
    the same order, as the original."""

    def test_gate_sequence_replays_from_audit_log(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            gate_log.append(root, 'plan', 0, {},
                            {'start': 0, 'target': 8,
                             'segments': [{'end': 8, 'phase': 'keep'}]})
            gate_log.append(root, 'batch_propose', 4,
                            {'requests': ['4:a', '4:b']},
                            {'candidates': {'4:a': []}})
            gate_log.append(root, 'batch_answer', 4,
                            {'requests': ['4:a', '4:b'], 'current': '4:a'},
                            {'4:a': {'adopt': 'x'}, '4:b': {'defer': '理由'}})
            gate_log.append(root, 'review', 8, {}, {'period': 8, 'ok': True})
            original = gate_log.load(root)
            registry, ident = make_registry()
            record = audit_log.compress_events(
                original, registry, ident, executor_version='exec-1')
            expanded = audit_log.expand_events(record, registry)
            self.assertEqual(expanded, original)
            decisions = [e for e in expanded if e['gate'] != 'plan']
            cursor = gate_log.Cursor(decisions)
            entry = cursor.take('batch_propose', 4,
                                {'requests': ['4:a', '4:b']})
            self.assertEqual(entry['payload'], {'candidates': {'4:a': []}})
            entry = cursor.take('batch_answer', 4,
                                {'requests': ['4:a', '4:b'],
                                 'current': '4:a'})
            self.assertEqual(entry['payload']['4:b'], {'defer': '理由'})
            entry = cursor.take('review', 8, {})
            self.assertEqual(entry['payload']['period'], 8)
            self.assertTrue(cursor.exhausted())


class TamperTests(unittest.TestCase):
    def test_payload_tamper_is_detected(self):
        registry, ident = make_registry()
        record = audit_log.compress_events(
            EVENTS, registry, ident, executor_version='exec-1')
        forged = dict(record)
        payload = record['payload']
        forged['payload'] = ('A' if payload[0] != 'A' else 'B') + payload[1:]
        with self.assertRaises(ValueError):
            audit_log.expand_events(forged, registry)

    def test_wrong_dictionary_is_detected(self):
        registry, ident = make_registry()
        record = audit_log.compress_events(
            EVENTS, registry, ident, executor_version='exec-1',
            method='dictionary')
        other = registry.register(b'{"unrelated":true}')
        forged = dict(record, dictionary=other)
        with self.assertRaises(ValueError):
            audit_log.expand_events(forged, registry)

    def test_unknown_format_and_method(self):
        registry, ident = make_registry()
        record = audit_log.compress_events(
            EVENTS, registry, ident, executor_version='exec-1')
        with self.assertRaises(ValueError):
            audit_log.expand_events(dict(record, format=99), registry)
        with self.assertRaises(ValueError):
            audit_log.expand_events(dict(record, method='zip'), registry)


class VersionSeparationTests(unittest.TestCase):
    """Design 6.1: the header carries execution-base versions only;
    world-internal versions inside events are opaque payload."""

    def test_header_fields_are_execution_base_only(self):
        registry, ident = make_registry()
        record = audit_log.compress_events(
            EVENTS, registry, ident, executor_version='exec-1',
            method='dictionary')
        self.assertEqual(set(record), {
            'format', 'method', 'dictionary', 'executor', 'event_count',
            'expanded_events_hash', 'payload'})
        self.assertEqual(record['format'], audit_log.FORMAT_VERSION)
        self.assertEqual(record['executor'], 'exec-1')
        self.assertEqual(record['dictionary'], ident)

    def test_world_versions_pass_through_opaque(self):
        registry, ident = make_registry()
        record = audit_log.compress_events(
            EVENTS, registry, ident, executor_version='exec-1')
        expanded = audit_log.expand_events(record, registry)
        revision = next(e for e in expanded
                        if e['kind'] == 'institution_revision')
        self.assertEqual(revision['version'], 'world-rev-3')


class ConditionsTests(unittest.TestCase):
    """Design 6.1 / 6.6: the experiment conditions as an immutable,
    hash-sealed document, interventions included by hash."""

    def make_document(self):
        return audit_log.conditions_document(
            initial_state_hash='a' * 64,
            executor_version='exec-1',
            vocabulary_operations='ops-3', vocabulary_catalog='cat-2',
            generator_version='gen-5', exploration_budget={'calls': 300},
            background={'level': 'B0', 'demand_rule': 'd1',
                        'supply_rule': 's1', 'acceptance_rule': 'a1'},
            rng_seed=40001, rng_stream_hash='b' * 64,
            interventions=[
                audit_log.intervention('gate_answer',
                                       {'4:a': {'adopt': 'x'}}),
                audit_log.intervention('mechanism_flags',
                                       {'history_records': True}),
            ],
            event_schema_version='schema-1', dictionary_hash='c' * 64,
            classifier_version='clf-1')

    def test_intervention_records_detail_by_hash(self):
        entry = audit_log.intervention('gate_answer', {'4:a': {'adopt': 'x'}})
        self.assertEqual(entry['kind'], 'gate_answer')
        self.assertEqual(entry['detail_hash'],
                         audit_log.digest({'4:a': {'adopt': 'x'}}))
        self.assertNotIn('detail', entry)

    def test_seal_write_load_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sealed = audit_log.seal_conditions(self.make_document())
            audit_log.write_conditions(root, sealed)
            loaded = audit_log.load_conditions(root)
            self.assertEqual(loaded, sealed)
            self.assertEqual(loaded['interventions'][0]['kind'],
                             'gate_answer')
            self.assertEqual(loaded['observation']['dictionary_hash'],
                             'c' * 64)

    def test_conditions_are_immutable_on_disk(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sealed = audit_log.seal_conditions(self.make_document())
            audit_log.write_conditions(root, sealed)
            with self.assertRaises(FileExistsError):
                audit_log.write_conditions(root, sealed)
            target = root / audit_log.CONDITIONS_NAME
            target.write_text(target.read_text(encoding='utf-8').replace(
                'exec-1', 'exec-9'), encoding='utf-8')
            with self.assertRaises(ValueError):
                audit_log.load_conditions(root)

    def test_seal_is_key_order_independent(self):
        document = self.make_document()
        reordered = {key: document[key] for key in reversed(document)}
        self.assertEqual(audit_log.seal_conditions(document),
                         audit_log.seal_conditions(reordered))
        forged = audit_log.seal_conditions(document)
        forged['rng'] = {'seed': 1, 'stream_hash': 'b' * 64}
        self.assertFalse(audit_log.verify_conditions(forged))


class CompressionReportTests(unittest.TestCase):
    def test_report_covers_all_methods(self):
        registry, ident = make_registry()
        report = audit_log.compression_report(EVENTS * 40, registry, ident)
        self.assertEqual(report['events'], len(EVENTS) * 40)
        self.assertLess(report['dictionary'], report['expanded_bytes'])
        self.assertLess(report['generic'], report['expanded_bytes'])
        self.assertEqual(report['store'], report['expanded_bytes'])
        self.assertEqual(report['expanded_events_hash'],
                         audit_log.expanded_events_hash(EVENTS * 40))


if __name__ == '__main__':
    unittest.main()
