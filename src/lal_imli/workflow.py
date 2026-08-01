"""Staged product workflow (does NOT edit frozen pipeline.py).

Stages:
  1. instrument — land → profile → quality → design → validate(retry) → leave in staging
  2. preprod PM loop — add questions / revise schema (still staging)
  3. publish — promote staging → prod → context_diff → analytics insights

Artifacts live under out/<spec_id>/<run>/ with stage.json tracking state.
Uploads live under out/uploads/<spec_id>/{spec.md,events.ndjson}.
"""

from __future__ import annotations

import json
import shutil
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from lal_imli.analytics.executor import execute_plan
from lal_imli.analytics.planner import plan as analytics_plan
from lal_imli.analytics.synthesizer import synthesize
from lal_imli.config import get_settings
from lal_imli.contracts import (
    ContextDiff,
    Insight,
    ProfileResult,
    QualityReport,
    RunArtifacts,
    SchemaProposal,
    SpecBundle,
    ValidationReport,
)
from lal_imli.instrumentation.designer import design
from lal_imli.instrumentation.profiler import profile as run_profile
from lal_imli.instrumentation.validator import validate
from lal_imli.platform_.context_agent import bootstrap as bootstrap_context
from lal_imli.platform_.context_agent import diff_context
from lal_imli.platform_.databases import land, promote
from lal_imli.platform_.quality import check_quality
from lal_imli.tracing import new_run, trace_url
from lal_imli.ui.components.gate import write_pending

StageName = Literal["instrumented", "revising", "published"]

UPLOADS_ROOT = Path("out") / "uploads"
OUT_ROOT = Path("out")


@dataclass
class StageState:
    spec_id: str
    run_id: str
    stage: StageName
    staging_table: str
    schema_version: int
    extra_questions: list[str] = field(default_factory=list)
    out_dir: str = ""
    updated_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> StageState:
        return cls(
            spec_id=str(data["spec_id"]),
            run_id=str(data["run_id"]),
            stage=data["stage"],  # type: ignore[arg-type]
            staging_table=str(data.get("staging_table", "")),
            schema_version=int(data.get("schema_version", 1)),
            extra_questions=list(data.get("extra_questions") or []),
            out_dir=str(data.get("out_dir", "")),
            updated_at=str(data.get("updated_at", "")),
        )


def _safe_dir_name(run_id: str) -> str:
    return run_id.replace(":", "_")


def _now() -> str:
    return datetime.now(UTC).isoformat()


def upload_dir(spec_id: str) -> Path:
    return UPLOADS_ROOT / spec_id


def save_upload(
    spec_id: str,
    *,
    spec_md: str | bytes,
    events_ndjson: str | bytes,
    feature_name: str | None = None,
) -> SpecBundle:
    """Persist uploaded spec.md + events.ndjson under out/uploads/<spec_id>/."""
    dest = upload_dir(spec_id)
    dest.mkdir(parents=True, exist_ok=True)
    spec_path = dest / "spec.md"
    events_path = dest / "events.ndjson"
    if isinstance(spec_md, bytes):
        spec_path.write_bytes(spec_md)
    else:
        spec_path.write_text(spec_md)
    if isinstance(events_ndjson, bytes):
        events_path.write_bytes(events_ndjson)
    else:
        events_path.write_text(events_ndjson)
    meta = {"feature_name": feature_name or spec_id.replace("_", " ").title()}
    (dest / "meta.json").write_text(json.dumps(meta, indent=2))
    return load_spec_bundle(spec_id)


def load_spec_bundle(spec_id: str) -> SpecBundle:
    """Prefer uploaded package; fall back to ATLYS_PACKAGE_DIR specs."""
    uploaded = upload_dir(spec_id)
    if (uploaded / "events.ndjson").exists() and (uploaded / "spec.md").exists():
        feature = spec_id
        meta_path = uploaded / "meta.json"
        if meta_path.exists():
            try:
                feature = json.loads(meta_path.read_text()).get("feature_name") or feature
            except json.JSONDecodeError:
                pass
        if "_" in spec_id and feature == spec_id:
            feature = spec_id.split("_", 1)[1].replace("_", " ").title()
        return SpecBundle(
            spec_id=spec_id,
            spec_md_path=str(uploaded / "spec.md"),
            events_path=str(uploaded / "events.ndjson"),
            extra_files=[],
            feature_name=str(feature),
        )

    settings = get_settings()
    spec_dir = Path(settings.atlys_package_dir) / "specs" / spec_id
    feature_name = spec_id.split("_", 1)[1].replace("_", " ").title() if "_" in spec_id else spec_id
    return SpecBundle(
        spec_id=spec_id,
        spec_md_path=str(spec_dir / "spec.md"),
        events_path=str(spec_dir / "events.ndjson"),
        extra_files=[],
        feature_name=feature_name,
    )


def append_pm_questions_to_spec(spec: SpecBundle, questions: list[str]) -> None:
    """Ensure PM questions appear under the standard heading (deduped)."""
    if not questions:
        return
    path = Path(spec.spec_md_path)
    text = path.read_text() if path.exists() else "# Spec\n"
    heading = "## Questions the PM will ask"
    existing = set()
    if heading in text:
        capture = False
        for line in text.splitlines():
            if line.strip() == heading:
                capture = True
                continue
            if capture and line.startswith("## "):
                break
            if capture and line.strip().startswith("- "):
                existing.add(line.strip()[2:].strip().lower())
    new_qs = [q.strip() for q in questions if q.strip() and q.strip().lower() not in existing]
    if not new_qs:
        return
    bullets = "\n".join(f"- {q}" for q in new_qs)
    if heading in text:
        path.write_text(text.rstrip() + "\n" + bullets + "\n")
    else:
        path.write_text(text.rstrip() + f"\n\n{heading}\n{bullets}\n")



def stage_path(spec_id: str, run_id: str) -> Path:
    return OUT_ROOT / spec_id / _safe_dir_name(run_id) / "stage.json"


def write_stage(state: StageState) -> Path:
    state.updated_at = _now()
    if state.out_dir:
        path = Path(state.out_dir) / "stage.json"
    else:
        path = stage_path(state.spec_id, state.run_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state.to_dict(), indent=2))
    return path


def read_stage(spec_id: str, run_id: str) -> StageState | None:
    # Prefer out_dir layout if present under OUT_ROOT by scanning
    path = stage_path(spec_id, run_id)
    if path.exists():
        return StageState.from_dict(json.loads(path.read_text()))
    root = OUT_ROOT / spec_id
    if root.exists():
        for d in root.iterdir():
            sp = d / "stage.json"
            if not sp.exists():
                continue
            try:
                st = StageState.from_dict(json.loads(sp.read_text()))
            except (json.JSONDecodeError, KeyError):
                continue
            if st.run_id == run_id:
                return st
    return None


def latest_stage(spec_id: str) -> StageState | None:
    root = OUT_ROOT / spec_id
    if not root.exists():
        return None
    candidates: list[StageState] = []
    for d in root.iterdir():
        if not d.is_dir():
            continue
        sp = d / "stage.json"
        if sp.exists():
            try:
                candidates.append(StageState.from_dict(json.loads(sp.read_text())))
            except (json.JSONDecodeError, KeyError):
                continue
    if not candidates:
        return None
    candidates.sort(key=lambda s: s.updated_at or s.run_id, reverse=True)
    return candidates[0]


def list_preprod_runs(spec_id: str) -> list[StageState]:
    root = OUT_ROOT / spec_id
    if not root.exists():
        return []
    out: list[StageState] = []
    for d in root.iterdir():
        if not d.is_dir():
            continue
        sp = d / "stage.json"
        if not sp.exists():
            continue
        try:
            st = StageState.from_dict(json.loads(sp.read_text()))
        except (json.JSONDecodeError, KeyError):
            continue
        if st.stage in {"instrumented", "revising"}:
            out.append(st)
    out.sort(key=lambda s: s.updated_at or s.run_id, reverse=True)
    return out


def _write_partial_artifacts(
    out_dir: Path,
    *,
    run_id: str,
    spec_id: str,
    profile: ProfileResult,
    schema: SchemaProposal,
    validation: ValidationReport,
    quality: QualityReport,
    context_diff: ContextDiff | None = None,
    insights: list[Insight] | None = None,
) -> RunArtifacts:
    out_dir.mkdir(parents=True, exist_ok=True)
    artifacts = RunArtifacts(
        run_id=run_id,
        trace_url=trace_url(),
        spec_id=spec_id,
        profile=profile,
        schema=schema,
        validation=validation,
        quality=quality,
        context_diff=context_diff or ContextDiff(),
        insights=insights or [],
        out_dir=str(out_dir),
    )
    (out_dir / "profile.json").write_text(artifacts.profile.model_dump_json(indent=2))
    (out_dir / "ddl.sql").write_text(artifacts.schema.ddl)
    (out_dir / "mvs.sql").write_text("\n\n".join(artifacts.schema.mv_ddl) or "-- no materialized views\n")
    (out_dir / "tests.json").write_text(
        json.dumps([t.model_dump() for t in artifacts.validation.tests], indent=2, default=str)
    )
    (out_dir / "quality.json").write_text(artifacts.quality.model_dump_json(indent=2))
    (out_dir / "trace_url.txt").write_text(artifacts.trace_url or "")
    (out_dir / "run.json").write_text(artifacts.model_dump_json(indent=2))
    status = {
        "stage": "preprod" if not insights else "published",
        "staging_table": validation.staging_table,
        "ready_to_publish": bool(validation.ok) and not insights,
    }
    (out_dir / "preprod_status.json").write_text(json.dumps(status, indent=2))
    return artifacts


def instrument(spec_id: str, extra_questions: list[str] | None = None) -> StageState:
    """Land + design + validate into staging; do NOT promote. Opens PM gate pending."""
    settings = get_settings()
    run_id = new_run(spec_id)
    spec = load_spec_bundle(spec_id)
    extras = [q.strip() for q in (extra_questions or []) if q.strip()]
    if extras:
        # Work on a copy under uploads so Atlys package stays read-only
        dest = upload_dir(spec_id)
        dest.mkdir(parents=True, exist_ok=True)
        if not (dest / "spec.md").exists():
            shutil.copy2(spec.spec_md_path, dest / "spec.md")
        if not (dest / "events.ndjson").exists():
            shutil.copy2(spec.events_path, dest / "events.ndjson")
        spec = load_spec_bundle(spec_id)
        append_pm_questions_to_spec(spec, extras)

    raw_table = land(spec)
    profile_result = run_profile(spec)
    quality_report = check_quality(spec_id, raw_table)
    context = bootstrap_context()

    attempt = 1
    schema = design(spec, profile_result, context, version=attempt)
    validation = validate(spec, schema, attempt)
    while not validation.ok and attempt < settings.validation_max_attempts:
        attempt += 1
        schema = design(spec, profile_result, context, version=attempt)
        validation = validate(spec, schema, attempt)

    out_dir = OUT_ROOT / spec_id / _safe_dir_name(run_id)
    _write_partial_artifacts(
        out_dir,
        run_id=run_id,
        spec_id=spec_id,
        profile=profile_result,
        schema=schema,
        validation=validation,
        quality=quality_report,
    )

    # Persist schema blob for revise/publish
    (out_dir / "schema.json").write_text(schema.model_dump_json(indent=2))
    (out_dir / "validation.json").write_text(validation.model_dump_json(indent=2))

    write_pending(run_id, schema)

    state = StageState(
        spec_id=spec_id,
        run_id=run_id,
        stage="instrumented",
        staging_table=validation.staging_table,
        schema_version=schema.version,
        extra_questions=extras,
        out_dir=str(out_dir),
    )
    write_stage(state)
    return state


def add_preprod_question(spec_id: str, question: str, run_id: str | None = None) -> StageState:
    """Queue a PM question for the next revise/instrument pass."""
    state = read_stage(spec_id, run_id) if run_id else latest_stage(spec_id)
    if state is None:
        raise ValueError(f"No preprod run found for {spec_id}")
    if state.stage == "published":
        raise ValueError("Run already published — use analytics chat instead")
    q = question.strip()
    if q and q not in state.extra_questions:
        state.extra_questions.append(q)
    state.stage = "revising"
    write_stage(state)
    # Also mirror into a questions queue file for the UI
    qpath = Path(state.out_dir) / "pm_questions.json"
    qpath.write_text(json.dumps(state.extra_questions, indent=2))
    return state


def revise(spec_id: str, run_id: str | None = None) -> StageState:
    """Re-run design/validate with accumulated PM questions (still staging)."""
    prev = read_stage(spec_id, run_id) if run_id else latest_stage(spec_id)
    if prev is None:
        raise ValueError(f"No preprod run for {spec_id}")
    return instrument(spec_id, extra_questions=prev.extra_questions)


def publish(spec_id: str, run_id: str | None = None) -> RunArtifacts:
    """Promote staging → prod and run analytics insights."""
    state = read_stage(spec_id, run_id) if run_id else latest_stage(spec_id)
    if state is None:
        raise ValueError(f"No preprod run for {spec_id}")
    if state.stage == "published":
        # Return existing artifacts
        run_path = Path(state.out_dir) / "run.json"
        return RunArtifacts.model_validate_json(run_path.read_text())

    out_dir = Path(state.out_dir)
    schema = SchemaProposal.model_validate_json((out_dir / "schema.json").read_text())
    validation = ValidationReport.model_validate_json((out_dir / "validation.json").read_text())
    profile = ProfileResult.model_validate_json((out_dir / "profile.json").read_text())
    quality = QualityReport.model_validate_json((out_dir / "quality.json").read_text())

    if not validation.ok:
        raise ValueError(f"Cannot publish: validation failed — {validation.errors[:3]}")

    promote(spec_id, validation.staging_table)
    context = bootstrap_context()
    context_diff = diff_context(schema, profile)
    query_plan = analytics_plan(spec_id, context)
    evidence = execute_plan(query_plan)
    insights = synthesize(spec_id, context, evidence)

    artifacts = _write_partial_artifacts(
        out_dir,
        run_id=state.run_id,
        spec_id=spec_id,
        profile=profile,
        schema=schema,
        validation=validation,
        quality=quality,
        context_diff=context_diff,
        insights=insights,
    )

    # insights.md
    lines = [f"# Insights — {spec_id}", "", f"Trace: {artifacts.trace_url or '(none)'}", ""]
    for ins in insights:
        lines += [f"## {ins.headline}", "", ins.so_what, "", f"**Action:** {ins.action}", ""]
    (out_dir / "insights.md").write_text("\n".join(lines))

    diff_md = [
        f"# Context diff — {spec_id}",
        "",
        f"New tables: {', '.join(context_diff.new_tables) or 'none'}",
        f"New metrics: {', '.join(context_diff.new_metrics) or 'none'}",
        "",
    ]
    (out_dir / "context_diff.md").write_text("\n".join(diff_md))

    state.stage = "published"
    write_stage(state)
    return artifacts
