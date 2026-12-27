"""Direct route, solver start boundary and point verdict for P0590."""

from pathlib import Path

import pytest

from pyflightstream.cases import CampaignConfigError
from pyflightstream.cases import _fsi_external as wiring
from pyflightstream.run import _pending
from pyflightstream.script import Script
from pyflightstream.workspace.fsi_external_setup import resolve_external_fsi
from tests.tier1_offline.test_aeroelastic_typed_setup import (
    verified_marking_registry as verified_marking_registry,
)
from tests.tier1_offline.test_fsig_fixed_wing import steady_wing_case
from tests.tier1_offline.test_g06_actuator_disc import _lines
from tests.tier1_offline.test_p0590_modal_inputs import modal_input
from tests.tier1_offline.test_workflows import _golden_fluid


def wing(tmp_path):
    case = steady_wing_case(tmp_path)
    structure = resolve_external_fsi(modal_input(tmp_path))
    return case.model_copy(
        update={
            "fluid": _golden_fluid(),
            "fsi": None,
            "fsi_external": structure,
            "fsi_provenance": structure.provenance(),
        }
    )


@pytest.mark.parametrize("build", ["26.127", "27.060", "26.125"])
def test_p0590_build(tmp_path, build):
    case = wing(tmp_path)
    script = Script(build)
    script._simulation_length_unit = "METER"
    with pytest.raises(CampaignConfigError, match="licensed"):
        wiring.validate_external_fsi(case, script, workflow="steady", continuation=False)


@pytest.mark.parametrize("change", ["rotor", "unsteady", "symmetry", "stl", "families"])
def test_p0590_row(tmp_path, change):
    case = wing(tmp_path)
    if change == "symmetry":
        case = case.model_copy(update={"variables": {**case.variables, "SYMMETRY": "YES"}})
    if change == "stl":
        case = case.model_copy(update={"geometry": "wing.stl"})
    if change == "families":
        case = case.model_copy(update={"inventory": ["Wing", "Tail"]})
    flow = {"unsteady": "unsteady", "rotor": "unsteady_rotor"}.get(change, "steady")
    script = Script("26.127")
    script._simulation_length_unit = "METER"
    with pytest.raises(CampaignConfigError, match="steady|OBJ|symmetry|family"):
        wiring.validate_external_fsi(case, script, workflow=flow, continuation=False)


def emitted(tmp_path, monkeypatch, build="26.127", *, moment_point=None):
    case = wing(tmp_path)
    if moment_point is not None:
        reference = case.reference.model_copy(update={"moment_point_m": moment_point})
        case = case.model_copy(update={"reference": reference})
    from pyflightstream.cases import fsi_workspace as ws

    monkeypatch.setattr(wiring, "_MEASURED_MODAL", frozenset({build}))
    boundaries = Path(case.boundaries_file)
    boundaries.write_text(boundaries.read_text().replace("26.124", build))
    _, script = _lines(case, build)
    assert ws.is_steady_aeroelastic_script(script.render())
    return case, script


@pytest.mark.parametrize("build", ["26.127", "27.060"])
def test_p0590_direct(tmp_path, monkeypatch, build):
    _, script = emitted(tmp_path, monkeypatch, build)
    lines = script.render().strip().splitlines()
    assert "SET_DIRECT_AEROELASTIC_MESH_MORPHING 2 RIGID" in lines
    assert not any(line.startswith("IMPORT_AEROELASTIC_STRUCTURAL_NODES") for line in lines)
    assert lines[-1] == "EXECUTE_AEROELASTIC_ANALYSIS"
    assert "SET_AEROELASTIC_ITERATIONS 30" in lines
    assert "modal.yaml" in script.pending_input_files


def test_p0590_offset_moment_point(tmp_path, monkeypatch):
    with pytest.raises(CampaignConfigError, match=r"moment reference point.*\(0.0, 0.0, 0.0\)"):
        emitted(tmp_path, monkeypatch, moment_point=(0.0, 0.5, 0.0))


def test_p0590_staging_prevents_launch(tmp_path, monkeypatch):
    case, script = emitted(tmp_path, monkeypatch)
    folder = tmp_path / "point"
    monkeypatch.setattr(
        "pyflightstream.fsi.external._run_program", lambda *args: (None, 0, "prep diagnostic")
    )
    with pytest.raises(CampaignConfigError, match="prep diagnostic"):
        _pending._write_pending_files(script, folder, case=case, recorded={})
