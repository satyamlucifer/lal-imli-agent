"""Staged workflow tests (upload → instrument → question → publish)."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

from lal_imli.contracts import (
    ContextDiff,
    ContextPack,
    EvidenceRow,
    Insight,
    ProfileResult,
    QualityReport,
    SchemaProposal,
    ValidationReport,
)
from lal_imli.workflow import (
    add_preprod_question,
    append_pm_questions_to_spec,
    load_spec_bundle,
    publish,
    save_upload,
)


def test_save_upload_and_load_bundle(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("lal_imli.workflow.UPLOADS_ROOT", tmp_path / "out" / "uploads")
    bundle = save_upload(
        "demo_feature",
        spec_md="# Demo\n\n## Questions the PM will ask\n- Does it convert?\n",
        events_ndjson='{"event":"x","id":"1"}\n',
        feature_name="Demo Feature",
    )
    assert bundle.spec_id == "demo_feature"
    assert Path(bundle.events_path).exists()
    assert "Does it convert" in Path(bundle.spec_md_path).read_text()
    again = load_spec_bundle("demo_feature")
    assert again.events_path == bundle.events_path


def test_append_pm_questions_dedupes(tmp_path):
    spec_path = tmp_path / "spec.md"
    spec_path.write_text("# S\n\n## Questions the PM will ask\n- Alpha?\n")
    from lal_imli.contracts import SpecBundle

    spec = SpecBundle(
        spec_id="t",
        spec_md_path=str(spec_path),
        events_path=str(tmp_path / "e.ndjson"),
        feature_name="T",
    )
    (tmp_path / "e.ndjson").write_text("{}\n")
    append_pm_questions_to_spec(spec, ["Alpha?", "Beta?"])
    text = spec_path.read_text()
    assert text.count("Alpha?") == 1
    assert "Beta?" in text


def test_add_preprod_question_and_publish(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    out = tmp_path / "out" / "01_express_checkout" / "run1"
    out.mkdir(parents=True)
    monkeypatch.setattr("lal_imli.workflow.OUT_ROOT", tmp_path / "out")
    monkeypatch.setattr("lal_imli.workflow.UPLOADS_ROOT", tmp_path / "out" / "uploads")

    schema = SchemaProposal(
        version=1,
        ddl="CREATE TABLE t (id String) ENGINE=MergeTree ORDER BY id",
        mapping_sql="INSERT INTO t SELECT 1",
        order_by_reason="r",
    )
    validation = ValidationReport(attempt=1, staging_table="staging.express_checkout_v1", errors=[], tests=[])
    profile = ProfileResult(spec_id="01_express_checkout", event_types=["e"], columns=[])
    quality = QualityReport(total_rows=10, accepted=10, quarantined=0)

    (out / "schema.json").write_text(schema.model_dump_json())
    (out / "validation.json").write_text(validation.model_dump_json())
    (out / "profile.json").write_text(profile.model_dump_json())
    (out / "quality.json").write_text(quality.model_dump_json())
    stage = {
        "spec_id": "01_express_checkout",
        "run_id": "01_express_checkout:t",
        "stage": "instrumented",
        "staging_table": "staging.express_checkout_v1",
        "schema_version": 1,
        "extra_questions": [],
        "out_dir": str(out),
        "updated_at": "2026-01-01T00:00:00+00:00",
    }
    (out / "stage.json").write_text(json.dumps(stage))

    st = add_preprod_question("01_express_checkout", "Is iOS OTP worse?")
    assert "Is iOS OTP worse?" in st.extra_questions
    assert st.stage == "revising"

    with patch("lal_imli.workflow.promote", return_value="prod.01_express_checkout_events") as promo:
        with patch("lal_imli.workflow.bootstrap_context") as boot:
            boot.return_value = ContextPack(
                version=1,
                markdown="- K1: iOS WebKit OTP",
                table_count=8,
                metric_count=1,
                rendered_at=__import__("datetime").datetime.now(__import__("datetime").UTC),
            )
            with patch("lal_imli.workflow.diff_context", return_value=ContextDiff(new_tables=["prod.t"])):
                with patch("lal_imli.workflow.analytics_plan", return_value=[]):
                    with patch(
                        "lal_imli.workflow.execute_plan",
                        return_value=[
                            EvidenceRow(
                                dimension="device_type",
                                segment="ios",
                                metric="otp",
                                value=0.8,
                                n=100,
                                query_id="q1",
                            )
                        ],
                    ):
                        with patch(
                            "lal_imli.workflow.synthesize",
                            return_value=[
                                Insight(
                                    headline="h",
                                    so_what="s",
                                    evidence=[],
                                    confidence=0.7,
                                    action="a",
                                )
                            ],
                        ):
                            arts = publish("01_express_checkout")
    promo.assert_called_once()
    assert arts.insights
    assert json.loads((out / "stage.json").read_text())["stage"] == "published"
