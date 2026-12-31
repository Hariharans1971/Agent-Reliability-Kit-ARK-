# Phase 2 — Targeted Reliability Fixes Review

**Repository:** `Agent-Reliability-Kit-ARK-`  
**Branch:** `feat/oss-readiness-v0.1.0` (based on `origin/main` at `18bf907`)  
**Date:** `2026-12-31`  
**Remote state:** Unchanged — nothing committed, pushed, merged, tagged, published, or altered in GitHub settings.

---

## Finding-by-Finding Resolution Matrix

| ID | Confirmed? | Files Changed | Implementation Summary | Regression Test(s) Added |
| :--- | :---: | :--- | :--- | :--- |
| **H1** | Yes | `ark/cli.py` | Added `_safe_print()` falling back to `errors="backslashreplace"` on `UnicodeEncodeError`, preventing `except (OSError, ValueError)` from masking exit code `1` as `2` on Windows `cp1252` consoles. | `test_cli_preserves_exit_codes_on_cp1252_stdout_with_unicode_events` (covers `inspect`, `diff`, `evaluate`, `policy`) |
| **H2** | Yes | `ark/recorder.py` | Extracted `_dump_strict_json()` using `ensure_ascii=False, sort_keys=True, allow_nan=False` and called it identically in `__init__()`, `record()`, and `save()`. Mixed dict keys and non-strict JSON values now fail at `record()` time with `ValueError`. | `test_recorder_rejects_mixed_keys_bad_tags_and_huge_duration` |
| **H3** | Yes | `ark/recorder.py` | Deep-copied `tags`, `inputs`, `outputs`, `token_usage`, and `metadata` at `init`/`record` time (and returned a deep copy). Rewrote `save()` to serialize all lines in memory, write to a temp file in `target.parent`, `flush()` + `os.fsync()`, atomically `os.replace()`, and unlink temp files on failure. | `test_recorder_isolates_snapshots_from_caller_mutation`, `test_recorder_save_is_atomic_and_preserves_existing_file_on_failure` |
| **H4** | Yes | `ark/io.py`, `ark/policy.py` | Added shared `reject_json_constant()` passed as `parse_constant=` to `json.loads()` in both `load_trace()` and `load_policy()`, preserving source file and line numbers. | `test_load_trace_rejects_nan_and_infinity_constants`, `test_load_policy_rejects_nan_and_infinity_constants` |
| **M1** | Yes | `ark/diff.py` | Added `_is_ascii_index()` (`segment.isascii() and segment.isdigit()`) so Unicode digits (e.g. `²`) never trigger `ValueError` in `int()`. | `test_diff_handles_unicode_digits_and_no_sentinel_leak` |
| **M2** | Yes | `ark/diff.py`, `docs/TRACE_FORMAT.md` | Removed the `[ARK:IGNORED]` sentinel completely. Direct list-index ignores skip comparison only when that index exists in **both** lists; out-of-bounds elements on unequal lists stay reported with their real values (`added`/`removed`). Numeric string dict keys are also handled cleanly. | `test_diff_handles_unicode_digits_and_no_sentinel_leak`, `test_diff_ignores_numeric_dict_key_without_leaking` |
| **M3** | Yes | `ark/policy.py`, `docs/POLICY_CONTRACTS.md` | Preserved backward compatibility for mixed tool/LLM traces (e.g., `policies/customer-support.json`) by defaulting `require_token_coverage` to `false` while noting partial coverage in messages (`across X/Y event(s)`). Added opt-in `"require_token_coverage": true`, which emits `token_coverage` and fails closed when any event lacks `token_usage`. | `test_policy_token_coverage_default_vs_strict` |
| **M4** | Yes | `ark/policy.py`, `docs/POLICY_CONTRACTS.md` | In `count_event_tokens()`, rejects inconsistent `token_usage` where `total_tokens < input_tokens + output_tokens` with `ValueError`. Legitimate higher totals (e.g., cached/reasoning tokens) remain accepted. | `test_policy_rejects_inconsistent_lower_total_tokens` |
| **M5** | Yes | `ark/policy.py`, `docs/POLICY_CONTRACTS.md` | Validated `max_calls_per_event`, `max_duration_ms_per_event`, and `max_tokens_per_event` against `forbidden_events` (permitting `max_calls_per_event: 0` as redundant) and against `allowed_events` when present. | `test_policy_validates_per_event_rules_against_forbidden_and_allowed` |
| **M6** | Yes | `ark/io.py`, `ark/recorder.py`, `ark/policy.py` | Added shared `is_finite_non_negative_number()` catching `OverflowError` on huge integers (e.g., `10**400`) and returning `False` so all callers raise consistent `ValueError`. | `test_recorder_rejects_mixed_keys_bad_tags_and_huge_duration` |
| **M7** | Yes | `ark/policy.py`, `ark/__init__.py` | Extracted `validate_policy()` and invoked it inside both `load_policy()` and `evaluate_policy()`. Exported `validate_policy` and `count_event_tokens` in `ark.__all__`. | `test_evaluate_policy_validates_policy_dict_directly` |
| **M8** | Yes | `action.yml` | Verified real `actions/setup-python@v7` commit SHA via GitHub API (`6d4fd22b20465ccc0f7354476588e8df7c9ca0e0`, `type: commit`) and pinned it in `action.yml`. Added shell guards rejecting empty or leading-dash (`-*`) `trace`/`policy` paths with exit code `2`. | `test_action_pins_setup_python_sha_and_guards_leading_dash` |
| **L1** | Yes | `ark/policy.py`, `ark/cli.py`, `ark/__init__.py` | Renamed `_recorded_token_count` to public `count_event_tokens` (retained private alias `_recorded_token_count` for backward compatibility). `ark/cli.py` imports the public helper. | Covered by CLI & policy tests |
| **L2** | Yes | `ark/cli.py` | Changed `ark inspect --json` `duration_ms` from `round(duration, 2)` to `float(duration)` to preserve sub-millisecond precision and consistent JSON type. | `test_inspect_json_preserves_submillisecond_duration_precision` |
| **L3** | Yes | `ark/evaluate.py` | Rejected empty/whitespace/non-string entries in `required_names` with `ValueError` (CLI exits `2`). | `test_evaluate_trace_rejects_empty_required_event_name`, `test_evaluate_rejects_empty_require_name_with_exit_two` |
| **L4** | Yes | `ark/redact.py` | Changed `sensitive_keys or DEFAULT_SENSITIVE_KEYS` to `DEFAULT_SENSITIVE_KEYS if sensitive_keys is None else sensitive_keys`. | `test_redact_respects_explicit_empty_sensitive_keys` |
| **L5** | Yes | `ark/recorder.py` | Validated `tags` strictly via `_dump_strict_json(copied_tags)` during `TraceRecorder.__init__()`. | `test_recorder_rejects_mixed_keys_bad_tags_and_huge_duration` |
| **L6** | Yes | `docs/TRACE_FORMAT.md` | Explicitly documented omitted fields vs explicit `null` (`outputs` vs `inputs`/`token_usage`), nested key missing-vs-null, and `bool`-vs-`int` behavior. | Documentation |
| **L7** | Yes | `.github/workflows/tests.yml` | Added a Python `tarfile` step in `package-build` verifying `dist/*.tar.gz` contains `LICENSE`, `README.md`, `pyproject.toml`, and `ark/py.typed`. | Verified locally + YAML check |

---

## Validation Commands & Actual Results

### Local results (Windows PowerShell)
| Check | Environment | Result |
| :--- | :--- | :--- |
| `python -m ruff check --select E4,E7,E9,F,I,RUF022,SIM117 ark tests` | Python 3.13.1 | **All checks passed! (`EXIT=0`)** |
| `python -m unittest discover -s tests -v` | Python 3.13.1 | **65 tests OK (`0.347s`, `EXIT=0`)** |
| `python -m unittest discover -s tests -v` | Python 3.12.10 | **65 tests OK (`EXIT=0`)** |
| Workflow YAML validation (`yaml.safe_load`) | Python 3.13.1 | **3/3 OK** (`consumer-smoke.yml`, `release.yml`, `tests.yml`) |
| Offline wheel build (`pip wheel --no-index --no-cache-dir --no-deps --no-build-isolation`) | Python 3.13.1 | **`agent_reliability_kit-0.1.0-py3-none-any.whl` (`21,338` bytes)**; verified `ark/py.typed` & complete `LICENSE` (`1,090` bytes) inside wheel |
| Source distribution build (`setuptools.build_meta.build_sdist`) | Python 3.13.1 | **`agent_reliability_kit-0.1.0.tar.gz` (`26,845` bytes, 27 entries)**; verified `LICENSE`, `README.md`, `pyproject.toml`, `ark/py.typed`, `ark/__init__.py` |
| Isolated consumer wheel install (`pip install --no-deps --target <tmp>/site`) | Python 3.13.1 | **Installed cleanly (`EXIT=0`)** |
| Consumer CLI smoke checks outside repo (`--version`, `inspect --json`, `evaluate`, `evaluate --require ""`, `policy` pass/fail, `diff --show-paths`, `--junit-xml`) | Python 3.13.1 | **All 10 checks matched expected exit codes (`0`/`1`/`2`)** |

### Not run locally (must run in GitHub Actions / separate environment)
- **Python 3.10 and Python 3.11** (not installed on this machine; covered by `.github/workflows/tests.yml` matrix on push/PR).
- **Live composite GitHub Action execution** and **PEP 517 isolated `python -m build`** (`build`, `mypy`, `twine`, `pip-audit` are not installed locally).

---

## Backward Compatibility Changes

- **Strict validation in `TraceRecorder`:** `tags` with non-JSON/non-finite values, mixed dict keys, `bool`/`NaN`/`Infinity`/overflow `duration_ms`, and non-dict `inputs`/`metadata` now raise `ValueError` immediately at `init`/`record` time (previously failed lazily at `save()` or produced unreadable traces).
- **Strict JSON loading:** `load_trace()` and `load_policy()` now reject `NaN`, `Infinity`, and `-Infinity` (RFC 8259 compliance).
- **Token consistency:** `count_event_tokens()` rejects `total_tokens < input_tokens + output_tokens` with `ValueError`.
- **Policy rule validation:** `evaluate_policy()` validates the policy dictionary directly; per-event rules targeting `forbidden_events` (with `max_calls_per_event > 0`) or events excluded by `allowed_events` now raise `ValueError`.
- **`redact(..., sensitive_keys=set())`:** Explicit empty set now disables default redaction keys (previously silently fell back to `DEFAULT_SENSITIVE_KEYS`).
- **`evaluate_trace()` / `--require ""`:** Empty required event names now raise `ValueError` / exit `2` instead of failing as a missing event (`1`).
- **`ark inspect --json`:** `duration_ms` is now an unrounded `float` (e.g. `28.0`, `0.004`).
- **Additive public exports:** `__version__`, `count_event_tokens`, and `validate_policy` added to `ark.__all__`; `_recorded_token_count` kept as a compatibility alias.

---

## Unresolved Issues & Remaining Release Blockers

1. **Setuptools deprecation warning (`2027-Feb-18`):** `setuptools 82.0.1` warned during `build_sdist` that `project.license` as a TOML table (`license = {file = "LICENSE"}`) and license classifiers are deprecated in favor of `license = "MIT"` + `license-files = ["LICENSE"]` (requires `setuptools>=77`). Kept as-is for Python 3.10 / `setuptools>=68` compatibility in this phase — schedule migration before `2027-Feb-18`.
2. **GitHub Actions CI & GitHub UI verification:** Push/PR approval is needed to run the Python 3.10–3.12 matrix, live composite Action check (with newly pinned `actions/setup-python` SHA), and confirm GitHub displays **`MIT`** instead of `NOASSERTION`.
3. **Stale draft release & pinned consumer SHA:** Delete/supersede `untagged-3a4207a8b1f2855de01c` and update the pinned ARK commit SHA in `README.md` and `.github/workflows/consumer-smoke.yml` after merging `v0.1.0`.
4. **Repository metadata & PyPI approval:** Add GitHub About description/topics manually; obtain explicit owner approval before any PyPI release (note `agent-reliability-kit` is free on PyPI but taken on npm by an unrelated project).
5. **Local-only tools:** `mypy` type checking and `pip-audit` were not run locally (not installed).
