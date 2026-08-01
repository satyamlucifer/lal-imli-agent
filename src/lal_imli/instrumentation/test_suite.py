"""OWNER B — turn PM questions (from spec.md) into runnable SQL checks.

Real version should parse spec.md's "Questions the PM will ask" section with the
LLM and generate one SQL query per question against the staging table; the ones
below for express_checkout are hand-written from the actual spec.md text.
"""

from __future__ import annotations

from lal_imli.contracts import QuestionTest, SpecBundle
from lal_imli.tracing import traced

_EXPRESS_CHECKOUT_QUESTIONS = [
    (
        "Does Express lift checkout -> success conversion vs standard checkout, and by how much?",
        "SELECT event, uniqExact(application_id) FROM {table} WHERE event IN "
        "('express_checkout_shown','express_payment_confirmed') GROUP BY event",
    ),
    (
        "Is there a platform where OTP / payment fails more (e.g. iOS)?",
        "SELECT device_type, avg(otp_success) AS otp_success_rate FROM {table} "
        "WHERE event = 'otp_entered' GROUP BY device_type ORDER BY otp_success_rate",
    ),
    (
        "How much faster is Express (payment.latency_ms, time from shown -> confirmed)?",
        "SELECT quantile(0.5)(payment_latency_ms) FROM {table} WHERE event = 'express_payment_confirmed'",
    ),
    (
        "Which segments adopt Express most (device, geo, saved-method type)?",
        "SELECT device_type, geoip_country_code, saved_method_type, count() FROM {table} "
        "WHERE event = 'express_checkout_selected' GROUP BY 1, 2, 3 ORDER BY count() DESC",
    ),
]


# STUB — OWNER B replaces this
@traced("instrumentation.build_tests", kind="tool")
def build_tests(spec: SpecBundle, staging_table: str = "{table}") -> list[QuestionTest]:
    """Build the QuestionTest list for a spec. Real version LLM-parses spec.md;
    for express_checkout these are hand-transcribed from the actual questions.
    """
    if spec.spec_id != "01_express_checkout":
        return [
            QuestionTest(
                question=f"STUB — OWNER B has not built tests for {spec.spec_id!r} yet.",
                source="spec",
                sql=f"SELECT count() FROM {staging_table}",
            )
        ]
    return [
        QuestionTest(question=q, source="spec", sql=sql.format(table=staging_table))
        for q, sql in _EXPRESS_CHECKOUT_QUESTIONS
    ]
