import copy
import unittest

import affect_dynamics as dynamics
import emotion_traits as et
import emotions
import engine as e
import history_base as hb


class M1Tests(unittest.TestCase):
    def test_rows_derived_from_live_constants(self):
        m1 = et.materialize_m1()
        self.assertEqual(set(m1['contexts']),
                         set(emotions.RATES) | set(emotions.PALETTES))
        for kind, row in m1['contexts'].items():
            self.assertEqual(row['base_rate'], emotions.RATES.get(kind))
            if kind in emotions.PALETTES:
                self.assertEqual(row['support'],
                                 list(emotions.PALETTES[kind]))
                self.assertEqual(row['support_source'], 'PALETTES')
            else:
                self.assertIsNone(row['support'])
                self.assertEqual(row['support_source'], 'palette_rules')
        self.assertEqual(m1['vocabulary'], list(emotions.ALL))
        self.assertEqual(m1['groups'],
                         {k: list(v) for k, v in emotions.GROUPS.items()})
        for name in ('GOOD', 'BAD', 'NEUTRAL', 'SOCIAL', 'POS', 'NEG',
                     'MIX'):
            self.assertEqual(m1['named_sets'][name],
                             list(getattr(emotions, name)))
        observe = m1['observe']
        self.assertEqual(observe['context_outlier_below'], .025)
        self.assertEqual(observe['disposition_outlier_below'], .05)
        self.assertEqual(observe['bereaved_base_rate'], 1.0)
        gen = m1['trait_generation']
        self.assertEqual((gen['base_low'], gen['base_span']), (.20, .80))
        self.assertEqual(
            (gen['group_multiplier_low'], gen['group_multiplier_span']),
            (.75, .5))

    def test_resolve_palette_matches_live_palette(self):
        events = [{'kind': kind} for kind in emotions.PALETTES]
        events += [
            {'kind': 'exchange', 'accepted': True},
            {'kind': 'exchange', 'accepted': False},
            {'kind': 'exchange'},
            {'kind': 'activity', 'attempts': 3, 'successes': 0},
            {'kind': 'activity', 'attempts': 3, 'successes': 1,
             'activity': 'rest'},
            {'kind': 'activity', 'attempts': 3, 'successes': 1,
             'activity': 'leisure'},
            {'kind': 'activity', 'attempts': 3, 'successes': 1,
             'activity': 'work'},
            {'kind': 'activity'},
            {'kind': 'sale', 'success': True},
            {'kind': 'sale', 'success': False},
            {'kind': 'mining', 'status': 'observed'},
            {'kind': 'mining', 'status': 'other'},
            {'kind': 'mining_upgrade', 'status': 'observed'},
            {'kind': 'extension_failure'},
            {'kind': 'extension_success'},
            {'kind': 'invention'},
            {'kind': 'life_choice'},
            {'kind': 'culture_transmission'},
            {'kind': 'institution_join'},
            {'kind': 'institution_aid'},
            {'kind': 'payment'},
            {'kind': 'unknown_context'},
        ]
        # Every RATES context with no fields at all.
        events += [{'kind': kind} for kind in emotions.RATES]
        for event in events:
            self.assertEqual(et.resolve_palette(event),
                             emotions.palette(event), event)


class M2Tests(unittest.TestCase):
    def test_vectors_and_dims_derived_from_live_constants(self):
        m2 = et.materialize_m2()
        self.assertEqual(m2['dims'], list(dynamics.DIMS))
        self.assertEqual(m2['vectors'],
                         {k: list(v) for k, v in dynamics.VECTORS.items()})
        ingest = m2['ingest']
        self.assertEqual(ingest['gain_coefficient'], .60)
        self.assertEqual(ingest['decay'], .48)
        self.assertEqual(ingest['vector_cap'], 1.0)

    def _from_table(self, coeffs, cap, v):
        # Naive left-to-right accumulation, matching the bias
        # functions' own expression order (built-in sum() would use
        # compensated summation and differ in the last bit).
        total = 0.0
        for d, c in coeffs.items():
            total = total + c * v[d]
        return dynamics.limit(total, cap)

    def test_domain_tables_match_live_bias_functions(self):
        m2 = et.materialize_m2()
        vectors = [
            {d: 0.0 for d in dynamics.DIMS},
            {d: 1.0 for d in dynamics.DIMS},
            {d: -1.0 for d in dynamics.DIMS},
            dict(zip(dynamics.DIMS,
                     (.3, -.7, .9, .1, -.2, .5, -.4))),
            dict(zip(dynamics.DIMS,
                     (-.9, .8, -.1, .6, .4, -.3, .2))),
        ]
        activity_rows = m2['domains']['activity']
        names = ['social', 'family', 'care', 'aid', 'civic',
                 'negotiation', 'research', 'learn', 'create',
                 'publication', 'training', 'travel', 'trade',
                 'investment', 'rest', 'work', 'other']
        for v in vectors:
            for name in names:
                row = next(r for r in activity_rows
                           if r['activities'] is None
                           or name in r['activities'])
                self.assertEqual(
                    self._from_table(row['coeffs'], row['cap'], v),
                    dynamics.activity_bias(v, name), (name, v))
            for goal in ('security', 'belonging', 'curiosity',
                         'expression', 'rest', 'unknown_goal'):
                row = m2['domains']['goal'].get(
                    goal, m2['domains']['goal']['default'])
                self.assertEqual(
                    self._from_table(row['coeffs'], row['cap'], v),
                    dynamics.goal_bias(v, goal), (goal, v))
            acc = m2['domains']['acceptance']
            self.assertEqual(
                self._from_table(acc['coeffs'], acc['cap'], v),
                dynamics.acceptance_bias(v))
            perf = m2['domains']['performance']
            self.assertEqual(
                self._from_table(perf['coeffs'], perf['cap'], v),
                dynamics.performance_bias(v, 'anything'))


class RecordTests(unittest.TestCase):
    def test_record_off_and_on_idempotent(self):
        w = {}
        self.assertIsNone(et.record(w))
        self.assertNotIn(et.RECORD_KEY, w)
        hb.configure(w, True)
        stored = et.record(w)
        self.assertEqual(stored, et.materialize())
        self.assertIs(et.record(w), stored)  # written once, untouched
        self.assertIn(et.RECORD_KEY, hb.RECORD_KEYS)
        self.assertEqual(et.recorded(w), stored)

    def test_individual_traits_match_emotions_derivations(self):
        base = et.individual_traits(42, '01', e.rng)
        self.assertEqual(base, dict(emotions._base_traits(42, '01',
                                                          e.rng)))
        prefs = {'social': .9, 'learn': .2}
        row = et.individual_traits(42, '01', e.rng, prefs)
        weights = tuple(prefs.get(p, .5) for p in emotions.GROUPS)
        self.assertEqual(
            row, dict(emotions._disposition(42, '01', e.rng, weights)))
        # Pure derivation: no world was involved or changed.
        self.assertEqual(set(row), set(emotions.ALL))


if __name__ == '__main__':
    unittest.main()
