"""OWNER D — the approval-gate component, shared between the Streamlit UI and
pipeline.py's headless (--auto-approve) path so both run the exact same code
(and land in the exact same trace — see tracing.gate_span's docstring).

Real version: when not auto-approving, this should block by writing a pending
gate file/row and polling for a GateDecision the Streamlit UI writes back after
a human clicks approve/revise on the schema panel (ui/pages/). The stub below
auto-approves immediately either way, so `make run` (no AUTO=1 needed) still
completes on hour 1 — Owner D wires the real blocking interaction later.
"""

from __future__ import annotations

from lal_imli.contracts import GateDecision, SchemaProposal
from lal_imli.tracing import gate_span


# STUB — OWNER D replaces this
def request_gate_decision(run_id: str, schema: SchemaProposal, auto_approve: bool) -> GateDecision:
    """Request a gate decision for a schema proposal.

    Real version (auto_approve=False): write out/<spec>/<run>/gate_pending.json,
    block until the Streamlit UI (ui/pages/gate.py) writes a decision back, and
    return it. For now this always approves so the walking skeleton completes
    without a human in the loop; human_authored stays False until that's wired.
    """
    decision: GateDecision
    with gate_span("approve") as meta:
        decision = GateDecision(
            run_id=run_id,
            decision="approve",
            comment=(
                "STUB — OWNER D replaces this with a real blocking Streamlit gate. "
                f"Auto-approved (auto_approve={auto_approve})."
            ),
            added_questions=[],
            human_authored=False,
        )
        meta["schema_version"] = schema.version
    return decision
