# lal_imli — agentic analytics on ClickHouse
### Click-a-thon 2026 · Atlys track

An agentic pipeline that turns a raw feature spec into a production ClickHouse
schema, then into PM-readable insights, keeping a living business-context
layer fresh as it goes — fully traced in Langfuse, gated by human approval,
driven by four people working in parallel for 24 hours without stepping on
each other. See `Atlys/PROBLEM_STATEMENT.md` for the full problem; this repo
is the build.

**FROZEN files** (this README, `CODEOWNERS`, `Makefile`, `pyproject.toml`,
`.env.example`, `.gitignore`, `src/lal_imli/contracts.py`,
`src/lal_imli/pipeline.py`, `src/lal_imli/config.py`, `src/lal_imli/ch.py`,
`src/lal_imli/tracing.py`, `tests/test_contracts.py`) are complete as of the
scaffold commit. Don't edit them solo — see "Git rules" below.

## Owners

| Owner | Directory | Four subtasks |
|-------|-----------|----------------|
| **A** — Platform / Context | `src/lal_imli/platform_/` | 1. 3-db layout + raw landing + atomic promotion (`databases.py`) · 2. dedup/malformed/quarantine rules (`quality.py`) · 3. `ctx.*` DDL + read/write (`context_store.py`) · 4. bootstrap + schema diff + contradiction detection (`context_agent.py`) |
| **B** — Instrumentation | `src/lal_imli/instrumentation/` | 1. profiling (`profiler.py`) · 2. LLM schema design under the rulebook (`designer.py`, `rulebook.py`) · 3. create→load→retry≤3 validation (`validator.py`) · 4. PM-question → SQL test suite (`test_suite.py`) |
| **C** — Analytics | `src/lal_imli/analytics/` | 1. question+context → query plan (`planner.py`) · 2. capped execution (`executor.py`) · 3. stats (z-test/chi-square/effect size, `stats.py`) + known-issue linking (`linker.py`) · 4. insight synthesis (`synthesizer.py`) + MCP server (`mcp_server.py`) |
| **D** — UI / Infra | `src/lal_imli/ui/`, plus `ch.py`/`tracing.py`/`config.py` | 1. Streamlit entrypoint + panels (`app.py`, `pages/`) · 2. the approval-gate component shared with the headless path (`components/gate.py`) · 3. owns frozen tracing/CH/config infra — changes here need the same ack bar as a contract change · 4. hold-out custody (`evals/holdout/`) |

> CODEOWNERS currently has only `@satyamlucifer` as a confirmed GitHub handle.
> `@owner-b`/`@owner-c`/`@owner-d` are placeholders — replace them with real
> usernames as soon as the rest of the team is on the repo (see `CODEOWNERS`).

## Git rules

1. **One package per owner. Never edit another owner's directory** — open an
   issue or ping them instead.
2. **Branches:** `a/<short-task>`, `b/…`, `c/…`, `d/…`. Lifetime ≤3 hours.
   Long-lived branches are the #1 conflict source in a 24h build.
3. **`git pull --rebase origin main` before every push.** Merge to `main` at
   least every 3 hours even if incomplete — behind a flag if it isn't working
   yet.
4. **Never commit generated artifacts.** `out/` is gitignored; if you need to
   share a run, paste the Langfuse trace URL.
5. **One prompt = one file** under your package's `prompts/`. Never a shared
   `prompts.py`.
6. **One query = one file** under your package's `sql/`. Never a shared
   `schema.sql`.
7. **No Jupyter notebooks anywhere.** They conflict irreparably.
8. **Adding a dependency:** it's already in `pyproject.toml` — the scaffold
   declares the superset. If you truly need a new one, announce it, then
   append to the end of the list.
9. **Contract changes** follow `docs/CONTRACTS.md`: propose → all four ack →
   single commit touching only `contracts.py` → everyone rebases immediately.

## Merge-point schedule

- **H+1.5** — tracing spine (real Langfuse spans on `land`/`profile`/`design`)
- **H+3** — context store (`ctx.*` tables live, `read_context`/`write_context` real)
- **H+8** — first end-to-end run through a real (non-stub) approval gate
- **H+12** — specs `02`/`04`/`05` run with zero code changes
- **H+16** — cold rehearsal on the sealed hold-out (`evals/holdout/README.md`)
- **H+20** — sealed sixth spec released; run it, trace it, submit it

## Quickstart

```bash
brew install uv                                   # once, if you don't have it
make setup                                        # venv + deps + .env + preflight
# fill in .env: CLICKHOUSE_*, ANTHROPIC_API_KEY, LANGFUSE_* (see .env.example)
make run SPEC=01_express_checkout AUTO=1          # walking skeleton, all stubs
make ui                                           # http://localhost:8501
```

See `docs/RUNBOOK.md` for the full demo-day sequence and the panic button.
