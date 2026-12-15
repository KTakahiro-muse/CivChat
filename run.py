"""Portable host-only entry point. Advance in memory until an explicit gate."""
import argparse
import json
import os
import shutil
import sys
import time
from pathlib import Path
BASE = Path(__file__).resolve().parent
MANIFEST = json.loads((BASE/'manifest.json').read_text(encoding='utf-8'))

def emit(data):
    print(json.dumps(data, ensure_ascii=False, separators=(',', ':')), flush=True)

def absolute(path):
    return Path(path).expanduser().resolve()

def save_dir(which):
    return BASE/MANIFEST['saves'][which]

def rules_dir(root):
    return root/'evolution_rules' if (root/'evolution_rules').is_dir() else BASE/'evolution_rules'

def load(root):
    import play, evolution
    evolution.ROOT = rules_dir(root)
    w,p = play.read(root)
    if w is None:
        raise ValueError(f'checkpoint not found: {root}')
    return w,p

def gate(w):
    import evolution, development_cycle as cycle
    if w.get('request'):
        return 'creation'
    if evolution.outstanding(w):
        return 'implementation'
    if cycle.due(w):
        return 'annual_review'
    return None

def history_status(root):
    policy=MANIFEST['history_policy']
    return dict(canon_status=policy['canon_status'],canonical_save=policy['canonical_save'],
                run_role=policy['year0_role'] if root.resolve()==save_dir('year0').resolve()
                else policy['all_simulation_runs'],
                promotion=policy['promotion'])

def status(root,w,full=False):
    import development_cycle as cycle, evolution
    result=dict(run=str(root),period=w['period'],phase=cycle.phase(w),social_dynamics_version=w.get('social_dynamics_version',0),
                history=history_status(root),gate=gate(w),rules_directory=str(rules_dir(root)),
                pending=sum(q['status']=='pending' for q in w['requests']),
                innovations_awaiting_engine=evolution.outstanding(w))
    if (root/'plan.json').exists():
        result['plan']=json.loads((root/'plan.json').read_text())
    r=w['reports'][-1]
    result['report']={k:r[k] for k in ('period','year','season','adult_count','minor_count','median_sol','events','development_phase') if k in r}
    if full:
        result['request']=w.get('request')
        result['pending_requests']=[q for q in w['requests'] if q['status']=='pending']
        if cycle.due(w):
            result['annual_review_packet']=w['development_cycle']['annual'][str(w['period'])]
    emit(result)

def fork(source,dest):
    if dest.exists():
        raise ValueError(f'--out must be a new directory: {dest}')
    if dest.is_relative_to(source) or source.is_relative_to(dest):
        raise ValueError('branch cannot be within its source or vice versa')
    marker=(source/'LATEST').read_text().strip()
    if not marker.startswith('season-') or Path(marker).name!=marker:
        raise ValueError('invalid save marker')
    dest.mkdir(parents=True)
    shutil.copytree(source/marker,dest/marker)
    shutil.copy2(source/'LATEST',dest/'LATEST')
    if (source/'events.sqlite').exists():shutil.copy2(source/'events.sqlite',dest/'events.sqlite')
    if source==save_dir('year0'):
        (dest/'evolution_rules').mkdir()
        readme=BASE/'evolution_rules'/'README.md'
        if readme.exists():shutil.copy2(readme,dest/'evolution_rules'/'README.md')
    else:
        shutil.copytree(rules_dir(source),dest/'evolution_rules',
                        ignore=shutil.ignore_patterns('__pycache__'))

def build_plan(args, period):
    if args.schedule:
        if args.years is not None or args.seasons is not None or args.phase!='keep':
            raise ValueError('schedule cannot be combined with years, seasons or phase')
        if period%4:
            raise ValueError('schedule starts at a year boundary')
        segments=[]
        end=period
        for token in args.schedule.split(','):
            phase,sep,years=token.partition(':')
            if phase not in ('on','off') or not sep or not years.isdecimal() or int(years)<=0:
                raise ValueError('schedule must be e.g. on:3,off:4,on:3')
            end+=int(years)*4
            segments.append(dict(end=end,phase=phase))
    else:
        n=args.seasons if args.seasons is not None else (args.years if args.years is not None else 1)*4
        if n<=0:raise ValueError('duration must be positive')
        segments=[dict(end=period+n,phase=args.phase)]
    return dict(start=period,target=segments[-1]['end'],segments=segments)

def advance(root,w,p,plan):
    import play, development_cycle as cycle
    target=plan['target']
    last_saved=w['period']
    t=time.monotonic()
    import engine,event_journal
    if w['period']<target and not gate(w):
        with event_journal.Capture(root,w,engine) as journal:
            while w['period']<target and not gate(w):
                segment=next(x for x in plan['segments'] if w['period']<x['end'])
                phase=segment['phase']
                if phase!='keep' and w['development_cycle']['phase']!=phase:
                    if w['period']%4:raise ValueError('phase changes require year boundary')
                    w['development_cycle']['phase']=phase
                    if phase=='alternating':
                        w['development_cycle']['origin']=w['period']
                p=play.advance(w,p)
                r=w['reports'][-1]
                emit(dict(event='season',period=w['period'],phase=r.get('development_phase'),
                          adults=r['adult_count'],minors=r['minor_count'],
                          median_sol=r['median_sol'],events=r['events'],
                          mining=r.get('mining_program',{}),pending=sum(q['status']=='pending' for q in w['requests'])))
            if w['period']!=last_saved:
                play.commit(root,w,p,journal)
    status(root,w)
    emit(dict(event='stop',gate=gate(w) or 'complete',period=w['period'],
              target=target,seconds=round(time.monotonic()-t,3)))

def main():
    # All relative paths are interpreted from the extracted project root.
    os.chdir(BASE)
    if not (BASE/'run'/'LATEST').exists() and (BASE/'history_parts').is_dir():
        import restore_history
        restore_history.restore()
    ap=argparse.ArgumentParser(description=__doc__)
    sub=ap.add_subparsers(dest='command',required=True)
    a=sub.add_parser('status');a.add_argument('--run',default=str(save_dir('latest')));a.add_argument('--full',action='store_true')
    a=sub.add_parser('advance')
    a.add_argument('--start',choices=['latest','year0'],default='latest')
    a.add_argument('--run',help='existing save instead of --start')
    a.add_argument('--out',help='new independent branch')
    group=a.add_mutually_exclusive_group();group.add_argument('--years',type=int);group.add_argument('--seasons',type=int)
    a.add_argument('--phase',choices=['keep','on','off','alternating'],default='keep')
    a.add_argument('--schedule')
    versions=a.add_mutually_exclusive_group()
    versions.add_argument('--upgrade-v59',action='store_true',help='activate v5.9 only in a new independent branch')
    versions.add_argument('--legacy-v58',action='store_true',help='replay the original v5.8 from year0')
    a=sub.add_parser('events');a.add_argument('--run',default=str(save_dir('latest')));a.add_argument('--kind');a.add_argument('--period',type=int);a.add_argument('--limit',type=int,default=30)
    a=sub.add_parser('phenomena');a.add_argument('--run',default=str(save_dir('latest')));a.add_argument('--actor');a.add_argument('--limit',type=int,default=20)
    a=sub.add_parser('resume');a.add_argument('--run',default=str(save_dir('latest')))
    for command in ('answer','implement','review','pack','emotions'):
        a=sub.add_parser(command)
        a.add_argument('--run',default=str(save_dir('latest')))
        if command in ('answer','review'):a.add_argument('--file',required=True)
        if command=='implement':a.add_argument('--innovation',required=True)
        if command=='emotions':
            a.add_argument('--actor',required=True);a.add_argument('--limit',type=int,default=30);a.add_argument('--period',type=int)
    args=ap.parse_args()
    if args.command in ('answer','implement','review','pack','emotions'):
        import play
        cmd=[args.command,'--run',str(absolute(args.run))]
        for key in ('file','innovation','actor','limit','period'):
            value=getattr(args,key,None)
            if value is not None:cmd.extend(['--'+key,str(value)])
        sys.argv=[str(BASE/'play.py'),*cmd]
        return play.main()
    if args.command=='events':
        import event_journal
        if not 0<args.limit<=10000:raise ValueError('event limit 1..10000')
        return emit(event_journal.query(absolute(args.run),args.kind,args.period,args.limit))
    if args.command=='phenomena':
        import phenomena
        root=absolute(args.run);w,p=load(root)
        if not phenomena.enabled(w):return emit({'enabled':False})
        if not 1<=args.limit<=1000:raise ValueError('limit 1..1000')
        if args.actor:
            if args.actor not in w['actors']:raise ValueError('unknown actor')
            return emit({'summary':phenomena.summary(w),'actor':args.actor,'phenomena':phenomena.context(w,args.actor,args.limit)})
        state=phenomena.state(w)
        return emit({'summary':phenomena.summary(w),'phenomena':[{k:q[k] for k in ('id','origin','source','channel','strength','attention','status','peak','peak_members','cycles','history')}|{'members':len(q['members'])} for q in sorted(state['items'].values(),key=lambda x:(x['peak_members'],x['peak'],x['id']),reverse=True)[:args.limit]]})
    if args.command=='status':
        root=absolute(args.run);w,p=load(root)
        return status(root,w,args.full)
    if args.command=='resume':
        root=absolute(args.run);w,p=load(root)
        plan=json.loads((root/'plan.json').read_text())
        return advance(root,w,p,plan)
    if args.start=='year0' and (args.run or not args.out):
        raise ValueError('year0 needs new --out, not --run')
    root=absolute(args.run) if args.run else save_dir(args.start)
    if root==save_dir('year0') and not args.out:
        raise ValueError('initial checkpoint is read-only; use --out')
    if args.upgrade_v59 and not args.out:raise ValueError('upgrade needs independent --out')
    source_year0=root==save_dir('year0')
    if args.legacy_v58 and not source_year0:raise ValueError('legacy replay needs --start year0')
    if args.out:
        dest=absolute(args.out);fork(root,dest);root=dest
    w,p=load(root)
    if args.upgrade_v59 or (source_year0 and not args.legacy_v58):
        if gate(w):raise ValueError('resolve existing gates before upgrading')
        if not w.get('social_dynamics_version'):
            w['social_dynamics_version']=1
            # Persist the version marker at the fork even before the next season.
            import event_journal,engine,play
            with event_journal.Capture(root,w,engine) as journal:
                play.commit(root,w,p,journal)

    plan=build_plan(args,w['period'])
    if (root/'plan.json').exists():
        old=json.loads((root/'plan.json').read_text())
        if w['period']<old['target']:
            raise ValueError('unfinished plan; use resume')
    tmp=root/'plan.json.tmp';tmp.write_text(json.dumps(plan,ensure_ascii=False,indent=2));tmp.replace(root/'plan.json')
    advance(root,w,p,plan)

if __name__=='__main__':
    try:main()
    except (ValueError,FileNotFoundError) as exc:
        print(f'ERROR: {exc}',file=sys.stderr);sys.exit(2)
