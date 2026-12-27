"""Continuing a stopped run: the run id, the frame, and the refusals.

Private to :mod:`pyflightstream.run`. :func:`resolve_continuation` turns a
continuation request of a row into the case that resumes the recorded run,
refusing what cannot continue; the helpers beside it read the queued and
the recorded loads frames and refuse an import count no log can confirm.
"""

from __future__ import annotations

import warnings
from collections.abc import Collection, Mapping, Sequence
from datetime import datetime
from pathlib import Path
from typing import Any, cast

from pyflightstream._digest import (
    file_sha256,
    text_sha256,
)
from pyflightstream._errors import PyflightstreamWarning
from pyflightstream._progress import (
    workspace_activity,
)
from pyflightstream.cases import (
    CampaignConfigError,
    ScriptRecipe,
    SimCase,
    case_at_point,
    classify_outputs,
    point_name,
    resolve_recipe,
)
from pyflightstream.cases.workflows import (
    EXPORT_LOG_VARIABLE,
    FREESTREAM_VARIABLE,
    RESTART_VARIABLE,
    SIMULATION_SUFFIX,
    WorkflowConventions,
    parse_restart,
    read_a_choice,
)
from pyflightstream.run._continuation_frame import (
    _marched_steps,
    refuse_what_cannot_continue,
    request_record,
    restart_steps,
)
from pyflightstream.run._continuation_frame import (
    recover_frame as _recover_continuation_frame,
)
from pyflightstream.run._executors import (
    _machine_exports_log,
)
from pyflightstream.run._ids import (
    _unplaced,
)
from pyflightstream.script import Script
from pyflightstream.workspace import (
    CampaignWorkspace,
    RunRecord,
    RunStatus,
    WorkspaceError,
)
from pyflightstream.workspace.ledger import running_batches
from pyflightstream.workspace.naming import (
    ARCHIVE_STAMP,
)
from pyflightstream.workspace.storage import ensure_sim_expanded


def _recorded_loads_frame(record: RunRecord | None) -> dict[str, object] | None:
    """Return the placed loads frame a run recorded for its Tecplot surfaces, or None (G45)."""
    for translation in (record.surface_translations if record is not None else None) or []:
        frame = translation.get("frame")
        if isinstance(frame, Mapping) and not _unplaced(translation):
            return dict(frame)
    return None


def workflow_conventions_for(case: SimCase) -> WorkflowConventions:
    """Return the conventions a builder would have been given for this case.

    The run layer owns these and the clock program needs the same ones the
    export block used, so it asks the same constructor rather than
    rebuilding the names.
    """
    return WorkflowConventions.for_case(case)


def continuation_run_id(run_id: str, stamp: datetime) -> str:
    """Return the run id of a continuation of ``run_id``.

    THE STAMP GOES BEFORE THE POINT TAG AND NOT AFTER IT, and that is the
    continuation policy. FR-95 states that
    the point tag is run IDENTITY and ENDS every ``run_id`` in every
    manifest; a stamp appended after it would break that for every reader
    and every resume that walks a manifest by its tags.

    So a continuation is ``<campaign>/sim_<id>/r<stamp>/<tag>``: a row of
    its own in the manifest, discriminated by the SAME stamp that names the
    folder its predecessor's outputs were archived into, and the tag still
    ends it.

    ONE RECORD PER CONTINUATION: the evidence of each continuation lives
    in its own stamped folder. The stamp is already the thing that tells one
    from the next, and a record per continuation costs no new vocabulary.
    The alternative, one record growing segments, would have meant rewriting
    a finished row, which is the thing `append_record` exists to prevent.
    """
    head, _, tag = run_id.rpartition("/")
    return f"{head}/r{stamp.strftime(ARCHIVE_STAMP)}/{tag}"


def _unused_continuation_run_id(run_id: str, stamp: datetime, recorded: Collection[str]) -> str:
    """Return :func:`continuation_run_id`, numbered when the manifest holds that id.

    The stamp resolves one second, and two rows of one point can fall inside it:
    a refusal recorded and the attempt after its cause was fixed, or two
    continuations that each stopped at once. The manifest refuses a second row
    under one id, after the predecessor's outputs have already been archived, so
    the id is numbered the way the archive numbers a folder that exists. The
    point tag still ends it.
    """
    candidate = continuation_run_id(run_id, stamp)
    if candidate not in recorded:
        return candidate
    head, _, tag = candidate.rpartition("/")
    index = 2
    while f"{head}.{index}/{tag}" in recorded:
        index += 1
    return f"{head}.{index}/{tag}"


@workspace_activity("continuation", verbose_only=True)
def resolve_continuation(
    workspace: CampaignWorkspace,
    case: SimCase,
    point: Mapping[str, float],
    *,
    run_id: str,
    recipe: ScriptRecipe | None = None,
    fs_version: str | None = None,
    expand: bool = True,
) -> dict[str, object] | None:
    """Resolve the two facts a continuation needs, from the record it continues.

    None where the row states no ``RESTART``, which is every ordinary row.

    With ``expand`` False (``plan``) a compacted simulation is left compacted:
    a preview writes nothing to the disk, so the saved file is not looked for
    and the original frame is not recovered; the run expands it.

    THE ROW SAYS HOW MUCH MORE AND THE MANIFEST SAYS FROM WHAT. Which run
    stopped, where it stopped, and which saved simulation it left are all
    answers the record holds; the builder is a pure function of its case and
    must not go looking for them, so they are resolved here and set on the
    point case as two reserved variables.
    """
    request = parse_restart(case)
    if request is None:
        return None
    tag = point_name(case, point)
    # FR-96: a CONVERGED unsteady march is continued by ADDITIONAL_REVS
    # or ADDITIONAL_ITERS, once per request.
    previous = refuse_what_cannot_continue(workspace, case.sim_id, tag, request)
    iterations = restart_steps(request, previous)
    step_offset = _continued_step_offset(workspace, previous)
    saved = next(
        (
            name
            for name in previous.outputs
            if str(name).lower().endswith(SIMULATION_SUFFIX)
            and not str(name).lower().endswith("_debug.fsm")
        ),
        None,
    )
    if saved is None:
        raise CampaignConfigError(
            f"run {previous.run_id!r} stopped at {previous.status} and collected no saved "
            f"simulation ({SIMULATION_SUFFIX}), so there is no state to reopen. Every point "
            "of a row naming a run type saves its simulation and no artifact can turn that "
            "export off, so run the row again."
        )
    folder = workspace.sim_dir(case.sim_id)
    compacted = (
        not expand and not folder.is_dir() and folder.with_name(folder.name + ".zip").is_file()
    )
    if expand:
        ensure_sim_expanded(workspace, case.sim_id, reason="continuation")
    if not compacted and not (workspace.sim_dir(case.sim_id) / str(saved)).is_file():
        raise CampaignConfigError(
            f"run {previous.run_id!r} stopped at {previous.status} and recorded its saved "
            f"simulation as {saved}, which is not in {workspace.sim_dir(case.sim_id)}. A "
            "continuation reopens that file, so it cannot start without it; restore it, or "
            f"remove the {RESTART_VARIABLE} key to march the point from the start."
        )
    _verify_saved_simulation(workspace.sim_dir(case.sim_id), previous, str(saved))
    _refuse_a_field_the_stopped_run_did_not_read(case, tag, previous)
    recovery: dict[str, object] = {}
    if (
        not compacted
        and "tecplot" in classify_outputs([str(name) for name in case.outputs])
        and _recorded_loads_frame(previous) is None
    ):
        try:
            # `resolve_recipe` returns the imported function as a plain Callable; it is a
            # ScriptRecipe, whose named parameters a Callable type cannot state.
            original_recipe = recipe or cast(ScriptRecipe, resolve_recipe(case.recipe))
        except ValueError as error:
            raise CampaignConfigError(f"cannot rebuild the original row: {error}") from error
        recovery = _recover_continuation_frame(
            workspace,
            case,
            point,
            previous,
            str(saved),
            original_recipe,
            fs_version or case.fs_build or previous.fs_version_requested,
        )
    restart = request_record(request)
    if case.fsi is not None or case.fsi_external is not None:
        if compacted:
            raise CampaignConfigError(
                "Expand the stopped simulation before planning FSI continuation."
            )
        try:
            plan = _structural_restart(
                case_at_point(case, point),
                previous,
                folder / str(saved),
                step_offset,
                fs_version or case.fs_build or previous.fs_version_requested,
            )
        except (OSError, ValueError) as error:
            raise CampaignConfigError(
                f"Run {previous.run_id}: {error} Restore the original files or remove RESTART."
            ) from error
        recovery["structure"] = restart["structure"] = plan
        plan["source"] = (Path(str(saved)).parent / "state.json").as_posix()
        summary = (
            f"The structure stopped at step {plan['structural_step']} and the solver at step "
            f"{step_offset}. Structural action before the next step: {plan['action']}."
        )
        warnings.warn(" ".join([summary, *plan["warnings"]]), PyflightstreamWarning, stacklevel=2)
    return {
        "continues": previous.run_id,
        "iterations": iterations,
        "step_offset": step_offset,
        "saved": str(saved),
        "form": request.form,
        "restart": restart,
        **recovery,
    }


def _structural_restart(
    case: SimCase, previous: RunRecord, saved: Path, step: int, version: str
) -> dict[str, Any]:
    """Verify the stopped structure and its mapping before the campaign archives anything."""
    from pyflightstream.cases.fsi_workspace import (
        _check_continuation_route,
        saved_callback_command,
    )
    from pyflightstream.cases.workflows import effective_fsi_config, select_workflow

    script = Script(version)
    if case.fsi_external is not None:
        raise CampaignConfigError(
            "An external structural program cannot continue. Remove RESTART and run from the start."
        )
    if case.fsi is None or select_workflow(case) != "unsteady_rotor":
        raise CampaignConfigError(
            "FSI continuation requires an unsteady rotor with the built-in structure. "
            "Remove RESTART and run from the start."
        )
    route = case.fsi.morphing
    _check_continuation_route(script.version.canonical, route)
    from pyflightstream.fsi.config import config_sha256
    from pyflightstream.fsi.driver import STATE_FILE, alignment_plan

    folder = saved.parent
    path = folder / STATE_FILE
    if not path.is_file():
        raise CampaignConfigError(
            f"Run {previous.run_id} left no structural state in {folder}. "
            "Restore state.json or run from the start."
        )
    if previous.fsi_state_sha256 is not None and previous.fsi_state_sha256 != file_sha256(path):
        raise CampaignConfigError(
            f"state.json changed after run {previous.run_id} ended. Restore the original file."
        )
    try:
        saved_callback_command(case, str(saved))
        cfg = effective_fsi_config(case, version=script.version)
        assert cfg is not None
        alignment = alignment_plan(folder, cfg, step)
    except (OSError, ValueError, IndexError) as error:
        raise CampaignConfigError(
            f"Cannot continue run {previous.run_id}: {error}. Restore its structural files "
            "or run from the start."
        ) from error
    if previous.fsi_step is not None and previous.fsi_step != alignment["structural_step"]:
        alignment["warnings"].append(
            f"The record states structural step {previous.fsi_step}. "
            f"The state file holds step {alignment['structural_step']}."
        )
    if previous.fsi_state_sha256 is None:
        alignment["warnings"].append("The older record has no digest of state.json.")
    _verify_rotor_mapping(case, script, previous, folder, cfg.node_map_file)
    alignment["source_run"] = previous.run_id
    alignment["digest_recorded"] = previous.fsi_state_sha256 is not None
    alignment["config_sha256"] = config_sha256(cfg)
    alignment["build"] = script.version.canonical
    alignment["route"] = route
    return alignment


def _verify_saved_simulation(sim_dir: Path, previous: RunRecord, saved: str) -> None:
    """Refuse a replacement of the stopped solver state under its recorded name."""
    recorded = previous.outputs_sha256.get(saved)
    if recorded is not None and file_sha256(sim_dir / saved) != recorded:
        raise CampaignConfigError(
            f"run {previous.run_id!r} recorded the saved simulation {saved} under another "
            "digest than the file now in "
            f"{sim_dir}, so it is not the state that run saved; "
            "restore the original file, or remove the "
            f"{RESTART_VARIABLE} key to march the point from the start."
        )


def _verify_rotor_mapping(
    case: SimCase, script: Script, previous: RunRecord, folder: Path, node_map: str
) -> None:
    """Compare the rotor files with both the earlier record and the regenerated inputs."""
    from pyflightstream.cases.fsi_workspace import FAMILY_FILE, NODES_FILE
    from pyflightstream.cases.workflows import build_script

    if case.geometry is None:
        raise CampaignConfigError("Restore the rotor geometry before continuing.")
    geometry = Path(case.geometry)
    if previous.inputs_sha256.get(geometry.name) != file_sha256(geometry):
        _changed_input(previous, geometry.name)
    variables = {key: value for key, value in case.variables.items() if key != RESTART_VARIABLE}
    build_script(case.model_copy(update={"variables": variables}), script)
    for name in (NODES_FILE, node_map, FAMILY_FILE):
        payload = script.pending_input_files[name]
        if not isinstance(payload, str) or previous.inputs_sha256.get(name) not in {
            text_sha256(payload),
            text_sha256(payload.replace("\n", "\r\n")),
        }:
            _changed_input(previous, name)
        if file_sha256(folder / name) != previous.inputs_sha256[name]:
            _changed_input(previous, name)


def _changed_input(previous: RunRecord, name: str) -> None:
    raise CampaignConfigError(
        f"{name} differs from the one run {previous.run_id} read. "
        "Restore the original geometry and pproc or run from the start."
    )


def _continued_step_offset(workspace: CampaignWorkspace, previous: RunRecord) -> int:
    """Read the whole-row step from recorded local counts and continuation ancestry.

    New records carry the absolute start offset. Legacy continuation records
    are summed through their predecessors; a missing count or ancestor refuses
    instead of treating the continued march as step zero.
    """
    records = {record.run_id: record for record in workspace.read_manifest()}
    total = 0
    seen: set[str] = set()
    current = previous
    while current.run_id not in seen:
        seen.add(current.run_id)
        window = current.export_window or {}
        stopped = current.stopped_at or {}
        steps = stopped.get("step")
        if steps is None:
            steps = current.action_count
        completed = current.status in {
            RunStatus.CONVERGED,
            RunStatus.COMPLETED_MAX_ITER,
            RunStatus.MAX_ITER_REACHED,
        }
        if steps is None and completed:
            steps = _marched_steps(workspace.sim_dir(current.sim_id), current)
        if steps is None and completed and (current.continues is None or "step_offset" in window):
            steps = window.get("time_iterations")
        if steps is None and completed and current.continues is None:
            value = (current.reductions or {}).get("time_iterations")
            if isinstance(value, int):
                steps = value
        if steps is None or steps < 0:
            raise CampaignConfigError(
                f"run {current.run_id!r} does not prove how many steps already ran; "
                "restore its counter or march script before continuing"
            )
        total += steps
        if "step_offset" in window:
            offset = window["step_offset"]
            if offset < 0:
                raise CampaignConfigError(
                    "the recorded continuation step offset must not be negative"
                )
            return total + offset
        if current.continues is None:
            return total
        ancestor = records.get(current.continues)
        if ancestor is None:
            raise CampaignConfigError(
                f"run {current.run_id!r} names missing predecessor {current.continues!r}; "
                "restore that record before continuing"
            )
        current = ancestor
    raise CampaignConfigError("the continuation records contain a cycle; repair their ancestry")


def _refuse_a_field_the_stopped_run_did_not_read(
    case: SimCase, tag: str, previous: RunRecord
) -> None:
    """Refuse a custom free stream the run being continued did not solve in (G15).

    A CONTINUATION WRITES NO FREE STREAM: it reopens the saved simulation,
    which carries the one the stopped run solved in, and marches on in it. So
    the field a continuing row names must be the one that run read, the file
    its record hashes under the same name to the same digest. Any other field,
    a key added to a row that stopped under the CONSTANT free stream or a file
    edited since the stop, would be hashed into the new record and never
    solved. A file no longer there is the builder's to refuse, by name.
    """
    if case.freestream_profile is None:
        return
    field = Path(case.freestream_profile)
    if not field.is_file():
        return
    recorded = previous.inputs_sha256.get(field.name)
    current = file_sha256(field)
    declaration = case.variables.get("FREESTREAM_UNITS") or case.freestream_units
    if declaration != previous.freestream_units:
        raise CampaignConfigError(
            f"case {case.sim_id!r} point {tag} states FREESTREAM_UNITS {declaration!r} and "
            f"{RESTART_VARIABLE}, and the run it continues, {previous.run_id!r}, read its "
            f"custom field under FREESTREAM_UNITS {previous.freestream_units!r}. A "
            "continuation reopens the saved field and would reinterpret it. Restore the "
            f"declaration the run read, or remove the {RESTART_VARIABLE} key to start a new "
            "run in the field."
        )
    if recorded == current:
        return
    stated = case.variables.get(FREESTREAM_VARIABLE)
    named = (
        f"{FREESTREAM_VARIABLE}: {stated}"
        if stated is not None
        else f"the custom free stream {field}"
    )
    if recorded is None:
        what = f"its record hashes no {field.name}, so it solved in another free stream"
        remedy = f"without {FREESTREAM_VARIABLE}"
    else:
        what = (
            f"it read {field.name} with other bytes than the file holds now (sha256 "
            f"{recorded[:12]}... then, {current[:12]}... now)"
        )
        remedy = "with the file restored to the bytes it read"
    raise CampaignConfigError(
        f"case {case.sim_id!r} point {tag} states {named} and {RESTART_VARIABLE}, and the run "
        f"it continues, {previous.run_id!r}, did not solve in that field: {what}. A "
        "continuation reopens the saved simulation and writes no free stream, so it would "
        "march on in the stopped run's and record this field as read. Remove the "
        f"{RESTART_VARIABLE} key to march the point from the start in the field, or continue "
        f"it {remedy}."
    )


def _queued_record_of_point(
    workspace: CampaignWorkspace, sim_id: str, name: str
) -> RunRecord | None:
    """Return a SUBMITTED record of this simulation and point, or None.

    Asked for EVERY executor: a local point runs in the same
    datapoint folder a submitted one does, so a local run meets a queued job
    of another campaign that names the same simulation and point.
    """
    for record in workspace.read_manifest():
        if record.sim_id != sim_id or record.status is not RunStatus.SUBMITTED:
            continue
        # A steady row is ONE job, recorded under the row's id, which lists its points.
        if record.run_id.endswith(f"/{name}") or any(
            isinstance(entry, Mapping) and entry.get("tag") == name for entry in record.points_ran
        ):
            return record
    return None


def _refuse_an_import_count_nothing_logs(
    case: SimCase, script: Script, executor: object | None
) -> None:
    """Refuse a script that imports trailing edges after its log export was turned off.

    G02. The run holds a trailing-edge import to the count the solver logs as
    imported, because a point that matches no edge marks nothing and the
    solver says nothing about it; the solver writes a log of its own only when
    it ends abnormally, so the count is read from the log the script exports.
    The builder refuses a file-route row whose outputs name no log, but it
    reads the NAMES, and ``EXPORT_LOG: false`` then leaves the named log with
    nothing to write it, which would leave the point recorded
    FAILED_INCOMPLETE_OUTPUT after consuming a seat.

    So this reads the script as built, after every switch: a case that states
    the switch false and a script that carries no ``EXPORT_LOG`` is refused,
    at plan (``executor`` None) and before the solver starts. The one
    exception is a machine whose HPC profile turns the export off itself
    (``export_log = false``, which a profile states only beside a
    ``native_log``): its scheduler writes the log, `collect` copies it to the
    declared name and the count is read from it there. The plan does not know
    the machine, so it refuses the switch in the row, where it is never needed:
    a machine that writes its own log says so in its profile.

    RUN LOCALLY ON SUCH A MACHINE (``--local``) the point runs too: the
    declared log is written from what the solver printed and the count read
    from it, and a solver that printed nothing leaves the point recorded
    FAILED_INCOMPLETE_OUTPUT naming the machine, never accepted in silence.
    """
    if script.wake_edge_points is None:
        return
    stated = case.variables.get(EXPORT_LOG_VARIABLE)
    try:
        if stated is None or read_a_choice(stated, context=EXPORT_LOG_VARIABLE):
            return
    except ValueError:
        return  # a word the builder reads, and refuses there by name
    if "EXPORT_LOG" in script.render().splitlines():
        return
    if not _machine_exports_log(executor):
        return
    raise CampaignConfigError(
        f"case {case.sim_id!r} imports {script.wake_edge_points} trailing-edge points from "
        f"a file and states {EXPORT_LOG_VARIABLE}: {stated}, so its script exports no "
        "solver log and the log it declares has nothing to write it. The run compares the "
        "count of trailing edges the solver logs as imported with the points it wrote, "
        "because a point that matches no edge marks nothing and the solver says nothing "
        "about it; without the log the count cannot be read and the point would be "
        f"recorded FAILED_INCOMPLETE_OUTPUT after the solve. Take {EXPORT_LOG_VARIABLE} "
        "out of the row. A machine that aborts at EXPORT_LOG says so in its HPC profile "
        "([log] export_log = false, with native_log naming the log its scheduler writes), "
        "and the count is then read from that log."
    )


def queued_points(
    workspace: CampaignWorkspace,
    manifest: Mapping[str, RunRecord],
    run_ids: Sequence[str],
    *,
    redo: bool = False,
    selected_sims: Collection[str] = (),
) -> list[str]:
    """Return the run ids a forced re-run may not supersede, or refuse by batch.

    Parameters
    ----------
    workspace : CampaignWorkspace
        The workspace the run belongs to.
    manifest : mapping
        The records by run id.
    run_ids : sequence of str
        The recorded points the forced re-run would supersede.
    redo : bool
        ``force_rerun_all``: a SUBMITTED point or a point of a running batch is
        redone, so it is warned of (its job is not cancelled) and not returned.
    selected_sims : collection of str
        The simulations this run redoes, across all its cases. A batch's other
        points are named in the warning as staying in the job, because this is
        called once per case and ``run_ids`` cannot tell a sibling that stays
        from one the next case redoes.

    Returns
    -------
    list of str
        The ids still SUBMITTED, which the caller refuses as queued; none under ``redo``.

    Raises
    ------
    WorkspaceError
        Without ``redo``, if one of the points belongs to a batch whose job has
        not ended; the message names the batch.
    """
    records = [manifest[run_id] for run_id in run_ids if run_id in manifest]
    running = running_batches(workspace.root, manifest.values())
    in_jobs = {
        record.run_id: label for record in records for label in running if _in_batch(record, label)
    }
    if in_jobs and redo:
        warnings.warn(
            "force_rerun_all redoes "
            + ", ".join(f"{run_id} (job {label})" for run_id, label in in_jobs.items())
            + ", points of a batch with no sign that its job has ended. That job is not "
            "cancelled by this run and writes the batch folder until it ends, holding its "
            "licence, while the redone points run in the simulation's own folder. "
            "pyflightstream does not know the scheduler's job id, so look for the job in "
            "the scheduler: cancelling it ends every point of that job."
            + _left_in_the_job(manifest, in_jobs, selected_sims),
            PyflightstreamWarning,
            stacklevel=2,
        )
    for record in records:
        for label in running:
            if _in_batch(record, label) and not redo:
                raise WorkspaceError(
                    f"force_rerun (CLI: --force-rerun) names {record.run_id}, a point of "
                    f"batch {label}, whose job has not ended: it is still writing the batch "
                    "folder this point came from, and redoing the point now would run it "
                    "beside the job. Wait for the batch to end and collect it "
                    "(pyfs-matrix collect); nothing was archived or run."
                )
    queued = [
        record.run_id
        for record in records
        if record.status is RunStatus.SUBMITTED and not (redo and record.run_id in in_jobs)
    ]
    ended = [run_id for run_id in queued if redo and _batch_label(manifest[run_id]) is not None]
    if ended:
        warnings.warn(
            f"force_rerun_all redoes {', '.join(ended)}, of a batch whose job ended and was "
            "not collected: what that job wrote stays in the batch folder, and is neither "
            "collected nor archived.",
            PyflightstreamWarning,
            stacklevel=2,
        )
        queued = [run_id for run_id in queued if run_id not in ended]
    if queued and redo:
        warnings.warn(
            f"force_rerun_all redoes {', '.join(queued)}, recorded as SUBMITTED: a point "
            "recorded as submitted may still be in the scheduler's queue, and it is not "
            "cancelled by this run. A job still queued or running holds its licence and "
            "writes into the same point folder as the new one, and collect cannot tell "
            "the two apart: what it writes there is recorded as the new run's. "
            "pyflightstream does not know the scheduler's job id: look for the job in the "
            "scheduler and cancel it if it is there.",
            PyflightstreamWarning,
            stacklevel=2,
        )
        return []
    return queued


def _batch_label(record: RunRecord) -> str | None:
    job = (record.submission or {}).get("job")
    if isinstance(job, Mapping) and job.get("kind") == "batch":
        return str(job.get("label"))
    return None


def _left_in_the_job(
    manifest: Mapping[str, RunRecord],
    in_jobs: Mapping[str, str],
    selected_sims: Collection[str],
) -> str:
    """End the batch warning: what stays in the job this run does not redo."""
    labels = set(in_jobs.values())
    left = [
        record.run_id
        for record in manifest.values()
        if record.status is RunStatus.SUBMITTED
        and record.sim_id not in selected_sims
        and _batch_label(record) in labels
    ]
    if not left:
        return " Cancel it in the scheduler."
    return (
        f" {', '.join(left)} stay in that job and are collected from it, so cancelling it "
        "loses them: let it end, or redo them too."
    )


def _in_batch(record: RunRecord, label: str) -> bool:
    job = (record.submission or {}).get("job")
    return isinstance(job, Mapping) and job.get("label") == label
