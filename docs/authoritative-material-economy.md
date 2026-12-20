# Experimental authoritative material economy

This is the next opt-in step after authoritative cohort demography/migration.
The aggregate census and physical provision ledger are the authoritative outcomes
of this **experimental** model. Named agents, money, institutions, and the
pre-existing money-equivalent real economy remain a separate micro-model.
Do not add or compare their commodity values as if they were the same units.
(Reading fixed 2026-12-20, large-review package 3 #20: the two ledgers can run
in the same period; the prohibition is on summing or comparing their
production/consumption figures, not on running both.)

Capacity bought with goods investment raises production only up to the labour
ceiling (`initial_capacity * labour * 2 / initial_labour` in `baseline()`);
capacity beyond that ceiling produces nothing while labour is unchanged, so a
capacity increase must not be read as a realised production increase without
checking it against the ceiling (reading fixed 2026-12-20, package 3 #19).

## Design and causal order

Each quarter, for each region and commodity (food, fuel, goods):

1. Read the independent cohort census at the opening boundary. The model assumes
   100 food, 20 fuel and 25 goods provision units per resident per quarter.
   Initial productive capacity is scenario-defined as percentages of initial
   demand; initial inventories equal one quarter of quarterly demand. Local
   production is limited by infrastructure and the number aged 18–64.
2. Apply any sealed production shock, then existing opaque continuing and new
   root material effects **once**, to aggregate output, not the sampled
   micro-market. Previous scarcity for opaque persistence is read here. When
   activated late, earlier opaque evidence remains unchanged; subsequent
   execution events use the explicit unit `commodity_provision_v1`. No
   retrospective conversions are made.
3. Reserve domestic demand first. Send surplus on direct geographic corridors
   using an integer maximum-flow solver (no transshipment); route capacities
   originate from initial populations and travel distance. Deterministic sorted
   edge order resolves non-unique maximum-flow choices. Exogenous corridor
   closures are explicit, independent from the migration-only closures.
4. Consume available supply; record unmet demand. After consumption, convert
   at most one quarter of spare goods into food capacity for later quarters,
   with 20 goods units per added unit of quarterly food production capacity
   and a target of 115% of local demand. Fuel and goods capacity do not grow
   here. Retain 80%, 95%, and 98% of remaining food, fuel, and goods respectively,
   subject to storage ceilings equal to two quarters of initial demand.
5. For each commodity, enforce
   opening + production + imports = exports + consumption + investment + losses + closing.
   The trade edges are themselves committed; global imports equal exports.

At year end, the four quarter food unmet/demand ratio is quantized to integer
basis points. Ordinary age-specific death hazards are multiplied by
1 + 2 * shortfall; fertility is multiplied by max(0.1, 1 - 1.5 * shortfall).
Fixed lifespan remains an exact law: shortfall affects fertility but never
introduces earlier death. These are deliberately explicit **hypothetical**
parameters, not inferred biological relationships.

Migration draws potential routes exactly as before, then refuses each
potential migrant with probability equal to the destination's realized food
shortfall (basis points) in the preceding year (exact binomial thinning with
its own keyed stream per route and age). There is no settlement quota. Refused
moves stay at origin and are distinct from corridor-blocked moves; no
rerouting. Because refusal only selects a subset of a fixed potential set,
unrelated individuals keep their identities across branches. Conditional
identity rankings use realized edges plus the recorded refusals.

## Usage

```sh
python run.py advance --run OLD --out NEW --demographic-cohorts --cohort-migration \
    --material-economy --material-scenario /path/to/scenario.json --years 5
python run.py material-detail --run NEW --period 4
python run.py cohort-migration --run NEW --period 4
python tools/material_economy_experiment.py --out /tmp/material_validation.json
```

When an existing annual-boundary checkpoint already has authoritative cohorts
and migration, omit those activation flags. Existing events and identities
are unchanged. Without the material flag previous simulation behavior remains
the same. A material scenario is sealed at activation; there is no live
parameter editing. Periods in scenario and detail refer to **completed**
quarter numbers (1-indexed).

Example scenario:
```json
{"production_bps":{"リュセ":{"food":7500,"fuel":7000,"goods":14000}},
 "shocks":[{"region":"オルシア","commodity":"food","start_period":5,"end_period":12,"bps":2000}],
 "closures":[{"regions":["リュセ","オルシア"],"start_period":5,"end_period":12}]}
```

Unknown regions default to 110% initial production/demand in each commodity.
Profiles, shock magnitudes and freight conversion factors are synthetic
scenario settings, not estimates of geographic or historical resources.

Event interpretation: see `material_economy_event_schema.jsonl`. The complete
edge ledger is in the saved state's material quarters and available via
`material-detail`; the regular event stream contains per-region per-commodity
balance rows and annual realized/blocked move events. The journal event
`period` is the engine's zero-based current period; the ledger's `period`
is the completed boundary (journal period + 1).

## Limitations and experiments

The material model is not a general physical economy: no land constraints,
housing, joint production, labor allocation between commodities, freight fuel
cost, price formation, foreign treasury transfers, endogenous transportation
construction, household heterogeneity, or political closure feedback. The
named macro/micro political and trade calculations remain separate. Production
can be raised by explicitly modeled capital conversion or opaque effects,
but new categories of physical goods are not yet creatable. The coarse
settlement limit is strong and suppresses migration; it need not describe
actual settlement willingness. The result is useful as a counterexample to
unbounded mobility, not a calibrated population projection.

The five-year and century experiments deliberately distinguish complete
engine simulation (external LLM creation off, opaque engine events on) from
aggregate-only simulation (no named actions, no opaque model). Neither is a
full century-scale civilization-history experiment. See the validation table
below and `material_validation.json` for numeric details. Do not generalize
aggregate census/material equality to the entire civilization.

### Measured results (Python 3.12+, seed 42 primary run)

| 5-year actual engine | Residents | Hub residents | Time (s) |
|---|---:|---:|---:|
| 100 actors / 25 observers | 209,487,487 | 4,308,590 | 1.058 |
| 200 / 25 | 209,487,487 | 4,308,590 | 1.831 |
| 400 / 25 | 209,487,487 | 4,308,590 | 3.578 |
| 200 / 0 | 209,487,487 | 4,308,590 | 1.842 |
| 200 / 25, drought | 206,858,999 | 4,323,151 | 1.815 |
| 200 / 25, freight closure | 209,487,487 | 4,308,590 | 1.839 |

The first four have identical full census/migration and material JSON
digests; for the two 200-actor runs, named actor/money/tie/object digests also
match. Eighty opaque roots are recorded per baseline run. The 20-quarter
material state is 132,787 bytes compact UTF-8 JSON. Drought at 20% baseline
food production in オルシア produces 53.18% and 71.96% unmet annual food
demand in years 2 and 3. The chosen closure does change freight allocation,
but alternate direct routes meet domestic requirements; the population
path is unchanged. This is a negative result against equating a corridor
closure with a demographic shock.

| 100-year aggregate-only, seed 42 | Residents | Hub residents | Time (s) |
|---|---:|---:|---:|
| No material model, uncapped migration | 934,809,138 | 215,576,432 | 4.993 |
| Material model, open | 288,851,452 | 4,267,233 | 4.349 |
| Material model, drought | 289,074,166 | 4,240,178 | 4.472 |
| Material model, freight closure | 288,851,452 | 4,267,233 | 5.756 |
| Material model, fixed lifespan 60 | 390,092,525 | 5,759,638 | 2.787 |

Open scenario, seeds 42–44: world residents 288.847–288.882 million,
hub residents 4.265–4.267 million. The material ledger after 400 quarters
is about 2.495 MB. (Superseded by the shortfall-refusal rule above, see docs/decisions/migration-refusal-by-shortage.md.) The open scenario rejects 185,771,770 potential moves
by capacity and realizes only 1,634,607, i.e. rejects 99.13%. This is **not**
validation of the settlement model: recurring net-output gross admission
is too restrictive to represent growing import-dependent cities. The drought
run even has a slightly higher final world population after the early
shortfall, emphasizing path dependence and model sensitivity. Future work
should use available freight/expansion capacity and endogenous migration
choice, rather than hard-coding the resulting city size.

Late activation on the previous 1,000-actor year-5 checkpoint reached year 6
in 30.196 s CLI execution. All prior demographic, migration and opaque-root
records matched exactly. New annual moves 134,262; capacity-denied potential
moves 1,255,250; 4-quarter material state 27,799 bytes. Full audits passed.
Full regression: 327 tests, 324 passed, 3 skipped, zero failures (41.336 s).
Timings are single wall-clock observations and some runs were concurrent.
The different transition kernels and movement counts preclude claiming a
like-for-like speedup; no 100-year full-engine runtime measurement was made.
