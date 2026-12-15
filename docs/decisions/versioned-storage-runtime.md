# Separate archive compatibility from current runtime performance

Status: first migration step (resident gates and verified projection reuse).
The following versioned storage design is a proposal, not an implemented
checkpoint v2 format.

## Compatibility contract

- Current readers must continue to support historical raw JSON, gzip and v1
  content-addressed archives, including old origin IDs and event payloads.
- Current writers need not produce historical formats for old executables.
  Historical reproduction can run at the recorded Git revision.
- A format version is independent of the civilization model version.
  Migration must not change RNG trajectories, event identities/order, names,
  emotions, causal links or innovation decisions.
- Never transparently rewrite the original save. Conversion operates on an
  independent branch; successful publication follows verification.
- Unknown format versions fail closed, rather than guessing a decoder.

## First step in this PR

The existing origin identity is SHA-256 of the ordered logical JSON. It is
unchanged. Reusing a fully verified projection within one gate avoids
decompression and raw SHA computation, but verifies every compressed blob's
bytes again. A resident session avoids multiple world reads across candidate
selection, compilation and annual review. Each gate still commits normally.
Single-writer ownership is required, and the world is reloaded before the next
advance. Existing CLI commands remain available for older workflows.

The initial measured result is recorded in
[gate_session_benchmark.json](../gate_session_benchmark.json). It is from the
relational-emergence experimental branch (not the exact main model), one pass
per mode; the frozen state and event segment comparisons were exact.

## Proposed second step: immutable field/block archive v2

- Write a versioned, typed manifest with explicit field order, byte lengths,
  per-block digest, and a domain-separated Merkle root. New identity
  computation is independent of the v1 JSON hash.
- Authenticate the root from the committed checkpoint; a manifest cannot
  authenticate itself. Old origin IDs continue resolving to v1 archives.
- Use append-oriented blocks for old emotion rows and archived requests.
  Renames, corrections and changes to existing rows must invalidate affected
  blocks. Preserve logical order and numeric values; don't drop record-only
  innovations or dormant phenomena.
- Provide a full audit that reads and verifies all reachable data, as well as
  a separately documented authenticated projection that reads only needed
  blocks. Partial verification must not be described as a full corruption
  scan.
- Do not retain multiple decoded world graphs solely to provide compatibility.
  At conversion, validate the entire source, preserve legacy provenance IDs,
  and write the new representation atomically with recovery checks.

## Acceptance criteria for future format changes

Freeze a checkpoint and all external inputs; compare decoded logical world,
physics, ordered events, selection and RNG state at every committed gate.
Test v1/v2 independent forks, legacy origin lookup, deliberately altered and
missing objects, interrupted conversion, and append plus correction workloads.
Measure end-to-end runtime, capture/load/verify stages, peak RSS and archive
size for repeated long-history runs. No speed target can justify history
loss or semantic drift. Separate format/engine releases from changes to the
civilization model.
