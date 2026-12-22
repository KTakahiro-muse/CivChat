"""Negotiated diplomacy: persistent bilateral demands and enforceable food contracts."""
VERSION=1
# Price of one unit of food in a diplomatic purchase, in cents. The
# acceptance check (decide) and the payment (deliver) must use the
# same unit price.
FOOD_CENTS_PER_UNIT=100

def active(w):return w.get('diplomacy',{}).get('version')==VERSION

def configure(w):
    if not active(w):
        w['diplomacy']=dict(version=VERSION,serial=0,issues={k:dict(pending=None,treaty=None,restriction=None,rejections=0,last_action=-99) for k in w['political_history']['relations']})

def key(a,b):return '|'.join(sorted((a,b)))

def factor(w,a,b):
    if not active(w):return 1.
    row=w['diplomacy']['issues'].get(key(a,b))
    return .4 if row and row['restriction'] and w['period']+1<=row['restriction']['until'] else 1.

def food(w,r):
    history=w.get('market_history',[])
    return history[-1].get(r,{}).get('real_flows',{}).get('food',{}) if history else {}

def emit(w,api,event_type,relation,**kw):
    api.log(w,'diplomatic_'+event_type,relation=relation,**kw)

def next_id(w):
    s=w['diplomacy'];s['serial']+=1
    return 'D'+str(s['serial'])

def issue(w,api,k,row,a,b,kind,**kw):
    p=w['period']+1
    row['pending']=dict(id=next_id(w),kind=kind,initiator=a,recipient=b,period=p,**kw)
    row['last_action']=p
    emit(w,api,'proposal',k,proposal=row['pending']['id'],proposal_kind=kind,initiator=a,recipient=b,**kw)

def decide(w,api,k,rel,observed,transition):
    """At most one unresolved request and one agreement per relationship."""
    from political_history import GOVERNMENTS
    p=w['period']+1;row=w['diplomacy']['issues'][k];a,b=k.split('|')
    restriction=row['restriction']
    if restriction and p>restriction['until']:
        emit(w,api,'restriction_expired',k,**restriction);row['restriction']=None
    treaty=row['treaty']
    if treaty and p>=treaty['until']:
        emit(w,api,'agreement_ended',k,agreement=treaty['id'],delivered=treaty['delivered'],quantity=treaty['quantity'],reason='term_completed' if treaty['missed']==0 else 'delivery_shortfall')
        row['treaty']=None
        if treaty['missed']:
            row['rejections']+=1
        else:
            row['rejections']=max(0,row['rejections']-1)
    pending=row['pending']
    if pending:
        if pending['period']>=p:return
        src,dst=pending['initiator'],pending['recipient'];row['pending']=None;row['last_action']=p
        if pending['kind']=='food':
            stock=food(w,dst)
            # Current observed surplus before storage losses; no claim about next harvest.
            surplus=max(0,stock.get('closing',0)+stock.get('loss',0))
            quantity=min(pending['quantity'],surplus,api.amount(w,GOVERNMENTS[src])//FOOD_CENTS_PER_UNIT)
            if quantity>0 and rel['state']!='war' and factor(w,src,dst)==1.:
                treaty=dict(id=pending['id'],buyer=src,seller=dst,quantity=quantity,until=p+4,delivered=0,missed=0)
                row['treaty']=treaty;row['rejections']=max(0,row['rejections']-1)
                emit(w,api,'agreement',k,proposal=pending['id'],kind_of_agreement='food_purchase',**{k:v for k,v in treaty.items() if k!='id'})
                rel['tension']=max(0.,rel['tension']-.07)
            else:
                row['rejections']+=1
                emit(w,api,'refusal',k,proposal=pending['id'],initiator=dst,recipient=src,
                     reason='insufficient_exportable_food' if surplus<=0 else 'unaffordable_or_restricted',surplus=surplus)
                rel['tension']=min(1.,rel['tension']+.06)
        else:
            # Settlement has reciprocal utility: costs/shortage and the recipient's willingness.
            draw=api.rng(w,f'diplomatic-answer:{p}:{k}:{pending["kind"]}')
            burden=observed[dst]['food_shortfall']+min(.35,max(0,p-rel['since'])*.035)
            accepted=draw.random()<min(.95,.20+.6*burden)
            if accepted:
                emit(w,api,'agreement',k,proposal=pending['id'],kind_of_agreement=pending['kind'],initiator=src,recipient=dst)
                if row['restriction']:
                    emit(w,api,'restriction_lifted',k,**row['restriction']);row['restriction']=None
                row['rejections']=0;rel['tension']=max(0.,rel['tension']-.15)
                transition(w,api,k,rel,'truce' if rel['state']=='war' else 'peace','bilateral_agreement')
            else:
                emit(w,api,'refusal',k,proposal=pending['id'],initiator=dst,recipient=src,reason='settlement_rejected')
                row['rejections']+=1
        return
    status=rel['state'];t=rel['tension'];duration=p-rel['since']
    draw=api.rng(w,f'diplomatic-action:{p}:{k}')
    if status=='peace' and row['rejections'] and t>.42 and p-row['last_action']>=1 and draw.random()<.45:
        # A governmental response to a concrete unsuccessful negotiation, not a spontaneous label.
        src=max((a,b),key=lambda r:(observed[r]['food_shortfall'],r));dst=b if src==a else a
        row['restriction']=dict(initiator=src,recipient=dst,until=p+4)
        row['last_action']=p
        emit(w,api,'restriction_imposed',k,reason='unresolved_access_request',**row['restriction'])
        transition(w,api,k,rel,'dispute','failed_negotiation_and_trade_restriction')
        return
    if status=='dispute' and row['rejections']>=2 and duration>=3 and t>.57 and draw.random()<.12:
        transition(w,api,k,rel,'war','repeated_rejected_negotiations')
        return
    if status in ('war','dispute','truce') and duration>=3 and p-row['last_action']>=2:
        src=max((a,b),key=lambda r:(observed[r]['food_shortfall'],r));dst=b if src==a else a
        issue(w,api,k,row,src,dst,'ceasefire' if status=='war' else 'settlement')
        return
    if status in ('peace','dispute') and not row['treaty'] and not row['restriction'] and p-row['last_action']>=2:
        src=max((a,b),key=lambda r:(observed[r]['food_shortfall'],r));dst=b if src==a else a
        if observed[src]['food_shortfall']>=.25 and observed[src]['food_shortfall']-observed[dst]['food_shortfall']>=.15:
            quantity=max(1,food(w,src).get('unmet',0)//4)
            issue(w,api,k,row,src,dst,'food',quantity=quantity)

def capacity(w,routes,region):
    out={}
    for t in routes:
        a,b=region(w,t['a']),region(w,t['b'])
        if a==b or a not in w['markets'] or b not in w['markets']:continue
        n=int(.12*min(w['markets'][a]['capacity'],w['markets'][b]['capacity'])*t.get('capacity_factor',1.)/(1+t['days']/10))
        k=key(a,b);out[k]=out.get(k,0)+int(n*factor(w,a,b))
    return out

def domestic_food_request(m,weight):
    return round(m.get('household_spent',0)*weight/max(.01,m['price']*m['industries']['food']['price']))

def deliver(w,api,rows,capacity,food_weight):
    """Prioritize commitments within real route capacity, stock, and treasury."""
    from political_history import GOVERNMENTS
    p=w['period']+1;flows=[]
    for k,row in sorted(w['diplomacy']['issues'].items()):
        t=row['treaty']
        if not t or p>t['until']:continue
        seller,buyer=t['seller'],t['buyer']
        a,b=rows[seller]['food'],rows[buyer]['food']
        reserve=domestic_food_request(w['markets'][seller],food_weight)
        cash=api.amount(w,GOVERNMENTS[buyer])
        quantity=min(t['quantity'],max(0,a['available']-reserve),capacity.get(k,0),cash//FOOD_CENTS_PER_UNIT)
        if w['political_history']['relations'][k]['state']=='war' or factor(w,seller,buyer)<1.:quantity=0
        if quantity and api.pay(w,GOVERNMENTS[buyer],GOVERNMENTS[seller],quantity*FOOD_CENTS_PER_UNIT,'外交食料購入'):
            a['available']-=quantity;a['exports']+=quantity;b['available']+=quantity;b['imports']+=quantity
            capacity[k]-=quantity;t['delivered']+=quantity
            flows.append(dict(origin=seller,destination=buyer,volume=quantity,realized=quantity,agreement=t['id'],commodity='food'))
        else:quantity=0
        if quantity<t['quantity']:t['missed']+=1
        emit(w,api,'delivery',k,agreement=t['id'],seller=seller,buyer=buyer,promised=t['quantity'],delivered=quantity,cents=quantity*FOOD_CENTS_PER_UNIT)
    return flows

def audit(w):
    if 'diplomacy' not in w:return
    if not active(w):raise ValueError('unknown diplomacy version')
    assert set(w['diplomacy']['issues'])==set(w['political_history']['relations'])
    for k,row in w['diplomacy']['issues'].items():
        assert row['rejections']>=0
        t=row['treaty']
        if t:
            assert t['quantity']>0 and t['delivered']>=0 and t['missed']>=0
            assert key(t['seller'],t['buyer'])==k
