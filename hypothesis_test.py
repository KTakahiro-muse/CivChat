"""Score competing institution lifecycle hypotheses against a recorded history."""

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


def extract_outcomes(events, boundary, horizon):
    outcomes = {category: [] for category in OUTCOME_KINDS.values()}
    for event in events:
        category = OUTCOME_KINDS.get(event["kind"])
        if category is not None and boundary < event["period"] <= horizon:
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
        }
    scores["total"] = {
        key: sum(score[key] for score in scores.values())
        for key in ("tp", "fp", "fn")
    }
    return scores


def evaluate(events, boundary, horizon, hypotheses):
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
    }
    return {
        "boundary": boundary,
        "horizon": horizon,
        "outcomes": outcomes,
        "results": results,
        "n_institutions": len(institutions),
        "caveats": CAVEATS,
    }


def _institution_facts(view_events):
    facts = defaultdict(lambda: {
        "founded_or_joined": False,
        "joins": 0,
        "leaves": 0,
        "joined": set(),
        "left": set(),
        "last_activity": None,
    })
    for event in view_events:
        kind = event["kind"]
        institution = event.get("institution")
        if institution is None or kind not in ACTIVITY_KINDS | {"institution_leave"}:
            continue
        record = facts[institution]
        if kind in {"institution_founded", "institution_join"}:
            record["founded_or_joined"] = True
        if kind == "institution_join":
            record["joins"] += 1
            record["joined"].add(event["actor"])
        elif kind == "institution_leave":
            record["leaves"] += 1
            record["left"].add(event["actor"])
        if kind in ACTIVITY_KINDS:
            last = record["last_activity"]
            if last is None or event["period"] > last:
                record["last_activity"] = event["period"]
    for record in facts.values():
        record["members"] = record["joined"] - record["left"]
    return facts


def _predict_inactivity(view_events, boundary):
    return {"dissolved": sorted(
        institution for institution, record in _institution_facts(view_events).items()
        if record["founded_or_joined"] and record["last_activity"] <= boundary - 3
    )}


def _predict_churn(view_events, boundary):
    return {"dissolved": sorted(
        institution for institution, record in _institution_facts(view_events).items()
        if 0 < record["joins"] <= record["leaves"]
    )}


def _predict_overlap_merge(view_events, boundary):
    facts = _institution_facts(view_events)
    absorbed = set()
    for first, second in combinations(sorted(facts), 2):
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


def evaluate_spec(spec, events, boundary, horizon, predictors=None):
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
    return report


def _load_events(root):
    events = event_journal.query(root, limit=10**9)["events"]
    return sorted(events, key=lambda event: event["id"])


def run_spec_file(spec_path, root, boundary, horizon):
    if not experiment_spec.verify(spec_path):
        raise ValueError(f"Invalid experiment spec: {spec_path}")
    spec = experiment_spec.load(spec_path)
    return evaluate_spec(spec, _load_events(root), boundary, horizon)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root")
    parser.add_argument("--boundary", type=int, required=True)
    parser.add_argument("--horizon", type=int, required=True)
    parser.add_argument("--spec")
    args = parser.parse_args()
    if args.spec is not None:
        report = run_spec_file(args.spec, args.root, args.boundary, args.horizon)
    else:
        hypotheses = [{"id": identifier, "predictor": predictor}
                      for identifier, predictor in INSTITUTION_PREDICTORS.items()]
        report = evaluate(_load_events(args.root), args.boundary, args.horizon, hypotheses)
    print(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    main()
