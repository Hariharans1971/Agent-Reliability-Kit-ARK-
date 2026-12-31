# Good first issue proposals

Real, self-contained improvements ready to be opened as GitHub issues for independent contributors. Each solves a genuine user pain point and fits ARK's dependency-free core.

## 1. Add `--json` output to `ark diff`
- **Problem:** `ark evaluate`, `ark policy`, and `ark inspect` support `--json`, but `ark diff` only prints human-readable text, making programmatic CI annotations harder.
- **Scope:** Add `--json` to the `diff` subparser in `ark/cli.py`, emitting the structured list returned by `diff_traces(...)` (with `changed_paths` when `--show-paths` is also passed).
- **Acceptance criteria:** Exit codes stay `0` (no diffs), `1` (diffs found), `2` (invalid input). Add CLI tests in `tests/test_cli.py`.

## 2. Add `junit-xml` and `json` outputs as optional inputs to `action.yml`
- **Problem:** Users running the composite GitHub Action can enforce a policy, but must run a separate `ark policy` step to emit a JUnit XML report for test summary plugins.
- **Scope:** Add optional `junit-xml` and `json-report` inputs to `action.yml` and pass them to `ark policy` when non-empty.
- **Acceptance criteria:** Existing callers omitting the new inputs behave identically. Document both inputs in `docs/CI_INTEGRATION.md` and exercise them in `.github/workflows/consumer-smoke.yml`.

## 3. Add a `ark validate` (or `ark policy --check-policy`) subcommand
- **Problem:** Teams editing policy JSON in PRs cannot validate a policy file without also supplying a trace file.
- **Scope:** Expose a lightweight check command calling `load_policy(path)` and exiting `0` if valid or `2` with the exact error if invalid.
- **Acceptance criteria:** Unit tests for valid policy, unknown keys, and conflicting `required_events` / `forbidden_events`.

## 4. Document trace redaction patterns and expand synthetic fixture pack (tracks issue #7)
- **Problem:** New users want small, domain-diverse examples (tool timeout, prompt-injection-style unexpected tool call, missing token metrics, multi-turn RAG retrieval) showing how policies catch real failures.
- **Scope:** Add 3–4 compact JSONL traces + matching policies under `examples/` or `fixtures/`, update `examples/README.md`, and verify every fixture in CI.
- **Acceptance criteria:** Zero real data, zero network calls, passing and expected-failing cases documented clearly.

## 5. Export a `mypy` / `pyright` type-check job in CI
- **Problem:** `ark/py.typed` ships type-check metadata, and the source uses inline annotations, but CI currently runs only Ruff and unit tests.
- **Scope:** Add a `mypy ark` step to `.github/workflows/tests.yml` and fix any strictness findings uncovered.
- **Acceptance criteria:** Clean `mypy` run across `ark/` with no runtime dependencies added.
