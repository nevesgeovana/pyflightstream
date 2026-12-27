"""The unsteady builder, and the continuation of a run that stopped on its wall clock.

:func:`_build_unsteady` builds the run type ``unsteady``;
:func:`_build_continuation` the script that resumes a run from its saved
state.
"""

from __future__ import annotations

from collections.abc import (
    Callable,
    Mapping,
)

from pyflightstream.cases import (
    CampaignConfigError,
    SimCase,
)
from pyflightstream.cases import (
    acoustics as _acoustics,
)
from pyflightstream.cases._skipped_families import note_fixed_rotor_frames
from pyflightstream.cases._unsteady_actions import (
    register_unsteady_actions,
)
from pyflightstream.script import (
    Script,
    helpers,
)

from ._actuator import (
    _actuator_disc,
    _the_actuator_the_row_names,
)
from ._clock import (
    UnsteadyExportThreshold,
    _refuse_rotor_keys_on_a_rotorless_run,
    _refuse_wake_termination_without_a_rotor,
    unsteady_export_threshold,
)
from ._conventions import (
    WorkflowConventions,
    declared_run_type,
)
from ._custom_motion import (
    emit_custom_motions,
    refuse_a_table_motion_without_its_clock,
)
from ._export_first_step import warn_revolution_keys_without_a_clock
from ._exports import (
    _declared_export_kinds,
)
from ._frames import (
    _declared_hub_frames,
    _flat_rotor_frames,
    _moment_frame,
    _rotations,
    _rotor_frame,
    _setup_frames,
    _significant_digits,
    _translations,
)
from ._freestream import (
    _fluid,
    _free_stream,
    _the_custom_freestream,
)
from ._geometry import (
    _configuration_comment,
    _open_geometry,
)
from ._motion import (
    _motion_view,
    _optional_rotor_speed,
)
from ._pproc import (
    _pproc_plots,
)
from ._probes import (
    _normal_probes_of_a_continuation,
    _pproc_probes,
)
from ._rows import (
    _refuse_unregistered_keys,
    _require_the_averaging_window,
    _rotor_frame_axis,
    _stated_rpm,
    continuation_of,
    rotor_speed,
    row_walltime_s,
)
from ._sixdof import (
    _sixdof_motion,
)
from ._skeleton import (
    _acoustic_setup,
    _script_tail,
)
from ._solver_settings import (
    _custom_flags,
    _raw_commands,
    _settings,
    _warn_of_the_loads_selections_on_a_march,
)
from ._timing import (
    rotor_time_stepping,
    unsteady_time_stepping,
)
from ._vocabulary import (
    COLD_START_VARIABLE,
)


def _build_continuation(
    case: SimCase,
    script: Script,
    conventions: WorkflowConventions,
    saved: str,
    iterations: int,
    *,
    threshold: UnsteadyExportThreshold | None = None,
    build: Callable[[SimCase, Script], None] | None = None,
) -> None:
    """Continue a march the wall clock stopped, from the simulation it saved.

    A MEASURED SOLVER BEHAVIOUR, and the whole shape rests on it: the
    solver DOES resume an unsteady march from a saved file, picking up
    where it stopped and running the new iteration count it is given. That
    is what makes this a CONTINUATION rather than a re-march with a better
    initial condition, and the difference is the one thing a user cannot
    see in the numbers afterwards.

    SO THE SCRIPT IS SHORT, and every line it does not emit is a line the
    saved file already carries. It opens that file with the solver
    initialization LOADED, which is the opposite of every other open this
    package writes and is the entire mechanism: `OPEN <file> ENABLE`
    restores the state, and a `DISABLE` here would silently start the run
    over from a mesh.

    NO GEOMETRY IMPORT, NO FRAMES, NO MOTIONS, NO BOUNDARY DECLARATION.
    They are in the file. Re-emitting them would either be redundant or,
    worse, replace what the stopped run actually had with what the row says
    today, which is the shape that made a recorded flight condition read
    back as a different number in a regenerated product.

    NO ``INITIALIZE_SOLVER`` AND NO ACTION REGISTRATION (FR-396).
    Measured on 26.124 (RPT-134): an initialization after the ``OPEN`` clears
    the reopened solution and the march restarts at step 1, and the actions
    the saved file carries run beside any registered again, twice a step.
    :func:`~._skeleton._script_init` skips the initialization of a reopened
    state, and :func:`_the_actions_the_saved_state_runs` records the actions
    without registering them.

    THE STEP COUNT IS THE REMAINDER AND NOT THE ROW'S ORIGINAL, computed by
    :func:`restart_iterations` against the record being continued. A
    builder that passed the row's own count through would re-march the
    whole history, which is exactly what the release before this one
    refused the key to prevent.

    NO FREE STREAM EITHER, and a custom one is JUDGED all the same (G15). The
    saved file carries the free stream the stopped run solved in, and
    :func:`~pyflightstream.run.resolve_continuation` refuses a field that run
    did not read; the row's field is resolved and read here by the same
    function the full builder calls, before the first emission, so an angle,
    a body rate or a file not in its form beside it is refused on a
    continuation exactly as on a run from the mesh.
    """
    _the_custom_freestream(case)
    _acoustics.refuse_acoustics_on_a_continuation(case)
    # FR-889: NORMAL PROBES ARE CREATED AFTER THE CONTINUED MARCH, as the full
    # script creates them; `build` is the row's full builder, run on a scratch.
    probes = [] if build is None else _normal_probes_of_a_continuation(case, script, build)
    _configuration_comment(case, script)
    # ENABLE, ALWAYS, and this is the one place in this package where the
    # initialisation flag is not the row's to choose: a continuation that
    # did not load the stored state would not be one.
    script.emit("OPEN", saved, "ENABLE")
    if case.notes is not None:
        script.emit("USER_NOTES_APPEND_TO_OUTPUT", "DISABLE")
    if case.fsi is not None:
        import sys

        from pyflightstream._fsm import saved_length_unit
        from pyflightstream.cases import CampaignConfigError

        from .._unsteady_actions import action_interpreter
        from ..fsi_workspace import reopen_coupling

        unit = saved_length_unit(saved)
        if unit != "METER":
            raise CampaignConfigError(
                "FSI continuation needs a saved length unit in METER. Restore the original file."
            )
        script.record_opened_length_unit(unit)
        reopen_coupling(case, script, saved, action_interpreter(sys.executable))
    # THE TIME STEP IS THE ROW'S OWN AND IS UNCHANGED. It is the SAME row:
    # only the count of steps still owed differs, and a continuation that
    # marched the remainder at a different step would change the character
    # of the march halfway through and record nothing saying so. Derived
    # here exactly as the full builder derives it, so the two cannot drift.
    if declared_run_type(case) == "unsteady_rotor":
        clock = _optional_rotor_speed(case)
        stepping = rotor_time_stepping(
            case, speed=clock if clock is not None else rotor_speed(case)
        )
    else:
        stepping = unsteady_time_stepping(case)
    helpers.unsteady_solver(script, time_iterations=iterations, delta_time=stepping.delta_time_s)
    _the_actions_the_saved_state_runs(script, threshold, walltime=row_walltime_s(case) is not None)
    _script_tail(
        conventions,
        case,
        script,
        None,
        unsteady=True,
        reopens_a_saved_state=True,
        replayed_probes=probes,
    )


def _the_actions_the_saved_state_runs(
    script: Script, threshold: UnsteadyExportThreshold | None, *, walltime: bool
) -> None:
    """Record the row's unsteady actions on a continuation, and emit no registration (FR-799).

    THE REOPENED STATE ALREADY RUNS THEM. A simulation the package saved keeps
    the unsteady solver actions its run registered, and an action a script
    registers again under the same name does not replace the saved one: the
    solver runs both. Measured on 26.124 (RPT-134, RPT-135, FR-308): a
    continuation that registered the step counter again ran it twice a step,
    24 times for 12 steps. So no ``SET_NEW_UNSTEADY_SOLVER_ACTION`` line is
    emitted here.

    THE USES ARE STILL RECORDED, exactly as :func:`register_unsteady_actions`
    records them for this row on this build, because the saved actions run
    the files the run layer stages from them: the counter program, the parked
    exports script, the wall clock and its stop script, under ``actions/`` of
    the datapoint folder, which the continuation's archive emptied. A build
    that does not document the action command is refused as it is on a run
    from the mesh.

    The saved state is taken to carry the actions this row registers: it is
    the state the package's own run of the same row saved, and every unsteady
    row registers its counter (FR-314).
    """
    carried = Script(script.version, script.registry)
    register_unsteady_actions(carried, threshold, walltime=walltime)
    script.carry_unsteady_actions(carried.unsteady_actions, carried.pending_action_scripts)


def _refuse_cold_start_on_a_march(case: SimCase, run_type: str) -> None:
    """Refuse ``COLD_START`` on an unsteady row, at plan, naming the key (G36).

    The clear is a line of the steady sweep's one script, where each point would
    otherwise start from the previous point's converged solution. Every point of
    an unsteady row is its own job and starts from no solution, so the key, true
    or false, could only ever be read as doing what it does not. A continuation is
    refused the same way: it reopens a saved state and clears nothing either.
    """
    stated = case.variables.get(COLD_START_VARIABLE)
    if stated is None or str(stated).strip() == "":
        return
    if continuation_of(case) is not None:
        raise CampaignConfigError(
            f"case {case.sim_id!r}: {COLD_START_VARIABLE} is a key of a steady sweep over the "
            f"attitude, and this row continues a saved {run_type} march: it reopens the saved "
            "solution and clears nothing, so the key would change nothing. Remove "
            f"{COLD_START_VARIABLE} from the row."
        )
    raise CampaignConfigError(
        f"case {case.sim_id!r}: {COLD_START_VARIABLE} is a key of a steady sweep over the "
        f"attitude, and this row runs {run_type}: every point of it is its own job and "
        "starts from no solution, so the key would change nothing. Remove "
        f"{COLD_START_VARIABLE} from the row."
    )


def _build_unsteady(case: SimCase, script: Script, conventions: WorkflowConventions) -> None:
    """Build an unsteady point of a body that does not move.

    The clock is stated directly, or, where the reference declares a rotor and
    the row states its speed, it is that rotor's clock as on the power-on twin
    (PFS-2184.10). Declared rotor blocks place their hub and RMRP frames; an
    explicit RPM turns the latter with no moving boundary.
    """
    _warn_of_the_loads_selections_on_a_march(case)
    _refuse_cold_start_on_a_march(case, "unsteady")
    # A CONTINUATION IS A DIFFERENT SCRIPT, not this one with a shorter
    # march, so the branch is HERE and not further down: every line below
    # describes a run that starts from a mesh, and a continuation starts
    # from the state a stopped run saved.
    continuation = continuation_of(case)
    if continuation is not None and case.sixdof is not None:
        raise CampaignConfigError(
            f"case {case.sim_id!r}: a SIXDOF row cannot be continued from its saved state: "
            "the body's position, attitude and rates when the march stopped are not a state "
            "this package has measured a reopened simulation to restore (FR-1087)."
        )
    if continuation is not None:
        # A mistyped key is refused on a continuation too, before any emission.
        _refuse_unregistered_keys(case, "unsteady")
        _build_continuation(
            case,
            script,
            conventions,
            *continuation,
            threshold=unsteady_export_threshold(case, conventions, version=script.version),
            build=lambda full, scratch: _build_unsteady(full, scratch, conventions),
        )
        return
    _refuse_rotor_keys_on_a_rotorless_run(case)
    _refuse_wake_termination_without_a_rotor(case)
    threshold = unsteady_export_threshold(case, conventions, version=script.version)
    _refuse_unregistered_keys(case, "unsteady")
    # PFS-2254: a table motion names its clock and its step before any line.
    refuse_a_table_motion_without_its_clock(case)
    _require_the_averaging_window(case, "unsteady")
    # PFS-2184.10: revolutions with no rotor clock to count them are skipped.
    warn_revolution_keys_without_a_clock(case)
    disc = _the_actuator_the_row_names(case)
    custom = _the_custom_freestream(case)
    _raw_commands(case, script, "control")
    _custom_flags(case, script, "control")
    _raw_commands(case, script, "geometry")
    _custom_flags(case, script, "geometry")
    _open_geometry(case, script)
    _raw_commands(case, script, "setup")
    _custom_flags(case, script, "setup")
    frame = _moment_frame(case, script)
    rotor_frame = _rotor_frame(case, script)
    rotor_frames = _flat_rotor_frames(case, rotor_frame)
    frames: dict[str, int | None | Mapping[str, int]] = {"MRP": frame, **rotor_frames}
    setup_frames = _setup_frames(case, script)
    frames.update(setup_frames)
    # EVERY DECLARED ROTOR'S HUB, as on a steady row: the one rotor of a
    # single-rotor reference is placed above and kept; a reference declaring
    # several places each SMRP followed by its RMRP here (FR-3350).
    hubs = _declared_hub_frames(case, script, frames, moving=True)
    moved = {"MRP": frame, **rotor_frames, **setup_frames, **hubs}
    frames.update(_translations(case, script, moved))
    frames.update(_rotations(case, script, moved))
    # FR-461: the body the row's SIXDOF input frees, after every frame exists.
    _sixdof_motion(
        case,
        script,
        frames,
        trajectory_file=_declared_export_kinds(conventions, case, unsteady=True)[1].get(
            "trajectory_6dof"
        ),
    )
    _actuator_disc(case, script, frames, disc)
    _pproc_plots(case, script, frames)
    _pproc_probes(case, script, frames, unsteady=True, analysis=False)
    _significant_digits(case, script)
    _free_stream(case, script, frames, custom)
    _fluid(case, script)
    _acoustic_setup(case, script)
    stepping = unsteady_time_stepping(case)
    # PFS-2254: the table motions, each table checked against the run's end.
    emit_custom_motions(case, script, stepping, frames)
    _rotorless_frame_motions(case, script, frames)
    helpers.unsteady_solver(
        script,
        time_iterations=stepping.time_iterations,
        delta_time=stepping.delta_time_s,
    )
    # The wake termination in STEPS is the one this run type can state
    # (PFS-2030.03.04); the revolutions form was refused above.
    _settings(case, script, wake_termination_time_steps=case.solver.wake_termination_steps)
    register_unsteady_actions(script, threshold, walltime=row_walltime_s(case) is not None)
    _script_tail(conventions, case, script, frame, unsteady=True, frames=frames)


def _rotorless_frame_motions(
    case: SimCase, script: Script, frames: Mapping[str, int | None | Mapping[str, int]]
) -> None:
    """Turn each declared RMRP alone at the row's RPM, or report fixed placement (FR-3350)."""
    if not case.rotors:
        return
    stated = _stated_rpm(case)
    if stated is None:
        note_fixed_rotor_frames(case.sim_id)
        return
    for alias, rotor in case.rotors.items():
        speed = rotor_speed(_motion_view(case, {"MOVING_BC_ALIAS": alias, "RPM": str(stated)}))
        motion = script.num_motions + 1
        script.emit("CREATE_NEW_MOTION", "ROTARY")
        script.emit("SET_MOTION_BOUNDARIES", motion, 0, [])
        script.emit("SET_MOTION_MOVING_FRAMES", motion, 1, [frames[f"{alias}_RMRP"]])
        script.emit("SET_MOTION_COORDINATE_SYSTEM", motion, frames[f"{alias}_SMRP"])
        script.emit("SET_MOTION_ROTOR_AXIS", motion, _rotor_frame_axis(rotor))
        script.emit("SET_MOTION_ROTOR_RPM", motion, speed.rpm)
