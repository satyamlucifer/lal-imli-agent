# Product flow — everything in `make ui`

## What you get

1. **Upload** — `spec.md` + `events.ndjson` → `out/uploads/<spec_id>/`
2. **Instrument** — Agent A lands NDJSON into ClickHouse **raw**; Agent B designs/validates into **staging** (preprod). **No prod yet.**
3. **Agent chat / Publish Gate** — Queue PM questions, **Revise**, or **Publish** (same agent brain; chat is built into Streamlit).
4. **Publish** — Promote staging → `prod.<spec_id>_events`, run analytics first insights.
5. **Insights / Schema / Quality / Trace** — Review artifacts in the same UI.

Optional: Docker LibreChat + chat API still work as an alternate front-end (`docs/LIBRECHAT.md`).

Frozen `make run` / `pipeline.py` remains on the **Classic run** tab.

## Configure once

```bash
cd /Users/zeeshanahmad/Desktop/lal-imli-agent
uv sync --extra dev
# .env — ClickHouse + ATLYS_PACKAGE_DIR + at least one LLM key (Groq / Gemini / Anthropic)
```

## Demo script (happy path)

```bash
make ui
# http://localhost:8501
```

1. Sidebar → paste LLM keys → **Save LLM settings**
2. **Upload** — bundled Atlys or your files → **Instrument to staging**
3. **Agent chat** — e.g. `preprod status`, `add question for 01_express_checkout: …`
4. **Publish / Gate** — review DDL → **Publish to prod + insights** (or say `publish …` in chat)
5. Open **Insights** / **Schema** / **Quality**
6. **Agent chat** again — `analyze 01_express_checkout` or free-text asks

### Chat prompts (preprod)

```
preprod status 01_express_checkout
add question for 01_express_checkout: Is OTP worse on iOS WebKit in Gulf geos?
revise 01_express_checkout
publish 01_express_checkout
```

### Chat prompts (after publish)

```
analyze 01_express_checkout
Why is iOS OTP success lower on 01_express_checkout?
show plan for 01_express_checkout
```

## Tabs (quick map)

| Tab | Role |
|-----|------|
| Agent chat | Built-in LibreChat-equivalent agent |
| Upload | Save + instrument to staging |
| Publish / Gate | Review / revise / promote + analytics |
| Schema / Insights / Context / Quality / Trace | Run artifacts |
| Classic run / Legacy gate | Frozen one-shot pipeline |

## Artifact map

| Path | Meaning |
|------|---------|
| `out/uploads/<spec_id>/` | Saved upload inputs |
| `out/runs/<run_id>/stage.json` | Workflow stage (instrumented → revising → published) |
| `out/runs/<run_id>/pm_questions.json` | Queued PM questions |
| `out/runs/<run_id>/insights.md` | Post-publish analytics |
| `out/.llm_runtime.env` | Sidebar LLM overrides |
