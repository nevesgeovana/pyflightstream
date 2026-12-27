"""Offline contract for the 0.59.0 solver probe catalog additions."""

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
    same = SimpleNamespace(saved_before=lambda: "old", saved_after=lambda: "old")
    changed = SimpleNamespace(saved_before=lambda: "old", saved_after=lambda: "new")
    assert spec.assert_effect(same) is False
    assert spec.assert_effect(changed) is True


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
    same = SimpleNamespace(saved_before=lambda: "old", saved_after=lambda: "old")
    changed = SimpleNamespace(
        saved_before=lambda: "old", saved_after=lambda: SOLVER_SETTINGS[command]
    )
    assert spec.assert_effect(same) is False
    assert spec.assert_effect(changed) is True
