# Occupation change: industry follows the new occupation, income and skills do not (yet)

- Finding: A-03 of the 2026-12-21 review (occupation change rewrote
  only the occupation name; industry, income and skills stayed as
  they were).

## What was done

- Industry: `lifecourse.occupation_sweep` now recomputes
  `a['industry']` with `sectors.classify` after a change (landed
  earlier, fork PR #69). Industry is derived from the occupation by
  an existing rule, so following the new occupation needs no new
  assumption.

## What was not done, and why

Income (`finances.annual_receipts`) and skills (`skills`, and the
`special` activities) still stay with the person after an
occupation change. This is deliberate, not an oversight: there is
no occupation -> income or occupation -> skill table in the code to
derive new values from.

- `LIB` (legacy_v4.py) maps activities, not occupations, to the
  skill each activity uses.
- `legacy_v4.SPECIAL` maps the initial actor ids, not occupations,
  to special activities.
- The prototype people (`w['prototype_people']`) each carry one
  person's finances and skills. `init_pop.spread` then varies the
  finances per person precisely so that one occupation does not
  mean one income (see background-occupation-mix.md). Copying a
  prototype's receipts or skills onto someone who changes
  occupation would invent a mapping the rest of the code does not
  have, and would undo that spread.

## Options if this is taken up later

1. Keep income and skills as person-level attributes (current
   behaviour). The occupation name and industry change; what the
   person earns and can do changes only through the usual activity
   and market paths.
2. Derive the new income from the people already doing that
   occupation at the same location (for example their median
   receipts), so the value comes from inside the world rather than
   from a designer's table. Needs a choice of statistic, of how
   fast the change takes effect, and of what happens to skills and
   special activities.
3. Add an explicit occupation -> income/skill table as a design
   assumption, recorded in the assumptions ledger like other
   constants. Needs the table itself to be decided.
4. Move income and skills gradually over the following years
   towards one of the targets above, instead of switching at once.

Choosing between these is a design decision about what an
occupation means in this world; it is not derivable from the
existing tables, so it is left open here rather than decided in
passing.
