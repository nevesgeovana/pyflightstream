"""P0590 offline trials of the second campaign instruments (FR-49)."""

from pathlib import Path

import pytest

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
