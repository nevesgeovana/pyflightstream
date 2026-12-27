"""Existing FSI selection reaches native setup, staged inputs and ordinary START.

The previous duplicate SolverSettings.aeroelastic API design and its RED receipt
are retained in GOAL-033 evidence. These tests exercise the approved existing API.
"""

import json
import math

import pytest

from pyflightstream.cases import (
    BladeDatum,
    MeshImport,
    PprocSpec,
    SolverSettings,
)
from pyflightstream.cases.workflows._skeleton import _script_init
from pyflightstream.fsi import nodes
from pyflightstream.run._pending import _write_pending_files
from pyflightstream.script import Script
from tests.tier1_offline.conftest import make_uniform_blade_config
from tests.tier1_offline.test_g06_actuator_disc import _lines
from tests.tier1_offline.test_workflows import FIXTURE_ROTOR, rotor_case, steady_case


@pytest.fixture(autouse=True)
def rotor_route_open(monkeypatch):
    """Open the unsteady_rotor FSI route these wiring tests exercise.

    FSI on unsteady_rotor is refused in 0.30.0 while the rotor morph is in
    debug (FSI-GUARD, test_fsi1_workspace_pieces.py proves the refusal). The
    wiring behind the guard is kept and tested here, so the day the route
    opens it opens on tested code. Every other workflow keeps its refusal.
    """
    from pyflightstream.cases import fsi_workspace

    guard = fsi_workspace.fsi_workflow_refusal
    monkeypatch.setattr(
        fsi_workspace,
        "fsi_workflow_refusal",
        lambda workflow: None if workflow == "unsteady_rotor" else guard(workflow),
    )


def coupled_case(tmp_path):
    geometry = tmp_path / "blade.obj"
    geometry.write_text("o Blade1\nv 0 0 0.2\nv 0 .1 .2\nv 0 0 1.2\nf 1 2 3\n")
    rotor = FIXTURE_ROTOR.model_copy(
        update={
            "blade1": BladeDatum(azimuth_deg=0, zero="Z"),
            # One blade, as the row states BLADES: 1; the block is the count (FR-68, PFS-2104.011).
            "families_blades": ["Blade1"],
        }
    )
    cfg = make_uniform_blade_config(blade_count=1, omega_rad_per_s=40 * math.pi)
    cfg = cfg.model_copy(update={"time_increment_s": 0.0001})
    case = rotor_case(MOVING_BOUNDARIES="Blade1", BLADES="1").model_copy(
        update={
            "geometry": str(geometry),
            "mesh_import": MeshImport(units="METER"),
            "inventory": ["Blade1"],
            "rotors": {"ROTOR": rotor},
            "fsi": cfg,
            "pproc": PprocSpec.model_validate(
                {
                    "sections": {
                        "count": 5,
                        "distributions": [
                            {
                                "families": ["Blade1"],
                                "frame": "LOCAL_AXIS",
                                "planes": ["XY"],
                            }
                        ],
                    },
                }
            ),
        }
    )

    return _named_fsi_case(case)


@pytest.mark.requirement("FR-3792")
def test_p0590_fsi_import_checks_the_converted_mesh_and_records_its_frame(tmp_path):
    import hashlib
    from pathlib import Path

    from pyflightstream._errors import InputArtifactError
    from pyflightstream.run._points import staging_provenance
    from pyflightstream.workspace import CampaignWorkspace
    from pyflightstream.workspace.sidecars import stage_mesh_frame

    case = coupled_case(tmp_path)
    source = Path(case.geometry)
    sidecar = source.with_suffix(".obj.boundaries.toml")
    sidecar.write_text(
        'mesh_frame = ["forward", "left", "up"]\n'
        + sidecar.read_text().replace(
            'detect = "auto"', 'file = "blade.te.txt"\nwake_termination_nodes = "end.txt"'
        )
    )
    source.with_name("blade.te.txt").write_text("METER\n0,.05,.2\n")
    source.with_name("end.txt").write_text("METER\n0,.1,.2\n")
    workspace = CampaignWorkspace(tmp_path / "campaign")
    workspace.stage_inputs(case.sim_id, [source])
    staged = stage_mesh_frame(workspace.sim_dir(case.sim_id), source)
    assert staged and "v -0 -.1 .2" in Path(staged).read_text()
    row = case.model_copy(update={"geometry": staged, "outputs": [*case.outputs, "blade_log.txt"]})
    _, preview = _lines(row.model_copy(update={"geometry": str(source)}))
    assert "mesh_frame/blade.obj" in preview.pending_input_files
    _, script = _lines(row)
    assert staged in script.render()
    assert "SELECT_MESH_NODE 2" in script.render()
    assert any("-0.05" in str(body) for body in script.pending_input_files.values())
    record = staging_provenance(workspace, case.sim_id, staged)["mesh_frame"]
    assert record["declared"] == ["forward", "left", "up"]
    assert record["converted_sha256"] == hashlib.sha256(Path(staged).read_bytes()).hexdigest()
    assert record["source_sha256"] == hashlib.sha256(source.read_bytes()).hexdigest()
    Path(staged).write_bytes(source.read_bytes())
    with pytest.raises(InputArtifactError, match="staged FSI mesh differs"):
        _lines(row)


def test_selected_fsi_wires_existing_driver_and_stages_single_source(tmp_path):
    case = coupled_case(tmp_path)
    lines, script = _lines(case)
    assert "SET_AEROELASTIC_COUPLING_IN_UNSTEADY ENABLE" in lines
    assert lines.index("SET_AEROELASTIC_ITERATIONS 1") < lines.index("START_SOLVER")
    assert "EXECUTE_AEROELASTIC_ANALYSIS" not in lines
    frame = int(script.section_blocks[0]["frame_index"])
    assert f"IMPORT_AEROELASTIC_STRUCTURAL_NODES {frame} DISABLE" in lines
    # FSI-1: the OBJ blade at tree position 1 is boundary ID 2 to the solver.
    at = lines.index("ASSIGN_AEROELASTIC_SURFACES 1")
    assert lines[at + 1] == "2"
    # FSI-1: the beam-line kernel, where the row states none.
    assert "AEROELASTIC_RBF_TYPE MULTI_QUADRATIC" in lines
    run_dir = tmp_path / "run"
    hashes = _write_pending_files(script, run_dir, case=case, recorded={})
    assert {
        "config.json",
        "fsi_node_map.json",
        "fsi_family_map.json",
        "fsi_nodes.csv",
        "fsi_callback.py",
        "fsi_post.txt",
    } <= set(hashes)
    assert json.loads((run_dir / "config.json").read_text()) == case.fsi.model_dump(mode="json")
    assert nodes.load_node_map(run_dir / case.fsi.node_map_file) == (
        nodes.generate_node_layout(case.fsi)
    )
    expected = tmp_path / "expected.csv"
    nodes.write_node_file(nodes.generate_node_layout(case.fsi), expected)
    assert (run_dir / "fsi_nodes.csv").read_bytes() == expected.read_bytes()
    family_map = json.loads((run_dir / "fsi_family_map.json").read_text())
    assert family_map["families"] == [{"name": "Blade1", "count": 5, "is_blade": True}]
    post = (run_dir / "fsi_post.txt").read_text()
    assert "UPDATE_ALL_SURFACE_SECTIONS" in post
    assert "COMPUTE_SURFACE_SECTIONAL_LOADS NEWTONS" in post
    assert "FS_SurfaceSection_Loads.txt" in post
    assert "from pyflightstream.fsi.cli import main" in (run_dir / "fsi_callback.py").read_text()


@pytest.mark.parametrize(
    "change, message",
    [
        ({"solver": SolverSettings(simulation_length_unit="MILLIMETER")}, "METER"),
        ({"pproc": PprocSpec()}, "section"),
    ],
)
def test_unproved_workspace_inputs_are_refused(tmp_path, change, message):
    with pytest.raises(ValueError, match=message):
        _lines(coupled_case(tmp_path).model_copy(update=change))


@pytest.mark.parametrize(
    "field,value,message",
    [
        ("omega_rad_per_s", 0.0, "positive|zero"),
        ("omega_rad_per_s", 1.0, "omega|speed"),
        ("time_increment_s", 0.02, "time|clock"),
        ("blade_count", 2, "blade count"),
        ("node_map_file", "config.json", "collision|reserved"),
    ],
)
def test_inconsistent_structural_inputs_are_refused(tmp_path, field, value, message):
    case = coupled_case(tmp_path)
    case = case.model_copy(update={"fsi": case.fsi.model_copy(update={field: value})})
    with pytest.raises(ValueError, match=message):
        _lines(case)


def test_steady_selection_is_named_refusal(tmp_path):
    case = steady_case().model_copy(update={"fsi": coupled_case(tmp_path).fsi})
    with pytest.raises(ValueError, match="FSI-G"):
        _lines(case)


def test_duplicate_sections_do_not_silently_choose_first(tmp_path):
    case = coupled_case(tmp_path)
    distribution = case.pproc.sections.distributions[0]
    pproc = case.pproc.model_copy(deep=True)
    pproc.sections.distributions.append(distribution)
    with pytest.raises(ValueError, match="section|unique"):
        _lines(case.model_copy(update={"pproc": pproc}))


def test_unproved_continuation_refuses_before_initializing(tmp_path):
    case = coupled_case(tmp_path)
    script = Script("26.124")
    with pytest.raises(ValueError, match="continuation"):
        _script_init(case, script, None, frames=None, reopens_a_saved_state=True)
    assert "INITIALIZE_SOLVER" not in script.render()


def test_no_fsi_preserves_existing_run_without_callback(tmp_path):
    case = coupled_case(tmp_path).model_copy(update={"fsi": None})
    from tests.tier1_offline.test_goal035_qsteady_rotor import _with_saved_mesh

    case = _with_saved_mesh(case, __import__("pathlib").Path(case.geometry), ("Blade1",))
    lines, script = _lines(case)
    assert not any("AEROELASTIC" in line for line in lines)
    assert not any(name.startswith("fsi_") for name in script.pending_input_files)


def test_saved_fsm_without_a_mesh_block_does_not_guess_the_blade_id(tmp_path):
    # 0.52.1 (FR-3408): a saved simulation couples with the ID its boundary record
    # states; a file with no mesh block states none, so the ID is not guessed.
    case = coupled_case(tmp_path)
    saved = tmp_path / "existing.fsm"
    saved.write_text("$GLOBAL_START$\n1.0\n5\n$GLOBAL_END$\n")
    case = case.model_copy(update={"geometry": str(saved), "mesh_import": None})
    with pytest.raises(ValueError, match="boundary ID.*not measured"):
        _lines(case)


@pytest.mark.parametrize("kind", ["wrong-plane", "wrong-frame", "extra-rotor"])
def test_ambiguous_or_incompatible_mapping_has_no_callback(tmp_path, kind):
    case = coupled_case(tmp_path)
    if kind == "extra-rotor":
        other = FIXTURE_ROTOR.model_copy(update={"alias": "OTHER"})
        case = case.model_copy(update={"rotors": {**case.rotors, "OTHER": other}})
    else:
        pproc = case.pproc.model_copy(deep=True)
        if kind == "wrong-plane":
            pproc.sections.distributions[0].planes = ["XZ"]
        else:
            pproc.sections.distributions[0].frame = "ROTOR_SMRP"
        case = case.model_copy(update={"pproc": pproc})
    script = Script("26.124")
    from pyflightstream.cases.workflows import build_script

    with pytest.raises(ValueError):
        build_script(case, script)
    assert "fsi_callback.py" not in script.pending_input_files
    assert "SET_AEROELASTIC_COUPLING_IN_UNSTEADY" not in script.render()


def test_pending_node_input_collision_is_refused_before_coupling(tmp_path):
    from pyflightstream.cases.workflows import build_script

    script = Script("26.124")
    script._pending_input_files["FSI_NODES.CSV"] = "user-owned contents"
    # Script.park_input_file words every case-insensitive input collision (PFS-2084.004).
    with pytest.raises(ValueError, match="'fsi_nodes.csv' collides with input file 'FSI_NODES"):
        build_script(coupled_case(tmp_path), script)
    assert script.pending_input_files["FSI_NODES.CSV"] == "user-owned contents"
    assert "SET_AEROELASTIC_COUPLING_IN_UNSTEADY" not in script.render()


def _named_fsi_case(case):
    """Supply strict named declarations for a test-local raw FSI mesh."""
    import hashlib
    from pathlib import Path

    from pyflightstream.workspace.sidecars import obj_boundary_names, obj_face_counts

    mesh = Path(case.geometry)
    names, faces = obj_boundary_names(mesh), obj_face_counts(mesh)
    mesh.with_suffix(".obj.boundaries.toml").write_text(
        'fs_build = "26.124"\n'
        + "boundaries = "
        + json.dumps(names)
        + "\n"
        + "boundary_faces = "
        + json.dumps(faces)
        + "\n"
        + f"mesh_faces = {sum(faces)}\n"
        + 'mesh_sha256 = "'
        + hashlib.sha256(mesh.read_bytes()).hexdigest()
        + '"\n'
        + '[import]\nunits = "METER"\n'
        + '[trailing_edges.main]\ndetect = "auto"\ntype = "STANDARD"\n'
    )
    import shutil
    import sys
    import tempfile

    from tests.support_helpers import make_library
    from tests.tier1_offline.test_raw_mesh_conditions import _case as bind_row
    from tests.tier1_offline.test_workspace_fsi_setup import SUPPLIED

    # Exercise public matrix binding, then retain the controlled structural case.
    root = Path(tempfile.mkdtemp(dir=mesh.parent))
    workspace = make_library(root, register_build=("26.124", Path(sys.executable).as_posix()))
    shutil.copy2(mesh, workspace.inputs_dir / "geometries" / mesh.name)
    sidecar = mesh.with_suffix(".obj.boundaries.toml")
    shutil.copy2(sidecar, workspace.inputs_dir / "geometries" / sidecar.name)
    (workspace.inputs_dir / "fsi" / "f001.toml").write_text(SUPPLIED)
    bound = bind_row(root, workspace, geometry=mesh.name, tail=" / FSI: f001")
    case = case.model_copy(
        update={
            "inventory": tuple(names),
            "inventory_source": "sidecar",
            "geometry": bound.geometry,
            "boundaries_file": bound.boundaries_file,
            "mesh_import": bound.mesh_import,
        }
    )
    case._fsi_geometry_emitter = bound._fsi_geometry_emitter
    return case


@pytest.fixture(autouse=True)
def verified_marking_registry(monkeypatch):
    """Offline wiring uses a controlled verified registry, never licensed evidence."""
    from pyflightstream.commands import CommandRegistry, Status

    registry = CommandRegistry.load()
    for name in ("IMPORT", "AUTO_DETECT_TRAILING_EDGES", "DETECT_TRAILING_EDGES_BY_SURFACE"):
        entry = registry.commands[name]
        registry.commands[name] = entry.model_copy(
            update={
                "versions": {
                    key: value.model_copy(update={"status": Status.VERIFIED})
                    for key, value in entry.versions.items()
                }
            }
        )
    monkeypatch.setattr(CommandRegistry, "load", classmethod(lambda cls: registry))
