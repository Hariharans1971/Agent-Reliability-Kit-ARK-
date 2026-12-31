# Troubleshooting

Common errors and practical fixes when installing, running, or integrating Agent Reliability Kit (ARK).

## Installation & PATH issues

### `ark` is not recognized after installing
Your virtual environment may not be activated, or your Python Scripts directory is not on `PATH`.

- **Windows PowerShell:** `.\.venv\Scripts\Activate.ps1` (or invoke `python -m ark inspect ...`)
- **macOS / Linux:** `source .venv/bin/activate` (or invoke `python -m ark inspect ...`)
- Verify the installed version: `ark --version` (or `python -m ark --version`).

### `python` runs an unexpected version
ARK requires **Python 3.10+**. Check with `python --version`. On systems with multiple Python installations, create the venv with the explicit interpreter (for example, `python3.12 -m venv .venv` or `py -3.12 -m venv .venv`).

## Exit codes

| Exit code | Meaning |
| :---: | :--- |
| `0` | All configured checks passed (or `diff` found no behavioral differences). |
| `1` | A policy/evaluation check failed, or `diff` found behavioral differences. |
| `2` | Invalid CLI input, unreadable file, invalid policy JSON, or malformed trace record. |

## Trace & recorder validation errors (exit code `2`)

### `invalid trace at <file>:<line>: missing fields`
Every JSONL line must be a JSON object containing at least `event_id`, `run_id`, `timestamp`, `kind`, and `name` as non-empty strings. See [TRACE_FORMAT.md](TRACE_FORMAT.md).

### `duration_ms must be a finite non-negative number or null`
Booleans (`true`/`false`), negative values, `NaN`, and `Infinity` are rejected. Use `null` (`None` in Python) when duration is unavailable.

### `token_usage counters must have non-empty names and non-negative integer values`
Floats, booleans, negative counts, and empty keys are rejected. Prefer integer counts such as `{"input_tokens": 120, "output_tokens": 30, "total_tokens": 150}`.

### `Out of range float values are not JSON compliant`
`TraceRecorder.record(...)` encodes with `allow_nan=False` so traces stay valid RFC 8259 JSON. Replace `float("nan")` or `float("inf")` values before recording.

## Policy failures (exit code `1`)

### `duration_coverage` or `max_duration:...` fails when duration looks fine
ARK **fails closed** when a duration budget is configured and any relevant event has `duration_ms: null` (missing). Record a finite non-negative `duration_ms` on every event (for `max_total_duration_ms`) or on every matching event (for `max_duration_ms_per_event`).

### `max_total_tokens` or `max_tokens:...` fails with `no token usage counters`
Missing `token_usage` is never treated as zero when a token budget is enabled. Either record actual integer token usage on those events or omit the token budget rule for non-LLM traces.

### `required_events conflicts with forbidden_events` or `allowed_events`
Your policy JSON contains contradictory rules (for example, requiring an event that is also forbidden or missing from `allowed_events`). Resolve the conflict and re-run `ark policy`.

## Diff surprises

### `outputs.ok: true` vs `outputs.ok: 1` shows as `CHANGED`
Intentional. JSON booleans and integers are distinct types, so ARK does not equate `true`/`1` or `false`/`0`.

### Dynamic fields cause noisy diffs
Use repeatable `--ignore-path` flags for volatile values (for example, `--ignore-path inputs.request_id --ignore-path outputs.messages.0.trace_id`). Add `--show-paths` to inspect only leaf-level differences.

### Reordered events show as changed
ARK diffs events by position (index `0`, `1`, `2`, ...). Semantic alignment is not implemented in `v0.1.0`; see [ARCHITECTURE.md](ARCHITECTURE.md).

## GitHub Action errors

### Trace or policy file not found in CI
Paths passed to `trace:` and `policy:` are resolved relative to the **consuming repository's workspace**. Ensure the step that generates the trace runs **before** the ARK action step.

### Package naming note before PyPI publication
The package name `agent-reliability-kit` is planned for PyPI (unclaimed as of `2026-12-31`). Note that an unrelated package already uses `agent-reliability-kit` on **npm**. Always verify the source URL points to `https://github.com/Hariharans1971/Agent-Reliability-Kit-ARK-`.
