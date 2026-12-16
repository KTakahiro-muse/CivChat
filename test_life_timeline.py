import json,sqlite3,tempfile,unittest
from pathlib import Path
import life_timeline as lt

W=dict(actors={'a':dict(name='A',age=30,occupation='smith',profile='wants to write',life=dict(goal='expression',values={'expression':.9}),preferences={'create':.8}),
                'b':dict(name='B')},money={'a':500})

class LifeTimeline(unittest.TestCase):
    def test_timeline_collapses_goals_and_totals_hours(self):
        ev=[dict(id=1,period=1,kind='life_choice',actor='a',goal='rest'),dict(id=2,period=2,kind='life_choice',actor='a',goal='rest'),
            dict(id=3,period=3,kind='life_choice',actor='a',goal='expression'),dict(id=4,period=3,kind='marriage',actor='b',peer='a'),
            dict(id=5,period=4,kind='activity',actor='a',activity='work',hours=100),dict(id=6,period=4,kind='payment',payer='a',payee='b')]
        lines,hours=lt.timeline(W,'a',ev)
        self.assertEqual([x['kind'] for x in lines],['life_choice','life_choice','marriage'])
        self.assertEqual(lines[2]['detail'],dict(peer='A',actor='B'))
        self.assertEqual(hours,{'work':100})
        self.assertEqual(lt.label(5),'Y2S1')

    def test_migration_emotion_and_innovation_names(self):
        w=dict(W,period=5,innovations=[dict(id='i1',name='Well rule')],
               emotion_records={'a':[dict(period=2,emotion='joy',intensity=.9,context=dict(kind='marriage')),dict(period=1,emotion='fear',intensity=.1,context=dict(kind='death'))]})
        ev=[dict(id=1,period=3,kind='migration',actor='a',peer='b',origin='x',destination='ロア港'),dict(id=2,period=4,kind='culture_norm_created',actor='a',innovation='i1',claim='share water')]
        lt.EMOTIONS,old=1,lt.EMOTIONS
        try:lines,_=lt.timeline(w,'a',ev)
        finally:lt.EMOTIONS=old
        self.assertEqual([x['kind'] for x in lines],['emotion','migration','culture_norm_created'])
        self.assertEqual(lines[1]['text'],'第3期 ロア港へ移住');self.assertEqual(lines[2]['detail']['innovation'],'Well rule')
        self.assertEqual(lt.profile(w,'a')['mourning'],0.)

    def test_profile_shows_aspiration_and_rows_read_only_db(self):
        p=lt.profile(W,'a')
        self.assertEqual(p['profile'],'wants to write');self.assertEqual(p['aspiration']['goal'],'expression')
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'LATEST').write_text('s1')
            db=sqlite3.connect(root/'events.sqlite')
            db.executescript('CREATE TABLE segments(checkpoint TEXT PRIMARY KEY,parent TEXT,segment TEXT,first_id INTEGER,last_id INTEGER);'
                             'CREATE TABLE events(segment TEXT,id INTEGER,period INTEGER,kind TEXT,payload TEXT);')
            db.execute("INSERT INTO segments VALUES('s1','','g',1,3)")
            for i,e in enumerate([dict(kind='birth',actor='x',peer='a'),dict(kind='majority',actor='c',parents=['a','b']),dict(kind='death',actor='z')],1):
                db.execute('INSERT INTO events VALUES(?,?,?,?,?)',('g',i,1,e['kind'],json.dumps(dict(e,id=i,period=1))))
            db.commit();db.close()
            self.assertEqual([e['kind'] for e in lt.rows(root,'a')],['birth','majority'])
            self.assertEqual(lt.rows(Path(d)/'none','a'),[])
        with self.assertRaises(ValueError):lt.life('.',W,'nobody')

if __name__=='__main__':unittest.main()
