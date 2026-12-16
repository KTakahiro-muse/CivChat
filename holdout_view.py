"""Read-only, time-bounded projections of event history."""

import argparse
import json

import event_journal


_TIME_KEYS = ("period", "occurred_at", "available_at", "resolved_at", "effective_from")
_PROVISIONAL_KEYS = ("id", "period", "kind", "actor", "occurred_at", "available_at")


def is_visible(event, boundary) -> bool:
    for key in _TIME_KEYS:
        if key in event:
            value = event[key]
            if not isinstance(value, int) or isinstance(value, bool):
                raise ValueError(f"{key} must be an int")

    occurred = event.get("occurred_at", event.get("period"))
    if occurred is None:
        raise ValueError("event must have occurred_at or period")
    return occurred <= boundary and event.get("available_at", boundary) <= boundary


def project_event(event, boundary) -> dict | None:
    if not is_visible(event, boundary):
        return None

    if (
        event.get("resolved_at", boundary) > boundary
        or event.get("effective_from", boundary) > boundary
    ):
        projected = {key: event[key] for key in _PROVISIONAL_KEYS if key in event}
        projected["provisional"] = True
        return projected

    return event.copy()


def holdout_view(events, boundary) -> list:
    projected_events = []
    for event in events:
        projected = project_event(event, boundary)
        if projected is not None:
            projected_events.append(projected)
    return projected_events


def load_view(root, boundary, kind=None, limit=100000) -> list:
    events = event_journal.query(root, kind=kind, limit=limit)["events"]
    return holdout_view(sorted(events, key=lambda event: event["id"]), boundary)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root")
    parser.add_argument("boundary", type=int)
    parser.add_argument("--kind")
    args = parser.parse_args()
    print(json.dumps(load_view(args.root, args.boundary, kind=args.kind), ensure_ascii=False))


if __name__ == "__main__":
    main()
