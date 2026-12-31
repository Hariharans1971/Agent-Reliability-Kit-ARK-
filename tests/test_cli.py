import contextlib
import io
import json
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from ark import TraceRecorder
from ark.cli import main


class PolicyCliTests(unittest.TestCase):
    def _make_trace(self, folder: str, event_name: str) -> Path:
        trace = TraceRecorder("cli-test")
        trace.record("tool", event_name, inputs={}, outputs={"ok": True}, duration_ms=2)
        path = Path(folder) / "trace.jsonl"
        trace.save(path)
        return path

    def _make_policy(self, folder: str, policy: dict) -> Path:
        path = Path(folder) / "policy.json"
        path.write_text(json.dumps(policy), encoding="utf-8")
        return path

    def test_diff_cli_ignores_requested_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            left = TraceRecorder("left")
            left.record("tool", "lookup", inputs={"request_id": "req-a"}, outputs={"ok": True})
            right = TraceRecorder("right")
            right.record("tool", "lookup", inputs={"request_id": "req-b"}, outputs={"ok": True})
            expected = left.save(Path(tmp) / "expected.jsonl")
            actual = right.save(Path(tmp) / "actual.jsonl")
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                code = main([
                    "diff", str(expected), str(actual),
                    "--ignore-path", "inputs.request_id",
                ])
            self.assertEqual(code, 0)
            self.assertIn("Differences: 0", output.getvalue())

    def test_diff_cli_shows_nested_changed_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            left = TraceRecorder("left")
            left.record("llm", "answer", inputs={}, outputs={"answer": {"text": "old"}})
            right = TraceRecorder("right")
            right.record("llm", "answer", inputs={}, outputs={"answer": {"text": "new", "score": 1}})
            expected = left.save(Path(tmp) / "expected.jsonl")
            actual = right.save(Path(tmp) / "actual.jsonl")
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                code = main(["diff", str(expected), str(actual), "--show-paths"])
            self.assertEqual(code, 1)
            self.assertIn("outputs.answer.text", output.getvalue())
            self.assertIn("outputs.answer.score", output.getvalue())
            self.assertIn("ADDED", output.getvalue())

    def test_diff_cli_reports_invalid_ignore_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            trace = self._make_trace(tmp, "lookup")
            output = io.StringIO()
            with contextlib.redirect_stderr(output):
                code = main(["diff", str(trace), str(trace), "--ignore-path", "inputs..id"])
            self.assertEqual(code, 2)
            self.assertIn("empty path segment", output.getvalue())

    def test_policy_command_writes_junit_failure_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            trace = self._make_trace(tmp, "unexpected_action")
            policy = self._make_policy(tmp, {"allowed_events": ["lookup"]})
            report = Path(tmp) / "reports" / "policy.xml"
            with contextlib.redirect_stdout(io.StringIO()):
                code = main([
                    "policy", str(trace), "--policy", str(policy),
                    "--junit-xml", str(report),
                ])
            self.assertEqual(code, 1)
            self.assertTrue(report.is_file())
            root = ET.parse(report).getroot()
            self.assertEqual(root.tag, "testsuite")
            self.assertEqual(root.attrib["tests"], "1")
            self.assertEqual(root.attrib["failures"], "1")
            failure = root.find("./testcase/failure")
            self.assertIsNotNone(failure)
            self.assertIn("unexpected_action", failure.attrib["message"])
            self.assertIn("unexpected_action", failure.text or "")

    def test_junit_report_escapes_xml_special_characters(self):
        with tempfile.TemporaryDirectory() as tmp:
            trace = self._make_trace(tmp, "unexpected&action")
            policy = self._make_policy(tmp, {"allowed_events": ["lookup"]})
            report = Path(tmp) / "reports" / "policy.xml"
            with contextlib.redirect_stdout(io.StringIO()):
                code = main([
                    "policy", str(trace), "--policy", str(policy),
                    "--junit-xml", str(report),
                ])
            self.assertEqual(code, 1)
            root = ET.parse(report).getroot()
            failure = root.find("./testcase/failure")
            self.assertIsNotNone(failure)
            self.assertIn("unexpected&action", failure.attrib["message"])
            self.assertIn("unexpected&action", failure.text or "")

    def test_junit_report_path_error_returns_two(self):
        with tempfile.TemporaryDirectory() as tmp:
            trace = self._make_trace(tmp, "lookup")
            policy = self._make_policy(tmp, {"allowed_events": ["lookup"]})
            with contextlib.redirect_stderr(io.StringIO()):
                code = main([
                    "policy", str(trace), "--policy", str(policy),
                    "--junit-xml", tmp,
                ])
            self.assertEqual(code, 2)

    def test_evaluate_command_writes_junit_success_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            trace = self._make_trace(tmp, "lookup")
            report = Path(tmp) / "evaluate.xml"
            with contextlib.redirect_stdout(io.StringIO()):
                code = main([
                    "evaluate", str(trace), "--min-steps", "1",
                    "--require", "lookup", "--junit-xml", str(report),
                ])
            self.assertEqual(code, 0)
            root = ET.parse(report).getroot()
            self.assertEqual(root.attrib["failures"], "0")
            self.assertEqual(root.attrib["tests"], "2")

    def test_inspect_does_not_double_count_aggregate_tokens(self):
        with tempfile.TemporaryDirectory() as tmp:
            trace = TraceRecorder("inspect-test")
            trace.record(
                "llm",
                "completion",
                inputs={},
                outputs={"ok": True},
                token_usage={"input_tokens": 10, "output_tokens": 5, "total_tokens": 15},
            )
            path = trace.save(Path(tmp) / "trace.jsonl")
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                code = main(["inspect", str(path)])
            self.assertEqual(code, 0)
            self.assertIn("Recorded tokens: 15", output.getvalue())

    def test_policy_command_returns_zero_for_allowed_trace(self):
        with tempfile.TemporaryDirectory() as tmp:
            trace = self._make_trace(tmp, "lookup")
            policy = self._make_policy(tmp, {"allowed_events": ["lookup"]})
            with contextlib.redirect_stdout(io.StringIO()):
                code = main(["policy", str(trace), "--policy", str(policy)])
            self.assertEqual(code, 0)

    def test_policy_command_returns_one_for_allowlist_violation(self):
        with tempfile.TemporaryDirectory() as tmp:
            trace = self._make_trace(tmp, "unexpected_action")
            policy = self._make_policy(tmp, {"allowed_events": ["lookup"]})
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                code = main(["policy", str(trace), "--policy", str(policy)])
            self.assertEqual(code, 1)
            self.assertIn("unexpected_action", output.getvalue())

    def test_policy_command_returns_two_for_invalid_policy(self):
        with tempfile.TemporaryDirectory() as tmp:
            trace = self._make_trace(tmp, "lookup")
            policy = self._make_policy(tmp, {"unknown_rule": True})
            with contextlib.redirect_stderr(io.StringIO()):
                code = main(["policy", str(trace), "--policy", str(policy)])
            self.assertEqual(code, 2)

    def test_version_flag_outputs_package_version(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), self.assertRaises(SystemExit) as ctx:
            main(["--version"])
        self.assertEqual(ctx.exception.code, 0)
        self.assertEqual(output.getvalue().strip(), "ark 0.1.0")

    def test_inspect_json_outputs_summary_object(self):
        with tempfile.TemporaryDirectory() as tmp:
            trace = TraceRecorder("inspect-json-test")
            trace.record(
                "llm",
                "completion",
                inputs={},
                outputs={"ok": True},
                duration_ms=12.5,
                token_usage={"input_tokens": 10, "output_tokens": 5, "total_tokens": 15},
            )
            path = trace.save(Path(tmp) / "trace.jsonl")
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                code = main(["inspect", str(path), "--json"])
            self.assertEqual(code, 0)
            payload = json.loads(output.getvalue())
            self.assertEqual(payload["events"], 1)
            self.assertEqual(payload["kinds"], {"llm": 1})
            self.assertEqual(payload["duration_ms"], 12.5)
            self.assertEqual(payload["tokens"], 15)

    def test_inspect_json_preserves_submillisecond_duration_precision(self):
        # L2
        with tempfile.TemporaryDirectory() as tmp:
            trace = TraceRecorder("precision")
            trace.record("tool", "fast", duration_ms=0.004)
            path = trace.save(Path(tmp) / "trace.jsonl")
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                code = main(["inspect", str(path), "--json"])
            self.assertEqual(code, 0)
            payload = json.loads(output.getvalue())
            self.assertEqual(payload["duration_ms"], 0.004)
            self.assertIsInstance(payload["duration_ms"], float)

    def test_evaluate_rejects_empty_require_name_with_exit_two(self):
        # L3
        with tempfile.TemporaryDirectory() as tmp:
            trace = self._make_trace(tmp, "lookup")
            with contextlib.redirect_stderr(io.StringIO()):
                code = main(["evaluate", str(trace), "--require", ""])
            self.assertEqual(code, 2)

    def test_cli_preserves_exit_codes_on_cp1252_stdout_with_unicode_events(self):
        # H1: simulate narrow Windows cp1252 stdout across all four subcommands.
        with tempfile.TemporaryDirectory() as tmp:
            trace_a = self._make_trace(tmp, "日本語🚀")
            trace_b_rec = TraceRecorder("cli-b")
            trace_b_rec.record("tool", "other", inputs={}, outputs={"ok": True}, duration_ms=2)
            trace_b = trace_b_rec.save(Path(tmp) / "trace_b.jsonl")
            policy = self._make_policy(tmp, {"allowed_events": ["lookup"]})

            cases = [
                (["inspect", str(trace_a)], 0),
                (["diff", str(trace_a), str(trace_b)], 1),
                (["evaluate", str(trace_a), "--min-steps", "5"], 1),
                (["policy", str(trace_a), "--policy", str(policy)], 1),
            ]
            for argv, expected_code in cases:
                buf = io.BytesIO()
                stream = io.TextIOWrapper(buf, encoding="cp1252", errors="strict")
                with self.subTest(argv=argv), contextlib.redirect_stdout(stream):
                    code = main(argv)
                    stream.flush()
                self.assertEqual(code, expected_code)

    def test_cli_returns_two_and_path_for_invalid_utf8_trace(self):
        # R-M3
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "corrupt.jsonl"
            bad.write_bytes(b"\xff\xfe\x00\x00")
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                code = main(["inspect", str(bad)])
            self.assertEqual(code, 2)
            self.assertIn(str(bad), err.getvalue())
            self.assertIn("UTF-8", err.getvalue())


if __name__ == "__main__":
    unittest.main()
