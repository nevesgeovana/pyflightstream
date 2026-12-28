"""Tier 1: every command the package emits has a probe specification, for tier 2 (FR-342).

Marker P0340-T1-PROBE-SPECS, arm RG of GOAL-039, package QA-SPECS (PFS-2073.06). The census of R1
is read from the byte-identity goldens of the workflows (``tests/tier1_offline/goldens/workflows``):
every command a golden renders, on the build the golden is rendered for, that the build's database
holds. Counted when the package started, five commands had no catalog entry: ROTATE_SURFACE,
SURFACE_ROTATE, SET_MOTION_ANGULAR_VELOCITY, SET_MOTION_IS_ROTOR and
SET_NEW_UNSTEADY_SOLVER_ACTION; three carry entries now, two of them on 26.124. The two motion
commands exist only in builds before 26.101, so no authorised run can judge them, and
SONIC_VELOCITY, which the 25.100 and 26.000 goldens also render, is in no database view at all.
The tier-2 verdicts are the session's (RPT-127); each recorded status must follow the run's report.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from pathlib import Path

import pytest

from pyflightstream.commands import CommandRegistry
from pyflightstream.qa import specs
from pyflightstream.versions import known_versions
from tests.tier1_offline._p0340_probe_support import (
    RUN_LABEL_T1,
    build_script,
    run_report,
    status_on,
    target_line,
    verdict_mismatches,
    verdicts_of,
)
from tests.tier1_offline.test_p0590_probes_second import artifacts_in, saves
from tests.workflow_payloads import WORKFLOW_PAYLOADS

GOLDENS = Path(__file__).resolve().parent / "goldens" / "workflows"
#: The three commands the census found and covered, each with the builds that hold it
#: (26.125, registered by 0.37.0, 26.126, carried from it, and 26.127, carried from 26.126,
#: hold the two the 26.124 database holds).
CENSUS = {
    "ROTATE_SURFACE": ("26.122", "26.123", "26.124", "26.125", "26.126", "26.127", "27.060"),
    "SURFACE_ROTATE": ("25.000", "25.100", "26.000", "26.100", "26.101", "26.120", "26.121"),
    "SET_NEW_UNSTEADY_SOLVER_ACTION": (
        "26.122",
        "26.123",
        "26.124",
        "26.125",
        "26.126",
        "26.127",
        "27.060",
    ),
}
ON_26124 = ("ROTATE_SURFACE", "SET_NEW_UNSTEADY_SOLVER_ACTION")
#: Rendered by the goldens of builds before 26.101 and held by no database view of 26.120 or
#: later, so no authorised run can judge them and they carry no entry.
UNREACHABLE = ("SET_MOTION_ANGULAR_VELOCITY", "SET_MOTION_IS_ROTOR")


def _surface_state(active, suffix=""):
    if active:
        block = " T, F, T, T\n1,20,10,1\n20,-10,0,30,20\n231\nmesh"
    else:
        block = " F, F, T, T\n1,10,10,0\n0,0,0,1,1\n0\n0"
    return f"$PHYSICS_START$\n0,0\n{block}\n$PHYSICS_END$\n{suffix}"


@pytest.mark.parametrize("version", ["26.127", "27.060"])
@pytest.mark.parametrize(
    "command", ["CREATE_FREE_SURFACE_TFI_MESH", "DELETE_FREE_SURFACE", "FREE_SURFACE_EXPORT_TYPE"]
)
def test_p0590_surface_geometry(tmp_path, version, command):
    from pyflightstream.qa.probes import generate_probe_script

    fsm = tmp_path / "case.fsm"
    fsm.write_text("case")
    script = generate_probe_script(specs.PROBE_SPECS[command], version, tmp_path, fsm=fsm).render()
    assert "CREATE_FREE_SURFACE_TFI_MESH 20 -10 30 20 20 10 DISABLE" in script
    assert "SET_SIMULATION_LENGTH_UNITS" not in script
    if command == "DELETE_FREE_SURFACE":
        lines = script.splitlines()
        created = next(
            i for i, line in enumerate(lines) if line.startswith("CREATE_FREE_SURFACE_TFI_MESH ")
        )
        saved = next(i for i, line in enumerate(lines) if line.endswith("state_before.fsm"))
        assert created < saved < lines.index("DELETE_FREE_SURFACE")


@pytest.mark.parametrize("command", ["CREATE_FREE_SURFACE_TFI_MESH", "DELETE_FREE_SURFACE"])
def test_p0590_surface_effect_requires_the_transition(tmp_path, command):
    effect = specs.PROBE_SPECS[command].assert_effect
    assert effect is not None
    create = command.startswith("CREATE")
    absent, present = _surface_state(False), _surface_state(True)
    for before, after, expected in [
        (absent, present, True if create else None),
        (present, absent, None if create else True),
        (absent, _surface_state(False, "unrelated"), None),
        (present, _surface_state(True, "unrelated"), None),
        ("incomplete", present, None),
        (absent, present.replace("\n231\n", "\n0\n"), None),
    ]:
        saves(tmp_path, before, after)
        assert effect(artifacts_in(tmp_path)) is expected


def test_p0590_surface_export_keeps_its_file_judgement(tmp_path):
    effect = specs.PROBE_SPECS["FREE_SURFACE_EXPORT_TYPE"].assert_effect
    assert effect is not None
    assert effect(artifacts_in(tmp_path)) is None
    (tmp_path / "free_surface.vtk").write_text("export")
    assert effect(artifacts_in(tmp_path)) is True


@pytest.mark.parametrize(
    ("name", "line"),
    [
        ("CAD_CREATE_IMPORT_CURVE_TXT", "METER 2D 1 XZ -1"),
        ("CREATE_FREE_SURFACE_TFI_MESH", "20 -10 30 20 20 10 DISABLE"),
        ("CREATE_NEW_6DOF_EXTERNAL_FORCE", "1 0.25 0.0 0.0 0.1 0.1 0.0 0.0 500.0 1 1"),
        ("NEW_OFF_BODY_STREAMLINE", "1 0.5 0.3 0.2 DOWNSTREAM"),
        ("NEW_STREAMLINE_DISTRIBUTION", "1 0.4 0.2 0.1 0.6 0.4 0.1 3"),
    ],
)
@pytest.mark.parametrize("build", ["26.127", "27.060"])
def test_p0590_probe_arguments(tmp_path, build, name, line):
    """Build the target offline with the documented frame, count or switch."""
    from pyflightstream.qa.probes import generate_probe_script

    fsm = tmp_path / "x.fsm"
    fsm.write_text("x", encoding="utf-8")
    script = generate_probe_script(specs.PROBE_SPECS[name], build, tmp_path, fsm=fsm)
    assert f"{name} {line}" in script.render().splitlines()


@pytest.mark.parametrize(
    ("name", "seed"),
    [
        ("GENERATE_ALL_OFF_BODY_STREAMLINES", "1 0.4 0.2 0.1 0.6 0.4 0.1 3"),
        ("SET_OFF_BODY_STREAMLINE_LENGTH", "1 -1.0 0.5 -0.2 -1.0 0.5 0.2 3"),
    ],
)
def test_p0590_forms26127_distribution_can_seed_another_probe(tmp_path, name, seed):
    """The distribution is a prerequisite, verified on 26.127, so the seed needs no waiver."""
    from pyflightstream.qa.probes import generate_probe_script

    fsm = tmp_path / "wing.fsm"
    fsm.write_text("x", encoding="utf-8")
    spec = specs.PROBE_SPECS[name]
    script = generate_probe_script(spec, "26.127", tmp_path, fsm=fsm)
    assert f"NEW_STREAMLINE_DISTRIBUTION {seed}" in script.render().splitlines()
    assert "NEW_STREAMLINE_DISTRIBUTION" not in {use.command for use in script.waived_commands}


def emitted_by_the_goldens() -> dict[str, set[str]]:
    """Return {build: commands the workflow goldens render for it that its database holds}."""
    registry = CommandRegistry.load()
    views = {v.canonical: registry.for_version(v) for v in known_versions()}
    found: dict[str, set[str]] = {}
    for name, payload in sorted(WORKFLOW_PAYLOADS.items()):
        path = GOLDENS / payload
        build = Path(name).stem.rsplit("__", 1)[-1]
        if build not in views:
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            word = line.split(" ")[0]
            if word in views[build]:
                found.setdefault(build, set()).add(word)
    return found


def unspecified(
    emitted: Mapping[str, Iterable[str]], catalog: Iterable[str]
) -> dict[str, set[str]]:
    """Return {command: builds} for every emitted command the catalog has no entry for."""
    have = set(catalog)
    missing: dict[str, set[str]] = {}
    for build, commands in emitted.items():
        for command in commands:
            if command not in have:
                missing.setdefault(command, set()).add(build)
    return missing


def test_the_census_finds_no_emitted_command_without_an_entry_fr_342():
    """FR-342 and FR-342, marker P0340-T1-PROBE-SPECS: the goldens render nothing the catalog lacks.

    The two commands of the builds no authorised run reaches are the only ones left, named.
    """
    missing = unspecified(emitted_by_the_goldens(), specs.PROBE_SPECS)
    assert set(missing) == set(UNREACHABLE), missing


def test_the_census_counts_the_commands_it_found_when_the_package_started_fr_342():
    """FR-342, marker P0340-T1-PROBE-SPECS: three commands, in the builds the goldens name."""
    emitted = emitted_by_the_goldens()
    for command, builds in CENSUS.items():
        assert command in specs.PROBE_SPECS
        assert {b for b, names in emitted.items() if command in names} <= set(builds), command
    assert {c for c, builds in CENSUS.items() if "26.124" in builds} == set(ON_26124)


def test_a_planted_command_without_an_entry_is_refused_by_the_census_fr_342():
    """FR-342, marker P0340-T1-PROBE-SPECS: the control of the census test."""
    planted = {"26.124": {"ROTATE_SURFACE", "PYFS_PLANTED_COMMAND"}}
    assert unspecified(planted, specs.PROBE_SPECS) == {"PYFS_PLANTED_COMMAND": {"26.124"}}


@pytest.mark.parametrize(
    ("command", "build"), [(c, b) for c, builds in CENSUS.items() for b in builds]
)
def test_each_entry_builds_for_every_build_that_holds_its_command_fr_342(command, build):
    """FR-342, marker P0340-T1-PROBE-SPECS: the script emits the command on that build."""
    assert target_line(command, build).startswith(command)
    assert f"PYFS_PROBE_END_{command}" in build_script(command, build)


def test_the_unsteady_action_probe_registers_a_script_that_prints_a_marker_fr_342():
    """FR-342, marker P0340-T1-PROBE-SPECS: the action is observed through the log it writes."""
    script = build_script("SET_NEW_UNSTEADY_SOLVER_ACTION")
    assert "SET_NEW_UNSTEADY_SOLVER_ACTION SCRIPT PYFS_ACTION" in script
    assert script.index("SET_NEW_UNSTEADY_SOLVER_ACTION") < script.index("INITIALIZE_SOLVER")
    end = script.index("PYFS_PROBE_END_SET_NEW_UNSTEADY_SOLVER_ACTION")
    assert script.index("START_SOLVER") > end


def test_the_rotation_probe_changes_the_saved_mesh_not_a_placeholder_fr_342():
    """FR-342, marker P0340-T1-PROBE-SPECS: the rotation is judged on the saved simulation."""
    for command in ("ROTATE_SURFACE", "SURFACE_ROTATE"):
        assert specs.PROBE_SPECS[command].save_state


def test_each_status_equals_the_verdict_the_tier_2_report_records_fr_342():
    """FR-342, marker P0340-T1-PROBE-SPECS: the database follows the report of the native run.

    Until ``CMP-26124_<date>_t1-probe.yaml`` is committed the two commands of 26.124 keep the
    status they had; afterwards each status equals the verdict its line records.
    """
    statuses = {name: status_on(name) for name in ON_26124}
    report = run_report(RUN_LABEL_T1)
    if report is None:
        assert set(statuses.values()) == {"documented"}
        return
    assert verdict_mismatches(verdicts_of(report), statuses, ON_26124) == []


def test_a_planted_mismatch_is_found_for_the_tier_2_report_fr_342():
    """FR-342, marker P0340-T1-PROBE-SPECS: the control of the status check."""
    report = {"ROTATE_SURFACE": {"outcome": "verified"}}
    assert verdict_mismatches(report, {"ROTATE_SURFACE": "documented"}, ["ROTATE_SURFACE"])
    assert not verdict_mismatches(report, {"ROTATE_SURFACE": "verified"}, ["ROTATE_SURFACE"])
