"""Endogenous projects: evidence belongs to the question actually investigated."""
DEFAULT={
 'reach':dict(requires={},base_cost=12000,base_evidence=4,design='range'),
 'resolution':dict(requires={},base_cost=12000,base_evidence=4,design='resolution'),
 'capacity':dict(requires={},base_cost=12000,base_evidence=4,design='capacity'),
 'reliability':dict(requires={},base_cost=12000,base_evidence=4,design='reliability'),
 'efficiency':dict(requires={},base_cost=12000,base_evidence=4,design='efficiency'),
}

def definitions(lab):
    nodes={**DEFAULT,**lab.get('research_nodes',{})}
    if 'workflow' in lab['tech']:nodes.setdefault('workflow',dict(requires={'efficiency':2},base_cost=10000,base_evidence=4,design='efficiency'))
    for name,item in nodes.items():
        if name not in lab['tech'] or item['design'] not in DEFAULT and item['design'] not in ('range','resolution','capacity','reliability','efficiency'):raise ValueError('unsupported research node')
        if any(dep not in lab['tech'] or type(level) is not int or level<0 for dep,level in item['requires'].items()):raise ValueError('invalid research dependency')
        if any(type(item[key]) is not int or item[key]<=0 for key in ('base_cost','base_evidence')):raise ValueError('invalid research cost')
    return nodes

def project(lab,axis):
    level=lab['tech'][axis]
    key=f'{axis}:{level}'
    rows=lab.setdefault('projects',{})
    return rows.setdefault(key,dict(axis=axis,level=level,trials=0,observed=0,failures=0,attempts=0,used_trials=0,used_observed=0))

def cost(lab,axis):return definitions(lab)[axis]['base_cost']*(1+lab['tech'][axis])**2
def need(lab,axis):return definitions(lab)[axis]['base_evidence']+2*lab['tech'][axis]
def evidence(lab,axis):
    r=project(lab,axis)
    # Failure is evidence for reliability, not a successful observation.
    return r['trials']-r.get('used_trials',0) if axis=='reliability' else r['observed']-r.get('used_observed',0)
def select(lab,season,budget,rng):
    tech=lab['tech']
    if tech.get('efficiency',0)>=2:tech.setdefault('workflow',0)
    nodes=definitions(lab);recent=lab['trials'][-24:]
    failures=sum(x['status']!='observed' for x in recent)/max(1,len(recent))
    demand={'reach':1.1,'resolution':1.0,'capacity':1.0+failures,'reliability':.9+2*failures,'efficiency':1.0+min(1,12000/max(1,budget))}
    for k,value in lab.get('research_priorities',{}).items():
        if k in demand:demand[k]+=max(-.5,min(2,float(value)))
    scores={}
    for axis,node in nodes.items():
        prerequisites=dict(node['requires'])
        if tech[axis]>=2:
            prerequisites.update({'reach':{'capacity':1,'reliability':1},'resolution':{'efficiency':1,'capacity':1},'capacity':{'reliability':1},'reliability':{'efficiency':1},'efficiency':{'resolution':1}}.get(axis,{}))
        if any(tech[dep]<level for dep,level in prerequisites.items()):continue
        r=project(lab,axis);progress=min(1,evidence(lab,axis)/need(lab,axis))
        scores[axis]=(demand.get(axis,1)+.25*progress)/(1+.45*tech[axis]+.18*r['attempts'])*(.7+.3*min(1,budget/max(1,cost(lab,axis))))+rng.uniform(0,.25)
    return max(scores,key=scores.get) if scores else None

def record(lab,axis,status):
    r=project(lab,axis);r['trials']+=1
    r['observed']+=int(status=='observed');r['failures']+=int(status!='observed')

def consume(lab,axis):
    r=project(lab,axis);r['attempts']+=1
    r['used_trials']=r['trials'];r['used_observed']=r['observed']

def setup(lab,axis,d,session):
    from early_mining import benchmark_chars
    design=definitions(lab)[axis]['design']
    high=max(2,d.horizon-1);mid=max(2,(d.horizon+1)//2)
    max_chars=benchmark_chars(d,lab['tech']['resolution'],0)
    prep=max(1,2-lab['tech'].get('workflow',0)//2)
    if design=='range':return high if session%2==0 else mid,1,prep
    if design in ('resolution','capacity'):return mid,max_chars if session%2==0 else max(1,max_chars-1),prep+(design=='capacity')
    if design=='reliability':return mid,1,prep
    return mid,1, max(1,prep-lab['tech']['efficiency']//3)
