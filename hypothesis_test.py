"""Score competing institution lifecycle hypotheses against a recorded history.

Judging through a pre-registered spec (evaluate_spec) binds the
observation window to the spec: a spec carrying an
evaluation_window is judged on that window, which is part of its
hashed content, and the report records where the window came
from. Every report also records coverage: when the history's
recorded events end before the horizon, the window is marked
truncated and the scores provisional, rather than letting the
unobserved remainder count as non-occurrence. On the guarantee
spec_hash does and does not give, see experiment_spec's module
docstring.

The judged population is the population that existed at the
boundary: outcomes for institutions founded after the boundary
are excluded (no predictor can name them, so counting them
would manufacture false negatives), and n_institutions counts
that same population. Event times are read the same way on the
prediction side and the outcome side -- occurred_at when the
event carries one, period otherwise -- so an event cannot be
already known to the predictors and still count as a future
outcome, or the reverse.
"""

import argparse
from collections import defaultdict
from copy import deepcopy
from itertools import combinations
import json

import event_journal
import experiment_spec
import holdout_view


CAVEATS = [
    "Scoring against a single recorded history evaluates explanations or predictions "
    "of that history only and cannot by itself support a general claim.",
    "Institutions within one history are not independent trials. The n_institutions "
    "value counts cases within that history, not experiments.",
]

OUTCOME_KINDS = {
    "institution_dissolved": "dissolved",
    "institution_merged": "merged",
}
ACTIVITY_KINDS = {
    "institution_founded",
    "institution_join",
    "institution_practice",
    "institution_aid",
    "institution_knowledge",
    "institution_license",
    "institution_research_grant",
}


def _event_time(event):
    """The time an event is read at, on both sides of the boundary:
    occurred_at when present, period otherwise -- the same rule
    holdout_view.is_visible applies on the prediction side."""
    return event.get("occurred_at", event["period"])


def _founded_after(events, boundary):
    """Institutions whose earliest founding is after the boundary.
    They did not exist when the predictions were made, so their
    later outcomes are outside the judged population. Institutions
    with no founding event in the record keep the benefit of the
    doubt and stay in the population."""
    founded = {}
    for event in events:
        if event["kind"] == "institution_founded" \
                and event.get("institution") is not None:
            institution = event["institution"]
            time = _event_time(event)
            if institution not in founded or time < founded[institution]:
                founded[institution] = time
    return {institution for institution, time in founded.items()
            if time > boundary}


def extract_outcomes(events, boundary, horizon):
    late = _founded_after(events, boundary)
    outcomes = {category: [] for category in OUTCOME_KINDS.values()}
    for event in events:
        category = OUTCOME_KINDS.get(event["kind"])
        if category is not None and boundary < _event_time(event) <= horizon \
                and event["institution"] not in late:
            outcomes[category].append(event["institution"])
    return {category: sorted(ids) for category, ids in outcomes.items()}


def score_prediction(predicted, actual):
    scores = {}
    for category in OUTCOME_KINDS.values():
        predicted_ids = set(predicted.get(category, []))
        actual_ids = set(actual.get(category, []))
        tp = len(predicted_ids & actual_ids)
        scores[category] = {
            "tp": tp,
            "fp": len(predicted_ids - actual_ids),
            "fn": len(actual_ids - predicted_ids),
            "precision": tp / len(predicted_ids) if predicted_ids else None,
            "recall": tp / len(actual_ids) if actual_ids else None,
            # A category the prediction does not address is scored
            # for the record but marked as not targeted: its misses
            # are not this hypothesis's failures, so they stay out
            # of the total that hypotheses are compared by.
            "targeted": category in predicted,
        }
    scores["total"] = {
        key: sum(score[key] for score in scores.values() if score["targeted"])
        for key in ("tp", "fp", "fn")
    }
    return scores


def evaluate(events, boundary, horizon, hypotheses):
    if horizon <= boundary:
        raise ValueError("horizon must be greater than boundary")
    view = holdout_view.holdout_view(events, boundary)
    outcomes = extract_outcomes(events, boundary, horizon)
    results = {}
    for hypothesis in hypotheses:
        prediction = hypothesis["predictor"](deepcopy(view), boundary)
        results[hypothesis["id"]] = {
            "prediction": prediction,
            "scores": score_prediction(prediction, outcomes),
        }
    institutions = {
        event["institution"] for event in events
        if event["kind"].startswith("institution_") and event.get("institution") is not None
    } - _founded_after(events, boundary)
    # Coverage: the history's observable end is the latest period
    # it records an event at. A window reaching past that end is
    # right-truncated -- the unobserved remainder cannot be read
    # as non-occurrence -- so the report says so instead of scoring
    # the window as if it were fully observed. (The proxy cannot
    # distinguish a quiet final stretch from a recording that
    # stopped early; the truncation mark is the honest part.)
    history_max = max((event["period"] for event in events), default=None)
    truncated = history_max is None or history_max < horizon
    caveats = list(CAVEATS)
    if truncated:
        if history_max is None:
            caveats.append(
                "The recorded history contains no events, so coverage of "
                "the window up to the horizon cannot be confirmed: these "
                "scores are provisional.")
        else:
            caveats.append(
                f"The recorded history ends at period {history_max}, "
                f"before the horizon {horizon}: outcomes in the "
                "unobserved remainder are not evidence of "
                "non-occurrence, so these scores are provisional.")
    return {
        "boundary": boundary,
        "horizon": horizon,
        "outcomes": outcomes,
        "results": results,
        "n_institutions": len(institutions),
        "caveats": caveats,
        "coverage": {
            "history_max_period": history_max,
            "truncated": truncated,
        },
        "provisional": truncated,
    }


def _institution_facts(view_events):
    """Rebuild each institution's state at the boundary from the
    visible events, applied in list order (the recorded order).
    Membership is restored sequentially -- a join adds, a leave
    removes, a later rejoin adds again -- and the founding actor
    counts as a member from the founding event, so the restored
    members are the people actually in the institution at the
    boundary, not a difference of two unordered sets. Dissolution
    and merge events visible in the view mark the institution as
    already ended: it is no longer at risk of the outcome it has
    already had."""
    facts = defaultdict(lambda: {
        "founded_or_joined": False,
        "joins": 0,
        "leaves": 0,
        "members": set(),
        "ever_members": set(),
        "ended": False,
        "last_activity": None,
    })
    for event in view_events:
        kind = event["kind"]
        institution = event.get("institution")
        if institution is None:
            continue
        if kind in OUTCOME_KINDS:
            facts[institution]["ended"] = True
            continue
        if kind not in ACTIVITY_KINDS | {"institution_leave"}:
            continue
        record = facts[institution]
        actor = event.get("actor")
        if kind == "institution_founded":
            record["founded_or_joined"] = True
            if actor is not None:
                record["members"].add(actor)
                record["ever_members"].add(actor)
        elif kind == "institution_join":
            record["founded_or_joined"] = True
            record["joins"] += 1
            if actor is not None:
                record["members"].add(actor)
                record["ever_members"].add(actor)
        elif kind == "institution_leave":
            record["leaves"] += 1
            if actor is not None:
                record["members"].discard(actor)
        if kind in ACTIVITY_KINDS:
            last = record["last_activity"]
            if last is None or event["period"] > last:
                record["last_activity"] = event["period"]
    return facts


def _predict_inactivity(view_events, boundary):
    return {"dissolved": sorted(
        institution for institution, record in _institution_facts(view_events).items()
        if record["founded_or_joined"] and not record["ended"]
        and record["last_activity"] <= boundary - 3
    )}


def _predict_churn(view_events, boundary):
    # Churn reads the restored membership, not the raw join/leave
    # counts: an institution is predicted to dissolve when everyone
    # who ever belonged to it has left. Counting founding members
    # is what makes this a statement about the membership itself --
    # with event counts alone, an institution founded by several
    # people could satisfy joins <= leaves while most of its
    # members were still in it.
    return {"dissolved": sorted(
        institution for institution, record in _institution_facts(view_events).items()
        if record["ever_members"] and not record["members"] and not record["ended"]
    )}


def _predict_overlap_merge(view_events, boundary):
    facts = _institution_facts(view_events)
    absorbed = set()
    for first, second in combinations(sorted(facts), 2):
        if facts[first]["ended"] or facts[second]["ended"]:
            continue
        first_members = facts[first]["members"]
        second_members = facts[second]["members"]
        if len(first_members & second_members) >= 2:
            absorbed.add(first if len(first_members) < len(second_members) else second)
    return {"merged": sorted(absorbed)}


INSTITUTION_PREDICTORS = {
    "inactivity": _predict_inactivity,
    "churn": _predict_churn,
    "overlap_merge": _predict_overlap_merge,
}


def evaluate_spec(spec, events, boundary=None, horizon=None,
                  predictors=None):
    """Judge a history against a pre-registered spec. When the
    spec carries an evaluation_window, that window -- part of the
    hashed content -- is the judgment window: caller-supplied
    values may only repeat it, never override it, so the same
    spec_hash cannot be re-judged on a different window. Specs
    registered before evaluation_window existed fall back to the
    caller's window, and the report records that the window came
    from the caller rather than from the registration."""
    window = spec.get("evaluation_window")
    if window is not None:
        if boundary is not None and boundary != window["boundary"]:
            raise ValueError(
                "boundary does not match the spec's evaluation_window")
        if horizon is not None and horizon != window["horizon"]:
            raise ValueError(
                "horizon does not match the spec's evaluation_window")
        boundary = window["boundary"]
        horizon = window["horizon"]
        window_source = "spec"
    else:
        if boundary is None or horizon is None:
            raise ValueError(
                "boundary and horizon are required when the spec "
                "has no evaluation_window")
        window_source = "caller"
    if predictors is None:
        predictors = INSTITUTION_PREDICTORS
    statements = {item["id"]: item["statement"] for item in spec["hypotheses"]}
    missing = sorted(statements.keys() - predictors.keys())
    if missing:
        raise ValueError("No registered predictor for: " + ", ".join(missing))
    hypotheses = [{"id": identifier, "predictor": predictors[identifier]}
                  for identifier in statements]
    report = evaluate(events, boundary, horizon, hypotheses)
    report["spec_hash"] = experiment_spec.spec_hash(spec)
    report["statements"] = statements
    report["evaluation_window"] = {
        "boundary": boundary,
        "horizon": horizon,
        "source": window_source,
    }
    return report


def _load_events(root):
    events = event_journal.query(root, limit=10**9)["events"]
    return sorted(events, key=lambda event: event["id"])


def run_spec_file(spec_path, root, boundary=None, horizon=None):
    if not experiment_spec.verify(spec_path):
        raise ValueError(f"Invalid experiment spec: {spec_path}")
    spec = experiment_spec.load(spec_path)
    return evaluate_spec(spec, _load_events(root), boundary, horizon)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root")
    parser.add_argument("--boundary", type=int)
    parser.add_argument("--horizon", type=int)
    parser.add_argument("--spec")
    args = parser.parse_args()
    if args.spec is not None:
        report = run_spec_file(args.spec, args.root, args.boundary, args.horizon)
    else:
        if args.boundary is None or args.horizon is None:
            parser.error("--boundary and --horizon are required "
                         "without --spec")
        hypotheses = [{"id": identifier, "predictor": predictor}
                      for identifier, predictor in INSTITUTION_PREDICTORS.items()]
        report = evaluate(_load_events(args.root), args.boundary, args.horizon, hypotheses)
    print(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    main()
