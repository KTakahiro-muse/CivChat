import json
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from event_refs import build_index, build_index_file, episode, extract


class EventRefsTests(unittest.TestCase):
    def setUp(self):
        self.events = [
            dict(id=10, period=2, kind='aid', institution='市', payer='b', payee='a'),
            dict(id=1, period=3, kind='dissolved', institution='市'),
            dict(id=4, period=1, kind='founded', institution='市', actor='b'),
            dict(id=2, period=2, kind='join', institution='市', actor='a'),
            dict(id=3, period=1, kind='founded', institution='guild'),
        ]

    def test_extract(self):
        base = dict(id=7, period=1, kind='trade')
        event = dict(base, actor='z', peer='a', payer='z', payee='b',
                     institution='guild', object='grain', phenomenon='rain', method='barter')
        before = deepcopy(event)
        self.assertEqual(extract(event), dict(event=7, period=1, kind='trade', refs={
            'actor': ['a', 'b', 'z'], 'institution': ['guild'], 'object': ['grain'],
            'phenomenon': ['rain'], 'method': ['barter'],
        }))
        self.assertEqual(event, before)
        self.assertEqual(extract(base)['refs'], {})
        invalid = dict(base, actor=None, peer='', institution=2, object=['grain'], method={})
        self.assertEqual(extract(invalid)['refs'], {})

    def test_build_index(self):
        index = build_index(self.events)
        self.assertEqual(index['refs'], {
            'institution': {'市': [1, 2, 4, 10], 'guild': [3]},
            'actor': {'a': [2, 10], 'b': [4, 10]},
        })
        self.assertEqual(index['events'], {str(e['id']): extract(e) for e in self.events})
        self.assertEqual(index, build_index(reversed(self.events)))

    def test_episode(self):
        index = build_index(self.events)
        result = episode(index, 'institution', '市')
        self.assertIs(result['reconstruction'], True)
        self.assertEqual(result['ref'], dict(type='institution', id='市'))
        self.assertEqual([e['kind'] for e in result['events']],
                         ['founded', 'join', 'aid', 'dissolved'])
        self.assertEqual(episode(index, 'institution', 'missing')['events'], [])
        self.assertEqual(episode(index, 'object', 'missing')['events'], [])

    def test_build_index_file(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'index.json'
            summary = build_index_file(self.events, path)
            raw = path.read_text(encoding='utf-8')
        expected = build_index(self.events)
        self.assertEqual(json.loads(raw), expected)
        self.assertEqual(raw, json.dumps(expected, sort_keys=True, ensure_ascii=False))
        self.assertEqual(summary, dict(events=5, refs=dict(institution=2, actor=2)))

    def test_read_only(self):
        before = deepcopy(self.events)
        index = build_index(self.events)
        self.assertEqual(self.events, before)
        saved = deepcopy(index)
        episode(index, 'institution', '市')
        self.assertEqual(self.events, before)
        self.assertEqual(index, saved)


if __name__ == '__main__':
    unittest.main()
