"""Closed exchangeable binary cohort model for testing resolution independence.

Not CivChat's general population model. Each person independently updates in
parallel conditional on previous group counts and its own previous state.
The macro ledger is authoritative; identities are reconstructed conditionally.
"""
from fractions import Fraction as F
from math import comb
from itertools import product
from deferred_probability import Allocation,keyed_rng,sparse_binomial

VERSION=1
PORTABLE='geometric-v1'
FAST='stdlib-binomial-v1'
PY_ALLOC='python-hypergeom-v1'
NP_ALLOC='numpy-pcg64-hypergeom-v1'


def probabilities(sizes,ones,group,homophily):
    """(P(0->1), P(1->0)), rational mathematical model."""
    weights=[homophily if j==group else 1 for j in range(len(sizes))]
    exposure=F(sum(n*a for n,a in zip(ones,weights)),sum(n*a for n,a in zip(sizes,weights)))
    # Symmetric mutation and a partial propensity to change, not a moral direction.
    return F(1,50)+F(3,5)*exposure,F(1,50)+F(3,5)*(1-exposure)


def _count(n,p,key,sampler):
    if sampler==PORTABLE:return sparse_binomial(n,float(min(p,1-p)),key) if p<=F(1,2) else n-sparse_binomial(n,float(1-p),key)
    if sampler==FAST:
        rng=keyed_rng('cohort-binomial-v1',key)
        if not hasattr(rng,'binomialvariate'):raise ValueError('stdlib sampler requires Python 3.12+')
        return rng.binomialvariate(n,float(p))
    raise ValueError('unknown sampler')


def new(sizes,ones,seed,homophily=3,sampler=PORTABLE,allocation=PY_ALLOC):
    if not sizes or len(sizes)!=len(ones) or any(type(n) is not int or n<=0 for n in sizes) or any(type(k) is not int or not 0<=k<=n for n,k in zip(sizes,ones)):
        raise ValueError('invalid group sizes/counts')
    if type(homophily) is not int or homophily<1 or sampler not in (PORTABLE,FAST):raise ValueError('invalid model')
    if allocation not in (PY_ALLOC,NP_ALLOC):raise ValueError('invalid allocation strategy')
    allocation_version=None
    if allocation==NP_ALLOC:
        import numpy as np
        if max(sizes)>=10**9:raise ValueError('numpy allocation experiment limited to group size below 10^9')
        allocation_version=np.__version__
    return dict(version=VERSION,sizes=list(sizes),initial=list(ones),ones=list(ones),seed=seed,
                homophily=homophily,sampler=sampler,allocation=allocation,allocation_version=allocation_version,rows=[])


def key(s,t,g,state):
    return ['cohort-v1',s['seed'],s['homophily'],s['sampler'],s['sizes'],s['initial'],t,g,state]


def step(s):
    t=len(s['rows'])+1;next_ones=[];rows=[]
    for g,(n,k) in enumerate(zip(s['sizes'],s['ones'])):
        p01,p10=probabilities(s['sizes'],s['ones'],g,s['homophily'])
        up=_count(n-k,p01,key(s,t,g,0),s['sampler'])
        down=_count(k,p10,key(s,t,g,1),s['sampler'])
        rows.append(dict(opening=k,up=up,down=down,closing=k+up-down))
        next_ones.append(k+up-down)
    s['rows'].append(rows);s['ones']=next_ones


class NumpyAllocation(Allocation):
    def __init__(self,key,size,count,np):
        super().__init__(key,size,count);self.np=np

    def split(self,lo,hi,k):
        cachekey=(lo,hi,k)
        if cachekey not in self._splits:
            n=hi-lo;m=(lo+hi)//2-lo
            if k==0:self._splits[cachekey]=0
            elif k==n:self._splits[cachekey]=m
            else:
                seed=keyed_rng(NP_ALLOC,self.key,lo,hi).getrandbits(128)
                rng=self.np.random.Generator(self.np.random.PCG64(seed))
                self._splits[cachekey]=int(rng.hypergeometric(k,n-k,m))
        return self._splits[cachekey]


def _alloc(s,t,g,state,row):
    args=(key(s,t,g,state),s['sizes'][g]-row['opening'] if state==0 else row['opening'],row['up'] if state==0 else row['down'])
    if s['allocation']==PY_ALLOC:return Allocation(*args)
    if s['allocation']==NP_ALLOC:
        import numpy as np
        if s['allocation_version']!=np.__version__:raise ValueError('numpy version mismatch; cannot reinterpret saved identities')
        return NumpyAllocation(*args,np)
    raise ValueError('unknown allocation strategy')


def identity(s,t,g,state,rank):
    """Return immutable initial-person ID for current cohort rank."""
    if not 0<=t<=len(s['rows']) or not 0<=g<len(s['sizes']) or state not in (0,1):raise ValueError('invalid cohort query')
    n=s['sizes'][g];ones=s['initial'][g] if t==0 else s['rows'][t-1][g]['closing']
    if not 0<=rank<(ones if state else n-ones):raise ValueError('rank outside cohort')
    while t:
        row=s['rows'][t-1][g];zeros=n-row['opening']
        first=row['up'] if state else zeros-row['up']
        if rank<first:
            rank=_alloc(s,t,g,0,row).select(rank,marked=bool(state));state=0
        else:
            rank=_alloc(s,t,g,1,row).select(rank-first,marked=not bool(state));state=1
        t-=1
    return (g,rank+(n-s['initial'][g] if state else 0))


def replay(s):
    """Materialize all micro identities from one ledger, for small validation only."""
    cohorts=[[list(range(n-k)),list(range(n-k,n))] for n,k in zip(s['sizes'],s['initial'])]
    for t,rows in enumerate(s['rows'],1):
        for g,row in enumerate(rows):
            next_cohorts=[[],[]]
            for st,current in enumerate(cohorts[g]):
                a=_alloc(s,t,g,st,row)
                for rank,id in enumerate(current):
                    target=st^a.count_range(rank,rank+1)
                    next_cohorts[target].append(id)
            cohorts[g]=next_cohorts
    return cohorts


def audit(s):
    assert s['version']==VERSION and s['allocation'] in (PY_ALLOC,NP_ALLOC)
    current=s['initial']
    for rows in s['rows']:
        assert len(rows)==len(s['sizes'])
        for n,k,row in zip(s['sizes'],current,rows):
            assert row['opening']==k and 0<=row['up']<=n-k and 0<=row['down']<=k
            assert row['closing']==k+row['up']-row['down']
        current=[r['closing'] for r in rows]
    assert current==s['ones']


def micro_distribution(state,sizes,homophily):
    """Independent exhaustive fine transition reference for tiny populations."""
    labels=[g for g,n in enumerate(sizes) for _ in range(n)]
    counts=[sum(v for v,g in zip(state,labels) if g==j) for j in range(len(sizes))]
    p=[probabilities(sizes,counts,g,homophily)[v] for v,g in zip(state,labels)]
    out={}
    for nxt in product((0,1),repeat=len(state)):
        mass=F(1)
        for before,after,rate in zip(state,nxt,p):mass*=rate if before!=after else 1-rate
        key=tuple(sum(v for v,g in zip(nxt,labels) if g==j) for j in range(len(sizes)))
        out[key]=out.get(key,F(0))+mass
    return out


def macro_distribution(sizes,ones,homophily):
    """Analytic grouped transition kernel, independent of identities."""
    distributions=[]
    for g,(n,k) in enumerate(zip(sizes,ones)):
        p,q=probabilities(sizes,ones,g,homophily);row={}
        for up in range(n-k+1):
            mass=comb(n-k,up)*p**up*(1-p)**(n-k-up)
            for down in range(k+1):
                v=k+up-down
                row[v]=row.get(v,F(0))+mass*comb(k,down)*q**down*(1-q)**(k-down)
        distributions.append(row)
    out={}
    for keys in product(*(list(r) for r in distributions)):
        prob=F(1)
        for row,k in zip(distributions,keys):prob*=row[k]
        out[keys]=prob
    return out
