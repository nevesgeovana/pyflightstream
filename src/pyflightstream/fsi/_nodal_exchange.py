"""Exchange vertex forces in newtons with an external modal program."""

import csv
import math
import re
from pathlib import Path

from pyflightstream._lengths import SYMMETRY_M
from pyflightstream._textio import write_text
from pyflightstream.fsi._direct_morphing import AERO_NODES_FILE, _aero_table
from pyflightstream.fsi.errors import FsiInputError
from pyflightstream.fsi.external import ExternalStructure

GRID = "modal_grid.csv"
LOADS = "fsi_nodal_loads.txt"
MIRROR_ROOT = "modal_root.txt"


def vertex_table(mesh: Path) -> tuple[bytes, int]:
    """Write one row per OBJ vertex in file order, preserving coincident vertices."""
    rows = ["node_id,x,y,z"]
    for line in mesh.read_text(encoding="utf-8-sig").splitlines():
        parts = line.partition("#")[0].split()
        if not parts or parts[0] != "v":
            continue
        xyz = [float(field) for field in parts[1:]]
        if len(xyz) != 3 or not all(map(math.isfinite, xyz)):
            raise FsiInputError(f"{mesh}: expected three finite coordinates per vertex in metres.")
        rows.append(",".join([str(len(rows)), *(format(v, ".17g") for v in xyz)]))
    if len(rows) == 1:
        raise FsiInputError(f"{mesh}: export one fixed wing with OBJ vertices in metres.")
    return ("\n".join(rows) + "\n").encode(), len(rows) - 1


def mirror_root(grid: bytes) -> list[int]:
    """Return the OBJ vertex IDs on y = 0 for a wing on either side of the plane."""
    vertices = csv.reader(grid.decode().splitlines())
    next(vertices)
    roots = []
    side = 0.0
    closest = math.inf
    nearest = 0
    for node, _, y, _ in vertices:
        span = float(y)
        distance = abs(span)
        if distance < closest:
            closest, nearest = distance, int(node)
        if distance <= SYMMETRY_M:
            roots.append(int(node))
        elif side and (span > 0) != (side > 0):
            raise FsiInputError(
                f"MIRROR: OBJ vertices on both sides of y = 0. Vertex {node} is "
                f"{distance:g} m from the plane (y = {span:g} m). Mesh one half only."
            )
        else:
            side = span
    if not roots:
        raise FsiInputError(
            f"MIRROR: no vertex on y = 0 within {SYMMETRY_M:g} m. The nearest vertex "
            f"{nearest} is {closest:g} m from the plane. Place the open root on y = 0."
        )
    return roots


def _header(text: str, label: str) -> str:
    # A colon or a gap separates the label and value on the same line.
    pattern = r"^[ \t]*" + re.escape(label) + r"(?:[ \t]*:[ \t]*|[ \t]+)([^\s:]+)[ \t]*\r?$"
    matches = re.findall(pattern, text, re.MULTILINE)
    if len(matches) != 1:
        raise FsiInputError(f"{AERO_NODES_FILE}: expected one {label}.")
    return matches[0]


def _positive(text: str, label: str) -> float:
    value = float(_header(text, label))
    if not math.isfinite(value) or value <= 0:
        raise FsiInputError(f"{AERO_NODES_FILE}: expected positive finite {label}.")
    return value


def write_loads(folder: Path, structure: ExternalStructure, call: int) -> dict[str, float]:
    """Return the terms of the force conversion and write the point's vertex loads."""
    modal = structure.modal
    if modal is None or modal.density_kg_m3 is None:
        raise FsiInputError("Supply the steady row's density in kg/m^3.")
    text = (folder / AERO_NODES_FILE).read_text(encoding="utf-8-sig")
    rows = _aero_table(text, AERO_NODES_FILE)
    if len(rows) > structure.node_count:
        raise FsiInputError(
            f"{AERO_NODES_FILE}: the solver exported {len(rows)} vertices for "
            f"{structure.node_count} OBJ vertices. The extra rows may be mirrored vertices, "
            "which this exchange cannot read. Mesh the full span and set SYMMETRY to NONE."
            if MIRROR_ROOT in structure.inputs_sha256
            else f"{AERO_NODES_FILE}: the solver exported {len(rows)} vertices for "
            f"{structure.node_count} OBJ vertices. Check that the solver opened the OBJ that "
            "the plan staged, without mirrored vertices."
        )
    if len(rows) != structure.node_count:
        raise FsiInputError(f"Expected {structure.node_count} vertices, read {len(rows)}.")
    if _header(text, "Force Units") != "Coefficients":
        raise FsiInputError(f"{AERO_NODES_FILE}: expected Force Units: Coefficients.")
    speed = _positive(text, "Reference velocity (m/s)")
    area = _positive(text, "Reference area (m^2)")
    iteration = int(_header(text, "Current aeroelastic iteration number"))
    scale = 0.5 * modal.density_kg_m3 * speed * speed * area
    if not math.isfinite(scale) or scale <= 0:
        raise FsiInputError("Invalid nodal force factor. Check density, reference area and speed.")
    with (folder / GRID).open(encoding="utf-8") as stream:
        grid = list(csv.reader(stream))[1:]
    if len(grid) != len(rows):
        raise FsiInputError("The staged vertex count changed. Prepare the wing again.")
    rule = "-" * 74
    lines = [
        "     Coordinate frame for analysis:              Reference",
        f"     Current solver iteration number:            {iteration}",
        f"     Current FSI Iteration                       {call}",
        rule,
        "Boundary, Node ID, X, Y, Z, Nx, Ny, Nz, Fx, Fy, Fz",
        rule,
    ]
    for index, (vertex, row) in enumerate(zip(grid, rows, strict=True), 1):
        xyz = list(map(float, vertex[1:]))
        # The solver prints 16 significant digits; compare what it can print.
        expected, printed = ([float(format(v, ".15e")) for v in point] for point in (xyz, row[:3]))
        if call == 1 and expected != printed:
            raise FsiInputError(
                f"{AERO_NODES_FILE}: vertex {index} differs from the OBJ. "
                "Check the vertex order and mesh units."
            )
        force = [float(value) * scale for value in row[6:]]
        if not all(map(math.isfinite, force)):
            raise FsiInputError(f"Non-finite force at vertex {index}.")
        lines.append(
            ", ".join(["1", str(index), *vertex[1:], *map(str, row[3:6]), *map(str, force)])
        )
    lines.extend([rule, "Force Units: Newtons"])
    write_text(folder / LOADS, "\n".join(lines) + "\n")
    return {
        "density_kg_m3": modal.density_kg_m3,
        "velocity_m_s": speed,
        "area_m2": area,
        "factor_N": scale,
    }
