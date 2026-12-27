"""The structural program's half of direct mesh morphing (FR-341, route C).

With direct morphing the solver imports no structural nodes. Before every
structural call it writes the surface vertices it morphs, one row each, to
:data:`AERO_NODES_FILE`, and it reads back one displacement per row of that
file, in its order, from ``FSIDisp.txt``. With RIGID aerodynamic nodes (the
only direct mode the package offers) the rows are the UNDEFORMED vertices at
every call, and the displacements read back are totals from the undeformed
surface: build 26.125 moved the surface by exactly what was written over two
coupling cycles (FR-341).

So the beam solution is evaluated at each vertex by the rigid-section
kinematics the mapped route encodes at its three nodes per station
(:mod:`pyflightstream.fsi.kinematics`): at station ``s`` a point ``p`` moves
by ``(w_s + theta_s d_s(p)) n_s``, with ``d_s(p)`` its chordwise distance
from the station's elastic-axis node along the toward-leading-edge axis and
``n_s`` the toward-suction axis. Between two stations the two motions are
blended linearly in the point's span coordinate; outside the station range
the end station's motion holds (the structure states nothing beyond its
stations, so nothing is extrapolated). At a structural node the field equals
the row the mapped route writes for it, exactly.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import numpy as np

from pyflightstream.fsi import nodes
from pyflightstream.fsi.errors import FsiInputError

__all__ = [
    "AERO_NODES_FILE",
    "AERO_NODE_COLUMNS",
    "listed_points",
    "read_aero_nodes",
    "rows_in_solver_frames",
    "solver_frame_rows",
    "translations_at_points",
    "turned_about_x",
]

#: The aerodynamic nodes file the solver writes in direct mode, in the
#: aeroelastic working directory: a header, then one row per morphed vertex
#: with :data:`AERO_NODE_COLUMNS` comma separated values (position, unit
#: normal, force), positions in the frame the direct command named.
AERO_NODES_FILE = "FSInodes.txt"
AERO_NODE_COLUMNS = 9


def read_aero_nodes(path: str | Path) -> np.ndarray:
    """Read the vertex positions of the solver's aerodynamic nodes file.

    Parameters
    ----------
    path : str or Path
        The :data:`AERO_NODES_FILE` the solver wrote for this call.

    Returns
    -------
    numpy.ndarray
        Shape ``(rows, 3)``: the X, Y, Z of every row, in file order [m].

    Raises
    ------
    FsiInputError
        If the file is missing, truncated, or does not hold its declared number
        of rows of :data:`AERO_NODE_COLUMNS` finite numbers.
    """
    source = Path(path)
    if not source.is_file():
        raise FsiInputError(
            f"the run folder is configured for direct morphing and holds no {source.name}: the "
            "solver writes it before every structural call when the script set direct mesh "
            "morphing, so this folder's script did not, or the call ran elsewhere"
        )
    return _aero_rows(source.read_text(encoding="utf-8", errors="replace"), source.name)


def _aero_rows(text: str, name: str) -> np.ndarray:
    """Return the positions from the checked table."""
    return _aero_table(text, name)[:, :3]


def _aero_table(text: str, name: str) -> np.ndarray:
    """Check every position, normal and force before returning the aerodynamic table."""
    count = re.search(r"Total elastic aerodynamic nodes:\s*(\d+)", text)
    lines = text.splitlines()
    header = next(
        (
            i
            for i, line in enumerate(lines)
            if line.replace(" ", "").strip() == "X,Y,Z,nx,ny,nz,Fx,Fy,Fz"
        ),
        None,
    )
    remedy = "Let the solver finish writing its aerodynamic nodes file and retry the call."
    if count is None or header is None or int(count[1]) <= 0:
        raise FsiInputError(
            f"{name} has no valid aerodynamic node count and column header. {remedy}"
        )
    rows: list[list[float]] = []
    for number, line in enumerate(lines[header + 1 :], start=header + 2):
        if not line.strip():
            continue
        # FR-3410: the solver draws a line of dashes below the column header and another
        # after the last row, followed by a footer of units, version and date (measured
        # on 26.125 and 26.127). Before the first row it is a separator; after, the end.
        if not line.strip().strip("-"):
            if rows:
                break
            continue
        values = _numbers(line)
        if values is None or len(values) != AERO_NODE_COLUMNS or not np.isfinite(values).all():
            raise FsiInputError(
                f"{name} line {number} is not {AERO_NODE_COLUMNS} finite numbers. {remedy}"
            )
        rows.append(values)
    if len(rows) != int(count[1]):
        raise FsiInputError(
            f"{name} declares {count[1]} aerodynamic nodes but holds {len(rows)} rows. {remedy}"
        )
    return np.asarray(rows, dtype=float)


def _numbers(line: str) -> list[float] | None:
    """Return a comma separated line's numbers, or None for any other line."""
    parts = [part.strip() for part in line.split(",")]
    if len(parts) < 2:
        return None
    try:
        return [float(part) for part in parts]
    except ValueError:
        return None


def translations_at_points(
    layout: nodes.NodeOrderingMap,
    solutions: Sequence[Any],
    points: np.ndarray,
) -> np.ndarray:
    """Evaluate one blade's beam solution at arbitrary points of its surface.

    Parameters
    ----------
    layout : NodeOrderingMap
        The structural layout of the configuration: its stations, the
        elastic-axis node of each and the section axes.
    solutions : sequence
        One structural solution, carrying ``flap_deflection_m`` and
        ``elastic_twist_rad`` per station; direct morphing couples one blade.
    points : numpy.ndarray
        Shape ``(rows, 3)``: the undeformed points, in the frame the layout
        places its nodes in [m].

    Returns
    -------
    numpy.ndarray
        Shape ``(rows, 3)``: the translation of every point [m].

    Raises
    ------
    FsiInputError
        If the layout or the solutions describe more than one blade.
    """
    if layout.blade_count != 1 or len(solutions) != 1:
        raise FsiInputError(
            f"direct morphing couples one blade; the layout holds {layout.blade_count} and "
            f"the solve returned {len(solutions)}"
        )
    triads = nodes.station_triads(layout)
    elastic_axis = nodes.node_positions(layout)[:: len(layout.roles)]
    flap = np.asarray(solutions[0].flap_deflection_m, dtype=float)
    twist = np.asarray(solutions[0].elastic_twist_rad, dtype=float)
    points = np.asarray(points, dtype=float)
    radii = np.asarray(layout.station_radii_m, dtype=float)
    origin = np.asarray(layout.origin_m or (0.0, 0.0, 0.0), dtype=float)
    span = (points - origin) @ triads[0, 2]
    upper = np.clip(np.searchsorted(radii, span, side="right"), 1, len(radii) - 1)
    lower = upper - 1
    weight = np.clip((span - radii[lower]) / (radii[upper] - radii[lower]), 0.0, 1.0)

    def motion(station: np.ndarray) -> np.ndarray:
        chordwise = np.einsum("ij,ij->i", points - elastic_axis[station], triads[station, 0])
        normal = flap[station] + twist[station] * chordwise
        return normal[:, None] * triads[station, 1]

    return (1.0 - weight)[:, None] * motion(lower) + weight[:, None] * motion(upper)


def turned_about_x(points: np.ndarray, angle_rad: float) -> np.ndarray:
    """Return ``points`` turned by ``angle_rad`` about +X (right handed: +Z toward -Y).

    Parameters
    ----------
    points : numpy.ndarray
        Shape ``(rows, 3)``: positions or translations [m].
    angle_rad : float
        The turn [rad].

    Returns
    -------
    numpy.ndarray
        Shape ``(rows, 3)``: the turned rows.
    """
    rows = np.asarray(points, dtype=float)
    c, s = np.cos(angle_rad), np.sin(angle_rad)
    return np.column_stack(
        [rows[:, 0], c * rows[:, 1] - s * rows[:, 2], s * rows[:, 1] + c * rows[:, 2]]
    )


def solver_frame_rows(
    field: np.ndarray,
    *,
    node_type: str,
    azimuth_rad: float,
    import_points: np.ndarray | None = None,
) -> np.ndarray:
    """Return the rows that make the solver morph a turning blade by ``field`` (26.127).

    The solver frames of a Direct route on a blade turning about +X, measured
    on 26.127 at azimuth ``psi`` of the call: RIGID places a listed vertex at
    ``X0 + R(-psi) d`` from the import geometry ``X0``; DEFLECTED places it at
    ``R(psi) X0 + R(-psi) d``. The blade's intended position is
    ``R(psi) (X0 + u)``, ``u`` the field in the blade's rotating frame, so
    RIGID is written ``d = R(psi) (R(psi) (X0 + u) - X0)`` and DEFLECTED
    ``d = R(2 psi) u``.

    Parameters
    ----------
    field : numpy.ndarray
        Shape ``(rows, 3)``: ``u`` at every listed vertex, in the rotating frame [m].
    node_type : str
        ``"RIGID"`` or ``"DEFLECTED"``, the aerodynamic node type the script named.
    azimuth_rad : float
        The blade's azimuth ``psi`` at this call [rad].
    import_points : numpy.ndarray, optional
        Shape ``(rows, 3)``: ``X0``, the import geometry of the listed vertices;
        required for RIGID [m].

    Returns
    -------
    numpy.ndarray
        Shape ``(rows, 3)``: the rows to write [m].

    Raises
    ------
    FsiInputError
        If the node type is neither, or RIGID is given no import geometry of the field's shape.
    """
    u = np.asarray(field, dtype=float)
    if node_type == "DEFLECTED":
        return turned_about_x(u, 2.0 * azimuth_rad)
    if node_type != "RIGID":
        raise FsiInputError(f"no solver frame is measured for {node_type!r} aerodynamic nodes")
    if import_points is None or np.shape(import_points) != u.shape:
        raise FsiInputError(
            "the RIGID compensation writes the field from the import geometry, and the "
            "import geometry given does not hold one row per field row"
        )
    x0 = np.asarray(import_points, dtype=float)
    return turned_about_x(turned_about_x(x0 + u, azimuth_rad) - x0, azimuth_rad)


def listed_points(run_dir: str | Path, turn_rad: float = 0.0) -> np.ndarray:
    """Read the vertices listed in ``run_dir``, turned by ``turn_rad`` about +X.

    A zero turn returns the listing as read. On 26.127 the RIGID listing of a
    turning blade is its import geometry turned by ``-psi`` (FR-3415), so a
    turn of ``+psi`` reads it back at the import geometry.
    """
    points = read_aero_nodes(Path(run_dir) / AERO_NODES_FILE)
    return points if turn_rad == 0.0 else turned_about_x(points, turn_rad)


def rows_in_solver_frames(
    run_dir: str | Path, field: np.ndarray, node_type: str, azimuth_rad: float
) -> np.ndarray:
    """Return :func:`solver_frame_rows` of ``field`` for the vertices listed in ``run_dir``.

    RIGID reads the import geometry from the listing turned back by
    ``azimuth_rad`` (:func:`listed_points`); DEFLECTED needs none.
    """
    x0 = listed_points(run_dir, azimuth_rad) if node_type == "RIGID" else None
    return solver_frame_rows(field, node_type=node_type, azimuth_rad=azimuth_rad, import_points=x0)
