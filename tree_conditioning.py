"""Exact integer sum-product for pairwise tree components only.

Used by the bounded historical reconstruction experiment. Nothing here
accesses the causal simulator or mutates evidence.
"""
from math import prod


class TreeComponent:
    def __init__(self,keys,domains,factors):
        self.keys=keys;self.domains=domains;self.root=keys[0]
        unary={k:{v:1 for v in domains[k]} for k in keys};edges={}
        for scope,kind,table in factors:
            if kind!='table' or len(scope)>2:raise ValueError('tree solver requires unary/pairwise table factors')
            if len(scope)==1:
                k=scope[0]
                for v in domains[k]:unary[k][v]*=table.get((v,),0)
            else:
                a,b=scope
                if scope not in edges:edges[scope]={(u,v):1 for u in domains[a] for v in domains[b]}
                for pair in edges[scope]:edges[scope][pair]*=table.get(pair,0)
        adj={k:[] for k in keys}
        for a,b in edges:adj[a].append(b);adj[b].append(a)
        if len(edges)!=len(keys)-1:raise ValueError('tree solver rejects cyclic components')
        self.unary=unary;self.edges=edges;self.order=[self.root];self.parent={self.root:None}
        self.children={k:[] for k in keys}
        for a in self.order:
            for b in sorted(adj[a]):
                if b==self.parent[a]:continue
                if b in self.parent:raise ValueError('cycle in tree')
                self.parent[b]=a;self.children[a].append(b);self.order.append(b)
        if len(self.order)!=len(keys):raise ValueError('disconnected tree component')

    def pair(self,a,u,b,v,support=False):
        weight=self.edges[(a,b)][(u,v)] if a<b else self.edges[(b,a)][(v,u)]
        return int(bool(weight)) if support else weight

    def posterior(self,evidence,support=False):
        return TreePosterior(self,evidence,support)


class TreePosterior:
    def __init__(self,tree,evidence,support):
        self.tree=tree;self.support=support;self.local={};self.up={};self.messages={}
        for k in reversed(tree.order):
            domain=tree.domains[k]
            self.local[k]={v:(int(bool(tree.unary[k][v])) if support else tree.unary[k][v])
                if k not in evidence or evidence[k]==v else 0 for v in domain}
            self.up[k]={v:self.local[k][v]*prod(self.messages[c][v] for c in tree.children[k]) for v in domain}
            parent=tree.parent[k]
            if parent is not None:
                self.messages[k]={u:sum(self.up[k][v]*tree.pair(parent,u,k,v,support) for v in domain) for u in tree.domains[parent]}
        self.total=sum(self.up[tree.root].values())

    @staticmethod
    def _draw(weights,rng):
        draw=rng.randrange(sum(weights.values()))
        for v,w in weights.items():
            if draw<w:return v
            draw-=w
        raise AssertionError('invalid distribution')

    def sample(self,rng_for_node,wanted):
        t=self.tree;out={};ancestors=set()
        for k in wanted:
            while k is not None and k not in ancestors:
                ancestors.add(k);k=t.parent[k]
        for k in t.order:
            if k not in ancestors:continue
            parent=t.parent[k]
            weights=self.up[k] if parent is None else {v:w*t.pair(parent,out[parent],k,v,self.support) for v,w in self.up[k].items()}
            out[k]=self._draw(weights,rng_for_node(k))
        return {k:v for k,v in out.items() if k in wanted}

    def marginals(self,wanted):
        t=self.tree;down={t.root:dict.fromkeys(t.domains[t.root],1)};result={}
        for k in t.order:
            if k in wanted:
                weights={v:w*down[k][v] for v,w in self.up[k].items()}
                result[k]=dict(weights=weights,total=self.total)
            for child in t.children[k]:
                # Zero-safe exclusion of one child message: do not divide by zero.
                siblings=[c for c in t.children[k] if c!=child]
                w={v:self.local[k][v]*down[k][v]*prod(self.messages[c][v] for c in siblings) for v in t.domains[k]}
                down[child]={u:sum(w[v]*t.pair(k,v,child,u,self.support) for v in t.domains[k]) for u in t.domains[child]}
        return result
