"""Create a fresh independent year-0 world. No effect on a pre-existing run."""
import argparse
from pathlib import Path
import engine as e,play,development_cycle as cycle
def reset(root,seed=40001,actors=1000):
    if root.exists() and any(root.iterdir()):raise ValueError('reset requires an empty directory; old history is never overwritten')
    root.mkdir(parents=True,exist_ok=True)
    w=e.init(seed,actors)
    w.update(runner='CivChatLive1',request=None,choices=[],responses=[],reports=[dict(period=0,year=0,season=0,mode='host',development_phase='off',initial=True)],reform_version=2,metrics={},mining_program_version=2,early_mining_version=1,evolution_version=1,genius_pool_version=1,annual_innovation_quota=22,social_dynamics_version=1)
    w['device'].pop('horizon_hours',None);w['device'].update(horizon_seconds=5,max_chars=1,acquisition_seconds=1,hours_per_attempt=2)
    cycle.configure(w)
    w.update(emotion_version=1,emotion_records={},affect_dynamics_version=1,affect_state={},affect_effects={})
    play.commit(root,w,None)
    return w
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,default=Path('run_early'));p.add_argument('--seed',type=int,default=40001);p.add_argument('--actors',type=int,default=1000)
    args=p.parse_args();reset(args.run,args.seed,args.actors)
