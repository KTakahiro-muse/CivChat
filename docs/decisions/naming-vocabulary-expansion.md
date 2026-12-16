# Name diversity is raised by growing the seed vocabulary and lengthening coinage

Decision (takes up the "vocabulary growth" item left undone in naming-as-culture.md):
- `name_library.json`: seed pools grow roughly x1.7-2 per region, written in each region's
  existing phonological style (given 30/24/24/24/24/24/12 -> 48/40/40/40/40/40/24; family
  20/15/15/15/14/14/8 -> 30/24/24/24/24/24/16; pool combinations per region 96-600 -> 384-1440).
  Faith name lists grow by 2 each. Pools stay the seed vocabulary: the Markov coinage model is
  built from them, so a richer pool also widens what `naming_rules.coin` can generate, and the
  per-region styles keep regional phonology distinct (regional difference is strengthened,
  not flattened).
- `naming_rules.coin`: coined names are now 2-4 morae (`r.choice((1,2,2,3))` appends instead of
  `(1,2,2)`), so coinage is no longer capped at 3 morae.
- Unchanged: the per-region culture table and its limits, the emergence ops
  (`adjust_naming`, `set_naming_rule`), uniqueness and generation marks, surname rules, and all
  RNG streams. Existing saves are untouched (names already assigned are never regenerated);
  determinism is preserved because every choice still draws from the same seeded RNGs.
- Test calibration: three statistical checks encoded the old pool sizes and were re-based
  without changing what they verify — the kin-repetition check now uses 2400 births (the fixed
  additive kin bonus is diluted by a larger base pool, so the sample must grow to resolve the
  same 2x effect), the era-drift check uses 6000 coins with a fresh RNG per side, and the
  generation-mark check verifies `naming_rules.unique` directly because pool exhaustion within
  400 births no longer occurs in 東方その他 (the integration run still asserts that all 400
  names come out unique).
- Check: full suite passes; a 3-year emergence-off run before/after shows the diversity shift
  (numbers in the PR description).
