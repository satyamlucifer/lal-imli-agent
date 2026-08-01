# Architecture

## Shape

Four packages under `src/lal_imli/`, one per owner, talking only through
`contracts.py`. A single frozen orchestrator (`pipeline.py`) imports concrete
functions from all four and runs them in a fixed order. A Streamlit UI reads
the artifacts the pipeline writes to `out/`.

```
                        contracts.py (Pydantic models — the only shared types)
                               ^
        +----------------------+----------------------+----------------------+
        |                      |                       |                      |
  platform_/ (A)      instrumentation/ (B)       analytics/ (C)          ui/ (D)
  3-db layout,         profile -> design ->       plan -> execute ->     Streamlit,
  quality rules,       validate (retry<=3)         synthesize,           gate component
  context store/agent                              MCP server
        |                      |                       |                      |
        +----------------------+----------+------------+----------------------+
                                           |
                                     pipeline.py (FROZEN)
                          land -> profile -> quality -> design ->
                       validate -> gate -> promote -> context_diff ->
                                    analyze -> package
                                           |
                                out/<spec_id>/<run_id>/*
```

## Why `ctx` lives in ClickHouse, not a file or a vector store

The context layer describes the same tables the analytics agent already
queries. Keeping it in ClickHouse (`ctx.context_versions`,
`ctx.contradictions` — see `platform_/context_store.py`) means:

- A contradiction check is just another SQL query against `prod`/`raw`, not a
  separate retrieval system to keep in sync.
- Every context edit is naturally versioned via `ReplacingMergeTree(version)`
  — no extra infra for "what did the context say at run N."
- The analytics agent's LLM calls can be traced with a `context_pack_version`
  stamp (`tracing.stamp_context_version`) pointing at a queryable row, not an
  opaque file hash.

The tradeoff: no semantic search over context prose. We don't need it — the
context pack is small enough (one markdown blob per version) to paste whole
into a prompt, and PROBLEM_STATEMENT.md's own guidance is "push computation
into ClickHouse, let the LLM interpret results" — the same principle applies
to context, not just query results.

## Why the gate is a shared function, not two code paths

`ui/components/gate.py:request_gate_decision()` is called by `pipeline.py`
whether or not `--auto-approve` is set. The only difference is a bool passed
in. This is deliberate: `PROBLEM_STATEMENT.md` requires that the sixth-spec
output "come from your pipeline, evidenced by the trace" — if approve and
auto-approve were different code paths, a judge auditing the trace couldn't
be sure the graded run took the same path as the rehearsed one. One function,
one trace shape, always.

## Retry semantics

`validate()` failing doesn't start a new run — `pipeline.py`'s retry loop
calls `design()` again with an incremented `version` and re-validates, up to
`VALIDATION_MAX_ATTEMPTS` (default 3), all inside the same `run_id` /
Langfuse trace opened by `tracing.new_run()`. A human "revise" at the gate
works the same way (see `tracing.gate_span`'s docstring) — it's a new attempt
on the same trace, never a new trace.

## Data flow through `out/`

Every run writes exactly 9 files to `out/<spec_id>/<run_id>/`:
`profile.json`, `ddl.sql`, `mvs.sql`, `tests.json`, `quality.json`,
`insights.md`, `context_diff.md`, `trace_url.txt`, `run.json`. The Streamlit
UI (`ui/app.py`) reads `run.json` (the full `RunArtifacts`) via
`ui/components/run_loader.py` — nothing in `ui/` talks to ClickHouse or
Langfuse directly; it only reads what the pipeline already wrote.
