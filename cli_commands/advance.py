"""run.py subcommand `advance`: parser registration and execution.

Split out of run.py main() (command-table refactor, 2026-12-17).
The body is the original code, unchanged; run.py module helpers are
reached through a deferred `import run` so importing this module has
no side effects.
"""
import json
import sys


def register(sub):
    import run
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
    a.add_argument('--background-strength',type=float,default=None,metavar='FLOAT',help='background sector strength (T4): 1.0 is legacy behaviour, 0 is the closed-economy baseline with no background purchases; independent branch')
    a.add_argument('--prepare-only',action='store_true',help='commit a new year-zero branch and its plan without advancing a season')
    a.add_argument('--annual-review',choices=['on','off'],default=None,help='external annual review gate only; new independent branch')
    a.add_argument('--sf-off',action='store_true',help='disable future-mining physics in a new year-zero branch')
    a.add_argument('--learning',action='store_true',help='enable the domain-generic learning foundation in a new year-zero branch')
    a.add_argument('--learning-teaching',action='store_true',help='enable P5 teaching (stage 2 outcome feedback and stage 3a hypothesis transmission between holders) in a new year-zero branch; requires --learning')
    a.add_argument('--learning-teach-trust-coef',type=float,default=None,metavar='FLOAT',help='coefficient of the sender teaching track record in the adoption score for transmitted hypotheses (P5); 0 (default) removes the term; requires --learning-teaching')
    a.add_argument('--history-records',action='store_true',help='enable the P1 history record layer (typed refs, motion ids, symmetric decision records) in a new year-zero branch')
    a.add_argument('--econ-records',action='store_true',help='enable the N1 econ record layer (exchange/obligation vessels, naming acts) in a new year-zero branch')
    a.add_argument('--econ-base',action='store_true',help='enable the N3 generalized econ substrate (settlement denominations, default medium) in a new year-zero branch')
    a.add_argument('--precedent',action='store_true',help='enable the P3 precedent reading (A-2: governance votes read the institution archive) in a new year-zero branch; requires --history-records')
    a.add_argument('--governance-boundary',action='store_true',help='enable the T3 execution boundary (D3: passed governance changes apply together at the end of the vote round, judged under the previous settings, with append-only rule versions) in a new year-zero branch')
    a.add_argument('--background-terms',action='store_true',help='enable the N4 consideration terms for the background sector (level B1: purchases settle in currency and in kind under the recorded supply conditions) in a new year-zero branch; requires --econ-base')
    a.add_argument('--norm-claims',action='store_true',help='enable the T5 explicit causal binding for published norm claims (a claim bound to no activity is recorded with binding=None: a record with no effect) in a new year-zero branch')
    a.add_argument('--world-records',action='store_true',help='enable the N8 in-world records (dictionary compression in world archives, undecodable obligations frozen as residues, evidential/constitutive record modes) in a new year-zero branch; requires --history-records and --econ-records')
    a.add_argument('--stances',action='store_true',help='enable the P6a ADOPT_STANCE instrument (institutions adopt and repeal official stances through governance motions; content types are registered, stances are versioned) in a new year-zero branch')
    a.add_argument('--lifecourse',action='store_true',help='enable the P8 life-course layer (transition history with costs, the rare costly occupation-change path, the reputation adapter with inheritance, cohort derivation) in a new year-zero branch')
    a.add_argument('--emotion-evolution',action='store_true',help='enable the P9 emotion trait evolution (inheritance with copy error at majority, contact transmission with a commitment/experience bias, official emotion profiles as stances, hybridization from co-occurring emotions) in a new year-zero branch; requires --stances for the official profile')
    a.add_argument('--emotion-copy-error',type=float,default=None,metavar='RATE',help='per-element copy error rate for trait inheritance (P9); default 0; requires --emotion-evolution')
    a.add_argument('--emotion-transmission',type=float,default=None,metavar='RATE',help='per-season contact transmission rate for emotion traits (P9); default 0; requires --emotion-evolution')
    a.add_argument('--emotion-hybrid',type=float,default=None,metavar='RATE',help='per-pair hybridization rate for co-occurring emotions (P9); default 0; requires --emotion-evolution')
    a.add_argument('--emotion-shuffle',action='store_true',help='run every contact transmission with senders drawn from other locations (the P10 drift baseline: same world and rates, transmission only is replaced by the shuffle control); stored in the world at configure time, so continuation segments keep the mode without re-passing the flag; requires --emotion-evolution')
    a.add_argument('--separation-window',nargs=4,metavar=('SITE_A','SITE_B','START','END'),help='declare a separation window between two sites (item 28): while journal period START <= p < END, travel and postal exchange between the pair are suppressed and the window opening/closing is journalled; stored in the world at configure time, so continuation segments keep the window without re-passing the flag; new year-zero branch only')
    a.add_argument('--media',action='store_true',help='enable the N5 media instrument (institutions designate media by function through ADOPT_STANCE; acceptance of objects is learned) in a new year-zero branch; requires --stances')
    a.add_argument('--dissonance',action='store_true',help='enable the P6c dissonance detection (an official stance whose implied predictions do worse than a member\'s own belief on the member\'s own evidence is recorded as a dissonance, with its resolution path observed) in a new year-zero branch; requires --learning and --stances')
    a.add_argument('--constraint-tools',action='store_true',help='enable the P7 constraint tools (institutions adopt catalog tools through ADOPT_STANCE: automatic motion fees and review cycles, discretionary dissonance fines; the catalog is a closed schema, which is the physical boundary check) in a new year-zero branch; requires --stances')
    a.add_argument('--prices',action='store_true',help='enable the N6 generalized prices and activity costs (a price is an exchange condition between objects; a single-medium price table exists only under a medium designation; costs are denominated in cash, objects or time) in a new year-zero branch')
    a.add_argument('--institution-links',action='store_true',help='enable the N11 cross-cutting institution transitions (conditional multi-operation transitions over all slots, inheritance as a cross transition, multi-parent lineage DAG, three separate legitimacy records with no world-level verdict) in a new year-zero branch; requires --institution-slots')
    a.add_argument('--procedure-versions',action='store_true',help='enable the N12 procedure versions (procedures adopted as stances form an immutable version chain; changes take effect from the next execution boundary and are judged under the old procedure; the world-internal archive mirror can lose versions, making validity unconfirmable as a recorded state) in a new year-zero branch; requires --stances')
    a.add_argument('--procedure-archive-capacity',type=int,default=None,metavar='N',help='bound each world-internal procedure archive mirror to N versions, oldest shed first (N12); requires --procedure-versions')
    a.add_argument('--execution-gas',action='store_true',help='enable the N13 in-world execution gas (basic operations actually performed are metered; with influence above zero their cost is charged to members\' time and archive capacity) in a new year-zero branch')
    a.add_argument('--execution-gas-influence',type=float,default=None,metavar='FLOAT',help='quasi-parameter: how strongly execution gas bites into in-world resources (N13); 0 (default) is the no-gas control condition; requires --execution-gas')
    a.add_argument('--cognitive-interface',action='store_true',help='enable the N14 cognitive interface (a bounded bias from official stances to members\' learning, mediated only by learned trust in the institution as a source; officialness itself carries no weight) in a new year-zero branch; requires --learning and --stances')
    a.add_argument('--rule-experience',action='store_true',help='enable the L1-experience layer (rule outcomes recorded with their parties -- votes, institution dissolution/merger, archive and teacher loss -- enter the parties\' experience fields, with a disposition readout for experience-based judgment) in a new year-zero branch; requires --learning')
    a.add_argument('--institution-slots',action='store_true',help='enable the N10 slot expression of institutions (the existing kinds re-expressed as functional slot presets, scope set independently of membership, inter-institution relations recorded) in a new year-zero branch')
    a.add_argument('--history-loss',action='store_true',help='enable the P4 loss application (belief.lost for dead bearers, archive loss for dissolved institutions) in a new year-zero branch; requires --history-records')
    a.add_argument('--history-archive-capacity',type=int,default=None,metavar='N',help='bound each recorded institution archive to N total rows (history + motions, oldest shed first) in a new year-zero branch; requires --history-loss')
    a.add_argument('--history-reactivation-scale',type=float,default=None,metavar='FLOAT',help='trace scale for P4 reactivation of lost beliefs/archives: per-period probability 1-exp(-trace/scale); requires --history-loss')
    a.add_argument('--history-reactivation-flat-rate',type=float,default=None,metavar='FLOAT',help='trace-independent flat per-period reactivation probability (control for --history-reactivation-scale); requires --history-loss')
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


def run(args):
    import run
    isolated=[name for name,on in (
        ('--demographic-cohorts',args.demographic_cohorts),('--cohort-migration',args.cohort_migration),
        ('--conditional-history',args.conditional_history),('--causal-opportunities',args.causal_opportunities),
        ('--opaque-dynamics',args.opaque_dynamics),('--mortality-law',args.mortality_law is not None),
        ('--law-knowledge',args.law_knowledge is not None),('--law-credit-response',args.law_credit_response),
        ('--prepare-only',args.prepare_only),('--affect-contagion',args.affect_contagion is not None),
        ('--ordinary-credit-term',args.ordinary_credit_term is not None),('--background-strength',args.background_strength is not None),('--sf-off',args.sf_off),('--learning',args.learning),('--learning-teaching',args.learning_teaching),('--learning-teach-trust-coef',args.learning_teach_trust_coef is not None),
        ('--history-records',args.history_records),('--econ-records',args.econ_records),('--econ-base',args.econ_base),('--precedent',args.precedent),('--governance-boundary',args.governance_boundary),('--background-terms',args.background_terms),('--history-loss',args.history_loss),('--history-archive-capacity',args.history_archive_capacity is not None),('--history-reactivation-scale',args.history_reactivation_scale is not None),('--history-reactivation-flat-rate',args.history_reactivation_flat_rate is not None),('--norm-claims',args.norm_claims),('--world-records',args.world_records),('--stances',args.stances),('--lifecourse',args.lifecourse),('--media',args.media),('--institution-slots',args.institution_slots),('--separation-window',args.separation_window is not None)) if on]
    if isolated and not args.experimental:
        raise ValueError('isolated experimental features require --experimental: '+' '.join(isolated)+' (opt-in inventory 2026-12-16; behaviour with --experimental is unchanged)')
    if args.material_scenario and not args.material_economy:raise ValueError('--material-scenario requires --material-economy')
    if args.precedent and not args.history_records:raise ValueError('--precedent requires --history-records (precedent is read from the recorded institution archives)')
    if args.learning_teaching and not args.learning:raise ValueError('--learning-teaching requires --learning (teaching transmits the learning foundation hypotheses)')
    if args.learning_teach_trust_coef is not None and not args.learning_teaching:raise ValueError('--learning-teach-trust-coef requires --learning-teaching')
    if args.learning_teach_trust_coef is not None and args.learning_teach_trust_coef<0:raise ValueError('--learning-teach-trust-coef must be >= 0')
    if args.history_loss and not args.history_records:raise ValueError('--history-loss requires --history-records (loss applies to the recorded extinction log)')
    if (args.history_archive_capacity is not None or args.history_reactivation_scale is not None or args.history_reactivation_flat_rate is not None) and not args.history_loss:raise ValueError('--history-archive-capacity and the --history-reactivation-* settings require --history-loss')
    if args.history_archive_capacity is not None and args.history_archive_capacity<0:raise ValueError('--history-archive-capacity must be >= 0')
    if args.history_reactivation_scale is not None and args.history_reactivation_scale<=0:raise ValueError('--history-reactivation-scale must be > 0')
    if args.history_reactivation_flat_rate is not None and not 0<=args.history_reactivation_flat_rate<=1:raise ValueError('--history-reactivation-flat-rate must be within [0, 1]')
    if args.background_terms and not args.econ_base:raise ValueError('--background-terms requires --econ-base (background settlements go through the generalized substrate)')
    if args.world_records and not (args.history_records and args.econ_records):raise ValueError('--world-records requires --history-records and --econ-records (world dictionaries live in the recorded archives and compress the recorded obligations)')
    if args.media and not args.stances:raise ValueError('--media requires --stances (media are designated through the ADOPT_STANCE instrument)')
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
    root=run.absolute(args.run) if args.run else run.save_dir(args.start)
    if root==run.save_dir('year0') and not args.out:
        raise ValueError('initial checkpoint is read-only; use --out')
    if (args.structural_evolution or args.interaction_metrics or args.relational_emergence) and not args.out:raise ValueError('structural evolution/metrics require independent --out')
    if (args.prepare_only or args.annual_review is not None or args.sf_off or args.learning or args.learning_teaching or args.learning_teach_trust_coef is not None or args.history_records or args.econ_records or args.econ_base or args.precedent or args.governance_boundary or args.background_terms or args.history_loss or args.history_archive_capacity is not None or args.history_reactivation_scale is not None or args.history_reactivation_flat_rate is not None or args.norm_claims or args.world_records or args.stances or args.lifecourse or args.media or args.institution_slots or args.separation_window is not None or args.affect_contagion is not None or args.stable_event_identity or args.universal_travel or args.artifact_dependencies or args.political_history or args.diplomatic_negotiation or args.demographic_cohorts or args.material_economy or args.cohort_migration or args.conditional_history or args.causal_opportunities or args.opaque_dynamics or args.observe_count is not None or args.observe_log is not None or args.ordinary_credit_term is not None or args.background_strength is not None) and not args.out:
        raise ValueError('preparation and experiment settings require independent --out')
    if args.mortality_law is not None:
        import world_laws
        world_laws.parse(args.mortality_law)
        if not args.out:raise ValueError('mortality law requires independent --out')
        if args.warmup:raise ValueError('law experiments and warmup must be separate branches')
    elif args.law_knowledge or args.law_credit_response:raise ValueError('law options require --mortality-law')
    source_year0=root==run.save_dir('year0')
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
    llm=run.llm_config(args)
    spec_hash_value=run.experiment_spec_config(args)
    if args.out:
        dest=run.absolute(args.out);run.fork(root,dest);root=dest
    w,p=run.load(root)
    if (args.prepare_only or args.sf_off or args.learning or args.learning_teaching or args.learning_teach_trust_coef is not None or args.history_records or args.econ_records or args.econ_base or args.precedent or args.governance_boundary or args.background_terms or args.history_loss or args.history_archive_capacity is not None or args.history_reactivation_scale is not None or args.history_reactivation_flat_rate is not None or args.norm_claims or args.world_records or args.stances or args.lifecourse or args.media or args.institution_slots or args.separation_window is not None) and w['period']!=0:
        raise ValueError('--prepare-only, --sf-off, --learning, --history-records, --econ-records, --econ-base, --precedent, --governance-boundary, --background-terms, --history-loss, --history-archive-capacity, --history-reactivation-scale, --history-reactivation-flat-rate, --norm-claims, --world-records, --stances and --separation-window require year zero')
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
        if run.gate(w):raise ValueError('resolve existing gates before creating a branch')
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
        emergence.configure(w,emergence.catalog_for(args.mechanisms,run.BASE))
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
        if run.gate(w) or any(q['status']=='held' for q in w['requests']):raise ValueError('resolve held requests before changing natural law')
        import world_laws,event_journal,engine,play
        cfg=world_laws.configure(w,args.mortality_law,args.law_knowledge or 'public',args.law_credit_response)
        with event_journal.Capture(root,w,engine) as journal:
            engine.log(w,'world_law_configured',_period=w['period'],configuration=cfg)
            play.commit(root,w,p,journal)

    if args.structural_evolution or args.interaction_metrics or args.relational_emergence:
        if run.gate(w):raise ValueError('resolve existing gates before upgrading')
        import structural_evolution,event_journal,engine,play
        if args.structural_evolution:structural_evolution.configure(w)
        if args.interaction_metrics:structural_evolution.configure_metrics(w)
        if args.relational_emergence:
            import relational_emergence
            relational_emergence.configure(w)
        with event_journal.Capture(root,w,engine) as journal:play.commit(root,w,p,journal)
    if (selection_explicit and not default_selection) or (args.affective_culture and not w.get('affective_culture')):
        import innovation_selection as selection,event_journal,engine,play
        if run.gate(w) or any(q['status']=='held' for q in w['requests']):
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
        if run.gate(w) or any(q['status']=='held' for q in w['requests']):raise ValueError('resolve held creation requests before enabling functional culture')
        import functional_culture,event_journal,engine,play
        functional_culture.configure(w)
        with event_journal.Capture(root,w,engine) as journal:play.commit(root,w,p,journal)

    if args.annual_review is not None or args.sf_off or args.learning or args.learning_teaching or args.learning_teach_trust_coef is not None or args.history_records or args.econ_records or args.econ_base or args.precedent or args.governance_boundary or args.background_terms or args.history_loss or args.history_archive_capacity is not None or args.history_reactivation_scale is not None or args.history_reactivation_flat_rate is not None or args.norm_claims or args.world_records or args.stances or args.lifecourse or args.media or args.institution_slots or args.separation_window is not None or args.affect_contagion is not None or args.stable_event_identity or args.universal_travel or args.artifact_dependencies or args.political_history or args.diplomatic_negotiation or args.demographic_cohorts or args.material_economy or args.cohort_migration or args.conditional_history or args.causal_opportunities or args.opaque_dynamics or args.observe_count is not None or args.observe_log is not None or args.ordinary_credit_term is not None or args.background_strength is not None:
        import development_cycle as cycle,event_journal,engine,play
        if run.gate(w) not in (None,'annual_review'):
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
            closures=json.loads(run.absolute(args.migration_closures).read_text()) if args.migration_closures else None
            migration.configure(w,args.migration_rate_bps if args.migration_rate_bps is not None else migration.DEFAULT_RATE,closures,args.migration_sizing or 'unbounded');changed=True
        if args.material_economy:
            import material_economy
            scenario=json.loads(run.absolute(args.material_scenario).read_text()) if args.material_scenario else None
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
        if args.background_strength is not None:
            import background
            background.configure(w,args.background_strength);changed=True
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
        if args.learning_teaching:
            import learning
            learning.configure_teaching(w,True,args.learning_teach_trust_coef);changed=True
        if args.history_records:
            import history_base
            history_base.configure(w,True);changed=True
        if args.econ_records:
            import econ_records
            econ_records.configure(w,True);changed=True
        if args.econ_base:
            import econ_base
            econ_base.configure(w,True);changed=True
        if args.precedent:
            import precedent
            precedent.configure(w,True);changed=True
        if args.governance_boundary:
            import governance_boundary
            governance_boundary.configure(w,True);changed=True
        if args.background_terms:
            import background_terms
            background_terms.configure(w,True);changed=True
        if args.norm_claims:
            import norm_claims
            norm_claims.configure(w,True);changed=True
        if args.world_records:
            import world_records
            world_records.configure(w,True);changed=True
        if args.stances:
            import stances
            stances.configure(w,True);changed=True
        if args.lifecourse:
            import lifecourse
            lifecourse.configure(w,True);changed=True
        if args.emotion_evolution:
            import emotion_evolution
            params={}
            if args.emotion_copy_error is not None:params['copy_error_rate']=args.emotion_copy_error
            if args.emotion_transmission is not None:params['transmission_rate']=args.emotion_transmission
            if args.emotion_hybrid is not None:params['hybrid_rate']=args.emotion_hybrid
            emotion_evolution.configure(w,True,transmission_shuffle=args.emotion_shuffle,**params);changed=True
        if args.media:
            import media
            media.configure(w,True);changed=True
        if args.dissonance:
            import dissonance
            dissonance.configure(w,True);changed=True
        if args.constraint_tools:
            import constraint_tools
            constraint_tools.configure(w,True);changed=True
        if args.prices:
            import prices
            prices.configure(w,True);changed=True
        if args.institution_links:
            import institution_links
            institution_links.configure(w,True);changed=True
        if args.procedure_versions:
            import procedure_versions
            procedure_versions.configure(w,True,args.procedure_archive_capacity);changed=True
        if args.execution_gas:
            import execution_gas
            influence=args.execution_gas_influence if args.execution_gas_influence is not None else 0.0
            execution_gas.configure(w,True,influence);changed=True
        if args.cognitive_interface:
            import cognitive_interface
            cognitive_interface.configure(w,True);changed=True
        if args.rule_experience:
            import rule_experience
            rule_experience.configure(w,True);changed=True
        if args.institution_slots:
            import institution_slots
            institution_slots.configure(w,True);changed=True
        if args.separation_window is not None:
            import separation
            separation.configure(w,*args.separation_window);changed=True
        if args.history_loss:
            import history_loss
            history_loss.configure(w,True);changed=True
            if args.history_archive_capacity is not None:
                history_loss.configure_capacity(w,args.history_archive_capacity)
            if args.history_reactivation_scale is not None or args.history_reactivation_flat_rate is not None:
                history_loss.configure_reactivation(w,args.history_reactivation_scale,args.history_reactivation_flat_rate)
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
        w1,p1=run.load(root);warmup.advance_copy(w1,p1,args.warmup)
        run.emit(dict(event='warmup',**warmup.graft(w,w1)));del w1
        with event_journal.Capture(root,w,engine) as journal:
            play.commit(root,w,p,journal)
    plan=run.build_plan(args,w['period'])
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
        run.status(root,w)
        return run.emit(dict(event='stop',gate='prepared',period=w['period'],target=plan['target'],seconds=0.0))
    run.advance(root,w,p,plan,llm)
