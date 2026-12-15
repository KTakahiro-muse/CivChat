import argparse,json
from pathlib import Path
import play,latent,evolution
if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("id");ap.add_argument("--root",type=Path,default=Path("run"))
    ap.add_argument("--interpretation")
    a=ap.parse_args();
    if (a.root/"evolution_rules").is_dir():evolution.ROOT=a.root/"evolution_rules"
    w,p=play.read(a.root)
    if a.id.startswith('P'):
        import phenomena
        if a.id not in w.get('phenomena',{}).get('items',{}):ap.error('unknown phenomenon')
        print(json.dumps(w['phenomena']['items'][a.id],ensure_ascii=False,indent=2))
        if a.interpretation:
            import engine,event_journal
            with event_journal.Capture(a.root,w,engine) as journal:
                phenomena.annotate(w,a.id,a.interpretation)
                engine.log(w,'phenomenon_annotation',phenomenon=a.id,_period=w['period'])
                play.commit(a.root,w,p,journal)
        raise SystemExit(0)
    s=w.get("latent",{})
    rows=[x for x in s.get("events",[]) if x["id"]==a.id or x["entity"]==a.id]
    if not rows:ap.error("unknown ID")
    print(json.dumps(dict(events=rows,annotation=s["annotations"].get(a.id)),ensure_ascii=False,indent=2))
    if a.interpretation:
        import engine,event_journal
        with event_journal.Capture(a.root,w,engine) as journal:
            latent.annotate(w,a.id,a.interpretation);play.commit(a.root,w,p,journal)
