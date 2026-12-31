from __future__ import annotations

import copy
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from .io import is_finite_non_negative_number


def _dump_strict_json(value: Any) -> str:
    """Serialize using the exact strict JSON options required on disk."""
    try:
        return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"value is not strictly JSON-serializable: {exc}") from exc


class TraceRecorder:
    """Collect events for one agent run and persist them as JSON Lines."""

    def __init__(self, name: str, tags: dict[str, str] | None = None):
        if not isinstance(name, str) or not name.strip():
            raise ValueError("run name must be a non-empty string")
        if tags is not None and not isinstance(tags, dict):
            raise ValueError("tags must be a dictionary or None")
        copied_tags = copy.deepcopy(tags) if tags is not None else {}
        _dump_strict_json(copied_tags)
        self.name = name
        self.run_id = str(uuid4())
        self.tags = copied_tags
        self.events: list[dict[str, Any]] = []

    def record(
        self,
        kind: str,
        name: str,
        inputs: dict[str, Any] | None = None,
        outputs: Any = None,
        duration_ms: float | None = None,
        token_usage: dict[str, int] | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if not isinstance(kind, str) or not kind.strip():
            raise ValueError("kind must be a non-empty string")
        if not isinstance(name, str) or not name.strip():
            raise ValueError("name must be a non-empty string")
        if inputs is not None and not isinstance(inputs, dict):
            raise ValueError("inputs must be a dictionary or None")
        if metadata is not None and not isinstance(metadata, dict):
            raise ValueError("metadata must be a dictionary or None")
        if duration_ms is not None and not is_finite_non_negative_number(duration_ms):
            raise ValueError("duration_ms must be a finite non-negative number or None")
        if token_usage is not None:
            if not isinstance(token_usage, dict):
                raise ValueError("token_usage must be a dictionary or None")
            for counter_name, value in token_usage.items():
                if (
                    not isinstance(counter_name, str)
                    or not counter_name.strip()
                    or not isinstance(value, int)
                    or isinstance(value, bool)
                    or value < 0
                ):
                    raise ValueError(
                        "token usage counters must have non-empty names and non-negative integer values"
                    )
        event = {
            "event_id": str(uuid4()),
            "run_id": self.run_id,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "kind": kind,
            "name": name,
            "inputs": copy.deepcopy(inputs) if inputs is not None else {},
            "outputs": copy.deepcopy(outputs),
            "duration_ms": duration_ms,
            "token_usage": copy.deepcopy(token_usage) if token_usage is not None else {},
            "metadata": {
                "run_name": self.name,
                "tags": copy.deepcopy(self.tags),
                **(copy.deepcopy(metadata) if metadata is not None else {}),
            },
        }
        # Validate with the exact same options used by save().
        _dump_strict_json(event)
        self.events.append(event)
        return copy.deepcopy(event)

    def save(self, path: str | Path) -> Path:
        """Atomically write one JSON event per line and return the destination path."""
        target = Path(path)
        serialized = [_dump_strict_json(event) + "\n" for event in self.events]
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                newline="\n",
                dir=target.parent,
                prefix=f".{target.name}.",
                suffix=".tmp",
                delete=False,
            ) as stream:
                tmp_path = Path(stream.name)
                stream.writelines(serialized)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(tmp_path, target)
            tmp_path = None
        finally:
            if tmp_path is not None:
                tmp_path.unlink(missing_ok=True)
        return target
