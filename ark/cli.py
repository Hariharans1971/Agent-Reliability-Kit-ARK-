from __future__ import annotations

import argparse
import json
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

from . import __version__
from .diff import diff_traces
from .evaluate import evaluate_trace
from .io import load_trace
from .policy import count_event_tokens, evaluate_policy, load_policy


def _safe_print(text: str, stream=None) -> None:
    """Write text to stdout/stderr without raising UnicodeEncodeError on narrow encodings."""
    target = sys.stdout if stream is None else stream
    try:
        target.write(text + "\n")
    except UnicodeEncodeError:
        encoding = getattr(target, "encoding", None) or "ascii"
        safe_text = text.encode(encoding, errors="backslashreplace").decode(encoding)
        target.write(safe_text + "\n")


def _print_results(results: list[dict], as_json: bool = False) -> bool:
    if as_json:
        _safe_print(json.dumps(results, indent=2))
    else:
        for item in results:
            _safe_print(f"[{'PASS' if item['passed'] else 'FAIL'}] {item['name']}: {item['message']}")
    return all(item["passed"] for item in results)


def _write_junit_xml(results: list[dict], destination: str, suite_name: str) -> None:
    """Write one JUnit testcase per policy/evaluation check."""
    failures = sum(not item["passed"] for item in results)
    suite = ET.Element(
        "testsuite",
        {
            "name": suite_name,
            "tests": str(len(results)),
            "failures": str(failures),
            "errors": "0",
            "skipped": "0",
        },
    )
    for result in results:
        testcase = ET.SubElement(
            suite,
            "testcase",
            {"name": str(result["name"]), "classname": "ark"},
        )
        if not result["passed"]:
            failure = ET.SubElement(testcase, "failure", {"message": str(result["message"])})
            failure.text = str(result["message"])
    path = Path(destination)
    path.parent.mkdir(parents=True, exist_ok=True)
    ET.ElementTree(suite).write(path, encoding="utf-8", xml_declaration=True)


def _report_results(
    results: list[dict],
    as_json: bool = False,
    junit_xml: str | None = None,
    suite_name: str = "ark",
) -> bool:
    if junit_xml:
        _write_junit_xml(results, junit_xml, suite_name)
    return _print_results(results, as_json)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="ark",
        description="Inspect and regression-test AI-agent JSONL traces.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    inspect_parser = sub.add_parser("inspect", help="summarize a trace")
    inspect_parser.add_argument("trace")
    inspect_parser.add_argument("--json", action="store_true", help="output JSON summary")

    diff_parser = sub.add_parser("diff", help="compare two traces")
    diff_parser.add_argument("expected")
    diff_parser.add_argument("actual")
    diff_parser.add_argument(
        "--ignore-path",
        action="append",
        default=[],
        help="ignore a dotted path in compared event fields; repeat for multiple paths",
    )
    diff_parser.add_argument(
        "--show-paths",
        action="store_true",
        help="show added, removed, and changed nested JSON paths for each changed event",
    )

    eval_parser = sub.add_parser("evaluate", help="run basic deterministic checks")
    eval_parser.add_argument("trace")
    eval_parser.add_argument("--min-steps", type=int, default=1)
    eval_parser.add_argument("--require", action="append", default=[])
    eval_parser.add_argument("--json", action="store_true", help="output JSON results")
    eval_parser.add_argument("--junit-xml", help="write a JUnit XML report to this path")

    policy_parser = sub.add_parser("policy", help="enforce a JSON policy contract against a trace")
    policy_parser.add_argument("trace")
    policy_parser.add_argument("--policy", dest="policy_file", required=True)
    policy_parser.add_argument("--json", action="store_true", help="output JSON results")
    policy_parser.add_argument("--junit-xml", help="write a JUnit XML report to this path")

    args = parser.parse_args(argv)
    try:
        if args.command == "inspect":
            events = load_trace(args.trace)
            kinds = dict(Counter(event.get("kind", "unknown") for event in events))
            duration = float(sum(event.get("duration_ms") or 0 for event in events))
            tokens = sum(
                count_event_tokens(event, index) or 0
                for index, event in enumerate(events)
            )
            if args.json:
                _safe_print(
                    json.dumps(
                        {
                            "trace": args.trace,
                            "events": len(events),
                            "kinds": kinds,
                            "duration_ms": duration,
                            "tokens": tokens,
                        },
                        indent=2,
                    )
                )
            else:
                _safe_print(f"Trace: {args.trace}\nEvents: {len(events)}\nKinds: {kinds}")
                _safe_print(f"Recorded duration: {duration:.2f} ms\nRecorded tokens: {tokens}")
            return 0

        if args.command == "diff":
            differences = [
                item for item in diff_traces(
                    load_trace(args.expected),
                    load_trace(args.actual),
                    ignore_paths=args.ignore_path,
                    include_paths=args.show_paths,
                )
                if item["status"] != "same"
            ]
            _safe_print(f"Differences: {len(differences)}")
            for item in differences:
                _safe_print(f"\n[{item['status'].upper()}] event index {item['index']}")
                if args.show_paths:
                    for change in item.get("changed_paths", []):
                        expected_value = json.dumps(change["expected"], sort_keys=True)
                        actual_value = json.dumps(change["actual"], sort_keys=True)
                        _safe_print(
                            f"  {change['status'].upper():7} {change['path']}: "
                            f"{expected_value} -> {actual_value}"
                        )
                else:
                    _safe_print("expected: " + json.dumps(item["expected"], sort_keys=True))
                    _safe_print("actual:   " + json.dumps(item["actual"], sort_keys=True))
            return 1 if differences else 0

        if args.command == "evaluate":
            if args.min_steps < 0:
                _safe_print("--min-steps must be >= 0", sys.stderr)
                return 2
            results = evaluate_trace(load_trace(args.trace), args.min_steps, args.require)
            return 0 if _report_results(results, args.json, args.junit_xml, "ark evaluate") else 1

        results = evaluate_policy(load_trace(args.trace), load_policy(args.policy_file))
        return 0 if _report_results(results, args.json, args.junit_xml, "ark policy") else 1
    except (OSError, ValueError) as exc:
        _safe_print(f"ark: {exc}", sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
