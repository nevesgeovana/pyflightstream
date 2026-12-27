"""Validate the trip log and publish the marked mesh with its evidence as one set."""

from __future__ import annotations

import json
import re
import shutil
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pyflightstream._textio as _textio
from pyflightstream._digest import file_sha256
from pyflightstream._errors import PyflightstreamError
from pyflightstream.versions import resolve

if TYPE_CHECKING:
    from pyflightstream.workspace._mark_boundaries import BoundaryMarkingPlan


class BoundaryMarkingError(PyflightstreamError):
    """A marking pass failed its solver execution or saved-state read-back."""


def check_trip_counts(trips: tuple[dict[str, Any], ...], log: str) -> None:
    """Require one recorded import per declaration before publishing any saved mesh."""
    counts = re.findall(r"(?im)^\s*(\d+) turbulent trip edges? imported\s*$", log)
    for i, trip in enumerate(trips):
        actual = int(counts[i]) if i < len(counts) else 0
        if actual != trip["points"]:
            raise BoundaryMarkingError(
                f"{trip['label']}: staged {trip['points']} trip points, but the log reports "
                f"{actual} imported trip edges. Check the tolerance and mesh edge locations."
            )
    if len(counts) > len(trips):
        raise BoundaryMarkingError(
            f"The log lists {len(counts)} trip imports for {len(trips)} files. Check the log."
        )


def publish_record(plan, outcome, summary, package_version):
    """Stage inventory and provenance before promoting the complete output set."""
    assert plan.declarations.fs_build is not None
    saved = plan.work / plan.outputs[0].name
    script = plan.work / plan.outputs[2].name
    inventory = plan.work / plan.outputs[1].name
    count = len(plan.declarations.ports)
    _textio.write_text(
        inventory,
        "\n".join(
            (
                f"boundaries = {json.dumps(plan.names)}",
                f"boundary_faces = {json.dumps(plan.faces)}",
                f"mesh_faces = {sum(plan.faces)}",
                f"mesh_sha256 = {json.dumps(file_sha256(saved))}",
                f"marked_by = {json.dumps(plan.outputs[4].name)}",
            )
        )
        + "\n"
        + (f"marked_port_count = {count}\n" if count else ""),
    )
    record = {
        "schema_version": 1,
        "package_version": package_version,
        "fs_build": plan.declarations.fs_build,
        "solver": {
            "build_id": resolve(plan.declarations.fs_build).build,
            "version": plan.declarations.fs_build,
            "executable": outcome.executable,
            "return_code": outcome.return_code,
            "wall_s": outcome.wall_s,
        },
        "inputs": plan.inputs,
        "script_sha256": file_sha256(script),
        "fsm_sha256": file_sha256(saved),
        "read_back": summary,
    }
    if plan.trips:
        record["transition_trips"] = list(plan.trips)
    if plan.declarations.ports:
        record["ports"] = [
            port.model_dump(mode="json", exclude_none=True) for port in plan.declarations.ports
        ]
    _textio.write_json(plan.work / plan.outputs[4].name, record)
    _promote(plan)
    return record


def _promote(plan: BoundaryMarkingPlan) -> None:
    """Back up destinations before replacing them, rolling back a failed promotion."""
    backups: dict[Path, Path | None] = {}
    promoted: list[Path] = []
    with tempfile.TemporaryDirectory(prefix="promote-", dir=plan.work) as directory:
        try:
            for index, destination in enumerate(plan.outputs):
                backup = Path(directory) / str(index) if destination.exists() else None
                if backup is not None:
                    shutil.copyfile(destination, backup)
                backups[destination] = backup
            for destination in plan.outputs:
                temporary = Path(directory) / (destination.name + ".new")
                shutil.copyfile(plan.work / destination.name, temporary)
                temporary.replace(destination)
                promoted.append(destination)
        except OSError as error:
            for destination in reversed(promoted):
                backup = backups[destination]
                if backup is None:
                    destination.unlink()
                else:
                    backup.replace(destination)
            raise BoundaryMarkingError(
                f"promotion failed; prior outputs restored: {error}"
            ) from error
