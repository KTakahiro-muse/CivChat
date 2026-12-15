"""Deterministic lazy allocation of an observed total among exchangeable slots.

The binary partition is canonical, never chosen by the caller. Each node samples
a hypergeometric count conditional on its parent's count. No query mutates state.
"""
import hashlib
import json
import math
import random


def keyed_rng(*key):
    encoded=json.dumps(key,ensure_ascii=False,separators=(',',':')).encode()
    return random.Random(int.from_bytes(hashlib.sha256(encoded).digest(),'big'))


def hypergeometric(n,k,m,rng):
    """Number of marked slots in m draws without replacement, O(min(k,n-k,m,n-m))."""
    if not 0<=k<=n or not 0<=m<=n:raise ValueError('invalid allocation')
    if not k or not m:return 0
    if k==n:return m
    if m==n:return k
    if m>n-m:return k-hypergeometric(n,k,n-m,rng)
    if k>n-k:return m-hypergeometric(n,n-k,m,rng)
    if m>k:return hypergeometric(n,m,k,rng)
    result=0
    for i in range(m):
        if rng.randrange(n-i)<k:
            result+=1;k-=1
            if not k:break
    return result


class Allocation:
    def __init__(self,key,size,count):
        if not 0<=count<=size:raise ValueError('invalid root count')
        self.key=key;self.size=size;self.count=count
        self._splits={}

    def split(self,lo,hi,k):
        key=(lo,hi,k)
        if key not in self._splits:
            mid=(lo+hi)//2
            self._splits[key]=hypergeometric(hi-lo,k,mid-lo,keyed_rng('conditional-v1',self.key,lo,hi))
        return self._splits[key]

    def count_range(self,start,stop):
        if not 0<=start<=stop<=self.size:raise ValueError('range outside population')
        def visit(lo,hi,k):
            if stop<=lo or hi<=start or not k:return 0
            if start<=lo and hi<=stop:return k
            if k==hi-lo:return min(stop,hi)-max(start,lo)
            mid=(lo+hi)//2;left=self.split(lo,hi,k)
            return visit(lo,mid,left)+visit(mid,hi,k-left)
        return visit(0,self.size,self.count)

    def select(self,rank,marked=True):
        """Return original slot index of the rank-th marked (or unmarked) slot."""
        total=self.count if marked else self.size-self.count
        if not 0<=rank<total:raise ValueError('rank outside selected population')
        lo,hi,k=0,self.size,self.count
        while hi-lo>1:
            if k==0 or k==hi-lo:return lo+rank
            mid=(lo+hi)//2;left=self.split(lo,hi,k)
            available=left if marked else mid-lo-left
            if rank<available:hi,k=mid,left
            else:lo,k,rank=mid,k-left,rank-available
        return lo


def sparse_binomial(n,rate,key):
    """Independent Bernoulli opportunities using geometric skips (float RNG)."""
    if not 0<=rate<=1 or n<0:raise ValueError('invalid exposure')
    if rate==0:return 0
    if rate==1:return n
    rng=keyed_rng('opportunity-count-v1',key)
    logq=math.log1p(-rate);pos=-1;count=0
    while True:
        pos+=1+int(math.log1p(-rng.random())/logq)
        if pos>=n:return count
        count+=1
