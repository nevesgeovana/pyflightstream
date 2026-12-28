"""The history a coupled rotor run keeps, and its alignment with the solver.

A run folder records its calls twice: the counters and samples of
``state.json``, which the next call continues from, and the rows of the
convergence log, which a person reads. This module holds the clock that both
use (revolutions per step, and the phase that the schedule gives), the form of
the log, and the plan that brings the two records to the step where a stopped
solver saved its simulation. It solves nothing: :mod:`pyflightstream.fsi.driver`
makes the calls, and resumes a run with the plan made here.
"""

from __future__ import annotations

import math
import shutil
from pathlib import Path
from typing import Any

import pyflightstream._textio as _textio
from pyflightstream._digest import file_sha256
from pyflightstream.fsi.config import FsiConfig, config_sha256
from pyflightstream.fsi.errors import FsiInputError
from pyflightstream.fsi.loads import parse_sectional_loads
from pyflightstream.fsi.state import (
    LOADS_FILE,
    FsiState,
    check_state_matches_config,
    load_state,
)

__all__ = ["LOG_FILE", "STATE_FILE", "alignment_plan", "revolutions_per_step"]

STATE_FILE = "state.json"


LOG_FILE = "fsi_convergence_log.csv"


_LOG_HEADER = (
    "# pyflightstream FSI convergence log (FSI-R09, FSI-R15)\n"
    "# quasi-steady model: azimuthal (1P) content is trustworthy only where\n"
    "# n Omega / omega_n stays at or below about 0.3 (DLV-007 Section 4.1)\n"
    "call,step,phase,revolutions,solver_iteration,total_normal_force_n,"
    "tip_flap_m,tip_twist_deg,inner_solves,twist_residual_rad,"
    "twist_tolerance_rad,relaxation,config_sha256,tip_flap_signed_m\n"
)


def revolutions_per_step(omega_rad_per_s: float, time_increment_s: float) -> float:
    """Rotor revolutions swept by one unsteady time step.

    Omega dt / (2 pi): constant-speed rotation kinematics, the
    conversion the phase schedule of DLV-007 Section 4.5 is keyed on.
    Omega comes from the configuration and dt from the loads file of
    the run itself, so a config/run mismatch shows up as a wrong phase
    schedule instead of hiding.

    Source: DLV-007 Section 4.5 (phase schedule in revolutions);
    elementary kinematics of rotation at constant angular speed.

    Parameters
    ----------
    omega_rad_per_s : float
        The rotor's angular speed [rad/s], positive and finite.
    time_increment_s : float
        The unsteady time step [s], positive and finite.

    Returns
    -------
    float
        Omega dt / (2 pi), in revolutions.

    Raises
    ------
    FsiInputError
        If the angular speed, time step or computed revolution increment
        is not positive and finite.
    """
    # PFS-2086.004: `<= 0` is False for a NaN, so a NaN or an infinite dt
    # passed and came back as a NaN or infinite revolution count.
    if not (0.0 < omega_rad_per_s < math.inf and 0.0 < time_increment_s < math.inf):
        raise FsiInputError(
            "revolutions need a spinning rotor and an advancing clock: got "
            f"Omega {omega_rad_per_s} rad/s and dt {time_increment_s} s; the "
            "coupled unsteady driver schedules its phases in revolutions "
            "(DLV-007 Section 4.5)"
        )
    revolutions = omega_rad_per_s * time_increment_s / (2.0 * math.pi)
    if not 0.0 < revolutions < math.inf:
        raise FsiInputError(
            f"Omega {omega_rad_per_s} rad/s and dt {time_increment_s} s do not give a "
            "positive finite representable revolution increment; rescale the inputs"
        )
    return revolutions


def _schedule_phase(cfg: FsiConfig, state: FsiState, revolutions: float) -> int:
    """Phase of the current call from the schedule and the state."""
    if state.phase == 4:
        return 4
    schedule = cfg.phases
    if revolutions < schedule.wake_development_revolutions:
        return 1
    if revolutions < schedule.wake_development_revolutions + schedule.averaging_window_revolutions:
        return 2
    return 3


def _refuse_a_log_this_run_cannot_append_to(log_path: Path, state_path: Path) -> None:
    """Refuse a convergence log the rows of this call would not belong to.

    A resumed coupling trace must use the expected column layout (FR-339). Mixing incompatible
    trace layouts is refused rather than appending rows that a reader would misinterpret.

    Raises
    ------
    FsiInputError
        In either case, naming the file and what to do with it.
    """
    if not log_path.is_file():
        return
    if not state_path.is_file():
        raise FsiInputError(
            f"{log_path} exists and {state_path.name} does not, so this folder holds "
            "a previous run's convergence history and no state to resume from. The "
            "log APPENDS, so continuing would write this run's rows under the other "
            "run's, with nothing in the file separating them. Use a fresh working "
            f"directory, or move {log_path.name} aside if the previous history is "
            "wanted."
        )
    columns = _LOG_HEADER.splitlines()[-1]
    with log_path.open(encoding="utf-8") as handle:
        found = next((line.rstrip("\r\n") for line in handle if not line.startswith("#")), "")
    if found and found != columns:
        raise FsiInputError(
            f"{log_path} was started under the columns {found!r}, but the driver "
            f"requires {columns!r}, including tip_flap_signed_m (FR-339). "
            "Appending would put rows of one layout under the header of another. Move "
            f"{log_path.name} aside to resume this run (its rows so far stay in the moved "
            "file, and the resumed rows start a new log with the required header), or "
            "resume it with a compatible driver."
        )


def _append_log(run_dir: Path, row: dict[str, object]) -> None:
    """Append one convergence-log row, writing the header on first use."""
    path = run_dir / LOG_FILE
    line = (
        f"{row['call']},{row['step']},{row['phase']},{row['revolutions']},"
        f"{row['solver_iteration']},{row['total_normal_force_n']},"
        f"{row['tip_flap_m']},{row['tip_twist_deg']},{row['inner_solves']},"
        f"{row['twist_residual_rad']},{row['twist_tolerance_rad']},"
        f"{row['relaxation']},{row['config_sha256']},{row['tip_flap_signed_m']}\n"
    )
    if not path.is_file():
        _textio.write_text(path, _LOG_HEADER + line)
    else:
        with _textio.open_text(path, "a") as handle:
            handle.write(line)


def _last_logged_step(log: Path) -> tuple[int, float | None]:
    """Read the structural clock and its rotation rate from the final numeric row."""
    last = 0
    turns_per_step = None
    if log.is_file():
        with log.open(encoding="utf-8") as rows:
            for row in rows:
                if row[0].isdigit():
                    fields = row.split(",", 4)
                    last = int(fields[1])
                    if last:
                        turns_per_step = float(fields[3]) / last
    return last, turns_per_step


def alignment_plan(folder: Path, cfg: FsiConfig, step: int) -> dict[str, Any]:
    """Choose how to reach the saved solver step without writing files.

    Parameters
    ----------
    folder : Path
        Point folder of the earlier run.
    cfg : FsiConfig
        Effective rotor configuration of the continuation.
    step : int
        Absolute solver step from the run record.

    Returns
    -------
    dict
        Both steps, state digest, action, clock and any gaps in the history.

    Raises
    ------
    FsiInputError
        The structural configuration or convergence log is incompatible.
    """
    path = folder / STATE_FILE
    state = load_state(path)
    identity = config_sha256(cfg)
    if state.config_sha256 != identity:
        raise FsiInputError(
            f"The state was made with configuration {state.config_sha256} and the row "
            f"states {identity}. Restore the FSI input that the run used."
        )
    check_state_matches_config(
        state, blade_count=cfg.blade_count, station_count=len(cfg.blade.station_radii_m)
    )
    log = folder / LOG_FILE
    _refuse_a_log_this_run_cannot_append_to(log, path)
    last, turns_per_step = _last_logged_step(log)
    n = state.step_count
    notices = []
    if last < n:
        notices.append(f"The log lacks the row of call {n}. The structural history has a gap.")
    action = "keep"
    if n > step:
        action = "trim"
    if n < step:
        action = "advance"
        loads = folder / LOADS_FILE
        if n == step - 1 and loads.is_file():
            try:
                report = parse_sectional_loads(loads.read_text(encoding="utf-8"))
            except ValueError:
                pass  # A partial export cannot supply the missing call.
            else:
                if report.current_iteration == step and (
                    state.last_solver_iteration is None
                    or report.current_iteration > state.last_solver_iteration
                ):
                    action = "replay"
        if action == "advance":
            notices.append(
                f"No structural call for steps {n + 1} to {step}. The log has a gap. "
                "An averaging window in phase 2 or 3 crossing the gap holds fewer samples."
            )
    return {
        "structural_step": n,
        "turns_per_step": turns_per_step,
        "solver_step": step,
        "action": action,
        "source_sha256": file_sha256(path),
        "warnings": notices,
    }


def _move_counters_to_solver(
    state: FsiState, cfg: FsiConfig, step: int, turns_per_step: float | None
) -> None:
    """Retain the relaxation field but discard samples beyond the saved azimuth."""
    state.call_count = state.step_count = step
    state.last_solver_iteration = step
    state.load_history = [sample for sample in state.load_history if sample.step <= step]
    state.recorded_twist = [twist for twist in state.recorded_twist if twist.step <= step]
    if state.phase4_start_step is not None and state.phase4_start_step > step + 1:
        state.phase4_start_step = None
        state.phase = 3
    if cfg.time_increment_s is not None:
        turns_per_step = revolutions_per_step(cfg.omega_rad_per_s, cfg.time_increment_s)
    if turns_per_step is not None:
        turns = step * turns_per_step
        state.revolution_history = [
            row for row in state.revolution_history if row.revolution <= math.floor(turns + 1e-9)
        ]
        state.phase = _schedule_phase(cfg, state, turns)


def _restore_stopped_log(archive: Path, work: Path, recorded: int, step: int) -> None:
    """Retain the original bytes unless the archived structure ran ahead of the solver."""
    log = archive / LOG_FILE
    if log.exists() and recorded <= step:
        shutil.copyfile(log, work / LOG_FILE)
    elif log.exists():
        with (
            log.open(encoding="utf-8", newline="") as rows,
            _textio.atomic_text(work / LOG_FILE) as out,
        ):
            for row in rows:
                if not row[0].isdigit() or int(row.split(",", 2)[1]) <= min(step, recorded):
                    out.write(row)
