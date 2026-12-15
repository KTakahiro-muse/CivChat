"""Shared, bounded nonlinear dynamics, independent of semantic labels."""
import math
def enabled(w):return w.get('adaptive_version',0)>=1
def magnitude(r):
    u=r.random()
    if u<.82:return r.uniform(.015,.09)
    if u<.97:return r.uniform(.09,.30)
    if u<.997:return r.uniform(.30,.65)
    return r.uniform(.65,1.)
def response(r,prior,reinforcement,fatigue,interaction=0.):
    """A source can change abruptly, but growth requires actual reinforcement."""
    prior=max(0.,min(1.,prior))
    u=r.random()
    multiplier=.8-.24*fatigue
    if u<.035:multiplier*=r.uniform(.02,.35)
    elif u>.965 and reinforcement>0:multiplier*=r.uniform(1.5,3.)
    # Saturating positive feedback from exposure; no guaranteed outbreak.
    feedback=reinforcement*(1+2*prior)*(1-prior)
    return max(0.,min(1.,prior*multiplier+feedback+interaction+r.uniform(-.025,.025)))
