"""Match transition trips to unique edges on the imported mesh in metres."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import numpy

from pyflightstream._digest import file_sha256
from pyflightstream.cases.mesh import BoundaryDeclarations
from pyflightstream.workspace._edge_points import _as_written, _match_midpoints, _read_edge_points
from pyflightstream.workspace._mesh_frame import frame_matrix
from pyflightstream.workspace._refine._obj import edge_midpoints, read_obj
from pyflightstream.workspace.inputs import InputArtifactError
from pyflightstream.workspace.wake_edges import length_scale


def bind_trip_points(
    declarations: BoundaryDeclarations,
    source: Path,
    unit: str,
    sidecar: Path,
    *,
    declared: Sequence[str] | None,
    inputs: dict[str, str],
) -> BoundaryDeclarations:
    """Resolve each trip in the imported frame and record its source digest."""
    if declarations.transition_trips:
        bound_trips = []
        for trip in declarations.transition_trips:
            file = Path(trip.points_file)
            if not file.is_file():
                raise InputArtifactError(f"{sidecar}: transition_trips.{trip.label} needs {file}.")
            inputs[trip.points_file] = file_sha256(file)
            points = _matched_trip_points(trip, source, unit, declared)
            bound_trips.append(
                trip.model_copy(update={"points_m": tuple(map(tuple, points.tolist()))})
            )
        declarations = declarations.model_copy(update={"transition_trips": tuple(bound_trips)})

    return declarations


def _matched_trip_points(
    trip, mesh: Path, mesh_unit: str, declared: Sequence[str] | None = None
) -> numpy.ndarray:
    """Return the matched mesh midpoints in metres, in file order and in the import frame."""
    source = Path(trip.points_file)
    read = _read_edge_points(source, trip=True)
    points = read.points.reshape(-1, 3)
    if declared is not None:
        points = points @ numpy.asarray(frame_matrix(declared)).T
    scaled = (points * length_scale(read.unit, "METER")).reshape(read.points.shape)
    obj = read_obj(mesh)
    vertices = obj.verts * length_scale(mesh_unit, "METER")
    edges, mids = edge_midpoints(vertices, [f for group in obj.families.values() for f in group])
    if scaled.shape[1] == 3:
        nearest = _match_midpoints(
            read.points,
            scaled,
            mids,
            trip.tolerance,
            source,
            lines=read.lines,
            points_unit=read.unit,
            simulation_unit="METER",
            trip=True,
        )
        return mids[nearest]
    nearest, distances = _corner_matches(scaled, vertices[edges])
    seen = set()
    for i, (edge, distance) in enumerate(zip(nearest, distances, strict=True)):
        where = f"{source}: line {read.lines[i]}, point {_as_written(read.points[i])}"
        if distance > trip.tolerance:
            raise InputArtifactError(
                f"{where} {read.unit} is {distance:.6g} m from the nearest mesh edge, "
                f"outside tolerance {trip.tolerance:g} m. Check the units and coordinates."
            )
        if edge in seen:
            raise InputArtifactError(f"{where} repeats a mesh edge. Name each edge once.")
        seen.add(edge)
    return mids[nearest]


def _corner_matches(rows, ends):
    """Minimize the larger endpoint error, testing both orientations of each edge."""
    nearest = []
    distances = []
    for row in rows:
        pair = row.reshape(2, 3)
        forward = numpy.linalg.norm(ends - pair, axis=2).max(axis=1)
        reverse = numpy.linalg.norm(ends - pair[::-1], axis=2).max(axis=1)
        errors = numpy.minimum(forward, reverse)
        best = errors.argmin()
        nearest.append(best)
        distances.append(errors[best])
    return numpy.asarray(nearest), numpy.asarray(distances)
