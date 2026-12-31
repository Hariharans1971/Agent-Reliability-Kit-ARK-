import json
import tempfile
import unittest
from pathlib import Path

from ark.policy import evaluate_policy, load_policy


def event(name, duration_ms=5, token_usage=None):
    return {
        "event_id": name,
        "run_id": "test-run",
        "timestamp": "2026-01-01T00:00:00+00:00",
        "kind": "tool",
        "name": name,
        "inputs": {},
        "outputs": {},
        "duration_ms": duration_ms,
        "token_usage": token_usage or {},
        "metadata": {},
    }


class PolicyTests(unittest.TestCase):
    def test_policy_passes_required_forbidden_and_budgets(self):
        events = [
            event("order_lookup", 10, {"input_tokens": 20, "output_tokens": 5}),
            event("refund_eligibility", 2, {"total_tokens": 10}),
            event("customer_reply", 3),
        ]
        policy = {
            "min_events": 3,
            "max_events": 5,
            "required_events": ["order_lookup", "customer_reply"],
            "forbidden_events": ["refund_execution"],
            "max_total_duration_ms": 20,
            "max_total_tokens": 40,
            "max_calls_per_event": {"order_lookup": 1},
        }
        results = evaluate_policy(events, policy)
        self.assertTrue(all(item["passed"] for item in results), results)

    def test_policy_fails_forbidden_event_and_budget_overrun(self):
        events = [event("refund_execution", 30, {"total_tokens": 50})]
        policy = {
            "forbidden_events": ["refund_execution"],
            "max_total_duration_ms": 10,
            "max_total_tokens": 20,
        }
        results = evaluate_policy(events, policy)
        self.assertEqual([item["name"] for item in results], [
            "forbidden_event:refund_execution",
            "duration_coverage",
            "max_total_duration_ms",
            "max_total_tokens",
        ])
        self.assertFalse(results[0]["passed"])  # forbidden event
        self.assertTrue(results[1]["passed"])   # all events recorded duration
        self.assertFalse(results[2]["passed"])  # total duration over budget
        self.assertFalse(results[3]["passed"])  # total tokens over budget

    def test_policy_caps_number_of_calls(self):
        results = evaluate_policy(
            [event("search"), event("search")],
            {"max_calls_per_event": {"search": 1}},
        )
        self.assertFalse(results[0]["passed"])

    def test_allowed_events_rejects_unexpected_action(self):
        results = evaluate_policy(
            [event("order_lookup"), event("send_external_email")],
            {"allowed_events": ["order_lookup"]},
        )
        self.assertFalse(results[0]["passed"])
        self.assertIn("send_external_email", results[0]["message"])

    def test_per_event_duration_budget_passes_and_fails(self):
        events = [event("llm_call", duration_ms=12), event("lookup", duration_ms=3)]
        passed = evaluate_policy(events, {"max_duration_ms_per_event": {"llm_call": 12}})
        failed = evaluate_policy(events, {"max_duration_ms_per_event": {"llm_call": 10}})
        self.assertTrue(passed[0]["passed"])
        self.assertFalse(failed[0]["passed"])

    def test_per_event_duration_budget_fails_when_metric_missing(self):
        events = [event("llm_call", duration_ms=None)]
        results = evaluate_policy(events, {"max_duration_ms_per_event": {"llm_call": 100}})
        self.assertFalse(results[0]["passed"])
        self.assertIn("cannot verify", results[0]["message"])

    def test_total_duration_budget_fails_closed_on_missing_measurement(self):
        results = evaluate_policy(
            [event("first", duration_ms=3), event("second", duration_ms=None)],
            {"max_total_duration_ms": 100},
        )
        self.assertFalse(results[0]["passed"])
        self.assertFalse(results[1]["passed"])
        self.assertIn("missing", results[0]["message"])

    def test_per_event_token_budget_and_aggregate_precedence(self):
        events = [event("llm_call", token_usage={
            "input_tokens": 40, "output_tokens": 10, "total_tokens": 50,
        })]
        results = evaluate_policy(events, {
            "max_total_tokens": 50,
            "max_tokens_per_event": {"llm_call": 50},
        })
        self.assertTrue(all(item["passed"] for item in results), results)
        self.assertIn("recorded 50 tokens", results[1]["message"])

    def test_per_event_token_budget_fails_when_usage_missing(self):
        results = evaluate_policy(
            [event("llm_call", token_usage={})],
            {"max_tokens_per_event": {"llm_call": 50}},
        )
        self.assertFalse(results[0]["passed"])
        self.assertIn("cannot verify", results[0]["message"])

    def test_policy_loader_rejects_unknown_keys(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "policy.json"
            path.write_text(json.dumps({"surprise": True}), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "unsupported policy keys"):
                load_policy(path)

    def test_policy_loader_checks_min_max_range(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "policy.json"
            path.write_text(json.dumps({"min_events": 4, "max_events": 2}), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "min_events cannot"):
                load_policy(path)

    def test_policy_loader_rejects_impossible_allowlist_contract(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "policy.json"
            path.write_text(json.dumps({
                "allowed_events": ["lookup"],
                "required_events": ["refund"],
            }), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "excluded by allowed_events"):
                load_policy(path)

    def test_policy_rejects_invalid_recorded_token_counts(self):
        events = [event("tool", token_usage={"total_tokens": -1})]
        with self.assertRaisesRegex(ValueError, "invalid token counter"):
            evaluate_policy(events, {"max_total_tokens": 10})

    def test_policy_loader_rejects_required_and_forbidden_conflict_without_allowlist(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "policy.json"
            path.write_text(json.dumps({
                "required_events": ["refund_submit"],
                "forbidden_events": ["refund_submit"],
            }), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "conflicts with forbidden_events"):
                load_policy(path)

    def test_load_policy_rejects_nan_and_infinity_constants(self):
        # H4
        for token in ("NaN", "Infinity", "-Infinity"):
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "policy.json"
                path.write_text(f'{{"max_total_duration_ms": {token}}}', encoding="utf-8")
                with self.subTest(token=token), self.assertRaisesRegex(ValueError, token):
                    load_policy(path)

    def test_policy_validates_per_event_rules_against_forbidden_and_allowed(self):
        # M5
        with self.assertRaisesRegex(ValueError, "max_calls_per_event conflicts with forbidden_events"):
            evaluate_policy([], {"forbidden_events": ["x"], "max_calls_per_event": {"x": 2}})
        with self.assertRaisesRegex(ValueError, "max_calls_per_event references events excluded by allowed_events"):
            evaluate_policy([], {"allowed_events": ["a"], "max_calls_per_event": {"b": 1}})
        # Zero cap on a forbidden event is redundant, not contradictory.
        results = evaluate_policy([], {"forbidden_events": ["x"], "max_calls_per_event": {"x": 0}})
        self.assertTrue(all(r["passed"] for r in results))

    def test_evaluate_policy_validates_policy_dict_directly(self):
        # M7
        with self.assertRaisesRegex(ValueError, "max_total_duration_ms"):
            evaluate_policy([event("x", 1)], {"max_total_duration_ms": "bad"})  # type: ignore[dict-item]
        with self.assertRaisesRegex(ValueError, "require_token_coverage"):
            evaluate_policy([event("x", 1)], {"require_token_coverage": "yes"})  # type: ignore[dict-item]

    def test_policy_token_coverage_default_vs_strict(self):
        # M3: default preserves mixed-trace compatibility with explicit coverage note;
        # require_token_coverage=True fails closed.
        events = [event("llm", token_usage={"total_tokens": 50}), event("tool", token_usage={})]
        default_results = evaluate_policy(events, {"max_total_tokens": 100})
        self.assertTrue(default_results[0]["passed"])
        self.assertIn("across 1/2 event(s)", default_results[0]["message"])

        strict_results = evaluate_policy(events, {"max_total_tokens": 100, "require_token_coverage": True})
        self.assertEqual([r["name"] for r in strict_results], ["token_coverage", "max_total_tokens"])
        self.assertFalse(strict_results[0]["passed"])
        self.assertFalse(strict_results[1]["passed"])
        self.assertIn("fails closed", strict_results[1]["message"])

    def test_policy_rejects_inconsistent_lower_total_tokens(self):
        # M4 / R-M1: input_tokens + output_tokens
        events = [event("llm", token_usage={"input_tokens": 100, "output_tokens": 50, "total_tokens": 10})]
        with self.assertRaisesRegex(ValueError, "input_tokens \\+ output_tokens"):
            evaluate_policy(events, {"max_total_tokens": 200})

        # Legitimate reasoning/cached tokens where total > input + output are still accepted.
        higher = [event("llm", token_usage={"input_tokens": 100, "output_tokens": 50, "total_tokens": 170})]
        results = evaluate_policy(higher, {"max_total_tokens": 200})
        self.assertTrue(results[0]["passed"])
        self.assertIn("170", results[0]["message"])

        # R-M1: OpenAI-style prompt_tokens + completion_tokens
        bad_openai = [event("llm", token_usage={"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 10})]
        with self.assertRaisesRegex(ValueError, "prompt_tokens \\+ completion_tokens"):
            evaluate_policy(bad_openai, {"max_total_tokens": 200})

        consistent_openai = [event("llm", token_usage={"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150})]
        self.assertTrue(evaluate_policy(consistent_openai, {"max_total_tokens": 150})[0]["passed"])

        higher_openai = [event("llm", token_usage={"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 180})]
        res_higher = evaluate_policy(higher_openai, {"max_total_tokens": 200})
        self.assertTrue(res_higher[0]["passed"])
        self.assertIn("180", res_higher[0]["message"])

        # Partial metadata (only one component present) must not mix conventions or fail spuriously.
        partial_in = [event("llm", token_usage={"input_tokens": 100, "total_tokens": 120})]
        self.assertTrue(evaluate_policy(partial_in, {"max_total_tokens": 150})[0]["passed"])
        partial_prompt = [event("llm", token_usage={"prompt_tokens": 80, "total_tokens": 80})]
        self.assertTrue(evaluate_policy(partial_prompt, {"max_total_tokens": 100})[0]["passed"])
        mixed_single = [event("llm", token_usage={"input_tokens": 100, "completion_tokens": 50, "total_tokens": 100})]
        self.assertTrue(evaluate_policy(mixed_single, {"max_total_tokens": 100})[0]["passed"])

    def test_policy_rejects_required_event_with_zero_call_limit(self):
        # R-M2: contradictory required + max_calls=0
        with self.assertRaisesRegex(ValueError, "required_events conflicts with max_calls_per_event=0"):
            evaluate_policy([], {"required_events": ["x"], "max_calls_per_event": {"x": 0}})

        # Required event with positive limit is valid.
        res_pos = evaluate_policy([event("x")], {"required_events": ["x"], "max_calls_per_event": {"x": 1}})
        self.assertTrue(all(r["passed"] for r in res_pos))

        # Optional event with zero limit is valid.
        res_opt = evaluate_policy([event("y")], {"max_calls_per_event": {"x": 0}})
        self.assertTrue(all(r["passed"] for r in res_opt))

    def test_policy_requires_max_total_tokens_when_token_coverage_enabled(self):
        # R-L2
        with self.assertRaisesRegex(ValueError, "require_token_coverage requires max_total_tokens"):
            evaluate_policy([event("x")], {"require_token_coverage": True})

        # Disabled flag preserves existing behavior (no max_total_tokens required).
        results = evaluate_policy([event("x")], {"require_token_coverage": False, "min_events": 1})
        self.assertTrue(all(r["passed"] for r in results))


if __name__ == "__main__":
    unittest.main()
