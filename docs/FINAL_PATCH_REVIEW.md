# Final Minimal Reliability Patch Review

**Repository:** `Agent-Reliability-Kit-ARK-`  
**Branch:** `feat/oss-readiness-v0.1.0` (base `origin/main` at `18bf907`)  
**Date:** `2026-12-31`  
**Remote state:** Unchanged — nothing committed, pushed, merged, tagged, published, or altered in GitHub settings.

---

## Findings and Resolutions

| ID | File(s) | Resolution |
| :--- | :--- | :--- |
| **R-M1** | `ark/policy.py`, `tests/test_policy.py` | Updated `count_event_tokens()` to validate both `input_tokens` + `output_tokens` and `prompt_tokens` + `completion_tokens` independently. Rejects `total_tokens` with `ValueError` only when **both** components of a single convention are present and `total_tokens < in_key + out_key`. Never mixes fields across conventions or double-counts; higher legitimate totals (e.g., cached/reasoning tokens) remain allowed. |
| **R-M2** | `ark/policy.py`, `tests/test_policy.py` | Updated `validate_policy()` to reject any event present in both `required_events` and `max_calls_per_event` with limit `0` (`required_events conflicts with max_calls_per_event=0`). Required events with positive limits and optional events with zero limits remain valid. |
| **R-M3** | `ark/io.py`, `tests/test_ark.py`, `tests/test_cli.py` | Wrapped trace file reading in `load_trace()` with `except UnicodeDecodeError as exc:` raising `ValueError(f"invalid trace encoding in {source}: expected UTF-8 ({exc})") from exc`, preserving the file path and original exception cause. CLI continues returning exit code `2`. |
| **R-L2** | `ark/policy.py`, `tests/test_policy.py` | Updated `validate_policy()` to reject `"require_token_coverage": true` when `max_total_tokens` is omitted (`require_token_coverage requires max_total_tokens to be set`). Preserved existing behavior when `require_token_coverage` is `false` or omitted. |

---

## Files Changed in This Patch

- `ark/policy.py` — R-M1, R-M2, R-L2
- `ark/io.py` — R-M3
- `tests/test_policy.py` — expanded R-M1 test; added R-M2 and R-L2 regression tests
- `tests/test_ark.py` — added R-M3 invalid/valid UTF-8 test verifying file path and `__cause__`
- `tests/test_cli.py` — added R-M3 CLI exit-code `2` test for invalid UTF-8 trace
- `docs/POLICY_CONTRACTS.md` — updated token consistency, `require_token_coverage`, and `required_events` + `max_calls_per_event=0` notes
- `CHANGELOG.md` — recorded the four final patch items under `0.1.0 — Alpha candidate`
- `docs/FINAL_PATCH_REVIEW.md` — this review document

---

## Tests Added and Actual Results

### New / expanded regression tests (4 new, 1 expanded; +4 test methods, total 65 → 69)
1. *(expanded)* `tests/test_policy.py::test_policy_rejects_inconsistent_lower_total_tokens` — inconsistent and consistent OpenAI-style totals, higher legitimate totals (both conventions), existing `input_tokens`/`output_tokens` checks, and partial metadata (single component present or mismatched single keys from different conventions).
2. *(new)* `tests/test_policy.py::test_policy_rejects_required_event_with_zero_call_limit` — contradictory `required_events` + `max_calls_per_event: 0`, required event with positive limit, and optional event with zero limit.
3. *(new)* `tests/test_policy.py::test_policy_requires_max_total_tokens_when_token_coverage_enabled` — `require_token_coverage: true` without `max_total_tokens` rejected; `require_token_coverage: false` preserved.
4. *(new)* `tests/test_ark.py::test_load_trace_reports_path_on_invalid_utf8_and_loads_valid_utf8` — verifies path, `"UTF-8"` message, `__cause__` is `UnicodeDecodeError`, and valid UTF-8 (`日本語🚀`) round-trips.
5. *(new)* `tests/test_cli.py::test_cli_returns_two_and_path_for_invalid_utf8_trace` — verifies CLI returns exit code `2` with path and `"UTF-8"` on stderr.

### Validation results
| Check | Result |
| :--- | :--- |
| `python -m ruff check --select E4,E7,E9,F,I,RUF022,SIM117 ark tests` | **All checks passed! (`EXIT=0`)** |
| `python -m unittest discover -s tests` (Python 3.13.1) | **69 tests OK (`0.476s`)** |
| `Python312\python.exe -m unittest discover -s tests` (Python 3.12.10) | **69 tests OK (`0.446s`)** |
| `python -m ark --version` | `ark 0.1.0` (`EXIT=0`) |
| `ark policy examples/expected-refund-trace.jsonl --policy policies/refund-safety.json` | **PASS (`RC=0`)** |
| `ark policy examples/actual-refund-trace.jsonl --policy policies/refund-safety.json` | **FAIL `max_calls:refund_submit` (`RC=1`)** |
| `ark policy examples/sample-trace.jsonl --policy policies/reject-sample.json` | **FAIL `allowed_events` (`RC=1`)** |
| `git diff --check` | **Clean (`DIFF_CHECK_RC=0`)** |

---

## Remaining Known Issues

1. **R-L1 (pre-existing, Low):** IEEE 754 float sum precision (`0.1 + 0.2 = 0.30000000000000004 > 0.3`) can fail `max_total_duration_ms: 0.3` with a rounded display message `0.3 ms; limit 0.3 ms`.
2. **R-L3 (pre-existing, Low):** `ark inspect` text formats duration to 2 decimal places (`0.00 ms`), whereas `--json` preserves full float precision (`0.004`).
3. **R-L4 (pre-existing, Low):** `action.yml` runs `pip install "$GITHUB_ACTION_PATH"` with build isolation (fetches `setuptools` from PyPI in CI).
4. **R-L5 (pre-existing, Low):** `pyproject.toml` emits `SetuptoolsDeprecationWarning` for `license = {file = "LICENSE"}` + license classifiers (deadline `2027-Feb-18`; migrate to SPDX `license = "MIT"` + `license-files = ["LICENSE"]` with `setuptools>=77`).
5. **Remote verification pending approval:** Python 3.10/3.11 CI matrix, live composite GitHub Action run, `sdist` CI check, GitHub `MIT` detection, replacing stale draft release `untagged-3a4207a8b1f2855de01c`, and updating pinned Action SHAs in `README.md` / `consumer-smoke.yml`.
