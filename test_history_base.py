import unittest

import history_base as hb


def world():
    return {
        'period': 5,
        'event_seq': 10,
        'events': [{'id': 3, 'period': 2, 'kind': 'x'},
                   {'id': 9, 'period': 5, 'kind': 'y'}],
        'institutions': {
            'a': {'motions': [
                {'field': 'dues', 'value': 5, 'actor': '01',
                 'origin': 'ordinary', 'period': 3, 'status': 'passed'},
                {'field': 'dues', 'value': 7, 'actor': '02',
                 'origin': 'ordinary', 'period': 5, 'status': 'pending'}],
                'history': [{'period': 4, 'contributors': 2}]},
        },
        'beliefs': {'01': {'hypotheses': {
            'hyp:01:2:1': {'created_season': 2}}}},
    }


class FlagTests(unittest.TestCase):
    def test_default_off_and_configure(self):
        w = {}
        self.assertFalse(hb.enabled(w))
        hb.configure(w, True)
        self.assertTrue(hb.enabled(w))
        self.assertEqual(w['history_record_version'], hb.VERSION)
        hb.configure(w, False)
        self.assertFalse(hb.enabled(w))
        self.assertNotIn('history_record_version', w)

    def test_configure_rejects_non_bool(self):
        for bad in (1, 0, 'yes', None):
            with self.assertRaises(ValueError):
                hb.configure({}, bad)


class RefShapeTests(unittest.TestCase):
    def test_make_ref_and_lineage(self):
        ref = hb.event_ref(3, 'evidence')
        self.assertEqual(ref, {'target_kind': 'event', 'target': 3,
                               'type': 'evidence', 'lineage': 'epistemic'})
        ref = hb.motion_ref('a:M1')
        self.assertEqual(ref['type'], 'precedent')
        self.assertEqual(ref['lineage'], 'normative')
        ref = hb.make_ref('event', 3, 'cause', weight=0.5, path='own')
        self.assertIsNone(ref['lineage'])
        self.assertEqual(ref['weight'], 0.5)

    def test_make_ref_rejects_unknown(self):
        with self.assertRaises(ValueError):
            hb.make_ref('event', 1, 'nonsense')
        with self.assertRaises(ValueError):
            hb.make_ref('nonsense', 1, 'evidence')

    def test_from_learning_ref(self):
        self.assertEqual(
            hb.from_learning_ref({'id': 7, 'kind': 'caused_by'}),
            {'target_kind': 'event', 'target': 7, 'type': 'cause',
             'lineage': None, 'path': 'own'})
        ref = hb.from_learning_ref({'id': 'hyp:1', 'kind': 'belief'})
        self.assertEqual(ref['target_kind'], 'hypothesis')
        self.assertEqual(ref['type'], 'belief')
        with self.assertRaises(ValueError):
            hb.from_learning_ref({'id': 1, 'kind': 'mystery'})

    def test_validate_ref_shape(self):
        hb.validate_ref_shape(hb.event_ref(1, 'evidence'))
        with self.assertRaises(ValueError):
            hb.validate_ref_shape({'target_kind': 'event', 'target': 1,
                                   'type': 'evidence', 'lineage': 'normative'})
        with self.assertRaises(ValueError):
            hb.validate_ref_shape({'target_kind': 'event', 'target': 1,
                                   'type': 'evidence',
                                   'lineage': 'epistemic', 'extra': 1})


class MotionIdTests(unittest.TestCase):
    def test_ids_and_find(self):
        w = world()
        self.assertEqual(hb.motion_id('a', 0), 'a:M1')
        self.assertEqual(hb.motion_id('a', 1), 'a:M2')
        rid, index, row = hb.find_motion(w, 'a:M2')
        self.assertEqual((rid, index), ('a', 1))
        self.assertEqual(row['value'], 7)
        self.assertIsNone(hb.find_motion(w, 'a:M3'))
        self.assertIsNone(hb.find_motion(w, 'zzz:M1'))
        self.assertIsNone(hb.find_motion(w, 'a:Mx'))

    def test_record_and_read_motion_refs(self):
        w = world()
        refs = [hb.history_ref('a', 4)]
        hb.record_motion_refs(w, 'a:M2', refs)
        self.assertEqual(hb.motion_refs(w, 'a:M2'), refs)
        self.assertEqual(hb.motion_refs(w, 'a:M1'), [])
        self.assertEqual(hb.all_recorded_refs(w), refs)


class SoundnessTests(unittest.TestCase):
    def test_sound_refs(self):
        w = world()
        self.assertEqual(hb.check_refs(w, [hb.event_ref(3, 'evidence')], 5), [])
        self.assertEqual(hb.check_refs(w, [hb.motion_ref('a:M1')], 5), [])
        self.assertEqual(hb.check_refs(w, [hb.history_ref('a', 4)], 5), [])
        self.assertEqual(
            hb.check_refs(w, [hb.make_ref('hypothesis', 'hyp:01:2:1',
                                          'belief')], 5), [])

    def test_future_and_dangling_refs(self):
        w = world()
        self.assertTrue(hb.check_refs(w, [hb.event_ref(11, 'evidence')], 5))
        self.assertTrue(hb.check_refs(w, [hb.event_ref(9, 'evidence')], 4))
        self.assertTrue(hb.check_refs(w, [hb.motion_ref('a:M9')], 5))
        self.assertTrue(hb.check_refs(w, [hb.motion_ref('a:M2')], 4))
        self.assertTrue(hb.check_refs(w, [hb.history_ref('a', 3)], 5))
        self.assertTrue(hb.check_refs(w, [hb.history_ref('nope', 1)], 5))
        self.assertTrue(hb.check_refs(
            w, [hb.make_ref('hypothesis', 'hyp:zzz', 'belief')], 5))


if __name__ == '__main__':
    unittest.main()
