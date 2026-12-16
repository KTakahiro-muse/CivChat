import unittest

import appellations
import engine
import institutions
import semantics
import society


def log(*args, **kwargs):
    pass


class AppellationTests(unittest.TestCase):
    def test_institution_formation(self):
        w = dict(actors={'p': dict(location='town')}, money={}, period=4)
        op = dict(kind='mutual_aid', dues_cents=10)
        institutions.found(w, 'p', 'r', op, log)
        core = dict(founder='p', site='town', kind='mutual_aid', dues=10,
                    formed=5, practice=None)
        self.assertEqual(w['entity_history']['institution:r'], dict(core=core, names=[]))
        self.assertEqual(w['institutions']['r'], dict(core, account='institution:r',
                                                      members=['p'], history=[]))
        w['period'] = 8
        institutions.found(w, 'p', 'r', op, log)
        self.assertEqual(appellations.core_attributes(w, 'institution', 'r'), core)

    def test_method_formation(self):
        w = engine.init(1, 50)
        engine.begin(w)
        k, a = next((k, a) for k, a in w['actors'].items() if a['type'] == 'person')
        a['skills']['research'] = 1
        for oid in ('first', 'second'):
            a['studies'] = 100
            parent = a.get('method')
            level = society.level(w, a) + 1
            society.research(w, k, oid, log)
            self.assertIn(oid, w['methods'])
            self.assertEqual(appellations.core_attributes(w, 'method', oid),
                             dict(creator=k, holder=k, parent=parent, level=level,
                                  branch=w['methods'][oid]['branch'], formed=w['period'] + 1))

    def test_naming_lifecycle(self):
        w = dict(period=5, methods={'m': {}})
        core = dict(formed=1, details=[1])
        appellations.record_formation(w, 'method', 'm', core)
        core['details'].append(2)
        first = appellations.assign_name(w, 'method', 'm', 'A', by='p', scope='town')
        self.assertEqual(appellations.current_name(w, 'method', 'm'), 'A')
        w['period'] = 7
        second = appellations.assign_name(w, 'method', 'm', 'B')
        self.assertEqual(first, dict(name='A', by='p', scope='town', origin='interpret',
                                     evidence=[], named_at=5, effective_from=5, superseded_at=7))
        self.assertEqual(appellations.current_name(w, 'method', 'm'), 'B')
        self.assertEqual(appellations.name_history(w, 'method', 'm'), [first, second])
        self.assertEqual(appellations.core_attributes(w, 'method', 'm'), dict(formed=1, details=[1]))
        self.assertEqual(w['methods']['m'], {})

    def test_unnamed(self):
        w = dict(methods={'m': {}})
        self.assertIsNone(appellations.current_name(w, 'method', 'm'))
        self.assertEqual(appellations.name_history(w, 'method', 'm'), [])

    def test_errors(self):
        w = dict(period=1, methods={'m': {}})
        with self.assertRaises(ValueError):
            appellations.assign_name(w, 'method', 'missing', 'A')
        with self.assertRaises(ValueError):
            appellations.assign_name(w, 'method', 'm', '')
        with self.assertRaises(ValueError):
            appellations.record_formation(w, 'bad', 'm', {})

    def test_semantics_route(self):
        w = dict(period=2, institutions={'r': {}})
        evidence = ['event:1']
        entry = semantics.assign(w, 'institution', 'r', 'name', 'A', evidence)
        evidence.clear()
        self.assertEqual(entry['origin'], 'interpret')
        self.assertEqual(entry['evidence'], ['event:1'])
        semantics.assign(w, 'institution', 'r', 'name', 'B', ['event:2'])
        self.assertEqual(appellations.current_name(w, 'institution', 'r'), 'B')
        self.assertIsNone(appellations.core_attributes(w, 'institution', 'r'))
        self.assertNotIn('semantic_fields', w)
