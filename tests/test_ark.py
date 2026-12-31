import tempfile
import unittest
from pathlib import Path

from ark import TraceRecorder, diff_traces, evaluate_trace, load_trace, redact


class ARKTests(unittest.TestCase):
    def test_record_save_load_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            trace = TraceRecorder("unit-test", tags={"env": "test"})
            trace.record("tool", "lookup", {"id": 7}, {"ok": True}, duration_ms=4)
            target = trace.save(Path(tmp) / "nested" / "trace.jsonl")
            loaded = load_trace(target)
            self.assertEqual(len(loaded), 1)
            self.assertEqual(loaded[0]["name"], "lookup")
            self.assertEqual(loaded[0]["outputs"], {"ok": True})

    def test_empty_names_and_negative_duration_rejected(self):
        trace = TraceRecorder("unit-test")
        with self.assertRaises(ValueError):
            trace.record("", "lookup")
        with self.assertRaises(ValueError):
            trace.record("tool", "lookup", duration_ms=-1)

    def test_diff_ignores_ids_and_timestamps(self):
        a = [{"event_id": "1", "run_id": "a", "timestamp": "t1", "kind": "tool", "name": "lookup", "inputs": {"id": 1}, "outputs": {"ok": True}, "token_usage": {}}]
        b = [{"event_id": "2", "run_id": "b", "timestamp": "t2", "kind": "tool", "name": "lookup", "inputs": {"id": 1}, "outputs": {"ok": True}, "token_usage": {}}]
        self.assertEqual(diff_traces(a, b)[0]["status"], "same")

    def test_diff_detects_output_change_and_extra_event(self):
        a = [{"kind": "tool", "name": "lookup", "inputs": {}, "outputs": {"ok": True}}]
        b = [{"kind": "tool", "name": "lookup", "inputs": {}, "outputs": {"ok": False}}, {"kind": "response", "name": "reply"}]
        self.assertEqual([item["status"] for item in diff_traces(a, b)], ["changed", "added"])

    def test_diff_ignores_nested_request_id_without_mutating_input(self):
        expected = [{
            "kind": "tool", "name": "lookup",
            "inputs": {"request_id": "req-a", "customer": {"id": 7}},
            "outputs": {"ok": True},
        }]
        actual = [{
            "kind": "tool", "name": "lookup",
            "inputs": {"request_id": "req-b", "customer": {"id": 7}},
            "outputs": {"ok": True},
        }]
        result = diff_traces(expected, actual, ignore_paths=["inputs.request_id"])
        self.assertEqual(result[0]["status"], "same")
        self.assertEqual(expected[0]["inputs"]["request_id"], "req-a")
        self.assertEqual(actual[0]["inputs"]["request_id"], "req-b")

    def test_diff_ignores_list_index_path(self):
        expected = [{
            "kind": "llm", "name": "completion", "inputs": {},
            "outputs": {"messages": [{"trace_id": "a", "text": "hello"}]},
        }]
        actual = [{
            "kind": "llm", "name": "completion", "inputs": {},
            "outputs": {"messages": [{"trace_id": "b", "text": "hello"}]},
        }]
        result = diff_traces(expected, actual, ignore_paths=["outputs.messages.0.trace_id"])
        self.assertEqual(result[0]["status"], "same")

    def test_diff_reports_nested_changed_added_removed_and_list_paths(self):
        expected = [{
            "kind": "llm",
            "name": "answer",
            "inputs": {},
            "outputs": {
                "answer": {"text": "old", "source": "docs"},
                "messages": [{"id": "a"}, {"id": "b"}],
            },
        }]
        actual = [{
            "kind": "llm",
            "name": "answer",
            "inputs": {},
            "outputs": {
                "answer": {"text": "new", "confidence": 0.9},
                "messages": [{"id": "a"}, {"id": "c"}, {"id": "d"}],
            },
        }]
        result = diff_traces(expected, actual, include_paths=True)[0]
        self.assertEqual(result["status"], "changed")
        changes = {item["path"]: item["status"] for item in result["changed_paths"]}
        self.assertEqual(changes["outputs.answer.text"], "changed")
        self.assertEqual(changes["outputs.answer.source"], "removed")
        self.assertEqual(changes["outputs.answer.confidence"], "added")
        self.assertEqual(changes["outputs.messages[1].id"], "changed")
        self.assertEqual(changes["outputs.messages[2]"], "added")

    def test_diff_changed_paths_respect_ignore_paths(self):
        expected = [{
            "kind": "tool", "name": "lookup",
            "inputs": {"request_id": "a"},
            "outputs": {"answer": "old"},
        }]
        actual = [{
            "kind": "tool", "name": "lookup",
            "inputs": {"request_id": "b"},
            "outputs": {"answer": "new"},
        }]
        result = diff_traces(
            expected, actual,
            ignore_paths=["inputs.request_id"],
            include_paths=True,
        )[0]
        paths = [item["path"] for item in result["changed_paths"]]
        self.assertEqual(paths, ["outputs.answer"])

    def test_diff_does_not_add_changed_paths_by_default(self):
        result = diff_traces(
            [{"kind": "tool", "name": "x", "outputs": {"ok": True}}],
            [{"kind": "tool", "name": "x", "outputs": {"ok": False}}],
        )[0]
        self.assertNotIn("changed_paths", result)

    def test_diff_rejects_empty_ignore_path(self):
        with self.assertRaisesRegex(ValueError, "non-empty dotted paths"):
            diff_traces([], [], ignore_paths=[""])

    def test_trace_loader_rejects_invalid_optional_field_types(self):
        valid = {
            "event_id": "evt-1",
            "run_id": "run-1",
            "timestamp": "2026-01-01T00:00:00+00:00",
            "kind": "tool",
            "name": "lookup",
            "inputs": {},
            "outputs": {},
            "duration_ms": 2,
            "token_usage": {"total_tokens": 3},
            "metadata": {},
        }
        invalid_updates = [
            ({"name": ""}, "name must be a non-empty string"),
            ({"inputs": []}, "inputs must be a JSON object"),
            ({"metadata": []}, "metadata must be a JSON object"),
            ({"duration_ms": -1}, "duration_ms must be a finite non-negative number"),
            ({"duration_ms": True}, "duration_ms must be a finite non-negative number"),
            ({"token_usage": "many"}, "token_usage must be a JSON object"),
            ({"token_usage": {"total_tokens": -1}}, "token_usage counters"),
            ({"token_usage": {"total_tokens": 1.5}}, "token_usage counters"),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "invalid-events.jsonl"
            for changes, expected_message in invalid_updates:
                event = {**valid, **changes}
                target.write_text(__import__("json").dumps(event) + "\n", encoding="utf-8")
                with self.subTest(changes=changes), self.assertRaisesRegex(
                    ValueError, expected_message
                ):
                    load_trace(target)

    def test_trace_loader_validates_second_line_with_line_number(self):
        valid = {
            "event_id": "evt-1",
            "run_id": "run-1",
            "timestamp": "2026-01-01T00:00:00+00:00",
            "kind": "tool",
            "name": "lookup",
        }
        invalid = {**valid, "duration_ms": float("inf")}
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "trace.jsonl"
            target.write_text(
                __import__("json").dumps(valid) + "\n" + __import__("json").dumps(invalid) + "\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ValueError, ":2:"):
                load_trace(target)

    def test_evaluation_required_event(self):
        results = evaluate_trace([{"name": "lookup"}], min_steps=1, required_names=["lookup", "refund"])
        self.assertTrue(results[0]["passed"])
        self.assertTrue(results[1]["passed"])
        self.assertFalse(results[2]["passed"])

    def test_nested_redaction(self):
        value = {"api_key": "secret", "user": {"email": "x@example.com", "name": "Ada"}}
        self.assertEqual(redact(value), {"api_key": "[REDACTED]", "user": {"email": "[REDACTED]", "name": "Ada"}})

    def test_offline_trace_viewer_has_no_remote_runtime_dependencies(self):
        viewer = Path(__file__).resolve().parents[1] / "examples" / "trace-viewer.html"
        html = viewer.read_text(encoding="utf-8")
        self.assertIn('id="fileInput"', html)
        self.assertIn("Load sample trace", html)
        self.assertIn("Local processing by design", html)
        self.assertIn("textContent", html)
        for forbidden in ("<script src=", "fetch(", "XMLHttpRequest", "WebSocket(", "EventSource(", ".innerHTML"):
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden.lower(), html.lower())

    def test_marketplace_metadata_and_release_bundle_are_prepared(self):
        root = Path(__file__).resolve().parents[1]
        action = (root / "action.yml").read_text(encoding="utf-8")
        release_workflow = (root / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
        release_notes = root / "docs" / "releases" / "v0.1.0.md"
        project_metadata = (root / "pyproject.toml").read_text(encoding="utf-8")
        release_checklist = (root / "docs" / "RELEASING.md").read_text(encoding="utf-8")

        self.assertIn("branding:", action)
        self.assertIn("  icon: shield", action)
        self.assertIn("  color: blue", action)
        metadata_files = sorted(
            path.relative_to(root).as_posix()
            for path in root.rglob("action.yml")
            if ".git" not in path.parts
        ) + sorted(
            path.relative_to(root).as_posix()
            for path in root.rglob("action.yaml")
            if ".git" not in path.parts
        )
        self.assertEqual(metadata_files, ["action.yml"])
        self.assertRegex(project_metadata, r'(?m)^version = "0\.1\.0"$')
        self.assertTrue(release_notes.is_file())
        self.assertIn("GitHub Marketplace publication", release_checklist)
        self.assertIn("workflow_dispatch:", release_workflow)
        self.assertIn('"docs/releases/v0.1.0.md"', release_workflow)
        self.assertIn("inputs.version || '0.1.0'", release_workflow)
        self.assertIn('"$GITHUB_EVENT_NAME" = "push"', release_workflow)
        self.assertNotIn("import tomllib", release_workflow)
        self.assertIn("version_match = re.search", release_workflow)
        self.assertIn("python -m build --sdist --wheel", release_workflow)
        self.assertIn("sha256sum *.whl *.tar.gz > SHA256SUMS", release_workflow)
        self.assertIn("gh release create", release_workflow)
        self.assertIn('gh release view "$tag"', release_workflow)
        self.assertIn("--draft", release_workflow)
        self.assertIn("--prerelease", release_workflow)

    def test_invalid_jsonl_has_line_number(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "bad.jsonl"
            target.write_text('not-json\n', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, ":1:"):
                load_trace(target)

    def test_recorder_rejects_bool_non_finite_and_invalid_types(self):
        trace = TraceRecorder("unit-test")
        for kwargs in (
            {"kind": 123, "name": "lookup"},
            {"kind": "tool", "name": None},
            {"kind": "tool", "name": "lookup", "duration_ms": True},
            {"kind": "tool", "name": "lookup", "duration_ms": float("nan")},
            {"kind": "tool", "name": "lookup", "duration_ms": float("inf")},
            {"kind": "tool", "name": "lookup", "token_usage": {"total_tokens": True}},
            {"kind": "tool", "name": "lookup", "token_usage": {"": 1}},
            {"kind": "tool", "name": "lookup", "inputs": ["not-a-dict"]},
            {"kind": "tool", "name": "lookup", "metadata": "not-a-dict"},
            {"kind": "tool", "name": "lookup", "outputs": {"score": float("nan")}},
        ):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                trace.record(**kwargs)

    def test_diff_distinguishes_booleans_from_integers(self):
        expected = [{"kind": "tool", "name": "check", "inputs": {}, "outputs": {"ok": True}}]
        actual = [{"kind": "tool", "name": "check", "inputs": {}, "outputs": {"ok": 1}}]
        result = diff_traces(expected, actual, include_paths=True)[0]
        self.assertEqual(result["status"], "changed")
        self.assertEqual(result["changed_paths"][0]["path"], "outputs.ok")
        self.assertEqual(result["changed_paths"][0]["status"], "changed")

    def test_evaluate_trace_rejects_negative_min_steps_and_non_dict_events(self):
        with self.assertRaisesRegex(ValueError, "non-negative integer"):
            evaluate_trace([], min_steps=-1)
        with self.assertRaisesRegex(ValueError, "must be a dictionary"):
            evaluate_trace(["bad"], min_steps=1)  # type: ignore[list-item]

    def test_license_contains_complete_mit_text_and_py_typed_exists(self):
        root = Path(__file__).resolve().parents[1]
        license_text = " ".join((root / "LICENSE").read_text(encoding="utf-8").split())
        self.assertIn("MIT License", license_text)
        self.assertIn("Copyright (c) 2026 Hariharan S.", license_text)
        self.assertIn("IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE", license_text)
        self.assertTrue((root / "ark" / "py.typed").is_file())

    def test_recorder_rejects_mixed_keys_bad_tags_and_huge_duration(self):
        # H2: mixed dict keys fail at record() time (matching save()'s sort_keys=True)
        trace = TraceRecorder("mixed")
        with self.assertRaisesRegex(ValueError, "not strictly JSON-serializable"):
            trace.record("tool", "t", outputs={1: "a", "b": 2})
        # L5: invalid tags rejected at initialization
        with self.assertRaisesRegex(ValueError, "not strictly JSON-serializable"):
            TraceRecorder("bad-tags", tags={"bad": float("nan")})
        # M6: huge int duration_ms raises ValueError, not OverflowError
        with self.assertRaisesRegex(ValueError, "finite non-negative number"):
            trace.record("tool", "huge", duration_ms=10**400)

    def test_recorder_isolates_snapshots_from_caller_mutation(self):
        # H3: post-record mutation of tags, inputs, outputs, metadata, token_usage does not leak
        tags = {"env": "dev"}
        inputs = {"nested": {"id": 1}}
        outputs = {"items": [1, 2]}
        meta = {"extra": ["a"]}
        usage = {"total_tokens": 5}
        trace = TraceRecorder("iso", tags=tags)
        returned = trace.record("tool", "step", inputs=inputs, outputs=outputs, token_usage=usage, metadata=meta)
        tags["env"] = "mutated"
        inputs["nested"]["id"] = 99
        outputs["items"].append(3)
        meta["extra"].append("b")
        usage["total_tokens"] = 999
        returned["outputs"]["items"].append(4)
        self.assertEqual(trace.tags, {"env": "dev"})
        self.assertEqual(trace.events[0]["inputs"], {"nested": {"id": 1}})
        self.assertEqual(trace.events[0]["outputs"], {"items": [1, 2]})
        self.assertEqual(trace.events[0]["metadata"]["tags"], {"env": "dev"})
        self.assertEqual(trace.events[0]["metadata"]["extra"], ["a"])
        self.assertEqual(trace.events[0]["token_usage"], {"total_tokens": 5})

    def test_recorder_save_is_atomic_and_preserves_existing_file_on_failure(self):
        # H3: failed save must neither corrupt existing file nor create partial new file or leftover .tmp
        with tempfile.TemporaryDirectory() as tmp:
            existing = Path(tmp) / "existing.jsonl"
            existing.write_text("ORIGINAL-CONTENT\n", encoding="utf-8")
            missing = Path(tmp) / "new.jsonl"

            trace = TraceRecorder("atomic")
            trace.record("tool", "ok", outputs={"ok": True})
            # Force save failure after a valid first event
            trace.events.append({"event_id": "2", "run_id": "r", "timestamp": "t", "kind": "tool", "name": "bad", "outputs": {"x": float("nan")}})

            with self.assertRaises(ValueError):
                trace.save(existing)
            self.assertEqual(existing.read_text(encoding="utf-8"), "ORIGINAL-CONTENT\n")

            with self.assertRaises(ValueError):
                trace.save(missing)
            self.assertFalse(missing.exists())
            self.assertEqual(list(Path(tmp).glob("*.tmp")), [])

    def test_load_trace_rejects_nan_and_infinity_constants(self):
        # H4: strict RFC 8259 JSON parsing across NaN, Infinity, -Infinity
        base = '"event_id":"1","run_id":"1","timestamp":"t","kind":"tool","name":"x"'
        for token in ("NaN", "Infinity", "-Infinity"):
            with tempfile.TemporaryDirectory() as tmp:
                target = Path(tmp) / "bad.jsonl"
                target.write_text("{" + base + f',"outputs":{{"v":{token}}}' + "}\n", encoding="utf-8")
                with self.subTest(token=token), self.assertRaisesRegex(ValueError, f":1:.*{token}"):
                    load_trace(target)

    def test_load_trace_reports_path_on_invalid_utf8_and_loads_valid_utf8(self):
        # R-M3
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "invalid-utf8.jsonl"
            bad.write_bytes(b"\xff\xfe\x00\x00")
            with self.assertRaises(ValueError) as ctx:
                load_trace(bad)
            self.assertIn(str(bad), str(ctx.exception))
            self.assertIn("UTF-8", str(ctx.exception))
            self.assertIsInstance(ctx.exception.__cause__, UnicodeDecodeError)

            good = Path(tmp) / "valid-utf8.jsonl"
            rec = {"event_id": "1", "run_id": "r", "timestamp": "t", "kind": "tool", "name": "日本語🚀"}
            good.write_text(__import__("json").dumps(rec, ensure_ascii=False) + "\n", encoding="utf-8")
            self.assertEqual(load_trace(good)[0]["name"], "日本語🚀")

    def test_diff_handles_unicode_digits_and_no_sentinel_leak(self):
        # M1: Unicode digits must not crash _is_ascii_index / int()
        result = diff_traces(
            [{"kind": "tool", "name": "x", "outputs": {"items": [1, 2]}}],
            [{"kind": "tool", "name": "x", "outputs": {"items": [1, 2]}}],
            ignore_paths=["outputs.items.²"],
        )
        self.assertEqual(result[0]["status"], "same")

        # M2: ignoring out-of-bounds index on unequal list must not leak synthetic sentinel
        unequal = diff_traces(
            [{"kind": "tool", "name": "x", "outputs": {"items": ["a"]}}],
            [{"kind": "tool", "name": "x", "outputs": {"items": ["a", "b"]}}],
            ignore_paths=["outputs.items.1"],
            include_paths=True,
        )[0]
        self.assertEqual(unequal["status"], "changed")
        self.assertEqual(unequal["changed_paths"][0]["actual"], "b")
        self.assertNotIn("ARK:IGNORED", str(unequal))

        # Paired list-index ignore still reports "same" without any sentinel
        paired = diff_traces(
            [{"kind": "tool", "name": "x", "outputs": {"items": ["a", "secret-1"]}}],
            [{"kind": "tool", "name": "x", "outputs": {"items": ["a", "secret-2"]}}],
            ignore_paths=["outputs.items.1"],
        )[0]
        self.assertEqual(paired["status"], "same")

    def test_diff_ignores_numeric_dict_key_without_leaking(self):
        res = diff_traces(
            [{"kind": "tool", "name": "x", "outputs": {"1": "old", "keep": "v"}}],
            [{"kind": "tool", "name": "x", "outputs": {"1": "new", "keep": "v"}}],
            ignore_paths=["outputs.1"],
        )[0]
        self.assertEqual(res["status"], "same")

    def test_redact_respects_explicit_empty_sensitive_keys(self):
        # L4: explicit empty set disables default key redaction instead of falling back
        data = {"api_key": "not-redacted"}
        self.assertEqual(redact(data, sensitive_keys=set()), {"api_key": "not-redacted"})
        self.assertEqual(redact(data), {"api_key": "[REDACTED]"})

    def test_evaluate_trace_rejects_empty_required_event_name(self):
        # L3
        with self.assertRaisesRegex(ValueError, "non-empty strings"):
            evaluate_trace([{"name": "ok"}], required_names=[""])

    def test_action_pins_setup_python_sha_and_guards_leading_dash(self):
        # M8
        root = Path(__file__).resolve().parents[1]
        action = (root / "action.yml").read_text(encoding="utf-8")
        self.assertIn("actions/setup-python@6d4fd22b20465ccc0f7354476588e8df7c9ca0e0", action)
        self.assertIn('""|-*)', action)


if __name__ == "__main__":
    unittest.main()
