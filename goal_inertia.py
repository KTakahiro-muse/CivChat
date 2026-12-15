"""Goal inertia: last quarter's goal gets a score bonus that grows while it keeps working and collapses when it fails.
CIVCHAT_GOAL_INERTIA_LEGACY=1 restores the old behaviour (goal redrawn each quarter, no extra state).
Per person: s['inertia'] (coefficient, fixed at first use) and s['commit'] (0..1, the current streak)."""
import os
BASE=.2        # bonus at inertia 1, commit 1
START=.5       # commit right after switching to a new goal
GAIN=.2        # commit gained per successful quarter on the same goal
LOSS=.4        # commit lost per failed quarter
def on():return not os.environ.get('CIVCHAT_GOAL_INERTIA_LEGACY')
def bonus(w,k,s,api):
    """Score bonus for s['goal'] (the previous goal). Mourning and a 'work' family norm scale it; emotions act through goal_bias."""
    if not s.get('goal'):return 0.
    if 'inertia' not in s:s['inertia']=round(.5+api.rng(w,f'goal-inertia:{k}').random(),3)
    f=s.get('commit',START)*s['inertia']
    import bereavement,ordinary_innovation as oi
    f*=1-min(1.,bereavement.level_of(w,k))
    f*=1+3*oi.norm_bias(w,k,'work')   # 1±.36; norms change how sticky people are
    return BASE*max(0.,f)
def after(s,changed,success):
    """After the choice: a new goal restarts commit; the same goal moves it with success or failure."""
    if changed:s['commit']=START
    else:s['commit']=max(0.,min(1.,s.get('commit',START)+(GAIN if success else -LOSS)))
