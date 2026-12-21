import tempfile
import unittest
from pathlib import Path
from unittest import mock

import chunk_storage
import run


def make_source(root):
    source = root / 'source'
    season = source / 'season-000001-x'
    season.mkdir(parents=True)
    (season / 'world.json').write_text('{}')
    (source / 'LATEST').write_text('season-000001-x')
    return source


class ForkFailureTests(unittest.TestCase):
    def test_failed_fork_leaves_no_partial_destination(self):
        with tempfile.TemporaryDirectory() as temp:
            source = make_source(Path(temp))
            dest = Path(temp) / 'branch'
            with mock.patch.object(chunk_storage, 'fork_chunks',
                                   side_effect=RuntimeError('disk full')):
                with self.assertRaises(RuntimeError):
                    run.fork(source, dest)
            # No partial branch with a LATEST marker is left behind,
            # and the same destination can be created again.
            self.assertFalse(dest.exists())
            run.fork(source, dest)
            self.assertEqual((dest / 'LATEST').read_text(),
                             'season-000001-x')
            self.assertTrue((dest / 'season-000001-x').is_dir())


class ForkJournalTests(unittest.TestCase):
    def test_fork_refuses_open_event_journal(self):
        # E-09: copying only events.sqlite while a -journal sidecar
        # remains would silently drop un-checkpointed rows.
        with tempfile.TemporaryDirectory() as temp:
            source = make_source(Path(temp))
            (source / 'events.sqlite').write_bytes(b'x')
            (source / 'events.sqlite-journal').write_bytes(b'y')
            dest = Path(temp) / 'branch'
            with self.assertRaises(ValueError):
                run.fork(source, dest)
            self.assertFalse(dest.exists())


if __name__ == '__main__':
    unittest.main()
