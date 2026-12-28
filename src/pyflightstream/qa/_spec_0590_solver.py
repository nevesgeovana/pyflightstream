"""Probe specifications for solver settings.

Pipeline role: register self-contained settings probes in the shared catalog.
"""

import math
import re
from collections.abc import Callable, Sequence
from functools import partial
from pathlib import Path

from pyflightstream._textio import write_text
from pyflightstream.qa._spec_0400_gapkit import (
    _STANDIN_LOG,
    _aero_frame,
    _calls_read,
    _flow,
    _import_wing,
    _motion,
    _save,
    _solved_wing,
    _start,
    _states_read,
    _units_and_edges,
)
from pyflightstream.qa._spec_0460_marking import _geometry, _invoke
from pyflightstream.qa._spec_0590_solver_kit import (
    _INLET_VALUES,
    _angle,
    _custom_profile,
    _delete_selection,
    _export_profile,
    _inlet,
    _profile_removed,
    _remeshed,
    _root_mark,
    _roughness,
    _saved_field,
    _select_control,
    _selected,
    _steady_coupling,
    _wing_body,
    _wing_mark,
)
from pyflightstream.qa._spec_kit import _emit, _emit_full, _seq, _spec, _unobservable
from pyflightstream.qa.probes import ProbeArtifacts, file_effect, fsm_changed, fsm_gained
from pyflightstream.script import Script
from pyflightstream.script.helpers import initialize_solver

__all__: list[str] = []


def _setting(command: str, before: object, after: object) -> None:
    """Set a control value, then test whether another value changes the save."""
    _spec(
        command=command,
        prelude=_emit(command, before),
        preconditions=(command,),
        build_target=_emit(command, after),
        save_state=True,
        assert_effect=fsm_changed(strict=False),
        effect_note=(
            "the saved simulation changes after setting a value different from the "
            "control; the saved setting is not independently decoded"
        ),
    )


for _command in (
    "ADDITIONAL_WAKE_RELAXATION_ITERATION",
    "KUTTA_JOUKOWSKI_LIFT_FORCES",
    "LAMINAR_SEPARATION",
    "REYNOLDS_AVERAGED_DRAG_FORCES",
    "SET_WAKE_ON_WAKE_INDUCTION",
    "SOLVER_SET_MESH_INDUCED_WAKE_VELOCITY",
    "SOLVER_UNSTEADY_PRESSURE_AND_KUTTA",
):
    _setting(_command, "DISABLE", "ENABLE")

_setting("AEROELASTIC_RBF_TYPE", "WENDLAND_C2", "GAUSSIAN")
_setting("SET_JET_WAKE_DECAY_NORMALIZED_LENGTH", 100.0, 37.25)
_setting("SET_WAKE_DECAY_CONSTANT", 0.0, 0.073)
_setting("SET_WAKE_NUMERICAL_RELAXATION", 0.15, 0.67)
_setting("SOLVER_SET_FARFIELD_LAYERS", 3, 4)


# Aeroelastic coupling: controls are emitted before the measured command.
_setting("SET_AEROELASTIC_COUPLING_IN_UNSTEADY", "DISABLE", "ENABLE")

_spec(
    command="SET_AEROELASTIC_ITERATIONS",
    prelude=_emit("SET_AEROELASTIC_ITERATIONS", 2),
    preconditions=("SET_AEROELASTIC_ITERATIONS",),
    build_target=_emit("SET_AEROELASTIC_ITERATIONS", 37),
    save_state=True,
    assert_effect=fsm_gained("37", strict=False),
    effect_note="the saved simulation gains 37 on a changed line after setting the iteration count",
)


def _nodes(script: Script, workdir: Path) -> None:
    path = workdir / "nodes.csv"
    write_text(path, "0.125,0.25,0.375\n0.625,0.75,0.875\n")
    script.emit("IMPORT_AEROELASTIC_STRUCTURAL_NODES", 2, "ENABLE", path)


_spec(
    command="IMPORT_AEROELASTIC_STRUCTURAL_NODES",
    prelude=_aero_frame,
    build_target=_nodes,
    save_state=True,
    assert_effect=fsm_gained("0.375", strict=False),
    effect_note="the saved simulation gains a distinctive structural node coordinate",
)
_spec(
    command="DELETE_AEROELASTIC_STRUCTURAL_NODES",
    prelude=_seq(_aero_frame, _nodes),
    preconditions=("IMPORT_AEROELASTIC_STRUCTURAL_NODES",),
    build_target=_emit("DELETE_AEROELASTIC_STRUCTURAL_NODES"),
    save_state=True,
    assert_effect=fsm_changed(strict=False),
    effect_note="the saved simulation changes after deleting the imported nodes",
)
_spec(
    command="ASSIGN_AEROELASTIC_COORDINATE_SYSTEMS",
    prelude=_aero_frame,
    build_target=_emit("ASSIGN_AEROELASTIC_COORDINATE_SYSTEMS", 1, [2]),
    save_state=True,
    assert_effect=fsm_changed(strict=False),
    effect_note="the saved simulation changes after assigning the user-defined frame",
)
_spec(
    command="ASSIGN_AEROELASTIC_SURFACES",
    prelude=_import_wing(),
    build_target=_emit("ASSIGN_AEROELASTIC_SURFACES", 1, [2]),
    save_state=True,
    assert_effect=fsm_changed(strict=False),
    effect_note="the saved simulation changes after assigning the imported boundary ID",
)
_spec(
    command="SET_DIRECT_AEROELASTIC_MESH_MORPHING",
    prelude=_seq(_aero_frame, _emit("SET_DIRECT_AEROELASTIC_MESH_MORPHING", 2, "RIGID")),
    preconditions=("SET_DIRECT_AEROELASTIC_MESH_MORPHING",),
    build_target=_emit("SET_DIRECT_AEROELASTIC_MESH_MORPHING", 2, "DEFLECTED"),
    save_state=True,
    assert_effect=fsm_changed(strict=False),
    effect_note="the saved simulation changes after binding direct morphing to the frame",
)


def _path_setting(command: str, name: str, token: str) -> None:
    def control(script: Script, workdir: Path) -> None:
        path = workdir / ("control_" + name)
        if name.endswith(".txt"):
            write_text(path, "")
        else:
            path.mkdir(exist_ok=True)
        script.emit(command, path)

    def target(script: Script, workdir: Path) -> None:
        path = workdir / name
        if name.endswith(".txt"):
            write_text(path, "")
        else:
            path.mkdir(exist_ok=True)
        script.emit(command, path)

    _spec(
        command=command,
        prelude=control,
        preconditions=(command,),
        build_target=target,
        save_state=True,
        assert_effect=fsm_gained(token, strict=False),
        effect_note="the saved simulation gains the distinctive target path",
    )


_path_setting("SET_AEROELASTIC_WORKING_DIRECTORY", "pyfs_coupling_target", "pyfs_coupling_target")
_path_setting(
    "SET_AEROELASTIC_POST_PROCESSING_SCRIPT", "pyfs_post_target.txt", "pyfs_post_target.txt"
)


# Base-region setup uses the two-boundary box of the marking probes.
_spec(
    command="SET_BASE_REGION_BENDING_ANGLE",
    prelude=_emit("SET_BASE_REGION_BENDING_ANGLE", 10.0),
    preconditions=("SET_BASE_REGION_BENDING_ANGLE",),
    build_target=_emit("SET_BASE_REGION_BENDING_ANGLE", 57.25),
    save_state=True,
    assert_effect=_angle(2, 10, 57.25),
    effect_note="the saved simulation gains the distinctive bending angle on a changed line",
)

_base = _seq(_geometry, _emit("CREATE_NEW_BASE_REGION", 2, "EMPIRICAL", 0.0))

_spec(
    command="DELETE_BASE_REGION",
    prelude=_base,
    preconditions=("CREATE_NEW_BASE_REGION",),
    build_target=_emit("DELETE_BASE_REGION", 1),
    save_state=True,
    assert_effect=fsm_changed(strict=False),
    effect_note="the saved simulation changes after deleting the created base region",
)
_spec(
    command="DETECT_BASE_REGIONS_BY_SURFACE",
    prelude=_geometry,
    build_target=_emit("DETECT_BASE_REGIONS_BY_SURFACE", 2),
    save_state=True,
    assert_effect=fsm_gained("Rim", strict=False),
    effect_note="a changed saved-state line gains the name of the detected aft boundary",
)


def _outlet_edges(artifacts: ProbeArtifacts) -> bool:
    return bool(
        re.search(
            r"(?i)\b4 trailing edges marked for outlet boundary Rim\b", artifacts.target_region()
        )
    )


_spec(
    command="SET_OUTLET_TRAILING_EDGES",
    prelude=_seq(
        _base, _emit("SET_BASE_REGION_TRAILING_EDGES", -1), _emit("CREATE_NEW_OUTLET", 2, 17.25)
    ),
    preconditions=("CREATE_NEW_BASE_REGION", "SET_BASE_REGION_TRAILING_EDGES", "CREATE_NEW_OUTLET"),
    build_target=_emit("SET_OUTLET_TRAILING_EDGES", 1),
    assert_effect=_outlet_edges,
    effect_note="the target reports marking four outlet edges on the named rim",
)


# Mark and unmark the synthetic rim as an inlet or outlet.
for _kind in ("INLET", "OUTLET"):
    _create = "CREATE_NEW_" + _kind
    _delete = "DELETE_" + _kind
    _spec(
        command=_create,
        prelude=_geometry,
        build_target=_emit(_create, 2, 17.25),
        save_state=True,
        assert_effect=fsm_gained("17.25", strict=False),
        effect_note="a changed saved-state line gains the prescribed normal velocity",
    )
    _spec(
        command=_delete,
        prelude=_seq(_geometry, _emit(_create, 2, 17.25)),
        preconditions=(_create,),
        build_target=_emit(_delete, 1),
        save_state=True,
        assert_effect=fsm_changed(strict=False),
        effect_note="the saved simulation changes after unmarking the boundary",
    )


# Separation models carry a distinctive name into the saved simulation.
def _axial(name: str) -> Callable[[Script, Path], None]:
    """Place the edition-specific breakdown switch before the boundary list."""
    return _emit_full(
        "CREATE_AXIAL_VORTEX_SEPARATION",
        name,
        1,
        1,
        "X",
        0.5,
        "ENABLE",
        tail=(("vortex_breakdown", "DISABLE"), ("boundary_indices", [2])),
    )


def _airfoil_separation(script: Script, workdir: Path) -> None:
    names = {
        arg.name
        for arg in script.registry.for_version(script.version)["CREATE_AIRFOIL_SEPARATION"].args
    }
    criterion = "SHARP" if "leading_edge_type" in names else "ENABLE"
    script.emit("CREATE_AIRFOIL_SEPARATION", "PYFS_AIRFOIL_SEP", 1, criterion, [2])


for _command, _args in (
    ("CREATE_AIRFOIL_SEPARATION", ("PYFS_AIRFOIL_SEP", 1, "SHARP", [2])),
    ("CREATE_AXIAL_VORTEX_SEPARATION", ("PYFS_AXIAL_SEP", 1, 1, "X", 0.5, "ENABLE", [2])),
    ("CREATE_CYLINDRICAL_BULK_SEPARATION", ("PYFS_BULK_SEP", 1, 0.5, [2])),
):
    _spec(
        command=_command,
        prelude=_geometry,
        build_target=_airfoil_separation
        if _command == "CREATE_AIRFOIL_SEPARATION"
        else _axial(str(_args[0]))
        if _command == "CREATE_AXIAL_VORTEX_SEPARATION"
        else _emit(_command, *_args),
        save_state=True,
        assert_effect=fsm_gained(_args[0], strict=False),
        effect_note="a changed saved-state line gains the separation model name",
    )


# Solver settings use explicit controls or a created object before deletion.
_spec(
    command="CREATE_STRATFORD_BULK_SEPARATION",
    prelude=_geometry,
    build_target=_emit_full(
        "CREATE_STRATFORD_BULK_SEPARATION",
        "PYFS_STRATFORD_SEP",
        1,
        tail=(("pressure_coefficient", -0.37), ("boundary_indices", [2])),
    ),
    save_state=True,
    assert_effect=fsm_gained("PYFS_STRATFORD_SEP", strict=False),
    effect_note="a changed saved-state line gains the separation model name",
)
_spec(
    command="DELETE_SEPARATION",
    prelude=_seq(
        _geometry,
        _axial("PYFS_DELETE_SEP"),
    ),
    preconditions=("CREATE_AXIAL_VORTEX_SEPARATION",),
    build_target=_emit("DELETE_SEPARATION", 1),
    save_state=True,
    assert_effect=fsm_changed(strict=False),
    effect_note="the saved simulation changes after deleting the separation model",
)
for _set, _delete in (
    ("SET_THIN_BOUNDARIES", "DELETE_THIN_BOUNDARIES"),
    ("SET_VISCOUS_EXCLUDED_BOUNDARIES", "DELETE_VISCOUS_EXCLUDED_BOUNDARIES"),
):
    _spec(
        command=_delete,
        prelude=_seq(_geometry, _emit(_set, 1, [2])),
        preconditions=(_set,),
        build_target=_emit(_delete),
        save_state=True,
        assert_effect=fsm_changed(strict=False),
        effect_note="the saved simulation changes after clearing the boundary list",
    )
_spec(
    command="SET_THIN_BOUNDARIES",
    prelude=_seq(_geometry, _emit("SET_THIN_BOUNDARIES", 1, [1])),
    preconditions=("SET_THIN_BOUNDARIES",),
    build_target=_emit("SET_THIN_BOUNDARIES", 1, [2]),
    save_state=True,
    assert_effect=fsm_changed(strict=False),
    effect_note="the saved simulation changes after choosing another thin boundary",
)
_spec(
    command="DISABLE_SOLVER_REF_VELOCITY",
    prelude=_emit("SOLVER_SET_REF_VELOCITY", 17.25),
    preconditions=("SOLVER_SET_REF_VELOCITY",),
    build_target=_emit("DISABLE_SOLVER_REF_VELOCITY"),
    save_state=True,
    assert_effect=fsm_changed(strict=False),
    effect_note="the saved simulation changes after disabling the set reference velocity",
)
for _command, _before, _after in (
    ("SET_SURFACE_ROUGHNESS", 0.0, 173.25),
    ("SOLVER_STABILIZATION", 0.0, 0.73),
):
    _spec(
        command=_command,
        prelude=_emit(_command, _before),
        preconditions=(_command,),
        build_target=_emit(_command, _after),
        save_state=True,
        assert_effect=_saved_field("SOLVER", _roughness, (0.0,), (173.25,))
        if _command == "SET_SURFACE_ROUGHNESS"
        else fsm_gained(str(_after), strict=False),
        effect_note="the saved value matches after converting roughness from nm to m"
        if _command == "SET_SURFACE_ROUGHNESS"
        else "a changed line of the saved state gains the distinctive setting value",
    )


# Each newly assigned cap is entry 1, on mesh boundary 2.
for _kind in ("BASE_REGION", "INLET", "OUTLET"):
    _create = "CREATE_NEW_" + _kind
    _cap = _base if _kind == "BASE_REGION" else _seq(_geometry, _emit(_create, 2, 17.25))
    _spec(
        command="REMESH_" + _kind,
        prelude=_cap,
        preconditions=(_create,),
        build_target=_emit(
            "REMESH_" + _kind,
            **{_kind.lower(): 1},
            inner_radius=0.0,
            elements=6,
            growth_scheme="1",
            growth_rate=1.0,
        ),
        save_state=True,
        assert_effect=_remeshed,
        observe=_states_read(),
        effect_note="the rim gains faces from two while the body retains ten faces",
    )

_spec(
    command="SELECT_BASE_REGION_FACES",
    prelude=_select_control,
    preconditions=("CREATE_NEW_BASE_REGION",),
    build_target=_emit("SELECT_BASE_REGION_FACES", 1),
    epilogue=_delete_selection,
    save_state=True,
    assert_effect=_selected,
    observe=_states_read("selected.fsm"),
    effect_note="deleting the selection removes both rim faces and retains all ten body faces",
)

_spec(
    command="SET_INLET_CUSTOM_PROFILE",
    prelude=_seq(_geometry, _emit("CREATE_NEW_INLET", 2, 17.25)),
    preconditions=("CREATE_NEW_INLET",),
    build_target=_custom_profile,
    save_state=True,
    assert_effect=_saved_field("PHYSICS", _inlet, (0.0,), _INLET_VALUES),
    effect_note="the rim inlet gains the four imported positions and speeds",
)


# On the diamond wing, only the chordwise location separates the two ridges.
_trailing = "DETECT_TRAILING_EDGES_BY_SURFACE"
for _command, _x in ((_trailing, 2.0), ("DETECT_LEADING_EDGES_WAKES_BY_SURFACE", 0.0)):
    _spec(
        command=_command,
        prelude=_wing_body,
        build_target=_emit(_command, surfaces=1, surface_indices=[1]),
        save_state=True,
        assert_effect=_wing_mark((_x, 2.0, 0.0)),
        effect_note=f"the unmarked wing gains an edge at midpoint ({_x}, 2, 0) m",
    )

_spec(
    command="DETECT_WAKE_TERMINATION_NODES_BY_SURFACE",
    prelude=_seq(_wing_body, _emit(_trailing, surfaces=1, surface_indices=[1])),
    preconditions=(_trailing,),
    build_target=_emit("DETECT_WAKE_TERMINATION_NODES_BY_SURFACE", 1),
    save_state=True,
    assert_effect=_root_mark,
    effect_note="the saved termination count rises from zero to one with a complete node record",
)


_spec(
    command="EXECUTE_AEROELASTIC_ANALYSIS",
    prelude=_seq(
        _import_wing(),
        _units_and_edges,
        _aero_frame,
        _flow(steady=True),
        _emit("SOLVER_SET_AOA", 4.0),
        _steady_coupling,
    ),
    build_target=_emit("EXECUTE_AEROELASTIC_ANALYSIS"),
    # Steady analysis returns immediately (fsi_workspace). Preserve the end sentinel
    # and halt the script before the harness's automatic close can kill the callback.
    epilogue=_emit("STOP"),
    timeout_s=90.0,
    assert_effect=file_effect(_STANDIN_LOG),
    observe=_calls_read,
    effect_note="one steady coupling iteration calls the zero-displacement program in a "
    "fresh directory where the uncoupled wing solve writes no call log",
)

_solved = _seq(
    _import_wing(),
    _units_and_edges,
    _flow(steady=True),
    _emit("SET_SOLVER_VISCOUS_COUPLING", "ENABLE"),
    _emit("REYNOLDS_AVERAGED_DRAG_FORCES", "ENABLE"),
    _emit("SOLVER_SET_AOA", 4.0),
    _start(),
)

_spec(
    command="EXPORT_BL_VELOCITY_PROFILE",
    prelude=_solved,
    build_target=_export_profile,
    timeout_s=60.0,
    assert_effect=file_effect("profile.txt"),
    effect_note="the solved wing's upper midspan vertex yields a nonempty profile in a "
    "fresh folder and the script reaches the end marker",
)
_spec(
    command="DELETE_BL_VELOCITY_PROFILE",
    prelude=_seq(_solved, _save("clean.fsm"), _export_profile),
    preconditions=("EXPORT_BL_VELOCITY_PROFILE",),
    build_target=_emit("DELETE_BL_VELOCITY_PROFILE"),
    timeout_s=60.0,
    save_state=True,
    assert_effect=_profile_removed,
    effect_note="the preceding export writes a file and changes the solved save; deleting "
    "the profile restores the pre-export save",
)
_spec(
    command="SET_SCENE_CONTOUR",
    prelude=_seq(_solved_wing(), _emit("SET_SCENE_CONTOUR", "none")),
    preconditions=("SET_SCENE_CONTOUR",),
    build_target=_emit("SET_SCENE_CONTOUR", "face_area"),
    assert_effect=_unobservable,
    effect_note="the hidden scene has no contour reader for the switch from none to face area",
)


# A half wing projects radially from the shaft. Rotating the full wing
# about its own span in campaign 2 gave zero tangential speed at every station.
_ROTOR = _seq(
    _import_wing(translation=(0.0, 0.2, 0.0), half=True),
    _units_and_edges,
    _motion("ROTARY"),
    _emit("SET_MOTION_ROTOR_AXIS", 1, "X"),
    _emit("SET_MOTION_ROTOR_RPM", 1, 120.0),
    # FSM-27.060 p.359: blending acts on the stabilized slipstream.
    _emit("SET_MOTION_SLIPSTREAM_WAKE_STABILIZATION", 1, "ENABLE", 1),
    _flow(steady=False, steps=6, dt=0.005),
)
_PRINT = "PRINT_ROTOR_INDUCED_VELOCITIES"
_BLEND = "ROTOR_INDUCED_VELOCITY_BLENDING"


def _induced(log: str) -> list[float]:
    """Read the span stations, including printed zeros, from the solver log."""
    values = []
    for row in log.splitlines():
        match = re.search(r"\bV_induced=\s*(\S+)\s+m/s\b", row)
        if match and row.strip().startswith("R="):
            values.append(float(match[1]))
    return values


def _rotor_printed(artifacts: ProbeArtifacts) -> bool | None:
    """Compare the DISABLE and ENABLE solves, excluding the old log prefix."""
    control = _read_control(artifacts)
    trial = (artifacts.log_final() or "").split(artifacts.end_marker)[-1]
    step = "Solving unsteady time-step iteration"
    if trial.startswith(control) and trial.count(step) > control.count(step):
        trial = trial[len(control) :]
    if not control or not control.count(step) or control.count(step) != trial.count(step):
        return None
    try:
        if _induced(control):
            return None
        values = _induced(trial)
    except ValueError:
        return None
    return True if values and all(map(math.isfinite, values)) else None


def _read_control(artifacts: ProbeArtifacts) -> str:
    path = artifacts.workdir / "control.txt"
    return path.read_text(errors="replace") if path.is_file() else ""


def _total_loads(path: Path) -> tuple[float, ...] | None:
    """Read the final total force and moment coefficients, excluding iteration counters."""
    if not path.is_file():
        return None
    for line in reversed(path.read_text(errors="replace").splitlines()):
        label, *cells = line.strip().split(",")
        if label == "Total" and len(cells) == 9:
            try:
                loads = tuple(map(float, cells))
            except ValueError:
                return None
            return loads if all(map(math.isfinite, loads)) else None
    return None


def _blend_readings(artifacts: ProbeArtifacts) -> tuple[float, float, float, float] | None:
    """Return the speed and load changes of a repeated control and of the trial."""
    control = _read_control(artifacts)
    trial = (artifacts.log_final() or "").split(artifacts.end_marker)[-1]
    if trial.startswith(control):
        trial = trial[len(control) :]
    path = artifacts.workdir / "repeat.txt"
    repeat = path.read_text(errors="replace") if path.is_file() else ""
    try:
        again, new = _induced(repeat), _induced(trial)
        # The control's log goes on from the log of the first equal solve.
        old = _induced(control)[len(again) :]
    except ValueError:
        return None
    before = _total_loads(artifacts.workdir / "control_loads.txt")
    same = _total_loads(artifacts.workdir / "repeat_loads.txt")
    after = _total_loads(artifacts.workdir / "loads.txt")
    if not before or not same or not after or not any(before) or not any(after):
        return None
    if not old or not len(old) == len(again) == len(new):
        return None
    if not all(map(math.isfinite, old + again + new)):
        return None

    def largest(one: Sequence[float], two: Sequence[float]) -> float:
        return max(abs(a - b) for a, b in zip(one, two, strict=True))

    return largest(old, again), largest(old, new), largest(before, same), largest(before, after)


def _rotor_blended(artifacts: ProbeArtifacts) -> bool | None:
    """Require a change larger than two equal solves show between themselves."""
    readings = _blend_readings(artifacts)
    if readings is None:
        return None
    speed_noise, speed, load_noise, load = readings
    return True if speed > speed_noise or load > load_noise else None


def _blend_observed(artifacts: ProbeArtifacts) -> str:
    """State both changes, so the report shows the margin of the verdict."""
    readings = _blend_readings(artifacts)
    if readings is None:
        return "no comparable control, repeated control and trial"
    speed_noise, speed, load_noise, load = readings
    return (
        f"largest induced speed change {speed:g} m/s against {speed_noise:g} between equal "
        f"solves; largest total coefficient change {load:g} against {load_noise:g}"
    )


def _rotor_control(toggle: str, *, repeat: bool = False) -> Callable[[Script, Path], None]:
    """Solve a fresh reference before the trial, twice where its repeatability is judged."""
    prepare = _seq(_ROTOR, _emit(_PRINT, toggle), _emit(_BLEND, 0.25))

    def control(script: Script, workdir: Path) -> None:
        def solve(loads: str) -> Callable[[Script], None]:
            def run(inner: Script) -> None:
                _seq(prepare, _start())(inner, workdir)
                inner.emit("EXPORT_SOLVER_ANALYSIS_SPREADSHEET", workdir / loads)

            return run

        if repeat:
            _invoke(script, workdir, "repeat_rotor", solve("repeat_loads.txt"))
            script.emit("EXPORT_LOG", workdir / "repeat.txt")
        _invoke(script, workdir, "control_rotor", solve("control_loads.txt"))
        script.emit("EXPORT_LOG", workdir / "control.txt")
        prepare(script, workdir)

    return control


_spec(
    command=_PRINT,
    prelude=_rotor_control("DISABLE"),
    build_target=_emit(_PRINT, "ENABLE"),
    epilogue=_start(),
    assert_effect=_rotor_printed,
    effect_note="the matched disabled solve omits the numeric induced speeds printed when enabled",
    timeout_s=240.0,
)
_spec(
    command=_BLEND,
    prelude=_rotor_control("ENABLE", repeat=True),
    build_target=_emit(_BLEND, 0.73),
    epilogue=_seq(
        _start(),
        lambda script, workdir: script.emit(
            "EXPORT_SOLVER_ANALYSIS_SPREADSHEET", workdir / "loads.txt"
        ),
    ),
    assert_effect=_rotor_blended,
    observe=_blend_observed,
    preconditions=(_PRINT,),
    effect_note="induced speeds or loads at 0.25 and 0.73 differ by more than two equal "
    "solves at 0.25 differ",
    timeout_s=300.0,
)


# The saved simulation does not judge this switch: one save on 27.060 changed
# (CMP-27060_2026-12-27_campaign-1) and the same probe repeated there saw no change. The
# loads of a solution judge it.
_FIELD_GRID = "SET_ADAPTIVE_FIELD_GRID_REFINEMENT"


def _transonic_wing(script: Script, workdir: Path) -> None:
    script.allow_broken(_FIELD_GRID, reason="field grid probe: measure the loads it changes")
    _seq(
        _import_wing(),
        _units_and_edges,
        _flow(steady=True, velocity=240.0),
        _emit("SOLVER_SET_AOA", 3.0),
        _emit(_FIELD_GRID, "DISABLE"),
    )(script, workdir)


def _transonic_solve(loads: str) -> Callable[[Script, Path], None]:
    def build(script: Script, workdir: Path) -> None:
        initialize_solver(script, solver_model="TRANSONIC_FIELD_PANEL")
        script.emit("START_SOLVER")
        script.emit("EXPORT_SOLVER_ANALYSIS_SPREADSHEET", workdir / loads)

    return build


def _nested(build: Callable[[Script, Path], None], workdir: Path, script: Script) -> None:
    build(script, workdir)


def _field_grid_controls(script: Script, workdir: Path) -> None:
    """Solve twice with the switch off, then prepare the same point for the trial."""
    for name in ("repeat", "control"):
        solve = _seq(_transonic_wing, _transonic_solve(f"{name}_loads.txt"))
        _invoke(script, workdir, f"{name}_wing", partial(_nested, solve, workdir))
    _transonic_wing(script, workdir)


def _field_grid_readings(artifacts: ProbeArtifacts) -> tuple[float, float] | None:
    """Return the largest load change between the two equal solves and that of the trial."""
    before = _total_loads(artifacts.workdir / "control_loads.txt")
    same = _total_loads(artifacts.workdir / "repeat_loads.txt")
    after = _total_loads(artifacts.workdir / "loads.txt")
    if not before or not same or not after or not any(before) or not any(after):
        return None
    noise, change = (
        max(abs(a - b) for a, b in zip(before, other, strict=True)) for other in (same, after)
    )
    return noise, change


def _field_grid_acted(artifacts: ProbeArtifacts) -> bool | None:
    readings = _field_grid_readings(artifacts)
    return None if readings is None else readings[1] > readings[0]


def _field_grid_observed(artifacts: ProbeArtifacts) -> str:
    readings = _field_grid_readings(artifacts)
    if readings is None:
        return "no comparable control, repeated control and trial"
    noise, change = readings
    return f"largest total coefficient change {change:g} against {noise:g} between equal solves"


_spec(
    command=_FIELD_GRID,
    prelude=_field_grid_controls,
    preconditions=(_FIELD_GRID,),
    build_target=_emit(_FIELD_GRID, "ENABLE"),
    epilogue=_transonic_solve("loads.txt"),
    assert_effect=_field_grid_acted,
    observe=_field_grid_observed,
    effect_note="the total loads of a transonic solution with the switch on differ from those "
    "with it off by more than two equal solutions differ",
    timeout_s=300.0,
)
