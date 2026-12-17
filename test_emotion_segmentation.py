import tempfile
import unittest
from pathlib import Path

import emotion_storage
import fast_storage
import storage_profile
import world_parts


def row(actor, period):
    # Give each actor enough context to reach the minimum chunk size on its own.
    return dict(id=f'{actor}-{period}', period=period, name='joy', intensity=0.6,
                context=f'{actor} helped the village during season {period}. ' * 12)


class EmotionSegmentationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.first = self.root / 'season-000001'
        self.first.mkdir()
        actors = [f'actor-{i}' for i in range(40)]
        self.records = {actor: [row(actor, i) for i in range(60)] for actor in actors}
        self.world = {'emotion_records': self.records, 'period': 1}

    def test_round_trip(self):
        state = emotion_storage.split(self.first, self.world, dedup=True)
        restored = emotion_storage.restore(self.first, state)
        self.assertEqual(storage_profile.logical_digest(restored['emotion_records']),
                         storage_profile.logical_digest(self.records))

    def test_append_reuse(self):
        state1 = emotion_storage.split(self.first, self.world, dedup=True)
        records2 = self.records.copy()
        for actor in ('actor-2', 'actor-17', 'actor-33'):
            records2[actor] = self.records[actor] + [row(actor, i) for i in range(60, 63)]
        records2['new'] = [row('new', 60)]
        second = self.root / 'season-000002'
        second.mkdir()
        state2 = emotion_storage.split(second, dict(emotion_records=records2, period=2),
                                       dedup=True, previous=self.first)

        first_stats, second_stats = storage_profile.profile_run(self.root)['checkpoints']
        self.assertLess(second_stats['emotion']['new_blob_bytes'],
                        first_stats['emotion']['new_blob_bytes'] * 0.25)
        restored1 = emotion_storage.restore(self.first, state1)['emotion_records']
        restored2 = emotion_storage.restore(second, state2)['emotion_records']
        self.assertEqual(restored2, records2)
        self.assertEqual(storage_profile.emotion_prefix_violations(restored1, restored2), [])

    def test_segmented_encoder_matches_whole_document(self):
        self.assertEqual(b''.join(world_parts.parts(self.records)), fast_storage.dumps(self.records))

    def test_non_dedup_round_trip(self):
        state = emotion_storage.split(self.first, self.world, dedup=False)
        restored = emotion_storage.restore(self.first, state)
        self.assertEqual(restored['emotion_records'], self.records)

    def test_differential_split_processes_only_appended_actors(self):
        state1 = emotion_storage.split(self.first, self.world, dedup=True)
        first_stats = dict(emotion_storage.last_split_stats)
        self.assertEqual(first_stats['changed_actors'], 40)
        records2 = self.records.copy()
        for actor in ('actor-2', 'actor-17', 'actor-33'):
            records2[actor] = self.records[actor] + [row(actor, i) for i in range(60, 63)]
        records2['new'] = [row('new', 60)]
        second = self.root / 'season-000002'
        second.mkdir()
        state2 = emotion_storage.split(second, dict(emotion_records=records2, period=2),
                                       dedup=True, previous=self.first)
        stats = emotion_storage.last_split_stats
        # Only the 3 appended actors and the 1 new actor are serialized/hashed.
        self.assertEqual(stats['changed_actors'], 4)
        self.assertEqual(stats['reused_actors'], 37)
        self.assertLess(stats['serialized_bytes'], stats['total_bytes'] * 0.25)
        self.assertLess(stats['hashed_bytes'], stats['total_bytes'] * 0.25)
        restored1 = emotion_storage.restore(self.first, state1)['emotion_records']
        restored2 = emotion_storage.restore(second, state2)['emotion_records']
        self.assertEqual(restored2, records2)
        self.assertEqual(storage_profile.emotion_prefix_violations(restored1, restored2), [])
        self.assertEqual(storage_profile.logical_digest(restored2),
                         storage_profile.logical_digest(records2))

    def test_no_change_commit_serializes_nothing(self):
        state1 = emotion_storage.split(self.first, self.world, dedup=True)
        second = self.root / 'season-000002'
        second.mkdir()
        state2 = emotion_storage.split(second, self.world, dedup=True, previous=self.first)
        self.assertEqual(emotion_storage.last_split_stats['serialized_bytes'], 0)
        self.assertEqual(emotion_storage.last_split_stats['changed_actors'], 0)
        self.assertEqual(state1['emotion_records'], state2['emotion_records'])
        self.assertEqual(emotion_storage.restore(second, state2)['emotion_records'],
                         self.records)

    def test_history_rows_tracking_is_exact(self):
        from emotions import HistoryRows
        records = {actor: HistoryRows(rows) for actor, rows in self.records.items()}
        world = {'emotion_records': records, 'period': 1}
        emotion_storage.split(self.first, world, dedup=True)
        # Restore marks a committed baseline; one append touches one actor.
        state1 = emotion_storage.split(self.first, world, dedup=True)
        restored = emotion_storage.restore(self.first, state1)
        restored['emotion_records']['actor-5'].append(row('actor-5', 60))
        # An in-place (non-append) edit must also force re-serialization.
        restored['emotion_records']['actor-9'][0] = row('actor-9', 0)
        second = self.root / 'season-000002'
        second.mkdir()
        state2 = emotion_storage.split(second, restored, dedup=True, previous=self.first)
        self.assertEqual(emotion_storage.last_split_stats['changed_actors'], 2)
        out = emotion_storage.restore(second, state2)['emotion_records']
        self.assertEqual(out, restored['emotion_records'])
        self.assertEqual(storage_profile.emotion_prefix_violations(
            self.records, {k: list(v) for k, v in out.items()}), [])

    def test_v1_checkpoint_still_restores(self):
        # Build a v1 checkpoint exactly as the pre-differential code did.
        import chunk_storage, world_parts
        info = chunk_storage.write_parts(self.first / emotion_storage.FILE,
                                         list(world_parts.parts(self.records)))
        state = {'emotion_records': {emotion_storage.KEY: info['sha256']}}
        restored = emotion_storage.restore(self.first, state)
        self.assertEqual(restored['emotion_records'], self.records)
