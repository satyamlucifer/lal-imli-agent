"""OWNER B — create -> load -> test a SchemaProposal, retrying up to 3 times.

Real version: CREATE the proposal's DDL in staging, run mapping_sql to load it,
execute every QuestionTest, and on failure feed the errors back into designer.design()
for the next attempt (pipeline.py owns the retry loop; this module owns one attempt).
"""

from __future__ import annotations

from lal_imli.contracts import QuestionTest, SchemaProposal, SpecBundle, ValidationReport
from lal_imli.instrumentation.test_suite import build_tests
from lal_imli.tracing import traced


# STUB — OWNER B replaces this
@traced("instrumentation.validate", kind="tool")
def validate(spec: SpecBundle, schema: SchemaProposal, attempt: int) -> ValidationReport:
    """Run one create -> load -> test attempt. Real version executes schema.ddl
    and schema.mapping_sql in staging, then runs each QuestionTest for real and
    fills in .passed/.rows/.ms/.bytes_read.
    """
    staging_table = f"staging.{spec.spec_id}_events_v{schema.version}"
    tests: list[QuestionTest] = []
    for t in build_tests(spec, staging_table):
        t.passed = True
        t.rows = 4 if "GROUP BY" in t.sql else 1
        t.ms = 12.5
        t.bytes_read = 204_800
        tests.append(t)

    return ValidationReport(
        attempt=attempt,
        staging_table=staging_table,
        errors=[],
        tests=tests,
        rejects={"malformed_json": 3},
    )
