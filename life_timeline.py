"""Read-only personal timeline: profile, aspirations and life events of one actor.
Never writes to the save, so simulation output is unchanged."""
import json,sqlite3
from pathlib import Path
import event_journal,bereavement

KINDS=('marriage','birth','child_named','majority','adult_entry','death','inherit','child_bequest','travel',
       'faith_change','life_choice','institution_join','institution_leave','institution_founded',
       'create_object','sale','contract_issued','cut_expense','contract_defaulted','contract_paid',
       'mechanism_outcome','innovation_recorded_only','novelty_request','phenomenon_seed',
       'causal_outcome','culture_family','criterion_family','culture_norm_created','life_relationship','migration')
EMOTIONS=10  # strongest emotion records shown; the rest would bury the life events
WHO=('actor','peer','payer','payee')

def label(period):
    return f'Y{(period-1)//4+1}S{(period-1)%4+1}' if period>0 else 'Y0'

def profile(w,k):
    a=w['actors'][k];life=a.get('life') or {}
    return dict(id=k,name=a.get('name'),age=a.get('age'),alive=a.get('alive',True),occupation=a.get('occupation'),
                location=a.get('location'),profile=a.get('profile'),
                aspiration=dict(goal=life.get('goal'),values=life.get('values'),needs=life.get('needs')),
                preferences=dict(sorted(a.get('preferences',{}).items(),key=lambda x:-x[1])[:5]),
                cash=w.get('money',{}).get(k),finances=a.get('finances'),
                mourning=round(bereavement.level_of(w,k),2))

def rows(root,k,period=None):
    path=Path(root)/'events.sqlite'
    if not path.exists():return []
    with sqlite3.connect(f'file:{path}?mode=ro',uri=True) as db:
        chain,_=event_journal.lineage(db,(Path(root)/'LATEST').read_text().strip())
        from event_codec import decode
        def matches(payload, actor):
            text=decode(payload)
            # Most rows concern other people. An unescaped JSON string must
            # contain the literal actor ID, so only parse possible matches.
            if actor not in text and chr(92) not in text:
                return False
            event=json.loads(text)
            return any(event.get(f)==actor for f in WHO) or actor in (event.get('parents') or [])
        db.create_function('event_matches',2,matches)
        q=("SELECT payload FROM events WHERE segment=? AND CASE WHEN typeof(payload)='blob' THEN event_matches(payload,?) ELSE ("
           +' OR '.join(f"json_extract(payload,'$.{f}')=?" for f in WHO)
           +" OR EXISTS(SELECT 1 FROM json_each(payload,'$.parents') WHERE value=?)) END ORDER BY id")
        import event_subject_index
        indexed=event_subject_index.exists(db)
        out=[]
        for _,seg,_,_ in chain:
            rows=event_subject_index.rows(db,seg,k,period,root=root) if indexed else None
            if rows is None:
                import event_archive
                cold=event_archive.rows(root,db,seg)
                if cold is not None:rows=[json.loads(x[3]) for x in cold if matches(x[3],k)]
                else:rows=[json.loads(decode(r[0])) for r in db.execute(q,[seg,*[k]*(len(WHO)+2)])]
            out.extend(rows)
    return out if period is None else [e for e in out if e['period']<=period]

def timeline(w,k,events):
    """Chronological lines. Goal choices are listed only when the goal changes."""
    name=lambda x:(w['actors'].get(x) or {}).get('name',x) if isinstance(x,str) else x
    names={x['id']:x.get('name',x['id']) for x in w.get('innovations',[])}
    goal=None;lines=[];hours={}
    for e in events:
        kind=e['kind']
        if kind=='activity' and e.get('actor')==k:
            hours[e['activity']]=hours.get(e['activity'],0)+e.get('hours',0)
        if kind not in KINDS:continue
        if kind=='life_choice':
            if e['goal']==goal and not (e.get('decision_scores') and not e['success']):continue
            goal=e['goal']
        detail={f:name(v) for f,v in e.items() if f not in('id','period','kind','actor') and v is not None}
        if e.get('actor')!=k:detail['actor']=name(e.get('actor'))
        for f in ('innovation','mechanism'):  # hash IDs -> the innovation's own name
            if detail.get(f) in names:detail[f]=names[detail[f]]
        line=dict(period=e['period'],when=label(e['period']),kind=kind,detail=detail)
        if kind=='migration':line['text']=f"第{e['period']}期 {e.get('destination')}へ移住"
        lines.append(line)
    for r in sorted(w.get('emotion_records',{}).get(k,[]),key=lambda r:-r['intensity'])[:EMOTIONS]:
        lines.append(dict(period=r['period'],when=label(r['period']),kind='emotion',detail=dict(emotion=r['emotion'],intensity=r['intensity'],cause=r['context']['kind'])))
    lines.sort(key=lambda x:x['period'])  # stable: same-period order kept
    return lines,hours

def life(root,w,k,limit=100):
    if k not in w['actors']:raise ValueError('unknown actor')
    lines,hours=timeline(w,k,rows(root,k))
    return dict(profile=profile(w,k),activity_hours=dict(sorted(hours.items(),key=lambda x:-x[1])),
                timeline=lines[-limit:],omitted=max(0,len(lines)-limit))
