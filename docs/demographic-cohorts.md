# Authoritative demographic cohorts (experiment)

This is a narrow follow-up to bounded historical refinement. The existing
regional population estimator multiplies the detailed cohort's net births/
deaths by regional population / living detailed adults. The denominator and
events depend on the simulation actor count. The new opt-in mode instead
commits region-by-single-year-age population flows, without inspecting
the number, age or actions of detailed actors.

## Boundary and model

* The opening census is the existing regional population. Each region receives
  a synthetic age pyramid proportional to survival under the ordinary
  age hazard, discounted by the initial regional net growth rate. Integer
  largest-remainder allocation preserves population exactly. When enabling on
  a later save this is a **new model origin**, not a recovery of prior ages.
* Ordinary annual age-specific mortality uses the game's child/adult hazard
  shape. A fixed regional multiplier is calibrated once to the initial crude
  death rate. Age 150 is a terminal cohort. A fixed effective fertility
  probability is calibrated once to the initial crude birth rate against
  expected surviving ages 17–45 (aged 18–46 at year end). It is a
  population-level rate, not an individual sex/family model.
* Each year, deaths are binomial conditional on opening age counts and
  births are binomial conditional on fertile survivor counts. No separate
  rescaling of named births/deaths. Integer conservation is checked:
  opening - deaths + births = closing. Survivors age one year; births are
  age zero. A fixed lifespan law kills everyone who would reach that age
  in the annual step, including older pre-existing cohorts at activation.
  The ordinary and fixed experiments share the initial age distribution.
* Random streams are keyed by seed, origin, region, annual period, event
  type and age, without journal IDs or observation count. Python 3.12+
  is required for this experiment's stdlib binomial sampler; the exact
  interpreter version is recorded and checked. Ordinary legacy mode
  remains available on 3.10+.
* This experiment **does not feed detailed economic output, food shortfall,
  migration, fertility decisions, medical innovation or conflict back into
  the aggregate rates**. The detailed agents still have their existing
  births, deaths, households and migration. They are NOT identified
  members of the age ledger. Their demographic records describe the
  separate micro-simulation, not aggregate census totals. The census
  changes material population inputs (including population exposure to opaque
  opportunities), but does not guarantee identical GDP, relationships,
  institutions or named biographies across simulation actor counts.
  The rates and assumed age profile are not empirical estimates.

The one-way boundary is intentional: it establishes which part of the
system can be invariant. An invariant aggregate economy/food/migration
ledger is required before closing its feedback loop. It would be misleading
to rescale named hunger, deaths or migrants as a proxy for that ledger.

## Conditional observations and lineage

The ledger stores initial ages, current ages, annual deaths by opening age,
births and the applicable mortality law. Historical age counts are replayed
from these committed rows, without running the world again.

For each opening age cohort, a canonical binary partition assigns the
committed deaths by hypergeometric sampling. Both a death-rank query and a
survivor-rank query use the **same partition**. Reverse survivor rank through
successive annual cohorts to recover an anonymous identity (region, model
origin, birth/initial period, initial age and origin rank). Ranked identities
are consistent across query order, saved/restored ledgers and observations
of other people. They do not assert names, families or causal biographies.
No migration is modeled at this identity layer. Fixed lifespan deaths and
survivors cannot contradict the age counts.

The optional NumPy 2.x allocator calls the existing PCG64 hypergeometric
implementation from the cohort experiment in PR #38. It is not a required
dependency; it must be selected at model creation, is versioned, and
rejects a single age cohort of one billion or more when queried. Its
anonymous assignment can differ from the standard allocator, but the
forward age ledger is identical. Do not switch allocator after creation.

The previous age-blind `conditional-detail` person/death queries are refused
at and after cohort activation, since they would create inconsistent
identities. Opaque opportunities and their material effects continue to
use the authoritative opening population, and annual conditional-history
flows copy actual aggregate births and deaths. Older records remain intact.
See [event interpretation JSONL](demographic_event_schema.jsonl).

## Commands

```sh
python run.py advance --start year0 --out /tmp/demographic-base --demographic-cohorts --opaque-dynamics --phase off --annual-review off --sf-off --checkpoint-each-year --years 5
python run.py advance --start year0 --out /tmp/demographic-fixed --demographic-cohorts --opaque-dynamics --mortality-law fixed:60 --law-knowledge observed --phase off --annual-review off --sf-off --checkpoint-each-year --years 5
python run.py cohort-detail --run /tmp/demographic-fixed --region リュセ --period 20
python run.py cohort-detail --run /tmp/demographic-fixed --region リュセ --period 20 --age 45 --rank 0
python run.py cohort-detail --run /tmp/demographic-fixed --region リュセ --period 20 --age 59 --rank 0 --death
python run.py advance --run /tmp/demographic-base --out /tmp/demographic-continued --phase off --years 1
python -m unittest test_demographic_cohorts -v
python tools/demographic_experiment.py --out /tmp/demographic-validation.json --save /tmp/demographic-base --save /tmp/demographic-fixed
```

Use fresh output directories. To select NumPy, add
`--cohort-allocation numpy-pcg64-hypergeom-v1` on creation. The existing
engine's default representation and canonical initial checkpoint are not
modified. The full CLI demo begins from the supplied year-zero checkpoint;
the reproducible actor-count harness uses fresh `engine.init(42,n)` worlds.

## Results

The detailed numerical output is in
[demographic_validation.json](demographic_validation.json). The actor-count
comparison is a five-year real engine experiment with external emergence
and SF off, varying the finite detailed simulation population; this is
not merely an observer-count test.

| Configured actors | Old population Y5 | Age-cohort population Y5 | Detailed adults Y5 (new) |
|---:|---:|---:|---:|
| 100 | 221,354,993 | 209,484,731 | 93 |
| 200 | 215,040,123 | 209,484,731 | 183 |
| 400 | 225,731,358 | 209,484,731 | 376 |

All age-cohort ledgers (all regions and opening counts, age-specific deaths,
births and all five annual transitions) have exactly the same digest.
The old mode differs by 10,691,235 people at year five. The new detailed
worlds still differ. For the fixed 200-actor experiment, 0 versus 25
observers gives identical aggregate ledgers and identical actor/money/tie/
object digests. This distinguishes observer resolution from the much
harder question of changing the number of **simulated** actors.

Two independent 1,000-configured-actor checkpoint runs (5 years each):
external emergence, annual review, and SF disabled, opaque dynamics enabled.
The ordinary run used 25 observers; fixed:60 used 100. This is a clean
contrast for the isolated macro ledger (which ignores the observer count),
not a controlled comparison of every detail-level social outcome.

| Metric | Ordinary | Fixed:60 |
|---|---:|---:|
| Initial population | 200,000,000 | 200,000,000 |
| End Y1 | 201,760,013 | 177,857,126 |
| Y1 deaths | 5,723,057 | 29,689,339 |
| End Y5 | 209,489,532 | 201,413,379 |
| Age 60+ Y5 | 22,685,696 | 0 |
| Detailed birth events through Y5 | 205 | 200 |
| Detailed death events through Y5 | 73 | 154 |
| Opaque phenomenon lineage records | 67 | 65 |
| Runtime (two runs overlapped) | 85.57 s | 80.67 s |

The first-year fixed-lifespan mortality shock comes from imposing the law on
the same initial age pyramid, not from assuming a historically fixed-lifespan
population. The five-year macro recovery does not imply an economic recovery.

Six **demographic-only** 100-year runs (three seeds per law, no full social
engine): ordinary population ~970.8 million after 100 years; fixed:60 ~4.05
billion. Initial population 200 million. The fixed model removes all infant
and working-age mortality while holding fertility constant, and the cohort
model has no carrying capacity or associated resource feedback. Consequently
the numbers are model stress outcomes, **not defensible predictions of a
civilization**. Small seed variation is expected from hundreds of millions
of independent Bernoulli exposures; model uncertainty is far larger.

The ordinary 100-year ledger is ~517 KB uncompressed JSON. On this host,
forward time is 1.46–2.47 seconds for all seven regions, and a single
50-year-old survivor's identity lookup in the final period is
1.24–1.81 seconds with the stdlib allocator. Optional NumPy (2.3.5) gives
the identical forward region ledger and ~0.035 seconds for the same
rank/age query (not the same realized anonymous identity). One run of
each timing configuration; concurrent work can affect wall clock time.
There is no evidence here of a full-engine throughput improvement;
small five-year engine runs show modest added cost.

## Acceptance and next integration gates

The experiment guards exact demographic conservation, fixed-age mortality,
complete disjoint partition of survivor/death identities, query order,
serialization and continuation, incompatible legacy options and explicit
sampler versioning. It intentionally does not bind the named agents to the
anonymous cohorts. Next:
1. Represent canonical regional/age migration as conserved source-to-target
   flows and extend identity tracing across regions.
2. Make material aggregate resources and demand account balances
   independent of detailed actor count; only then connect deprivation,
   medical technology and conflicts to demographic risk.
3. Introduce a consistent binding between detailed identities and canonical
   cohorts, or explicitly retain them as separate synthetic samples. Avoid
   forcing names into rank slots without preserving conditional laws.
4. Compare multiple resolutions with matched initial aggregate state and
   random streams before claiming entire-history invariance.

Validation additionally forked the complete ordinary year-5 checkpoint and
ran year 6. Its resulting aggregate ledger (population 211,651,036)
matched an independent age-cohort-only projection from the saved year-5
checkpoint exactly. To validate a continuation directly, add
`--continuation SOURCE DESTINATION` to the experiment command.
Full repository regression: 296 tests, 293 passed, 3 skipped (optional
native accelerator / unavailable historical fixtures), 26.675 s.
