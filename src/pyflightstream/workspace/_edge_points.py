"""Read a points file of mesh edges and match each point to one edge.

Trailing-edge marking and transition trips share the file layout and the rule
that one point claims one edge. Both live here, below ``wake_edges``, which
publishes the public names among them.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from pathlib import Path
from typing import NamedTuple

import numpy

from pyflightstream._lengths import METRES_PER_UNIT
from pyflightstream.commands import CommandRegistry
from pyflightstream.script import LENGTH_UNIT_COMMAND
from pyflightstream.workspace.inputs import InputArtifactError


class TrailingEdgePoints(NamedTuple):
    """A trailing-edge points file as read.

    Attributes
    ----------
    unit : str
        The length unit its first line names.
    points : numpy.ndarray
        The points, shape (n, 3), in ``unit``, in file order.
    lines : tuple of int
        The 1-based file line each point was read from, so a refusal can
        name the line a user has to open.
    """

    unit: str
    points: numpy.ndarray
    lines: tuple[int, ...]


def node_file_units() -> tuple[str, ...]:
    """Return the length-unit tokens the command database records.

    Read from the record on every call, for the same reason
    :func:`edge_types` is: a constant here would be a second copy that
    cannot follow a build.

    Returns
    -------
    tuple of str
        The declared values of the simulation length unit, in the order
        the manual page prints them.

    Examples
    --------
    >>> from pyflightstream.workspace.wake_edges import node_file_units
    >>> "METER" in node_file_units()
    True
    """
    entry = CommandRegistry.load().commands[LENGTH_UNIT_COMMAND]
    for arg in entry.args:
        if arg.name == "units":
            return tuple(arg.values or ())
    return ()


def nearest_candidates(
    points: numpy.ndarray, candidates: numpy.ndarray
) -> tuple[numpy.ndarray, numpy.ndarray]:
    """For each point, the index of and the distance to its nearest candidate.

    Brute force in blocks sized to keep the difference array near three
    million numbers, so a fine mesh costs time and not memory, and no
    proximity library is needed.
    """
    index = numpy.empty(len(points), dtype=int)
    distance = numpy.empty(len(points), dtype=float)
    step = max(1, 1_000_000 // max(1, len(candidates)))
    for start in range(0, len(points), step):
        block = points[start : start + step]
        gaps = numpy.linalg.norm(block[:, None, :] - candidates[None, :, :], axis=2)
        chosen = gaps.argmin(axis=1)
        index[start : start + step] = chosen
        distance[start : start + step] = gaps[numpy.arange(len(block)), chosen]
    return index, distance


def _as_written(point: Sequence[float]) -> str:
    """Spell a point as a points file line: x,y,z."""
    return ",".join(repr(float(value)) for value in point)


def _match_midpoints(
    array, scaled, midpoints, tolerance, source, *, lines, points_unit, simulation_unit, trip=False
):
    """Check distances and reject two rows that claim one edge."""
    nearest, distance = nearest_candidates(scaled, midpoints)
    count = len(scaled)
    for position in range(count):
        if distance[position] <= tolerance:
            continue
        where = f", file line {lines[position]}" if lines is not None else ""
        raise InputArtifactError(
            f"{source}: point {position + 1} of {count}{where} ({_as_written(array[position])} "
            f"{points_unit}) lies {distance[position]:.6g} {simulation_unit} from the nearest "
            f"mesh-edge mid-point ({_as_written(midpoints[nearest[position]])} "
            f"{simulation_unit}). The import matches an edge whose mid-point is within "
            f"{tolerance:g} {simulation_unit} of a point and marks nothing, silently, for a "
            "point outside that distance of every edge; an end vertex of an edge is such a "
            f"point. Write the mid-point of each {'trip' if trip else 'trailing-edge'} mesh edge",
            kind="wake_edges",
        )
    first_on: dict[int, int] = {}
    for position, edge in enumerate(nearest.tolist()):
        if edge in first_on:
            raise InputArtifactError(
                f"{source}: "
                + (f"file line {lines[position]}: " if lines else "")
                + f"points {first_on[edge] + 1} and {position + 1} of {count} both "
                f"lie nearest the mesh-edge mid-point {_as_written(midpoints[edge])} "
                f"{simulation_unit}, so the import would mark one edge for two points and "
                "the solver would log fewer imported edges than points written. Name each "
                "edge once",
                kind="wake_edges",
            )
        first_on[edge] = position
    return nearest


def _refuse_edge_row(source: Path, number: int, line: str, *, trip: bool) -> None:
    """Name the malformed row and the layouts accepted by its route."""
    if trip:
        raise InputArtifactError(
            f"{source}: line {number} reads {line!r}. Use three finite numbers per "
            "midpoint or six per corner pair, separated by commas. Use one form per file."
        )
    raise InputArtifactError(
        f"{source}: line {number} reads {line!r}, and every line after the unit "
        "line is one trailing-edge point: x, y and z, three finite numbers "
        "separated by commas",
        kind="wake_edges",
    )


def _check_edge_unit(source: Path, number: int, line: str, role: str, scaled: str) -> None:
    """Require a point unit with a known scale before reading any coordinates."""
    if line == "OTHER":
        raise InputArtifactError(
            f"{source}: line {number} names OTHER, which names no scale, so its "
            "points cannot be converted to the simulation's length unit. Name the "
            f"unit the points are in, one of: {scaled}",
            kind="wake_edges",
        )
    if line not in METRES_PER_UNIT:
        raise InputArtifactError(
            f"{source}: line {number} reads {line!r}, and a {role} points "
            "file opens with a unit line naming the length unit its points are "
            f"in, one of: {scaled}. A line of numbers there is a file with no unit "
            "line, and its points would have no scale to convert by. A "
            "<stem>.nodes.te.txt from identify-te is the solver's format: name the "
            "<stem>.te.txt beside it",
            kind="wake_edges",
        )


def _read_edge_points(source: Path, *, trip: bool) -> TrailingEdgePoints:
    """Read one unit and one consistent row layout, keeping physical line numbers."""
    role = "transition trip" if trip else "trailing-edge"
    try:
        text = source.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as error:
        raise InputArtifactError(
            f"the {role} points file {source} cannot be read: {error}",
            kind="wake_edges",
        ) from error
    scaled = ", ".join(unit for unit in node_file_units() if unit in METRES_PER_UNIT)
    unit: str | None = None
    points: list[list[float]] = []
    lines: list[int] = []
    widths = (3, 6) if trip else (3,)
    for number, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line:
            continue
        if unit is None:
            _check_edge_unit(source, number, line, role, scaled)
            unit = line
            continue
        try:
            values = [float(field) for field in line.split(",")]
        except ValueError:
            values = []
        if len(values) not in widths or not all(math.isfinite(value) for value in values):
            _refuse_edge_row(source, number, line, trip=trip)
        widths = (len(values),)
        points.append(values)
        lines.append(number)
    if unit is None:
        raise InputArtifactError(
            f"{source}: line 1 is empty, and a {role} points file opens with a unit line "
            f"naming the length unit of its points, one of: {scaled}",
            kind="wake_edges",
        )
    if not points:
        raise InputArtifactError(
            f"{source}: line 1 names its unit, {unit}, and no point after it. The points name the "
            "edges to mark, and with none the import marks nothing and says nothing",
            kind="wake_edges",
        )
    return TrailingEdgePoints(
        unit=unit, points=numpy.asarray(points, dtype=float), lines=tuple(lines)
    )
