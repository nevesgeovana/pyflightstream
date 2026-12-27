"""Register the remaining offline campaign instruments for FR-49.

Pipeline role: construct isolated inputs and measure the target against a
control from the same script. A missing instrument leaves the verdict open.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable
from pathlib import Path
from shutil import which

import numpy as np

from pyflightstream._fsm import MeshReadError, trailing_edge_midpoints
from pyflightstream._textio import write_text
from pyflightstream.qa._spec_0400_gapbase import _names
from pyflightstream.qa._spec_0400_gapkit import (
    _export,
    _flow,
    _import_wing,
    _save,
    _sixdof_body,
    _solved_wing,
    _start,
    _units_and_edges,
)
from pyflightstream.qa._spec_0460_marking import _FIRST, _geometry, _invoke, _section
from pyflightstream.qa._spec_0590_geometry import _mesh_x_transform
from pyflightstream.qa._spec_0590_motion_scene import _COEFFICIENT
from pyflightstream.qa._spec_26125 import _FREE_SURFACE
from pyflightstream.qa._spec_kit import _emit, _emit_full, _named_frame, _seq, _spec, _unobservable
from pyflightstream.qa.geometry import write_stl
from pyflightstream.qa.probes import ProbeArtifacts, Requires, _read_log
from pyflightstream.script import Script
from pyflightstream.script.helpers import render_wake_edge_node_file

__all__: list[str] = []

_NOTE = "PYFS_NOTE_904"
_ACCEL = "CREATE_NEW_6DOF_EXTERNAL_FORCE"
_TRIP = "IMPORT_TRIP_EDGES_FROM_FILE"
_WATER = "WATER-LIQUID-PURE"


def _liquid(artifacts: ProbeArtifacts) -> bool | None:
    """Read the fluid record immediately upstream of density and viscosity."""

    def record(text: str, name: str) -> tuple[float, float, float]:
        rows = _section(text, "PHYSICS")
        idx = rows.index(name)
        return float(rows[idx + 1]), float(rows[idx + 2]), float(rows[idx + 4])

    before, after = artifacts.saved_before(), artifacts.saved_after()
    if not before or not after:
        return None
    try:
        air = record(before, "Standard Air")
        if not all(
            math.isclose(x, y, rel_tol=1e-6) for x, y in zip(air, (1.22, 1.78e-5, 300), strict=True)
        ):
            return None
        if before == after:
            return False
        water = record(after, "Water (L), pure")
        if not all(map(math.isfinite, water)):
            return None
        return all(
            math.isclose(x, y, rel_tol=1e-6) for x, y in zip(water, (1000, 0.001, 283), strict=True)
        )
    except (ValueError, IndexError):
        return None


_spec(
    command="SET_FLUID",
    prelude=_seq(_geometry, _emit("SET_FLUID", "AIR")),
    build_target=_emit("SET_FLUID", _WATER),
    save_state=True,
    assert_effect=_liquid,
    effect_note="air changes to pure water at 1000 kg/m3, 0.001 Pa s and 283 K",
)


def _delta_wing(script: Script, workdir: Path) -> None:
    """Import a closed, sharp delta with six stations on each semispan."""
    faces = []
    for side in (1, -1):
        for surface in (1, -1):

            def point(
                k: int, chord: float, side: int = side, surface: int = surface
            ) -> tuple[float, float, float]:
                span = k / 6
                return (
                    span + (1 - span) * chord,
                    side * span / math.sqrt(3),
                    surface * 0.03 * (1 - span) * (1 - abs(2 * chord - 1)),
                )

            for k in range(6):
                for i in range(8):
                    a, b = point(k, i / 8), point(k, (i + 1) / 8)
                    c, d = point(k + 1, i / 8), point(k + 1, (i + 1) / 8)
                    triangles = [(a, b, d)] + ([(a, d, c)] if k < 5 else [])
                    faces.extend(triangles if side * surface > 0 else [t[::-1] for t in triangles])
    path = write_stl(np.asarray(faces), workdir / "wing.stl", name="Wing")
    script.emit("NEW_SIMULATION")
    script.emit("IMPORT", "METER", "STL", path, clear=True)


def _leading_marks(artifacts: ProbeArtifacts) -> bool | None:
    """Check the trailing control, target log and newly marked swept nose."""
    try:
        old, new = (
            set(trailing_edge_midpoints(artifacts.workdir / name))
            for name in ("state_before.fsm", "state_after.fsm")
        )
    except (MeshReadError, OSError, ValueError, IndexError):
        return None
    if not old or not all(abs(x - 1) < 1e-6 for x, _, _ in old) or not old <= new:
        return None
    count = re.search(
        r"(?im)^\s*(\d+) vortex shedding edges marked on surface Wing\s*$",
        artifacts.target_region(),
    )
    nose = any(
        0 < x < 1 and abs(x - math.sqrt(3) * abs(y)) < 1e-6 and abs(z) < 1e-6
        for x, y, z in new - old
    )
    return bool(count and int(count[1]) > 0 and nose)


_spec(
    command="DETECT_LEADING_EDGE_WAKES_BY_SURFACE",
    prelude=_seq(_delta_wing, _units_and_edges),
    build_target=_emit("DETECT_LEADING_EDGE_WAKES_BY_SURFACE", [1]),
    save_state=True,
    assert_effect=_leading_marks,
    effect_note="the target reports shedding edges and the swept nose gains saved edge marks",
)


def _continuation(script: Script, workdir: Path) -> None:
    script.emit("PRINT", "PYFS_RESUMED")
    script.emit("EXPORT_LOG", workdir / "cleared.txt")


def _cleared(artifacts: ProbeArtifacts) -> bool:
    text = _read_log(artifacts.workdir / "cleared.txt") or ""
    return (
        artifacts.begin_marker in (artifacts.log_before or "")
        and artifacts.begin_marker not in text
        and artifacts.end_marker in text
        and "PYFS_RESUMED" in text.split(artifacts.end_marker, 1)[1]
    )


_spec(
    command="CLEAR_LOG",
    build_target=_emit("CLEAR_LOG"),
    epilogue=_continuation,
    assert_effect=_cleared,
    effect_note="a fresh log export retains the end and resumption markers and loses the start",
)


def _wave_profile(artifacts: ProbeArtifacts) -> bool | None:
    """Read a numeric wave row; a file with no edge shows no wave."""
    profile = _read_log(artifacts.workdir / "wave.txt") or ""
    count = re.search(r"(?m)^\s*Number of edges:\s*(\d+)\s*$", profile)
    header = re.search(r"(?m)^\s*L, X, Y, Z, wave_elevation\s*$", profile)
    if not count or not header or count.end() > header.start():
        return None
    if int(count[1]) == 0:
        return None
    for line in profile[header.end() :].splitlines():
        cells = line.rstrip().rstrip(",").split(",")
        if len(cells) == 5:
            try:
                return True if all(math.isfinite(float(v)) for v in cells) else None
            except ValueError:
                return None
    return None


_spec(
    command="FREE_SURFACE_WAVE_PROFILE_EXPORT",
    requires=Requires.SIM,
    prelude=_seq(_FREE_SURFACE, _flow(steady=True), _start()),
    preconditions=("CREATE_FREE_SURFACE_TFI_MESH",),
    build_target=lambda script, workdir: script.emit(
        "FREE_SURFACE_WAVE_PROFILE_EXPORT", "XZ", 0.125, workdir / "wave.txt"
    ),
    assert_effect=_wave_profile,
    effect_note="the wave file of a simulation with a free surface counts at least one edge "
    "and holds numeric wave elevation rows",
)


def _frame(script: Script, workdir: Path) -> None:
    """Create frame 2 in a checked child so the parent remains in geometry."""
    _invoke(script, workdir, "frame", lambda nested: _named_frame("PYFS_OFFSET")(nested, workdir))
    script.declare_existing(frames=2)


_spec(
    command="TRANSLATE_SURFACE_BY_FRAME",
    prelude=_seq(_import_wing(), _frame, _export(1, "reference.obj")),
    build_target=_emit("TRANSLATE_SURFACE_BY_FRAME", 1, 2, 1),
    epilogue=_export(1, "transformed.obj"),
    assert_effect=_mesh_x_transform(1.0, 0.1),
    effect_note="surface 1 follows the local frame translation of 0.1 m in X",
)


def _vsp(script: Script, workdir: Path) -> None:
    executable = which("vsp.exe")
    if executable:
        script.emit("BOOLEAN_UNITE_PATH", Path(executable))
    else:
        script.comment("BOOLEAN_UNITE_PATH skipped because OpenVSP is unavailable")


def _unite_all(script: Script, workdir: Path) -> None:
    # FSM-27.060 p.328. The all-body form avoids both the index payload
    # and the ambiguity of the empty line reported in campaign 2.
    if which("vsp.exe"):
        script.emit("BOOLEAN_UNITE_MESH", -1)
    else:
        script.comment("BOOLEAN_UNITE_MESH skipped because OpenVSP is unavailable")


def _united(artifacts: ProbeArtifacts) -> bool | None:
    if not which("vsp.exe"):
        return None
    before = _names(artifacts.workdir / "state_before.fsm")
    after = _names(artifacts.workdir / "state_after.fsm")
    if before is None or after is None or len(before) != 2:
        return None
    return True if len(after) == 1 and bool(after[0]) else None


_spec(
    command="BOOLEAN_UNITE_PATH",
    build_target=_vsp,
    assert_effect=_unobservable,
    effect_note="the executable setting has no separate readback and a union also needs OpenVSP",
)
_spec(
    command="BOOLEAN_UNITE_MESH",
    prelude=_seq(
        _vsp,
        _import_wing("PYFS_LEFT"),
        _import_wing("PYFS_RIGHT", translation=(0.3, 0.5, 0.02), new=False),
    ),
    preconditions=("BOOLEAN_UNITE_PATH",),
    build_target=_unite_all,
    save_state=True,
    assert_effect=_united,
    effect_note="the two overlapping meshes become one boundary when OpenVSP is available",
)


def _removed_force(artifacts: ProbeArtifacts) -> bool | None:
    before, after = artifacts.saved_before(), artifacts.saved_after()
    if not before or not after:
        return None
    try:
        old = _section(before, "MOTION")
        new = _section(after, "MOTION")
        idx = old.index("Force-1")
        force = tuple(map(float, old[idx + 6].strip().strip(",").split(",")))
    except (ValueError, IndexError):
        return None
    if idx < 1 or force != (0.0, 0.0, 500.0) or old[idx - 1] != "1" or old[-2:] != ["1,", "1,"]:
        return None
    # Campaign 1 CREATE_NEW_6DOF_EXTERNAL_FORCE adds both frame-index
    # vectors to the empty motion. Its before-save matches this after-save.
    expected = old[: idx - 1] + ["0"] + old[idx + 7 : -2]
    if not new or new[: idx - 1] != old[: idx - 1]:
        return None
    return new == expected


_spec(
    command="DELETE_6DOF_EXTERNAL_FORCE",
    prelude=_seq(
        _sixdof_body(),
        _emit_full(
            _ACCEL,
            1,
            0.25,
            0.0,
            0.0,
            0.1,
            0.1,
            0.0,
            0.0,
            500.0,
            tail=(("origin_frame", 1), ("force_frame", 1)),
        ),
    ),
    preconditions=(_ACCEL,),
    build_target=_emit("DELETE_6DOF_EXTERNAL_FORCE", 1, 1),
    save_state=True,
    assert_effect=_removed_force,
    effect_note="motion 1 loses just its single external load of 500 N along Z",
)


def _note_import(script: Script, workdir: Path) -> None:
    path = workdir / "trial.txt"
    write_text(path, _NOTE + "\n", encoding="ascii")
    script.emit("IMPORT_USER_NOTE", path)


def _notes(adding: bool) -> Callable[[ProbeArtifacts], bool | None]:
    """Compare just the trial note inside the saved user note block."""

    def read(text: str) -> list[str]:
        _, sep, rest = text.partition("$USER_NOTES_START$")
        body, stop, _ = rest.partition("$")
        if text.count("$USER_NOTES_START$") != 1 or not sep or not stop:
            raise ValueError("missing or ambiguous note block")
        rows = [line.strip() for line in body.splitlines() if line.strip()]
        if rows == ["0", "F"]:
            return []
        if len(rows) == 4 and rows[0] == "1" and rows[1] == str(len(rows[2])) and rows[3] == "F":
            return [rows[2]]
        raise ValueError("unexpected trial note count, length or flag")

    def changed(artifacts: ProbeArtifacts) -> bool | None:
        before, after = artifacts.saved_before(), artifacts.saved_after()
        if not before or not after:
            return None
        try:
            empty: list[str] = []
            one = [_NOTE]
            expected = (empty, one) if adding else (one, empty)
            actual = read(before), read(after)
            if actual[0] != expected[0]:
                return None
            return True if actual == expected else None
        except ValueError:
            return None

    return changed


_ADD = _emit("ADD_USER_NOTE", _NOTE)
for _command, _prepare, _target in (
    ("ADD_USER_NOTE", _geometry, _ADD),
    ("IMPORT_USER_NOTE", _geometry, _note_import),
    ("DELETE_USER_NOTE", _seq(_geometry, _ADD), _emit("DELETE_USER_NOTE")),
):
    _spec(
        command=_command,
        prelude=_prepare,
        build_target=_target,
        save_state=True,
        assert_effect=_notes(_command != "DELETE_USER_NOTE"),
        effect_note="the saved note block gains or loses the unique trial text",
    )


def _report(script: Script, workdir: Path) -> None:
    script.emit("EXPORT_SOLVER_ANALYSIS_SPREADSHEET", workdir / "report.txt")


def _appended(artifacts: ProbeArtifacts) -> bool | None:
    report = _read_log(artifacts.workdir / "report.txt") or ""
    control = _read_log(artifacts.workdir / "control.txt") or ""
    if not control.strip() or _NOTE in control or not report.strip():
        return None
    return True if _NOTE in {line.strip() for line in report.splitlines()} else None


_spec(
    command="USER_NOTES_APPEND_TO_OUTPUT",
    prelude=_seq(
        _geometry,
        _ADD,
        _emit("USER_NOTES_APPEND_TO_OUTPUT", "DISABLE"),
        _units_and_edges,
        _flow(steady=True),
        _start(),
        lambda script, workdir: script.emit(
            "EXPORT_SOLVER_ANALYSIS_SPREADSHEET", workdir / "control.txt"
        ),
    ),
    build_target=_emit("USER_NOTES_APPEND_TO_OUTPUT", "ENABLE"),
    epilogue=_report,
    assert_effect=_appended,
    timeout_s=180.0,
    effect_note="the loads export includes the unique note text",
)


def _coefficient_row(artifacts: ProbeArtifacts) -> bool | None:
    """Require measured lift before judging the exported derivative."""
    report = _read_log(artifacts.workdir / "lift.txt") or ""
    values = _read_log(artifacts.workdir / "stability.txt") or ""
    try:
        lift = next(
            float(row.split(",")[4])
            for row in report.splitlines()
            if row.strip().startswith("Total,")
        )
        slopes = [
            float(line.partition(",")[2])
            for line in values.splitlines()
            if line.partition(",")[0].strip() == "PYFS_DERIVATIVE"
        ]
    except (ValueError, IndexError, StopIteration):
        return None
    if not math.isfinite(lift) or not lift or len(slopes) != 1 or not math.isfinite(slopes[0]):
        return None
    return True if slopes[0] else None


_spec(
    command="COMPUTE_STABILITY_COEFFICIENTS",
    prelude=_seq(_solved_wing(), _COEFFICIENT),
    build_target=_emit("COMPUTE_STABILITY_COEFFICIENTS"),
    epilogue=_seq(
        lambda script, workdir: script.emit("STABILITY_TOOLBOX_EXPORT", workdir / "stability.txt"),
        lambda script, workdir: script.emit(
            "EXPORT_SOLVER_ANALYSIS_SPREADSHEET", workdir / "lift.txt"
        ),
    ),
    assert_effect=_coefficient_row,
    timeout_s=180.0,
    effect_note="the exported derivative of lift coefficient with incidence is finite and nonzero",
)


def _trip(script: Script, workdir: Path) -> None:
    path = workdir / "trip.txt"
    write_text(path, render_wake_edge_node_file([_FIRST]), encoding="ascii")
    script.emit(_TRIP, 0.0001, "MIDPOINT", path)


_IMPORTED = re.compile(
    r"(?im)^\s*1 (?:turbulent trip edge|trip edge|transition trip)s? (?:imported|added)\s*$"
)


def _trip_change(artifacts: ProbeArtifacts) -> bool | None:
    return True if _IMPORTED.search(artifacts.target_region()) else None


def _trip_deleted(artifacts: ProbeArtifacts) -> bool | None:
    """Calibrate the saved trip against the same geometry before its one import."""
    clean = _read_log(artifacts.workdir / "clean.fsm")
    seeded, result = artifacts.saved_before(), artifacts.saved_after()
    if not clean or not seeded or not result or not _IMPORTED.search(artifacts.log_before or ""):
        return None
    try:
        control, loaded, final = (
            _section(text, "MESH") + _section(text, "PHYSICS") for text in (clean, seeded, result)
        )
    except ValueError:
        return None
    if loaded == control:
        return None
    if final == loaded:
        return False
    return True if final == control else None


_spec(
    command=_TRIP,
    prelude=_geometry,
    build_target=_trip,
    assert_effect=_trip_change,
    effect_note="the target region reports one matched transition trip",
)


def _seed_trip(script: Script, workdir: Path) -> None:
    """Seed a known trip where the build carries the import introduced in 27.060."""
    if _TRIP in script.registry.for_version(script.version):
        _save("clean.fsm")(script, workdir)
        _trip(script, workdir)


_spec(
    command="DELETE_TRANSITION_TRIP",
    prelude=_seq(_geometry, _seed_trip),
    build_target=_emit("DELETE_TRANSITION_TRIP", 1),
    save_state=True,
    assert_effect=_trip_deleted,
    effect_note="deleting imported trip 1 restores the clean mesh and physics records",
)
