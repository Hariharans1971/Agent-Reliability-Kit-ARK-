# Policy contracts

ARK can gate a recorded agent workflow against explicit, reviewable JSON rules. Contracts are plain files that can live next to an application's tests and be checked in CI.

## Run the example

From the repository root, install ARK and generate a synthetic support trace:

```bash
python -m pip install -e .
python examples/customer_support_agent.py
ark policy artifacts/customer-support.jsonl --policy policies/customer-support.json
# This fixture intentionally fails because its events are not allowlisted
ark policy examples/sample-trace.jsonl --policy policies/reject-sample.json
```

For machine-readable results:

```bash
ark policy artifacts/customer-support.jsonl --policy policies/customer-support.json --json
```

## Supported rules

| Key | Meaning |
|---|---|
| `allowed_events` | Fail if any recorded event name is not explicitly allowed |
| `required_events` | Require named events to appear |
| `forbidden_events` | Fail if a named event appears |
| `min_events` / `max_events` | Bound the total number of events |
| `max_calls_per_event` | Bound the number of occurrences of each named event |
| `max_total_duration_ms` | Bound total recorded duration; fails if any event lacks a duration |
| `max_duration_ms_per_event` | Bound each occurrence of selected event names |
| `max_total_tokens` | Bound recorded token totals across events with usage counters |
| `require_token_coverage` | Optional boolean (`false` by default). When `true`, `max_total_tokens` fails closed unless every event records `token_usage` |
| `max_tokens_per_event` | Bound each occurrence of selected event names |

## Example: permitted actions and step budgets

```json
{
  "allowed_events": ["retrieve_docs", "answer_question"],
  "required_events": ["retrieve_docs", "answer_question"],
  "forbidden_events": ["delete_account"],
  "max_duration_ms_per_event": {
    "retrieve_docs": 250,
    "answer_question": 1200
  },
  "max_tokens_per_event": {
    "answer_question": 1600
  }
}
```

Each occurrence of a selected event is checked independently. If a selected event is present but its required measurement is missing, that check fails rather than treating the missing value as zero. A per-event cap does not require the event to occur; use `required_events` for that.

If `allowed_events` is present, an unlisted event name fails the contract. This is an audit of recorded event names, **not** a runtime permission system. It only detects actions that were captured in the trace.

## Verify a rejection

The repository includes [a deliberately restrictive sample policy](../policies/reject-sample.json). Applying it to `examples/sample-trace.jsonl` should return exit code `1` because the trace contains event names that are not on the allowlist. This is useful when checking the policy CLI's failure path.

## Metric semantics and limitations

- For token usage, ARK uses `token_usage.total_tokens` when present. Otherwise it sums the recorded counters. This avoids double-counting an aggregate together with its input/output breakdown. If both components of a supported convention (`input_tokens` + `output_tokens` or `prompt_tokens` + `completion_tokens`) are present alongside `total_tokens` and `total_tokens` is *less* than that convention's sum, ARK rejects the inconsistent event with `ValueError`. Conventions are never mixed, and higher totals (e.g., cached or reasoning tokens) remain allowed.
- By default (`require_token_coverage` omitted or `false`), `max_total_tokens` requires at least one event with token usage and notes partial coverage in the result message (e.g., `across 2/4 event(s)`) so mixed tool/LLM traces remain backward compatible. Set `"require_token_coverage": true` together with `max_total_tokens` to fail closed if *any* event lacks `token_usage`.
- A total duration budget requires `duration_ms` on every event and fails closed if any value is missing.
- `required_events` cannot overlap with `forbidden_events` or `max_calls_per_event` entries set to `0`. Per-event limits (`max_calls_per_event`, `max_duration_ms_per_event`, `max_tokens_per_event`) cannot target events listed in `forbidden_events` (except `max_calls_per_event: 0`) or excluded by `allowed_events`.
- Durations must be finite, non-negative numbers. Token counters must be non-negative integers.
- Policy checks are deterministic guardrails, not a safety proof. They cannot detect behavior absent from the trace and are only as complete as the instrumentation.
- ARK does not execute an LLM, intercept provider traffic, estimate invoices, or replace application-level authorization. Use least-privilege tools, application tests, and human review as appropriate.
