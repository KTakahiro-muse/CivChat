"""T4: background strength parameter (plan section 1.9).

Strength is a world-level experiment parameter, w['background_strength'].
Absent / 1.0 must reproduce legacy behaviour exactly; 0 is the closed-economy
baseline where no background purchase (including the pre-market compatibility
fallback and the season-end wage settlement) is ever paid.
"""
import copy
import unittest

import background
import engine as e

WORK = '労働・標準事業の成果購入'
ELECTIVE = '背景読者の購入'
SETTLE = '季末未使用需要の精算'
PURCHASE_REASONS = (WORK, ELECTIVE, SETTLE)


def synthetic_world(strength_marker):
    """Minimal world for background.prepare: one region, no actors."""
    w = {
        'period': 0,
        'markets': {'R': {'capacity': 100, 'price': 200, 'expenses': 1000}},
        'market_history': [{'R': {'spent': 500, 'demand': 300}}],
        'actors': {},
    }
    if strength_marker is not None:
        w['background_strength'] = strength_marker
    return w


# Legacy cap for the synthetic world, recomputed from the pre-T4 formula:
# .5*demand*price + .3*capacity*price + .2*spent = 30000 + 6000 + 100.
LEGACY_CAP = 36100


def begun_world(strength_marker):
    w = e.init(42, 44)
    if strength_marker is not None:
        w['background_strength'] = strength_marker
    e.begin(w)
    return w


class BackgroundStrength(unittest.TestCase):
    def test_prepare_scales_cap_and_zero_closes_it(self):
        for marker, expected in ((None, LEGACY_CAP), (1.0, LEGACY_CAP),
                                 (0.5, LEGACY_CAP // 2), (0.0, 0)):
            w = synthetic_world(marker)
            background.prepare(w)
            row = w['background_purchase_budget']['regions']['R']
            self.assertEqual(row['allocated'], expected, marker)
            self.assertEqual(row['remaining'], expected, marker)
            self.assertEqual(row['discretionary'], expected, marker)

    def test_default_and_explicit_one_match_legacy_world(self):
        a = begun_world(None)
        b = begun_world(1.0)
        self.assertEqual(a['background_purchase_budget'],
                         b['background_purchase_budget'])
        # Legacy spot check (same fixture as test_v57.test_budget).
        for w in (a, b):
            row = w['background_purchase_budget']['regions'][w['actors']['01']['market']]
            row['remaining'] = 123
            self.assertEqual(background.purchase(w, e, '01', 200, 'fixture', unit=10), 120)
            self.assertEqual(row['remaining'], 3)
            self.assertEqual(row['unfunded'], 80)

    def test_strength_zero_blocks_every_reason_and_settle(self):
        w = begun_world(0.0)
        row = w['background_purchase_budget']['regions'][w['actors']['01']['market']]
        self.assertEqual(row['allocated'], 0)
        self.assertEqual(row['remaining'], 0)
        bg_before = e.amount(w, e.BG)
        money_before = dict(w['money'])
        self.assertEqual(background.purchase(w, e, '01', 200, WORK), 0)
        self.assertEqual(background.purchase(w, e, '01', 200, ELECTIVE, unit=10), 0)
        self.assertEqual(background.purchase(w, e, '01', 200, 'fixture', unit=10), 0)
        background.settle(w, e)
        self.assertEqual(e.amount(w, e.BG), bg_before)
        self.assertEqual(w['money'], money_before)

    def test_strength_zero_blocks_midseason_cut_and_fallback(self):
        w = begun_world(None)
        bg_before = e.amount(w, e.BG)
        # Budget was prepared at legacy strength, then the parameter is cut to 0:
        # purchase and settle must still pay nothing.
        w['background_strength'] = 0.0
        self.assertEqual(background.purchase(w, e, '01', 200, WORK), 0)
        background.settle(w, e)
        self.assertEqual(e.amount(w, e.BG), bg_before)
        # Pre-market compatibility fallback: no budget rows at all.
        del w['background_purchase_budget']
        self.assertEqual(background.purchase(w, e, '01', 200, 'fixture'), 0)
        self.assertEqual(e.amount(w, e.BG), bg_before)
        # Control: the same fallback at legacy strength pays in full.
        w2 = begun_world(None)
        del w2['background_purchase_budget']
        self.assertEqual(background.purchase(w2, e, '01', 200, 'fixture'), 200)

    def test_intermediate_strength_scales_fallback(self):
        w = begun_world(0.5)
        del w['background_purchase_budget']
        self.assertEqual(background.purchase(w, e, '01', 200, 'fixture', unit=10), 100)

    def purchase_outflow(self, w):
        """Aggregate the real background_flows ledger (written by
        engine.execute_pay) over the reasons paid through background.purchase
        and background.settle."""
        total = 0
        for row in w.get('background_flows', {}).values():
            for reason in PURCHASE_REASONS:
                total += row['by_reason'].get(reason, {}).get('out', 0)
                total -= row['by_reason'].get(reason, {}).get('in', 0)
        return total

    def run_periods(self, w, n):
        p = None
        for _ in range(n):
            p, ok = e.step(w, p)
            self.assertTrue(ok)
        return p

    def test_strength_zero_run_has_zero_purchase_inflow(self):
        w = e.init(42, 44, 'full')
        w['background_strength'] = 0.0
        self.run_periods(w, 4)
        self.assertEqual(self.purchase_outflow(w), 0)
        # Sanity: the same aggregation over a legacy run sees real purchases,
        # so the zero above is the parameter's effect, not an empty ledger.
        legacy = e.init(42, 44, 'full')
        self.run_periods(legacy, 4)
        self.assertGreater(self.purchase_outflow(legacy), 0)

    def test_default_run_matches_explicit_one_run(self):
        a = e.init(42, 44, 'full')
        b = e.init(42, 44, 'full')
        b['background_strength'] = 1.0
        self.run_periods(a, 4)
        self.run_periods(b, 4)
        self.assertEqual(a['money'], b['money'])
        self.assertEqual(a['background_flows'], b['background_flows'])
        self.assertEqual(a['background_purchase_budget'],
                         b['background_purchase_budget'])
        # The absent-parameter world records no quasi-parameter history for it.
        for row in a.get('quasi_parameter_history', {}).values():
            self.assertNotIn('background_strength', row)
        self.assertTrue(any('background_strength' in row
                            for row in b['quasi_parameter_history'].values()))

    def test_configure_validates_and_records(self):
        w = {}
        self.assertEqual(background.configure(w, 0), 0.0)
        self.assertEqual(w['background_strength'], 0.0)
        self.assertEqual(background.strength(w), 0.0)
        self.assertEqual(background.strength({}), 1.0)
        with self.assertRaises(ValueError):
            background.configure(w, -0.5)


if __name__ == '__main__':
    unittest.main()
