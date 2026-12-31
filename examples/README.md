# Examples and synthetic fixtures

Every file in `examples/` uses **synthetic data** and runs locally without LLM API keys, network access, or real customer records.

## Files

| File | Description |
| :--- | :--- |
| `customer_support_agent.py` | Generates a 4-event synthetic support run at `artifacts/customer-support.jsonl`. |
| `sample-trace.jsonl` | Small multi-step sample trace (`order_lookup`, `refund_eligibility`, `customer_reply`). |
| `expected-refund-trace.jsonl` | Safe baseline refund workflow containing **one** `refund_submit` event. |
| `actual-refund-trace.jsonl` | Regression fixture containing **two** `refund_submit` events. |
| `trace-viewer.html` | Self-contained offline browser viewer for local JSONL traces (no external libraries or network calls). |

## Verified commands and expected exit codes

Run from the repository root after `python -m pip install -e .`:

| Command | Expected Exit Code | Purpose |
| :--- | :---: | :--- |
| `python examples/customer_support_agent.py` | `0` | Generate `artifacts/customer-support.jsonl` |
| `ark inspect artifacts/customer-support.jsonl` | `0` | Human-readable summary of events, duration, tokens |
| `ark inspect artifacts/customer-support.jsonl --json` | `0` | Machine-readable JSON summary |
| `ark evaluate artifacts/customer-support.jsonl --min-steps 3` | `0` | Baseline minimum-step check |
| `ark policy artifacts/customer-support.jsonl --policy policies/customer-support.json` | `0` | Full allowlist + required/forbidden + budget check |
| `ark policy examples/expected-refund-trace.jsonl --policy policies/refund-safety.json` | `0` | Safe single-refund baseline passes |
| `ark policy examples/actual-refund-trace.jsonl --policy policies/refund-safety.json` | `1` | Duplicate `refund_submit` fails `max_calls:refund_submit` |
| `ark diff examples/expected-refund-trace.jsonl examples/actual-refund-trace.jsonl --show-paths` | `1` | Reports nested path diff and added second refund event |
| `ark policy examples/sample-trace.jsonl --policy policies/reject-sample.json` | `1` | Deliberate allowlist rejection (`unexpected event names`) |
