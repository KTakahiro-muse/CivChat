# Opt-in inventory implementation (2026-12-16)

The opt-in inventory classified every CLI entry point. This change implements
its verdicts in three groups.

## Dropped

- `--origin-format v2` (#28): new v2 origins are no longer created; the CLI
  flag is gone and new origins are always format v1. Existing v2 saves remain
  fully readable and verifiable (read paths, manifests and origin keys are
  unchanged).
- Legacy behaviour env switches `CIVCHAT_LEGACY_REPLENISH`, `CIVCHAT_LEGACY_POP`,
  `CIVCHAT_LEGACY_FOOD`, `CIVCHAT_LEGACY_MINOR_DEATH`, `CIVCHAT_LEGACY_INIT`,
  `CIVCHAT_LEGACY_NAMES`, `CIVCHAT_NAMING_LEGACY`, `CIVCHAT_MARRIAGE_LEGACY`,
  `CIVCHAT_BEREAVEMENT_LEGACY`, `CIVCHAT_GOAL_INERTIA_LEGACY`: the old-behaviour
  branches they selected are removed; only the current behaviour remains.
  World markers written into existing saves are untouched, so old saves still
  load. The A/B tools under `tools/*_exp/` that relied on the removed legacy
  modes now stop with an explanatory message.
- `CIVCHAT_NORM_COMPOSITE_CAP` (#18): the composite-norm member cap is fixed
  (512 for structural origins, otherwise 0).

## Promoted to default

- `--interaction-metrics` is enabled by default for a new year0 world (see
  docs/decisions/new-world-run-defaults.md). It only records counts.

## Isolated behind `--experimental`

The following entry points require the new `--experimental` flag; without it
the command stops with an explanation before touching any save. With
`--experimental`, behaviour is exactly as before. The underlying modules are
unchanged and remain importable.

- advance flags: `--demographic-cohorts` (#39), `--cohort-migration` (#40),
  `--conditional-history` (#35), `--causal-opportunities` (#36),
  `--opaque-dynamics` (#37), `--mortality-law`, `--law-knowledge`,
  `--law-credit-response` (#31), `--prepare-only`, `--affect-contagion`,
  `--ordinary-credit-term`, `--sf-off` (#32).
- subcommands: `refinement` (#38), `seal-experiment`, `verify-experiment` (#32).

Note: `--material-economy` (#42) stays a regular flag, but configuring it on a
new branch needs demographic cohorts, so in practice it is reached together
with `--experimental --demographic-cohorts`; on a save that already has
cohorts enabled it works on its own.
