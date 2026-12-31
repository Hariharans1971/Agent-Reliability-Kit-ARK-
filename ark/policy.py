from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any

from .io import is_finite_non_negative_number, reject_json_constant

_ALLOWED_KEYS = {
    "allowed_events",
    "required_events",
    "forbidden_events",
    "min_events",
    "max_events",
    "max_total_duration_ms",
    "max_total_tokens",
    "require_token_coverage",
    "max_calls_per_event",
    "max_duration_ms_per_event",
    "max_tokens_per_event",
}


def _validate_event_names(policy: dict[str, Any], key: str) -> None:
    value = policy.get(key, [])
    if not isinstance(value, list) or any(
        not isinstance(item, str) or not item.strip() for item in value
    ):
        raise ValueError(f"{key} must be a list of non-empty strings")
    if len(value) != len(set(value)):
        raise ValueError(f"{key} must not contain duplicate event names")


def _validate_named_limits(
    policy: dict[str, Any],
    key: str,
    value_check,
    expected_type: str,
) -> None:
    value = policy.get(key, {})
    if not isinstance(value, dict):
        raise ValueError(f"{key} must be an object mapping event names to {expected_type}")
    for name, limit in value.items():
        if not isinstance(name, str) or not name.strip() or not value_check(limit):
            raise ValueError(f"{key} keys must be non-empty names and values must be {expected_type}")


def validate_policy(policy: Any) -> dict[str, Any]:
    """Validate a declarative policy dictionary (shared by load_policy and evaluate_policy)."""
    if not isinstance(policy, dict):
        raise ValueError("policy must be a JSON object")

    unknown = policy.keys() - _ALLOWED_KEYS
    if unknown:
        raise ValueError(f"unsupported policy keys: {sorted(unknown)}")

    for key in ("allowed_events", "required_events", "forbidden_events"):
        _validate_event_names(policy, key)

    if "require_token_coverage" in policy and not isinstance(policy["require_token_coverage"], bool):
        raise ValueError("require_token_coverage must be a boolean")
    if policy.get("require_token_coverage") is True and "max_total_tokens" not in policy:
        raise ValueError("require_token_coverage requires max_total_tokens to be set")

    for key in ("min_events", "max_events", "max_total_tokens"):
        if key in policy and (
            not isinstance(policy[key], int)
            or isinstance(policy[key], bool)
            or policy[key] < 0
        ):
            raise ValueError(f"{key} must be a non-negative integer")

    if "max_total_duration_ms" in policy and not is_finite_non_negative_number(
        policy["max_total_duration_ms"]
    ):
        raise ValueError("max_total_duration_ms must be a finite non-negative number")

    _validate_named_limits(
        policy,
        "max_calls_per_event",
        lambda value: isinstance(value, int) and not isinstance(value, bool) and value >= 0,
        "non-negative integers",
    )
    _validate_named_limits(
        policy,
        "max_duration_ms_per_event",
        is_finite_non_negative_number,
        "finite non-negative numbers",
    )
    _validate_named_limits(
        policy,
        "max_tokens_per_event",
        lambda value: isinstance(value, int) and not isinstance(value, bool) and value >= 0,
        "non-negative integers",
    )

    if "min_events" in policy and "max_events" in policy and policy["min_events"] > policy["max_events"]:
        raise ValueError("min_events cannot be greater than max_events")

    required = set(policy.get("required_events", []))
    forbidden = set(policy.get("forbidden_events", []))
    required_forbidden = sorted(required & forbidden)
    if required_forbidden:
        raise ValueError(f"required_events conflicts with forbidden_events: {required_forbidden}")

    max_calls = policy.get("max_calls_per_event", {})
    impossible_zero_required = sorted(
        name for name in required if max_calls.get(name) == 0
    )
    if impossible_zero_required:
        raise ValueError(
            f"required_events conflicts with max_calls_per_event=0: {impossible_zero_required}"
        )

    if "allowed_events" in policy:
        allowed = set(policy["allowed_events"])
        impossible_required = sorted(required - allowed)
        if impossible_required:
            raise ValueError(f"required_events contains names excluded by allowed_events: {impossible_required}")
        contradictory = sorted(allowed & forbidden)
        if contradictory:
            raise ValueError(f"forbidden_events conflicts with allowed_events: {contradictory}")

    # Validate per-event rules against forbidden_events and allowed_events.
    per_event_rules = (
        "max_calls_per_event",
        "max_duration_ms_per_event",
        "max_tokens_per_event",
    )
    for rule_key in per_event_rules:
        limits = policy.get(rule_key, {})
        if not limits:
            continue
        conflicting_forbidden = sorted(
            name for name, limit in limits.items()
            if name in forbidden and (rule_key != "max_calls_per_event" or limit > 0)
        )
        if conflicting_forbidden:
            raise ValueError(
                f"{rule_key} conflicts with forbidden_events: {conflicting_forbidden}"
            )
        if "allowed_events" in policy:
            allowed = set(policy["allowed_events"])
            excluded = sorted(
                name for name, limit in limits.items()
                if name not in allowed and (rule_key != "max_calls_per_event" or limit > 0)
            )
            if excluded:
                raise ValueError(
                    f"{rule_key} references events excluded by allowed_events: {excluded}"
                )

    return policy


def load_policy(path: str | Path) -> dict[str, Any]:
    """Load and validate a declarative JSON policy contract."""
    source = Path(path)
    try:
        policy = json.loads(source.read_text(encoding="utf-8"), parse_constant=reject_json_constant)
    except (json.JSONDecodeError, ValueError) as exc:
        raise ValueError(f"invalid policy JSON in {source}: {exc}") from exc
    return validate_policy(policy)


def count_event_tokens(event: dict[str, Any], index: int = 0) -> int | None:
    """Return token usage, validating non-negative integer counters and subtotal consistency."""
    usage = event.get("token_usage")
    if usage is None or usage == {}:
        return None
    if not isinstance(usage, dict):
        raise ValueError(f"event {index} token_usage must be an object")
    for counter_name, value in usage.items():
        if (
            not isinstance(counter_name, str)
            or not counter_name.strip()
            or not isinstance(value, int)
            or isinstance(value, bool)
            or value < 0
        ):
            raise ValueError(f"event {index} has invalid token counter {counter_name!r}")
    if "total_tokens" in usage:
        total = usage["total_tokens"]
        for in_key, out_key in (
            ("input_tokens", "output_tokens"),
            ("prompt_tokens", "completion_tokens"),
        ):
            if in_key in usage and out_key in usage:
                subtotal = usage[in_key] + usage[out_key]
                if total < subtotal:
                    raise ValueError(
                        f"event {index} has inconsistent token_usage: "
                        f"total_tokens ({total}) is less than {in_key} + {out_key} ({subtotal})"
                    )
        return total
    return sum(usage.values())


# Backward-compatible private alias for callers importing the legacy helper.
_recorded_token_count = count_event_tokens


def evaluate_policy(events: list[dict[str, Any]], policy: dict[str, Any]) -> list[dict[str, Any]]:
    """Evaluate recorded events against deterministic, declarative policy rules."""
    validate_policy(policy)
    for index, event in enumerate(events):
        if not isinstance(event, dict):
            raise ValueError(f"event {index} must be an object")
        if not isinstance(event.get("name"), str) or not event["name"].strip():
            raise ValueError(f"event {index} name must be a non-empty string")

    names = [event["name"] for event in events]
    name_counts = Counter(names)
    results: list[dict[str, Any]] = []

    def add(name: str, passed: bool, message: str) -> None:
        results.append({"name": name, "passed": bool(passed), "message": message})

    if "allowed_events" in policy:
        allowed = set(policy["allowed_events"])
        unexpected = Counter(name for name in names if name not in allowed)
        message = (
            "unexpected event names: " + ", ".join(
                f"{name} ({count} occurrence(s))" for name, count in sorted(unexpected.items())
            )
            if unexpected
            else "all recorded event names are allowed"
        )
        add("allowed_events", not unexpected, message)

    if "min_events" in policy:
        limit = policy["min_events"]
        add("min_events", len(events) >= limit, f"expected at least {limit} events; found {len(events)}")
    if "max_events" in policy:
        limit = policy["max_events"]
        add("max_events", len(events) <= limit, f"expected at most {limit} events; found {len(events)}")

    for name in policy.get("required_events", []):
        add(f"required_event:{name}", name in name_counts, f"{'found' if name in name_counts else 'missing'} required event {name!r}")
    for name in policy.get("forbidden_events", []):
        add(f"forbidden_event:{name}", name not in name_counts, f"{'forbidden event found' if name in name_counts else 'forbidden event absent'}: {name!r}")

    if "max_total_duration_ms" in policy:
        total = 0.0
        missing = []
        for index, event in enumerate(events):
            value = event.get("duration_ms")
            if value is None:
                missing.append(index)
                continue
            if not is_finite_non_negative_number(value):
                raise ValueError(f"event {index} has an invalid duration_ms value")
            total += value
        add(
            "duration_coverage",
            not missing,
            "duration recorded for every event" if not missing
            else f"duration_ms missing from event index/indices: {', '.join(map(str, missing))}",
        )
        limit = policy["max_total_duration_ms"]
        add(
            "max_total_duration_ms",
            not missing and total <= limit,
            f"recorded duration {total:g} ms; limit {limit:g} ms"
            + (" (budget fails closed because duration data is missing)" if missing else ""),
        )

    if "max_total_tokens" in policy:
        total_tokens = 0
        tracked_events = 0
        missing_tokens = []
        for index, event in enumerate(events):
            token_count = count_event_tokens(event, index)
            if token_count is not None:
                tracked_events += 1
                total_tokens += token_count
            else:
                missing_tokens.append(index)
        require_coverage = bool(policy.get("require_token_coverage", False))
        if require_coverage:
            add(
                "token_coverage",
                not missing_tokens,
                "token_usage recorded for every event" if not missing_tokens
                else f"token_usage missing from event index/indices: {', '.join(map(str, missing_tokens))}",
            )
        limit = policy["max_total_tokens"]
        coverage_note = (
            " (no token usage was recorded)"
            if tracked_events == 0
            else f" across {tracked_events}/{len(events)} event(s)"
            if missing_tokens
            else ""
        )
        fail_closed = require_coverage and bool(missing_tokens)
        add(
            "max_total_tokens",
            tracked_events > 0 and not fail_closed and total_tokens <= limit,
            f"recorded token count {total_tokens}{coverage_note}; limit {limit}"
            + (" (budget fails closed because token_usage is missing)" if fail_closed else ""),
        )

    for event_name, limit in policy.get("max_calls_per_event", {}).items():
        count = name_counts[event_name]
        add(f"max_calls:{event_name}", count <= limit, f"event {event_name!r} occurred {count} time(s); limit {limit}")

    for event_name, limit in policy.get("max_duration_ms_per_event", {}).items():
        matches = [(index, event) for index, event in enumerate(events) if event["name"] == event_name]
        for occurrence, (index, event) in enumerate(matches, start=1):
            value = event.get("duration_ms")
            check_name = f"max_duration:{event_name}#{occurrence}"
            if value is None:
                add(check_name, False, f"event index {index} has no duration_ms; cannot verify the {limit:g} ms limit")
                continue
            if not is_finite_non_negative_number(value):
                raise ValueError(f"event {index} has an invalid duration_ms value")
            add(check_name, value <= limit, f"event index {index} duration {value:g} ms; limit {limit:g} ms")

    for event_name, limit in policy.get("max_tokens_per_event", {}).items():
        matches = [(index, event) for index, event in enumerate(events) if event["name"] == event_name]
        for occurrence, (index, event) in enumerate(matches, start=1):
            token_count = count_event_tokens(event, index)
            check_name = f"max_tokens:{event_name}#{occurrence}"
            if token_count is None:
                add(check_name, False, f"event index {index} has no token_usage counters; cannot verify the {limit}-token limit")
                continue
            add(check_name, token_count <= limit, f"event index {index} recorded {token_count} tokens; limit {limit}")

    if not results:
        add("policy_has_rules", False, "policy contains no checks")
    return results
