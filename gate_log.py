"""Gate decision log (Q3): the record half of the gate replay mode.

Gate decisions -- the upper model / human answers at creation,
implementation and annual-review gates -- are non-deterministic inputs:
they cannot be recomputed. This module appends every applied gate
decision, in application order, to a sidecar file in the run directory
(gate_decisions.jsonl, one JSON object per line), so that a later run
can replay the same decision sequence (gate_replay) and hash / ablation
comparisons under gated conditions become possible (design 6.4-4, Q3).

The log lives outside the world state: writing it changes no checkpoint,
consumes no RNG and emits no events. Appends happen only after a gate
decision has been successfully applied and committed; failures keep
their existing residual sidecar instead. append() itself returns False
on failure and never masks the gate operation, but every call site that
applies a decision uses require(): a decision whose record failed is
surfaced as an error, because the committed world can no longer be
replayed from its log. (The 'plan' entry is the one exception: the plan
is also stored verbatim in plan.json, so record_plan stays non-raising.)
A replay that finds its log short or out of context fails loudly at
that gate.

Entry: {seq, period, gate, context, payload}
  gate     'plan' | 'batch_propose' | 'batch_answer' | 'answer'
           | 'implement' | 'review'
  context  the identifiers a replay must match before applying the
           payload (pending request ids, current request, batch, ...)
  payload  the decision exactly as given (candidates / answers / answer
           / rule file bytes / review row / run plan)
"""

import hashlib
import json
from pathlib import Path

NAME = 'gate_decisions.jsonl'
GATES = ('plan', 'batch_propose', 'batch_answer', 'answer', 'implement',
         'review')


def path(root):
    return Path(root) / NAME


def _canonical(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True,
                      separators=(',', ':'))


def digest(obj):
    return hashlib.sha256(_canonical(obj).encode('utf-8')).hexdigest()


def load(root):
    file = path(root)
    if not file.exists():
        return []
    entries = []
    for line in file.read_text(encoding='utf-8').splitlines():
        if line.strip():
            entries.append(json.loads(line))
    return entries


def append(root, gate, period, context, payload):
    """Append one applied decision. Returns True when recorded."""
    if gate not in GATES:
        raise ValueError(f'unknown gate kind: {gate!r}')
    try:
        entries = load(root)
        if gate == 'plan' and entries and entries[-1]['gate'] == 'plan' \
                and entries[-1]['payload'] == payload:
            return True  # same plan re-entered (resume); already recorded
        entry = {'seq': len(entries), 'period': period, 'gate': gate,
                 'context': context, 'payload': payload}
        with path(root).open('a', encoding='utf-8') as f:
            f.write(_canonical(entry) + '\n')
            f.flush()
        return True
    except (OSError, TypeError, ValueError):
        return False


def require(root, gate, period, context, payload):
    """Append one applied decision, raising if it could not be recorded.

    The gate operation itself has already been committed when this is
    called, so the raise cannot roll it back; its purpose is to make a
    missing replay record impossible to miss (review包1 #23). Callers
    must treat the run as non-replayable from this decision onward.
    """
    if not append(root, gate, period, context, payload):
        raise RuntimeError(
            f'gate decision was applied and committed but could not be '
            f'recorded in {NAME} (gate={gate!r}, period={period}); '
            f'the run is not replayable past this decision')
    return True


def record_plan(root, plan):
    return append(root, 'plan', plan.get('start'), {}, plan)


def decisions(root):
    """The decision entries (plan entries excluded), in order."""
    return [entry for entry in load(root) if entry['gate'] != 'plan']


def target_period(root):
    plans = [entry['payload'] for entry in load(root)
             if entry['gate'] == 'plan']
    return plans[-1]['target'] if plans else None


class Cursor:
    """Sequential consumer for replay, with context verification."""

    def __init__(self, entries):
        self.entries = list(entries)
        self.index = 0

    def peek(self):
        if self.index < len(self.entries):
            return self.entries[self.index]
        return None

    def take(self, gate, period, context):
        entry = self.peek()
        if entry is None:
            raise ValueError(
                f'gate log exhausted at {gate} gate (period {period})')
        if entry['gate'] != gate:
            raise ValueError(
                f"gate log mismatch: next entry is {entry['gate']} "
                f"(seq {entry['seq']}) but the run stopped at {gate}")
        if entry['period'] != period:
            raise ValueError(
                f"gate log mismatch: entry seq {entry['seq']} is for "
                f"period {entry['period']}, run is at period {period}")
        for key, expected in context.items():
            if entry['context'].get(key) != expected:
                raise ValueError(
                    f"gate log context mismatch at seq {entry['seq']}: "
                    f'{key} is {entry["context"].get(key)!r}, '
                    f'run presents {expected!r}')
        self.index += 1
        return entry

    def exhausted(self):
        return self.index >= len(self.entries)
