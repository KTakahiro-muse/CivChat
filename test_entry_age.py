"""Entry ages match the finalized household/majority state, not template draws."""
import unittest
import engine as e
import community as c
import init_pop

class EntryAge(unittest.TestCase):
    def test_initial_entries_and_canonical_spouses(self):
        for legacy in (False,True):
            with self.subTest(legacy=legacy):
                w=e.init(42,1000,'full')
                if legacy:w.pop('init_v2')
                e.begin(w)
                entries=[x for x in w['events'] if x['kind']=='adult_entry']
                self.assertGreater(len(entries),800)
                for ev in entries:
                    self.assertEqual(ev['age'],w['actors'][ev['actor']]['age'])
                if not legacy:
                    for k,(age,_) in init_pop.CANON.items():
                        self.assertEqual(w['actors'][w['actors'][k]['spouse']]['age'],age)

    def test_majority_entry(self):
        w=e.init(40001,44,'full')
        e.begin(w)
        c.child(w,'01','02',17,e.log)
        cid=list(w['children'])[-1]
        c.year(w,e.rng,e.pay,e.log,e.relation,e.new_adult,e.live)
        k=w['children'][cid]['adult']
        entry=next(x for x in w['events'] if x['kind']=='adult_entry' and x['actor']==k)
        majority=next(x for x in w['events'] if x['kind']=='majority' and x['actor']==k)
        self.assertEqual(entry['age'],18)
        self.assertEqual(w['actors'][k]['age'],18)
        self.assertEqual(entry['period'],majority['period'])
        self.assertLess(entry['id'],majority['id'])

if __name__=='__main__':unittest.main()
