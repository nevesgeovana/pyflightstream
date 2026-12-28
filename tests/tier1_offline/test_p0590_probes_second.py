"""P0590 offline trials of the second campaign instruments (FR-49)."""

from dataclasses import replace
from pathlib import Path

import pytest

from pyflightstream.qa.probes import generate_probe_script
from pyflightstream.qa.specs import PROBE_SPECS
from tests.tier1_offline._p0340_probe_support import artifacts_in

pytestmark = pytest.mark.requirement("FR-49")


def _check(command: str, folder: Path, before: str, wrong: str, after: str) -> None:
    effect = PROBE_SPECS[command].assert_effect
    assert effect
    (folder / "state_before.fsm").write_text(before)
    for state, expected in [
        (before, False),
        (before + "\n" + after, False),
        (wrong, False),
        (after, True),
    ]:
        (folder / "state_after.fsm").write_text(state)
        assert effect(artifacts_in(folder)) is expected


@pytest.mark.parametrize(
    "command,index,control,value",
    [
        ("SET_BASE_REGION_BENDING_ANGLE", 2, "0.10000E+02", "0.57250E+02"),
        ("SET_TRAILING_EDGE_SWEEP_ANGLE", 1, "0.12500E+02", "0.63750E+02"),
        ("SET_GEOMETRIC_EDGE_BLUNTNESS_ANGLE", 0, "0.60000E+02", "0.13762E+03"),
    ],
)
def test_p0590_saved_angle(command, index, control, value, tmp_path):
    def state(setting):
        rows = ["60", "45", "15"]
        rows[index] = setting
        return "$PHYSICS_START$\n" + "\n".join(rows) + "\n$PHYSICS_END$"

    _check(command, tmp_path, state(control), state("34"), state(value))


def test_p0590_roughness_units(tmp_path):
    def state(value):
        return "$SOLVER_START$\n" + "0\n" * 34 + f"12\n2,{value},T,1,F\n$SOLVER_END$"

    _check(
        "SET_SURFACE_ROUGHNESS",
        tmp_path,
        state("0"),
        state("173.25"),
        state("1.73250000000000019E-07"),
    )


def test_p0590_sweep_velocities(tmp_path):
    def state(pair):
        return f"$GLOBAL_START$\n0,0,2\n{pair},\n$GLOBAL_END$"

    _check(
        "SWEEPER_SET_MACH_SWEEP",
        tmp_path,
        state("37,74"),
        state("125.912,210"),
        state("125.912,214.391"),
    )


def test_p0590_frame_origin(tmp_path):
    def state(origin):
        return f"$GLOBAL_START$\nUser frame\n T,\n{origin}\n$GLOBAL_END$"

    _check(
        "TRANSLATE_COORDINATE_SYSTEM",
        tmp_path,
        state("1,0,0"),
        state("0.5511,0.1,0.2"),
        state("1.5511,0.1,0.2"),
    )


def test_p0590_inlet_values(tmp_path):
    def state(rows):
        return f"$PHYSICS_START$\nRim\n0, {rows}\n0\n$PHYSICS_END$"

    profile = (
        "T,4,\n0,0,0,17.25\n"
        "2,2,2,2,\n-1,1,1,-1,\n-1,-1,1,1,\n23.125,25.375,27.625,29.875,\n0,0,0,0,\n0,0,0,0,"
    )
    _check(
        "SET_INLET_CUSTOM_PROFILE",
        tmp_path,
        state("F,0,\n0,0,0,17.25"),
        state(profile.replace("23.125", "12")),
        state(profile),
    )


def test_p0590_termination_record(tmp_path):
    import json
    from types import SimpleNamespace

    sample = Path(__file__).parent / "fixtures" / "p0460_marking_sections.json"
    rows = (
        json.loads(sample.read_text())["IMPORT_WAKE_EDGES_FROM_FILE"]["before"]
        .replace("Body", "Wing")
        .replace("Rim", "Body")
        .splitlines()
    )
    rows[38:41] = ["0,0,0,0,2,2,2,2,", "1,3,3,1,1,3,3,1,", "0,0,1,1,0,0,1,1,"]
    (tmp_path / "state_before.fsm").write_text("\n".join(rows))
    effect = PROBE_SPECS["DETECT_WAKE_TERMINATION_NODES_BY_SURFACE"].assert_effect
    for record, ok in [
        (["0"], False),
        (["1", "4,", "1,", "1,"], None),
        (["1", "4,", "3,", "1,"], True),
    ]:
        (tmp_path / "state_after.fsm").write_text("\n".join(rows[:41] + record + rows[42:]))
        assert effect(SimpleNamespace(workdir=tmp_path)) is ok


@pytest.mark.parametrize(
    "command",
    """WRAPPER_EXECUTE
CAD_CREATE_SELF_MEDIAN_FROM_CURVES
CAD_CREATE_AUTO_ANNULAR_CROSS_SECTIONS
PRINT_ROTOR_INDUCED_VELOCITIES
ROTOR_INDUCED_VELOCITY_BLENDING
SET_OUTLET_TRAILING_EDGES
UNSTEADY_SOLVER_ANIMATION""".split(),
)
def test_p0590_measurement_recipe(command, tmp_path):
    text = generate_probe_script(PROBE_SPECS[command], "27.060", tmp_path).render()
    if command == "WRAPPER_EXECUTE":
        assert text.index("WRAPPER_TRANSFER RETAIN") < text.index("EXPORT_SURFACE_MESH OBJ 2")
    if command == "CAD_CREATE_AUTO_ANNULAR_CROSS_SECTIONS":
        assert (tmp_path / "spindle.stl").read_text().count("facet normal") > 40
    if "ROTOR" in command:
        assert text.index("CREATE_NEW_MOTION ROTARY") < text.index("START_SOLVER")
        assert "SET_MOTION_ROTOR_RPM" in text and "SET_SOLVER_UNSTEADY" in text
    if command == "SET_OUTLET_TRAILING_EDGES":
        assert (
            text.index("SET_BASE_REGION_TRAILING_EDGES")
            < text.index("CREATE_NEW_OUTLET")
            < text.index("PYFS_PROBE_BEGIN")
        )
    if command == "UNSTEADY_SOLVER_ANIMATION":
        assert "FREQUENCY 1" in text and "START_SOLVER" in text


def test_p0590_median_replaces_closed_section(tmp_path):
    foil = "CrossSection;1;0;0;0.5;0;-0.06;0;0;0;0.5;0;0.06;1;0;0\n"
    (tmp_path / "reference.ccs").write_text(foil)
    effect = PROBE_SPECS["CAD_CREATE_SELF_MEDIAN_FROM_CURVES"].assert_effect
    for state, expected in [
        (foil, False),
        (foil.replace("0.06", "0.03"), False),
        ("CrossSection;1;0;0;0.5;0;0.001;0;0;0\n", True),
    ]:
        (tmp_path / "curve.ccs").write_text(state)
        assert effect(artifacts_in(tmp_path)) is expected


def test_p0590_animation_output(tmp_path):
    effect = PROBE_SPECS["UNSTEADY_SOLVER_ANIMATION"].assert_effect
    folder = tmp_path / "pyfs_animation"
    folder.mkdir()
    for name, expected in [("other.txt", False), ("empty.vtk", False), ("step1.vtk", True)]:
        (folder / name).write_text(
            ""
            if name == "empty.vtk"
            else "# vtk DataFile Version 3.0\nmesh\nASCII\nDATASET POLYDATA\nPOINTS 3 float\n"
        )
        assert effect(artifacts_in(tmp_path)) is expected


def test_p0590_rotor_switch(tmp_path):
    cmd = "PRINT_ROTOR_INDUCED_VELOCITIES"
    solve = "Solving unsteady time-step iteration (1/1)...\n"
    row = "R=.750, dT/dR=.000, V_induced=.000 m/s, a=.000, b=.000, V_t=.000, F=1.000\n"
    (tmp_path / "log_final.txt").write_text(solve + row)
    assert judge(tmp_path, cmd) is None
    (tmp_path / "control.txt").write_text(solve)
    assert judge(tmp_path, cmd) is True
    (tmp_path / "control.txt").write_text(solve + row)
    assert judge(tmp_path, cmd) is None


def test_p0590_rotor_wake(tmp_path):
    cmd = "ROTOR_INDUCED_VELOCITY_BLENDING"
    row = "R=.750, dT/dR=.000, V_induced=.000 m/s, a=.000, b=.000, V_t=.000, F=1.000\n"
    (tmp_path / "control.txt").write_text(row)
    (tmp_path / "log_final.txt").write_text(row * 2)
    assert judge(tmp_path, cmd) is None
    script = generate_probe_script(PROBE_SPECS[cmd], "27.060", tmp_path).render()
    assert "SET_MOTION_SLIPSTREAM_WAKE_STABILIZATION 1 ENABLE" in script
    assert "loads.txt" in script
    assert "SET_MOTION_ROTOR_AXIS 1 X" in script
    assert "SET_MOTION_ROTOR_AXIS 1 X" in (tmp_path / "control_rotor.txt").read_text()
    assert "SET_MOTION_ROTOR_AXIS 1 X" in (tmp_path / "repeat_rotor.txt").read_text()

    def loads(name, value):
        (tmp_path / name).write_text(f"     Total,0,0,0,{value},0,0,0,0,0\n")

    (tmp_path / "repeat.txt").write_text(row)
    (tmp_path / "control.txt").write_text(row * 2)
    (tmp_path / "log_final.txt").write_text(row * 3)
    loads("control_loads.txt", ".2500")
    loads("loads.txt", ".2900")
    assert judge(tmp_path, cmd) is None  # no repeated control
    loads("repeat_loads.txt", ".2501")
    assert judge(tmp_path, cmd) is True
    loads("loads.txt", ".2499")
    assert judge(tmp_path, cmd) is None  # as large as the noise


def test_p0590_outlet_marks(tmp_path):
    effect = PROBE_SPECS["SET_OUTLET_TRAILING_EDGES"].assert_effect
    a = artifacts_in(tmp_path)
    for line, expected in [
        ("", False),
        ("4 trailing edges marked for base-region boundary Rim", False),
        ("4 trailing edges marked for outlet boundary Rim", True),
    ]:
        a = replace(a, log_after=f"{a.begin_marker}\n{line}\n{a.end_marker}")
        assert effect(a) is expected


MARKING = """CREATE_NEW_BASE_REGION
SET_BASE_REGION_CP
SET_BASE_REGION_TRAILING_EDGES
AUTO_DETECT_WAKE_TERMINATION_NODES
MARK_WAKE_TERMINATION_NODES
IMPORT_WAKE_EDGES_FROM_FILE
SURFACE_COMBINE
SURFACE_RENAME""".split()
GRAMMAR = """CREATE_AXIAL_VORTEX_SEPARATION
DELETE_SEPARATION
CREATE_STRATFORD_BULK_SEPARATION
CAD_CREATE_CROSS_SECTION""".split()


@pytest.mark.parametrize("version", ["26.127", "27.060"])
@pytest.mark.parametrize("command", MARKING + GRAMMAR)
def test_p0590_build_forms(command, version, tmp_path):
    text = generate_probe_script(PROBE_SPECS[command], version, tmp_path).render()
    scripts = [text, *(path.read_text() for path in tmp_path.glob("*.txt"))]
    lines = [line for script in scripts for line in script.splitlines()]
    assert any(line.split()[:1] == [command] for line in lines)
    if command == "CAD_CREATE_CROSS_SECTION":
        cut = next(line for line in lines if line.startswith(command + " "))
        # The 26.127 grammar was reconciled with its own manual at integration.
        assert cut.endswith(" 0 MESH")
        older = generate_probe_script(PROBE_SPECS[command], "26.125", tmp_path).render()
        assert any(
            row.startswith(command + " ") and row.endswith(" 0") for row in older.splitlines()
        )
    if command in GRAMMAR[:3]:
        create = GRAMMAR[0] if command == "DELETE_SEPARATION" else command
        index = next(i for i, line in enumerate(lines) if line.split()[:1] == [create])
        args = " ".join(lines[index : index + 2]).split()
        if create == GRAMMAR[0]:
            assert ("DISABLE" in args) == (version == "27.060")
        else:
            assert ("-0.37" in args) == (version == "27.060")


@pytest.mark.parametrize(
    "command",
    """SET_BASE_REGION_BENDING_ANGLE
SET_TRAILING_EDGE_SWEEP_ANGLE
SET_GEOMETRIC_EDGE_BLUNTNESS_ANGLE
SET_SURFACE_ROUGHNESS
SWEEPER_SET_MACH_SWEEP
TRANSLATE_COORDINATE_SYSTEM
DETECT_WAKE_TERMINATION_NODES_BY_SURFACE
SET_INLET_CUSTOM_PROFILE
CAD_CREATE_AUTO_CROSS_SECTIONS
WRAPPER_EXECUTE
CAD_CREATE_SELF_MEDIAN_FROM_CURVES
CAD_CREATE_AUTO_ANNULAR_CROSS_SECTIONS
PRINT_ROTOR_INDUCED_VELOCITIES
ROTOR_INDUCED_VELOCITY_BLENDING
SET_OUTLET_TRAILING_EDGES
UNSTEADY_SOLVER_ANIMATION
CREATE_FREE_SURFACE_TFI_MESH
CREATE_NEW_BASE_REGION
SET_BASE_REGION_CP
SET_BASE_REGION_TRAILING_EDGES
AUTO_DETECT_WAKE_TERMINATION_NODES
MARK_WAKE_TERMINATION_NODES
IMPORT_WAKE_EDGES_FROM_FILE
SURFACE_COMBINE
SURFACE_RENAME
CREATE_AXIAL_VORTEX_SEPARATION
DELETE_SEPARATION
CREATE_STRATFORD_BULK_SEPARATION
CAD_CREATE_CROSS_SECTION
WRAPPER_EDIT_LOCAL_CONTROL
WRAPPER_DELETE_ALL_LOCAL_CONTROLS
FREE_SURFACE_EXPORT_TYPE
DELETE_FREE_SURFACE
SET_FLUID
DETECT_LEADING_EDGE_WAKES_BY_SURFACE
CLEAR_LOG
FREE_SURFACE_WAVE_PROFILE_EXPORT
TRANSLATE_SURFACE_BY_FRAME
BOOLEAN_UNITE_PATH
BOOLEAN_UNITE_MESH
DELETE_6DOF_EXTERNAL_FORCE
ADD_USER_NOTE
IMPORT_USER_NOTE
USER_NOTES_APPEND_TO_OUTPUT
DELETE_USER_NOTE
COMPUTE_STABILITY_COEFFICIENTS
DELETE_TRANSITION_TRIP
IMPORT_TRIP_EDGES_FROM_FILE""".split(),
)
@pytest.mark.parametrize("version", ["27.060", "26.127"])
def test_p0590_campaign_catalog(command, version, tmp_path):
    from pyflightstream.script import Script

    script = Script(version)
    grammar = script.registry.for_version(script.version)
    assert command in PROBE_SPECS
    if command not in grammar:
        # A name the edition prints and the build refuses is out of the grammar by its own run.
        row = script.registry.commands[command].versions.get("27.060")
        assert version == "26.127" or (str(row.status) == "removed" and row.report)
    else:
        text = generate_probe_script(
            PROBE_SPECS[command], version, tmp_path, fsm=tmp_path / "case.fsm"
        ).render()
        region = text.split("PRINT PYFS_PROBE_BEGIN_" + command, 1)[1].split(
            "PRINT PYFS_PROBE_END_" + command, 1
        )[0]
        if "OpenVSP is unavailable" in region:
            assert command in ("BOOLEAN_UNITE_PATH", "BOOLEAN_UNITE_MESH")
            assert f"# {command} skipped" in region
        elif command in MARKING:
            assert any(command in path.read_text() for path in tmp_path.glob("*.txt"))
        else:
            assert sum(line.split()[:1] == [command] for line in region.splitlines()) == 1


def test_p0590_local_control_probe_asks_for_the_name_where_create_is_refused(tmp_path):
    """A refused prerequisite must not hide the verdict on the probed name."""
    from pyflightstream.commands import CommandNotInVersionError
    from pyflightstream.qa._spec_0590_geometry import _local_control
    from pyflightstream.script import Script

    for version, created in (("26.127", True), ("27.060", False)):
        script = Script(version)
        _local_control(script, tmp_path)
        assert ("WRAPPER_CREATE_LOCAL_CONTROL" in script.render()) is created
    with pytest.raises(CommandNotInVersionError):
        Script("27.060").emit("WRAPPER_CREATE_LOCAL_CONTROL")


def test_p0590_cleared_transcript(tmp_path):
    spec = PROBE_SPECS["CLEAR_LOG"]
    text = generate_probe_script(spec, "27.060", tmp_path).render()
    assert text.index("CLEAR_LOG\n") < text.index("cleared.txt")
    a = replace(artifacts_in(tmp_path), log_before="BEGIN\n", log_after="END\n")
    for line, ok in [("BEGIN\nEND\n", False), ("END\n", False), ("END\nPYFS_RESUMED\n", True)]:
        (tmp_path / "cleared.txt").write_text(line)
        assert spec.assert_effect(a) is ok


def test_p0590_note_append(tmp_path):
    effect = PROBE_SPECS["USER_NOTES_APPEND_TO_OUTPUT"].assert_effect
    (tmp_path / "control.txt").write_text("CL,0.3")
    for line, ok in [("", None), ("PYFS_OTHER", None), ("PYFS_NOTE_904", True)]:
        (tmp_path / "report.txt").write_text(line)
        assert effect(artifacts_in(tmp_path)) is ok


def test_p0590_stability_row(tmp_path):
    (tmp_path / "lift.txt").write_text("Total,0,0,0,.42,0,0,0,0,0")
    effect = PROBE_SPECS["COMPUTE_STABILITY_COEFFICIENTS"].assert_effect
    for line, ok in [("", None), ("other,+1.250", None), ("PYFS_DERIVATIVE,+0.275", True)]:
        (tmp_path / "stability.txt").write_text(line)
        assert effect(artifacts_in(tmp_path)) is ok


@pytest.mark.parametrize(
    "command,signal",
    [
        ("IMPORT_TRIP_EDGES_FROM_FILE", "1 trip edge imported"),
    ],
)
def test_p0590_transition_log(command, signal, tmp_path):
    from dataclasses import replace

    (tmp_path / "trip.txt").write_text("1\n2,0,-1\n")
    effect = PROBE_SPECS[command].assert_effect
    for msg, ok in [("", None), (signal.replace("1", "2"), None), (signal, True)]:
        a = replace(artifacts_in(tmp_path), log_after=f"{signal}\nBEGIN\n{msg}\nEND")
        assert effect(a) is ok


def test_p0590_translate_surface_by_frame(tmp_path):
    effect = PROBE_SPECS["TRANSLATE_SURFACE_BY_FRAME"].assert_effect
    (tmp_path / "reference.obj").write_text("v 1 0 0\nv 2 1 1\nf 1 1 2\n")
    for offset, ok in [(0.0, False), (0.12, False), (0.1, True)]:
        (tmp_path / "transformed.obj").write_text(
            f"v {1 + offset} 0 0\nv {2 + offset} 1 1\nf 1 1 2\n"
        )
        assert effect(artifacts_in(tmp_path)) is ok


def install_vsp(folder, monkeypatch):
    """Put an OpenVSP executable on the search path, which is all the probe looks for."""
    folder.mkdir()
    program = folder / "vsp.exe"
    program.write_bytes(b"")
    program.chmod(0o755)
    monkeypatch.setenv("PATH", str(folder))


def test_p0590_boolean_pair(tmp_path, monkeypatch):

    install_vsp(tmp_path / "bin", monkeypatch)
    import json

    path = Path(__file__).parent / "fixtures" / "p0460_marking_sections.json"
    sample = json.loads(path.read_text())["SURFACE_COMBINE"]
    before = sample["before"]
    saves(tmp_path, before, before)
    assert judge(tmp_path, "BOOLEAN_UNITE_MESH") is None
    saves(tmp_path, before, sample["after"])
    assert judge(tmp_path, "BOOLEAN_UNITE_MESH") is True


def judge(folder: Path, command: str):
    effect = PROBE_SPECS[command].assert_effect
    assert effect
    return effect(artifacts_in(folder))


def saves(folder: Path, before: str, after: str) -> None:
    (folder / "state_before.fsm").write_text(before)
    (folder / "state_after.fsm").write_text(after)


def test_p0590_fluid_record(tmp_path):
    air = "$PHYSICS_START$\nStandard Air\n1.22\n1.78e-5\n347\n300\n$PHYSICS_END$"
    water = "$PHYSICS_START$\nWater (L), pure\n1000\n1.000000047e-3\n337\n283\n$PHYSICS_END$"
    for row in ("1000", "1.000000047e-3", "283"):
        saves(tmp_path, air, water.replace(row, "2"))
        assert judge(tmp_path, "SET_FLUID") is False
    saves(tmp_path, air, water)
    assert judge(tmp_path, "SET_FLUID") is True
    saves(tmp_path, air, water.replace("283", "NaN"))
    assert judge(tmp_path, "SET_FLUID") is None


def test_p0590_force_indices(tmp_path):
    prefix = "$MOTION_START$\n1\n6DOF\n1,\nGust\n0,0\n"
    tail = " F, F,0,0\n0,0,0\n T, T, T, T, T, T,\n0,0,0\n0,0,0\n1\n"
    force = "1\nForce-1\n1\n0,0,0\n1,0,0\n0.1,0.1\n0.25,0,0\n0,0,500\n"
    before = prefix + force + tail + "1,\n1,\n$MOTION_END$"
    after = prefix + "0\n" + tail + "\n\n$MOTION_END$"
    saves(tmp_path, before, after)
    assert judge(tmp_path, "DELETE_6DOF_EXTERNAL_FORCE") is True
    saves(tmp_path, before, "$MOTION_START$\n$MOTION_END$")
    assert judge(tmp_path, "DELETE_6DOF_EXTERNAL_FORCE") is None
    for wrong in (after.replace("1,", ""), after.replace("\n\n\n", "\n1,\n1,\n")):
        saves(tmp_path, before, wrong)
        assert judge(tmp_path, "DELETE_6DOF_EXTERNAL_FORCE") is not True


@pytest.mark.parametrize("command", ["ADD_USER_NOTE", "IMPORT_USER_NOTE", "DELETE_USER_NOTE"])
def test_p0590_counted_notes(command, tmp_path):
    def state(rows):
        return f"$USER_NOTES_START$\n{rows}\n F\n$FREE_SURFACE_END$"

    for length, expected in [(12, None), (13, True)]:
        pair = [state("0"), state(f"1\n{length}\nPYFS_NOTE_904")]
        if command == "DELETE_USER_NOTE":
            pair.reverse()
        saves(tmp_path, *pair)
        assert judge(tmp_path, command) is expected


def test_p0590_turbulent_trip(tmp_path):
    effect = PROBE_SPECS["IMPORT_TRIP_EDGES_FROM_FILE"].assert_effect
    for count, ok in [(1, True), (11, None)]:
        log = f"BEGIN\n{count} turbulent trip edges imported\nEND"
        assert effect(replace(artifacts_in(tmp_path), log_after=log)) is ok


def test_p0590_note_footer(tmp_path):
    loads = "     Total,+.0000,+.0000\n"
    (tmp_path / "control.txt").write_text(loads)
    (tmp_path / "report.txt").write_text(
        loads + "     Begin user notes:\n     PYFS_NOTE_904\n     End user notes.\n"
    )
    assert judge(tmp_path, "USER_NOTES_APPEND_TO_OUTPUT") is True
    (tmp_path / "control.txt").write_text(loads + "     PYFS_NOTE_904\n")
    assert judge(tmp_path, "USER_NOTES_APPEND_TO_OUTPUT") is None


def test_p0590_lifting_derivative(tmp_path):
    cmd = "COMPUTE_STABILITY_COEFFICIENTS"
    script = generate_probe_script(PROBE_SPECS[cmd], "27.060", tmp_path).render()
    path = tmp_path / "stability.txt"
    path.write_text("     PYFS_DERIVATIVE,+.0000\n")
    assert judge(tmp_path, cmd) is None
    assert "wing.stl" in script and "SOLVER_SET_AOA 4.0" in script
    assert "DETECT_TRAILING_EDGES_BY_SURFACE" in script
    (tmp_path / "lift.txt").write_text("     Total,0,0,0,+.35,0,0,0,0,0\n")
    path.write_text("     PYFS_DERIVATIVE,+.2180\n")
    assert judge(tmp_path, cmd) is True


def test_p0590_seeded_trip(tmp_path):
    command = "DELETE_TRANSITION_TRIP"
    spec = PROBE_SPECS[command]
    script = generate_probe_script(spec, "27.060", tmp_path).render()
    assert spec.assert_effect(artifacts_in(tmp_path)) is None
    assert script.index("clean.fsm") < script.index("IMPORT_TRIP_EDGES_FROM_FILE")
    assert script.index("state_before.fsm") < script.index("DELETE_TRANSITION_TRIP 1")
    clean = "$MESH_START$\n1\nBody\n0\n$MESH_END$"
    clean += "\n$PHYSICS_START$\n0\n$PHYSICS_END$"
    marked = clean.replace("0\n", "1\n1,\n", 1)
    (tmp_path / "clean.fsm").write_text(clean)
    a = replace(artifacts_in(tmp_path), log_before="1 turbulent trip edges imported\nBEGIN")
    for prior, result, expected in [
        (clean, clean, None),
        (marked, marked, False),
        (marked, clean, True),
    ]:
        saves(tmp_path, prior, result)
        assert spec.assert_effect(a) is expected


def test_p0590_leading_wing(tmp_path):
    cmd = "DETECT_LEADING_EDGE_WAKES_BY_SURFACE"
    script = generate_probe_script(PROBE_SPECS[cmd], "27.060", tmp_path).render()
    assert "wing.stl" in script and "DETECT_TRAILING_EDGES_BY_SURFACE" in script
    saves(tmp_path, "$MESH_START$\nWing\nBody\n$MESH_END$", "$MESH_START$\nWing\nBody\n$MESH_END$")
    assert judge(tmp_path, cmd) is None


def test_p0590_annular_body(tmp_path):
    cmd = "CAD_CREATE_AUTO_ANNULAR_CROSS_SECTIONS"
    line = "CrossSection;2;0;0;2.5;0;0;3;0;0\n"
    for path in ("reference.ccs", "curve.ccs"):
        (tmp_path / path).write_text(line)
    assert judge(tmp_path, cmd) is None
    script = generate_probe_script(PROBE_SPECS[cmd], "27.060", tmp_path).render()
    assert "CAD_CREATE_INITIALIZE" in script
    assert "CAD_CREATE_AUTO_CROSS_SECTIONS" in script
    assert "CAD_CREATE_CURVE_UNSELECT" in script


@pytest.mark.parametrize("version", ["26.127", "27.060"])
def test_p0590_wave_file(tmp_path, version):
    command = "FREE_SURFACE_WAVE_PROFILE_EXPORT"
    profile = tmp_path / "wave.txt"
    profile.write_text(" Number of edges: 0\n L, X, Y, Z, wave_elevation\n")
    assert judge(tmp_path, command) is None
    profile.write_text(
        " Number of edges: 1\n L, X, Y, Z, wave_elevation\n"
        "  0.0000E+00,-0.9000E+01, 0.1250E+00, 0.2000E+02, 0.1725E-02,\n"
    )
    assert judge(tmp_path, command) is True
    profile.write_text(" Number of edges: 1\n")
    assert judge(tmp_path, command) is None
    script = generate_probe_script(
        PROBE_SPECS[command], version, tmp_path, fsm=tmp_path / "case.fsm"
    ).render()
    assert "START_SOLVER" in script
    assert f"{command} XZ 0.125\n{profile}\n" in script


@pytest.mark.parametrize("command", ["BOOLEAN_UNITE_MESH", "BOOLEAN_UNITE_PATH"])
def test_p0590_vsp_dependency(tmp_path, command, monkeypatch):

    monkeypatch.setenv("PATH", str(tmp_path / "empty"))
    script = generate_probe_script(PROBE_SPECS[command], "27.060", tmp_path).render()
    assert judge(tmp_path, command) is None
    assert "OpenVSP is unavailable" in script
    assert not any(row.startswith(command) for row in script.splitlines())
    install_vsp(tmp_path / "bin", monkeypatch)
    script = generate_probe_script(PROBE_SPECS[command], "27.060", tmp_path).render()
    if command == "BOOLEAN_UNITE_MESH":
        assert "BOOLEAN_UNITE_MESH -1\n" in script
        assert "BOOLEAN_UNITE_MESH 2\n1 2" not in script
    else:
        assert "vsp.exe" in script


FOURTH_COMMAND = "DETECT_LEADING_EDGE_WAKES_BY_SURFACE"


def _fourth_mesh(trailing, leading):
    return "\n".join(
        [
            "$MESH_START$",
            "2",
            "0",
            "1",
            "1,T,T,T",
            "Wing",
            "0,0,0",
            "2",
            "1,2,",
            "3,3,",
            "1,3,",
            "2,4,",
            "3,1,",
            "T,T,",
            f"{int(trailing)},{2 if leading else 0},",
            "0,0,",
            "0,0,",
            "T,T,",
            "0",
            "4",
            "1,1,0.2,0.4,",
            "0,0.1,0.115470053838,0.230940107676,",
            "0,0,0,0,",
            "$MESH_END$",
            "",
        ]
    )


@pytest.mark.parametrize(
    "count,marked,expected",
    [(12, True, True), (0, True, False), (12, False, False), (0, False, False)],
)
def test_p0590_leading_requires_log_and_saved_edge(tmp_path, count, marked, expected):
    spec = PROBE_SPECS[FOURTH_COMMAND]
    (tmp_path / "state_before.fsm").write_text(_fourth_mesh(True, False))
    (tmp_path / "state_after.fsm").write_text(_fourth_mesh(True, marked))
    a = artifacts_in(tmp_path)
    a = replace(
        a,
        log_after=(
            f"{a.begin_marker}\n{count} vortex shedding edges marked "
            f"on surface Wing\n{a.end_marker}\n"
        ),
    )
    assert spec.assert_effect(a) is expected


def test_p0590_leading_control_and_geometry(tmp_path):
    spec = PROBE_SPECS[FOURTH_COMMAND]
    script = generate_probe_script(spec, "27.060", tmp_path).render()
    assert script.index("DETECT_TRAILING_EDGES_BY_SURFACE") < script.index(FOURTH_COMMAND + " 1")
    assert (tmp_path / "wing.stl").exists()
    (tmp_path / "state_before.fsm").write_text(_fourth_mesh(False, False))
    (tmp_path / "state_after.fsm").write_text(_fourth_mesh(False, True))
    assert spec.assert_effect(artifacts_in(tmp_path)) is None
