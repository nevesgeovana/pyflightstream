"""Add the structural evidence of a steady coupled point to its flow judgment."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

from pyflightstream.cases.fsi_workspace import STEADY_AEROELASTIC_ITERATIONS
from pyflightstream.results.core import parse_number
from pyflightstream.results.log import RESTART_MARKER
from pyflightstream.workspace import RunStatus

if TYPE_CHECKING:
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
            f"{reading}. Set {key} to check structural convergence."
        )
        warnings = [*(warnings or []), warning]
    return CouplingVerdict(status, note, warnings)
