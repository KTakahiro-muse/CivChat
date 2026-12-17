"""U19-i I1: the emotion index sidecar written by the differential split.

The write side only: split must emit emotion_history.index.json whose
per-actor (offset, length) entries reproduce the reassembled stream
exactly, read_index must verify the index against the manifest, and the
equivalence conditions 1 (prefix) and 2 (restore digest) must hold on
fixtures across read->commit chains. The lazy store itself is I2.
"""
import gzip
import json
import tempfile
import unittest
from pathlib import Path

import chunk_storage
import emotion_storage
import fast_storage
import storage_profile


def row(actor, period):
    # Give each actor enough context to reach the minimum chunk size on its own.
    return dict(id=f'{actor}-{period}', period=period, name='joy', intensity=0.6,
                context=f'{actor} helped the village during season {period}. ' * 12)


def stream_bytes(folder):
    """Reassemble the logical emotion stream from the manifest's chunks."""
    info = json.loads(chunk_storage.reference(folder / emotion_storage.FILE).read_bytes())
    root = chunk_storage.root_for(folder / emotion_storage.FILE)
    out = bytearray()
    for key in info['chunks']:
        out.extend(gzip.decompress(chunk_storage.blob_bytes(root, key)))
    return bytes(out), info


class EmotionIndexTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.first = self.root / 'season-000001'
        self.first.mkdir()
        self.actors = [f'actor-{i}' for i in range(40)]
        self.records = {actor: [row(actor, i) for i in range(60)] for actor in self.actors}
        self.world = {'emotion_records': self.records, 'period': 1}

    def next_folder(self, n):
        folder = self.root / f'season-{n:06d}'
        folder.mkdir()
        return folder

    def test_index_written_and_matches_stream(self):
        state = emotion_storage.split(self.first, self.world, dedup=True)
        index_path = self.first / emotion_storage.INDEX_FILE
        self.assertTrue(index_path.is_file())
        index = json.loads(index_path.read_bytes())
        # The index binds itself to the manifest it describes.
        self.assertEqual(index['sha256'], state['emotion_records'][emotion_storage.KEY2])

        entries = emotion_storage.read_index(self.first)
        self.assertIsNotNone(entries)
        self.assertEqual([actor for actor, _, _ in entries], self.actors)

        stream, info = stream_bytes(self.first)
        self.assertEqual(len(stream), info['bytes'])
        self.assertEqual(index['bytes'], len(stream))
        # The segmented stream is byte-identical to the whole-document dumps.
        self.assertEqual(stream, fast_storage.dumps(self.records))
        for actor, offset, length in entries:
            segment = stream[offset:offset + length]
            key, sep, value = segment.partition(b':')
            self.assertEqual(sep, b':')
            self.assertEqual(fast_storage.loads(key), actor)
            self.assertEqual(fast_storage.loads(value), self.records[actor])

    def test_index_after_append_and_new_actor(self):
        state1 = emotion_storage.split(self.first, self.world, dedup=True)
        restored = emotion_storage.restore(self.first, state1)
        # Condition 2 (fixture): restore digest matches the original records.
        self.assertEqual(storage_profile.logical_digest(restored['emotion_records']),
                         storage_profile.logical_digest(self.records))

        records2 = restored['emotion_records']
        records2['actor-2'].append(row('actor-2', 60))
        records2['actor-17'].append(row('actor-17', 60))
        from emotions import HistoryRows
        records2['new'] = HistoryRows([row('new', 60)])
        second = self.next_folder(2)
        state2 = emotion_storage.split(second, restored, dedup=True, previous=self.first)

        entries = emotion_storage.read_index(second)
        self.assertIsNotNone(entries)
        self.assertEqual([actor for actor, _, _ in entries], self.actors + ['new'])
        stream, _ = stream_bytes(second)
        for actor, offset, length in entries:
            segment = stream[offset:offset + length]
            key, _, value = segment.partition(b':')
            self.assertEqual(fast_storage.loads(key), actor)
            self.assertEqual(fast_storage.loads(value), list(records2[actor]))

        restored2 = emotion_storage.restore(second, state2)
        self.assertEqual(storage_profile.logical_digest(restored2['emotion_records']),
                         storage_profile.logical_digest(records2))
        # Condition 1 (fixture): the append-only prefix property holds.
        self.assertEqual(storage_profile.emotion_prefix_violations(
            restored['emotion_records'], restored2['emotion_records']), [])

    def test_prefix_chain_two_commits(self):
        # Condition 1 across a read->commit chain linked twice.
        state = emotion_storage.split(self.first, self.world, dedup=True)
        previous_folder, previous_state = self.first, state
        for n in (2, 3):
            restored = emotion_storage.restore(previous_folder, previous_state)
            before = {k: list(v) for k, v in restored['emotion_records'].items()}
            restored['emotion_records']['actor-5'].append(row('actor-5', 60 + n))
            folder = self.next_folder(n)
            state = emotion_storage.split(folder, restored, dedup=True,
                                          previous=previous_folder)
            out = emotion_storage.restore(folder, state)
            self.assertEqual(storage_profile.emotion_prefix_violations(
                before, {k: list(v) for k, v in out['emotion_records'].items()}), [])
            self.assertEqual(storage_profile.logical_digest(out['emotion_records']),
                             storage_profile.logical_digest(restored['emotion_records']))
            self.assertIsNotNone(emotion_storage.read_index(folder))
            previous_folder, previous_state = folder, state

    def test_only_dirty_actor_is_serialized(self):
        # Acceptance measurement: a commit serializes only dirty actors.
        state1 = emotion_storage.split(self.first, self.world, dedup=True)
        restored = emotion_storage.restore(self.first, state1)
        restored['emotion_records']['actor-5'].append(row('actor-5', 60))
        second = self.next_folder(2)
        emotion_storage.split(second, restored, dedup=True, previous=self.first)
        stats = emotion_storage.last_split_stats
        self.assertEqual(stats['changed_actors'], 1)
        self.assertEqual(stats['reused_actors'], len(self.actors) - 1)
        entries = dict((actor, length) for actor, _, length
                       in emotion_storage.read_index(second))
        self.assertEqual(stats['serialized_bytes'], entries['actor-5'])
        self.assertLess(stats['serialized_bytes'], stats['total_bytes'] * 0.1)

    def test_no_change_commit_keeps_index(self):
        emotion_storage.split(self.first, self.world, dedup=True)
        first_index = (self.first / emotion_storage.INDEX_FILE).read_bytes()
        second = self.next_folder(2)
        emotion_storage.split(second, self.world, dedup=True, previous=self.first)
        self.assertEqual(emotion_storage.last_split_stats['serialized_bytes'], 0)
        self.assertEqual((second / emotion_storage.INDEX_FILE).read_bytes(), first_index)
        self.assertIsNotNone(emotion_storage.read_index(second))

    def test_read_index_rejects_stale_missing_and_tampered(self):
        emotion_storage.split(self.first, self.world, dedup=True)
        records2 = {actor: rows + [row(actor, 60)] for actor, rows in self.records.items()}
        second = self.next_folder(2)
        emotion_storage.split(second, dict(emotion_records=records2, period=2),
                              dedup=True, previous=self.first)
        # A stale index from the previous checkpoint must not verify here.
        (second / emotion_storage.INDEX_FILE).write_bytes(
            (self.first / emotion_storage.INDEX_FILE).read_bytes())
        self.assertIsNone(emotion_storage.read_index(second))
        # Missing index -> None (callers rebuild or fall back).
        (second / emotion_storage.INDEX_FILE).unlink()
        self.assertIsNone(emotion_storage.read_index(second))
        # Tampered offset -> None.
        emotion_storage.split(second, dict(emotion_records=records2, period=2),
                              dedup=True, previous=self.first)
        index = json.loads((second / emotion_storage.INDEX_FILE).read_bytes())
        index['entries'][3][1] += 1
        (second / emotion_storage.INDEX_FILE).write_text(json.dumps(index))
        self.assertIsNone(emotion_storage.read_index(second))

    def test_read_index_none_for_v1_and_non_dedup(self):
        # v1 checkpoint (pre-differential layout): no index, read_index None.
        import world_parts
        info = chunk_storage.write_parts(self.first / emotion_storage.FILE,
                                         list(world_parts.parts(self.records)))
        state = {'emotion_records': {emotion_storage.KEY: info['sha256']}}
        self.assertEqual(emotion_storage.restore(self.first, state)['emotion_records'],
                         self.records)
        self.assertIsNone(emotion_storage.read_index(self.first))
        # The non-dedup path writes no segments and no index.
        plain = self.next_folder(2)
        emotion_storage.split(plain, self.world, dedup=False)
        self.assertFalse((plain / emotion_storage.INDEX_FILE).exists())
        self.assertIsNone(emotion_storage.read_index(plain))

    def test_empty_records_index(self):
        folder = self.next_folder(2)
        state = emotion_storage.split(folder, {'emotion_records': {}, 'period': 1},
                                      dedup=True)
        self.assertEqual(emotion_storage.read_index(folder), [])
        self.assertEqual(emotion_storage.restore(folder, state)['emotion_records'], {})


if __name__ == '__main__':
    unittest.main()
