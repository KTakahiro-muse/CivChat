# Potential migrants are fixed before closures and settlement quotas

対応 PR: #43
Problem: the identity partition of a source cohort was built from the
*accepted* counts. Changing a quota or closing a corridor therefore changed
which anonymous individuals moved to unrelated destinations, so individual
histories could not be compared across branches. Refusal records
(`blocked`, `capacity_blocked`) could also be deleted and still pass audit.

Decision:
- `cohort_migration.draw` yields the potential flows (all corridors open, no
  quota). It is deterministic in (seed, opening cohorts, period).
- The identity partition (`_chain`) uses potential counts per destination
  (accepted + closed + quota-refused). Constraints only choose a subset: the
  first `kept` marked members of each (source, age, destination) group move;
  the rest stay. Other destinations' members are unaffected.
- `audit_flow` recomputes `draw` and requires `blocked` and
  `edges + capacity_blocked` to match it, then re-applies the quota rule.
  Audit now runs for every migration flow, not only with the material ledger.

Compatibility: no flow-record format change. Without closures or quotas
(kept == potential) the mapping is bit-identical to before. With them, counts
are unchanged but the identities of movers and stayers differ from earlier runs.

Out of scope: the settlement-quota formula, industry linkage, politics.
