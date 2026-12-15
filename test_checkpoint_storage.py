import gzip
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import checkpoint_storage as storage
import emotion_storage
import engine
from fast_storage import dumps


class CheckpointStorageTests(unittest.TestCase):
    def test_mixed_legacy_and_new_roundtrip(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            state = {'emotion_records': {'人': [{'period': 1, 'score': .1}]}, 'n': 2**130}
            for compress in (False, True):
                folder = root / str(compress)
                folder.mkdir()
                raw = dumps(emotion_storage.split(folder, state, compress=compress))
                storage.write_bytes(folder/'world.json', raw, compress=compress)
                self.assertEqual(storage.read_bytes(folder/'world.json'), raw)
                restored = emotion_storage.restore(folder, engine.load(folder/'world.json'))
                self.assertEqual(dumps(restored), dumps(state))

    def test_migration_and_retry(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            folder = root / 'season-000001-abcd'
            folder.mkdir()
            (root/'LATEST').write_text(folder.name)
            path = folder/'world.json'
            raw = b'{"example":123}' * 10000
            path.write_bytes(raw)
            self.assertEqual(storage.compact_run(root, dry_run=True)['raw_bytes'], len(raw))
            self.assertTrue(path.exists())
            result = storage.compact_run(root)
            self.assertGreater(result['saved_bytes'], 0)
            self.assertFalse(path.exists())
            self.assertEqual(storage.read_bytes(path), raw)
            self.assertEqual(storage.compact_run(root)['files'], 0)
            # Interrupted migration left both copies.
            path.write_bytes(raw)
            storage.compact_run(root)
            self.assertFalse(path.exists())
            self.assertEqual(storage.read_bytes(path), raw)

    def test_different_or_corrupt_archive_keeps_raw(self):
        with tempfile.TemporaryDirectory() as name:
            path = Path(name)/'world.json'
            path.write_bytes(b'original')
            dest = storage.compressed(path)
            dest.write_bytes(gzip.compress(b'other'))
            with self.assertRaises(ValueError):
                storage.compact_file(path)
            self.assertEqual(storage.read_bytes(path), b'original')
            dest.write_bytes(b'bad gzip')
            with self.assertRaises(OSError):
                storage.compact_file(path)
            self.assertTrue(path.exists())

    def test_publish_failure_keeps_raw(self):
        with tempfile.TemporaryDirectory() as name:
            path = Path(name)/'world.json'
            path.write_bytes(b'original')
            with patch.object(storage.os, 'replace', side_effect=OSError('failed')):
                with self.assertRaises(OSError):
                    storage.compact_file(path)
            self.assertEqual(path.read_bytes(), b'original')
            self.assertEqual(list(path.parent.iterdir()), [path])


if __name__ == '__main__':
    unittest.main()
