"""User-facing refusals and forms of the 0.59.0 keys."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from pyflightstream._errors import PyflightstreamError
from pyflightstream.cases import CampaignConfigError, PortBoundary, SolverSettings
from pyflightstream.workspace.fsi_external_setup import resolve_external_fsi
from pyflightstream.workspace.sidecars import read_boundary_declarations
from tests.tier1_offline.test_goal024_sweep_any_variable import SEA, _wet_plan
from tests.tier1_offline.test_matrix_run import _notes_case
from tests.tier1_offline.test_p0590_modal_inputs import ROW, modal_input


def test_f1_the_alias_selects_water_and_notes(tmp_path):
    case = _wet_plan(tmp_path / "a", setup=f'fluid="{SEA}"', version="27.06")
    assert case.fluid.density_kg_m3 == 1022
    assert _notes_case(tmp_path / "b", 'text=["wet"]', version="27.06").notes.text == ["wet"]


@pytest.mark.parametrize(
    "old, new, key",
    [
        ("inputs = [", "timeout = 3\ninputs = [", "timeout"),
        ('program = "modal"\n', 'program = "modal"\nexecutable = "x.exe"\n', "executable"),
    ],
)
def test_f2_a_modal_input_is_judged_as_one(tmp_path, old, new, key):
    with pytest.raises(PyflightstreamError) as refused:
        resolve_external_fsi(modal_input(tmp_path, ROW.replace(old, new)))
    text = str(refused.value)
    assert key in text
    assert "1 validation error" in text
    assert "structural_nodes" not in text


def test_f2_an_unregistered_program_shows_the_entry(tmp_path):
    source = modal_input(tmp_path)
    (source.parents[1] / "structural_programs.toml").unlink()
    with pytest.raises(PyflightstreamError, match='interface = "modal".*structural_programs.local'):
        resolve_external_fsi(source)


def test_f3_a_port_refusal_names_the_port(tmp_path):
    sidecar = tmp_path / "duct.obj.boundaries.toml"
    sidecar.write_text(
        'fs_build = "26.127"\nboundaries = ["Inlet", "Outlet"]\n'
        '[ports.feed]\nboundary = "Inlet"\nkind = "inlet"\n'
        '[ports.exit]\nboundary = "Outlet"\n'
    )
    with pytest.raises(PyflightstreamError, match=r"\[ports\.exit\]"):
        read_boundary_declarations(sidecar)


def test_f4_a_modal_plan_warns_of_the_validity():
    from pyflightstream.run._matrix_warnings import _warn_matrix_inputs

    case = SimpleNamespace(
        sim_id="7001",
        geometry="w.obj",
        variables={},
        fsi_external=SimpleNamespace(modal=object()),
    )
    plan = SimpleNamespace(
        campaign=SimpleNamespace(sims=[case], fs_version="26.127"), row_builds=(), conditions={}
    )
    with pytest.warns(UserWarning, match="7001.*validity"):
        _warn_matrix_inputs(plan)


def test_f5_a_modal_refusal_names_the_row(tmp_path):
    from pyflightstream.cases._fsi_external import validate_external_fsi
    from pyflightstream.script import Script

    case = SimpleNamespace(
        sim_id="7001",
        geometry="w.obj",
        inventory=("Wing",),
        fluid=object(),
        variables={},
        fsi=None,
        fsi_external=SimpleNamespace(modal=object()),
        raw_commands=(),
        flags=(),
    )
    script = Script("26.125")
    script.emit("SET_SIMULATION_LENGTH_UNITS", "METER")
    with pytest.raises(
        CampaignConfigError, match="7001.*the external modal program runs on 26.127 and 27.060 only"
    ):
        validate_external_fsi(case, script, workflow="steady", continuation=False)


def test_p0590_the_modal_refusal_names_the_builds_to_use():
    from types import SimpleNamespace

    from pyflightstream.cases import CampaignConfigError
    from pyflightstream.cases._fsi_external import _validate_modal

    case = SimpleNamespace(
        sim_id="S1", variables={}, geometry="w.obj", inventory=["Wing"], fluid=object()
    )
    script = SimpleNamespace(version=SimpleNamespace(canonical="26.126"))
    with pytest.raises(CampaignConfigError, match="Set FS_BUILD to one of them") as refused:
        _validate_modal(case, script, "steady")
    assert "candidates" not in str(refused.value)


def test_f7_bound_ports_survive_a_round_trip():
    port = PortBoundary(boundary="Inlet", kind="inlet", velocity=-10.0)
    solver = SolverSettings(ports=(port,))
    again = SolverSettings.model_validate(json.loads(solver.model_dump_json()))
    assert again.ports == (port,)
    with pytest.raises(ValueError, match="boundaries file"):
        SolverSettings.model_validate({"ports": [{"port": "feed", "kind": "inlet"}]})


def test_l1_trips_without_a_build_name_the_missing_key(tmp_path):
    sidecar = tmp_path / "wing.obj.boundaries.toml"
    sidecar.write_text('boundaries = ["Wing"]\n[transition_trips.u]\nfile = "t.txt"\n')
    with pytest.raises(PyflightstreamError, match="states no fs_build") as refused:
        read_boundary_declarations(sidecar)
    assert "None" not in str(refused.value)


def test_l2_the_page_explains_each_printed_action():
    page = (Path(__file__).parents[2] / "docs/continuation-recovery.md").read_text(encoding="utf-8")
    for action in ("keep", "replay", "advance", "trim"):
        assert f"| `{action}` |" in page


def test_l3_the_morphing_refusal_states_the_two_fixed_routes(tmp_path):
    source = modal_input(tmp_path, ROW.replace("inputs = [", 'morphing = "direct"\ninputs = [', 1))
    with pytest.raises(PyflightstreamError, match="Direct RIGID with program"):
        resolve_external_fsi(source)


def test_q1_a_registered_program_keeps_the_name_of_its_user(tmp_path):
    source = modal_input(tmp_path, ROW.replace('program = "modal"', 'program = "modal_12"'))
    for name in ("structural_programs.toml", "structural_programs.local.toml"):
        registry = source.parents[1] / name
        registry.write_text(registry.read_text().replace("modal =", "modal_12 =", 1))
    assert resolve_external_fsi(source).modal is not None


def test_l2_a_port_name_that_makes_no_matrix_key_is_named(tmp_path):
    sidecar = tmp_path / "duct.obj.boundaries.toml"
    sidecar.write_text(
        'fs_build = "26.127"\nboundaries = ["Inlet"]\n'
        '[ports.left-feed]\nboundary = "Inlet"\nkind = "inlet"\n'
    )
    with pytest.raises(PyflightstreamError, match="velocity_variable, for example"):
        read_boundary_declarations(sidecar)
