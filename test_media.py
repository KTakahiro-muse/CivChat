"""N5 (media instrument) tests.

Acceptance (plan section 1.7, unit N5): a forced harness runs
designate -> use -> repeal; the design section 7.3 tests pass --
no-medium (settlement falls back, nothing is required), multiple
media (different institutions use different objects at once),
currency disappearance (after repeal the object no longer settles
and the world continues). Free-run adoption is observation only.
"""
import unittest

import engine as e
import governance as gov
import institutions as inst
import media
import stances
import structural_evolution as se


class FixedRng:
    def __init__(self, value):
        self.value = value

    def random(self):
        return self.value


class FixedApi:
    def __init__(self, value=0.0):
        self.value = value

    def live(self, actor):
        return True

    def amount(self, w, k):
        return 10 ** 9

    def rng(self, w, key):
        return FixedRng(self.value)

    def log(self, *args, **kwargs):
        pass


def make_world():
    w = e.init(42, 44)
    w['social_dynamics_version'] = 1
    se.configure(w)
    stances.configure(w, True)
    media.configure(w, True)
    e.begin(w)
    inst.found(w, '01', 'a', dict(op='organize', kind='mutual_aid',
                                  dues_cents=10), e.log)
    g = w['institutions']['a']
    g['members'] = ['01', '02', '03', '04']
    g['history'] = [dict(period=1, contributors=4, transfers=0,
                         distributed=0, balance=0)]
    w['period'] = 50
    return w, g


def adopt_medium(w, g, api, oid, functions=('settle',), proposer='01'):
    value = dict(action='adopt', type='medium',
                 content={'designations': [
                     {'object': oid, 'functions': list(functions)}]})
    assert gov.propose(w, api, proposer, 'a' if g is w['institutions']['a']
                       else 'b', 'stance', value, 'ordinary:test')
    w['period'] += 1
    gov.vote(w, api, 'a' if g is w['institutions']['a'] else 'b', g)
    assert g['motions'][-1]['status'] == 'passed'


class DesignateUseRepeal(unittest.TestCase):
    def test_cycle(self):
        w, g = make_world()
        api = FixedApi()
        adopt_medium(w, g, api, 'fuel-token')
        self.assertEqual(media.current_medium(w, g, 'settle'),
                         'fuel-token')
        self.assertIsNone(media.current_medium(w, g, 'unit'))
        w['actors']['01']['inventory'] = {'fuel-token': 3}
        account = g['account']
        self.assertTrue(media.settle(w, api, '01', account, g, 2))
        self.assertEqual(w['actors']['01']['inventory']['fuel-token'], 1)
        self.assertEqual(g['medium_stock']['fuel-token'], 2)
        # Insufficient stock settles nothing.
        self.assertFalse(media.settle(w, api, '01', account, g, 5))
        # Repeal: the object no longer settles (currency
        # disappearance), and the world continues on the cash path.
        assert gov.propose(w, api, '02', 'a', 'stance',
                           dict(action='repeal', type='medium'),
                           'ordinary:test')
        w['period'] += 1
        gov.vote(w, api, 'a', g)
        self.assertIsNone(media.current_medium(w, g, 'settle'))
        self.assertFalse(media.settle(w, api, '01', account, g, 1))
        self.assertEqual(w['actors']['01']['inventory']['fuel-token'], 1)

    def test_negative_and_zero_units_settle_nothing(self):
        # Review finding 138: a negative quantity used to pass the
        # stock check and run the transfer in reverse (the payer
        # gained stock, the recipient lost it, possibly below zero).
        w, g = make_world()
        api = FixedApi()
        adopt_medium(w, g, api, 'fuel-token')
        account = g['account']
        w['actors']['01']['inventory'] = {'fuel-token': 3}
        g['medium_stock'] = {'fuel-token': 2}
        for bad in (-1, -5, 0):
            self.assertFalse(media.settle(w, api, '01', account, g, bad))
            self.assertFalse(media.settle(w, api, account, '01', g, bad))
        self.assertEqual(w['actors']['01']['inventory']['fuel-token'], 3)
        self.assertEqual(g['medium_stock']['fuel-token'], 2)
        # A normal positive settlement still works afterwards.
        self.assertTrue(media.settle(w, api, '01', account, g, 2))
        self.assertEqual(g['medium_stock']['fuel-token'], 4)

    def test_missing_recipient_leaves_payer_stock_untouched(self):
        # Finding 139: the payer's stock was deducted before the
        # recipient was resolved, so a missing recipient raised
        # with the deduction already made and never restored.
        w, g = make_world()
        api = FixedApi()
        adopt_medium(w, g, api, 'fuel-token')
        account = g['account']
        w['actors']['01']['inventory'] = {'fuel-token': 3}
        g['medium_stock'] = {'fuel-token': 2}
        self.assertFalse(media.settle(w, api, account, 'missing', g, 2))
        self.assertEqual(g['medium_stock']['fuel-token'], 2)
        self.assertFalse(media.settle(w, api, '01', 'missing', g, 2))
        self.assertEqual(w['actors']['01']['inventory']['fuel-token'], 3)
        self.assertFalse(media.settle(w, api, 'missing', account, g, 1))
        self.assertEqual(g['medium_stock']['fuel-token'], 2)
        # A normal settlement still works afterwards.
        self.assertTrue(media.settle(w, api, account, '01', g, 2))
        self.assertEqual(w['actors']['01']['inventory']['fuel-token'], 5)

    def test_no_medium_settles_nothing_and_needs_nothing(self):
        w, g = make_world()
        api = FixedApi()
        w['actors']['01']['inventory'] = {'fuel-token': 3}
        self.assertFalse(media.settle(w, api, '01', g['account'], g, 1))
        self.assertEqual(w['actors']['01']['inventory']['fuel-token'], 3)

    def test_multiple_media_coexist(self):
        w, g = make_world()
        api = FixedApi()
        inst.found(w, '02', 'b', dict(op='organize', kind='mutual_aid',
                                      dues_cents=10), e.log)
        h = w['institutions']['b']
        h['members'] = ['01', '02']
        h['history'] = [dict(period=1, contributors=2, transfers=0,
                             distributed=0, balance=0)]
        adopt_medium(w, g, api, 'fuel-token')
        value = dict(action='adopt', type='medium',
                     content={'designations': [
                         {'object': 'labor-note',
                          'functions': ['settle', 'unit']}]})
        assert gov.propose(w, api, '02', 'b', 'stance', value,
                           'ordinary:test')
        w['period'] += 1
        gov.vote(w, api, 'b', h)
        self.assertEqual(media.current_medium(w, g, 'settle'),
                         'fuel-token')
        self.assertEqual(media.current_medium(w, h, 'settle'),
                         'labor-note')
        self.assertEqual(media.current_medium(w, h, 'unit'),
                         'labor-note')
        w['actors']['02']['inventory'] = {'labor-note': 1}
        self.assertTrue(media.settle(w, api, '02', h['account'], h, 1))
        self.assertEqual(h['medium_stock']['labor-note'], 1)

    def test_invalid_designations_rejected(self):
        w, g = make_world()
        api = FixedApi()
        for bad in ({'designations': []},
                    {'designations': [{'object': 'x',
                                       'functions': ['hoard']}]},
                    {'designations': [{'object': '',
                                       'functions': ['settle']}]},
                    {'designations': [{'functions': ['settle']}]}):
            self.assertFalse(gov.propose(
                w, api, '01', 'a', 'stance',
                dict(action='adopt', type='medium', content=bad),
                'ordinary'), bad)


class AcceptanceLearning(unittest.TestCase):
    def test_probability_moves_with_experience(self):
        w, _g = make_world()
        self.assertEqual(media.acceptance_probability(w, '01', 'shell'),
                         0.5)
        for _ in range(3):
            media.observe_acceptance(w, '01', 'shell', True)
        self.assertAlmostEqual(
            media.acceptance_probability(w, '01', 'shell'), 4 / 5)
        media.observe_acceptance(w, '01', 'shell', False)
        self.assertAlmostEqual(
            media.acceptance_probability(w, '01', 'shell'), 4 / 6)

    def test_flag_off_records_nothing(self):
        w, _g = make_world()
        media.configure(w, False)
        self.assertFalse(media.observe_acceptance(w, '01', 'shell', True))
        self.assertNotIn('media_acceptance', w)


if __name__ == '__main__':
    unittest.main()
