"""Bounded workspace adapter for the existing structural driver.

No new structural model lives here. Native deformation validity remains a
separate gate; this adapter fixes configuration, ordering and callback wiring.

THE PIECES A COUPLED ROUTE CALLS (FSI-1), each usable on its own
so the rotor route and the fixed-wing route wire the same facts once:

* :func:`fsi_workflow_refusal`, which workflows accept FSI;
* :func:`aeroelastic_surface_ids`, the boundary ID the solver stores, which
  the Aeroelastic toolbox matches against and which is not the tree
  position for an OBJ import;
* :func:`structural_node_layout`, the nodes placed inside the blade and
  refused when one is not;
* :func:`patch_structural_node_frame`, the node-block frame field a scripted
  import cannot set;
* :func:`aeroelastic_rbf_type`, the morphing kernel a beam line needs;
* :func:`aeroelastic_post_script`, :func:`emit_steady_aeroelastic_analysis`
  and :func:`steady_aeroelastic_finished`, when an export shows the
  deformation and how a steady coupled run is waited for;
* :func:`direct_morphing_refusal`, where the solver's direct mesh morphing
  (FR-341, route C, ``morphing = "direct"`` in the FSI input) is refused.

THE ROUTES: :func:`wire_fixed_wing_fsi` couples a fixed wing on
``steady`` and ``unsteady`` (FSI-G), :func:`wire_quasi_steady_sector_fsi`
the blade of a ``qsteady_rotor`` periodic sector (steady, the blade held
still, the structure turning at the speed the free stream turns), and
:func:`wire_workspace_fsi` the rotor's blades on ``unsteady_rotor``, accepted
and warned with :data:`FSI_ROTOR_IN_DEBUG`; all three stage and emit through one helper.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path, PurePath
from types import MappingProxyType
from typing import Any

from pyflightstream._errors import PyflightstreamWarning, warn
from pyflightstream._fsm import MeshReadError, boundary_ids, saved_surface_section_count
from pyflightstream.commands import CommandRegistry, Status
from pyflightstream.fsi.calibration import FRAME_COMPENSATION_SETTING
from pyflightstream.fsi.config import (
    DIRECT_NODE_TYPES,
    MAPPED_MORPHING,
    SOLVER_FRAME_COMPENSATION_BUILDS,
    FsiConfig,
)
from pyflightstream.fsi.errors import FsiInputError
from pyflightstream.fsi.loads import SectionFamily, SectionFamilyMap
from pyflightstream.fsi.nodes import NodeOrderingMap, generate_node_layout, render_node_file
from pyflightstream.fsi.sections import warn_of_contours_off_the_mesh_cut
from pyflightstream.fsi.state import (
    BEFORE_CALL_SURFACE_FILE,
    LOADS_FILE,
    QUASI_STEADY_ROTOR_FILE,
)
from pyflightstream.script import Script
from pyflightstream.versions import FsVersion, known_versions
from pyflightstream.versions import resolve as resolve_version

from . import CampaignConfigError, RotorBlock, SimCase

__all__ = [
    "BEAM_LINE_RBF_TYPE",
    "BEFORE_CALL_SURFACE_FILE",
    "CALLBACK_FILE",
    "DEFORMED_SURFACE_FILE",
    "DIRECT_MORPHING_COMMAND",
    "DIRECT_MORPHING_NODES",
    "DIRECT_MORPHING_WORKFLOWS",
    "FAMILY_FILE",
    "FIXED_WING_WORKFLOWS",
    "FSI_ON_A_SAVED_FILE",
    "FSI_ROTOR_IN_DEBUG",
    "FSI_WITH_SYMMETRY_COPIES",
    "FSI_WORKFLOW_STATE",
    "IMPORT_BOUNDARY_ID_OFFSET",
    "NODES_FILE",
    "POST_FILE",
    "QUASI_STEADY_WORKFLOW",
    "SAVED_SECTIONS_FAMILY",
    "SAVED_SIMULATION_SUFFIX",
    "STEADY_AEROELASTIC_COMPLETION",
    "STEADY_AEROELASTIC_ITERATIONS",
    "aeroelastic_post",
    "aeroelastic_post_script",
    "aeroelastic_rbf_type",
    "aeroelastic_surface_ids",
    "blade_mesh_frame",
    "direct_morphing_refusal",
    "emit_aeroelastic_rbf_type",
    "emit_steady_aeroelastic_analysis",
    "frame_compensation_skip",
    "fsi_workflow_refusal",
    "is_steady_aeroelastic_script",
    "patch_structural_node_frame",
    "quasi_steady_fsi_config",
    "refuse_lines_after_steady_analysis",
    "reopen_coupling",
    "saved_callback_command",
    "steady_aeroelastic_finished",
    "structural_node_layout",
    "validate_workspace_fsi",
    "wire_fixed_wing_fsi",
    "wire_quasi_steady_sector_fsi",
    "wire_workspace_fsi",
]

NODES_FILE = "fsi_nodes.csv"
FAMILY_FILE = "fsi_family_map.json"
POST_FILE = "fsi_post.txt"
CALLBACK_FILE = "fsi_callback.py"

#: Supported FSI workflows and their refusal reasons. Every workflow
#: is named with the state it is in: None accepts FSI, a sentence is the
#: refusal. A workflow absent from the table accepts no FSI.
#:
#: ``steady`` and ``unsteady`` (no rotor motion): ACCEPTED, the fixed-wing
#: structural route (FSI-G, :func:`wire_fixed_wing_fsi`),
#: required because fixed-wing coupling is the basic FSI case.
#:
#: ``unsteady_rotor``: ACCEPTED and warned (FR-3404). The coupling block is
#: emitted before ``START_SOLVER`` (:func:`wire_workspace_fsi`) and the plan
#: warns with :data:`FSI_ROTOR_IN_DEBUG`: on 26.124 the morph of a mapped
#: rotating blade is applied to the blade at its imported azimuth and replaces
#: the rotation instead of composing with it (RPT-093, "aeroelastic coupling on
#: 26.124", 2026-09-29, section 3; the same on 26.125 in RPT-155).
#:
#: ``qsteady_rotor``: ACCEPTED on a periodic SECTOR, the route of the FSI
#: study's test 2 (the blade static, the rotation in the free stream, the
#: structure's centrifugal load at that speed): :func:`wire_quasi_steady_sector_fsi`,
#: whose structural solve applies the centrifugal loads. The WHEEL stays
#: refused by its builder: several clockings averaged are not the state of
#: one structure.
#:
#: The warning a coupled ``unsteady_rotor`` row is planned with (FR-3404): the
#: measured solver behaviour that the coupled loads of the row carry.
FSI_ROTOR_IN_DEBUG = (
    "the solver applies the aeroelastic morph of a rotating blade to the blade at its "
    "imported azimuth, where it replaces the rotation instead of composing with it "
    "(measured on 26.124 and 26.125, reported to the vendor), so the coupled loads of "
    "this row are not yet those of the deformed rotating blade."
)

#: THE GEOMETRY SUFFIX OF A SAVED SIMULATION (FR-3408). An ``unsteady_rotor``
#: row couples on one: :func:`aeroelastic_surface_ids` reads each boundary's ID
#: from the head line of its record in the file's mesh block, and
#: :func:`wire_workspace_fsi` reads how many surface sections the file carries
#: (:func:`pyflightstream._fsm.saved_surface_section_count`), which stand ahead
#: of the row's own in the loads export, and warns with
#: :data:`FSI_ON_A_SAVED_FILE`.
SAVED_SIMULATION_SUFFIX = ".fsm"

#: The warning a coupled ``unsteady_rotor`` row on a saved simulation is
#: planned with (FR-3408): what a fresh import would have proved and the
#: saved file only states.
FSI_ON_A_SAVED_FILE = (
    "the coupled blade's boundary ID and the section order the structural program reads "
    "are taken from the saved file (the ID on its boundary record; its own surface sections "
    "ahead of the row's), not proved by a fresh mesh import."
)

#: The warning a coupled ``unsteady_rotor`` row with symmetry copies is planned
#: with (FR-3408). The blade the row names is coupled in its own rotating frame
#: and its copies are left to the solver's symmetry. How the solver treats the
#: copies of a coupled blade is not measured: a hand-built run of a propeller
#: sector (one blade, six periodic copies) diverged after the first
#: non-zero structural call on two of its routes, measured on 26.126 only and
#: not reproduced on another build.
FSI_WITH_SYMMETRY_COPIES = (
    "the blade the row names is coupled in its own rotating frame and its copies are left to "
    "the solver's symmetry; how the solver treats the copies of a coupled blade is not "
    "measured (a run of this kind diverged after the first non-zero structural call on "
    "26.126), so the copies may not carry the deformation."
)
FSI_WORKFLOW_STATE: Mapping[str, str | None] = MappingProxyType(
    {
        "unsteady_rotor": None,
        "steady": None,
        "unsteady": None,
        "qsteady_rotor": None,
    }
)

#: The workflow whose FSI is the quasi-steady sector's.
QUASI_STEADY_WORKFLOW = "qsteady_rotor"

#: The workflows whose FSI is the fixed wing's (FSI-G): nothing turns, the
#: structure is one clamped wing, and its dynamic load is its own weight.
FIXED_WING_WORKFLOWS: tuple[str, ...] = ("steady", "unsteady")


#: THE DIRECT MESH MORPHING COMMAND AND ITS NODE TYPE (FR-341, route C). On a
#: quasi-steady sector, and on an unsteady rotor blade (FR-3404), it replaces
#: the structural-node import: the solver lists
#: the blade's surface vertices in the frame the command names and morphs each
#: by the displacement written for it. RIGID lists the undeformed vertices at
#: every call, and on build 26.125 two coupling cycles moved the surface by
#: exactly the totals written, one case measured (RPT-155, "direct aeroelastic
#: morphing on 26.125", 2026-10-05: arm Q4, maximum error 5e-16 m); DEFLECTED did
#: not keep them (arm Q3: from the second cycle on the solver applied what was
#: written to the surface already deflected). ``morphing = "direct_deflected"``
#: emits DEFLECTED (FR-3404), its structural program writes each call's
#: increment, and the plan warns (:func:`validate_workspace_fsi`).
DIRECT_MORPHING_COMMAND = "SET_DIRECT_AEROELASTIC_MESH_MORPHING"
DIRECT_MORPHING_NODES = "RIGID"

#: The workflows a row may choose direct morphing on (FR-341, FR-3404): the
#: rotor blade's, a quasi-steady sector or the unsteady march.
DIRECT_MORPHING_WORKFLOWS: tuple[str, ...] = (QUASI_STEADY_WORKFLOW, "unsteady_rotor")


def _warn_of_an_rbf_blade(case: SimCase, version: str | FsVersion) -> None:
    """Warn that an RBF-morphed turning blade is placed at its import azimuth.

    The default route (RBF mesh morphing of the mapped structural nodes) on an
    ``unsteady_rotor`` row is emitted as always. On 26.127 and 27.060 the solver places the morphed
    blade at its import azimuth once a non-zero field is written, and Direct DEFLECTED with
    the solver-frame compensation (FR-3415, named by its setting) is the
    route that keeps the blade in place deformed by the beam. A warning, never a refusal.
    """
    if case.fsi is None or case.fsi.morphing != MAPPED_MORPHING:
        return
    build = resolve_version(version).canonical
    if build not in ("26.127", "27.060"):
        return
    warn(
        f"case {case.sim_id!r}: the aeroelastic RBF morphing of a turning blade on {build} "
        "places the morphed blade at its import azimuth once a non-zero field is written; "
        'Direct DEFLECTED (morphing = "direct_deflected") with the solver-frame compensation '
        f"({FRAME_COMPENSATION_SETTING} = true in [config] of the FSI input) is "
        "the route that keeps the blade in place, deformed by the beam. The "
        "row is emitted as stated.",
        PyflightstreamWarning,
        stacklevel=3,
    )


def frame_compensation_skip(
    cfg: FsiConfig | None,
    *,
    workflow: str,
    version: str | FsVersion,
    rpm: float | None = None,
) -> str | None:
    """Return why a requested solver-frame compensation is skipped on a row, or None.

    FR-3415: :attr:`FsiConfig.solver_frame_compensation` applies to an
    ``unsteady_rotor`` row with a Direct route, on a build of
    :data:`~pyflightstream.fsi.config.SOLVER_FRAME_COMPENSATION_BUILDS`, on a
    rotor turning about +X (positive ``rpm``; ``None`` is not judged). Elsewhere
    it does not apply: the plan warns with this reason and stages it off, so the
    field is written uncompensated. Never a refusal.

    Parameters
    ----------
    cfg : FsiConfig or None
        The row's structure; None or the compensation off returns None.
    workflow : str
        The row's workflow.
    version : str or FsVersion
        The build the row's script is written for.
    rpm : float, optional
        The rotor's signed speed.

    Returns
    -------
    str or None
        The reason, worded to follow ``"<setting> is skipped: "``, or None.
    """
    if cfg is None or not cfg.solver_frame_compensation:
        return None
    if workflow != "unsteady_rotor":
        return f"it applies to unsteady_rotor rows and this row runs {workflow}"
    canonical = resolve_version(version).canonical
    if canonical not in SOLVER_FRAME_COMPENSATION_BUILDS:
        return (
            f"the solver frames it compensates were measured on "
            f"{', '.join(SOLVER_FRAME_COMPENSATION_BUILDS)} and this row runs {canonical}"
        )
    if cfg.morphing not in DIRECT_NODE_TYPES:
        return (
            "it does not apply to RBF morphing (the structural nodes), only to the Direct "
            'routes (morphing = "direct" or "direct_deflected")'
        )
    if rpm is not None and rpm < 0:
        return (
            "the solver frames were measured on a rotor turning about +X and this one turns "
            "about -X"
        )
    return None


def _warn_of_a_skipped_frame_compensation(
    case: SimCase, *, workflow: str, version: str | FsVersion, rpm: float | None = None
) -> None:
    """Warn once where the row's solver-frame compensation does not apply (FR-3415)."""
    reason = frame_compensation_skip(case.fsi, workflow=workflow, version=version, rpm=rpm)
    if reason is None:
        return
    warn(
        f"case {case.sim_id!r}: {FRAME_COMPENSATION_SETTING} = true in [config] of the FSI "
        f"input is skipped: {reason}. The field is written uncompensated.",
        PyflightstreamWarning,
        stacklevel=3,
    )


def _warn_of_an_unverified_direct_morphing(case: SimCase, version: str | FsVersion) -> None:
    """Warn where the direct route is unverified, on the build or with DEFLECTED nodes."""
    if case.fsi is None or case.fsi.morphing not in DIRECT_NODE_TYPES:
        return
    if DIRECT_NODE_TYPES[case.fsi.morphing] == "DEFLECTED":
        warn(
            f"case {case.sim_id!r}: {DIRECT_MORPHING_COMMAND} with DEFLECTED nodes is emitted "
            "and not verified: on 26.125 the solver applied what was written to the surface "
            "already deflected (RPT-155, arm Q3), so the structural program writes each "
            "call's increment over the total it wrote before; no run has confirmed the totals.",
            PyflightstreamWarning,
            stacklevel=3,
        )
    entry = CommandRegistry.load().commands.get(DIRECT_MORPHING_COMMAND)
    if entry is None:
        return
    resolved = resolve_version(version)
    evidence = entry.evidence_in(resolved)
    if evidence is None or evidence.record.status is Status.VERIFIED:
        return
    warn(
        f"case {case.sim_id!r}: {DIRECT_MORPHING_COMMAND} is documented and not verified on "
        f"FlightStream {resolved.canonical} in the command database; it is emitted, and no "
        "probe on that build has judged it yet.",
        PyflightstreamWarning,
        stacklevel=3,
    )


def direct_morphing_refusal(
    case: SimCase, *, workflow: str, version: str | FsVersion
) -> str | None:
    """Return why a row's direct mesh morphing is refused, or None (FR-678).

    Direct morphing couples a rotor blade: a ``qsteady_rotor`` row (whose
    builder accepts FSI on a periodic sector alone) or an ``unsteady_rotor``
    row (FR-3404, planned with the warning of :data:`FSI_ROTOR_IN_DEBUG`), on
    a build whose command database records :data:`DIRECT_MORPHING_COMMAND`;
    where the database records it and not verified, the plan warns and emits
    it (:func:`validate_workspace_fsi`). The fixed wing couples through its
    structural nodes. A build without the command cannot write it, so that
    alone is refused.

    Parameters
    ----------
    case : SimCase
        The case; ``case.fsi.morphing`` states the route.
    workflow : str
        The row's workflow.
    version : str or FsVersion
        The FlightStream version the script is built for.

    Returns
    -------
    str or None
        The refusal, naming the remedy; None when the row does not choose
        direct morphing, or chooses it where it is offered.
    """
    if case.fsi is None or case.fsi.morphing not in DIRECT_NODE_TYPES:
        return None
    if workflow not in DIRECT_MORPHING_WORKFLOWS:
        return (
            f"direct morphing (morphing = 'direct' in the FSI input) couples a rotor blade "
            f"({' or '.join(DIRECT_MORPHING_WORKFLOWS)}), and the row runs {workflow}. Leave "
            "morphing out to couple through the structural nodes, or run the blade as a "
            "qsteady_rotor sector."
        )
    registry = CommandRegistry.load()
    view = registry.for_version(version)
    if DIRECT_MORPHING_COMMAND in view:
        return None
    builds = [
        known.canonical
        for known in known_versions()
        if DIRECT_MORPHING_COMMAND in registry.for_version(known)
    ]
    return (
        f"direct morphing (morphing = 'direct' in the FSI input) needs a FlightStream build "
        f"that runs {DIRECT_MORPHING_COMMAND}, and {view.version.canonical} does not. "
        f"Plan the row on {' or '.join(builds) or 'a build that records it'}, or leave "
        "morphing out to couple through the structural nodes."
    )


def fsi_workflow_refusal(workflow: str) -> str | None:
    """Return why FSI is refused on a workflow, or None.

    Parameters
    ----------
    workflow : str
        The workflow name :func:`pyflightstream.cases.workflows.select_workflow`
        returned.

    Returns
    -------
    str or None
        The refusal's reason, from :data:`FSI_WORKFLOW_STATE`; None when
        the workflow accepts FSI (``steady`` and ``unsteady``, the fixed
        wing; ``qsteady_rotor``, whose builder accepts it on a sector
        only; ``unsteady_rotor``, planned with the warning
        :data:`FSI_ROTOR_IN_DEBUG`). A workflow outside the package's is
        refused.
    """
    if workflow in FSI_WORKFLOW_STATE:
        return FSI_WORKFLOW_STATE[workflow]
    return (
        f"FSI is wired only through the package's workflows ({', '.join(FSI_WORKFLOW_STATE)}); "
        f"{workflow!r} is not one of them."
    )


#: THE BOUNDARY ID OF A FRESH IMPORT, as the solver numbers it (FSI-1).
#: A saved simulation's ``$MESH$`` block opens each boundary record with the
#: boundary's ID, and the ID is what a motion's boundary list and the
#: Aeroelastic toolbox's surface list hold. A script cites a boundary by its
#: position in the geometry tree; ``SET_MOTION_BOUNDARIES`` is converted to
#: the ID by the solver, ``ASSIGN_AEROELASTIC_SURFACES`` is stored as written
#: and matched against the ID. The committed 26.124 evidence is a mapped-blade
#: probe (RPT-093, "aeroelastic coupling on 26.124", 2026-09-29, section 2: every
#: OBJ case measured numbers its first boundary 2, an STL import 1; the earlier
#: census of 3825 saved simulations is not in a committed report):
#: an OBJ import numbers its boundaries from 2 (``2:Blade1;3:S;4:N``), an STL
#: import from 1. The ID is the position AS THE IMPORT NUMBERED IT plus this
#: offset. A surface list holding the position of an OBJ blade points at a
#: boundary that does not exist and maps 0 vertices, in silence.
#:
#: AFTER ``DELETE_SURFACES`` THE SURVIVORS KEEP THEIR ID (26.124 and 26.125, OBJ
#: and STL; the dated record is
#: ``tests/tier1_offline/fixtures/pfs2119_016_delete_surfaces_ids_2026-10-16.md``):
#: nothing is renumbered, so the ID is NOT the tree position after the deletion
#: plus the offset. It is the boundary's position in the inventory the geometry
#: OPENED with (its saved mesh boundary head lines, by name) plus the offset,
#: which is how :func:`aeroelastic_surface_ids` resolves it.
IMPORT_BOUNDARY_ID_OFFSET: Mapping[str, int] = MappingProxyType({".obj": 1, ".stl": 0})


def aeroelastic_surface_ids(
    case: SimCase, script: Script, boundaries: Sequence[int | str], *, context: str
) -> list[int]:
    """Return the solver's boundary IDs of the cited boundaries (FSI-1).

    The Aeroelastic toolbox stores ``ASSIGN_AEROELASTIC_SURFACES`` as
    written and maps the surfaces whose boundary ID matches, so it must
    be handed the ID the solver gives the boundary, which is the ID the
    same boundary's motion holds (:data:`IMPORT_BOUNDARY_ID_OFFSET`).

    Parameters
    ----------
    case : SimCase
        The case; its geometry's suffix names the import route.
    script : Script
        The script the geometry was imported into, with its boundary
        inventory declared.
    boundaries : sequence of int or str
        Boundary labels or 1-based tree positions.
    context : str
        Names the citing location in error messages.

    Returns
    -------
    list of int
        One boundary ID per cited boundary, in the order given.

    Raises
    ------
    CampaignConfigError
        If the geometry is neither a fresh import whose numbering was
        measured nor a saved simulation whose mesh block states the IDs
        (FR-3408: read from each boundary record's head line), or a cited
        boundary's name is not one the opened inventory holds exactly once
        where the ID is looked up by name (after ``delete_surfaces``, or in a
        saved simulation), rather than guessing the ID.
    """
    suffix = PurePath(str(case.geometry)).suffix.lower() if case.geometry is not None else ""
    offset = IMPORT_BOUNDARY_ID_OFFSET.get(suffix)
    saved = _saved_boundary_ids(case) if suffix == SAVED_SIMULATION_SUFFIX else None
    if saved is not None:
        return _ids_in_a_saved_file(case, script, boundaries, saved, context=context)
    if offset is None:
        raise CampaignConfigError(
            f"case {case.sim_id!r}: {context} needs the solver's boundary ID, and how the "
            f"solver numbers the boundaries of {suffix or 'this geometry'} is not measured "
            f"(measured: {', '.join(IMPORT_BOUNDARY_ID_OFFSET)} imports). A wrong ID maps "
            "no surface, in silence, so it is not guessed."
        )
    if not case.solver.delete_surfaces:
        return [script.resolve_boundary(value, context=context) + offset for value in boundaries]
    return _ids_after_a_deletion(case, script, boundaries, offset, context=context)


def _saved_boundary_ids(case: SimCase) -> dict[str, int] | None:
    """Return the boundary IDs a saved simulation's mesh block states, None where unreadable."""
    try:
        return boundary_ids(str(case.geometry))
    except MeshReadError:
        return None


def _ids_in_a_saved_file(
    case: SimCase,
    script: Script,
    boundaries: Sequence[int | str],
    saved: Mapping[str, int],
    *,
    context: str,
) -> list[int]:
    """Return the IDs of boundaries cited on a saved simulation, from its own records (FR-3408).

    The file states each boundary's ID on the head line of its record, so the
    ID is looked up by the boundary's NAME, found from its position in the tree
    as the script left it, and a name the file does not hold exactly once is
    not guessed.
    """
    by_position = {
        position: name for name, position in script.entities.labels("boundaries").items()
    }
    ids: list[int] = []
    for value in boundaries:
        name = by_position.get(script.resolve_boundary(value, context=context))
        if name is None or name not in saved:
            raise CampaignConfigError(
                f"case {case.sim_id!r}: {context} cites boundary {value!r}, and the saved "
                f"simulation {PurePath(str(case.geometry)).name} does not hold its name exactly "
                "once, so the ID the solver gives it is not known. Name each surface once in "
                "the geometry."
            )
        ids.append(saved[name])
    return ids


def _ids_after_a_deletion(
    case: SimCase,
    script: Script,
    boundaries: Sequence[int | str],
    offset: int,
    *,
    context: str,
) -> list[int]:
    """Return the IDs of boundaries cited after ``delete_surfaces``, from the opened inventory.

    The survivors of a deletion keep the ID the import gave them (the record named above, 26.124 and
    26.125, OBJ and STL, renamed non-first blades included), so the ID of a boundary is its
    position in the inventory the geometry OPENED with, by NAME, plus the import offset. Its
    tree position after the deletion is not the ID. A citation by position is read against the
    tree as the deletion left it, to find the name, and the name is then looked up in the
    opened inventory, where it must stand exactly once.

    The assign and morph step after a deletion was not part of that measurement: this maps
    the IDs and claims nothing of what the solver then does with them.
    """
    from pyflightstream.cases.setup_surfaces import the_model_inventory

    opened = the_model_inventory(script)
    current = script.entities.labels("boundaries")
    by_position = {position: name for name, position in current.items()}
    ids: list[int] = []
    for value in boundaries:
        position = script.resolve_boundary(value, context=context)
        name = by_position.get(position)
        if name is None or opened.count(name) != 1:
            raise CampaignConfigError(
                f"case {case.sim_id!r}: {context} cites boundary {value!r} after delete_surfaces, "
                f"and the inventory the geometry opened with ({', '.join(opened) or 'none'}) does "
                "not hold its name exactly once, so the ID the solver kept for it is not known. "
                "Name each surface once in the geometry."
            )
        ids.append(opened.index(name) + 1 + offset)
    return ids


def _warn_of_contours_off_the_mesh(
    case: SimCase,
    cfg: FsiConfig,
    blade: str,
    *,
    origin: Sequence[float] = (0.0, 0.0, 0.0),
    script: Script | None = None,
) -> None:
    """Warn where blade one's section contours, as placed, lie off its cut of the mesh (FR-3417).

    Judged for a configuration that carries its sections (``section_contours_m``) on a
    row importing an OBJ that holds the blade's group, blade one being where the
    contours are placed (:func:`pyflightstream.fsi.sections.warn_of_contours_off_the_mesh_cut`).
    The OBJ is read in the unit its ``[import]`` states, taken to metres, about the
    hub the blades' frames sit on (:func:`blade_mesh_frame`); a row that moves the mesh
    before the solve (``ROTATE``, ``TRANSLATE`` or an import operation other than
    ``rename``) is not judged, since the file no longer holds the blade where the solver
    has it. Nothing is refused.
    """
    import numpy as np

    from pyflightstream._mesh import obj_group_surface

    path = Path(str(case.geometry)) if case.geometry is not None else None
    if cfg.blade.section_contours_m is None or path is None or path.suffix.lower() != ".obj":
        return
    frame = blade_mesh_frame(case, [blade], origin=origin, script=script)
    factor = frame["metres_per_unit"]
    if factor is None or frame["moves_mesh"]:
        return
    try:
        vertices, faces = obj_group_surface(path, frame["groups"][blade])
    except (OSError, ValueError):
        return
    warn_of_contours_off_the_mesh_cut(
        cfg,
        vertices * factor - np.asarray(frame["hub_m"], dtype=float),
        faces,
        where=f"case {case.sim_id!r} blade {blade}",
    )


def blade_mesh_frame(
    case: SimCase,
    blades: Sequence[str],
    *,
    origin: Sequence[float] = (0.0, 0.0, 0.0),
    script: Script | None = None,
) -> dict[str, Any]:
    """Return how a row's mesh file holds its coupled blades, in metres about the hub.

    The facts the plan's contour check (FR-3417) and the post placement check
    (FR-3416) read the imported mesh by, resolved once: ``metres_per_unit``,
    the factor taking the unit the import states (``[import] units``) to
    metres, None where it names no length; ``hub_m``, the hub the blades'
    rotating frames sit on: where ``script`` placed the first blade's frame,
    taken from the simulation's length unit to metres (a flat row's
    ``ROTOR_ORIGIN`` moves it off the rotor block's origin), else ``origin``;
    ``moves_mesh``, whether the row
    moves the mesh before the solve (``ROTATE``, ``TRANSLATE``, or an import
    operation other than ``rename``), so the file no longer holds the blade
    where the solver has it; and ``groups``, each blade's name in the file,
    before the import's renames.

    Parameters
    ----------
    case : SimCase
        The coupled row.
    blades : sequence of str
        The blade names the solver sees.
    origin : sequence of float, optional
        The rotor's origin [m], the hub where ``script`` placed no blade frame.
    script : Script, optional
        The row's built script, whose placed blade frame gives the hub.

    Returns
    -------
    dict
        ``metres_per_unit``, ``hub_m``, ``moves_mesh`` and ``groups``.
    """
    from pyflightstream._lengths import scale

    hub = [float(value) for value in origin]
    if script is not None and blades:
        index = script.entities.labels("frames").get(f"blade_axis:{blades[0]}")
        placement = script.frame_placements.get(index) if isinstance(index, int) else None
        unit = script.simulation_length_unit
        metres = scale(unit, "METER") if unit else 1.0
        if placement is not None and placement.origin is not None and metres is not None:
            hub = [float(value) * metres for value in placement.origin]
    units = getattr(case.mesh_import, "units", None)
    operations = getattr(case.mesh_import, "operations", None) or ()
    moved = any(
        str(case.variables.get(key, "")).strip() not in ("", "-") for key in ("ROTATE", "TRANSLATE")
    ) or any(operation.op != "rename" for operation in operations)
    groups: dict[str, str] = {}
    for blade in blades:
        group = blade
        for operation in reversed(operations):
            if operation.op == "rename" and operation.to == group and operation.surface:
                group = operation.surface
        groups[blade] = group
    return {
        "metres_per_unit": scale(str(units), "METER") if units else None,
        "hub_m": hub,
        "moves_mesh": moved,
        "groups": groups,
    }


def structural_node_layout(cfg: FsiConfig) -> NodeOrderingMap:
    """Return the structural node layout, refused when a node is not inside the blade.

    The rule: the structural nodes sit inside the
    component. With the blade's sections in the configuration
    (``BladeProperties.section_contours_m``), the nodes are placed on
    each section's camber line and a node outside its section, or
    inside it by less than max(0.1 % of chord, 10 % of local thickness), is
    refused naming it (:func:`pyflightstream.fsi.nodes.generate_node_layout`).
    Without them, the configuration states offsets and no geometry, and
    the layout is the offset layout, unchecked: the geometry the check
    needs is the configuration's sections, and the imported mesh is not
    read here.

    Parameters
    ----------
    cfg : FsiConfig
        The structural configuration.

    Returns
    -------
    NodeOrderingMap
        The node layout of :func:`pyflightstream.fsi.nodes.generate_node_layout`.

    Raises
    ------
    CampaignConfigError
        Naming the node, when one is not inside its section.
    """
    try:
        return generate_node_layout(cfg)
    except FsiInputError as refused:
        raise CampaignConfigError(f"FSI structural nodes: {refused}") from refused


#: THE MORPHING KERNEL OF A BEAM LINE (FSI-1). The package's structural nodes
#: are a beam line: three nodes per station along the span. On 26.124 (RPT-093,
#: "aeroelastic coupling on 26.124", 2026-09-29, section 7), against an imposed
#: bend of a wing driven through one beam line, MULTI_QUADRATIC delivered the
#: bend to within 0.0029 m at the leading edge (tip 0.4007 to 0.4066 for 0.4);
#: WENDLAND_C2 delivered 64 % of it at the leading edge and 1.4 % at the
#: trailing edge, a nose-up shear of up to 14 deg, and the coupled run diverged
#: within about three steps. One beam-line layout was measured.
BEAM_LINE_RBF_TYPE = "MULTI_QUADRATIC"


def aeroelastic_rbf_type(case: SimCase) -> str:
    """Return the morphing kernel a coupled row emits: the row's, else the beam line's.

    Parameters
    ----------
    case : SimCase
        The case; a setup stating ``aeroelastic_rbf_type`` is kept.

    Returns
    -------
    str
        The ``AEROELASTIC_RBF_TYPE`` value: the row's own, or
        :data:`BEAM_LINE_RBF_TYPE` for the package's beam-line nodes.
    """
    stated = case.solver.aeroelastic_rbf_type
    return stated if stated is not None else BEAM_LINE_RBF_TYPE


def emit_aeroelastic_rbf_type(case: SimCase, script: Script) -> None:
    """Emit the beam-line kernel unless the row's setup already emitted its own.

    Parameters
    ----------
    case : SimCase
        The case; its solver settings say whether the setup emitted a kernel of its own.
    script : Script
        The script being built.
    """
    if case.solver.aeroelastic_rbf_type is None:
        script.emit("AEROELASTIC_RBF_TYPE", aeroelastic_rbf_type(case))


#: THE NODE-BLOCK FRAME FIELD (FSI-1). ``IMPORT_AEROELASTIC_STRUCTURAL_NODES``
#: ignores its frame argument on 26.124 (RPT-093, "aeroelastic coupling on
#: 26.124", 2026-09-29, section 1): eight scripted variants (order, index,
#: toggle, frame) all stored 1 (Reference) in the structural coordinate-system
#: field of the node block of the saved ``$AEROELASTIC$`` block, the line after
#: the working directory and the execution command (``1,0,0,<nodes>,1``). That
#: report shows a GUI-chosen frame surviving a scripted OPEN; a one-field patch
#: of the saved text kept through OPEN, initialisation and the run was a
#: licensed probe whose report is not committed.
_AEROELASTIC_START = b"$AEROELASTIC_START$"
_NODE_BLOCK_LINE = 5  # lines after the start marker: header, flags, directory, command
_NODE_BLOCK = re.compile(rb"(\d+),(\d+),(\d+),(\d+),(\d+)")


def patch_structural_node_frame(saved: bytes, frame_index: int, *, node_count: int) -> bytes:
    """Return a saved simulation with its structural nodes in another frame.

    Only field 1 of the node-block line changes; every other byte is
    kept. The route that needs a moving node frame saves the built
    simulation, patches it here and opens the patched file; a node set
    in Reference never needs it.

    Parameters
    ----------
    saved : bytes
        The saved simulation (``.fsm``) as written by ``SAVEAS``.
    frame_index : int
        The 1-based index of the frame in the simulation's frame table,
        the index the script cites it by.
    node_count : int
        The number of structural nodes imported; field 4 of the line
        must state it, so a line that is not the node block is never
        patched.

    Returns
    -------
    bytes
        The patched file.

    Raises
    ------
    CampaignConfigError
        If the file has no single ``$AEROELASTIC$`` block, or the line
        where the node block sits does not have its shape or its count.
    """
    if isinstance(frame_index, bool) or not isinstance(frame_index, int):
        raise CampaignConfigError(f"a frame index is an integer; got {frame_index!r}.")
    if frame_index < 1:
        raise CampaignConfigError(f"a frame index is 1-based; got {frame_index}.")
    if saved.count(_AEROELASTIC_START) != 1:
        raise CampaignConfigError(
            f"the saved simulation holds {saved.count(_AEROELASTIC_START)} aeroelastic "
            "blocks; the node frame is patched in exactly one."
        )
    position = saved.index(_AEROELASTIC_START)
    try:
        for _ in range(_NODE_BLOCK_LINE):
            position = saved.index(b"\n", position) + 1
        end = saved.index(b"\n", position)
    except ValueError:
        raise CampaignConfigError(
            "the saved simulation's aeroelastic block is truncated before its node block line; "
            "nothing is patched."
        ) from None
    line = saved[position:end].rstrip(b"\r")
    match = _NODE_BLOCK.fullmatch(line)
    if match is None or int(match.group(4)) != node_count:
        raise CampaignConfigError(
            f"the line where the aeroelastic node block sits reads {line!r}, not "
            f"'<frame>,0,0,{node_count},1'; nothing is patched in a line that is not the "
            "node block."
        )
    return saved[:position] + str(frame_index).encode("ascii") + saved[position + match.end(1) :]


#: THE COMPLETION LINE OF A STEADY COUPLED RUN (FSI-1). In a script
#: ``EXECUTE_AEROELASTIC_ANALYSIS`` returns at once: a line after it runs at
#: solver iteration 0 while the analysis goes on, a ``CLOSE_FLIGHTSTREAM``
#: after it ends the analysis, and with neither the process never exits by
#: itself. The analysis prints this line when it ends (RPT-093, "aeroelastic
#: coupling on 26.124", 2026-09-29, section 8: the run is complete once the
#: console prints it); the recorded steady replay of GOAL-033 ends the same way.
#: The executor recognizes this marker on either stdout or stderr and retains
#: those channels separately in its execution result.
STEADY_AEROELASTIC_COMPLETION = "Aeroelastic solver run time"


def aeroelastic_post(
    version: str | FsVersion,
    *,
    surface_exports: Sequence[tuple[str, Sequence[object]]] = (),
    exports: Callable[[Script], None] | None = None,
    updates: Callable[[Script], None] | None = None,
) -> Script:
    """Build the aeroelastic post-processing script, as a script.

    :func:`aeroelastic_post_script` renders it; this is the same script
    before rendering, for a caller that needs what its exports recorded
    (the Tecplot surfaces a steady coupled run writes from its VTK).

    Parameters
    ----------
    version : str
        The FlightStream version the script is built for.
    surface_exports : sequence of (command, arguments)
        As :func:`aeroelastic_post_script` takes them.
    exports : callable, optional
        Emits the row's own exports into the script, after the loads the
        structural program reads and the surface exports: a steady coupled
        run's whole export block, which no line of the run's script may
        follow ``EXECUTE_AEROELASTIC_ANALYSIS`` to write. It exports only:
        the sections are updated and their loads computed once, here, before
        any export, and every other update those exports read is emitted by
        ``updates``.
    updates : callable, optional
        Emits the updates the row's exports read beyond the sections and
        their loads (the probe points), after those two and before the first
        export: every update is an analysis command, which the library's
        phase order refuses after an export (a library rule, not a measured
        solver fact; in the L1 runs a coupled row with the default exports
        updated the sections a second time after this script's loads export
        and did not build).

    Returns
    -------
    Script
        The post-processing script.
    """
    post = Script(version)
    post.emit("UPDATE_ALL_SURFACE_SECTIONS")
    post.emit("COMPUTE_SURFACE_SECTIONAL_LOADS", "NEWTONS")
    if updates is not None:
        updates(post)
    post.emit("EXPORT_SURFACE_SECTIONAL_LOADS", LOADS_FILE)
    for command, arguments in surface_exports:
        post.emit(command, *arguments)
    if exports is not None:
        exports(post)
    return post


def aeroelastic_post_script(
    version: str | FsVersion,
    *,
    surface_exports: Sequence[tuple[str, Sequence[object]]] = (),
    exports: Callable[[Script], None] | None = None,
    updates: Callable[[Script], None] | None = None,
) -> str:
    """Render the aeroelastic post-processing script.

    The solver runs it after every aerodynamic solve of a coupled run:
    in unsteady twice per step, before the structural call and after
    the morph that call returns; in steady after every coupling
    iteration, the last one included. So it is where an export that
    must show the deformation belongs, and the only place a steady
    coupled run can be observed: each pass writes the same file names,
    so the file left on disk after a step (unsteady) or after the
    analysis (steady) is the one written after the structural call.

    The sectional loads the structural program reads come first, so the
    call reads the loads of the solve that preceded it.

    Parameters
    ----------
    version : str
        The FlightStream version the script is built for.
    surface_exports : sequence of (command, arguments)
        The surface exports that must show the deformation, emitted in
        the order given after the loads (a Tecplot or VTK surface
        export: those write the solver's morphed vertices, where a
        triangulation export and ``SAVEAS`` keep the reference ones).
    exports : callable, optional
        The row's own exports, as :func:`aeroelastic_post` takes them.
    updates : callable, optional
        The updates those exports read, as :func:`aeroelastic_post` takes them.

    Returns
    -------
    str
        The script text.
    """
    return aeroelastic_post(
        version, surface_exports=surface_exports, exports=exports, updates=updates
    ).render()


def emit_steady_aeroelastic_analysis(script: Script) -> None:
    """Emit ``EXECUTE_AEROELASTIC_ANALYSIS`` as the script's last line.

    Nothing may follow it: an export after it runs before the analysis
    has iterated and a ``CLOSE_FLIGHTSTREAM`` after it ends the
    analysis (:data:`STEADY_AEROELASTIC_COMPLETION`). The exports belong
    in :func:`aeroelastic_post_script`, and the process that ran the
    script is stopped by its runner once
    :func:`steady_aeroelastic_finished` reads the completion line.
    :func:`refuse_lines_after_steady_analysis` holds the order on the
    finished script.

    Parameters
    ----------
    script : Script
        The steady coupled script, at its end.
    """
    script.emit("EXECUTE_AEROELASTIC_ANALYSIS")


def refuse_lines_after_steady_analysis(rendered: str) -> None:
    """Refuse a steady coupled script with any command after its analysis.

    Parameters
    ----------
    rendered : str
        The rendered script text.

    Raises
    ------
    CampaignConfigError
        If ``EXECUTE_AEROELASTIC_ANALYSIS`` is absent, or any command
        follows it, naming the first.
    """
    lines = [
        line.strip()
        for line in rendered.splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]
    if "EXECUTE_AEROELASTIC_ANALYSIS" not in lines:
        raise CampaignConfigError("a steady coupled script must run EXECUTE_AEROELASTIC_ANALYSIS.")
    after = lines[lines.index("EXECUTE_AEROELASTIC_ANALYSIS") + 1 :]
    if after:
        raise CampaignConfigError(
            f"{after[0]!r} follows EXECUTE_AEROELASTIC_ANALYSIS. The analysis returns at "
            "once, so that line would run before it iterates (an export of the rigid "
            "surface) or end it (CLOSE_FLIGHTSTREAM); exports belong in the aeroelastic "
            "post-processing script."
        )


def steady_aeroelastic_finished(native_output: str) -> bool:
    """Whether a steady coupled run's output shows its analysis finished.

    Parameters
    ----------
    native_output : str
        What the solver process printed so far.

    Returns
    -------
    bool
        True when the output carries :data:`STEADY_AEROELASTIC_COMPLETION`.
    """
    return STEADY_AEROELASTIC_COMPLETION in native_output


def is_steady_aeroelastic_script(rendered: str) -> bool:
    """Whether a rendered script is a steady coupled run's: its last command is the analysis.

    The run layer asks it of the script it launches: such a process never
    exits by itself (:data:`STEADY_AEROELASTIC_COMPLETION`), so it is waited
    on until the solver prints the completion line and then stopped.
    Comment lines and blank lines are not commands.

    Parameters
    ----------
    rendered : str
        The rendered script text.

    Returns
    -------
    bool
        True when the script's last command is ``EXECUTE_AEROELASTIC_ANALYSIS``.
    """
    lines = [
        line.strip()
        for line in rendered.splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]
    return bool(lines) and lines[-1] == "EXECUTE_AEROELASTIC_ANALYSIS"


def _check_output_attachment(case: SimCase) -> None:
    """Refuse unmeasured material attachment and warn about fixed surface taps."""
    if case.pproc is None:
        return

    def inspect(value: object, location: str) -> None:
        if isinstance(value, dict):
            if value.get("attach") == "body":
                raise CampaignConfigError(
                    f"{location}: attach='body' on an FSI row requires measured moving "
                    "station frames; use attach='space' until the licensed frame probes pass."
                )
            for name, child in value.items():
                inspect(child, f"{location}.{name}")
        elif isinstance(value, list):
            for index, child in enumerate(value):
                inspect(child, f"{location}[{index}]")

    inspect(case.pproc.model_dump(), "pproc")
    if case.pproc.surface_probes:
        warn(
            "Surface taps on an FSI row remain at their declared spatial locations; "
            "they do not follow material points as the surface deforms.",
            PyflightstreamWarning,
            stacklevel=2,
        )


# No pair works: the solver loses the coupling when it reopens the saved run (RPT-085).
_MEASURED_CONTINUATIONS: frozenset[tuple[str, str]] = frozenset()


def _check_continuation_route(build: str, route: str, *, licensed_probe: bool = False) -> None:
    """Reserve the unmeasured route for the licensed comparison harness."""
    if not licensed_probe and (build, route) not in _MEASURED_CONTINUATIONS:
        raise CampaignConfigError(
            f"Coupled continuation is refused on {build} with {route}: when FlightStream reopens "
            "a coupled simulation it loses the coupling data. Measured on 26.127 and 27.060: with "
            "a Direct route the mesh points become zero and the run aborts; with RBF the run "
            "marches but the structure receives no load. Remove RESTART and run from the start."
        )


def saved_callback_command(case: SimCase, saved: str) -> str:
    """Check the inherited mapping before opening a saved rotor simulation.

    Parameters
    ----------
    case : SimCase
        Rotor row with its structural configuration.
    saved : str
        Path of the simulation collected at the end of the previous march.

    Returns
    -------
    str
        Structural command stored by the stopped solver.

    Raises
    ------
    CampaignConfigError
        The coupling is inactive, the mapping or units differ, or the step
        counter names an absent interpreter.
    """
    from pyflightstream._fsm import saved_coupling, saved_length_unit, saved_solver_actions

    from ._unsteady_actions import UNSTEADY_COUNTER_ACTION

    assert case.fsi is not None
    block = saved_coupling(saved)
    if not block or not block.enabled or not block.mapped:
        raise CampaignConfigError(
            "The saved simulation holds no active coupling. Run from the start."
        )
    if block.route != case.fsi.morphing:
        raise CampaignConfigError(
            f"The saved simulation uses {block.route} and the row uses {case.fsi.morphing}. "
            "Restore the original morphing route or run from the start."
        )
    if saved_length_unit(saved) != "METER":
        raise CampaignConfigError("FSI requires METER. Restore the original saved simulation.")
    for name, command, kind in saved_solver_actions(saved) or ():
        if name == UNSTEADY_COUNTER_ACTION and kind == "COMMAND_LINE":
            command = command.strip()
            if not command:
                raise CampaignConfigError("Restore the saved step counter command.")
            executable = Path(
                command.split('"', 2)[1] if command.startswith('"') else command.split()[0]
            )
            if executable.is_absolute() and not executable.is_file():
                raise CampaignConfigError(
                    f"The saved step counter needs {executable}. Restore that interpreter "
                    "or remove RESTART and run from the start."
                )
    return block.command


def reopen_coupling(case: SimCase, script: Script, saved: str, interpreter: str) -> None:
    """Inherit the saved mapping and change only a stale callback command.

    Parameters
    ----------
    case : SimCase
        Rotor row with its structural configuration.
    script : Script
        Script that just reopened the simulation with solver state enabled.
    saved : str
        Path of the simulation just opened.
    interpreter : str
        Executable path for the structural program on this machine.
    """
    assert case.fsi is not None
    _check_continuation_route(script.version.canonical, case.fsi.morphing)
    original = saved_callback_command(case, saved)
    command = f'"{interpreter}" "{CALLBACK_FILE}"'
    if original != command:
        script.emit("SET_AEROELASTIC_STRUCTURAL_EXECUTION_COMMAND", command)


def validate_workspace_fsi(
    case: SimCase,
    script: Script,
    *,
    workflow: str,
    continuation: bool,
) -> None:
    """Refuse cases whose initial state cannot establish the coupling ordering.

    The workflow is judged first (:func:`fsi_workflow_refusal`), so a row
    FSI is refused on hears why before any other check.

    Parameters
    ----------
    case : SimCase
        The case; ``case.fsi`` states the FSI input.
    script : Script
        The script built so far.
    workflow : str
        The row's workflow, judged first by :func:`fsi_workflow_refusal`.
    continuation : bool
        Whether the point continues a stopped run.

    Raises
    ------
    CampaignConfigError
        If the workflow is refused for FSI, the continuation lacks a measured
        build and morphing route, the script carries raw
        commands or custom flags, the mesh is not freshly imported (a saved simulation couples
        on ``unsteady_rotor``, FR-3408), the sections include symmetry copies, the blades rely on
        symmetry copies off ``unsteady_rotor`` and ``qsteady_rotor`` (an ``unsteady_rotor`` row
        with copies couples the blade it names and is warned, FR-3408), or the rotor speed is not
        positive.
    """
    if case.fsi is None:
        return
    _check_output_attachment(case)
    _refuse_the_workflow(case, workflow, script.version)
    _refuse_a_wing_mismatch(case, workflow)
    if continuation and workflow != "unsteady_rotor":
        raise CampaignConfigError(
            "Fixed-wing and quasi-steady FSI continuation requires proved compatible "
            "structural state and section order. Remove RESTART and run from the start."
        )
    if continuation:
        _check_continuation_route(script.version.canonical, case.fsi.morphing)
    if workflow == "unsteady_rotor" and case.fsi.omega_rad_per_s <= 0:
        raise CampaignConfigError(
            "Workspace FSI requires positive omega; zero-speed coupling is unsupported."
        )
    suffix = PurePath(str(case.geometry)).suffix.lower() if case.geometry is not None else ""
    # FR-3408: A SAVED SIMULATION COUPLES ON unsteady_rotor, its boundary IDs and
    # section order read from the file and warned (wire_workspace_fsi).
    saved_rotor = workflow == "unsteady_rotor" and suffix == SAVED_SIMULATION_SUFFIX
    if not saved_rotor and suffix not in {".obj", ".stl"}:
        raise CampaignConfigError(
            "Workspace FSI requires a fresh mesh import: inherited saved-FSM section order "
            "has no proof. Export an inspected mesh and provide its boundary sidecar."
        )
    if script.simulation_length_unit != "METER":
        raise CampaignConfigError(
            "Workspace FSI structural nodes currently require METER; other native node units "
            "have not been measured."
        )
    if case.raw_commands or case.flags or str(case.variables.get("RAW", "")).strip():
        raise CampaignConfigError(
            "Workspace FSI cannot prove section/frame order with raw commands or custom flags."
        )
    # A QUASI-STEADY SECTOR IS PERIODIC BY DEFINITION: one blade meshed, the
    # others its images. Its structure is the meshed blade alone, so the copies
    # are refused where they would reach the structure, in the sections below.
    _couple_or_refuse_the_copies(case, workflow)
    if case.pproc is None:
        raise CampaignConfigError(
            "Workspace FSI requires a post-processing block that states explicit per-blade "
            "sections; this row states none."
        )
    if case.pproc.sections.include_symmetry:
        raise CampaignConfigError(
            "Workspace FSI requires explicit per-blade sections without symmetry copies."
        )


def _couple_or_refuse_the_copies(case: SimCase, workflow: str) -> None:
    """Warn of an unsteady rotor's symmetry copies, refuse them off the two rotor routes.

    FR-3408: an ``unsteady_rotor`` row with copies couples the blade it names
    in that blade's own rotating frame and leaves the copies to the solver's
    symmetry, warned with :data:`FSI_WITH_SYMMETRY_COPIES`. A quasi-steady
    sector is periodic by definition and its copies are refused where they
    would reach the structure, in the sections.
    """
    symmetry = str(case.variables.get("SYMMETRY", "NONE")).upper()
    if symmetry == "NONE" or workflow == QUASI_STEADY_WORKFLOW:
        return
    if workflow != "unsteady_rotor":
        raise CampaignConfigError(
            "Workspace FSI requires all blades explicitly, without symmetry copies."
        )
    warn(
        f"case {case.sim_id!r} couples its rotor with {symmetry} symmetry copies: "
        f"{FSI_WITH_SYMMETRY_COPIES}",
        PyflightstreamWarning,
        stacklevel=3,
    )


def _refuse_a_wing_mismatch(case: SimCase, workflow: str) -> None:
    """Refuse a fixed-wing workflow without a wing table, and a wing table off a wing workflow."""
    fsi = case.fsi
    assert fsi is not None
    if workflow in FIXED_WING_WORKFLOWS and fsi.wing is None:
        raise CampaignConfigError(
            f"case {case.sim_id!r}: FSI on the {workflow} workflow is a fixed wing's (FSI-G), "
            "and the FSI input this row names states no [config.wing] table, so it describes "
            "a rotor blade and no wing. State [config.wing] (self_weight, gravity_m_per_s2, "
            "span_axis, origin_m) with omega_rad_per_s = 0 and blade_count = 1."
        )
    if workflow not in FIXED_WING_WORKFLOWS and fsi.wing is not None:
        raise CampaignConfigError(
            f"case {case.sim_id!r}: the FSI input states a fixed wing ([config.wing]) and the "
            f"row runs {workflow}; a fixed wing couples on {' or '.join(FIXED_WING_WORKFLOWS)}."
        )


def _refuse_the_workflow(case: SimCase, workflow: str, version: str | FsVersion) -> None:
    """Refuse a row whose morphing route or workflow takes no FSI here, morphing first.

    A row it accepts is warned where a measurement is missing: the rotating
    blade's morph (:data:`FSI_ROTOR_IN_DEBUG`) and an unverified direct
    morphing command (FR-3404).
    """
    refusal = direct_morphing_refusal(case, workflow=workflow, version=version)
    if refusal is None:
        refusal = fsi_workflow_refusal(workflow)
    if refusal is not None:
        raise CampaignConfigError(f"case {case.sim_id!r}: {refusal}")
    if workflow == "unsteady_rotor":
        warn(
            f"case {case.sim_id!r} couples a rotating blade on unsteady_rotor: "
            f"{FSI_ROTOR_IN_DEBUG}",
            PyflightstreamWarning,
            stacklevel=3,
        )
        _warn_of_an_rbf_blade(case, version)
    elif case.fsi is not None and case.fsi.export_surface_before_call:
        # FR-3408: the export before each call is the unsteady rotor's; skipped elsewhere.
        warn(
            f"case {case.sim_id!r}: export_surface_before_call applies to unsteady_rotor "
            f"rows and is skipped on {workflow}.",
            PyflightstreamWarning,
            stacklevel=3,
        )
    start = case.fsi_provenance.get("structural_start")
    if workflow != "unsteady_rotor" and isinstance(start, dict):
        # FR-3412: the structural start is the unsteady rotor's phase schedule; skipped elsewhere.
        warn(
            f"case {case.sim_id!r}: {start.get('key')} sets the structural start of "
            f"unsteady_rotor rows and is skipped on {workflow}.",
            PyflightstreamWarning,
            stacklevel=3,
        )
    if workflow != "unsteady_rotor":
        # FR-3415: on unsteady_rotor the rotor's speed is judged too, where it is wired.
        _warn_of_a_skipped_frame_compensation(case, workflow=workflow, version=version)
    _warn_of_an_unverified_direct_morphing(case, version)


def wire_workspace_fsi(
    case: SimCase,
    script: Script,
    *,
    rotor: RotorBlock,
    rpm: float,
    delta_time_s: float,
    frames: Mapping[str, int | None | Mapping[str, int]],
    interpreter: str,
    exports: Callable[[Script], None] | None = None,
) -> None:
    """Stage one structural source and emit the native unsteady callback contract.

    On a saved simulation (FR-3408) the surface sections the file carries
    stand ahead of the row's in the loads export, so the section-order map
    opens with them as one family the structural solve does not read, and the
    plan warns with :data:`FSI_ON_A_SAVED_FILE`; where the file's post block
    is not a shape the reader knows, the map holds the row's blades alone and
    the warning says so.

    Parameters
    ----------
    case : SimCase
        The case; ``case.fsi`` states the FSI input.
    script : Script
        The unsteady rotor script, after its section distributions.
    rotor : RotorBlock
        The resolved rotor block.
    rpm : float
        The rotor speed in revolutions per minute; its magnitude must match the configuration's
        angular speed.
    delta_time_s : float
        The resolved time increment in seconds, positive.
    frames : mapping
        The frames the script created, by name, each blade's rotating frame ``<alias>_RMRP<n>``
        among them.
    interpreter : str
        The Python the structural callback runs under.
    exports : callable, optional
        Emits exports into the aeroelastic post-processing script after the loads the
        structural program reads: the surface before each structural call, where the FSI
        input sets ``export_surface_before_call`` (FR-3408).

    Raises
    ------
    CampaignConfigError
        If the configuration's speed or blade count differs from the resolved rotor, the time
        increment is not positive, the blade, frame and boundary mapping is not one to one, a blade
        has other than one section distribution, or the rotor frame is not shaft X with blade datum
        Z.
    """
    cfg = case.fsi
    if cfg is None:
        return
    blades = list(rotor.families_blades)
    if len(blades) != cfg.blade_count or len(set(blades)) != len(blades):
        raise CampaignConfigError("FSI blade count differs from the unique resolved rotor blades.")
    if rotor.axis_vector != (1.0, 0.0, 0.0) or rotor.blade1.zero != "Z":
        raise CampaignConfigError(
            "FSI rotor_frame requires shaft X and blade datum Z; another node/load basis "
            "has not been established by this adapter."
        )
    if not math.isclose(abs(rpm) * math.pi / 30, cfg.omega_rad_per_s, rel_tol=1e-9):
        raise CampaignConfigError("FSI omega differs from the resolved rotor speed.")
    if cfg.time_increment_s is not None and not math.isclose(
        delta_time_s,
        cfg.time_increment_s,
        rel_tol=1e-9,
    ):
        raise CampaignConfigError("FSI time increment differs from the resolved solver clock.")
    if not math.isfinite(delta_time_s) or delta_time_s <= 0:
        raise CampaignConfigError("FSI requires a positive resolved time increment.")
    _warn_of_a_skipped_frame_compensation(
        case, workflow="unsteady_rotor", version=script.version, rpm=rpm
    )
    frame_indices: list[int] = []
    for number, blade in enumerate(blades, start=1):
        frame = frames.get(f"{rotor.alias}_RMRP{number}")
        if not isinstance(frame, int) or frame <= 1:
            raise CampaignConfigError(f"FSI blade {blade!r} has no unique rotating frame.")
        frame_indices.append(frame)
    # FSI-1: THE SOLVER'S BOUNDARY IDS, not the tree positions. The motion's
    # boundary list holds the ID the solver converted SET_MOTION_BOUNDARIES to;
    # the Aeroelastic toolbox stores this list as written and maps the IDs it
    # holds, so an OBJ blade cited by position mapped 0 vertices.
    boundaries = aeroelastic_surface_ids(case, script, blades, context="FSI blade")
    if len(set(frame_indices)) != len(blades) or len(set(boundaries)) != len(blades):
        raise CampaignConfigError("FSI blade/frame/boundary mapping must be one-to-one.")
    blocks = script.section_blocks
    if len(blocks) != len(blades):
        raise CampaignConfigError("FSI needs exactly one emitted section distribution per blade.")
    families: list[SectionFamily] = []
    for block, blade, frame in zip(blocks, blades, frame_indices, strict=True):
        if (
            block.get("families") != [blade]
            or block.get("frame_index") != frame
            or block.get("plane") != "XY"
        ):
            raise CampaignConfigError(
                "FSI section order must match blade import order, each in its own "
                "rotating frame with XY cuts (span Z)."
            )
        count = block.get("count")
        if not isinstance(count, int) or count < 1:
            raise CampaignConfigError("FSI section count is not established.")
        families.append(SectionFamily(name=blade, count=count, is_blade=True))
    families = _saved_sections_first(case, families)
    family_map = SectionFamilyMap(families=families)
    layout = structural_node_layout(cfg)
    _warn_of_contours_off_the_mesh(case, cfg, blades[0], origin=rotor.origin, script=script)
    _stage_and_emit(
        case,
        script,
        layout=layout,
        family_map=family_map,
        post=aeroelastic_post_script(script.version, exports=exports),
        boundaries=boundaries,
        frames=frame_indices,
        interpreter=interpreter,
        steady=False,
    )


#: The family the section-order map gives a saved simulation's own surface
#: sections (FR-3408): split off the loads export and never fed to the beam.
SAVED_SECTIONS_FAMILY = "saved-file sections"


def _saved_sections_first(case: SimCase, families: list[SectionFamily]) -> list[SectionFamily]:
    """Open the section-order map with a saved simulation's own sections, warned (FR-3408).

    A fresh import carries no section, so its map is the row's blades. A saved
    simulation keeps the sections it was saved with, and the row's distributions
    are added after them, so they stand first in the loads export. Their count
    is read from the file; where it cannot be read, the map is the row's blades
    alone, and the structural call refuses an export whose section count the
    map does not account for.
    """
    if PurePath(str(case.geometry)).suffix.lower() != SAVED_SIMULATION_SUFFIX:
        return families
    blades = ", ".join(family.name for family in families)
    count = saved_surface_section_count(str(case.geometry))
    if count is None:
        found = (
            "the count of the file's own surface sections could not be read, so the map holds "
            f"{blades} alone and a structural call refuses an export with more sections"
        )
    else:
        found = f"the file carries {count} surface section(s) of its own"
    warn(
        f"case {case.sim_id!r} couples {blades} on the saved simulation "
        f"{PurePath(str(case.geometry)).name}: {FSI_ON_A_SAVED_FILE} Here {found}.",
        PyflightstreamWarning,
        stacklevel=3,
    )
    if not count:
        return families
    return [SectionFamily(name=SAVED_SECTIONS_FAMILY, count=count, is_blade=False), *families]


#: The cap on a steady coupled run's coupling iterations (FSI-G). The solver
#: stops the loop itself once its displacement residual falls below the
#: convergence it was given (RPT-093, 26.124: 2 of 20 for a fixed displacement);
#: a relaxed update closes (1 - lambda) of the
#: remaining gap per call at the configured relaxation, so the cap leaves
#: room for the default 0.4 to settle.
STEADY_AEROELASTIC_ITERATIONS = 50

#: The deformed surface an unsteady coupled wing writes after every call:
#: exported in the post-processing script, so the file left after a step is
#: the morphed one (a VTK surface carries the solver's morphed vertices).
DEFORMED_SURFACE_FILE = "fsi_surface.vtk"


def _stage_and_emit(
    case: SimCase,
    script: Script,
    *,
    layout: NodeOrderingMap,
    family_map: SectionFamilyMap,
    post: str,
    boundaries: Sequence[int],
    frames: Sequence[int],
    interpreter: str,
    steady: bool,
    extra: Mapping[str, str] | None = None,
) -> None:
    """Stage the structural files and emit the coupling block: one home for every route.

    Every identity and ordering check of the calling route precedes this,
    so a refusal leaves the script without an aeroelastic line and without
    a staged file. A steady run takes :data:`STEADY_AEROELASTIC_ITERATIONS`
    coupling iterations at most and is analysed by
    :func:`emit_steady_aeroelastic_analysis`; an unsteady one couples once
    per time step inside the solver's march.
    """
    cfg = case.fsi
    assert cfg is not None
    reserved = {
        "config.json",
        "fsi-provenance.json",
        "state.json",
        "fsidisp.txt",
        NODES_FILE.casefold(),
        FAMILY_FILE.casefold(),
        POST_FILE.casefold(),
        CALLBACK_FILE.casefold(),
        LOADS_FILE.casefold(),
        DEFORMED_SURFACE_FILE.casefold(),
        BEFORE_CALL_SURFACE_FILE.casefold(),
        QUASI_STEADY_ROTOR_FILE.casefold(),
    }
    map_name = cfg.node_map_file
    if (
        PurePath(map_name).name != map_name
        or "/" in map_name
        or "\\" in map_name
        or map_name.casefold() in reserved
    ):
        raise CampaignConfigError(
            "FSI node-map path collides with a reserved file or leaves the point directory."
        )
    payloads = {
        NODES_FILE: render_node_file(layout),
        map_name: layout.model_dump_json(indent=2) + "\n",
        FAMILY_FILE: family_map.model_dump_json(indent=2) + "\n",
        POST_FILE: post,
        CALLBACK_FILE: (
            "from pyflightstream.fsi.cli import main\n"
            "raise SystemExit(main(['step', '--dir', '.']))\n"
        ),
        **(extra or {}),
    }
    for name, content in payloads.items():
        script.park_input_file(name, content)
    # All identity/ordering checks precede either staging or coupling emission.
    emit_aeroelastic_rbf_type(case, script)
    script.emit("DELETE_AEROELASTIC_STRUCTURAL_NODES")
    script.emit("ASSIGN_AEROELASTIC_SURFACES", len(boundaries), list(boundaries))
    script.emit("ASSIGN_AEROELASTIC_COORDINATE_SYSTEMS", len(frames), list(frames))
    for frame in frames:
        if cfg.morphing in DIRECT_NODE_TYPES:
            script.emit(DIRECT_MORPHING_COMMAND, frame, DIRECT_NODE_TYPES[cfg.morphing])
        else:
            script.emit("IMPORT_AEROELASTIC_STRUCTURAL_NODES", frame, "DISABLE", NODES_FILE)
    script.emit("SET_AEROELASTIC_WORKING_DIRECTORY", ".")
    script.emit("SET_AEROELASTIC_POST_PROCESSING_SCRIPT", POST_FILE)
    script.emit(
        "SET_AEROELASTIC_STRUCTURAL_EXECUTION_COMMAND", f'"{interpreter}" "{CALLBACK_FILE}"'
    )
    if steady:
        script.emit("SET_AEROELASTIC_ITERATIONS", STEADY_AEROELASTIC_ITERATIONS)
    else:
        script.emit("SET_AEROELASTIC_ITERATIONS", 1)
        script.emit("SET_AEROELASTIC_COUPLING_IN_UNSTEADY", "ENABLE")


def quasi_steady_fsi_config(case: SimCase, *, rpm: float, quiet: bool = False) -> FsiConfig:
    """Return the structure of a quasi-steady sector turning at the row's speed.

    On ``qsteady_rotor`` the structural solve applies the centrifugal loads
    at the speed the free stream turns. So the
    configuration's ``omega_rad_per_s`` is TAKEN FROM THE ROW, ``|RPM| pi / 30``,
    the speed its ``SET_FREESTREAM ROTATION`` (or its rotating custom field)
    states, whatever the FSI input wrote; an input that states another non-zero
    speed is warned, naming both, and the row's wins. The run stages this
    configuration as the point's ``config.json``, so an RPM sweep couples each
    point at its own speed. ``quiet`` leaves the warning to the builder, which
    says it once at plan and once at run; the run's staging asks it quietly.

    Parameters
    ----------
    case : SimCase
        The case; ``case.fsi`` states the FSI input.
    rpm : float
        The row's rotor speed in revolutions per minute; its magnitude sets the configuration's
        angular speed.
    quiet : bool, optional
        Leave out the warning when the input states another speed; the run's staging asks quietly.

    Returns
    -------
    FsiConfig
        The input's configuration with ``omega_rad_per_s`` set to ``|rpm| pi / 30``.

    Raises
    ------
    CampaignConfigError
        A row that does not turn: the route exists to apply the centrifugal
        loads, and a blade at rest is a fixed structure.
    """
    cfg = case.fsi
    if cfg is None:
        raise CampaignConfigError(f"case {case.sim_id!r} states no FSI input.")
    omega = abs(float(rpm)) * math.pi / 30.0
    if not math.isfinite(omega):
        raise CampaignConfigError(
            f"case {case.sim_id!r} couples a quasi-steady sector at a non-finite speed "
            f"({rpm!r} rev/min); state the rotor's RPM as a finite number."
        )
    if omega <= 0.0:
        raise CampaignConfigError(
            f"case {case.sim_id!r} couples a quasi-steady sector at 0 rev/min. The structural "
            "solve of this route applies the centrifugal loads at the speed the free stream "
            "turns, and a sector that does not turn has none; state the rotor's RPM."
        )
    stated = cfg.omega_rad_per_s
    if not quiet and stated > 0.0 and not math.isclose(stated, omega, rel_tol=1e-9):
        warn(
            f"case {case.sim_id!r}: the FSI input states omega_rad_per_s = {stated} rad/s and "
            f"the row turns the free stream at {abs(float(rpm))} rev/min ({omega} rad/s). The "
            "structure of a quasi-steady sector turns at the row's speed, so the row's is used.",
            PyflightstreamWarning,
            stacklevel=3,
        )
    return cfg.model_copy(update={"omega_rad_per_s": omega})


#: How far a cut frame's axes may stray from the reference's and still be read
#: as the reference's, and how far its origin may sit off the wing's origin
#: along the span (FSI-G). Both are round-off, never a tolerance of geometry.
_AXES_TOLERANCE = 1.0e-12
_ORIGIN_TOLERANCE_M = 1.0e-9


def _refuse_a_frame_other_than_the_reference(
    case: SimCase, script: Script, frame: int, *, what: str, origin: Sequence[float]
) -> None:
    """Refuse a cut frame whose axes are not the reference's or whose origin is not ``origin``."""
    placement = script.frame_placements.get(frame)
    identity = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))
    if (
        placement is None
        or placement.origin is None
        or placement.axes is None
        or any(
            abs(float(a) - b) > _AXES_TOLERANCE
            for axis, unit in zip(placement.axes, identity, strict=True)
            for a, b in zip(axis, unit, strict=True)
        )
        or any(
            abs(float(a) - float(b)) > _ORIGIN_TOLERANCE_M
            for a, b in zip(placement.origin, origin, strict=True)
        )
    ):
        if case.fsi_external is not None:
            raise CampaignConfigError(
                f"case {case.sim_id!r}: {what} in frame {frame} must use the reference axes "
                f"at {tuple(origin)} m so the vertex forces align with the OBJ mesh. "
                "Set the row's moment reference point to (0.0, 0.0, 0.0) m and cut the sections "
                "in MRP. If you need an offset moment reference point, use a structural node file."
            )
        raise CampaignConfigError(
            f"case {case.sim_id!r}: {what} are cut in frame {frame}, which is not known to be "
            f"placed with the reference axes at {tuple(origin)} m. The scripted import stores "
            "the structural nodes in the reference frame (FSI-1), so the frame the blade is "
            "linked to must coincide with it for the nodes and the loads to describe one blade."
        )


def wire_quasi_steady_sector_fsi(
    case: SimCase,
    script: Script,
    *,
    config: FsiConfig,
    rotor: RotorBlock,
    interpreter: str,
    exports: Callable[[Script], None] | None,
    updates: Callable[[Script], None] | None = None,
) -> list[dict[str, object]]:
    """Stage a quasi-steady sector's rotating blade and emit its coupling.

    THE ROUTE of the FSI study's test 2: the blade is held still, the free
    stream turns about the shaft at the rotor's speed, and the structure is
    the ROTATING blade at that speed (``config``, from
    :func:`quasi_steady_fsi_config`): the structural program solves it with the
    centrifugal tension and its stiffening, the propeller moment and the
    in-plane centrifugal softening (the run folder is marked with
    :data:`~pyflightstream.fsi.state.QUASI_STEADY_ROTOR_FILE`, which routes
    each call to that solve). The run is steady: at most
    :data:`STEADY_AEROELASTIC_ITERATIONS` coupling iterations, the row's whole
    export block in the post-processing script (``exports``), and the builder
    ends the script with :func:`emit_steady_aeroelastic_analysis`; the runner
    stops the process after :data:`STEADY_AEROELASTIC_COMPLETION`.

    THE BLADE IS FIXED, so its frame is the one it was meshed in, and no frame
    patch is needed where that frame is the reference: blade one, at azimuth
    0 with its datum on Z, on a shaft along X through the origin, is the
    blade frame of the rotor route (x the shaft, z the span) and the reference
    frame at once. The structure is that ONE blade (``blade_count = 1``), fed
    by one section distribution over it, cut on XY (normal to the span) in a
    frame the run created that coincides with the reference. Anything else is
    refused rather than converted: the scripted import stores the nodes in the
    reference frame (FSI-1), so a blade elsewhere would be described twice.
    The surface list holds the blade's boundary ID
    (:func:`aeroelastic_surface_ids`), the nodes are placed inside its sections
    (:func:`structural_node_layout`) and the kernel is the beam line's
    (:data:`BEAM_LINE_RBF_TYPE`).

    Parameters
    ----------
    case : SimCase
        The case; ``case.fsi`` states the FSI input.
    script : Script
        The script, after the section distributions were emitted.
    config : FsiConfig
        The rotating blade's configuration, from :func:`quasi_steady_fsi_config`.
    rotor : RotorBlock
        The rotor block the sector was built for.
    interpreter : str
        The Python the structural callback runs under.
    exports : callable or None
        Emits the exports the post-processing script carries.
    updates : callable, optional
        Emits the updates those exports read, as :func:`aeroelastic_post` takes them.

    Returns
    -------
    list of dict
        The Tecplot surfaces the post-processing script's exports recorded,
        for the caller to state in the run's script once its loads frame is
        placed.

    Raises
    ------
    CampaignConfigError
        A structure of more than one blade, a blade other than blade one at
        azimuth 0 on Z, a shaft other than X through the origin, or sections
        that do not identify the blade in the reference frame.
    """
    if config.wing is not None:
        raise CampaignConfigError(
            f"case {case.sim_id!r}: the FSI input states a fixed wing ([config.wing]) and the "
            "row is a quasi-steady rotor sector, whose structure is a turning blade."
        )
    if config.blade_count != 1:
        raise CampaignConfigError(
            f"case {case.sim_id!r}: the FSI input of a quasi-steady sector states "
            f"blade_count = {config.blade_count}; the sector's structure is its one meshed "
            "blade, blade one, and the others are its periodic images."
        )
    if (
        rotor.axis_vector != (1.0, 0.0, 0.0)
        or rotor.blade1.zero != "Z"
        or abs(rotor.blade1.azimuth_deg) > 1e-12
        or any(abs(value) > _ORIGIN_TOLERANCE_M for value in rotor.origin)
    ):
        raise CampaignConfigError(
            f"case {case.sim_id!r}: FSI on a quasi-steady sector couples blade one at azimuth 0 "
            "with its datum on Z, on a shaft along X through the origin, where the blade frame "
            "of the rotor route (x the shaft, z the span) is the reference frame the scripted "
            "import stores the nodes in. Rotor "
            f"{rotor.alias} turns about {rotor.axis!r} from {rotor.origin} with blade one at "
            f"{rotor.blade1.azimuth_deg} deg from {rotor.blade1.zero}; mesh the sector there."
        )
    blocks = script.section_blocks
    blade = rotor.families_blades[0] if rotor.families_blades else None
    if len(blocks) != 1 or blade is None:
        raise CampaignConfigError(
            f"case {case.sim_id!r}: a quasi-steady sector's blade is fed by exactly one section "
            f"distribution, over blade one on the XY plane; the pproc emits {len(blocks)}."
        )
    block = blocks[0]
    if block.get("families") != [blade] or block.get("plane") != "XY":
        raise CampaignConfigError(
            f"case {case.sim_id!r}: the sector's section distribution covers "
            f"{block.get('families')!r} on the {block.get('plane')!r} plane; the structure is "
            f"blade one ({blade}), cut on XY so each section is normal to its span."
        )
    frame = block.get("frame_index")
    if not isinstance(frame, int) or frame <= 1:
        raise CampaignConfigError(
            f"case {case.sim_id!r}: the blade's section distribution is in frame {frame!r}; the "
            "blade is linked to the frame its sections are cut in, which must be a frame the "
            "run created (the manual refuses the reference frame there)."
        )
    _refuse_a_frame_other_than_the_reference(
        case, script, frame, what="the blade's sections", origin=(0.0, 0.0, 0.0)
    )
    count = block.get("count")
    if not isinstance(count, int) or count < 1:
        raise CampaignConfigError("FSI section count is not established.")
    boundaries = aeroelastic_surface_ids(case, script, [blade], context="FSI blade")
    family_map = SectionFamilyMap(families=[SectionFamily(name=blade, count=count, is_blade=True)])
    layout = structural_node_layout(config)
    _warn_of_contours_off_the_mesh(case, config, blade)
    post = aeroelastic_post(script.version, exports=exports, updates=updates)
    _stage_and_emit(
        case,
        script,
        layout=layout,
        family_map=family_map,
        post=post.render(),
        boundaries=boundaries,
        frames=[frame],
        interpreter=interpreter,
        steady=True,
        extra={
            QUASI_STEADY_ROTOR_FILE: (
                "quasi-steady rotor sector: steady coupling of a blade held still, the "
                f"structure turning at {config.omega_rad_per_s!r} rad/s\n"
            )
        },
    )
    return [dict(translation) for translation in post.surface_translations]


def wire_fixed_wing_fsi(
    case: SimCase,
    script: Script,
    *,
    workflow: str,
    interpreter: str,
    exports: Callable[[Script], None] | None,
    updates: Callable[[Script], None] | None = None,
) -> list[dict[str, object]]:
    """Stage the fixed wing's structure and emit its coupling (FSI-G).

    The wing is one clamped beam fed by ONE section distribution of the
    row's pproc: over the wing's one family, on the XZ plane (sections
    normal to the span), in a frame with the reference axes whose origin
    sits on the wing's own origin along the span, so the export's offset
    is the station's distance (a frame with other axes, or elsewhere, is
    refused rather than converted). The surface list holds that family's
    boundary ID (:func:`aeroelastic_surface_ids`), the linked frame is that
    frame (the manual forbids the reference itself there), and the nodes
    are the configuration's, placed inside the wing's sections and stored
    in the reference frame (:func:`structural_node_layout`); a fixed wing
    needs no node-frame patch. The kernel is the beam line's
    (:data:`BEAM_LINE_RBF_TYPE`).

    Steady: at most :data:`STEADY_AEROELASTIC_ITERATIONS` coupling
    iterations, and the row's whole export block runs in the
    post-processing script (``exports``); the builder ends the script with
    :func:`emit_steady_aeroelastic_analysis`. Unsteady: one coupling
    iteration per time step inside the march
    (``SET_AEROELASTIC_COUPLING_IN_UNSTEADY ENABLE``), and ``exports``
    writes the deformed surface after every call.

    Parameters
    ----------
    case : SimCase
        The case; ``case.fsi`` states a fixed wing.
    script : Script
        The script, after the section distributions were emitted.
    workflow : str
        ``steady`` or ``unsteady``.
    interpreter : str
        The Python the structural callback runs under.
    exports : callable or None
        Emits the exports the post-processing script carries.
    updates : callable, optional
        Emits the updates those exports read, as :func:`aeroelastic_post`
        takes them.

    Returns
    -------
    list of dict
        The Tecplot surfaces the post-processing script's exports recorded,
        for the caller to state in the run's script once its loads frame is
        placed; empty when the exports write none.

    Raises
    ------
    CampaignConfigError
        If the configuration is not a wing, the sections do not identify
        one wing, or a node is not inside its section.
    """
    cfg = case.fsi
    if cfg is None:
        return []
    wing = cfg.wing
    if wing is None:
        raise CampaignConfigError(
            f"case {case.sim_id!r}: the fixed-wing route needs [config.wing] in the FSI input."
        )
    blocks = script.section_blocks
    if len(blocks) != 1:
        raise CampaignConfigError(
            f"case {case.sim_id!r}: a fixed wing is fed by exactly one section distribution, "
            f"over the wing's one family on the XZ plane; the pproc emits {len(blocks)}. The "
            "flat loads export concatenates every distribution, so a second one would be "
            "attributed to the wing or guessed."
        )
    block = blocks[0]
    families = block.get("families")
    if not isinstance(families, list) or len(families) != 1:
        raise CampaignConfigError(
            f"case {case.sim_id!r}: the wing's section distribution covers {families!r}; it "
            "names the wing's one family, whose boundary the solver morphs."
        )
    if block.get("plane") != "XZ":
        raise CampaignConfigError(
            f"case {case.sim_id!r}: the wing's sections are cut on the {block.get('plane')!r} "
            "plane; a wing along the y axis is cut on XZ, so each section is normal to its span."
        )
    frame = block.get("frame_index")
    if not isinstance(frame, int) or frame <= 1:
        raise CampaignConfigError(
            f"case {case.sim_id!r}: the wing's section distribution is in frame {frame!r}; the "
            "wing is linked to the frame its sections are cut in, which must be a frame the "
            "run created (the manual refuses the reference frame there)."
        )
    placement = script.frame_placements.get(frame)
    identity = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))
    if (
        placement is None
        or placement.origin is None
        or placement.axes is None
        or any(
            abs(float(a) - b) > _AXES_TOLERANCE
            for axis, unit in zip(placement.axes, identity, strict=True)
            for a, b in zip(axis, unit, strict=True)
        )
    ):
        raise CampaignConfigError(
            f"case {case.sim_id!r}: the wing's sections are cut in frame {frame}, whose axes "
            "are not known to be the reference's; the export's forces are read as x and z "
            "of the reference frame, so the frame must be placed with the reference axes."
        )
    if abs(float(placement.origin[1]) - wing.origin_m[1]) > _ORIGIN_TOLERANCE_M:
        raise CampaignConfigError(
            f"case {case.sim_id!r}: the wing's sections are cut in frame {frame}, whose origin "
            f"is at y = {float(placement.origin[1])} m, and the wing's stations are measured "
            f"from y = {wing.origin_m[1]} m ([config.wing] origin_m). The export's offsets are "
            "read as station distances, so the two must agree: state the frame's y in origin_m "
            "and measure the stations from it."
        )
    count = block.get("count")
    if not isinstance(count, int) or count < 1:
        raise CampaignConfigError("FSI section count is not established.")
    name = str(families[0])
    boundaries = aeroelastic_surface_ids(case, script, [name], context="FSI wing")
    family_map = SectionFamilyMap(families=[SectionFamily(name=name, count=count, is_blade=True)])
    layout = structural_node_layout(cfg)
    post = aeroelastic_post(script.version, exports=exports, updates=updates)
    _stage_and_emit(
        case,
        script,
        layout=layout,
        family_map=family_map,
        post=post.render(),
        boundaries=boundaries,
        frames=[frame],
        interpreter=interpreter,
        steady=workflow == "steady",
    )
    return [dict(translation) for translation in post.surface_translations]
