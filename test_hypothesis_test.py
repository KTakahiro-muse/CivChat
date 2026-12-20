"""Synthetic-history tests for competing institution hypotheses."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import experiment_spec
from hypothesis_test import CAVEATS, INSTITUTION_PREDICTORS, evaluate, evaluate_spec, extract_outcomes


def event(identifier, period, kind, institution, **fields):
    return dict(id=identifier, period=period, kind="institution_" + kind,
                institution=institution, **fields)


def hypothesis(identifier):
    return {"id": identifier, "predictor": INSTITUTION_PREDICTORS[identifier]}


class HypothesisTest(unittest.TestCase):
    def test_outcomes_are_sorted_and_within_window(self):
        events = [
            event(1, 9, "merged", "early"),
            event(2, 10, "dissolved", "boundary"),
            event(3, 11, "dissolved", "z"),
            event(4, 11, "merged", "y"),
            event(5, 12, "dissolved", "a"),
            event(6, 12, "merged", "b"),
            event(7, 13, "merged", "late"),
        ]
        self.assertEqual(extract_outcomes(events, 10, 12), {
            "dissolved": ["a", "z"], "merged": ["b", "y"],
        })

    def test_predictors_only_receive_visible_events(self):
        events = [
            event(1, 7, "founded", "quiet"),
            event(2, 11, "practice", "quiet"),
            event(3, 10, "aid", "quiet", occurred_at=12),
            event(4, 10, "research_grant", "quiet", resolved_at=11),
        ]
        received = []

        def spy(view, boundary):
            self.assertEqual(boundary, 10)
            received.extend(view)
            return {}

        report = evaluate(events, 10, 12, [
            hypothesis("inactivity"), {"id": "spy", "predictor": spy},
        ])
        self.assertEqual(report["results"]["inactivity"]["prediction"]["dissolved"], ["quiet"])
        self.assertEqual([item["id"] for item in received], [1, 4])
        self.assertTrue(all(item.get("occurred_at", item["period"]) <= 10 for item in received))
        self.assertTrue(received[1]["provisional"])
        self.assertNotIn("institution", received[1])
        self.assertEqual(events[3]["institution"], "quiet")

    def test_simultaneous_scoring_and_caveats(self):
        events = [
            event(1, 5, "founded", "a"),
            event(2, 6, "join", "b", actor="member"),
            event(3, 8, "leave", "b", actor="member"),
            event(4, 9, "founded", "c"),
            event(5, 11, "dissolved", "a"),
            event(6, 12, "dissolved", "c"),
            event(7, 12, "merged", "d"),
        ]
        report = evaluate(events, 10, 12, [hypothesis("inactivity"), hypothesis("churn")])
        inactivity = report["results"]["inactivity"]["scores"]
        self.assertEqual(inactivity["dissolved"], {
            "tp": 1, "fp": 1, "fn": 1, "precision": 0.5, "recall": 0.5,
            "targeted": True,
        })
        self.assertEqual(inactivity["merged"], {
            "tp": 0, "fp": 0, "fn": 1, "precision": None, "recall": 0.0,
            "targeted": False,
        })
        self.assertEqual(inactivity["total"], {"tp": 1, "fp": 1, "fn": 1})
        self.assertEqual(report["results"]["churn"]["prediction"]["dissolved"], ["b"])
        self.assertEqual(report["n_institutions"], 4)
        self.assertEqual(report["caveats"], CAVEATS)
        self.assertTrue(any("single recorded history" in caveat and "general claim" in caveat
                            for caveat in CAVEATS))
        self.assertTrue(any("not independent trials" in caveat and "not experiments" in caveat
                            for caveat in CAVEATS))

    def test_spec_integration(self):
        spec = {
            "version": 1,
            "kind": "verification",
            "question": "Which institutions dissolve?",
            "hypotheses": [
                {"id": "inactivity", "statement": "Inactive institutions dissolve.",
                 "predictions": ["An inactive institution dissolves."], "free_parameters": []},
                {"id": "churn", "statement": "Member departures predict dissolution.",
                 "predictions": ["An institution with high churn dissolves."], "free_parameters": []},
            ],
            "agreement_level": "L1",
            "evaluation_patterns": ["Compare predicted and observed closures."],
            "data_split": {
                "tuning": "None", "selection": "None",
                "final": "Periods 11–12", "disclosure": "One synthetic history",
            },
            "run_plan": {
                "conditions": ["Recorded history"], "seed_selection": "Fixed history",
                "stopping_rule": "Stop at period 12", "repetitions": 1,
            },
            "sensitivity": {"variables": [{"name": "boundary", "range": "9–10"}]},
        }
        with TemporaryDirectory() as directory:
            path = Path(directory) / "spec.json"
            digest = experiment_spec.create(path, spec)
            loaded = experiment_spec.load(path)

        report = evaluate_spec(loaded, [event(1, 7, "founded", "a")], 10, 12)
        self.assertEqual(report["spec_hash"], digest)
        self.assertEqual(set(report["results"]), {"inactivity", "churn"})
        self.assertEqual(report["statements"], {
            item["id"]: item["statement"] for item in spec["hypotheses"]
        })
        with self.assertRaisesRegex(ValueError, "churn.*inactivity"):
            evaluate_spec(loaded, [], 10, 12, predictors={})

    def test_window_must_exceed_boundary(self):
        with self.assertRaisesRegex(ValueError, "horizon"):
            evaluate([], 12, 12, [hypothesis("inactivity")])
        with self.assertRaisesRegex(ValueError, "horizon"):
            evaluate([], 12, 11, [hypothesis("inactivity")])

    def test_coverage_marks_truncated_history_provisional(self):
        events = [event(1, 5, "founded", "a"),
                  event(2, 11, "dissolved", "a")]
        boundary = 10
        full_horizon = 11
        later_horizon = 12
        report = evaluate(events, boundary, later_horizon,
                          [hypothesis("inactivity")])
        self.assertEqual(report["coverage"],
                         {"history_max_period": 11, "truncated": True})
        self.assertTrue(report["provisional"])
        self.assertTrue(any("unobserved remainder" in caveat
                            for caveat in report["caveats"]))
        full = evaluate(events, boundary, full_horizon,
                        [hypothesis("inactivity")])
        self.assertEqual(full["coverage"],
                         {"history_max_period": 11, "truncated": False})
        self.assertFalse(full["provisional"])
        self.assertEqual(full["caveats"], CAVEATS)
        empty = evaluate([], boundary, later_horizon,
                         [hypothesis("inactivity")])
        self.assertEqual(empty["coverage"],
                         {"history_max_period": None, "truncated": True})
        self.assertTrue(empty["provisional"])

    def test_spec_window_binds_the_judgment(self):
        spec = {
            "version": 1,
            "kind": "verification",
            "question": "Which institutions dissolve?",
            "hypotheses": [
                {"id": "inactivity", "statement": "Inactive institutions dissolve.",
                 "predictions": ["An inactive institution dissolves."],
                 "free_parameters": []},
            ],
            "agreement_level": "L1",
            "evaluation_patterns": ["Compare predicted and observed closures."],
            "data_split": {
                "tuning": "None", "selection": "None",
                "final": "Periods 11-12", "disclosure": "One synthetic history",
            },
            "run_plan": {
                "conditions": ["Recorded history"], "seed_selection": "Fixed history",
                "stopping_rule": "Stop at period 12", "repetitions": 1,
            },
            "sensitivity": {"variables": [{"name": "boundary", "range": "9-10"}]},
            "evaluation_window": {"boundary": 10, "horizon": 12},
        }
        self.assertEqual(experiment_spec.validate(spec), [])
        with TemporaryDirectory() as directory:
            path = Path(directory) / "spec.json"
            digest = experiment_spec.create(path, spec)
            loaded = experiment_spec.load(path)
        events = [event(1, 7, "founded", "a"),
                  event(2, 12, "dissolved", "a")]
        report = evaluate_spec(loaded, events)
        self.assertEqual(report["spec_hash"], digest)
        self.assertEqual(report["evaluation_window"],
                         {"boundary": 10, "horizon": 12, "source": "spec"})
        self.assertEqual(report["boundary"], 10)
        self.assertEqual(report["horizon"], 12)
        boundary = 10
        horizon = 12
        repeated = evaluate_spec(loaded, events, boundary, horizon)
        self.assertEqual(repeated["evaluation_window"]["source"], "spec")
        with self.assertRaisesRegex(ValueError, "evaluation_window"):
            evaluate_spec(loaded, events, 9, 12)
        with self.assertRaisesRegex(ValueError, "evaluation_window"):
            evaluate_spec(loaded, events, 10, 13)

    def test_caller_window_is_recorded_as_such(self):
        spec = {
            "version": 1,
            "kind": "verification",
            "question": "Which institutions dissolve?",
            "hypotheses": [
                {"id": "inactivity", "statement": "Inactive institutions dissolve.",
                 "predictions": ["An inactive institution dissolves."],
                 "free_parameters": []},
            ],
            "agreement_level": "L1",
            "evaluation_patterns": ["Compare predicted and observed closures."],
            "data_split": {
                "tuning": "None", "selection": "None",
                "final": "Periods 11-12", "disclosure": "One synthetic history",
            },
            "run_plan": {
                "conditions": ["Recorded history"], "seed_selection": "Fixed history",
                "stopping_rule": "Stop at period 12", "repetitions": 1,
            },
            "sensitivity": {"variables": [{"name": "boundary", "range": "9-10"}]},
        }
        report = evaluate_spec(spec, [event(1, 7, "founded", "a")], 10, 12)
        self.assertEqual(report["evaluation_window"],
                         {"boundary": 10, "horizon": 12, "source": "caller"})
        with self.assertRaisesRegex(ValueError, "required"):
            evaluate_spec(spec, [])

    def test_already_ended_institutions_are_not_predicted(self):
        events = [
            event(1, 3, "founded", "gone"),
            event(2, 5, "dissolved", "gone"),
            event(3, 3, "founded", "absorbed"),
            event(4, 6, "merged", "absorbed"),
            event(5, 3, "founded", "quiet"),
        ]
        report = evaluate(events, 10, 12, [
            hypothesis("inactivity"), hypothesis("churn"),
            hypothesis("overlap_merge"),
        ])
        self.assertEqual(
            report["results"]["inactivity"]["prediction"]["dissolved"], ["quiet"])
        self.assertEqual(
            report["results"]["churn"]["prediction"]["dissolved"], [])
        self.assertEqual(
            report["results"]["overlap_merge"]["prediction"]["merged"], [])

    def test_membership_restoration_handles_rejoin_and_founders(self):
        events = [
            event(1, 4, "founded", "alpha", actor="one"),
            event(2, 5, "join", "alpha", actor="two"),
            event(3, 6, "leave", "alpha", actor="two"),
            event(4, 7, "join", "alpha", actor="two"),
            event(5, 4, "founded", "beta", actor="one"),
            event(6, 5, "join", "beta", actor="two"),
            event(7, 5, "join", "beta", actor="three"),
        ]
        report = evaluate(events, 10, 12, [hypothesis("overlap_merge")])
        # alpha's restored members are {one, two}: the rejoin puts
        # "two" back in, and the founder "one" was a member from
        # the founding event. alpha (2 members) is the smaller of
        # the pair sharing both members with beta (3 members).
        self.assertEqual(
            report["results"]["overlap_merge"]["prediction"]["merged"], ["alpha"])

    def test_churn_reads_restored_membership_not_event_counts(self):
        events = [
            event(1, 4, "founded", "crowded", actor="one"),
            event(2, 5, "join", "crowded", actor="two"),
            event(3, 5, "join", "crowded", actor="three"),
            event(4, 6, "leave", "crowded", actor="two"),
            event(5, 6, "leave", "crowded", actor="three"),
            event(6, 4, "founded", "emptied", actor="five"),
            event(7, 6, "leave", "emptied", actor="five"),
        ]
        report = evaluate(events, 10, 12, [hypothesis("churn")])
        # crowded's join and leave counts balance (2 <= 2), which
        # the raw-count condition would mark, but its founder is
        # still a member; emptied lost its only member and is
        # marked.
        self.assertEqual(
            report["results"]["churn"]["prediction"]["dissolved"], ["emptied"])

    def test_institutions_founded_after_boundary_are_outside_the_population(self):
        events = [
            event(1, 5, "founded", "old"),
            event(2, 11, "founded", "late"),
            event(3, 12, "dissolved", "late"),
            event(4, 12, "dissolved", "old"),
        ]
        self.assertEqual(extract_outcomes(events, 10, 12), {
            "dissolved": ["old"], "merged": [],
        })
        report = evaluate(events, 10, 12, [hypothesis("inactivity")])
        self.assertEqual(report["n_institutions"], 1)
        self.assertEqual(
            report["results"]["inactivity"]["scores"]["dissolved"]["fn"], 0)

    def test_outcomes_use_occurred_at_like_the_prediction_side(self):
        events = [
            event(1, 5, "founded", "a"),
            event(2, 13, "dissolved", "a", occurred_at=12),
            event(3, 5, "founded", "b"),
            event(4, 11, "dissolved", "b", occurred_at=13),
        ]
        self.assertEqual(extract_outcomes(events, 10, 12), {
            "dissolved": ["a"], "merged": [],
        })

    def test_overlap_merge_predicts_smaller_institution(self):
        events = [
            event(1, 6, "join", "small", actor="one"),
            event(2, 6, "join", "small", actor="two"),
            event(3, 6, "join", "large", actor="one"),
            event(4, 6, "join", "large", actor="two"),
            event(5, 6, "join", "large", actor="three"),
        ]
        report = evaluate(events, 10, 12, [hypothesis("overlap_merge")])
        self.assertEqual(report["results"]["overlap_merge"]["prediction"]["merged"], ["small"])


if __name__ == "__main__":
    unittest.main()
