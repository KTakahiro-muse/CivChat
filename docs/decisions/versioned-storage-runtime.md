# Separate archive compatibility from current runtime performance

対応 PR: #27（起点 v2 アーカイブは #28）
Status: resident gates and opt-in v2 origin-field archives implemented.
Ordinary checkpoints remain v1. Append-oriented incremental history serialization
and conversion of historical archives remain future work.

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

## Second step: immutable field/block origin archive v2

Implemented for new origins only: a domain-separated root authenticates ordered
JSON field names, lengths, ordered raw chunk digests and the frozen request ID
list. Each field has separate content-defined chunk boundaries. No existing
origin ID is rewritten. Partial gate reads authenticate the manifest and decode
only period and requests; unrelated blob corruption is detected by the full
origin audit, not by the partial gate. Existing raw/gzip/v1 origins remain
fully verified using the previous contract.

Forks inherit their source write policy, and portable exports include it.
Selecting v1 on a subsequent fork changes only future origin writes.
The root ID differs intentionally from v1 (a provenance ID, not a changed
world state); exact logical JSON is preserved.

Still proposed:

- Use append-oriented blocks for old emotion rows and archived requests.
  Renames, corrections and changes to existing rows must invalidate affected
  blocks. Preserve logical order and numeric values; don't drop record-only
  innovations or dormant phenomena.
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
