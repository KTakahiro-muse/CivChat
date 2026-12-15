"""Read-only life trajectory of one actor: where they were, goal changes, travel runs.
Usage: python tools/life_trajectory.py --run SAVE_DIR --actor ID
Event-derived columns (region from adult_entry/migration, city from travel origin) are kept
apart from the final profile, so a mismatch between them stays visible. Writes nothing."""
import argparse,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
import life_timeline as L

def trajectory(root,w,k):
    ev=L.rows(root,k);prof=L.profile(w,k)
    region=None;goal=None;trav=None;out=[]
    for e in ev:
        p=e['period'];kind=e['kind']
        if kind=='adult_entry' and e.get('actor')==k:
            region=e.get('region');out.append((p,'entry',f"region={region} age={e.get('age')}"))
        elif kind=='migration' and e.get('actor')==k:
            region=e.get('destination');out.append((p,'migration',f"{e.get('origin')} -> {e.get('destination')}"))
        elif kind=='life_choice' and e.get('actor')==k and e.get('goal')!=goal:
            goal=e['goal'];out.append((p,'goal',f"{goal} success={e.get('success')}"))
        elif kind=='travel' and e.get('actor')==k:
            key=(e.get('origin'),e.get('destination'))
            if key!=trav[0] if trav else True:
                trav=[key,p,p];out.append((p,'travel_route',f"{key[0]} -> {key[1]}"))
            else:trav[2]=p
        elif kind=='faith_change' and e.get('peer')==k:
            out.append((p,'faith',f"{e.get('previous')} -> {e.get('faith')}"))
    last_origin=trav[0][0] if trav else None
    return dict(actor=k,name=prof['name'],
        from_events=dict(region=region,travel_origin_city=last_origin,
                         timeline=[dict(period=p,when=L.label(p),kind=a,detail=d) for p,a,d in out]),
        from_profile=dict(location=prof['location'],occupation=prof['occupation'],
                          goal=prof['aspiration']['goal'],cash=prof['cash']),
        note='profile is the end-of-run snapshot only; occupation/location history is not recorded',
        city_mismatch=bool(last_origin and prof['location'] and last_origin!=prof['location']))

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--run',required=True);ap.add_argument('--actor',required=True)
    a=ap.parse_args();import run
    root=run.absolute(a.run);w,_=run.load(root)
    if a.actor not in w['actors']:sys.exit('unknown actor')
    print(json.dumps(trajectory(root,w,a.actor),ensure_ascii=False,indent=1))
