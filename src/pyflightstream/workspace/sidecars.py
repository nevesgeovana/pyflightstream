"""The files beside a geometry: its boundary inventory, provenance and raw-mesh sidecar.

A geometry of ``inputs/geometries/`` carries a kind-qualified boundary inventory:
``<stem>.obj.boundaries.toml`` for raw-mesh declarations and
``<stem>.fsm.boundaries.toml`` for the saved simulation's inventory. Legacy
``<stem>.boundaries.toml`` files remain readable. An OBJ's declarations include
``[import]``, ``fs_build`` and named trailing-edge and base-region entries.
``<stem>.provenance.toml`` records where the geometry came from; the package
never writes that provenance file. This module
writes and checks the inventory (the boundary names read off an OBJ or a
saved simulation), with the mesh's face count taken at the same time
(FR-348, which the post carries and never counts: :func:`recorded_mesh_faces`),
and reads each table of the sidecar with its own reader over one parse.

It also holds the TOML reader of the input library's artifact files, which
the artifact resolvers and the HPC profile reader share.

Every public name is re-exported, unchanged, by :mod:`pyflightstream.workspace.inputs`,
its path (AD-11).

Size exemption: one schema of a boundary sidecar, with its reader, writer and refresh beside it.
"""

from __future__ import annotations

import json
import shutil
import sys
import tomllib
from collections.abc import Callable, Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any, Literal, NamedTuple

from pydantic import ValidationError

import pyflightstream._textio as _textio
from pyflightstream._digest import file_sha256
from pyflightstream._errors import InputArtifactError, InputValueError, PyflightstreamWarning, warn
from pyflightstream._fsm import MeshReadError, boundary_names, mesh_face_counts
from pyflightstream.cases import (
    EVERY_SURFACE,
    InputKey,
    MeshImport,
    TrailingEdgeMarking,
)
from pyflightstream.cases._ccs import CCS_FORMATS
from pyflightstream.cases._geometry_instruction import BUILD_RECORD_SUFFIX, INSTRUCTION_SUFFIX
from pyflightstream.cases.mesh import PortBoundary, TransitionTrip, declared_ports
from pyflightstream.cases.workflows._vocabulary import (
    CAD_FORMATS,
    RAW_MESH_FORMATS,
    SIMULATION_SUFFIX,
)
from pyflightstream.workspace._mesh_frame import (
    EXPECTED_MESH_FRAME,
    MeshFrameError,
    convert_obj_frame,
    mesh_frame_record,
    parse_mesh_frame,
)

__all__ = [
    "BASE_REGIONS_TABLE",
    "DETECT_EVERYWHERE",
    "GEOMETRIES_README",
    "GEOMETRY_SIDECAR_KEYS",
    "IMPORT_TABLE",
    "INVENTORY_SUFFIX",
    "MESH_FRAME_FOLDER",
    "MESH_FRAME_KEY",
    "MESH_FRAME_RECORD",
    "OBJ_SUFFIX",
    "PROVENANCE_SUFFIX",
    "RAW_MESH_CONDITION_KEYS",
    "RAW_MESH_CONDITION_TABLES",
    "SIDECAR_SUFFIXES",
    "TRAILING_EDGES_TABLE",
    "TRAILING_EDGE_DETECT_KEYS",
    "WAKE_TERMINATION_TABLE",
    "boundaries_for_matrix",
    "read_marking_record",
    "read_mesh_frame",
    "refuse_a_frame_that_cannot_be_converted",
    "stage_mesh_frame",
    "ensure_inventory",
    "inventory_sidecar",
    "obj_boundary_names",
    "read_inventory",
    "read_mesh_import",
    "read_thin_boundaries",
    "write_inventory",
]


def _utf8_text(path: Path, what: str) -> str:
    """Decode a TOML file as UTF-8, a leading byte-order mark accepted, naming it otherwise."""
    try:
        return path.read_bytes().decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise InputArtifactError(
            f"{what} {path} is not UTF-8 text ({error}). Save it as UTF-8."
        ) from error


def load_toml(path: Path, kind: str) -> dict[str, Any]:
    """Read one TOML artifact file, naming the file on a syntax or encoding error."""
    text = _utf8_text(path, f"the {kind} artifact")
    try:
        return tomllib.loads(text)
    except tomllib.TOMLDecodeError as error:
        raise InputArtifactError(
            f"the {kind} artifact {path} is not valid TOML: {error}. Artifacts are "
            "declarative TOML files, one artifact per file."
        ) from error


def is_sidecar(name: str) -> bool:
    """Whether a file name is a geometry's inventory or provenance record."""
    return name.endswith(SIDECAR_SUFFIXES)


# --- the boundary inventory sidecar (PFS-2029.06) ------------------------------------

#: Suffix appended to the geometry filename for newly written inventories.
INVENTORY_SUFFIX = ".boundaries.toml"
#: Suffix of the record that says where a geometry came from, appended to
#: its stem the same way. The package writes none: the tier-3 preparer and
#: a user do, and the library carries it beside the file it describes.
PROVENANCE_SUFFIX = ".provenance.toml"
#: The files that belong to a geometry and are never geometries themselves:
#: the resolver leaves them out of what a cell could name and the layout
#: migration moves them with their geometry (PFS-2032.05). the
#: geometry stage's instruction and build record are two of them (FR-470, FR-471).
SIDECAR_SUFFIXES = (INVENTORY_SUFFIX, PROVENANCE_SUFFIX, INSTRUCTION_SUFFIX, BUILD_RECORD_SUFFIX)
#: The page ``init`` leaves in the geometry library saying where a mesh goes
#: (PFS-2032.07). It lives HERE, beside the suffixes, rather than beside the
#: text it names, because the resolver and the writer are the two ends of one
#: spelling: the resolver must leave this file out of what a GEOMETRY cell
#: could name, and a second spelling of it is how that stops being true.
GEOMETRIES_README = "README.md"


def inventory_sidecar(geometry: str | Path, kind: Literal["obj", "fsm"] | None = None) -> Path:
    """Return the sidecar path beside ``geometry``, whether or not it exists.

    Parameters
    ----------
    geometry : str or Path
        The geometry file.
    kind : {"obj", "fsm"} or None
        Include the geometry kind for new inventories. With None, find an
        existing kind-qualified inventory, otherwise return the legacy name.
        The matrix's cross-kind fallback belongs to its own resolver.

    Returns
    -------
    Path
        The ``<stem>.boundaries.toml`` path beside it.
    """
    path = Path(geometry)
    if kind is not None:
        return path.with_name(f"{path.stem}.{kind}{INVENTORY_SUFFIX}")
    if path.suffix.lower() in (".obj", ".fsm"):
        qualified = path.with_name(path.name + INVENTORY_SUFFIX)
        if qualified.exists():
            return qualified
    return path.with_name(path.stem + INVENTORY_SUFFIX)


def boundaries_for_marking(geometry: str | Path) -> Path:
    """Locate OBJ declarations, preferring the kind-qualified name over the legacy name."""
    path = Path(geometry)
    qualified = inventory_sidecar(path, "obj")
    return qualified if qualified.exists() else inventory_sidecar(path)


def boundaries_for_matrix(geometry: str | Path) -> Path:
    """Locate a saved simulation's inventory in the matrix's declared reading order.

    Parameters
    ----------
    geometry : str or Path
        Saved simulation whose adjacent sidecars are searched.

    Returns
    -------
    Path
        First existing sidecar, or the qualified FSM path when none exists.
    """
    path = Path(geometry)
    candidates = (
        inventory_sidecar(path, "fsm"),
        path.with_name(path.stem + INVENTORY_SUFFIX),
        inventory_sidecar(path, "obj"),
    )
    return next((candidate for candidate in candidates if candidate.exists()), candidates[0])


def read_marking_record(geometry: str | Path) -> dict[str, Any] | None:
    """Read a marking record and refuse changed or missing recorded inputs.

    Parameters
    ----------
    geometry : str or Path
        Geometry beside the marking record.

    Returns
    -------
    dict or None
        Validated record, or None when no record exists.

    Raises
    ------
    InputArtifactError
        The record is unreadable or its input digests no longer match.
    """
    path = Path(geometry)
    record = path.with_suffix(".mark.json")
    if not record.exists():
        return None
    remedy = f"pyfs-mesh mark-boundaries {path.with_suffix('.obj')} --apply --overwrite"
    try:
        data = json.loads(record.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or not isinstance(data.get("inputs"), dict):
            raise InputArtifactError("expected a record with an inputs digest mapping")
        for name, digest in data["inputs"].items():
            source = Path(name)
            if not source.is_absolute():
                source = record.parent / source
            if not source.is_file() or file_sha256(source) != digest:
                raise InputArtifactError(
                    f"{path}: recorded input {source} changed or is missing; run {remedy}."
                )
    except (OSError, ValueError, TypeError) as error:
        raise InputArtifactError(
            f"{record}: cannot read marking record: {error}; run {remedy}."
        ) from error
    return data


def ports_for_row(geometry: Path, boundaries_file: str | None) -> tuple[PortBoundary, ...]:
    """Recover the marked sequence of a saved model or read the raw mesh declarations."""
    sidecar = Path(boundaries_file) if boundaries_file else boundaries_for_matrix(geometry)
    if geometry.suffix.lower() != SIMULATION_SUFFIX:
        return read_boundary_declarations(sidecar).ports if sidecar.is_file() else ()
    record = read_marking_record(geometry)
    marked = record.get("ports") if record else None
    remedy = f"Run pyfs-mesh mark-boundaries {geometry.with_suffix('.obj')} --apply --overwrite."
    data = _sidecar_data(sidecar) if sidecar.is_file() else {}
    if "ports" in data:
        raise InputArtifactError(
            f"{sidecar}: declare [ports] in the OBJ boundaries file. The saved simulation "
            f"needs a marking record to establish its port indices. {remedy}"
        )
    if marked is None and not data.get("marked_port_count"):
        return ()
    if (
        not record
        or not isinstance(marked, list)
        or not marked
        or data.get("marked_port_count", len(marked)) != len(marked)
        or (record.get("fsm_sha256") != file_sha256(geometry))
    ):
        raise InputArtifactError(f"{geometry}: cannot verify saved simulation ports. {remedy}")
    try:
        ports = tuple(PortBoundary.model_validate(item) for item in marked)
    except ValueError as error:
        raise InputArtifactError(f"{geometry}: invalid port record. {remedy}") from error
    if any(not p.port or not p.kind or not p.boundary or not p.velocity_variable for p in ports):
        raise InputArtifactError(f"{geometry}: incomplete port record. {remedy}")
    if len({p.boundary for p in ports}) != len(ports):
        raise InputArtifactError(f"{geometry}: duplicate surface in port record. {remedy}")
    return ports


def write_inventory(geometry: str | Path, *, overwrite: bool = False) -> Path:
    r"""Write a kind-qualified boundary inventory beside a saved simulation or OBJ.

    The surface order is read from the geometry (PFS-2029.06.02). A sidecar supplies declarations
    by name; it does not override the order that the solver assigns to the imported surfaces.

    AN OBJ IS READ FROM ITS GROUPS (G30). It carries no mesh block, and
    its sidecar is written through :func:`ensure_inventory`, the function
    the matrix binding reaches it through as well, so ``pyfs-matrix
    inventory`` and a plan write the same file. An OBJ's existing sidecar
    is refused with ``overwrite`` too: beside a raw mesh it also carries
    the ``[import]`` table and the trailing edges, which a rewrite of the
    list would lose. An STL, which names no group, is refused as before.

    Parameters
    ----------
    geometry : str or Path
        A saved simulation file carrying a mesh block, or an OBJ.
    overwrite : bool
        Rewrite a saved simulation's sidecar that already exists. Without
        it an existing sidecar is refused, because the file may have been
        edited by the user after it was written.

    Returns
    -------
    Path
        The sidecar written.

    Raises
    ------
    InputArtifactError
        A geometry that cannot be read, that carries no mesh block, or
        whose block does not hold its shape, each naming the file; a
        sidecar that already exists, naming it and ``--overwrite``; an
        OBJ's sidecar that already exists, with ``overwrite`` or without;
        an OBJ whose groups cannot be read (:func:`obj_boundary_names`).

    Examples
    --------
    >>> from pathlib import Path
    >>> from tempfile import TemporaryDirectory
    >>> from pyflightstream.workspace.sidecars import write_inventory
    >>> with TemporaryDirectory() as folder:
    ...     mesh = Path(folder) / "wing.obj"
    ...     _ = mesh.write_text("v 0 0 0\nv 1 0 0\nv 0 1 0\ng Wing\nf 1 2 3\n")
    ...     print(write_inventory(mesh).name)
    wing.obj.boundaries.toml
    """
    path = Path(geometry)
    kind: Literal["obj", "fsm"] = "obj" if path.suffix.lower() == OBJ_SUFFIX else "fsm"
    sidecar = inventory_sidecar(path, kind)
    if not path.is_file():
        raise InputArtifactError(
            f"{path} is not a file, so no boundary inventory can be read from it."
        )
    if path.suffix.lower() == OBJ_SUFFIX:
        if sidecar.exists():
            raise InputArtifactError(
                f"{sidecar} already exists, and the sidecar of an OBJ is never rewritten, "
                "overwrite (CLI: --overwrite) or not: beside a raw mesh it also carries the "
                "[import] table and the trailing edges, which a rewrite of the list would "
                f"lose. A plan compares its boundaries with the groups of {path.name} and "
                "warns naming both lists when they differ; correct the list by hand, or "
                "move the file aside, run this again and copy its tables beneath the new "
                "list (docs/mesh-inputs.md)."
            )
        return ensure_inventory(path, kind="obj")
    if sidecar.exists() and not overwrite:
        raise InputArtifactError(
            f"{sidecar} already exists; pass overwrite (CLI: --overwrite) to rewrite it "
            "from the mesh block, after checking that the file is the one the sidecar "
            "should describe."
        )
    # Taken before the names are read, so a file replaced while they are read is never
    # paired with the digest of its replacement (FR-704).
    sealed = _sealed_digest(path)
    try:
        names = boundary_names(path)
    except MeshReadError as error:
        raise InputArtifactError(f"{path.name}: {error}") from error
    if not names:
        raise InputArtifactError(
            f"{path} carries no mesh block, so it states no boundary order to write. "
            "A saved simulation (.fsm) carries one; a raw mesh (.obj, .stl) does not, so "
            f"write its surface names by hand in {sidecar.name}, in the file's order, "
            "beside the [import] table that states its units (docs/mesh-inputs.md)."
        )
    body = [
        f"# Boundary inventory of {path.name}, read from its mesh block by `pyfs-mesh inventory`.",
        "# The solver's own order: the name at position i is boundary i (1-based).",
        # Quoted as TOML strings, as the OBJ twin quotes them (PFS-2095.034): a name with a
        # backslash or a double quote wrote invalid TOML or another name.
        f"file = {_toml_string(path.name)}",
        "boundaries = [",
        *[f"    {_toml_string(name)}," for name in names],
        "]",
        *face_count_lines(path, len(names), obj=False, sealed=sealed),
    ]
    _textio.write_text(sidecar, "\n".join(body) + "\n")
    return sidecar


# --- an OBJ's surface names, read from its groups (G30, RPT-078) ---------------------

#: The raw-mesh suffix whose surface names are read from the file itself. An
#: OBJ names its groups, and the solver makes one boundary of each group that
#: holds a face, named by the group, in the order of the file (RPT-078). An
#: STL names no group, so its names stay written by hand.
OBJ_SUFFIX = ".obj"

#: The two statements that open a group of an OBJ. RPT-078 measured both,
#: each alone in its file; a file mixing them is refused.
_OBJ_GROUP_STATEMENTS = ("o", "g")


def obj_boundary_names(path: str | Path) -> tuple[str, ...]:
    """Return measured OBJ boundary names in native order, preserving duplicates.

    RPT-078 established face-bearing groups. GOAL-033 controls on 26.124,
    build 8172026 additionally measured an o-to-g transition, repeated g
    groups, a face prefix before the first g, and multiple names in a g
    statement. The latter uses only its first name, with a warning.

    Repeated g groups remain separate boundaries; ambiguous labels must be
    selected by position downstream. Reverse g-to-o transitions, repeated
    o names, unnamed groups and multiword o names remain unmeasured here.

    Parameters
    ----------
    path : str or Path
        The OBJ mesh file, read as UTF-8 text.

    Returns
    -------
    tuple of str
        The group names in the order the file opens them, repeated names kept.

    Raises
    ------
    InputArtifactError
        If the file cannot be read as text, holds no face under a measured
        group, or uses a variant that has not been measured (a group with no
        name or several words after ``o``, a face before the first ``o``, an
        ``o`` after ``g``, or a name reopened where an ``o`` is involved). A
        face before the first ``g`` is measured and read as ``Boundary-1``. The
        message points to writing the names by hand in the sidecar.
    """
    mesh = Path(path)
    by_hand = (
        "The surface names of such a file are not read from it: write them by hand in "
        f"{inventory_sidecar(mesh).name} beside it, as boundaries = [...] in the order the "
        "solver numbers the surfaces (docs/mesh-inputs.md)."
    )
    names: list[str] = []
    opened: dict[str, tuple[str, int]] = {}
    previous: tuple[str, int] | None = None
    current: str | None = None
    holds_face = False
    prefix_face_line: int | None = None
    try:
        with mesh.open(encoding="utf-8") as lines:
            for number, line in enumerate(lines, start=1):
                if line.startswith("v"):
                    continue
                words = line.split("#", 1)[0].split()
                if not words:
                    continue
                if words[0] == "f":
                    if current is None and prefix_face_line is None:
                        prefix_face_line = number
                    holds_face = True
                    continue
                if words[0] not in _OBJ_GROUP_STATEMENTS:
                    continue
                statement = words[0]
                if len(words) < 2 or (statement == "o" and len(words) != 2):
                    stated = "no group" if len(words) == 1 else "a group of several words"
                    raise InputArtifactError(
                        f"{mesh}: line {number}, {line.strip()!r}, names {stated}, and how "
                        f"the solver names such a group is not measured. {by_hand}"
                    )
                if prefix_face_line is not None and previous is None and statement != "g":
                    raise InputArtifactError(
                        f"{mesh}: line {prefix_face_line} writes a face before the first "
                        f"{statement!r} group; that variant is not measured. {by_hand}"
                    )
                if previous is not None and previous[0] == "g" and statement == "o":
                    raise InputArtifactError(
                        f"{mesh}: line {number} opens a group with `o` after `g` at "
                        f"line {previous[1]}; this transition is not measured. {by_hand}"
                    )
                name = words[1]
                if name in opened and (statement != "g" or opened[name][0] != "g"):
                    raise InputArtifactError(
                        f"{mesh}: line {number} opens the group {name!r} again, first opened "
                        f"at line {opened[name][1]}: a group in two places involving an "
                        f"`o` statement is not measured. {by_hand}"
                    )
                if len(words) > 2:
                    warn(
                        f"{mesh}: line {number} names multiple OBJ groups; the measured "
                        f"native importer uses only the first, {name!r}.",
                        PyflightstreamWarning,
                        stacklevel=2,
                    )
                opened.setdefault(name, (statement, number))
                if holds_face:
                    names.append(current if current is not None else "Boundary-1")
                current, holds_face = name, False
                previous = (statement, number)
    except (OSError, UnicodeDecodeError) as error:
        raise InputArtifactError(
            f"{mesh} cannot be read as the text of an OBJ: {error}. {by_hand}"
        ) from error
    if current is not None and holds_face:
        names.append(current)
    if not names:
        raise InputArtifactError(
            f"{mesh} holds no face under any measured `o` or `g` group, so no "
            f"boundary inventory is established; check the mesh. {by_hand}"
        )
    return tuple(names)


def ensure_inventory(geometry: str | Path, *, kind: Literal["obj", "fsm"] | None = None) -> Path:
    """Return the boundary sidecar beside a geometry, writing an OBJ's from its groups (G30).

    THE ONE PLACE A SIDECAR IS ASKED FOR. The matrix binding, which
    ``pyfs-matrix plan`` and ``pyfs-matrix run`` both pass through, and
    ``pyfs-mesh inventory`` (:func:`write_inventory`) reach the sidecar
    through this function, so an OBJ is treated alike wherever a user
    meets it:

    * an OBJ with no sidecar gets one, its ``boundaries`` read by
      :func:`obj_boundary_names` under a comment header naming the file's
      sha256 and RPT-078, and a line on stderr says so. It carries the
      list and nothing else: the ``[import]`` units and the trailing
      edges, which only the user can state, go beneath it.
    * an OBJ with a sidecar keeps it, never rewritten, because the file
      may carry tables and names the user wrote. When its ``boundaries``
      differ from the groups, in names or in order, the run cites the
      sidecar's, as before, and a warning names both lists; when the
      groups cannot be read, the sidecar written by hand is that file's
      route and nothing is said.
    * any other geometry is left as it was: a saved simulation's sidecar
      is written by ``pyfs-mesh inventory`` from its mesh block, and an
      STL's by hand.

    Parameters
    ----------
    geometry : str or Path
        The geometry the sidecar sits beside.
    kind : {"obj", "fsm"} or None
        Filename kind for inventory writers; None preserves legacy run callers.

    Returns
    -------
    Path
        The sidecar beside ``geometry``, which exists for every OBJ this
        returns for; for another geometry it exists only if written.

    Raises
    ------
    InputArtifactError
        An OBJ with no sidecar whose groups cannot be read
        (:func:`obj_boundary_names`), naming the line and the sidecar to
        write by hand; an OBJ whose sidecar states no ``boundaries`` list,
        naming the list its groups make.

    Warns
    -----
    PyflightstreamWarning
        An OBJ whose sidecar's ``boundaries`` differ from its groups,
        naming both lists.
    """
    path = Path(geometry)
    sidecar = inventory_sidecar(path, kind)
    if path.suffix.lower() != OBJ_SUFFIX or not path.is_file():
        return sidecar
    if sidecar.exists():
        _compare_with_the_groups(path, sidecar)
        return sidecar
    sealed = _sealed_digest(path)
    names = obj_boundary_names(path)
    if sealed is not None and _sealed_digest(path) != sealed:
        raise InputArtifactError(
            f"{path} changed while its groups were read, so no sidecar is written for it. "
            "Run this again once the file is no longer being replaced."
        )
    body = [
        f"# Written by pyflightstream from the groups of {path.name}, which had no sidecar;",
        f"# the OBJ's sha256 was {sealed or file_sha256(path)}.",
        "# One boundary per `o` or `g` group holding a face, named by the group, in the",
        "# order of the file: how the solver numbers an OBJ's surfaces on import",
        "# (RPT-078). The package rewrites this file only for inventory --refresh, and then",
        "# only its counted keys. Add fs_build at the top level and [import] units.",
        "# Add named [trailing_edges.<label>] entries, each",
        "# with type and file or detect; optionally add [base_regions.<family>] entries.",
        "# For no trailing edges, declare [trailing_edges] none = true.",
        "# See docs/mesh-inputs.md for the declaration syntax.",
        "boundaries = [",
        *[f"    {_toml_string(name)}," for name in names],
        "]",
        *face_count_lines(path, len(names), obj=True, sealed=sealed),
    ]
    _textio.write_text(sidecar, "\n".join(body) + "\n")
    print(
        f"wrote {sidecar}: the boundaries of {path.name}, read from its groups in the "
        f"order of the file (RPT-078): {', '.join(names)}. Add top-level fs_build and "
        "[import] units, then named [trailing_edges.<label>] entries with type and "
        "file or detect, and optional [base_regions.<family>] entries. For no trailing "
        "edges, declare [trailing_edges] none = true.",
        file=sys.stderr,
        flush=True,
    )
    return sidecar


def _compare_with_the_groups(mesh: Path, sidecar: Path) -> None:
    """Warn when an OBJ's own sidecar lists other boundaries than its groups make (G30)."""
    stated = _sidecar_data(sidecar).get("boundaries")
    try:
        groups = obj_boundary_names(mesh)
    except InputArtifactError:
        # The file is one whose names are not read from it, so the list
        # written by hand is its route, and there is nothing to compare.
        return
    listed = ", ".join(groups)
    if not isinstance(stated, list) or not stated or not all(isinstance(n, str) for n in stated):
        written = ", ".join(_toml_string(name) for name in groups)
        raise InputArtifactError(
            f"{sidecar} does not state `boundaries` as a non-empty list of strings. The "
            f"groups of {mesh.name} that hold a face, in the order the solver numbers "
            f"them on import (RPT-078), are {listed}: write boundaries = [{written}] at "
            "the top of the file. It is never rewritten by the package, because it may "
            "carry tables you wrote (docs/mesh-inputs.md)."
        )
    if tuple(stated) != groups:
        warn(
            f"{sidecar.name} lists the boundaries of {mesh.name} as {', '.join(stated)}, and "
            "its groups that hold a face, in the order the solver numbers them on import "
            f"(RPT-078), are {listed}. The run cites the sidecar's list as written, so a "
            "surface it names at a position where the file holds another is cited at the "
            "wrong one. Correct the list, or move the sidecar aside, plan again to have it "
            "written from the groups, and copy its tables beneath the new list.",
            PyflightstreamWarning,
            stacklevel=3,
        )


def _toml_string(name: str) -> str:
    """Quote one name as a TOML basic string; JSON's escapes are TOML's."""
    return json.dumps(name, ensure_ascii=False)


# Face counts taken with the mesh inventory (FR-348).
# Count while reading the mesh and write beside boundaries:
#     mesh_faces = 1056
#     boundary_faces = [1032, 24]
#     mesh_sha256 = "<sha256 of the counted file>"
# boundary_faces follows boundary order and is written only when available.
# Post-processing carries recorded_mesh_faces into the superfile and
# unsteady polar; it does not recount. A missing field gives NA. A digest
# mismatch warns with both digests but still carries the count. An
# unavailable count is omitted and never prevents writing the inventory.

#: The key of the inventory that states the geometry's face count.
MESH_FACES_KEY = "mesh_faces"
#: The key that states the count of each boundary, in the order of ``boundaries``.
BOUNDARY_FACES_KEY = "boundary_faces"
#: The key that states the sha256 of the file the faces were counted in.
MESH_SHA256_KEY = "mesh_sha256"


def obj_face_counts(path: str | Path) -> tuple[int, ...]:
    """Return the faces of each face-bearing group of an OBJ, in the order of the file.

    The groups are cut where :func:`obj_boundary_names` cuts them: every
    ``o`` or ``g`` statement closes the group before it, which counts when
    it holds a face, and faces before the first group make a group of their
    own. It is called only on a file whose names that reader has read, so
    the counts stand beside those names one for one.

    Parameters
    ----------
    path : str or Path
        The OBJ mesh file, read as UTF-8 text.

    Returns
    -------
    tuple of int
        The face count of each group that holds a face.

    Raises
    ------
    OSError, UnicodeDecodeError
        If the file cannot be read as text.
    """
    counts: list[int] = []
    held = 0
    with Path(path).open(encoding="utf-8") as lines:
        for line in lines:
            if line.startswith("v"):
                continue
            words = line.split("#", 1)[0].split()
            if not words:
                continue
            if words[0] == "f":
                held += 1
            elif words[0] in _OBJ_GROUP_STATEMENTS and held:
                counts.append(held)
                held = 0
    if held:
        counts.append(held)
    return tuple(counts)


def _sealed_digest(path: Path) -> str | None:
    """Return the file's sha256 taken before its names are read, or None if unreadable."""
    try:
        return file_sha256(path)
    except OSError:
        return None


def face_count_lines(
    geometry: Path,
    boundaries: int,
    *,
    obj: bool,
    digest: Callable[[Path], str] = file_sha256,
    sealed: str | None = None,
) -> list[str]:
    """Return the inventory lines stating a geometry's face count, or none (FR-348).

    The file is hashed before and after it is counted, and the lines are
    written only when the two digests agree, so the count and the digest
    are of the same bytes. ``boundary_faces`` is written only where a
    count is read for each of the ``boundaries`` the inventory lists.

    Parameters
    ----------
    geometry : Path
        The saved simulation or OBJ the inventory is taken from.
    boundaries : int
        The number of boundaries the inventory lists.
    obj : bool
        Whether the geometry is an OBJ, counted by its groups.
    digest : callable, optional
        The sha256 of a file, read before and after the count (the file's own
        :func:`~pyflightstream._digest.file_sha256` unless another is given).
    sealed : str, optional
        The sha256 taken before the inventory's boundary names were read. The
        lines are written only when it equals the digests taken around the count,
        so the names, the count and the digest are of the same bytes.

    Returns
    -------
    list of str
        The TOML lines, or an empty list where the faces cannot be counted.
    """
    try:
        before = digest(geometry)
        counted = _obj_counted(geometry) if obj else mesh_face_counts(geometry)
        after = digest(geometry)
    except (MeshReadError, OSError, UnicodeDecodeError):
        return []
    if counted is None or before != after or (sealed is not None and sealed != before):
        return []
    total, per_boundary = counted
    lines = [
        "# The faces of the mesh, counted when this inventory was taken, and the sha256 of",
        "# the file they were counted in; the post carries mesh_faces as MESH_FACES for a",
        "# run whose recorded sha256 of this geometry is that one (FR-348).",
        f"{MESH_FACES_KEY} = {total}",
    ]
    if per_boundary is not None and len(per_boundary) == boundaries:
        lines.append(f"{BOUNDARY_FACES_KEY} = [{', '.join(str(n) for n in per_boundary)}]")
    lines.append(f'{MESH_SHA256_KEY} = "{before}"')
    return lines


def _obj_counted(path: Path) -> tuple[int, tuple[int, ...]]:
    """Return an OBJ's face count and its count per group."""
    counts = obj_face_counts(path)
    return sum(counts), counts


def refresh_obj_inventory(geometry: str | Path) -> Path:
    """Rewrite ``mesh_faces``, ``boundary_faces`` and ``mesh_sha256`` of an OBJ's sidecar.

    A generated OBJ that is built again keeps its sidecar, whose three counted fields then
    describe the earlier file. This rewrites only those three keys, from the OBJ as it is
    now, and keeps every other line, the ``[import]`` table and the declared trailing edges
    included (PFS-2186.13). The sidecar's boundary list must still equal the OBJ's groups;
    a list that changed is the user's to correct, so it is refused.

    Parameters
    ----------
    geometry : str or Path
        The OBJ whose existing ``.obj.boundaries.toml`` is refreshed.

    Returns
    -------
    Path
        The sidecar rewritten.

    Raises
    ------
    InputArtifactError
        The geometry is not an existing OBJ, it has no sidecar, its groups differ from the
        sidecar's boundary list, or its faces cannot be counted.
    """
    path = Path(geometry)
    # The sidecar the marking reads, whose errors name this refresh: the legacy name included.
    sidecar = boundaries_for_marking(path)
    if path.suffix.lower() != OBJ_SUFFIX or not path.is_file():
        raise InputArtifactError(f"{path} is not an existing .obj, so no sidecar can be refreshed.")
    if not sidecar.is_file():
        raise InputArtifactError(
            f"{inventory_sidecar(path, 'obj')} does not exist, and refresh (CLI: --refresh) "
            "rewrites an existing sidecar only; write it with "
            f"`pyfs-mesh inventory {path}`."
        )
    if read_inventory(sidecar) != obj_boundary_names(path):
        raise InputArtifactError(
            f"{sidecar}: its boundaries differ from the groups of {path.name}, and "
            "refresh (CLI: --refresh) rewrites only mesh_faces, boundary_faces "
            "and mesh_sha256; correct the boundary list by hand first (docs/mesh-inputs.md)."
        )
    fresh = {
        line.split(" = ", 1)[0]: line
        for line in face_count_lines(path, len(read_inventory(sidecar)), obj=True)
        if not line.startswith("#")
    }
    if MESH_SHA256_KEY not in fresh:
        raise InputArtifactError(f"{path}: its faces could not be counted, so nothing was changed")
    text = sidecar.read_bytes().decode("utf-8")
    newline = "\r\n" if "\r\n" in text else "\n"
    kept = _with_counted_keys(text.splitlines(), fresh)
    rewritten = newline.join(kept) + newline
    counted = {MESH_FACES_KEY, BOUNDARY_FACES_KEY, MESH_SHA256_KEY}
    try:
        declared = tomllib.loads(text.removeprefix("\ufeff"))
        same = _without_keys(tomllib.loads(rewritten.removeprefix("\ufeff")), counted) == (
            _without_keys(declared, counted)
        )
    except tomllib.TOMLDecodeError as error:
        raise InputArtifactError(
            f"{sidecar}: refreshing it would not leave a readable sidecar ({error}); "
            "nothing was changed"
        ) from error
    if not same:
        raise InputArtifactError(
            f"{sidecar}: refreshing it would change more than the three counted keys; "
            "nothing was changed"
        )
    _textio.write_text(sidecar, rewritten)
    return sidecar


def _without_keys(table: dict[str, Any], keys: set[str]) -> dict[str, Any]:
    """Return the top-level keys of a parsed sidecar other than ``keys``."""
    return {key: value for key, value in table.items() if key not in keys}


def _with_counted_keys(lines: list[str], fresh: dict[str, str]) -> list[str]:
    """Replace the counted keys among a sidecar's top-level lines, keeping every other line."""
    kept: list[str] = []
    header = None
    depth = 0  # the brackets a replaced array left open: its value runs on over the next lines
    for line in lines:
        code = line.split("#", 1)[0]
        if depth:
            depth += code.count("[") - code.count("]")
            continue
        key = line.split("=", 1)[0].strip()
        # A quoted key is the same key: geometry repitch of 0.55.1 quoted every top-level key.
        if len(key) > 1 and key[0] == key[-1] and key[0] in "\"'":
            key = key[1:-1]
        if header is None and line.startswith("["):
            header = len(kept)
        if header is None and key in (MESH_FACES_KEY, BOUNDARY_FACES_KEY, MESH_SHA256_KEY):
            if key in fresh:
                kept.append(fresh.pop(key))
            depth = code.count("[") - code.count("]")
            continue
        kept.append(line)
    if fresh:
        at = len(kept) if header is None else header
        while at > 0 and header is not None and not kept[at - 1].strip():
            at -= 1
        kept[at:at] = list(fresh.values())
    return kept


def stated_mesh_faces(sidecar: Path) -> tuple[int, str] | None:
    """Return the face count an inventory states and the sha256 it was counted in, or None.

    None for an inventory that does not exist or does not read as TOML,
    and for one that does not state both keys, the count as a whole
    number of at least zero and the digest as a string. Nothing is
    refused here: the run reads the inventory and refuses what it must,
    and a count the post cannot take is written ``NA``.

    Parameters
    ----------
    sidecar : Path
        A geometry's ``<stem>.boundaries.toml``.

    Returns
    -------
    tuple of (int, str) or None
        The face count and the sha256, or None.
    """
    try:
        # utf-8-sig, as every other reader of the sidecar decodes it (a BOM is accepted).
        data = tomllib.loads(sidecar.read_bytes().decode("utf-8-sig"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError):
        return None
    count, digest = data.get(MESH_FACES_KEY), data.get(MESH_SHA256_KEY)
    if isinstance(count, bool) or not isinstance(count, int) or count < 0:
        return None
    if not isinstance(digest, str):
        return None
    return count, digest


class RecordedMeshFaces(NamedTuple):
    """The face count an inventory states for a file a run staged (FR-348)."""

    #: The face count, ``mesh_faces``.
    mesh_faces: int
    #: The staged file's name, as the run record holds it.
    name: str
    #: The inventory the count was read from.
    sidecar: Path
    #: The sha256 of the file the faces were counted in, ``mesh_sha256``.
    counted_sha256: str
    #: The sha256 the run recorded for the file.
    recorded_sha256: str

    @property
    def same_bytes(self) -> bool:
        """Whether the faces were counted in the bytes the run staged."""
        return self.counted_sha256 == self.recorded_sha256


def recorded_mesh_faces(
    inputs_sha256: Mapping[str, str], sidecars_of: Callable[[str], Iterable[Path]]
) -> RecordedMeshFaces | None:
    """Return the face count of the geometry a run opened, as its inventory states it, or None.

    Each file the run staged, by the name and the sha256 its record holds,
    is looked up through ``sidecars_of``, which names the inventories that
    may describe it (the geometry library's, then the simulation's staged
    copy). The count is taken whenever an inventory states it (FR-706):
    an inventory counted from the very bytes the run recorded is preferred,
    and otherwise the first that states a count gives it, and the caller
    warns that the two sha256 differ. A file staged under a path rather than
    a bare name is never a geometry and is passed over.

    Parameters
    ----------
    inputs_sha256 : mapping of str to str
        The record's sha256 of each staged input, by file name.
    sidecars_of : callable
        Returns the inventory paths that may describe one staged file name.

    Returns
    -------
    RecordedMeshFaces or None
        The count with where it was read and both sha256, or None where no
        inventory states it for any staged file.
    """
    first: RecordedMeshFaces | None = None
    for name, digest in inputs_sha256.items():
        if not name or Path(name).name != name:
            continue
        for sidecar in sidecars_of(name):
            stated = stated_mesh_faces(sidecar)
            if stated is None:
                continue
            found = RecordedMeshFaces(stated[0], name, sidecar, stated[1], digest)
            if found.same_bytes:
                return found
            first = first or found
    return first


#: The table of a geometry's sidecar that states how a raw mesh is imported
#: (G01): ``[import]``, holding ``units``.
IMPORT_TABLE = "import"


def _sidecar_data(sidecar: Path) -> dict[str, Any]:
    """Parse one geometry sidecar, refusing a file that does not read as TOML, by name.

    ONE PARSE, ONE READER PER TABLE. The sidecar holds the boundary order
    (``boundaries``) and, beside a raw mesh, the ``[import]`` table; each
    is read by its own function over this parse, and no reader refuses a
    table it does not read. A table added to the file later is therefore
    one more reader beside these, and the readers already here are left as
    they are.
    """
    try:
        text = _utf8_text(sidecar, "the geometry sidecar")
        return tomllib.loads(text)
    except (OSError, tomllib.TOMLDecodeError) as error:
        raise InputArtifactError(
            f"{sidecar} cannot be read as a geometry sidecar: {error}"
        ) from error


def read_thin_boundaries(sidecar: str | Path) -> tuple[str, ...] | None:
    """Return the boundaries a boundaries file marks thin (PFS-2256), refusing a bad value.

    The reader is :func:`pyflightstream.cases.mesh.thin_boundaries_of`, which the
    build calls on the case's boundaries file; here its refusal is the workspace's.

    Parameters
    ----------
    sidecar : str or Path
        The ``<stem>.boundaries.toml`` file; a missing file states nothing.

    Returns
    -------
    tuple of str or None
        The names as written; ``()`` for an empty list, which clears a saved
        selection; None where the key is absent.

    Raises
    ------
    InputArtifactError
        A file that does not read as TOML, or a value that is not a list of
        nonempty names.
    """
    from pyflightstream.cases.mesh import thin_boundaries_of

    try:
        return thin_boundaries_of(sidecar)
    except InputValueError as error:
        raise InputArtifactError(str(error)) from error


def read_inventory(sidecar: str | Path) -> tuple[str, ...]:
    """Return the ordered boundary names a sidecar states.

    Parameters
    ----------
    sidecar : str or Path
        The ``<stem>.boundaries.toml`` file.

    Returns
    -------
    tuple of str
        The boundary names in the order the sidecar lists them.

    Raises
    ------
    InputArtifactError
        A sidecar without a ``boundaries`` list of strings, naming it.
    """
    path = Path(sidecar)
    names = _sidecar_data(path).get("boundaries")
    if not isinstance(names, list) or not names or not all(isinstance(n, str) for n in names):
        raise InputArtifactError(
            f"{path} does not state `boundaries` as a non-empty list of strings; "
            "for a saved simulation, rewrite it from the file with `pyfs-matrix "
            "inventory <geometry>`, overwrite (CLI: --overwrite); for a raw mesh (.obj, "
            ".stl), write its surface names in the order the solver numbers them "
            "(docs/mesh-inputs.md)."
        )
    return tuple(names)


def read_mesh_import(sidecar: str | Path) -> MeshImport | None:
    """Return the ``[import]`` table a geometry's sidecar states, or None (G01, G03).

    The table states the length unit a raw mesh is written in, and the
    mesh operations applied right after the import, in the order written::

        boundaries = ["naca"]

        [import]
        units = "MILLIMETER"

        [[import.operations]]
        op = "rename"
        surface = "naca"
        to = "Wing"

    Read at binding, beside :func:`read_inventory`, so a table that does
    not hold its shape is refused with the row before any seat is spent,
    an operation named by its position. Whether the unit is one ``IMPORT``
    takes, whether the geometry is a raw mesh at all, and whether each
    cited surface exists at its step, is the builder's to judge, per build.

    Parameters
    ----------
    sidecar : str or Path
        The ``<stem>.boundaries.toml`` beside the geometry.

    Returns
    -------
    MeshImport or None
        None when the file holds no ``[import]`` table.

    Raises
    ------
    InputArtifactError
        A file that does not read as TOML, an ``import`` key that is not a
        table, a table that states no ``units`` or a key it does not read,
        or an operation that does not hold its shape (its own keys, finite
        numbers, scale factors above zero, a named surface for a rename or
        a mirror), each naming the sidecar and the operation's position.
    """
    path = Path(sidecar)
    table = _sidecar_data(path).get(IMPORT_TABLE)
    if table is None:
        return None
    if not isinstance(table, dict):
        raise InputArtifactError(
            f"{path} states `{IMPORT_TABLE}` as a {type(table).__name__}; write it as the "
            f'table [{IMPORT_TABLE}], with units = "MILLIMETER" (the unit the mesh file is '
            "written in) beneath it."
        )
    try:
        return MeshImport.model_validate(table)
    except ValidationError as error:
        missing = any(
            item["type"] == "missing" and tuple(item["loc"]) == ("units",)
            for item in error.errors()
        )
        if missing:
            raise InputArtifactError(
                f"{path}: the [{IMPORT_TABLE}] table does not state `units`, the length "
                "unit the mesh file is written in; write it beneath the table, as "
                'units = "MILLIMETER". A unit is never assumed (docs/mesh-inputs.md).'
            ) from error
        problems = "; ".join(
            f"{_where_in_the_import_table(item['loc'])}: "
            f"{str(item['msg']).removeprefix('Value error, ')}"
            for item in error.errors()
        )
        raise InputArtifactError(
            f"{path}: the [{IMPORT_TABLE}] table is refused: {problems}. It holds `units`, "
            "the length unit the mesh file is written in, and the mesh operations of the "
            f"import as [[{IMPORT_TABLE}.operations]], numbered in the order written "
            "(docs/mesh-inputs.md)."
        ) from error


#: The optional top-level key naming the frame a mesh is built in (PFS-2233).
MESH_FRAME_KEY = "mesh_frame"


def read_mesh_frame(sidecar: str | Path) -> tuple[str, str, str] | None:
    """Return the ``mesh_frame`` a geometry's sidecar declares, or None where it states none.

    The key is a list of three words, what the mesh's +x, +y and +z point to,
    as ``mesh_frame = ["forward", "left", "up"]``. pyflightstream expects
    ``["aft", "right", "up"]``, and an absent key means exactly that, with no note.

    Parameters
    ----------
    sidecar : str or Path
        The ``<stem>.boundaries.toml`` beside the geometry; a missing file states nothing.

    Returns
    -------
    tuple of str or None
        The three words, lower case; None when the sidecar is absent or states no frame.

    Raises
    ------
    InputArtifactError
        A declaration that is not three accepted words naming three axes, or that is
        left-handed, naming the sidecar and the declaration.
    """
    path = Path(sidecar)
    if not path.is_file():
        return None
    stated = _sidecar_data(path).get(MESH_FRAME_KEY)
    if stated is None:
        return None
    try:
        return parse_mesh_frame(stated)
    except MeshFrameError as error:
        raise InputArtifactError(f"{path}: {error}.") from error


# --- the mesh frame, staged (PFS-2233, FR-3792): the library file is never rewritten;
# a mesh declared in another frame is converted into a copy in the simulation's own
# mesh_frame/ folder, beside mesh_frame.json, the record the run record carries.

#: The folder of the simulation that holds the converted copy and its record.
MESH_FRAME_FOLDER = "mesh_frame"
#: The record, a JSON file in that folder.
MESH_FRAME_RECORD = "mesh_frame.json"


def refuse_a_frame_that_cannot_be_converted(geometry: str | Path) -> tuple[str, str, str] | None:
    """Return the frame the geometry's sidecar declares, refusing the ones no conversion serves.

    Parameters
    ----------
    geometry : str or Path
        The mesh the run opens.

    Returns
    -------
    tuple of str or None
        The declared frame, or None where the sidecar states none.

    Raises
    ------
    InputArtifactError
        A malformed or left-handed declaration, a saved simulation declared in a
        frame other than the expected one, or a mesh format other than OBJ declared
        in one.
    """
    path = Path(geometry)
    sidecar = boundaries_for_matrix(path)
    declared = read_mesh_frame(sidecar)
    if declared is None or declared == EXPECTED_MESH_FRAME:
        return declared
    if path.suffix.lower() == ".fsm":
        raise InputArtifactError(
            f"{sidecar}: mesh_frame = {list(declared)!r} is not the expected frame "
            f"{list(EXPECTED_MESH_FRAME)!r}, and {path.name} is a saved simulation, the solver's "
            "own file, which is not rewritten offline. Save it from a mesh in the expected "
            "frame, or remove the declaration if the file is already in it."
        )
    if path.suffix.lower() != ".obj":
        raise InputArtifactError(
            f"{sidecar}: mesh_frame = {list(declared)!r} is not the expected frame "
            f"{list(EXPECTED_MESH_FRAME)!r}, and {path.name} is not an OBJ, the only mesh "
            "format converted. Write the mesh as an OBJ in the expected frame."
        )
    return declared


def stage_mesh_frame(sim_dir: str | Path, geometry: str | Path) -> str | None:
    """Convert the geometry to the expected frame inside the simulation folder, if declared.

    Parameters
    ----------
    sim_dir : str or Path
        The simulation's folder.
    geometry : str or Path
        The mesh as the library holds it.

    Returns
    -------
    str or None
        The converted copy's path, absolute, when the mesh is declared in another frame;
        None otherwise, and the run opens the library's file as before.

    Raises
    ------
    InputArtifactError
        As :func:`refuse_a_frame_that_cannot_be_converted`.
    """
    folder = Path(sim_dir) / MESH_FRAME_FOLDER
    if folder.is_dir():
        shutil.rmtree(folder)
    source = Path(geometry)
    declared = refuse_a_frame_that_cannot_be_converted(source)
    if declared is None:
        return None
    folder.mkdir(parents=True)
    converted: Path | None = None
    if declared != EXPECTED_MESH_FRAME:
        converted = folder / source.name
        convert_obj_frame(source, converted, declared)
    record = mesh_frame_record(declared, source, converted)
    _textio.write_text(folder / MESH_FRAME_RECORD, json.dumps(record, indent=2) + "\n")
    return None if converted is None else str(converted.resolve())


def read_mesh_frame_record(sim_dir: str | Path) -> dict[str, object] | None:
    """Return the simulation's ``mesh_frame`` record, or None where the mesh declared none.

    Parameters
    ----------
    sim_dir : str or Path
        The simulation's folder.

    Returns
    -------
    dict or None
        ``declared``, ``matrix``, ``source_sha256`` and ``converted_sha256``, as
        :func:`stage_mesh_frame` wrote them.
    """
    path = Path(sim_dir) / MESH_FRAME_FOLDER / MESH_FRAME_RECORD
    if not path.is_file():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else None


#: The tables of a geometry's sidecar that declare a raw mesh's boundary
#: conditions (G02): the trailing edge, which every raw mesh a workflow
#: imports declares, and two options that apply only when written.
TRAILING_EDGES_TABLE = "trailing_edges"
WAKE_TERMINATION_TABLE = "wake_termination"
BASE_REGIONS_TABLE = "base_regions"
RAW_MESH_CONDITION_TABLES = (TRAILING_EDGES_TABLE, WAKE_TERMINATION_TABLE, BASE_REGIONS_TABLE)

#: The word a ``detect`` key takes for detection over every surface.
DETECT_EVERYWHERE = "auto"

#: WHAT A GEOMETRY'S SIDECAR MAY HOLD AT ITS TOP LEVEL, each with what it
#: sets, for the generated input glossary ``INPUTS.md`` (G08). The
#: tables' own keys are in the registries below, which are the ones their
#: readers read, so a key a reader gains is a key the glossary states.
GEOMETRY_SIDECAR_KEYS: Mapping[str, InputKey] = {
    "transition_trips": InputKey(
        "Each [transition_trips.<label>] names a file of edge midpoints or corner pairs "
        "and an optional tolerance in metres for marking on FlightStream 27.060.",
        'for example [transition_trips.upper] with file = "wing.trip.txt"',
    ),
    "ports": InputKey(
        "Each [ports.<name>] states boundary, kind (inlet or outlet), velocity_variable, "
        "optional inlet profile_variable and optional [ports.<name>.remesh]. MATRIX "
        "supplies each velocity and profile filename.",
        'for example [ports.feed] with boundary = "Inlet" and kind = "inlet"',
    ),
    "boundaries": InputKey(
        "The mesh's boundary names in the solver's order, the name at position i being "
        "boundary i; read from a saved simulation by pyfs-mesh inventory, "
        "read from an OBJ's groups by the plan when it has no sidecar, written by hand for an STL.",
        "a list of names",
    ),
    "file": InputKey(
        "The file the inventory was read from, as pyfs-mesh inventory writes it; "
        "nothing reads it back.",
        "a file name",
    ),
    MESH_FACES_KEY: InputKey(
        "The mesh's face count, counted when the inventory is taken from a saved simulation "
        "or an OBJ; the post carries it as MESH_FACES, and warns where the run's recorded "
        "sha256 of the geometry is not mesh_sha256 (FR-348).",
        "a whole number",
    ),
    BOUNDARY_FACES_KEY: InputKey(
        "The face count of each boundary, in the order of boundaries, where the inventory's "
        "reader gives it; nothing reads it back.",
        "a list of whole numbers",
    ),
    MESH_SHA256_KEY: InputKey(
        "The sha256 of the file the faces were counted in; the post warns where a run's "
        "recorded sha256 of the geometry differs from it.",
        "a sha256, as text",
    ),
    "thin_boundaries": InputKey(
        "The boundaries the solver treats as thin surfaces, by their names in the boundary "
        "order; an empty list clears a saved selection. Absent, nothing is emitted.",
        'a list of names, as thin_boundaries = ["Wing"]',
        "SET_THIN_BOUNDARIES, DELETE_THIN_BOUNDARIES",
    ),
    MESH_FRAME_KEY: InputKey(
        "The frame the mesh is built in: what the mesh's +x, +y and +z point to. Absent means "
        "x aft, y right, z up, the expected frame; another right-handed axis-aligned frame is "
        "converted before the solver reads the mesh, and a left-handed one is refused.",
        'a list of three words, as ["forward", "left", "up"]',
    ),
    IMPORT_TABLE: InputKey(
        "How a raw mesh is imported: the unit it is written in and the operations "
        "applied right after.",
        "a table; see `[import]` below",
        "IMPORT",
    ),
    TRAILING_EDGES_TABLE: InputKey(
        "How a raw mesh's trailing edges are marked, which every raw mesh a workflow "
        "imports declares.",
        "named [trailing_edges.<label>] entries with type, or none = true; see "
        "`[trailing_edges]` below",
        "IMPORT_WAKE_EDGES_FROM_FILE, AUTO_DETECT_TRAILING_EDGES, DETECT_TRAILING_EDGES_BY_SURFACE",
    ),
    WAKE_TERMINATION_TABLE: InputKey(
        "Retired table: write wake_termination_nodes on a [trailing_edges.<label>] entry.",
        "refused; see `[wake_termination]` below",
        "AUTO_DETECT_WAKE_TERMINATION_NODES, DETECT_WAKE_TERMINATION_NODES_BY_SURFACE",
    ),
    BASE_REGIONS_TABLE: InputKey(
        "A raw mesh's base regions, declared one [base_regions.<family>] table per family.",
        'named [base_regions.<family>] tables, each with trailing_edges = "auto" or a '
        "file and type",
        "CREATE_NEW_BASE_REGION, SET_BASE_REGION_CP, SET_BASE_REGION_TRAILING_EDGES, "
        "IMPORT_WAKE_EDGES_FROM_FILE",
    ),
}

#: THE KEYS EACH BOUNDARY-CONDITION TABLE OF A SIDECAR READS, each with what it
#: sets. The readers below read THESE: a key outside its table's entry is
#: refused naming itself, so a key added here is read and stated at once, and
#: one read without a meaning cannot exist.
RAW_MESH_CONDITION_KEYS: Mapping[str, Mapping[str, InputKey]] = {
    TRAILING_EDGES_TABLE: {
        "files": InputKey(
            "Geometry instruction only: ordered points files, each with its own type. A "
            "boundaries file refuses it; write one [trailing_edges.<label>] entry per file.",
            "a nonempty list of file/type tables",
            "IMPORT_WAKE_EDGES_FROM_FILE",
        ),
        "none": InputKey(
            "Explicitly declares a body without a trailing edge; no wake is generated by it.",
            "true, alone in the table",
            "",
        ),
        "file": InputKey(
            "The points file beside the sidecar holding the mid-point of every "
            "trailing-edge mesh edge, under a line naming their length unit; the "
            "default route.",
            "a file name",
            "IMPORT_WAKE_EDGES_FROM_FILE",
        ),
        "type": InputKey(
            "The edge type every point of the file is given.",
            '`"STANDARD"`, `"RELAXED"`, `"JET_OUTFLOW"` or `"VORTEX_SHEDDING"`; required, '
            'no default; detection accepts only `"STANDARD"`',
            "IMPORT_WAKE_EDGES_FROM_FILE",
        ),
        "tolerance": InputKey(
            "The distance within which an edge's mid-point counts as a point of the file.",
            "m, > 0, default `0.0001`",
            "IMPORT_WAKE_EDGES_FROM_FILE",
        ),
        "detect": InputKey(
            "Marks the edges by the solver's detection instead of a file, over every "
            "surface or on the surfaces named.",
            '`"auto"`, or a table; see `detect = { ... }` below',
            "AUTO_DETECT_TRAILING_EDGES, DETECT_TRAILING_EDGES_BY_SURFACE",
        ),
    },
    WAKE_TERMINATION_TABLE: {
        "file": InputKey(
            'Refused: write wake_termination_nodes = "<file>" on a [trailing_edges.<label>] entry.',
            "a file name",
            "SELECT_MESH_NODE, MARK_WAKE_TERMINATION_NODES",
        ),
        "tolerance": InputKey("Refused with its table.", "m, > 0", "SELECT_MESH_NODE"),
        "detect": InputKey(
            'Refused: write wake_termination_nodes = "auto" on a [trailing_edges.<label>] entry.',
            '`"auto"`, or `{ surfaces = ["<name>"] }`',
            "AUTO_DETECT_WAKE_TERMINATION_NODES, DETECT_WAKE_TERMINATION_NODES_BY_SURFACE",
        ),
    },
    BASE_REGIONS_TABLE: {
        "detect": InputKey(
            "Refused: write one [base_regions.<family>] table per base family, with "
            'trailing_edges = "auto".',
            '`"auto"`',
            "AUTO_DETECT_BASE_REGIONS",
        ),
    },
}

#: The keys a ``detect = { ... }`` table of ``[trailing_edges]`` reads, with
#: what each sets, read by :func:`_read_trailing_edge_detection`.
TRAILING_EDGE_DETECT_KEYS: Mapping[str, InputKey] = {
    "surfaces": InputKey(
        "The surfaces to detect on, by the sidecar's names.",
        'a list of names, or `"all"` for every surface',
        "DETECT_TRAILING_EDGES_BY_SURFACE",
    ),
    "sweep_angle": InputKey(
        "The sweep angle set before the detection, only when stated.",
        "deg",
        "SET_TRAILING_EDGE_SWEEP_ANGLE",
    ),
    "bluntness_angle": InputKey(
        "The bluntness angle set before the detection, only when stated; refused on a build "
        "whose command database has no row for the command.",
        "deg",
        "SET_TRAILING_EDGE_BLUNTNESS_ANGLE",
    ),
}

#: The keys ``[trailing_edges]`` reads: ``file`` with ``type`` and
#: ``tolerance``, the default route, or ``detect`` alone.
_TRAILING_EDGE_KEYS = tuple(RAW_MESH_CONDITION_KEYS[TRAILING_EDGES_TABLE])

#: The keys a ``detect = { ... }`` table of ``[trailing_edges]`` reads.
_DETECT_KEYS = tuple(TRAILING_EDGE_DETECT_KEYS)

_TRAILING_EDGE_ROUTES = (
    'file = "<points file>", the default route: the mid-point of every trailing-edge '
    'mesh edge, under a line naming their length unit; or detect = "auto" or '
    'detect = { surfaces = ["<name>"], sweep_angle = <degrees> }, detection, which '
    "applies only when written (docs/mesh-inputs.md)"
)


def _declared_trips(
    path: Path, data: dict[str, Any], build: str | None
) -> tuple[TransitionTrip, ...]:
    """Read ordered trip files before either marking route prepares a script."""
    if "transition_trips" not in data:
        return ()
    tables = data["transition_trips"]
    if not isinstance(tables, dict) or not tables:
        raise InputValueError("Write one [transition_trips.<label>] table per trip.")
    if build != "27.060":
        stated = f"FlightStream {build}"
        if not build:
            stated = "This file states no fs_build, and an older build"
        raise InputValueError(
            f"transition_trips requires IMPORT_TRIP_EDGES_FROM_FILE. {stated} "
            "cannot import these edges. Set fs_build to 27.060 or remove the table."
        )
    trips = []
    for label, table in tables.items():
        where = f"transition_trips.{label}"
        if (
            not label.strip()
            or "/" in label
            or "\\" in label
            or not isinstance(table, dict)
            or not {"file"} <= table.keys() <= {"file", "tolerance"}
        ):
            raise InputValueError(
                f"Write [{where}] with file and optional tolerance, one named table per trip."
            )
        tolerance = table.get("tolerance", 0.0001)
        if type(tolerance) not in (float, int):
            raise InputValueError(f"{where} needs a positive finite tolerance in metres.")
        try:
            trips.append(
                TransitionTrip(
                    label=label,
                    points_file=_points_path(path, where, table["file"]),
                    tolerance=_as_float(where, "tolerance", tolerance),
                )
            )
        except ValueError as error:
            raise InputValueError(f"{where}: {error}") from error
    return tuple(trips)


def read_boundary_declarations(sidecar: str | Path):
    """Load named marking declarations, refusing obsolete forms with their translation.

    Parameters
    ----------
    sidecar : str or Path
        The OBJ boundary sidecar, including the accepted legacy filename.

    Returns
    -------
    BoundaryDeclarations
        Ordered entries with points paths resolved beside the sidecar.

    Raises
    ------
    InputArtifactError
        Invalid declarations, unknown families or obsolete unnamed tables.
    """
    from pyflightstream.cases.mesh import BoundaryDeclarations
    from pyflightstream.versions import resolve

    path = Path(sidecar)
    data = _sidecar_data(path)
    trailing, bases, none = _named_boundary_tables(path, data)
    build = data.get("fs_build")
    if (trailing or bases) and not build and "transition_trips" not in data:
        raise InputArtifactError(f'{path}: declarations require fs_build = "26.125"')
    try:
        if build is not None:
            if not isinstance(build, str):
                raise InputValueError('fs_build must be a string, for example "2026.2"')
            build = resolve(build).canonical
        entries = (
            ()
            if none
            else tuple(
                _named_trailing_entry(path, label, table) for label, table in trailing.items()
            )
        )
        families = read_inventory(path)
        regions = tuple(
            _named_base_entry(path, family, table, families) for family, table in bases.items()
        )
        merged = {region.family for region in regions if region.merge_into is not None}
        if any(region.merge_into in merged for region in regions):
            raise InputValueError(
                "a merge_into parent may not itself be merged;"
                " point merge_into at a family that is not merged"
            )
        return BoundaryDeclarations(
            fs_build=build,
            trailing_edges=entries,
            base_regions=regions,
            no_trailing_edges=none,
            ports=declared_ports(data, families),
            transition_trips=_declared_trips(path, data, build),
        )
    except (ValueError, TypeError) as error:
        raise InputArtifactError(f"{path}: invalid boundary declarations: {error}") from error


def _named_boundary_tables(path, data):
    """Separate named tables and refuse obsolete declarations before parsing entries."""
    trailing = data.get("trailing_edges", {})
    bases = data.get("base_regions", {})
    if "wake_termination" in data:
        raise InputArtifactError(
            f"{path}: replace [wake_termination] with wake_termination_nodes on the "
            "entry it serves (the first entry if the old table served all entries)."
        )
    if not isinstance(trailing, dict) or not isinstance(bases, dict):
        raise InputArtifactError(f"{path}: trailing_edges and base_regions must be named tables")
    if any(key in trailing for key in ("file", "files", "detect")):
        files = trailing.get("files", [{"file": trailing.get("file", "wing.te.txt")}])
        labels = (
            [
                Path(str(item.get("file", "wing.te.txt"))).stem
                for item in files
                if isinstance(item, dict)
            ]
            if isinstance(files, list)
            else []
        )
        translated = ", ".join(f"[trailing_edges.{_toml_string(label)}]" for label in labels)
        raise InputArtifactError(
            f"{path}: replace unnamed [trailing_edges] with "
            f"{translated or '[trailing_edges.<label>]'}; "
            "each file becomes its own entry with file and type; detection uses type = STANDARD."
        )
    if "detect" in bases:
        raise InputArtifactError(
            f"{path}: replace [base_regions] detect with one [base_regions.<family>] "
            'per base family, with trailing_edges = "auto".'
        )
    none = "none" in trailing
    if none and (trailing != {"none": True} or trailing["none"] is not True):
        raise InputArtifactError(f"{path}: none = true cannot coexist with named trailing edges")
    return trailing, bases, none


def _named_trailing_entry(path, label, table):
    """Read one named trailing-edge entry and resolve its termination file."""
    from pyflightstream.cases.mesh import BoundaryTrailingEdge

    if not label.strip() or not isinstance(table, dict):
        raise InputValueError(
            f"trailing_edges.{label} must be a named table; write [trailing_edges.<label>]"
        )
    values = dict(table)
    nodes = values.pop("wake_termination_nodes", None)
    if nodes is not None:
        if nodes != "auto":
            nodes = _trailing_edge_file_fields(
                path,
                f"{path}: trailing_edges.{label}.wake_termination_nodes",
                {"file": nodes, "type": "STANDARD"},
                0.0001,
            )["points_file"]
    if "type" not in values:
        raise InputValueError(f"trailing_edges.{label} requires type; add type = ...")
    if "detect" in values:
        if values.pop("type") != "STANDARD":
            raise InputValueError(
                f'trailing_edges.{label}: detect accepts only type STANDARD; set type = "STANDARD"'
            )
    marking = read_trailing_edges(path, values)
    if marking.route == "none":
        raise InputValueError(
            "none = true belongs to the unnamed trailing_edges table; move it there"
        )
    return BoundaryTrailingEdge(
        label=label,
        marking=marking,
        wake_termination_nodes=nodes,
    )


def _named_base_entry(path, family, table, families):
    """Validate one base family, its rim and its merge destination."""
    from pyflightstream.cases.mesh import BoundaryBaseRegion

    if family not in families:
        raise InputValueError(
            f"base_regions.{family}: family must exist in boundaries {families}; name one of them"
        )
    if not isinstance(table, dict):
        raise InputValueError(
            f"base_regions.{family} must be a table; write [base_regions.{family}]"
        )
    values = dict(table)
    rim = values.pop("trailing_edges", None)
    if "wake_termination_nodes" in values:
        raise InputValueError(
            f"base_regions.{family}: wake_termination_nodes belongs to the rim; write "
            "trailing_edges = { file = ..., type = ..., wake_termination_nodes = ... }"
        )
    nodes = None
    if rim != "auto":
        if not isinstance(rim, dict) or not {"file", "type"} <= set(rim) <= {
            "file",
            "type",
            "wake_termination_nodes",
        }:
            raise InputValueError(
                f"base_regions.{family}: trailing_edges needs auto or file and type, "
                "with wake_termination_nodes if the rim has them"
            )
        rim = dict(rim)
        nodes = rim.pop("wake_termination_nodes", None)
        if nodes is not None and nodes != "auto":
            nodes = _trailing_edge_file_fields(
                path,
                f"{path}: base_regions.{family}.trailing_edges.wake_termination_nodes",
                {"file": nodes, "type": "STANDARD"},
                0.0001,
            )["points_file"]
        rim = read_trailing_edges(path, rim)
    region = BoundaryBaseRegion(
        family=family, trailing_edges=rim, wake_termination_nodes=nodes, **values
    )
    if region.merge_into is not None and (
        region.merge_into not in families or region.merge_into == family
    ):
        raise InputValueError(
            f"base_regions.{family}: merge_into must name another existing family"
        )
    return region


def _trailing_edge_file_fields(
    path: Path, where: str, table: Mapping[str, Any], tolerance: float
) -> dict[str, Any]:
    """Read the ``file`` route of ``[trailing_edges]``: a points file beside the sidecar."""
    points_file = _points_path(path, where, table["file"])
    if "type" not in table:
        raise InputArtifactError(
            f"{where} states file = {table['file']!r} and no type, and the edge type has no "
            "default: VORTEX_SHEDDING and STANDARD mark different edges. Add "
            'type = "VORTEX_SHEDDING" or type = "STANDARD" beside file.'
        )
    return {
        "route": "file",
        "edge_type": table["type"],
        "tolerance": tolerance,
        "points_file": points_file,
    }


def _points_path(path: Path, where: str, written: Any) -> str:
    """Resolve an edge file within the boundaries folder."""
    if not isinstance(written, str) or not written.strip():
        raise InputArtifactError(
            f"{where} states file = {written!r}; write the name of the points file, "
            'beside the sidecar, as file = "wing.te.txt".'
        )
    named = Path(written.strip())
    if named.is_absolute() or named.root or named.drive or ".." in named.parts:
        raise InputArtifactError(
            f"{where} states file = {written!r}, which is not beside the sidecar; write the "
            'name of a points file in the sidecar\'s folder, as file = "wing.te.txt".'
        )
    return str(path.parent / named)


def read_trailing_edges(path: Path, table: Mapping[str, Any]) -> TrailingEdgeMarking:
    """Read ``[trailing_edges]``: one route, file or detect, and the keys of that route.

    A ``file`` route states its ``type`` (PFS-2124.055): ``VORTEX_SHEDDING`` and ``STANDARD``
    mark different edges, so the type has no default and a file route without one is refused.
    """
    where = f"{path}: the [{TRAILING_EDGES_TABLE}] table"
    if "files" in table:
        return _trailing_edge_sets(path, table, where)
    if "none" in table:
        if table != {"none": True} or table["none"] is not True:
            raise InputArtifactError(f"{where}: none = true must be the only trailing-edge choice")
        return TrailingEdgeMarking(route="none")
    foreign = sorted(set(table) - set(_TRAILING_EDGE_KEYS))
    if foreign:
        raise InputArtifactError(
            f"{where} does not read {', '.join(foreign)}; it reads {_TRAILING_EDGE_ROUTES}, "
            "with type and tolerance beside file."
        )
    if ("file" in table) == ("detect" in table):
        stated = "both file and detect" if "file" in table else "neither file nor detect"
        raise InputArtifactError(
            f"{where} states {stated}, and a trailing edge is marked by one of them: "
            f"{_TRAILING_EDGE_ROUTES}."
        )
    tolerance = table.get("tolerance", 0.0001)
    if isinstance(tolerance, bool) or not isinstance(tolerance, (int, float)):
        raise InputArtifactError(
            f"{where} states tolerance = {tolerance!r}; write the distance, in "
            "metres, within which an edge's mid-point counts as a point "
            "of the file, as a number such as 0.0001."
        )
    tolerance = _as_float(where, "tolerance", tolerance)
    fields: dict[str, Any] = {}
    if "file" in table:
        fields = _trailing_edge_file_fields(path, where, table, tolerance)
    else:
        beside = sorted(key for key in ("type", "tolerance") if key in table)
        if beside:
            raise InputArtifactError(
                f"{where} states {' and '.join(beside)} beside detect, and detection reads "
                "neither: it gives every edge it marks the STANDARD type and matches no "
                "points. Delete them, or mark the edges by a points file (file = ...)."
            )
        fields = {"route": "detect", **_read_trailing_edge_detection(where, table["detect"])}
    try:
        return TrailingEdgeMarking.model_validate(fields)
    except ValidationError as error:
        problems = "; ".join(
            str(item["msg"]).removeprefix("Value error, ") + f" (given {item.get('input')!r})"
            for item in error.errors()
        )
        raise InputArtifactError(f"{where} is refused: {problems}.") from error


def _trailing_edge_sets(path: Path, table: Mapping[str, Any], where: str) -> TrailingEdgeMarking:
    """Read ordered, independently typed files with one shared matching tolerance."""
    foreign = sorted(set(table) - {"files", "tolerance"})
    if foreign:
        raise InputArtifactError(f"{where}: files cannot be combined with {', '.join(foreign)}")
    entries = table["files"]
    if not isinstance(entries, list) or not entries:
        raise InputArtifactError(f"{where}: files must be a nonempty list of file/type tables")
    sets: list = []
    seen: set[str] = set()
    for number, entry in enumerate(entries, start=1):
        if not isinstance(entry, dict) or set(entry) != {"file", "type"}:
            found = sorted(entry) if isinstance(entry, dict) else type(entry).__name__
            raise InputArtifactError(
                f"{where}: files entry {number} has {found}; write exactly "
                '{file = "<name>.te.txt", type = "<type>"}'
            )
        try:
            marking = read_trailing_edges(
                path, {**entry, "tolerance": table.get("tolerance", 0.0001)}
            )
        except InputArtifactError as error:
            raise InputArtifactError(
                f"{where}: files entry {number} ({entry['file']!r}): {error}"
            ) from error
        if marking.points_file is None:
            raise InputArtifactError(f"{where}: files entry {number} names no points file")
        key = str(Path(marking.points_file).resolve()).casefold()
        if key in seen:
            raise InputArtifactError(f"{where}: points file {entry['file']!r} is listed twice")
        seen.add(key)
        sets.extend(marking.sets)
    return TrailingEdgeMarking(route="file", tolerance=marking.tolerance, sets=tuple(sets))


def _read_trailing_edge_detection(where: str, detect: object) -> dict[str, Any]:
    """Read ``detect``: ``"auto"``, or a table of surfaces and optional angles in degrees."""
    if detect == DETECT_EVERYWHERE:
        return {}
    if not isinstance(detect, dict):
        raise InputArtifactError(
            f'{where} states detect = {detect!r}; write detect = "{DETECT_EVERYWHERE}" for '
            'detection over every surface, or detect = { surfaces = ["<name>"], '
            "sweep_angle = <degrees> } for detection on the surfaces named."
        )
    foreign = sorted(set(detect) - set(_DETECT_KEYS))
    if foreign:
        raise InputArtifactError(
            f"{where}: detect does not read {', '.join(foreign)}; it reads surfaces and, "
            "optionally, sweep_angle and bluntness_angle."
        )
    surfaces = detect.get("surfaces")
    fields: dict[str, Any] = {"detect_surfaces": _surface_names(where, surfaces, every=True)}
    for key in ("sweep_angle", "bluntness_angle"):
        if key not in detect:
            continue
        angle = detect[key]
        if isinstance(angle, bool) or not isinstance(angle, (int, float)):
            raise InputArtifactError(
                f"{where}: detect states {key} = {angle!r}; write it in degrees, as a number."
            )
        fields[f"{key}_deg"] = _as_float(where, f"detect {key}", angle)
    return fields


def _as_float(where: str, key: str, value: int | float) -> float:
    """Return a sidecar number as a float, refusing an integer too large for one by name."""
    try:
        return float(value)
    except OverflowError:
        raise InputArtifactError(
            f"{where} states {key} as a number too large to use; write a finite "
            "number of ordinary size."
        ) from None


def _surface_names(where: str, surfaces: object, *, every: bool) -> tuple[str, ...]:
    """Read a ``surfaces`` list of sidecar names; ``"all"`` is every surface where ``every``."""
    if every and surfaces == EVERY_SURFACE:
        return ()
    if (
        not isinstance(surfaces, list)
        or not surfaces
        or not all(isinstance(name, str) and name.strip() for name in surfaces)
    ):
        written = "is not stated" if surfaces is None else f"= {surfaces!r}"
        also = f', or "{EVERY_SURFACE}" for every surface' if every else ""
        raise InputArtifactError(
            f"{where}: detect's surfaces {written}; write the surfaces to detect on as a "
            f'non-empty list of the sidecar\'s names, surfaces = ["<name>"]{also}.'
        )
    return tuple(name.strip() for name in surfaces)


def _where_in_the_import_table(loc: Sequence[int | str]) -> str:
    """Name a place of the ``[import]`` table as its reader counts it: ``operation 2 (factors)``."""
    if len(loc) >= 2 and loc[0] == "operations" and isinstance(loc[1], int):
        rest = ".".join(str(part) for part in loc[2:])
        return f"operation {loc[1] + 1}" + (f" ({rest})" if rest else "")
    return ".".join(str(part) for part in loc) or "the table"


# --- one subfolder per geometry (PFS-2032.05) ----------------------------------------


#: The suffixes of a file a workflow opens or imports as a geometry.
_GEOMETRY_SUFFIXES = frozenset({SIMULATION_SUFFIX, *RAW_MESH_FORMATS, *CAD_FORMATS, *CCS_FORMATS})


def _geometry_companions(directory: Path, entries: Sequence[Path]) -> dict[str, str]:
    """Map each flat companion file's name to the stem of the geometry it belongs to.

    The points file a geometry's sidecar names under ``[trailing_edges]`` is
    read beside that sidecar, so it belongs to that geometry whatever its
    name. Any other file that is not a geometry belongs to the geometry
    whose stem prefixes its name with a dot, the longest such stem first.
    """
    files = {
        entry.name: entry
        for entry in entries
        if entry.is_file() and not is_sidecar(entry.name) and entry.name != GEOMETRIES_README
    }
    stems = sorted(
        {entry.stem for entry in files.values() if entry.suffix.lower() in _GEOMETRY_SUFFIXES},
        key=len,
        reverse=True,
    )
    owner: dict[str, str] = {}
    for stem in stems:
        sidecar = directory / (stem + INVENTORY_SUFFIX)
        if not sidecar.is_file():
            continue
        try:
            table = _sidecar_data(sidecar).get(TRAILING_EDGES_TABLE)
        except InputArtifactError:
            continue
        written = table.get("file") if isinstance(table, dict) else None
        reference = Path(written.strip()) if isinstance(written, str) else None
        if reference is not None and reference.parent == Path(".") and reference.name in files:
            name = reference.name
            previous = owner.get(name)
            if previous is not None and previous != stem:
                raise InputArtifactError(
                    f"{directory / name}: trailing-edge points are shared by {previous} "
                    f"and {stem}; give each geometry its own points file before migrating. "
                    "Nothing was moved."
                )
            owner[name] = stem
    for name, entry in files.items():
        if name in owner or entry.suffix.lower() in _GEOMETRY_SUFFIXES:
            continue
        found = next((stem for stem in stems if name.startswith(stem + ".")), None)
        if found is not None:
            owner[name] = found
    return owner
