from __future__ import annotations

from copy import deepcopy
from typing import Any

COMPARE_FIELDS = ("kind", "name", "inputs", "outputs", "token_usage")


def _parse_ignore_paths(ignore_paths: list[str] | None) -> list[tuple[str, ...]]:
    parsed: list[tuple[str, ...]] = []
    for path in ignore_paths or []:
        if not isinstance(path, str) or not path.strip():
            raise ValueError("ignore paths must be non-empty dotted paths")
        parts = tuple(path.split("."))
        if any(not part for part in parts):
            raise ValueError(f"invalid ignore path {path!r}: empty path segment")
        parsed.append(parts)
    return parsed


def _is_ascii_index(segment: str) -> bool:
    return segment.isascii() and segment.isdigit()


def _remove_dict_path(value: Any, parts: tuple[str, ...]) -> None:
    """Remove dict keys targeted by an ignore path without altering list indexes."""
    if not parts:
        return
    head, tail = parts[0], parts[1:]
    if isinstance(value, dict):
        if head not in value:
            return
        if not tail:
            value.pop(head, None)
        else:
            _remove_dict_path(value[head], tail)
    elif isinstance(value, list) and _is_ascii_index(head):
        index = int(head)
        if index < len(value) and tail:
            _remove_dict_path(value[index], tail)


def _ignored_list_paths(ignore_paths: list[tuple[str, ...]]) -> set[tuple[str, ...]]:
    """Return exact ignore paths targeting list elements directly."""
    return {parts for parts in ignore_paths if parts and _is_ascii_index(parts[-1])}


def _comparison_view(event: dict[str, Any], ignore_paths: list[tuple[str, ...]]) -> dict[str, Any]:
    # Copy nested values so ignored paths never mutate caller-owned events.
    view = {key: deepcopy(event.get(key)) for key in COMPARE_FIELDS}
    dict_paths = [parts for parts in ignore_paths if not _is_ascii_index(parts[-1])]
    for path in dict_paths:
        _remove_dict_path(view, path)
    return view


def _json_equal(
    left: Any,
    right: Any,
    ignored_list_paths: set[tuple[str, ...]] | None = None,
    prefix: tuple[str, ...] = (),
) -> bool:
    """Compare JSON-compatible values without equating booleans with ints."""
    if type(left) is bool or type(right) is bool:
        return type(left) is type(right) and left == right
    if isinstance(left, dict) and isinstance(right, dict):
        ignored = ignored_list_paths or set()
        left_keys = {k for k in left if prefix + (str(k),) not in ignored}
        right_keys = {k for k in right if prefix + (str(k),) not in ignored}
        return left_keys == right_keys and all(
            _json_equal(left[key], right[key], ignored_list_paths, prefix + (str(key),))
            for key in left_keys
        )
    if isinstance(left, list) and isinstance(right, list):
        if len(left) != len(right):
            return False
        ignored = ignored_list_paths or set()
        for index, (a, b) in enumerate(zip(left, right)):
            child_prefix = prefix + (str(index),)
            if child_prefix in ignored:
                continue
            if not _json_equal(a, b, ignored_list_paths, child_prefix):
                return False
        return True
    return left == right


def _changed_paths(
    expected: Any,
    actual: Any,
    path: str = "",
    ignored_list_paths: set[tuple[str, ...]] | None = None,
    prefix: tuple[str, ...] = (),
) -> list[dict[str, Any]]:
    """Return deterministic leaf-level changes between two JSON-compatible values."""
    changes: list[dict[str, Any]] = []
    if isinstance(expected, dict) and isinstance(actual, dict):
        ignored = ignored_list_paths or set()
        keys = sorted(set(expected) | set(actual), key=str)
        for key in keys:
            child_path = f"{path}.{key}" if path else str(key)
            child_prefix = prefix + (str(key),)
            if child_prefix in ignored:
                continue
            if key not in actual:
                changes.append({"path": child_path, "status": "removed", "expected": expected[key], "actual": None})
            elif key not in expected:
                changes.append({"path": child_path, "status": "added", "expected": None, "actual": actual[key]})
            else:
                changes.extend(_changed_paths(expected[key], actual[key], child_path, ignored_list_paths, child_prefix))
        return changes

    if isinstance(expected, list) and isinstance(actual, list):
        ignored = ignored_list_paths or set()
        for index in range(max(len(expected), len(actual))):
            child_path = f"{path}[{index}]" if path else f"[{index}]"
            child_prefix = prefix + (str(index),)
            if index >= len(actual):
                changes.append({"path": child_path, "status": "removed", "expected": expected[index], "actual": None})
            elif index >= len(expected):
                changes.append({"path": child_path, "status": "added", "expected": None, "actual": actual[index]})
            elif child_prefix in ignored:
                continue
            else:
                changes.extend(_changed_paths(expected[index], actual[index], child_path, ignored_list_paths, child_prefix))
        return changes

    if not _json_equal(expected, actual, ignored_list_paths, prefix):
        changes.append({"path": path or "$", "status": "changed", "expected": expected, "actual": actual})
    return changes


def diff_traces(
    expected: list[dict[str, Any]],
    actual: list[dict[str, Any]],
    ignore_paths: list[str] | None = None,
    include_paths: bool = False,
) -> list[dict[str, Any]]:
    """Compare trace behavior and optionally include nested, path-focused changes.

    Ignore paths are relative to the compared event fields (kind/name/inputs/outputs/token_usage).
    Dict fields are removed from the comparison view. List index paths (ASCII digits only) skip
    comparison only when that index exists in both lists; out-of-bounds positions on unequal
    lists remain reported as added/removed with their real values (never a synthetic sentinel).
    Missing paths have no effect. Input events are never mutated.

    Set include_paths=True to add changed_paths entries describing added, removed, or changed
    nested values on non-identical events. The default response shape is unchanged.
    """
    parsed_ignore_paths = _parse_ignore_paths(ignore_paths)
    ignored_list = _ignored_list_paths(parsed_ignore_paths)
    # Also remove dict keys inside lists when ignore path descends past a list index.
    nested_dict_paths = [
        parts for parts in parsed_ignore_paths
        if not _is_ascii_index(parts[-1])
    ]
    result: list[dict[str, Any]] = []
    for index in range(max(len(expected), len(actual))):
        left = expected[index] if index < len(expected) else None
        right = actual[index] if index < len(actual) else None
        left_view = _comparison_view(left, nested_dict_paths) if left is not None else None
        right_view = _comparison_view(right, nested_dict_paths) if right is not None else None
        if left is None:
            status = "added"
        elif right is None:
            status = "removed"
        elif _json_equal(left_view, right_view, ignored_list):
            status = "same"
        else:
            status = "changed"

        item: dict[str, Any] = {"index": index, "status": status, "expected": left_view, "actual": right_view}
        if include_paths and status != "same":
            if status == "changed":
                item["changed_paths"] = _changed_paths(left_view, right_view, ignored_list_paths=ignored_list)
            else:
                item["changed_paths"] = [{
                    "path": "$",
                    "status": status,
                    "expected": left_view,
                    "actual": right_view,
                }]
        result.append(item)
    return result
