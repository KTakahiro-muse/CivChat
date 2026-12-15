# New-world run defaults

Decision (owner chose option B; Q2 and Q3 as recommended):

- A new world (`advance --start year0 --out X`) enables by default: stable event identity, artifact dependencies, warmup 10 years, and a checkpoint every year.
- `--warmup` defaults to 10 unless `--mortality-law` is given (the two are exclusive) or an explicit `--warmup` is passed.
- `--legacy-run` restores the previous behaviour in one flag. `--legacy-v58/v59` and `--upgrade-v59/v60` also skip the defaults.
- Existing saves are unaffected: the settings are stored as world markers (`event_identity_version`, `artifact_dependency_version`, `warmup`) exactly like `init_v2`/`pop_tracked`; defaults apply only when forking from year0.
- Not defaulted: `--phase off`, `--annual-review off` (external-ideation runs stay possible), and the demographic/political chains (decide after measurement).
