from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, NoReturn

REQUIRED_FIELDS = {"event_id", "run_id", "timestamp", "kind", "name"}
STRING_FIELDS = ("event_id", "run_id", "timestamp", "kind", "name")


def reject_json_constant(token: str) -> NoReturn:
    """Reject non-RFC-8259 JSON numeric constants such as NaN and Infinity."""
    raise ValueError(f"invalid JSON constant {token!r}; NaN and Infinity are not allowed")


def is_finite_non_negative_number(value: Any) -> bool:
    """Return True for finite non-negative ints/floats, excluding bool and overflow."""
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return False
    try:
        return math.isfinite(value) and value >= 0
    except OverflowError:
        return False


def _validate_event(event: dict[str, Any], source: Path, line_number: int) -> None:
    missing = REQUIRED_FIELDS - event.keys()
    if missing:
        raise ValueError(f"missing fields: {sorted(missing)}")

    for field in STRING_FIELDS:
        value = event.get(field)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{field} must be a non-empty string")

    if "inputs" in event and not isinstance(event["inputs"], dict):
        raise ValueError("inputs must be a JSON object")
    if "metadata" in event and not isinstance(event["metadata"], dict):
        raise ValueError("metadata must be a JSON object")

    if "duration_ms" in event and event["duration_ms"] is not None:
        if not is_finite_non_negative_number(event["duration_ms"]):
            raise ValueError("duration_ms must be a finite non-negative number or null")

    if "token_usage" in event and event["token_usage"] is not None:
        usage = event["token_usage"]
        if not isinstance(usage, dict):
            raise ValueError("token_usage must be a JSON object or null")
        for counter_name, value in usage.items():
            if (
                not isinstance(counter_name, str)
                or not counter_name.strip()
                or not isinstance(value, int)
                or isinstance(value, bool)
                or value < 0
            ):
                raise ValueError("token_usage counters must have non-empty names and non-negative integer values")


def load_trace(path: str | Path) -> list[dict[str, Any]]:
    """Load a JSONL trace and validate its schema with line-specific errors."""
    source = Path(path)
    events: list[dict[str, Any]] = []
    try:
        with source.open("r", encoding="utf-8") as stream:
            for line_number, line in enumerate(stream, start=1):
                if not line.strip():
                    continue
                try:
                    event = json.loads(line, parse_constant=reject_json_constant)
                    if not isinstance(event, dict):
                        raise ValueError("each JSONL record must be an object")
                    _validate_event(event, source, line_number)
                    events.append(event)
                except (json.JSONDecodeError, TypeError, ValueError) as exc:
                    raise ValueError(f"invalid trace at {source}:{line_number}: {exc}") from exc
    except UnicodeDecodeError as exc:
        raise ValueError(f"invalid trace encoding in {source}: expected UTF-8 ({exc})") from exc
    return events
