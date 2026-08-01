"""
Instrumentation Agent

Given a feature spec, this agent:
1. Calls Gemini to design an optimal ClickHouse schema
2. Executes the DDL against the ClickHouse instance
3. Generates materialized views / aggregation tables where useful
4. Traces every LLM call and DDL execution step via Langfuse
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

import structlog
from langchain_google_genai import ChatGoogleGenerativeAI

from app.core.config import settings
from app.core.tracing import span_step, trace_agent
from app.db.clickhouse import get_clickhouse_client
from app.schemas.models import (
    AgentStatus,
    FeatureSpec,
    InstrumentationResult,
    TableSchema,
)

log = structlog.get_logger(__name__)

_SCHEMA_DESIGN_PROMPT = """\
You are a ClickHouse expert designing schemas for an analytics platform.

## Business Context
{context}

## Feature Spec
{spec}

## Raw Event Samples
{samples}

## Your task
Design a production-ready ClickHouse table schema for this feature. Return a JSON object with:
- table_name: snake_case name
- ddl: full CREATE TABLE ... ENGINE = MergeTree() ... DDL
- ordering_key: list of columns chosen for the ORDER BY clause
- partition_by: PARTITION BY expression (nullable)
- ttl_expression: TTL clause (nullable)
- materialized_views: list of CREATE MATERIALIZED VIEW DDL strings (may be empty)
- rationale: explain your ordering key, partitioning, and TTL choices in plain English

Rules:
- Use ReplicatedMergeTree when creating tables intended for production clusters
- Prefer UInt32/UInt64 over String for IDs where possible
- Always include event_time DateTime and inserted_at DateTime DEFAULT now()
- Use LowCardinality(String) for enum-like columns with < 1000 distinct values
- Include a comment on each column
"""


class InstrumentationAgent:
    """Designs and deploys ClickHouse schemas from feature specs."""

    def __init__(self) -> None:
        self._llm = ChatGoogleGenerativeAI(
            model=settings.GEMINI_MODEL,
            google_api_key=settings.GOOGLE_API_KEY,
            temperature=0.1,
        )
        self._ch = get_clickhouse_client()

    async def run(self, spec: FeatureSpec, context_layer: str = "") -> InstrumentationResult:
        run_id = str(uuid.uuid4())
        log.info("InstrumentationAgent.run", run_id=run_id, feature=spec.title)

        with trace_agent(
            name="InstrumentationAgent",
            input={"feature_title": spec.title, "run_id": run_id},
        ) as trace:
            try:
                schema = await self._design_schema(spec, context_layer, trace)
                self._execute_ddl(schema, trace)
                return InstrumentationResult(
                    run_id=run_id,
                    feature_title=spec.title,
                    status=AgentStatus.SUCCESS,
                    schema=schema,
                    executed_at=datetime.now(timezone.utc),
                    trace_url=self._build_trace_url(run_id),
                )
            except Exception as exc:
                log.error("InstrumentationAgent failed", run_id=run_id, error=str(exc))
                return InstrumentationResult(
                    run_id=run_id,
                    feature_title=spec.title,
                    status=AgentStatus.FAILED,
                    error=str(exc),
                )

    async def _design_schema(
        self, spec: FeatureSpec, context_layer: str, trace: object
    ) -> TableSchema:
        """Ask Gemini to design the ClickHouse schema."""
        import json

        prompt = _SCHEMA_DESIGN_PROMPT.format(
            context=context_layer or "No additional context available.",
            spec=spec.description,
            samples=json.dumps(spec.raw_event_samples, indent=2),
        )

        with span_step(trace, "llm_schema_design", input={"prompt_chars": len(prompt)}):
            # TODO: switch to structured output / function-calling for reliable JSON
            response = await self._llm.ainvoke(prompt)
            raw = response.content

        # Parse the JSON block from the LLM response
        schema_dict = self._extract_json(raw)
        return TableSchema(**schema_dict)

    def _execute_ddl(self, schema: TableSchema, trace: object) -> None:
        """Execute CREATE TABLE and any materialized views."""
        all_ddl = [schema.ddl] + schema.materialized_views
        for ddl in all_ddl:
            with span_step(trace, "clickhouse_ddl", input={"ddl_preview": ddl[:200]}):
                log.info("Executing DDL", table=schema.table_name)
                self._ch.command(ddl)

    @staticmethod
    def _extract_json(text: str) -> dict:
        """Extract the first JSON object from an LLM response string."""
        import json
        import re

        match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
        if match:
            return json.loads(match.group(1))
        # Fallback: try to parse the whole response
        return json.loads(text)

    @staticmethod
    def _build_trace_url(run_id: str) -> str:
        return f"{settings.LANGFUSE_HOST}/trace/{run_id}"
