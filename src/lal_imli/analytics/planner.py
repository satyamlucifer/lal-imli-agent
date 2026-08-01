"""OWNER C — question + context -> query plan. A "plan" is a list of named,
capped SQL statements (executor.py runs them through ch.query, never raw
row dumps) covering the cuts base_context.md recommends: device, geo, funnel
stage, segment.
"""

from __future__ import annotations

from dataclasses import dataclass

from lal_imli.contracts import ContextPack
from lal_imli.tracing import traced


@dataclass
class QueryPlanItem:
    name: str
    sql: str
    dimension: str


# STUB — OWNER C replaces this
@traced("analytics.plan", kind="llm")
def plan(spec_id: str, context: ContextPack) -> list[QueryPlanItem]:
    """Plan the queries needed to analyze a spec. Real version prompts
    ANTHROPIC_MODEL_REASONING with the spec's questions + context to choose cuts;
    this fixture plans the express_checkout OTP-by-device cut called out in the
    problem statement's own example scenario.
    """
    table = f"prod.{spec_id}_events"
    return [
        QueryPlanItem(
            name="otp_success_by_device",
            dimension="device_type",
            sql=f"SELECT device_type, avg(otp_success) AS rate, count() AS n "
            f"FROM {table} WHERE event = 'otp_entered' GROUP BY device_type",
        ),
        QueryPlanItem(
            name="conversion_by_geo",
            dimension="geoip_country_code",
            sql=f"SELECT geoip_country_code, uniqExactIf(application_id, event = 'express_payment_confirmed') "
            f"/ uniqExactIf(application_id, event = 'express_checkout_shown') AS rate "
            f"FROM {table} GROUP BY geoip_country_code",
        ),
    ]
