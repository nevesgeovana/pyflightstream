"""Tier 1, 0.59.0: the output-note switch on two routes no test held (review round one, M2)."""

from __future__ import annotations

import pytest

from pyflightstream.cases import SimCase
from pyflightstream.cases.workflows import (
    RESTART_FROM_VARIABLE,
    RESTART_ITERATIONS_VARIABLE,
    build_script,
)
from pyflightstream.script import Script
from tests.tier1_offline.test_goal035_qsteady_rotor import _lines
from tests.tier1_offline.test_goal036_wheel_sections import _wheel
from tests.tier1_offline.test_restart_continuation import SAVED, _continuing_case

SWITCH = "USER_NOTES_APPEND_TO_OUTPUT "


def _with_notes(case: SimCase) -> SimCase:
    return SimCase.model_validate({**dict(case), "notes": {"append_to_outputs": True}})


@pytest.mark.requirement("FR-3855")
@pytest.mark.parametrize(
    ("verb", "names"),
    [
        ("EXPORT_SOLVER_ANALYSIS_SPREADSHEET", ["DP_qs01.txt", "DP_qs02.txt", "DP.txt"]),
        ("EXPORT_ALL_SURFACE_SECTIONS", ["DP_qs01_cp.txt", "DP_qs02_cp.txt", "DP_cp.txt"]),
    ],
)
def test_p0590_notes_wheel_switches_around_each_export(tmp_path, verb, names):
    case, _ = _wheel(tmp_path)

    rendered, _ = _lines(_with_notes(case), "27.060")

    lines = [line for line in rendered if line]
    found = [at for at, line in enumerate(lines) if line == verb]
    assert [lines[at + 1] for at in found] == names
    for at in found:
        assert lines[at - 1] == SWITCH + "ENABLE", lines[at + 1]
        assert lines[at + 2] == SWITCH + "DISABLE", lines[at + 1]


@pytest.mark.requirement("FR-3855")
def test_p0590_notes_continuation_switches_off_after_the_reopen():
    """The saved file may hold the switch on; it is off before the march."""
    case = _continuing_case(
        "{ADDITIONAL_ITERS=120}",
        **{RESTART_FROM_VARIABLE: SAVED, RESTART_ITERATIONS_VARIABLE: "120"},
    )
    script = Script("27.060")

    build_script(_with_notes(case), script)

    lines = script.render().splitlines()
    reopened, march = lines.index("OPEN"), lines.index("START_SOLVER")
    assert SWITCH + "DISABLE" in lines[reopened:march]
    assert SWITCH + "ENABLE" not in lines[:march]
