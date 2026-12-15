import time, pathlib, tempfile, play
root=pathlib.Path("run")
t=time.perf_counter(); w,p=play.read(root); print("old read",time.perf_counter()-t,flush=True)
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d)
 t=time.perf_counter();play.commit(d,w,p);print("compact commit",time.perf_counter()-t,flush=True)
 print("bytes",sum(f.stat().st_size for f in d.rglob("*") if f.is_file()),flush=True)
 t=time.perf_counter();w2,p2=play.read(d);print("compact read",time.perf_counter()-t,flush=True)
 assert w==w2 and p.events==p2.events and p._branches==p2._branches and p.audit()==p2.audit()
 assert all(p.rng[k].getstate()==p2.rng[k].getstate() for k in p.rng)
 print("roundtrip OK",flush=True)
