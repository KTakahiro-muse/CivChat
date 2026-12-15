# Functional cultural dependencies (experimental v1)

Enable using `--functional-culture` on an independent v6 branch with no
unresolved or held creation requests. The feature is off for existing worlds
unless explicitly enabled. It adds no LLM calls, new quota, or global unlock.

A successfully produced schema-2 object carries its producer innovation ID
and the actual object IDs used in its production. A later innovation can
declare reusable prerequisites on an individual rule:

```json
"artifact_inputs": [{"source": "4:N0123", "kind": "teaching_material"}]
```

A prerequisite is accepted only if its source and product category were
visible in the actor's frozen request (`functional_artifacts`, at most 12
distinct source/category pairs). Artifacts known but not owned may inspire an
idea; execution requires a live stock unit owned by the practitioner or a
purchased unit in their inventory. Multiple prerequisites are conjunctive.
The engine resolves actual objects before charging the attempt costs.
A missing prerequisite increments a rule-level blocked counter, not a failed
attempt. A successful or failed attempt with available inputs logs the actual
object IDs (no extra per-actor logs for blocked attempts). Existing trade and
inventory semantics are retained. An innovation may still be purely semantic,
record-only, or independent of previous objects.

Example: an instructional document enables construction of a tool, which
enables a later publication. An unrelated document of the same category does
not satisfy the prerequisite. No dependency connects existing objects
retroactively, and a mere installed rule produces no artifact. The lineage is
a causal execution prerequisite, not a claim of technological improvement.

`innovation_artifact_created` and `innovation_artifact_used` events explain
actual input/output links (including unsuccessful attempts). Original
`create_object` and `causal_outcome` remain unchanged. Object provenance is
also available in the checkpoint. Rule sources are branch-local; portable
mechanisms must not copy historical IDs. Generalizing into new worlds requires
a later, reviewed portable functional mechanism. This v1 does not add new
product types, consumable materials, capability tiers or semantic evaluation
of whether the proposed prerequisite is reasonable.

## Compatibility with artifact-count conditions

The separate `--artifact-dependencies` flag supports the
`artifact:<innovation ID>` count predicate and `produced_by` provenance.
Both flags are opt-in and may be enabled together. In that case new schema-2
products carry both provenance representations, each prerequisite is checked
independently, and functional provenance records the union of actual input IDs
without duplicates. Neither flag retrospectively labels existing objects.
See [experiment reliability](decisions/experiment-reliability.md).

## Performance

The existing dispatch-local contact index now lazily indexes implemented
innovations for dependency predicates. Arbitrary Python hooks still discard
the index. With no dependency predicates there is no indexing work. Artifact
checks search only the practitioner's known-object list and only for rules
that declare prerequisites.

Resident v2 origin verification now authenticates the manifest once, reuses
verified projected field bytes and avoids decompression on reuse only after
rehashing all compressed blobs in that projection. Full verification and
legacy origin behavior are unchanged. No additional decoded world graph is
retained. Archive format and origin IDs are unchanged.

Synthetic local benchmark (not an end-to-end speed estimate), 5,000 installed
innovations, 10,000 reads of the last dependency: scan 1.328 s, indexed 0.00822 s
(index construction excluded). For a v2 origin with 3,000 archived requests,
30 current requests, nine repetitions, median 14.01 ms uncached vs 12.43 ms
cached. Long-run capture/save serialization remains an open optimization:
append-oriented emotion/request blocks and historical conversion require a
separately versioned format and correction/integrity tests.
