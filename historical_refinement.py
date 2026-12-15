"""Bounded exact joint reconstruction of sealed finite historical blocks.

This is an observation/inference tool, not a forward-world model. A block is
immutable and factor-graph components are independent by construction. Domain
or evidence revisions produce a distinct hypothesis, not a rewritten sample.
"""
from bisect import bisect_right
from copy import deepcopy
from hashlib import sha256
from itertools import product, accumulate
from math import prod
import json
from deferred_probability import keyed_rng

VERSION=1
MAX_STATES=200_000
MAX_VARS=128
MAX_DOMAIN=64
MAX_FACTORS=256
MAX_ROWS=200_000
MAX_WEIGHT=1_000_000
MAX_CELLS=2_000_000
MAX_CHECKS=5_000_000


class LimitExceeded(ValueError):pass
class Contradiction(ValueError):pass


def _encode(x):
    return json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()


def _name(x):
    return isinstance(x,str) and 0<len(x)<=512


def _int(x):
    return type(x) is int and abs(x)<=10**15


class ClosedBlock:
    """Canonical exact weighted enumeration with a deterministic joint sample.

    The budget bounds proposed assignments across components, not just accepted
    assignments. All components must be satisfiable before a block is usable.
    """
    def __init__(self,spec,*,seed=0,max_states=MAX_STATES,strategy='enumerate'):
        if type(max_states) is not int or not 1<=max_states<=MAX_STATES:
            raise ValueError('invalid enumeration budget')
        if strategy not in ('enumerate','tree'):raise ValueError('unknown strategy')
        self._strategy=strategy
        if type(seed) is not int and not _name(seed):raise ValueError('invalid seed')
        if not isinstance(spec,dict) or set(spec)!={'variables','factors'}:raise ValueError('expected variables and factors')
        variables=spec['variables'];factors=spec['factors']
        if not isinstance(variables,dict) or not 1<=len(variables)<=MAX_VARS:raise ValueError('invalid variables')
        if not isinstance(factors,list) or len(factors)>MAX_FACTORS:raise ValueError('invalid factors')
        self.domains={}
        for name,domain in sorted(variables.items()):
            if not _name(name) or not isinstance(domain,list) or not 1<=len(domain)<=MAX_DOMAIN or not all(map(_name,domain)) or len(set(domain))!=len(domain):
                raise ValueError('invalid domain')
            self.domains[name]=tuple(sorted(domain))
        self._seed=seed;self._budget=max_states
        normalized=[];compiled=[];row_count=0
        adjacency={k:set() for k in self.domains}
        for factor in factors:
            if not isinstance(factor,dict):raise ValueError('invalid factor')
            kind=factor.get('kind')
            if kind=='table':
                if set(factor)!={'kind','vars','rows'}:raise ValueError('invalid table keys')
                scope=factor['vars'];rows=factor['rows']
                if not isinstance(scope,list) or not scope or not all(k in self.domains for k in scope) or len(set(scope))!=len(scope):
                    raise ValueError('invalid scope')
                if not isinstance(rows,list):raise ValueError('invalid factor rows')
                row_count+=len(rows)
                if row_count>MAX_ROWS:raise LimitExceeded('table-row limit')
                canonical=sorted(scope);by_index=[scope.index(k) for k in canonical];table={}
                for row in rows:
                    if not isinstance(row,dict) or set(row)!={'values','weight'}:raise ValueError('invalid row')
                    values=row['values'];weight=row['weight']
                    if not isinstance(values,list) or len(values)!=len(scope) or any(v not in self.domains[k] for v,k in zip(values,scope)) or type(weight) is not int or not 0<=weight<=MAX_WEIGHT:
                        raise ValueError('invalid weight or value')
                    key=tuple(values[i] for i in by_index)
                    if key in table:raise ValueError('duplicate row')
                    table[key]=weight
                scope=canonical
                normalized.append(dict(kind=kind,vars=scope,rows=[dict(values=list(v),weight=weight) for v,weight in sorted(table.items()) if weight]))
                compiled.append((tuple(scope),kind,table))
            elif kind=='linear':
                if set(factor)!={'kind','terms','target'} or not _int(factor['target']):raise ValueError('invalid linear factor')
                terms=factor['terms']
                if not isinstance(terms,dict) or not terms or not all(k in self.domains for k in terms):raise ValueError('invalid linear scope')
                for k,m in terms.items():
                    if not isinstance(m,dict) or set(m)!=set(self.domains[k]) or not all(map(_int,m.values())):raise ValueError('invalid contributions')
                scope=sorted(terms);terms={k:dict(terms[k]) for k in scope};target=factor['target']
                normalized.append(dict(kind=kind,terms=terms,target=target))
                compiled.append((tuple(scope),kind,(terms,target)))
            else:raise ValueError('unknown factor kind')
            for k in scope:adjacency[k].update(set(scope)-{k})
        self._spec=dict(variables={k:list(v) for k,v in self.domains.items()},factors=sorted(normalized,key=_encode))
        self.digest=sha256(_encode({'version':VERSION,'spec':self._spec})).hexdigest()
        self._components=[];seen=set();self.proposed_states=0;self.proposed_cells=0;self.proposed_checks=0;self.logical_states=0
        for first in self.domains:
            if first in seen:continue
            todo=[first];members=set()
            while todo:
                k=todo.pop()
                if k not in members:members.add(k);todo.extend(adjacency[k]-members)
            seen.update(members);keys=tuple(sorted(members))
            count=prod(len(self.domains[k]) for k in keys);self.logical_states+=count
            relevant=[f for f in compiled if f[0][0] in members]
            if strategy=='tree':
                if any(kind!='table' or len(scope)>2 for scope,kind,_ in relevant) or sum(len(adjacency[k]) for k in keys)!=2*(len(keys)-1):
                    raise ValueError('tree strategy requires acyclic pairwise table components')
                pairs=sum(len(self.domains[k])*len(self.domains[j]) for k in keys for j in adjacency[k] if k<j)
                nodes=sum(len(self.domains[k]) for k in keys)
                self.proposed_states+=nodes+pairs
                self.proposed_cells+=nodes+pairs
                self.proposed_checks+=4*pairs+sum(len(self.domains[k])*max(1,len(adjacency[k])**2) for k in keys)+sum(prod(len(self.domains[k]) for k in scope) for scope,_,_ in relevant)
            else:
                self.proposed_states+=count
                self.proposed_cells+=count*len(keys)
                self.proposed_checks+=count*max(1,len(relevant))
            if self.proposed_states>max_states:raise LimitExceeded(f'block requires at least {self.proposed_states} work units; budget {max_states}')
            if self.proposed_cells>MAX_CELLS or self.proposed_checks>MAX_CHECKS:
                raise LimitExceeded('assignment-cell or factor-check budget exceeded')
            local=[f for f in self._spec['factors'] if (f['vars'][0] if f['kind']=='table' else next(iter(f['terms']))) in members]
            component_digest=sha256(_encode({'version':VERSION,'variables':{k:self.domains[k] for k in keys},'factors':local})).hexdigest()
            self._components.append((keys,relevant,component_digest))
        # Fail before enumeration on a structurally infeasible budget.
        # Solutions are bounded by the sum of component state-space sizes.
        self._solutions=[];self._prefix={};self._component_digest={};self._trees=[]
        if strategy=='tree':
            from tree_conditioning import TreeComponent
            self.accepted_states=0
            for keys,relevant,digest in self._components:
                tree=TreeComponent(keys,self.domains,relevant);count=tree.posterior({},True).total
                if not count:raise Contradiction('no consistent tree state')
                self._trees.append((keys,tree,digest,tree.posterior({})));self.accepted_states+=count
            return
        for keys,relevant,component_digest in self._components:
            positions={k:i for i,k in enumerate(keys)}
            checks=[]
            for scope,kind,data in relevant:
                if kind=='table':checks.append((kind,tuple(positions[k] for k in scope),data))
                else:
                    terms,target=data
                    checks.append((kind,tuple(positions[k] for k in scope),(tuple(terms[k] for k in scope),target)))
            solutions=[]
            for values in product(*(self.domains[k] for k in keys)):
                weight=1
                for kind,indices,data in checks:
                    if kind=='table':weight*=data.get(tuple(values[i] for i in indices),0)
                    else:
                        terms,target=data
                        if sum(m[values[i]] for m,i in zip(terms,indices))!=target:weight=0
                    if not weight:break
                if weight:solutions.append((values,weight))
            if not solutions:raise Contradiction('no consistent state in component '+','.join(keys))
            self._solutions.append((keys,solutions))
            self._prefix[keys]=list(accumulate(w for _,w in solutions));self._component_digest[keys]=component_digest
        self.accepted_states=sum(len(rows) for _,rows in self._solutions)

    def export(self):
        manifest=dict(version=VERSION,spec=deepcopy(self._spec),seed=self._seed,max_states=self._budget,digest=self.digest,strategy=self._strategy)
        return dict(manifest,seal=sha256(_encode(manifest)).hexdigest())

    @classmethod
    def restore(cls,manifest):
        if manifest.get('version')!=VERSION:raise ValueError('unknown block version')
        if manifest.get('seal')!=sha256(_encode({k:v for k,v in manifest.items() if k!='seal'})).hexdigest():raise ValueError('block seal mismatch')
        obj=cls(manifest['spec'],seed=manifest['seed'],max_states=manifest['max_states'],strategy=manifest['strategy'])
        if obj.digest!=manifest['digest']:raise ValueError('block digest mismatch')
        return obj

    def _evidence(self,evidence):
        if evidence is None:return {}
        if not isinstance(evidence,dict) or any(k not in self.domains or v not in self.domains[k] for k,v in evidence.items()):
            raise ValueError('evidence outside domain')
        return dict(evidence)

    def _variables(self,variables):
        if variables is None:return set(self.domains)
        if not isinstance(variables,(list,tuple,set)) or any(k not in self.domains for k in variables):raise ValueError('unknown variable')
        return set(variables)

    def _conditioned(self,evidence):
        for keys,rows in self._solutions:
            constraints=[(i,evidence[k]) for i,k in enumerate(keys) if k in evidence]
            selected=[(v,w) for v,w in rows if all(v[i]==x for i,x in constraints)] if constraints else rows
            if not selected:raise Contradiction('evidence inconsistent with block')
            yield keys,selected

    def _realization(self,evidence):
        return sha256(_encode([VERSION,self.digest,self._seed,self._strategy,evidence])).hexdigest()

    def sample(self,variables=None,*,evidence=None):
        """A projection of one canonical joint draw; evidence creates an alternative.

        The same seed and normalized block produce the same result, whether
        variables are requested together, in reverse order, or after reload.
        """
        wanted=self._variables(variables);evidence=self._evidence(evidence)
        result={}
        if self._strategy=='tree':
            for keys,tree,digest,base in self._trees:
                local={k:evidence[k] for k in keys if k in evidence}
                posterior=tree.posterior(local) if local else base
                if not posterior.total:raise Contradiction('evidence inconsistent with tree')
                if wanted.intersection(keys):
                    def rng_for_node(k):return keyed_rng('closed-tree-v1',self._seed,digest,keys,local,k)
                    result.update(posterior.sample(rng_for_node,wanted.intersection(keys)))
            return dict(block=self.digest,realization=self._realization(evidence),provenance='conditional_hypothesis' if evidence else 'canonical_reconstruction',
                        evidence=evidence,values=result)
        for keys,rows in self._conditioned(evidence):
            if not wanted.intersection(keys):continue
            # The evidence of unrelated components cannot perturb this draw.
            local={k:evidence[k] for k in keys if k in evidence}
            rng=keyed_rng('closed-block-v1',self._seed,self._component_digest[keys],keys,local)
            prefix=list(accumulate(w for _,w in rows)) if local else self._prefix[keys]
            values=rows[bisect_right(prefix,rng.randrange(prefix[-1]))][0]
            result.update((k,v) for k,v in zip(keys,values) if k in wanted)
        return dict(block=self.digest,realization=self._realization(evidence),provenance='conditional_hypothesis' if evidence else 'canonical_reconstruction',
                    evidence=evidence,values=result)

    def marginals(self,variables=None,*,evidence=None):
        """Exact per-variable marginals, as integer fractions (not joint draws)."""
        wanted=self._variables(variables);evidence=self._evidence(evidence);result={}
        if self._strategy=='tree':
            for keys,tree,_,base in self._trees:
                posterior=tree.posterior(evidence) if any(k in evidence for k in keys) else base
                if not posterior.total:raise Contradiction('evidence inconsistent with tree')
                if wanted.intersection(keys):result.update(posterior.marginals(wanted))
            return dict(block=self.digest,evidence=evidence,provenance='conditional_distribution',marginals=result)
        for keys,rows in self._conditioned(evidence):
            total=sum(w for _,w in rows)
            for i,k in enumerate(keys):
                if k not in wanted:continue
                weights=dict.fromkeys(self.domains[k],0)
                for values,w in rows:weights[values[i]]+=w
                result[k]=dict(weights=weights,total=total)
        return dict(block=self.digest,evidence=evidence,provenance='conditional_distribution',marginals=result)

    def probability(self,evidence):
        """Exact joint probability of evidence under sealed model."""
        from fractions import Fraction
        evidence=self._evidence(evidence);p=Fraction(1)
        if self._strategy=='tree':
            for keys,tree,_,base in self._trees:
                if any(k in evidence for k in keys):p*=Fraction(tree.posterior(evidence).total,base.total)
            return p
        try:
            for (_,rows),(_,conditioned) in zip(self._solutions,self._conditioned(evidence)):
                p*=Fraction(sum(w for _,w in conditioned),sum(w for _,w in rows))
        except Contradiction:return Fraction(0)
        return p
