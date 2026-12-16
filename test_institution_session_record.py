import unittest

import engine as e
import institutions as inst


class InstitutionSessionRecord(unittest.TestCase):
    def test_knowledge_commons_records_participation(self):
        w=e.init(42,44);e.begin(w)
        w['neighbors'].clear();w['ties'].clear()
        actors=w['actors']
        teacher,arrears,hours,reserve,no_work=[
            k for k,a in actors.items() if a['type']=='person' and e.live(a)
        ][:5]
        members=[teacher,arrears,hours,reserve,no_work]
        site=actors[teacher]['location']
        for k in members:
            actors[k].update(location=site,hours=10,arrears=0)
            w['money'][k]=100+round(actors[k]['finances']['annual_expenses']*25*.25)+1000
        actors[arrears].update(arrears=1,hours=1)
        actors[hours]['hours']=1
        w['money'][arrears]=w['money'][hours]=w['money'][reserve]=0
        actors[no_work]['known_objects']=[]
        oid=e.make(w,teacher,'publication','Test publication',1,0)
        self.assertNotIn(oid,actors[arrears]['known_objects'])

        groups=w.setdefault('institutions',{})
        for kind,group_members in (
            ('knowledge_commons',members),('open_license',[arrears,hours])
        ):
            account='institution:'+kind
            w['money'][account]=0
            groups[kind]=dict(founder=group_members[0],site=site,kind=kind,dues=100,
                              account=account,members=group_members,formed=w['period']+1,
                              history=[],practice=None)

        inst.run(w,e.pay,e.log,e.rng,e.live)

        entry=groups['knowledge_commons']['history'][-1]
        self.assertIn('knowledge_session',entry)
        session=entry['knowledge_session']
        self.assertEqual(session['members_present'],members)
        self.assertEqual(session['paid'],[teacher,no_work])
        self.assertEqual(session['teachers'],{teacher:oid})
        self.assertEqual(session['no_work'],[no_work])
        self.assertIn(oid,actors[arrears]['known_objects'])
        self.assertEqual(session['unpaid_reason'],{arrears:'arrears',hours:'hours',reserve:'reserve'})
        self.assertNotIn('knowledge_session',groups['open_license']['history'][-1])
