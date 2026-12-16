# Universal motive-driven travel (`run.py advance --universal-travel`)

Decision: optional flag, default off (legacy unchanged: only people with `travel` in `special` can travel). With the flag (`w['universal_travel']=1`, new independent branch), every person gets `travel` as a candidate activity each quarter, and `travel_motive.py` supplies the motives. Residence never changes; migration stays a separate path (`community.year`), still fed by contacts made on visits.

- Probability, for persons without `travel` in `special`: the usual preference/habit/mood/affect terms, with the occupation base .35 replaced by `BASE`=.03, plus `W_CURIOSITY`=.15 x (curiosity need - .4), `W_BELONGING`=.15 x (belonging need - .4), `W_FAR`=.10 x min(1, routes whose end holds a trusted contact / 2). Means (cash, hours, fare) are unchanged: the existing gates.
- Destination: weighted draw over route ends instead of uniform. Weight = 1 + `W_TRUST`(1.0) x min(trusted contacts there, 3)/3 + `W_FAITH`(.5) x same-faith trusted contacts (cap 3)/3 + `W_PRICE`(1.0) x min(1, |cost_index ratio - 1|). Trusted = tie trust >= .4, contact alive.
- Faith is only in the destination weight; there is no faith term in the probability. The price gap is a proxy (regional cost index), not a measured trade opportunity.
- Weights are uncalibrated experiment constants; change them only with a new A/B.
- Measured on main 271e602 (10 years, legacy -> universal):
  - `tools/travel_exp/ab.py`, seeds 40001-3: travel 401/284/409 -> 715/691/718; travelers 15-17 -> 160-183; destinations 1 -> 8; regional_trade 164/192/154 -> 167/202/192; migration 0-1 -> 0-1; population equal.
  - `run.py advance --start year0 --years 10 --phase off --annual-review off` (seed 40001): travel 53 -> 275, travelers 2 -> 134, regional_trade 163 -> 38, migration 2 -> 1, population equal. Repeated with `--ordinary-credit-term 12`: 145 -> 50; with weights about 0.4x (195 trips): 50. So the drop is not noise.
  - Cause seen in the saved state: the exporter market (リュセ) goes from output 47.7M > demand 42.9M to 41.9M < 46.1M, so no market has surplus and trade stops. This path's trade is already near zero balance (legacy trade also flickers 2-6 per year in some years). Not yet explained why travel moves リュセ's output/spending; open for a separate thread.
