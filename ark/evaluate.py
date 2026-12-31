from __future__ import annotations

from typing import Any


def evaluate_trace(
    events: list[dict[str, Any]],
    min_steps: int = 1,
    required_names: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Run small deterministic checks; these checks do not guarantee correctness."""
    if not isinstance(min_steps, int) or isinstance(min_steps, bool) or min_steps < 0:
        raise ValueError("min_steps must be a non-negative integer")
    for index, event in enumerate(events):
        if not isinstance(event, dict):
            raise ValueError(f"event {index} must be a dictionary")
    results = [{
        "name": "minimum_steps",
        "passed": len(events) >= min_steps,
        "message": f"expected at least {min_steps} events; found {len(events)}",
    }]
    names = [event.get("name") for event in events]
    for required in required_names or []:
        if not isinstance(required, str) or not required.strip():
            raise ValueError("required event names must be non-empty strings")
        results.append({
            "name": f"required_event:{required}",
            "passed": required in names,
            "message": f"{'found' if required in names else 'missing'} event named {required!r}",
        })
    return results
