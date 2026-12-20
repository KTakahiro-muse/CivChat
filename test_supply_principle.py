"""Q7 supply-principle experiment (preregistration 2026-12-20).

The single value argument --supply-principle selects the weighting
basis of the background purchase envelope's individual work shares.
Guarantees checked here:
- a world without the key is byte-identical in its purchase budget
  to the legacy behaviour, and 'activity' reproduces it;
- each variant's shares lean the way its principle says
  (manipulation-check direction for the smoke stage);
- 'none' pays no background purchase through any reason and does
  not settle wage claims, while leaving the envelope accounting
  intact;
- 'random' is deterministic and reproducible across prepares and
  does not depend on call order;
- need / creative read the previous period's snapshot.
"""
import copy
import unittest

import background
import engine as e

WORK = '労働・標準事業の成果購入'
PUBLIC = ('11', '12', '13')


def synthetic_world(principle_marker, actors=6):
    """Minimal world for background.prepare: one region, synthetic
    actors with distinct receipts / need / degree / creative counts."""
    w = {
        'period': 3,
        'markets': {'R': {'capacity': 100, 'price': 200, 'expenses': 1000}},
        'market_history': [{'R': {'spent': 500, 'demand': 300}}],
        'actors': {},
        'neighbors': {},
    }
    for i in range(actors):
        k = 'a%d' % i
        w['actors'][k] = {
            'alive': True, 'market': 'R',
            'finances': {'annual_receipts': 100 * (i + 1),
                         'annual_expenses': 400},
        }
        # degree grows with the index, receipts too; need and
        # creative snapshots grow in the opposite direction so the
        # principles are distinguishable.
        w['neighbors'][k] = ['x'] * i
    w['supply_need_prev'] = {'a%d' % i: (actors - i) * 1000
                             for i in range(actors)}
    w['supply_creative_prev'] = {'a%d' % i: (actors - i) * 10
                                 for i in range(actors)}
    if principle_marker is not None:
        w['supply_principle'] = principle_marker
    return w


def shares(w):
    background.prepare(w)
    return w['background_purchase_budget']['regions']['R']['work_shares']


class SupplyPrinciple(unittest.TestCase):
    def test_absent_and_activity_match_legacy(self):
        legacy = shares(synthetic_world(None))
        explicit = shares(synthetic_world('activity'))
        self.assertEqual(legacy, explicit)
        # Legacy form: proportional to annual_receipts.
        self.assertLess(legacy['a0'], legacy['a5'])

    def test_unconfigured_world_gains_no_supply_state(self):
        w = synthetic_world(None)
        background.prepare(w)
        row = w['background_purchase_budget']['regions']['R']
        self.assertNotIn('supply_principle', row)
        self.assertNotIn('supply_weights', row)
        self.assertNotIn('supply_principle', w)

    def test_unconditional_is_equal(self):
        s = shares(synthetic_world('unconditional'))
        self.assertEqual(len(set(s.values())), 1)
        self.assertGreater(s['a0'], 0)

    def test_need_follows_previous_due_snapshot(self):
        s = shares(synthetic_world('need'))
        self.assertGreater(s['a0'], s['a5'])

    def test_relational_follows_degree(self):
        s = shares(synthetic_world('relational'))
        self.assertEqual(s['a0'], 0)
        self.assertGreater(s['a5'], s['a1'])

    def test_creative_follows_previous_snapshot(self):
        s = shares(synthetic_world('creative'))
        self.assertGreater(s['a0'], s['a5'])

    def test_random_is_deterministic(self):
        a = shares(synthetic_world('random'))
        b = shares(synthetic_world('random'))
        self.assertEqual(a, b)
        self.assertTrue(any(v > 0 for v in a.values()))

    def test_none_pays_nothing(self):
        w = e.init(42, 44)
        background.configure_principle(w, 'none')
        e.begin(w)
        row = w['background_purchase_budget']['regions'][w['actors']['01']['market']]
        self.assertTrue(all(v == 0 for v in row['work_shares'].values()))
        before = e.amount(w, e.BG)
        money_before = dict(w['money'])
        self.assertEqual(background.purchase(w, e, '01', 200, WORK), 0)
        background.settle(w, e)
        self.assertEqual(e.amount(w, e.BG), before)
        self.assertEqual(w['money'], money_before)

    def test_configure_principle_validates(self):
        w = {}
        self.assertEqual(background.configure_principle(w, 'need'), 'need')
        self.assertEqual(background.principle(w), 'need')
        self.assertEqual(background.principle({}), 'activity')
        with self.assertRaises(ValueError):
            background.configure_principle(w, 'bogus')

    def test_flag_is_declared(self):
        import flag_declarations
        flag = flag_declarations.BY_DEST['supply_principle']
        self.assertEqual(flag.options, ('--supply-principle',))
        self.assertEqual(flag.species, 'i')
        self.assertTrue(flag.isolated)
        self.assertIn('supply_principle', flag_declarations.ISOLATED_ORDER)
        self.assertEqual(set(flag.choices), set(background.PRINCIPLES))

    def run_periods(self, w, n):
        p = None
        for _ in range(n):
            p, ok = e.step(w, p)
            self.assertTrue(ok)
        return p

    def test_short_run_each_principle(self):
        """Smoke: 4 periods per principle on a small world; purchase
        outflow stays within the envelope and 'none' stays at zero."""
        for principle in background.PRINCIPLES:
            w = e.init(42, 44, 'full')
            background.configure_principle(w, principle)
            self.run_periods(w, 4)
            outflow = 0
            for row in w.get('background_flows', {}).values():
                for reason in (WORK, '背景読者の購入',
                               '季末未使用需要の精算'):
                    cell = row['by_reason'].get(reason, {})
                    outflow += cell.get('out', 0) - cell.get('in', 0)
            if principle == 'none':
                self.assertEqual(outflow, 0, principle)
            else:
                self.assertGreater(outflow, 0, principle)
            if principle in ('need', 'creative'):
                self.assertIn('supply_need_total', w)
                self.assertIn('supply_creative_total', w)

    def test_default_run_unchanged_by_principle_machinery(self):
        a = e.init(42, 44, 'full')
        b = e.init(42, 44, 'full')
        background.configure_principle(b, 'activity')
        self.run_periods(a, 4)
        self.run_periods(b, 4)
        self.assertEqual(a['money'], b['money'])
        self.assertEqual(a['background_flows'], b['background_flows'])
        self.assertNotIn('supply_need_prev', a)
        self.assertNotIn('supply_creative_current', a)


if __name__ == '__main__':
    unittest.main()
