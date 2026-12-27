"""P0590-REPAIRS: an IGES export preserves trimmed face areas (FR-1104)."""

import json

import pytest

from pyflightstream.workspace.geometry_pipeline import run_geometry
from tests.tier1_offline._kernel_support import kernel_or_skip


@pytest.mark.requirement("FR-1104")
def test_p0590_rounded_wing_survives_read_back(tmp_path, monkeypatch):
    from tests.tier1_offline.test_p0570_geometry_config import FIXTURE

    monkeypatch.setenv("PYFLIGHTSTREAM_GMSH_ISOLATE", "0")
    kernel_or_skip()
    report = run_geometry(FIXTURE, out=tmp_path, until="S11.R")
    assert report["stages"][-1]["stage"] == "S11.R", report["message"]
    assert report["status"] in {"accepted", "incomplete"}, report["message"]
    data = json.loads((tmp_path / "S11.R.json").read_text(encoding="utf-8"))
    check = next(c for c in data["checks"] if c["id"] == "area.read_back")
    assert check["measured"] <= check["limit"] == 0.001
    assert all(c["status"] == "passed" for c in data["checks"])


@pytest.mark.requirement("NFR-52")
def test_p0590_lost_trim_identifies_the_face_and_the_remedy(tmp_path, monkeypatch):
    from pyflightstream.workspace import _geom_export

    face = {"name": "panel_1", "area_m2": 0.5, "iges": "panel_1.igs"}
    piece = {
        "component": "panel",
        "file": "panel.igs",
        "face_records": [face],
        "source_area_m2": 1.0,
        "free_edges": 0,
    }

    def inspect(path, tolerance=None):
        return {"pid": 1, "edges": [], "areas": [1.0 if path.name == face["iges"] else 0.5]}

    monkeypatch.setattr(_geom_export, "_inspect", inspect)
    record = _geom_export.read_back(tmp_path, {"pieces": [piece]}, 0.0001)
    failed = next(c for c in record["checks"] if c["id"] == "area.read_back")
    assert failed["status"] == "failed" and failed["limit"] == 0.001
    assert failed["measured"] == pytest.approx(1.0)
    assert all(s in failed["note"] for s in ("panel_1", "0.5", "1", "trim"))
