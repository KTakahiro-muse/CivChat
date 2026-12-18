"""T5 (claim binding) tests for publish_norm.

Acceptance (plan section 1.9, unit T5): only a claim bound to an
(activity, direction) pair contributes to the activity bias; an
unbound claim is visibly a record with no effect. With the flag off,
publish_norm is byte-for-byte the pre-T5 behaviour (golden equality
itself is checked separately via tools/flag_baseline).
"""
import unittest

import causal_rules as cr
import norm_claims as nc
import ordinary_innovation as oi


LINKED = 'share_tools_with_neighbors'
FREE_TEXT = '疲れた働き手が短い休息を申し出ることを責めない'


def world(flag=False):
    w = dict(
        period=1,
        ordinary_norms={LINKED: dict(activities=['social', 'rest'])},
        actors={'a': dict(
            identity={'culture': 'region-x'},
            life={'beliefs': {}},
        )},
    )
    if flag:
        nc.configure(w, True)
    return w


class StubApi:
    def __init__(self):
        self.logs = []

    def log(self, w, kind, **kwargs):
        self.logs.append((kind, kwargs))


def publish(w, api, claim, stance=1.0, confidence=0.65):
    rec = dict(id='innovation-1')
    ef = dict(op='publish_norm', claim=claim, confidence=confidence,
              stance=stance)
    return cr.effect(w, rec, {}, {}, api, 'a', None, ef)


class BindingForTest(unittest.TestCase):
    def test_linked_claim_binds_activities_and_direction(self):
        w = world()
        self.assertEqual(
            nc.binding_for(w, LINKED, 0.8),
            dict(activities=['social', 'rest'], direction=1))
        self.assertEqual(
            nc.binding_for(w, LINKED, -0.8),
            dict(activities=['social', 'rest'], direction=-1))
        self.assertEqual(
            nc.binding_for(w, LINKED, 0),
            dict(activities=['social', 'rest'], direction=0))

    def test_free_text_claim_has_no_binding(self):
        w = world()
        self.assertIsNone(nc.binding_for(w, FREE_TEXT, 1.0))
        self.assertEqual(nc.activities_for(w, FREE_TEXT), [])

    def test_single_activity_form(self):
        w = world()
        w['ordinary_norms']['solo'] = dict(activity='rest')
        self.assertEqual(nc.activities_for(w, 'solo'), ['rest'])


class PublishNormTest(unittest.TestCase):
    def test_flag_off_record_is_pre_t5_shape(self):
        w, api = world(), StubApi()
        gained = publish(w, api, FREE_TEXT)
        self.assertGreater(gained, 0)
        belief = w['actors']['a']['life']['beliefs'][FREE_TEXT]
        self.assertNotIn('binding', belief)
        self.assertEqual(api.logs[0][1].get('linked'), None)

    def test_flag_on_unlinked_claim_is_marked_as_no_effect(self):
        w, api = world(flag=True), StubApi()
        publish(w, api, FREE_TEXT)
        belief = w['actors']['a']['life']['beliefs'][FREE_TEXT]
        self.assertIn('binding', belief)
        self.assertIsNone(belief['binding'])
        self.assertEqual(api.logs[0][1]['linked'], False)

    def test_flag_on_linked_claim_records_binding(self):
        w, api = world(flag=True), StubApi()
        publish(w, api, LINKED, stance=-0.5)
        belief = w['actors']['a']['life']['beliefs'][LINKED]
        self.assertEqual(
            belief['binding'],
            dict(activities=['social', 'rest'], direction=-1))
        self.assertEqual(api.logs[0][1]['linked'], True)


class BiasCompositionTest(unittest.TestCase):
    """Only bound claims move the activity bias (ordinary_innovation).

    ordinary_innovation.norm_bias is gated on its own module flag, so
    enable that too; the composition claim is about which beliefs the
    bias sums over, which is the path T5 makes explicit.
    """

    def bias_world(self):
        w = world(flag=True)
        # ordinary_innovation is gated on the social-dynamics version
        # (phenomena.enabled); norm_bias itself only reads beliefs and
        # the ordinary_norms registry.
        w['social_dynamics_version'] = 1
        return w

    def test_unlinked_claim_contributes_zero(self):
        w = self.bias_world()
        publish(w, StubApi(), FREE_TEXT, stance=1.0)
        self.assertEqual(oi.norm_bias(w, 'a', 'rest'), 0.0)

    def test_linked_claim_contributes_by_direction(self):
        w = self.bias_world()
        publish(w, StubApi(), LINKED, stance=1.0)
        self.assertGreater(oi.norm_bias(w, 'a', 'rest'), 0)
        self.assertEqual(oi.norm_bias(w, 'a', 'work'), 0.0)


if __name__ == '__main__':
    unittest.main()
