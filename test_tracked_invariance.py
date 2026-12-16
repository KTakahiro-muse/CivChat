"""Small-world checks for the tracked invariance harness."""

import unittest

import tracked_invariance


class TrackedInvarianceTests(unittest.TestCase):
    def test_affect_snapshots(self):
        report = tracked_invariance.check_toggle('affect_snapshots')
        self.assertTrue(report['engaged'], report)
        self.assertTrue(report['equal'], report)

    def test_interaction_metrics(self):
        report = tracked_invariance.check_toggle('interaction_metrics')
        self.assertTrue(report['engaged'], report)
        self.assertTrue(report['equal'], report)

    def test_derivation(self):
        report = tracked_invariance.check_derivation()
        self.assertTrue(report['unchanged'], report)

    def test_contamination(self):
        def setup(w, side):
            if side == 'on':
                first_actor_key = next(iter(w['actors']))
                w['money'][first_actor_key] += 100

        report = tracked_invariance.check_custom(setup)
        self.assertFalse(report['equal'], report)
        self.assertIsNotNone(report['world']['first_diff'], report)

    def test_no_toggle_determinism(self):
        report = tracked_invariance.check_custom(lambda w, side: None)
        self.assertEqual(report['world']['digest_a'], report['world']['digest_b'])
        self.assertTrue(report['events']['equal'], report)


if __name__ == '__main__':
    unittest.main()
