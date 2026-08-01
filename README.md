# Lal Imli — Agentic Analytics System
### Click-a-thon 2026 · Atlys Problem Statement

> An agentic analytics pipeline that automates the full lifecycle of feature instrumentation and insight generation on ClickHouse.

---

## Architecture

```
┌─────────────────────────────────────────────────────────┐
│                     React Frontend                      │
│   Instrumentation │ Analytics │ Context │ Traces        │
└────────────────────────┬────────────────────────────────┘
                         │  HTTP (REST)
┌────────────────────────▼────────────────────────────────┐
│                  FastAPI Backend                         │
│   /api/v1/instrumentation  /api/v1/analytics            │
│   /api/v1/context          /api/v1/traces               │
└──────┬──────────────────────────────┬───────────────────┘
       │                              │
┌──────▼──────┐              ┌────────▼────────┐
│ Gemini LLM  │              │  ClickHouse DB  │
│ (via LangChain)            │  (Cloud or self)│
└─────────────┘              └─────────────────┘
       │
┌──────▼──────────────┐
│  Langfuse Tracing   │
│  (every LLM call    │
│   + DDL execution)  │
└─────────────────────┘
```

## Agents

| Agent | Role |
|-------|------|
| **Instrumentation Agent** | Designs ClickHouse schemas from feature specs and executes DDL |
| **Analytics Agent** | Generates SQL, queries ClickHouse, and produces product insights via Gemini |
| **Context Agent** | Maintains the living context layer; detects contradictions; feeds other agents |

## Tech Stack

- **Backend**: Python 3.11, FastAPI, LangChain + Gemini 2.5 Pro, Langfuse, clickhouse-connect
- **Frontend**: React 19, TypeScript, Vite, TanStack Query, Recharts, Lucide
- **Datastore**: ClickHouse Cloud
- **Observability**: Langfuse

---

## Quick Start

### Backend

```bash
cd backend-end
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env         # fill in your keys
python main.py               # http://localhost:8000
```

API docs: http://localhost:8000/docs

### Frontend

```bash
cd front-end
npm install --registry https://registry.npmjs.org
npm run dev                  # http://localhost:5173
```

---

## Project Structure

```
lal-imli-agent/
├── backend-end/
│   ├── main.py                        # FastAPI entry point
│   ├── pyproject.toml
│   ├── .env.example
│   ├── data/context/context_layer.json  # Seed context layer
│   ├── app/
│   │   ├── agents/
│   │   │   ├── instrumentation_agent.py
│   │   │   ├── analytics_agent.py
│   │   │   └── context_agent.py
│   │   ├── api/v1/
│   │   │   ├── instrumentation.py
│   │   │   ├── analytics.py
│   │   │   ├── context.py
│   │   │   └── traces.py
│   │   ├── core/
│   │   │   ├── config.py
│   │   │   ├── logging.py
│   │   │   └── tracing.py
│   │   ├── db/clickhouse.py
│   │   └── schemas/models.py
│   └── tests/
│       └── test_context_store.py
└── front-end/
    ├── index.html
    ├── vite.config.ts
    ├── src/
    │   ├── App.tsx
    │   ├── main.tsx
    │   ├── index.css                  # Design system
    │   ├── api/client.ts
    │   └── pages/
    │       ├── InstrumentationPage.tsx
    │       ├── AnalyticsPage.tsx
    │       ├── ContextPage.tsx
    │       └── TracesPage.tsx
    └── package.json
```

---

## Environment Variables

See [`backend-end/.env.example`](backend-end/.env.example) for the full list.

Key variables:
- `GOOGLE_API_KEY` — Gemini API key
- `CLICKHOUSE_HOST / PORT / USER / PASSWORD / DATABASE`
- `LANGFUSE_SECRET_KEY / PUBLIC_KEY / HOST`
