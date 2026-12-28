"""What the structure of a coupled point says beside the verdict on its flow.

A steady coupled point states its last structural call in the solver log
(:func:`with_coupling`). A continued rotor states it in the callback's own state
file (:func:`_structural_record`), and a callback that stopped before the solver
did fails the point (:func:`_missing_structural_calls`), whether the point ran
here or was collected from a job (:func:`judge_collected_structure`).
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from pyflightstream._digest import file_sha256
from pyflightstream.cases.fsi_workspace import STEADY_AEROELASTIC_ITERATIONS
from pyflightstream.results.core import parse_number
from pyflightstream.results.log import RESTART_MARKER
from pyflightstream.workspace import RunStatus

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

    from pyflightstream.cases import SimCase

_CALL = re.compile(r"Aeroelastic solver residual for FSI iteration-(\d+)\s+is\s*(\S*)")


def _last_call(log_path: Path | None) -> tuple[int | None, float | None]:
    """Read the last call since the last reset, including a final unreadable value."""
    if log_path is None:
        return None, None
    last = None
    with log_path.open(encoding="utf-8", errors="replace") as stream:
        for line in stream:
            clean = line.replace("\x00", "").strip()
            if RESTART_MARKER in clean or clean.startswith("Solver initialized in "):
                last = None
            elif match := _CALL.fullmatch(clean):
                last = match
    if last is None:
        return None, None
    calls = int(last[1])
    try:
        value = parse_number(last[2])
    except ValueError:
        return calls, None
    return calls, value if math.isfinite(value) else None


@dataclass(frozen=True)
class CouplingVerdict:
    """The fields structural evidence can change in the flow verdict."""

    status: RunStatus
    residual_note: str
    warnings: list[str] | None


def with_coupling(
    case: SimCase | None,
    mode: str | None,
    log_path: Path | None,
    status: RunStatus,
    *,
    residual_note: str | None,
    warnings: list[str] | None,
) -> CouplingVerdict | None:
    """Record steady coupling and judge its declared threshold (FR-3911 and FR-3912)."""
    if (
        mode != "steady"
        or case is None
        or status
        not in (
            RunStatus.CONVERGED,
            RunStatus.COMPLETED_MAX_ITER,
            RunStatus.MAX_ITER_REACHED,
        )
    ):
        return None
    external = getattr(case, "fsi_external", None)
    if external is None and getattr(case, "fsi", None) is None:
        return None
    limit = (external.max_iterations if external else None) or STEADY_AEROELASTIC_ITERATIONS
    threshold = external.convergence_threshold if external else None
    if threshold is None:
        threshold = case.solver.aeroelastic_convergence_threshold

    calls, residual = _last_call(log_path)
    count = str(calls) if calls is not None else "unknown"
    reading = str(residual) if residual is not None else "unknown"
    target = str(threshold) if threshold is not None else "not specified"
    # FR-3912. Only the last structural call at the cap can overturn flow convergence.
    comparison = ","
    if calls == limit and residual is not None and threshold is not None and residual > threshold:
        comparison = " above"
        if status is RunStatus.CONVERGED:
            status = RunStatus.COMPLETED_MAX_ITER
    note = (
        f"coupling calls {count} of {limit}, coupling residual {reading}"
        f"{comparison} threshold {target}"
    )
    if residual_note:
        note = f"{residual_note}; {note}"
    if calls == limit and threshold is None:
        key = (
            "[coupling] convergence_threshold" if external else "aeroelastic_convergence_threshold"
        )
        warning = (
            f"Steady coupling reached its limit of {limit} calls with coupling residual "
            f"{reading}. Set {key} to check structural convergence. "
            "The key needs FlightStream 26.125 or later."
        )
        warnings = [*(warnings or []), warning]
    elif calls == limit and residual is None:
        if status is RunStatus.CONVERGED:
            status = RunStatus.COMPLETED_MAX_ITER
        warning = (
            f"Steady coupling reached its limit of {limit} calls and its last coupling residual "
            f"is not a finite number. Structural convergence to {target} is not shown."
        )
        warnings = [*(warnings or []), warning]
    return CouplingVerdict(status, note, warnings)


def _structural_record(work_dir: Path) -> dict[str, Any]:
    """Identify the final callback state without adding it to the solver outputs."""
    from pyflightstream.fsi.state import load_state

    path = work_dir / "state.json"
    try:
        return {"fsi_step": load_state(path).step_count, "fsi_state_sha256": file_sha256(path)}
    except (OSError, ValueError):
        return {}


def _missing_structural_calls(expected: int, actual: int | None) -> str | None:
    """Name a solver advance that the structural callbacks did not complete."""
    if actual is not None and actual >= expected:
        return None
    missing = "unknown" if actual is None else str(expected - actual)
    return (
        f"FSI reached structural step {actual} at solver step {expected} "
        f"({missing} missing calls). Check the callback log and run from the start."
    )


def judge_collected_structure(
    work_dir: Path,
    restart: Mapping[str, Any] | None,
    update: dict[str, object],
    status: RunStatus,
    verdict: str | None,
    *,
    window: Mapping[str, Any] | None = None,
) -> RunStatus:
    """Record a collected point's structure and fail it where the callbacks fell behind.

    ``update`` already holds the point's action count and the step where a clock
    stopped it, which is the solver step that the structure is held to. Without a
    counter, a completed point is held to the steps of its export ``window``, then
    to the steps its log reports, as a local point is. A point that continues no
    structure only has its state recorded.
    """
    update.update(_structural_record(work_dir))
    plan = (restart or {}).get("structure")
    stop = update.get("stopped_at")
    local = stop.get("step") if isinstance(stop, dict) else update.get("action_count")
    if local is None and status in {
        RunStatus.CONVERGED,
        RunStatus.COMPLETED_MAX_ITER,
        RunStatus.MAX_ITER_REACHED,
    }:
        local = (window or {}).get("time_iterations")
    if local is None:
        local = update.get("time_steps")
    if not isinstance(plan, dict) or not isinstance(local, int):
        return status
    reached = update.get("fsi_step")
    failure = _missing_structural_calls(
        plan["solver_step"] + local, reached if isinstance(reached, int) else None
    )
    if not failure:
        return status
    update.update(
        status=RunStatus.FAILED_EXECUTION, error=" ".join(filter(None, (verdict, failure)))
    )
    return RunStatus.FAILED_EXECUTION
