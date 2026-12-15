"""全保留要請を1回で読む(読み取り専用)。使い方: python dump_requests.py RUN > requests.txt  (どこから実行しても可)"""
import os,sys;ROOT=os.path.abspath(os.path.join(os.path.dirname(__file__),'..','..'));sys.path.insert(0,ROOT);os.chdir(ROOT)
import sys,json
from pathlib import Path
import run
w,_=run.load(Path(sys.argv[1]).resolve())
for q in w['requests']:
    if q['status'] not in('pending','ready_semantic'):continue
    v=q['view'];top=lambda d,n=5:{k:round(x,2) for k,x in sorted(d.items(),key=lambda t:-t[1])[:n]}
    L=v.get('life',{});cc=v.get('collective_context',{})
    print(json.dumps(dict(id=q['id'],profile=v['profile'],name=v['name'],age=v.get('age'),job=v.get('occupation'),loc=v['location'],cash=v['cash'],origin=v['origin'],genius=v.get('genius_domain'),
      skills=top(v.get('skills',{}),4),prefs=top(v.get('preferences',{})),goal=L.get('goal'),values=top(L.get('values',{}),3),faith=L.get('faith'),knowledge=v['knowledge'],memories=v['memories'],
      objects=[o['topic'] for o in v.get('known_objects',[])],mining=v.get('mining_authorized'),contacts=[(c['occupation'],c['relationship']) for c in cc.get('known_contacts',[])],
      affect=[(r['emotion'],r['intensity']) for r in v.get('affect_records',[])],opportunity_evidence=v.get('opportunity_evidence'),provisional=q.get('provisional')),ensure_ascii=False))
