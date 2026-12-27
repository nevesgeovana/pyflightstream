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
    }
    assert commands <= PROBE_SPECS.keys()


@pytest.mark.parametrize(
    "command", ["CAD_CREATE_CURVE_POINT", "CAD_CREATE_CURVE_LINE", "CAD_CREATE_CURVE_ARC"]
)
def test_p0590_created_curve_gains_coordinate(tmp_path, command):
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
        "CAD_CREATE_CURVE_DELETE_ALL",
        "CAD_CREATE_CURVE_DELETE_SELECTED",
        "CAD_CREATE_CURVE_DELETE_UNSELECTED",
        "CAD_CREATE_CONNECT_CURVES",
    ],
)
def test_p0590_curve_count_changes(tmp_path, command):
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
    after.write_text("CrossSection; 1; 0; 0\n", encoding="utf-8")
    assert spec.assert_effect(artifacts) is True
