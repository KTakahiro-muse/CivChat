"""I4: phenomena cold separation (extinct records in a side file).

Acceptance coverage, U19-i design section 5: condition 2 (restore
digest), condition 4 (observation outputs), condition 5 (advance
candidate set and rng consumption, on/off), condition 6 (read/commit
round trips, fork sharing and isolation).  The fixture world follows
test_v59's shape.
"""
import copy,json,tempfile,unittest
from pathlib import Path
import engine as e,phenomena as ph
import chunk_storage,storage_profile
from fast_storage import dumps,loads


def digest(obj):
    return storage_profile.logical_digest(obj)


def materialized(w):
    s=ph.state(w)
    items=s['items']
    if isinstance(items,ph.ColdItems):items=items.materialize()
    return {**s,'items':items}


class ColdCase(unittest.TestCase):
    def setUp(self):
        ph.set_cold_enabled(True)

    def tearDown(self):
        ph.set_cold_enabled(None)

    def world(self):
        w=e.init(42,44);w['social_dynamics_version']=1;e.begin(w)
        ids=[k for k,a in w['actors'].items() if e.live(a) and a['type']=='person']
        a=ids[0];b=next(k for k in ids[1:] if w['actors'][k]['location']==w['actors'][a]['location'])
        e.relation(w,a,b)['trust']=.95;e.relation(w,b,a)['trust']=.95
        return w,a,b

    def fixture(self):
        """One active, one dormant, one extinct phenomenon."""
        w,a,b=self.world()
        f_active=ph.seed(w,a,'latent','src-active',{'social':1},.2)
        f_dormant=ph.seed(w,b,'latent','src-dormant',{'drive':1},.2)
        f_extinct=ph.seed(w,a,'affect','src-extinct',{'social':.5},.2)
        s=ph.state(w)
        q=s['items'][f_dormant];q['status']='dormant';q['dormant_since']=1
        q=s['items'][f_extinct];q['status']='extinct';q['members']={}
        s['active'].remove(f_extinct)
        for k in list(s['index']):
            if f_extinct in s['index'][k]:s['index'][k].remove(f_extinct)
        ph.audit(w)
        return w,a,b,(f_active,f_dormant,f_extinct)

    def split(self,w,folder):
        state={'phenomena':copy.deepcopy(ph.state(w))}
        return ph.split_cold(folder,state)

    def restored(self,state,folder):
        w={'phenomena':loads(dumps(state['phenomena'])),
           'social_dynamics_version':1,'actors':{},'period':0}
        return ph.restore_cold(folder,w)

    # Condition 2: materialized digest is identical across the split.
    def test_restore_digest_fixture(self):
        w,a,b,fids=self.fixture()
        before=digest(materialized(w))
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp)
            state=self.split(w,folder)
            items=state['phenomena']['items']
            self.assertIn(ph.COLD_KEY,items)
            self.assertEqual(items[ph.COLD_KEY]['count'],1)
            self.assertNotIn(fids[2],items)
            self.assertTrue((folder/(ph.COLD_FILE+'.chunks')).is_file())
            v=self.restored(state,folder)
            items=ph.state(v)['items']
            self.assertIsInstance(items,ph.ColdItems)
            self.assertEqual(len(items),3)
            self.assertEqual(len(items.cold),1)
            self.assertEqual(items.resident.keys(),
                             {fids[0],fids[1]})
            self.assertEqual(digest(materialized(v)),before)

    def test_no_extinct_no_split(self):
        w,a,b=self.world()
        ph.seed(w,a,'latent','only-active',{'social':1},.2)
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp)
            state=self.split(w,folder)
            self.assertNotIn(ph.COLD_KEY,state['phenomena']['items'])
            self.assertFalse((folder/(ph.COLD_FILE+'.chunks')).exists())

    # Condition 2/6: flag off restores the conventional plain dict, and
    # a flag-off commit of a proxied world saves the conventional form.
    def test_flag_off_materializes_and_saves_conventional(self):
        w,a,b,fids=self.fixture()
        before=digest(materialized(w))
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp)
            state=self.split(w,folder)
            ph.set_cold_enabled(False)
            v=self.restored(state,folder)
            items=ph.state(v)['items']
            self.assertIs(type(items),dict)
            self.assertEqual(digest(materialized(v)),before)
            out=ph.split_cold(folder,{'phenomena':ph.state(v)})
            self.assertNotIn(ph.COLD_KEY,out['phenomena']['items'])
            self.assertEqual(len(out['phenomena']['items']),3)

    # Condition 4: observation outputs are byte-identical on/off.
    def test_observation_outputs_equal(self):
        w,a,b,fids=self.fixture()
        s=ph.state(w)
        s['history'].append(dict(period=1,active=1,dormant=1,created=3,largest=1,affected=1))
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp)
            state=self.split(w,folder)
            on=self.restored(state,folder)
            ph.set_cold_enabled(False)
            off=self.restored(state,folder)
            ph.set_cold_enabled(True)
            def outputs(x):
                st=ph.state(x)
                rows=[{k:q[k] for k in ('id','origin','source','channel','strength','attention','status','peak','peak_members','cycles','history')}|{'members':len(q['members'])}
                      for q in sorted(st['items'].values(),key=lambda q:(q['peak_members'],q['peak'],q['id']),reverse=True)]
                return json.dumps(dict(
                    context=ph.context(x,a),
                    summary=ph.summary(x),
                    largest_ever=max((q['peak_members'] for q in st['items'].values()),default=0),
                    rows=rows),sort_keys=True,ensure_ascii=False)
            self.assertEqual(outputs(on),outputs(off))

    # Condition 5 (fixture): the advance candidate set and the whole
    # trajectory (state digest + event digest) are identical on/off,
    # including the period in which a resident record goes extinct and
    # stays resident until the commit boundary.
    def test_advance_equivalence_and_candidates(self):
        w,a,b,fids=self.fixture()
        plain=copy.deepcopy(w)
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp)
            state=self.split(w,folder)
            proxy={'phenomena':loads(dumps(state['phenomena'])),
                   'social_dynamics_version':1,'actors':w['actors'],
                   'period':w['period'],'events':[],'event_counts':{}}
            ph.restore_cold(folder,proxy)
            # Give the proxy world the same remaining state advance reads.
            for key in w:
                if key not in proxy:proxy[key]=copy.deepcopy(w[key])
            proxy['events']=[];plain['events']=[]
            seen=[]
            for x in (plain,proxy):
                candidates=[]
                for _ in range(3):
                    s=ph.state(x)
                    candidates.append(sorted(set(s['active'])|set(s['pending'])))
                    ph.contact(x,a,b,'social',e);ph.advance(x,e);x['period']+=1
                seen.append(candidates)
            self.assertEqual(seen[0],seen[1])
            self.assertEqual(digest(materialized(plain)),digest(materialized(proxy)))
            self.assertEqual(digest(plain['events']),digest(proxy['events']))
            ph.audit(proxy)

    # Condition 5 (F0 shape, small): engine.step drive with a mid-run
    # commit-boundary round trip keeps world and event digests.
    def test_step_drive_roundtrip_equivalence(self):
        def drive(roundtrip):
            w=e.init(40001,44,'full');w['social_dynamics_version']=1
            p=None
            for i in range(8):
                p,ok=e.step(w,p);self.assertTrue(ok)
                if roundtrip and i==3:
                    with tempfile.TemporaryDirectory() as temp:
                        folder=Path(temp)
                        state={'phenomena':copy.deepcopy(ph.state(w))}
                        out=ph.split_cold(folder,state)
                        if ph.COLD_KEY in out['phenomena']['items']:
                            holder={'phenomena':loads(dumps(out['phenomena']))}
                            ph.restore_cold(folder,holder)
                            w['phenomena']=holder['phenomena']
            return w
        a=drive(False);b=drive(True)
        self.assertEqual(digest(materialized(b)),digest(materialized(a)))
        self.assertEqual(digest(b['events']),digest(a['events']))

    # Condition 6: read -> commit -> read keeps the digest, and the
    # second commit reuses the cold entry bytes verbatim (the restored
    # stream is byte-identical although nothing cold was touched).
    def test_read_commit_read_roundtrip(self):
        w,a,b,fids=self.fixture()
        before=digest(materialized(w))
        with tempfile.TemporaryDirectory() as temp:
            first=Path(temp)/'one';first.mkdir()
            second=Path(temp)/'two';second.mkdir()
            state=self.split(w,first)
            v=self.restored(state,first)
            out=ph.split_cold(second,{'phenomena':ph.state(v)})
            self.assertEqual(chunk_storage.read(first/ph.COLD_FILE),
                             chunk_storage.read(second/ph.COLD_FILE))
            v2=self.restored(out,second)
            self.assertEqual(digest(materialized(v2)),before)

    # Condition 6: fork shares the cold chunks through referenced_keys,
    # and work on the fork side does not leak into the source side.
    def test_fork_sharing_and_isolation(self):
        import play
        w=e.init(40001,120)
        w.update(request=None,choices=[],reports=[],responses=[],runner='CivChatLive1')
        p=play.advance(w,None,None,'host')
        w['social_dynamics_version']=1
        ids=[k for k,x in w['actors'].items() if e.live(x) and x['type']=='person']
        f_live=ph.seed(w,ids[0],'latent','fork-live',{'social':1},.2)
        f_cold=ph.seed(w,ids[1],'latent','fork-cold',{'drive':1},.2)
        s=ph.state(w);q=s['items'][f_cold];q['status']='extinct';q['members']={}
        s['active'].remove(f_cold)
        for k in list(s['index']):
            if f_cold in s['index'][k]:s['index'][k].remove(f_cold)
        before=digest(materialized(w))
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)/'src';root.mkdir()
            play.commit(root,w,p)
            name=(root/'LATEST').read_text().strip()
            cold_info=chunk_storage.manifest(root/name/ph.COLD_FILE)
            keys=chunk_storage.referenced_keys(root,name)
            self.assertTrue(all(k in keys for k in cold_info['chunks']))
            dest=Path(temp)/'fork';dest.mkdir()
            (dest/'LATEST').write_text(name)
            (dest/name).mkdir()
            import shutil
            for f in (root/name).iterdir():shutil.copy2(f,dest/name/f.name)
            chunk_storage.fork_chunks(root,dest,name)
            v,q=play.read(dest)
            self.assertEqual(digest(materialized(v)),before)
            # Annotate on the fork side: promotion is local to the fork.
            ph.annotate(v,f_cold,'fork-side note')
            self.assertIn('annotation',ph.state(v)['items'][f_cold])
            src,q=play.read(root)
            self.assertNotIn('annotation',ph.state(src)['items'][f_cold])
            self.assertEqual(digest(materialized(src)),before)

    # Design 4.2: annotate promotes a cold record to resident, and the
    # promoted record is saved resident, not returned to the cold side.
    def test_annotate_promotes_cold(self):
        w,a,b,fids=self.fixture()
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp)
            state=self.split(w,folder)
            v=self.restored(state,folder)
            items=ph.state(v)['items']
            ph.annotate(v,fids[2],'later interpretation')
            self.assertIn(fids[2],items.resident)
            self.assertNotIn(fids[2],items.cold)
            self.assertEqual(items[fids[2]]['annotation']['text'],'later interpretation')
            with self.assertRaises(ValueError):ph.annotate(v,fids[2],'rewrite')
            out=ph.split_cold(folder,{'phenomena':ph.state(v)})
            self.assertIn(fids[2],out['phenomena']['items'])
            self.assertNotIn(ph.COLD_KEY,out['phenomena']['items'])

    # Cold records are immutable in storage: mutating a cached parse
    # does not reach the next commit (entries are reused verbatim).
    def test_cached_mutation_does_not_reach_storage(self):
        w,a,b,fids=self.fixture()
        original=ph.state(w)['items'][fids[2]]['strength']
        with tempfile.TemporaryDirectory() as temp:
            first=Path(temp)/'one';first.mkdir()
            second=Path(temp)/'two';second.mkdir()
            state=self.split(w,first)
            v=self.restored(state,first)
            ph.state(v)['items'][fids[2]]['strength']=.999
            out=ph.split_cold(second,{'phenomena':ph.state(v)})
            v2=self.restored(out,second)
            self.assertEqual(ph.state(v2)['items'][fids[2]]['strength'],original)

    # A latent cause pointing at a cold (extinct) record seeds a new
    # phenomenon instead of reviving the cold one (design 4.2).
    def test_latent_source_does_not_revive_cold(self):
        w,a,b,fids=self.fixture()
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp)
            state=self.split(w,folder)
            v=self.restored(state,folder)
            for key in w:
                if key not in v:v[key]=copy.deepcopy(w[key])
            s=ph.state(v)
            row=dict(actor=a,id='L-new',entity='U-cold',magnitude=.5,
                     effects=[dict(channel='hours',before=10,after=20)])
            s.setdefault('latent_causes',{})['U-cold|hours|1']=fids[2]
            ph.latent_source(v,row,e)
            self.assertEqual(ph.state(v)['items'][fids[2]]['status'],'extinct')
            self.assertNotIn(fids[2],ph.state(v)['active'])


if __name__=='__main__':
    unittest.main()
