"""Offline checks for the 0.59.0 geometry probes."""

import pytest

from pyflightstream.qa.probes import ProbeArtifacts, generate_probe_script
from pyflightstream.qa.specs import PROBE_SPECS
from pyflightstream.run import ExecutionResult


@pytest.mark.parametrize(
    ("command", "after"),
    [
        ("DELETE_COORDINATE_SYSTEM", "frame removed"),
        ("DUPLICATE_COORDINATE_SYSTEM", "frame copied"),
        ("MIRROR_COORDINATE_SYSTEM", "frame mirrored"),
        ("NORMALIZE_COORDINATE_SYSTEM", "frame normalized"),
        ("ROTATE_COORDINATE_SYSTEM", "frame rotated"),
        ("SET_COORDINATE_SYSTEM_NAME", "PYFS_RENAMED_FRAME"),
        ("TRANSLATE_COORDINATE_SYSTEM", "0.5511 0.1 0.2"),
        ("IMPORT", "PYFS_IMPORT_WING"),
    ],
)
def test_p0590_frame_probe_builds_and_observes_change(tmp_path, command, after):
    assert command in PROBE_SPECS
    spec = PROBE_SPECS[command]
    lines = generate_probe_script(spec, "26.127", tmp_path).render().splitlines()
    begin = next(i for i, line in enumerate(lines) if f"PYFS_PROBE_BEGIN_{command}" in line)
    end = next(i for i, line in enumerate(lines) if f"PYFS_PROBE_END_{command}" in line)
    assert (
        sum(line == command or line.startswith(command + " ") for line in lines[begin + 1 : end])
        == 1
    )
    if command in {"TRANSLATE_COORDINATE_SYSTEM"}:
        return  # Sized saved records are exercised in test_p0590_probes_second.
    before_file = tmp_path / "state_before.fsm"
    after_file = tmp_path / "state_after.fsm"
    before_file.write_text("original state\n", encoding="utf-8")
    after_file.write_text("original state\n", encoding="utf-8")
    artifacts = ProbeArtifacts(
        workdir=tmp_path,
        log_before="",
        log_after="",
        begin_marker="B",
        end_marker="E",
        execution=ExecutionResult(
            return_code=0, wall_time_s=0.0, timed_out=False, log_text=None, stdout="", stderr=""
        ),
    )
    assert spec.assert_effect is not None
    assert spec.assert_effect(artifacts) is False
    after_file.write_text(after + "\n", encoding="utf-8")
    assert spec.assert_effect(artifacts) is True


def test_p0590_geometry_catalog_completeness():
    commands = {
        "SURFACE_INVERT",
        "SURFACE_MIRROR",
        "SURFACE_SCALE",
        "TRANSLATE_SURFACE_IN_FRAME",
        "WRAPPER_DELETE_ALL_LOCAL_CONTROLS",
        "WRAPPER_CREATE_LOCAL_CONTROL",
        "WRAPPER_DELETE_ALL_VOLUME_CONTROLS",
        "WRAPPER_NEW_VOLUME_CONTROL",
        "WRAPPER_EDIT_LOCAL_CONTROL",
        "WRAPPER_SET_ANISOTROPY",
        "WRAPPER_SET_GLOBAL_SIZE",
        "WRAPPER_SET_INPUT",
        "WRAPPER_EXECUTE",
        "WRAPPER_SET_VERTEX_PROJECTION",
        "WRAPPER_TRANSFER",
        "DELETE_COORDINATE_SYSTEM",
        "DUPLICATE_COORDINATE_SYSTEM",
        "MIRROR_COORDINATE_SYSTEM",
        "NORMALIZE_COORDINATE_SYSTEM",
        "ROTATE_COORDINATE_SYSTEM",
        "SET_COORDINATE_SYSTEM_NAME",
        "TRANSLATE_COORDINATE_SYSTEM",
        "IMPORT",
        "CAD_CREATE_CURVE_POINT",
        "CAD_CREATE_CURVE_LINE",
        "CAD_CREATE_CURVE_ARC",
        "CAD_CREATE_CURVE_DELETE_ALL",
        "CAD_CREATE_CURVE_DELETE_SELECTED",
        "CAD_CREATE_CURVE_DELETE_UNSELECTED",
        "CAD_CREATE_CONNECT_CURVES",
        "CAD_BODY_ROTATE",
        "CAD_CREATE_CROSS_SECTION",
        "IMPORT_CAD",
        "CONVERT_CAD_TO_MESH",
        "CAD_CREATE_PROJECT_CURVE",
        "CAD_CREATE_PROJECT_MULTI_CURVE",
        "CAD_CREATE_SELF_MEDIAN_FROM_CURVES",
        "CAD_CREATE_AUTO_ANNULAR_CROSS_SECTIONS",
    }
    assert commands <= PROBE_SPECS.keys()


@pytest.mark.parametrize(
    ("command", "after"),
    [
        ("WRAPPER_CREATE_LOCAL_CONTROL", "0.2371"),
        ("WRAPPER_DELETE_ALL_LOCAL_CONTROLS", "deleted local"),
        ("WRAPPER_DELETE_ALL_VOLUME_CONTROLS", "deleted volume"),
        ("WRAPPER_NEW_VOLUME_CONTROL", "PYFS_VOLUME"),
        ("WRAPPER_EDIT_LOCAL_CONTROL", "0.2371"),
        ("WRAPPER_SET_ANISOTROPY", "2.371"),
        ("WRAPPER_SET_GLOBAL_SIZE", "0.2371"),
        ("WRAPPER_SET_INPUT", "input changed"),
        ("WRAPPER_EXECUTE", "wrapped"),
        ("WRAPPER_SET_VERTEX_PROJECTION", "projection changed"),
    ],
)
def test_p0590_wrapper_probe(tmp_path, command, after):
    assert command in PROBE_SPECS
    spec = PROBE_SPECS[command]
    lines = generate_probe_script(spec, "26.127", tmp_path).render().splitlines()
    begin = next(i for i, line in enumerate(lines) if f"PYFS_PROBE_BEGIN_{command}" in line)
    end = next(i for i, line in enumerate(lines) if f"PYFS_PROBE_END_{command}" in line)
    assert (
        sum(line == command or line.startswith(command + " ") for line in lines[begin + 1 : end])
        == 1
    )
    (tmp_path / "state_before.fsm").write_text("original state\n", encoding="utf-8")
    target = tmp_path / "state_after.fsm"
    target.write_text("original state\n", encoding="utf-8")
    before_mesh = "v 1 0 0\nf 1 1 1\n"
    (tmp_path / "reference.obj").write_text(before_mesh, encoding="utf-8")
    mesh = tmp_path / "wrapped.obj"
    mesh.write_text(before_mesh, encoding="utf-8")
    artifacts = ProbeArtifacts(
        workdir=tmp_path,
        log_before="",
        log_after="",
        begin_marker="B",
        end_marker="E",
        execution=ExecutionResult(
            return_code=0, wall_time_s=0.0, timed_out=False, log_text=None, stdout="", stderr=""
        ),
    )
    assert spec.assert_effect is not None
    assert spec.assert_effect(artifacts) is False
    target.write_text(after + "\n", encoding="utf-8")
    mesh.write_text(before_mesh + "f 1 1 1\n", encoding="utf-8")
    assert spec.assert_effect(artifacts) is True


def test_p0590_wrapper_transfer_adds_boundary(tmp_path):
    command = "WRAPPER_TRANSFER"
    assert command in PROBE_SPECS
    spec = PROBE_SPECS[command]
    lines = generate_probe_script(spec, "26.127", tmp_path).render().splitlines()
    begin = next(i for i, line in enumerate(lines) if f"PYFS_PROBE_BEGIN_{command}" in line)
    end = next(i for i, line in enumerate(lines) if f"PYFS_PROBE_END_{command}" in line)
    assert sum(line.startswith(command + " ") for line in lines[begin + 1 : end]) == 1
    one = "$MESH_START$\nheader\nheader\n1\n1,T,T,T\nControl\ncolour\n"
    two = "$MESH_START$\nheader\nheader\n2\n1,T,T,T\nControl\ncolour\n2,T,T,T\nWrap\ncolour\n"
    (tmp_path / "reference.fsm").write_text(one, encoding="utf-8")
    target = tmp_path / "transferred.fsm"
    target.write_text(one, encoding="utf-8")
    artifacts = ProbeArtifacts(
        workdir=tmp_path,
        log_before="",
        log_after="",
        begin_marker="B",
        end_marker="E",
        execution=ExecutionResult(
            return_code=0, wall_time_s=0.0, timed_out=False, log_text=None, stdout="", stderr=""
        ),
    )
    assert spec.assert_effect is not None
    assert spec.assert_effect(artifacts) is False
    target.write_text(two, encoding="utf-8")
    assert spec.assert_effect(artifacts) is True


@pytest.mark.parametrize(
    ("command", "after"),
    [
        ("SURFACE_INVERT", "inverted"),
        ("SURFACE_MIRROR", "-1"),
        ("SURFACE_SCALE", "2.371"),
        ("TRANSLATE_SURFACE_IN_FRAME", "1.5511"),
    ],
)
def test_p0590_surface_operations(tmp_path, command, after):
    assert command in PROBE_SPECS
    spec = PROBE_SPECS[command]
    lines = generate_probe_script(spec, "26.127", tmp_path).render().splitlines()
    begin = next(i for i, line in enumerate(lines) if f"PYFS_PROBE_BEGIN_{command}" in line)
    end = next(i for i, line in enumerate(lines) if f"PYFS_PROBE_END_{command}" in line)
    assert (
        sum(line == command or line.startswith(command + " ") for line in lines[begin + 1 : end])
        == 1
    )
    before = tmp_path / "state_before.fsm"
    target = tmp_path / "state_after.fsm"
    before.write_text("original state\n", encoding="utf-8")
    target.write_text("original state\n", encoding="utf-8")
    artifacts = ProbeArtifacts(
        workdir=tmp_path,
        log_before="",
        log_after="",
        begin_marker="B",
        end_marker="E",
        execution=ExecutionResult(
            return_code=0, wall_time_s=0.0, timed_out=False, log_text=None, stdout="", stderr=""
        ),
    )
    assert spec.assert_effect is not None
    (tmp_path / "reference.obj").write_text("v 1 0 0\nf 1 1 1\n", encoding="utf-8")
    mesh = tmp_path / "transformed.obj"
    mesh.write_text("v 1 0 0\nf 1 1 1\n", encoding="utf-8")
    assert spec.assert_effect(artifacts) is False
    target.write_text(after + "\n", encoding="utf-8")
    mesh.write_text(
        f"v {after if command != 'SURFACE_INVERT' else '1'} 0 0\nf 1 1 1\n", encoding="utf-8"
    )
    assert spec.assert_effect(artifacts) is True


@pytest.mark.parametrize(
    "command", ["CAD_CREATE_CURVE_POINT", "CAD_CREATE_CURVE_LINE", "CAD_CREATE_CURVE_ARC"]
)
def test_p0590_created_curve_gains_coordinate(tmp_path, command):
    assert command in PROBE_SPECS
    spec = PROBE_SPECS[command]
    lines = generate_probe_script(spec, "26.127", tmp_path).render().splitlines()
    begin = next(i for i, line in enumerate(lines) if f"PYFS_PROBE_BEGIN_{command}" in line)
    end = next(i for i, line in enumerate(lines) if f"PYFS_PROBE_END_{command}" in line)
    assert (
        sum(line == command or line.startswith(command + " ") for line in lines[begin + 1 : end])
        == 1
    )
    before = tmp_path / "reference.ccs"
    after = tmp_path / "curve.ccs"
    before.write_text("CrossSection; 0; 0; 0\n", encoding="utf-8")
    after.write_text(before.read_text(encoding="utf-8"), encoding="utf-8")
    artifacts = ProbeArtifacts(
        workdir=tmp_path,
        log_before="",
        log_after="",
        begin_marker="B",
        end_marker="E",
        execution=ExecutionResult(
            return_code=0, wall_time_s=0.0, timed_out=False, log_text=None, stdout="", stderr=""
        ),
    )
    assert spec.assert_effect is not None
    assert spec.assert_effect(artifacts) is False
    after.write_text("CrossSection; 0; 0; 0\nCrossSection; 4.25; 0; 0\n", encoding="utf-8")
    assert spec.assert_effect(artifacts) is True


@pytest.mark.parametrize(
    "command",
    [
        "CAD_CREATE_PROJECT_CURVE",
        "CAD_CREATE_PROJECT_MULTI_CURVE",
        "CAD_CREATE_SELF_MEDIAN_FROM_CURVES",
        "CAD_CREATE_AUTO_ANNULAR_CROSS_SECTIONS",
    ],
)
def test_p0590_curves_gained(tmp_path, command):
    assert command in PROBE_SPECS
    spec = PROBE_SPECS[command]
    lines = generate_probe_script(spec, "26.127", tmp_path).render().splitlines()
    begin = next(i for i, line in enumerate(lines) if f"PYFS_PROBE_BEGIN_{command}" in line)
    end = next(i for i, line in enumerate(lines) if f"PYFS_PROBE_END_{command}" in line)
    assert (
        sum(line == command or line.startswith(command + " ") for line in lines[begin + 1 : end])
        == 1
    )
    artifacts = ProbeArtifacts(
        workdir=tmp_path,
        log_before="",
        log_after="",
        begin_marker="B",
        end_marker="E",
        execution=ExecutionResult(
            return_code=0, wall_time_s=0.0, timed_out=False, log_text=None, stdout="", stderr=""
        ),
    )
    before = "CrossSection; 0; 0; 0.75; 1; 0; 0.75\n"
    (tmp_path / "reference.ccs").write_text(before, encoding="utf-8")
    target = tmp_path / "curve.ccs"
    target.write_text(before, encoding="utf-8")
    assert spec.assert_effect is not None
    if command == "CAD_CREATE_AUTO_ANNULAR_CROSS_SECTIONS":
        assert spec.assert_effect(artifacts) is None
        (tmp_path / "planar.ccs").write_text(
            "".join(f"CrossSection;{x};1;0;{x};0;1;{x};-1;0\n" for x in (-0.5, 0.0, 0.5))
        )
    assert spec.assert_effect(artifacts) is False
    if command == "CAD_CREATE_SELF_MEDIAN_FROM_CURVES":
        return  # The closed and open controls are in test_p0590_probes_second.
    if command == "CAD_CREATE_AUTO_ANNULAR_CROSS_SECTIONS":
        target.write_text(
            before
            + "".join(f"CrossSection; -1; {j}; 0; 0; {j}; 0; 1; {j}; 0\n" for j in (-1, 0, 1))
        )
    else:
        target.write_text(before + "CrossSection; 1; 0; 0\n", encoding="utf-8")
    assert spec.assert_effect(artifacts) is True


@pytest.mark.parametrize("command", ["IMPORT_CAD", "CONVERT_CAD_TO_MESH"])
def test_p0590_cad_import_or_conversion_adds_boundary(tmp_path, command):
    assert command in PROBE_SPECS
    spec = PROBE_SPECS[command]
    lines = generate_probe_script(spec, "26.127", tmp_path).render().splitlines()
    begin = next(i for i, line in enumerate(lines) if f"PYFS_PROBE_BEGIN_{command}" in line)
    end = next(i for i, line in enumerate(lines) if f"PYFS_PROBE_END_{command}" in line)
    assert (
        sum(line == command or line.startswith(command + " ") for line in lines[begin + 1 : end])
        == 1
    )
    artifacts = ProbeArtifacts(
        workdir=tmp_path,
        log_before="",
        log_after="",
        begin_marker="B",
        end_marker="E",
        execution=ExecutionResult(
            return_code=0, wall_time_s=0.0, timed_out=False, log_text=None, stdout="", stderr=""
        ),
    )
    one = "$MESH_START$\nheader\nheader\n1\n1,T,T,T\nControl\ncolour\n"
    two = "$MESH_START$\nheader\nheader\n2\n1,T,T,T\nControl\ncolour\n2,T,T,T\nCAD\ncolour\n"
    (tmp_path / "reference.fsm").write_text(one, encoding="utf-8")
    target = tmp_path / "converted.fsm"
    target.write_text(one, encoding="utf-8")
    assert spec.assert_effect is not None
    assert spec.assert_effect(artifacts) is False
    target.write_text(two, encoding="utf-8")
    assert spec.assert_effect(artifacts) is True


@pytest.mark.parametrize(
    "command",
    [
        "CAD_CREATE_CURVE_DELETE_ALL",
        "CAD_CREATE_CURVE_DELETE_SELECTED",
        "CAD_CREATE_CURVE_DELETE_UNSELECTED",
        "CAD_CREATE_CONNECT_CURVES",
    ],
)
def test_p0590_curve_count_changes(tmp_path, command):
    assert command in PROBE_SPECS
    spec = PROBE_SPECS[command]
    lines = generate_probe_script(spec, "26.127", tmp_path).render().splitlines()
    begin = next(i for i, line in enumerate(lines) if f"PYFS_PROBE_BEGIN_{command}" in line)
    end = next(i for i, line in enumerate(lines) if f"PYFS_PROBE_END_{command}" in line)
    assert (
        sum(line == command or line.startswith(command + " ") for line in lines[begin + 1 : end])
        == 1
    )
    before = tmp_path / "reference.ccs"
    after = tmp_path / "curve.ccs"
    before.write_text("CrossSection; 0; 0; 0\nCrossSection; 1; 0; 0\n", encoding="utf-8")
    after.write_text(before.read_text(encoding="utf-8"), encoding="utf-8")
    artifacts = ProbeArtifacts(
        workdir=tmp_path,
        log_before="",
        log_after="",
        begin_marker="B",
        end_marker="E",
        execution=ExecutionResult(
            return_code=0, wall_time_s=0.0, timed_out=False, log_text=None, stdout="", stderr=""
        ),
    )
    assert spec.assert_effect is not None
    assert spec.assert_effect(artifacts) is False
    y = 2 if command == "CAD_CREATE_CURVE_DELETE_SELECTED" else 0
    after.write_text(f"CrossSection; 1; {y}; 0\n", encoding="utf-8")
    assert spec.assert_effect(artifacts) is True


@pytest.mark.parametrize("command", ["CAD_BODY_ROTATE", "CAD_CREATE_CROSS_SECTION"])
def test_p0590_geometry_export_has_distinctive_coordinate(tmp_path, command):
    assert command in PROBE_SPECS
    spec = PROBE_SPECS[command]
    lines = generate_probe_script(spec, "26.127", tmp_path).render().splitlines()
    begin = next(i for i, line in enumerate(lines) if f"PYFS_PROBE_BEGIN_{command}" in line)
    end = next(i for i, line in enumerate(lines) if f"PYFS_PROBE_END_{command}" in line)
    assert (
        sum(line == command or line.startswith(command + " ") for line in lines[begin + 1 : end])
        == 1
    )
    artifacts = ProbeArtifacts(
        workdir=tmp_path,
        log_before="",
        log_after="",
        begin_marker="B",
        end_marker="E",
        execution=ExecutionResult(
            return_code=0, wall_time_s=0.0, timed_out=False, log_text=None, stdout="", stderr=""
        ),
    )
    assert spec.assert_effect is not None
    if command == "CAD_BODY_ROTATE":
        output = tmp_path / "rotated.obj"
        output.write_text("v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n", encoding="utf-8")
        assert spec.assert_effect(artifacts) is False
        output.write_text("v 0 0 0\nv -1 0 0\nv 0 1 0\nf 1 2 3\n", encoding="utf-8")
    else:
        (tmp_path / "reference.ccs").write_text("CrossSection; 2; 0; 0\n", encoding="utf-8")
        output = tmp_path / "curve.ccs"
        output.write_text("CrossSection; 2; 0; 0\n", encoding="utf-8")
        assert spec.assert_effect(artifacts) is False
        output.write_text("CrossSection; 2; 0; 0\nCrossSection; 0.37; 0; 0\n", encoding="utf-8")
    assert spec.assert_effect(artifacts) is True
