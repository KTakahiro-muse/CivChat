import hashlib
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import run_compare as rc


class RunCompareTests(unittest.TestCase):
    def test_canonical_and_digest(self):
        expected = '{"a":1,"b":"世界"}'.encode('utf-8')
        for obj in ({'b': '世界', 'a': 1}, {'a': 1, 'b': '世界'}):
            self.assertEqual(rc.canonical(obj), expected)
            self.assertEqual(rc.digest(obj), hashlib.sha256(expected).hexdigest())
        with self.assertRaises(TypeError):
            rc.canonical({'a': set()})

    def test_world_paths(self):
        a = {'z': 1, 'actors': {'7': {'mood': 0}}}
        self.assertIsNone(rc.first_world_diff(a, a.copy()))
        self.assertEqual(rc.first_world_diff(a, {'actors': {'7': {'mood': 1}}}),
                         'actors.7.mood')
        self.assertEqual(rc.first_world_diff({}, {'x': None}), 'x')
        self.assertEqual(rc.first_world_diff(1, True), '')
        self.assertEqual(rc.first_world_diff({'x': [1, 2]}, {'x': [1, 2.0]}), 'x[1]')
        self.assertEqual(rc.first_world_diff([1], [1, None]), '[1]')

    def test_exclude(self):
        a, b = {'x': 1}, {'x': 2}
        result = rc.compare_worlds(a, b, exclude={'x'})
        self.assertEqual(result, dict(equal=True, digest_a=rc.digest({}),
                                      digest_b=rc.digest({}), first_diff=None))
        self.assertEqual((a, b), ({'x': 1}, {'x': 2}))
        self.assertFalse(rc.compare_worlds({'a': a}, {'a': b}, {'x'})['equal'])

    def test_events(self):
        a = [{'id': 3}, {'id': 5, 'kind': 'a'}]
        b = [{'id': 3}, {'kind': 'a', 'id': 5}]
        self.assertIsNone(rc.first_event_diff(a, b))
        self.assertEqual(rc.compare_events(a, b),
                         dict(equal=True, count_a=2, count_b=2, first_diff=None))
        b[1]['kind'] = 'b'
        self.assertEqual(rc.first_event_diff(a, b), dict(index=1, id_a=5, id_b=5))
        b[1]['id'] = 6
        self.assertEqual(rc.first_event_diff(a, b), dict(index=1, id_a=5, id_b=6))
        self.assertEqual(rc.compare_events(a, b[:1]),
                         dict(equal=False, count_a=2, count_b=1,
                              first_diff=dict(index=1, id_a=5, id_b=None)))
        self.assertEqual(rc.first_event_diff([], b), dict(index=0, id_a=None, id_b=3))

    def test_missing_journal(self):
        with TemporaryDirectory() as root:
            self.assertEqual(rc.event_stream(root), [])
            self.assertEqual(list(Path(root).iterdir()), [])

    def test_event_order(self):
        with patch.object(rc.event_journal, 'query') as query:
            query.return_value = {'events': [{'id': 9}, {'id': 2}]}
            self.assertEqual(rc.event_stream('root'), [{'id': 2}, {'id': 9}])
            query.assert_called_once_with('root', limit=10**9)

    def test_compare_default_loader_accepts_string_root(self):
        with TemporaryDirectory() as root:
            with self.assertRaises(ValueError):
                rc.compare(root, root)

    def test_missing_journal_on_both_sides_is_not_equal(self):
        # #27: coverage None on both sides means events are
        # unobservable, not "both empty, therefore matching".
        result = rc.compare(
            'a', 'b',
            load_world=lambda root: ({'x': 1}, None),
            load_events=lambda root: ([], None))
        self.assertFalse(result['events']['equal'])
        self.assertTrue(result['events']['unverifiable'])
        self.assertFalse(result['equal'])

    def test_coverage_present_and_streams_equal(self):
        coverage = {'first_id': 1, 'last_id': 2, 'segments': 1}
        result = rc.compare(
            'a', 'b',
            load_world=lambda root: ({'x': 1}, None),
            load_events=lambda root: ([{'id': 1}], coverage))
        self.assertTrue(result['events']['equal'])
        self.assertTrue(result['equal'])

    def test_physics_compared_from_checkpoint(self):
        # #26: physics state is part of the comparison.
        with TemporaryDirectory() as tmp:
            roots = []
            for name, content in (('a', b'state-1'), ('b', b'state-1'),
                                  ('c', b'state-2'), ('d', None)):
                root = Path(tmp) / name
                (root / 'season-000000-aaaa').mkdir(parents=True)
                (root / 'LATEST').write_text('season-000000-aaaa')
                if content is not None:
                    physics = root / 'season-000000-aaaa' / 'physics'
                    physics.mkdir()
                    (physics / 'physics_state.json').write_bytes(content)
                roots.append(root)
            a, b, c, d = roots
            self.assertTrue(rc.compare_physics(a, b)['equal'])
            self.assertFalse(rc.compare_physics(a, c)['equal'])
            one_side = rc.compare_physics(a, d)
            self.assertFalse(one_side['equal'])
            self.assertEqual(one_side['status'], 'present_one_side')
            self.assertEqual(rc.compare_physics(d, d)['status'],
                             'absent_both')
            self.assertEqual(rc.compare_physics('nope', 'nope')['status'],
                             'not_checked')

    def test_compare(self):
        for world_equal, events_equal in [(True, True), (False, True), (True, False)]:
            worlds = {'a': ({'x': True}, 1), 'b': ({'x': world_equal}, 2)}
            events = {'a': [], 'b': [] if events_equal else [{'id': 1}]}
            result = rc.compare('a', 'b', load_world=worlds.__getitem__,
                                load_events=events.__getitem__)
            self.assertEqual(result['world']['equal'], world_equal)
            self.assertEqual(result['events']['equal'], events_equal)
            self.assertEqual(result['equal'], world_equal and events_equal)


if __name__ == '__main__':
    unittest.main()
