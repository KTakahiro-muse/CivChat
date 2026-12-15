import copy
import unittest
from unittest.mock import patch

import affect_contagion as contagion
import affect_dynamics as affect
import engine


class API:
    @staticmethod
    def live(a): return a.get('alive', True)

    @staticmethod
    def stream_key(w, domain, *parts):
        key = ':'.join((domain, *parts))
        w.setdefault('test_streams', []).append(key)
        return key

    @staticmethod
    def first_random(w, key): return w.get('draw', 0.)

    @staticmethod
    def log(w, kind, **kw):
        log = w.setdefault('log', [])
        row = dict(id=len(log)+1, kind=kind, **kw)
        log.append(row)
        return row


def world():
    person = dict(type='person', location='x', preferences={'social': 1., 'care': 1.})
    tie = dict(trust=1., conflict=0.)
    return dict(period=2, emotion_version=1, affect_dynamics_version=1,
                actors={'a': copy.deepcopy(person), 'b': copy.deepcopy(person)},
                ties={'a:b': tie.copy(), 'b:a': tie.copy()},
                affect_state={'a': dict(vector=dict(zip(affect.DIMS, affect.VECTORS['怒り'])),
                                        last_period=2, decay=.48, recent=['A123:a'])})


class AffectContagion(unittest.TestCase):
    def test_zero_identical(self):
        w = world(); original = copy.deepcopy(w)
        contagion.configure(w, 0)
        self.assertIsNone(contagion.prepare(w,'a','b',API))
        contagion.transmit(w,'a','b',None,7,API)
        contagion.audit(w)
        self.assertEqual(w, original)

    def test_frozen_directions_and_decay(self):
        w = world(); contagion.configure(w,.3)
        frozen = contagion.prepare(w,'a','b',API)
        self.assertEqual(affect.own(w,'b'), affect.ZERO)
        contagion.transmit(w,'a','b',frozen,42,API)
        self.assertEqual(len(w['log']),1) # b's new affect cannot reach a now
        event = w['log'][0]
        self.assertEqual((event['actor'],event['peer'],event['exchange']),('b','a',42))
        self.assertEqual(event['source_affect'],['A123:a'])
        self.assertAlmostEqual(event['probability'],.3)
        self.assertAlmostEqual(event['gain'],.4)
        value = affect.own(w,'b')['friction'];self.assertGreater(value,0)
        self.assertEqual(affect.sources(w,'b'),['contagion:1'])
        self.assertEqual(affect.own(w,'a'),frozen['a'][0])
        affect.consume(w,'b');self.assertAlmostEqual(affect.own(w,'b')['friction'],value*.91)
        w['period']+=1;self.assertAlmostEqual(affect.own(w,'b')['friction'],value*.91*.48)
        self.assertFalse(w.get('emotion_records')) # no fabricated emotion category

    def test_rates_suppression_and_replay(self):
        a=world();b=copy.deepcopy(a)
        for w in (a,b):w['draw']=.2
        contagion.configure(a,.1);contagion.configure(b,.3)
        contagion.transmit(a,'a','b',contagion.prepare(a,'a','b',API),1,API)
        contagion.transmit(b,'a','b',contagion.prepare(b,'a','b',API),1,API)
        self.assertNotIn('log',a);self.assertEqual(len(b['log']),1)
        c=world();c['draw']=.2;c['ties']['b:a']['conflict']=1.
        contagion.configure(c,.3)
        contagion.transmit(c,'a','b',contagion.prepare(c,'a','b',API),1,API)
        self.assertNotIn('log',c)
        x=world();contagion.configure(x,.3);y=copy.deepcopy(x)
        for w in (x,y):contagion.transmit(w,'a','b',contagion.prepare(w,'a','b',API),1,API)
        self.assertEqual(x,y)
        opposing=world();contagion.configure(opposing,.3)
        opposing['affect_state']['b']=dict(vector={d:-v for d,v in affect.own(opposing,'a').items()},
                                            last_period=2,recent=['A124:b'])
        contagion.transmit(opposing,'a','b',contagion.prepare(opposing,'a','b',API),1,API)
        self.assertEqual(len(opposing['log']),2)
        self.assertLess(opposing['log'][0]['gain'],x['log'][0]['gain'])
        self.assertLess(opposing['log'][1]['gain'],x['log'][0]['gain'])

    def test_local_people_only(self):
        w=world();contagion.configure(w,.1)
        w['actors']['b']['type']='organization';self.assertIsNone(contagion.prepare(w,'a','b',API))
        w['actors']['b']['type']='person';w['actors']['b']['location']='y';self.assertIsNone(contagion.prepare(w,'a','b',API))
        w['actors']['b']['location']='x';w['actors']['b']['alive']=False;self.assertIsNone(contagion.prepare(w,'a','b',API))
        with self.assertRaises(ValueError):contagion.configure(w,.2)

    def test_engine_exchange_hook(self):
        w=engine.init(42,44,'full');engine.begin(w)
        w.update(emotion_version=1,affect_dynamics_version=1)
        a,b='01','02';w['actors'][a]['location']=w['actors'][b]['location']='リュセ市'
        w['affect_state']={a:dict(vector=dict(zip(affect.DIMS,affect.VECTORS['喜び'])),
                                  last_period=w['period'],recent=['test:a'])}
        contagion.configure(w,.3)
        test=copy.deepcopy(w);contagion.configure(test,0)
        untouched=copy.deepcopy(test)
        rejected=copy.deepcopy(w)
        # A fixed partner and draw isolate the exchange hook; suppress unrelated
        # emotion sampling and trading effects in this test.
        class Draw:
            def random(self):return 0.
        class Rejected:
            def random(self):return 1.
        with patch.object(engine,'partner',return_value=(b,True)), \
             patch.object(engine.emotions,'observe'), patch.object(engine.cm,'contact'), \
             patch.object(engine.soc,'bargain'), patch.object(engine,'first_random',return_value=0.):
            self.assertEqual(engine.exchange(w,a,'social',Draw()),b)
            self.assertEqual(engine.exchange(test,a,'social',Draw()),b)
            self.assertEqual(engine.exchange(untouched,a,'social',Draw()),b)
            self.assertIsNone(engine.exchange(rejected,a,'social',Rejected()))
        rows=[x for x in w['events'] if x['kind']=='affect_contagion']
        self.assertEqual(len(rows),1)
        self.assertTrue(any(x['kind']=='exchange' and x['id']==rows[0]['exchange'] for x in w['events']))
        self.assertEqual(test,untouched)
        self.assertFalse(any(x['kind']=='affect_contagion' for x in rejected['events']))


if __name__=='__main__':unittest.main()
