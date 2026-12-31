# Changelog

Notable changes are listed here. The tagged GitHub release determines which commit and artifacts users receive.

## Unreleased

- Add future changes here after they are merged.

## 0.1.0 — Alpha candidate (updated 2026-12-31)

- Fixed `LICENSE` by restoring the standard MIT liability-limitation paragraph so GitHub and automated scanners detect `MIT` instead of `NOASSERTION`.
- Hardened `TraceRecorder` (`__init__`, `record()`, and `save()`): validates `tags` at init, deep-copies mutable inputs/outputs/tags/metadata, rejects mixed dict keys and non-finite/bool/overflow values with consistent strict JSON serialization (`sort_keys=True, allow_nan=False`), and writes atomically via temp file + `fsync` + `os.replace`.
- Enforced strict RFC 8259 JSON parsing (`parse_constant` rejecting `NaN`, `Infinity`, `-Infinity`) in both `load_trace()` and `load_policy()`.
- Fixed `diff_traces()` to distinguish JSON booleans from integers (`true` vs `1`, `false` vs `0`), restrict list-index ignore paths to ASCII digits, handle numeric dict keys cleanly, and eliminate the synthetic `[ARK:IGNORED]` sentinel leak on unequal lists.
- Hardened `ark.policy`: extracted shared `validate_policy()`, validated policies directly inside `evaluate_policy()`, rejected contradictory `required_events`/`forbidden_events`, `required_events` with `max_calls_per_event: 0`, and per-event limits against `allowed_events`/`forbidden_events` (allowing `max_calls_per_event: 0` for optional events), rejected inconsistent `total_tokens` below `input_tokens + output_tokens` or `prompt_tokens + completion_tokens` (when both fields of a convention are present), added opt-in `require_token_coverage` (requiring `max_total_tokens`), noted partial token coverage in messages, and exposed public `count_event_tokens()`.
- Hardened `ark.io`: wrapped invalid UTF-8 trace reads in a path-specific `ValueError` preserving the `UnicodeDecodeError` cause.
- Hardened `ark.cli` and `ark.evaluate`: added `ark --version` and `ark inspect --json` (preserving full float precision), added safe encoding fallback for non-UTF-8 consoles (preserving exit codes on Windows `cp1252`), and rejected empty `--require` names with exit code `2`.
- Fixed `redact(..., sensitive_keys=set())` so an explicit empty set disables default key redaction instead of falling back to defaults.
- Pinned `actions/setup-python` in `action.yml` to commit SHA `6d4fd22b20465ccc0f7354476588e8df7c9ca0e0` (`v7`), added leading-dash/empty path guards, and added sdist verification to `.github/workflows/tests.yml`.
- Added PEP 561 `ark/py.typed` marker and included it in setuptools package data.
- Fixed a literal `\n` typo in `tests/test_policy.py` that prevented three assertions from running, and added regression tests for all Phase 1 and Phase 2 fixes.
- Added `docs/TROUBLESHOOTING.md`, `examples/README.md`, `docs/GOOD_FIRST_ISSUES.md`, and `docs/PHASE_2_RELIABILITY_REVIEW.md`.
- Added a local-first JSONL trace recorder and schema-validated trace loader with path/line-specific malformed-input errors.
- Added CLI commands for inspection, positional trace diffs, baseline evaluation, and policy enforcement.
- Added declarative policies for allowed, required, and forbidden events; event/call limits; total and per-event duration/token budgets; and explicit failure when selected metrics are missing.
- Added dotted ignore paths for nested dictionary keys and indexed list values, plus opt-in nested added/removed/changed path reports.
- Added JUnit XML output for `ark evaluate` and `ark policy`.
- Added a reusable composite GitHub Action with expected-pass and expected-rejection consumer smoke tests.
- Added best-effort recursive key redaction, a synthetic customer-support workflow, and a duplicate-refund safety regression demo with a matching policy.
- Added a self-contained offline HTML JSONL viewer with search, event-kind filters, summary metrics, and per-event inspection.
- Added regression tests, Ruff static analysis, Python 3.10–3.12 test matrix, clean wheel build/install verification, and weekly Dependabot updates.
- Added an SVG workflow diagram, a dedicated CLI guide, architecture/policy/security/contributor/citation/release docs, and a community-adoption plan.
