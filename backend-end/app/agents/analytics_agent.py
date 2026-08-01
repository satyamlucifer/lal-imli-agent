"""
Analytics Agent

Given a natural-language question and the current context layer:
1. Generates optimised ClickHouse SQL (pushes computation into CH, not the LLM)
2. Executes the SQL and fetches compact result sets
3. Interprets results with business context via Gemini
4. Returns structured Insight objects with confidence scores
"""

from __future__ import annotations

import uuid
from typing import Any

import structlog
from langchain_google_genai import ChatGoogleGenerativeAI

from app.core.config import settings
from app.core.tracing import span_step, trace_agent
from app.db.clickhouse import get_clickhouse_client
from app.schemas.models import (
    AgentStatus,
    AnalyticsQuery,
    AnalyticsResult,
    ConfidenceLevel,
    Insight,
)

log = structlog.get_logger(__name__)

_SQL_GEN_PROMPT = """\
You are an expert ClickHouse SQL analyst for a visa-application platform.

## Business Context
{context}

## Available Tables
{table_list}

## Question
{question}

## Time Range
Last {days} days.

Write one or more ClickHouse SQL queries that answer the question.
- Push aggregation into ClickHouse — never SELECT * on large tables.
- Use toDate(event_time) and WHERE event_time >= now() - INTERVAL {days} DAY.
- Return a JSON array of {{"label": "...", "sql": "..."}} objects.
"""

_INSIGHT_GEN_PROMPT = """\
You are a product analytics expert at a visa-application platform.

## Business Context
{context}

## Question from the product team
{question}

## Query Results
{results}

Write 1-3 actionable insights for a product manager (not a database engineer).
Each insight must have:
- title: one sentence
- summary: 2-4 sentences explaining the *why*, not just the *what*
- confidence: "high" / "medium" / "low"
- context_refs: list of context keys that informed this insight

Return a JSON array of insight objects.
"""


class AnalyticsAgent:
    """Answers product questions using ClickHouse + Gemini."""

    def __init__(self) -> None:
        self._llm = ChatGoogleGenerativeAI(
            model=settings.GEMINI_MODEL,
            google_api_key=settings.GOOGLE_API_KEY,
            temperature=0.2,
        )
        self._ch = get_clickhouse_client()

    async def run(self, query: AnalyticsQuery, context_layer: str = "") -> AnalyticsResult:
        run_id = str(uuid.uuid4())
        log.info("AnalyticsAgent.run", run_id=run_id, question=query.question[:80])

        with trace_agent(
            name="AnalyticsAgent",
            input={"question": query.question, "run_id": run_id},
        ) as trace:
            try:
                # Step 1 — generate SQL
                sql_plans = await self._generate_sql(query, context_layer, trace)

                # Step 2 — execute SQL in ClickHouse
                results = self._execute_queries(sql_plans, trace)

                # Step 3 — interpret results into insights
                insights = await self._generate_insights(query, results, context_layer, trace)

                return AnalyticsResult(
                    run_id=run_id,
                    question=query.question,
                    status=AgentStatus.SUCCESS,
                    insights=insights,
                    trace_url=f"{settings.LANGFUSE_HOST}/trace/{run_id}",
                )
            except Exception as exc:
                log.error("AnalyticsAgent failed", run_id=run_id, error=str(exc))
                return AnalyticsResult(
                    run_id=run_id,
                    question=query.question,
                    status=AgentStatus.FAILED,
                    error=str(exc),
                )

    async def _generate_sql(
        self, query: AnalyticsQuery, context_layer: str, trace: object
    ) -> list[dict[str, str]]:
        import json

        # List tables available
        tables_raw = self._ch.query("SHOW TABLES").result_rows
        table_list = ", ".join(r[0] for r in tables_raw)

        prompt = _SQL_GEN_PROMPT.format(
            context=context_layer,
            table_list=table_list,
            question=query.question,
            days=query.time_range_days,
        )

        with span_step(trace, "llm_sql_generation", input={"question": query.question}):
            response = await self._llm.ainvoke(prompt)

        return self._extract_json_array(response.content)

    def _execute_queries(
        self, sql_plans: list[dict[str, str]], trace: object
    ) -> list[dict[str, Any]]:
        results = []
        for plan in sql_plans:
            with span_step(trace, "clickhouse_query", input={"label": plan["label"]}):
                rows = self._ch.query(plan["sql"])
                results.append(
                    {
                        "label": plan["label"],
                        "columns": rows.column_names,
                        "rows": rows.result_rows[:500],  # safety cap
                    }
                )
        return results

    async def _generate_insights(
        self,
        query: AnalyticsQuery,
        results: list[dict[str, Any]],
        context_layer: str,
        trace: object,
    ) -> list[Insight]:
        import json

        prompt = _INSIGHT_GEN_PROMPT.format(
            context=context_layer,
            question=query.question,
            results=json.dumps(results, indent=2, default=str),
        )

        with span_step(trace, "llm_insight_generation"):
            response = await self._llm.ainvoke(prompt)

        raw_insights = self._extract_json_array(response.content)
        return [
            Insight(
                title=i.get("title", ""),
                summary=i.get("summary", ""),
                confidence=ConfidenceLevel(i.get("confidence", "medium")),
                context_refs=i.get("context_refs", []),
            )
            for i in raw_insights
        ]

    @staticmethod
    def _extract_json_array(text: str) -> list:
        import json
        import re

        match = re.search(r"```(?:json)?\s*(\[.*?\])\s*```", text, re.DOTALL)
        if match:
            return json.loads(match.group(1))
        return json.loads(text)
