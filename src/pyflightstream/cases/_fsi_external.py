"""The coupling block of an external structural program (FR-462).

Route B of the use case, the one the evidence supports on 26.124 and 26.125:
the aeroelastic toolbox the beam routes already drive, with its execution
command pointed at the archiving step ``pyfs-fsi external`` in place of the
beam's step, and the user's node file imported in place of the package's
layout. The motion pair ``SET_MOTION_FSI_EXECUTABLE`` and
``SET_MOTION_FSI_STRUCTURAL_NODES`` (route A) is never emitted here: it was
rejected as unrecognised on 26.120 and no build records it verified.

The structure is a fixed wing's, on ``steady`` or ``unsteady``: one coupled
family, fed by one section distribution of the row's pproc cut in a frame the
run created, whose index links the surface. The user's nodes are stored in the
reference frame, as the scripted import stores every node set (FSI-1).
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from pathlib import Path, PurePath

from pyflightstream._digest import one_file_key
from pyflightstream.cases import CampaignConfigError, SimCase
from pyflightstream.cases._fsi_refusals import _refuse_a_frame_other_than_the_reference
from pyflightstream.cases.fsi_workspace import (
    CALLBACK_FILE,
    DIRECT_MORPHING_COMMAND,
    DIRECT_MORPHING_NODES,
    FIXED_WING_WORKFLOWS,
    POST_FILE,
    STEADY_AEROELASTIC_ITERATIONS,
    aeroelastic_post,
    aeroelastic_surface_ids,
    emit_aeroelastic_rbf_type,
)
from pyflightstream.commands import CommandNotInVersionError
from pyflightstream.fsi.external import (
    EXTERNAL_MANIFEST,
    EXTERNAL_NODES_FILE,
    STEP_NAMES,
    ExternalStructure,
)
from pyflightstream.script import Script

__all__ = [
    "EXTERNAL_NODES_FILE",
    "validate_external_fsi",
    "wire_external_fsi",
]


# Only a licensed measurement of this complete route admits a build. RPT-086 holds both.
_MEASURED_MODAL: frozenset[str] = frozenset({"26.127", "27.060"})
_MEASURED_MODAL_MIRROR: frozenset[str] = frozenset({"26.127", "27.060"})


def _symmetry(case: SimCase) -> str:
    return str(case.variables.get("SYMMETRY", "NONE")).strip().upper()


def _validate_modal(case: SimCase, script: Script, workflow: str) -> None:
    symmetry = _symmetry(case)
    where = f"case {case.sim_id!r}"
    if symmetry not in {"NONE", "MIRROR"}:
        raise CampaignConfigError(
            f"{where}: use NONE or MIRROR for modal symmetry. This row states {symmetry}."
        )
    if workflow != "steady":
        raise CampaignConfigError(
            f"{where}: use steady for a fixed wing. This row runs {workflow}."
        )
    if PurePath(str(case.geometry)).suffix.lower() != ".obj":
        raise CampaignConfigError(
            f"{where}: use a fresh fixed wing OBJ mesh in metres for modal coupling."
        )
    if case.inventory is None or len(case.inventory) != 1:
        raise CampaignConfigError(f"{where}: use one fixed wing family in the OBJ inventory.")
    if case.fluid is None:
        raise CampaignConfigError(
            f"{where}: state FLIGHT_CONDITION. The nodal forces need the density of the row."
        )
    build = script.version.canonical
    if symmetry == "MIRROR":
        from pyflightstream.cases.workflows import row_symmetry_loads

        if row_symmetry_loads(case) is not False:
            raise CampaignConfigError(
                f"{where}: for MIRROR set SYMMETRY_LOADS to false so only the meshed half "
                "supplies loads."
            )
        if build not in _MEASURED_MODAL_MIRROR:
            raise CampaignConfigError(
                f"{where}: MIRROR on {build}: the half-wing vertex count, first force sum and root "
                "motion have not been measured with the external modal program."
            )
        return
    if build not in {"26.127", "27.060"} or build not in _MEASURED_MODAL:
        raise CampaignConfigError(
            f"{where}: the external modal program requires licensed proof "
            f"for Direct RIGID on {build}. "
            "Only 26.127 and 27.060 are candidates. Use the package beam until verified."
        )


def validate_external_fsi(
    case: SimCase, script: Script, *, workflow: str, continuation: bool
) -> None:
    """Refuse a row the external route cannot couple (FR-1093), before any coupling line.

    Parameters
    ----------
    case : SimCase
        The case; ``case.fsi_external`` names the program.
    script : Script
        The script built so far.
    workflow : str
        The row's run type.
    continuation : bool
        Whether the point continues a stopped run.

    Raises
    ------
    CampaignConfigError
        A run type other than ``steady`` or ``unsteady``, a continuation, a geometry
        that is not a fresh mesh import, a simulation not in metres, raw commands,
        symmetry copies, or no pproc.
    """
    if case.fsi_external is None:
        return
    if case.fsi is not None:
        raise CampaignConfigError(f"case {case.sim_id!r} states two structures; state one.")
    if case.fsi_external.modal is not None and workflow != "steady":
        raise CampaignConfigError(
            f"case {case.sim_id!r}: use a steady fixed wing for modal coupling. "
            f"This row runs {workflow}."
        )
    if workflow not in FIXED_WING_WORKFLOWS:
        raise CampaignConfigError(
            f'case {case.sim_id!r}: FSI mode "external" couples a fixed wing on '
            f"{' or '.join(FIXED_WING_WORKFLOWS)}, and this row runs {workflow}."
        )
    if continuation:
        raise CampaignConfigError(
            f"case {case.sim_id!r}: an external FSI point cannot be continued: the program's "
            "own state between calls is not the package's to restore."
        )
    _validate_external_geometry(case, script, workflow)
    if case.pproc is None:
        raise CampaignConfigError(
            f"case {case.sim_id!r}: an external FSI row needs a pproc whose one section "
            "distribution feeds the loads the program reads."
        )


def _validate_external_geometry(case: SimCase, script: Script, workflow: str) -> None:
    assert case.fsi_external is not None
    suffix = PurePath(str(case.geometry)).suffix.lower() if case.geometry is not None else ""
    if suffix not in {".obj", ".stl"}:
        raise CampaignConfigError(
            f'case {case.sim_id!r}: FSI mode "external" needs a fresh mesh import (OBJ or '
            "STL), whose boundary IDs the toolbox maps are measured."
        )
    if script.simulation_length_unit != "METER":
        raise CampaignConfigError(
            f"case {case.sim_id!r}: the external program's nodes and displacements are in "
            "metres, and a node set in another unit is not measured; mesh the row in METER."
        )
    if case.raw_commands or case.flags or str(case.variables.get("RAW", "")).strip():
        raise CampaignConfigError(
            f"case {case.sim_id!r}: an external FSI row cannot prove its section and frame "
            "order with raw commands or custom flags."
        )
    if case.fsi_external.modal is not None:
        _validate_modal(case, script, workflow)
        if _symmetry(case) == "MIRROR":
            from pyflightstream.fsi.errors import FsiInputError
            from pyflightstream.fsi.modal_interface import validate_mirror_mesh

            try:
                validate_mirror_mesh(Path(str(case.geometry)))
            except (OSError, FsiInputError) as error:
                raise CampaignConfigError(f"case {case.sim_id!r}: {error}") from error
    elif str(case.variables.get("SYMMETRY", "NONE")).upper() != "NONE":
        raise CampaignConfigError(
            f"case {case.sim_id!r}: an external FSI row couples the whole wing, without "
            "symmetry copies."
        )


def _check_staged_names(case: SimCase, structure: ExternalStructure, reserved: set[str]) -> None:
    source_name = Path(structure.source).name
    held = {one_file_key(name) for name in reserved | {source_name}}
    collisions = {name for name in structure.inputs if one_file_key(name) in held}
    held.update(one_file_key(name) for name in structure.inputs)
    collisions |= {name for name in structure.outputs if one_file_key(name) in held}
    if one_file_key(source_name) in {one_file_key(name) for name in reserved}:
        collisions.add(source_name)
    if collisions:
        raise CampaignConfigError(
            f"case {case.sim_id!r}: external FSI reserved-name collision: "
            f"{', '.join(sorted(collisions))}; choose separate input and output names"
        )


def _read_nodes(case: SimCase, structure: ExternalStructure) -> bytes:
    try:
        node_bytes = Path(structure.structural_nodes).read_bytes()
    except OSError as error:
        raise CampaignConfigError(
            f"case {case.sim_id!r}: cannot read the structural node file: {error}"
        ) from error
    if hashlib.sha256(node_bytes).hexdigest() != structure.structural_nodes_sha256:
        raise CampaignConfigError(
            f"case {case.sim_id!r}: structural node file changed after the plan hashed it"
        )
    return node_bytes


def _section_frame(case: SimCase, script: Script, family: str) -> int:
    """Find the single frame whose section distribution supplies the coupled loads."""
    blocks = [block for block in script.section_blocks if block.get("families") == [family]]
    if len(script.section_blocks) != 1 or len(blocks) != 1:
        raise CampaignConfigError(
            f"case {case.sim_id!r}: the external program's loads come from one section "
            f"distribution over {family!r}; the pproc emits {len(script.section_blocks)}, "
            f"{len(blocks)} of them over that family alone. The loads file concatenates every "
            "distribution, so a second one would reach the program unannounced."
        )
    frame = blocks[0].get("frame_index")
    if not isinstance(frame, int) or frame <= 1:
        raise CampaignConfigError(
            f"case {case.sim_id!r}: the coupled family's section distribution is in frame "
            f"{frame!r}; the surface is linked to the frame its sections are cut in, which "
            "must be a frame the run created (the manual refuses the reference frame there)."
        )
    return frame


def _park_exchange_files(
    script: Script, structure: ExternalStructure, payloads: dict[str, str | bytes]
) -> None:
    """Park the program inputs and defer modal provenance until preparation."""
    if structure.modal is not None:
        # Preparation completes the portable record with the basis identity.
        payloads.pop("fsi-provenance.json")
    for name, source in structure.inputs.items():
        payloads[name] = Path(source).read_bytes()
    for name, content in payloads.items():
        script.park_input_file(name, content)


def wire_external_fsi(
    case: SimCase,
    script: Script,
    *,
    workflow: str,
    interpreter: str,
    exports: Callable[[Script], None] | None,
    updates: Callable[[Script], None] | None = None,
) -> list[dict[str, object]]:
    """Stage the external program's files and emit its coupling block (FR-1094).

    Parameters
    ----------
    case : SimCase
        The case; ``case.fsi_external`` names the program.
    script : Script
        The script, after the section distributions were emitted.
    workflow : str
        ``steady`` or ``unsteady``.
    interpreter : str
        The Python the archiving step runs under.
    exports : callable or None
        Emits the exports the post-processing script carries.
    updates : callable, optional
        Emits the updates those exports read.

    Returns
    -------
    list of dict
        The Tecplot surfaces the post-processing script's exports recorded.

    Raises
    ------
    CampaignConfigError
        The sections do not identify the coupled family in a frame the run created,
        a staged name collides, or a convergence threshold on a build without the
        command.
    """
    structure = case.fsi_external
    if structure is None:
        return []
    # The step's own names (its point files and its archive record) and the
    # files the plan stages beside them.
    reserved = set(STEP_NAMES) | {POST_FILE, CALLBACK_FILE, "fsi-provenance.json"}
    modal_files: dict[str, bytes] = {}
    if structure.modal is not None:
        from pyflightstream.fsi.modal_interface import MIRROR_ROOT, RESERVED, stage_modal

        _validate_modal(case, script, workflow)
        assert case.fluid is not None
        reserved.update(RESERVED)
        mirror = _symmetry(case) == "MIRROR"
        structure, modal_files = stage_modal(
            structure, Path(str(case.geometry)), case.fluid.density_kg_m3, mirror=mirror
        )
        if mirror:
            reserved.add(MIRROR_ROOT)
    _check_staged_names(case, structure, reserved)
    if structure.modal is None:
        modal_files[EXTERNAL_NODES_FILE] = _read_nodes(case, structure)
    family = structure.families[0]
    frame = _section_frame(case, script, family)
    boundaries = aeroelastic_surface_ids(case, script, [family], context="external FSI family")
    post = aeroelastic_post(script.version, exports=exports, updates=updates)
    manifest = structure.model_dump_json(indent=2, by_alias=True) + "\n"
    payloads: dict[str, str | bytes] = {
        **modal_files,
        EXTERNAL_MANIFEST: manifest,
        POST_FILE: post.render(),
        CALLBACK_FILE: (
            "from pyflightstream.fsi.cli import main\n"
            "raise SystemExit(main(['external', '--out', '.']))\n"
        ),
        "fsi-provenance.json": json.dumps(structure.provenance(portable=True), indent=2) + "\n",
        # FR-1095: the input itself, under the digest the record states for it
        # (the run refuses a source changed after the plan).
        Path(structure.source).name: Path(structure.source).read_bytes(),
    }
    _park_exchange_files(script, structure, payloads)
    if structure.modal is None:
        emit_aeroelastic_rbf_type(case, script)
    else:
        _refuse_a_frame_other_than_the_reference(
            case, script, frame, what="the modal wing sections", origin=(0.0, 0.0, 0.0)
        )
    script.emit("DELETE_AEROELASTIC_STRUCTURAL_NODES")
    script.emit("ASSIGN_AEROELASTIC_SURFACES", len(boundaries), list(boundaries))
    script.emit("ASSIGN_AEROELASTIC_COORDINATE_SYSTEMS", 1, [frame])
    if structure.modal is not None:
        script.emit(DIRECT_MORPHING_COMMAND, frame, DIRECT_MORPHING_NODES)
    else:
        script.emit("IMPORT_AEROELASTIC_STRUCTURAL_NODES", frame, "DISABLE", EXTERNAL_NODES_FILE)
    script.emit("SET_AEROELASTIC_WORKING_DIRECTORY", ".")
    script.emit("SET_AEROELASTIC_POST_PROCESSING_SCRIPT", POST_FILE)
    script.emit(
        "SET_AEROELASTIC_STRUCTURAL_EXECUTION_COMMAND", f'"{interpreter}" "{CALLBACK_FILE}"'
    )
    if workflow == "steady":
        script.emit(
            "SET_AEROELASTIC_ITERATIONS", structure.max_iterations or STEADY_AEROELASTIC_ITERATIONS
        )
    else:
        script.emit("SET_AEROELASTIC_ITERATIONS", 1)
        script.emit("SET_AEROELASTIC_COUPLING_IN_UNSTEADY", "ENABLE")
    if structure.convergence_threshold is not None:
        try:
            script.emit("SET_AEROELASTIC_CONVERGENCE_THRESHOLD", structure.convergence_threshold)
        except CommandNotInVersionError as error:
            raise CampaignConfigError(
                f"case {case.sim_id!r}: [coupling] convergence_threshold needs "
                f"SET_AEROELASTIC_CONVERGENCE_THRESHOLD, which FlightStream "
                f"{script.version.canonical} does not carry ({error}); remove the key on this "
                "build."
            ) from error
    return [dict(translation) for translation in post.surface_translations]
