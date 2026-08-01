"""OWNER A — the Context Agent: bootstrap the context layer from base_context.md,
diff it against a newly-designed schema, and surface contradictions.

Real `diff_context()` should, per new SchemaProposal: (1) extract new
entities/metrics/tables it introduces, (2) re-check every existing claim in the
context pack that touches the same tables (a cheap SQL SELECT per claim), and
(3) flag any claim ClickHouse disagrees with as a Contradiction — that's the
"treat it with suspicion" instruction in base_context.md operationalized.
"""

from __future__ import annotations

from lal_imli.contracts import ContextDiff, ContextPack, Contradiction, ProfileResult, SchemaProposal
from lal_imli.platform_.context_store import read_context
from lal_imli.tracing import traced


# STUB — OWNER A replaces this
@traced("platform.context_agent.bootstrap", kind="agent")
def bootstrap() -> ContextPack:
    """Build the first context pack from base_context.md + the 8 existing table
    schemas. Real version parses ATLYS_PACKAGE_DIR/base_context.md and
    data/ddl.sql; for now, delegates to the fixture in context_store.
    """
    return read_context()


# STUB — OWNER A replaces this
@traced("platform.context_agent.diff_context", kind="agent")
def diff_context(schema: SchemaProposal, profile: ProfileResult) -> ContextDiff:
    """Diff a new schema proposal against the current context pack.

    The fixture contradiction below is real: base_context.md:44 claims
    `application_started` carries `visa_issuance_eta_days`, but every raw
    on-time-delivery metric in section 4 says that's actually reported by a
    downstream fulfilment system, not computable from the funnel tables. This
    is exactly the kind of claim OWNER A's real implementation should catch by
    querying the actual column list rather than trusting the prose.
    """
    return ContextDiff(
        new_entities=[],
        new_metrics=[f"{profile.spec_id}_conversion_rate"],
        new_tables=[f"prod.{profile.spec_id}_events"],
        contradictions=[
            Contradiction(
                claim=(
                    "application_started carries visa_issuance_eta_days "
                    "(base_context.md section 2, 'Application')"
                ),
                source_ref="base_context.md#L44",
                evidence_sql="DESCRIBE TABLE prod.application_started",
                evidence_result=(
                    "STUB fixture — OWNER A replaces this with the real DESCRIBE result. "
                    "Section 4's own on-time-delivery definition says the ETA is 'reported by "
                    "the fulfilment team from post-purchase systems; not computable from the "
                    "funnel tables here' — contradicting section 2's claim that the column lives "
                    "on application_started."
                ),
                severity="high",
                status="open",
            )
        ],
    )
