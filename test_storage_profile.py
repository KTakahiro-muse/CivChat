import tempfile
import unittest
from pathlib import Path

import checkpoint_storage
import chunk_storage
import emotion_storage
import fast_storage
import storage_profile as profile


class StorageProfileTests(unittest.TestCase):
    def test_chunked_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            keys = set()
            lengths = []
            for season in (1, 2):
                folder = root / f'season-{season}'
                folder.mkdir()
                sizes = []
                for name, fill in (('emotion_history.json', 'e'), ('world.json', 'w')):
                    raw = fast_storage.dumps({'payload': fill * chunk_storage.MAX, 'period': season})
                    previous = root / 'season-1' / name if season == 2 else None
                    manifest = chunk_storage.write(folder / name, raw, previous=previous)
                    keys.update(manifest['chunks'])
                    sizes.append(len(raw))
                lengths.append(sizes)
            result = profile.profile_run(root)
            first, second = result['checkpoints']
            self.assertEqual([first['name'], second['name']], ['season-1', 'season-2'])
            for checkpoint, sizes in zip((first, second), lengths):
                self.assertEqual([checkpoint[part]['logical'] for part in ('emotion', 'world')], sizes)
            for part in ('emotion', 'world'):
                self.assertGreater(second[part]['reuse'], 0)
                self.assertLess(second[part]['new_blob_bytes'], first[part]['new_blob_bytes'])
            blob_bytes = sum(chunk_storage.blob(root, key).stat().st_size for key in keys)
            self.assertEqual(result['store'], dict(files=len(keys), bytes=blob_bytes))
            self.assertEqual(result['totals'], dict(logical=sum(map(sum, lengths)),
                                                    new_blob_bytes=blob_bytes))

    def test_plain_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / 'season-1'
            folder.mkdir()
            raw = b'{"plain":true}'
            for name in ('world.json', 'emotion_history.json', 'report.json'):
                (folder / name).write_bytes(raw)
            result = profile.profile_run(root)
            checkpoint, = result['checkpoints']
            self.assertEqual(checkpoint['report_bytes'], len(raw))
            self.assertEqual(result['store'], dict(files=0, bytes=0))
            for part in ('emotion', 'world'):
                self.assertEqual(checkpoint[part], dict(logical=len(raw), refs=None, new_refs=None,
                                                        new_blob_bytes=None, ref_blob_bytes=None,
                                                        reuse=None))

    def test_compressed_and_missing_parts(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / 'season-1'
            folder.mkdir()
            world = folder / 'world.json'
            raw = b'{"compressed":true}'
            checkpoint_storage.write_bytes(world, raw, compress=True)
            self.assertEqual(profile.logical_bytes(world), len(raw))
            with self.assertRaises(FileNotFoundError):
                profile.logical_bytes(folder / 'emotion_history.json')
            checkpoint, = profile.profile_run(root)['checkpoints']
            self.assertEqual(checkpoint['world']['logical'], len(raw))
            self.assertIsNone(checkpoint['emotion']['logical'])

    def test_world_key_spans(self):
        values = {
            'nested': b'{"a": [1, {"b": "]"}]}',
            'array': b'[{}, [], "}", 0]',
            'escaped': rb'"quote: \" slash: \\ letter: \u00e9"',
            '日本語': '"café"'.encode(),
            'number': b'-12.5e+2',
            'true': b'true',
            'false': b'false',
            'null': b'null',
        }
        raw = b' \n{ '
        expected = {}
        for key, value in values.items():
            if expected:
                raw += b', '
            raw += fast_storage.dumps(key) + b' : '
            expected[key] = len(raw), len(raw) + len(value)
            raw += value
        raw += b' }\t'
        spans = profile.world_key_spans(raw)
        self.assertEqual(list(spans), list(values))
        self.assertEqual(spans, expected)
        self.assertEqual({key: raw[start:end] for key, (start, end) in spans.items()}, values)
        self.assertEqual(profile.world_key_sizes(raw), {key: len(value) for key, value in values.items()})
        for malformed in (b'[]', raw[:-3], b'{} x', b'{"a":[1,]}', b'{"a":01}', rb'{"a":"\q"}'):
            with self.subTest(raw=malformed):
                with self.assertRaises(ValueError):
                    profile.world_key_spans(malformed)

    def test_emotion_prefix_violations(self):
        rows = [{'joy': 1}, {'joy': 2}]
        prev = {'actor': rows}
        violations = profile.emotion_prefix_violations
        self.assertEqual(violations(prev, {'actor': rows.copy()}), [])
        self.assertEqual(violations(prev, {'actor': [rows[0], {'joy': 3}]}),
                         [('actor', 1, 'changed')])
        self.assertEqual(violations(prev, {'actor': rows[:1]}), [('actor', 1, 'shorter')])
        self.assertEqual(violations(prev, {}), [('actor', 0, 'missing_actor')])
        self.assertEqual(violations(prev, {'actor': rows + [{'joy': 3}], 'new': []}), [])

    def test_logical_digest(self):
        digest = profile.logical_digest
        self.assertEqual(digest({'a': 1, 'b': 2}), digest({'b': 2, 'a': 1}))
        self.assertNotEqual(digest({'a': 1, 'b': 2}), digest({'a': 1, 'b': 3}))
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            history = {'actor': [{'joy': 0.5, 'period': 1}]}
            world = {'emotion_records': history, 'period': 3}
            state = emotion_storage.split(folder, world)
            restored = emotion_storage.restore(folder, state)
            self.assertEqual(digest(restored['emotion_records']), digest(history))


if __name__ == '__main__':
    unittest.main()
