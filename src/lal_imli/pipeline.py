"""FROZEN — the orchestrator. Imports concrete classes/functions from all four
packages and runs the pipeline end to end:

    land -> profile -> quality -> design -> validate(retry<=3) -> gate ->
    promote -> context_diff -> analyze -> package

Nobody edits this file solo — it's written completely against the stubs so
every owner can build against a working `make run` from hour 1. If the
orchestration itself needs to change, that's a contract-tier change: propose
it, get all four acks, land it in one commit (see docs/CONTRACTS.md).

Usage:
    python -m lal_imli.pipeline --spec 01_express_checkout [--auto-approve]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from lal_imli.analytics.executor import execute_plan
from lal_imli.analytics.planner import plan as analytics_plan
from lal_imli.analytics.synthesizer import synthesize
from lal_imli.config import get_settings
from lal_imli.contracts import RunArtifacts, SpecBundle
from lal_imli.instrumentation.designer import design
from lal_imli.instrumentation.profiler import profile as run_profile
from lal_imli.instrumentation.validator import validate
from lal_imli.platform_.context_agent import bootstrap as bootstrap_context
from lal_imli.platform_.context_agent import diff_context
from lal_imli.platform_.databases import land, promote
from lal_imli.platform_.quality import check_quality
from lal_imli.tracing import new_run, trace_url
from lal_imli.ui.components.gate import request_gate_decision


def _load_spec_bundle(spec_id: str) -> SpecBundle:
    settings = get_settings()
    spec_dir = settings.atlys_package_dir / "specs" / spec_id
    feature_name = spec_id.split("_", 1)[1].replace("_", " ").title() if "_" in spec_id else spec_id
    return SpecBundle(
        spec_id=spec_id,
        spec_md_path=str(spec_dir / "spec.md"),
        events_path=str(spec_dir / "events.ndjson"),
        extra_files=[],
        feature_name=feature_name,
    )


def _safe_dir_name(run_id: str) -> str:
    return run_id.replace(":", "_")


def run_pipeline(spec_id: str, auto_approve: bool) -> RunArtifacts:
    settings = get_settings()
    run_id = new_run(spec_id)
    spec = _load_spec_bundle(spec_id)

    # 1. land — copy raw events into the raw database
    raw_table = land(spec)

    # 2. profile — what does the raw data actually look like
    profile_result = run_profile(spec)

    # 3. quality — dedup / malformed / quarantine, ahead of designing against it
    quality_report = check_quality(spec_id, raw_table)

    # 4. context — bootstrap/read the current context pack
    context = bootstrap_context()

    # 5. design -> validate, retry up to VALIDATION_MAX_ATTEMPTS
    attempt = 1
    schema = design(spec, profile_result, context, version=attempt)
    validation = validate(spec, schema, attempt)
    while not validation.ok and attempt < settings.validation_max_attempts:
        attempt += 1
        schema = design(spec, profile_result, context, version=attempt)
        validation = validate(spec, schema, attempt)

    # 6. gate — human (or auto) approval before promotion; same code path either way
    request_gate_decision(run_id, schema, auto_approve=auto_approve or settings.auto_approve)

    # 7. promote — staging -> prod
    promote(spec_id, validation.staging_table)

    # 8. context_diff — what changed, what contradicts
    context_diff = diff_context(schema, profile_result)

    # 9. analyze — plan -> execute -> synthesize
    query_plan = analytics_plan(spec_id, context)
    evidence = execute_plan(query_plan)
    insights = synthesize(spec_id, context, evidence)

    out_dir = Path("out") / spec_id / _safe_dir_name(run_id)

    artifacts = RunArtifacts(
        run_id=run_id,
        trace_url=trace_url(),
        spec_id=spec_id,
        profile=profile_result,
        schema=schema,
        validation=validation,
        quality=quality_report,
        context_diff=context_diff,
        insights=insights,
        out_dir=str(out_dir),
    )

    # 10. package — write out/<spec_id>/<run_id>/*
    _write_artifacts(out_dir, artifacts)
    return artifacts


def _write_artifacts(out_dir: Path, artifacts: RunArtifacts) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)

    (out_dir / "profile.json").write_text(artifacts.profile.model_dump_json(indent=2))
    (out_dir / "ddl.sql").write_text(artifacts.schema.ddl)
    (out_dir / "mvs.sql").write_text("\n\n".join(artifacts.schema.mv_ddl) or "-- no materialized views\n")
    (out_dir / "tests.json").write_text(
        json.dumps([t.model_dump() for t in artifacts.validation.tests], indent=2, default=str)
    )
    (out_dir / "quality.json").write_text(artifacts.quality.model_dump_json(indent=2))

    insights_md = [f"# Insights — {artifacts.spec_id}", "", f"Trace: {artifacts.trace_url or '(tracing not configured)'}", ""]
    if not artifacts.insights:
        insights_md.append("_No insights produced this run._")
    for ins in artifacts.insights:
        insights_md += [
            f"## {ins.headline}",
            "",
            ins.so_what,
            "",
            f"**Confidence:** {ins.confidence:.0%}  ",
            f"**Action:** {ins.action}",
            "",
        ]
        if ins.caveats:
            insights_md.append("**Caveats:**")
            insights_md += [f"- {c}" for c in ins.caveats]
            insights_md.append("")
    (out_dir / "insights.md").write_text("\n".join(insights_md))

    diff_md = [f"# Context diff — {artifacts.spec_id}", ""]
    diff_md.append(f"New tables: {', '.join(artifacts.context_diff.new_tables) or 'none'}")
    diff_md.append(f"New metrics: {', '.join(artifacts.context_diff.new_metrics) or 'none'}")
    diff_md.append(f"New entities: {', '.join(artifacts.context_diff.new_entities) or 'none'}")
    diff_md.append("")
    if artifacts.context_diff.contradictions:
        diff_md.append("## Contradictions")
        for c in artifacts.context_diff.contradictions:
            diff_md += [f"- **[{c.severity}] {c.claim}** ({c.source_ref}) — {c.evidence_result}"]
    (out_dir / "context_diff.md").write_text("\n".join(diff_md))

    (out_dir / "trace_url.txt").write_text(artifacts.trace_url or "")
    (out_dir / "run.json").write_text(artifacts.model_dump_json(indent=2))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the lal_imli pipeline for one spec.")
    parser.add_argument("--spec", required=True, help="Spec directory name, e.g. 01_express_checkout")
    parser.add_argument("--auto-approve", action="store_true", help="Skip the interactive gate")
    args = parser.parse_args(argv)

    artifacts = run_pipeline(args.spec, auto_approve=args.auto_approve)
    print(f"run_id={artifacts.run_id}")
    print(f"out_dir={artifacts.out_dir}")
    print(f"insights={len(artifacts.insights)}  contradictions={len(artifacts.context_diff.contradictions)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
