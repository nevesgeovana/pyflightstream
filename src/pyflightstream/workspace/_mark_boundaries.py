"""Plan and apply one boundary-marking pass, with saved-state admission before promotion."""

from __future__ import annotations

import json
import math
import re
import shutil
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pyflightstream._textio as _textio
from pyflightstream._decimal import plain_decimal
from pyflightstream._digest import file_sha256
from pyflightstream._errors import (
    InputArtifactError,
    NotApplicableWarning,
    PyflightstreamError,
    PyflightstreamWarning,
    warn,
)
from pyflightstream._fsm import (
    boundary_names,
    saved_base_regions,
    saved_termination_count,
    saved_trailing_edge_groups,
)
from pyflightstream.cases.mesh import BoundaryDeclarations, MeshImport, WakeTerminationMarking
from pyflightstream.commands import CommandRegistry, Status
from pyflightstream.script import Script, helpers
from pyflightstream.script.helpers import (
    VERTEX_FILE_BUILD,
    VERTEX_IMPORT_ROUTE,
    mark_trailing_edge_vertices,
)
from pyflightstream.versions import PRINTED_BUILD, resolve
from pyflightstream.workspace._mark_rims import (
    _ObjEdges,
    _placed_cross,
    _placed_points,
    _placed_rim,
    rim_edges,
    rim_runs,
    saved_cross_edges,
)
from pyflightstream.workspace._mesh_frame import marking_mesh
from pyflightstream.workspace.sidecars import (
    boundaries_for_marking,
    inventory_sidecar,
    load_toml,
    obj_boundary_names,
    obj_face_counts,
    read_boundary_declarations,
    read_inventory,
    read_mesh_frame,
    read_mesh_import,
)
from pyflightstream.workspace.wake_edges import (
    _matched_trip_points,
    matched_trailing_edge_sets,
    matched_wake_termination_nodes,
    saved_wake_edge_verdict,
)

EVIDENCE_GATED: frozenset[str] = frozenset(
    {
        "IMPORT_WAKE_EDGES_FROM_FILE",
        "TRAILING_EDGES_IMPORT",
        "DETECT_TRAILING_EDGES_BY_SURFACE",
        "AUTO_DETECT_TRAILING_EDGES",
        "SET_TRAILING_EDGE_SWEEP_ANGLE",
        "SET_TRAILING_EDGE_BLUNTNESS_ANGLE",
        "AUTO_DETECT_WAKE_TERMINATION_NODES",
        "SELECT_MESH_NODE",
        "MARK_WAKE_TERMINATION_NODES",
        "CREATE_NEW_BASE_REGION",
        "SET_BASE_REGION_CP",
        "SET_BASE_REGION_TRAILING_EDGES",
        "SURFACE_COMBINE",
        "SURFACE_RENAME",
        "CREATE_NEW_INLET",
        "CREATE_NEW_OUTLET",
        "REMESH_INLET",
        "REMESH_OUTLET",
    }
)
"""Marking commands requiring verified evidence; session and mesh import are excluded."""

MERGED_NODE_EVIDENCE: dict[str, str] = {
    "26.124": "reports/compat/CMP-26124_2026-10-26_marking.yaml",
    "26.125": "reports/compat/CMP-26125_2026-10-26_marking.yaml",
    "26.127": "reports/compat/CMP-26127_2026-11-06_marking.yaml",
}
"""Builds on which a wake-termination mark made before SURFACE_COMBINE was saved after it.

The SURFACE_COMBINE probe of each report marks one selected node, combines the two boundaries
and saves: the termination record survives (one before, one after) and the node a selection
by number moves is the same vertex before and after the combine (``record_survives`` and
``same_vertex``). The marking pass selects and marks explicit nodes before its merges, so on
these builds the merge keeps them; on any other build explicit nodes across a merge are refused.
"""


RIM_GROUP_BUILDS: frozenset[str] = frozenset({"26.127"})
"""Builds on which a trailing-edge file is imported one rim at a time, one group per rim.

On 26.127 one IMPORT_WAKE_EDGES_FROM_FILE is one trailing-edge group: a second import adds a
second group and keeps the first (the IMPORT_WAKE_EDGES_FROM_FILE probe of
reports/compat/CMP-26127_2026-11-06_marking.yaml, groups ``["Rim", "Rim"]``), and a licensed
marking of a six-blade wheel whose blunt rims came two to a file saved one group per blade
where the solver's own sector of that blade holds one per rim. Importing each connected run of
a file on its own gives the groups the saved route copies; the edges marked are the same. 26.100
parts its vertex files into rims for its own reason (FR-3470).
"""


RIMS_FIRST_BUILDS: frozenset[str] = frozenset({VERTEX_FILE_BUILD})
"""Builds on which every file rim is imported before the first base is created (26.100, measured,
:func:`_bases_on_the_vertex_build`)."""

CREATES_FIRST_BUILDS: frozenset[str] = frozenset({"26.127"})
"""Builds on which every base is created before the first IMPORT_WAKE_EDGES_FROM_FILE.

Licensed markings of a six-blade wheel on 26.127 (receipt
GEO-105-PYFLIGHTSTREAM-RELEASE-RECORDS/0.56.0/receipts/wheel-routes-0550.json, sections
marked_counts and marked_counts_b67210f0b): every wake-edge import placed before the first
CREATE_NEW_BASE_REGION was reported imported by the solver and lost at the save, and every one
placed after the creates survived. With all thirteen imports before the seven creates the wheel
saved one group of one edge; with the rims imported after their creates the groups survived.
So on 26.127 every base is created first, then every trailing-edge entry and every file rim is
imported, then the ``auto`` rims and the rest of the pass follow in their order. 26.124 to
26.126 keep create, rim (not measured there).
"""


class BoundaryMarkingError(PyflightstreamError):
    """A marking pass failed its solver execution or saved-state read-back."""


@dataclass
class BoundaryMarkingPlan:
    """Validated inputs, rendered script and the outputs admitted together."""

    mesh: Path
    sidecar: Path
    declarations: BoundaryDeclarations
    work: Path
    script: str
    pending: dict[str, bytes]
    awaiting_evidence: tuple[str, ...]
    names: tuple[str, ...]
    faces: tuple[int, ...]
    sets: list[dict[str, Any]]
    nodes: dict[str, tuple[int, ...]]
    inputs: dict[str, str]
    steps: tuple[str, ...]
    trips: tuple[dict[str, Any], ...] = ()

    @property
    def outputs(self) -> tuple[Path, ...]:
        """Return the five products promoted only after read-back succeeds."""
        return (
            self.mesh.with_suffix(".fsm"),
            inventory_sidecar(self.mesh, "fsm"),
            self.mesh.with_suffix(".mark.txt"),
            self.mesh.with_suffix(".mark.log"),
            self.mesh.with_suffix(".mark.json"),
        )

    def group_spans(self) -> list[tuple[int, int]]:
        """Return (first group, number of groups) per entry, then per base region's rim.

        Saved groups stand in the order the script marked them. A declared unit is one group,
        except on 26.100, where each rim file is a group of its own (measured), a file warned
        and skipped is none, and on the builds of :data:`RIM_GROUP_BUILDS`, where each rim of a
        file is a group of its own. On the builds of :data:`RIMS_FIRST_BUILDS` and
        :data:`CREATES_FIRST_BUILDS` an ``auto`` rim follows the file rims.
        """
        declared = self.declarations
        units: list[Any] = [*(entry.marking for entry in declared.trailing_edges)]
        units += [region.trailing_edges for region in declared.base_regions]
        vertex_files = declared.fs_build == VERTEX_FILE_BUILD
        build = None if declared.fs_build is None else resolve(declared.fs_build).canonical
        rim_groups = build in RIM_GROUP_BUILDS
        rims_first = build in RIMS_FIRST_BUILDS | CREATES_FIRST_BUILDS
        rim_sets = iter(self.sets)
        spans: dict[int, tuple[int, int]] = {}
        first = 0
        for unit in sorted(range(len(units)), key=lambda i: rims_first and units[i] == "auto"):
            marking = units[unit]
            count = 1
            if vertex_files and marking != "auto" and marking.route == "file":
                standard = [s for s in marking.sets if s.edge_type == "STANDARD"]
                count = sum(len(next(rim_sets)["rim_vertices"]) for _ in standard)
            elif rim_groups and marking != "auto" and marking.route == "file":
                count = next(rim_sets).get("groups", 1)
            spans[unit] = (first, count)
            first += count
        return [spans[unit] for unit in range(len(units))]

    def group_of(self, unit: int, groups) -> str | None:
        """Return the saved group of one unit of :meth:`group_spans`, its first; None if none."""
        first, count = self.group_spans()[unit]
        return groups[first] if count else None


def _import_operations(
    script: Script, spec: MeshImport, names: list[str], faces: list[int]
) -> None:
    for operation in spec.operations:
        if operation.surface != "all" and operation.surface not in names:
            raise InputArtifactError(
                f"import operation names {operation.surface!r}; available: {names}"
            )
        index = None if operation.surface == "all" else names.index(operation.surface) + 1
        if operation.op == "rename":
            if operation.to in names and operation.to != operation.surface:
                raise InputArtifactError(f"rename would duplicate boundary {operation.to!r}")
            script.emit("SURFACE_RENAME", index, operation.to)
            assert index is not None and operation.to is not None
            names[index - 1] = operation.to
        elif operation.op == "scale":
            assert operation.factors is not None
            script.emit("SURFACE_SCALE", 1, *operation.factors, index or -1)
        elif operation.op == "mirror":
            assert operation.plane is not None
            assert index is not None
            faces[index - 1] *= 2
            script.emit(
                "SURFACE_MIRROR",
                index,
                1,
                {"YZ": 1, "XZ": 2, "XY": 3}[operation.plane],
                "TRUE",
                "FALSE",
            )
        elif operation.op == "rotate":
            assert operation.axis is not None and operation.angle_deg is not None
            helpers.rotate_surfaces(
                script,
                frame=1,
                axis=operation.axis,
                angle_deg=operation.angle_deg,
                boundaries="all" if index is None else [index],
            )
        else:
            assert operation.vector is not None
            script.emit(
                "TRANSLATE_SURFACE_IN_FRAME",
                1,
                *operation.vector,
                spec.units,
                index or 0,
                "DISABLE" if index is None else "ENABLE",
            )


#: The command that refreshes the counted fields of a generated OBJ's sidecar (FR-3479).
_REFRESH_COMMAND = "pyfs-mesh inventory {mesh} --refresh"


def _marking_inputs(mesh):
    source = Path(mesh).resolve()
    if source.suffix.lower() != ".obj" or not source.is_file():
        raise InputArtifactError(
            f"{source}: mark-boundaries requires an existing .obj; name the OBJ file to mark"
        )
    sidecar = boundaries_for_marking(source)
    declarations = read_boundary_declarations(sidecar)
    if declarations.fs_build is None:
        raise InputArtifactError(
            f"{sidecar}: mark-boundaries requires fs_build; "
            "state the FlightStream build in that file"
        )
    spec = read_mesh_import(sidecar)
    if spec is None:
        raise InputArtifactError(
            f"{sidecar}: mark-boundaries requires [import] units; "
            "state the mesh length unit in that file"
        )
    names = list(read_inventory(sidecar))
    if tuple(names) != obj_boundary_names(source) or len(set(names)) != len(names):
        raise InputArtifactError(f"{sidecar}: boundaries must equal the OBJ's unique family order")
    data = load_toml(sidecar, "boundary")
    faces = data.get("boundary_faces")
    if (
        not isinstance(faces, list)
        or len(faces) != len(names)
        or any(type(count) is not int or count < 0 for count in faces)
        or data.get("mesh_faces") != sum(faces)
        or tuple(faces) != obj_face_counts(source)
    ):
        raise InputArtifactError(
            f"{sidecar}: supply boundary_faces and their total mesh_faces; for a generated "
            f"OBJ run `{_REFRESH_COMMAND.format(mesh=source)}`, which rewrites "
            "mesh_faces, boundary_faces and mesh_sha256 and keeps every other line"
        )
    if data.get("mesh_sha256") != file_sha256(source):
        raise InputArtifactError(
            f"{sidecar}: mesh_sha256 is stale; the OBJ changed after its inventory. For a "
            f"generated OBJ run `{_REFRESH_COMMAND.format(mesh=source)}`, which refreshes "
            "mesh_faces, boundary_faces and mesh_sha256 and keeps every other line"
        )
    if (
        not declarations.trailing_edges
        and not declarations.base_regions
        and not declarations.no_trailing_edges
    ):
        raise InputArtifactError(
            f"{sidecar}: declare trailing edges or [trailing_edges] none = true"
        )
    return source, sidecar, declarations, spec, names, faces


def termination_entries(declarations: BoundaryDeclarations) -> list[Any]:
    """Return the trailing-edge entries and base-region rims that declare termination nodes.

    A base region's rim table takes ``wake_termination_nodes`` as an entry does (R1-MARK-012),
    so the rim a converted saved sector declares once carries the saved terminations; it is
    returned as an entry labelled by its family, and marked by the same selection and rules.
    """
    from pyflightstream.cases.mesh import BoundaryTrailingEdge

    entries: list[Any] = [e for e in declarations.trailing_edges if e.wake_termination_nodes]
    entries += [
        BoundaryTrailingEdge(
            label=region.family,
            marking=region.trailing_edges,
            wake_termination_nodes=region.wake_termination_nodes,
        )
        for region in declarations.base_regions
        if region.wake_termination_nodes and region.trailing_edges != "auto"
    ]
    return entries


def _node_routes(sidecar, declarations, spec):
    termination = termination_entries(declarations)
    explicit = [entry for entry in termination if entry.wake_termination_nodes != "auto"]
    if declarations.fs_build == VERTEX_FILE_BUILD:
        # No such command on this build: _emit_nodes warns and skips them, so nothing is numbered.
        return termination, explicit
    if explicit and any(
        operation.op == "mirror" or (operation.op == "translate" and operation.surface != "all")
        for operation in spec.operations
    ):
        raise InputArtifactError(
            f"{sidecar}: explicit nodes after a vertex-changing import operation "
            "have unmeasured numbering"
        )
    merged = explicit and any(region.merge_into for region in declarations.base_regions)
    build = resolve(declarations.fs_build).canonical if merged else None
    if merged and build not in MERGED_NODE_EVIDENCE:
        *others, last = sorted(MERGED_NODE_EVIDENCE)
        measured = f"{', '.join(others)} and {last}" if others else last
        reports = ", ".join(MERGED_NODE_EVIDENCE[name] for name in sorted(MERGED_NODE_EVIDENCE))
        raise InputArtifactError(
            f"{sidecar}: explicit termination nodes across a merge are measured on FlightStream "
            f"{measured} only, where the mark survives SURFACE_COMBINE on the node selected "
            f"({reports}); FlightStream {build} has no such measurement. State one of those "
            'builds in fs_build, declare the nodes as "auto", or remove the merge_into'
        )
    return termination, explicit


def _work_path(source: Path) -> Path:
    work = source.with_name(f".{source.stem}.mark-work")
    ordinal = 0
    while work.exists():
        ordinal += 1
        work = source.with_name(f".{source.stem}.mark-work.{ordinal}")
    return work


def _renamed_declarations(declarations, before, after):
    """Keep declarations bound to their source families through import renames."""
    names = dict(zip(before, after, strict=True))
    bases = tuple(
        region.model_copy(
            update={
                "family": names.get(region.family, region.family),
                "merge_into": names.get(region.merge_into, region.merge_into),
            }
        )
        for region in declarations.base_regions
    )
    trailing = tuple(
        entry.model_copy(
            update={
                "marking": entry.marking.model_copy(
                    update={
                        "detect_surfaces": tuple(
                            names.get(name, name) for name in entry.marking.detect_surfaces
                        ),
                    }
                )
            }
        )
        for entry in declarations.trailing_edges
    )
    ports = tuple(
        port.model_copy(update={"boundary": names.get(port.boundary, port.boundary)})
        for port in declarations.ports
    )
    return declarations.model_copy(
        update={"base_regions": bases, "trailing_edges": trailing, "ports": ports}
    )


def _awaiting(script: Script) -> tuple[str, ...]:
    commands = dict.fromkeys(
        line.split()[0]
        for line in script.render().splitlines()
        if line.split() and line.split()[0] in EVIDENCE_GATED
    )
    return tuple(
        name
        for name in commands
        if (evidence := script.registry.commands[name].evidence_in(script.version)) is None
        or evidence.record.status is not Status.VERIFIED
    )


def plan_mark_boundaries(
    mesh: str | Path,
    *,
    registry: CommandRegistry | None = None,
    progress: Callable[[str], None] | None = None,
) -> BoundaryMarkingPlan:
    r"""Validate declarations and render a marking pass without writing any file.

    Parameters
    ----------
    mesh : str or Path
        OBJ with a kind-qualified or legacy boundary sidecar.
    registry : CommandRegistry, optional
        Command evidence and grammar, injectable for offline tests.
    progress : callable, optional
        Receives one line at each stage of the preview (reading, matching and placing each
        entry, rendering), so a long preview on a fine mesh is not silent (FR-3478). The
        command line prints them through the console's own progress route.

    Returns
    -------
    BoundaryMarkingPlan
        Preview, input digests and staging destinations.

    Examples
    --------
    >>> from pathlib import Path
    >>> from tempfile import TemporaryDirectory
    >>> from pyflightstream.workspace import plan_mark_boundaries
    >>> from pyflightstream.workspace.sidecars import write_inventory
    >>> with TemporaryDirectory() as folder:
    ...     mesh = Path(folder) / "wing.obj"
    ...     _ = mesh.write_text("v 0 0 0\nv 1 0 0\nv 0 1 0\ng Wing\nf 1 2 3\n")
    ...     with write_inventory(mesh).open("a") as stream:
    ...         _ = stream.write('\nfs_build = "26.125"\n[import]\nunits = "METER"\n')
    ...         _ = stream.write("[trailing_edges]\nnone = true\n")
    ...     plan = plan_mark_boundaries(mesh)
    ...     print(plan.outputs[0].name, plan.work.exists())
    wing.fsm False
    """
    say = progress or _no_progress
    say(f"reading {Path(mesh).name} and its sidecar")
    inputs = _marking_inputs(mesh)
    _, sidecar, declarations, spec, _, _ = inputs
    routes = _node_routes(sidecar, declarations, spec)
    with marking_mesh(inputs[0], read_mesh_frame(sidecar)) as prepared:
        return _plan_mark_boundaries(inputs, routes, registry, prepared, say)


def _no_progress(line: str) -> None:
    """Take a progress line and say nothing."""


def _plan_mark_boundaries(
    inputs, routes, registry, prepared, say=_no_progress
) -> BoundaryMarkingPlan:
    """Render a preview from one validated input snapshot and node-route resolution."""
    source, sidecar, declarations, *_ = inputs
    work = _work_path(source)
    script = Script.for_marking(declarations.fs_build, registry)
    script.working_dir = str(work)
    script.emit("NEW_SIMULATION")
    declarations, pending, sets, nodes, inputs, steps, names, faces, trips = _emit_marking(
        script, prepared, inputs, work, routes, import_path=prepared.preview_path(work), say=say
    )
    # A raw FSI import creates its ports at row velocity during setup. Only
    # the standalone marking pass needs a nonzero value to save with the mesh.
    if declarations.ports:
        from pyflightstream.cases.workflows._geometry import _emit_port

        declarations = declarations.model_copy(
            update={
                "ports": tuple(p.model_copy(update={"velocity": 1.0}) for p in declarations.ports)
            }
        )
        for index, port in enumerate(declarations.ports, 1):
            if port.boundary not in names:
                raise InputArtifactError(
                    f"{sidecar}: [ports.{port.port}] lost {port.boundary!r} in a base merge. "
                    "Choose a boundary retained in the saved model."
                )
            _emit_port(None, script, port, index, names.index(port.boundary) + 1)
    if prepared.declared is not None:
        pending[str(prepared.preview_path(work))] = prepared.obj.read_bytes()
    say("rendering the marking script")
    emit = script.emit
    emit("SAVEAS", str(work / source.with_suffix(".fsm").name))
    emit("EXPORT_LOG", str(work / source.with_suffix(".mark.log").name))
    emit("CLOSE_FLIGHTSTREAM")
    plan = BoundaryMarkingPlan(
        source,
        sidecar,
        declarations,
        work,
        script.render(),
        pending,
        _awaiting(script),
        tuple(names),
        tuple(faces),
        sets,
        nodes,
        inputs,
        tuple(steps),
        tuple(trips),
    )
    _input_output_collisions(plan)
    return plan


def _mark_rims_26100(script, label, bound, *, source, spec, work, book, say=_no_progress):
    """Mark an entry on 26.100, one vertex file and one import per rim (FR-3470).

    The matched mid-points name mesh edges, which are split into rims and written as the
    vertices of each rim. A file that named two sides of a blunt trailing edge could mark the
    edges between them, so no file does, and those edges are kept (``cross_m``) for the
    read-back to prove that none was marked. An edge type other than STANDARD has no argument
    on this import, so that file is warned as not applicable and skipped.
    """
    inputs, pending, sets, steps = book
    index = _ObjEdges(source, spec.units)
    for entry in bound.sets:
        if entry.edge_type != "STANDARD":
            warn(
                f"{label}: {Path(str(entry.points_file)).name} states the edge type "
                f"{entry.edge_type}, and {VERTEX_IMPORT_ROUTE} on FlightStream "
                f"{script.version.canonical} takes no edge type, so the file is not applicable "
                "and its edges are not marked",
                NotApplicableWarning,
                stacklevel=2,
            )
            continue
        assert entry.points_file is not None
        path = Path(entry.points_file)
        inputs[str(path)] = file_sha256(path)
        say(f"{label}: splitting {len(entry.points_m)} edges into rims")
        rims, between = rim_edges(entry.points_m, source, spec.units)
        counts = []
        for rim in rims:
            vertices = _placed_rim(rim, index, spec, bound.tolerance)
            token = work / f"edges-{len(pending) + 1}.txt"
            mark_trailing_edge_vertices(script, node_file=str(token), vertices=vertices)
            body = script.pending_input_files[str(token)]
            pending[str(token)] = body.encode("utf-8") if isinstance(body, str) else body
            counts.append(len(vertices))
        # The edges between the rims belong to the entry, each on the family of its nearest edge.
        crossed = _placed_cross(rims, between, index, spec, bound.tolerance)
        say(f"{label}: placing {len(entry.points_m)} points through the import operations")
        points = _placed_points(entry.points_m, source, spec, bound.tolerance)
        sets.append(
            {
                "label": label,
                "type": entry.edge_type,
                "file": str(path),
                "points_m": points,
                "tolerance": bound.tolerance,
                "rim_vertices": tuple(counts),
                "cross_m": crossed,
            }
        )
        steps.append(
            f"{label}: {entry.edge_type}, {len(rims)} rim file(s) of {counts} vertices, "
            f"{len(points)} trailing-edge points"
        )


def _emit_bases(emit, mark, declarations, names, steps, *, build, entries, say=_no_progress):
    """Emit the trailing-edge entries (``entries``) and the base regions in the build's order."""
    regions = declarations.base_regions

    def rim(region):
        if region.trailing_edges == "auto":
            emit("SET_BASE_REGION_TRAILING_EDGES", regions.index(region) + 1)
        else:
            mark(region.family, region.trailing_edges, "base")

    def create(index, region):
        # The create states the model and the Cp, and saves both. The solver stops the script at
        # SET_BASE_REGION_CP <n> EMPIRICAL <cp> and at <n> AXISYMMETRIC <cp> on every build this
        # pass serves (26.100, then 26.124 to 26.127, FR-3740), so only a USER or CUSTOM base
        # gets the setter, in the <n> CUSTOM <cp> form that saves its value.
        emit("CREATE_NEW_BASE_REGION", names.index(region.family) + 1, region.model, region.cp)
        if region.model in ("USER", "CUSTOM"):
            emit("SET_BASE_REGION_CP", index, "CUSTOM", region.cp)

    def step(region):
        steps.append(
            f"base {region.family}: {region.model}, Cp {region.cp}, rim {region.trailing_edges}"
        )

    if build in CREATES_FIRST_BUILDS:
        say("base regions")
        _bases_before_the_imports(regions, rim, create, step, entries)
        return
    entries()
    say("base regions")
    if build in RIMS_FIRST_BUILDS:
        _bases_on_the_vertex_build(regions, rim, create, step)
        return
    for index, region in enumerate(regions, 1):
        create(index, region)
        rim(region)
        step(region)


def _bases_before_the_imports(regions, rim, create, step, entries):
    """Every base, then every entry and file rim, then every ``auto`` rim: 26.127's order.

    On that build a wake-edge import placed before the first CREATE_NEW_BASE_REGION is lost at
    the save (:data:`CREATES_FIRST_BUILDS`).
    """
    for index, region in enumerate(regions, 1):
        create(index, region)
        step(region)
    entries()
    for region in regions:
        if region.trailing_edges != "auto":
            rim(region)
    for region in regions:
        if region.trailing_edges == "auto":
            rim(region)


def _bases_on_the_vertex_build(regions, rim, create, step):
    """Every file rim, then every base, then every ``auto`` rim: the order measured on 26.100.

    A rim import between two CREATE_NEW_BASE_REGION lines leaves only the last base saved, and
    all seven of a six-blade wheel survive with every rim imported first. An ``auto`` rim names
    its base by number, so it follows the creates (two bases, two groups, measured). Which base
    gets SET_BASE_REGION_CP is the create's rule, the same on every build.
    """
    for region in regions:
        if region.trailing_edges != "auto":
            rim(region)
    for index, region in enumerate(regions, 1):
        create(index, region)
        step(region)
    for region in regions:
        if region.trailing_edges == "auto":
            rim(region)


def _emit_nodes(script, termination, explicit, *, source, spec, inputs, nodes, steps, declared):
    if any(entry.wake_termination_nodes == "auto" for entry in termination):
        script.emit("AUTO_DETECT_WAKE_TERMINATION_NODES")
        steps.append("autodetect wake-termination nodes once")
    if explicit and script.version.canonical == VERTEX_FILE_BUILD:
        warn(
            "explicit wake-termination nodes are not applicable on FlightStream "
            f"{script.version.canonical}, whose solver has no MARK_WAKE_TERMINATION_NODES; "
            f"the nodes of {', '.join(entry.label for entry in explicit)} are not marked",
            NotApplicableWarning,
            stacklevel=2,
        )
        explicit = []
    for entry in explicit:
        assert entry.wake_termination_nodes is not None
        path = Path(entry.wake_termination_nodes)
        inputs[str(path)] = file_sha256(path)
        bound_nodes = matched_wake_termination_nodes(
            WakeTerminationMarking(points_file=str(path), tolerance=entry.marking.tolerance),
            source,
            spec.units,
            declared=declared,
        )
        nodes[entry.label] = bound_nodes.nodes
        for node in bound_nodes.nodes:
            script.emit("SELECT_MESH_NODE", node)
        script.emit("MARK_WAKE_TERMINATION_NODES")
        steps.append(f"{entry.label}: {len(bound_nodes.nodes)} explicit termination nodes")


def _emit_merges(emit, declarations, names, faces, steps):
    for region in declarations.base_regions:
        if region.merge_into is None:
            continue
        base, parent = names.index(region.family), names.index(region.merge_into)
        lower, upper = sorted((base, parent))
        emit("SURFACE_COMBINE", 2, [base + 1, parent + 1])
        emit("SURFACE_RENAME", lower + 1, region.merge_into)
        names[lower] = region.merge_into
        faces[lower] += faces[upper]
        del names[upper], faces[upper]
        steps.append(f"merge {region.family} into {region.merge_into}: {faces[lower]} OBJ faces")


def _input_output_collisions(plan: BoundaryMarkingPlan) -> None:
    inputs = {Path(name).resolve() for name in plan.inputs}
    for output in plan.outputs:
        if output.resolve() in inputs:
            raise InputArtifactError(
                f"{output}: a marking output is also an input; rename the input"
            )


def refuse_mark_boundaries(plan: BoundaryMarkingPlan, *, overwrite: bool) -> None:
    r"""Refuse unverified markings, stale inputs and an unapproved replacement before execution.

    Parameters
    ----------
    plan : BoundaryMarkingPlan
        Preview whose evidence, inputs and output paths are checked.
    overwrite : bool
        Whether replacement of an existing saved simulation is allowed.

    Raises
    ------
    InputArtifactError
        Evidence is missing, an input changed or output replacement is refused.

    Examples
    --------
    >>> from pathlib import Path
    >>> from tempfile import TemporaryDirectory
    >>> from pyflightstream._errors import InputArtifactError
    >>> from pyflightstream.workspace import plan_mark_boundaries, refuse_mark_boundaries
    >>> from pyflightstream.workspace.sidecars import write_inventory
    >>> with TemporaryDirectory() as folder:
    ...     mesh = Path(folder) / "wing.obj"
    ...     _ = mesh.write_text("v 0 0 0\nv 1 0 0\nv 0 1 0\ng Wing\nf 1 2 3\n")
    ...     with write_inventory(mesh).open("a") as stream:
    ...         _ = stream.write('\nfs_build = "26.125"\n[import]\nunits = "METER"\n')
    ...         _ = stream.write("[trailing_edges]\nnone = true\n")
    ...     plan = plan_mark_boundaries(mesh)
    ...     refuse_mark_boundaries(plan, overwrite=False)
    ...     _ = plan.outputs[0].write_text("")
    ...     try:
    ...         refuse_mark_boundaries(plan, overwrite=False)
    ...     except InputArtifactError as error:
    ...         print(str(error).endswith("pass overwrite=True (CLI: --overwrite) to replace it"))
    True
    """
    _input_output_collisions(plan)
    if plan.awaiting_evidence:
        raise InputArtifactError(
            f"{plan.declarations.fs_build}: awaiting_evidence: {', '.join(plan.awaiting_evidence)}"
        )
    if plan.outputs[0].exists() and not overwrite:
        raise InputArtifactError(
            f"{plan.outputs[0]} exists; pass overwrite=True (CLI: --overwrite) to replace it"
        )
    for name, digest in plan.inputs.items():
        if not Path(name).is_file() or file_sha256(Path(name)) != digest:
            raise InputArtifactError(f"{name} changed; run pyfs-mesh mark-boundaries again")


def _check_trip_counts(trips: tuple[dict[str, Any], ...], log: str) -> None:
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


def _read_back(plan: BoundaryMarkingPlan, saved: Path) -> dict[str, Any]:
    assert plan.declarations.fs_build is not None
    if boundary_names(saved) != plan.names:
        raise BoundaryMarkingError(f"{saved}: saved boundary names differ from {plan.names}")
    verdict = saved_wake_edge_verdict(
        plan.sets, saved.parent, [saved.name], plan.declarations.fs_build
    )
    if verdict is not None:
        raise BoundaryMarkingError(verdict[1])
    groups = saved_trailing_edge_groups(saved)
    expected = sum(count for _, count in plan.group_spans())
    cross: dict[str, int] | None = None
    if plan.declarations.fs_build == VERTEX_FILE_BUILD:
        cross = _cross_edges(plan, saved)
    if len(groups) != expected:
        raise BoundaryMarkingError(
            f"{saved}: {len(groups)} trailing-edge groups, expected {expected}"
        )
    termination = saved_termination_count(saved)
    required = len({node for values in plan.nodes.values() for node in values})
    if termination < required:
        raise BoundaryMarkingError(
            f"{saved}: {termination} termination nodes, expected at least {required}"
        )
    if termination == 0 and any(
        entry.wake_termination_nodes == "auto" for entry in termination_entries(plan.declarations)
    ):
        print(
            "warning: the autodetect marked no wake-termination node: "
            "no trailing-edge end meets another surface on this mesh"
        )
    bases = saved_base_regions(saved)
    expected_bases = tuple(
        # Measured on 26.100: a USER and a CUSTOM base both save as model 0 once the Cp setter ran.
        (r.family, r.cp, {"USER": 0, "CUSTOM": 0, "EMPIRICAL": 1, "AXISYMMETRIC": 2}[r.model])
        for r in plan.declarations.base_regions
    )
    if len(bases) != len(expected_bases) or any(
        actual[0] != expected[0]
        or actual[2] != expected[2]
        or not math.isclose(actual[1], expected[1], rel_tol=1e-6, abs_tol=1e-9)
        for actual, expected in zip(bases, expected_bases, strict=False)
    ):
        raise BoundaryMarkingError(f"{saved}: saved base regions differ from {expected_bases}")
    record = {
        "boundaries": plan.names,
        "boundary_faces": plan.faces,
        "groups": groups,
        "termination_nodes": termination,
        "base_regions": bases,
        "entries": [
            dict(
                label=entry.label,
                type=entry.marking.edge_type,
                group=plan.group_of(index, groups),
                termination=entry.wake_termination_nodes,
                explicit_nodes=plan.nodes.get(entry.label, ()),
            )
            for index, entry in enumerate(plan.declarations.trailing_edges)
        ],
        "steps": plan.steps,
    }
    if cross is not None:
        record["cross_edges"] = cross
    return record


def _cross_edges(plan: BoundaryMarkingPlan, saved: Path) -> dict[str, int]:
    """Prove that no saved trailing edge joins two rims of one blunt entry (FR-3470)."""
    counts = saved_cross_edges(plan.sets, saved)
    found = {label: number for label, number in counts.items() if number}
    if found:
        raise BoundaryMarkingError(
            f"{saved}: the saved simulation marks trailing edges that join two rims of one "
            f"entry ({', '.join(f'{label}: {number}' for label, number in found.items())}); "
            "the vertex files name one rim each, so the solver marked edges no file names"
        )
    return {entry["label"]: counts.get(entry["label"], 0) for entry in plan.sets}


def apply_mark_boundaries(
    plan: BoundaryMarkingPlan,
    *,
    runner: Callable,
    overwrite: bool = False,
    package_version: str = "unknown",
) -> dict[str, Any]:
    r"""Run once and admit all five outputs only after saved-state checks succeed.

    Parameters
    ----------
    plan : BoundaryMarkingPlan
        Validated preview to execute.
    runner : callable
        Higher-layer execution callback taking script and working directory.
    overwrite : bool
        Whether to replace an existing saved simulation. With the FSM absent the other
        outputs are replaced regardless, each warned by name.
    package_version : str
        Package version recorded with the solver outcome.

    Returns
    -------
    dict
        The promoted marking record.

    Raises
    ------
    BoundaryMarkingError
        Execution fails or the saved state does not match the declarations.

    Examples
    --------
    Running needs a licensed solver behind ``runner``. Offline, a runner that
    reports a failure shows the contract: nothing is promoted and the error
    names the staging directory to inspect.

    >>> from pathlib import Path
    >>> from tempfile import TemporaryDirectory
    >>> from types import SimpleNamespace
    >>> from pyflightstream.workspace import (
    ...     BoundaryMarkingError,
    ...     apply_mark_boundaries,
    ...     plan_mark_boundaries,
    ... )
    >>> from pyflightstream.workspace.sidecars import write_inventory
    >>> def unlicensed(script, working_directory):
    ...     return SimpleNamespace(log="", failed=True, diagnosis="no licence")
    >>> with TemporaryDirectory() as folder:
    ...     mesh = Path(folder) / "wing.obj"
    ...     _ = mesh.write_text("v 0 0 0\nv 1 0 0\nv 0 1 0\ng Wing\nf 1 2 3\n")
    ...     with write_inventory(mesh).open("a") as stream:
    ...         _ = stream.write('\nfs_build = "26.125"\n[import]\nunits = "METER"\n')
    ...         _ = stream.write("[trailing_edges]\nnone = true\n")
    ...     plan = plan_mark_boundaries(mesh)
    ...     try:
    ...         apply_mark_boundaries(plan, runner=unlicensed)
    ...     except BoundaryMarkingError as error:
    ...         print(str(error).split(";")[0])
    ...     print(plan.outputs[0].exists())
    mark-boundaries failed: no licence
    False
    """
    refuse_mark_boundaries(plan, overwrite=overwrite)
    assert plan.declarations.fs_build is not None
    plan.work.mkdir()
    script = plan.work / plan.mesh.with_suffix(".mark.txt").name
    _textio.write_text(script, plan.script)
    for name, body in plan.pending.items():
        Path(name).write_bytes(body)
    try:
        outcome = runner(script, plan.work)
    except Exception as error:
        raise BoundaryMarkingError(
            f"mark-boundaries runner failed: {error}; inspect {plan.work}"
        ) from error
    log = plan.work / plan.mesh.with_suffix(".mark.log").name
    if not log.is_file():
        _textio.write_text(log, outcome.log)
    if outcome.failed:
        raise BoundaryMarkingError(
            f"mark-boundaries failed: {outcome.diagnosis}; inspect {plan.work}"
        )
    found = PRINTED_BUILD.search(outcome.log)
    if found is None or found.group(1) != resolve(plan.declarations.fs_build).build:
        raise BoundaryMarkingError(
            f"{outcome.executable}: saved pass did not report the requested build "
            f"{plan.declarations.fs_build}; nothing promoted; inspect {plan.work}"
        )
    saved = plan.work / plan.outputs[0].name
    try:
        staged_trips = getattr(plan, "trips", ())
        if staged_trips:
            _check_trip_counts(staged_trips, log.read_text(encoding="utf-8", errors="replace"))
        summary = _read_back(plan, saved)
        refuse_mark_boundaries(plan, overwrite=overwrite)
    except (OSError, ValueError, PyflightstreamError) as error:
        raise BoundaryMarkingError(
            f"read-back failed: {error}; nothing promoted; inspect {plan.work}"
        ) from error
    beside = _existing_beside(plan, overwrite=overwrite)
    try:
        record = _publish_record(plan, outcome, summary, package_version)
    except OSError as error:
        raise BoundaryMarkingError(
            f"publication failed: {error}; nothing promoted; inspect {plan.work}"
        ) from error
    _warn_replaced(plan, beside)
    return record


def _existing_beside(plan: BoundaryMarkingPlan, *, overwrite: bool) -> list[Path]:
    """Return the outputs other than the FSM that exist with no ``overwrite`` to replace them."""
    return [] if overwrite else [path for path in plan.outputs[1:] if path.exists()]


def _warn_replaced(plan: BoundaryMarkingPlan, replaced: list[Path]) -> None:
    """Warn of each file a marking replaced with its FSM absent, which needs no ``overwrite``."""
    if replaced:
        warn(
            f"mark-boundaries replaced {', '.join(path.name for path in replaced)} beside "
            f"{plan.outputs[0].name}: only an existing FSM requires overwrite (CLI: --overwrite), "
            "and these files were left by an earlier marking or named alike. To keep one, move "
            "it before marking; pass overwrite to replace them with no warning.",
            PyflightstreamWarning,
            stacklevel=3,
        )


def _publish_record(plan, outcome, summary, package_version):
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


def _rim_base(role: str, label: str, obj_family: dict[str, str]) -> str | None:
    """Return the OBJ family whose edge order a rim takes: a base region's own, never an entry's.

    Trailing-edge entries and base regions are separate namespaces, so an entry that shares a
    base family's name still marks in the order of its points file.
    """
    return obj_family.get(label) if role == "base" else None


def _shown(key: tuple[str, str], keys: list[tuple[str, str]]) -> str:
    """Name a declaration by its label, with its role when another declaration shares the label."""
    role, label = key
    if sum(1 for _, other in keys if other == label) > 1:
        return f"{role.replace('_', ' ')} {label}"
    return label


def _warn_shared_edges(declared, autos, source, unit) -> None:
    """Warn, never refuse, where two declarations name the same mesh edges (R1-MARK-005).

    ``declared`` holds each file entry's mid-points in metres and its tolerance by (role, label),
    the role being ``trailing_edge`` or ``base``; ``autos`` the (label, OBJ family) of each base
    region whose rim is ``auto``, whose edges are
    those its faces share with another family. A saved edge belongs to one trailing-edge group:
    a 26.127 wheel that declared each blade rim twice saved one group per blade, not two, so one
    of the two declarations loses the edges and the read-back reports them missing.
    """
    import numpy
    from scipy.spatial import cKDTree

    from pyflightstream.workspace._mark_rims import _obj_edges
    from pyflightstream.workspace.wake_edges import DEFAULT_TOLERANCE

    named = {key: (pts, tol) for key, (pts, tol) in declared.items() if len(pts)}
    if autos:
        owners: dict[tuple[float, ...], set[str]] = {}
        exact: dict[tuple[float, ...], tuple[float, ...]] = {}
        for family, mid in _obj_edges(source, unit):
            key = tuple(round(value, 9) for value in mid)
            owners.setdefault(key, set()).add(family)
            exact[key] = mid
        for label, family in autos:
            rim = [exact[key] for key, held in owners.items() if family in held and len(held) > 1]
            if rim:
                named.setdefault(("base", label), (rim, DEFAULT_TOLERANCE))
    labels = list(named)
    for i, first in enumerate(labels):
        points, tolerance = named[first]
        for second in labels[i + 1 :]:
            others, other_tolerance = named[second]
            near = cKDTree(numpy.asarray(others, dtype=float).reshape(-1, 3))
            hits = near.query_ball_point(
                numpy.asarray(points, dtype=float).reshape(-1, 3), max(tolerance, other_tolerance)
            )
            shared = sum(1 for hit in hits if hit)
            if shared:
                warn(
                    f"{_shown(first, labels)} and {_shown(second, labels)} name the same "
                    f"{shared} trailing-edge edges. A saved "
                    "edge belongs to one trailing-edge group, so one of the two keeps them and "
                    "the read-back finds the other's edges missing; declare each edge once "
                    "(one entry, or the base region's rim).",
                    PyflightstreamWarning,
                    stacklevel=2,
                )


def _mark_file_runs(script, label, bound, *, source, spec, work, base, book, say=_no_progress):
    """Import an entry's points file, one connected run at a time on RIM_GROUP_BUILDS.

    ``base`` is the base family when the entry is that base region's rim, whose runs 26.127
    takes in its own order (:func:`rim_runs`). ``book`` is (inputs, pending, sets, steps).
    """
    inputs, pending, sets, steps = book
    entry = bound.sets[0]
    assert entry.points_file is not None
    path = Path(entry.points_file)
    inputs[str(path)] = file_sha256(path)
    say(f"{label}: placing {len(entry.points_m)} points through the import operations")
    points = _placed_points(entry.points_m, source, spec, bound.tolerance)
    runs: list[Any] = [entry.points_m]
    reordered = False
    if script.version.canonical in RIM_GROUP_BUILDS:
        runs = rim_runs(entry.points_m, source, spec.units, base_family=base)
        reordered = base is not None
    for number, run in enumerate(runs, 1):
        stem = f"edges-{len(sets) + 1}" + (f"-{number}" if len(runs) > 1 else "")
        token = work / f"{stem}.txt"
        placed = (
            points
            if len(runs) == 1 and not reordered
            else _placed_points(run, source, spec, bound.tolerance)
        )
        helpers.mark_wake_edges(
            script,
            edge_type=entry.edge_type,
            tolerance=bound.tolerance,
            units="METER",
            node_file=str(token),
            midpoints=placed,
        )
        body = script.pending_input_files[str(token)]
        pending[str(token)] = body.encode("utf-8") if isinstance(body, str) else body
    sets.append(
        {
            "label": label,
            "type": entry.edge_type,
            "file": str(path),
            "points_m": points,
            "tolerance": bound.tolerance,
            **({"groups": len(runs)} if len(runs) > 1 else {}),
        }
    )
    rims = f" in {len(runs)} rim imports" if len(runs) > 1 else ""
    steps.append(f"{label}: {entry.edge_type}, {len(points)} trailing-edge points{rims}")


def _emit_trip_edges(script: Script, file: str, tolerance: float, points) -> bytes:
    """Send metre midpoints only, one comma-separated edge per line (FSM-27.060 p. 341)."""
    body = "".join(",".join(map(plain_decimal, point)) + "\n" for point in points)
    if not Path(file).is_absolute():
        # The raw coupled route stages point-folder inputs through the run script.
        script.park_input_file(file, body)
    script.emit("IMPORT_TRIP_EDGES_FROM_FILE", tolerance, "MIDPOINT", file)
    return body.encode("ascii")


def _emit_marking(script, prepared, snapshot, work, routes, *, import_path, say=_no_progress):
    """Emit from a fresh copy of the inventory at each import, including FSI iterations."""
    original, sidecar, declarations, spec, names, faces = snapshot
    names, faces = list(names), list(faces)
    source, declared = prepared.obj, prepared.declared
    termination, explicit = routes
    pending: dict[str, bytes] = {}
    sets: list[dict[str, Any]] = []
    nodes: dict[str, tuple[int, ...]] = {}
    inputs = {str(original): file_sha256(original), str(sidecar): file_sha256(sidecar)}
    steps: list[str] = []

    if declarations.transition_trips:
        bound_trips = []
        for trip in declarations.transition_trips:
            file = Path(trip.points_file)
            if not file.is_file():
                raise InputArtifactError(f"{sidecar}: transition_trips.{trip.label} needs {file}.")
            inputs[trip.points_file] = file_sha256(file)
            points = _matched_trip_points(trip, source, spec.units, declared)
            bound_trips.append(
                trip.model_copy(update={"points_m": tuple(map(tuple, points.tolist()))})
            )
        declarations = declarations.model_copy(update={"transition_trips": tuple(bound_trips)})

    emit = script.emit
    emit("IMPORT", spec.units, "OBJ", str(import_path), clear=True)
    before = tuple(names)
    _import_operations(script, spec, names, faces)
    source_families = [region.family for region in declarations.base_regions]
    declarations = _renamed_declarations(declarations, before, names)
    obj_family = dict(
        zip((r.family for r in declarations.base_regions), source_families, strict=True)
    )
    script.declare_existing(boundaries={name: i for i, name in enumerate(names, 1)})
    emit("SET_SIMULATION_LENGTH_UNITS", "METER")
    claims: dict[tuple[str, str], tuple[Any, float]] = {}

    def mark(label: str, marking: Any, role: str = "trailing_edge") -> None:
        if marking.route == "detect":
            if marking.sweep_angle_deg is not None:
                emit("SET_TRAILING_EDGE_SWEEP_ANGLE", marking.sweep_angle_deg)
            if marking.bluntness_angle_deg is not None:
                emit("SET_TRAILING_EDGE_BLUNTNESS_ANGLE", marking.bluntness_angle_deg)
            if marking.detect_surfaces:
                indices = [names.index(name) + 1 for name in marking.detect_surfaces]
                emit("DETECT_TRAILING_EDGES_BY_SURFACE", len(indices), indices)
            else:
                helpers.detect_every_boundary(script, "trailing_edges")
            steps.append(f"{label}: STANDARD detected trailing edges")
            return
        say(f"{label}: matching the points file to mesh edges")
        bound = matched_trailing_edge_sets(marking, source, spec.units, declared=declared)
        claims[(role, label)] = (
            [point for found in bound.sets for point in found.points_m],
            bound.tolerance,
        )
        if script.version.canonical == VERTEX_FILE_BUILD:
            _mark_rims_26100(
                script,
                label,
                bound,
                source=source,
                spec=spec,
                work=work,
                book=(inputs, pending, sets, steps),
                say=say,
            )
            return
        # A base region's rim is written in the order 26.127 keeps every edge of (rim_runs),
        # read from the OBJ by the base's family there, before any rename of the import.
        base = _rim_base(role, label, obj_family)
        _mark_file_runs(
            script,
            label,
            bound,
            source=source,
            spec=spec,
            work=work,
            base=base,
            book=(inputs, pending, sets, steps),
            say=say,
        )

    def entries() -> None:
        for entry in declarations.trailing_edges:
            mark(entry.label, entry.marking)

    _emit_bases(
        emit,
        mark,
        declarations,
        names,
        steps,
        build=script.version.canonical,
        entries=entries,
        say=say,
    )
    autos = [
        (region.family, family)
        for region, family in zip(declarations.base_regions, source_families, strict=True)
        if region.trailing_edges == "auto"
    ]
    _warn_shared_edges(claims, autos, source, spec.units)
    say("wake-termination nodes and merges")
    _emit_nodes(
        script,
        termination,
        explicit,
        source=source,
        spec=spec,
        inputs=inputs,
        nodes=nodes,
        steps=steps,
        declared=declared,
    )
    trips = []
    for number, trip in enumerate(declarations.transition_trips, 1):
        placed = _placed_points(trip.points_m, source, spec, trip.tolerance)
        token = str(work / f"trip-{number}.txt")
        pending[token] = _emit_trip_edges(script, token, trip.tolerance, placed)
        trips.append(
            {
                "label": trip.label,
                "sha256": inputs[trip.points_file],
                "points": len(placed),
                "tolerance": trip.tolerance,
            }
        )
        steps.append(f"{trip.label}: {len(placed)} transition trip points")
    _emit_merges(emit, declarations, names, faces, steps)
    return declarations, pending, sets, nodes, inputs, steps, names, faces, trips


def _bind_fsi_marking(case):
    """Bind strict D2 inputs and inject D3 emission without a reverse layer import."""
    from functools import partial

    source, sidecar, declarations, spec, names, _ = _marking_inputs(case.geometry)
    _node_routes(sidecar, declarations, spec)
    if (
        declarations.transition_trips
        and case.fs_build
        and resolve(case.fs_build) != resolve(declarations.fs_build)
    ):
        raise InputArtifactError(
            f"{sidecar}: transition_trips requires FlightStream 27.060. "
            f"Change FS_BUILD {case.fs_build} to match the mesh."
        )
    if declarations.ports:
        after = list(names)
        for op in spec.operations:
            if op.op == "rename" and op.surface in after:
                after[after.index(op.surface)] = op.to
        ports = _renamed_declarations(declarations, names, after).ports
        case = case.model_copy(update={"solver": case.solver._with_ports(ports)})
    case = case.model_copy(
        update={
            "inventory": tuple(names),
            "inventory_source": "sidecar",
            "boundaries_file": str(sidecar),
            "mesh_import": spec,
        }
    )
    case._fsi_geometry_emitter = partial(_emit_fsi_marking, source)
    return case


def _emit_fsi_marking(source, imported_mesh, script):
    """Reload declarations at each import and read the planner's verified command gate.

    A marking command documented and not verified on the row's build is warned,
    naming the commands and the build, and emitted (FR-3404): the build's
    database has not judged it, which a probe on that build settles; a command
    the build does not have is still refused by the emitter.
    """
    inputs = _marking_inputs(source)
    source, sidecar, declarations, spec, _, _ = inputs
    routes = _node_routes(sidecar, declarations, spec)
    if resolve(declarations.fs_build) != script.version:
        raise InputArtifactError(f"{sidecar}: FSI fs_build must match the row build")
    # The marking phase is scoped to the import; the ordinary solver phase guard resumes.
    with marking_mesh(source, read_mesh_frame(sidecar)) as prepared:
        preview = _plan_mark_boundaries(inputs, routes, script.registry, prepared)
        if preview.awaiting_evidence:
            warn(
                f"{sidecar.name}: the FSI boundary marking emits "
                f"{', '.join(preview.awaiting_evidence)}, documented and not verified on "
                f"FlightStream {script.version.canonical} in the command database; no probe on "
                "that build has judged them yet.",
                PyflightstreamWarning,
                stacklevel=2,
            )
        target = prepared.fsi_path(Path(imported_mesh), script.park_input_file)
        with helpers.marking_import(script):
            _emit_marking(script, prepared, inputs, Path("."), routes, import_path=target)
