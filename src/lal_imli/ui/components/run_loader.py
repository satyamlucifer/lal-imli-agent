"""OWNER D — shared helper: find and load RunArtifacts from out/<spec>/<run>/run.json.

Real, not a stub — trivial filesystem glue, but every page needs it so it lives
here once rather than copy-pasted into each page.
"""

from __future__ import annotations

import json
from pathlib import Path

from lal_imli.contracts import RunArtifacts

OUT_DIR = Path("out")


def list_specs() -> list[str]:
    if not OUT_DIR.exists():
        return []
    return sorted(p.name for p in OUT_DIR.iterdir() if p.is_dir())


def list_runs(spec_id: str) -> list[str]:
    spec_dir = OUT_DIR / spec_id
    if not spec_dir.exists():
        return []
    return sorted((p.name for p in spec_dir.iterdir() if p.is_dir()), reverse=True)


def load_run(spec_id: str, run_dir: str) -> RunArtifacts | None:
    run_json = OUT_DIR / spec_id / run_dir / "run.json"
    if not run_json.exists():
        return None
    return RunArtifacts.model_validate(json.loads(run_json.read_text()))


def load_latest(spec_id: str) -> RunArtifacts | None:
    runs = list_runs(spec_id)
    if not runs:
        return None
    return load_run(spec_id, runs[0])
