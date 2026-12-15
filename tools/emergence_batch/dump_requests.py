"""全保留要請を1回で読む(読み取り専用)。使い方: python dump_requests.py RUN > requests.txt  (どこから実行しても可)"""
import os,sys;ROOT=os.path.abspath(os.path.join(os.path.dirname(__file__),'..','..'));sys.path.insert(0,ROOT);os.chdir(ROOT)
import sys,json
from pathlib import Path
import run
import innovation_selection as selection
w,_=run.load(Path(sys.argv[1]).resolve())
for q in w['requests']:
    if q['status'] not in('pending','ready_semantic'):continue
    v=q['view'];top=lambda d,n=5:{k:round(x,2) for k,x in sorted(d.items(),key=lambda t:-t[1])[:n]}
    L=v.get('life',{});cc=v.get('collective_context',{})
    extra={'known_concepts':v['known_concepts']} if 'known_concepts' in v else {}
    if 'functional_artifacts' in v:extra['functional_artifacts']=v['functional_artifacts']
    if selection.active(q):
        extra.update(stage='compile' if selection.selected(q) else 'propose',engine_materials=v['engine_materials']['items'],
                   instructions=selection.COMPILE if selection.selected(q) else selection.PROPOSE,
                   belief_details=L.get('belief_details',[]))
        if selection.selected(q):extra['selected_candidate']=selection.selected(q)
    if 'functional_artifacts' in v:
        import functional_culture as fc
        extra['instructions']=extra.get('instructions','')+' '+fc.INSTRUCTION

    if 'law_perception' in v:
        import world_laws
        extra['law_perception']=v['law_perception']
        extra['instructions']=extra.get('instructions','')+' '+world_laws.INSTRUCTION
    print(json.dumps(dict(id=q['id'],profile=v['profile'],name=v['name'],age=v.get('age'),job=v.get('occupation'),loc=v['location'],cash=v['cash'],origin=v['origin'],genius=v.get('genius_domain'),
      skills=top(v.get('skills',{}),4),prefs=top(v.get('preferences',{})),goal=L.get('goal'),values=top(L.get('values',{}),3),faith=L.get('faith'),knowledge=v['knowledge'],memories=v['memories'],
      objects=[o['topic'] for o in v.get('known_objects',[])],mining=v.get('mining_authorized'),contacts=[(c['occupation'],c['relationship']) for c in cc.get('known_contacts',[])],
      affect=[(r['emotion'],r['intensity']) for r in v.get('affect_records',[])],opportunity_evidence=v.get('opportunity_evidence'),provisional=q.get('provisional'),**extra),ensure_ascii=False))
