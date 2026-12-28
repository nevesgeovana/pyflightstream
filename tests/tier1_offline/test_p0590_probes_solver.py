"""Offline contract for the 0.59.0 solver probe catalog additions."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from pyflightstream.qa.probes import generate_probe_script
from pyflightstream.qa.specs import PROBE_SPECS

ADVANCED = {
    "ADDITIONAL_WAKE_RELAXATION_ITERATION",
    "AEROELASTIC_RBF_TYPE",
    "KUTTA_JOUKOWSKI_LIFT_FORCES",
    "LAMINAR_SEPARATION",
    "PRINT_ROTOR_INDUCED_VELOCITIES",
    "REYNOLDS_AVERAGED_DRAG_FORCES",
    "ROTOR_INDUCED_VELOCITY_BLENDING",
    "SET_ADAPTIVE_FIELD_GRID_REFINEMENT",
    "SET_JET_WAKE_DECAY_NORMALIZED_LENGTH",
    "SET_WAKE_DECAY_CONSTANT",
    "SET_WAKE_NUMERICAL_RELAXATION",
    "SET_WAKE_ON_WAKE_INDUCTION",
    "SOLVER_SET_FARFIELD_LAYERS",
    "SOLVER_SET_MESH_INDUCED_WAKE_VELOCITY",
    "SOLVER_UNSTEADY_PRESSURE_AND_KUTTA",
}


def test_p0590_advanced_catalog_is_complete():
    assert ADVANCED <= PROBE_SPECS.keys()


@pytest.mark.parametrize("command", sorted(ADVANCED))
def test_p0590_advanced_builds_and_detects_change(command, tmp_path):
    spec = PROBE_SPECS[command]
    text = generate_probe_script(spec, "26.127", tmp_path, fsm=tmp_path / "input.fsm").render()
    target = text.split("PYFS_PROBE_BEGIN", 1)[1].split("PYFS_PROBE_END", 1)[0]
    assert sum(line.startswith(command + " ") for line in target.splitlines()) == 1
    assert spec.assert_effect is not None
    if command in {"PRINT_ROTOR_INDUCED_VELOCITIES", "ROTOR_INDUCED_VELOCITY_BLENDING"}:
        return  # Measured from the march log.
    if command == "SET_ADAPTIVE_FIELD_GRID_REFINEMENT":
        return  # Measured from the loads of a solution, below.
    same = SimpleNamespace(saved_before=lambda: "old", saved_after=lambda: "old")
    changed = SimpleNamespace(saved_before=lambda: "old", saved_after=lambda: "new")
    assert spec.assert_effect(same) is False
    assert spec.assert_effect(changed) is True


def test_p0590_field_grid_is_judged_by_transonic_loads(tmp_path):
    """The switch is not in a saved simulation: only a solution shows that it acts."""
    spec = PROBE_SPECS["SET_ADAPTIVE_FIELD_GRID_REFINEMENT"]
    text = generate_probe_script(spec, "27.060", tmp_path, fsm=tmp_path / "input.fsm").render()
    assert text.index("REFINEMENT ENABLE") < text.index("TRANSONIC_FIELD_PANEL")
    for name in ("repeat_wing.txt", "control_wing.txt"):
        control = (tmp_path / name).read_text(encoding="utf-8")
        assert "REFINEMENT DISABLE" in control and "ENABLE" not in control
        assert control.index("TRANSONIC_FIELD_PANEL") < control.index("START_SOLVER")
    artifacts = SimpleNamespace(workdir=tmp_path)

    def loads(name, value):
        (tmp_path / name).write_text(f"  Total,0,0,0,{value},0,0,0,0,0\n", encoding="utf-8")

    loads("control_loads.txt", 0.1791)
    loads("loads.txt", 0.1886)
    assert spec.assert_effect(artifacts) is None  # no repeated control
    loads("repeat_loads.txt", 0.1791)
    assert spec.assert_effect(artifacts) is True
    loads("loads.txt", 0.1791)
    assert spec.assert_effect(artifacts) is False
    loads("repeat_loads.txt", 0.1700)
    loads("loads.txt", 0.1800)
    assert spec.assert_effect(artifacts) is False  # inside the scatter of equal solutions


AEROELASTIC = {
    "ASSIGN_AEROELASTIC_COORDINATE_SYSTEMS",
    "ASSIGN_AEROELASTIC_SURFACES",
    "DELETE_AEROELASTIC_STRUCTURAL_NODES",
    "IMPORT_AEROELASTIC_STRUCTURAL_NODES",
    "SET_AEROELASTIC_COUPLING_IN_UNSTEADY",
    "SET_AEROELASTIC_ITERATIONS",
    "SET_AEROELASTIC_POST_PROCESSING_SCRIPT",
    "SET_AEROELASTIC_WORKING_DIRECTORY",
    "SET_DIRECT_AEROELASTIC_MESH_MORPHING",
}


def test_p0590_aeroelastic_catalog_is_complete():
    assert AEROELASTIC <= PROBE_SPECS.keys()


@pytest.mark.parametrize("command", sorted(AEROELASTIC))
def test_p0590_aeroelastic_builds_and_detects_effect(command, tmp_path):
    spec = PROBE_SPECS[command]
    text = generate_probe_script(spec, "26.127", tmp_path, fsm=tmp_path / "input.fsm").render()
    target = text.split("PYFS_PROBE_BEGIN", 1)[1].split("PYFS_PROBE_END", 1)[0]
    assert sum(line.split()[0] == command for line in target.splitlines() if line.split()) == 1
    assert spec.assert_effect is not None
    values = {
        "IMPORT_AEROELASTIC_STRUCTURAL_NODES": "0.375",
        "SET_AEROELASTIC_ITERATIONS": "37",
        "SET_AEROELASTIC_WORKING_DIRECTORY": "pyfs_coupling_target",
        "SET_AEROELASTIC_POST_PROCESSING_SCRIPT": "pyfs_post_target.txt",
    }
    same = SimpleNamespace(saved_before=lambda: "old", saved_after=lambda: "old")
    changed = SimpleNamespace(
        saved_before=lambda: "old", saved_after=lambda: values.get(command, "new")
    )
    assert spec.assert_effect(same) is False
    assert spec.assert_effect(changed) is True


BASE_REGIONS = {
    "DELETE_BASE_REGION",
    "DETECT_BASE_REGIONS_BY_SURFACE",
    "SET_BASE_REGION_BENDING_ANGLE",
    "SET_OUTLET_TRAILING_EDGES",
}


def test_p0590_base_regions_catalog_is_complete():
    assert BASE_REGIONS <= PROBE_SPECS.keys()


@pytest.mark.parametrize("command", sorted(BASE_REGIONS))
def test_p0590_base_regions_builds_and_detects_effect(command, tmp_path):
    spec = PROBE_SPECS[command]
    text = generate_probe_script(spec, "26.127", tmp_path, fsm=tmp_path / "input.fsm").render()
    target = text.split("PYFS_PROBE_BEGIN", 1)[1].split("PYFS_PROBE_END", 1)[0]
    assert sum(line.split()[0] == command for line in target.splitlines() if line.split()) == 1
    assert spec.assert_effect is not None
    if command in {"SET_BASE_REGION_BENDING_ANGLE", "SET_OUTLET_TRAILING_EDGES"}:
        return  # Sized saved records are exercised in test_p0590_probes_second.
    same = SimpleNamespace(saved_before=lambda: "old", saved_after=lambda: "old")
    value = {"DETECT_BASE_REGIONS_BY_SURFACE": "Rim", "SET_BASE_REGION_BENDING_ANGLE": "57.25"}.get(
        command, "new"
    )
    changed = SimpleNamespace(saved_before=lambda: "old", saved_after=lambda: value)
    assert spec.assert_effect(same) is False
    assert spec.assert_effect(changed) is True


INLETS_OUTLETS = {
    "CREATE_NEW_INLET",
    "CREATE_NEW_OUTLET",
    "DELETE_INLET",
    "DELETE_OUTLET",
}


def test_p0590_inlets_outlets_catalog_is_complete():
    assert INLETS_OUTLETS <= PROBE_SPECS.keys()


@pytest.mark.parametrize("command", sorted(INLETS_OUTLETS))
def test_p0590_inlets_outlets_build_and_detect_effect(command, tmp_path):
    spec = PROBE_SPECS[command]
    text = generate_probe_script(spec, "26.127", tmp_path, fsm=tmp_path / "input.fsm").render()
    target = text.split("PYFS_PROBE_BEGIN", 1)[1].split("PYFS_PROBE_END", 1)[0]
    assert sum(line.split()[0] == command for line in target.splitlines() if line.split()) == 1
    assert spec.assert_effect is not None
    same = SimpleNamespace(saved_before=lambda: "old", saved_after=lambda: "old")
    value = "17.25" if command.startswith("CREATE") else "new"
    changed = SimpleNamespace(saved_before=lambda: "old", saved_after=lambda: value)
    assert spec.assert_effect(same) is False
    assert spec.assert_effect(changed) is True


SEPARATION = {
    "CREATE_AIRFOIL_SEPARATION": "PYFS_AIRFOIL_SEP",
    "CREATE_AXIAL_VORTEX_SEPARATION": "PYFS_AXIAL_SEP",
    "CREATE_CYLINDRICAL_BULK_SEPARATION": "PYFS_BULK_SEP",
}


def test_p0590_separation_catalog_is_complete():
    assert SEPARATION.keys() <= PROBE_SPECS.keys()


@pytest.mark.parametrize(
    ("command", "version"),
    [(command, "26.127") for command in sorted(SEPARATION)]
    + [("CREATE_AIRFOIL_SEPARATION", "26.120")],
)
def test_p0590_separation_builds_and_detects_effect(command, version, tmp_path):
    spec = PROBE_SPECS[command]
    text = generate_probe_script(spec, version, tmp_path, fsm=tmp_path / "input.fsm").render()
    target = text.split("PYFS_PROBE_BEGIN", 1)[1].split("PYFS_PROBE_END", 1)[0]
    assert sum(line.split()[0] == command for line in target.splitlines() if line.split()) == 1
    assert spec.assert_effect is not None
    same = SimpleNamespace(saved_before=lambda: "old", saved_after=lambda: "old")
    changed = SimpleNamespace(saved_before=lambda: "old", saved_after=lambda: SEPARATION[command])
    assert spec.assert_effect(same) is False
    assert spec.assert_effect(changed) is True


SOLVER_SETTINGS = {
    "CREATE_STRATFORD_BULK_SEPARATION": "PYFS_STRATFORD_SEP",
    "DELETE_SEPARATION": "new",
    "DELETE_THIN_BOUNDARIES": "new",
    "DELETE_VISCOUS_EXCLUDED_BOUNDARIES": "new",
    "DISABLE_SOLVER_REF_VELOCITY": "new",
    "SET_SURFACE_ROUGHNESS": "173.25",
    "SET_THIN_BOUNDARIES": "new",
    "SOLVER_STABILIZATION": "0.73",
}


def test_p0590_solver_settings_catalog_is_complete():
    assert SOLVER_SETTINGS.keys() <= PROBE_SPECS.keys()


@pytest.mark.parametrize("command", sorted(SOLVER_SETTINGS))
def test_p0590_solver_settings_builds_and_detects_effect(command, tmp_path):
    spec = PROBE_SPECS[command]
    text = generate_probe_script(spec, "26.127", tmp_path, fsm=tmp_path / "input.fsm").render()
    target = text.split("PYFS_PROBE_BEGIN", 1)[1].split("PYFS_PROBE_END", 1)[0]
    assert sum(line.split()[0] == command for line in target.splitlines() if line.split()) == 1
    assert spec.assert_effect is not None
    if command in {"SET_SURFACE_ROUGHNESS"}:
        return  # Sized saved records are exercised in test_p0590_probes_second.
    same = SimpleNamespace(saved_before=lambda: "old", saved_after=lambda: "old")
    changed = SimpleNamespace(
        saved_before=lambda: "old", saved_after=lambda: SOLVER_SETTINGS[command]
    )
    assert spec.assert_effect(same) is False
    assert spec.assert_effect(changed) is True


REMESH = {"REMESH_BASE_REGION", "REMESH_INLET", "REMESH_OUTLET"}
SELECT = "SELECT_BASE_REGION_FACES"
PROFILE = "SET_INLET_CUSTOM_PROFILE"
TRAILING = "DETECT_TRAILING_EDGES_BY_SURFACE"
LEADING = "DETECT_LEADING_EDGES_WAKES_BY_SURFACE"
TERMINATE = "DETECT_WAKE_TERMINATION_NODES_BY_SURFACE"
EXECUTE = "EXECUTE_AEROELASTIC_ANALYSIS"
EXPORT = "EXPORT_BL_VELOCITY_PROFILE"
DELETE = "DELETE_BL_VELOCITY_PROFILE"
CONTOUR = "SET_SCENE_CONTOUR"
REMAINING = REMESH | {
    TRAILING,
    LEADING,
    TERMINATE,
    SELECT,
    PROFILE,
    EXECUTE,
    EXPORT,
    DELETE,
    CONTOUR,
}


def test_p0590_solver_fixture_catalog():
    assert REMAINING <= PROBE_SPECS.keys()
    assert "DELETE_TRANSITION_TRIP" in PROBE_SPECS


@pytest.mark.parametrize("command", sorted(REMAINING))
def test_p0590_solver_fixture_builds(command, tmp_path):
    spec = PROBE_SPECS[command]
    text = generate_probe_script(spec, "26.127", tmp_path).render()
    pre, region = text.split("PYFS_PROBE_BEGIN", 1)
    target, post = region.split("PYFS_PROBE_END", 1)
    assert sum(line.split()[0] == command for line in target.splitlines() if line.split()) == 1
    if command in REMESH:
        assert "CREATE_NEW_" in pre and "INNER_RADIUS 0" in target
        assert "ELEMENTS 6" in target and spec.save_state
    if command == SELECT:
        assert (
            "CREATE_NEW_BASE_REGION 2" in (tmp_path / "create_base.txt").read_text()
            and "delete_selection.txt" in post
            and "DELETE_SELECTED_FACES" in (tmp_path / "delete_selection.txt").read_text()
        )

    if command in {TRAILING, LEADING, TERMINATE}:
        assert "g Wing" in (tmp_path / "marking.obj").read_text()
        assert (TRAILING in pre.splitlines()) == (command == TERMINATE)
        assert spec.save_state
    if command in {EXECUTE, EXPORT, DELETE}:
        assert 0 < spec.timeout_s <= 120
        assert "INITIALIZE_SOLVER" in pre
    if command == EXECUTE:
        assert "SET_SOLVER_STEADY" in pre and "SET_AEROELASTIC_ITERATIONS 1" in pre
        assert "START_SOLVER" not in pre
        assert "STOP" in post and "fsi_standin.py" in pre and "SET_SOLVER_UNSTEADY" not in pre
    if command in {EXPORT, DELETE}:
        assert "START_SOLVER" in pre and "wing.stl" in pre
        exports = [line for line in text.splitlines() if line.startswith(EXPORT + " ")]
        assert len(exports) == 1 and (exports[0] in pre) == (command == DELETE)
        point = tuple(map(float, exports[0].split()[2:5]))
        assert point[1] == 0.0 and point[2] > 0
        vertices = {
            tuple(map(float, row.split()[1:]))
            for row in (tmp_path / "wing.stl").read_text().splitlines()
            if row.strip().startswith("vertex ")
        }
        assert any(
            all(abs(x - y) < 1e-8 for x, y in zip(point, vertex, strict=True))
            for vertex in vertices
        )
    if command == CONTOUR:
        assert spec.assert_effect(SimpleNamespace(workdir=tmp_path)) is None


@pytest.fixture
def marking_sections():
    path = Path(__file__).parent / "fixtures" / "p0460_marking_sections.json"
    return json.loads(path.read_text(encoding="utf-8"))


def _resize(text, owners):
    """Resize the measured box face rows, preserving the two boundary records."""
    rows = text.splitlines()
    rows[10] = str(len(owners))
    for i in range(11, 36):
        cells = rows[i].strip(",").split(",")
        rows[i] = ",".join((cells * 3)[: len(owners)]) + ","
    rows[11] = ",".join(map(str, range(1, len(owners) + 1))) + ","
    rows[22] = ",".join(map(str, owners)) + ","
    return "\n".join(rows)


@pytest.mark.parametrize("command", sorted(REMESH | {SELECT}))
def test_p0590_only_the_rim_faces_may_change(command, tmp_path, marking_sections):
    spec = PROBE_SPECS[command]
    artifacts = SimpleNamespace(workdir=tmp_path)
    box = marking_sections["CREATE_NEW_BASE_REGION"]["after"]
    (tmp_path / "state_before.fsm").write_text(box)
    after = tmp_path / ("selected.fsm" if command == SELECT else "state_after.fsm")
    after.write_text(box)
    assert spec.assert_effect(artifacts) is False
    deleting = command == SELECT
    after.write_text(_resize(box, [1] * (8 if deleting else 18) + [2, 2]))
    assert spec.assert_effect(artifacts) is False
    after.write_text(_resize(box, [1] * 10 + [2] * (0 if deleting else 24)))
    assert spec.assert_effect(artifacts) is True


def test_p0590_custom_profile_control(tmp_path):
    spec = PROBE_SPECS[PROFILE]
    generate_probe_script(spec, "26.127", tmp_path)
    rows = (tmp_path / "inlet.csv").read_text().splitlines()
    assert len(rows) == 4 and all(len(row.split(",")) == 4 for row in rows)
    assert len({row.split(",")[-1] for row in rows}) > 1


def _wing_save(text, *, marked=False, node=None):
    """Move the measured box edge to the wing root or tip for reader controls."""
    rows = text.replace("Body", "Wing").replace("Rim", "Body").splitlines()
    rows[38] = "0,0,0,0,2,2,2,2,"
    rows[39] = "1,3,3,1,1,3,3,1,"
    rows[40] = "0,0,1,1,0,0,1,1,"
    if not marked:
        for i in (32, 33, 34):
            rows[i] = rows[i].replace("T", "F")
    if node:
        rows[41:42] = ["1", f"{node},", "2,", "1,"]
    return "\n".join(rows)


@pytest.mark.parametrize("command", [TRAILING, LEADING, TERMINATE])
def test_p0590_wing_saved_location_and_noop(command, tmp_path, marking_sections):
    spec = PROBE_SPECS[command]
    artifacts = SimpleNamespace(workdir=tmp_path)
    source = marking_sections["IMPORT_WAKE_EDGES_FROM_FILE"]["before"]
    before = _wing_save(source, marked=command == TERMINATE)
    after = tmp_path / "state_after.fsm"
    (tmp_path / "state_before.fsm").write_text(before)
    after.write_text(before)
    assert spec.assert_effect(artifacts) is False
    if command == TERMINATE:
        after.write_text(before.replace("Wing", "Other"))
        assert spec.assert_effect(artifacts) is None
        after.write_text(_wing_save(source, marked=True, node=5))
    else:
        marked = _wing_save(source, marked=True)
        rows = marked.splitlines()
        # The opposite edge joins saved nodes 1 and 4 in faces 3 and 8.
        rows[32] = "F,F,T,F,F,F,F,F,F,F,F,F,"
        rows[33] = "F,F,F,F,F,F,F,F,F,F,F,F,"
        rows[34] = "F,F,F,F,F,F,F,T,F,F,F,F,"
        leading = "\n".join(rows)
        after.write_text(leading if command == TRAILING else marked)
        assert spec.assert_effect(artifacts) is False
        after.write_text(marked if command == TRAILING else leading)
    assert spec.assert_effect(artifacts) is True


@pytest.mark.parametrize(
    ("command", "name"), [(EXECUTE, "fsi_standin_calls.log"), (EXPORT, "profile.txt")]
)
def test_p0590_fresh_output_required(command, name, tmp_path):
    spec = PROBE_SPECS[command]
    artifacts = SimpleNamespace(workdir=tmp_path)
    assert spec.assert_effect(artifacts) is False
    (tmp_path / name).write_text("call 1" if command == EXECUTE else "0.001,12.5")
    assert spec.assert_effect(artifacts) is True


def test_p0590_delete_requires_a_created_profile(tmp_path):
    spec = PROBE_SPECS[DELETE]
    (tmp_path / "clean.fsm").write_text("wing")
    artifacts = SimpleNamespace(
        workdir=tmp_path, saved_before=lambda: "wing", saved_after=lambda: "wing"
    )
    assert spec.assert_effect(artifacts) is None
    (tmp_path / "profile.txt").write_text("0.001,12.5")
    artifacts.saved_before = lambda: "wing\nprofile"
    artifacts.saved_after = artifacts.saved_before
    assert spec.assert_effect(artifacts) is False
    artifacts.saved_after = lambda: "wing\nother"
    assert spec.assert_effect(artifacts) is False
    artifacts.saved_after = lambda: "wing"
    assert spec.assert_effect(artifacts) is True
