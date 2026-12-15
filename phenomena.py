"""v5.9: sparse, reversible collective dynamics; no semantic inference.
A phenomenon is an observed source plus a changing distribution of attention.
Only real accepted contacts transmit it. Opposed participants retain their stance.
"""
import math
import structural_evolution as se
import relational_emergence as re
from collections import defaultdict
from hashlib import sha256

DIMS=('social','drive','explore','focus','caution','rest','friction')
ZERO={d:0. for d in DIMS}

def enabled(w): return w.get('social_dynamics_version',0)>=1

def state(w):
    try:return w['phenomena']
    except KeyError:return w.setdefault('phenomena',dict(items={},active=[],index={},pending={},bias={},links={},history=[],serial=0))

def unit(x):return max(0.,min(1.,x))
def signed(x):return max(-1.,min(1.,x))

def seed(w,actor,origin,source,vector,amplitude,*,channel=None,identity=None):
    if not enabled(w) or actor not in w['actors'] or amplitude<=0:return None
    s=state(w); token=str(source)
    # Source identity is stable across replay, independent of event sequencing.
    fid='P'+sha256((origin+':'+actor+':'+str(source if identity is None else identity)).encode()).hexdigest()[:20]
    if fid in s['items']:return fid
    a=unit(amplitude); p=w['period']+1
    q=dict(id=fid,source=token,origin=origin,channel=channel,vector={d:signed(vector.get(d,0)) for d in DIMS},
           born=p,site=w['actors'][actor]['location'],strength=a,peak=a,attention=a,fatigue=0.,
           members={actor:dict(weight=a,stance=1.,last=p)},peak_members=1,status='active',last=p,
           dormant_since=None,cycles=0,related=[],history=[])
    s['items'][fid]=q;s['active'].append(fid)
    s['index'].setdefault(actor,[]).append(fid)
    return fid

def affect_source(w,row,coeff,api):
    if not enabled(w):return
    k=row['actor'];key=row.get('draw_key',row['id'])
    draw=getattr(api,'first_random',None)
    trial=draw(w,'phenomenon-affect:'+str(key)) if draw else getattr(api,'quick_rng',api.rng)(w,'phenomenon-affect:'+str(key)).random()
    # Most emotions remain individual episodes. Both tiny and strong emotions
    # may seed social processes; intensity is not a destiny or size selection.
    if trial<.012+.055*row['intensity']:
        scale=.025+.18*row['intensity']
        fid=seed(w,k,'affect',key,dict(zip(DIMS,coeff)),scale,channel=row.get('attributed_to'))
        if fid:api.log(w,'phenomenon_seed',actor=k,phenomenon=fid,source=row['id'],origin='affect')

def latent_source(w,row,api):
    if not enabled(w):return
    effects=row.get('effects',[])
    if not effects:return
    # Preserve the underlying channel and recorded direction; no narrative set.
    e=effects[0];ch=e['channel'];delta=e.get('after',0)-e.get('before',0)
    if ch=='cash':delta=1 if e.get('payee')==row['actor'] else -1
    sign=1 if delta>0 else -1 if delta<0 else 0
    if not sign:return
    vector={
       'hours':{'drive':.5,'rest':-.25},'cash':{'caution':-.5,'drive':.2},
       'trust':{'social':.65,'friction':-.45},'preference':{'explore':.45},
       'need':{'drive':.25,'rest':-.2}
    }.get(ch,{})
    amplitude=max(.015,min(.25,row['magnitude']*.4))
    # Repeated effects of the same unresolved source can nourish one process.
    # Opposite or different channels remain separate so no cause is fabricated.
    shared=row.get('entity');s=state(w);causes=s.setdefault('latent_causes',{})
    cause=(str(shared)+'|'+ch+'|'+str(sign)) if shared else None
    fid=causes.get(cause) if cause else None
    if fid and s['items'][fid]['status']!='extinct':
        q=s['items'][fid];k=row['actor'];m=q['members'].setdefault(k,dict(weight=0.,stance=1.,last=w['period']+1))
        m['weight']=unit(m['weight']+amplitude);m['last']=w['period']+1
        q['strength']=unit(q['strength']+amplitude*.6);q['attention']=unit(q['attention']+amplitude*.3)
        if q['status']=='dormant' and q['strength']>=.025:
            q['status']='active';q['cycles']+=1;q['dormant_since']=None
            api.log(w,'phenomenon_revived',phenomenon=fid,strength=q['strength'],members=len(q['members']))
        ids=s['index'].setdefault(k,[])
        if fid not in ids:ids.append(fid)
        api.log(w,'phenomenon_reinforced',actor=k,phenomenon=fid,source=row['id'],origin='latent')
    else:
        fid=seed(w,row['actor'],'latent',row['id'],{d:sign*v for d,v in vector.items()},amplitude,channel=ch)
        if fid:
            if cause:causes[cause]=fid
            api.log(w,'phenomenon_seed',actor=row['actor'],phenomenon=fid,source=row['id'],origin='latent')

def contact(w,a,b,kind,api):
    if not enabled(w):return
    s=state(w);p=w['period']+1
    pending=s['pending'];fast=getattr(api,'quick_rng',api.rng)
    draw=getattr(api,'first_random',None) or (lambda w,key:fast(w,key).random())
    # The index is sparse and only carries active or recently dormant sources.
    for src,dst in ((a,b),(b,a)):
        rel=w['ties'].get(dst+':'+src,{})
        trust=rel.get('trust',.35)
        for fid in s['index'].get(src,()):
            q=s['items'][fid];member=q['members'].get(src)
            if not member or member['weight']<.02 or q['status']=='extinct':continue
            # A dormant topic can recur after actual contacts, not by global redraw.
            slot=pending.get(fid,{}).get(dst,{})
            if src in slot or len(slot)>=6:continue
            if q['status']=='dormant' and draw(w,f'recall:{p}:{fid}:{src}:{dst}')>.045:continue
            slot=pending.setdefault(fid,{}).setdefault(dst,{})
            value=member['weight']*(.25+.75*trust)*max(.15,q['attention'])
            slot[src]=round(value*member['stance'],6)
    # Overlap of actually shared topics is a possible interaction, rather than
    # arbitrary merging of two unrelated stories.
    measured=se.enabled(w)
    common=[f for f in s['index'].get(a,()) if f in s['index'].get(b,()) and s['items'][f]['status']=='active']
    if measured and len(common)>6:
        # Include exploratory slots in the six-way comparison. Alternate the tail
        # each season without an extra random draw on every contact.
        tail=common[4:]
        offset=(p+sum(map(ord,a+b)))%max(1,len(tail))
        common=common[:4]+(tail[offset:]+tail[:offset])[:2]
    else:common=common[:6]
    if se.metrics_enabled(w) and len(common)>1:s['pair_contacts']=s.get('pair_contacts',0)+len(common)*(len(common)-1)//2
    witnesses=s.setdefault('link_witnesses',{}) if re.enabled(w) and len(common)>1 else None
    ordered=sorted(common)
    for i,x in enumerate(ordered):
        for y in ordered[i+1:]:
            key=x+'|'+y;n=s['links'].get(key,0);s['links'][key]=min(20,n+1)
            if witnesses is not None and not n:witnesses[key]=[a,b]

def institution_support(w,g,rid,paid,transfers,distributed,log):
    """Actual institution participation can sustain its originating phenomenon.
    Do not enroll unrelated members or revive a source from bookkeeping alone.
    """
    if not se.enabled(w) or not (transfers or distributed):return
    fid=g.get('phenomenon')
    if not fid:return
    s=state(w);q=s['items'].get(fid)
    if not q or q['status']=='extinct':return
    holders=[k for k in paid if k in q['members']]
    if not holders:return
    p=w['period']+1;support=min(.06,.012*len(holders))
    q['strength']=unit(q['strength']+support)
    q['attention']=unit(q['attention']+support*.5)
    for k in holders:
        m=q['members'][k];m['weight']=unit(m['weight']+.025);m['last']=p
    if q['status']=='dormant' and q['strength']>=.025:
        q['status']='active';q['dormant_since']=None;q['cycles']+=1
        if fid not in s['active']:s['active'].append(fid)
        log(w,'phenomenon_revived',phenomenon=fid,strength=q['strength'],members=len(q['members']))
    log(w,'phenomenon_institution_supported',phenomenon=fid,institution=rid,participants=len(holders),support=support)

def bias(w,k):
    if not enabled(w):return ZERO
    return state(w)['bias'].get(k,ZERO)

def advance(w,api):
    if not enabled(w):return
    s=state(w);p=w['period']+1
    items=s['items'];pending=s['pending']; next_index=defaultdict(list)
    # Actual contacts are sufficient to awaken dormant phenomena. Old inactive
    # histories are kept but not stepped indefinitely.
    candidates=sorted(set(s['active'])|set(pending))
    old_strength={fid:items[fid]['strength'] for fid in candidates}
    interaction=defaultdict(float);derivations=[]
    measured=se.enabled(w);collect=se.metrics_enabled(w);relational=re.enabled(w)
    witnesses=s.pop('link_witnesses',{}) if relational else {}
    counts=dict(potential_pairs=len(s['links']),contacts=s.pop('pair_contacts',0),evaluated_pairs=0,new_pairs=0,recurring_pairs=0,reinforce=0,compete=0,coexist=0,compound=0,compound_reinforced=0,split=0) if collect else None
    for key,n in sorted(s['links'].items()):
        x,y=key.split('|')
        if n<2 or x not in old_strength or y not in old_strength:continue
        a,b=items[x],items[y]
        av,bv=a['vector'],b['vector']
        dot=sum(av[d]*bv[d] for d in DIMS)
        v=max(-.12,min(.12,dot*.04*n))
        interaction[x]+=v*old_strength[y];interaction[y]+=v*old_strength[x]
        if collect:
            counts['evaluated_pairs']+=1
            counts['recurring_pairs' if y in a['related'] and x in b['related'] else 'new_pairs']+=1
            counts['reinforce' if v>0 else 'compete' if v<0 else 'coexist']+=1
        for q,other in ((a,y),(b,x)):
            if other not in q['related']:
                q['related'].append(other)
                api.log(w,'phenomenon_interaction',phenomenon=q['id'],other=other,interaction='reinforce' if v>0 else 'compete' if v<0 else 'coexist')
        if relational:
            re.observe(w,s,key,v,n,p,witnesses.get(key))
            # The materialized relation has its own causal dynamics. Do not
            # also create/reinforce a second compound for the same active pair.
            if re.live_node(w,s,key):continue
        # A genuinely shared contact pattern can produce a derivative process.
        # Sources survive separately; only overlapping members are initial adherents.
        derived=s.setdefault('derived',{})
        if v>0 and n>=4 and (measured or key not in derived):
            if measured and key in derived:
                existing=items[derived[key]]
                # Limit renewed interaction to a real shared contact pattern and
                # a cooldown; inactive historical processes are not stepped.
                if p-existing.get('last_compound_support',existing['born'])<4:continue
            pair=sorted(set(a['members'])&set(b['members']))
            if len(pair)>=3 and (api.first_random(w,f'phenomenon-compound:{p}:{key}') if hasattr(api,'first_random') else getattr(api,'quick_rng',api.rng)(w,f'phenomenon-compound:{p}:{key}').random())<.12:
                derivations.append((key,x,y,pair))
    active=[];biases=defaultdict(lambda:ZERO.copy())
    # No births or mortality occur inside this phase; phenomenon logs
    # do not dispatch actions or change actor liveness.
    actors=w['actors']; living={k for k,a in actors.items() if api.live(a)}
    for fid in candidates:
        q=items[fid];r=api.rng(w,f'phenomenon-step:{fid}:{p}')
        members=q['members']; exposures=pending.get(fid,{})
        was=q['status'];before=q['strength']
        inertia=.83 if q['fatigue']<.35 else .60
        for k in list(members):
            if k not in living:del members[k];continue
            m=members[k]
            # Existing attention can collapse; persistent histories and actual
            # reinforcement can sustain it. No fixed initial destiny.
            m['weight']*=inertia
        new=0; opposed=0; total_input=0.
        new_members=[] if relational and q.get('relation') and not q['relation']['name'] else None
        for k,senders in sorted(exposures.items()):
            if k not in living:continue
            support=sum(senders.values());absolute=sum(abs(v) for v in senders.values());total_input+=absolute
            a=actors[k]
            prior=members.get(k)
            # Contact multiplicity and individual threshold, not universal infection.
            threshold=(.025+.24*(1-a['preferences'].get('social',.5)))*r.uniform(.35,1.35)
            n_senders=len(senders)
            reinforcement=.09*n_senders+absolute*1.7+q['attention']*.15
            if not prior and (reinforcement<threshold or r.random()>min(.85,reinforcement)):continue
            if not prior:
                opposite=(r.random()<.12+.18*q['fatigue'])
                stance=(-1 if support>=0 else 1) if opposite else (1 if support>=0 else -1)
                prior=members[k]=dict(weight=.04,stance=float(stance),last=p);new+=1
                opposed+=int(stance<0)
                if new_members is not None:new_members.append(k)
            prior['weight']=unit(prior['weight']+.11*n_senders+absolute*.6);prior['last']=p
        for k in list(members):
            if members[k]['weight']<.012:del members[k]
        n=len(members);reinforcement=min(.30,total_input/max(1,n)*.65+new/max(4,n)*.13)
        shock=(r.uniform(-.28,.20) if r.random()<.055 else r.uniform(-.025,.025))
        # Successive contacts may raise attention and fatigue independently.
        attention=unit(.73*q['attention']+.27*reinforcement+.055*new/max(1,n)+shock*.35)
        fatigue=unit(.84*q['fatigue']+.16*q['attention']+.04*max(0,reinforcement-.15))
        strength=unit(before*(.80-.24*fatigue)+reinforcement+max(-.18,min(.18,interaction[fid]))+shock)
        if w.get('adaptive_version'):
            import dynamics
            strength=dynamics.response(r,before,reinforcement,fatigue,max(-.18,min(.18,interaction[fid])))
        if not n:strength=0.
        q.update(strength=strength,attention=attention,fatigue=fatigue,peak=max(q['peak'],strength),peak_members=max(q['peak_members'],n),last=p)
        if strength<.025 or not n:
            if was=='active':
                q['status']='dormant';q['dormant_since']=p
                api.log(w,'phenomenon_dormant',phenomenon=fid,before=before,after=strength,members=n)
            elif q['dormant_since'] is not None and p-q['dormant_since']>=8:
                q['status']='extinct';q['members']={};api.log(w,'phenomenon_extinct',phenomenon=fid);continue
        else:
            if was=='dormant':
                q['cycles']+=1;q['dormant_since']=None
                api.log(w,'phenomenon_revived',phenomenon=fid,strength=strength,members=n)
            q['status']='active'
        if before>=.025 and strength>=2*before:api.log(w,'phenomenon_surge',phenomenon=fid,before=before,after=strength,members=n)
        if before>=.12 and strength<=.4*before:api.log(w,'phenomenon_collapse',phenomenon=fid,before=before,after=strength,members=n)
        if new:api.log(w,'phenomenon_spread',phenomenon=fid,new=new,opposed=opposed,members=n)
        if new_members:re.maybe_name(w,q,new_members,api,p)
        q['history'].append(dict(period=p,strength=round(strength,5),attention=round(attention,5),members=n,new=new))
        active.append(fid)
        is_active=q['status']=='active';vector=q['vector']
        for k,m in members.items():
            next_index[k].append(fid)
            if is_active:
                # Temporary decision bias, not a transfer of the source event's
                # cash, time, property, or semantic identity.
                row=biases[k];stance=m['stance'];weight=m['weight']
                for d in DIMS:row[d]+=vector[d]*stance*weight*strength*.25
    # Materialize derivations after iterating the snapshot. Previous processes
    # are not retrospectively merged or relabeled; origins remain auditable.
    for key,x,y,pair in derivations:
        pair=[k for k in pair if k in living]
        if len(pair)<3:continue
        a,b=items[x],items[y]
        vec={d:(a['vector'][d]+b['vector'][d])/2 for d in DIMS}
        amplitude=min(.20,(a['strength']+b['strength'])/4)
        if amplitude<.025:continue
        previous=s['derived'].get(key)
        if measured and previous and items[previous]['status']!='extinct':
            q=items[previous];q['last_compound_support']=p
            q['strength']=unit(q['strength']+amplitude*.5);q['attention']=unit(q['attention']+amplitude*.3)
            if q['status']=='dormant' and q['strength']>=.025:
                q['status']='active';q['dormant_since']=None;q['cycles']+=1
                api.log(w,'phenomenon_revived',phenomenon=previous,strength=q['strength'],members=len(q['members']))
            for k in pair:
                m=q['members'].setdefault(k,dict(weight=0.,stance=1.,last=p))
                m['weight']=unit(m['weight']+amplitude);m['last']=p
                next_index[k].append(previous)
            q['peak_members']=max(q['peak_members'],len(q['members']));q['peak']=max(q['peak'],q['strength'])
            if previous not in active:active.append(previous)
            counts['compound_reinforced']+=1
            api.log(w,'phenomenon_compound_reinforced',phenomenon=previous,parents=[x,y],members=len(pair))
            continue
        source=key if not previous else key+':'+str(p)
        fid=seed(w,pair[0],'compound',source,vec,amplitude)
        q=items[fid];q['parents']=[x,y];q['related']=[x,y]
        if measured and previous:q['previous_compound']=previous
        for k in pair:
            q['members'][k]=dict(weight=amplitude,stance=1.,last=p)
            next_index[k].append(fid)
        q['peak_members']=len(pair)
        s['derived'][key]=fid;active.append(fid)
        api.log(w,'phenomenon_compound',phenomenon=fid,parents=[x,y],members=len(pair))
        if collect:counts['compound']+=1
    # A polarized process may split into distinct counter-processes. Move
    # opposing memberships rather than duplicate them. The original remains.
    for fid in candidates:
        q=items[fid]
        if q['status']!='active' or len(q['members'])<8:continue
        opponents=[k for k,m in q['members'].items() if m['stance']<0 and m['weight']>.12]
        if len(opponents)<3 or len(opponents)/len(q['members'])<.25:continue
        previous=s.setdefault('counterparts',{}).get(fid)
        if previous and not measured:continue
        if previous and (q.get('split_count',1)>=3 or p-q.get('last_split',items[previous]['born'])<8):continue
        if api.rng(w,f'phenomenon-split:{p}:{fid}').random()>.15:continue
        source=fid if not previous else fid+':'+str(p)
        new=seed(w,sorted(opponents)[0],'counterprocess',source,{d:-v for d,v in q['vector'].items()},max(.04,q['strength']*.6))
        child=items[new];child['parents']=[fid];child['related']=[fid]
        for k in opponents:
            m=q['members'].pop(k);child['members'][k]={**m,'stance':1.}
            if measured:next_index[k]=[f for f in next_index[k] if f!=fid]
            elif fid in next_index[k]:next_index[k].remove(fid)
            next_index[k].append(new)
        child['peak_members']=len(opponents);s['counterparts'][fid]=new;active.append(new)
        api.log(w,'phenomenon_split',phenomenon=fid,child=new,members=len(opponents))
        if collect:counts['split']+=1
        if measured:q['split_count']=q.get('split_count',int(bool(previous)))+1;q['last_split']=p
    relation_summary=re.materialize(w,s,p,api,seed,active,next_index) if relational else None
    # Attention competition: cap total influence; old sources remain retrievable.
    if measured:s['index']={k:se.attention_index(items,k,v,p,api,w) for k,v in next_index.items()}
    else:s['index']={k:sorted(v,key=lambda f:(items[f]['members'][k]['weight'],f),reverse=True)[:12] for k,v in next_index.items()}
    final_bias={}
    for k,v in biases.items():
        scale=max(1.,sum(abs(z) for z in v.values())/.8)
        final_bias[k]={d:max(-.35,min(.35,x/scale)) for d,x in v.items()}
    s['bias']=final_bias
    s['active']=active;s['pending']={};s['links']={}
    s['history'].append(dict(period=p,active=sum(items[f]['status']=='active' for f in active),dormant=sum(items[f]['status']=='dormant' for f in active),created=len(items),largest=max((len(items[f]['members']) for f in active),default=0),affected=len(biases)))
    if relational:s['history'][-1]['relations']=relation_summary
    if collect:s['history'][-1]['interactions']=counts
    if measured:api.log(w,'phenomenon_interaction_summary',**counts)

def summary(w):
    if not enabled(w):return {}
    s=state(w);return s['history'][-1] if s['history'] else {}

def annotate(w,fid,text):
    if not enabled(w) or fid not in state(w)['items']:raise ValueError('unknown phenomenon')
    if not isinstance(text,str) or not text.strip():raise ValueError('empty annotation')
    q=state(w)['items'][fid]
    if 'annotation' in q:raise ValueError('phenomenon already annotated')
    q['annotation']={'text':text,'period':w['period']}
def context(w,k,limit=6):
    if not enabled(w):return []
    s=state(w)
    return [{f:q[f] for f in ('id','origin','source','channel','strength','attention','status','peak','related')}|({'relation':{k:q['relation'][k] for k in ('direction','formed','level','name')} } if 'relation' in q else {})|{'member':q['members'][k].copy(),'participants':len(q['members'])}
            for fid in s['index'].get(k,[])[:limit] if (q:=s['items'][fid]) and k in q['members']]

def audit(w):
    if not enabled(w):return
    s=state(w);items=s['items']
    assert len(s['active'])==len(set(s['active']))
    assert all(f in items and items[f]['status']!='extinct' for f in s['active'])
    re.audit(w,s)
    for q in items.values():
        assert q['status'] in ('active','dormant','extinct')
        assert all(math.isfinite(q[k]) and 0<=q[k]<=1 for k in ('strength','attention','fatigue','peak'))
        assert all(k in w['actors'] and 0<=m['weight']<=1 and -1<=m['stance']<=1 for k,m in q['members'].items())
        if q['status']=='extinct':assert not q['members']
    for k,fs in s['index'].items():
        assert len(fs)==len(set(fs)) and all(k in items[f]['members'] for f in fs)
    for v in s['bias'].values():assert all(math.isfinite(x) and abs(x)<=.35 for x in v.values())
