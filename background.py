"""Finite seasonal purchase envelope for the aggregated untracked economy.
Not a closed macroeconomic model: fiscal receipts and entry capital remain external.

This module holds the supply-capacity side of the background sector
(the seasonal envelope law). The consideration terms -- what a
purchase settles in -- are separated into background_terms.py (N4);
purchase() routes settlement through that module when it is enabled,
and is otherwise unchanged.
"""
def strength(w):
    """World-level background strength (T4). Absent means 1.0 (legacy behaviour);
    0 is the closed-economy baseline: no background purchase is ever paid."""
    return float(w.get('background_strength',1.0))

def configure(w,value):
    value=float(value)
    if value<0:raise ValueError('background strength must be nonnegative')
    w['background_strength']=value
    return value

def prepare(w):
    s=strength(w)
    history=w.get('market_history',[])
    prev=history[-1] if history else {}
    rows={}
    for region,m in w['markets'].items():
        prior=prev.get(region,{})
        base=max(1,m['capacity'])
        consumption=prior.get('spent',m['expenses'])
        demand=prior.get('demand',base)
        # Demand is measured in base-price cents, consumption in current cents.
        # Blend observed demand and actual prior expenditure with baseline capacity.
        cap=round(max(0,.5*demand*m['price']+.3*base*m['price']+.2*consumption)*s)
        weights={k:round(a['finances']['annual_receipts']*25) for k,a in w['actors'].items() if a.get('alive',True) and a.get('market')==region and k not in ('11','12','13')}
        total=max(1,sum(weights.values()))
        shares={k:int(cap*.95*u/total) for k,u in weights.items()}
        rows[region]={'allocated':cap,'remaining':cap,'unfunded':0,'work_shares':shares,'wage_claims':{},'discretionary':cap-sum(shares.values())}
    w['background_purchase_budget']={'period':w['period']+1,'regions':rows}
    import background_terms
    background_terms.on_prepare(w)

def purchase(w,api,k,quoted,reason,unit=1):
    if quoted<=0:return 0
    s=strength(w)
    rows=w.get('background_purchase_budget',{}).get('regions',{})
    region=w['actors'][k].get('market')
    if region not in rows:
        # compatibility before market setup; strength 0 disables even this fallback
        if s<=0:return 0
        amount=quoted if s==1.0 else int(quoted*s)//unit*unit
        if not amount:return 0
        import background_terms
        if background_terms.enabled(w):
            return background_terms.deliver(w,api,k,amount,reason)
        return amount if api.pay(w,api.BG,k,amount,reason) else 0
    r=rows[region]
    work=reason=='労働・標準事業の成果購入';elective=reason=='背景読者の購入'
    remaining=r['remaining'] if s>0 else 0
    allowance=r['work_shares'].get(k,0) if work else r['discretionary'] if elective else remaining
    if s<=0:allowance=0
    paid=min(quoted,remaining,allowance)//unit*unit
    if paid:
        import background_terms
        if background_terms.enabled(w):
            if not background_terms.deliver(w,api,k,paid,reason):paid=0
        elif not api.pay(w,api.BG,k,paid,reason):paid=0
    r['remaining']-=paid;r['unfunded']+=quoted-paid
    if work:
        r['work_shares'][k]-=paid
        if quoted>paid:r['wage_claims'][k]=r['wage_claims'].get(k,0)+quoted-paid
    elif elective:r['discretionary']-=paid
    return paid


def settle(w,api):
    if strength(w)<=0:return
    from real_economy import distribute
    for region,row in w.get('background_purchase_budget',{}).get('regions',{}).items():
        claims=row.get('wage_claims',{});total=sum(claims.values())
        if not total:continue
        allocations=distribute(min(total,row['remaining']),claims)
        for k,n in allocations.items():
            if n and api.pay(w,api.BG,k,n,'季末未使用需要の精算'):
                row['remaining']-=n;row['unfunded']-=n;w['markets'][region]['earnings']+=n
                claims[k]-=n
                api.log(w,'background_wage_settled',actor=k,cents=n)
