# Prehistory warm-up (`run.py advance --start year0 --warmup N`)

対応 PR: #11
Decision: optional flag, default off (legacy behavior unchanged). It runs N engine years (emergence off) on a throwaway copy of year 0 and carries only institutions and ordinary norms into the real year-0 world. Narrate those years as -4N..0.

- Carried: active institutions (members kept only if alive at the site in the real world; account reset to 0, history/contributions cleared, `formed=0`), `ordinary_norms` registry, `ordinary_coordination.sequence`, and norm beliefs held by persons (via `civil_life.ensure` for the same keyed init).
- Not carried: money, ages, families, main characters, events, RNG stream, phenomena. `w['warmup']` records counts.
- Why not just keep the warmed world (plan A): measured on seeds 40001-3, personal state advances too (median cash ~90 -> ~230 sol at real year 1), against "no personal history".
- Measured limit (tools/warmup_exp/graft_ab.py, 3 seeds, 5 real years): the year-1 founding burst is NOT removed (69-73 vs 71-79 founded without warm-up). Carried groups add on top (~100-107 active at year 1 vs ~75). The burst comes from the reset personal state (cash, signals), not from missing institutions. Median cash and adults match the no-warm-up run within seed noise.
- Cost: 4 years ~ 26 s in the cloud.
- Open: whether the carried institutions are wanted as-is given the burst; consider limiting new foundings in year 1 separately.
