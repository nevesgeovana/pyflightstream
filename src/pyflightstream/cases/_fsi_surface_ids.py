"""The boundary ID the solver stores for each surface of a coupled blade.

The Aeroelastic toolbox matches surfaces by an ID that is not their position in
the geometry tree. :func:`aeroelastic_surface_ids` gives the ID of each cited
boundary by one of three routes: a fresh import whose numbering was measured, a
saved simulation that states its own IDs, and an inventory from which the setup
deleted surfaces. A route that cannot prove the ID refuses, because a wrong one
maps no surface and the solver says nothing.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import PurePath
from types import MappingProxyType

from pyflightstream._fsm import MeshReadError, boundary_ids
from pyflightstream.script import Script

from . import CampaignConfigError, SimCase

__all__ = ["IMPORT_BOUNDARY_ID_OFFSET", "SAVED_SIMULATION_SUFFIX", "aeroelastic_surface_ids"]

#: THE GEOMETRY SUFFIX OF A SAVED SIMULATION (FR-3408). An ``unsteady_rotor``
#: row couples on one: :func:`aeroelastic_surface_ids` reads each boundary's ID
#: from the head line of its record in the file's mesh block, and
#: :func:`pyflightstream.cases.fsi_workspace.wire_workspace_fsi` reads how many surface
#: sections the file carries
#: (:func:`pyflightstream._fsm.saved_surface_section_count`), which stand ahead
#: of the row's own in the loads export, and warns with
#: :data:`pyflightstream.cases.fsi_workspace.FSI_ON_A_SAVED_FILE`.
SAVED_SIMULATION_SUFFIX = ".fsm"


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
