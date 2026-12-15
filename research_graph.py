"""Endogenous projects: evidence belongs to the question actually investigated."""
import sf_mode
DEFAULT={
 'reach':dict(requires={},base_cost=12000,base_evidence=4,design='range'),
 'resolution':dict(requires={},base_cost=12000,base_evidence=4,design='resolution'),
 'capacity':dict(requires={},base_cost=12000,base_evidence=4,design='capacity'),
 'reliability':dict(requires={},base_cost=12000,base_evidence=4,design='reliability'),
 'efficiency':dict(requires={},base_cost=12000,base_evidence=4,design='efficiency'),
}

def validate_node(ef):
    import re
    if set(ef)!={'op','axis','requires','base_cost','base_evidence','design','effect'}:raise ValueError('invalid research node fields')
    if not isinstance(ef['axis'],str) or not re.fullmatch('[a-z][a-z0-9_]{1,39}',ef['axis']) or ef['axis'] in {*DEFAULT,'workflow'}:raise ValueError('invalid research axis')
    if ef['design'] not in ('range','resolution','capacity','reliability','efficiency') or ef['effect'] not in ('preparation','inspection'):raise ValueError('unknown process effect; use reviewed Python for novel physical mechanisms')
    if not isinstance(ef['requires'],dict) or not ef['requires'] or not all(isinstance(k,str) and type(v) is int and v>=1 for k,v in ef['requires'].items()):raise ValueError('requires prior engineering evidence')
    if type(ef['base_cost']) is not int or ef['base_cost']<12000 or type(ef['base_evidence']) is not int or ef['base_evidence']<4:raise ValueError('research requires actual cost and evidence')
    return True
def register_node(w,api,k,ef,origin):
    if not sf_mode.enabled(w):return False
    validate_node(ef)
    if not w.get('social_dynamics_version') or not w.get('early_mining_version') or k not in [*w.get('mining_authorized',[]),'09']:return False
    lab=w.get('mining_lab')
    if not lab or ef['axis'] in lab['tech'] or any(dep not in lab['tech'] for dep in ef['requires']):return False
    if not w['actors'][k].get('evidence') and k!='09':return False
    a=w['actors'][k]
    if a['hours']<8 or api.amount(w,k)<100:return False
    if not api.pay(w,k,api.BG,100,'研究課題の設計'):return False
    a['hours']-=8
    row={x:ef[x] for x in ('requires','base_cost','base_evidence','design','effect')}
    lab.setdefault('research_nodes',{})[ef['axis']]=row;lab['tech'][ef['axis']]=0
    api.log(w,'research_node_registered',actor=k,axis=ef['axis'],origin=origin)
    return True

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
    return r['trials']-r.get('used_trials',0) if axis=='reliability' or lab.get('research_nodes',{}).get(axis,{}).get('design')=='reliability' else r['observed']-r.get('used_observed',0)
def select(lab,season,budget,rng):
    tech=lab['tech']
    if tech.get('efficiency',0)>=2:tech.setdefault('workflow',0)
    nodes=definitions(lab);recent=lab['trials'][-24:]
    failures=sum(x['status']!='observed' for x in recent)/max(1,len(recent))
    demand={'reach':1.1,'resolution':1.0,'capacity':1.0+failures,'reliability':.9+2*failures,'efficiency':1.0+min(1,12000/max(1,budget))}
    for k,value in lab.get('research_priorities',{}).items():
        if k in demand or k in lab.get('research_nodes',{}):demand[k]=demand.get(k,1)+max(-.5,min(2,float(value)))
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
    process=sum(lab['tech'].get(k,0) for k,v in lab.get('research_nodes',{}).items() if v.get('effect')=='preparation')
    prep=max(1,2-(lab['tech'].get('workflow',0)+process)//2)
    if design=='range':return high if session%2==0 else mid,1,prep
    if design in ('resolution','capacity'):return mid,max_chars if session%2==0 else max(1,max_chars-1),prep+(design=='capacity')
    if design=='reliability':return mid,1,prep
    return mid,1, max(1,prep-lab['tech']['efficiency']//3)

def advocate(w,api,k,axis,value):
    """A research direction is an attributable, decaying advocacy, not fiat."""
    if not sf_mode.enabled(w):return 0.
    lab=w.get('mining_lab',{})
    if axis not in lab.get('tech',{}) and axis not in ('application','replication'):return 0.
    if k!='09' and k not in w.get('mining_authorized',[]):return 0.
    row=lab.setdefault('agenda_voices',{}).setdefault(k,{})
    old=row.get(axis,{}).get('value',0.)
    row[axis]={'value':float(value),'period':w['period']+1}
    api.log(w,'research_advocacy',actor=k,axis=axis,value=value)
    return abs(value-old)

def update_agenda(w,api,lab,season):
    """Recover disagreement between researchers. Normal evidence also shapes demand."""
    from collections import defaultdict
    sums=defaultdict(float);weights=defaultdict(float)
    p=season+1
    # Existing priority values from v5.8 are treated as temporary inherited
    # preferences on migration, rather than discarded or indefinitely enforced.
    legacy=lab.setdefault('inherited_priorities',{'period':p,'values':dict(lab.get('research_priorities',{}))})
    for axis,value in legacy['values'].items():
        sums[axis]+=float(value)*(.70**max(0,p-legacy['period']));weights[axis]+=1
    voices=lab.setdefault('agenda_voices',{})
    for k,rows in sorted(voices.items()):
        if k not in w['actors'] or not api.live(w['actors'][k]) or (k!='09' and k not in w.get('mining_authorized',[])):continue
        a=w['actors'][k];weight=.4+.6*a['skills'].get('research',0)
        for axis,r in rows.items():
            age=max(0,p-r['period'])
            if age>12:continue
            sums[axis]+=weight*r['value']*(.78**age);weights[axis]+=weight
    # No upper-model proposal is necessary to notice poor ordinary observations.
    t=lab['trials'][-24:];ordinary=[x for x in t if x.get('family')=='ordinary']
    if len(ordinary)>=3:
        mismatch=sum(x['status']!='observed' for x in ordinary)/len(ordinary)
        sums['reliability']+=mismatch*.35;weights['reliability']+=1
        # Reserve more application trials only when successful observations
        # offer evidence worth investigating, not as a guaranteed outcome.
        sums['application']+=(1-mismatch)*.45;weights['application']+=1
    # Model competing voices as weighted scores bounded by program resources.
    lab['research_priorities']={axis:max(-.5,min(2,sums[axis]/max(1.,weights[axis]))) for axis in sorted(sums)}
