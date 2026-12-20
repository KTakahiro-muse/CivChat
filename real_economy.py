"""Stock/flow quantities in base-price-equivalent cents, not literal tonnes.
Tracks modeled output and household basket fulfilment without minting money.
"""
import sectors
import political_history as politics
import diplomacy
# Perishability assumptions explicit in this executable table.
RETENTION={'food':.45,'fuel':.85,'goods':.90,'transport':0.,'services':0.}
_ZERO_TRADE={'volume_out':0,'realized_out':0,'volume_in':0,'realized_in':0}

def distribute(total,weights):
    denom=sum(weights.values())
    if total<=0 or denom<=0:return {k:0 for k in weights}
    raw={k:total*v//denom for k,v in weights.items()}
    left=total-sum(raw.values())
    for k in sorted(weights,key=lambda k:(-(total*weights[k]%denom),k))[:left]:raw[k]+=1
    return raw

def clear(w,api):
    markets=w['markets'];state=w.setdefault('real_stocks',{})
    rows={}
    for region,m in markets.items():
        old=state.get(region,{})
        rows[region]={}
        for kind in sectors.WEIGHTS:
            stock=old.get(kind,0);production=max(0,m['industries'][kind]['output'])
            rows[region][kind]=dict(opening=stock,production=production,imports=0,exports=0,available=stock+production,consumed=0,other_use=0,unmet=0,loss=0,closing=0)
    negotiated=diplomacy.active(w)
    if negotiated:
        capacity=diplomacy.capacity(w,politics.routes(w),politics.region)
        deliveries=diplomacy.deliver(w,api,rows,capacity,sectors.WEIGHTS['food'])
    # Transfer only stock actually available. Exports/imports match by commodity.
    for t in w.get('season_trade_flows',[]):
        a,b=rows[t['origin']],rows[t['destination']]
        weights={k:v['available'] for k,v in a.items()}
        if negotiated:
            reserve=diplomacy.domestic_food_request(markets[t['origin']],sectors.WEIGHTS['food'])
            weights['food']=max(0,weights['food']-reserve)
        n=min(t['volume'],sum(weights.values()))
        if negotiated:
            key=diplomacy.key(t['origin'],t['destination']);n=min(n,capacity.get(key,0));capacity[key]=capacity.get(key,0)-n
        # Always record the actually-moved amount separately from the planned
        # volume, whether or not political history is enabled. Observation
        # only: no reader uses this when politics is disabled (politics.finish
        # runs only when enabled, when this was already written).
        t['realized']=n
        for k,q in distribute(n,weights).items():
            a[k]['available']-=q;a[k]['exports']+=q;b[k]['available']+=q;b[k]['imports']+=q
    if negotiated:w['season_trade_flows'].extend(deliveries)
    # Trade split (observation only): planned volume vs actually-moved amount,
    # aggregated per region alongside the per-flow 'realized' written above.
    trade={}
    for t in w.get('season_trade_flows',[]):
        moved=t.get('realized',t['volume'])
        for region,field in ((t['origin'],'out'),(t['destination'],'in')):
            agg=trade.setdefault(region,dict(_ZERO_TRADE))
            agg['volume_'+field]+=t['volume'];agg['realized_'+field]+=moved
    need_totals=w.get('regional_need',{})
    for region,goods in rows.items():
        m=markets[region];spent=m.get('household_spent',0)
        other_spent=max(0,m['spent']-spent)
        for k,row in goods.items():
            unit_price=max(.01,m['price']*m['industries'][k]['price'])
            request=round(spent*sectors.WEIGHTS[k]/unit_price)
            other_request=round(other_spent*sectors.WEIGHTS[k]/unit_price)
            actual=min(row['available'],request);row['consumed']=actual;row['unmet']=request-actual
            # Three separate measures, additions only (existing keys keep their
            # meaning): need N (persons' current-period due from engine.begin,
            # decomposed with the same WEIGHTS/unit_price as the affordable
            # amount), affordable D (= request), consumed C (= actual).
            row['need']=round(need_totals.get(region,0)*sectors.WEIGHTS[k]/unit_price)
            row['affordable']=request
            remainder=row['available']-actual
            row['other_use']=min(remainder,other_request);remainder-=row['other_use']
            row['closing']=round(remainder*RETENTION[k]);row['loss']=remainder-row['closing']
            assert row['opening']+row['production']+row['imports']==row['exports']+row['consumed']+row['other_use']+row['loss']+row['closing']
        state[region]={k:v['closing'] for k,v in goods.items()}
        if w.get('market_history'):w['market_history'][-1][region]['real_flows']=goods
        agg=trade.get(region,_ZERO_TRADE)
        api.log(w,'regional_real_economy',region=region,consumed=sum(x['consumed'] for x in goods.values()),unmet=sum(x['unmet'] for x in goods.values()),
            need=sum(x['need'] for x in goods.values()),affordable=sum(x['affordable'] for x in goods.values()),
            trade_volume_out=agg['volume_out'],trade_realized_out=agg['realized_out'],trade_volume_in=agg['volume_in'],trade_realized_in=agg['realized_in'])
    for k in sectors.WEIGHTS:
        assert sum(g[k]['imports'] for g in rows.values())==sum(g[k]['exports'] for g in rows.values())
    return rows
