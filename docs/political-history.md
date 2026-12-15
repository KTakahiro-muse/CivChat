# Experimental political history (opt-in)

The model adds a causal layer, not a historical narrative generator. It works with ordinary simulation even if external creation, annual review and future mining are disabled. The original run remains the control; the feature is off unless explicitly configured on a new branch.

```sh
python run.py advance --start year0 --out politics --phase off --annual-review off --sf-off --political-history --stable-event-identity --years 10 --checkpoint-each-year
python run.py advance --start politics --years 10
```

Use the same seed, checkpoint and experiment flags (minus political history) for a control. With a prehistory run, prepare the shared year-zero checkpoint before forking. Do not compare one seed's long-run events as if they established a universal effect.

## Scope and mechanisms

- **Political history:** the three explicitly represented governments (リュセ, ネルヴァ, オルシア) each retain legitimacy, sustained pressure, decision-rule history and a regime epoch. The four other regional aggregates are not treated as unified states.
- Material evidence is limited to the existing observed adult cohort, arrears/low cash and real food shortfalls. Political participation is a normal civic activity with existing time and cash costs; grievance may make it an available activity even to people without a civic specialty. Opposition requires participation or civic/negotiation institution membership plus dissatisfaction or arrears. Individuals' preferences and a separately keyed random draw influence choice among the other existing decision procedures.
- A durable crisis can yield reform or an unstable replacement of the decision procedure (logged as `political_revolution` when severe, sustained and broadly mobilized). This changes **actual annual regional relief votes**, including conditional public appropriations to the existing relief account. The government account is retained: this does not yet model a change of ruler, constitution, representation, elite formation or seizure of assets.
- **Diplomacy:** every bilateral relation transitions among peace, dispute, war and truce. Material shortages, disparities, domestic legitimacy and actual interregional stock flows feed tension; independent stochastic transitions permit escalation and de-escalation. These are modeling hypotheses, not calibrated historical estimates. No LLM may dictate the outcomes.
- **Transport and war:** relation state and infrastructure determine effective route capacity, days and fare. The original map is unchanged. Trade clearing and actual stock transfers, visits, migration fares, postal availability and prices use the effective network. Postal detours can remain available; paths are cached once per season. Lost throughput affects actual regional supply. Existing public balances fund conflict expenditure and route repairs; money is transferred rather than created/destroyed. Routes solely between unrepresented regions retain their initial infrastructure.
- War is a coarse diplomatic/fiscal/transport condition, **not** territorial conquest, troop movements, combat, deaths or a military strategy model. The next step is independent political actors, coalition formation and negotiated agreements; do not interpret a state label as evidence of these systems.
- Seasonal economic evidence is consumed at the end of the season. Diplomatic changes affect effective transport from the following season; the final checkpoint can therefore contain a new relation and the preceding season's effective routes.

## Analysis and sharing

Share the committed run's `events.sqlite`, matching checkpoint and experiment manifest (see reproducibility instructions), and exported decoded JSONL for interpretation. Important event kinds:

| Event | Interpretation |
| --- | --- |
| political_region_summary | Observed cohort denominator, grievance, shortfall, mobilization, legitimacy and applicable relief rule |
| political_reform / political_revolution | Actual rule change, supporters, alternative votes, regime epoch; not necessarily a change of ruler |
| diplomatic_transition / diplomatic_summary | Bilateral state, tension, realized stock trade and cumulative conflict expenditure |
| political_conflict_expenditure / transport_condition_changed | Actual treasury expenses and service condition |
| political_relief_appropriation / relief_vote | Decision rule and actual fiscal/social outcome |
| regional_trade / regional_real_economy / travel / migration / payment | The consequences visible outside the political subsystem |

The evidence is sufficient to test whether an institutional label has material consequences, not to infer causality solely from a correlation. Validate alternative thresholds on common seeds and compare supply, fiscal and demographic outcomes with the feature disabled. State is bounded by government count, relations, transport links and active participants. No scanning of historical event logs; only current actors, institutions, seasonal market data and flows.
