# Bounded historical refinement (experimental)

## Status and design boundary

This PR tests the proposed progressive-resolution model, rather than replacing
the forward CivChat engine. There are three separate responsibilities:

1. The forward world commits material outcomes and the sufficient state for
   subsequent transitions. Existing opaque phenomena and causal opportunities
   remain authoritative. Observer requests must never update that state.
2. A **closed** historical block defines a joint distribution over a finite set
   of latent variables and known constraints, and commits its model, seed,
   algorithm and budget. A partial view is a projection of its canonical joint
   sample, not a new independently sampled explanation.
3. A hypothesis conditional on additional evidence has its own realization ID.
   Contradictions are reported; it does not overwrite the original realization
   or the forward simulation. Marginals are uncertainty, not separate facts.

This is classical conditional probability, not quantum collapse or a
diffusion model. A plausible reconstruction is not an assertion of the
historical truth. An LLM could later propose candidate domains and factors,
but would not be permitted to fill gaps by changing a sealed distribution.
New domains/evidence/model versions require a different hypothesis. No LLM
or execution of inferred actions is included in this PR.

## Finite block API and command

Example: an observed total of one, distributed between two possible sources.
Create a local JSON file (all domain labels are strings):

```json
{
  "variables": {"a":["0","1"],"b":["0","1"]},
  "factors":[
    {"kind":"linear","terms":{"a":{"0":0,"1":1},"b":{"0":0,"1":1}},"target":1}
  ]
}
```

```sh
python run.py refinement --spec /tmp/block.json --seed 42 --var a > /tmp/block-result.json
python run.py refinement --manifest /tmp/block-result.json --var b
python run.py refinement --manifest /tmp/block-result.json --evidence '{"a":"1"}'
```

The first two views are consistent with the same canonical sample. The third
is a distinct conditional hypothesis. A table factor has the form
`{"kind":"table","vars":["a","b"],"rows":[{"values":["0","1"],"weight":1}]}`;
omitted rows have zero weight, multiple factors multiply their weights.
This factor is an example with only one allowed combination. Unconstrained
assignments have unit weight. Weights represent relative likelihoods, not
a moral or social desirability score.

The manifest seals the normalized specification, strategy, seed, digest,
budget and version with a SHA-256 checksum (integrity, not authentication).
A restored manifest reproduces the draw under the same runtime/implementation.
The sampling and inference API is separate from world saves and RNG.
The command does not execute or install rules or update the engine world.

- `enumerate` performs exact integer-weight enumeration per connected
  component, including integer conservation constraints.
- `tree` uses exact sum-product for unary/pairwise table forests. Cycles,
  larger factors and linear factors are rejected in this mode; there is
  no automatic approximation or strategy switch. The two strategies agree
  on distributions where both apply; their particular draws need not agree.
- Domain order and factor order are normalized. An independent component
  cannot change the draw of an existing component. A coupled new variable
  can change the distribution and must be a new model.
- `proposed_states` and `logical_states` are summed over components; the
  latter counts their Cartesian products individually, not the product of
  those counts. `accepted_states` is the sum of per-component support sizes.
  The tree work units count node and edge cells, not enumerated assignments.
  All counts are exact integers; marginal weights and denominators are
  integers. Contradictory evidence has probability zero and no sample.
- Limits apply to variables, domains, table rows, candidate assignments/
  cells and estimated factor checks, before evaluating the block. These
  are guards against combinatorial growth, not measured time or memory
  guarantees. Exact arithmetic with large weights can still be expensive.
  No graph-wide refinement over a whole civilization is allowed by default.

## Coarse transitions and delayed identity

`cohort_transition.py` implements a separate two-state exchangeable cohort
experiment. Transitions depend on each individual's previous state and
the previous group counts. Conditional on these, updates are independent.
Therefore group-level transition counts are binomial; which individuals
changed can be consistently sampled by hypergeometric allocation conditioned
on the committed counts. Backwards rank mapping retrieves an individual
history without enumerating a population. The macro ledger is authoritative.

This gives an exact *mathematical* transition kernel on the group counts
(note that actual random sampling uses floating-point probability inputs).
Total population counts are sufficient only for the homogeneous model.
Social network, individual age, wealth, institution membership and rare
events may invalidate exchangeability if they affect transitions. Any
future engine integration must establish a sufficient state or measure
approximation error, rather than assume it from matching averages.

The portable sampler uses the existing geometric implementation; the fast
optional sampler uses Python 3.12+ binomialvariate. The standard library
identity allocator and optional NumPy PCG64 hypergeometric allocator are
different committed identity laws/implementations; choosing one does not
change the macro RNG stream but can change realized individual identities.
The NumPy version is recorded and checked; nothing adds NumPy as a required
dependency. Macro and detailed reproducibility require matching runtime
and algorithm versions. This module's ledger is not a CivChat save format.

## Experiments (one run, timings machine-dependent)

The complete machine-readable results are in
[refinement_validation.json](refinement_validation.json). Reproduce:

```sh
python -m unittest test_historical_refinement test_cohort_transition -v
python run.py advance --start year0 --out /tmp/civ-refinement --opaque-dynamics --phase off --annual-review off --sf-off --years 1
python tools/refinement_experiment.py --run /tmp/civ-refinement --out /tmp/refinement-validation.json
```

Use a new output directory. The journal experiment reads committed SQLite
events; it does not delete or modify the source. Without --run, the
synthetic experiments and controlled current-engine counterexample still run.
The benchmark below used Python 3.12.16 and optional NumPy 2.3.5.

| Experiment | Result |
|---|---|
| Exhaustive 6-person microscopic state space | All 64 states agree with exact grouped transition distributions. |
| Homogeneous mixing vs group-dependent mixing | Total counts are sufficient in the former; same total 3 with groups (3,0) vs (1,2) in the latter yields next-total distribution TV distance 0.1068746968. |
| 10,000 people, 400 quarters | Cohort 0.026 s; explicit dense simulation 0.218 s, 4M person steps; independently sampled trajectories. Ledger 42,602 bytes. |
| 1 million people, 400 quarters | Cohort 0.027 s; ledger 49,014 bytes. One individual final rank history: stdlib 15.636 s, optional NumPy 0.190 s. Macro trajectory identical across allocation modes. |
| Connected binary equality chain, 16 variables | Enumeration 5.825 s vs forest inference 0.005 s. Both give 2 allowed states; construction instrumented with tracemalloc. |
| 18-variable enumeration | Preflight rejects 262,144 proposals above 200,000 budget. |
| 100-variable binary equality chain | Forest inference 0.033 s, support 2, 596 node/edge cells; logical space 2^100. |
| Actual CivChat accounting records, masked payees | 60 five-wage windows, all 60 uniquely recoverable with supplied candidate list and account totals. |
| Actual CivChat equal-value material payments, masked payers | 16 five-payment windows, each 120 compatible permutations. True joint probability 1/120, 0/16 exact draws, 17.5% individual accuracy; conditioning on one correct assignment gives 1/24. |

The graph measurements are for this simple equality-chain family, not
arbitrary historical causal graphs. The 100-year results are the binary
cohort model, **not** 100 years of full CivChat. The journal experiment uses
a fresh year-1 run with opaque dynamics and no external emergence or annual
review; the supplied candidate lists and account totals come from
unmasked truth. This tests internal consistency and identifiability of
masked accounting data, not recovery in a genuinely unknown civilization.
The source journal digest in the report identifies the scanned data.

A separate controlled test of CivChat's current `track_population` shows
why the larger architectural change cannot yet be declared successful.
From the same opening regional population 4,200,000 and one sampled adult
death, configurations of 44 and 100 actors have 21 living regional adult
agents and close at 4,000,000; 200 actors has 23 and closes at 4,017,391.
This is a counterexample to general tracked-agent-count invariance of
the current rule, not a comparison of organically evolved civilizations.

## Integration gates

- Use only closed blocks for historical inference; no retroactive forward
  effects. Verify round trips, permutation of requests, contradiction
  handling, conservation, and observational independence.
- Before changing CivChat's population resolution, separate canonical
  material outcomes and their RNG from the tracked representation.
  Test exact projected kernels for tractable cases, then report errors and
  distributions for demographic, network and economic statistics.
- Preserve effects of opaque phenomena without requiring a name. Admit
  unknown causes with a versioned model and explicit probability mass;
  do not use the fact that an explanation can be written as evidence.
- Use tractable factor structures or explicit budgets, not unconstrained
  recursive retrocausation. Unresolved blocks remain unresolved.
- Measure full-engine time, memory, save growth and query latency on
  fixed populations, seeds and long branches before enabling by default.
  The initial observer does not get to choose a different future.
