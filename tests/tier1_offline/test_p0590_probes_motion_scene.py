"""P0590: scene probes register and render without claiming a hidden visual effect."""

from pathlib import Path

import pytest

from pyflightstream.qa.probes import generate_probe_script
from pyflightstream.qa.specs import PROBE_SPECS
from tests.tier1_offline._p0340_probe_support import artifacts_in

SCENES = (
    "CHANGE_SCENE_TO_CAD",
    "CHANGE_SCENE_TO_GEOMETRY",
    "CHANGE_SCENE_TO_PLOTS",
    "CHANGE_SCENE_TO_SOLVER",
    "SET_SCENE_DEFAULTVIEW",
    "SET_SCENE_XY_NEGATIVE",
    "SET_SCENE_XY_POSITIVE",
    "SET_SCENE_XZ_NEGATIVE",
    "SET_SCENE_XZ_POSITIVE",
    "SET_SCENE_YZ_NEGATIVE",
    "SET_SCENE_YZ_POSITIVE",
    "VIEW_RESIZE",
)

SCENE_SETTINGS = (
    "SET_SCENE_COLORMAP_CUSTOM_MODE",
    "SET_SCENE_COLORMAP_CUSTOM_RANGE",
    "SET_SCENE_COLORMAP_POSITION",
    "SET_SCENE_COLORMAP_SHADING",
    "SET_SCENE_COLORMAP_SIZE",
    "SET_SCENE_COLORMAP_TYPE",
)

CONTROLS = {
    "SET_GEOMETRIC_EDGE_BLUNTNESS_ANGLE": "137.625",
    "SET_SIGNIFICANT_DIGITS": "7",
    "SET_TRAILING_EDGE_SWEEP_ANGLE": "63.75",
    "SET_VERTEX_MERGE_TOLERANCE": "0.004567",
}

ACTUATORS = ("SET_ACTUATOR_WAKE_TYPE", "SET_PROP_ACTUATOR_PROFILE")
MOTIONS = ("SET_MOTION_CUSTOM_TABLE",)
STABILITY = (
    "STABILITY_TOOLBOX_NEW_COEFFICIENT",
    "STABILITY_TOOLBOX_DELETE_ALL",
    "STABILITY_TOOLBOX_EXPORT",
)
NEW_EFFECTS = {
    "STABILITY_TOOLBOX_SETTINGS": "0.375",
    "DELETE_ALL_SURFACE_SECTIONS": "changed",
    "SWEEPER_SET_MACH_SWEEP": "0.37",
    "NEW_UNSTEADY_SOLVER_SURFACE_PROBE": "PYFS_SURFACE_PROBE",
    "UNSTEADY_SOLVER_DELETE_ALL_PLOTS": "changed",
    "UNSTEADY_SOLVER_ANIMATION": "pyfs_animation",
    "DELETE_ALL_VOLUME_SECTIONS": "changed",
    "VOLUME_SECTION_WIREFRAME": "changed",
}


@pytest.mark.requirement("FR-49")
def test_p0590_all_specified_commands_are_registered():
    commands = (
        *SCENES,
        *SCENE_SETTINGS,
        *CONTROLS,
        *ACTUATORS,
        *MOTIONS,
        *STABILITY,
        *NEW_EFFECTS,
        "EXPORT_VOLUME_SECTION_2D_VTK",
        "SAVE_SCENE_AS_IMAGE",
        "OUTPUT_SURFACE_INDICES",
        "SET_PLOT_TYPE",
        "SAVE_PLOT_TO_FILE",
    )
    assert set(commands) <= PROBE_SPECS.keys()


@pytest.mark.requirement("FR-49")
@pytest.mark.parametrize("command,value", NEW_EFFECTS.items())
def test_p0590_new_state_effects(command: str, value: str, tmp_path: Path):
    assert command in PROBE_SPECS
    spec = PROBE_SPECS[command]
    lines = generate_probe_script(spec, "26.127", tmp_path).render().splitlines()
    begin = lines.index(f"PRINT PYFS_PROBE_BEGIN_{command}")
    end = lines.index(f"PRINT PYFS_PROBE_END_{command}")
    assert sum(line.split()[:1] == [command] for line in lines[begin + 1 : end]) == 1
    if command in {"SWEEPER_SET_MACH_SWEEP", "UNSTEADY_SOLVER_ANIMATION"}:
        return  # Sized saved records are exercised in test_p0590_probes_second.
    before = tmp_path / "state_before.fsm"
    after = tmp_path / "state_after.fsm"
    before.write_text("control\n", encoding="utf-8")
    after.write_text("control\n", encoding="utf-8")
    assert spec.assert_effect is not None
    assert spec.assert_effect(artifacts_in(tmp_path)) is False
    after.write_text(f"control\n{value}\n", encoding="utf-8")
    assert spec.assert_effect(artifacts_in(tmp_path)) is True


@pytest.mark.requirement("FR-49")
def test_p0590_volume_2d_export(tmp_path: Path):
    command = "EXPORT_VOLUME_SECTION_2D_VTK"
    assert command in PROBE_SPECS
    spec = PROBE_SPECS[command]
    lines = generate_probe_script(spec, "26.127", tmp_path).render().splitlines()
    begin = lines.index(f"PRINT PYFS_PROBE_BEGIN_{command}")
    end = lines.index(f"PRINT PYFS_PROBE_END_{command}")
    assert sum(line.split()[:1] == [command] for line in lines[begin + 1 : end]) == 1
    assert spec.assert_effect is not None
    assert spec.assert_effect(artifacts_in(tmp_path)) is False
    (tmp_path / "section2d.vtk").write_text("VTK data", encoding="utf-8")
    assert spec.assert_effect(artifacts_in(tmp_path)) is True


@pytest.mark.requirement("FR-49")
@pytest.mark.parametrize("command", STABILITY)
def test_p0590_stability_effect(command: str, tmp_path: Path):
    assert command in PROBE_SPECS
    spec = PROBE_SPECS[command]
    lines = generate_probe_script(spec, "26.127", tmp_path).render().splitlines()
    begin = lines.index(f"PRINT PYFS_PROBE_BEGIN_{command}")
    end = lines.index(f"PRINT PYFS_PROBE_END_{command}")
    assert sum(line.split()[:1] == [command] for line in lines[begin + 1 : end]) == 1
    assert spec.assert_effect is not None
    (tmp_path / "state_before.fsm").write_text("control\n", encoding="utf-8")
    (tmp_path / "state_after.fsm").write_text("control\n", encoding="utf-8")
    assert spec.assert_effect(artifacts_in(tmp_path)) is False
    (tmp_path / "state_after.fsm").write_text("PYFS_DERIVATIVE\n", encoding="utf-8")
    (tmp_path / "stability.txt").write_text("coefficient data", encoding="utf-8")
    assert spec.assert_effect(artifacts_in(tmp_path)) is True


@pytest.mark.requirement("FR-49")
@pytest.mark.parametrize("command", ("SET_PLOT_TYPE", "SAVE_PLOT_TO_FILE"))
def test_p0590_plot_file(command: str, tmp_path: Path):
    assert command in PROBE_SPECS
    spec = PROBE_SPECS[command]
    lines = generate_probe_script(spec, "26.127", tmp_path).render().splitlines()
    begin = lines.index(f"PRINT PYFS_PROBE_BEGIN_{command}")
    end = lines.index(f"PRINT PYFS_PROBE_END_{command}")
    assert sum(line.split()[:1] == [command] for line in lines[begin + 1 : end]) == 1
    assert spec.assert_effect is not None
    if command == "SET_PLOT_TYPE":
        assert spec.assert_effect(artifacts_in(tmp_path)) is None
        (tmp_path / "plot.txt").write_text("Lift coefficient_X", encoding="utf-8")
        assert spec.assert_effect(artifacts_in(tmp_path)) is False
    else:
        assert spec.assert_effect(artifacts_in(tmp_path)) is False
    (tmp_path / "plot.txt").write_text("Residual Velocity_X", encoding="utf-8")
    assert spec.assert_effect(artifacts_in(tmp_path)) is True


@pytest.mark.requirement("FR-49")
@pytest.mark.parametrize("command", ACTUATORS + MOTIONS)
def test_p0590_actuator_state_change(command: str, tmp_path: Path):
    assert command in PROBE_SPECS
    spec = PROBE_SPECS[command]
    lines = generate_probe_script(spec, "26.127", tmp_path).render().splitlines()
    begin = lines.index(f"PRINT PYFS_PROBE_BEGIN_{command}")
    end = lines.index(f"PRINT PYFS_PROBE_END_{command}")
    assert sum(line.split()[:1] == [command] for line in lines[begin + 1 : end]) == 1
    before = tmp_path / "state_before.fsm"
    after = tmp_path / "state_after.fsm"
    before.write_text("control\n", encoding="utf-8")
    after.write_text("control\n", encoding="utf-8")
    assert spec.assert_effect is not None
    assert spec.assert_effect(artifacts_in(tmp_path)) is False
    after.write_text("changed\n", encoding="utf-8")
    assert spec.assert_effect(artifacts_in(tmp_path)) is True


@pytest.mark.requirement("FR-49")
@pytest.mark.parametrize("command,value", CONTROLS.items())
def test_p0590_control_setting_effect(command: str, value: str, tmp_path: Path):
    assert command in PROBE_SPECS
    spec = PROBE_SPECS[command]
    lines = generate_probe_script(spec, "26.127", tmp_path).render().splitlines()
    begin = lines.index(f"PRINT PYFS_PROBE_BEGIN_{command}")
    end = lines.index(f"PRINT PYFS_PROBE_END_{command}")
    assert sum(line.split()[:1] == [command] for line in lines[begin + 1 : end]) == 1
    if command in {"SET_GEOMETRIC_EDGE_BLUNTNESS_ANGLE", "SET_TRAILING_EDGE_SWEEP_ANGLE"}:
        return  # Sized saved records are exercised in test_p0590_probes_second.
    before = tmp_path / "state_before.fsm"
    after = tmp_path / "state_after.fsm"
    before.write_text("control\n", encoding="utf-8")
    after.write_text("control\n", encoding="utf-8")
    assert spec.assert_effect is not None
    assert spec.assert_effect(artifacts_in(tmp_path)) is False
    if command == "SET_SIGNIFICANT_DIGITS":
        after.write_text("control\n17\n", encoding="utf-8")
        assert spec.assert_effect(artifacts_in(tmp_path)) is False
    after.write_text(f"control\n{value}\n", encoding="utf-8")
    assert spec.assert_effect(artifacts_in(tmp_path)) is True


@pytest.mark.requirement("FR-49")
def test_p0590_surface_indices_file(tmp_path: Path):
    command = "OUTPUT_SURFACE_INDICES"
    assert command in PROBE_SPECS
    spec = PROBE_SPECS[command]
    lines = generate_probe_script(spec, "26.127", tmp_path).render().splitlines()
    begin = lines.index(f"PRINT PYFS_PROBE_BEGIN_{command}")
    end = lines.index(f"PRINT PYFS_PROBE_END_{command}")
    assert sum(line.split()[:1] == [command] for line in lines[begin + 1 : end]) == 1
    assert spec.assert_effect is not None
    assert spec.assert_effect(artifacts_in(tmp_path)) is False
    (tmp_path / "indices.txt").write_text("Body 1", encoding="utf-8")
    assert spec.assert_effect(artifacts_in(tmp_path)) is True


@pytest.mark.requirement("FR-49")
def test_p0590_scene_group_is_registered():
    assert set(SCENES) <= PROBE_SPECS.keys()


@pytest.mark.requirement("FR-49")
@pytest.mark.parametrize("command", SCENES)
def test_p0590_scene_script_and_unobservable_effect(command: str, tmp_path: Path):
    assert command in PROBE_SPECS
    spec = PROBE_SPECS[command]
    lines = generate_probe_script(spec, "26.127", tmp_path).render().splitlines()
    begin = lines.index(f"PRINT PYFS_PROBE_BEGIN_{command}")
    end = lines.index(f"PRINT PYFS_PROBE_END_{command}")
    assert lines[begin + 1 : end].count(command) == 1
    assert spec.assert_effect is not None
    assert spec.assert_effect(artifacts_in(tmp_path)) is None


@pytest.mark.requirement("FR-49")
def test_p0590_scene_image_is_written(tmp_path: Path):
    assert "SAVE_SCENE_AS_IMAGE" in PROBE_SPECS
    spec = PROBE_SPECS["SAVE_SCENE_AS_IMAGE"]
    lines = generate_probe_script(spec, "26.127", tmp_path).render().splitlines()
    begin = lines.index("PRINT PYFS_PROBE_BEGIN_SAVE_SCENE_AS_IMAGE")
    end = lines.index("PRINT PYFS_PROBE_END_SAVE_SCENE_AS_IMAGE")
    assert lines[begin + 1 : end].count("SAVE_SCENE_AS_IMAGE") == 1
    assert spec.assert_effect is not None
    assert spec.assert_effect(artifacts_in(tmp_path)) is False
    (tmp_path / "scene.bmp").write_bytes(b"BMimage")
    assert spec.assert_effect(artifacts_in(tmp_path)) is True


@pytest.mark.requirement("FR-49")
@pytest.mark.parametrize("command", SCENE_SETTINGS)
def test_p0590_scene_settings_render_without_claiming_a_visual_effect(command: str, tmp_path: Path):
    assert command in PROBE_SPECS
    spec = PROBE_SPECS[command]
    lines = generate_probe_script(spec, "26.127", tmp_path).render().splitlines()
    begin = lines.index(f"PRINT PYFS_PROBE_BEGIN_{command}")
    end = lines.index(f"PRINT PYFS_PROBE_END_{command}")
    assert sum(line.split()[:1] == [command] for line in lines[begin + 1 : end]) == 1
    assert spec.assert_effect is not None
    assert spec.assert_effect(artifacts_in(tmp_path)) is None
