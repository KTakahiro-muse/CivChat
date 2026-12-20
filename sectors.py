"""Lagged sector price indices over the regional accounts."""
DEATH_K,BIRTH_K=2,1.5
WEIGHTS={'fuel':.10,'transport':.15,'food':.35,'goods':.25,'services':.15}
INPUTS={'fuel':{},'transport':{'fuel':.45},'food':{'transport':.30},
        'goods':{'transport':.15,'fuel':.22},'services':{'goods':.12,'transport':.08}}

def food_active(w):
    # Food shortfall shifts births and deaths. Old saves without the marker keep the fixed rates.
    return w.get('food_pressure')
def shortfall(w,region):
    # Share by which the region's food supply (sectors.update) is below its reference value; 0 when unknown.
    # The reference is the first positive value seen for the region: a supply of 0 never registers
    # as the reference and is a full shortfall (1.0), and a stored reference of 0 counts as unset.
    s=w.get('markets',{}).get(region,{}).get('industries',{}).get('food',{}).get('supply')
    if s is None:return 0.
    if s==0:return 1.
    refs=w.setdefault('food_supply_ref',{})
    ref=refs.get(region)
    if not ref:
        refs[region]=s
        return 0.
    return max(0.,1-s/ref)
def death_factor(w,region):return 1+DEATH_K*shortfall(w,region) if food_active(w) else 1.
def birth_factor(w,region):return 1-min(.9,BIRTH_K*shortfall(w,region)) if food_active(w) else 1.

def classify(a):
    job=a.get('occupation') or a['profile']
    for field,terms in [('fuel','炭鉱 林業'),('transport','運搬 河舟 倉庫 海運'),
                        ('food','農産 農民 漁業 粉挽き'),('goods','船工 織物 紡 陶磁 染料 工房 技師 綿作 靴職 裁縫 仕立 測定器')]:
        if any(term in job for term in terms.split()):return field
    return 'services'

def begin(w,living):
    for m in w['markets'].values():
        m.setdefault('industries',{k:dict(price=1.,capacity=0) for k in WEIGHTS})
        for row in m['industries'].values():
            row.update(output=0,planned=0)
    for k in living:
        a=w['actors'][k]
        if 'industry' not in a:a['industry']=classify(a)
        if k in ('11','12','13'):continue
        row=w['markets'][a['market']]['industries'][a['industry']]
        row['planned']+=round(a['finances']['annual_receipts']*25)
    for m in w['markets'].values():
        for row in m['industries'].values():
            if not row['capacity']:row['capacity']=row['planned']

def costs(m,industry):
    return sum(weight*(m['industries'][src]['price']-1) for src,weight in INPUTS[industry].items())

def update(w,r,m):
    rows=m['industries']
    prices={}
    for k,row in rows.items():
        reference=row['capacity']
        demand=m['demand']/max(1,m['capacity'])
        # The 0.8 floor is deliberate (recorded as a design note,
        # external review 2026-12-20, finding 10): supply here is a
        # price-formation factor, and the floor bounds how far a
        # recorded-output collapse can move prices in one step --
        # the background sector's baseline supply. It is not a
        # measured shortfall; a shortage-focused experiment that
        # needs the floor lifted must change it as its own
        # intervention, not as a fix.
        supply=.8+.2*min(2,row['output']/reference) if reference else 1.
        shock=w.get('supply_factors',{}).get(r,{}).get(k,1.)
        if not 0<=shock<=2:raise ValueError('invalid supply factor')
        row['supply']=supply*shock
        row['input_cost']=costs(m,k)
        target=1+.5*(demand-row['supply'])+row['input_cost']
        prices[k]=round(max(.6,min(2,.6*row['price']+.4*target)),6)
    for k,row in rows.items():row['price']=prices[k]
    m['basket']=sum(WEIGHTS[k]*prices[k] for k in rows)
