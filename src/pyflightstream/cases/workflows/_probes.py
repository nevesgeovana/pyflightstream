"""Probes and the sampled volume: probe points, lines, profiles and their frames.

:func:`_pproc_probes` emits the probe tables a row declares (points,
rectangles, circles, a profile file), :func:`_pproc_surface_probes` the
surface probes, and :func:`_pproc_sampled_volume` the sampled volume; each
probe is placed in the frame it names. A new probe shape joins
:func:`_emit_one_probe_table`.
"""

from __future__ import annotations

import csv
import math
import warnings
from collections.abc import (
    Callable,
)
from copy import deepcopy
from pathlib import (
    Path,
)

import numpy as np

from pyflightstream._errors import (
    InputValueError,
    PyflightstreamError,
    PyflightstreamWarning,
    warn,
)
from pyflightstream.cases import (
    EXPANDING_FRAMES,
    CampaignConfigError,
    ProbesSpec,
    SimCase,
)
from pyflightstream.cases._skipped_families import (
    leave_out_an_unplaced_rotor_frame,
    leave_out_what_the_row_cannot_take,
)
from pyflightstream.probes.layouts import circle_points, line_points, rectangle_points
from pyflightstream.script import (
    Script,
    helpers,
)

from ._clock import (
    unsteady_export_threshold,
)
from ._conventions import declared_run_type
from ._farfield import (
    declared_lattices,
    emit_declared_lattices,
    farfield_export_windows,
    farfield_probes,
    needs_fresh_probes,
)
from ._frames import (
    _ROTOR_FRAME_SPELLING,
    _UNNAMED_ROTOR_FRAME,
    _a_rotor_frame_the_row_leaves_out,
    _pproc_frame,
    _the_rotor_whose_frame_this_is,
)
from ._geometry import (
    planar_points,
    warn_declared_inside,
)
from ._names import (
    _artifact_of,
)
from ._probe_imports import _emit_probe_sets, _ProbeSet
from ._rows import (
    _from_metres,
    _rotor_of,
    _the_rotor_a_flat_row_turns,
    _variable,
)
from ._vocabulary import (
    CLOCK_MOTION_VARIABLE,
    NORMAL_PROBE_BUILDS,
    RESTART_FROM_VARIABLE,
    RESTART_ITERATIONS_VARIABLE,
    RESTART_VARIABLE,
    SIMULATION_LENGTH_UNIT,
    Frames,
)


def _pproc_surface_probes(case: SimCase, script: Script, frames: Frames) -> None:
    """Emit surface-property histories with their own identity and coordinate contract."""
    pproc = case.pproc
    if pproc is None or not pproc.surface_probes:
        return
    allowed = (
        next(
            arg.values
            for arg in script.entry("NEW_UNSTEADY_SOLVER_SURFACE_PROBE").args
            if arg.name == "parameter"
        )
        or ()
    )
    unavailable = [
        probe.parameter for probe in pproc.surface_probes if probe.parameter not in allowed
    ]
    if unavailable:
        raise CampaignConfigError(
            f"surface_probes {', '.join(unavailable)} unavailable on FlightStream "
            f"{script.version.canonical}; select parameters supported by this build"
        )
    invalid = [
        probe.parameter for probe in pproc.surface_probes if probe.parameter.startswith("BL_")
    ]
    if invalid:
        raise CampaignConfigError(
            f"surface_probes {', '.join(invalid)} refused: native 26.124 build 8172026 "
            "returned CP_FREE for these BL requests (RPT-083). That is the only build "
            "measured, and no verified surface-history route is recorded for these "
            "parameters on any build."
        )
    scale = _from_metres(case, script, "surface probe coordinates")
    script.surface_probe_layout.clear()
    for probe in pproc.surface_probes:
        what = f"surface probe {probe.name!r}"
        if _a_rotor_frame_the_row_leaves_out(case, frames, probe.frame, what):
            continue
        frame = (
            1
            if probe.frame == "REFERENCE"
            else _pproc_frame(case, frames, probe.frame, f"surface probe {probe.name!r}")
        )
        coordinates = [float(value) * scale for value in probe.point_m]
        plot_name = f"SURFACE_{probe.name}"
        script.emit(
            "NEW_UNSTEADY_SOLVER_SURFACE_PROBE",
            name=plot_name,
            parameter=probe.parameter,
            csys=frame,
            x=coordinates[0],
            y=coordinates[1],
            z=coordinates[2],
        )
        script.surface_probe_layout.append(
            {
                "name": probe.name,
                "plot_name": plot_name,
                "parameter": probe.parameter,
                "frame": probe.frame,
                "frame_index": frame,
                "point_m": list(probe.point_m),
                "command_point": coordinates,
                "simulation_length_unit": script.simulation_length_unit,
                "coordinate_contract": "named-frame-native-length",
                "sampling_kind": "native-surface-property",
                "command": "NEW_UNSTEADY_SOLVER_SURFACE_PROBE",
            }
        )


def _warn_steady_parameter_list(
    case: SimCase, probes: ProbesSpec, entry_number: int, *, normal: bool
) -> None:
    """Warn that a steady entry lists parameters, which only enable it (B10)."""
    # B10: on a steady run the list enables the entry and filters nothing.
    # stacklevel=3 is the caller of `_pproc_probes`, as it was when this sat inline.
    warn(
        f"case {case.sim_id!r}: {_artifact_of(case)} [[probes]] entry {entry_number} "
        f"(frame {probes.frame!r}) lists parameters, but on "
        + ('a normal probe entry (kind = "default") ' if normal else "a steady run ")
        + "this list only enables the entry; it does not filter the probe-points "
        "export's fixed set of variables. On an unsteady "
        + ("entry" if normal else "run")
        + " it selects the fluid-plot variables.",
        PyflightstreamWarning,
        stacklevel=3,
    )


def _refuse_unavailable_fluid_plot_parameters(
    case: SimCase, script: Script, probes: ProbesSpec
) -> None:
    """Refuse a fluid-plot parameter the run's build does not document (F05)."""
    # F05: a fluid plot's parameter must be one the run's build documents,
    # for a drawn entry and (F01) a cited profile alike.
    command = "UNSTEADY_SOLVER_NEW_FLUID_PLOT"
    entry = script.registry.for_version(script.version)[command]
    allowed = next(arg.values for arg in entry.args if arg.name == "parameter") or ()
    unsupported = [name for name in probes.parameters if name not in allowed]
    if unsupported:
        raise CampaignConfigError(
            f"case {case.sim_id!r}: fluid plot parameter(s) {', '.join(unsupported)} "
            f"are not available for {command} on FlightStream "
            f"{script.version.canonical} ({entry.citation}). "
            f"The parameters for this build are: {', '.join(allowed)}."
        )


def _record_probe_field(
    case: SimCase,
    script: Script,
    frames: Frames,
    probes: ProbesSpec,
    entry_number: int,
    *,
    first_vertex: int,
    vertex: int,
    unsteady: bool,
    normal: bool,
) -> None:
    """Record the layout of the sampled probe field an entry declares (FR-418)."""
    resolved_frame = _the_probe_frame(case, probes.frame)
    frame_index = (
        1
        if resolved_frame == "REFERENCE"
        else _pproc_frame(case, frames, resolved_frame, "the sampled probe field")
    )
    if not unsteady:
        # THE POINTS THE SOLVER WAS GIVEN, in the reference frame its
        # steady probe commands take, as the sampled volume records
        # them: the layout declared reference coordinates and carried
        # the frame-local ones, and the positions file named the local
        # frame, which a continued field refuses.
        for at, point in enumerate(script.probe_points):
            if first_vertex <= point[0] <= vertex:
                x, y, z = _in_the_reference_frame(
                    case, script, frame_index, resolved_frame, list(point[1:4])
                )
                script.probe_points[at] = (point[0], x, y, z, "REFERENCE")
    script.probe_field_layout.append(
        {
            "entry": entry_number,
            "id": f"probes[{entry_number}]",
            "offset": first_vertex - 1,
            "final_offset": first_vertex - 1,
            "count": vertex - first_vertex + 1,
            "set_count": vertex - first_vertex + 1,
            "import_phase": "init" if unsteady else "after-march",
            "kind": "probe-field",
            "probe_kind": probes.kind,
            "exports": ["history"] if unsteady else ["final"],
            "probe_ids": list(range(first_vertex, vertex + 1)),
            "frame": resolved_frame if unsteady else "REFERENCE",
            "frame_index": frame_index if unsteady else 1,
            "declared_frame": probes.frame,
            "coordinate_frame_index": frame_index if unsteady else 1,
            "command_coordinate_units": "m" if unsteady else script.simulation_length_unit,
            "coordinate_source": "emitted-local" if unsteady else "native-export-reference",
            "export_kind": "unsteady-fluid-plot" if unsteady else "steady-probe",
            "points_native": [
                list(point[1:4])
                for point in script.probe_points
                if first_vertex <= point[0] <= vertex
            ],
            "native_to_m": 1.0 / _from_metres(case, script, "probe field coordinates"),
            "formats": list(probes.field_formats),
            "reusable_inflow": probes.reusable_inflow,
            # FR-892: the product says which instant it holds.
            **({"sampled_at": "last-time-step"} if normal else {}),
        }
    )


def _pproc_probes(
    case: SimCase, script: Script, frames: Frames, *, unsteady: bool, analysis: bool
) -> None:
    """Emit every `[[probes]]` entry the artifact declares (FR-77, FR-81).

    All four builders create the declared probes. The export block selects
    `EXPORT_PROBE_POINTS` from the row's output names independently of run
    type, so steady and unsteady rows must both create the points they export.

    THE VERTEX COUNTER RUNS ACROSS THE ENTRIES (FR-77), because the plot name
    is `{parameter}{n}` and two entries restarting at 1 would write two plots to
    one name (the solver treating a repeated plot name as one plot is assumed, not
    measured in a committed report).

    NORMAL PROBES OF AN UNSTEADY ROW (FR-417) take the steady route: an
    unsteady row whose entries all state ``kind = "default"`` places none of
    them in INIT and creates them in ANALYSIS, after the time march, with the
    commands and in the order a steady row uses; the export block then
    updates and exports them once.
    """
    pproc = case.pproc
    if pproc is None:
        return
    if unsteady:
        _phased_declared_probes(case, script, frames, analysis=analysis)
        return
    if pproc.surface_probes:
        # NOT A REFUSAL: the unsteady rows of the same
        # artifact take these probes; this row skips them, said once by the plan.
        leave_out_what_the_row_cannot_take(
            case.sim_id,
            _artifact_of(case),
            "[[surface_probes]]",
            "needs an unsteady march, which the unsteady and unsteady_rotor run types "
            f"make, and this row is {declared_run_type(case) or 'steady'}",
        )
    if not analysis:
        return
    normal = False
    sampled = pproc.volume_section is not None or any(
        entry.field_formats or entry.reusable_inflow for entry in pproc.probes
    )
    # FR-455: a steady point whose far field lays probes starts from
    # none, as a sampled field does, so its export holds each point once.
    sampled = sampled or (not unsteady and needs_fresh_probes(case))
    declared: list[tuple[int, str, np.ndarray]] = []
    previous_layout = list(script.probe_field_layout)
    _open_the_probe_points(case, script, sampled=sampled, steady=not unsteady, normal=normal)
    # Number from the points that survive the opening, so a replaced survey restarts at 1.
    vertex = len(script.probe_points)
    declared_spans = {}
    for entry_number, probes in enumerate(pproc.probes, start=1):
        if not unsteady and probes.parameters:
            _warn_steady_parameter_list(case, probes, entry_number, normal=normal)
        if unsteady and probes.parameters:
            _refuse_unavailable_fluid_plot_parameters(case, script, probes)
        first_vertex = vertex + 1
        parts: dict[tuple[str, int], int] = {}
        vertex = _emit_one_probe_table(
            case, script, frames, probes, vertex, unsteady=unsteady, parts=parts
        )
        declared_spans[entry_number] = (first_vertex - 1, parts)
        declared.append(
            (
                entry_number,
                _the_probe_frame(case, probes.frame),
                np.array(
                    [p[1:4] for p in script.probe_points if first_vertex <= p[0] <= vertex],
                    dtype=float,
                ).reshape(-1, 3),
            )
        )
        if (probes.field_formats or probes.reusable_inflow) and vertex >= first_vertex:
            _record_probe_field(
                case,
                script,
                frames,
                probes,
                entry_number,
                first_vertex=first_vertex,
                vertex=vertex,
                unsteady=unsteady,
                normal=normal,
            )

    _pproc_sampled_volume(case, script, frames, vertex, unsteady=unsteady)
    # FR-455 and FR-1074: the far field's plane and lattice after
    # every declared point, then the inside-the-body check of the declared ones.
    _farfield_after_march(
        case, script, frames, enabled=not unsteady, separate=False, declared_spans=declared_spans
    )
    warn_declared_inside(case, declared)
    if sampled and previous_layout and previous_layout != script.probe_field_layout:
        raise CampaignConfigError(
            "a steady job changed its sampled field layout between points; "
            "run these points separately to retain each field's placement"
        )


def _farfield_after_march(
    case, script, frames, *, enabled: bool, separate: bool, declared_spans=None
) -> None:
    """Create conventional far-field points without touching declared fluid histories."""
    if not enabled or not needs_fresh_probes(case):
        return
    if separate and not any(
        kind == "farfield_probes" for _, _, kind in farfield_export_windows(case)
    ):
        script.emit("DELETE_PROBE_POINTS")
    vertex = 0 if separate else max((point[0] for point in script.probe_points), default=0)
    farfield_probes(
        case, script, vertex, unsteady=False, frames=frames, declared_spans=declared_spans
    )


def _phased_declared_probes(case, script, frames, *, analysis):
    """Keep fluid histories in INIT and assemble last-step points in ANALYSIS."""
    if not analysis:
        _fluid_entries(case, script, frames)
        return
    scratch, sets = _last_step_entries(case, script, frames)
    has_window = any(kind == "farfield_probes" for _, _, kind in farfield_export_windows(case))
    if not has_window and (sets or needs_fresh_probes(case)):
        script.emit("DELETE_PROBE_POINTS")
    farfield_probes(case, script, 0, unsteady=False, frames=frames, analysis_points=sets)
    points = _emit_probe_sets(script, sets, _from_metres(case, script, "probe coordinates"))
    _record_analysis_points(script, scratch, points)


def _fluid_entries(case, script, frames):
    """Emit only the history entries, retaining their plot vertex identities."""
    pproc = case.pproc
    _pproc_surface_probes(case, script, frames)
    vertex = len(script.probe_points)
    for number, probes in enumerate(pproc.probes, 1):
        if probes.kind == "default":
            continue
        _refuse_unavailable_fluid_plot_parameters(case, script, probes)
        first = vertex + 1
        vertex = _emit_one_probe_table(case, script, frames, probes, vertex, unsteady=True)
        if vertex >= first:
            _record_probe_field(
                case,
                script,
                frames,
                probes,
                number,
                first_vertex=first,
                vertex=vertex,
                unsteady=True,
                normal=False,
            )
    _pproc_sampled_volume(case, script, frames, vertex, unsteady=True)


def _last_step_entries(case, script, frames):
    """Collect validated native placements without emitting to the main script."""
    pproc = case.pproc
    scratch = deepcopy(script)
    scratch.probe_points.clear()
    scratch.probe_field_layout.clear()
    sets = []
    for number, probes in enumerate(pproc.probes, 1):
        if probes.kind != "default":
            continue
        first = len(scratch.probe_points) + 1
        _warn_steady_parameter_list(case, probes, number, normal=True)
        parts = {}
        vertex = _emit_one_probe_table(
            case, scratch, frames, probes, first - 1, unsteady=False, parts=parts
        )
        if vertex >= first:
            _record_probe_field(
                case,
                scratch,
                frames,
                probes,
                number,
                first_vertex=first,
                vertex=vertex,
                unsteady=False,
                normal=True,
            )
        if vertex < first:
            continue
        record = scratch.probe_field_layout[-1]
        points = [tuple(point[1:4]) for point in scratch.probe_points[first - 1 : vertex]]
        if probes.points_file and probes.scale == "m" and probes.frame == "REFERENCE":
            rows = list(
                csv.reader(
                    Path(probes.resolved_points_file).read_text(encoding="utf-8-sig").splitlines()
                )
            )[1:]
            points = [(*point, int(row[3])) for point, row in zip(points, rows, strict=True)]
        sets.append(
            _ProbeSet(
                f"probes[{record['entry']}]", points, "default", records=[record], parts=parts
            )
        )
    section = pproc.volume_section
    if section is not None and section.kind == "default":
        first = len(scratch.probe_points)
        layouts = len(scratch.probe_field_layout)
        _pproc_sampled_volume(case, scratch, frames, first, unsteady=False)
        if len(scratch.probe_field_layout) > layouts:
            record = scratch.probe_field_layout[-1]
            points = [tuple(point[1:4]) for point in scratch.probe_points[first:]]
            record["count"] = len(points)
            record["sampled_at"] = "last-time-step"
            record["import_phase"] = "after-march"
            sets.append(_ProbeSet("volume_section", points, "default", records=[record]))
    return scratch, sets


def _record_analysis_points(script, scratch, points):
    """Use the offsets recorded while each declaration was appended."""
    for record in scratch.probe_field_layout:
        first = record["final_offset"] + 1
        record["probe_ids"] = list(range(first, first + record["count"]))
    script.probe_field_layout.extend(scratch.probe_field_layout)
    if not script.probe_points:
        script.probe_points.extend(
            (index, *point[:3], "REFERENCE") for index, point in enumerate(points, 1)
        )


def _open_the_probe_points(
    case: SimCase, script: Script, *, sampled: bool, steady: bool, normal: bool
) -> None:
    """Delete and forget earlier probe points where this emission replaces them.

    A sampled field starts from no probe point. FR-890: so do the normal
    probes of a row with a per-step window, which the exports script of the
    window's first step already created; the creation after the march deletes
    them first, so the final export holds each point once.

    SO DOES EVERY STEADY CREATION. A steady sweep run as one script creates its
    probes after each point's solve, and a grouped job restates a point's
    creation into an instance that still holds the earlier point's: the points
    persist across solves, as the sections did (RPT-148), so each later export
    held every point once per earlier point, under vertex numbers that restarted
    at 1 in the positions file.
    """
    if sampled:
        if steady:
            script.emit("DELETE_PROBE_POINTS")
        script.probe_points.clear()
        script.probe_field_layout.clear()
    elif normal:
        if _has_a_per_step_window(case, script):
            script.emit("DELETE_PROBE_POINTS")
    elif steady and case.pproc is not None and case.pproc.probes:
        script.emit("DELETE_PROBE_POINTS")
        script.probe_points.clear()


def _has_a_per_step_window(case: SimCase, script: Script) -> bool:
    """Whether the row exports at every step of a window, stated or from [time_averaging].

    THE THRESHOLD ITSELF ANSWERS, not the stated keys: a ``[time_averaging]``
    window builds a per-step window with no key stated, and its exports update
    and export the normal probes at every step, so the first exporting step must
    create them, as it does for a stated key (FR-890).
    """
    return unsteady_export_threshold(case, version=script.version) is not None


def _warn_of_unmeasured_normal_probes(case: SimCase, script: Script) -> None:
    """Warn where normal probes of a march run on a build no run measured them on (FR-3404).

    They are emitted as on the measured builds (:data:`NORMAL_PROBE_BUILDS`,
    RPT-153); the warning names the build, which a probe on it settles.
    """
    if declared_run_type(case) not in ("unsteady", "unsteady_rotor") or case.pproc is None:
        return
    if any(entry.kind == "default" for entry in case.pproc.probes):
        if script.version.canonical not in NORMAL_PROBE_BUILDS:
            warn(
                f"case {case.sim_id!r}: the normal probes (kind = 'default') of this unsteady "
                f"run are emitted on FlightStream {script.version.canonical}, where no run has "
                f"measured them yet; they were measured on "
                f"{' and '.join(NORMAL_PROBE_BUILDS)}. Use kind = 'instantaneous' for a "
                "history the fluid plots record on every build.",
                PyflightstreamWarning,
                stacklevel=3,
            )


def _normal_probes_of(case: SimCase) -> bool:
    """Whether any declared entry needs the final probe-points export.

    Default entries can coexist with instantaneous entries and a sampled
    volume; post keeps their final samples and histories in separate tables.
    """
    pproc = case.pproc
    if pproc is None:
        return False
    try:
        return pproc.samples_normal_probes()
    except CampaignConfigError as error:
        raise CampaignConfigError(
            f"case {case.sim_id!r}: the pproc artifact {case.pproc_id!r} {error}"
        ) from error


#: FR-417: the commands that create the probe points of a normal entry.
_PROBE_POINT_COMMANDS = frozenset(
    {"DELETE_PROBE_POINTS", "NEW_PROBE_LINE", "NEW_PROBE_POINT", "PROBE_POINTS_IMPORT"}
)

#: One recorded emission: the command, its positional and its keyword arguments.
RecordedCommand = tuple[str, tuple[object, ...], dict[str, object]]


class _ProbePointRecorder:
    """Keep accepted post-march probe commands through Script's observation hook."""

    def __init__(self, script: Script) -> None:
        self.script = Script(script.version, registry=script.registry)
        self.recorded: list[RecordedCommand] = []
        self.recorded_text = ""
        self._marched = False

    def observe(
        self,
        name: str,
        args: tuple[object, ...],
        kwargs: dict[str, object],
        text: str,
        from_line: bool,
    ) -> None:
        """Keep probe creation after START_SOLVER, excluding row setup lines."""
        if self._marched and not from_line and name in _PROBE_POINT_COMMANDS:
            self.recorded.append((name, args, kwargs))
            self.recorded_text += text
        self._marched = self._marched or name == "START_SOLVER"


def _built_from_the_mesh(
    case: SimCase, script: Script, build: Callable[[SimCase, Script], None]
) -> _ProbePointRecorder:
    """Build the row from the mesh on a scratch script that is never written (FR-889, FR-890).

    Raises
    ------
    CampaignConfigError
        The row cannot be built from the mesh, so where its normal probes are
        placed is unknown; the message names the entries and the remedy.
    """
    scratch = _ProbePointRecorder(script)
    from pyflightstream.cases.windows import RESTART_STEP_OFFSET_VARIABLE

    restart = {
        RESTART_VARIABLE,
        RESTART_FROM_VARIABLE,
        RESTART_ITERATIONS_VARIABLE,
        RESTART_STEP_OFFSET_VARIABLE,
    }
    variables = {key: value for key, value in case.variables.items() if key not in restart}
    try:
        with warnings.catch_warnings(), scratch.script.observe_commands(scratch.observe):
            warnings.simplefilter("ignore")
            build(case.model_copy(update={"variables": variables}), scratch.script)
    except PyflightstreamError as error:
        count = len(case.pproc.probes) if case.pproc is not None else 0
        entries = ", ".join(str(number) for number in range(1, count + 1))
        raise CampaignConfigError(
            f"case {case.sim_id!r}: its pproc artifact {case.pproc_id!r} samples normal "
            f"probes (entries {entries}), which are created where the row's full script "
            f"places them, and that script cannot be built here ({error}). A continued "
            "march never created them. Run the row again from the mesh: name the point in "
            "force_rerun (CLI: --force-rerun) of run_matrix, as in "
            "pyfs-matrix run --force-rerun <point>."
        ) from error
    for name, payload in scratch.script.pending_input_files.items():
        if name in scratch.recorded_text or name in scratch.script.pending_input_files.get(
            "farfield_window_create.txt", ""
        ):
            script.park_input_file(name, payload)
    return scratch


def _normal_probes_of_a_continuation(
    case: SimCase,
    script: Script,
    build: Callable[[SimCase, Script], None],
) -> list[RecordedCommand]:
    """Return the probe-point commands a continuation emits after its march (FR-889).

    A stopped march saved its state before the full script created its normal
    probes, so the continuation creates them after the continued march, with
    the commands and the order of the full script. Those depend on where the
    full script placed its frames, which a continuation does not emit (FR-396):
    the row is built from the mesh on a scratch script, which is never written,
    and its probe-point commands, positions and layout are taken from there.
    Empty for a row whose probes are not normal, which then emits as before.
    """
    probes = case.pproc is not None and (_normal_probes_of(case) or needs_fresh_probes(case))
    if not probes and case.fsi is None:
        return []
    scratch = _built_from_the_mesh(case, script, build)
    if case.fsi is not None:
        from ..fsi_workspace import CALLBACK_FILE, FAMILY_FILE, NODES_FILE, POST_FILE

        for name in (CALLBACK_FILE, FAMILY_FILE, NODES_FILE, POST_FILE, case.fsi.node_map_file):
            if name not in script.pending_input_files:
                script.park_input_file(name, scratch.script.pending_input_files[name])
    if not probes:
        return []
    script.probe_points[:] = scratch.script.probe_points
    script.probe_field_layout[:] = scratch.script.probe_field_layout
    script.farfield_layout[:] = scratch.script.farfield_layout
    return scratch.recorded


def _creation_of_normal_probes(
    case: SimCase, script: Script, build: Callable[[SimCase, Script], None]
) -> str:
    """Return the window-start import of sets needed by avg_window entries.

    The parked command block contains only window sets. Final-only sets are
    imported after the march, and a row without window sets returns no lines.
    """
    if declared_run_type(case) not in ("unsteady", "unsteady_rotor"):
        return ""
    if case.pproc is None or not (_normal_probes_of(case) or needs_fresh_probes(case)):
        return ""
    if not _has_a_per_step_window(case, script):
        return ""
    creation = _built_from_the_mesh(case, script, build).script.pending_input_files.get(
        "farfield_window_create.txt", ""
    )
    return creation.decode("utf-8") if isinstance(creation, bytes) else creation


#: FR-91: the simulation subfolder for generated probe positions, per SIM
#: and not per point. A user-cited survey (FR-80) stays under workspace
#: inputs/profiles and is imported by the absolute path resolved by binding
#: (GOAL-021 item 2).
PROBE_PROFILE_DIR = "profiles"

#: FR-91: the ordered probe-position columns shared by the run writer and
#: post reader. cases is the deepest layer both readers import.
PROBE_POSITION_COLUMNS: tuple[str, ...] = ("PROBE", "X", "Y", "Z", "FRAME")

#: The first line of every probe positions file the run writer creates, above the
#: header: what tells the writer's own file from a user's file that carries the same
#: header. The readers skip it, and a file written before it existed has none.
PROBE_POSITIONS_MARKER = "# pyflightstream probe positions"


def _read_probe_profile(path: str, *, volume_only: bool = False) -> list[list[float]]:
    """Read the counted X,Y,Z,TYPE profile defined by PROBE_POINTS_IMPORT.

    Both surface (0) and volume (1) rows supply fixed vertices to unsteady
    fluid plots. The type does not change the fluid-plot sampling command.

    With ``volume_only`` (a steady row whose profile is scaled, transformed
    into the reference frame, or requested as a field and expanded into
    ``NEW_PROBE_POINT VOLUME``), a surface row is refused by
    number: a surface probe and a point in the flow are different
    observations, and expanding one as the other would sample the wrong
    quantity under the right coordinates.
    """
    try:
        with Path(path).open(encoding="utf-8-sig", newline="") as handle:
            rows = list(csv.reader(handle))
        if not rows or len(rows[0]) != 1:
            raise InputValueError("the first line must contain the point count")
        count = int(rows[0][0])
        if count < 0 or len(rows) - 1 != count:
            blank = sum(1 for row in rows[1:] if not row)
            note = f" ({blank} of them blank lines; remove them)" if blank else ""
            raise InputValueError(
                f"declares {count} points but contains {len(rows) - 1} rows{note}"
                ". Make the declared count match the rows."
            )
        points = []
        for number, row in enumerate(rows[1:], start=1):
            if len(row) != 4 or row[3].strip() not in ("0", "1"):
                raise InputValueError(f"point {number} must be X,Y,Z,TYPE with TYPE 0 or 1")
            if volume_only and row[3].strip() == "0":
                raise InputValueError(
                    f"point {number}: a surface TYPE 0 row cannot be expanded as a "
                    "volume probe; a steady row that scales or transforms a survey, "
                    "or requests a field, volume section or reusable inflow, expands "
                    "every cited point in the flow. Cite TYPE 1 rows for that route. "
                    "A TYPE 0 survey needs the native import: REFERENCE frame, scale "
                    "m, and no field request."
                )
            point = [float(value) for value in row[:3]]
            if not all(math.isfinite(value) for value in point):
                raise InputValueError(
                    f"point {number} has a non-finite coordinate. Replace it with a finite number."
                )
            points.append(point)
        return points
    except (OSError, UnicodeError, ValueError, csv.Error) as error:
        raise CampaignConfigError(f"probe profile {path!r} cannot be read: {error}") from error


def _record_probe_line_frame(script: Script, points: list[list[float]], frame: str) -> None:
    """Retain declared coordinates after the helper records reference coordinates."""
    first = len(script.probe_points) - len(points)
    for offset, point in enumerate(points):
        script.probe_points[first + offset] = (
            first + offset + 1,
            float(point[0]),
            float(point[1]),
            float(point[2]),
            frame,
        )


def _emit_surveyed_probes(case, script, probes, vertex: int, *, unsteady: bool) -> int | None:
    """Emit the import of a cited survey, returning the vertex count after it.

    None where the entry is not one the solver imports whole, so the caller places
    its points itself.
    """
    if probes.points_file:
        from pyflightstream.probes import emit_probe_import

        # Import by the absolute path resolved at binding (GOAL-021 item 2).
        # Refuse an unresolved citation: the file is not staged into the submitted
        # point's working directory.
        if not probes.resolved_points_file:
            raise CampaignConfigError(
                f"case {case.sim_id!r}: a probe entry cites the survey "
                f"{probes.points_file!r} and nothing resolved it to a file. A cited survey "
                "is resolved against the workspace's inputs/profiles/ when the row binds, so "
                "build this case through the workspace (plan_matrix or run_matrix)."
            )
        if (
            not unsteady
            and case.pproc.volume_section is None
            and not any(entry.field_formats or entry.reusable_inflow for entry in case.pproc.probes)
            # IN ROTOR RADII the file's numbers are not the positions, and the
            # import takes them as written: the lattice below scales them, as
            # the unsteady and the sampled routes do (FR-80).
            and probes.scale == "m"
            and probes.frame.strip().upper() == "REFERENCE"
        ):
            # A script that has established no unit (a saved geometry whose header
            # states none, no explicit setup key) is in the solver's default, the
            # metre (P0400-INTEGFIX-PROBE-UNITS).
            emit_probe_import(
                script,
                probes.resolved_points_file,
                units=script.simulation_length_unit or SIMULATION_LENGTH_UNIT,
            )
            # L4 (F-067, 26.124 and 26.125, namespace 63503b6a, F-067/analysis.json):
            # imported and drawn probes share ONE id space, the import rows first.
            # The survey's points advance the counter, so a probe drawn after it
            # is numbered after them and its recorded id is the solver's row.
            try:
                imported = _read_probe_profile(probes.resolved_points_file)
            except CampaignConfigError:
                # A survey not readable where the script is built (it is staged to the
                # solver machine) has no count to advance by; the import itself stands.
                imported = []
            for point in imported:
                vertex += 1
                script.probe_points.append(
                    (vertex, float(point[0]), float(point[1]), float(point[2]), "REFERENCE")
                )
            return vertex
    return None


def _entry_name(case: SimCase, declared: ProbesSpec) -> str:
    """Return how a message names the `[[probes]]` entry ``declared``, by its position."""
    entries = case.pproc.probes if case.pproc is not None else []
    number = next((n for n, entry in enumerate(entries, start=1) if entry is declared), None)
    return f"[[probes]] entry {number}" if number is not None else "a [[probes]] entry"


def _leave_out_the_entry(case: SimCase, declared: ProbesSpec, frame: str) -> None:
    """Say that the `[[probes]]` entry ``declared`` is ignored on this row (laid in ``frame``)."""
    leave_out_an_unplaced_rotor_frame(
        case.sim_id, _artifact_of(case), _entry_name(case, declared), frame
    )


def _an_unplaced_frame_the_row_leaves_out(
    case: SimCase, script: Script, frame: int, name: str, entry: str | ProbesSpec
) -> bool:
    """Leave out an entry laid in reference coordinates from a frame of unknown pose.

    A steady probe, and a probe or volume section an unsteady row samples once
    after the march (``kind = "default"``), is placed in REFERENCE coordinates
    computed from where this script placed its frame
    (:func:`_in_the_reference_frame`). A row's ``ROTATE`` of a rotor alias turns
    that rotor's ``<ALIAS>_SMRP`` and ``<ALIAS>_RMRP`` with it, and the placement
    ledger follows the turn (``ROTATE_COORDINATE_SYSTEM``, right-handed), so such
    an entry is PLACED in the turned frame. Only a frame whose pose this script
    does not know (an opened project carries it, or a command the ledger does
    not follow moved it) leaves the entry out, WARNED AND SKIPPED once per
    campaign and never refused: the row plans
    and every other entry is emitted. Returns True when the entry is left out.
    ``entry`` is the message's name for it, or the declared `[[probes]]` entry,
    named by its position only when it is left out.
    """
    if frame == 1:
        return False
    placement = script.frame_placements.get(frame)
    if placement is not None and placement.origin is not None and placement.axes is not None:
        return False
    leave_out_what_the_row_cannot_take(
        case.sim_id,
        _artifact_of(case),
        entry if isinstance(entry, str) else _entry_name(case, entry),
        f"is laid in the frame {name!r}, whose pose this script does not know on this row (an "
        "opened project carries it, or a command the script does not follow moved it), and the "
        "entry is placed in reference coordinates computed from that pose. On an unsteady row, "
        'kind = "instantaneous" hands the solver the frame itself',
    )
    return True


def _the_frame_the_entry_lands_in(
    case: SimCase,
    script: Script,
    frames: Frames,
    declared: ProbesSpec,
    probes: ProbesSpec,
    *,
    unsteady: bool,
) -> int | None:
    """Return the index of the frame a `[[probes]]` entry is laid in, or None to leave it out.

    ``probes`` is ``declared`` with its frame resolved (:func:`_the_probe_frame`).
    """
    # A PROBE TABLE NAMES ONE ROTOR'S FRAME, and a row that does not place
    # that frame leaves the entry out, warned and never refused: one artifact
    # serves the power-on row that places PUSHER_RMRP and the power-off row
    # that places PUSHER_SMRP only. A frame NO declared rotor owns is still
    # refused below, by `_pproc_frame`, because it cannot come right on
    # another row.
    if (
        EXPANDING_FRAMES.get(probes.frame.strip().upper()) is None
        and _ROTOR_FRAME_SPELLING.search(probes.frame.strip().upper()) is not None
        and (
            _the_rotor_whose_frame_this_is(case, probes.frame) is not None
            or _UNNAMED_ROTOR_FRAME.match(probes.frame.strip().upper()) is not None
        )
        and frames.get(probes.frame) is None
    ):
        _leave_out_the_entry(case, declared, probes.frame)
        return None
    frame = (
        1
        if probes.frame == "REFERENCE"
        else _pproc_frame(case, frames, probes.frame, "the probe lines")
    )
    if not unsteady and _an_unplaced_frame_the_row_leaves_out(
        case, script, frame, probes.frame, declared
    ):
        return None
    return frame


def _emit_one_probe_table(
    case, script, frames, probes, vertex: int, *, unsteady: bool, parts=None
) -> int:
    """Emit one `[[probes]]` entry, returning the vertex count after it."""
    entry_start = vertex
    if not probes.parameters:
        return vertex
    imported_count = _emit_surveyed_probes(case, script, probes, vertex, unsteady=unsteady)
    if imported_count is not None:
        return imported_count
    if not (
        probes.points_file
        or probes.lines
        or probes.rectangles
        or probes.circles
        or probes.lattices
        or probes.grids
    ):
        return vertex
    declared = probes
    probes = probes.model_copy(update={"frame": _the_probe_frame(case, probes.frame)})
    frame = _the_frame_the_entry_lands_in(case, script, frames, declared, probes, unsteady=unsteady)
    if frame is None:
        return vertex
    scale = 1.0
    if probes.scale == "rotor_radius":
        scale = _the_radius_the_probe_lines_are_in(case, probes.frame) / 2.0
    # Both forms above are physical metres; the frame ledger and solver are
    # in native simulation units. Convert before placement and recording.
    native_per_m = _from_metres(case, script, "probe coordinates")
    scale *= native_per_m
    # RPT-083: fluid-plot VERTEX consumes metres even in a MILLIMETER
    # simulation. Keep the recorded local points in native units, then
    # convert only this command boundary back to SI. Steady probes differ.
    for line in probes.lines:
        for point in line_points(line.start, end=line.end, points=probes.points, scale=scale):
            vertex += 1
            # FR-91. RECORDED BY THE LOOP THAT PLACES IT, so the position a
            # reader is given is the position the solver was given. It is
            # recorded for BOTH run types: a steady export carries its own
            # X, Y and Z and still never names the frame they are in, and a
            # table of coordinates that does not say which frame is as
            # unplaceable as one carrying none.
            if unsteady:
                script.probe_points.append(
                    (vertex, float(point[0]), float(point[1]), float(point[2]), probes.frame)
                )
                for parameter in probes.parameters:
                    script.emit(
                        "UNSTEADY_SOLVER_NEW_FLUID_PLOT",
                        frame=frame,
                        parameter=parameter,
                        name=f"{parameter}{vertex}",
                        vertex=" ".join(str(value / native_per_m) for value in point),
                    )

    if not unsteady:
        # FR-81: a steady row creates the probe points it exports. Emit one
        # NEW_PROBE_LINE per declared line outside the per-line setup loop (B04),
        # using its point count and endpoints. Coordinate scaling matches the
        # unsteady vertices, so rotor_radius selects the same disk in both types.
        # NEW_PROBE_LINE takes no frame: transform endpoints into the reference
        # frame using the frame placed by this script (B30). The unsteady route
        # passes the frame to its command. The behavior of an unpaired probe
        # export is unmeasured; the package must emit the creation commands.
        ends = [
            _in_the_reference_frame(
                case, script, frame, probes.frame, [v * scale for v in line.start]
            )
            + _in_the_reference_frame(
                case, script, frame, probes.frame, [v * scale for v in line.end]
            )
            for line in probes.lines
        ]
        # THROUGH THE SCRIPT HELPER (PFS-2140.001): the public helper is what the
        # workspace runs, so the two cannot disagree on the command's grammar.
        for line, (first_x, first_y, first_z, last_x, last_y, last_z) in zip(
            probes.lines, ends, strict=True
        ):
            helpers.probe_line(
                script,
                points=probes.points,
                start=(first_x, first_y, first_z),
                end=(last_x, last_y, last_z),
            )
            # The helper records reference coordinates; workflow records retain
            # the declared local frame used by the field-layout join.
            _record_probe_line_frame(
                script,
                line_points(line.start, end=line.end, points=probes.points, scale=scale),
                probes.frame,
            )

    # FR-79: rectangles and circles are emitted point by point so one
    # declaration produces the same sampling on steady and unsteady paths.
    # Unsteady rows place vertices with fluid plots; steady rows use
    # NEW_PROBE_POINT, the per-vertex verb beside the survey line.
    lattice: list[list[float]] = []
    if probes.points_file:
        lattice += [
            [value * scale for value in point]
            for point in _read_probe_profile(probes.resolved_points_file, volume_only=not unsteady)
        ]
    for index, rectangle in enumerate(probes.rectangles):
        _record_component(parts, ("rectangle", index), vertex - entry_start + len(lattice))
        lattice += rectangle_points(rectangle, scale=scale)
    for circle in probes.circles:
        lattice += circle_points(circle, scale=scale)
    lattice += planar_points(case, probes, native_per_m)
    surveyed = _survey_components(
        case,
        probes,
        native_per_m,
        unsteady=unsteady,
        offset=vertex - entry_start + len(lattice),
        parts=parts,
    )
    by_probes = not unsteady and frame == 1 and bool(surveyed)
    for points, emit in ((lattice, True), (surveyed, not by_probes)):
        vertex = _lay_points(
            case,
            script,
            probes,
            points,
            vertex,
            frame=frame,
            unsteady=unsteady,
            native_per_m=native_per_m,
            emit=emit,
        )
    if by_probes:
        emit_declared_lattices(case, script, probes, native_per_m)
    return vertex


def _record_component(parts, key, offset):
    """Keep a component's relative position when the caller records declarations."""
    if parts is not None:
        parts[key] = offset


def _survey_components(case, probes, native_per_m, *, unsteady, offset, parts):
    """Lay each declared lattice and retain its position within the entry."""
    surveyed: list[list[float]] = []
    for index, shape in enumerate(probes.lattices):
        _record_component(parts, ("lattice", index), offset + len(surveyed))
        surveyed.extend(
            declared_lattices(
                case,
                probes.model_copy(update={"lattices": [shape]}),
                native_per_m,
                unsteady=unsteady,
            )
        )
    return surveyed


def _lay_points(
    case: SimCase,
    script: Script,
    probes: ProbesSpec,
    points: list[list[float]],
    vertex: int,
    *,
    frame: int,
    unsteady: bool,
    native_per_m: float,
    emit: bool = True,
) -> int:
    """Record and place an entry's points one vertex each; return the vertex count after them.

    ``emit`` False counts a steady point and leaves its creation and recording
    to the caller, which emits the declared lattices through the probes home.
    """
    for point in points:
        vertex += 1
        # FR-91, and the lattice reaches here for BOTH run types, so one
        # append covers a rectangle and a circle on either path.
        record = (vertex, float(point[0]), float(point[1]), float(point[2]), probes.frame)
        if unsteady:
            script.probe_points.append(record)
            for parameter in probes.parameters:
                script.emit(
                    "UNSTEADY_SOLVER_NEW_FLUID_PLOT",
                    frame=frame,
                    parameter=parameter,
                    name=f"{parameter}{vertex}",
                    vertex=" ".join(str(value / native_per_m) for value in point),
                )
        elif emit:
            # A fluid probe is a VOLUME point, matching helpers.probe_points and
            # survey-file TYPE 1 (G47). The command requires its type on every build.
            # It takes no frame, so transform the point into the reference frame as
            # for a steady line's endpoints (B30).
            x, y, z = _in_the_reference_frame(case, script, frame, probes.frame, list(point))
            helpers.probe_points(script, [(x, y, z)], kind="VOLUME")
            script.probe_points[-1] = record
    return vertex


def _in_the_reference_frame(
    case: SimCase, script: Script, frame: int, name: str, point: list[float]
) -> list[float]:
    """Carry a point stated in a pproc's frame into the reference frame, rounded as emitted.

    A steady row's probe commands, ``NEW_PROBE_LINE`` and ``NEW_PROBE_POINT``, take
    no frame: their coordinates are the reference frame's. A point declared in
    another frame is placed by where THIS SCRIPT put that frame (the ledger of
    :attr:`~pyflightstream.script.Script.frame_placements`), p = o + x ex + y ey + z ez;
    a frame whose placement the script does not follow is refused by name rather
    than guessed, because a probe placed from a stale origin samples the wrong
    point and is recorded at the right one.
    """
    if frame == 1:
        return [round(value, 5) for value in point]
    placement = script.frame_placements.get(frame)
    if placement is None or placement.origin is None or placement.axes is None:
        raise CampaignConfigError(
            f"case {case.sim_id!r}: the pproc artifact {case.pproc_id!r} places probes in the "
            f"frame {name!r}, and this script does not follow where that frame stands, so a "
            "steady row, whose probe commands take reference-frame coordinates, cannot place "
            "them. State the probes in a frame the reference declares, or in the reference frame."
        )
    origin = placement.origin
    # UNIT AXES: the axes are normalised here. Without that, an x_axis of
    # length 2 in [[frames]] would double every probe's distance from the origin
    # on this route, while the unsteady route, which hands the solver the frame,
    # is assumed to place the same declaration at its stated distance (the
    # solver's reading of a non-unit axis is not measured in a committed report).
    axes = []
    for axis in placement.axes:
        length = math.sqrt(sum(float(value) ** 2 for value in axis))
        if length == 0.0:
            raise CampaignConfigError(
                f"case {case.sim_id!r}: the pproc artifact {case.pproc_id!r} places probes in "
                f"the frame {name!r}, one of whose axes has zero length as the script placed "
                "it, so it points nowhere. Give the frame an x_axis and a y_axis that are not "
                "zero and not parallel."
            )
        axes.append([float(value) / length for value in axis])
    ex, ey, ez = axes
    for first, second in ((ex, ey), (ey, ez), (ex, ez)):
        if abs(sum(a * b for a, b in zip(first, second, strict=True))) > 1e-6:
            raise CampaignConfigError(
                f"case {case.sim_id!r}: the pproc artifact {case.pproc_id!r} places probes in "
                f"the frame {name!r}, whose axes are not square to each other as the script "
                "placed it, so a point stated in it has no single position. Give the frame "
                "an x_axis and a y_axis at right angles."
            )
    return [
        round(origin[i] + point[0] * ex[i] + point[1] * ey[i] + point[2] * ez[i], 5)
        for i in range(3)
    ]


def _the_probe_frame(case: SimCase, stated: str) -> str:
    """Resolve an unstated probe frame to a rotor THIS ROW TURNS (FR-65).

    The default hub depends on the rotors this row turns, so it is resolved
    here when the artifact states no frame.

    The rotors a row TURNS are the ones its motions name, and the clock
    identifies which rotor supplies the default hub. The reference alone
    cannot choose among several rotors.

    Raises
    ------
    CampaignConfigError
        The row turns several rotors and the artifact states no frame, so
        which of them the lines are laid out in is unanswered. Naming the
        candidates is the useful half of the refusal.
    """
    if stated.strip():
        return stated.strip()
    moved = (_rotor_of(case, record) for record in case.motions)
    turning = [block.alias for block in moved if block is not None]
    if not turning:
        block = _the_rotor_a_flat_row_turns(case)
        if block is not None:
            return f"{block.alias}_SMRP"
        # A ROW THAT TURNS NOTHING lays its lines in the moment frame, which
        # is where an unstated frame put them on a rotorless run before this
        # release too.
        if not case.rotors:
            return "MRP"
        declared = ", ".join(sorted(case.rotors))
        raise CampaignConfigError(
            f"case {case.sim_id!r}: the pproc artifact {case.pproc_id!r} states no frame "
            f"for its probe lines, and the reference declares more than one rotor "
            f"({declared}) while the row moves none of them, so there is no hub to lay "
            "them out about. Write the frame, as <ALIAS>_SMRP."
        )
    if len(set(turning)) == 1:
        return f"{turning[0]}_SMRP"
    # THE CLOCK ALREADY NAMES THE ROTOR THE ROW IS ABOUT, so a row that
    # states it has answered this question too.
    clock = str(_variable(case, CLOCK_MOTION_VARIABLE) or "").strip()
    for alias in turning:
        if alias.casefold() == clock.casefold():
            return f"{alias}_SMRP"
    raise CampaignConfigError(
        f"case {case.sim_id!r}: the pproc artifact {case.pproc_id!r} states no frame for "
        f"its probe lines and this row turns {', '.join(sorted(set(turning)))}, so which "
        "rotor's disk they are laid out over is unanswered. Write the frame in the "
        "artifact, as <ALIAS>_SMRP; an unstated frame is only an answer where one rotor "
        "turns."
    )


def _the_radius_the_probe_lines_are_in(case: SimCase, frame: str) -> float:
    """Return the diameter a probe table's ``rotor_radius`` is measured against (FR-65).

    THE ROTOR THE LINES ARE LAID OUT ON, which is the one whose frame the
    table names: the nine lines cross the disk of the rotor they are
    measured in, so `frame = "PUSHER_SMRP"` means pusher radii. The reference
    states a diameter PER ROTOR (FR-60): one number for the whole
    configuration cannot be right for a 1.20 m lifter and a 1.80 m pusher
    at once, and reading the configuration's would have laid the reference lifter
    probes out over the pusher's disk without saying so.

    A frame that is not a rotor's falls back to the reference's own
    rotor diameter, which is what every artifact written before this
    release meant and what keeps them reading.
    """
    alias = _the_rotor_whose_frame_this_is(case, frame)
    if alias is not None:
        return case.rotors[alias].diameter_m
    diameter = None if case.reference is None else case.reference.rotor_diameter
    if diameter is None:
        declared = ", ".join(sorted(case.rotors)) or "none"
        raise CampaignConfigError(
            f"case {case.sim_id!r}: the pproc artifact {case.pproc_id!r} lays its probe "
            f"lines out in rotor radii and names the frame {frame!r}, which is not a "
            f"rotor's, so there is no rotor to take a radius from. The rotors the "
            f"reference declares are {declared}, and each carries its own diameter_m; "
            f"name one of their frames (<ALIAS>_SMRP), or state a rotor diameter on "
            'the reference, or write the lines in metres (scale = "m").'
        )
    return diameter


def _pproc_sampled_volume(case, script, frames, vertex: int, *, unsteady: bool) -> None:
    """Sample a declared volume plane without using the FSM's section indices."""
    section = case.pproc.volume_section
    if section is not None and unsteady and section.kind == "default":
        return  # sampled once, after the march, by _last_step_entries
    if section is None or _a_rotor_frame_the_row_leaves_out(
        case, frames, section.frame, "[volume_section]"
    ):
        return
    factor = _from_metres(case, script, "sampled volume section coordinates")
    frame = (
        1
        if section.frame == "REFERENCE"
        else _pproc_frame(case, frames, section.frame, "the volume section sampled through probes")
    )
    if not unsteady and _an_unplaced_frame_the_row_leaves_out(
        case, script, frame, section.frame, "[volume_section]"
    ):
        return
    if section.shape == "rectangle":
        count_u, count_v = section.points or (25, 25)
        count_u = (count_u - 1) * 2 ** (section.refinement_layers - 1) + 1
        count_v = (count_v - 1) * 2 ** (section.refinement_layers - 1) + 1
        u0, v0, u1, v1 = section.corners_m
        pairs = [
            (u0 + (u1 - u0) * i / (count_u - 1), v0 + (v1 - v0) * j / (count_v - 1))
            for i in range(count_u)
            for j in range(count_v)
        ]
    else:
        radial, azimuth = section.points
        inner, outer = section.radii_m
        pairs = []
        for i in range(radial):
            radius = inner + (outer - inner) * i / (radial - 1)
            if radius == 0:
                pairs.append((0.0, 0.0))
            else:
                pairs.extend(
                    (
                        radius * math.cos(2 * math.pi * j / azimuth),
                        radius * math.sin(2 * math.pi * j / azimuth),
                    )
                    for j in range(azimuth)
                )
    first = vertex + 1
    label = section.frame if unsteady else "REFERENCE"
    for u, v in pairs:
        offset = section.offset_m
        local = {"XY": [u, v, offset], "XZ": [u, offset, v], "YZ": [offset, u, v]}[section.plane]
        native = [value * factor for value in local]
        point = (
            native
            if unsteady
            else _in_the_reference_frame(case, script, frame, section.frame, native)
        )
        vertex += 1
        if unsteady:
            script.probe_points.append((vertex, *map(float, point), label))
            for parameter in ("VX", "VY", "VZ"):
                script.emit(
                    "UNSTEADY_SOLVER_NEW_FLUID_PLOT",
                    frame=frame,
                    parameter=parameter,
                    name=f"{parameter}{vertex}",
                    vertex=" ".join(str(value / factor) for value in point),
                )
        else:
            helpers.probe_points(script, [(point[0], point[1], point[2])], kind="VOLUME")
    script.probe_field_layout.append(
        {
            "entry": len(case.pproc.probes) + 1,
            "kind": "volume-section",
            "probe_ids": list(range(first, vertex + 1)),
            "frame": label,
            "frame_index": frame if unsteady else 1,
            "coordinate_frame_index": frame if unsteady else 1,
            "command_coordinate_units": "m" if unsteady else script.simulation_length_unit,
            "coordinate_source": "emitted-local" if unsteady else "native-export-reference",
            "export_kind": "unsteady-fluid-plot" if unsteady else "steady-probe",
            "points_native": [
                list(point[1:4]) for point in script.probe_points if first <= point[0] <= vertex
            ],
            "native_to_m": 1.0 / factor,
            "formats": [section.format],
            "reusable_inflow": False,
            "declared_frame": section.frame,
            "declared_plane": section.plane,
            "shape": section.shape,
        }
    )
