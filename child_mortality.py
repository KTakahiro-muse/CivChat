"""Yearly deaths of minors (infants, children, teens). Worlds with w['minor_mortality'] only; CIVCHAT_LEGACY_MINOR_DEATH=1 restores 'minors never die'."""
import os
# yearly death chance by age at the year end: (first age, chance). Design assumptions, not calibrated.
HAZARD=((0,.05),(1,.015),(5,.004))
def on(w):return w.get('minor_mortality') and not os.environ.get('CIVCHAT_LEGACY_MINOR_DEATH')
def chance(age):return next(h for a,h in reversed(HAZARD) if age>=a)
def year(w,first_random,factor,pay,log,live,region_of,mourn=None):
    """Kill minors by age hazard x food factor. Returns {region: deaths}. Run before community.year ages the children."""
    out={}
    for cid,c in w['children'].items():
        if c.get('adult') or c.get('born')==w['period']:continue
        r=region_of(c['location'])
        if first_random(w,f'minor_death:{w["period"]}:{cid}')>=min(.5,chance(c['age'])*factor(w,r)):continue
        carers=[k for k in c['parents'] if k in w['actors'] and live(w['actors'][k])]
        if carers and w['money'].get(cid):pay(w,cid,carers[0],w['money'][cid],'子の遺産')
        c['adult']='dead';c['died']=w['period']   # truthy: every "minor" filter skips it
        log(w,'death',actor=cid,age=c['age'],child=cid,parents=c['parents'])
        if mourn:mourn(carers)
        out[r]=out.get(r,0)+1
    return out
