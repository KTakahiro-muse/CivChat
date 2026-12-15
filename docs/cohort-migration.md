# Conserved cohort migration and bidirectional historical identity

Follow-up to the age-cohort demographic ledger. This opt-in model commits
interregional migration before any query of individual migrants. It changes
the real regional census, not merely observer logs; named actors' migration
remains a separate micro-model.

## Model and boundaries

* Age-cohort births and deaths occur first; survivors age one year. A
  synchronous interregional transition then moves existing post-demographic
  cohorts. A person can move at most once per year, and newborns do not move
  during their birth year. No explicit household co-migration.
* At activation, freeze the existing bidirectional routes, journey days,
  fares and real-wage proxy (skilled wage / cost index). Destination weights
  are proportional to that proxy divided by one plus transit days and fare
  in weeks of source wages; the best route between a pair supplies its weight.
  No named agents, changing market prices or log IDs affect subsequent draws.
  Different initial economic inputs, including late activation on diverged
  worlds, can create different models.
* The baseline annual mobility probability is 100 basis points (1%) for ages
  18–46, half for ages 1–17 and 47–64, a quarter for age 65+, zero for age 0.
  The rate is a sensitivity parameter, not a calibrated estimate.
  A source's probability is distributed across neighboring regions according
  to the frozen weights, with staying as the remaining category. Sequential
  binomial conditionals sample the multinomial count without enumerating
  residents. Regions with no connections stay unchanged.
* Optional `initial-destination-size` sizing multiplies each directional
  probability by min(1, initial destination census/current source census).
  This is a bounded *pairwise size proxy*, not actual aggregate housing
  capacity, not a hard cap on total incoming migration, and not a
  calibrated gravity or labor-market model. Default `unbounded` does not
  impose this additional factor.
* An explicit scenario may close bidirectional corridors for inclusive
  global year intervals. The full potential multinomial is drawn first,
  then blocked routes become staying. Other realized route-age counts are
  exactly unchanged from an open run with the same pre-migration cohort
  counts, rates and keys. After populations diverge, indirect differences
  are possible. No automatic rerouting. Blocked counts mean **modeled
  opportunities not realized**; they do not represent actual migrants
  or independently resolved individuals.
* Each annual row stores directional age arrays. Outgoing plus blocked
  counts cannot exceed the source cohort. Actual incoming and outgoing
  totals must match globally, and opening - deaths + births - emigrants +
  immigrants = closing in each region. Age-specific global population is
  conserved by migration. Regional birth/death rates can differ, so the
  world population may diverge in later years as the location of people
  changes. Historical conditional-history flows use the new census and
  the opportunity exposure remains consistent.
* No automatic coupling to the existing actor-dependent political
  infrastructure, war, food, jobs, housing, border laws or travel
  contracts. The closure is a controlled migration experiment, not a
  declaration that all transport or trade stopped. The next integration
  needs canonical aggregate capacity and resource accounts before feeding
  economic or political pressure back into migration.

## Conditional lineage

At each source, allocate exactly the committed counts to mutually
exclusive destination categories using successive hypergeometric
partitions. For each destination's final age cohort, rank stayers first,
then incoming cohorts in sorted source order. This is a deterministic
canonical order of anonymous slots, not a chronological or social rank.

Reverse a final rank through migration, then mortality, then the previous
annual cohort to reach the origin identity; repeat to recover the entire
sequence of moves. Forward tracing uses the same partitions: the rank of
marked/unmarked slots before a source rank determines the destination
rank or the death rank. The two directions exactly agree. No retroactive
change to population, no new random draw based on query order, no double
count of the same anonymous person. There is still no mapping to actual
named engine actors or family units.

The existing age-cohort allocator is sealed (stdlib or optional pinned
NumPy PCG64 version); the exact identity depends on the selected allocator,
not the macro outcome. A reusable `CohortHistoryView` replays the count
ledger once for many queries at the same completed period. It is a local
read-only view, not a persistent state cache. Do not mutate the supplied
ledger while the view is in use. A follow query never advances beyond
the committed historical endpoint.

Migration can be enabled on an independently forked old demographic
checkpoint. It has its own activation period; pre-activation cohort
and identity history remains unchanged.

## Commands

```sh
# Open baseline
python run.py advance --start year0 --out /tmp/migration-open --demographic-cohorts --cohort-migration --cohort-allocation numpy-pcg64-hypergeom-v1 --opaque-dynamics --observe-count 25 --phase off --annual-review off --sf-off --checkpoint-each-year --years 5

# Explicit temporary closure; exact same starting state/settings
printf '%s\n' '[{"regions":["リュセ","オルシア"],"start_year":2,"end_year":3}]' > /tmp/closure.json
python run.py advance --start year0 --out /tmp/migration-closed --demographic-cohorts --cohort-migration --cohort-allocation numpy-pcg64-hypergeom-v1 --migration-closures /tmp/closure.json --opaque-dynamics --observe-count 25 --phase off --annual-review off --sf-off --checkpoint-each-year --years 5

# List age-specific directional flows and blocked opportunities
python run.py cohort-migration --run /tmp/migration-open --period 20

# One migrant in a particular route and age cohort
python run.py cohort-migration --run /tmp/migration-open --period 20 --origin 東方その他 --destination リュセ --age 30 --rank 0

# Reverse and forward identity queries
python run.py cohort-detail --run /tmp/migration-open --region リュセ --period 20 --age 30 --rank 125800 --journey
python run.py cohort-detail --run /tmp/migration-open --region 東方その他 --period 0 --age 25 --rank 53 --follow-to 20

# Existing cohort checkpoint upgrade, not a rewrite
python run.py advance --run /tmp/demographic-base --out /tmp/migration-late --cohort-migration --years 1 --phase off

python -m unittest test_cohort_migration -v
python tools/cohort_migration_experiment.py --out /tmp/migration-validation.json --sizing --save /tmp/migration-open /tmp/migration-closed --late /tmp/demographic-base /tmp/migration-late
```

Use fresh directories. NumPy is optional; omit the allocation flag for
the stdlib allocator. A demographic checkpoint must already have
`--demographic-cohorts` enabled, or it can be enabled in the same command.
For the alternative size proxy add `--migration-sizing initial-destination-size`
on activation. `--migration-rate-bps 0` has no effect on previous census
or identity outcomes. Existing worlds without the new flag retain their
population model.

## Results and negative evidence

Machine-readable results: [cohort_migration_validation.json](cohort_migration_validation.json).
Interpretation of the journal: [cohort_migration_event_schema.jsonl](cohort_migration_event_schema.jsonl).
The compact report stores annual rows as arrays with `row_columns` and
`region_columns` at the root; the reproduction script's ordinary output
has named row fields. Values are identical.

### Resolution and real-engine tests

Five-year real-engine runs from engine.init(42,n), SF/LLM off:
100, 200 and 400 simulated actors produce identical complete migration
and age-cohort ledgers, 209,444,712 world population, and 1,375,927
movements in year five. 200 actors with 0 versus 25 observers also
produces identical named actor/money/tie/object digests.
No assertion that the named actor histories agree across actor counts.

Two actual supplied year-zero checkpoint runs (1,000 actor configuration,
opaque dynamics on, external emergence/annual review/SF off, 25 observers)
completed five years each. Both begin with 200 million people.

| End year | Open: migrations | Closed: migrations | Blocked | Open: リュセ population | Closed: リュセ population |
|---:|---:|---:|---:|---:|---:|
| 1 | 1,320,308 | 1,320,308 | 0 | 4,937,297 | 4,937,297 |
| 2 | 1,334,799 | 1,223,048 | 111,751 | 5,697,599 | 5,602,598 |
| 3 | 1,349,632 | 1,235,308 | 114,237 | 6,479,524 | 6,287,541 |
| 4 | 1,360,649 | 1,360,612 | 0 | 7,279,735 | 7,084,393 |
| 5 | 1,374,894 | 1,374,822 | 0 | 8,095,965 | 7,897,776 |

In year 2 all 16 unaffected directed routes have identical **age-specific**
counts across both runs; world population also remains equal. Later
demographic differences arise from different regional composition.
The closure lasts years 2–3 only; 225,988 potential moves are blocked.
The open and closed year-five populations are 209,448,881 and 209,449,884.
Both runs recorded zero named migrations, while the independently defined
aggregate migration model recorded millions. This explicitly illustrates
the unresolved gap between aggregate and named simulations. They each
produced 68 opaque lineage records; that count alone does not demonstrate
identical dynamics. Elapsed runtime 82.79 and 84.31 seconds respectively,
with concurrent execution; not a performance A/B test.

In the open branch one 30-year-old final rank 125800 in リュセ traces to
initial age 25/rank 53 in 東方その他, moving in year 5. Following the
initial identity forward yields exactly the same destination rank and move.
This is a conditional anonymous identity, not an observed named biography.

A prior year-five demographic checkpoint was forked with migration enabled,
then advanced one year. All historical age arrays and 28 prior identity
checks match the original; the entire new migration/demographic ledger
matches an independent computation from year five. Year-six population
211,651,036; 1,390,273 movements.

### 100-year aggregate experiments and model sensitivity

Three seeds each for ordinary open mobility and a closure in years 2–50;
also a seed-42 no-migration control and the size-friction sensitivity
case. These are demographic-only experiments; no actual 100-year social
or economic simulation.

| Seed 42 model | World population Y100 | リュセ Y5 | リュセ Y100 |
|---|---:|---:|---:|
| No mobility | 970,814,978 | 4,379,412 | 16,352,098 |
| Open mobility | 934,809,138 | 8,095,674 | 215,576,432 |
| Corridor closure Y2–50 | 935,929,021 | 7,707,155 | 209,544,197 |
| Initial destination-size proxy | 968,592,767 | 4,733,307 | 23,881,907 |

The no-friction mobility kernel accumulates population in the hub リュセ
(4.2 million initially). The size proxy changes the resulting population
by almost an order of magnitude. This is **negative evidence against
using the uncalibrated mobility kernel as a credible long-term migration
model**. Neither result establishes which is realistic. In particular,
the size proxy is a sensitivity experiment, not the definitive fix:
housing/food/infrastructure and labor-market capacity, family movement,
migration intentions, return mobility and heterogeneous geography need
explicit model state. World totals differ because migrants subsequently
face different regional birth/death parameters.

The three open seeds end near 934.8 million, the three closure seeds
near 935.9 million. Under the long closure they block ~8.95 million
potential migration events (not unique persons). Model specification has
far more effect on outcomes than the small conditional seed variation.

Performance on this host: open 100-year aggregate ledger ~1.57 MB of
uncompressed JSON; forward 4.14–4.40 s across seeds, versus 2.15 s and
~0.517 MB for the no-mobility control. Optional NumPy and standard-library
anonymous allocation have identical aggregate ledger digest; a query of
a 50-year-old final resident takes 1.585 vs 0.181 s (different canonical
identity samples). Twelve NumPy queries take 1.994 s with separate
replays or 0.073 + 0.874 = 0.947 s with one reusable view (same exact
answers). Single-run timings with concurrent work; no whole-engine
speedup claim.

Regression: 303 tests, 300 passed, 3 skipped, zero failures. New tests
cover an exact four-person multinomial distribution, full enumeration of
a small multi-region identity space (survivors/deaths/movers disjoint
and exhaustive), forward/backward tracking, query-order invariance,
closure coupling, activation, fixed lifespan, standard engine and
destination-size sensitivity.

## Next integration gate

Transport availability and population redistribution now have a
conserved, resolution-independent representation. To avoid creating a
huge but fictitious urban concentration, first implement canonical
regional production, stock, consumption, unmet demand and transport
capacity. Use those stocks and announced physical constraints, not
named-agent sample counts, as migration inputs. Only then connect
families, actual named identities, politics and opaque phenomena to
the same material ledger; evaluate projected kernels and compare
different actor-count histories again.
