"""Tier 1: the matrix as a first-class run interface (v0.3 decision 3).

resolve_matrix binds the REF/SET/ENTRY/FS_BUILD columns to a synthetic
workspace input library in tmp_path; plan_matrix pre-flights without
executing; run_matrix executes through a StubSolver that mimics the
solver, so the whole path matrix, library, canonical campaign form,
pre-flight, executor, and manifest is exercised without FlightStream.

The three entry points live in TWO modules and this file imports them
from where they are, which is the point rather than an accident of
tidying: `resolve_matrix` binds the matrix to the workspace input
library and so belongs to `pyflightstream.workspace.matrix`, while
`plan_matrix` and `run_matrix` compose the campaign loop and so belong
to `pyflightstream.run.matrix` (OPS-2007.01). Only the reader and the
converter stayed in `pyflightstream.cases.matrix`.
"""

import argparse
import json
import os
import re
import shutil
import sys
import tomllib
import warnings
from pathlib import Path

import pytest

from pyflightstream._digest import file_sha256
from pyflightstream._errors import (
    PyflightstreamDeprecationWarning,
    PyflightstreamError,
    PyflightstreamWarning,
)
from pyflightstream.cases import matrix as matrix_mod
from pyflightstream.cases.matrix import (
    DEFAULT_VERSION_OPTION,
    MATRIX_COLUMNS,
    MatrixError,
    read_matrix,
    to_campaign,
)
from pyflightstream.cases.workflows import workflow_registry
from pyflightstream.options import option_context
from pyflightstream.qa.matrix import physics_matrix
from pyflightstream.qa.physics import PhysicsEnvironmentError
from pyflightstream.run import (
    FS_VERSION_FROM_DEFAULT,
    FS_VERSION_FROM_ROW,
    Assessment,
    LocalExecutor,
    PlanStatus,
)
from pyflightstream.run.cli import _build_parser
from pyflightstream.run.matrix import plan_matrix, run_matrix
from pyflightstream.script import helpers
from pyflightstream.versions import resolve
from pyflightstream.workspace import (
    CampaignWorkspace,
    InputArtifactError,
    RunStatus,
    WorkspaceError,
)
from pyflightstream.workspace._matrix_homes import (
    MATRIX_ARGUMENTS,
    MATRIX_STEM_ARGUMENTS,
    every_matrix,
    resolve_matrix_arguments,
)
from pyflightstream.workspace.excel_sync import ExcelSyncError, preview_sync
from pyflightstream.workspace.flight_condition import FlightConditionError
from pyflightstream.workspace.matrix import GEOMETRY_VARIABLE, resolve_matrix
from tests.support_helpers import FIXTURE as FIXTURE
from tests.support_helpers import FIXTURES as FIXTURES
from tests.support_helpers import REGISTRY_FIXTURE as REGISTRY_FIXTURE
from tests.support_helpers import fixture_codes as fixture_codes
from tests.support_helpers import make_library as make_library
from tests.support_helpers import saved_mesh_fixture as _saved_simulation_with
from tests.support_helpers import stage_geometry as stage_geometry
from tests.support_matrix_layout import current_layout
from tests.tier1_offline._geometry_verbs import main, parser_for
from tests.tier1_offline.test_excel_sync import blank as _fr310_matrix_homes_all__blank
from tests.tier1_offline.test_excel_sync import matrix as _fr310_matrix_homes_all__excel_matrix

# Codes map to registry names; the callables land in recipe_registry.
RECIPES = {"003": "steady", "004": "steady"}


def _p0460_matrix(tmp_path, geometry="wing.fsm"):
    workspace = make_library(tmp_path)
    saved = workspace.inputs_dir / "geometries" / geometry
    _saved_simulation_with(saved, ["wing_left"])
    matrix = tmp_path / "marked.fs"
    source = (FIXTURES / "workflow_rotor_matrix.fs").read_text(encoding="utf-8")
    header, rule, *rows = source.splitlines()
    row = rows[1].replace("| -        | r003", f"| {geometry} | r003")
    matrix.write_text("\n".join([header, rule, row]) + "\n", encoding="utf-8")
    return workspace, matrix, saved


def _p0460_plan(matrix, workspace):
    return plan_matrix(
        matrix,
        workspace,
        name="marked",
        recipes={},
        recipe_registry=workflow_registry(),
        default_fs_version="26.120",
        fs_exe=sys.executable,
        write_plan=False,
    )


@pytest.mark.parametrize("frame", ["ROTOR_SMRP", "ROTOR_RMRP1", "MRP", "REFERENCE"])
def test_p0461_plan_warns_once_and_skips_probe_frames_missing_from_the_row(tmp_path, frame):
    """RED on v0.46.0 for the two rotor frames: the plan BLOCKED the row instead."""
    workspace, matrix, _ = _p0460_matrix(tmp_path)
    (workspace.inputs_dir / "pproc" / "p001.toml").write_text(
        f'[[probes]]\nframe = "{frame}"\nscale = "m"\nparameters = ["VX"]\n'
        "points = 2\n[[probes.lines]]\nstart = [2, 0, 0]\nend = [2, 1, 0]\n",
        encoding="utf-8",
    )
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        plan = _p0460_plan(matrix, workspace)
    assert all(point.status is PlanStatus.READY for point in plan.points), plan.summary()
    about = [str(item.message) for item in caught if f"{frame!r}" in str(item.message)]
    about = [message for message in about if "will be ignored" in message]
    if frame.startswith("ROTOR"):
        # ONCE PER CAMPAIGN, although the row plans two points.
        assert len(about) == 1, about
        assert "'7002'" in about[0] and "[[probes]] entry 1" in about[0]
        assert "will be ignored on these rows" in about[0]
    else:
        assert not about


@pytest.mark.parametrize("suffix", ["obj", "stl", "igs", "ccs"], ids=lambda s: f"P0460-FSM-{s}")
def test_p0460_matrix_refuses_every_raw_geometry(tmp_path, suffix):
    workspace, matrix, _ = _p0460_matrix(tmp_path, f"wing.{suffix}")
    with pytest.raises(InputArtifactError, match="mark-boundaries.*wing.obj.*--apply"):
        _p0460_plan(matrix, workspace)


@pytest.mark.parametrize("choice", [0, 1, 2], ids=lambda n: f"P0460-SIDECAR-{n}")
def test_p0460_matrix_names_the_first_sidecar_in_owner_order(tmp_path, choice, capsys):
    workspace, matrix, saved = _p0460_matrix(tmp_path)
    names = ["wing.fsm.boundaries.toml", "wing.boundaries.toml", "wing.obj.boundaries.toml"]
    for index, name in enumerate(names[choice:], start=choice):
        (saved.parent / name).write_text(
            'boundaries = ["wing_left"]\n' if index == choice else "[trailing_edges.bad]\n",
            encoding="utf-8",
        )
    plan = _p0460_plan(matrix, workspace)
    assert all(point.status is PlanStatus.READY for point in plan.points)
    assert names[choice] in plan.summary()
    capsys.readouterr()
    assert (
        main(
            [
                "plan",
                str(matrix),
                "--workspace",
                str(workspace.root),
                "--fs-version",
                "26.120",
                "--fs-exe",
                sys.executable,
            ]
        )
        == 0
    )
    output = capsys.readouterr().out
    assert output.count(f"POL {plan.points[0].sim_id}: boundaries read from ") == 1
    assert str(saved.parent / names[choice]) in output
    assert not any(name in output for name in names[choice + 1 :])


@pytest.mark.parametrize(
    "table",
    ["import", "trailing_edges.wing", "wake_termination", "base_regions.wing"],
    ids=lambda t: f"P0460-DECLARATION-{t}",
)
def test_p0460_matrix_refuses_declarations_before_reading_their_contents(tmp_path, table):
    workspace, matrix, saved = _p0460_matrix(tmp_path)
    saved.with_name("wing.fsm.boundaries.toml").write_text(
        f'boundaries = ["wing_left"]\n[{table}]\n', encoding="utf-8"
    )
    with pytest.raises(InputArtifactError, match="mark-boundaries"):
        _p0460_plan(matrix, workspace)


def test_p0460_matrix_inventories_an_unrecorded_saved_simulation(tmp_path):
    workspace, matrix, saved = _p0460_matrix(tmp_path)
    plan = _p0460_plan(matrix, workspace)
    assert all(point.status is PlanStatus.READY for point in plan.points)
    assert saved.with_name("wing.fsm.boundaries.toml").is_file()


@pytest.mark.parametrize("missing", [False, True], ids=["P0460-STALE-INPUT", "P0460-MISSING-INPUT"])
def test_p0460_matrix_refuses_stale_marking_input(tmp_path, missing):
    workspace, matrix, saved = _p0460_matrix(tmp_path)
    source = saved.with_suffix(".obj")
    source.write_text("mesh", encoding="utf-8")
    saved.with_suffix(".mark.json").write_text(
        json.dumps({"fs_build": "26.120", "inputs": {str(source): file_sha256(source)}}),
        encoding="utf-8",
    )
    if missing:
        source.unlink()
    else:
        source.write_text("changed", encoding="utf-8")
    with pytest.raises(InputArtifactError, match="wing.obj.*mark-boundaries.*--overwrite"):
        _p0460_plan(matrix, workspace)


def test_p0460_matrix_warns_once_for_all_marked_build_mismatches(tmp_path):
    workspace, matrix, saved = _p0460_matrix(tmp_path)
    saved.with_suffix(".mark.json").write_text(
        json.dumps({"fs_build": "26.125", "inputs": {}}), encoding="utf-8"
    )
    body = matrix.read_text(encoding="utf-8")
    matrix.write_text(body + body.splitlines()[-1].replace("7002", "7004") + "\n", encoding="utf-8")
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        _p0460_plan(matrix, workspace)
    notices = [str(item.message) for item in caught if "marked build" in str(item.message)]
    assert len(notices) == 1
    assert all(value in notices[0] for value in ["7002", "7004", "26.120", "26.125"])


@pytest.mark.parametrize(
    "mode",
    ["reynolds", "altitude", "inherit", "no-pins"],
    ids=["P0460-RE-WARNING", "P0460-ALT-WARNING", "P0460-INHERIT", "P0460-NO-PINS"],
)
def test_p0460_plan_warns_once_for_all_superseded_setup_pins(tmp_path, mode):
    workspace = make_library(tmp_path)
    matrix = tmp_path / "conditions.fs"
    body = FIXTURE.read_text(encoding="utf-8")
    if mode in {"altitude", "inherit"}:
        body = re.sub(r", REmi:[0-9.]+", ", ALTFT:3600" if mode == "altitude" else "", body)
    matrix.write_text(body, encoding="utf-8")
    if mode != "no-pins":
        for setup in (workspace.inputs_dir / "setups").glob("*.toml"):
            with setup.open("a", encoding="utf-8") as stream:
                stream.write("\n[flight_condition]\nTK = 310.0\nPPA = 120000.0\n")
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        plan_matrix(
            matrix,
            workspace,
            name="matrix",
            default_fs_version="26.120",
            recipes=RECIPES,
            write_plan=False,
            fs_exe=sys.executable,
        )
    messages = [
        str(w.message) for w in caught if "dropped setup flight-condition pins" in str(w.message)
    ]
    assert len(messages) == int(mode in {"altitude", "reynolds"})
    if messages:
        for row in read_matrix(matrix):
            assert messages[0].count(f"POL {row.pol}:") == 1
        assert "PPA" in messages[0]
        assert ("ALTFT:3600" if mode == "altitude" else "REmi:4.38") in messages[0]
        assert ("TK" in messages[0]) == (mode == "altitude")


HEADER = (
    "POL | AIRCRAFT | DESCRIPTION | RE | MACH | SWEEP_TYPE | SWEEP_VALUES | REF | SET "
    "| ENTRY | FS_SCRIPT | FS_BUILD | HIDDEN | RUN | VAR_NAMES_VALUES"
)


class StubSolver(LocalExecutor):
    def __init__(self, code: str):
        super().__init__(fs_exe=sys.executable, hidden=True)
        self.code = code

    def _argv(self, script_path: Path) -> list[str]:
        return [sys.executable, "-c", self.code, str(script_path)]


# Writes whatever the SCRIPT asks it to export, rather than a fixed
# name, which is the only form that can exercise collection: a stub that
# always writes 'loads.txt' passes whatever the case declares. The
# sibling stub in test_run_campaign.py has always done it this way.
WRITES_LOADS = (
    "import pathlib, sys; "
    "lines = pathlib.Path(sys.argv[1]).read_text().splitlines(); "
    "[pathlib.Path(lines[i + 1]).write_text('LOADS') "
    "for i, line in enumerate(lines) if line == 'EXPORT_SOLVER_ANALYSIS_SPREADSHEET']"
)
#: The same, and the saved simulation beside it: a row naming a run type
#: declares its final .fsm on every point since 0.27.0 (G11), and no pproc
#: artifact can switch it off, so a stub carrying such a row writes it too.
#: And the file each SAVE_PLOT_TO_FILE names: a steady point declares the
#: solver's residual and load plots by default since 0.27.0 (G04).
WRITES_LOADS_AND_THE_SIMULATION = (
    "import pathlib, sys; "
    "lines = pathlib.Path(sys.argv[1]).read_text().splitlines(); "
    "[pathlib.Path(lines[i + 1]).write_text("
    "{'SAVEAS': 'FSM', 'SAVE_PLOT_TO_FILE': 'PLOT'}.get(line, 'LOADS')) "
    "for i, line in enumerate(lines) "
    "if line in ('EXPORT_SOLVER_ANALYSIS_SPREADSHEET', 'SAVEAS', 'SAVE_PLOT_TO_FILE')]"
)


def matrix_recipe(case, script):
    helpers.free_stream(script)
    helpers.initialize_solver(script)
    helpers.solver_settings(
        script,
        vorticity_drag_boundaries="all",
        aoa=case.point.get("alpha", 0.0),
        velocity=30.0,
        iterations=case.solver.iterations,
        convergence=case.solver.convergence,
    )
    helpers.start_solver(script)
    # The managed protocol: a recipe exports case.outputs[i], never a
    # literal, so the loop collects exactly the files the case declared.
    # This emitted the literal "loads.txt" until 2026-08-03, which was
    # invisible because to_campaign never declared any outputs and the
    # collection step therefore had nothing to look for.
    script.emit("EXPORT_SOLVER_ANALYSIS_SPREADSHEET", case.outputs[0])
    script.emit("CLOSE_FLIGHTSTREAM")


def converged(case, execution, sim_dir):
    return Assessment(status=RunStatus.CONVERGED, iterations=120, residual=3.2e-6)


def code_for(pol, kind, path=FIXTURE):
    """Return the `kind` code the row with this POL names."""
    for row in read_matrix(path, active_only=False):
        if row.pol == pol:
            return {"ref": row.ref_code, "set": row.set_code, "entry": row.pproc_code}[kind]
    raise AssertionError(f"POL {pol} is not in {path}")


def register(workspace, build_id, exe_path, version=None):
    """Append one entry to a workspace build registry, in either shape.

    With `version` left out the entry is the bare path string the
    registry has always taken; given one it is the TABLE shape added at
    PFS-2009.05, which is the only way a build declares the FlightStream
    version its scripts are emitted under.
    """
    if version is None:
        entry = f'"{build_id}" = "{exe_path}"\n'
    else:
        entry = f'"{build_id}" = {{ path = "{exe_path}", version = "{version}" }}\n'
    with open(workspace.inputs_dir / "executables.toml", "a", encoding="utf-8") as handle:
        handle.write(entry)
    return workspace


def write_matrix(path, rows):
    """Write current fixture rows from the test's compact positional data."""
    lines = [" | ".join(MATRIX_COLUMNS)]
    for text in rows:
        row = dict(
            zip(
                (key.strip() for key in HEADER.split("|")),
                (value.strip() for value in text.split("|")),
                strict=True,
            )
        )
        variables = row["VAR_NAMES_VALUES"]
        for key in ("GEOMETRY", "SYMMETRY"):
            match = re.search(rf"(?:^|/)\s*{key}\s*:\s*([^/]+)", variables)
            row[key] = match[1].strip() if match else "-"
            if match:
                variables = variables[: match.start()] + variables[match.end() :]
        if row["GEOMETRY"] != "-" and not Path(row["GEOMETRY"]).suffix:
            row["GEOMETRY"] += ".fsm"
        axis = {"AL": "ALPHA", "BE": "BETA"}[row["SWEEP_TYPE"]]
        row["FLIGHT_CONDITION"] = f"MACH:{row['MACH']}, REmi:{row['RE']}, {axis}:sweep"
        row["PPROC"] = "p" + row["ENTRY"].removeprefix("e")
        row["WORKFLOW"] = "LEGACY"
        variables = variables.strip(" /")
        row["VAR_NAMES_VALUES"] = (
            variables + " / " if variables else ""
        ) + f"RECIPE: {row['FS_SCRIPT']}"
        lines.append(" | ".join(row.get(key, "-") for key in MATRIX_COLUMNS))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


# --- resolution: hits ------------------------------------------------------


def _preset_gains(workspace, text):
    """Append a table to a setup preset the fixture matrix names."""
    setup = workspace.inputs_dir / "setups" / "s003.toml"
    setup.write_text(setup.read_text(encoding="utf-8") + text, encoding="utf-8")
    return setup


def _resolve_the_fixture(workspace):
    return resolve_matrix(
        FIXTURE,
        workspace,
        name="matrix",
        fs_version="26.120",
        recipes=RECIPES,
        fs_exe="C:/fs/FlightStream.exe",
    )


def test_a_preset_that_still_states_aliases_is_refused_and_names_the_reference(tmp_path):
    """A SURVIVING MUTANT FOUND THIS, and it is the only thing telling a user.

    The QA lens of the release review replaced the `_moved_to_the_reference`
    call with `pass`, verified the mutation was live, and ran three modules:
    310 passed in BOTH arms. The warning fires five times in that run and
    nothing asserted it, so the one sentence that tells a user to move their
    table before 0.17.0 stops reading it could be deleted with a green
    suite.

    TWO BRANCHES, TWO CASES, because a mutant that blanks one survives the
    other. This is the aliases branch; the next case is the frames one.
    """
    workspace = make_library(tmp_path)
    _preset_gains(workspace, '\n[aliases]\nairframe = ["Wing"]\n')
    with pytest.raises(PyflightstreamError, match=r"\[aliases\].*reference"):
        _resolve_the_fixture(workspace)


def test_a_preset_that_still_states_frames_is_refused_and_names_the_reference(tmp_path):
    """The second branch, which the mutant that blanked it survived.

    ON A RUN-TYPE ROW, because a LEGACY row meets a different answer: its
    recipe reads no frames table, so the entries would reach no script while
    the record claimed them, and the reader REFUSES rather than warns. Both
    are right and they are different sentences; this case is the warning and
    the case below is the refusal.
    """
    workspace = make_library(tmp_path)
    _preset_gains(workspace, '\n[[frames]]\nname = "NAC"\norigin = [0.4, 0.0, 0.1]\n')
    row = (
        "9001 | TestWing | FRAMED | 3.10 | 0.0890 | AL | 0.0 | r003 | s003 | e001 "
        "| 003 |          | 0 | 1 | OUTPUTS: loads_{point}.txt"
    )
    path = write_matrix(tmp_path / "framed.fs", [row])
    text = path.read_text(encoding="utf-8")
    path.write_text(
        text.replace("| LEGACY ", "| steady ").replace("OUTPUTS: loads_{point}.txt / ", ""),
        encoding="utf-8",
    )
    with pytest.raises(PyflightstreamError, match=r"\[frames\].*reference"):
        resolve_matrix(
            path,
            workspace,
            name="framed",
            fs_version="26.120",
            recipes=RECIPES,
            fs_exe="C:/fs/FlightStream.exe",
        )


def test_a_legacy_row_is_refused_the_frames_table_rather_than_warned(tmp_path):
    """The other half of the same fact, and the reason it is not one branch.

    A LEGACY row's recipe is the reader of its own inputs and it reads no
    frames table, so a preset that still carries one would have the entries
    recorded and never emitted. That is a refusal rather than a deprecation,
    and it names the row and the file.
    """
    workspace = make_library(tmp_path)
    _preset_gains(workspace, '\n[[frames]]\nname = "NAC"\norigin = [0.4, 0.0, 0.1]\n')
    with pytest.raises(PyflightstreamError) as refused:
        _resolve_the_fixture(workspace)
    message = str(refused.value)
    # THE MOVED-TABLE REFUSAL REACHES IT FIRST since 0.15.0 stopped reading
    # the preset for these tables at all, so the sentence a LEGACY row meets
    # is the same one every row meets, which is one sentence rather than two.
    assert "s003" in message and "reference" in message, message


def test_a_preset_that_states_neither_warns_about_neither(tmp_path):
    """The discriminator. Without it the two above are satisfied by a constant."""
    import warnings as _warnings

    workspace = make_library(tmp_path)
    with _warnings.catch_warnings(record=True) as caught:
        _warnings.simplefilter("always")
        _resolve_the_fixture(workspace)
    moved = [
        w
        for w in caught
        if issubclass(w.category, PyflightstreamDeprecationWarning)
        and "reference" in str(w.message)
    ]
    assert not moved, [str(w.message)[:90] for w in moved]


def test_resolve_matrix_applies_reference_and_setup_to_the_cases(tmp_path):
    workspace = make_library(tmp_path)
    with pytest.warns(UserWarning, match="wake_layers"):
        resolved = resolve_matrix(
            FIXTURE,
            workspace,
            name="matrix",
            fs_version="26.120",
            recipes=RECIPES,
            fs_exe="C:/fs/FlightStream.exe",
        )
    campaign = resolved.campaign
    assert campaign.fs_exe == str(Path("C:/fs/FlightStream.exe"))
    by_sim = {sim.sim_id: sim for sim in campaign.sims}
    # POL 9001: REF 003 and SET 003.
    assert by_sim["9001"].reference.area == 10.0
    assert by_sim["9001"].reference.length == 1.2
    assert by_sim["9001"].solver.iterations == 400
    # POL 9002: SET 002 maps both runtime keys.
    assert by_sim["9002"].solver.iterations == 800
    assert by_sim["9002"].solver.convergence == 1e-6
    # POL 9006: the distinct REF 004.
    assert by_sim["9006"].reference.area == 12.0
    # The historical codes survive in the variables (lossless), whatever
    # the matrix spells them as.
    assert by_sim["9001"].variables["matrix_ref"] == code_for("9001", "ref")
    assert by_sim["9001"].variables["matrix_set"] == code_for("9001", "set")
    # ENTRY groups come back verbatim for the script and post layers.
    assert resolved.pprocs[code_for("9001", "entry")].groups == {
        "1": ["all"],
        "2": ["wing_left"],
    }
    # The unmapped preset key stays verbatim in the artifact.
    assert resolved.setups[code_for("9001", "set")].settings["wake_layers"] == 4


# --- PFS-2027.02 and .04: the resolver, and where it must sit ------------


def test_the_flight_condition_resolves_against_the_rows_own_reference(tmp_path):
    """The end-to-end path, and the ORDERING it depends on.

    THIS TEST IS THE ORDERING GUARD, and it fails rather than asking.
    In `resolve_matrix` the reference is bound to a LOCAL at the top of
    the per-row loop and reaches the case only through the `model_copy`
    that closes it, so `case.reference` is still None while the loop body
    runs. A resolver moved above that binding would therefore see no
    length at all, and every Reynolds constraint in the matrix would be
    refused -- or, worse, silently resolved against nothing if the
    refusal were ever relaxed. Asserting the length that was USED is what
    detects the move: 1.2 is REF 003's chord, and no other value in this
    fixture is 1.2.
    """
    workspace = make_library(tmp_path)
    with pytest.warns(UserWarning, match="wake_layers"):
        resolved = resolve_matrix(
            FIXTURE,
            workspace,
            name="matrix",
            fs_version="26.120",
            recipes=RECIPES,
            fs_exe="C:/fs/FlightStream.exe",
        )
    condition = resolved.conditions["9001"]
    assert condition.reference_length_m == 1.2, (
        "the resolver did not see REF 003's chord, which is what happens "
        "when it runs before the reference is bound"
    )
    assert condition.stated == {"MACH": 0.1441, "REmi": 4.38}
    assert condition.density_source == "solved-from-reynolds"
    assert condition.reynolds == pytest.approx(4.38e6)


def test_a_setup_supplies_the_flight_condition_pins(tmp_path):
    """PFS-2030.08: the pins live in the setup, and the row states what varies.

    The table is read where `recorded_only` and the stabilization pair are
    read, BEFORE the loop that refuses a key naming no solver setting;
    without that it would be refused as a misspelling of something.
    """
    workspace = make_library(tmp_path)
    setup = workspace.inputs_dir / "setups" / f"{code_for('9001', 'set')}.toml"
    setup.write_text(
        setup.read_text(encoding="utf-8")
        + "\n[flight_condition]\nMUPas = 1.789e-5\nASMPS = 340.29\n",
        encoding="utf-8",
    )
    with pytest.warns(UserWarning, match="wake_layers"):
        resolved = resolve_matrix(
            FIXTURE,
            workspace,
            name="matrix",
            fs_version="26.120",
            recipes=RECIPES,
            fs_exe="C:/fs/FlightStream.exe",
        )
    condition = resolved.conditions["9001"]
    assert condition.viscosity_pa_s == 1.789e-5
    assert condition.sonic_velocity_m_per_s == 340.29
    # The row is unchanged and says so; the four it did not state are
    # beside it, not folded into it.
    assert condition.stated == {"MACH": 0.1441, "REmi": 4.38}
    assert condition.defaulted == {"MUPas": 1.789e-5, "ASMPS": 340.29}
    assert code_for("9001", "set") in condition.defaults_origin
    # AND THE PINS ARE LOAD-BEARING, which is the half an equality of
    # dictionaries would not show: Mach is taken against the pinned sonic
    # velocity and the density is solved against the pinned viscosity.
    assert condition.velocity_m_per_s == pytest.approx(0.1441 * 340.29)
    assert condition.density_kg_m3 == pytest.approx(
        4.38e6 * 1.789e-5 / (condition.velocity_m_per_s * 1.2)
    )
    # And the record's half: the case carries what the row did not state,
    # so a run record written from it is recomputable.
    case = {sim.sim_id: sim for sim in resolved.campaign.sims}["9001"]
    assert case.flight_condition == {"MACH": 0.1441, "REmi": 4.38}
    assert case.flight_condition_defaults == {"MUPas": 1.789e-5, "ASMPS": 340.29}
    assert case.fluid.viscosity_pa_s == 1.789e-5


def test_a_setup_flight_condition_table_refuses_a_key_that_is_not_a_pin(tmp_path):
    """And it is refused as a flight-condition key, not as a solver setting."""
    workspace = make_library(tmp_path)
    setup = workspace.inputs_dir / "setups" / f"{code_for('9001', 'set')}.toml"
    setup.write_text(
        setup.read_text(encoding="utf-8") + "\n[flight_condition]\nMACH = 0.2\n",
        encoding="utf-8",
    )
    with pytest.raises(FlightConditionError, match="MACH") as refused:
        with pytest.warns(UserWarning, match="wake_layers"):
            resolve_matrix(
                FIXTURE,
                workspace,
                name="matrix",
                fs_version="26.120",
                recipes=RECIPES,
                fs_exe="C:/fs/FlightStream.exe",
            )
    assert code_for("9001", "set") in str(refused.value)
    assert "MUPas" in str(refused.value), "the refusal lists what the table may hold"


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        # EVERY REFUSAL OF THE READER, and a quality review is why the list
        # is complete: three of these four branches were reached by no
        # test, each was a surviving mutant, and the bool line is the
        # sharpest -- a documented hazard, a deliberate line of code, and
        # nothing that failed if it were deleted. TOML spells nan and inf
        # natively, so all four are reachable from a real file.
        ("flight_condition = 5\n", "is a TABLE"),
        ('[flight_condition]\nMUPas = "thin"\n', "is a number"),
        ("[flight_condition]\nMUPas = true\n", "is a number"),
        ("[flight_condition]\nMUPas = nan\n", "not a finite number"),
        ("[flight_condition]\nMUPas = inf\n", "not a finite number"),
        ("[flight_condition]\nMUPas = -inf\n", "not a finite number"),
    ],
)
def test_a_setup_flight_condition_table_of_the_wrong_shape_is_refused(tmp_path, body, expected):
    """A pin is a finite number: anything else would reach a solved state."""
    workspace = make_library(tmp_path)
    setup = workspace.inputs_dir / "setups" / f"{code_for('9001', 'set')}.toml"
    setup.write_text(setup.read_text(encoding="utf-8") + "\n" + body, encoding="utf-8")
    with pytest.raises(InputArtifactError, match="MUPas|flight_condition") as refused:
        with pytest.warns(UserWarning, match="wake_layers"):
            resolve_matrix(
                FIXTURE,
                workspace,
                name="matrix",
                fs_version="26.120",
                recipes=RECIPES,
                fs_exe="C:/fs/FlightStream.exe",
            )
    assert expected in str(refused.value)


def test_a_setup_table_is_judged_without_asking_what_any_row_states(tmp_path):
    """PFS-2030.08, and the reason it is a separate test from the one above.

    The vocabulary rule used to live only inside the resolver, which the
    workspace calls per ROW THAT STATES A CONDITION. Every matrix row
    states one, because the reader refuses an empty cell, so the defect
    was unreachable through the matrix -- and a guarantee resting on an
    invariant enforced in another module is not a guarantee. The reader is
    asked here DIRECTLY, with no row and no matrix, which is the only way
    to assert that the file alone decides.
    """
    from pyflightstream.workspace.inputs import SetupArtifact
    from pyflightstream.workspace.matrix import _condition_defaults

    with pytest.raises(FlightConditionError, match="MACH") as refused:
        _condition_defaults(SetupArtifact(settings={"flight_condition": {"MACH": 0.2}}), "s001")
    assert "inputs/setups/s001.toml" in str(refused.value), "the refusal names the file"
    # And the accepting half, so the refusal is not satisfied by a constant.
    assert _condition_defaults(
        SetupArtifact(settings={"flight_condition": {"mupas": 1.789e-5}}), "s001"
    ) == {"MUPas": 1.789e-5}


def test_a_misspelt_flight_condition_table_is_not_answered_as_a_solver_setting(tmp_path):
    """The near miss whose generic remedy would have made the table inert.

    `[flight_conditions]` reaches no pin, so it used to fall to the
    unknown-solver-setting refusal, which calls it a setting this package
    cannot emit and offers `recorded_only` as the remedy. Following that
    advice makes the table legal, silent and INERT: four pinned fluid
    constants reaching no script, on a surface whose premise is that a
    silent drop costs a result.
    """
    workspace = make_library(tmp_path)
    setup = workspace.inputs_dir / "setups" / f"{code_for('9001', 'set')}.toml"
    setup.write_text(
        setup.read_text(encoding="utf-8") + "\n[flight_conditions]\nMUPas = 1.789e-5\n",
        encoding="utf-8",
    )
    # NO `pytest.warns` HERE, and the difference is the finding: this
    # refusal fires inside `_solver_from_setup`, BEFORE the recorded-only
    # warning that every other refusal in this file arrives after.
    with pytest.raises(InputArtifactError, match="flight_conditions") as refused:
        resolve_matrix(
            FIXTURE,
            workspace,
            name="matrix",
            fs_version="26.120",
            recipes=RECIPES,
            fs_exe="C:/fs/FlightStream.exe",
        )
    message = str(refused.value)
    assert "misspelled" in message
    assert "Do NOT name it in recorded_only" in message
    assert "no solver setting this package can emit" not in message


def test_the_resolved_state_reaches_the_case_fields_it_has(tmp_path):
    """Velocity, Mach and Reynolds land on the case; the rest rides along."""
    workspace = make_library(tmp_path)
    with pytest.warns(UserWarning, match="wake_layers"):
        resolved = resolve_matrix(
            FIXTURE,
            workspace,
            name="matrix",
            fs_version="26.120",
            recipes=RECIPES,
            fs_exe="C:/fs/FlightStream.exe",
        )
    case = {sim.sim_id: sim for sim in resolved.campaign.sims}["9001"]
    condition = resolved.conditions["9001"]
    assert case.mach == pytest.approx(condition.mach)
    assert case.velocity == pytest.approx(condition.velocity_m_per_s)
    assert case.reynolds == pytest.approx(condition.reynolds)
    # And the condition AS WRITTEN travels on the case too, which is what
    # lets a reader recompute the resolution rather than trust it.
    assert case.flight_condition == {"MACH": 0.1441, "REmi": 4.38}


def test_a_row_stating_no_condition_is_refused_by_the_reader(tmp_path):
    """The mandatoriness RE and MACH had, inherited by what replaced them.

    Written in the CURRENT layout directly rather than through
    `write_matrix`, which goes via the legacy upgrade: the old format
    had RE and MACH as mandatory numeric columns, so a row with no flow
    condition at all is a thing only the new layout can even express.

    IT IS REFUSED, and that is the point of the test. An independent
    review found this accepted silently, which would have been a
    loosening smuggled in by a format change: the case would reach a
    builder with no velocity, no density and no Reynolds number while
    looking exactly like a working row.
    """
    from pyflightstream.cases.matrix import _COLUMNS

    workspace = make_library(tmp_path)
    cells = {name: "" for name in _COLUMNS}
    cells.update(
        {
            "POL": "9101",
            "AIRCRAFT": "TestWing",
            "DESCRIPTION": "NO_CONDITION",
            "FLIGHT_CONDITION": "",
            "SWEEP_VALUES": "0.0",
            "REF": code_for("9001", "ref"),
            "SET": code_for("9001", "set"),
            "PPROC": code_for("9001", "entry"),
            "FS_BUILD": "MANUAL",
            "HIDDEN": "0",
            "RUN": "1",
            "WORKFLOW": "LEGACY",
            "VAR_NAMES_VALUES": "OUTPUTS: loads_{point}.txt / RECIPE: 003",
        }
    )
    matrix = tmp_path / "silent.fs"
    header_line = " | ".join(_COLUMNS)
    data_line = " | ".join(cells[name] for name in _COLUMNS)
    matrix.write_text(header_line + "\n" + data_line + "\n", encoding="utf-8")
    with pytest.raises(MatrixError) as caught:
        resolve_matrix(
            matrix,
            workspace,
            name="matrix",
            fs_version="26.120",
            recipes=RECIPES,
            fs_exe="C:/fs/FlightStream.exe",
        )
    message = str(caught.value)
    assert "9101" in message
    assert "FLIGHT_CONDITION" in message
    # It names the columns it replaced, so a user migrating knows why a
    # cell they never had to fill in is suddenly required.
    assert "RE" in message and "MACH" in message
    # And it gives something to copy rather than only a rule.
    assert "MACH:0.20, REmi:5.5" in message


def test_registry_build_resolves_the_executable(tmp_path):
    exe = "C:/fs26120/FlightStream.exe"
    workspace = make_library(tmp_path, register_build=("26.120", exe))
    resolved = resolve_matrix(
        REGISTRY_FIXTURE, workspace, name="matrix", fs_version="26.120", recipes=RECIPES
    )
    assert resolved.fs_exe == Path(exe)
    assert resolved.campaign.fs_exe == str(Path(exe))


# --- resolution: misses, all didactic --------------------------------------


@pytest.mark.filterwarnings("ignore:setup preset")
def test_missing_reference_names_the_row_the_id_and_the_folder(tmp_path):
    workspace = make_library(tmp_path)
    code = code_for("9006", "ref")
    (workspace.inputs_dir / "references" / f"{code}.toml").unlink()
    with pytest.raises(InputArtifactError, match=rf"POL 9006.*inputs/references/{code}\.toml"):
        resolve_matrix(
            FIXTURE,
            workspace,
            name="matrix",
            fs_version="26.120",
            recipes=RECIPES,
            fs_exe="C:/fs/FlightStream.exe",
        )


@pytest.mark.filterwarnings("ignore:setup preset")
def test_missing_setup_and_group_are_didactic_too(tmp_path):
    workspace = make_library(tmp_path)
    setup_code = code_for("9001", "set")
    (workspace.inputs_dir / "setups" / f"{setup_code}.toml").unlink()
    with pytest.raises(InputArtifactError, match=rf"SET column.*inputs/setups/{setup_code}\.toml"):
        resolve_matrix(
            FIXTURE,
            workspace,
            name="matrix",
            fs_version="26.120",
            recipes=RECIPES,
            fs_exe="C:/fs/FlightStream.exe",
        )
    workspace = make_library(tmp_path / "second")
    group_code = code_for("9001", "entry")
    (workspace.inputs_dir / "pproc" / f"{group_code}.toml").unlink()
    entry_miss = rf"PPROC column.*inputs/pproc/{group_code}\.toml"
    with pytest.raises(InputArtifactError, match=entry_miss):
        resolve_matrix(
            FIXTURE,
            workspace,
            name="matrix",
            fs_version="26.120",
            recipes=RECIPES,
            fs_exe="C:/fs/FlightStream.exe",
        )


def test_manual_build_requires_the_explicit_override(tmp_path):
    workspace = make_library(tmp_path)
    with pytest.raises(MatrixError, match="MANUAL.*fs_exe"):
        resolve_matrix(FIXTURE, workspace, name="matrix", fs_version="26.120", recipes=RECIPES)


def test_unregistered_build_points_at_the_registry_and_the_override(tmp_path):
    workspace = make_library(tmp_path)  # registry template only, no entries
    with pytest.raises(InputArtifactError, match=r"26\.120.*executables\.toml"):
        resolve_matrix(
            REGISTRY_FIXTURE, workspace, name="matrix", fs_version="26.120", recipes=RECIPES
        )


def test_a_build_no_row_can_reach_is_still_refused_by_the_registry(tmp_path):
    """Two builds are no longer refused, and an unregistered one still is.

    The multi-build refusal is gone (PFS-2009.05), so this matrix reaches
    the registry with two ids instead of being stopped above it. The
    remedy the message offers is the one that applies to a cell.
    """
    workspace = make_library(tmp_path, register_build=("26.120", "C:/fs26120/FlightStream.exe"))
    row = (
        "700{n} | TestWing | MIXED | 3.10 | 0.0890 | AL | 0.0 | 003 | 002 | 001 | 003 "
        "| {build} |  0 | 1 | FSM_FILE:wing_clean"
    )
    matrix = write_matrix(
        tmp_path / "mixed.fs",
        [row.format(n=1, build="26.100"), row.format(n=2, build="26.120")],
    )
    with pytest.raises(InputArtifactError) as caught:
        resolve_matrix(matrix, workspace, name="matrix", fs_version="26.120", recipes=RECIPES)

    message = str(caught.value)
    assert "FS_BUILD column" in message and "'26.100'" in message, message
    assert "campaign default" not in message, (
        f"a build id that a CELL names was reported as the campaign default: {message}"
    )


def test_two_builds_resolve_to_two_installations(tmp_path):
    """The item's headline: one matrix, two rows, two solver builds.

    Refused outright until PFS-2009.05, on the ground that a campaign
    binds to exactly one installation. It no longer does: a case names
    its build and the campaign loop takes a builds mapping, so the
    record can say which of the two a point ran on instead of naming the
    campaign's for both.
    """
    workspace = make_library(tmp_path)
    register(workspace, "26.120", "C:/fs26120/FlightStream.exe")
    register(workspace, "26.123", "C:/fs26123/FlightStream.exe", version="26.123")
    row = (
        "700{n} | TestWing | MIXED | 3.10 | 0.0890 | AL | 0.0 | r003 | s002 | e001 | 003 "
        "| {build} |  0 | 1 | FSM_FILE:wing_clean / OUTPUTS: loads_{{point}}.txt"
    )
    matrix = write_matrix(
        tmp_path / "two_builds.fs",
        [row.format(n=1, build="26.120"), row.format(n=2, build="26.123")],
    )

    resolved = resolve_matrix(
        matrix, workspace, name="matrix", fs_version="26.120", recipes=RECIPES
    )

    assert resolved.row_builds == ("26.120", "26.123")
    assert {build: entry.fs_exe for build, entry in resolved.builds.items()} == {
        "26.120": Path("C:/fs26120/FlightStream.exe"),
        "26.123": Path("C:/fs26123/FlightStream.exe"),
    }
    # The bare string declares no version and the table declares one.
    assert resolved.builds["26.120"].fs_version is None
    assert resolved.builds["26.123"].fs_version == "26.123"
    # Every active row names a build, so no row runs on the campaign's
    # own installation and it is the first row's rather than the
    # default's; either way it is an executable this matrix really uses.
    assert resolved.fs_exe == Path("C:/fs26120/FlightStream.exe")


@pytest.mark.filterwarnings("ignore:setup preset")
def test_bad_setup_value_is_refused_didactically(tmp_path):
    workspace = make_library(tmp_path)
    broken = f"{code_for('9002', 'set')}.toml"
    (workspace.inputs_dir / "setups" / broken).write_text('iterations = "many"\n', encoding="utf-8")
    with pytest.raises(InputArtifactError, match="does not fit the case solver settings"):
        resolve_matrix(
            FIXTURE,
            workspace,
            name="matrix",
            fs_version="26.120",
            recipes=RECIPES,
            fs_exe="C:/fs/FlightStream.exe",
        )


# --- plan_matrix: pre-flight without execution ------------------------------


def test_plan_matrix_preflights_every_point_without_executing(tmp_path):
    exe = "C:/fs26120/FlightStream.exe"
    workspace = make_library(tmp_path, register_build=("26.120", exe))
    plan = plan_matrix(
        REGISTRY_FIXTURE,
        workspace,
        name="matrix",
        default_fs_version="26.120",
        recipes=RECIPES,
        recipe_registry={"steady": matrix_recipe},
    )
    assert [entry.status for entry in plan.points] == [PlanStatus.READY] * 4
    assert workspace.read_manifest() == []
    # Under the matrix's own folder, so several matrices of one workspace
    # keep their own plan (PFS-2031.04).
    assert plan.plan_file == workspace.root / "post" / REGISTRY_FIXTURE.stem / "plan.json"
    assert plan.plan_file.is_file()


# --- FR-95, GOAL-019 item 3: a steady row is ONE job -------------------------


#: A stub that writes the file named on the line after ANY export verb, not
#: just the spreadsheet one. A registered run type exports several kinds and
#: the point is only collected when every declared one exists, so the narrower
#: stub above cannot carry a `steady` row.
#: A surface VTK in the layout the solver writes one (RPT-074), which a stub
#: hands back where a script exports the VTK: since 0.28.0 the package writes
#: the Tecplot from it (G45), so a placeholder there is a point whose Tecplot
#: cannot be written.
STUB_VTK = (
    "# vtk DataFile Version 3.0\nFlightStream vtk output\nASCII\nDATASET POLYDATA\n"
    "POINTS 3 float\n0 0 0\n1 0 0\n0 1 0\nPOLYGONS 1 4\n3 0 1 2\n"
    "CELL_DATA 1\nSCALARS Cp_reference FLOAT\nLOOKUP_TABLE default\n-0.5\n"
)
#: Native nodal export of the same reference-frame triangle, with explicit values.
STUB_NATIVE_TECPLOT = (
    'TITLE="Native fixture"\nVARIABLES="X","Y","Z","Singularity_strength"\n'
    "ZONE T=Solver, NODES=3, ELEMENTS=1, FACES=3, DATAPACKING=BLOCK, "
    "ZONETYPE=FEPolygon, NumConnectedBoundaryFaces=0, TotalNumBoundaryConnections=0\n"
    "0 1 0\n0 0 1\n0 0 0\n0.125 1.125 2.125\n1 2 2 3 3 1\n1 1 1\n0 0 0\n"
)
#: Both surface sources are real-format fixtures; other outputs are placeholders.
STUB_BODY = (
    f"({STUB_VTK!r} if line.split(' ')[0] == 'EXPORT_SOLVER_ANALYSIS_VTK' else "
    f"{STUB_NATIVE_TECPLOT!r} if line.split(' ')[0] == 'EXPORT_SOLVER_ANALYSIS_TECPLOT' "
    "else 'DATA')"
)


WRITES_EVERY_EXPORT = (
    "import pathlib, sys; "
    "from pyflightstream.cases import EXPORT_KINDS; "
    "verbs = {kind[2] for kind in EXPORT_KINDS}; "
    "lines = pathlib.Path(sys.argv[1]).read_text().splitlines(); "
    f"[pathlib.Path(lines[i + 1]).write_text({STUB_BODY}) "
    "for i, line in enumerate(lines) "
    "if line.split(' ')[0] in verbs and i + 1 < len(lines)]"
)


class CountingStub(StubSolver):
    """A stub that records every invocation, so a test can count processes.

    Counting the SCRIPTS on disk is not the same measurement: a builder
    could write one script and still be called once per point, or write
    several and run one. The number that matters to a cluster, to a wall
    clock and to a run record is how many times the solver was started.
    """

    def __init__(self, code):
        super().__init__(code)
        self.invocations = []

    def run_script(self, script_path, working_dir, timeout_s=None):
        # THE PRE-FLIGHT IS NOT A POINT. It asks each installation which
        # build it is, once per campaign, from a temporary directory of its
        # own; counting it would make every job look like one more.
        if Path(script_path).name != "preflight.txt":
            self.invocations.append(Path(script_path))
        return super().run_script(script_path, working_dir, timeout_s=timeout_s)


def _steady_sweep_matrix(tmp_path, cell=""):
    """A workspace and a matrix holding ONE steady row of three points."""
    workspace = make_library(tmp_path, register_build=("26.120", "C:/fs/FS.exe"))
    stage_geometry(workspace, "wing_clean.fsm")
    header = " | ".join(matrix_mod._COLUMNS)
    row = " | ".join(
        {
            "POL": "5001",
            "HIDDEN": "0",
            "RUN": "1",
            "AIRCRAFT": "Wing",
            "DESCRIPTION": "WARM",
            "FLIGHT_CONDITION": "MACH:0.1, REmi:2.3, ALPHA:sweep, BETA:0.0",
            "SWEEP_VALUES": "-2.0,0.0,2.0",
            "GEOMETRY": "wing_clean.fsm",
            "REF": "r003",
            "SET": "s002",
            "PPROC": "p001",
            "SYMMETRY": "NONE",
            "FS_BUILD": "26.120",
            "WORKFLOW": "steady",
            # A registered run type declares no OUTPUTS: the pproc artifact
            # says what a point exports, which is the whole reason the cell is
            # refused here.
            "VAR_NAMES_VALUES": cell.lstrip(" /"),
        }.get(name, "-")
        for name in matrix_mod._COLUMNS
    )
    path = tmp_path / "warm.fs"
    path.write_text(header + "\n" + "-" * 40 + "\n" + row + "\n", encoding="utf-8")
    return workspace, path


def test_p0420_p1_1d_plan_rehearses_the_one_job_builder(tmp_path):
    # A supplied per-point recipe accepts the row, but the actual shared steady
    # builder refuses its unknown key. Planning must rehearse that job too. The
    # unknown key is a demoted refusal since PFS-2184.07, so the strict policy
    # asks for the refusal the rehearsal must reach (REL2-009).
    workspace, matrix = _steady_sweep_matrix(tmp_path, cell="ONE_JOB_UNKNOWN: 1")

    def point_recipe(case, script):
        script.emit("ECHO", "custom per-point recipe")

    plan = plan_matrix(
        matrix,
        workspace,
        warning_refusals=True,
        name="warm",
        recipes=RECIPES,
        default_fs_version="26.120",
        recipe_registry={**workflow_registry(), "steady": point_recipe},
    )
    assert len(plan.points) == 3
    assert all(p.status == PlanStatus.BLOCKED and "ONE_JOB_UNKNOWN" in p.error for p in plan.points)


@pytest.mark.requirement("FR-3381")
def test_rel3_002_an_uncarried_sim_is_warned_once_per_plan(tmp_path):
    """REL3-002: the row selection and the campaign narrowing do not both say it."""
    from pyflightstream._errors import EmptySelectionWarning

    workspace, matrix = _steady_sweep_matrix(tmp_path)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        plan = plan_matrix(
            matrix,
            workspace,
            name="warm",
            recipes=RECIPES,
            default_fs_version="26.120",
            sims=["5001", "9999"],
        )
    assert len(plan.points) == 3
    said = [w for w in caught if issubclass(w.category, EmptySelectionWarning)]
    assert len(said) == 1, [str(w.message) for w in said]
    assert "9999" in str(said[0].message)


def test_p0420_p1_1d_plan_names_thin_blade_beside_source(tmp_path):
    from pyflightstream.workspace._degenerate import derive_thin_blade
    from pyflightstream.workspace.sidecars import inventory_sidecar
    from tests.tier1_offline.test_p0340_thin_blade import _blade, _write_obj

    workspace, matrix = _steady_sweep_matrix(tmp_path)
    folder = workspace.inputs_dir / "geometries" / "blade"
    folder.mkdir()
    source = _write_obj(folder / "blade.obj", *_blade())
    inventory_sidecar(source).write_text(
        'boundaries = ["Blade1"]\n[import]\nunits = "METER"\n', encoding="utf-8"
    )
    derived = derive_thin_blade(source, root_offset=0.05)
    assert derived.mesh.parent == source.parent
    saved = _saved_simulation_with(derived.mesh.with_suffix(".fsm"), ["Blade1"])
    saved.with_name(saved.name + ".boundaries.toml").write_text(
        'boundaries = ["Blade1"]\n', encoding="utf-8"
    )
    matrix.write_text(
        matrix.read_text(encoding="utf-8").replace("wing_clean.fsm", saved.name),
        encoding="utf-8",
    )
    pproc = workspace.inputs_dir / "pproc" / "p001.toml"
    pproc.write_text(
        pproc.read_text(encoding="utf-8").replace("wing_left", "Blade1"), encoding="utf-8"
    )
    plan = plan_matrix(
        matrix,
        workspace,
        name="warm",
        recipes=RECIPES,
        default_fs_version="26.120",
        recipe_registry=workflow_registry(),
    )
    assert len(plan.points) == 3
    assert all(p.status == PlanStatus.READY for p in plan.points), [p.error for p in plan.points]


@pytest.mark.requirement("FR-95")
def test_goal019_warm_a_steady_row_is_one_job_for_all_its_points(tmp_path):
    """Her convention of 2026-09-12, and the shape the predecessor already had.

    THREE POINTS, ONE PROCESS. The predecessor's steady recipe opens the
    geometry once, sets the solver once and then loops the alphas without
    clearing anything (GEO-043, finding 1), which is what makes a warm
    steady row ONE cluster job rather than three.
    """
    workspace, matrix = _steady_sweep_matrix(tmp_path)
    stub = CountingStub(WRITES_EVERY_EXPORT)
    records = run_matrix(
        matrix,
        workspace,
        name="warm",
        default_fs_version="26.120",
        recipes=RECIPES,
        recipe_registry=workflow_registry(),
        assess=converged,
        executor=stub,
    )
    assert len(stub.invocations) == 1, (
        "a warm steady row of three points started the solver "
        f"{len(stub.invocations)} times; it is ONE job"
    )
    assert len(records) == 1, f"three points produced {len(records)} records; a job is one record"
    assert len(set(stub.invocations)) == 1, "one job runs one script"


def test_goal019_warm_the_one_record_names_every_point_it_ran(tmp_path):
    """One record per job does not mean losing the points.

    The record has to say WHICH points the job ran and IN WHAT ORDER,
    because a warm sweep's result depends on the order and nothing
    recorded it before this release.
    """
    workspace, matrix = _steady_sweep_matrix(tmp_path)
    records = run_matrix(
        matrix,
        workspace,
        name="warm",
        default_fs_version="26.120",
        recipes=RECIPES,
        recipe_registry=workflow_registry(),
        assess=converged,
        executor=CountingStub(WRITES_EVERY_EXPORT),
    )
    record = records[0]
    tags = [entry["tag"] for entry in record.points_ran]
    assert tags == ["M100RE230AL-020BE+000", "M100RE230AL+000BE+000", "M100RE230AL+020BE+000"], (
        f"the record names {tags}, which is not the three points in sweep order"
    )
    assert record.job_id, "a job record carries a job id"


def test_goal019_record_a_job_run_id_cannot_end_with_a_point_tag(tmp_path):
    """FR-93, the run matrix carries nineteen columns, in the shape a run reads
    it.

    Item 4, and the constraint that decided its shape.

    The point tag is run IDENTITY and it ENDS every ``run_id`` in every
    existing manifest; the rule is enforced at the sweep and carries its
    own incident history. A record covering three points cannot borrow one
    of their tags, so a job's id ends with the `sweep` token instead.

    THE TOKEN IS REUSED RATHER THAN INVENTED: 0.16.0 already names the
    per-polar product tables by the point convention with the swept
    variable written literally as `sweep`, so a reader has met it, and it
    reads correctly because it names a sweep and not a point.
    """
    from pyflightstream.run import JOB_TAG

    workspace, matrix = _steady_sweep_matrix(tmp_path)
    records = run_matrix(
        matrix,
        workspace,
        name="warm",
        default_fs_version="26.120",
        recipes=RECIPES,
        recipe_registry=workflow_registry(),
        assess=converged,
        executor=CountingStub(WRITES_EVERY_EXPORT),
    )
    record = records[0]
    assert record.run_id.endswith(f"/{JOB_TAG}"), (
        f"the job's run id is {record.run_id!r}, which does not end with the sweep token"
    )
    tags = {entry["tag"] for entry in record.points_ran}
    assert not any(record.run_id.endswith(tag) for tag in tags), (
        "the job's run id ends with one of its points' tags, so a manifest cannot "
        "tell the job from that point"
    )
    assert record.job_id == record.run_id, "a job record is its own job"
    assert len(workspace.read_manifest()) == 1, "three points wrote one record"


def test_goal019_warm_cold_start_clears_the_solution_between_points(tmp_path):
    """R13 clears startup and every cold point; explicit warm reuses later solutions."""
    workspace, matrix = _steady_sweep_matrix(tmp_path, cell=" / COLD_START: True")
    run_matrix(
        matrix,
        workspace,
        name="cold",
        default_fs_version="26.120",
        recipes=RECIPES,
        recipe_registry=workflow_registry(),
        assess=converged,
        executor=CountingStub(WRITES_EVERY_EXPORT),
    )
    scripts = sorted((workspace.root / "sims" / "sim_5001" / "scripts").glob("*.txt"))
    assert len(scripts) == 1, "cold is still ONE job; only the clear differs"
    text = scripts[0].read_text(encoding="utf-8")
    cold_segments = text.split("START_SOLVER")
    assert len(cold_segments) == 4
    assert all(segment.count("CLEAR_SOLUTION") == 1 for segment in cold_segments[:3])

    warm_workspace, warm_matrix = _steady_sweep_matrix(
        tmp_path / "warm", cell=" / COLD_START: False"
    )
    run_matrix(
        warm_matrix,
        warm_workspace,
        name="warm",
        default_fs_version="26.120",
        recipes=RECIPES,
        recipe_registry=workflow_registry(),
        assess=converged,
        executor=CountingStub(WRITES_EVERY_EXPORT),
    )
    warm_scripts = sorted((warm_workspace.root / "sims" / "sim_5001" / "scripts").glob("*.txt"))
    warm_text = warm_scripts[0].read_text(encoding="utf-8")
    warm_segments = warm_text.split("START_SOLVER")
    assert len(warm_segments) == 4
    assert all("CLEAR_SOLUTION" not in segment for segment in warm_segments)


def test_an_unreadable_cold_start_blocks_the_plan(tmp_path):
    """Q0-src-run-2: refused where the plan says BLOCKED, not first mid-run."""
    workspace, matrix = _steady_sweep_matrix(tmp_path, cell=" / COLD_START: maybe")
    plan = plan_matrix(
        matrix,
        workspace,
        name="cold",
        default_fs_version="26.120",
        recipes=RECIPES,
        recipe_registry=workflow_registry(),
    )
    assert {point.status for point in plan.points} == {PlanStatus.BLOCKED}
    assert all("COLD_START" in (point.error or "") for point in plan.points)


def test_an_unreadable_cold_start_is_a_recorded_failure_of_its_row_at_run(tmp_path, monkeypatch):
    """Q0-src-run-2: the run loop records the refusal instead of escaping it."""
    import pyflightstream.run as run_mod
    import pyflightstream.run._ids as ids_mod
    from pyflightstream.cases import CampaignConfigError

    workspace, matrix = _steady_sweep_matrix(tmp_path)
    real = ids_mod._is_cold_start

    def refuses_at_run(case):
        # The plan's check passes; the run loop's own check refuses, which is
        # the path an invalid value reaches when the plan did not refuse it. The
        # loop is _execute_prepared_case (_run_scheduled_campaign calls it) since run_campaign keeps
        # superseded records around it (PFS-2081.54).
        if sys._getframe(1).f_code.co_name in ("_run_scheduled_campaign", "_execute_prepared_case"):
            raise CampaignConfigError("COLD_START must be true or false; got 'maybe'")
        return real(case)

    monkeypatch.setattr(ids_mod, "_is_cold_start", refuses_at_run)
    stub = CountingStub(WRITES_EVERY_EXPORT)
    # Raised AFTER the loop, with the failure already in the manifest.
    with pytest.raises(run_mod.CampaignErrors) as raised:
        run_matrix(
            matrix,
            workspace,
            name="cold",
            default_fs_version="26.120",
            recipes=RECIPES,
            recipe_registry=workflow_registry(),
            assess=converged,
            executor=stub,
        )
    records = raised.value.records
    assert [record.status for record in records] == [RunStatus.FAILED_SCRIPT]
    assert "COLD_START" in (records[0].error or "")
    assert [record.status for record in workspace.read_manifest()] == [RunStatus.FAILED_SCRIPT]


def test_every_point_of_a_sweep_states_its_loads_frame_before_its_own_solve(tmp_path):
    """B05: the loads frame precedes EVERY START_SOLVER of a sweep, not only the first.

    The frame and the moments model moved before the solve (RPT-064). A sweep
    is several points in one script, and until 0.27.0 each point stated them
    after its own start; whether a CLEAR_SOLUTION between points resets them
    is not measured, so each point restates them rather than trusting the
    first point's.
    """
    workspace, matrix = _steady_sweep_matrix(tmp_path, cell=" / COLD_START: True")
    run_matrix(
        matrix,
        workspace,
        name="cold",
        default_fs_version="26.120",
        recipes=RECIPES,
        recipe_registry=workflow_registry(),
        assess=converged,
        executor=CountingStub(WRITES_EVERY_EXPORT),
    )
    (script,) = sorted((workspace.root / "sims" / "sim_5001" / "scripts").glob("*.txt"))
    lines = script.read_text(encoding="utf-8").splitlines()
    starts = [i for i, line in enumerate(lines) if line == "START_SOLVER"]
    assert len(starts) == 3, starts
    previous = -1
    for start in starts:
        between = lines[previous + 1 : start]
        assert any(line.startswith("SET_SOLVER_ANALYSIS_LOADS_FRAME") for line in between), (
            f"the START_SOLVER at line {start + 1} is not preceded by its point's loads frame"
        )
        assert "SET_ANALYSIS_MOMENTS_MODEL PRESSURE" in between
        previous = start


# --- run_matrix: the one-call entry -----------------------------------------


def test_run_matrix_executes_and_records_every_point(tmp_path):
    exe = "C:/fs26120/FlightStream.exe"
    workspace = make_library(tmp_path, register_build=("26.120", exe))
    seen = []

    def spying_recipe(case, script):
        seen.append(case)
        matrix_recipe(case, script)

    records = run_matrix(
        REGISTRY_FIXTURE,
        workspace,
        name="matrix",
        default_fs_version="26.120",
        recipes=RECIPES,
        assess=converged,
        executor=StubSolver(WRITES_LOADS),
        recipe_registry={"steady": spying_recipe},
    )
    # ONE RECORD PER ROW since 0.17.0: both rows are steady and a steady
    # MATRIX row is one job, so the ids end with the sweep token rather
    # than with a point tag. The four points are still there and still
    # named, in the order the job ran them.
    assert [record.run_id for record in records] == [
        "matrix/sim_8001/sweep",
        "matrix/sim_8002/sweep",
    ]
    assert [[entry["tag"] for entry in record.points_ran] for record in records] == [
        ["M089RE310AL+000", "M089RE310AL+020"],
        ["M089RE310BE-030", "M089RE310BE+030"],
    ]
    assert all(record.status is RunStatus.CONVERGED for record in records)
    assert len(workspace.read_manifest()) == 2
    # The recipes saw the resolved artifacts applied to their cases.
    assert seen[0].reference.area == 10.0
    assert seen[0].solver.iterations == 800


def test_run_matrix_honors_resume_and_refuses_a_silent_rerun(tmp_path):
    workspace = make_library(tmp_path, register_build=("26.120", "C:/fs/FS.exe"))
    keywords = dict(
        name="matrix",
        default_fs_version="26.120",
        recipes=RECIPES,
        assess=converged,
        recipe_registry={"steady": matrix_recipe},
    )
    run_matrix(REGISTRY_FIXTURE, workspace, executor=StubSolver(WRITES_LOADS), **keywords)
    resumed = run_matrix(
        REGISTRY_FIXTURE, workspace, executor=StubSolver(WRITES_LOADS), resume=True, **keywords
    )
    assert resumed == []
    # TWO RECORDS, NOT FOUR, since 0.17.0: both rows of this fixture are
    # steady and a steady MATRIX row of two points is ONE job. The resume
    # still finds them, which is the half that matters here.
    assert len(workspace.read_manifest()) == 2
    with pytest.raises(WorkspaceError, match="resume=True"):
        run_matrix(REGISTRY_FIXTURE, workspace, executor=StubSolver(WRITES_LOADS), **keywords)


def test_run_matrix_refuses_a_blocked_preflight_before_any_execution(tmp_path):
    workspace = make_library(tmp_path, register_build=("26.120", "C:/fs/FS.exe"))
    with pytest.raises(MatrixError, match="nothing was\\s+executed"):
        run_matrix(
            REGISTRY_FIXTURE,
            workspace,
            name="matrix",
            default_fs_version="26.120",
            recipes={"003": "no.such.module:build"},
            assess=converged,
            executor=StubSolver(WRITES_LOADS),
        )
    assert workspace.read_manifest() == []


def test_matrix_without_active_rows_is_refused(tmp_path):
    workspace = make_library(tmp_path)
    matrix = write_matrix(
        tmp_path / "parked.fs",
        [
            "7001 | TestWing | PARKED | 3.10 | 0.0890 | AL | 0.0 | 003 | 002 | 001 "
            "| 003 | 26.120 |  0 | 0 | FSM_FILE:wing_clean"
        ],
    )
    with pytest.raises(MatrixError, match="no active rows"):
        resolve_matrix(matrix, workspace, name="matrix", fs_version="26.120", recipes=RECIPES)


# --- the matrix path never collected anything ------------------------------
#
# Found by running the author's own research campaign on 2026-08-03, not by
# a review: `to_campaign` never set `outputs`, so every matrix-driven case
# carried the empty default and the collection step had nothing to look for.
# A thirty-minute unsteady run completed, the solver wrote all eight files
# into the run folder, and the point was recorded FAILED_INCOMPLETE_OUTPUT
# with "collected: nothing".
#
# It stayed invisible because the end-to-end test above passed a stub
# assessor that returns CONVERGED without reading a file, the fixture recipe
# exported a literal instead of `case.outputs[0]`, and the stub solver wrote
# a fixed name. All three are fixed above; these pin the behaviour.


def test_a_matrix_row_declaring_no_outputs_is_refused_before_the_solver():
    """A refusal costs nothing; the silent empty list cost half an hour."""
    import re
    import tempfile

    text = REGISTRY_FIXTURE.read_text(encoding="utf-8")
    stripped = re.sub(r"\s*/\s*OUTPUTS:[^|/\n]*", "", text)
    assert stripped != text, "the fixture no longer declares OUTPUTS to strip"
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "no_outputs.fs"
        path.write_text(stripped, encoding="utf-8")
        with pytest.raises(MatrixError, match="declares no outputs"):
            to_campaign(path, name="m", fs_version="26.120", fs_exe="C:/fs.exe", recipes=RECIPES)


def test_a_declared_row_reaches_the_in_memory_case():
    """Matrix-declared outputs reach the ordinary in-memory API."""
    campaign = to_campaign(
        REGISTRY_FIXTURE, name="m", fs_version="26.120", fs_exe="C:/fs.exe", recipes=RECIPES
    )
    assert campaign.sims[0].outputs == ["loads_{point}.txt"]


def test_the_end_to_end_run_actually_collects_the_declared_file(tmp_path):
    """The gap that hid all of this: the run above asserted CONVERGED from a
    stub assessor that never opened a file. This asserts the COLLECTION."""
    workspace = make_library(tmp_path, register_build=("26.120", "C:/fs26120/FlightStream.exe"))
    records = run_matrix(
        REGISTRY_FIXTURE,
        workspace,
        name="collect",
        default_fs_version="26.120",
        recipes=RECIPES,
        assess=converged,
        executor=StubSolver(WRITES_LOADS),
        recipe_registry={"steady": matrix_recipe},
    )
    for record in records:
        assert record.outputs, f"{record.run_id} collected nothing"
        assert record.outputs_sha256, f"{record.run_id} recorded no output hashes"
        collected = workspace.sim_dir(record.sim_id) / record.outputs[0]
        assert collected.is_file(), collected


def test_the_row_decides_the_window_when_the_caller_does_not(tmp_path, monkeypatch):
    """The HIDDEN column existed, the row said 0 (show the window), and
    run_matrix used its own parameter, so the run went headless against
    the matrix's explicit instruction.

    This test USED to pass an explicit executor and then assert the
    signature default, which meant the derivation it is named for never
    executed: the QA pass measured lines 840-843 of matrix.py as
    uncovered and showed that replacing the whole derivation with
    `hidden = True` kept it green. The `Recording` class and the `seen`
    dict it carried were never read, which is worse than absent, because
    the file reads as though the run were observed.

    It now leaves `executor` unset, which is the only path that reaches
    the derivation, and records what LocalExecutor was actually
    constructed with.
    """
    import pyflightstream.run.matrix as matrix_module

    rows = read_matrix(REGISTRY_FIXTURE)
    assert not all(row.hidden for row in rows), (
        "the fixture must carry a row asking for a visible window, or this "
        "test cannot tell the row from the default"
    )

    seen: dict[str, object] = {}

    class Recording(StubSolver):
        def __init__(self, fs_exe, hidden=True, **kwargs):
            seen["hidden"] = hidden
            super().__init__(WRITES_LOADS)

    # `pyflightstream.run.matrix`, not `pyflightstream.run`: since the
    # hoist (OPS-2007.01) the entry point imports LocalExecutor at MODULE
    # level, so the name it resolves is the one bound in its own module
    # and patching the source package would silently miss. Patching the
    # wrong one is not a false pass here, because the real executor then
    # refuses the synthetic path and the test errors loudly.
    monkeypatch.setattr(matrix_module, "LocalExecutor", Recording)
    workspace = make_library(tmp_path, register_build=("26.120", "C:/fs26120/FlightStream.exe"))
    run_matrix(
        REGISTRY_FIXTURE,
        workspace,
        name="window",
        default_fs_version="26.120",
        recipes=RECIPES,
        assess=converged,
        recipe_registry={"steady": matrix_recipe},
    )
    assert seen.get("hidden") is False, (
        f"the matrix has a row asking for a visible window and the executor was "
        f"built with hidden={seen.get('hidden')!r}. The row decides when the "
        "caller does not, which is what the HIDDEN column is for"
    )

    import inspect

    assert inspect.signature(run_matrix).parameters["hidden"].default is None, (
        "hidden must default to None, meaning the row decides"
    )


def _recording_executor(monkeypatch, seen):
    """Patch the executor the matrix builds and record its hidden argument."""
    import pyflightstream.run.matrix as matrix_module

    class Recording(StubSolver):
        def __init__(self, fs_exe, hidden=True, **kwargs):
            seen["hidden"] = hidden
            super().__init__(WRITES_LOADS)

    # `pyflightstream.run.matrix`, not `pyflightstream.run`: since the
    # hoist (OPS-2007.01) the entry point imports LocalExecutor at MODULE
    # level, so the name it resolves is the one bound in its own module.
    monkeypatch.setattr(matrix_module, "LocalExecutor", Recording)


def test_a_matrix_whose_rows_all_ask_for_hidden_runs_hidden(tmp_path, monkeypatch):
    """The other direction of the derivation, which the repair left open.

    Its sibling above asserts ``hidden is False`` for a matrix carrying a
    visible row, and that assertion alone is satisfied by ``hidden =
    False`` written unconditionally: a mutation to exactly that was
    measured green across the whole suite. A derivation needs both of its
    answers pinned or it is not pinned at all.
    """
    text = REGISTRY_FIXTURE.read_text(encoding="utf-8")
    all_hidden = text.replace("|    0   |", "|    1   |")
    assert all_hidden != text, "the fixture no longer carries a row asking for a window"
    matrix = tmp_path / "all_hidden.fs"
    matrix.write_text(all_hidden, encoding="utf-8")
    rows = read_matrix(matrix)
    assert all(row.hidden for row in rows), "this fixture must ask for hidden everywhere"

    seen: dict[str, object] = {}
    _recording_executor(monkeypatch, seen)
    workspace = make_library(tmp_path, register_build=("26.120", "C:/fs26120/FlightStream.exe"))
    run_matrix(
        matrix,
        workspace,
        name="allhidden",
        default_fs_version="26.120",
        recipes=RECIPES,
        assess=converged,
        recipe_registry={"steady": matrix_recipe},
    )
    assert seen.get("hidden") is True, (
        f"every row asks for a hidden window and the executor was built with "
        f"hidden={seen.get('hidden')!r}"
    )


def test_one_visible_row_makes_the_campaign_visible_wherever_it_sits(tmp_path, monkeypatch):
    """The reduction is over every row, not over the first one.

    Third case because two were not enough. The fixture's visible row is
    its FIRST, so ``all(row.hidden for row in rows)`` and
    ``rows[0].hidden`` give the same answer for it and the same answer
    for the all-hidden variant: that mutant survives both of the tests
    above. Swapping the two columns separates them, and this is the only
    assertion that does.
    """
    text = REGISTRY_FIXTURE.read_text(encoding="utf-8")
    swapped = text.replace("|    0   |", "|    @   |").replace("|    1   |", "|    0   |")
    swapped = swapped.replace("|    @   |", "|    1   |")
    assert swapped != text, "the fixture no longer carries one of each HIDDEN value"
    matrix = tmp_path / "visible_second.fs"
    matrix.write_text(swapped, encoding="utf-8")
    rows = read_matrix(matrix)
    assert rows[0].hidden and not all(row.hidden for row in rows), (
        "this fixture exists to make the first row disagree with the reduction"
    )

    seen: dict[str, object] = {}
    _recording_executor(monkeypatch, seen)
    workspace = make_library(tmp_path, register_build=("26.120", "C:/fs26120/FlightStream.exe"))
    run_matrix(
        matrix,
        workspace,
        name="visiblesecond",
        default_fs_version="26.120",
        recipes=RECIPES,
        assess=converged,
        recipe_registry={"steady": matrix_recipe},
    )
    assert seen.get("hidden") is False, (
        "a later row asks for a visible window, so the campaign is visible; the "
        f"executor was built with hidden={seen.get('hidden')!r}"
    )


def test_an_explicit_hidden_argument_overrules_the_column(tmp_path, monkeypatch):
    """The caller-wins half, which had no test at all.

    Both the changelog and the derivation's own comment promise that an
    explicit True or False beats the column. Nothing exercised it: no
    ``run_matrix`` call in the suite passed ``hidden=``, so mutating the
    ``if hidden is None:`` guard to ``if True:`` left the suite green and
    silently took the promise away.
    """
    seen: dict[str, object] = {}
    _recording_executor(monkeypatch, seen)
    workspace = make_library(tmp_path, register_build=("26.120", "C:/fs26120/FlightStream.exe"))
    # The fixture carries a row asking for a visible window, so the
    # column would derive False. The caller says True.
    run_matrix(
        REGISTRY_FIXTURE,
        workspace,
        name="callerwins",
        default_fs_version="26.120",
        recipes=RECIPES,
        assess=converged,
        recipe_registry={"steady": matrix_recipe},
        hidden=True,
    )
    assert seen.get("hidden") is True, (
        "an explicit hidden=True must beat a column that derives False; the "
        f"executor was built with hidden={seen.get('hidden')!r}"
    )


def test_an_explicit_hidden_false_also_overrules_the_column(tmp_path, monkeypatch):
    """The other direction of caller-wins, on a matrix that derives True.

    Its sibling above passes True over a column deriving False, so a
    mutation hardcoding True satisfies it. The promise is symmetric and
    so is the pinning: this passes False over a matrix whose every row
    asks to be hidden.
    """
    text = REGISTRY_FIXTURE.read_text(encoding="utf-8")
    all_hidden = text.replace("|    0   |", "|    1   |")
    assert all_hidden != text, "the fixture no longer carries a row asking for a window"
    matrix = tmp_path / "all_hidden_override.fs"
    matrix.write_text(all_hidden, encoding="utf-8")

    seen: dict[str, object] = {}
    _recording_executor(monkeypatch, seen)
    workspace = make_library(tmp_path, register_build=("26.120", "C:/fs26120/FlightStream.exe"))
    run_matrix(
        matrix,
        workspace,
        name="callerwinsfalse",
        default_fs_version="26.120",
        recipes=RECIPES,
        assess=converged,
        recipe_registry={"steady": matrix_recipe},
        hidden=False,
    )
    assert seen.get("hidden") is False, (
        "an explicit hidden=False must beat a column that derives True; the "
        f"executor was built with hidden={seen.get('hidden')!r}"
    )


def test_the_override_says_which_rows_it_overrules(tmp_path):
    """The explicit fs_exe override is the only way to run MANUAL, so it has
    to win. It used to win SILENTLY over a row naming a real build: measured
    on the author's campaign, a row saying FS_BUILD 26.121 ran on the 26.120
    executable and was recorded as having requested 26.120, with nothing
    said. Overruling an explicit request is a decision the caller is
    entitled to hear."""
    text = REGISTRY_FIXTURE.read_text(encoding="utf-8")
    rows = [line for line in text.splitlines() if line.strip() and not line.startswith("-")]
    assert len(rows) >= 3, "the fixture needs a header and two distinct rows"
    header, keep, second = rows[0], rows[1], rows[2]
    manual = second.replace("| 26.120   |", "| MANUAL   |", 1)
    assert manual != second, "the fixture's second row no longer names build 26.120"
    mixed = tmp_path / "mixed.fs"
    mixed.write_text("\n".join([header, keep, manual]) + "\n", encoding="utf-8")

    workspace = make_library(tmp_path, register_build=("26.120", "C:/fs26120/FlightStream.exe"))
    with pytest.warns(UserWarning, match="overruling the FS_BUILD"):
        resolve_matrix(
            mixed,
            workspace,
            name="m",
            fs_version="26.120",
            recipes=RECIPES,
            fs_exe="C:/elsewhere/FlightStream.exe",
        )


def test_no_warning_when_the_override_overrules_nothing(tmp_path):
    """The control: with every row MANUAL the override overrules no explicit
    request, and a warning there would train the reader to ignore it."""
    import warnings as _warnings

    text = REGISTRY_FIXTURE.read_text(encoding="utf-8")
    all_manual = text.replace("| 26.120   |", "| MANUAL   |")
    path = tmp_path / "all_manual.fs"
    path.write_text(all_manual, encoding="utf-8")

    workspace = make_library(tmp_path, register_build=("26.120", "C:/fs26120/FlightStream.exe"))
    with _warnings.catch_warnings():
        _warnings.simplefilter("error", UserWarning)
        resolve_matrix(
            path,
            workspace,
            name="m",
            fs_version="26.120",
            recipes=RECIPES,
            fs_exe="C:/elsewhere/FlightStream.exe",
        )


# --- the version argument is a DEFAULT, and its name says so ---------------


def test_the_matrix_entry_points_call_the_version_argument_a_default():
    """PFS-2009.08.01: the rename is the load-bearing half.

    A parameter called ``fs_version`` sitting beside a per-row FS_BUILD
    column reads as an OVERRIDE of that column, and nobody reads a
    docstring to check a name they think they understand. The argument
    answers only for rows that name no build, so it is a default.
    """
    import inspect

    for entry in (plan_matrix, run_matrix):
        parameters = inspect.signature(entry).parameters
        assert "default_fs_version" in parameters, (
            f"{entry.__name__}() still calls the argument fs_version alone, which "
            "reads as an override of the FS_BUILD column rather than as the "
            "fallback for rows that name no build"
        )


def test_the_default_version_reaches_the_plan_under_its_new_name(tmp_path):
    """The behaviour half: the new keyword is not just accepted, it is used."""
    workspace = make_library(tmp_path, register_build=("26.120", "C:/fs26120/FlightStream.exe"))
    plan = plan_matrix(
        REGISTRY_FIXTURE,
        workspace,
        name="matrix",
        default_fs_version="26.120",
        recipes=RECIPES,
        recipe_registry={"steady": matrix_recipe},
        write_plan=False,
    )
    assert plan.fs_version == "26.120"
    assert [point.status for point in plan.points] == [PlanStatus.READY] * 4


def test_a_matrix_whose_rows_all_name_a_build_needs_no_default(tmp_path):
    """PFS-2029.01: the default answers for rows that name none, and there are none.

    Until 0.11.0 omitting it was refused didactically; the refusal asked
    every study to repeat on the command line a build its rows already
    state. The silent row is still refused by name, in the test below.
    """
    workspace = make_library(tmp_path, register_build=("26.120", "C:/fs26120/FlightStream.exe"))
    plan = plan_matrix(
        REGISTRY_FIXTURE,
        workspace,
        name="matrix",
        recipes=RECIPES,
        recipe_registry={"steady": matrix_recipe},
        write_plan=False,
    )
    assert plan.fs_version == "26.120", "the campaign version is the rows' own build"


# --- PFS-2009.08.03: refused above the binding, with and without fs_exe -----
#
# `_resolve_build` returns Path(override) BEFORE it ever builds the set of
# FS_BUILD values, so a check placed at that set is skipped exactly when
# the explicit override is passed. The acceptance says "with and without
# fs_exe", which is why this refusal sits above the binding step instead.

PFS20090803_ROWS = (
    "9001 | TestWing | ROW_ONE | 3.10 | 0.0890 | AL | 0.0 | r003 | s002 | e001 "
    "| 003 |          | 0 | 1 | OUTPUTS: loads_{point}.txt",
    "9002 | TestWing | ROW_TWO | 3.10 | 0.0890 | AL | 2.0 | r003 | s002 | e001 "
    "| 003 |   26.120 | 0 | 1 | OUTPUTS: loads_{point}.txt",
    "9003 | TestWing | ROW_OFF | 3.10 | 0.0890 | AL | 4.0 | r003 | s002 | e001 "
    "| 003 |          | 0 | 0 | OUTPUTS: loads_{point}.txt",
)


def _pfs20090803_matrix(tmp_path):
    """One silent active row, one active row naming a build, one row off."""
    path = write_matrix(tmp_path / "pfs20090803_run.fs", list(PFS20090803_ROWS))
    everything = read_matrix(path, active_only=False)
    assert [row.row_number for row in everything] == [1, 2, 3]
    assert [row.fs_build for row in everything] == ["", "26.120", ""], (
        "the fixture must hold exactly one silent ACTIVE row, one active row "
        "naming a build, and one silent row that is switched off"
    )
    assert [row.run for row in everything] == [1, 1, 0]
    return path


def _never_bound(monkeypatch):
    """Make the binding step explode, so reaching it is a visible failure."""
    import pyflightstream.run.matrix as run_matrix_module

    def exploding(*args, **kwargs):
        raise AssertionError(
            "resolve_matrix was reached: the matrix was bound, a Campaign was "
            "built and the executable was resolved before the refusal fired"
        )

    monkeypatch.setattr(run_matrix_module, "resolve_matrix", exploding)


@pytest.mark.parametrize("fs_exe", [None, "C:/fs/FlightStream.exe"])
@pytest.mark.parametrize("entry", ["plan", "run"])
def test_a_silent_row_with_a_blank_default_is_refused_before_anything_binds(
    tmp_path, monkeypatch, entry, fs_exe
):
    path = _pfs20090803_matrix(tmp_path)
    workspace = make_library(tmp_path)
    _never_bound(monkeypatch)
    call = plan_matrix if entry == "plan" else run_matrix
    extra = {} if entry == "plan" else {"assess": converged}

    with pytest.raises(MatrixError) as caught:
        call(
            path,
            workspace,
            name="camp",
            recipes=RECIPES,
            default_fs_version="   ",
            fs_exe=fs_exe,
            **extra,
        )
    message = str(caught.value)
    assert "row 1 (POL 9001)" in message, (
        f"the silent active row must be named by number and POL: {message}"
    )
    assert "9002" not in message, f"the row that names a build is not silent: {message}"
    assert "9003" not in message, (
        f"an inactive row runs nothing, so its empty cell asks nothing: {message}"
    )
    assert DEFAULT_VERSION_OPTION in message
    assert "not registered" not in message
    # Nothing was executed and nothing was planned.
    assert workspace.read_manifest() == []
    assert not (workspace.root / "plan.json").exists()


@pytest.mark.parametrize("entry", ["plan", "run"])
def test_a_blank_default_with_no_silent_row_is_accepted(tmp_path, monkeypatch, entry):
    """No row is silent, so the default answers for nothing and is not required (PFS-2029.01)."""
    path = write_matrix(
        tmp_path / "pfs20090803_named.fs",
        [
            "9001 | TestWing | ROW_ONE | 3.10 | 0.0890 | AL | 0.0 | r003 | s002 | e001 "
            "| 003 |   26.120 | 0 | 1 | OUTPUTS: loads_{point}.txt",
        ],
    )
    assert all(row.fs_build for row in read_matrix(path)), (
        "this arm needs a matrix in which no active row is silent"
    )
    workspace = make_library(tmp_path, register_build=("26.120", "C:/fs/FlightStream.exe"))
    call = plan_matrix if entry == "plan" else run_matrix
    extra = (
        {"write_plan": False}
        if entry == "plan"
        else {"assess": converged, "executor": StubSolver(WRITES_LOADS)}
    )
    result = call(
        path,
        workspace,
        name="camp",
        recipes=RECIPES,
        recipe_registry={"steady": matrix_recipe},
        default_fs_version="",
        **extra,
    )
    version = result.fs_version if entry == "plan" else result[0].fs_version_requested
    assert version == "26.120", "the campaign version is the row's own build"


def test_a_given_default_still_binds_a_matrix_with_a_silent_row(tmp_path):
    """The control, and it must run the real binding rather than a stub."""
    path = _pfs20090803_matrix(tmp_path)
    workspace = make_library(tmp_path)
    plan = plan_matrix(
        path,
        workspace,
        name="camp",
        recipes=RECIPES,
        default_fs_version="26.120",
        fs_exe="C:/fs/FlightStream.exe",
        recipe_registry={"steady": matrix_recipe},
        write_plan=False,
    )
    assert {entry.sim_id for entry in plan.points} == {"9001", "9002"}
    assert not plan.blocked, plan.summary()


# --- PFS-2009.08.02: the record says WHERE its build came from --------------
#
# A record has always named the installation twice, in `fs_exe` and in
# `fs_version_requested`, and could not say whether the point's own row
# chose it or whether it inherited the campaign default. The campaign
# layer learned to record that (`fs_version_source`) from
# `SimCase.fs_build`; the matrix converter never set that field, so every
# matrix-driven point was recorded as having inherited the default even
# when its FS_BUILD cell named the build outright.
#
# The two facts these tests hold apart:
#   * WHICH build ran -> fs_exe, fs_exe_sha256, fs_version_requested
#   * WHO CHOSE it    -> fs_version_source

SILENT_ROW = (
    "9101 | TestWing | SILENT_ROW | 3.10 | 0.0890 | AL | 0.0,2.0 | r003 | s002 | e001 "
    "| 003 |          | 1 | 1 | OUTPUTS: loads_{point}.txt"
)
NAMED_ROW = (
    "9102 | TestWing | NAMED_ROW | 3.10 | 0.0890 | BE | -3.0,3.0 | r003 | s002 | e001 "
    "| 003 |   26.120 | 1 | 1 | OUTPUTS: loads_{point}.txt"
)


def real_executable(tmp_path):
    """A file that really exists, so fs_exe_sha256 is a real digest.

    The other fixtures register a path that is not there, which is fine
    for selection but records ``fs_exe_sha256`` as None, and a
    reproduction test that cannot compare a digest is not testing
    reproduction.
    """
    exe = tmp_path / "fs26120" / "FlightStream.exe"
    exe.parent.mkdir(parents=True, exist_ok=True)
    exe.write_bytes(b"not really a solver, but a real file with a real digest")
    return exe


def run_for_records(path, workspace, **extra):
    """Run one matrix through the stub solver and return its records."""
    return run_matrix(
        path,
        workspace,
        name="prov",
        default_fs_version="26.120",
        recipes=RECIPES,
        assess=converged,
        executor=StubSolver(WRITES_LOADS),
        recipe_registry={"steady": matrix_recipe},
        **extra,
    )


@pytest.mark.filterwarnings("ignore:none of the")
def test_a_row_naming_its_build_is_recorded_as_having_chosen_it(tmp_path):
    """The FS_BUILD cell named the installation, so the row chose it."""
    exe = real_executable(tmp_path)
    workspace = make_library(tmp_path, register_build=("26.120", exe.as_posix()))
    records = run_for_records(REGISTRY_FIXTURE, workspace)

    assert records, "the run recorded nothing to judge"
    for record in records:
        assert record.fs_version_source == FS_VERSION_FROM_ROW, (
            f"{record.run_id} inherited the campaign default in the manifest, but its "
            "row's FS_BUILD cell names 26.120: the record cannot tell a build chosen "
            "FOR THE ROW from one it fell back to"
        )
        assert Path(record.fs_exe) == exe


@pytest.mark.filterwarnings("ignore:none of the")
def test_a_silent_row_falls_back_to_the_default_and_the_record_says_so(tmp_path):
    """The other source, and the fallback the refusal text always promised.

    An empty FS_BUILD cell used to be carried into the build set
    verbatim, so this matrix asked the workspace registry for the build
    id '' and was refused as unregistered, however good the default was.
    """
    exe = real_executable(tmp_path)
    workspace = make_library(tmp_path, register_build=("26.120", exe.as_posix()))
    path = write_matrix(tmp_path / "silent_only.fs", [SILENT_ROW])
    assert [row.fs_build for row in read_matrix(path)] == [""], (
        "this arm needs a matrix whose only active row names no build"
    )

    records = run_for_records(path, workspace)

    assert records, "the run recorded nothing to judge"
    for record in records:
        assert record.fs_version_source == FS_VERSION_FROM_DEFAULT
        assert Path(record.fs_exe) == exe, (
            "the campaign default did not answer for the row that names no build"
        )


@pytest.mark.filterwarnings("ignore:none of the")
def test_one_matrix_records_both_sources_row_by_row(tmp_path):
    """The case the per-row shape exists for: one silent row, one named.

    A single flag per RUN would report one of these two rows wrongly,
    and both run on the same installation, so nothing else in the record
    could tell them apart.
    """
    exe = real_executable(tmp_path)
    workspace = make_library(tmp_path, register_build=("26.120", exe.as_posix()))
    path = write_matrix(tmp_path / "both_sources.fs", [SILENT_ROW, NAMED_ROW])

    records = run_for_records(path, workspace)

    sources = {record.sim_id: record.fs_version_source for record in records}
    assert sources == {"9101": FS_VERSION_FROM_DEFAULT, "9102": FS_VERSION_FROM_ROW}
    assert {Path(record.fs_exe) for record in records} == {exe}, (
        "both rows run on one installation; only the SOURCE differs"
    )
    # And the manifest on disk says it, not just the returned objects.
    stored = {record.sim_id: record.fs_version_source for record in workspace.read_manifest()}
    assert stored == sources


@pytest.mark.filterwarnings("ignore:none of the")
def test_the_explicit_override_is_recorded_as_the_campaign_not_the_row(tmp_path):
    """The override overrules the column, and the record must agree.

    The warning ``_resolve_build`` raises says these rows will be
    recorded against the campaign's declared version and not the build
    they asked for. Recording them as row-chosen would contradict the
    package's own warning.
    """
    exe = real_executable(tmp_path)
    workspace = make_library(tmp_path, register_build=("26.120", "C:/unused/FlightStream.exe"))
    with pytest.warns(UserWarning, match="overruling the FS_BUILD value"):
        records = run_for_records(REGISTRY_FIXTURE, workspace, fs_exe=exe)

    assert records
    for record in records:
        assert record.fs_version_source == FS_VERSION_FROM_DEFAULT
        assert Path(record.fs_exe) == exe


@pytest.mark.filterwarnings("ignore:none of the")
def test_the_record_alone_resolves_to_the_same_build(tmp_path):
    """The reproduction clause: no matrix, no registry, just the record.

    A reader who has only the manifest must reach the same installation
    and the same version the run used. The three fields that carry it
    are ``fs_exe`` (which binary), ``fs_exe_sha256`` (still that
    binary), and ``fs_version_requested`` (which command database the
    script was built against).
    """
    exe = real_executable(tmp_path)
    workspace = make_library(tmp_path, register_build=("26.120", exe.as_posix()))
    path = write_matrix(tmp_path / "reproduce.fs", [SILENT_ROW, NAMED_ROW])
    run_for_records(path, workspace)

    expected = (exe, resolve("26.120").canonical)
    manifest = workspace.read_manifest()
    assert manifest, "nothing was recorded to reproduce"
    for record in manifest:
        reproduced = (Path(record.fs_exe), resolve(record.fs_version_requested).canonical)
        assert reproduced == expected, (
            f"{record.run_id} cannot be reproduced from its own record: it names "
            f"{reproduced} where the run used {expected}"
        )
        assert record.fs_exe_sha256 == file_sha256(exe), (
            "the recorded digest does not identify the binary that ran, so a reader "
            "cannot tell whether the same installation is still there"
        )


def test_resolve_matrix_reports_which_rows_named_their_own_build(tmp_path):
    """The one fact only the binding step knows, and where it is stated.

    By the time a record is written both sources have become the same
    executable, so the provenance has to be captured here or not at all.
    """
    exe = real_executable(tmp_path)
    workspace = make_library(tmp_path, register_build=("26.120", exe.as_posix()))
    path = write_matrix(tmp_path / "row_builds.fs", [SILENT_ROW, NAMED_ROW])

    resolved = resolve_matrix(path, workspace, name="prov", fs_version="26.120", recipes=RECIPES)

    assert resolved.row_builds == (None, "26.120")
    assert len(resolved.row_builds) == len(resolved.campaign.sims), (
        "row_builds is read positionally against campaign.sims; a length mismatch "
        "would attribute one row's build to another row"
    )
    assert resolved.fs_exe == exe


def test_an_override_leaves_no_row_claiming_it_chose_the_build(tmp_path):
    """Every entry None under the override, and that is a statement."""
    workspace = make_library(tmp_path, register_build=("26.120", "C:/unused/FlightStream.exe"))
    path = write_matrix(tmp_path / "override_rows.fs", [SILENT_ROW, NAMED_ROW])

    with pytest.warns(UserWarning, match="overruling the FS_BUILD value"):
        resolved = resolve_matrix(
            path,
            workspace,
            name="prov",
            fs_version="26.120",
            recipes=RECIPES,
            fs_exe="C:/elsewhere/FlightStream.exe",
        )

    assert resolved.row_builds == (None, None)


def test_the_override_warning_never_lists_a_row_that_named_nothing(tmp_path):
    """A silent row is not overruled: it asked for nothing.

    It used to be listed anyway, as an empty id in the middle of the
    sentence, between the words value(s) and the comma.
    """
    workspace = make_library(tmp_path, register_build=("26.120", "C:/unused/FlightStream.exe"))
    path = write_matrix(tmp_path / "override_warning.fs", [SILENT_ROW, NAMED_ROW])

    with pytest.warns(UserWarning, match="overruling the FS_BUILD value") as caught:
        resolve_matrix(
            path,
            workspace,
            name="prov",
            fs_version="26.120",
            recipes=RECIPES,
            fs_exe="C:/elsewhere/FlightStream.exe",
        )

    message = str(caught[0].message)
    assert "value(s) 26.120 that" in message, (
        f"the overruled list is not exactly the rows that named a build: {message}"
    )


def test_a_silent_row_and_a_named_row_reach_two_installations(tmp_path):
    """A silent row and a named row that disagree are two installations.

    They were REFUSED for it until PFS-2009.05, which is the refusal this
    item removes: the campaign's own installation answers for the silent
    row and the named row runs on the one its cell names, so the campaign
    default and a second build coexist in one file.
    """
    workspace = make_library(tmp_path)
    register(workspace, "26.101", "C:/fs26101/FlightStream.exe")
    register(workspace, "26.120", "C:/fs26120/FlightStream.exe")
    # The NAMED row FIRST, deliberately. With the silent row first, the
    # campaign's own build and the first row's build are the same string,
    # and every wrong rule for choosing between them gives the right
    # answer.
    path = write_matrix(tmp_path / "two_installations.fs", [NAMED_ROW, SILENT_ROW])

    resolved = resolve_matrix(path, workspace, name="prov", fs_version="26.101", recipes=RECIPES)

    assert resolved.row_builds == ("26.120", None)
    # The campaign's own executable is the DEFAULT's here, because a row
    # names no build and that is the row it answers for.
    assert resolved.fs_exe == Path("C:/fs26101/FlightStream.exe")
    assert set(resolved.builds) == {"26.120"}, (
        "only a build a ROW names belongs in the mapping; the campaign default "
        "answers through campaign.fs_exe"
    )
    assert resolved.builds["26.120"].fs_exe == Path("C:/fs26120/FlightStream.exe")


def test_an_unregistered_default_is_refused_as_the_default_and_not_as_a_cell(tmp_path):
    """The remedies differ, so the message must say which id this is.

    Editing an FS_BUILD cell does nothing for a build id that arrived
    from the campaign default, and the cell in question is empty.
    """
    workspace = make_library(tmp_path)  # registry template only, no entries
    path = write_matrix(tmp_path / "unregistered_default.fs", [SILENT_ROW])

    with pytest.raises(InputArtifactError) as caught:
        resolve_matrix(path, workspace, name="prov", fs_version="26.120", recipes=RECIPES)

    message = str(caught.value)
    assert "campaign default version '26.120'" in message, message
    assert "row 1 (POL 9101)" in message, message
    assert "executables.toml" in message


def test_binding_a_matrix_directly_refuses_a_blank_default_before_the_registry(tmp_path):
    """PFS-2009.08.03 for the caller who binds without planning or running.

    ``plan_matrix`` and ``run_matrix`` refuse above this function, and a
    caller who calls ``resolve_matrix`` itself reaches neither of them.
    Without the same refusal here the silent row falls back to a blank
    default, and the first thing that notices is the executable registry,
    which reports a missing build id rather than a missing option.
    """
    workspace = make_library(tmp_path, register_build=("26.120", "C:/unused/FlightStream.exe"))
    path = write_matrix(tmp_path / "blank_default.fs", [SILENT_ROW])

    with pytest.raises(MatrixError) as caught:
        resolve_matrix(path, workspace, name="prov", fs_version="   ", recipes=RECIPES)

    message = str(caught.value)
    assert "row 1 (POL 9101)" in message, message
    assert DEFAULT_VERSION_OPTION in message
    assert "executables.toml" not in message, (
        f"the executable registry answered a question about a missing option: {message}"
    )


def count_identity_probes(monkeypatch):
    """Count the identity pre-flights a run spends, without running any.

    Each one launches the solver, so this is a licensed-seat cost and not
    a stylistic one; the campaign loop asks once per installation that
    still has work, keyed by the case's ``fs_build``.
    """
    import pyflightstream.run._identity as identity_module

    calls = []

    def counting(executor, version, workdir, **_accept):
        calls.append(version)

    monkeypatch.setattr(identity_module, "check_solver_identity", counting)
    return calls


@pytest.mark.filterwarnings("ignore:none of the")
def test_a_matrix_on_one_installation_is_asked_which_build_it_is_once(tmp_path, monkeypatch):
    """Carrying the provenance must not multiply the pre-flight.

    Every active row names the same build, so there is one installation
    and one question to ask it. A row-keyed build mapping that also left
    the campaign answering for someone would ask twice, and each ask is
    a solver launch.
    """
    calls = count_identity_probes(monkeypatch)
    exe = real_executable(tmp_path)
    workspace = make_library(tmp_path, register_build=("26.120", exe.as_posix()))

    run_for_records(REGISTRY_FIXTURE, workspace)

    assert len(calls) == 1, f"one installation was asked {len(calls)} times: {calls}"


@pytest.mark.filterwarnings("ignore:none of the")
def test_a_mixed_matrix_asks_its_one_installation_once_per_source(tmp_path, monkeypatch):
    """The measured cost of per-row provenance, stated rather than hidden.

    A matrix mixing a silent row with a row naming the same build reaches
    ONE executable under TWO keys, because the campaign loop groups by
    ``fs_build`` and the silent rows sit under the campaign's own key. It
    therefore launches the solver twice to ask one installation the same
    question.

    It is not a regression: before this item a mixed matrix did not run
    at all, being refused for naming two FS_BUILD values, one of which
    was the empty string. The structural fix is to group by the resolved
    EXECUTABLE rather than by the key, which lives in
    ``pyflightstream.run._identity._check_scheduled_builds``. If this number drops
    to 1, that fix landed: lower it here rather than deleting the test.
    """
    calls = count_identity_probes(monkeypatch)
    exe = real_executable(tmp_path)
    workspace = make_library(tmp_path, register_build=("26.120", exe.as_posix()))
    path = write_matrix(tmp_path / "probe_cost.fs", [SILENT_ROW, NAMED_ROW])

    run_for_records(path, workspace)

    assert len(calls) == 2, (
        f"the mixed matrix spent {len(calls)} identity probe(s) on one installation; "
        "2 is the measured cost of keying the pre-flight by fs_build"
    )
    assert set(calls) == {resolve("26.120")}, (
        "both probes must ask about the campaign default version: a build id is a "
        "registry key and never a declaration of which command database a build has"
    )


# --- PFS-2009.05: the run matrix lives in the workspace layer ---------------
#
# The item removed the refusal that a matrix's active rows must agree on a
# single FS_BUILD value. What replaces it is not a relaxation: each row
# runs on the installation its own cell names, and the record says which
# one it was, so nothing is recorded against an executable it never used.
#
# The version a row's script is emitted under is a DECLARATION, never an
# inference from a build id or an executable path, and the place the
# caller makes it is the executable registry: the file where they already
# say what a build id means on this machine.

SECOND_BUILD_ROW = (
    "9103 | TestWing | SECOND_BUILD | 3.10 | 0.0890 | AL | 0.0 | r003 | s002 | e001 "
    "| 003 |   26.123 | 1 | 1 | OUTPUTS: loads_{point}.txt"
)


def two_real_executables(tmp_path):
    """Two files that really exist, with DIFFERENT bytes.

    Different bytes deliberately: the acceptance names ``fs_exe_sha256``
    beside ``fs_exe``, and two installations with identical content would
    hash the same, so a record naming the wrong one would still pass a
    digest comparison.
    """
    first = tmp_path / "fs26120" / "FlightStream.exe"
    second = tmp_path / "fs26123" / "FlightStream.exe"
    for path, body in ((first, b"build 26.120"), (second, b"a different build, 26.123")):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)
    assert file_sha256(first) != file_sha256(second)
    return first, second


@pytest.mark.filterwarnings("ignore:none of the")
def test_each_row_is_recorded_against_the_installation_it_asked_for(tmp_path):
    """The acceptance, end to end: two builds, one run, two records.

    Every clause of it is here. Each record names in ``fs_exe`` and
    ``fs_exe_sha256`` the executable its OWN row asked for rather than
    the campaign's, and ``fs_version_requested`` is the version that
    build's registry entry declares.
    """
    first, second = two_real_executables(tmp_path)
    workspace = make_library(tmp_path)
    register(workspace, "26.120", first.as_posix())
    register(workspace, "26.123", second.as_posix(), version="26.123")
    path = write_matrix(tmp_path / "per_row_build.fs", [NAMED_ROW, SECOND_BUILD_ROW])

    records = run_for_records(path, workspace)

    by_sim = {record.sim_id: record for record in records}
    assert set(by_sim) == {"9102", "9103"}, f"both rows must run: {sorted(by_sim)}"
    assert Path(by_sim["9102"].fs_exe) == first
    assert Path(by_sim["9103"].fs_exe) == second, (
        "the row naming 26.123 was recorded against the campaign's executable, which "
        "is the falsehood the single-build refusal used to prevent by refusing"
    )
    assert by_sim["9102"].fs_exe_sha256 == file_sha256(first)
    assert by_sim["9103"].fs_exe_sha256 == file_sha256(second)
    assert by_sim["9102"].fs_version_requested == "26.120"
    assert by_sim["9103"].fs_version_requested == "26.123", (
        "the second build declares version 26.123 in the registry and its row's "
        "script was emitted under the campaign default instead"
    )
    assert by_sim["9102"].fs_version_source == FS_VERSION_FROM_ROW
    assert by_sim["9103"].fs_version_source == FS_VERSION_FROM_ROW
    # And the manifest on disk says it, not only the returned objects.
    stored = {record.sim_id: Path(record.fs_exe) for record in workspace.read_manifest()}
    assert stored == {"9102": first, "9103": second}


@pytest.mark.filterwarnings("ignore:none of the")
def test_the_script_of_a_row_is_emitted_under_its_own_builds_version(tmp_path):
    """The version reaches the SCRIPT, not only the record field.

    A record naming a version whose command database the script was
    never built against would be evidence of nothing, so this asserts
    the version the emitter saw rather than the string in the manifest.
    """
    first, second = two_real_executables(tmp_path)
    workspace = make_library(tmp_path)
    register(workspace, "26.120", first.as_posix())
    register(workspace, "26.123", second.as_posix(), version="26.123")
    path = write_matrix(tmp_path / "script_version.fs", [NAMED_ROW, SECOND_BUILD_ROW])

    seen = {}

    def version_spying_recipe(case, script):
        seen[case.sim_id] = str(script.version)
        matrix_recipe(case, script)

    run_matrix(
        path,
        workspace,
        name="prov",
        default_fs_version="26.120",
        recipes=RECIPES,
        assess=converged,
        executor=StubSolver(WRITES_LOADS),
        recipe_registry={"steady": version_spying_recipe},
    )

    assert seen == {"9102": "26.120", "9103": "26.123"}


@pytest.mark.filterwarnings("ignore:none of the")
def test_a_build_that_declares_no_version_falls_back_to_the_campaign_default(tmp_path):
    """The bare path string keeps meaning exactly what it meant.

    Both builds are registered as bare strings here, so neither declares
    a version, and both rows are emitted under the campaign default even
    though they run on two different installations. That is the half of
    the design which keeps every registry written before this item
    working unaltered.
    """
    first, second = two_real_executables(tmp_path)
    workspace = make_library(tmp_path)
    register(workspace, "26.120", first.as_posix())
    register(workspace, "26.123", second.as_posix())
    path = write_matrix(tmp_path / "no_declared_version.fs", [NAMED_ROW, SECOND_BUILD_ROW])

    records = run_for_records(path, workspace)

    by_sim = {record.sim_id: record for record in records}
    assert {record.fs_version_requested for record in records} == {"26.120"}, (
        "a build declaring no version must fall back to the campaign default, and "
        "its build id must NOT be read as a version"
    )
    # The installation still differs: only the version fell back.
    assert Path(by_sim["9103"].fs_exe) == second


@pytest.mark.filterwarnings("ignore:none of the")
def test_a_single_build_matrix_records_exactly_what_it_recorded_before(tmp_path):
    """The last acceptance clause, as a regression rather than a claim.

    One build, registered in the shape every registry before this item
    used. The four fields a record carries about its installation must
    be what they were: the registered executable, its digest, the
    campaign default version, and the row as the source.
    """
    exe = real_executable(tmp_path)
    workspace = make_library(tmp_path, register_build=("26.120", exe.as_posix()))

    records = run_for_records(REGISTRY_FIXTURE, workspace)

    assert records, "the run recorded nothing to judge"
    for record in records:
        assert Path(record.fs_exe) == exe
        assert record.fs_exe_sha256 == file_sha256(exe)
        assert record.fs_version_requested == "26.120"
        assert record.fs_version_source == FS_VERSION_FROM_ROW


def test_one_executor_is_built_per_installation(tmp_path, monkeypatch):
    """An executor is bound to an executable, so two builds need two.

    And no more than two: the campaign's own executor answers for its
    own executable, so a build resolving to it must not construct a
    second one. Each construction is an object bound to a process this
    run will launch, and a duplicate would be a second identity
    pre-flight of one installation.
    """
    import pyflightstream.run.matrix as matrix_module

    first, second = two_real_executables(tmp_path)
    built = []

    class Recording(StubSolver):
        def __init__(self, fs_exe, hidden=True, **kwargs):
            built.append(Path(fs_exe))
            super().__init__(WRITES_LOADS)

    monkeypatch.setattr(matrix_module, "LocalExecutor", Recording)
    workspace = make_library(tmp_path)
    register(workspace, "26.120", first.as_posix())
    register(workspace, "26.123", second.as_posix(), version="26.123")
    path = write_matrix(tmp_path / "executors.fs", [NAMED_ROW, SECOND_BUILD_ROW])

    with pytest.warns(UserWarning, match="the steady run type opens no geometry"):
        run_matrix(
            path,
            workspace,
            name="prov",
            default_fs_version="26.120",
            recipes=RECIPES,
            assess=converged,
            recipe_registry={"steady": matrix_recipe},
        )

    assert built == [first, second], (
        f"one executor per distinct executable, in first-appearance order: {built}"
    )


@pytest.mark.filterwarnings("ignore:none of the")
def test_an_executor_the_caller_supplied_answers_for_every_build(tmp_path, monkeypatch):
    """A caller who hands in an executor has bound the whole run to it.

    Building a LocalExecutor beside it for the second build would send
    some rows to a process the caller never asked for, which is a worse
    failure than the two-build refusal this item removed.
    """
    import pyflightstream.run.matrix as matrix_module

    def refuse(*args, **kwargs):
        raise AssertionError("a LocalExecutor was built although the caller supplied one")

    monkeypatch.setattr(matrix_module, "LocalExecutor", refuse)
    first, second = two_real_executables(tmp_path)
    workspace = make_library(tmp_path)
    register(workspace, "26.120", first.as_posix())
    register(workspace, "26.123", second.as_posix(), version="26.123")
    path = write_matrix(tmp_path / "supplied_executor.fs", [NAMED_ROW, SECOND_BUILD_ROW])

    records = run_for_records(path, workspace)

    assert {record.sim_id for record in records} == {"9102", "9103"}
    assert {Path(record.fs_exe) for record in records} == {first, second}


def test_a_bound_matrix_carrying_half_the_pair_is_refused(tmp_path):
    """row_builds and builds are filled together, or the run cannot start.

    Only a hand-built ResolvedMatrix can carry one without the other,
    and the alternative to refusing is falling back to the campaign's
    executable, which records a point against an installation it never
    ran on.
    """
    import dataclasses

    from pyflightstream.run.matrix import _bind_row_builds

    workspace = make_library(tmp_path, register_build=("26.120", "C:/fs26120/FlightStream.exe"))
    path = write_matrix(tmp_path / "half_pair.fs", [NAMED_ROW])
    resolved = resolve_matrix(path, workspace, name="prov", fs_version="26.120", recipes=RECIPES)
    assert resolved.builds, "the fixture must carry the entry this test then removes"

    stripped = dataclasses.replace(resolved, builds={})
    with pytest.raises(MatrixError, match="row_builds and carries no entry"):
        _bind_row_builds(stripped, "26.120", StubSolver(WRITES_LOADS), lambda exe: None)


def test_the_reader_holds_no_import_inside_a_function_body():
    """The item's first clause, over the module the hoist emptied.

    ``cases/matrix.py`` deferred five imports to call time, each of them
    reaching a layer above it, which recorded the dependency while
    hiding it from every module-level reader. The layer guard in
    ``tests/tier1_offline/test_conventions.py`` owns the rule for the whole package;
    this asserts the item's own subject, so a re-deferral in that one
    file fails beside the tests of what the hoist was for.
    """
    import ast

    import pyflightstream.cases.matrix as reader

    tree = ast.parse(Path(reader.__file__).read_text(encoding="utf-8"))
    functions = [
        node for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    ]
    offenders = [
        f"{outer.name}() at line {node.lineno}"
        for outer in functions
        for node in ast.walk(outer)
        if isinstance(node, (ast.Import, ast.ImportFrom))
    ]
    assert not offenders, "cases/matrix.py imports inside a function body: " + ", ".join(offenders)
    # Non-vacuity: a walk that found no function would report green.
    assert len(functions) >= 10, (
        f"the walk found {len(functions)} function(s) in {reader.__file__}; the module "
        "has many more, so a smaller number means the walk is broken"
    )


MANUAL_ROW = (
    "9104 | TestWing | MANUAL_ROW | 3.10 | 0.0890 | AL | 0.0 | r003 | s002 | e001 "
    "| 003 |   MANUAL | 1 | 1 | OUTPUTS: loads_{point}.txt"
)


def test_a_default_that_no_row_falls_back_to_need_not_be_registered(tmp_path):
    """A registry entry nothing runs on is not a precondition of a run.

    Every active row names its own build here, so the campaign default
    answers for nobody. Resolving it anyway would make an unrelated
    registry entry, and on the default executor an unrelated FILE ON
    DISK, a precondition of a run that never touches either.
    """
    workspace = make_library(tmp_path)
    register(workspace, "26.120", "C:/fs26120/FlightStream.exe")
    register(workspace, "26.123", "C:/fs26123/FlightStream.exe", version="26.123")
    path = write_matrix(tmp_path / "unused_default.fs", [NAMED_ROW, SECOND_BUILD_ROW])

    resolved = resolve_matrix(path, workspace, name="prov", fs_version="26.101", recipes=RECIPES)

    assert resolved.fs_exe == Path("C:/fs26120/FlightStream.exe"), (
        "26.101 is registered as a VERSION and not as a build of this workspace, and "
        "no row falls back to it; the campaign's own executable is the first row's"
    )
    assert set(resolved.builds) == {"26.120", "26.123"}


def test_an_unregistered_build_a_cell_names_is_not_reported_as_the_default(tmp_path):
    """The two remedies stay apart when both kinds of id are in one file.

    A silent row makes the campaign default a live build id, so the
    condition "some row named none" is true while the id that failed to
    resolve came from a CELL. Reading the first as evidence of the
    second sends the reader to edit a default that is fine.
    """
    workspace = make_library(tmp_path)
    register(workspace, "26.120", "C:/fs26120/FlightStream.exe")
    unregistered = NAMED_ROW.replace("26.120", "26.121")
    path = write_matrix(tmp_path / "cell_not_default.fs", [SILENT_ROW, unregistered])

    with pytest.raises(InputArtifactError) as caught:
        resolve_matrix(path, workspace, name="prov", fs_version="26.120", recipes=RECIPES)

    message = str(caught.value)
    assert "FS_BUILD column" in message and "'26.121'" in message, message
    assert "campaign default" not in message, (
        f"a build id a CELL names was reported as the campaign default: {message}"
    )


def test_the_refusal_names_the_build_the_file_names_first(tmp_path):
    """MUTANT: `dict.fromkeys(effective)` reduced to `sorted(set(effective))`.

    The comment at that site states the intent outright: the registry is
    read in the order the FILE names the builds, so a refusal names the
    first one a reader would look at rather than the alphabetically
    smallest. A QA pass on 2026-08-20 measured that nothing observed it:
    the mutant survived all 433 cases of this module, because every other
    multi-build case happens to name its builds in alphabetical order.

    So this case names them in REVERSE alphabetical order and asserts
    which one the message reaches for. Both are unregistered, so either
    could legitimately be refused; what is pinned is WHICH, and that is
    the whole content of the design choice.
    """
    workspace = make_library(tmp_path)
    register(workspace, "26.120", "C:/fs26120/FlightStream.exe")
    first = NAMED_ROW.replace("26.120", "26.123")
    # ITS OWN POL. The two rows shared 9102 by accident, and since 0.18.1 a
    # POL stated twice in one matrix is refused before any build is looked up
    # (PFS-2031.21), which would replace the refusal this case pins.
    second = NAMED_ROW.replace("26.120", "26.121").replace("9102 |", "9103 |", 1)
    path = write_matrix(tmp_path / "reverse_order.fs", [first, second])

    with pytest.raises(InputArtifactError) as caught:
        resolve_matrix(path, workspace, name="prov", fs_version="26.120", recipes=RECIPES)

    message = str(caught.value)
    assert "'26.123'" in message, (
        "the refusal did not name the build the FILE names first; under "
        "alphabetical ordering it would name 26.121, which is the row a reader "
        f"looks at second. Message: {message}"
    )


def test_a_manual_row_beside_a_registered_one_still_needs_the_override(tmp_path):
    """MANUAL is refused wherever it sits, not only in the first row.

    The refusal used to be asked of the ONE build a single-build matrix
    collapsed to. With several builds it has to be asked of each, or a
    MANUAL cell in the second row reaches the registry and is refused as
    an unregistered build id, which names the wrong remedy.
    """
    workspace = make_library(tmp_path)
    register(workspace, "26.120", "C:/fs26120/FlightStream.exe")
    path = write_matrix(tmp_path / "manual_second.fs", [NAMED_ROW, MANUAL_ROW])

    with pytest.raises(MatrixError, match="MANUAL.*fs_exe"):
        resolve_matrix(path, workspace, name="prov", fs_version="26.120", recipes=RECIPES)


# --- PFS-2025.02.01: a row names its geometry through the input library ------


#: One active row, with its VAR_NAMES_VALUES cell left open to the case.
#: The codes are the lettered ids `make_library` stages (PFS-2009.01).
GEOMETRY_ROW = (
    "7001 | TestWing | GEOMETRY_ROW | 3.10 | 0.0890 | AL | 0.0 | r003 | s002 | e001 "
    "| 003 | 26.120 |  0 | 1 | OUTPUTS: loads_{{point}}.txt{tail}"
)


def geometry_matrix(tmp_path, tail, stem="geometry.fs"):
    """Write a one-row matrix whose variables cell carries `tail`."""
    return write_matrix(tmp_path / stem, [GEOMETRY_ROW.format(tail=tail)])


def resolve_geometry_row(tmp_path, workspace, tail, stem="geometry.fs"):
    """Resolve a one-row matrix and return its single case."""
    matrix = geometry_matrix(tmp_path, tail, stem)
    resolved = resolve_matrix(
        matrix, workspace, name="matrix", fs_version="26.120", recipes=RECIPES
    )
    return resolved.campaign.sims[0]


def test_a_row_naming_a_geometry_resolves_it_against_the_input_library(tmp_path):
    """THE DEFECT, at the layer that had no way to say it.

    ``resolve_matrix`` never assigned ``SimCase.geometry`` and the word
    "geometr" did not occur in this module, so a run matrix could not
    name a geometry AT ALL. The run layer had always done its half:
    ``_prepare_case`` stages the file, hashes it into the record, and
    rewrites the field to the staged copy before a builder is called.
    The value was prepared and read by nobody.
    """
    workspace = make_library(tmp_path, register_build=("26.120", "C:/fs/FS.exe"))
    staged = stage_geometry(workspace, "wing_clean.fsm")
    case = resolve_geometry_row(tmp_path, workspace, " / GEOMETRY: wing_clean.fsm")
    assert case.geometry is not None, "the row named a geometry and the case carries none"
    assert Path(case.geometry) == staged


def test_the_stem_the_row_wrote_survives_in_the_case_variables(tmp_path):
    """The conversion stays lossless (FR-11): the cell is still readable.

    The resolved PATH lands on the field and the ID stays in the
    variables, so a record can still say which library artifact the row
    asked for and not only which file it got.
    """
    workspace = make_library(tmp_path, register_build=("26.120", "C:/fs/FS.exe"))
    stage_geometry(workspace, "wing_clean.fsm")
    case = resolve_geometry_row(tmp_path, workspace, " / GEOMETRY: wing_clean.fsm")
    assert case.variables[GEOMETRY_VARIABLE] == "wing_clean.fsm"


def test_a_row_naming_no_geometry_leaves_the_field_absent(tmp_path):
    """The property that makes this shippable as a patch.

    Measured on the SHIPPED fixtures rather than on an inline row: every
    matrix written before this release resolves exactly as it did, which
    means every case of them carries no geometry and every builder emits
    the bytes it always emitted.
    """
    workspace = make_library(tmp_path, register_build=("26.120", "C:/fs/FS.exe"))
    with pytest.warns(UserWarning, match="wake_layers"):
        resolved = resolve_matrix(
            FIXTURE,
            workspace,
            name="matrix",
            fs_version="26.120",
            recipes=RECIPES,
            fs_exe="C:/fs/FlightStream.exe",
        )
    assert resolved.campaign.sims, "the fixture resolved to no cases, so this proves nothing"
    assert all(case.geometry is None for case in resolved.campaign.sims)
    assert not any(GEOMETRY_VARIABLE in case.variables for case in resolved.campaign.sims), (
        "the shipped fixture already names a geometry, so the case above is not measuring "
        "a matrix written before this release"
    )


def test_a_geometry_cell_that_strips_to_empty_names_nothing(tmp_path):
    """Blank and absent are the same silence, as they are for FS_BUILD.

    A row whose cell is empty NAMES NO GEOMETRY, so it resolves exactly
    as a row that never wrote the key. Refusing it instead would change
    how a pre-existing matrix resolves, which is the one thing a patch
    release may not do.

    THE PROPERTY IS COMPOSED OF TWO HALVES and both are asserted, in the
    order the value travels. The reader strips every VAR_NAMES_VALUES
    value as it parses the cell, and the binder treats the empty string
    as no geometry; a strip in the binder as well would be a second
    guard that no input can reach, which is exactly what a mutation
    found there (it deleted the strip and the whole suite stayed green).
    """
    workspace = make_library(tmp_path, register_build=("26.120", "C:/fs/FS.exe"))
    stage_geometry(workspace, "wing_clean.fsm")
    matrix = geometry_matrix(tmp_path, " / GEOMETRY:   ")
    row = read_matrix(matrix)[0]
    assert row.variables[GEOMETRY_VARIABLE] == "", (
        "the reader no longer strips a variable value, so the binder is now the only "
        "thing between a whitespace cell and the input library and it does not strip"
    )
    assert resolve_geometry_row(tmp_path, workspace, " / GEOMETRY:   ").geometry is None


def test_a_geometry_the_library_cannot_resolve_is_refused_naming_the_row(tmp_path):
    """The row, its POL, the stem written, and what would have resolved.

    The sibling REF, SET and ENTRY refusals all name the row's POL, and
    this one has to as well: a campaign has as many rows as it has
    points, and "no geometry artifact with id 'wing_v3'" sends the
    author to grep their own matrix.
    """
    workspace = make_library(tmp_path, register_build=("26.120", "C:/fs/FS.exe"))
    stage_geometry(workspace, "wing_clean.fsm")
    stage_geometry(workspace, "wing_flapped.fsm")
    with pytest.raises(InputArtifactError) as caught:
        resolve_geometry_row(tmp_path, workspace, " / GEOMETRY: wing_v3.fsm")
    message = str(caught.value)
    assert "POL 7001" in message, "the refusal does not name the row"
    assert GEOMETRY_VARIABLE in message, "the refusal does not name the variable"
    assert "'wing_v3.fsm'" in message, "the refusal does not name the file that was written"
    assert "wing_clean" in message and "wing_flapped" in message, (
        "the refusal does not list the geometries that WOULD have resolved"
    )


def test_the_geometry_refusal_carries_its_structured_attributes(tmp_path):
    """A caller offering the user a choice does not parse the sentence.

    ``InputArtifactError`` carries ``kind``, ``artifact_id`` and
    ``available`` for exactly that, and re-raising with the row is where
    those get dropped.

    AND ``available`` IS ASSERTED AS THE WHOLE TUPLE, not by membership,
    which is the half that earned its keep on 2026-09-13. `init` began
    writing an instruction page into the geometry library that day
    (PFS-2032.07) and the resolver offered it as a mesh a GEOMETRY cell
    could name: the list a user reads after mistyping a mesh name would
    have suggested the readme as the file they meant. A membership
    assertion would have stayed green through that; this one did not.
    """
    workspace = make_library(tmp_path, register_build=("26.120", "C:/fs/FS.exe"))
    stage_geometry(workspace, "wing_clean.fsm")
    with pytest.raises(InputArtifactError) as caught:
        resolve_geometry_row(tmp_path, workspace, " / GEOMETRY: wing_v3.fsm")
    assert caught.value.kind == "geometry"
    assert caught.value.artifact_id == "wing_v3.fsm"
    assert caught.value.available == ("wing_clean.fsm",)


def test_the_geometry_refusal_is_the_catalogued_exception_and_not_a_bare_raise(tmp_path):
    """No standard-library error out of a public name (FR-39).

    ``InputArtifactError`` is what a user catches for every other
    library miss, so a geometry miss must be catchable the same way. The
    ``RuntimeError`` half is asserted because that is the base a caller
    who has not imported the package name still catches.
    """
    workspace = make_library(tmp_path, register_build=("26.120", "C:/fs/FS.exe"))
    with pytest.raises(InputArtifactError) as caught:
        resolve_geometry_row(tmp_path, workspace, " / GEOMETRY: wing_v3.fsm")
    assert isinstance(caught.value, RuntimeError)
    assert not isinstance(caught.value, (KeyError, FileNotFoundError, ValueError))


def test_an_id_that_could_not_be_a_file_name_is_refused_by_the_library(tmp_path):
    """A PATH in the cell is refused, and it is refused ONCE.

    Resolution is not reimplemented here: ``resolve_geometry`` already
    holds the id rule, the not-found listing and the ambiguity check, so
    a second resolver in this module would be a second answer to "which
    file is this id". The path form is what proves the library's own
    ``_check_id`` is the thing being reached.
    """
    workspace = make_library(tmp_path, register_build=("26.120", "C:/fs/FS.exe"))
    with pytest.raises(InputArtifactError) as caught:
        resolve_geometry_row(tmp_path, workspace, " / GEOMETRY: inputs\\geometries\\wing.fsm")
    message = str(caught.value)
    assert "POL 7001" in message, "the row is lost when the library refuses the id's shape"
    assert "is a path" in message, "the library's own rule is not what refused this"


def test_a_bare_stem_two_staged_files_share_is_refused_naming_both(tmp_path):
    """The library owns this refusal too, and the row has to survive it.

    Written in the current layout by hand, because the upgrade the other
    rows go through completes a bare stem with .fsm (PFS-2029.09.02) and
    would turn this case into a hit.
    """
    workspace = make_library(tmp_path, register_build=("26.120", "C:/fs/FS.exe"))
    stage_geometry(workspace, "wing_clean.fsm")
    stage_geometry(workspace, "wing_clean.stl")
    matrix = geometry_matrix(tmp_path, " / GEOMETRY: wing_clean.fsm")
    # THE VALUE, NOT THE KEY AND THE VALUE. Since 0.17.0 the geometry is a
    # COLUMN, so the text `GEOMETRY: wing_clean.fsm` is not in the file at
    # all and a replace aimed at it changed nothing: the row kept its
    # extension, the stem was never bare, and the refusal this test exists
    # for could not fire.
    matrix.write_text(
        matrix.read_text(encoding="utf-8").replace("wing_clean.fsm", "wing_clean"),
        encoding="utf-8",
    )
    with pytest.raises(InputArtifactError) as caught:
        resolve_matrix(matrix, workspace, name="matrix", fs_version="26.120", recipes=RECIPES)
    message = str(caught.value)
    assert "POL 7001" in message
    assert "GEOMETRY: wing_clean.fsm" in message and "GEOMETRY: wing_clean.stl" in message
    assert caught.value.available == ("wing_clean.fsm", "wing_clean.stl")


def test_a_cell_naming_the_file_name_resolves_it(tmp_path):
    """PFS-2029.09.01: `GEOMETRY: wing_clean.fsm` is the file, one reading and no other."""
    workspace = make_library(tmp_path, register_build=("26.120", "C:/fs/FS.exe"))
    stage_geometry(workspace, "wing_clean.fsm")
    case = resolve_geometry_row(tmp_path, workspace, " / GEOMETRY: wing_clean.fsm")
    assert case.geometry is not None and case.geometry.endswith("wing_clean.fsm")


def test_a_cell_holding_a_path_is_told_to_write_the_file_name(tmp_path):
    """A pasted path is refused naming the cell to write: the file name alone.

    A forward slash is the ``VAR_NAMES_VALUES`` cell's own separator
    between KEY:VALUE entries, so a matrix carrying one is refused by the
    reader before this is reached; a backslash is what a Windows user
    pastes from an explorer window and travels through the cell untouched.
    """
    workspace = make_library(tmp_path, register_build=("26.120", "C:/fs/FS.exe"))
    pasted = "inputs" + "\\" + "geometries" + "\\" + "rotor.fsm"
    with pytest.raises(InputArtifactError) as caught:
        resolve_geometry_row(tmp_path, workspace, f" / GEOMETRY: {pasted}")
    message = str(caught.value)
    assert "POL 7001" in message
    assert f"{GEOMETRY_VARIABLE}: rotor.fsm" in message, (
        "the refusal does not show the cell the user should have written"
    )
    assert "is a path" in message and "never a path" in message


def test_an_id_refused_for_its_shape_is_told_to_fix_the_cell_not_to_stage_a_file(tmp_path):
    """No file of that name can resolve, so staging one is the wrong action.

    ``_check_id`` refuses on shape, and its refusal carries the same
    structured attributes as a miss into an empty library. Without an arm
    of its own, a cell like ``_wing`` was told to stage ``_wing`` plus an
    extension; the author does that and meets the identical refusal,
    because the leading character rule is what they broke.
    """
    workspace = make_library(tmp_path, register_build=("26.120", "C:/fs/FS.exe"))
    stage_geometry(workspace, "wing_clean.fsm")
    with pytest.raises(InputArtifactError) as caught:
        resolve_geometry_row(tmp_path, workspace, " / GEOMETRY: _wing")
    message = str(caught.value)
    assert "stage a file whose name is" not in message, (
        "the refusal tells the author to stage a file that cannot resolve under any "
        "extension, because the id's SHAPE is what was refused"
    )
    assert "beginning with a letter or a digit" in message, (
        "the refusal does not state the rule that was broken"
    )


def test_no_refusal_offers_dropping_the_key_as_a_way_out(tmp_path):
    """The compatibility sentence must not read as a third option.

    Every geometry refusal used to end "A row that names no GEOMETRY at
    all opens no file and is unaffected". True, and in a refusal it reads
    as a remedy: taking it produces a workflow with no OPEN, which is
    PFS-2025.02.01 exactly, a script that runs against whatever the
    solver had in memory and reports numbers with nothing said. A blocked
    engineer under time pressure is the reader who takes the option that
    makes the error go away.
    """
    workspace = make_library(tmp_path, register_build=("26.120", "C:/fs/FS.exe"))
    stage_geometry(workspace, "wing_clean.fsm")
    with pytest.raises(InputArtifactError) as caught:
        resolve_geometry_row(tmp_path, workspace, " / GEOMETRY: absent_stem")
    message = str(caught.value)
    assert "is unaffected" not in message, (
        "the refusal offers naming no geometry as a way out, which is the defect this "
        "release exists to remove"
    )


@pytest.mark.parametrize("code", ["003", "r 003", "inputs/references/r003"])
def test_a_reference_code_refusal_never_prescribes_a_file_that_cannot_resolve(tmp_path, code):
    """THE SIBLING PATH, which had one arm where geometry now has five.

    Every REF, SET and ENTRY refusal used to end "put the artifact at
    inputs/references/<code>.toml", whatever was wrong with the code. The
    sharpest case is the one v0.8.0 created: a bare pre-v0.8.0 code like
    ``003`` was told to create ``003.toml`` while the library's own
    sentence, chained immediately after, said the file must be
    ``r003.toml`` and named the migration that renames it. The author
    creates the file and meets the identical refusal.
    """
    workspace = make_library(tmp_path, register_build=("26.120", "C:/fs/FS.exe"))
    matrix = write_matrix(
        tmp_path / "refcode.fs",
        [GEOMETRY_ROW.format(tail="").replace("| r003 |", f"| {code} |")],
    )
    with pytest.raises(InputArtifactError) as caught:
        resolve_matrix(matrix, workspace, name="matrix", fs_version="26.120", recipes=RECIPES)
    message = str(caught.value)
    assert "POL 7001" in message, "the refusal does not name the row"
    if code == "003":
        assert "leading letter; a code without it" in message, (
            "a pre-v0.8.0 code is told to create a file that cannot resolve, with no "
            "mention of the migration the library's own sentence names"
        )
    else:
        assert f"inputs/references/{code}.toml" not in message, (
            "the refusal prescribes a file whose name cannot be a valid id, so "
            "creating it changes nothing"
        )


def test_a_reference_refusal_carries_the_structured_attributes_its_class_promises(tmp_path):
    """A caller offering the user a choice must not be handed an empty one.

    ``InputArtifactError`` documents ``available`` as populated on a
    not-found refusal so callers do not parse the sentence. The geometry
    resolver carries all three across; the code resolver dropped them, so
    a genuine miss with real candidates arrived indistinguishable from an
    empty library.
    """
    workspace = make_library(tmp_path, register_build=("26.120", "C:/fs/FS.exe"))
    matrix = write_matrix(
        tmp_path / "refmiss.fs",
        [GEOMETRY_ROW.format(tail="").replace("| r003 |", "| r999 |")],
    )
    with pytest.raises(InputArtifactError) as caught:
        resolve_matrix(matrix, workspace, name="matrix", fs_version="26.120", recipes=RECIPES)
    assert caught.value.artifact_id == "r999", "the row-level refusal dropped the id"
    assert caught.value.available, (
        "the row-level refusal reports no available ids, so a caller cannot offer the "
        "author the codes that would have resolved"
    )


def test_p0460_raw_mesh_refusal_stages_nothing(tmp_path):
    workspace = make_library(tmp_path, register_build=("26.120", Path(sys.executable).as_posix()))
    stage_geometry(workspace, "raw_blade.stl")
    matrix = geometry_matrix(tmp_path, " / GEOMETRY: raw_blade.stl")
    with pytest.raises(InputArtifactError, match="mark-boundaries"):
        run_matrix(
            matrix,
            workspace,
            name="matrix",
            default_fs_version="26.120",
            recipes=RECIPES,
            assess=converged,
            executor=StubSolver(WRITES_LOADS),
            recipe_registry=workflow_registry(),
        )
    assert not workspace.sim_dir("7001").exists()
    assert workspace.read_manifest() == []


def test_the_whole_chain_the_row_the_staged_copy_and_the_opened_path(tmp_path):
    """END TO END, and the one case that proves the three items compose.

    A row names a geometry, the workspace resolves it, the campaign loop
    STAGES it into the case's own inputs directory and hashes those
    bytes into the record, and the workflow opens THE STAGED COPY. That
    last pairing is the load-bearing one: opening the library original
    instead would leave ``inputs_sha256`` naming bytes the solver never
    read, and would leave it silently.
    """
    workspace = make_library(tmp_path, register_build=("26.120", Path(sys.executable).as_posix()))
    library = stage_geometry(workspace, "wing_clean.fsm")
    matrix = geometry_matrix(
        tmp_path,
        " / GEOMETRY: wing_clean.fsm / SYMMETRY: PERIODIC / PERIODIC_COPIES: 4",
    )
    records = run_matrix(
        matrix,
        workspace,
        name="matrix",
        default_fs_version="26.120",
        recipes=RECIPES,
        assess=converged,
        executor=StubSolver(WRITES_LOADS),
        recipe_registry=workflow_registry(),
    )
    assert [record.status for record in records] == [RunStatus.CONVERGED]

    sim_dir = workspace.sim_dir("7001")
    staged = sim_dir / "inputs" / "wing_clean.fsm"
    assert staged.is_file(), "the campaign loop did not stage the geometry the row named"
    assert staged != library, "the staged copy IS the library file, so the pairing is untested"
    assert records[0].inputs_sha256 == {"wing_clean.fsm": file_sha256(library)}
    # A .fsm point imported nothing, so its record writes NO mesh_import key:
    # a reader older than 0.27.0 refuses a key it does not know (G01).
    assert "mesh_import" not in records[0].model_dump(mode="json")

    # THE SCRIPT THE SOLVER RAN, read off disk rather than spied on in
    # flight: the pre-flight builds a script of its own for validation,
    # before anything is staged, and asserting on whichever render a spy
    # saw first measures that one instead.
    executed = (sim_dir / records[0].script_path).read_text(encoding="utf-8")
    lines = executed.splitlines()
    assert lines[0] == "OPEN", "the executed script does not open the geometry first"
    # STRICT equality, not resolved-equality. Widening this was an
    # unforced weakening made in the commit that is about path SPELLING:
    # two paths that resolve alike but are spelled differently are
    # exactly the defect that commit fixes, and this is the case that
    # would otherwise see it. The relative-root sibling below is where
    # resolving is the requirement, and it says so.
    assert Path(lines[1]) == staged, (
        "the executed script opens a path other than the staged copy the record hashed, "
        "so the digest and the bytes the solver read are not the same file"
    )
    assert "SYMMETRY PERIODIC 4" in lines, "the row's symmetry did not reach the command"


# --- G01: a raw mesh runs through the workflow, in the unit its sidecar states --------

#: One triangle named Wing, as an OBJ and as an ASCII STL.
_OBJ_WING = b"o Wing\nv 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n"
_STL_WING = (
    b"solid Wing\n facet normal 0 0 1\n  outer loop\n   vertex 0 0 0\n   vertex 1 0 0\n"
    b"   vertex 0 1 0\n  endloop\n endfacet\nendsolid Wing\n"
)
#: The trailing edge every raw mesh declares since G02, by the route every
#: build carries: these rows run on 26.120, where the file route is refused,
#: and a triangle has no trailing edge to put in a file.
_DETECTED = '[trailing_edges]\ndetect = "auto"\n'


def _run_geometry_row(tmp_path, workspace, tail):
    return run_matrix(
        geometry_matrix(tmp_path, tail),
        workspace,
        name="matrix",
        default_fs_version="26.120",
        recipes=RECIPES,
        assess=converged,
        executor=StubSolver(WRITES_LOADS),
        recipe_registry=workflow_registry(),
    )


# --- G03: the mesh operations of an import, declared with the geometry ----------------

#: Two surfaces, named as a CAD export names them.
_OBJ_TWO = (
    b"o naca\nv 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\no tail\nv 0 0 1\nv 1 0 1\nv 0 1 1\nf 4 5 6\n"
)
_SCALE = '[[import.operations]]\nop = "scale"\nfactors = [2, 2, 2]\n\n'
_RENAME = '[[import.operations]]\nop = "rename"\nsurface = "naca"\nto = "Wing"\n\n'
_MIRROR = '[[import.operations]]\nop = "mirror"\nsurface = "Wing"\nplane = "XZ"\n\n'
_TRANSLATE_TAIL = (
    '[[import.operations]]\nop = "translate"\nsurface = "tail"\nvector = [500, 0, 0]\n\n'
)
_ROTATE = '[[import.operations]]\nop = "rotate"\naxis = "Y"\nangle_deg = 2.0\n\n'


def _stage_with_operations(workspace, operations):
    """Stage the two-surface OBJ with a sidecar in millimetres carrying ``operations``."""
    library = stage_geometry(workspace, "wing.obj", _OBJ_TWO)
    library.with_name("wing.boundaries.toml").write_text(
        'boundaries = ["naca", "tail"]\n\n'
        + _DETECTED
        + '\n[import]\nunits = "MILLIMETER"\n\n'
        + operations,
        encoding="utf-8",
    )
    return library


def _bound_row(tmp_path, workspace, tail=""):
    try:
        return resolve_geometry_row(tmp_path, workspace, " / GEOMETRY: wing.obj" + tail)
    except InputArtifactError as refused:
        pytest.fail(f"the sidecar's operations never reached a case: {refused}")


def test_a_campaign_runs_under_the_relative_root_the_cli_defaults_to(tmp_path, monkeypatch):
    """THE ASSERTION EVERY SIBLING ABOVE IS UNABLE TO MAKE, and the reason is the fixture.

    Every guard of this module builds its workspace on ``tmp_path``,
    which is ABSOLUTE, so a path spelled from the caller's directory and
    one spelled from the solver's are the same string and no case can
    tell them apart. The SHIPPED DEFAULT is the other one: ``pyfs-matrix
    run`` and ``plan`` default ``--workspace`` to ``"."`` (``run/cli.py``)
    and hand it to ``CampaignWorkspace`` as written.

    Two things then cross into the solver's process, which runs with its
    working directory set to the simulation folder: the script's path in
    the argv, and the geometry path the script itself names. Spelled from
    a relative root, both were re-resolved from ``sims/sim_7001`` and
    landed one level too deep. This was measured, not reasoned: before
    the fix this case died with

        FileNotFoundError: 'camp/sims/sim_7001/scripts/AL+000.txt'

    on a script that was sitting right there, and it would have done so
    for EVERY row of every matrix, with or without a geometry.

    The fix is at the root rather than at the two boundaries, so this
    case asserts the OUTCOME (a campaign completes and the opened file is
    where the solver looks) rather than the remedy: the day a third thing
    is handed to the solver it is covered without a new assertion.
    """
    workspace = make_library(tmp_path, register_build=("26.120", Path(sys.executable).as_posix()))
    stage_geometry(workspace, "wing_clean.fsm")
    matrix = geometry_matrix(tmp_path, " / GEOMETRY: wing_clean.fsm")

    monkeypatch.chdir(tmp_path)
    argument = Path("camp")
    assert not argument.is_absolute(), "the fixture is absolute, so it proves nothing"
    relative = CampaignWorkspace(argument)
    assert relative.root.is_absolute(), "the workspace did not resolve the root it was given"

    records = run_matrix(
        matrix,
        relative,
        name="matrix",
        default_fs_version="26.120",
        recipes=RECIPES,
        assess=converged,
        executor=StubSolver(WRITES_LOADS),
        recipe_registry=workflow_registry(),
    )
    assert [record.status for record in records] == [RunStatus.CONVERGED], (
        f"the campaign did not complete under a relative root: {records[0].error}"
    )

    sim_dir = relative.sim_dir("7001")
    executed = (sim_dir / records[0].script_path).read_text(encoding="utf-8")
    opened = Path(executed.splitlines()[1])
    # `sim_dir / opened` IS the solver's resolution rule: an absolute
    # emitted path wins the join and stands on its own, a relative one is
    # taken from the execution directory. So this single expression asks
    # exactly what the solver asks, and it is why the case does not
    # simply assert `opened.is_absolute()`: absoluteness is today's
    # remedy, resolving from sim_dir is the requirement.
    assert (sim_dir / opened).is_file(), (
        f"the script opens {opened}, which does not exist from the solver's own "
        f"directory {sim_dir}: the open resolves against the execution directory"
    )
    assert (sim_dir / opened).resolve() == (sim_dir / "inputs" / "wing_clean.fsm").resolve()


def test_the_resolved_fluid_state_lands_on_the_case(tmp_path):
    """The WIRE between the two halves, which nothing asserted.

    A QA pass measured that `update["fluid"] = FluidState(...)` in
    resolve_matrix could be DELETED with 371 tests green: the resolver
    was tested, the builder was tested against a hand-built FluidState,
    and the line joining them was tested by nothing. The commit is named
    for the resolved state reaching the script, so this is the clause
    the whole change exists for.

    If it stops being true the campaign solves at the solver's default
    air while the row, the run record and ResolvedMatrix.conditions all
    say otherwise, which is the silent-wrong-answer shape this milestone
    was built to remove.
    """
    workspace = make_library(tmp_path)
    with pytest.warns(UserWarning, match="wake_layers"):
        resolved = resolve_matrix(
            FIXTURE,
            workspace,
            name="matrix",
            fs_version="26.120",
            recipes=RECIPES,
            fs_exe="C:/fs/FlightStream.exe",
        )
    case = {sim.sim_id: sim for sim in resolved.campaign.sims}["9001"]
    condition = resolved.conditions["9001"]

    assert case.fluid is not None, "the resolved state never reached the case"
    assert case.fluid.density_kg_m3 == pytest.approx(condition.density_kg_m3)
    assert case.fluid.pressure_pa == pytest.approx(condition.pressure_pa)
    assert case.fluid.temperature_k == pytest.approx(condition.temperature_k)
    assert case.fluid.viscosity_pa_s == pytest.approx(condition.viscosity_pa_s)
    assert case.fluid.sonic_velocity_m_per_s == pytest.approx(condition.sonic_velocity_m_per_s)
    assert case.fluid.velocity_m_per_s == pytest.approx(condition.velocity_m_per_s)
    # The branch marker travels too: it is what stops a later reader
    # taking a solved density for an altitude.
    assert case.fluid.source == condition.density_source
    assert case.fluid.reference_length_m == condition.reference_length_m
    # And the ratio is the floor's, not a second literal.
    from pyflightstream._atmosphere import ISA

    assert case.fluid.heat_capacity_ratio == ISA.heat_capacity_ratio


def test_a_case_from_resolve_matrix_renders_its_fluid_state(tmp_path):
    """End to end: matrix row, resolver, case, emitted script.

    The other half of the same gap. Asserting the field lands is not
    the same as asserting a builder emits it, and the two were tested
    in disconnected halves.
    """
    from pyflightstream.cases.workflows import build_script
    from pyflightstream.script import Script

    workspace = make_library(tmp_path)
    with pytest.warns(UserWarning, match="wake_layers"):
        resolved = resolve_matrix(
            FIXTURE,
            workspace,
            name="matrix",
            fs_version="26.120",
            recipes=RECIPES,
            fs_exe="C:/fs/FlightStream.exe",
        )
    case = {sim.sim_id: sim for sim in resolved.campaign.sims}["9001"]
    condition = resolved.conditions["9001"]

    script = Script("26.123")
    steady = case.model_copy(update={"variables": {**case.variables, "WORKFLOW": "steady"}})
    build_script(steady, script)
    lines = script.render().splitlines()

    assert "FLUID_PROPERTIES" in lines, "a resolved case emitted no fluid state"
    assert f"DENSITY {condition.density_kg_m3}" in lines
    assert f"TEMPERATURE {condition.temperature_k}" in lines
    # The reference reached it too, which is the other half of the
    # commit's own sentence.
    assert any(line.startswith("SOLVER_SET_REF_AREA") for line in lines)
    assert any(line.startswith("SOLVER_SET_REF_LENGTH") for line in lines)


def test_the_run_record_carries_the_condition_and_the_resolved_state(tmp_path):
    """PFS-2027.05's first clause, which nothing implemented until now.

    The acceptance sentence is that the run record carries the condition
    string AS WRITTEN, every resolved quantity and the reference length,
    so a reader can RECOMPUTE the resolution rather than trust it. Four
    places in this repository said it did. A round-two technical-writer
    pass measured that the run layer held no such field at all: the
    branch marker lived on the resolved matrix and on the case, neither
    of which is the artifact that outlives the session.

    The density_source field is the load-bearing one. A density solved
    to meet a Reynolds number is deliberately not a point in any
    atmosphere, so a record without it gives a later reader no way to
    tell a wind-tunnel state from an altitude.
    """
    from pyflightstream.workspace import RunRecord

    for field in (
        "flight_condition",
        # THE TWO OF PFS-2030.08, listed here because this test exists for
        # exactly the omission they repeated: a field added to the case,
        # the docs and the changelog, and not to the artifact that
        # outlives the session. A quality review deleted the record write
        # on 2026-09-04 and the whole suite stayed green.
        "flight_condition_defaults",
        "flight_condition_defaults_from",
        "density_kg_m3",
        "temperature_k",
        "viscosity_pa_s",
        "density_source",
        "reference_length_m",
    ):
        assert field in RunRecord.model_fields, (
            f"the run record carries no {field}, so the resolution it records "
            "cannot be recomputed by a reader"
        )

    workspace = make_library(tmp_path)
    with pytest.warns(UserWarning, match="wake_layers"):
        resolved = resolve_matrix(
            FIXTURE,
            workspace,
            name="matrix",
            fs_version="26.120",
            recipes=RECIPES,
            fs_exe="C:/fs/FlightStream.exe",
        )
    case = {sim.sim_id: sim for sim in resolved.campaign.sims}["9001"]
    condition = resolved.conditions["9001"]

    # THE NUMBER THE UPGRADE WARNING RESTS ON. Both the changelog and the
    # flight-condition page tell a user their results will move and quote
    # this density; until this assertion it was anchored by nothing.
    assert condition.density_kg_m3 == pytest.approx(1.3319, rel=1e-4)
    assert condition.density_kg_m3 / 1.225 == pytest.approx(1.087, rel=1e-3)

    # And the record's own fields are populated from that same state.
    assert case.fluid is not None
    assert case.fluid.density_kg_m3 == pytest.approx(condition.density_kg_m3)
    assert case.fluid.source == "solved-from-reynolds"
    assert case.flight_condition == {"MACH": 0.1441, "REmi": 4.38}


@pytest.mark.filterwarnings("ignore:none of the")
@pytest.mark.filterwarnings("ignore:setup preset")
def test_the_written_record_names_the_setup_that_supplied_the_pins(tmp_path):
    """PFS-2030.08 at the ARTIFACT, and through the writer rather than the model.

    THE FIRST VERSION OF THIS TEST BUILT A `RunRecord` BY HAND and was
    therefore green with both record writes deleted, which is the exact
    defect a quality review had just found by deleting one of them. So it
    runs the matrix through the stub solver and reads the record the run
    layer wrote: nothing here asserts what the model ACCEPTS, only what
    the run PUT THERE.
    """
    exe = real_executable(tmp_path)
    workspace = make_library(tmp_path, register_build=("26.120", exe.as_posix()))
    setup = workspace.inputs_dir / "setups" / f"{code_for('8001', 'set', REGISTRY_FIXTURE)}.toml"
    setup.write_text(
        setup.read_text(encoding="utf-8") + "\n[flight_condition]\nMUPas = 1.789e-5\n",
        encoding="utf-8",
    )
    records = run_for_records(REGISTRY_FIXTURE, workspace)

    assert records, "the run recorded nothing to judge"
    inherited = [r for r in records if r.sim_id == "8001"]
    assert inherited, "POL 8001 is the row that names the pinned setup"
    for record in inherited:
        assert record.flight_condition_defaults == {"MUPas": 1.789e-5}, (
            "the run wrote a record that does not say the setup supplied its viscosity"
        )
        assert "inputs/setups/" in record.flight_condition_defaults_from, (
            "the record names no file, so a reader cannot open what supplied the pins"
        )
        # AND THE PAIR READS AS THE DOCSTRING SAYS: a pin the row stated is
        # in the condition and NOT here, which is how a reader sees an
        # override without holding the setup file open.
        assert set(record.flight_condition) & set(record.flight_condition_defaults) == set()


def test_a_workspace_renders_the_same_script_whichever_file_states_the_pins(tmp_path):
    """The claim that carried this node, made checkable (PFS-2030.08).

    A verification review found the byte comparison behind
    "moving the constants changed nothing the solver receives" living
    only in a session: nothing committed re-ran it and neither side of it
    was on disk. This is that comparison, in the repository, over a
    workspace built twice from the same numbers -- once with the pins on
    the ROWS and once with them in the SETUP -- asserting the rendered
    script text is equal BYTE FOR BYTE, with nothing allowed to differ.

    It is seat-free: nothing here runs a solver. The row states no altitude,
    temperature deviation or Reynolds constraint that supersedes setup defaults.
    """
    from pyflightstream.cases.workflows import build_script
    from pyflightstream.script import Script

    pins = "MUPas:1.789e-5, ASMPS:340.29, TK:288.15, PPA:101325"

    def render(in_the_row):
        workspace = make_library(tmp_path / ("row" if in_the_row else "setup"))
        setup = workspace.inputs_dir / "setups" / f"{code_for('9001', 'set')}.toml"
        if not in_the_row:
            setup.write_text(
                setup.read_text(encoding="utf-8")
                + "\n[flight_condition]\nMUPas = 1.789e-5\nASMPS = 340.29\n"
                + "TK = 288.15\nPPA = 101325\n",
                encoding="utf-8",
            )
        matrix = tmp_path / ("row" if in_the_row else "setup") / "matriz.fs"
        body = FIXTURE.read_text(encoding="utf-8")
        body = body.replace("MACH:0.1441, REmi:4.38", "MACH:0.1441")
        if in_the_row:
            body = body.replace("MACH:0.1441", f"MACH:0.1441, {pins}")
        matrix.write_text(body, encoding="utf-8")
        with pytest.warns(UserWarning, match="wake_layers"):
            resolved = resolve_matrix(
                matrix,
                workspace,
                name="matrix",
                fs_version="26.120",
                recipes=RECIPES,
                fs_exe="C:/fs/FlightStream.exe",
            )
        case = {sim.sim_id: sim for sim in resolved.campaign.sims}["9001"]
        script = Script("26.120")
        build_script(case.model_copy(update={"point": {"alpha": 0.0}}), script)
        return script.render()

    from_the_row = render(True)
    from_the_setup = render(False)
    # EVERY PIN GUARDED, not one, and the fourth guarded through what it
    # DOES rather than through a line it does not produce. An equality can
    # only discriminate for a pin that reaches the script, and a
    # verification review of the release measured that this one asserted
    # one pin of four: three reach the fluid block directly, while ASMPS
    # reaches nothing on 26.120, whose fifth fluid property is the specific
    # heat ratio. It is load-bearing all the same, because MACH is taken
    # against it: 0.1441 x 340.29 is the free-stream velocity, and that
    # number is what this asserts.
    for pinned in ("1.789e-05", "288.15", "101325"):
        assert pinned in from_the_row, (
            f"the fixture does not exercise {pinned}, so the equality below proves "
            "nothing about that pin"
        )
    assert "49.03578900000001" in from_the_row, (
        "MACH is not taken against the pinned sonic velocity, so ASMPS reaches "
        "the run through nothing this comparison can see"
    )
    assert "340.29" not in from_the_row, (
        "26.120 now emits the sonic velocity, so guard it directly rather than "
        "through the velocity it produces"
    )
    assert from_the_setup == from_the_row


def test_the_record_that_outlives_the_session_can_be_recomputed_from_itself(tmp_path):
    """PFS-2027.05's acceptance clause, tested on the RECORD at last.

    The previous test for this clause asserted that the six fields exist
    on the model and that ``case.fluid`` carries the branch marker. Both
    pass with the population deleted, because every one of the six is
    declared with a default: a QA lens blanked the whole block at
    ``run/__init__.py`` and the tier stayed green. Its own docstring had
    already said why the case is the wrong object -- "neither of which is
    the artifact that outlives the session" -- and then asserted on the
    case anyway.

    So this asserts the property the clause is actually about: a reader
    holding ONLY the manifest can recompute the resolution rather than
    trust it. The Reynolds definition is closed from the record's own
    fields, which is a stronger check than any magic number, because it
    fails if any single one of density, viscosity, velocity or the
    reference length is wrong or missing, and it needs no fixture to
    agree with.
    """
    workspace = make_library(
        tmp_path, register_build=("26.120", real_executable(tmp_path).as_posix())
    )
    path = write_matrix(tmp_path / "recompute.fs", [SILENT_ROW, NAMED_ROW])
    run_for_records(path, workspace)

    manifest = workspace.read_manifest()
    assert manifest, "nothing was recorded, so there is nothing to recompute from"

    for record in manifest:
        # The condition AS WRITTEN. Both fixture rows state RE 3.10 and
        # MACH 0.0890 and are folded by the upgrade, so the cell that
        # reached the reader is exactly these two keys.
        assert record.flight_condition == {"MACH": 0.0890, "REmi": 3.10}, (
            f"{record.run_id} does not carry the condition as written, so a reader "
            "cannot tell what was asked for"
        )
        # WHICH BRANCH. The load-bearing field: these rows state a
        # Reynolds number, so the density was solved and is deliberately
        # not a point in any atmosphere.
        assert record.density_source == "solved-from-reynolds", (
            f"{record.run_id} records density_source={record.density_source!r}, so a "
            "reader has no way to tell a wind-tunnel state from an altitude"
        )
        for field in ("density_kg_m3", "temperature_k", "viscosity_pa_s", "reference_length_m"):
            assert getattr(record, field) is not None, (
                f"{record.run_id} carries no {field}, so the resolution cannot be "
                "recomputed from the record"
            )

        # THE RECOMPUTATION ITSELF. Re = rho V L / mu, closed from the
        # record alone. Every field above has to be right for this to
        # hold, and the stated Reynolds number is the independent side.
        recomputed = (
            record.density_kg_m3
            * record.velocity_requested_m_s
            * record.reference_length_m
            / record.viscosity_pa_s
        )
        assert recomputed == pytest.approx(3.10e6, rel=1e-6), (
            f"{record.run_id} does not close the Reynolds definition from its own "
            f"fields: they give {recomputed:.6g} where the row stated 3.10 million"
        )
        # And the temperature is a real one rather than a zero that would
        # read as a measurement.
        assert 150.0 < record.temperature_k < 350.0


# --- the solver preset reaches the script, or is refused --------------------
#
# Until this release a preset key that named no SolverSettings field was
# WARNED ABOUT AND DROPPED. A preset asking for SUBSONIC_PRANDTL_GLAUERT
# ran INCOMPRESSIBLE and said nothing; one asking for a turbulent
# boundary layer ran the solver default. Those runs converge, export and
# publish numbers against a physics nobody selected.


def _setup(body: str):
    """One setup artifact from a TOML body."""
    from pyflightstream.workspace.inputs import SetupArtifact

    return SetupArtifact(settings=tomllib.loads(body))


def _resolve(setup, code: str):
    from pyflightstream.workspace.matrix import _solver_from_setup

    return _solver_from_setup(setup, code)


def _solver(body: str):
    return _resolve(_setup(body), "s999")


def test_the_legacy_preset_spellings_reach_the_settings():
    """The solver's own key names are an alias of the library's, not junk."""
    settings = _solver(
        "NITER = 400\n"
        'boundary_layer_type = "TURBULENT"\n'
        "max_parallel_threads = 8\n"
        'set_solver_model = "SUBSONIC_PRANDTL_GLAUERT"\n'
        "solver_minimum_cp = -100\n"
        'induced_wake_velocity = "ENABLE"\n'
        "unsteady_N_revolutions_wake = -1\n"
    )
    assert settings.iterations == 400
    assert settings.boundary_layer == "TURBULENT"
    assert settings.max_threads == 8
    assert settings.solver_model == "SUBSONIC_PRANDTL_GLAUERT"
    assert settings.minimum_cp == -100
    assert settings.mesh_induced_wake_velocity is True
    assert settings.wake_termination_revolutions == -1


def test_a_key_that_reaches_no_script_is_refused_and_not_dropped():
    """The whole point: a silent drop costs a result, a refusal costs an edit."""
    with pytest.raises(InputArtifactError) as raised:
        _solver("max_threds = 8\n")
    message = str(raised.value)
    assert "max_threds" in message
    assert "max_threads" in message, (
        f"the refusal must list what IS available, or the typo cannot be found; got {message!r}"
    )


def test_a_recorded_only_key_is_kept_and_says_why():
    """Recorded-only is a declared decision, and the reason is the useful half.

    KEPT MEANS KEPT ON THE ARTIFACT. The first version asserted
    `settings.solver_model is None`, which is the MODEL DEFAULT and
    would hold against an implementation that dropped the key entirely;
    it asserted nothing about the property its own name states. The key
    never appears on the returned SolverSettings at all, by design, so
    the artifact is where "kept" can be seen.
    """
    # `symmetry_loads` was the instance until 0.11.0, when the author's decision of
    # 2026-09-02 (PFS-2028.05) made a STATED key reach the script; the
    # recorded-only mechanism is unchanged and is exercised on another key.
    setup = _setup("symmetry_type = 'MIRROR'\n")
    with pytest.warns(PyflightstreamWarning, match="symmetry_type") as warned:
        settings = _resolve(setup, "s999")
    assert setup.settings["symmetry_type"] == "MIRROR", "the key was not kept on the artifact"
    assert "symmetry_type" not in settings.model_dump(), (
        "a recorded-only key must not reach the solver settings"
    )
    assert "MESHED" in str(warned[0].message), (
        "the warning must carry the REASON and not only the key name"
    )


def test_symmetry_loads_omitted_still_warns_nothing_and_emits_nothing():
    """An absent key is an absent key: no warning, and no setting reaches the solver.

    Since 0.58.0 (PFS-2255) the half or full loads are the row's SYMMETRY_LOADS
    column only, and a preset stating symmetry_loads is refused by name.
    """
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        settings = _solver("NITER = 500\n")
    assert "symmetry_loads" not in settings.model_dump()


def test_a_preset_may_declare_its_own_recorded_only_keys():
    """A setting from a build nobody here has seen must not be a hard block.

    The first version asserted `iterations == 500`, the model default,
    which says nothing about the declaration. What the declaration
    changes is that the key is ACCEPTED rather than refused, so that is
    what is asserted, against the refusal the same key gets without it.
    """
    body = "my_future_setting = 3\niterations = 400\n"
    with pytest.raises(InputArtifactError, match="my_future_setting"):
        _solver(body)
    with pytest.warns(PyflightstreamWarning, match="my_future_setting"):
        settings = _solver('recorded_only = ["my_future_setting"]\n' + body)
    assert settings.iterations == 400, "the rest of the preset must still apply"
    assert "my_future_setting" not in settings.model_dump()


def test_a_malformed_recorded_only_declaration_is_refused_showing_the_shape():
    """It is a list of key NAMES, and the refusal shows one."""
    with pytest.raises(InputArtifactError, match="recorded_only") as raised:
        _solver("recorded_only = 3\n")
    assert "['my_setting']" in str(raised.value)


def test_the_refusal_lists_the_keys_that_are_consumed_before_the_loop():
    """stabilization, its strength and recorded_only are legal and were missing.

    The remedy list is the whole value of this refusal: an author who
    misspells `stabilization` must find the word they meant in it.
    """
    with pytest.raises(InputArtifactError) as raised:
        _solver("stabilisation = 1.0\n")
    message = str(raised.value)
    for key in ("stabilization", "stabilization_strength", "recorded_only"):
        assert key in message, f"the remedy list omits {key}, which is accepted"


def test_a_non_numeric_stabilization_strength_is_refused_by_preset_and_key():
    """float(object) would have raised a bare ValueError naming neither."""
    with pytest.raises(InputArtifactError, match="stabilization_strength") as raised:
        _solver('stabilization = "ENABLE"\nstabilization_strength = "strong"\n')
    assert "s999" in str(raised.value)


def test_a_boolean_stabilization_strength_is_refused_rather_than_read_as_one():
    """True is an int in Python and would have become a strength of 1.0."""
    with pytest.raises(InputArtifactError, match="stabilization_strength"):
        _solver('stabilization = "ENABLE"\nstabilization_strength = true\n')


def test_the_stabilization_pair_resolves_into_one_strength():
    """The preset gates the strength; the emitter takes a number."""
    assert (
        _solver('stabilization = "ENABLE"\nstabilization_strength = 1.0\n').solver_stabilization
        == 1.0
    )
    # DISABLED MEANS ABSENT AND NOT ZERO: a stabilization of zero
    # strength is still switched on, and would be a different run. And
    # it WARNS, because an author who wrote a strength into the file
    # needs to know that number is not being emitted.
    with pytest.warns(PyflightstreamWarning, match="DISABLED"):
        disabled = _solver('stabilization = "DISABLE"\nstabilization_strength = 1.0\n')
    assert disabled.solver_stabilization is None


def test_an_enabled_stabilization_does_not_warn_that_it_emits_nothing():
    """It DOES emit, and a message naming the wrong outcome is worse than none.

    The first version of the resolver left both halves of the pair in
    the recorded-only report, so an author who had switched
    stabilization ON was told it emitted nothing while the strength was
    in fact reaching the script.
    """
    import warnings as _warnings

    with _warnings.catch_warnings():
        _warnings.simplefilter("error", PyflightstreamWarning)
        assert (
            _solver('stabilization = "ENABLE"\nstabilization_strength = 1.0\n').solver_stabilization
            == 1.0
        )


def test_enabled_stabilization_with_no_strength_is_refused():
    """There is no number to emit, and guessing one changes the run."""
    with pytest.raises(InputArtifactError, match="stabilization_strength"):
        _solver('stabilization = "ENABLE"\n')


# --- PFS-2029.06: the boundary inventory is read from the file ----------------------


def test_mesh_order_list_is_refused_naming_the_inventory_command():
    """A preset cannot state one mesh's order; the file states it and the command writes it."""
    from pyflightstream.workspace import InputArtifactError

    setup = _setup('mesh_order_list = ["W", "B"]\n')
    with pytest.raises(InputArtifactError) as caught:
        _resolve(setup, "s001")
    message = str(caught.value)
    assert "mesh_order_list" in message and "pyfs-mesh inventory" in message
    assert ".boundaries.toml" in message


def test_an_agreeing_sidecar_is_recorded_as_the_inventory_source(tmp_path):
    """`geometry inventory` wrote it, the run checked it at OPEN, the record says so."""
    from pyflightstream.workspace.inputs import write_inventory

    workspace = make_library(tmp_path, register_build=("26.120", Path(sys.executable).as_posix()))
    library = _saved_simulation_with(workspace.inputs_dir / "geometries" / "wb.fsm", ["W", "B"])
    sidecar = write_inventory(library)
    assert sidecar == library.with_name("wb.fsm.boundaries.toml")
    matrix = geometry_matrix(tmp_path, " / GEOMETRY: wb.fsm")
    pproc = workspace.inputs_dir / "pproc" / "p001.toml"
    pproc.write_text(pproc.read_text(encoding="utf-8").replace("wing_left", "W"), encoding="utf-8")
    records = run_matrix(
        matrix,
        workspace,
        name="matrix",
        default_fs_version="26.120",
        recipes=RECIPES,
        assess=converged,
        executor=StubSolver(WRITES_LOADS),
        recipe_registry=workflow_registry(),
    )
    assert [record.status for record in records] == [RunStatus.CONVERGED]
    assert records[0].inventory_source == "sidecar"
    # PFS-2029.17: the record says the geometry was staged through a link.
    assert records[0].staged_as == "link" and records[0].staged_as_reason is None
    staged = workspace.sim_dir("7001") / "inputs" / "wb.fsm"
    assert os.path.samefile(staged, library), "the point opened a second copy"
    # Without a sidecar the file's own block is the source, and a placeholder has none.
    _saved_simulation_with(workspace.inputs_dir / "geometries" / "plain.fsm", ["W"])
    stage_geometry(workspace, "placeholder.fsm")
    for name, source in (("plain.fsm", "sidecar"), ("placeholder.fsm", None)):
        resolved = resolve_matrix(
            geometry_matrix(tmp_path, f" / GEOMETRY: {name}"),
            workspace,
            name="matrix",
            fs_version="26.120",
            recipes=RECIPES,
        )
        assert resolved.campaign.sims[0].inventory_source == source, name


def test_a_disagreeing_sidecar_is_refused_before_the_solver_naming_both_lists(tmp_path):
    workspace = make_library(tmp_path, register_build=("26.120", Path(sys.executable).as_posix()))
    library = _saved_simulation_with(workspace.inputs_dir / "geometries" / "wb.fsm", ["W", "B"])
    library.with_name("wb.boundaries.toml").write_text(
        'boundaries = ["B", "W"]\n', encoding="utf-8"
    )
    matrix = geometry_matrix(tmp_path, " / GEOMETRY: wb.fsm")
    # The pre-flight renders every script before any seat is spent, so the
    # disagreement blocks the campaign there: nothing staged, nothing recorded.
    with pytest.raises(MatrixError) as caught:
        run_matrix(
            matrix,
            workspace,
            name="matrix",
            default_fs_version="26.120",
            recipes=RECIPES,
            assess=converged,
            executor=StubSolver(WRITES_LOADS),
            recipe_registry=workflow_registry(),
        )
    message = str(caught.value)
    assert "W, B" in message and "B, W" in message and "wb.boundaries.toml" in message
    assert not list((workspace.sim_dir("7001") / "inputs").iterdir()), "a refused row was staged"
    assert workspace.read_manifest() == [], "a refused row reached the manifest"


def test_a_row_naming_a_folded_geometry_runs_on_that_folder_alone(tmp_path):
    """PFS-2032.04 on the campaign path: ``GEOMETRY: wb.fsm`` with the file under
    ``geometries/wb/`` resolves there, the sidecar inside the folder is the
    inventory source, and the point's inputs are the folder's two files while a
    flat neighbour stays in the library and out of the point."""
    from pyflightstream.workspace.inputs import write_inventory

    workspace = make_library(tmp_path, register_build=("26.120", Path(sys.executable).as_posix()))
    folder = workspace.inputs_dir / "geometries" / "wb"
    folder.mkdir()
    library = _saved_simulation_with(folder / "wb.fsm", ["W", "B"])
    assert write_inventory(library) == folder / "wb.fsm.boundaries.toml"
    stage_geometry(workspace, "neighbour.fsm")
    matrix = geometry_matrix(tmp_path, " / GEOMETRY: wb.fsm")
    pproc = workspace.inputs_dir / "pproc" / "p001.toml"
    pproc.write_text(pproc.read_text(encoding="utf-8").replace("wing_left", "W"), encoding="utf-8")
    records = run_matrix(
        matrix,
        workspace,
        name="matrix",
        default_fs_version="26.120",
        recipes=RECIPES,
        assess=converged,
        executor=StubSolver(WRITES_LOADS),
        recipe_registry=workflow_registry(),
    )
    assert [record.status for record in records] == [RunStatus.CONVERGED]
    assert records[0].inventory_source == "sidecar"
    assert records[0].staged_as == "link" and records[0].staged_as_reason is None
    inputs = workspace.sim_dir("7001") / "inputs"
    assert sorted(path.name for path in inputs.iterdir()) == ["wb.fsm", "wb.fsm.boundaries.toml"], (
        "the point's inputs show more than its own geometry's files"
    )
    assert os.path.samefile(inputs / "wb.fsm", library), "the point opened a second copy"
    assert records[0].inputs_sha256 == {"wb.fsm": file_sha256(library)}


# --- PFS-2029.11.02/.03: a motion record is bound and recorded ------------------------


def test_a_motion_record_binds_its_engine_point_and_reaches_the_record(tmp_path):
    workspace = make_library(tmp_path, register_build=("26.120", Path(sys.executable).as_posix()))
    (workspace.inputs_dir / "reference_points.toml").write_text(
        "[ARP]\nx_m = 1.5\n\n[ERP1]\nx_m = -0.5\ny_m = 2.0\n", encoding="utf-8"
    )
    stage_geometry(workspace, "wb.fsm")
    motions = (
        " / MOTIONS: {MOVING_BOUNDARIES: 1 / RPM: 1000 / RPM_SIGN: 1 / ROTOR_AXIS: X"
        " / ROTOR_ORIGIN: ERP1},"
        " {MOVING_BOUNDARIES: 2 / RPM: 500 / RPM_SIGN: -1 / ROTOR_AXIS: X / ROTOR_ORIGIN: 0,0,1}"
    )
    matrix = geometry_matrix(tmp_path, " / GEOMETRY: wb.fsm" + motions)
    resolved = resolve_matrix(
        matrix, workspace, name="matrix", fs_version="26.120", recipes=RECIPES
    )
    bound = resolved.campaign.sims[0].motions
    assert bound[0]["ROTOR_ORIGIN"] == "-0.5,2.0,0.0" and bound[0]["ROTOR_ORIGIN_POINT"] == "ERP1"
    assert bound[1]["ROTOR_ORIGIN"] == "0,0,1" and "ROTOR_ORIGIN_POINT" not in bound[1]
    records = run_matrix(
        matrix,
        workspace,
        name="matrix",
        default_fs_version="26.120",
        recipes=RECIPES,
        assess=converged,
        executor=StubSolver(WRITES_LOADS),
        recipe_registry=workflow_registry(),
    )
    assert records[0].motions == bound, "the run record does not list the motions as bound"
    # A record naming the airframe point is refused naming the point and its kind.
    airframe = geometry_matrix(
        tmp_path,
        " / GEOMETRY: wb.fsm / MOTIONS: {MOVING_BOUNDARIES: 1 / RPM: 1000 / "
        "RPM_SIGN: 1 / ROTOR_AXIS: X / ROTOR_ORIGIN: ARP}",
        stem="airframe.fs",
    )
    with pytest.raises(InputArtifactError) as caught:
        resolve_matrix(airframe, workspace, name="matrix", fs_version="26.120", recipes=RECIPES)
    assert "'ARP'" in str(caught.value) and "'airframe'" in str(caught.value)


# --- a flat rotor row names its origin by a reference point (PFS-2031.12) ---

_FLAT_ORIGIN_HEADER = (
    "POL | HIDDEN | RUN | AIRCRAFT | CONFIGURATION | DESCRIPTION "
    "| FLIGHT_CONDITION | SWEEP_VALUES | GEOMETRY | REF | SET | PPROC "
    "| SYMMETRY | SYMMETRY_LOADS | NCPUS | WALLTIME | FS_BUILD | WORKFLOW "
    "| VAR_NAMES_VALUES"
)


def _flat_rotor_matrix(tmp_path, origin):
    row = (
        "7201 | 0 | 1 | Rotor | - | FLAT_ORIGIN | MACH:0.1, REmi:1.0, ALPHA:sweep | 0.0 "
        "| rotor.fsm | r003 | s002 | p001 | NONE | - | - | - | 26.120 | unsteady_rotor "
        "| RPM: 800 "
        f"/ RPM_SIGN: 1 / ROTOR_AXIS: X / ROTOR_ORIGIN: {origin} / MOVING_BOUNDARIES: Blade "
        "/ DELTA_THETA: 30 / REVOLUTIONS: 0.5"
    )
    path = tmp_path / "flat_origin.fs"
    text = _FLAT_ORIGIN_HEADER + "\n" + "-" * 20 + "\n" + row + "\n"
    path.write_text(current_layout(text), encoding="utf-8")
    return path


def test_a_flat_rotor_row_may_name_its_origin_by_a_reference_point(tmp_path):
    """THE DEFECT: a MOTIONS record may say ``ROTOR_ORIGIN: ERP1`` and have the
    point's coordinates bound from ``inputs/reference_points.toml``
    (PFS-2029.11.02), while the flat rotor row, the one-rotor form every
    campaign before 0.11.0 wrote, still demanded three numbers and refused the
    name. One rotor is not less entitled to a named hub than two; measured on
    the tier-3 workspace's installed row on 2026-09-08. The resolved case
    carries the coordinates under ``ROTOR_ORIGIN`` and the name beside them
    under ``ROTOR_ORIGIN_POINT``, exactly as a bound motion record does.
    """
    workspace = make_library(tmp_path, register_build=("26.120", "C:/fs/FS.exe"))
    (workspace.inputs_dir / "reference_points.toml").write_text(
        "[ARP]\nx_m = 2.0\n\n[ERP1]\nx_m = 4.5\ny_m = 0.0\nz_m = 0.0\n", encoding="utf-8"
    )
    stage_geometry(workspace, "rotor.fsm")
    resolved = resolve_matrix(
        _flat_rotor_matrix(tmp_path, "ERP1"),
        workspace,
        name="flat",
        fs_version="26.120",
        recipes={},
    )
    case = resolved.campaign.sims[0]
    assert case.variables["ROTOR_ORIGIN"] == "4.5,0.0,0.0"
    assert case.variables["ROTOR_ORIGIN_POINT"] == "ERP1"


def test_a_flat_rotor_row_naming_an_airframe_point_is_refused_naming_the_kind(tmp_path):
    workspace = make_library(tmp_path, register_build=("26.120", "C:/fs/FS.exe"))
    (workspace.inputs_dir / "reference_points.toml").write_text(
        "[ARP]\nx_m = 2.0\n\n[ERP1]\nx_m = 4.5\n", encoding="utf-8"
    )
    stage_geometry(workspace, "rotor.fsm")
    with pytest.raises(InputArtifactError, match="ARP") as caught:
        resolve_matrix(
            _flat_rotor_matrix(tmp_path, "ARP"),
            workspace,
            name="flat",
            fs_version="26.120",
            recipes={},
        )
    assert "airframe" in str(caught.value)


# --- PFS-2031.15: a local registry overlay supplies this machine's paths ----------


def test_a_local_registry_overlay_supplies_this_machines_paths(tmp_path):
    """A committed workspace carries placeholder paths in inputs/executables.toml,
    because an installation path is machine configuration; the gitignored
    inputs/executables.local.toml beside it supplies this machine's paths for the
    same build ids. A bare local path keeps the committed entry's version; a local
    table over a bare committed path replaces the entry."""
    from pyflightstream.workspace.inputs import resolve_build

    workspace = make_library(tmp_path)
    inputs = workspace.inputs_dir
    (inputs / "executables.toml").write_text(
        '"26.123" = { path = "FlightStream_26123.exe", version = "26.123" }\n'
        '"26.120" = "FlightStream_26120.exe"\n'
        '"26.121" = "FlightStream_26121.exe"\n',
        encoding="utf-8",
    )
    (inputs / "executables.local.toml").write_text(
        '"26.123" = "C:/local/fs26123/FlightStream.exe"\n'
        '"26.120" = { path = "C:/local/fs26120/FlightStream.exe", version = "26.120" }\n',
        encoding="utf-8",
    )
    newest = resolve_build(inputs, "26.123")
    assert newest.fs_exe == Path("C:/local/fs26123/FlightStream.exe")
    assert newest.fs_version == "26.123", "a bare local path keeps the committed version"
    older = resolve_build(inputs, "26.120")
    assert older.fs_exe == Path("C:/local/fs26120/FlightStream.exe")
    assert older.fs_version == "26.120"
    untouched = resolve_build(inputs, "26.121")
    assert untouched.fs_exe == Path("FlightStream_26121.exe"), "an entry the overlay is silent on"


def test_the_overlay_may_not_register_a_build_the_committed_registry_lacks(tmp_path):
    """Review of 2026-09-08: the overlay could add a build id, so a row ran on one
    machine and was refused as unregistered on another from the same tree, with the
    file that explained it gitignored. It is refused naming both files."""
    from pyflightstream.workspace.inputs import resolve_build

    workspace = make_library(tmp_path)
    inputs = workspace.inputs_dir
    (inputs / "executables.toml").write_text(
        '"26.120" = "FlightStream_26120.exe"\n', encoding="utf-8"
    )
    (inputs / "executables.local.toml").write_text(
        '"26.130" = "C:/local/fs26130/FlightStream.exe"\n', encoding="utf-8"
    )
    with pytest.raises(InputArtifactError) as caught:
        resolve_build(inputs, "26.120")
    message = str(caught.value)
    assert "executables.local.toml" in message and "26.130" in message, message
    assert "executables.toml" in message


def test_a_refusal_about_an_overlay_entry_names_the_overlay(tmp_path):
    """A mistake in executables.local.toml used to be reported against
    executables.toml, the file that was correct."""
    from pyflightstream.workspace.inputs import resolve_build

    workspace = make_library(tmp_path)
    inputs = workspace.inputs_dir
    (inputs / "executables.toml").write_text(
        '"26.123" = { path = "FlightStream_26123.exe", version = "26.123" }\n',
        encoding="utf-8",
    )
    (inputs / "executables.local.toml").write_text(
        '"26.123" = { path = "C:/local/FlightStream.exe", verison = "26.123" }\n',
        encoding="utf-8",
    )
    with pytest.raises(InputArtifactError) as caught:
        resolve_build(inputs, "26.123")
    assert "executables.local.toml" in str(caught.value), str(caught.value)


# --- PFS-2031.14: the override with no default version is refused, not crashed ---


def test_an_override_with_no_default_version_is_refused_naming_the_option(tmp_path):
    """Every row of the registry fixture names a build. The explicit executable
    override overrules those cells, so with no default version nothing says which
    version to build the scripts for; that is a refusal naming the option, and it
    was a bare StopIteration out of resolve_matrix until 2026-09-08."""
    workspace = make_library(tmp_path, register_build=("26.120", "C:/fs26120/FlightStream.exe"))
    with pytest.raises(MatrixError) as caught:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", PyflightstreamWarning)
            resolve_matrix(
                REGISTRY_FIXTURE,
                workspace,
                name="matrix",
                fs_version=None,
                recipes=RECIPES,
                fs_exe="C:/fs26123/FlightStream.exe",
            )
    message = str(caught.value)
    assert DEFAULT_VERSION_OPTION in message, message
    assert "override" in message, message


# --- PFS-2031.04: several matrices share one workspace ----------------------------


def _two_matrices(tmp_path):
    """A workspace whose root holds two matrices with disjoint POLs.

    Every row is one point at the operating point the loads fixture of
    ``test_post_products`` prints (alpha -2 deg, Mach 0.2), so the products
    and the sweep table can be built from what the stub solver writes.
    """
    workspace = make_library(tmp_path, register_build=("26.120", "C:/fs26120/FlightStream.exe"))
    (workspace.inputs_dir / "pproc" / "p001.toml").write_text(
        '[groups]\n"1" = "all"\n', encoding="utf-8"
    )
    header, rule, first_row, *_ = REGISTRY_FIXTURE.read_text(encoding="utf-8").splitlines()

    def row(pol, description):
        return (
            f"{pol} | 0 | 1 | TestWing  | - | {description:22} | TASmps:68.058, ALPHA:sweep "
            "| -2.0 | - | r003 | s002 | "
            "p001 | - | - | - | - | 26.120 | LEGACY "
            "| FSM_FILE:wing_clean / OUTPUTS: loads_{point}.txt "
            "/ RECIPE: 003"
        )

    first = workspace.root / "wing_alpha.fs"
    first.write_text(
        "\n".join([header, rule, row(8001, "ALPHA_ONE"), row(8002, "ALPHA_TWO")]) + "\n",
        encoding="utf-8",
    )
    second = workspace.root / "wing_beta.fs"
    second.write_text(
        "\n".join([header, rule, row(8101, "BETA_ONE"), row(8102, "BETA_TWO")]) + "\n",
        encoding="utf-8",
    )
    return workspace, first, second


def _writes_her_loads(tmp_path):
    """A stub solver that writes a real loads spreadsheet where the script exports one."""
    from tests.tier1_offline.test_post_products import loads_stating

    source = tmp_path / "loads.txt"
    # DIVIDED BY THE REFERENCE THESE ROWS NAME (`r003`: 10 m2, 1.2 m), as a real export
    # is; since 0.24.0 the post stage refuses a simulation whose export is not.
    source.write_text(loads_stating(area_m2=10.0, chord_m=1.2), encoding="utf-8")
    return StubSolver(
        "import pathlib, sys; "
        "lines = pathlib.Path(sys.argv[1]).read_text().splitlines(); "
        f"text = pathlib.Path({source.as_posix()!r}).read_text(); "
        "[pathlib.Path(lines[i + 1]).write_text(text) "
        "for i, line in enumerate(lines) if line == 'EXPORT_SOLVER_ANALYSIS_SPREADSHEET']"
    )


def test_two_matrices_of_one_workspace_keep_their_own_plan_sweep_and_products(tmp_path):
    """Each matrix's plan, sweep table and products land under post/<its stem>/;
    runs.json stays the one manifest, and a record says which matrix it came from."""
    import json

    from pyflightstream.results import sweep_table

    workspace, first, second = _two_matrices(tmp_path)
    for matrix in (first, second):
        plan = plan_matrix(
            matrix,
            workspace,
            name="camp",
            default_fs_version="26.120",
            recipes=RECIPES,
            recipe_registry={"steady": matrix_recipe},
        )
        assert plan.plan_file == workspace.root / "post" / matrix.stem / "plan.json", (
            f"the plan of {matrix.name} landed at {plan.plan_file}"
        )
        assert plan.plan_file.is_file()
        run_matrix(
            matrix,
            workspace,
            name="camp",
            default_fs_version="26.120",
            recipes=RECIPES,
            assess=converged,
            executor=_writes_her_loads(tmp_path),
            recipe_registry={"steady": matrix_recipe},
        )
    records = workspace.read_manifest()
    assert len(records) == 4, "one manifest holds the points of both matrices"
    assert [record.matrix_stem for record in records] == ["wing_alpha"] * 2 + ["wing_beta"] * 2
    # The sweep of one matrix holds that matrix's points and no other's.
    table = sweep_table(workspace, matrix_stem="wing_alpha")
    assert sorted(set(table["sim_id"].astype(str))) == ["8001", "8002"]
    for stem, sims in (("wing_alpha", {"8001", "8002"}), ("wing_beta", {"8101", "8102"})):
        folder = workspace.root / "post" / stem
        assert not (folder / "campaign_sweep.csv").exists(), f"retired table under {folder}"
        manifest = json.loads((folder / "products.json").read_text(encoding="utf-8"))
        # The settings table spans the matrix and belongs to no one simulation (FR-419).
        per_simulation = [
            entry
            for entry in manifest["products"].values()
            if entry.get("kind") != "settings_codebook"
        ]
        assert {entry["sim_id"] for entry in per_simulation} == sims
    assert not (workspace.root / "post" / "products").exists(), (
        "a matrix run left products in the shared folder"
    )


def test_a_pol_stated_by_two_matrices_of_one_workspace_is_refused_naming_both(tmp_path):
    """A POL names the simulation folder and the run ids of the one manifest, so two
    matrices of one workspace may not state the same one; the refusal names both files."""
    workspace, first, second = _two_matrices(tmp_path)
    second.write_text(first.read_text(encoding="utf-8"), encoding="utf-8")
    with pytest.raises(MatrixError) as caught:
        plan_matrix(
            first,
            workspace,
            name="camp",
            default_fs_version="26.120",
            recipes=RECIPES,
            recipe_registry={"steady": matrix_recipe},
        )
    message = str(caught.value)
    assert "8001" in message and "wing_alpha.fs" in message and "wing_beta.fs" in message, message
    assert workspace.read_manifest() == []
    assert not (workspace.root / "post").exists() or not list(
        (workspace.root / "post").rglob("plan.json")
    ), "a refused plan was still written"


# --- PFS-2005.02: an empty entity selection in an artifact is refused at plan time ---


def _plan_first_matrix(workspace, first):
    return plan_matrix(
        first,
        workspace,
        name="camp",
        default_fs_version="26.120",
        recipes=RECIPES,
        recipe_registry={"steady": matrix_recipe},
    )


def test_an_empty_entity_selection_in_an_artifact_is_refused_at_plan_time(tmp_path):
    """THE DEFECT, measured 2026-09-08 on the base tree: a setup stating
    ``vorticity_drag_boundaries = []`` planned READY on both rows, because the
    reader accepted the list and nothing on a LEGACY row's path read it, and a
    workflow row would have met a refusal about a geometry carrying none of
    no families. The setup is refused by the reader, naming the artifact,
    the key and what the empty list would have disabled. A pproc group now
    states "all" explicitly; an empty member list is refused since 0.26.0.
    """
    workspace, first, _ = _two_matrices(tmp_path)
    pproc = workspace.inputs_dir / "pproc" / "p001.toml"
    setup = workspace.inputs_dir / "setups" / "s002.toml"
    kept = pproc.read_text(encoding="utf-8"), setup.read_text(encoding="utf-8")

    pproc.write_text('[groups]\n"1" = "all"\n', encoding="utf-8")
    plan = _plan_first_matrix(workspace, first)
    assert [point.status for point in plan.points] == [PlanStatus.READY, PlanStatus.READY], (
        "the all selector is every family and plans READY"
    )

    pproc.write_text(kept[0], encoding="utf-8")
    setup.write_text("iterations = 800\nvorticity_drag_boundaries = []\n", encoding="utf-8")
    with pytest.raises(InputArtifactError) as refused:
        _plan_first_matrix(workspace, first)
    message = str(refused.value).replace("\\", "/")
    assert "inputs/setups/s002.toml" in message, message
    assert "vorticity_drag_boundaries" in message, message
    assert "SET_VORTICITY_DRAG_BOUNDARIES" in message, f"the command: {message}"
    assert "FSM-26.120 p.202" in message, f"the manual's sentence: {message}"

    # A nonempty list passes artifact validation. This fixture has no readable
    # geometry inventory, so the native label guard still refuses its reference.
    setup.write_text("iterations = 800\nvorticity_drag_boundaries = ['W']\n", encoding="utf-8")
    pproc.write_text(kept[0], encoding="utf-8")
    with option_context("warning_refusals", True):
        plan = _plan_first_matrix(workspace, first)
    assert len(plan.points) == 2
    assert all(point.status == PlanStatus.BLOCKED for point in plan.points)
    for point in plan.points:
        assert point.error is not None
        assert "unknown mesh boundary label 'W'" in point.error, point.error
        assert "no mesh boundary labels are registered" in point.error, point.error


def test_an_empty_group_is_refused_before_a_campaign_runs(tmp_path):
    """Since 0.26.0 an empty list must be rewritten as the all selector."""
    workspace, first, _ = _two_matrices(tmp_path)
    pproc = workspace.inputs_dir / "pproc" / "p001.toml"
    pproc.write_text('[groups]\n"1" = []\n', encoding="utf-8")
    with pytest.raises(InputArtifactError, match='1 = "all"'):
        _plan_first_matrix(workspace, first)
    pproc.write_text('[groups]\n"1" = "all"\n', encoding="utf-8")
    assert all(
        point.status == PlanStatus.READY for point in _plan_first_matrix(workspace, first).points
    )


def test_an_alias_of_the_reference_reaches_the_polar_table_through_the_record(tmp_path):
    """The author's decision of 2026-09-09, in the home FR-59 moved it to.

    Aliases live in the REFERENCE since 0.15.0 and the record carries
    them, so the products stage, which reads records and never the
    artifacts, resolves a group naming one. ``wing = ["W", "Missing"]`` on
    r003 and ``"1" = "wing"`` on p001 write, byte for byte, the polar of
    ``"1" = "W"`` against a reference declaring none; the member the
    mesh lacks is ignored.
    """
    tables = {}
    for folder, alias_table, group in (
        ("alias", '\n[aliases]\nwing = ["W", "Missing"]\n', '"1" = "wing"'),
        ("plain", "", '"1" = "W"'),
    ):
        workspace, first, _ = _two_matrices(tmp_path / folder)
        reference = workspace.inputs_dir / "references" / "r003.toml"
        reference.write_text(reference.read_text(encoding="utf-8") + alias_table, encoding="utf-8")
        (workspace.inputs_dir / "pproc" / "p001.toml").write_text(
            f"[groups]\n{group}\n", encoding="utf-8"
        )
        run_matrix(
            first,
            workspace,
            name="camp",
            default_fs_version="26.120",
            recipes=RECIPES,
            assess=converged,
            executor=_writes_her_loads(tmp_path),
            recipe_registry={"steady": matrix_recipe},
        )
        records = workspace.read_manifest()
        assert [r.aliases for r in records] == [
            {"wing": ["W", "Missing"]} if folder == "alias" else {}
        ] * 2, "the record carries the reference's aliases"
        # The group file set of each polar, its DIM and its ACOEF file (0.58.0 names them
        # `P<POL>-<GROUP>-<KIND>.csv`, the numbered group `g<NN>`).
        polars = sorted((workspace.root / "post" / "wing_alpha" / "polars").glob("P*-g01-*.csv"))
        assert len(polars) == 4, polars
        tables[folder] = [path.read_bytes() for path in polars]
        # The provenance document carries them too, as it carries the raw
        # lines: a survived mutant of the QA lens of 2026-09-09 dropped the
        # key from the document and the whole suite stayed green.
        import json as _json

        provenance = workspace.root / "post" / "wing_alpha" / "provenance"
        document = _json.loads(next(provenance.glob("*.prov.json")).read_text(encoding="utf-8"))
        (_, activity), *_ = document["activity"].items()
        if folder == "alias":
            assert activity["pyfs:aliases"] == {"wing": ["W", "Missing"]}, activity
        else:
            assert "pyfs:aliases" not in activity, (
                "a run whose reference defines none carries no key"
            )
    assert tables["alias"] == tables["plain"]


def test_the_reference_aliases_reach_the_record(tmp_path):
    """FR-59, the author's decision of 2026-09-10: the aliases move to the REFERENCE.

    The same alias, the same polar and the same record field, declared one
    file over: ``wing = ["W", "Missing"]`` in r003 rather than in s002. A
    boundary name is not a solver setting, and a preset is per condition
    where a reference is per configuration.

    RED on f0032d3: the case takes its aliases from ``setups[...]`` alone
    (``workspace/matrix.py``), so a reference declaring them reaches no
    record, the group resolves to nothing and no polar is written.
    """
    workspace, first, _ = _two_matrices(tmp_path)
    reference = workspace.inputs_dir / "references" / "r003.toml"
    reference.write_text(
        reference.read_text(encoding="utf-8") + '\n[aliases]\nwing = ["W", "Missing"]\n',
        encoding="utf-8",
    )
    (workspace.inputs_dir / "pproc" / "p001.toml").write_text(
        '[groups]\n"1" = "wing"\n', encoding="utf-8"
    )
    run_matrix(
        first,
        workspace,
        name="camp",
        default_fs_version="26.120",
        recipes=RECIPES,
        assess=converged,
        executor=_writes_her_loads(tmp_path),
        recipe_registry={"steady": matrix_recipe},
    )
    records = workspace.read_manifest()
    assert [r.aliases for r in records] == [{"wing": ["W", "Missing"]}] * 2, (
        "the record carries the REFERENCE's aliases"
    )
    polars = sorted((workspace.root / "post" / "wing_alpha" / "polars").glob("P*-g01-ACOEF.csv"))
    assert len(polars) == 2, polars


def test_the_reference_frames_reach_the_case(tmp_path):
    """QA1-1, the severest finding of the lane's quality round.

    Replacing `return [*reference.frames, *kept]` with `return [*kept]`
    left 367 tests green: FR-72 is half the lane's stated intent and
    nothing measured that a frame declared in the reference reaches a run
    at all. The model was tested; the CASE was not.
    """
    # A WORKFLOW row, because a LEGACY row reads no frames and the rule
    # for that is the test below this one.
    matrix = _rotor_matrix(tmp_path)
    workspace = make_library(tmp_path, register_build=("26.120", "C:/fs26120/FlightStream.exe"))
    reference = workspace.inputs_dir / "references" / "r003.toml"
    reference.write_text(
        reference.read_text(encoding="utf-8")
        + '\n[[frames]]\nname = "NAC_PUSH"\norigin = [7.2, 0.0, 0.0]\n',
        encoding="utf-8",
    )
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", PyflightstreamWarning)
        resolved = resolve_matrix(
            matrix, workspace, name="camp", fs_version="26.120", recipes=RECIPES
        )
    frames = resolved.campaign.sims[0].frames
    assert [frame.name for frame in frames] == ["NAC_PUSH"]
    assert frames[0].origin == (7.2, 0.0, 0.0)


def test_a_legacy_row_leaves_the_references_frames_out_and_says_so(tmp_path):
    """The consequence the interface lens named: one legacy row must not block a study.

    A LEGACY row reads no frames. When the table was the SETUP's, refusing
    was right: the row chose that preset. The reference is per
    CONFIGURATION and every row cites it, so refusing would let one legacy
    row block every row of the study. They are dropped for that row, with
    a warning, and the setup's are refused exactly as before.
    """
    workspace, first, _ = _two_matrices(tmp_path)
    reference = workspace.inputs_dir / "references" / "r003.toml"
    reference.write_text(
        reference.read_text(encoding="utf-8")
        + '\n[[frames]]\nname = "NAC_PUSH"\norigin = [7.2, 0.0, 0.0]\n',
        encoding="utf-8",
    )
    with pytest.warns(PyflightstreamWarning, match="LEGACY"):
        resolved = resolve_matrix(
            first, workspace, name="camp", fs_version="26.120", recipes=RECIPES
        )
    assert resolved.campaign.sims[0].frames == []


def test_a_setup_still_stating_frames_is_refused_even_when_the_reference_agrees(tmp_path):
    """QA1-6, one release on: the frames half, now a refusal.

    It warned and let the reference win until 0.15.0 shipped. Nothing
    received that promise, and two files stating one coordinate system is
    exactly the shape the move exists to end, so the preset stating it is
    refused whether or not the reference agrees.
    """
    matrix = _rotor_matrix(tmp_path)
    workspace = make_library(tmp_path, register_build=("26.120", "C:/fs26120/FlightStream.exe"))
    reference = workspace.inputs_dir / "references" / "r003.toml"
    reference.write_text(
        reference.read_text(encoding="utf-8")
        + '\n[[frames]]\nname = "NAC"\norigin = [1.0, 0.0, 0.0]\n',
        encoding="utf-8",
    )
    setup = workspace.inputs_dir / "setups" / "s002.toml"
    setup.write_text(
        setup.read_text(encoding="utf-8")
        + '\n[[frames]]\nname = "NAC"\norigin = [9.0, 0.0, 0.0]\n',
        encoding="utf-8",
    )
    with pytest.raises(PyflightstreamError, match=r"\[frames\].*reference"):
        resolve_matrix(matrix, workspace, name="camp", fs_version="26.120", recipes=RECIPES)
    # AND THE REFERENCE ALONE STILL WORKS, which is what makes the refusal a
    # migration rather than a wall: without this the case above is satisfied
    # by a reader that refuses the frames table wherever it appears.
    setup = workspace.inputs_dir / "setups" / "s002.toml"
    setup.write_text(
        setup.read_text(encoding="utf-8").split("\n[[frames]]")[0] + "\n", encoding="utf-8"
    )
    resolved = resolve_matrix(matrix, workspace, name="camp", fs_version="26.120", recipes=RECIPES)
    frames = resolved.campaign.sims[0].frames
    assert [frame.name for frame in frames] == ["NAC"], "one frame of that name, not two"
    assert frames[0].origin == (1.0, 0.0, 0.0), "the reference's"


def test_a_setup_still_stating_aliases_is_refused_and_the_reference_alone_works(tmp_path):
    """The refusal half of FR-59, measured on the refusal AND on the value.

    A workspace that has not migrated is told where the table belongs and
    stops, rather than planning with two files stating one name. Once the
    preset drops it, the reference's own table is what the record carries,
    which is the second half and the one that makes this a migration.
    """
    workspace, first, _ = _two_matrices(tmp_path)
    reference = workspace.inputs_dir / "references" / "r003.toml"
    reference.write_text(
        reference.read_text(encoding="utf-8") + '\n[aliases]\nwing = ["W"]\n',
        encoding="utf-8",
    )
    (workspace.inputs_dir / "setups" / "s002.toml").write_text(
        'iterations = 800\n\n[aliases]\nwing = ["B"]\n', encoding="utf-8"
    )
    (workspace.inputs_dir / "pproc" / "p001.toml").write_text(
        '[groups]\n"1" = "wing"\n', encoding="utf-8"
    )
    with pytest.raises(PyflightstreamError, match=r"\[aliases\].*reference"):
        run_matrix(
            first,
            workspace,
            name="camp",
            default_fs_version="26.120",
            recipes=RECIPES,
            assess=converged,
            executor=_writes_her_loads(tmp_path),
            recipe_registry={"steady": matrix_recipe},
        )
    (workspace.inputs_dir / "setups" / "s002.toml").write_text(
        "iterations = 800\n", encoding="utf-8"
    )
    run_matrix(
        first,
        workspace,
        name="camp",
        default_fs_version="26.120",
        recipes=RECIPES,
        assess=converged,
        executor=_writes_her_loads(tmp_path),
        recipe_registry={"steady": matrix_recipe},
    )
    records = workspace.read_manifest()
    assert [r.aliases for r in records] == [{"wing": ["W"]}] * 2, "the reference's table"


# --- PFS-2015.04: the reductions reach the products through the workflow --------


def _rotor_matrix(tmp_path):
    """One rotor row of the workflow fixture at the loads fixture's condition."""
    header, rule, row, *_ = (
        (FIXTURES / "workflow_rotor_matrix.fs").read_text(encoding="utf-8").splitlines()
    )
    row = row.replace("TASmps:30.0, REmi:1.20,", "MACH:0.2, REmi:11.77,").replace(
        "| 0.0            |", "| -2.0           |"
    )
    assert "MACH:0.2" in row and "-2.0" in row, row
    matrix = tmp_path / "rotor_products.fs"
    matrix.write_text("\n".join((header, rule, row)) + "\n", encoding="utf-8")
    return matrix


def test_a_rotor_row_run_through_the_workflow_leaves_its_reductions_beside_the_plots(
    tmp_path,
):
    """PFS-2015.04 end to end: the row states its clock, its blades and its export
    window; the run record carries the windows resolved from them; the products
    stage the run leaves writes the three reductions beside the plots table."""
    import json

    import pyflightstream.post  # noqa: F401  (registers the products stage)
    from tests.tier1_offline.test_post_products import SLOADS, _plots_export, loads_stating

    # The export is divided by the reference this row names (`r003`), as a real one is.
    LOADS = loads_stating(area_m2=10.0, chord_m=1.2)  # noqa: N806

    # Every export the script names is written, the three the products
    # stage reads as real tables: a sectional export it cannot read costs
    # the simulation every later product, the plots table among them.
    plots_source = tmp_path / "plots_export.txt"
    plots_source.write_text(_plots_export(720), encoding="utf-8")
    writes_every_export = (
        "import pathlib, sys; "
        "lines = pathlib.Path(sys.argv[1]).read_text().splitlines(); "
        "LOADS = " + repr(LOADS) + "; SLOADS = " + repr(SLOADS) + "; "
        # READ FROM A FILE: 720 steps of history no longer fit a command line.
        f"PLOTS = pathlib.Path({plots_source.as_posix()!r}).read_text(); "
        "exports = {'EXPORT_SOLVER_ANALYSIS_SPREADSHEET': LOADS, "
        "'EXPORT_SURFACE_SECTIONAL_LOADS': SLOADS, "
        f"'EXPORT_SOLVER_ANALYSIS_VTK': {STUB_VTK!r}, "
        f"'EXPORT_SOLVER_ANALYSIS_TECPLOT': {STUB_NATIVE_TECPLOT!r}, "
        "'UNSTEADY_SOLVER_EXPORT_PLOTS': PLOTS}; "
        "[pathlib.Path(lines[i + 1]).write_text(exports.get(line, 'x')) "
        "for i, line in enumerate(lines[:-1]) "
        # SAVE_PLOT_TO_FILE too: an unsteady point saves the residual and load plots
        # after its march since 0.28.0 (G26, RPT-076), as the real solver writes them.
        "if line.startswith(('EXPORT_', 'SAVEAS', 'UNSTEADY_SOLVER_EXPORT_PLOTS', "
        "'SAVE_PLOT_TO_FILE'))]"
    )
    workspace = make_library(tmp_path, register_build=("26.120", "C:/fs26120/FlightStream.exe"))
    (workspace.inputs_dir / "pproc" / "p001.toml").write_text(
        '[groups]\n"1" = "all"\n', encoding="utf-8"
    )
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", PyflightstreamWarning)
        records = run_matrix(
            _rotor_matrix(tmp_path),
            workspace,
            name="rotor",
            recipes={},
            recipe_registry=workflow_registry(),
            assess=converged,
            executor=StubSolver(writes_every_export),
        )
    (record,) = records
    assert record.status == RunStatus.CONVERGED, record.error
    plan = getattr(record, "reductions", None)
    assert plan is not None, "the run record carries no reduction windows"
    assert plan["time_average"]["windows"] == [[596, 720]]
    # The migrated row states one quarter revolution for every averaged product.
    assert plan["per_blade"]["windows"] == [[596, 720]] and plan["blades"] == 4
    assert plan["per_blade"]["windows"][0][1] == 720, "the window must end at the run"
    reread = workspace.read_manifest()[0]
    assert reread.reductions == plan, "the windows round-trip through the manifest"

    tree = workspace.root / "post" / "rotor_products"
    # NO PER-BLADE FILE since 0.24.0, and a named skip below: this row states its
    # rotor with flat keys and cites no rotor block, so nothing says which families
    # are its blades. The file it used to get was one row of the TOTAL's average
    # under the per-blade name.
    # 0.31.0 (P0310-G2-PER-REV, the owner's requirement P1 of 2026-09-29): an
    # unsteady rotor point also leaves its per-revolution table.
    # The time_average table is retired since 0.58.0: the folders hold the history and the
    # two reductions, and the polar carries the window average.
    assert sorted(p.name for p in (tree / "reductions").iterdir()) == [
        "M200RE1177AL-020_per_revolution.csv",
        "M200RE1177AL-020_phase_locked.csv",
    ]
    assert sorted(p.name for p in (tree / "time_history").iterdir()) == [
        "M200RE1177AL-020_plots.csv"
    ]
    assert not list(tree.rglob("*_time_average.csv"))
    manifest = json.loads((tree / "products.json").read_text(encoding="utf-8"))
    uns_avg = manifest["products"]["polars/FAM-ACOEF-P7001.csv"]
    assert uns_avg["windows"] == {"M200RE1177AL-020": [596, 720]}
    # The stub above writes the literal 'x' for every export it has no
    # fixture for, the probe points among them, so the probe table of
    # this point is a recorded SKIP naming the file (FR-87). It is a skip
    # and not the stage's refusal on purpose: the reductions beside it
    # are written, which is what the four files above say.
    # The rotor table and the axes block of the unsteady polar are retired since 0.58.0 (the
    # frames W, S and B are columns of every ACOEF file), so neither is a skip any more.
    assert sorted(manifest["skipped"]) == [
        # 0.25.0 B05, named again in 0.58.0 (065def287): rotors that cannot be planned
        # say so (the rotor table's polars/7001#rotor_tables until 0.57.0); the post of
        # this run reads no matrix row for the simulation, so no rotor group is written.
        "polars/P7001#rotors",
        # 0.31.0 (P0310-G2-PER-REV): the run's last revolution is partial, and the
        # per-revolution table says so rather than averaging it.
        "reductions/M200RE1177AL-020_per_revolution.csv#partial",
        # 0.58.0: a point with a _cp.txt output gets sections/<point>_cp.csv; the stub writes
        # the literal x there, so the table is a recorded skip naming the file.
        "sections/M200RE1177AL-020_cp.csv",
        # NO `sections/..#distributions`, which this list pinned from 0.25.0 F07
        # until 0.27.0: this row's pproc declares no distribution, so its script
        # created none and its record says so with the empty layout. There is
        # nothing to split, and the skip that stood here advised a new run that
        # would have recorded nothing more.
    ]
    # 0.25.0 F01: this row's artifact declares no [[probes]], and an unsteady
    # point no longer takes the probe-points route, so no probes table is owed
    # and none is named. A point that DOES declare probes and gets no history
    # is skipped with its reason (test_f01_probe_source.py).


# --- PFS-2033.02: the run record carries the raw commands, and so does the provenance ---


def test_the_record_and_the_provenance_carry_the_raw_commands_of_the_setup(tmp_path):
    """RED on aff689e: the setup with the table is refused before any point runs.
    Over the tier-3 setup study on a stub solver: row 2004 states s008, the tour
    preset plus one raw line before init (the row prepared for the author's seat),
    and its record and provenance carry that line while rows 2001 to 2003 carry
    none. A LEGACY row is refused the table (QA-4 of REL-0140), so the registry
    fixture's rows, all LEGACY, are not the ones to read it back from."""
    import json

    from pyflightstream.post.products import write_campaign_products
    from pyflightstream.workspace import CampaignWorkspace, RunRecord

    tier3 = Path(__file__).resolve().parents[1] / "tier3_licensed"
    root = tmp_path / "ws"
    shutil.copytree(
        tier3 / "inputs", root / "inputs", ignore=shutil.ignore_patterns("*.local.toml")
    )
    shutil.copy(tier3 / "matriz_setup.fs", root / "matriz_setup.fs")
    # The stand-in solver writes the loads spreadsheet and the saved simulation
    # alone, so the study's pproc keeps its groups and switches off every
    # export that can be (the saved simulation cannot, since 0.27.0).
    (root / "inputs" / "pproc" / "p002.toml").write_text(
        '[groups]\n"1" = "Wing"\n\n[exports]\ntecplot = false\n'
        "sections = false\nsectional_loads = false\nprobes = false\nplots = false\nlog = false\n",
        encoding="utf-8",
    )
    workspace = CampaignWorkspace(root)
    run_matrix(
        root / "matriz_setup.fs",
        workspace,
        name="matriz_setup",
        default_fs_version="26.120",
        recipes={},
        assess=converged,
        executor=StubSolver(WRITES_LOADS_AND_THE_SIMULATION),
        recipe_registry=workflow_registry(),
    )
    by_sim = {}
    for record in workspace.read_manifest():
        by_sim.setdefault(record.sim_id, []).append(record)
    assert set(by_sim) == {"2001", "2002", "2003", "2004"}, sorted(by_sim)
    assert "raw_commands" in RunRecord.model_fields
    # `source` joined the record at 0.15.0 (FR-67), and it answers ONE
    # question for all three origins a line can have: a setup's id, the word
    # `matrix` for a line written in the row's own RAW cell, or
    # `<path>:<line>` for a line read out of a raw file. A preset's line
    # carries its setup id in both fields, which is the shape a reader of
    # the older record already expects, plus the field that now answers
    # uniformly.
    expected = [
        {
            "command": "SOLVER_SET_ITERATIONS 350",
            "before": "init",
            "setup": "s008",
            "source": "s008",
        }
    ]
    carried = [e.model_dump(mode="json") for e in by_sim["2004"][0].raw_commands]
    assert carried == expected, carried
    assert all(r.raw_commands == [] for sim, rs in by_sim.items() if sim != "2004" for r in rs)
    write_campaign_products(workspace, matrix_stem="matriz_setup", overwrite=True)
    provenance = workspace.root / "post" / "matriz_setup" / "provenance"
    document = json.loads(next(provenance.glob("*2004*.prov.json")).read_text(encoding="utf-8"))
    (_, activity), *_ = document["activity"].items()
    assert activity["pyfs:raw_commands"] == expected, activity
    other = json.loads(next(provenance.glob("*2001*.prov.json")).read_text(encoding="utf-8"))
    (_, activity), *_ = other["activity"].items()
    assert "pyfs:raw_commands" not in activity, "a run that carried no raw line carries no key"


# --- FR-99, GOAL-019 item 8: submission by platform detection -----------------


HPC_PROFILE = """\
application_id = "flightstream"

[descriptor]
format = "yaml"
name = "submit.yaml"

[descriptor.fields]
ApplicationId = "{application_id}"
job_name      = "FTS{sim}"
master_file   = "{script_path}"
walltime      = "{walltime}"
workdir       = "{work_dir}"
ncpus         = "{ncpus}"
version       = "{fs_build}"

[submit]
command = ["esub", "{descriptor_path}"]

[defaults]
walltime = 28800
"""


def _with_hpc_profile(tmp_path, text=HPC_PROFILE):
    directory = tmp_path / "inputs" / "hpc"
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "h001.toml").write_text(text, encoding="utf-8")
    return tmp_path / "inputs"


def test_a_local_flag_keeps_a_profiled_cluster_run_on_this_machine(monkeypatch, tmp_path):
    """`pyfs-matrix run --local` (0.27.0): the cluster is not asked, and every record says so.

    A Linux machine with a profile submits (FR-99). Asked to stay local, the
    run never consults the cluster seam, builds the local executor the way
    Windows does, and each point's executor entry carries ``forced_local``.
    """
    from pyflightstream.run import matrix as matrix_module

    workspace, matrix = _steady_sweep_matrix(tmp_path)
    directory = workspace.inputs_dir / "hpc"
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "h001.toml").write_text(HPC_PROFILE, encoding="utf-8")
    monkeypatch.setattr(matrix_module, "on_a_cluster", lambda: True)

    def never(*args, **kwargs):
        raise AssertionError("the cluster seam was consulted under --local")

    monkeypatch.setattr(matrix_module, "_cluster_executor", never)
    built = {}

    def local_executor(fs_exe, hidden=True, *, forced_local=False):
        built["forced_local"] = forced_local
        stub = StubSolver(WRITES_EVERY_EXPORT)
        stub.forced_local = forced_local
        return stub

    monkeypatch.setattr(matrix_module, "LocalExecutor", local_executor)
    records = run_matrix(
        matrix,
        workspace,
        name="cluster",
        default_fs_version="26.120",
        recipes=RECIPES,
        recipe_registry=workflow_registry(),
        assess=converged,
        local=True,
    )
    assert built == {"forced_local": True}
    assert records and all(
        r.executor is not None and r.executor.get("forced_local") is True for r in records
    )
    assert all(r.executor["class_name"] == "StubSolver" for r in records)


def test_a_local_flag_reaches_the_executor_of_every_build(monkeypatch, tmp_path):
    """Two rows on two installations under --local: both executors carry the flag.

    The QA read of d97aac1 measured the secondary-build constructor
    (`executor_for`) untested: dropping `forced_local=local` there left the
    single-installation regression green. Here the second row names its own
    build, so the campaign builds two executors, and every reread record's
    executor entry must say `forced_local`.
    """
    from pyflightstream.run import matrix as matrix_module

    workspace = make_library(tmp_path)
    register(workspace, "26.120", "C:/fs26120/FlightStream.exe")
    register(workspace, "26.123", "C:/fs26123/FlightStream.exe", version="26.123")
    row = (
        "700{n} | TestWing | MIXED | 3.10 | 0.0890 | AL | 0.0 | r003 | s002 | e001 | 003 "
        "| {build} |  0 | 1 | FSM_FILE:wing_clean / OUTPUTS: loads_{{point}}.txt"
    )
    matrix = write_matrix(
        tmp_path / "two_builds.fs",
        [row.format(n=1, build="26.120"), row.format(n=2, build="26.123")],
    )
    # A cluster WITH a profile, so the switch really kept the run here: without
    # one the run was local anyway and nothing is forced (the opening round).
    directory = workspace.inputs_dir / "hpc"
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "h001.toml").write_text(HPC_PROFILE, encoding="utf-8")
    monkeypatch.setattr(matrix_module, "on_a_cluster", lambda: True)
    built = []

    def local_executor(fs_exe, hidden=True, *, forced_local=False):
        built.append((str(fs_exe), forced_local))
        stub = StubSolver(WRITES_EVERY_EXPORT)
        stub.forced_local = forced_local
        return stub

    monkeypatch.setattr(matrix_module, "LocalExecutor", local_executor)
    records = run_matrix(
        matrix,
        workspace,
        name="two",
        default_fs_version="26.120",
        recipes=RECIPES,
        recipe_registry=workflow_registry(),
        assess=converged,
        local=True,
    )
    exes = {exe for exe, _ in built}
    assert {"C:\\fs26120\\FlightStream.exe", "C:\\fs26123\\FlightStream.exe"} <= {
        e.replace("/", "\\") for e in exes
    }, built
    assert all(flag is True for _, flag in built), built
    reread = workspace.read_manifest()
    assert len(records) == 2 and len(reread) == 2
    assert all(r.executor is not None and r.executor.get("forced_local") is True for r in reread)


def test_a_local_flag_beside_a_submitting_executor_is_refused(tmp_path):
    """The two say opposite things about the same run, so neither wins silently."""
    from pyflightstream.run import ExecutorConfigurationError, SubmittingExecutor
    from pyflightstream.workspace.inputs import read_hpc_profile

    workspace, matrix = _steady_sweep_matrix(tmp_path)
    profile = read_hpc_profile(_with_hpc_profile(tmp_path) / "hpc" / "h001.toml")
    with pytest.raises(ExecutorConfigurationError, match="local=True"):
        run_matrix(
            matrix,
            workspace,
            name="cluster",
            default_fs_version="26.120",
            recipes=RECIPES,
            recipe_registry=workflow_registry(),
            assess=converged,
            executor=SubmittingExecutor(profile, values={"fs_build": "26.120"}, submit=False),
            local=True,
        )


class _SchedulerAdapter(StubSolver):
    """A caller's own scheduler executor: the Submitting PROTOCOL, not the class.

    The campaign runner recognises a submitting executor by the protocol, so
    an adapter that implements it without inheriting SubmittingExecutor is
    one it would submit through; the local refusal has to see it too.
    """

    calls = 0

    def run_script(self, *args, **kwargs):
        self.calls += 1
        return super().run_script(*args, **kwargs)

    def bind_point(self, values, *, replace=False):
        self.bound = dict(values)

    def submission_record(self):
        return None


def test_a_local_flag_refuses_any_executor_that_submits_not_only_the_class(tmp_path):
    """The opening round of 0.27.0: `local=True` was checked against the concrete class.

    A caller's scheduler adapter implementing the Submitting protocol passed
    the refusal and could submit under `local=True`. The refusal asks the
    question the runner asks, before any point runs.
    """
    from pyflightstream.run import ExecutorConfigurationError, Submitting

    workspace, matrix = _steady_sweep_matrix(tmp_path)
    adapter = _SchedulerAdapter(WRITES_EVERY_EXPORT)
    assert isinstance(adapter, Submitting)
    with pytest.raises(ExecutorConfigurationError, match="local=True"):
        run_matrix(
            matrix,
            workspace,
            name="adapter",
            default_fs_version="26.120",
            recipes=RECIPES,
            recipe_registry=workflow_registry(),
            assess=converged,
            executor=adapter,
            local=True,
        )
    assert adapter.calls == 0, "a point ran before the refusal"


@pytest.mark.parametrize(
    "cluster,profile", [(False, True), (True, False)], ids=["windows", "no-profile"]
)
def test_a_local_flag_that_changed_no_routing_records_nothing(
    monkeypatch, tmp_path, cluster, profile
):
    """`forced_local` is the switch's measured effect, not the request.

    The record's contract is that the key appears only on a point the switch
    kept on a machine that would otherwise have submitted. On Windows, or on
    a Linux box with no profile, the run was local anyway, so nothing was
    forced and the record says nothing.
    """
    from pyflightstream.run import matrix as matrix_module

    workspace, matrix = _steady_sweep_matrix(tmp_path)
    if profile:
        directory = workspace.inputs_dir / "hpc"
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "h001.toml").write_text(HPC_PROFILE, encoding="utf-8")
    monkeypatch.setattr(matrix_module, "on_a_cluster", lambda: cluster)
    built = []

    def local_executor(fs_exe, hidden=True, *, forced_local=False):
        built.append(forced_local)
        stub = StubSolver(WRITES_EVERY_EXPORT)
        stub.forced_local = forced_local
        return stub

    monkeypatch.setattr(matrix_module, "LocalExecutor", local_executor)
    records = run_matrix(
        matrix,
        workspace,
        name="nothing-forced",
        default_fs_version="26.120",
        recipes=RECIPES,
        recipe_registry=workflow_registry(),
        assess=converged,
        local=True,
    )
    assert built and not any(built), built
    assert records and all(
        r.executor is not None and "forced_local" not in r.executor for r in records
    )


def test_a_local_flag_beside_a_supplied_local_executor_records_nothing(monkeypatch, tmp_path):
    """A caller who supplies the executor chose the route; the switch forced nothing.

    Pinned so the meaning stays one: the supplied executor is used as given,
    never mutated, and its records carry no `forced_local`.
    """
    from pyflightstream.run import matrix as matrix_module

    workspace, matrix = _steady_sweep_matrix(tmp_path)
    directory = workspace.inputs_dir / "hpc"
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "h001.toml").write_text(HPC_PROFILE, encoding="utf-8")
    monkeypatch.setattr(matrix_module, "on_a_cluster", lambda: True)
    supplied = StubSolver(WRITES_EVERY_EXPORT)
    records = run_matrix(
        matrix,
        workspace,
        name="supplied",
        default_fs_version="26.120",
        recipes=RECIPES,
        recipe_registry=workflow_registry(),
        assess=converged,
        executor=supplied,
        local=True,
    )
    assert not getattr(supplied, "forced_local", False)
    assert records and all(
        r.executor is not None and "forced_local" not in r.executor for r in records
    )


def test_the_local_executor_takes_forced_local_by_name_only(tmp_path):
    """`LocalExecutor(exe, False, True)` would say two unrelated things with no names."""
    from pyflightstream.run import LocalExecutor

    exe = tmp_path / "FlightStream.exe"
    exe.write_bytes(b"")
    assert LocalExecutor(exe, False, forced_local=True).forced_local is True
    with pytest.raises(TypeError):
        LocalExecutor(exe, False, True)  # type: ignore[misc]


def test_goal019_hpc_the_profile_is_resolved_by_platform_and_not_by_a_cell(tmp_path):
    """Her decision of 2026-09-12: the code sees Linux and that is the cluster.

    NO ROW CITES THE PROFILE. The same matrix, unchanged in every cell,
    runs locally on Windows and submits on Linux, which is the
    predecessor's own shape: its run branch asks `is_linux()` and nothing
    else, and no cell of her matrix has ever selected the cluster.
    """
    from pyflightstream.run import on_a_cluster
    from pyflightstream.workspace.inputs import resolve_hpc_profile

    inputs = _with_hpc_profile(tmp_path)
    profile = resolve_hpc_profile(inputs)
    assert profile is not None and profile.application_id == "flightstream"
    assert isinstance(on_a_cluster(), bool), "the platform answers yes or no, never maybe"


def test_goal019_hpc_two_profiles_and_no_selector_are_refused(tmp_path):
    """Guessing spends a queue, so a workspace that cannot say is refused."""
    import pytest

    from pyflightstream.exceptions import InputArtifactError
    from pyflightstream.workspace.inputs import resolve_hpc_profile

    inputs = _with_hpc_profile(tmp_path)
    (inputs / "hpc" / "h002.toml").write_text(HPC_PROFILE, encoding="utf-8")
    with pytest.raises(InputArtifactError, match="nothing says which cluster"):
        resolve_hpc_profile(inputs)


def test_goal019_hpc_no_profile_at_all_is_not_an_error(tmp_path):
    """A workspace that never goes to a cluster carries no profile and is fine."""
    from pyflightstream.workspace.inputs import resolve_hpc_profile

    (tmp_path / "inputs").mkdir()
    assert resolve_hpc_profile(tmp_path / "inputs") is None


def test_goal019_hpc_the_descriptor_is_what_the_draft_asserts(tmp_path):
    """`pfs0170-unix-draft/expected/submit.yaml`, rendered rather than pasted.

    THE SOURCE TYPE DECIDES THE QUOTING, not the text. A build identifier
    is `26.123`, which reads as a float and is not one: unquoted, the
    scheduler is handed 26.123 and may hand back 26.12.
    """
    from pyflightstream.run import render_descriptor
    from pyflightstream.workspace.inputs import resolve_hpc_profile

    profile = resolve_hpc_profile(_with_hpc_profile(tmp_path))
    rendered = render_descriptor(
        profile,
        {
            "application_id": profile.application_id,
            "sim": "0001",
            "script_path": "/scratch/u/sims/sim_0001/POLAR-0001.txt",
            "work_dir": "/scratch/u/sims/sim_0001",
            "fs_build": "26.123",
            "walltime": 7200,
            "ncpus": 48,
        },
    )
    assert rendered.splitlines() == [
        'ApplicationId: "flightstream"',
        'job_name: "FTS0001"',
        'master_file: "/scratch/u/sims/sim_0001/POLAR-0001.txt"',
        "walltime: 7200",
        'workdir: "/scratch/u/sims/sim_0001"',
        "ncpus: 48",
        'version: "26.123"',
    ], rendered


def test_goal019_hpc_the_descriptor_is_written_even_when_it_is_not_submitted(tmp_path):
    """The predecessor's shape, and it is worth keeping.

    A descriptor you can read without spending anything is how the profile
    gets checked. The switch gates the CALL alone.
    """
    from pyflightstream.run import SubmittingExecutor
    from pyflightstream.workspace.inputs import resolve_hpc_profile

    profile = resolve_hpc_profile(_with_hpc_profile(tmp_path))
    workdir = tmp_path / "sim"
    workdir.mkdir()
    executor = SubmittingExecutor(
        profile,
        values={"sim": "0001", "fs_build": "26.123", "walltime": 7200, "ncpus": 8},
        submit=False,
    )
    result = executor.run_script(workdir / "POLAR-0001.txt", workdir)
    written = workdir / "submit.yaml"
    assert written.is_file(), "no descriptor was written, so nothing can be checked"
    assert 'ApplicationId: "flightstream"' in written.read_text(encoding="utf-8")
    assert result.argv[0] == "esub", result.argv
    assert executor.descriptor_path == written


def test_goal019_hpc_a_field_the_run_cannot_supply_is_refused_naming_it(tmp_path):
    """A blank where a job name goes is a job the scheduler names for you."""
    import pytest

    from pyflightstream.exceptions import CampaignConfigError
    from pyflightstream.run import render_descriptor
    from pyflightstream.workspace.inputs import resolve_hpc_profile

    text = HPC_PROFILE.replace('version       = "{fs_build}"', 'account       = "{billing_code}"')
    profile = resolve_hpc_profile(_with_hpc_profile(tmp_path, text))
    # EVERY OTHER FIELD SUPPLIED, so the one the profile invented is the one
    # the refusal names. The first missing field is what fires, which is
    # right, and a test that leaves three missing proves only that one of
    # them did.
    with pytest.raises(CampaignConfigError, match="billing_code"):
        render_descriptor(
            profile,
            {
                "application_id": "flightstream",
                "sim": "1",
                "script_path": "/s/x.txt",
                "work_dir": "/s",
                "walltime": 7200,
                "ncpus": 8,
            },
        )


def test_goal019_the_builder_defaults_cold_and_warm_is_explicit(tmp_path):
    """The public builder defaults cold; explicit cold=False warms only later points."""
    from pyflightstream.cases import SimCase, SweepAxis
    from pyflightstream.cases.workflows import build_steady_sweep
    from pyflightstream.script import Script

    points = [
        SimCase(
            sim_id="5001",
            aircraft="WB",
            recipe="steady",
            sweep=SweepAxis(type="alpha", values=[alpha]),
            point={"alpha": alpha, "beta": 0.0},
            outputs=[f"loads_a{alpha:+05.1f}.txt"],
            variables={"VELOCITY": "68.058"},
        )
        for alpha in (-2.0, 0.0, 2.0)
    ]
    script = Script(version="26.123")
    build_steady_sweep(points, script)
    text = script.render()
    segments = text.split("START_SOLVER")
    assert len(segments) == 4
    assert all(segment.count("CLEAR_SOLUTION") == 1 for segment in segments[:3])
    warm = Script(version="26.123")
    build_steady_sweep(points, warm, cold=False)
    warm_segments = warm.render().split("START_SOLVER")
    assert all("CLEAR_SOLUTION" not in segment for segment in warm_segments)


def test_goal019_hpc_the_run_path_reaches_the_cluster_branch(monkeypatch, tmp_path):
    """FR-99, and it was dead code until 2026-09-13.

    `on_a_cluster`, the profile reader and the submitting executor all
    existed, the release note announced them in the present tense, and
    `run_matrix` built a LocalExecutor unconditionally: opening the study
    on a cluster ran it locally on the login node, which is the exact
    failure `on_a_cluster`'s own comment says it exists to prevent. All
    five review lenses found it independently.

    This asserts the BRANCH, not the scheduler: what a cluster run must
    not do is build a local executor.
    """
    from pyflightstream.run import LocalExecutor, SubmittingExecutor
    from pyflightstream.run import matrix as matrix_module

    workspace, matrix = _steady_sweep_matrix(tmp_path)
    directory = workspace.inputs_dir / "hpc"
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "h001.toml").write_text(
        'application_id = "flightstream"\n'
        "[descriptor]\n"
        'format = "yaml"\n'
        "[descriptor.fields]\n"
        'ApplicationId = "{application_id}"\n'
        'job_name = "FTS{sim}"\n'
        'master_file = "{script_path}"\n'
        "[submit]\n"
        'command = ["esub", "{descriptor_path}"]\n',
        encoding="utf-8",
    )
    resolved = matrix_module.resolve_matrix(
        matrix, workspace, name="cluster", fs_version="26.120", recipes=RECIPES
    )

    monkeypatch.setattr(matrix_module, "on_a_cluster", lambda: False)
    assert matrix_module._cluster_executor(workspace, resolved) is None, (
        "a machine that is not a cluster must run locally"
    )

    monkeypatch.setattr(matrix_module, "on_a_cluster", lambda: True)
    chosen = matrix_module._cluster_executor(workspace, resolved)
    assert isinstance(chosen, SubmittingExecutor), (
        "on a cluster with a profile the run path still builds a local executor, so "
        "the whole submission capability is unreachable"
    )
    assert not isinstance(chosen, LocalExecutor)


def test_goal019_hpc_a_linux_box_with_no_profile_still_runs_locally(monkeypatch, tmp_path):
    """The control, and it is deliberate rather than an oversight.

    Not every Linux machine is a cluster. A study that never wrote a
    profile is saying it does not submit, and refusing there would break
    every developer running this suite on Linux.
    """
    from pyflightstream.run import matrix as matrix_module

    workspace, matrix = _steady_sweep_matrix(tmp_path)
    resolved = matrix_module.resolve_matrix(
        matrix, workspace, name="cluster", fs_version="26.120", recipes=RECIPES
    )
    monkeypatch.setattr(matrix_module, "on_a_cluster", lambda: True)
    assert matrix_module._cluster_executor(workspace, resolved) is None


def test_goal019_hpc_a_submitted_point_is_recorded_and_not_assessed(tmp_path):
    """A SUBMITTED point has no outputs yet, so nothing may read them.

    The eighth status was unproducible until this landed: nothing in the
    package assigned it, so a persisted enum carried a value no run could
    write. A collection here would find nothing and call it an incomplete
    output; an assessment would read a log that does not exist.
    """
    from pyflightstream.run import SubmittingExecutor
    from pyflightstream.workspace import RunStatus
    from pyflightstream.workspace.inputs import read_hpc_profile

    workspace, matrix = _steady_sweep_matrix(tmp_path)
    directory = workspace.inputs_dir / "hpc"
    directory.mkdir(parents=True, exist_ok=True)
    profile_path = directory / "h001.toml"
    profile_path.write_text(
        'application_id = "flightstream"\n'
        "[descriptor]\n"
        'format = "yaml"\n'
        'name = "submit.yaml"\n'
        "[descriptor.fields]\n"
        'ApplicationId = "{application_id}"\n'
        'job_name = "FTS{sim}"\n'
        'master_file = "{script_path}"\n'
        "[submit]\n"
        'command = ["esub", "{descriptor_path}"]\n',
        encoding="utf-8",
    )
    records = run_matrix(
        matrix,
        workspace,
        name="cluster",
        default_fs_version="26.120",
        recipes=RECIPES,
        recipe_registry=workflow_registry(),
        assess=converged,
        # `submit=False` writes the descriptor and does not call the
        # scheduler, which is the switch the predecessor spells `esub`.
        # The RECORD is the same either way, and the record is the subject.
        executor=SubmittingExecutor(
            read_hpc_profile(profile_path), values={"fs_build": "26.120"}, submit=False
        ),
    )
    record = records[0]
    assert record.status is RunStatus.SUBMITTED, record.status
    assert record.outputs == [], "a queued point has no outputs to name"
    assert record.wall_time_s is None, "a queued point has no wall time of its own"
    assert record.submission, "nothing says where the job went"
    assert record.submission["application_id"] == "flightstream"
    assert record.submission["submitted"] is False
    assert Path(record.submission["descriptor"]).name == "submit.yaml"


def test_goal019_watchdog_a_restart_this_release_cannot_run_is_refused_by_name(tmp_path):
    """FR-96, and the refusal it asserted is GONE at 0.18.0: the premise expired.

    THIS TEST ASSERTED A RELEASE THAT HAS PASSED. At 0.17.0 the parser was
    built and the continuation was not, so a row stating RESTART was refused
    by name; the key had been registered and read by nothing, so a user who
    reached a WALLTIME_REACHED record and wrote the continuation the release
    told them to write had it validated, planned READY, and re-marched the
    whole time history from step one.

    0.18.0 BUILDS THE CONTINUATION, on the owner's measurement that the
    solver resumes an unsteady march from a saved file. So the assertion is
    rewritten rather than deleted, and it now holds the refusal that
    REPLACED it: a row that states RESTART with no recorded run to continue
    is still refused, and the message still names what to do, because the
    thing the old refusal protected against, spending a seat re-marching a
    finished history, is still worth protecting against.
    """
    import pytest

    from pyflightstream.cases import CampaignConfigError, SimCase, SweepAxis
    from pyflightstream.cases.workflows import workflow_registry as registry
    from pyflightstream.script import Script

    case = SimCase(
        sim_id="9001",
        aircraft="TestWing",
        recipe="unsteady",
        sweep=SweepAxis(type="alpha", values=[0.0]),
        point={"alpha": 0.0},
        outputs=["loads_AL+000.txt"],
        variables={
            "WORKFLOW": "unsteady",
            "VELOCITY": "30.0",
            "DELTA_TIME": "0.01",
            "TIME_ITERATIONS": "4",
            "RESTART": "{ADDITIONAL_ITERS=120}",
        },
    )
    with pytest.raises(
        CampaignConfigError, match="nothing resolved the run it continues"
    ) as raised:
        registry()["unsteady"](case, Script(version="26.123"))
    message = str(raised.value)
    assert "recorded run that STOPPED" in message, message
    assert "ADDITIONAL_ITERS" in message


def test_goal019_hpc_the_descriptor_asks_for_the_processors_the_solver_uses(tmp_path):
    """FR-93 is one number, and the descriptor reopened the gap it closes.

    FOUND BY THE ARCHITECT LENS, round two. The descriptor's processor
    count was resolved with no setup fallback while the SCRIPT's count
    falls back, so a row that states no NCPUS column, which is EVERY
    upgraded row, would have asked the scheduler for an empty field and
    solved on the setup's eight. FR-93's own evidence sentence is a job
    reserving forty-eight processors and solving on eight; this made it
    true in the other direction.
    """
    from pyflightstream.cases import SimCase, SweepAxis
    from pyflightstream.run import SubmittingExecutor, bind_submission_values
    from pyflightstream.workspace.inputs import read_hpc_profile

    profile_path = tmp_path / "h001.toml"
    profile_path.write_text(
        'application_id = "flightstream"\n'
        "[descriptor]\n"
        'format = "yaml"\n'
        "[descriptor.fields]\n"
        'ApplicationId = "{application_id}"\n'
        'ncpus = "{ncpus}"\n'
        "[submit]\n"
        'command = ["esub", "{descriptor_path}"]\n',
        encoding="utf-8",
    )
    executor = SubmittingExecutor(read_hpc_profile(profile_path), values={})
    case = SimCase(
        sim_id="5001",
        aircraft="WB",
        recipe="steady",
        sweep=SweepAxis(type="alpha", values=[0.0]),
        point={"alpha": 0.0},
        outputs=["loads_AL+000.txt"],
        variables={"VELOCITY": "68.058"},
        solver={"max_threads": 8},
    )
    bind_submission_values(executor, case, case)
    assert executor.values["ncpus"] == 8, (
        f"the descriptor would ask for {executor.values.get('ncpus')!r} while the script "
        "sets the solver to 8"
    )

    # And the row's own column still wins over the setup, which is the
    # direction the column exists for.
    stated = case.model_copy(update={"variables": {"VELOCITY": "68.058", "NCPUS": "48"}})
    bind_submission_values(executor, stated, stated)
    assert executor.values["ncpus"] == 48


def test_goal019_hpc_a_value_nothing_can_resolve_is_omitted_not_emptied(tmp_path):
    """An absent key is a message; an empty scheduler field is not.

    `render_descriptor` refuses a field it cannot fill and names it. A
    written empty string passes that refusal and reaches the scheduler.
    """
    from pyflightstream.cases import SimCase, SweepAxis
    from pyflightstream.run import SubmittingExecutor, bind_submission_values
    from pyflightstream.workspace.inputs import read_hpc_profile

    profile_path = tmp_path / "h001.toml"
    profile_path.write_text(
        'application_id = "flightstream"\n'
        "[descriptor]\n"
        'format = "yaml"\n'
        "[descriptor.fields]\n"
        'ApplicationId = "{application_id}"\n'
        "[submit]\n"
        'command = ["esub", "{descriptor_path}"]\n',
        encoding="utf-8",
    )
    executor = SubmittingExecutor(read_hpc_profile(profile_path), values={})
    case = SimCase(
        sim_id="5001",
        aircraft="WB",
        recipe="steady",
        sweep=SweepAxis(type="alpha", values=[0.0]),
        point={"alpha": 0.0},
        outputs=["loads_AL+000.txt"],
        variables={"VELOCITY": "68.058"},
    )
    bind_submission_values(executor, case, case)
    assert "walltime" not in executor.values, (
        "a row that states no wall clock put an empty string in the descriptor's "
        "walltime field instead of leaving the field unfillable and audible"
    )
    assert "ncpus" not in executor.values


def test_goal019_hpc_a_rejected_submission_keeps_its_descriptor(tmp_path):
    """The likeliest cluster failure is a rejected submission.

    FOUND BY THE ARCHITECT LENS, round two. The descriptor is written
    before the scheduler is called, so reading the submission record after
    the failure branch left a FAILED_EXECUTION record with nothing in it
    that says where the job went.
    """
    from pyflightstream.run import SubmittingExecutor
    from pyflightstream.workspace import RunStatus
    from pyflightstream.workspace.inputs import read_hpc_profile

    workspace, matrix = _steady_sweep_matrix(tmp_path)
    directory = workspace.inputs_dir / "hpc"
    directory.mkdir(parents=True, exist_ok=True)
    profile_path = directory / "h001.toml"
    profile_path.write_text(
        'application_id = "flightstream"\n'
        "[descriptor]\n"
        'format = "yaml"\n'
        'name = "submit.yaml"\n'
        "[descriptor.fields]\n"
        'ApplicationId = "{application_id}"\n'
        'master_file = "{script_path}"\n'
        "[submit]\n"
        # A command that does not exist, which is what a rejected
        # submission looks like from here.
        'command = ["a-scheduler-that-is-not-installed", "{descriptor_path}"]\n',
        encoding="utf-8",
    )
    import pytest

    from pyflightstream.run import CampaignErrors

    # The point fails, so the campaign raises after recording it. What is
    # under test is the RECORD, which is written either way.
    with pytest.raises(CampaignErrors):
        run_matrix(
            matrix,
            workspace,
            name="cluster",
            default_fs_version="26.120",
            recipes=RECIPES,
            recipe_registry=workflow_registry(),
            assess=converged,
            executor=SubmittingExecutor(
                read_hpc_profile(profile_path), values={"fs_build": "26.120"}
            ),
        )
    record = workspace.read_manifest()[0]
    assert record.status is RunStatus.FAILED_EXECUTION, record.status
    assert record.submission, (
        "a rejected submission left a record with no descriptor, no profile and no "
        "submitted flag, which is the one thing that says where the job went"
    )
    assert record.submission["submitted"] is True
    assert Path(record.submission["descriptor"]).name == "submit.yaml"


def test_goal019_warm_a_sweep_refuses_a_folder_that_already_holds_its_outputs(tmp_path):
    """GEO-047-C03: the sweep path lost a guard the point path has.

    Collection asks only whether a declared output EXISTS and cannot tell
    a file this solver wrote from one that was already there, so a
    leftover from an interrupted run is collected and assessed as fresh
    evidence and its digest recorded as this run's. PYFS-006, reopened on
    the new path.
    """
    import pytest

    from pyflightstream.run import CampaignErrors
    from pyflightstream.workspace import RunStatus

    workspace, matrix = _steady_sweep_matrix(tmp_path)
    # A leftover under the THIRD point's name, so this also proves the
    # check is over every point of the job and not just the first.
    sim_dir = workspace.sim_dir("5001")
    sim_dir.mkdir(parents=True, exist_ok=True)
    (sim_dir / "M100RE230AL+020BE+000.txt").write_text("somebody else's export", encoding="utf-8")

    with pytest.raises(CampaignErrors):
        run_matrix(
            matrix,
            workspace,
            name="warm",
            default_fs_version="26.120",
            recipes=RECIPES,
            recipe_registry=workflow_registry(),
            assess=converged,
            executor=CountingStub(WRITES_EVERY_EXPORT),
        )
    record = workspace.read_manifest()[0]
    assert record.status is RunStatus.FAILED_INCOMPLETE_OUTPUT, record.status
    assert "M100RE230AL+020BE+000.txt" in (record.error or ""), record.error
    assert "already exist" in (record.error or "")


def test_goal019_warm_resume_runs_the_points_the_job_did_not(tmp_path):
    """GEO-047-C05: a silent no-op, which is the shape refused everywhere else.

    Once a steady row had a job record, resume discarded every requested
    point on the strength of the job id alone, so extending a sweep from
    two angles to three and re-running returned successfully having
    executed nothing. A user reads that as done.
    """
    from pyflightstream.workspace import RunStatus

    workspace, matrix = _steady_sweep_matrix(tmp_path)
    run_matrix(
        matrix,
        workspace,
        name="warm",
        default_fs_version="26.120",
        recipes=RECIPES,
        recipe_registry=workflow_registry(),
        assess=converged,
        executor=CountingStub(WRITES_EVERY_EXPORT),
    )
    first = workspace.read_manifest()
    assert len(first) == 1 and len(first[0].points_ran) == 3

    # Nothing new to run: resume is a no-op and SAYS nothing ran.
    again = run_matrix(
        matrix,
        workspace,
        name="warm",
        default_fs_version="26.120",
        recipes=RECIPES,
        recipe_registry=workflow_registry(),
        assess=converged,
        executor=CountingStub(WRITES_EVERY_EXPORT),
        resume=True,
    )
    assert again == [], "a sweep with nothing left to run executed something"
    assert len(workspace.read_manifest()) == 1

    # AND THE POINT OF THE FINDING: a sweep EXTENDED by one angle runs the
    # new angle rather than reporting done.
    text = matrix.read_text(encoding="utf-8")
    assert "-2.0,0.0,2.0" in text, text
    matrix.write_text(text.replace("-2.0,0.0,2.0", "-2.0,0.0,2.0,4.0"), encoding="utf-8")
    extended = run_matrix(
        matrix,
        workspace,
        name="warm",
        default_fs_version="26.120",
        recipes=RECIPES,
        recipe_registry=workflow_registry(),
        assess=converged,
        executor=CountingStub(WRITES_EVERY_EXPORT),
        resume=True,
    )
    assert extended, (
        "extending a sweep from three angles to four and resuming executed nothing, and "
        "returned successfully, which a user reads as done"
    )
    # ONE REMAINING POINT IS NOT A SWEEP, so it runs as its own point
    # record and its run_id ends with its own tag. That is the same rule
    # the job path follows in the other direction: a job is a job because
    # it has several points to warm-start through.
    assert [record.run_id for record in extended] == ["warm/sim_5001/M100RE230AL+040BE+000"], [
        record.run_id for record in extended
    ]
    assert extended[0].status is RunStatus.CONVERGED
    assert not extended[0].points_ran, "a one-point run is not a job"


def test_goal019_hpc_the_queued_point_refusal_is_gone_because_its_cause_is():
    """GEO-047-C04 was taken NARROWED at 0.17.0: refused rather than given its own folder.

    THE HOLD IS LIFTED ON THE PER-POINT PATH, by the owner's decision recorded
    in GOAL-021. The refusal existed because every point of a case shared one
    simulation folder, including the action program, the script it rewrites
    and the clock state, and a submission does not wait. Since 0.18.1 each
    submitted point runs in its own datapoint folder, so the reason is removed
    rather than overruled, and the refusal is deleted rather than left beside a
    path that can no longer reach it.

    This test asserted the refusal fired. It now asserts it is gone, and what
    replaced it is proved where the behaviour is:
    `tests/tier1_offline/test_goal021_swept_row.py`, which submits three points
    of one row, each into its own folder, and keeps the swept-steady job, which
    never had the refusal, running in the simulation folder.
    """
    import importlib
    import pkgutil

    import pyflightstream.run as run_module

    modules = [run_module] + [
        importlib.import_module(f"pyflightstream.run.{info.name}")
        for info in pkgutil.iter_modules(run_module.__path__)
    ]
    assert len(modules) > 20, [m.__name__ for m in modules]
    assert not any(hasattr(m, "_a_point_is_already_queued") for m in modules), (
        "the queued-point refusal is back; its cause was removed at 0.18.1, and a refusal "
        "of a second submitted point would refuse the swept row the release exists to submit"
    )


_FR310_MATRIX_HOMES_ALL__REPO = Path(__file__).resolve().parents[2]


_FR310_MATRIX_HOMES_ALL__UPGRADABLE = Path(__file__).parent / "fixtures" / "pfs202701_matrix16.fs"


_FR310_MATRIX_HOMES_ALL__LAYOUTS = ("root", "inputs", "both-equal", "both-different")


_FR310_MATRIX_HOMES_ALL__NAME = "m.fs"


#: Every supported matrix command accepts a workspace.
_FR310_MATRIX_HOMES_ALL__WITHOUT_WORKSPACE: set[tuple[str, str]] = set()


#: The fewest arguments each command's parser accepts beside its matrix.
_FR310_MATRIX_HOMES_ALL__ARGV = {
    ("noise", "matrix"): ["noise", _FR310_MATRIX_HOMES_ALL__NAME],
    ("plan", "matrix"): ["plan", _FR310_MATRIX_HOMES_ALL__NAME],
    ("inspect-setups", "matrix"): ["inspect-setups", _FR310_MATRIX_HOMES_ALL__NAME],
    ("run", "matrix"): ["run", _FR310_MATRIX_HOMES_ALL__NAME],
    ("post", "matrix"): ["post", _FR310_MATRIX_HOMES_ALL__NAME],
    ("rebuild", "matrix"): ["rebuild", "--matrix", _FR310_MATRIX_HOMES_ALL__NAME],
    # 0.35.0: the read-only status narrows its rows to the matrix found (FR-736).
    ("status", "matrix"): ["status", "--matrix", _FR310_MATRIX_HOMES_ALL__NAME],
}


def _fr310_matrix_homes_all___place(
    root: Path, layout: str, content: bytes, name: str = _FR310_MATRIX_HOMES_ALL__NAME
) -> dict[str, Path]:
    """Write the matrix into the layout's homes and return where it went."""
    homes = {"root": root / name, "inputs": root / "inputs" / "matrices" / name}
    placed = {
        "root": ["root"],
        "inputs": ["inputs"],
        "both-equal": ["root", "inputs"],
        "both-different": ["root", "inputs"],
    }[layout]
    for home in placed:
        homes[home].parent.mkdir(parents=True, exist_ok=True)
        homes[home].write_bytes(content)
    if layout == "both-different":
        homes["inputs"].write_bytes(content + b"# edited in the other home\n")
    return {home: homes[home] for home in placed}


def _fr310_matrix_homes_all___names(said: str, path: Path, root: Path) -> bool:
    """Whether a message names ``path``, as given under ``root`` or relative to it."""
    return str(path) in said or str(path.relative_to(root)) in said


#: Arguments whose destination says matrix and which name no matrix file, and why.
_FR310_MATRIX_HOMES_ALL__NOT_A_MATRIX = {
    ("delete-sims", "matrix_products"): "a choice of what happens to the matrix products",
    # 0.53.0 (FR-3440): a LIST of names, each resolved through the one lookup by the command
    # itself (matrix_path, every_matrix for 'all'), not a single path resolve_matrix_arguments sets.
    ("plot-sweeps", "matrices"): "a list of names the command resolves through the homes",
}


def _fr310_matrix_homes_all___matrix_actions(
    parser: argparse.ArgumentParser,
) -> set[tuple[str, str]]:
    """Every (subcommand, destination) of a parser whose destination or option says matrix."""
    sub = next(a for a in parser._actions if isinstance(a, argparse._SubParsersAction))
    found = set()
    for name, subparser in sub.choices.items():
        for action in subparser._actions:
            spelled = [action.dest, *action.option_strings]
            if any("matri" in text.lower() for text in spelled):
                found.add((name, action.dest))
    return found


def _fr310_matrix_homes_all___unresolved(parser: argparse.ArgumentParser) -> set[tuple[str, str]]:
    """The matrix arguments of ``parser`` that neither table nor the stated exemptions hold."""
    known = MATRIX_ARGUMENTS | MATRIX_STEM_ARGUMENTS | set(_FR310_MATRIX_HOMES_ALL__NOT_A_MATRIX)
    return _fr310_matrix_homes_all___matrix_actions(parser) - known


#: Each command as ``main`` receives it, ``post --additional-pproc`` among them.
_FR310_MATRIX_HOMES_ALL__THROUGH_MAIN: list[tuple[str, list[str]]] = [
    (command, []) for command, _ in sorted(MATRIX_ARGUMENTS) if command != "upgrade"
]


_FR310_MATRIX_HOMES_ALL__THROUGH_MAIN.append(("post", ["--additional-pproc"]))


#: The commands whose standard error tells a matrix read from a missing one:
#: the plan names the file it read, the rebuild says "no such file" only when
#: it found none. The others refuse a matrix this small earlier, for another
#: reason, and are driven through ``main`` by the refusal above.
_FR310_MATRIX_HOMES_ALL__NAMES_WHAT_IT_READ = {"plan", "inspect-setups", "rebuild"}


#: A matrix too small to plan, which every command reads or refuses quickly.
_FR310_MATRIX_HOMES_ALL__SMALL = b"POL | RUN\n1 | 1\n"


def _fr310_matrix_homes_all___through_main(
    command: tuple[str, str], extra: list[str], ws: Path
) -> int:
    where = (
        [] if command in _FR310_MATRIX_HOMES_ALL__WITHOUT_WORKSPACE else ["--workspace", str(ws)]
    )
    return main([*_FR310_MATRIX_HOMES_ALL__ARGV[command], *extra, *where])


class TestFr310MatrixHomesAll:
    """FR-310: every command that takes or looks up a run matrix finds it in either matrix home.

    A workspace keeps a matrix at its root or under ``inputs/matrices/``. Since
    0.32.0 some commands found it in both and the others read the path as given
    or the root alone. Each command below is driven with the matrix in the root
    only, in ``inputs/matrices/`` only, in both with equal bytes, and in both with
    different bytes (refused, naming both paths). The list of ``pyfs-matrix``
    commands is read from the parsers themselves, so a command added later that
    takes a matrix and does not join the one lookup fails here. The control of
    each case is the 0.32.0 reading: the path as given, which in the
    ``inputs/matrices/`` layout names no file.
    """

    @staticmethod
    def test_fr310_every_matrix_argument_of_the_parsers_joins_the_one_lookup():
        """Read from the parsers: a matrix argument outside both tables fails here."""
        requirement = "FR-310"
        parser = _build_parser()
        assert _fr310_matrix_homes_all___matrix_actions(parser), (
            "the parser read found no matrix argument at all"
        )
        assert _fr310_matrix_homes_all___unresolved(parser) == set(), requirement
        assert set(_FR310_MATRIX_HOMES_ALL__ARGV) == set(MATRIX_ARGUMENTS), requirement
        # The control: an argument planted in the real parser, under a spelling
        # other than ``matrix``, is caught by the same reading.
        sub = next(a for a in parser._actions if isinstance(a, argparse._SubParsersAction))
        sub.choices["collect"].add_argument("--baseline-matrix", dest="baseline")
        assert _fr310_matrix_homes_all___unresolved(parser) == {("collect", "baseline")}, (
            requirement
        )

    @staticmethod
    @pytest.mark.requirement("FR-310")
    @pytest.mark.requirement(
        "FR-380"
    )  # kept: the module cites it, and the test resolves its commands
    @pytest.mark.parametrize("layout", _FR310_MATRIX_HOMES_ALL__LAYOUTS)
    @pytest.mark.parametrize("command", sorted(MATRIX_ARGUMENTS))
    def test_fr310_each_command_resolves_its_matrix_over_both_homes(
        command, layout, tmp_path, capsys, monkeypatch
    ):
        requirement = "FR-310"
        monkeypatch.chdir(tmp_path)
        ws = tmp_path if command in _FR310_MATRIX_HOMES_ALL__WITHOUT_WORKSPACE else tmp_path / "ws"
        placed = _fr310_matrix_homes_all___place(ws, layout, b"POL | RUN\n1 | 1\n")
        where = (
            []
            if command in _FR310_MATRIX_HOMES_ALL__WITHOUT_WORKSPACE
            else ["--workspace", str(ws)]
        )
        argv = [*_FR310_MATRIX_HOMES_ALL__ARGV[command], *where]
        args = parser_for(argv).parse_args(argv)
        refused = resolve_matrix_arguments(args)
        value = getattr(args, command[1])
        if layout == "both-different":
            assert refused == 2, requirement
            said = capsys.readouterr().err
            assert _fr310_matrix_homes_all___names(
                said, placed["root"], ws
            ) and _fr310_matrix_homes_all___names(said, placed["inputs"], ws), said
            return
        assert refused is None, requirement
        expected = placed["root"] if "root" in placed else placed["inputs"]
        assert Path(value).resolve() == expected.resolve(), (requirement, value)
        if layout == "inputs":
            # The control: the path as given names no file from the working directory.
            assert not Path(_FR310_MATRIX_HOMES_ALL__NAME).exists(), (
                "the 0.32.0 reading would have found nothing"
            )

    @staticmethod
    def test_fr310_a_path_that_names_its_folder_is_read_as_given(tmp_path):
        requirement = "FR-310"
        ws = tmp_path / "ws"
        _fr310_matrix_homes_all___place(ws, "both-different", b"POL | RUN\n1 | 1\n")
        given = str(ws / "inputs" / "matrices" / _FR310_MATRIX_HOMES_ALL__NAME)
        args = _build_parser().parse_args(["plan", given, "--workspace", str(ws)])
        assert resolve_matrix_arguments(args) is None, requirement
        assert args.matrix == given

    @staticmethod
    @pytest.mark.parametrize("layout", _FR310_MATRIX_HOMES_ALL__LAYOUTS)
    def test_fr310_the_physics_matrix_of_qa_is_found_in_either_home(layout, tmp_path):
        requirement = "FR-310"
        placed = _fr310_matrix_homes_all___place(
            tmp_path, layout, b"POL | RUN\n1 | 1\n", "matriz_physics.fs"
        )
        if layout == "both-different":
            with pytest.raises(PhysicsEnvironmentError) as caught:
                physics_matrix(tmp_path)
            assert str(placed["inputs"]) in str(caught.value), requirement
            return
        found = physics_matrix(tmp_path)
        assert found == (placed["root"] if "root" in placed else placed["inputs"]), requirement

    @staticmethod
    def test_fr310_the_physics_matrix_in_neither_home_is_refused_the_control(tmp_path):
        with pytest.raises(PhysicsEnvironmentError, match="holds no matrix"):
            physics_matrix(tmp_path)

    @staticmethod
    @pytest.mark.parametrize("named", [False, True], ids=["read-every-matrix", "--matrix"])
    @pytest.mark.parametrize("layout", _FR310_MATRIX_HOMES_ALL__LAYOUTS)
    def test_fr310_the_excel_read_finds_the_matrix_in_either_home(layout, named, tmp_path):
        """The Excel synchronization with and without --matrix: one lookup, one file per stem."""
        requirement = "FR-310"
        source = _fr310_matrix_homes_all__excel_matrix(tmp_path / "source", name="batch.fs")
        placed = _fr310_matrix_homes_all___place(
            tmp_path / "ws", layout, source.read_bytes(), "batch.fs"
        )
        chosen = ["batch.fs"] if named else None
        if layout == "both-different":
            with pytest.raises(ExcelSyncError) as caught:
                preview_sync(
                    tmp_path / "ws",
                    _fr310_matrix_homes_all__blank(),
                    direction="read",
                    matrices=chosen,
                )
            assert str(placed["inputs"].name) in str(caught.value), requirement
            return
        preview = preview_sync(
            tmp_path / "ws", _fr310_matrix_homes_all__blank(), direction="read", matrices=chosen
        )
        assert list(preview.file_digests) == ["batch.fs"], (requirement, preview.file_digests)

    @staticmethod
    @pytest.mark.parametrize("layout", _FR310_MATRIX_HOMES_ALL__LAYOUTS)
    def test_fr310_the_rebuild_sweep_reads_one_matrix_per_stem(layout, tmp_path):
        requirement = "FR-310"
        placed = _fr310_matrix_homes_all___place(tmp_path, layout, b"POL | RUN\n1 | 1\n")
        if layout == "both-different":
            with pytest.raises(WorkspaceError) as caught:
                every_matrix(tmp_path)
            assert str(placed["root"]) in str(caught.value), requirement
            return
        assert every_matrix(tmp_path) == [placed["root"] if "root" in placed else placed["inputs"]]

    pass

    pass

    @staticmethod
    def test_fr310_no_other_routine_lists_the_matrices_of_a_workspace():
        """FR-524: the one listing is ``matrix_files``; no other module globs ``*.fs``."""
        requirement = "FR-310"
        pattern = re.compile(
            r"""r?glob\(\s*f?["'][^"']*\.fs["']|\.suffix(\.lower\(\))?\s*==\s*["']\.fs["']""", re.I
        )
        hits = [
            path.relative_to(_FR310_MATRIX_HOMES_ALL__REPO).as_posix()
            for path in sorted(
                (_FR310_MATRIX_HOMES_ALL__REPO / "src" / "pyflightstream").rglob("*.py")
            )
            if pattern.search(path.read_text(encoding="utf-8"))
        ]
        # The control is the one home itself, which the same pattern must find.
        assert hits == ["src/pyflightstream/workspace/_layout.py"], (requirement, hits)

    @staticmethod
    @pytest.mark.parametrize(
        ("command", "extra"),
        _FR310_MATRIX_HOMES_ALL__THROUGH_MAIN,
        ids=[" ".join([c, *e]) for c, e in _FR310_MATRIX_HOMES_ALL__THROUGH_MAIN],
    )
    def test_fr310_main_refuses_a_differing_pair_for_every_command(
        command, extra, tmp_path, capsys, monkeypatch
    ):
        """Through ``main``: the lookup runs before every command, which never starts.

        Only the lookup names both homes; without it each command would read the
        bare name from the working directory, find nothing, and say something else.
        """
        requirement = "FR-310"
        monkeypatch.chdir(tmp_path)
        ws = (
            tmp_path
            if (command, "matrix") in _FR310_MATRIX_HOMES_ALL__WITHOUT_WORKSPACE
            else tmp_path / "ws"
        )
        placed = _fr310_matrix_homes_all___place(
            ws, "both-different", _FR310_MATRIX_HOMES_ALL__SMALL
        )
        code = _fr310_matrix_homes_all___through_main((command, "matrix"), extra, ws)
        said = capsys.readouterr().err
        assert code == 2, (requirement, said)
        assert "matrix not read:" in said, (requirement, said)
        assert _fr310_matrix_homes_all___names(
            said, placed["root"], ws
        ) and _fr310_matrix_homes_all___names(said, placed["inputs"], ws), said

    @staticmethod
    @pytest.mark.parametrize("layout", ["inputs", "absent"])
    @pytest.mark.parametrize("command", sorted(_FR310_MATRIX_HOMES_ALL__NAMES_WHAT_IT_READ))
    def test_fr310_main_hands_the_command_the_file_in_inputs_matrices(
        command, layout, tmp_path, capsys, monkeypatch
    ):
        """Through ``main``: the command reads ``inputs/matrices/m.fs`` from a bare name.

        The control is the same call with no matrix in either home: the bare name,
        the 0.32.0 reading, is then read as given and names no file.
        """
        requirement = "FR-310"
        monkeypatch.chdir(tmp_path)
        ws = tmp_path / "ws"
        if layout == "inputs":
            placed = _fr310_matrix_homes_all___place(ws, "inputs", _FR310_MATRIX_HOMES_ALL__SMALL)[
                "inputs"
            ]
        else:
            ws.mkdir()
            placed = ws / "inputs" / "matrices" / _FR310_MATRIX_HOMES_ALL__NAME
        _fr310_matrix_homes_all___through_main((command, "matrix"), [], ws)
        said = capsys.readouterr().err
        missing = "no such file" in said.lower()
        assert missing is (layout == "absent"), (requirement, layout, said)
        if command != "rebuild":
            # The plan's refusal of a matrix this small names the file it read.
            assert _fr310_matrix_homes_all___names(said, placed, ws) is (layout == "inputs"), (
                requirement,
                layout,
                said,
            )

    @staticmethod
    @pytest.mark.parametrize("same", [True, False], ids=["equal-bytes", "different-bytes"])
    def test_fr310_a_bare_name_in_a_home_and_in_the_working_directory(same, tmp_path, monkeypatch):
        """0.32.0 read the working directory's file; since 0.37.0 the workspace's is read, warned.

        EXPECTATION CHANGED BY THE OWNER'S REQUIREMENT, FR-852 (her report of
        2026-10-03 on 0.35.1): until 0.36.0 a different file in the working
        directory refused the command; it is now a WARNING naming both files, and
        the workspace's file is the matrix.
        """
        requirement = "FR-411"
        ws = tmp_path / "ws"
        placed = _fr310_matrix_homes_all___place(ws, "inputs", b"POL | RUN\n1 | 1\n")
        elsewhere = tmp_path / "elsewhere"
        elsewhere.mkdir()
        local = elsewhere / _FR310_MATRIX_HOMES_ALL__NAME
        local.write_bytes(placed["inputs"].read_bytes() + (b"" if same else b"# local edit\n"))
        monkeypatch.chdir(elsewhere)
        args = _build_parser().parse_args(
            ["plan", _FR310_MATRIX_HOMES_ALL__NAME, "--workspace", str(ws)]
        )
        if same:
            assert resolve_matrix_arguments(args) is None, requirement
            assert Path(args.matrix).read_bytes() == local.read_bytes()
            return
        from pyflightstream._errors import PyflightstreamWarning
        from pyflightstream.workspace._matrix_homes import matrix_path

        with pytest.warns(PyflightstreamWarning) as caught:
            assert matrix_path(ws, _FR310_MATRIX_HOMES_ALL__NAME) == placed["inputs"], requirement
        said = " ".join(str(item.message) for item in caught)
        assert str(local.resolve()) in said and str(placed["inputs"]) in said, (requirement, said)
        with pytest.warns(PyflightstreamWarning):
            assert resolve_matrix_arguments(args) is None, requirement
        assert Path(args.matrix) == placed["inputs"], requirement

    @staticmethod
    def test_fr310_a_relative_path_that_names_its_folder_is_read_as_given(tmp_path, monkeypatch):
        # Verifies FR-310.
        ws = tmp_path / "ws"
        _fr310_matrix_homes_all___place(ws, "both-different", b"POL | RUN\n1 | 1\n")
        monkeypatch.chdir(ws)
        given = f"inputs/matrices/{_FR310_MATRIX_HOMES_ALL__NAME}"
        args = _build_parser().parse_args(["plan", given, "--workspace", str(ws)])
        assert resolve_matrix_arguments(args) is None
        assert Path(args.matrix) == Path(given)


def test_f1569_an_effective_frequency_warning_names_the_effective_frequency():
    # Verifies F-1569: a point flagged by k_eff is not blamed on the 1P frequency.
    from types import SimpleNamespace

    from pyflightstream.exceptions import PyflightstreamWarning
    from pyflightstream.run.matrix import _warn_when_a_quasi_steady_point_leaves_its_assumption

    validity = {
        "inflow_fft": {
            "n_max": 4,
            "suggested_passage_positions": 2,
            "passage_positions": 2,
            "span_pct_k_eff_gt_0_1": 25.0,
            "k_eff_min": 0.02,
            "k_eff_max": 0.3,
            "k_eff_mean": 0.1,
        },
        "span_pct_k_gt_0_1": 0.0,
    }
    plan = SimpleNamespace(
        points=[
            SimpleNamespace(sim_id="1", run_id="c/sim_1/p", point={}, qsteady_validity=validity)
        ]
    )
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        _warn_when_a_quasi_steady_point_leaves_its_assumption(
            SimpleNamespace(campaign=SimpleNamespace(sims=[])), plan
        )
    said = [str(w.message) for w in caught if issubclass(w.category, PyflightstreamWarning)]
    assert len(said) == 1 and "k_eff" in said[0], said
    assert "the 1P reduced frequency" not in said[0]


def test_p0430_a_physics_matrix_path_outside_the_workspace_is_refused_x_f_1686(tmp_path):
    workspace = tmp_path / "ws"
    workspace.mkdir()
    outside = tmp_path / "elsewhere.fs"
    outside.write_text("POL | RUN" + chr(10), encoding="utf-8")
    inside = workspace / "inputs" / "matrices" / "own.fs"
    inside.parent.mkdir(parents=True)
    inside.write_text("POL | RUN" + chr(10), encoding="utf-8")
    with pytest.raises(PhysicsEnvironmentError, match="outside the workspace"):
        physics_matrix(workspace, str(outside))
    with pytest.raises(PhysicsEnvironmentError, match="outside the workspace"):
        physics_matrix(workspace, "../elsewhere.fs")
    assert physics_matrix(workspace, "inputs/matrices/own.fs") == inside


def test_p0430_the_additional_post_refuses_only_what_its_docstring_states_f_1455(tmp_path):
    """F-1455: the Raises entry is the refusal the code makes, and only that one.

    ``local=True`` beside a submitting executor is refused before anything is
    written; a scheduler executor alone is the submitted extraction the
    docstring promises (tests/tier1_offline/test_submitted_additional_post.py).
    """
    from pyflightstream.run import ExecutorConfigurationError
    from pyflightstream.run import matrix as run_matrix_module
    from tests.tier1_offline.test_additional_post import BUILD, a_recorded_campaign

    class _Scheduler(CountingStub):
        def __init__(self):
            super().__init__("pass")

        def bind_point(self, values, *, replace=False):
            raise AssertionError("must not be reached")

        def submission_record(self):
            return None

    raises = (run_matrix_module.run_additional_post.__doc__ or "").split("Raises")[-1]
    assert "``local=True`` is given beside an executor that submits" in " ".join(raises.split())
    assert "submits the extraction" in " ".join(raises.split())
    workspace, matrix = a_recorded_campaign(tmp_path)
    scheduler = _Scheduler()
    with pytest.raises(ExecutorConfigurationError, match="drop one of the two"):
        run_matrix_module.run_additional_post(
            matrix, workspace, default_fs_version=BUILD, executor=scheduler, local=True
        )
    assert not scheduler.invocations, "an extraction was started"
    assert workspace.read_additional() == []


def test_x_f_1316_a_geometry_id_with_a_space_or_bracket_is_refused_naming_the_character(tmp_path):
    """The refusal stays, and it names the character and offers the renamed id."""
    workspace = make_library(tmp_path, register_build=("26.120", "C:/fs/FS.exe"))
    with pytest.raises(InputArtifactError) as caught:
        resolve_geometry_row(tmp_path, workspace, " / GEOMETRY: my wing (v2).fsm")
    message = str(caught.value)
    assert "the character ' '" in message, message
    assert "'my_wing_v2'" in message, "the renamed id is not suggested"


# ------------------------------------------------- PFS-2185.18: the run posts per polar


def _two_rows_matrix(tmp_path, runs=("1", "1")):
    """The one-row workspace of :func:`_steady_sweep_matrix` with a second row, 5002."""
    workspace, path = _steady_sweep_matrix(tmp_path)
    lines = path.read_text(encoding="utf-8").splitlines()
    second = lines[2].replace("5001", "5002", 1)
    path.write_text("\n".join([*lines[:3], second]) + "\n", encoding="utf-8")
    _set_runs(path, runs)
    return workspace, path


def _set_runs(path, runs):
    """Set the RUN cell of the matrix's rows, in order."""
    lines = path.read_text(encoding="utf-8").splitlines()
    header = [cell.strip() for cell in lines[0].split("|")]
    at = header.index("RUN")
    rows = []
    for line, run in zip(lines[2:], runs, strict=True):
        cells = [cell.strip() for cell in line.split("|")]
        cells[at] = run
        rows.append(" | ".join(cells))
    path.write_text("\n".join([*lines[:2], *rows]) + "\n", encoding="utf-8")


def _run_the_matrix(workspace, matrix, stub):
    return run_matrix(
        matrix,
        workspace,
        name="warm",
        default_fs_version="26.120",
        recipes=RECIPES,
        recipe_registry=workflow_registry(),
        assess=converged,
        executor=stub,
        resume=True,
    )


@pytest.mark.requirement("FR-3443")
def test_pfs_2185_18_the_run_posts_each_simulation_before_the_next_runs(tmp_path, monkeypatch):
    """Each polar is posted, alone, as soon as its points are recorded, and once."""
    import pyflightstream.run._campaign as campaign_module

    workspace, matrix = _two_rows_matrix(tmp_path)
    stub = CountingStub(WRITES_EVERY_EXPORT)
    calls = []

    def spy(ws, **options):
        sweep = ws.products_dir("warm") / "campaign_sweep.csv"
        calls.append(
            (
                options.get("sims"),
                sorted({r.sim_id for r in ws.read_manifest()}),
                sweep.is_file(),
            )
        )
        return []

    monkeypatch.setattr(campaign_module, "post_stages", lambda: (spy,))
    _run_the_matrix(workspace, matrix, stub)
    assert [sims for sims, _, _ in calls] == [["5001"], ["5002"]]
    # The first post ran before any point of 5002 was recorded.
    assert calls[0][1] == ["5001"]
    # The second post saw 5001 recorded and no campaign table beside it (FR-3777).
    assert calls[1][1] == ["5001", "5002"] or calls[1][1] == ["5001"]
    assert not any(sweep for _, _, sweep in calls)


@pytest.mark.requirement("FR-3443")
def test_pfs_2185_18_a_failed_post_of_one_simulation_warns_and_the_next_is_posted(
    tmp_path, monkeypatch
):
    import pyflightstream.run._campaign as campaign_module

    workspace, matrix = _two_rows_matrix(tmp_path)
    posted = []

    def stage(ws, **options):
        if options.get("sims") == ["5001"]:
            raise OSError("disk full")
        posted.append(options.get("sims"))
        return []

    monkeypatch.setattr(campaign_module, "post_stages", lambda: (stage,))
    with pytest.warns(PyflightstreamWarning, match=r"simulation\(s\) 5001 were NOT written"):
        _run_the_matrix(workspace, matrix, CountingStub(WRITES_EVERY_EXPORT))
    assert posted == [["5002"]]


@pytest.mark.requirement("FR-3443")
def test_pfs_2185_18_a_run_of_one_simulation_leaves_the_others_products_untouched(tmp_path):
    """The real post: 5001's files keep their bytes and mtimes when 5002 runs later.

    The settings table and the measurements are campaign-wide and take 5002 in.
    """
    workspace, matrix = _two_rows_matrix(tmp_path, runs=("1", "0"))
    _run_the_matrix(workspace, matrix, CountingStub(WRITES_EVERY_EXPORT))
    out = workspace.products_dir("warm")
    document = json.loads((out / "products.json").read_text(encoding="utf-8"))
    own = {"products.json", "post.log", "post.log.json"}
    files = {
        path: (path.read_bytes(), path.stat().st_mtime_ns)
        for path in out.rglob("*")
        if path.is_file() and path.name not in own and not {"reports", "settings"} & set(path.parts)
    }
    assert files
    first = dict(document["products"])
    assert first and all(entry.get("sim_id") in ("5001", None) for entry in first.values())
    _set_runs(matrix, ("0", "1"))
    _run_the_matrix(workspace, matrix, CountingStub(WRITES_EVERY_EXPORT))
    after = json.loads((out / "products.json").read_text(encoding="utf-8"))
    for path, (data, mtime) in files.items():
        assert path.read_bytes() == data, path
        assert path.stat().st_mtime_ns == mtime, path
    for name, entry in first.items():
        if entry.get("sim_id") == "5001":
            assert after["products"][name] == entry, name
    assert any(entry.get("sim_id") == "5002" for entry in after["products"].values())


def _notes_case(tmp_path, table, *, version="27.060"):
    from tests.tier1_offline.test_goal024_point_name import _matrix

    workspace, matrix = _matrix(tmp_path, condition="TASmps:8, ALPHA:sweep", values="0,2")
    matrix.write_text(matrix.read_text().replace("26.120", version))
    preset = workspace.inputs_dir / "setups/s002.toml"
    preset.write_text("[notes]\n" + table, encoding="utf-8")
    plan = resolve_matrix(
        matrix, workspace, name="notes", fs_version=version, fs_exe="offline.exe", recipes=RECIPES
    )
    return plan.campaign.sims[0]


def _notes_script(case):
    from pyflightstream.cases import case_at_point
    from pyflightstream.cases.workflows import build_script
    from pyflightstream.script import Script

    script = Script("27.060")
    build_script(case_at_point(case, next(iter(case.sweep.points()))), script)
    return script


@pytest.mark.requirement("FR-3854")
def test_p0590_notes_order(tmp_path):
    case = _notes_case(tmp_path, 'clear=true\ntext=["Trim A","Wet"]\ndescription=true')
    lines = _notes_script(case).render().splitlines()
    order = [
        "OPEN",
        "DELETE_USER_NOTE",
        "ADD_USER_NOTE",
        "Trim A",
        "Wet",
        case.description,
        "START_SOLVER",
    ]
    positions = [next(i for i, line in enumerate(lines) if word in line) for word in order]
    assert positions == sorted(positions)
    assert "3207" in lines[positions[-2]]
    assert lines.count("ADD_USER_NOTE") == 3


@pytest.mark.requirement("FR-3854")
@pytest.mark.parametrize("ext", ["txt", "csv", "dat", "json"])
def test_p0590_notes_file(tmp_path, ext):
    folder = tmp_path / "camp/inputs/notes"
    folder.mkdir(parents=True)
    payload = b"red,blue\r\n9,17\r\n"
    (folder / f"test.{ext}").write_bytes(payload)
    case = _notes_case(tmp_path, f'file="test.{ext}"')
    script = _notes_script(case)
    lines = script.render().splitlines()
    parked = lines[lines.index("IMPORT_USER_NOTE") + 1]
    assert script.pending_input_files[parked] == payload


@pytest.mark.requirement("FR-3854")
@pytest.mark.parametrize(
    "bad",
    [
        "",
        'text=[""]',
        'text=["a\\nb"]',
        'file="../run.txt"',
        'file="a.exe"',
        'file="gone.txt"',
        "clear=2",
        "extra=true",
    ],
)
def test_p0590_notes_refusals(tmp_path, bad):
    with pytest.raises(PyflightstreamError, match="notes"):
        _notes_case(tmp_path, bad)


@pytest.mark.requirement("FR-3854")
def test_p0590_notes_build(tmp_path):
    with pytest.raises(PyflightstreamError, match="notes.*26.120.*27.060"):
        _notes_case(tmp_path, 'text=["wet"]', version="26.120")


@pytest.mark.requirement("FR-3855")
def test_p0590_notes_switch(tmp_path):
    case = _notes_case(tmp_path, "append_to_outputs=true")
    lines = _notes_script(case).render().splitlines()
    switch = "USER_NOTES_APPEND_TO_OUTPUT "
    assert lines.index("START_SOLVER") < lines.index(switch + "ENABLE")
    enabled = False
    seen = []
    for line in lines:
        if line.startswith(switch):
            enabled = line.endswith("ENABLE")
        if line.startswith("EXPORT_SOLVER_ANALYSIS_SPREADSHEET"):
            assert enabled
            seen.append(line)
        if line.startswith(
            ("EXPORT_LOG", "SAVEAS", "EXPORT_SOLVER_ANALYSIS_TECPLOT", "EXPORT_SOLVER_ANALYSIS_CSV")
        ):
            assert not enabled
    assert seen and not enabled
