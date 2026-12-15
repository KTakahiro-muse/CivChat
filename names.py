"""Names are inherited and selected from learned cultural repertoires, not actor IDs."""
import json,os
import naming,naming_rules as nr
from pathlib import Path
LIB=json.loads(Path(__file__).with_name('name_library.json').read_text())
def weighted(r,weights):
    return r.choices(list(weights),weights=list(weights.values()))[0]
def seed(w,a,region,r):
    if 'identity' in a:return a['identity']
    d=LIB['regions'][region]
    faith=weighted(r,d['faith'])
    identity=dict(culture=region,faith=faith,commitment=round(r.uniform(.2,.9),3),exposure={},faith_exposure={},name_exposure={},name_source='regional')
    a['identity']=identity
    return identity
def unique_on(w):
    # Legacy switch: world key 'legacy_names' or env CIVCHAT_LEGACY_NAMES=1 restores duplicate-prone naming.
    return not (w.get('legacy_names') or os.environ.get('CIVCHAT_LEGACY_NAMES'))
def taken(w):
    return {a['name'] for a in w['actors'].values()}|{c['name'] for c in w.get('children',{}).values() if 'name' in c}
def choose(w,region,r,parents=(),identity=None):
    name,identity=pick(w,region,r,parents,identity)
    if not unique_on(w):return name,identity
    used=taken(w)
    if nr.on(w):
        for i in range(3):
            if name not in used:break
            name,identity=pick(w,region,r,parents,identity,recoin=i>0)  # a taken name is re-coined before it is marked
        return nr.unique(name,used),identity
    for _ in range(20):
        if name not in used:return name,identity
        name,identity=pick(w,region,r,parents,identity)
    free=[g+'・'+f for g in LIB['regions'][region]['given'] for f in LIB['regions'][region]['family'] if g+'・'+f not in used]
    return (r.choice(free) if free else name),identity
def pick(w,region,r,parents=(),identity=None,recoin=False):
    d=LIB['regions'][region];P=naming.params(w,region,d,parents);people=[w['actors'][k] for k in parents if k in w['actors']]
    ids=[a['identity'] for a in people if 'identity' in a]
    identity=identity or (dict(culture=region,faith=r.choice(ids)['faith'],commitment=round(r.uniform(.2,.8),3),exposure={},faith_exposure={},name_exposure={},name_source='family') if ids else seed(w,{},region,r))
    # Parents choose from names they have actually heard, their culture and their faith.
    weights={x:1.0 for x in d['given']}
    for x in LIB['religions'].get(identity['faith'],[]):weights[x]=weights.get(x,0)+P['faith']*identity['commitment']
    for i in ids:
        for x in LIB['regions'][i['culture']]['given']:weights[x]=weights.get(x,0)+.6
        for x,n in i['name_exposure'].items():weights[x]=weights.get(x,0)+min(4,n*P['fashion'])
    for a in people:
        given=nr.parts(a['name'])[0]
        if '・' in a['name'] and not a['name'].endswith(a['id']):weights[given]=weights.get(given,0)+P['kin']
    given=weighted(r,weights);rules=nr.on(w)
    if rules and (r.random()<P['coin'] or recoin):given=nr.coin(LIB,region,r,P)
    family=[nr.parts(a['name'])[-1] for a in people if '・' in a['name'] and not a['name'].endswith(a['id'])]
    surname=nr.surname(region,P,people,r) if rules else None
    if surname is None:
        surname=r.choice(family) if family and r.random()<P['inherit'] else (nr.coin(LIB,region,r,P,'family') if rules and P['surname_rule']=='lineage' else r.choice(d['family']))
    identity['name_source']='family' if surname in family else 'regional'
    return given+'・'+surname,identity
def ensure_actor(w,k,api):
    a=w['actors'][k]
    if a['type']!='person':return
    region=api.site_region(w,a['location']);r=api.rng(w,'identity:'+k)
    # The old placeholder encodes the original entry region. Preserve it across migration.
    prefix=a['name'].split('・')[0]
    origin=prefix if a['name'].endswith('・'+k) and prefix in LIB['regions'] else region
    i=seed(w,a,origin,r)
    if a['name'].endswith('・'+k):
        old=a['name'];a['name'],_=choose(w,origin,r,identity=i)
        a.setdefault('aliases',[]).append(old)
        # Records written before naming (e.g. the entry payment's affect row) carry the placeholder; keep one name per life.
        for row in w.get('emotion_records',{}).get(k,[]):
            if row.get('name')==old:row['name']=a['name']
        api.log(w,'name_assigned',actor=k,name=a['name'],previous=old,reason='placeholder')
def child_name(w,cid,api):
    c=w['children'][cid]
    if 'name' in c:return
    for k in c['parents']:ensure_actor(w,k,api)
    region=api.site_region(w,c['location'])
    c['name'],c['identity']=choose(w,region,api.rng(w,'child-name:'+cid),c['parents'])
    api.log(w,'child_named',child=cid,actor=c['parents'][0],name=c['name'],faith=c['identity']['faith'])
def contact(w,k,j,api):
    a,b=w['actors'][k],w['actors'][j]
    if 'identity' not in a or 'identity' not in b:return
    r=api.rng(w,api.stream_key(w,'identity-contact',k,j))
    for x,y in ((a,b),(b,a)):
        i,z=x['identity'],y['identity'];given=nr.parts(y['name'])[0]
        for key,item in [('name_exposure',given),('exposure',z['culture']),('faith_exposure',z['faith'])]:
            d=i[key];d[item]=min(20,d.get(item,0)+1)
            if len(d)>32:del d[min(d,key=d.get)]
        if z['culture']!=i['culture'] and i['exposure'][z['culture']]>=8 and r.random()<.01:
            old_culture=i['culture'];i['culture']=z['culture']
            api.log(w,'culture_affiliation_change',actor=x['id'],peer=y['id'],previous=old_culture,culture=i['culture'])
        if z['faith']!=i['faith'] and i['faith_exposure'][z['faith']]>=4 and r.random()<.015*(1-i['commitment']):
            old=i['faith'];i['faith']=z['faith'];i['commitment']=.3
            api.log(w,'faith_change',actor=x['id'],peer=y['id'],previous=old,faith=i['faith'])
def decay(w):
    if nr.on(w):nr.drift(w,LIB)
    for a in w['actors'].values():
        if 'identity' in a:
            for key in ('name_exposure','faith_exposure','exposure'):
                d=a['identity'][key]
                for x in list(d):
                    d[x]*=.82
                    if d[x]<.3:del d[x]
def summary(w,api):
    from collections import Counter
    result={}
    for k,a in w['actors'].items():
        if api.live(a) and 'identity' in a:
            row=result.setdefault(api.site_region(w,a['location']),{'faith':Counter(),'given':Counter()})
            row['faith'][a['identity']['faith']]+=1;row['given'][nr.parts(a['name'])[0]]+=1
    return {r:dict(faith=dict(x['faith']),popular_names=x['given'].most_common(10)) for r,x in result.items()}
