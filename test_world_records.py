"""Tests for the N8 in-world records (world_records).

The invariants under test are the world-internal half of design
section 6.5: internal forgetting, external audit, obligation
independence, institutional extinction, record-cost independence --
plus the section 6.3 requirement that dictionary cost is charged
proportionally to description length.
"""
import unittest
from copy import deepcopy

import econ_records
import event_codec
import history_base
import world_records as wr


def make_world():
    w = {'period': 3, 'econ_obligations': {}, 'institutions': {}}
    history_base.configure(w, True)
    econ_records.configure(w, True)
    wr.configure(w, True)
    row = {'id': 'C1', 'kind': 'cash_loan', 'lender': 'L', 'borrower': 'B',
           'amount': 500, 'due': 9}
    event = {'id': 1, 'period': 3}
    econ_records.record_issue(w, row, event)
    return w


def compressed_world(mode=None):
    w = make_world()
    if mode is not None:
        wr.set_record_mode(w, 'inst', mode)
    entry = wr.register_entry(w, 'inst', 'loan of cash, due in six seasons')
    wr.compress_obligation(w, 'C1', 'inst', entry)
    return w, entry


class FlagTest(unittest.TestCase):
    def test_off_by_default_and_apply_noop(self):
        w = {'period': 0}
        self.assertFalse(wr.enabled(w))
        self.assertEqual(wr.apply(w), [])
        with self.assertRaises(ValueError):
            wr.register_entry(w, 'inst', 'text')


class DictionaryCostTest(unittest.TestCase):
    def test_cost_is_proportional_to_description_length(self):
        w = make_world()
        short = wr.register_entry(w, 'inst', 'abcde')
        self.assertEqual(wr.dictionary_cost(w, 'inst'), 5)
        wr.register_entry(w, 'inst', 'abcdeabcde')
        self.assertEqual(wr.dictionary_cost(w, 'inst'), 15)
        wr.lose_entry(w, 'inst', short)
        self.assertEqual(wr.dictionary_cost(w, 'inst'), 10)

    def test_cost_does_not_depend_on_external_encoding(self):
        # Section 6.5, record-cost independence: the same description
        # costs the same however the external codec encodes it.
        text = 'obligation terms repeated ' * 10
        encoded = event_codec.encode(text)
        w = make_world()
        wr.register_entry(w, 'inst', text)
        self.assertEqual(wr.dictionary_cost(w, 'inst'), len(text))
        self.assertEqual(event_codec.decode(encoded)
                         if not isinstance(encoded, str) else encoded,
                         text)


class CompressionTest(unittest.TestCase):
    def test_round_trip_and_direct_read(self):
        w, _entry = compressed_world()
        state, record = wr.read_in_world(w, 'C1')
        self.assertEqual(state, 'decoded')
        self.assertEqual(record['creditor'], 'L')
        self.assertEqual(record['subject']['cents'], 500)
        plain = make_world()
        state, record = wr.read_in_world(plain, 'C1')
        self.assertEqual(state, 'direct')

    def test_internal_forgetting_and_external_audit(self):
        # Section 6.5: after the dictionary entry is lost, the world
        # can no longer read the obligation (internal forgetting),
        # while the external record stays fully restorable (external
        # audit) and unchanged (obligation independence).
        w, entry = compressed_world()
        before = deepcopy(w['econ_obligations']['C1'])
        wr.lose_entry(w, 'inst', entry)
        # The view froze at the loss itself; the sweep has nothing
        # left to settle and the external record is untouched.
        self.assertEqual(wr.apply(w), [])
        state, record = wr.read_in_world(w, 'C1')
        self.assertEqual(state, 'residual')
        self.assertIsNone(record)
        self.assertEqual(w['econ_obligations']['C1'], before)
        econ_records.validate_obligation(w['econ_obligations']['C1'])

    def test_archive_loss_takes_the_dictionary(self):
        w, _entry = compressed_world()
        w['institution_archives'] = {
            'inst': {'version': 1, 'institution': 'inst', 'lost': True,
                     'history': [], 'motions': []}}
        self.assertEqual(wr.apply(w), ['C1'])
        self.assertEqual(wr.dictionary_cost(w, 'inst'), 0)
        state, _record = wr.read_in_world(w, 'C1')
        self.assertEqual(state, 'residual')

    def test_constitutive_record_extinguishes(self):
        # Section 6.4/6.5: an institution whose record is constitutive
        # can treat record loss as extinguishing the obligation; the
        # substrate expresses it as an appended state row.
        w, entry = compressed_world(mode='constitutive')
        wr.lose_entry(w, 'inst', entry)
        self.assertEqual(wr.apply(w), ['C1'])
        state, record = wr.read_in_world(w, 'C1')
        self.assertEqual(state, 'extinguished')
        self.assertIsNone(record)
        states = w['econ_obligations']['C1']['states']
        self.assertEqual(states[-1]['state'], 'extinguished')
        econ_records.validate_obligation(w['econ_obligations']['C1'])
        # Idempotent: a second sweep appends nothing.
        self.assertEqual(wr.apply(w), [])
        self.assertEqual(len(w['econ_obligations']['C1']['states']),
                         len(states))

    def test_compress_requires_known_entry_and_obligation(self):
        w = make_world()
        with self.assertRaises(ValueError):
            wr.compress_obligation(w, 'C1', 'inst', 'inst:D9')
        entry = wr.register_entry(w, 'inst', 'terms')
        with self.assertRaises(ValueError):
            wr.compress_obligation(w, 'ZZ', 'inst', entry)


if __name__ == '__main__':
    unittest.main()
