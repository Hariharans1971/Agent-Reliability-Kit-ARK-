# Trace format

ARK uses JSON Lines (JSONL): one JSON object per event. Each event currently supports:

| Field | Meaning |
|---|---|
| `event_id` | Unique event identifier |
| `run_id` | Identifier shared by all events in one run |
| `timestamp` | ISO-8601 UTC timestamp |
| `kind` | Broad category, e.g. `tool`, `decision`, `response`, or `llm` |
| `name` | Human-readable operation name |
| `inputs` | JSON-compatible input object |
| `outputs` | JSON-compatible output value |
| `duration_ms` | Optional operation duration |
| `token_usage` | Optional integer counters |
| `metadata` | Optional tags and implementation context |

The diff command compares `kind`, `name`, `inputs`, `outputs`, and `token_usage`. It deliberately ignores generated IDs and timestamps because these commonly differ between executions.

Keep trace values JSON-serializable. Use synthetic data in public examples and define retention/access rules before capturing production events.

## Trace comparisons

By default, `ark diff EXPECTED ACTUAL` compares `kind`, `name`, `inputs`, `outputs`, and `token_usage`, while ignoring generated event/run IDs and timestamps.

Use repeatable `--ignore-path` flags for dynamic values that should not trigger a behavioral diff:

```bash
ark diff expected.jsonl actual.jsonl \
  --ignore-path inputs.request_id \
  --ignore-path outputs.metadata.generated_at \
  --ignore-path outputs.messages.0.trace_id
```

Paths use dot notation relative to the compared event fields. ASCII decimal segments (such as `0`, `1`) address list indexes or numeric dictionary keys. Dict fields are removed from the comparison view (or skipped during comparison). List index ignores skip comparison only when that index exists in **both** lists; out-of-bounds positions on unequal lists remain reported as `added`/`removed` with their real values (no synthetic sentinel is exposed). Missing paths have no effect. Input trace objects are never mutated.

### Omitted fields vs explicit `null`
Because diffing reads the five compared fields via `event.get(field)`:
- An omitted `outputs` field behaves identically to `"outputs": null` (`same`).
- An omitted `inputs` (or `token_usage`) field reads as `None`, which **differs** from an explicit empty object `{}` (`changed`).
- Inside nested dictionaries, a missing key vs an explicit `null` value (`{"a": null}` vs `{}`) is reported as `changed` with status `added` or `removed`.
- JSON booleans and integers (`true` vs `1`, `false` vs `0`) are treated as distinct types and reported as `changed`.

Use ignore paths narrowly. Ignoring `kind`, `name`, or an entire `outputs` object can hide meaningful behavior changes. `metadata` is not compared by default, so `metadata.some_field` is unnecessary unless metadata becomes part of the comparison contract later.

## Show nested differences

Use `--show-paths` to display the exact fields that differ instead of printing the full expected and actual payloads:

```bash
ark diff expected.jsonl actual.jsonl --show-paths
```

Example output:

```text
[CHANGED] event index 0
  CHANGED outputs.answer.text: "old answer" -> "new answer"
  ADDED   outputs.answer.confidence: null -> 0.92
  REMOVED outputs.answer.citation: "guide.md" -> null
```

Object paths use dot notation, and list positions use bracketed indexes such as `outputs.messages[0].text`. Added and removed fields are reported separately from changed values. You can combine `--show-paths` with one or more `--ignore-path` options. The default output is unchanged unless `--show-paths` is supplied.
