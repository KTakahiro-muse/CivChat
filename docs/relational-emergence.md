# Relational emergence (experimental, stacked after PR #25)

A recurring relationship is not automatically an independent phenomenon. This
experiment makes the persistent relationship a candidate for a new entity with
its own participants, strength, attention, diffusion and eventual demise.

```sh
python run.py advance --run RESOLVED_SAVE --out trial_relations --years 1 --phase off --relational-emergence
python run.py phenomena --run trial_relations --relations-only --limit 50
```

The new flag requires an independent branch and enables structural evolution
(PR #25). It does not enable the optional affective-culture flag from PR #24,
but both can be used together. It does not require semantic LLM calls.
Existing checkpoints and replays are unchanged unless the flag is enabled.
Tracking starts at activation; old `related` lists do not establish persistence.

## Observations and promotion

- Measure only existing pair interactions evaluated by the local contact
  mechanism, with at least two contact contributions in a season. Keep the
  first real contact's two witnesses rather than inventing an audience.
- A direction (reinforcement, competition, or near-zero coexistence) must
  persist for at least three consecutive seasons. Direction changes or gaps
  reset the streak. A single season with many events cannot satisfy the rule.
  Contacts are the existing capped strength contributions, not raw counts.
- Both parents must still be active, and the two current witnesses must still
  be their shared, living members. Strength comes from the parents; negative
  interactions also have a bounded friction component. This represents
  attention to conflict, not a new ideology or moral endorsement.
- A positive compound already formed from that pair is reused (not cloned).
  Other newly materialized relationships use the normal phenomenon machinery.
  Parent-to-parent effects are unchanged; there is no extra direct
  parent reinforcement from the relational entity. The entity itself can
  spread through actual contact, including after its parents become extinct.
  A live relationship blocks redundant compound creation for the same pair.
- Subsequent diffusion to a new person may name the phenomenon using their
  existing regional naming rules (once per entity). Names are not treated as
  an external model's narrative explanation. Observer-facing query results
  expose the bounded origin evidence; local semantic contexts expose only
  the direction, formation period, level and name.
- Recombination with other independent material uses the same mechanism.
  A parent and its own descendant alone do not form a new novelty. Ancestry
  depth is limited to four, distinct base sources to eight, and ancestor
  traversal to 64 visits. These bounds are engineering experimental values.
- The unresolved relation registry prunes gaps after two seasons and retains
  at most 2,048 candidates after each season. When already materialized,
  a live pair bypasses candidate tracking and compound regeneration; only
  its latest parent contact is updated. No global all-pairs scan is performed.
  The historical mapping and formed phenomena remain persisted.

## Observability

`phenomenon_relation_formed` stores both parents, kind, observed streak,
capped contact contributions, real witnesses, three recent season evidence
records, level, and predecessor (if any). `phenomenon_relation_named` records
the person and region of naming. `phenomena.history[].relations` records
unresolved candidates, promotion and reuse counts, direction counts and
active higher-level phenomena. Ordinary spread, dormancy, extinction and
institutionalization events apply to these entities.

## Limits

Sustained directional interaction is a candidate heuristic, not proof of
strict statistical stationarity or self-sustaining causal autonomy. Promotion
does not guarantee continued existence. The current entity resolves competition
through a bounded friction vector, not a synthesized new moral system.
Existing contact and phenotype stepping are retained to avoid silently
changing the underlying dynamics; this is not a measured coarse-grained
speedup. Candidate tracking is bounded, but the number of formed historical
entities and the cost of future active memberships can still grow. Long
multi-seed tests are needed before tuning the three-season threshold.
