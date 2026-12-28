"""Tier 1, 0.59.0: findings of the architect review of the merged lanes."""

import json
from pathlib import Path

import pytest


def test_assembled_water_uses_the_declared_version(tmp_path):
    from pyflightstream.run.records import assemble_records
    from tests.tier1_offline.test_goal024_sweep_any_variable import SEA
    from tests.tier1_offline.test_p0320_b3_post_records import _from_sims_workspace

    workspace = _from_sims_workspace(tmp_path, printed_velocity="8.000")
    matrix = workspace.root / "matriz.fs"
    matrix.write_text(
        matrix.read_text()
        .replace("26.123", "lab")
        .replace("MACH:0.2, REmi:11.7716754", "TASmps:8.0")
    )
    (workspace.inputs_dir / "executables.toml").write_text(
        'lab = { path = "C:/fs/FlightStream.exe", version = "27.060" }'
    )
    (workspace.inputs_dir / "setups/s001.toml").write_text(f'fluid="{SEA}"')
    records, refusals = assemble_records(workspace.root, "matriz")
    water = [record for record in records if record.sim_id == "6001"]
    assert water, refusals
    assert {record.fs_version_requested for record in water} == {"27.060"}


@pytest.mark.parametrize("table", ["fluid", "notes"])
def test_a_display_alias_selects_the_27060_features(tmp_path, table):
    if table == "fluid":
        from tests.tier1_offline.test_goal024_sweep_any_variable import SEA, _wet_plan

        case = _wet_plan(tmp_path, setup=f'fluid="{SEA}"', version="27.06")
        assert case.solver.fluid == SEA
    else:
        from tests.tier1_offline.test_matrix_run import _notes_case

        assert _notes_case(tmp_path, 'text=["wet"]', version="27.06").notes.text == ["wet"]


def test_calls_are_judged_in_call_order(tmp_path, monkeypatch):
    from pyflightstream.fsi.external import ARCHIVE_RECORD
    from pyflightstream.fsi.modal_interface import call_failure

    for number in (1, 2, 3):
        folder = tmp_path / "fsi_archive" / f"call_{number:04d}"
        folder.mkdir(parents=True)
        (folder / ARCHIVE_RECORD).write_text(
            json.dumps({"call": number, "verdict": "passed", "reason": ""})
        )
    listed = Path.glob
    # A file system may list a folder in any order.
    monkeypatch.setattr(Path, "glob", lambda self, p: iter(sorted(listed(self, p), reverse=True)))
    assert call_failure(tmp_path) is None


def test_trips_are_gated_and_their_probe_opens_the_gate(tmp_path):
    from pyflightstream.workspace import plan_mark_boundaries
    from pyflightstream.workspace._mark_boundaries import EVIDENCE_GATED
    from tests.tier1_offline.test_p0590_trips_marking import _wing

    assert "IMPORT_TRIP_EDGES_FROM_FILE" in EVIDENCE_GATED
    plan = plan_mark_boundaries(_wing(tmp_path))
    assert "IMPORT_TRIP_EDGES_FROM_FILE" in plan.script
    # Verified on 27.060 by CMP-27060_2026-12-28_final.
    assert "IMPORT_TRIP_EDGES_FROM_FILE" not in plan.awaiting_evidence
