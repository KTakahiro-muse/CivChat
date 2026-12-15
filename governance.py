"""Collective decisions and institutional life cycles. Funds never vanish."""
import institutions as inst
import phenomena

def enabled(w):return phenomena.enabled(w)
def settings(g):
    return g.setdefault('governance',{'join_trust':.45,'dues':g['dues'],'vote_threshold':.5,'practice':g.get('practice'),'mandate':g['kind']})

def propose(w,api,k,group,field,value,origin):
    if not enabled(w):return False
    g=w.get('institutions',{}).get(group)
    if not g or g.get('status','active')!='active' or k not in g['members']:return False
    if not valid(g,field,value):return False
    row=g.setdefault('motions',[])
    if any(x['status']=='pending' and x['field']==field and x['value']==value for x in row):return False
    row.append(dict(field=field,value=value,actor=k,origin=origin,period=w['period']+1,status='pending'))
    api.log(w,'institution_motion',actor=k,institution=group,field=field,value=value,origin=origin)
    return True

def valid(g,field,v):
    if field=='dues':return type(v) is int and 0<=v<=1000 and (v>0 or g['kind'] not in ('mutual_aid','research_pool'))
    if field=='join_trust':return type(v) in (int,float) and .15<=v<=.85
    if field=='vote_threshold':return type(v) in (int,float) and .5<=v<=.8
    if field=='mandate':return v in inst.KINDS and v!='practice_network' and (g['dues']>0 or v not in ('mutual_aid','research_pool'))
    if field=='practice':return g['kind']=='practice_network' and v in ('learn','create','publication','research','trade','care','social','rest','training','aid','civic','maintenance','negotiation','family')
    return False

def preference(a,kind,practice):
    name=practice if kind=='practice_network' else 'aid' if kind=='mutual_aid' else 'research' if kind=='research_pool' else 'learn'
    return a['preferences'].get(name,.5)

def vote(w,api,rid,g):
    cfg=settings(g);p=w['period']+1
    members=[k for k in g['members'] if api.live(w['actors'][k])]
    if not members:return
    for m in g.get('motions',[]):
        if m['status']!='pending' or m['period']>=p:continue
        f,v=m['field'],m['value']
        if not valid(g,f,v):m['status']='invalidated';continue
        votes=[]
        for k in members:
            a=w['actors'][k];pref=preference(a,g['kind'],g.get('practice'));score=.52
            if f=='dues':
                if v>g['dues']:score=.22+.35*pref+(.18 if g['history'][-1: ] and g['history'][-1]['distributed'] else 0)
                else:score=.68
                if api.amount(w,k)<v+round(a['finances']['annual_expenses']*25*.25):score=.06
            elif f=='join_trust':score=.55+(a.get('solidarity',.5)-.5)*(.6 if v<cfg[f] else -.6)
            elif f=='mandate':score=.5+.65*(preference(a,v,None)-pref)
            elif f=='practice':score=.5+.65*(preference(a,g['kind'],v)-pref)
            elif f=='vote_threshold':score=.55-.3*abs(v-.5)
            r=api.rng(w,f'governance-vote:{rid}:{p}:{k}:{f}:{v}')
            votes.append(r.random()<max(0,min(1,score)))
        yes=sum(votes);passed=yes/len(members)>cfg['vote_threshold']
        m.update(status='passed' if passed else 'rejected',yes=yes,no=len(members)-yes,resolved=p)
        if passed:
            cfg[f]=v
            if f=='dues':g['dues']=v
            elif f=='practice':g['practice']=v
            elif f=='mandate':g['kind']=v;g['practice']=None
        api.log(w,'institution_vote',institution=rid,field=f,value=v,yes=yes,no=len(members)-yes,passed=passed)

def close(w,api,rid,g,reason,recipient=None):
    if g.get('status','active')!='active':return
    amount=api.amount(w,g['account'])
    if recipient:
        if amount:assert api.pay(w,g['account'],recipient,amount,'制度統合清算')
    else:
        members=sorted(k for k in set(g['members'])|set(g.get('contributions',{})) if api.live(w['actors'][k]))
        # Actual contributors are the preferred residual owners.
        weights={k:g.get('contributions',{}).get(k,0) for k in members}
        if not sum(weights.values()):weights={k:1 for k in members}
        if weights:
            from real_economy import distribute
            for k,n in distribute(amount,weights).items():
                if n:assert api.pay(w,g['account'],k,n,'制度解散清算')
        elif amount:assert api.pay(w,g['account'],api.BG,amount,'残余受領者なしの制度清算')
    g.update(status='merged' if recipient else 'dissolved',closed=w['period']+1,close_reason=reason)
    api.log(w,'institution_'+g['status'],institution=rid,reason=reason,cents=amount)

def evolve(w,api):
    if not enabled(w):return
    p=w['period']+1;groups=w.get('institutions',{})
    for rid,g in sorted(list(groups.items())):
        if g.get('status','active')!='active':continue
        vote(w,api,rid,g)
        history=g['history'][-3:]
        if len(history)>=3 and all(x['contributors']<2 for x in history):
            close(w,api,rid,g,'inactive_members');continue
        members=[k for k in g['members'] if api.live(w['actors'][k])]
        if not members:continue
        r=api.rng(w,f'governance:{rid}:{p}')
        # A dues motion is driven by the mismatch of activity and membership.
        if history and history[-1]['contributors']<.6*len(members) and g['dues']>1 and r.random()<.6:
            minimum=1 if g['kind'] in ('mutual_aid','research_pool') else 0
            propose(w,api,r.choice(members),rid,'dues',max(minimum,g['dues']//2),'ordinary')
        # Voluntary split requires actual polarization in members' directed trust
        # and at least two members in both groups. No spontaneous duplicated assets.
        if len(members)>=6 and r.random()<.12:
            leader=r.choice(members)
            dissent=[k for k in members if k!=leader and w['ties'].get(k+':'+leader,{}).get('conflict',0)>.40]
            rest=[k for k in members if k not in dissent]
            if len(dissent)>=2 and len(rest)>=2:
                # Both sides must have internal support for the division.
                def cohesion(ids):
                    return sum(w['ties'].get(i+':'+j,{}).get('trust',0) for i in ids for j in ids if i!=j)/max(1,len(ids)*(len(ids)-1))
                if min(cohesion(dissent),cohesion(rest))>.40:
                    child=rid+':split:'+str(p)
                    op={'op':'organize','kind':g['kind'],'dues_cents':g['dues']}
                    if g['kind']=='practice_network':op['practice']=g['practice']
                    inst.found(w,dissent[0],child,op,api.log)
                    new=groups[child];new.update(members=dissent,origin='split',parent=rid,status='active')
                    g['members']=rest
                    contrib=g.get('contributions',{});new['contributions']={k:contrib.pop(k) for k in dissent if k in contrib}
                    n=api.amount(w,g['account'])*len(dissent)//len(members)
                    if n:assert api.pay(w,g['account'],new['account'],n,'制度分裂の持分')
                    api.log(w,'institution_split',institution=rid,child=child,members=len(dissent),cents=n)
    # Existing comparable groups may combine with revealed common membership,
    # only if both memberships approve. Restrict comparison to local kind.
    buckets={}
    for rid,g in sorted(groups.items()):
        if g.get('status','active')!='active' or len(g['members'])<2:continue
        key=(g['site'],g['kind'],g.get('practice'))
        buckets.setdefault(key,[]).append(rid)
    member_sets={rid:set(groups[rid]['members']) for ids in buckets.values() for rid in ids}
    for ids in buckets.values():
        for i,x in enumerate(ids):
            a=groups[x]
            if a.get('status','active')!='active':continue
            for y in ids[i+1:]:
                b=groups[y]
                if b.get('status','active')!='active':continue
                aa=member_sets[x];bb=member_sets[y];common=aa&bb
                if len(common)<2 or len(common)/min(len(aa),len(bb))<.6:continue
                r=api.rng(w,f'governance-merge:{p}:{x}:{y}')
                # Members vote using overlap and dues, not an unconditional merge.
                def yes(group,other):
                    return sum(r.random()<(.8 if k in common else .35)+(.1 if other['dues']<=group['dues'] else -.1) for k in group['members'])>len(group['members'])*settings(group)['vote_threshold']
                if not (yes(a,b) and yes(b,a)):continue
                member_sets[x]=aa|bb
                a['members']=sorted(member_sets[x])
                for k,n in b.get('contributions',{}).items():a.setdefault('contributions',{})[k]=a.setdefault('contributions',{}).get(k,0)+n
                close(w,api,y,b,'overlap',a['account']);b['merged_into']=x
                api.log(w,'institution_merge',institution=x,other=y,members=len(a['members']))
