"""Sparse, optional promotion of persistent interactions into ordinary phenomena."""
import structural_evolution as se

VERSION=1
MIN_SEASONS=3
MAX_CANDIDATES=2048
MAX_ROOTS=8
MAX_LEVEL=4

def enabled(w):
    return w.get('relational_emergence',{}).get('version')==VERSION

def configure(w):
    se.configure(w)
    if not enabled(w):
        w['relational_emergence']=dict(version=VERSION,candidates={},nodes={})

def direction(value):
    return 'compete' if value<-.005 else 'reinforce' if value>.005 else 'coexist'

def live_node(w,s,key):
    fid=w['relational_emergence']['nodes'].get(key)
    return fid if fid and s['items'][fid]['status']!='extinct' else None

def observe(w,s,key,value,n,p,witnesses):
    """One update per evaluated local pair per season, not per contact."""
    if not witnesses:return
    state=w['relational_emergence']
    fid=live_node(w,s,key)
    if fid:
        # The independent process has its own activity and propagation.
        # No automatic reinforcement from this observation, nor duplicate node.
        s['items'][fid]['relation']['last_parent_contact']=p
        return
    records=state['candidates'];kind=direction(value)
    prior=records.get(key)
    if prior and prior['last']==p:return
    evidence=dict(period=p,contacts=n,witnesses=list(witnesses),effect=round(value,6))
    if prior and prior['last']==p-1 and prior['direction']==kind:
        prior.update(last=p,streak=prior['streak']+1,
                     contacts=prior['contacts']+n,witnesses=list(witnesses),evidence=(prior['evidence']+[evidence])[-MIN_SEASONS:])
    else:
        records[key]=dict(first=p,last=p,streak=1,direction=kind,contacts=n,witnesses=list(witnesses),evidence=[evidence])

def ancestry(items,fid):
    """Bounded traversal of earlier lineage; no recursive self amplification."""
    roots=set();stack=[(fid,0)];visits=0;level=0
    while stack:
        node,depth=stack.pop();visits+=1
        level=max(level,depth)
        if depth>MAX_LEVEL or visits>64:return None
        q=items[node];r=q.get('relation')
        if r:
            roots.update(r['roots']);level=max(level,depth+r['level'])
        elif q.get('parents'):
            stack.extend((parent,depth+1) for parent in q['parents'])
        else:roots.add(node)
        if len(roots)>MAX_ROOTS or level>MAX_LEVEL:return None
    return roots,level

def materialize(w,s,p,api,seed,active,next_index):
    state=w['relational_emergence'];records=state['candidates'];items=s['items']
    counts=dict(tracked=0,formed=0,reused=0,reinforce=0,compete=0,coexist=0)
    for key,row in sorted(records.items()):
        if p-row['last']>=2:
            del records[key];continue
        if row['last']!=p or row['streak']<MIN_SEASONS:continue
        x,y=key.split('|')
        a,b=items[x],items[y]
        if a['status']!='active' or b['status']!='active':continue
        pair=sorted(k for k in set(row['witnesses']) if k in a['members'] and k in b['members'] and api.live(w['actors'][k]))
        if len(pair)<2:continue
        left,right=ancestry(items,x),ancestry(items,y)
        if not left or not right:del records[key];continue
        lx,ll=left;rx,rl=right;roots=sorted(lx|rx);level=max(ll,rl)+1
        # A phenomenon and its own ancestor are not a novel independent system.
        if lx<=rx or rx<=lx or len(roots)>MAX_ROOTS or level>MAX_LEVEL:
            del records[key];continue
        kind=row['direction']
        previous=state['nodes'].get(key)
        derived=s.get('derived',{}).get(key)
        reused=bool(derived and items[derived]['status']!='extinct'
                    and not items[derived].get('relation'))
        if reused:
            fid=derived;q=items[fid]
            # Reuse the same entity; current witnesses may join it once.
            amp=min(.20,(a['strength']+b['strength'])/4)
            if amp<.025:continue
            for k in pair:
                if k not in q['members']:
                    q['members'][k]=dict(weight=amp,stance=1.,last=p)
                    next_index[k].append(fid)
            q['peak_members']=max(q['peak_members'],len(q['members']))
            if q['status']=='dormant':
                q['strength']=max(q['strength'],amp);q['attention']=max(q['attention'],amp)
                q['peak']=max(q['peak'],q['strength']);q['status']='active'
                q['dormant_since']=None;q['cycles']+=1
                api.log(w,'phenomenon_revived',phenomenon=fid,strength=q['strength'],members=len(q['members']))
            if fid not in active:active.append(fid)
        else:
            amp=min(.20,(a['strength']+b['strength'])/4)
            if amp<.025:continue
            vec={d:(a['vector'][d]+b['vector'][d])/2 for d in a['vector']}
            if kind=='compete':
                # Attention to opposition, not automatic endorsement of a side.
                vec['friction']=max(-1.,min(1.,vec['friction']+.30))
            fid=seed(w,pair[0],'relation',key+':'+str(p),vec,amp)
            q=items[fid];q['parents']=[x,y];q['related']=[x,y]
            for k in pair:
                q['members'][k]=dict(weight=amp,stance=1.,last=p)
                next_index[k].append(fid)
            q['peak_members']=len(pair);active.append(fid)
        q['relation']=dict(direction=kind,first=row['first'],formed=p,
                           observations=row['streak'],contacts=row['contacts'],
                           parents=[x,y],roots=roots,level=level,witnesses=pair,
                           last_parent_contact=p,name=None,evidence=row['evidence'])
        if previous:q['relation']['predecessor']=previous
        state['nodes'][key]=fid
        if kind=='reinforce':s.setdefault('derived',{})[key]=fid
        del records[key]
        counts['formed']+=1;counts[kind]+=1;counts['reused']+=int(reused)
        api.log(w,'phenomenon_relation_formed',phenomenon=fid,parents=[x,y],direction=kind,
                first=row['first'],observations=row['streak'],contacts=row['contacts'],
                witnesses=pair,level=level,reused=reused,predecessor=previous,evidence=row['evidence'])
    if len(records)>MAX_CANDIDATES:
        # Only the unresolved, live working set is bounded. Formed history
        # and the phenomenon definitions remain available.
        ranked=sorted(records,key=lambda k:(records[k]['streak'],records[k]['last'],records[k]['contacts'],k),reverse=True)
        for key in ranked[MAX_CANDIDATES:]:del records[key]
    counts['tracked']=len(records)
    counts['active']=sum('relation' in items[fid] and items[fid]['status']=='active' for fid in active)
    return counts

def maybe_name(w,q,new_members,api,p):
    """Name at actual subsequent diffusion, never at the moment of creation."""
    r=q.get('relation')
    if not r or r['name'] or p<=r['formed'] or not new_members:return
    import names,naming,naming_rules
    for k in sorted(new_members):
        region=w['actors'][k].get('identity',{}).get('culture')
        if region not in names.LIB['regions']:continue
        table=naming.table(w,region,names.LIB['regions'][region])
        r['name']=naming_rules.coin(names.LIB,region,api.rng(w,'relation-name:'+q['id']+':'+k),table)
        r['named_period']=p
        api.log(w,'phenomenon_relation_named',actor=k,phenomenon=q['id'],name=r['name'],region=region)
        return

def audit(w,s):
    if not enabled(w):return
    state=w['relational_emergence'];items=s['items']
    assert len(state['candidates'])<=MAX_CANDIDATES
    for key,fid in state['nodes'].items():
        q=items[fid];r=q['relation']
        assert key=='|'.join(sorted(r['parents']))
        assert r['observations']>=MIN_SEASONS and 1<=r['level']<=MAX_LEVEL
        assert 2<=len(r['roots'])<=MAX_ROOTS and len(set(r['roots']))==len(r['roots'])
        assert len(r['witnesses'])>=2 and all(x in items for x in r['parents']+r['roots'])
        assert len(r['evidence'])==MIN_SEASONS and r['evidence'][-1]['period']==r['formed']
