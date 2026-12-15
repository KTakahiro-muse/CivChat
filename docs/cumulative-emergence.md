# Cumulative emergence (version 1)

New year0 v6 runs default to cumulative emergence. Existing checkpoints are
not migrated implicitly; use `--legacy-emergence` to replay the previous v6
opportunity/gate policy. `--phase off` disables external invention requests,
not ordinary endogenous dynamics or the imported catalog. Annual reviews
remain a separate required gate. The bundled default catalog contains five manually generalized rules from the
20-year experimental run at period 80. Use an explicit catalog to replace it
(including an empty catalog for controls).

## Run and batch interpretation

```sh
python run.py advance --start year0 --out trial --years 5 --phase on
python tools/emergence_batch/dump_requests.py trial > requests.jsonl
python run.py batch-answer --run trial --file answers.json
python run.py status --run trial
```

Every active actor has an independent seasonal opportunity, with a nonzero
baseline and modifiers from observed rewards, dissatisfaction, arrears and
research evidence. Genius is a multiplier, not a prerequisite or quota.
A pre-semantic phenomenon begins from locally observed evidence; small and
extinct ideas still reach the annual gate. A user can explicitly escalate
an unsupported effect, or select immediate timing for comparison.

Answer files map **all** current gate IDs to one of:

- `{"answer":{"name":"...","idea":"...","circumstances":"..."},"rule":{...}}`
  (schema 1 or 2 validated and installed)
- `{"answer":{"name":"...","idea":"...","circumstances":"..."},"record_only":"reason"}`
  (retain an idea even if inconsequential or not executable)
- `{"defer":"reason"}` (no semantic answer)

The batch validates frozen origins and all answers before publishing a single
checkpoint. If processing fails before LATEST changes, new rule files are
removed. The world must be reloaded after a failed attempt.

## Generalization

The annual packet lists observed innovation attempts, successes and outcomes.
A reviewer supplies a generalized schema-2 mechanism, explicitly choosing
actor predicates, probability, costs and observable outcome. An observed
failure can be generalized too: the rule encodes a process, not its result.

```sh
python run.py generalize --run trial --innovation 1:N0123 --id household_practice --file reviewed_rule.json --out catalog.json
python run.py advance --start year0 --out next_generation --years 5 --phase off --mechanisms catalog.json
```

Catalog entries carry source innovation ID, original rule hash and observed
attempt/success counts. There is no copied membership, actor ID, state or
historical outcome. The new world's actors are evaluated independently using
the existing causal primitives and local eligible peers. State/dependencies,
institution-instance motions and research-graph definitions are not supported
as portable rules. No automatic semantic review or generalization is claimed.

The default catalog preserves the effects, costs and outcome checks from five
observed source rules (rest request norm, rest preference, nonmonetary teaching,
small bridge loan, verification norm). Its local eligibility predicates and
reduced per-actor probabilities are new design choices, not fitted parameters.
The source SHA-256 hashes were checked against the saved rule files.

## History and branches

Real sale, default, bereavement and successful mining upgrade events can seed
a process; amplitude has a heavy-tailed mixture, and subsequent growth requires
actual contacts and reinforcement. These probabilities and vectors are model
assumptions, not empirically calibrated. Adult descendants may learn actual
parental beliefs and criteria with attenuated confidence. Personal choices
record scores, needs, values, budget and success; no synthetic narrative is
inserted. `run.py life` exposes relevant recorded events.

Forks try filesystem reflink (copy-on-write), falling back to independent file
copies. This is not cross-world in-memory deduplication. Frozen origins are
compressed/decompressed without a separate full compressed byte buffer;
batch validation caches one origin world at a time.
