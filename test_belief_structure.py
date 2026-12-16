import unittest

import civil_life


class StubRng:
    def random(self):
        return 0.1

    def choice(self, seq):
        return seq[0]

    def uniform(self, a, b):
        return (a + b) / 2


class StubApi:
    def rng(self, w, key):
        return StubRng()

    def stream_key(self, w, *parts):
        return ':'.join(parts)

    def site_region(self, w, location):
        return location

    def log(self, w, *args, **kwargs):
        pass

    def clamp(self, x):
        return max(0, min(1, x))


class BeliefStructureTests(unittest.TestCase):
    def setUp(self):
        self.api = StubApi()
        self.a = dict(id='A', type='person', life=dict(
            beliefs={}, ties={}, needs=dict(belonging=.4), memory=[]))
        self.b = dict(id='B', type='person', life=dict(
            beliefs={}, ties={}, needs=dict(belonging=.4), memory=[]))
        self.w = dict(period=4, actors={'A': self.a, 'B': self.b},
                      ties={'A:B': dict(trust=1.0, affinity=0),
                            'B:A': dict(trust=1.0, affinity=0)})
        self.beliefs = self.a['life']['beliefs']

    def contact(self, source_confidence):
        self.b['life']['beliefs']['X'] = dict(
            confidence=source_confidence, source='local upbringing', origin='region')
        civil_life.contact(self.w, 'A', 'B', self.api)

    def structured_belief(self):
        return dict(confidence=.5, source='local upbringing', origin='region',
                    since=2, updated=2,
                    history=[dict(period=2, kind='acquired', source='local upbringing')])

    def test_initial_acquisition(self):
        self.a = dict(type='person', preferences={}, name='A', location='region',
                      identity=dict(culture='region'))
        self.w['actors']['A'] = self.a
        self.w['culture'] = {'region': ['X']}
        civil_life.ensure(self.w, 'A', self.api)
        belief = self.a['life']['beliefs']['X']
        self.assertEqual((belief['since'], belief['updated']), (5, 5))
        self.assertEqual(civil_life.belief_history(self.a, 'X'),
                         [dict(period=5, kind='acquired', source='local upbringing')])

    def test_transmission(self):
        self.contact(.9)
        belief = self.beliefs['X']
        self.assertEqual((belief['since'], belief['updated']), (5, 5))
        self.assertEqual(civil_life.belief_history(self.a, 'X'),
                         [dict(period=5, kind='transmitted', source='B')])

    def assert_confidence_update(self, source_confidence, kind):
        self.beliefs['X'] = self.structured_belief()
        self.contact(source_confidence)
        belief = self.beliefs['X']
        self.assertEqual(belief['confidence'],
                         self.api.clamp(.5 + .08 * 1.0 * (source_confidence - .5)))
        self.assertEqual((belief['since'], belief['updated']), (2, 5))
        self.assertEqual(civil_life.belief_history(self.a, 'X')[-1],
                         dict(period=5, kind=kind, source='B'))

    def test_reinforcement(self):
        self.assert_confidence_update(.9, 'reinforced')

    def test_challenge(self):
        self.assert_confidence_update(.1, 'challenged')

    def test_legacy_belief(self):
        self.beliefs['X'] = dict(confidence=.5, source='local upbringing', origin='region')
        self.contact(.9)
        belief = self.beliefs['X']
        self.assertEqual((belief['since'], belief['updated']), (5, 5))
        self.assertEqual(civil_life.belief_history(self.a, 'X'),
                         [dict(period=5, kind='reinforced', source='B')])

    def test_history_cap(self):
        self.beliefs['X'] = self.structured_belief()
        for period in range(5, 15):
            self.w['period'] = period - 1
            self.contact(.9)
        self.assertEqual(civil_life.belief_history(self.a, 'X'),
                         [dict(period=period, kind='reinforced', source='B')
                          for period in range(7, 15)])
        belief = self.beliefs['X']
        self.assertEqual((belief['since'], belief['updated']), (2, 14))
