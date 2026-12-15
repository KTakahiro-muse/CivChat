# Negotiated diplomacy and observation-independent history

Both controls are opt-in, persisted in checkpoints and available for independent forks. Existing political-history v1 checkpoints keep their original transition model unless explicitly upgraded with `--diplomatic-negotiation`.

## Observation is not simulation resolution

There are three distinct quantities:

| Quantity | Meaning |
| --- | --- |
| Simulation actors (`config.actors`) | The actual causal model: production, family, money, cognition and interaction. |
| Observation population (`--observe-count`) | Which persistent actors' detailed events are retained in the observed checkpoint projection. |
| Observation granularity (`--observe-log summary/observed/full`) | How much of the event stream remains in checkpoint memory; SQLite still receives all semantic events. |

The original main/sub roster is kept as a fixed presentation facility. Actual observed actors are separately chosen from persistent IDs by a year-keyed hash, never by a simulation RNG stream. At a fixed date a larger sample contains the smaller one. Zero observations is legal. Selection is refreshed annually, or explicitly at a fork; changing it does not instantiate people, consume time or money, change politics, or create/remove world events. A tracking event is still emitted once per year regardless of observer count. Its observer metadata differs, but its sequence ID remains the same. Actor histories can still be recovered from the full journal even when not retained in memory.

Example: same prepared world, two independent observation projections:

```sh
python run.py advance --start year0 --out prepared --prepare-only --phase off --annual-review off --sf-off --diplomatic-negotiation --stable-event-identity
python run.py advance --run prepared --out narrow --phase off --observe-count 0 --observe-log summary --years 10
python run.py advance --run prepared --out broad --phase off --observe-count 500 --observe-log full --years 10
```

This does not guarantee invariance when the causal model itself is changed. Today changing the actual count of simulated people/organizations alters production, regional cohort weights, interactions, births/deaths and innovation opportunities. It is not a view change and must be treated as a different model-resolution experiment. The next architectural step for cheaper multi-resolution simulation is a persistent authoritative population/stock/institution layer with deterministic conditional disaggregation, stable subject identities, and conservation when agents are expanded or collapsed. In that model coarse and detailed views must describe the same authoritative state; a new causal intervention must be an explicit fork. It is not sufficient to give a different agent count the same seed or to rescale event counts after the fact.

## Diplomatic causality

The optional upgraded diplomacy engine replaces automatic peace-to-dispute transitions with a small bilateral state machine. A food shortage disparity can induce a proposal; the other government replies after a season based on observed exportable food, treasury and trade restrictions. A refused request can lead to a government-imposed trade restriction and dispute. Persistent repeated rejection can lead to abstract war; dispute/war/truce can give rise to settlement offers which the recipient can reject or accept. No LLM or observer directly chooses outcomes.

An accepted food purchase creates a four-season agreement. Delivery is limited by actual current food stock after reserving household food demand, effective route capacity and government cash; a delivered base-price-equivalent unit costs one cent transferred between public accounts. A restriction reduces bilateral trade capacity to 40% of otherwise available capacity and prevents these contractual food deliveries. It expires or can be lifted by agreement. Agreements have explicit partial/non-delivery logs; no virtual stock is created to fulfill a promise. Treaties are executed before ordinary stock shipments, sharing the route capacity. Ordinary food exports also reserve modeled domestic household demand. The underlying aggregate market clearing remains an approximation; commodity-specific trade is represented in the real stock/flow layer, not a complete commodity auction or international financial model. Neither quantities nor diplomatic thresholds are empirically calibrated.

Relevant event kinds:
- `diplomatic_proposal`, `diplomatic_refusal`, `diplomatic_agreement`, `diplomatic_agreement_ended`: proposal identity and actor positions.
- `diplomatic_restriction_imposed`, `diplomatic_restriction_expired`, `diplomatic_restriction_lifted`: operative policy and duration.
- `diplomatic_delivery`: contracted vs delivered material and actual payment.
- `diplomatic_transition`, `diplomatic_summary`: resulting relationship status and actual exchange.
- `regional_real_economy`, `payment`: independent material and monetary accounting evidence.

The model remains abstract: no military units, conquest, death mechanism, sovereign actors for the four aggregate regions, or generalized treaty DSL. Arbitrary world laws and new forms of political authority require separate implementation.

## Verification

Tests compare entire normalized causal state and every emitted journal event (except explicit observation metadata) across observation count and retention modes, including changes mid-run. They also verify negotiation refusal and escalation, settlement, conservation of actual food and cash, finite route capacity and domestic reservation.

A two-year smoke comparison from the same year-zero checkpoint (seed 40001, 1000 configured simulation actors, external creation and annual review off, SF off) compared zero observed actors/summary retention with 500 observed actors/full retention. Both finished with 931 adults and 490 minors. All 199,180 decoded journal events matched after excluding the tracking event's observer list, and entire loaded world state matched after excluding observation configuration, projection, and journal-archive retention metadata. The checkpoints retained 4,753 versus 29,737 in-memory events. This is an exact equality check for that experiment, not an assertion of equivalence across changed simulation-agent counts or external LLM answers.

The new diplomacy trace showed two rejected food requests to each of ネルヴァ and オルシア, followed by a trade restriction and dispute with ネルヴァ in year 2 season 2. The two observation variants generated the same sequence. No food purchase was accepted in that pilot; acceptance and material delivery are covered by controlled tests.
