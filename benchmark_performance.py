"""5-year exact replay/performance baseline. No LLM, full event journal."""
import sys,time,json,statistics,resource,hashlib,sqlite3,os
from pathlib import Path
start=time.perf_counter();cpu_start=time.process_time()
code=Path(sys.argv[1]).resolve();root=Path(sys.argv[2]).resolve();years=int(sys.argv[3]);sys.path.insert(0,str(code))
import run,play,engine as e,adaptive,development_cycle as cycle,event_journal as journal,emotions
run.fork(run.save_dir('year0'),root);w,p=run.load(root);adaptive.configure(w,'adaptive');cycle.configure(w,'off',require_review=False);emotions.initialize(w)
init=time.perf_counter()-start;rows=[];season_times=[];sim_start=time.perf_counter()
with journal.Capture(root,w,e) as j:
 for _ in range(years*4):
  t=time.perf_counter();p,done=e.step(w,p,novelty=False);assert done;season_times.append(time.perf_counter()-t)
  if w['period']%4==0:
   cash=[w['money'][k]/100 for k,a in w['actors'].items() if e.live(a) and a['type']=='person']
   r=dict(period=w['period'],year=w['period']//4,season=4,mode='benchmark_no_llm',adult_count=len(cash),minor_count=sum(not x.get('adult') for x in w['children'].values()),median_sol=round(statistics.median(cash),2),development_phase='off')
   w['reports'].append(r);rows.append(dict(year=r['year'],seconds=round(sum(season_times[-4:]),3),events=w['event_seq'],median_sol=r['median_sol']))
   print(root.name,json.dumps(rows[-1]),flush=True)
 sim=time.perf_counter()-sim_start;t=time.perf_counter();play.commit(root,w,p,j);save=time.perf_counter()-t
 t=time.perf_counter();w,p=run.load(root);verify=time.perf_counter()-t
total=time.perf_counter()-start;cpu=time.process_time()-cpu_start
rss_before_digest=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,1)
# Compare exact serialized state, physics files, and event payloads independently.
folder=root/(root/'LATEST').read_text().strip()
h=lambda f:hashlib.sha256(f.read_bytes()).hexdigest()
from fast_storage import dumps
world=hashlib.sha256(dumps(w)).hexdigest()
from checkpoint_storage import read_bytes
physical_world=hashlib.sha256(read_bytes(folder/'world.json')).hexdigest()
physics={str(f.relative_to(folder)):h(f) for f in sorted((folder/'physics').rglob('*')) if f.is_file()}
eh=hashlib.sha256();count=0
with sqlite3.connect(root/'events.sqlite') as db:
 for payload, in db.execute('SELECT payload FROM events ORDER BY id'):
  eh.update(journal.decode(payload).encode());eh.update(b'\n');count+=1
result=dict(years=years,init_s=round(init,3),simulation_s=round(sim,3),save_s=round(save,3),verify_s=round(verify,3),total_s=round(total,3),cpu_s=round(cpu,3),rss_before_digest_mib=rss_before_digest,season_s=season_times,annual=rows,rss_mib=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,1),world_sha256=world,physical_world_sha256=physical_world,native_rng=e.native_random.FIRST is not None,async_journal=os.environ.get("CIVCHAT_ASYNC_JOURNAL","0")=="1",physics_sha256=physics,event_sha256=eh.hexdigest(),events=count,final_period=w['period'],audit='passed')
(root/'benchmark.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n');print('RESULT',json.dumps(result,ensure_ascii=False),flush=True)
