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
    if any(q['status']=='ready_semantic' for q in w['requests']):
        raise ValueError('unpublished semantic gate')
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
    if 'world_laws' in w:result['world_laws']=w['world_laws']
    if 'demographic_cohorts' in w:
        dem=w['demographic_cohorts'];result['demographic_cohorts']=dict(origin=dem['origin'],sampler=dem['sampler'],
            population={r:sum(x['ages']) for r,x in dem['regions'].items()})
    if 'migration' in w.get('demographic_cohorts',{}):
        mig=w['demographic_cohorts']['migration']
        result['cohort_migration']=dict(origin=mig['origin'],rate_bps=mig['rate_bps'],
            total_last_year=sum(sum(e['ages']) for e in mig['flows'][-1]['edges']) if mig['flows'] else 0)
    if 'material_economy' in w:
        m=w['material_economy'];result['material_economy']=dict(origin=m['origin'],quarters=len(m['quarters']),unit='commodity_provision_v1')
    if 'opaque_dynamics' in w:result['opaque_dynamics']=dict(created=len(w['opaque_dynamics']['lineage']),active=sum(map(len,w['opaque_dynamics']['active'].values())))
    if 'causal_opportunities' in w:result['causal_opportunities']=dict(version=w['causal_opportunities']['version'],activated=len(w['causal_opportunities']['records']))
    if 'observation' in w:result['observation']=dict(requested=w['observation']['count'],observed=len(w['tracked']),log_mode=w['config']['log_mode'],simulation_actors=w['config']['actors'])
    if 'political_history' in w:
        s=w['political_history'];result['political_history']={key:s[key] for key in ('governments','relations','infrastructure')}
    if 'diplomacy' in w:result['diplomacy']=w['diplomacy']
    if 'event_identity_version' in w:result['event_identity_version']=w['event_identity_version']
    if 'artifact_dependency_version' in w:result['artifact_dependency_version']=w['artifact_dependency_version']
    if 'functional_culture_version' in w:result['functional_culture_version']=w['functional_culture_version']
    if 'ordinary_credit_term' in w:result['ordinary_credit_term']=w['ordinary_credit_term']
    if 'credit_horizon_counts' in w:result['credit_horizon_counts']=w['credit_horizon_counts']
    if w.get('emergence_version'):
        result['emergence_version']=w['emergence_version']
        result['mechanism_stats']=w.get('mechanism_stats',{})
    if w.get('structural_evolution_version') or w.get('interaction_metrics_version'):
        import phenomena
        result['structural_evolution_version']=w.get('structural_evolution_version',0)
        result['interaction_metrics_version']=w.get('interaction_metrics_version',0)
        result['phenomena_summary']=phenomena.summary(w)
    if w.get('relational_emergence'):
        result['relational_emergence_version']=w['relational_emergence']['version']
        result['relational_pairs']=len(w['relational_emergence']['nodes'])
    if w.get('affective_culture'):
        result['affective_concepts']=len(w['affective_culture']['definitions'])
    if w.get('innovation_selection'):
        import innovation_selection as selection
        result['innovation_randomness']=w['innovation_selection']['randomness']
        result['candidate_stage']='propose' if any(q['status'] in ('pending','ready_semantic') and selection.active(q) and not selection.selected(q) for q in w['requests']) else 'compile' if w.get('request') else None
    if w.get('adaptive_version'):
        result['innovation_timing']=w['innovation_timing']
        result['held']=sum(q['status']=='held' for q in w['requests'])
        result['expired_uninterpreted']=sum(q['status']=='expired_uninterpreted' for q in w['requests'])
    if 'development_cycle' in w:result['annual_review_required']=w['development_cycle']['require_review']
    if 'sf_enabled' in w:result['sf_enabled']=w['sf_enabled']
    if 'affect_contagion' in w:result['affect_contagion']=w['affect_contagion']
    if 'experiment_spec_hash' in w:result['experiment_spec_hash']=w['experiment_spec_hash']
    if (root/'plan.json').exists():
        result['plan']=json.loads((root/'plan.json').read_text())
    r=w['reports'][-1]
    result['report']={k:r[k] for k in ('period','year','season','adult_count','minor_count','median_sol','events','development_phase') if k in r}
    if full:
        result['request']=w.get('request')
        result['pending_requests']=[q for q in w['requests'] if q['status']=='pending']
        if w.get('adaptive_version'):
            import adaptive
            result['held_requests']=[dict(id=q['id'],actor=q['actor'],period=q['period'],deadline=q['deadline'],provisional=q.get('provisional'),snapshot=q['origin_snapshot']) for q in w['requests'] if q['status']=='held' and adaptive.is_origin(q)]
        if cycle.due(w):
            result['annual_review_packet']=w['development_cycle']['annual'][str(w['period'])]
    emit(result)

def clone_file(src,dst):
    """Use filesystem copy-on-write when supported, otherwise independent copy."""
    src,dst=Path(src),Path(dst)
    if dst.exists():raise FileExistsError(dst)
    try:
        import fcntl
        with src.open('rb') as source, dst.open('xb') as target:
            fcntl.ioctl(target.fileno(),0x40049409,source.fileno()) # Linux FICLONE
        shutil.copystat(src,dst)
        return str(dst)
    except ImportError:
        return shutil.copy2(src,dst)
    except OSError:
        # A failed reflink may have created an empty destination.
        return shutil.copy2(src,dst)

def fork(source,dest):
    if dest.exists():
        raise ValueError(f'--out must be a new directory: {dest}')
    if dest.is_relative_to(source) or source.is_relative_to(dest):
        raise ValueError('branch cannot be within its source or vice versa')
    marker=(source/'LATEST').read_text().strip()
    if not marker.startswith('season-') or Path(marker).name!=marker:
        raise ValueError('invalid save marker')
    dest.mkdir(parents=True)
    shutil.copytree(source/marker,dest/marker,copy_function=clone_file)
    shutil.copy2(source/'LATEST',dest/'LATEST')
    if (source/'events.sqlite').exists():
        clone_file(source/'events.sqlite',dest/'events.sqlite')
        import event_archive
        event_archive.fork(source,dest)
    import chunk_storage
    if (source/'origins').is_dir():shutil.copytree(source/'origins',dest/'origins',copy_function=chunk_storage.link_immutable)
    chunk_storage.fork_chunks(source,dest,marker)
    if source==save_dir('year0'):
        (dest/'evolution_rules').mkdir()
        readme=BASE/'evolution_rules'/'README.md'
        if readme.exists():shutil.copy2(readme,dest/'evolution_rules'/'README.md')
    else:
        shutil.copytree(rules_dir(source),dest/'evolution_rules',
                        ignore=shutil.ignore_patterns('__pycache__'),copy_function=clone_file)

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
    plan=dict(start=period,target=segments[-1]['end'],segments=segments)
    if getattr(args,'checkpoint_each_year',False):plan['checkpoint_each_year']=True
    return plan

def llm_config(args):
    """Resolve the opt-in local-LLM propose configuration, failing fast.

    Returns None unless --llm-propose was given; a missing model or
    llama-server binary is an error before any season advances.
    """
    if not getattr(args,'llm_propose',False):
        if getattr(args,'llm_model',None) or getattr(args,'llm_server',None) or getattr(args,'llm_source',None):
            raise ValueError('--llm-model/--llm-server/--llm-source require --llm-propose')
        return None
    import local_llm
    cfg=local_llm.resolve_config(args.llm_model,args.llm_server,getattr(args,'llm_source',None))
    local_llm.check_available(cfg)
    return cfg

def experiment_spec_config(args):
    """Resolve a verified experiment spec before creating a branch."""
    path=getattr(args,'experiment_spec',None)
    if not path:
        return None
    import experiment_spec
    if experiment_spec.verify(path) is not True:
        raise ValueError(f'experiment spec is invalid, tampered with, or unreadable: {path}')
    return experiment_spec.spec_hash(experiment_spec.load(path))

def advance(root,w,p,plan,llm=None):
    import play, development_cycle as cycle
    import gate_log
    gate_log.record_plan(root,plan)
    target=plan['target']
    t=time.monotonic()
    import engine,event_journal
    while w['period']<target and not gate(w):
        last_saved=w['period']
        with event_journal.Capture(root,w,engine) as journal:
            while w['period']<target and not gate(w):
                segment=next(x for x in plan['segments'] if w['period']<x['end'])
                phase=segment['phase']
                if phase!='keep' and w['development_cycle']['phase']!=phase:
                    if w['period']%4:raise ValueError('phase changes require year boundary')
                    w['development_cycle']['phase']=phase
                    if phase=='alternating':
                        w['development_cycle']['origin']=w['period']
                p=play.advance(w,p,origin_root=root)
                r=w['reports'][-1]
                emit(dict(event='season',period=w['period'],phase=r.get('development_phase'),
                          adults=r['adult_count'],minors=r['minor_count'],
                          median_sol=r['median_sol'],events=r['events'],
                          mining=r.get('mining_program',{}),pending=sum(q['status']=='pending' for q in w['requests'])))
                if plan.get('checkpoint_each_year') and w['period']%4==0:break
            if w['period']!=last_saved:
                play.commit(root,w,p,journal)
                if plan.get('checkpoint_each_year'):
                    emit(dict(event='checkpoint',period=w['period'],marker=(root/'LATEST').read_text().strip()))
    if llm is not None and gate(w)=='creation':
        import local_llm
        outcome=local_llm.auto_propose(root,w,p,llm)
        if outcome is not None:
            for row in outcome['stats']:
                emit(dict(event='llm_propose',request=row['id'],seconds=row['seconds'],fallback=row['fallback'],
                          attempts=row.get('attempts'),usage=row.get('usage')))
            emit(dict(event='llm_propose_done',model=outcome['model'],requests=len(outcome['stats']),
                      seconds=round(sum(r['seconds'] for r in outcome['stats']),3),
                      fallbacks=sum(r['fallback'] for r in outcome['stats']),
                      selected=outcome['result']['selected']))
    status(root,w)
    emit(dict(event='stop',gate=gate(w) or 'complete',period=w['period'],
              target=target,seconds=round(time.monotonic()-t,3)))
    return p

def main():
    # All relative paths are interpreted from the extracted project root.
    os.chdir(BASE)
    if not (BASE/'run'/'LATEST').exists() and (BASE/'history_parts').is_dir():
        import restore_history
        restore_history.restore()
    ap=argparse.ArgumentParser(description=__doc__)
    sub=ap.add_subparsers(dest='command',required=True)
    a=sub.add_parser('refinement',help='read-only bounded joint reconstruction of a finite closed block')
    a.add_argument('--experimental',action='store_true',help='required: isolated experimental feature (opt-in inventory 2026-12-16)')
    source=a.add_mutually_exclusive_group(required=True);source.add_argument('--spec');source.add_argument('--manifest')
    a.add_argument('--seed',type=int,default=40001);a.add_argument('--max-states',type=int,default=200000);a.add_argument('--strategy',choices=['enumerate','tree'],default='enumerate')
    a.add_argument('--var',action='append');a.add_argument('--evidence',help='JSON object; alternative hypothesis, never modifies canonical draw')
    a=sub.add_parser('status');a.add_argument('--run',default=str(save_dir('latest')));a.add_argument('--full',action='store_true')
    a=sub.add_parser('compact',help='losslessly compress existing checkpoints (run must be idle)')
    a.add_argument('--run',required=True);a.add_argument('--dry-run',action='store_true')
    a=sub.add_parser('dedup',help='offline content-addressed migration of checkpoints and origins')
    a.add_argument('--run',required=True);a.add_argument('--dry-run',action='store_true')
    a=sub.add_parser('compact-events',help='offline lossless conversion of event payloads')
    a.add_argument('--run',required=True)
    a=sub.add_parser('optimize-events',help='offline lossless integer-key event schema migration')
    a.add_argument('--run',required=True)
    a=sub.add_parser('archive-events',help='offline reversible block archive for committed history')
    a.add_argument('--run',required=True);a.add_argument('--keep-segments',type=int,default=2)
    a=sub.add_parser('verify-events',help='verify all event ranges and block checksums')
    a.add_argument('--run',required=True);a.add_argument('--digest',action='store_true',help='also hash all logical event payloads')
    a=sub.add_parser('export-events',help='restore all events to one standalone SQLite file')
    a.add_argument('--run',required=True);a.add_argument('--out',required=True)
    a=sub.add_parser('index-events',help='build compact personal-event index on an idle run')
    a.add_argument('--run',required=True)
    for command in ('seal-experiment','verify-experiment'):
        a=sub.add_parser(command);a.add_argument('--run',required=True)
        a.add_argument('--experimental',action='store_true',help='required: isolated experimental feature (opt-in inventory 2026-12-16)')
        if command=='seal-experiment':a.add_argument('--code-revision',required=True,help='exact simulator revision (include dirty diff identifier if applicable)')
    a=sub.add_parser('advance')
    a.add_argument('--experimental',action='store_true',help='enable isolated experimental features; required with --demographic-cohorts, --cohort-migration, --conditional-history, --causal-opportunities, --opaque-dynamics, --mortality-law and the other experimental flags (opt-in inventory 2026-12-16)')
    a.add_argument('--start',choices=['latest','year0'],default='latest')
    a.add_argument('--run',help='existing save instead of --start')
    a.add_argument('--out',help='new independent branch')
    group=a.add_mutually_exclusive_group();group.add_argument('--years',type=int);group.add_argument('--seasons',type=int)
    a.add_argument('--phase',choices=['keep','on','off','alternating'],default='keep')
    a.add_argument('--schedule')
    a.add_argument('--warmup',type=int,default=None,help='prehistory years (year0 start only; default 10 for a new world, 0 with --legacy-run or --mortality-law): carry institutions and norms, not persons')
    a.add_argument('--legacy-run',action='store_true',help='new year0 world with the previous behaviour: no default stable-event-identity, artifact-dependencies, warmup 10, yearly checkpoints, naming rules, or the init/pop/food/minor-mortality/no-replenish markers')
    a.add_argument('--opaque-dynamics',action='store_true',help='experimental continuing and derived unnamed phenomena; independent branch')
    a.add_argument('--causal-opportunities',action='store_true',help='activate experimental opaque material effects from conditional opportunities; independent branch')
    a.add_argument('--material-economy',action='store_true',help='experimental quarterly material ledger; requires authoritative cohorts and independent branch')
    a.add_argument('--material-scenario',help='JSON production profile, shocks and freight closures; requires --material-economy')
    a.add_argument('--cohort-migration',action='store_true',help='conserved age-cohort migration, independent branch with demographic cohorts')
    a.add_argument('--migration-rate-bps',type=int,default=None,help='annual mobility rate for ages 18–46, 0..1000')
    a.add_argument('--migration-sizing',choices=['unbounded','initial-destination-size'],help='experimental destination-size friction sensitivity')
    a.add_argument('--migration-closures',help='JSON list of committed region-corridor closures')
    a.add_argument('--cohort-allocation',choices=['conditional-v1','numpy-pcg64-hypergeom-v1'],help='optional pinned identity sampler; requires --demographic-cohorts')
    a.add_argument('--demographic-cohorts',action='store_true',help='authoritative age-cohort population experiment; independent branch, Python 3.12+')
    a.add_argument('--conditional-history',action='store_true',help='experimental read-only conditional population history; independent branch')
    a.add_argument('--observe-count',type=int,help='number of observed actors, not simulation population; independent branch')
    a.add_argument('--observe-log',choices=['full','observed','summary'],help='checkpoint log retention, full journal unchanged; independent branch')
    a.add_argument('--diplomatic-negotiation',action='store_true',help='enable negotiated agreements and commodity-aware trade; independent branch')
    a.add_argument('--political-history',action='store_true',help='enable experimental government, diplomacy and transport dynamics on an independent branch')
    a.add_argument('--artifact-dependencies',action='store_true',help='track physical schema-2 production provenance; independent branch')
    a.add_argument('--universal-travel',action='store_true',help='every person evaluates travel by motive; on by default for a new year0 world, off with --legacy-run')
    a.add_argument('--stable-event-identity',action='store_true',help='separate experienced-event randomness from journal IDs; independent branch')
    a.add_argument('--checkpoint-each-year',action='store_true',help='commit yearly without reloading, in addition to gates and final target')
    a.add_argument('--ordinary-credit-term',type=int,choices=range(1,41),metavar='1..40',help='experimental ordinary loan/credit maturity in seasons; independent branch')
    a.add_argument('--prepare-only',action='store_true',help='commit a new year-zero branch and its plan without advancing a season')
    a.add_argument('--annual-review',choices=['on','off'],default=None,help='external annual review gate only; new independent branch')
    a.add_argument('--sf-off',action='store_true',help='disable future-mining physics in a new year-zero branch')
    a.add_argument('--learning',action='store_true',help='enable the domain-generic learning foundation in a new year-zero branch')
    a.add_argument('--history-records',action='store_true',help='enable the P1 history record layer (typed refs, motion ids, symmetric decision records) in a new year-zero branch')
    a.add_argument('--affect-contagion',type=float,choices=[0.,.1,.3],default=None,help='optional direct affect contagion rate; new independent branch')
    a.add_argument('--mortality-law',help='ordinary or fixed:19..150; independent fork only')
    a.add_argument('--law-knowledge',choices=['public','observed'],default=None)
    a.add_argument('--law-credit-response',action='store_true',help='optional credit response to perceived lifespan')
    a.add_argument('--timing',choices=['adaptive','immediate'],default=None)
    a.add_argument('--functional-culture',action='store_true',help='enable artifact dependencies on an independent branch')

    a.add_argument('--relational-emergence',action='store_true',help='promote persistent observed relations; implies structural evolution, new independent branch')
    a.add_argument('--interaction-metrics',action='store_true',help='measure interaction dynamics; on by default for a new year0 world, off with --legacy-run')
    a.add_argument('--structural-evolution',action='store_true',help='enable experimental structural evolution on independent branch')
    a.add_argument('--innovation-randomness',type=int,choices=range(101),metavar='0..100',help='uniform candidate selection percentage; new branch only (default 30 for new cumulative worlds)')
    a.add_argument('--innovation-stream',action='append',default=[],metavar='STREAM=INT',help='independent opportunity, materials or selection salt; new branch only')
    a.add_argument('--affective-culture',action='store_true',help='enable experimental affective concepts on independent branch')
    a.add_argument('--mechanisms',help='reviewed portable mechanism catalog, new world only')
    a.add_argument('--llm-propose',action='store_true',help='answer propose-stage creation requests with a local llama.cpp model instead of waiting at the gate; compile answers still require the upper model/human')
    a.add_argument('--experiment-spec',help='path to a verified experiment specification to record in the run')
    a.add_argument('--llm-model',help='GGUF model path for --llm-propose (default: CIVCHAT_LLM_MODEL or the bundled Qwen3-1.7B-Q8_0)')
    a.add_argument('--llm-server',help='llama-server binary path for --llm-propose (default: CIVCHAT_LLAMA_SERVER or the bundled llama.cpp build)')
    a.add_argument('--llm-source',choices=['local','gemini'],help='propose source for --llm-propose: local llama.cpp (default) or the custom.gemini connector (gemini-3.1-flash-lite)')
    a=sub.add_parser('material-detail',help='read authoritative quarterly regional material ledger');a.add_argument('--run',required=True);a.add_argument('--period',type=int,required=True)
    a=sub.add_parser('cohort-detail',help='read-only authoritative age counts or conditional anonymous identity')
    a.add_argument('--run',required=True);a.add_argument('--region',required=True);a.add_argument('--period',type=int,required=True)
    a.add_argument('--age',type=int);a.add_argument('--rank',type=int);a.add_argument('--death',action='store_true',help='rank among deaths of the opening age cohort')
    a.add_argument('--journey',action='store_true',help='include regional movements in anonymous identity history')
    a.add_argument('--follow-to',type=int,help='follow observed identity to a later committed annual period')
    a=sub.add_parser('cohort-migration',help='read-only migration flow or anonymous migrant identity')
    a.add_argument('--run',required=True);a.add_argument('--period',type=int,required=True)
    a.add_argument('--origin');a.add_argument('--destination');a.add_argument('--age',type=int);a.add_argument('--rank',type=int)
    a=sub.add_parser('conditional-detail',help='read-only conditional reconstruction from a completed checkpoint')
    a.add_argument('--run',required=True);a.add_argument('--region',required=True);a.add_argument('--period',required=True,type=int)
    a.add_argument('--kind',required=True,choices=['person','death','opportunity'])
    a.add_argument('--start-index',type=int);a.add_argument('--stop-index',type=int)
    a=sub.add_parser('opaque-lineage',help='read an unnamed phenomenon and its causal ancestors');a.add_argument('--run',required=True);a.add_argument('--id',required=True)
    a=sub.add_parser('opportunity-detail',help='read an executed opaque opportunity and its interpretations');a.add_argument('--run',required=True);a.add_argument('--id',required=True)
    a=sub.add_parser('interpret');a.add_argument('--run',required=True);a.add_argument('--kind',required=True);a.add_argument('--id',required=True);a.add_argument('--field',required=True);a.add_argument('--value',required=True);a.add_argument('--evidence',action='append',required=True)
    a=sub.add_parser('escalate');a.add_argument('--run',required=True);a.add_argument('--id',required=True);a.add_argument('--reason',required=True)
    a=sub.add_parser('audit-origins',help='fully verify all origin snapshots referenced by latest checkpoint');a.add_argument('--run',required=True)
    a=sub.add_parser('origin');a.add_argument('--run',required=True);a.add_argument('--id',required=True);a.add_argument('--full',action='store_true')
    a=sub.add_parser('events');a.add_argument('--run',default=str(save_dir('latest')));a.add_argument('--kind');a.add_argument('--period',type=int);a.add_argument('--limit',type=int,default=30)
    a=sub.add_parser('phenomena');a.add_argument('--run',default=str(save_dir('latest')));a.add_argument('--actor');a.add_argument('--limit',type=int,default=20);a.add_argument('--relations-only',action='store_true')
    a=sub.add_parser('life');a.add_argument('--run',default=str(save_dir('latest')));a.add_argument('--actor',required=True);a.add_argument('--limit',type=int,default=100)
    a=sub.add_parser('replay-gates',help='replay a run\'s recorded gate decisions (gate_decisions.jsonl) onto a fresh fork and compare')
    a.add_argument('--run',required=True);a.add_argument('--out',required=True);a.add_argument('--target',type=int)
    a=sub.add_parser('session',help='single-writer interactive gate session (JSON lines on stdin)');a.add_argument('--run',required=True)
    a=sub.add_parser('resume');a.add_argument('--run',default=str(save_dir('latest')))
    a.add_argument('--llm-propose',action='store_true',help='answer propose-stage creation requests with a local llama.cpp model instead of waiting at the gate')
    a.add_argument('--llm-model',help='GGUF model path for --llm-propose (default: CIVCHAT_LLM_MODEL or the bundled Qwen3-1.7B-Q8_0)')
    a.add_argument('--llm-server',help='llama-server binary path for --llm-propose (default: CIVCHAT_LLAMA_SERVER or the bundled llama.cpp build)')
    a.add_argument('--llm-source',choices=['local','gemini'],help='propose source for --llm-propose: local llama.cpp (default) or the custom.gemini connector (gemini-3.1-flash-lite)')
    a=sub.add_parser('batch-propose');a.add_argument('--run',required=True);a.add_argument('--file',required=True)
    a=sub.add_parser('batch-answer');a.add_argument('--run',required=True);a.add_argument('--file',required=True)
    a=sub.add_parser('generalize');a.add_argument('--run',required=True);a.add_argument('--innovation',required=True);a.add_argument('--id',required=True);a.add_argument('--file',required=True,help='reviewed portable schema-2 rule');a.add_argument('--out',required=True,help='catalog destination')
    for command in ('answer','implement','review','pack','emotions'):
        a=sub.add_parser(command)
        a.add_argument('--run',default=str(save_dir('latest')))
        if command in ('answer','review'):a.add_argument('--file',required=True)
        if command=='implement':a.add_argument('--innovation',required=True)
        if command=='emotions':
            a.add_argument('--actor',required=True);a.add_argument('--limit',type=int,default=30);a.add_argument('--period',type=int)
    args=ap.parse_args()
    if args.command=='refinement':
        if not args.experimental:raise ValueError('refinement is an isolated experimental feature; pass --experimental to enable it (opt-in inventory 2026-12-16)')
        from historical_refinement import ClosedBlock
        if args.manifest:
            source=json.loads(absolute(args.manifest).read_text())
            block=ClosedBlock.restore(source.get('manifest',source))
        else:block=ClosedBlock(json.loads(absolute(args.spec).read_text()),seed=args.seed,max_states=args.max_states,strategy=args.strategy)
        evidence=json.loads(args.evidence) if args.evidence else None
        return emit(dict(manifest=block.export(),proposed_states=block.proposed_states,logical_states=block.logical_states,accepted_states=block.accepted_states,
            sample=block.sample(args.var,evidence=evidence),distribution=block.marginals(args.var,evidence=evidence)))
    if args.command in ('seal-experiment','verify-experiment'):
        if not args.experimental:raise ValueError(args.command+' is an isolated experimental feature; pass --experimental to enable it (opt-in inventory 2026-12-16)')
        import experiment_manifest as manifest
        root=absolute(args.run)
        result=manifest.seal(root,code_revision=args.code_revision) if args.command=='seal-experiment' else manifest.verify(root)
        return emit(dict(checkpoint=result['checkpoint'],period=result['period'],event_seq=result['event_seq'],files=len(result['files']),bytes=sum(x['bytes'] for x in result['files'].values()),code_revision=result['code_revision'],manifest=str(root/manifest.NAME)))
    if args.command=='opaque-lineage':
        import opaque_dynamics
        w,_=load(absolute(args.run))
        return emit(opaque_dynamics.detail(w,args.id))
    if args.command=='opportunity-detail':
        import causal_opportunities
        w,_=load(absolute(args.run))
        return emit(causal_opportunities.details(w,args.id))
    if args.command=='material-detail':
        import material_economy
        w,_=load(absolute(args.run))
        return emit(material_economy.detail(w,args.period))
    if args.command=='cohort-detail':
        import demographic_cohorts as dem
        w,_=load(absolute(args.run))
        if not dem.enabled(w):raise ValueError('demographic cohorts not enabled')
        if (args.age is None)!=(args.rank is None):raise ValueError('specify both --age and --rank for identity')
        if sum((args.journey,args.death,args.follow_to is not None))>1:raise ValueError('journey, death and follow are separate queries')
        if (args.death or args.journey or args.follow_to is not None) and args.age is None:raise ValueError('identity query requires age and rank')
        if args.age is None:return emit(dem.summary(w,args.region,args.period))
        if args.follow_to is not None:return emit(dem.follow_at(w,args.region,args.period,args.age,args.rank,args.follow_to))
        query=dem.death_at if args.death else dem.journey_at if args.journey else dem.person_at
        return emit(query(w,args.region,args.period,args.age,args.rank))
    if args.command=='cohort-migration':
        import demographic_cohorts as dem,cohort_migration as mig
        w,_=load(absolute(args.run))
        if not mig.enabled(w):raise ValueError('cohort migration not enabled')
        fields=(args.origin,args.destination,args.age,args.rank)
        if all(x is None for x in fields):return emit(mig.summary(w,args.period))
        if any(x is None for x in fields):raise ValueError('migrant query requires origin, destination, age, rank')
        return emit(dem.migrant_at(w,args.period,*fields))
    if args.command=='conditional-detail':
        import conditional_history
        w,_=load(absolute(args.run))
        return emit(conditional_history.query(w,args.region,args.period,args.kind,args.start_index,args.stop_index))
    if args.command=='optimize-events':
        import event_schema
        return emit(event_schema.migrate(absolute(args.run)))
    if args.command in ('archive-events','verify-events','export-events'):
        import event_archive
        root=absolute(args.run)
        if args.command=='archive-events':return emit(event_archive.archive(root,args.keep_segments))
        if args.command=='verify-events':
            result=event_archive.verify(root)
            if args.digest:
                n,digest,_=event_archive.logical_digest(root);result.update(logical_events=n,logical_sha256=digest)
            return emit(result)
        return emit(event_archive.restore_sqlite(root,absolute(args.out)))
    if args.command=='index-events':
        import event_subject_index
        return emit(event_subject_index.build(absolute(args.run)))
    if args.command=='compact-events':
        import event_codec
        return emit(event_codec.migrate(absolute(args.run)))
    if args.command=='dedup':
        import chunk_storage
        return emit(chunk_storage.migrate(absolute(args.run),dry_run=args.dry_run))
    if args.command=='compact':
        import checkpoint_storage
        return emit(checkpoint_storage.compact_run(absolute(args.run),dry_run=args.dry_run))
    if args.command in ('batch-answer','batch-propose'):
        import batch_creation
        root=absolute(args.run);w,p=load(root)
        action=batch_creation.propose if args.command=='batch-propose' else batch_creation.apply
        return emit(action(root,w,p,json.loads(absolute(args.file).read_text())))
    if args.command=='generalize':
        import emergence
        root=absolute(args.run);w,_=load(root)
        entry=emergence.generalize(w,args.innovation,args.id,json.loads(absolute(args.file).read_text()))
        out=absolute(args.out)
        catalog=json.loads(out.read_text()) if out.exists() else {'version':1,'mechanisms':[]}
        catalog['mechanisms'].append(entry)
        catalog=emergence.validate_catalog(catalog)
        tmp=out.with_name(out.name+'.tmp');tmp.write_text(json.dumps(catalog,ensure_ascii=False,indent=2));tmp.replace(out)
        return emit(entry)
    if args.command in ('answer','implement','review','pack','emotions'):
        import play
        cmd=[args.command,'--run',str(absolute(args.run))]
        for key in ('file','innovation','actor','limit','period'):
            value=getattr(args,key,None)
            if value is not None:cmd.extend(['--'+key,str(value)])
        sys.argv=[str(BASE/'play.py'),*cmd]
        return play.main()
    if args.command in ('interpret','escalate'):
        import adaptive,semantics,play,event_journal,engine
        root=absolute(args.run);w,p=load(root)
        opaque=args.command=='interpret' and args.kind in ('causal_opportunity','opaque_phenomenon')
        if not opaque and not adaptive.enabled(w):raise ValueError('requires v6')
        with event_journal.Capture(root,w,engine) as journal:
            if args.command=='interpret':
                result=semantics.assign(w,args.kind,args.id,args.field,args.value,args.evidence)
                if not opaque:engine.log(w,'semantic_field_assigned',entity=args.id,field=args.field,_period=w['period'])
            else:
                if gate(w):raise ValueError('finish current gate first')
                adaptive.mark_blocked(w,args.id,args.reason)
                q=next(q for q in w['requests'] if q['id']==args.id)
                q.update(status='ready_semantic',gate_reason='unsupported_effect')
                q=adaptive.activate(w);d=adaptive.decision(w,q)
                w['choices'].append(d);w['request']=play.request(w,q,d,[q['gate_reason']])
                engine.log(w,'innovation_semantic_due',request=q['id'],reason=q['gate_reason'],_period=w['period'])
                result=w['request']
            play.commit(root,w,p,journal)
        return emit(result)
    if args.command=='audit-origins':
        import adaptive
        from collections import defaultdict
        root=absolute(args.run);w,_=load(root)
        groups=defaultdict(list)
        for q in w['requests']:
            if adaptive.is_origin(q):groups[q['origin_snapshot']].append(q)
        for qs in groups.values():
            cache={}
            for q in qs:adaptive.origin(root,q,verify_files=True,cache=cache)
        return emit(dict(origins=len(groups),requests=sum(map(len,groups.values())),verified='full'))
    if args.command=='origin':
        import adaptive
        root=absolute(args.run);w,p=load(root)
        q=next((q for q in w['requests'] if q['id']==args.id and adaptive.is_origin(q)),None)
        if q is None:raise ValueError('unknown origin')
        snapshot=adaptive.origin(root,q,verify_files=args.full)
        if args.full:return emit(snapshot)
        return emit(dict(request=q['id'],subject=q['view'],context=adaptive.context(w,q),actor=snapshot['actors'][q['actor']],cash=snapshot['money'][q['actor']]))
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
            rows=phenomena.context(w,args.actor,12 if args.relations_only else args.limit)
            if args.relations_only:rows=[q for q in rows if 'relation' in q][:args.limit]
            return emit({'summary':phenomena.summary(w),'actor':args.actor,'phenomena':rows})
        state=phenomena.state(w)
        rows=(q for q in state['items'].values() if not args.relations_only or 'relation' in q)
        return emit({'summary':phenomena.summary(w),'phenomena':[{k:q[k] for k in ('id','origin','source','channel','strength','attention','status','peak','peak_members','cycles','history')}|({'relation':q['relation']} if 'relation' in q else {})|{'members':len(q['members'])} for q in sorted(rows,key=lambda x:(x['peak_members'],x['peak'],x['id']),reverse=True)[:args.limit]]})
    if args.command=='life':
        import life_timeline
        root=absolute(args.run);w,p=load(root)
        if not 1<=args.limit<=10000:raise ValueError('limit 1..10000')
        return emit(life_timeline.life(root,w,args.actor,args.limit))
    if args.command=='replay-gates':
        import gate_replay
        return emit(gate_replay.replay_run(absolute(args.run),absolute(args.out),args.target))
    if args.command=='status':
        root=absolute(args.run);w,p=load(root)
        return status(root,w,args.full)
    if args.command=='session':
        import gate_session
        return gate_session.serve(absolute(args.run),sys.stdin)
    if args.command=='resume':
        root=absolute(args.run);w,p=load(root)
        plan=json.loads((root/'plan.json').read_text())
        return advance(root,w,p,plan,llm_config(args))
    isolated=[name for name,on in (
        ('--demographic-cohorts',args.demographic_cohorts),('--cohort-migration',args.cohort_migration),
        ('--conditional-history',args.conditional_history),('--causal-opportunities',args.causal_opportunities),
        ('--opaque-dynamics',args.opaque_dynamics),('--mortality-law',args.mortality_law is not None),
        ('--law-knowledge',args.law_knowledge is not None),('--law-credit-response',args.law_credit_response),
        ('--prepare-only',args.prepare_only),('--affect-contagion',args.affect_contagion is not None),
        ('--ordinary-credit-term',args.ordinary_credit_term is not None),('--sf-off',args.sf_off),('--learning',args.learning),
        ('--history-records',args.history_records)) if on]
    if isolated and not args.experimental:
        raise ValueError('isolated experimental features require --experimental: '+' '.join(isolated)+' (opt-in inventory 2026-12-16; behaviour with --experimental is unchanged)')
    if args.material_scenario and not args.material_economy:raise ValueError('--material-scenario requires --material-economy')
    if (args.migration_rate_bps is not None or args.migration_closures or args.migration_sizing) and not args.cohort_migration:raise ValueError('migration settings require --cohort-migration')
    if args.cohort_allocation and not args.demographic_cohorts:raise ValueError('--cohort-allocation requires --demographic-cohorts')
    if args.observe_count is not None and args.observe_count<0:raise ValueError('observer count must be nonnegative')
    if args.start=='year0' and (args.run or not args.out):
        raise ValueError('year0 needs new --out, not --run')
    if args.start=='year0' and not args.legacy_run:
        # new-world defaults (docs/decisions/new-world-run-defaults.md); saves carry their own markers
        args.stable_event_identity=args.artifact_dependencies=args.checkpoint_each_year=args.universal_travel=True
        args.interaction_metrics=True
        if args.warmup is None and args.mortality_law is None:args.warmup=10
    args.warmup=args.warmup or 0
    root=absolute(args.run) if args.run else save_dir(args.start)
    if root==save_dir('year0') and not args.out:
        raise ValueError('initial checkpoint is read-only; use --out')
    if (args.structural_evolution or args.interaction_metrics or args.relational_emergence) and not args.out:raise ValueError('structural evolution/metrics require independent --out')
    if (args.prepare_only or args.annual_review is not None or args.sf_off or args.learning or args.history_records or args.affect_contagion is not None or args.stable_event_identity or args.universal_travel or args.artifact_dependencies or args.political_history or args.diplomatic_negotiation or args.demographic_cohorts or args.material_economy or args.cohort_migration or args.conditional_history or args.causal_opportunities or args.opaque_dynamics or args.observe_count is not None or args.observe_log is not None or args.ordinary_credit_term is not None) and not args.out:
        raise ValueError('preparation and experiment settings require independent --out')
    if args.mortality_law is not None:
        import world_laws
        world_laws.parse(args.mortality_law)
        if not args.out:raise ValueError('mortality law requires independent --out')
        if args.warmup:raise ValueError('law experiments and warmup must be separate branches')
    elif args.law_knowledge or args.law_credit_response:raise ValueError('law options require --mortality-law')
    source_year0=root==save_dir('year0')
    selection_explicit=args.innovation_randomness is not None or bool(args.innovation_stream)
    if (selection_explicit or args.affective_culture) and not args.out:
        raise ValueError('innovation selection changes require independent --out')
    salts={}
    for token in args.innovation_stream:
        name,sep,value=token.partition('=')
        if name not in ('opportunity','materials','selection') or not sep or name in salts:
            raise ValueError('innovation stream requires unique opportunity|materials|selection=INT')
        salts[name]=int(value)
    if args.functional_culture and not args.out:raise ValueError('functional culture requires independent --out')
    llm=llm_config(args)
    spec_hash_value=experiment_spec_config(args)
    if args.out:
        dest=absolute(args.out);fork(root,dest);root=dest
    w,p=load(root)
    if (args.prepare_only or args.sf_off or args.learning or args.history_records) and w['period']!=0:
        raise ValueError('--prepare-only, --sf-off, --learning and --history-records require year zero')
    if args.annual_review is not None and w['period']%4:
        raise ValueError('--annual-review changes require a year boundary')
    if spec_hash_value is not None:
        if 'experiment_spec_hash' not in w:
            import event_journal,engine,play
            w['experiment_spec_hash']=spec_hash_value
            with event_journal.Capture(root,w,engine) as journal:
                play.commit(root,w,p,journal)
        elif w['experiment_spec_hash']!=spec_hash_value:
            raise ValueError('experiment spec hash differs from the spec already recorded for this run')
    # v6.0 is the only current version: every new year0 branch activates it
    # unconditionally, and existing branches are never upgraded in place.
    if args.timing and not source_year0:raise ValueError('--timing only at v6 branch creation')
    if args.mechanisms and not source_year0:raise ValueError('--mechanisms requires new cumulative year0 world')
    default_selection=source_year0
    if source_year0:
        if gate(w):raise ValueError('resolve existing gates before creating a branch')
        changed=False
        if source_year0 and w['period']==0 and 'init_v2' not in w and not args.legacy_run:
            w['init_v2']=1;changed=True
        if source_year0 and w['period']==0 and 'pop_tracked' not in w and not args.legacy_run:
            w['pop_tracked']=1;changed=True
        if source_year0 and w['period']==0 and 'food_pressure' not in w and not args.legacy_run:
            w['food_pressure']=1;changed=True
        if source_year0 and w['period']==0 and 'minor_mortality' not in w and not args.legacy_run:
            w['minor_mortality']=1;changed=True
        if source_year0 and w['period']==0 and 'naming_rules' not in w and not args.legacy_run:
            w['naming_rules']=1;changed=True
        if not w.get('social_dynamics_version'):
            w['social_dynamics_version']=1;changed=True
        if w.get('adaptive_version'):raise ValueError('v6 already active')
        if w['period']%4:raise ValueError('v6 activation requires a year boundary')
        import adaptive
        adaptive.configure(w,args.timing or 'adaptive');changed=True
        import emergence
        emergence.configure(w,json.loads((absolute(args.mechanisms) if args.mechanisms else BASE/'mechanism_catalog_v1.json').read_text()))
        if not args.legacy_run:w['no_adult_replenish']=1
        if args.affective_culture:
            import affective_culture
            affective_culture.configure(w)
        if default_selection:
            import innovation_selection as selection
            selection.configure(w,args.innovation_randomness if args.innovation_randomness is not None else 30,salts)
        if changed:
            import event_journal,engine,play
            with event_journal.Capture(root,w,engine) as journal:
                play.commit(root,w,p,journal)

    if args.mortality_law is not None:
        if gate(w) or any(q['status']=='held' for q in w['requests']):raise ValueError('resolve held requests before changing natural law')
        import world_laws,event_journal,engine,play
        cfg=world_laws.configure(w,args.mortality_law,args.law_knowledge or 'public',args.law_credit_response)
        with event_journal.Capture(root,w,engine) as journal:
            engine.log(w,'world_law_configured',_period=w['period'],configuration=cfg)
            play.commit(root,w,p,journal)

    if args.structural_evolution or args.interaction_metrics or args.relational_emergence:
        if gate(w):raise ValueError('resolve existing gates before upgrading')
        import structural_evolution,event_journal,engine,play
        if args.structural_evolution:structural_evolution.configure(w)
        if args.interaction_metrics:structural_evolution.configure_metrics(w)
        if args.relational_emergence:
            import relational_emergence
            relational_emergence.configure(w)
        with event_journal.Capture(root,w,engine) as journal:play.commit(root,w,p,journal)
    if (selection_explicit and not default_selection) or (args.affective_culture and not w.get('affective_culture')):
        import innovation_selection as selection,event_journal,engine,play
        if gate(w) or any(q['status']=='held' for q in w['requests']):
            raise ValueError('configure innovation selection between creation gates (no held requests)')
        previous=w.get('innovation_selection',{})
        if selection_explicit:
            selection.configure(w, args.innovation_randomness if args.innovation_randomness is not None else previous.get('randomness',30),
                                previous.get('salts',{})|salts)
        if args.affective_culture:
            import affective_culture
            affective_culture.configure(w)
        with event_journal.Capture(root,w,engine) as journal:
            play.commit(root,w,p,journal)

    if args.functional_culture:
        if gate(w) or any(q['status']=='held' for q in w['requests']):raise ValueError('resolve held creation requests before enabling functional culture')
        import functional_culture,event_journal,engine,play
        functional_culture.configure(w)
        with event_journal.Capture(root,w,engine) as journal:play.commit(root,w,p,journal)

    if args.annual_review is not None or args.sf_off or args.learning or args.history_records or args.affect_contagion is not None or args.stable_event_identity or args.universal_travel or args.artifact_dependencies or args.political_history or args.diplomatic_negotiation or args.demographic_cohorts or args.material_economy or args.cohort_migration or args.conditional_history or args.causal_opportunities or args.opaque_dynamics or args.observe_count is not None or args.observe_log is not None or args.ordinary_credit_term is not None:
        import development_cycle as cycle,event_journal,engine,play
        if gate(w) not in (None,'annual_review'):
            raise ValueError('resolve existing creation and implementation gates before experiment settings')
        changed=False
        if args.political_history or args.diplomatic_negotiation:
            import political_history
            political_history.configure(w);changed=True
            if args.diplomatic_negotiation:
                import diplomacy
                diplomacy.configure(w)
        if args.demographic_cohorts:
            import demographic_cohorts
            demographic_cohorts.configure(w,args.cohort_allocation or demographic_cohorts.ALLOCATION);changed=True
        if args.cohort_migration:
            import cohort_migration as migration
            closures=json.loads(absolute(args.migration_closures).read_text()) if args.migration_closures else None
            migration.configure(w,args.migration_rate_bps if args.migration_rate_bps is not None else migration.DEFAULT_RATE,closures,args.migration_sizing or 'unbounded');changed=True
        if args.material_economy:
            import material_economy
            scenario=json.loads(absolute(args.material_scenario).read_text()) if args.material_scenario else None
            material_economy.configure(w,scenario);changed=True
        if args.conditional_history:
            import conditional_history
            conditional_history.configure(w);changed=True
        if args.causal_opportunities:
            import causal_opportunities
            causal_opportunities.configure(w);changed=True
        if args.opaque_dynamics:
            import opaque_dynamics
            opaque_dynamics.configure(w);changed=True
        if args.observe_count is not None or args.observe_log is not None:
            import observation
            observation.configure(w,args.observe_count,args.observe_log)
            observation.refresh(w,engine);changed=True
        if args.artifact_dependencies:
            w['artifact_dependency_version']=1;changed=True
        if args.universal_travel:
            w['universal_travel']=1;changed=True
        if args.stable_event_identity:
            import event_identity
            event_identity.configure(w);changed=True
        if args.ordinary_credit_term is not None:
            w['ordinary_credit_term']=args.ordinary_credit_term;changed=True
        if args.annual_review is not None:
            if 'development_cycle' not in w:cycle.configure(w,cycle.phase(w));changed=True
            required=args.annual_review=='on'
            if w['development_cycle']['require_review']!=required:
                w['development_cycle']['require_review']=required;changed=True
        if args.sf_off:
            import sf_mode
            sf_mode.configure(w,enabled=False);changed=True
        if args.learning:
            import learning
            learning.configure(w,True);changed=True
        if args.history_records:
            import history_base
            history_base.configure(w,True);changed=True
        if args.affect_contagion is not None:
            import affect_contagion
            before=w.get('affect_contagion')
            affect_contagion.configure(w,args.affect_contagion)
            changed=changed or before!=w.get('affect_contagion')
        if changed:
            with event_journal.Capture(root,w,engine) as journal:play.commit(root,w,p,journal)

    if args.warmup:
        if not source_year0 or w['period']!=0 or w.get('warmup'):raise ValueError('--warmup only at a fresh year0 branch')
        if args.warmup<0:raise ValueError('warmup years must be positive')
        import warmup,event_journal,engine,play
        w1,p1=load(root);warmup.advance_copy(w1,p1,args.warmup)
        emit(dict(event='warmup',**warmup.graft(w,w1)));del w1
        with event_journal.Capture(root,w,engine) as journal:
            play.commit(root,w,p,journal)
    plan=build_plan(args,w['period'])
    if (root/'plan.json').exists():
        old=json.loads((root/'plan.json').read_text())
        if w['period']<old['target']:
            raise ValueError('unfinished plan; use resume')
    if args.prepare_only:
        # Preparation publishes the same phase that a subsequent advance would
        # set before its first season. No actor ages, events or RNG are advanced.
        phase=plan['segments'][0]['phase']
        if phase!='keep' and w['development_cycle']['phase']!=phase:
            import event_journal,engine,play
            w['development_cycle']['phase']=phase
            if phase=='alternating':w['development_cycle']['origin']=w['period']
            with event_journal.Capture(root,w,engine) as journal:play.commit(root,w,p,journal)
    import chunk_storage
    chunk_storage.atomic(root/'plan.json',json.dumps(plan,ensure_ascii=False,indent=2).encode())
    chunk_storage.sync_dir(root)
    if args.prepare_only:
        status(root,w)
        return emit(dict(event='stop',gate='prepared',period=w['period'],target=plan['target'],seconds=0.0))
    advance(root,w,p,plan,llm)

if __name__=='__main__':
    try:main()
    except (ValueError,FileNotFoundError) as exc:
        print(f'ERROR: {exc}',file=sys.stderr);sys.exit(2)
