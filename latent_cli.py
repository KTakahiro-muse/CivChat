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
    s=w.get("latent",{})
    rows=[x for x in s.get("events",[]) if x["id"]==a.id or x["entity"]==a.id]
    if not rows:ap.error("unknown ID")
    print(json.dumps(dict(events=rows,annotation=s["annotations"].get(a.id)),ensure_ascii=False,indent=2))
    if a.interpretation:
        import engine,event_journal
        with event_journal.Capture(a.root,w,engine) as journal:
            latent.annotate(w,a.id,a.interpretation);play.commit(a.root,w,p,journal)
