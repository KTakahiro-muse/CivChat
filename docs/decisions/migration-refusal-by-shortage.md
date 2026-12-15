# Migration is refused by realized food shortage, not by a settlement quota

Problem: the quota `max(0, net food / need - population)` collapsed to 0 in 84%
of region-years over 50 years (seeds 42, 43; main 7cbc0b5, 100 actors, open
scenario). Food supply tracks demand by construction, so any population growth
makes the quota negative. Migration then stopped responding to the economy,
which breaks the intended chain population -> food -> migration -> population.

Decision:
- Remove `settlement_capacity` / `constrain`. Each potential migrant is
  refused with probability = destination `food_shortage_bps` of the year just
  ended (continuous, never pinned at a ceiling).
- Refusal is binomial thinning of the already fixed potential counts, keyed per
  (origin, destination, age, period). Flow records: `shortage_bps` and
  `shortage_blocked` replace `settlement_capacity` and `capacity_blocked`.
  Audit recomputes the draw and the thinning.
- Event kind `demographic_migration_capacity_blocked` is renamed
  `demographic_migration_shortage_blocked`.

Behavior change: migration with the material ledger moves far more people.
Same commit and conditions, 50 years, seeds 42/43 (before = PR 43 head 7221a1e):
moved 1.63M -> 51.8M, refused 83.6M -> 32.5M (98% -> 38% of potential),
hub population 4.59M -> 10.10M, world population 292.5M -> 291.0M.

Out of scope: food capacity does not grow with population, so long-run
shortage in every region is expected; that is a separate design decision.
