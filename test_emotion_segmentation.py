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
