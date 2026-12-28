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


@pytest.mark.parametrize("build", ["26.125", "26.126"])
def test_p0590_build(tmp_path, build):
    case = wing(tmp_path)
    script = Script(build)
    script._simulation_length_unit = "METER"
    with pytest.raises(CampaignConfigError, match="runs on 26.127 and 27.060 only"):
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


BUILDS = ("26.127", "27.060")


def half(tmp_path, build, loads="false"):
    case = wing(tmp_path)
    boundaries = Path(case.boundaries_file)
    boundaries.write_text(boundaries.read_text().replace("26.124", build))
    variables = {**case.variables, "SYMMETRY": "MIRROR"}
    if loads is not None:
        variables["SYMMETRY_LOADS"] = loads
    return case.model_copy(update={"variables": variables})


def validate(case, build, workflow="steady"):
    script = Script(build)
    script._simulation_length_unit = "METER"
    wiring.validate_external_fsi(case, script, workflow=workflow, continuation=False)


@pytest.mark.parametrize("build", BUILDS)
def test_p0590_mirror_gate(tmp_path, monkeypatch, build):
    case = half(tmp_path, build)
    monkeypatch.setattr(wiring, "_MEASURED_MODAL", frozenset(BUILDS))
    other = frozenset(BUILDS) - {build}
    monkeypatch.setattr(wiring, "_MEASURED_MODAL_MIRROR", other, raising=False)
    with pytest.raises(CampaignConfigError, match=rf"MIRROR.*measured.*this row runs on {build}"):
        validate(case, build)
    monkeypatch.setattr(wiring, "_MEASURED_MODAL_MIRROR", frozenset({build}))
    monkeypatch.setattr(wiring, "_MEASURED_MODAL", other)
    lines, _ = _lines(case, build)
    assert "SYMMETRY MIRROR" in lines
    assert "SET_ANALYSIS_SYMMETRY_LOADS DISABLE" in lines
    assert "SET_DIRECT_AEROELASTIC_MESH_MORPHING 2 RIGID" in lines


@pytest.mark.parametrize("loads", ["true", "ENABLE", None])
def test_p0590_mirror_loads(tmp_path, loads):
    with pytest.raises(CampaignConfigError, match="SYMMETRY_LOADS.*false"):
        validate(half(tmp_path, BUILDS[0], loads), BUILDS[0])


def test_p0590_mirror_scope(tmp_path, monkeypatch):
    monkeypatch.setattr(wiring, "_MEASURED_MODAL_MIRROR", frozenset(BUILDS), raising=False)
    case = half(tmp_path, BUILDS[0])
    periodic = {**case.variables, "SYMMETRY": "PERIODIC"}
    with pytest.raises(CampaignConfigError, match="symmetry"):
        validate(case.model_copy(update={"variables": periodic}), BUILDS[0])
    with pytest.raises(CampaignConfigError, match="steady"):
        validate(case, BUILDS[0], "unsteady")
    with pytest.raises(CampaignConfigError, match="family"):
        validate(case.model_copy(update={"inventory": ["Wing", "Tail"]}), BUILDS[0])
    structural = case.fsi_external.model_copy(
        update={"modal": None, "executable": "beam.exe", "structural_nodes": "beam.csv"}
    )
    with pytest.raises(CampaignConfigError, match="symmetry"):
        validate(case.model_copy(update={"fsi_external": structural}), BUILDS[0])


@pytest.mark.parametrize(
    ("span", "words"),
    [
        ((0, 2, -1.25), "both sides.*Vertex 3.*1.25 m"),
        ((-2, -0.25, -1), "no vertex.*vertex 2.*0.25 m"),
    ],
)
def test_p0590_mirror_root(tmp_path, monkeypatch, span, words):
    case = half(tmp_path, BUILDS[0])
    monkeypatch.setattr(wiring, "_MEASURED_MODAL_MIRROR", frozenset(BUILDS), raising=False)
    mesh = tmp_path / "half.obj"
    mesh.write_text(f"o Wing\nv 0 {span[0]} 0\nv 1 {span[1]} 0\nv 0 {span[2]} 0\nf 1 2 3\n")
    with pytest.raises(CampaignConfigError, match=words):
        validate(case.model_copy(update={"geometry": str(mesh)}), BUILDS[0])


@pytest.mark.parametrize("sign", [1, -1])
def test_p0590_mirror_either_side(tmp_path, monkeypatch, sign):
    case = half(tmp_path, BUILDS[0])
    monkeypatch.setattr(wiring, "_MEASURED_MODAL_MIRROR", frozenset(BUILDS), raising=False)
    mesh = tmp_path / "half.obj"
    mesh.write_text(f"o Wing\nv 0 {-sign * 1e-6} 0\nv 1 0 0\nv 0 {sign * 2} 0\nf 1 2 3\n")
    validate(case.model_copy(update={"geometry": str(mesh)}), BUILDS[0])


def test_p0590_mirror_table(tmp_path, monkeypatch):
    import json

    from pyflightstream._digest import file_sha256
    from pyflightstream.fsi import external
    from pyflightstream.fsi.modal_interface import MANIFEST, PROVENANCE
    from tests.tier1_offline.test_p0590_modal_loads import NODES

    case = half(tmp_path, BUILDS[0])
    monkeypatch.setattr(wiring, "_MEASURED_MODAL_MIRROR", frozenset(BUILDS), raising=False)
    _, script = _lines(case, BUILDS[0])
    folder = tmp_path / "point"
    folder.mkdir()
    for name, data in script.pending_input_files.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_bytes(data if isinstance(data, bytes) else data.encode())
    manifest = folder / MANIFEST
    manifest.parent.mkdir(exist_ok=True)
    manifest.write_text("{}")
    structure = json.loads((folder / external.EXTERNAL_MANIFEST).read_bytes())
    proof = {
        "inputs_sha256": structure["inputs_sha256"],
        "executable_sha256": structure["executable_sha256"],
        "manifest_sha256": file_sha256(manifest),
    }
    (folder / PROVENANCE).write_text(json.dumps(proof))

    answers = iter([-0.02, 0.03])

    def answer(directory, job):
        (directory / "FSIDisp.txt").write_text(f"4,0.01,3\n0,{next(answers)},0\n0,5,0\n")
        return 0, 0, None

    monkeypatch.setattr(external, "_run_program", answer)
    nodes = folder / "FSInodes.txt"
    table = NODES.replace("2,0,0,0,0,1", "0,4,0,0,0,1")
    nodes.write_text(table)
    for call, expected in enumerate((-0.02, 0.03), 1):
        assert external.external_step(folder) == 0
        archive = folder / "fsi_archive" / f"call_{call:04d}"
        record = json.loads((archive / "call.json").read_bytes())
        assert record["max_root_normal_displacement_m"] == pytest.approx(abs(expected))
        assert (folder / "FSIDisp.txt").read_text().splitlines()[1] == f"0,{expected},0"
    nodes.write_text(
        table.replace("nodes: 3", "nodes: 4").replace("0.05\n", "0.05\n0,-4,0,0,0,1,0,0,0\n")
    )
    monkeypatch.setattr(external, "_run_program", lambda *args: pytest.fail("unexpected call"))
    assert external.external_step(folder) == 1
    failed = json.loads((folder / "fsi_archive/call_0003/call.json").read_bytes())
    assert "mirrored vertices" in failed["reason"]
    assert "4" in failed["reason"] and "3" in failed["reason"]
