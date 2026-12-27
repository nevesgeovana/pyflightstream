"""Post-processing emission: entries, plots and sections.

:func:`pproc_emissions` resolves the post-processing entries of a row,
:func:`_pproc_plots` emits the solver plots (one history per rotor), and
:func:`_pproc_sections` the surface sections. A new post-processing block
is resolved by :func:`pproc_emissions` and emitted by a function of this
module (or of ``_probes`` for a probe kind).
"""

from __future__ import annotations

from collections.abc import (
    Iterable,
    Iterator,
    Sequence,
)
from typing import Any

from pyflightstream._errors import (
    PyflightstreamError,
    PyflightstreamWarning,
    warn,
)
from pyflightstream._tokens import FAMILY_PLOT_GROUP
from pyflightstream.cases import (
    AXES_PLOT_COMPONENTS,
    AXES_PLOT_GROUP,
    EXPANDING_FRAMES,
    FORCE_PLOT_PARAMETERS,
    ROTOR_PLOT_GROUP_PREFIX,
    CampaignConfigError,
    PprocSpec,
    SimCase,
    classify_outputs,
    default_outputs,
    global_frame_plot_declarations,
    select_families,
)
from pyflightstream.cases._farfield_spec import FarfieldSpec
from pyflightstream.cases._skipped_families import (
    declared_names_the_geometry_lacks,
    note_the_families_a_row_lacks,
    saying_the_families_each_row_skips,
)
from pyflightstream.cases.farfield_inputs import (
    few_stations_warning,
    traced_family,
)
from pyflightstream.script import (
    Script,
)

from ._conventions import declared_run_type
from ._farfield import (
    _BLADE_STATIONS,
    _analyses,
    _blade_rotor,
    _covered,
    _entry_cases,
    _refuse,
    _selected,
    _spec,
    blade_loads_state,
    farfield_resolution,
    needs_fresh_probes,
)
from ._frames import (
    _emissions_the_row_places,
    _pproc_frame,
)
from ._motion import (
    _the_rotors_the_row_turns,
)
from ._names import (
    ORIGINAL_FRAME_SUFFIX,
    _and_the_frame_it_turned_from,
    _artifact_of,
    _inventory,
    _rotors_the_entry_cites,
    _selected_families,
    _skip_families_the_mesh_lacks,
)
from ._rows import (
    _required_int,
    _the_names_a_rotor_answers_to,
    _variable,
)
from ._vocabulary import (
    PASSAGE_POSITIONS_VARIABLE,
    QSTEADY_ROTOR,
    Frames,
)

#: The export each streamline part is written to, and how a warning names the part.
STREAMLINE_PARTS = {
    "surface": ("{name}_sls.txt", "[streamlines] surface lines"),
    "off_body": ("{name}_slo.txt", "[streamlines] off-body seed lines and tubes"),
}


def streamline_parts_the_row_skips(case: SimCase, workflow: str | None = None) -> dict[str, str]:
    """Return the ``[streamlines]`` parts this row does not trace, each with why (FR-1081).

    SKIPPED, NEVER REFUSED (refusals only for what no
    row can produce). A row coupling a structure traces none, because its
    exports run inside the aeroelastic post-processing script; a
    ``qsteady_rotor`` row traces no off-body line, because its field is
    solved in the rotor-fixed frame and a trace through it is unmeasured.
    The other rows of the same pproc artifact trace them. ``workflow`` is the
    row's run type where the case does not state it yet (matrix binding).
    """
    spec = case.pproc.streamlines if case.pproc is not None else None
    if spec is None:
        return {}
    if case.fsi is not None or case.fsi_external is not None:
        why = (
            "is not traced on a row that couples a structure (FSI), whose exports run "
            "inside the aeroelastic post-processing script; the uncoupled rows trace it"
        )
        traced = (("surface", spec.surface), ("off_body", spec.off_body))
        return {part: why for part, wanted in traced if wanted}
    if (workflow or declared_run_type(case)) == QSTEADY_ROTOR and spec.off_body:
        return {
            "off_body": (
                "is not traced on a qsteady_rotor row, whose field is solved in the "
                "rotor-fixed frame so an off-body trace through it is unmeasured; surface "
                "streamlines stay, and the unsteady_rotor rows trace these lines"
            )
        }
    return {}


@saying_the_families_each_row_skips(_the_names_a_rotor_answers_to, _artifact_of)  # FR-320
def pproc_emissions(
    case: SimCase,
    frame: str,
    families: str | Sequence[str],
    inventory: Sequence[str],
    is_blade,
    what: str,
    frames: Frames,
    *,
    blades_only: bool = False,
) -> list[tuple[str, list[str], str]]:
    """Return one ``(frame, families, label)`` per emission the entry stands for (FR-65).

    ``blades_only`` is FR-75 and it is set by the SECTIONS path alone. A
    sectional CUT of a whole rotor is not a quantity: the blades lie at
    different azimuths, so one plane through the set crosses each of them
    somewhere different and the station it reports is a station of nothing. A
    rotor's total FORCE is a real quantity, so the plots path leaves it False
    and still emits the rotor beside its blades.

    ONE RULE FOR EVERY POST-PROCESSING ENTRY, which is why this takes a
    frame and a family selection rather than a plot group: a section
    distribution cites the same frame kinds and means the same thing by
    them, and a second implementation of one rule is how the two come to
    disagree.

    THE FRAME DECIDES, which is why there is no `expand` key: a reader who
    has said which frame a quantity is measured in has already said how
    many of it there are.

    * a frame the run creates or the reference declares: ONE emission over
      the whole cited set, and a rotor name in that set is its own union;
    * ``SMRP`` or ``RMRP``: one per ROTOR, in that rotor's own frame,
      labelled with the rotor's alias;
    * ``LOCAL_AXIS``: one per BLADE, in that blade's frame, labelled with
      the blade's family, PLUS one for the rotor's general families, which
      have no local axis of their own and ride the rotor's;
    * ``each``: one per family in the common frame the entry names.
    """
    # THE FRAME SELECTS THIS PATH, not the entry's arity. `each_blade` is
    # also one per blade, and expands through the FAMILY selector over the
    # entry's frame. That path needs no declared rotor in the reference.
    kind = EXPANDING_FRAMES.get(frame.strip().upper())
    if kind is None:
        return [
            emission
            for selected in _selected_families(case, families, inventory, is_blade, what)
            for emission in _and_the_frame_it_turned_from(
                frame, selected, selected[0] if selected else "", frames
            )
        ]
    rotors = _rotors_the_entry_cites(case, families)
    if not rotors and (
        _skip_families_the_mesh_lacks(case, families, inventory, what) or not case.rotors
    ):
        # A REFERENCE THAT DECLARES NO ROTOR AT ALL is a CONFIGURATION with
        # no rotor, not a misspelling, and the entry is skipped the way an
        # entry whose families the mesh lacks is skipped. This is what lets
        # one post-processing artifact serve a wing, a body and a twin,
        # which is the artifact's whole economy: p001 carries the rotor
        # plots and the wing rows citing it simply do not emit them.
        #
        # References declaring rotors also skip known families absent on this row.
        return []
    if not rotors:
        declared = ", ".join(sorted(case.rotors)) or "none"
        aliases = ", ".join(sorted(case.aliases)) or "none"
        raise CampaignConfigError(
            f"case {case.sim_id!r}: {what} of {_artifact_of(case)} is measured in "
            f"{frame}, which is a frame per "
            f"{'rotor' if kind == 'rotor' else 'blade'}, and its families "
            f"{families!r} reach no rotor of the reference. On a frame that expands "
            f"per rotor the families name a ROTOR, an alias whose families one rotor "
            f"owns, or 'all'; the rotors this reference declares are {declared} and "
            f"the aliases are {aliases}. The selection names an undeclared family or "
            "a family present on this row that belongs to no rotor. Correct the selector."
        )
    carried = {name.casefold() for name in inventory}
    emissions: list[tuple[str, list[str], str]] = []
    placed = {name for name, index in frames.items() if index is not None}
    for alias, inside in rotors:
        block = case.rotors[alias]
        # AN EMPTY `inside` IS THE WHOLE ROTOR, which is what naming the
        # rotor itself asks for; anything else is the part of it the entry
        # actually cited, so an entry asking for the hub gets the hub.
        asked = {family.casefold() for family in inside}
        if kind == "rotor":
            owned = [
                family
                for family in (*block.families_general, *block.families_blades)
                if family.casefold() in carried and (not asked or family.casefold() in asked)
            ]
            if owned:
                emissions.extend(
                    _and_the_frame_it_turned_from(
                        f"{alias}_{frame.strip().upper()}", owned, alias, frames
                    )
                )
            continue
        for number, family in enumerate(block.families_blades, start=1):
            if family.casefold() in carried and (not asked or family.casefold() in asked):
                emissions.append((f"{alias}_RMRP{number}", [family], family))
        general = [
            family
            for family in block.families_general
            if family.casefold() in carried and (not asked or family.casefold() in asked)
        ]
        if general and not blades_only:
            # THE HUB AND THE SPINNER HAVE NO LOCAL AXIS OF THEIR OWN: their
            # local frame IS the rotor's, which is what makes the spinner
            # ride the hub (FR-59). One emission for them, in that frame.
            #
            # FR-75 LEAVES IT OUT OF A SECTION DISTRIBUTION, and only of that.
            # This emission is the one that cuts "the rotor as a whole", and a
            # cut of a rotor crosses its blades at different azimuths, so the
            # station it reports is a station of nothing. The count came from a
            # licensed probe on the template's row 1003 that no committed report
            # records: a `LOCAL_AXIS` entry over PUSHER emitted FOUR distributions,
            # three in the blade frames and a fourth in the rotor's own. The force plot
            # keeps all four, because a rotor's total force IS a quantity.
            emissions.append((f"{alias}_RMRP", general, alias))
    # A ROW THAT DOES NOT TURN THE ROTOR PLACES NONE OF ITS FRAMES, and one
    # artifact serves a steady row and a rotor row: that is the whole point
    # of the skip rule, and FR-65 draws the line where it draws every other
    # one. An undeclared selector or present nonrotor family is refused
    # above; an entry whose frames this RUN did not create is
    # left out, exactly as an entry whose families the geometry lacks is.
    kept = [emission for emission in emissions if emission[0] in placed]
    dropped = [emission[0] for emission in emissions if emission[0] not in placed]
    if dropped:
        # Warn once per entry and name every unplaced emission (FR-65), even
        # when other emissions of the same entry produce a plot. A partly
        # populated plot must not hide an absent rotor's emissions.
        missing = (
            "none of those frames"
            if not kept
            else f"{len(kept)} of the {len(emissions)} frames it expands over"
        )
        warn(
            f"case {case.sim_id!r}: {what} of {_artifact_of(case)} is measured in "
            f"{frame}, one per {kind}, and this run created {missing} "
            f"({', '.join(dropped)} not placed; placed: "
            f"{', '.join(sorted(placed)) or 'none'}), so "
            f"{'the entry is left out' if not kept else 'those emissions are left out'}. "
            "A row that does not turn a rotor places none of its frames, which is the "
            "same rule that lets one artifact serve a wing-body and a rotor row.",
            PyflightstreamWarning,
            stacklevel=2,
        )
    return kept


def _emit_the_force_plots(
    script: Script,
    parameters: Sequence[str],
    *,
    frame: int,
    name: str,
    indices: list[int],
    emitted: set[str],
) -> None:
    """Emit one force plot per parameter of a group, naming each ``{parameter}_{group}``."""
    for short in parameters:
        parameter, units = FORCE_PLOT_PARAMETERS[short]
        emitted.add(f"{short}_{name}")
        if indices:
            script.emit(
                "UNSTEADY_SOLVER_NEW_FORCE_PLOT",
                frame=frame,
                units=units,
                parameter=parameter,
                name=f"{short}_{name}",
                boundaries=len(indices),
                boundary_indices=indices,
            )
        else:
            script.emit(
                "UNSTEADY_SOLVER_NEW_FORCE_PLOT",
                frame=frame,
                units=units,
                parameter=parameter,
                name=f"{short}_{name}",
                boundaries=-1,
            )


def _the_fields_ask_for_plots(pproc: PprocSpec) -> bool:
    """Whether the artifact's probes or sections need the plots cleared first."""
    return bool(
        pproc.surface_probes
        or (pproc.volume_section is not None and pproc.volume_section.kind != "default")
        or any(
            (entry.field_formats or entry.reusable_inflow) and entry.kind != "default"
            for entry in pproc.probes
        )
    )


def _pproc_plots(case: SimCase, script: Script, frames: Frames) -> None:
    """Emit the force plots and the fluid plots the pproc artifact defines.

    Force plots come one per group and parameter, in the artifact's
    order, named ``{parameter}_{group}`` as the reference plot files were, sampled
    in COEFFICIENTS for the four coefficients and NEWTONS for the six
    loads; a group whose families the geometry does not carry is left
    out, and ``all`` takes the command's own every-boundary form. Fluid
    plots come one per vertex and parameter along the probe lines, named
    ``{parameter}{n}`` with n counting vertices across the lines.
    Emitted right after the frames, before the solver settings, which is
    where the reference scripts placed them and before the solver they record.
    """
    pproc = case.pproc
    if pproc is None:
        return
    # FR-418: a normal entry's field is read from the probe-points export, so
    # it asks nothing of the plots.
    if _the_fields_ask_for_plots(pproc):
        script.emit("UNSTEADY_SOLVER_DELETE_ALL_PLOTS")
    inventory = _inventory(script)
    emitted: set[str] = set()
    owners: dict[str, int] = {}
    for position, group in enumerate(pproc.plots.groups):
        what = f"plot group {group.name!r}"
        emissions = pproc_emissions(
            case, group.frame, group.families, inventory, pproc.is_blade, what, frames
        )
        for frame_name, families, label in _emissions_the_row_places(case, frames, what, emissions):
            frame = _pproc_frame(case, frames, frame_name, what, families)
            name = group.name.format(family=label) if "{family}" in group.name else group.name
            # THE TWO READINGS OF ONE ROTATED HUB NEED TWO NAMES, or the
            # second plot overwrites the first under one file name and the
            # study loses the half it asked for. The suffix is the frame's
            # own, so a reader who sees the file knows which frame it is in
            # without opening it (FR-71).
            if frame_name.endswith(ORIGINAL_FRAME_SUFFIX):
                name = f"{name}{ORIGINAL_FRAME_SUFFIX}"
            indices = [script.resolve_boundary(f, context="pproc plot") for f in families]
            if pproc.plots.parameters:
                # Two groups formatting to one name write one file twice: the second plot
                # would overwrite the first and the study would lose the half it asked for.
                if owners.setdefault(name, position) != position:
                    raise CampaignConfigError(
                        f"case {case.sim_id!r}: plot group {group.name!r} of "
                        f"{_artifact_of(case)} writes the name {name!r}, which another plot "
                        "group of it already writes; give each group a name of its own."
                    )
                script.plot_groups.append(
                    {
                        "name": name,
                        "frame": frame_name,
                        "families": list(families or inventory),
                        "parameters": list(pproc.plots.parameters),
                    }
                )
            _emit_the_force_plots(
                script,
                pproc.plots.parameters,
                frame=frame,
                name=name,
                indices=indices,
                emitted=emitted,
            )
    _plot_each_rotors_own_history(case, script, frames, inventory, emitted)
    _plot_each_familys_history(script, frames, inventory, emitted)
    # THE SIX COMPONENTS IN THE GLOBAL FRAME, ADDED WHERE THE ARTIFACT PLOTS THEM FOR
    # NO GROUP OF IT. The unsteady polar's axis coefficients are built from
    # the forces and moments of the whole configuration in the MRP frame; a rotor's
    # own frame is not the geometry's axes. An artifact that plots them already is
    # left exactly as it is, so its script does not change by a byte.
    if global_frame_plot_declarations(pproc):
        return
    # ONLY WHERE THE RUN HAS THAT FRAME. It is created from the reference artifact's
    # moment point, and a row with none gets no such plots rather than a refusal:
    # this is the package's addition, and an addition may not cost a run.
    if not isinstance(frames.get(_GLOBAL_FRAME), int):
        return
    frame = _pproc_frame(case, frames, _GLOBAL_FRAME, "the axes plot group", [])
    parameters = [
        short for short in AXES_PLOT_COMPONENTS if f"{short}_{AXES_PLOT_GROUP}" not in emitted
    ]
    if parameters:
        script.plot_groups.append(
            {
                "name": AXES_PLOT_GROUP,
                "frame": _GLOBAL_FRAME,
                "families": list(inventory),
                "parameters": parameters,
            }
        )
    for short in AXES_PLOT_COMPONENTS:
        name = f"{short}_{AXES_PLOT_GROUP}"
        if name in emitted:
            continue
        parameter, units = FORCE_PLOT_PARAMETERS[short]
        script.emit(
            "UNSTEADY_SOLVER_NEW_FORCE_PLOT",
            frame=frame,
            units=units,
            parameter=parameter,
            name=name,
            boundaries=-1,
        )


#: The frame of the geometry itself, as a pproc artifact spells it.
_GLOBAL_FRAME = "MRP"


def _plot_each_familys_history(
    script: Script, frames: Frames, inventory: Sequence[str], emitted: set[str]
) -> None:
    """Plot the six components of EVERY family, in the global MRP frame (PFS-2231).

    The FAM files of an unsteady point are the window average of each family's
    force and moment history, so every unsteady row declares one ``MRP_<family>``
    group per boundary of the opened inventory, whether or not the pproc asks; a
    name the pproc already plots is left as it is. ONLY WHERE THE RUN HAS THE
    GLOBAL FRAME, for the reason the axes group states: an addition may not cost
    a run.
    """
    frame = frames.get(_GLOBAL_FRAME)
    if not isinstance(frame, int):
        return
    for family in inventory:
        name = FAMILY_PLOT_GROUP.format(family=family)
        parameters = [short for short in AXES_PLOT_COMPONENTS if f"{short}_{name}" not in emitted]
        if not parameters:
            continue
        index = script.resolve_boundary(family, context="family plot group")
        script.plot_groups.append(
            {"name": name, "frame": _GLOBAL_FRAME, "families": [family], "parameters": parameters}
        )
        _emit_the_force_plots(
            script, parameters, frame=frame, name=name, indices=[index], emitted=emitted
        )


def _plot_each_rotors_own_history(
    case: SimCase, script: Script, frames: Frames, inventory: Sequence[str], emitted: set[str]
) -> None:
    """Plot the six components of each rotor the row turns, over ITS families, in MRP.

    The rotor table of an unsteady point is the window average of that history.
    It was looked for under a name no run printed, so every unsteady rotor table
    held the last time step. An artifact that already plots the six over exactly a
    rotor's families in the global frame is left as it is for that rotor; the
    products stage finds either through
    :func:`pyflightstream.post.products.rotor_plot_source`.

    ONLY WHERE THE RUN HAS THE GLOBAL FRAME, for the reason the axes group states:
    an addition may not cost a run.
    """
    pproc = case.pproc
    frame = frames.get(_GLOBAL_FRAME)
    if pproc is None or not isinstance(frame, int) or not case.rotors:
        return
    turning, _lost = _the_rotors_the_row_turns(case)
    aliases = [alias for alias, _view, _speed in turning]
    if not aliases and len(case.rotors) == 1:
        # A row stating its one rotor with flat keys turns it all the same.
        aliases = list(case.rotors)
    plotted = set(AXES_PLOT_COMPONENTS) <= set(pproc.plots.parameters)
    for alias in aliases:
        block = case.rotors.get(alias)
        if block is None:
            continue
        own = [
            family
            for chosen in select_families(
                block.members,
                inventory,
                pproc.is_blade,
                _the_names_a_rotor_answers_to(case),
                strict=False,
            )
            for family in chosen
        ]
        if not own:
            continue
        declared = False
        for group in pproc.plots.groups:
            if group.frame.strip().upper() != _GLOBAL_FRAME or "{family}" in group.name:
                continue
            try:
                resolved = select_families(
                    group.families,
                    inventory,
                    pproc.is_blade,
                    _the_names_a_rotor_answers_to(case),
                    strict=False,
                )
            except CampaignConfigError:
                continue
            if plotted and any(set(families) == set(own) for families in resolved):
                declared = True
        if declared:
            continue
        # G42: THE NAME IS TAKEN, SAID BEFORE THE SEAT IS SPENT. A pproc
        # group named like the automatic one (`ROTOR_{family}` in a rotor's own
        # frame) emits these names first; the run
        # keeps that group and writes no global-frame history for the rotor, so
        # the post cannot write its table. A warning, never a refusal or a rename.
        taken = [
            f"{short}_{ROTOR_PLOT_GROUP_PREFIX}{alias}"
            for short in AXES_PLOT_COMPONENTS
            if f"{short}_{ROTOR_PLOT_GROUP_PREFIX}{alias}" in emitted
        ]
        if taken:
            warn(
                f"case {case.sim_id!r}: a plot group of the pproc "
                f"{case.pproc_id or '(unnamed)'} takes the name "
                f"{ROTOR_PLOT_GROUP_PREFIX}{alias} ({', '.join(taken)}), which the rotor "
                f"table of rotor {alias!r} reads from the automatic group over its "
                "families in the global frame. The run keeps the pproc's group and "
                f"writes no automatic one under {', '.join(taken)}; the other components of the "
                "automatic group are still written, but the post needs all six, so it will "
                "not write that rotor table. "
                "Rename the pproc's group (for example SHAFT_{family}) to keep both.",
                PyflightstreamWarning,
                stacklevel=2,
            )
        indices = [script.resolve_boundary(family, context="rotor plot group") for family in own]
        parameters = [
            short
            for short in AXES_PLOT_COMPONENTS
            if f"{short}_{ROTOR_PLOT_GROUP_PREFIX}{alias}" not in emitted
        ]
        if parameters:
            script.plot_groups.append(
                {
                    "name": f"{ROTOR_PLOT_GROUP_PREFIX}{alias}",
                    "frame": _GLOBAL_FRAME,
                    "families": list(own),
                    "parameters": parameters,
                }
            )
        for short in AXES_PLOT_COMPONENTS:
            name = f"{short}_{ROTOR_PLOT_GROUP_PREFIX}{alias}"
            if name in emitted:
                continue
            parameter, units = FORCE_PLOT_PARAMETERS[short]
            emitted.add(name)
            script.emit(
                "UNSTEADY_SOLVER_NEW_FORCE_PLOT",
                frame=frame,
                units=units,
                parameter=parameter,
                name=name,
                boundaries=len(indices),
                boundary_indices=indices,
            )


def _pproc_sections(case: SimCase, script: Script, frames: Frames) -> None:
    """Emit the declared section distributions, then the one the far field adds (FR-1046)."""
    _declared_sections(case, script, frames)
    farfield_sections(case, script, frames)
    farfield_blade_sections(case, script, frames)


def _section_targets(
    script: Script, inventory: Sequence[str], placed: Iterable[tuple[str, list[str], str]]
) -> Iterator[tuple[str, list[str], int | None]]:
    """Keep each frame and declaration in order, splitting only its selected boundaries."""
    for frame, families, _label in placed:
        if families:
            for family in families:
                yield frame, [family], script.resolve_boundary(family, context="pproc section")
        else:
            # The all selector includes duplicate labels omitted by the name inventory.
            surviving = script.entities.boundary_indices()
            indices = surviving if surviving is not None else range(1, len(inventory) + 1)
            if len(indices) <= 1:
                # The all selector used to record an empty family list. Keep that
                # layout and command intact whenever no split is needed.
                yield frame, [], next(iter(indices), None)
                continue
            by_index = {
                number: name for name, number in script.entities.labels("boundaries").items()
            }
            for index in indices:
                yield frame, [by_index[index]] if index in by_index else [], index


def _declared_sections(case: SimCase, script: Script, frames: Frames) -> None:
    """Emit one NEW_SURFACE_SECTION_DISTRIBUTION per family and plane.

    An entry's families are resolved through the opened inventory in the
    order the entry lists them, families the geometry does not carry
    being left out as the reference driver left them out, and an entry resolving
    to none is skipped.

    The caller owns the emission station and its evidence (FR-83).
    `_script_tail` places this between `INITIALIZE_SOLVER` and `START_SOLVER`,
    matching the reference recorded scripts.
    """
    pproc = case.pproc
    if pproc is None or not pproc.sections.distributions:
        return
    inventory = _inventory(script)
    sections = pproc.sections
    for position, entry in enumerate(sections.distributions, start=1):
        what = f"section distribution {position}"
        # Resolve the frame and mesh selection first. Even in a shared frame,
        # the solver must cut each family separately (FR-83).
        emissions = pproc_emissions(
            case,
            entry.frame,
            entry.families,
            inventory,
            pproc.is_blade,
            what,
            frames,
            blades_only=True,  # FR-75
        )
        placed = _emissions_the_row_places(case, frames, what, emissions)
        for frame_name, families, index in _section_targets(script, inventory, placed):
            frame = _pproc_frame(case, frames, frame_name, "a section distribution", families)
            # THE SYMMETRY SWITCH IS WRITTEN ONLY WHERE THE BUILD HAS IT.
            # The builds before 26.120 take no INCLUDE_SYMMETRY, and writing
            # `DISABLE` there refused every section distribution on them even
            # though a distribution that excludes the symmetry copy is exactly
            # what such a build computes. So a build without the argument gets
            # none when the pproc asks for none, and is refused by name when it
            # asks to include the copy; a build with the argument is unchanged.
            takes_symmetry = _SECTION_SYMMETRY_ARG in {
                arg.name for arg in script.entry(SECTION_DISTRIBUTION_COMMAND).args
            }
            if sections.include_symmetry and not takes_symmetry:
                raise CampaignConfigError(
                    f"case {case.sim_id!r}: the pproc artifact asks section distributions to "
                    f"include the symmetry copy (include_symmetry = true), and FlightStream "
                    f"{script.version.canonical} has no INCLUDE_SYMMETRY in "
                    f"{SECTION_DISTRIBUTION_COMMAND}. Set include_symmetry = false for this "
                    "build, or run the row on a build whose distributions take the switch."
                )
            symmetry = (
                {"include_symmetry": "ENABLE" if sections.include_symmetry else "DISABLE"}
                if takes_symmetry
                else {}
            )
            for plane in entry.planes:
                script.section_blocks.append(
                    {
                        "distribution": position,
                        "distribution_families": entry.families,
                        **(
                            {"frame_index": frame}
                            if pproc.products.boundary_layer_integrals
                            or case.fsi is not None
                            or case.fsi_external is not None
                            else {}
                        ),
                        "families": [str(family) for family in families],
                        "plane": str(plane),
                        "frame": "" if frame_name is None else str(frame_name),
                        "count": int(entry.count if entry.count is not None else sections.count),
                    }
                )
                script.emit(
                    SECTION_DISTRIBUTION_COMMAND,
                    frame=frame,
                    plane=plane,
                    # FR-76: the entry's own where it states one, the
                    # artifact's where it does not.
                    num_sections=(entry.count if entry.count is not None else sections.count),
                    plot_direction=str(
                        entry.plot_direction
                        if entry.plot_direction is not None
                        else sections.plot_direction
                    ),
                    **symmetry,
                    surfaces=int(index is not None),
                    surface_indices=[index] if index is not None else [],
                )


def row_outputs(case: SimCase, workflow: str) -> list[str]:
    """Return the outputs a matrix row naming a run type declares, over its geometry.

    The pproc artifact's :meth:`~pyflightstream.cases.PprocSpec.outputs` for
    the row's run type, with one rule for the section Cp plot and its export:
    omit both where no section distribution cuts a family in the row's geometry.
    This is where :func:`_pproc_sections` omits every entry. Declaring that plot
    without a section would require a file the solver cannot write and produce
    FAILED_INCOMPLETE_OUTPUT. Every other output is the artifact's, and the plot
    remains where any section is cut or the geometry's inventory is unknown.

    Parameters
    ----------
    case : SimCase
        The bound row: its pproc artifact, inventory, aliases and rotors.
    workflow : str
        The row's run type; one starting with ``unsteady`` is unsteady.

    Returns
    -------
    list of str
        The declared output names, their ``{name}`` placeholder unrendered.
    """
    unsteady = workflow.startswith("unsteady")
    # FR-1085: the trajectory a SIXDOF row's input exports joins its outputs.
    trajectory = (
        ["{name}_trajectory_6dof.txt"]
        if unsteady and case.sixdof is not None and case.sixdof.export.trajectory
        else []
    )
    pproc = case.pproc
    if pproc is None:
        return default_outputs(unsteady) + trajectory
    names = pproc.outputs(unsteady)
    # A STREAMLINE PART THE ROW DOES NOT TRACE IS NOT EXPORTED EITHER (FR-1081).
    skipped = {STREAMLINE_PARTS[part][0] for part in streamline_parts_the_row_skips(case, workflow)}
    names = [name for name in names if name not in skipped]
    if (
        workflow == "qsteady_rotor"
        and pproc.exports.get("debug_fsm", False)
        and str(_variable(case, "SYMMETRY") or "").upper() != "PERIODIC"
    ):
        count = (
            _required_int(
                case, PASSAGE_POSITIONS_VARIABLE, quantity="count of clockings", unit="positions"
            )
            if _variable(case, PASSAGE_POSITIONS_VARIABLE) is not None
            else 1
        )
        names = [name for name in names if not name.endswith("_debug.fsm")]
        names += [f"{{name}}_c{index}_debug.fsm" for index in range(count)]
    plot = classify_outputs(names).get("plot_sections_cp")
    if plot is None or case.inventory is None or _cuts_a_section(case, pproc, case.inventory):
        # FR-1046: the exports the far field reads; none without [[farfields]].
        return farfield_outputs(case, workflow, names + trajectory)
    return farfield_outputs(case, workflow, [name for name in names if name != plot] + trajectory)


def _cuts_a_section(case: SimCase, pproc: PprocSpec, inventory: Sequence[str]) -> bool:
    """Whether a section distribution of ``pproc`` can cut a surface of ``inventory``.

    The builder's rule, read before the script exists. An entry in a common
    frame selects its families as :func:`_pproc_sections` does, through
    :func:`~pyflightstream.cases.select_families` with the same aliases, and
    cuts nothing where that selects none. An entry in a frame per rotor or per
    blade expands over the frames the run places, which are not known here, so
    it counts as cutting wherever a BLADE family is carried (the builder lays
    sections over blades only, FR-75, so a hub family alone cuts none); an entry
    the selector refuses counts too, so that the builder refuses it as before. The
    plot is left out only where no section can be cut.
    """
    names = _the_names_a_rotor_answers_to(case)
    carried = {name.casefold() for name in inventory}
    on_a_rotor = any(
        family.casefold() in carried
        for block in case.rotors.values()
        for family in block.families_blades
    )
    for entry in pproc.sections.distributions:
        if entry.frame.strip().upper() in EXPANDING_FRAMES:
            if on_a_rotor:
                return True
            continue
        try:
            if select_families(
                entry.families, inventory, pproc.is_blade, aliases=names, strict=False
            ):
                return True
        except PyflightstreamError:
            return True
    return False


#: The section command, and the argument only the builds from 26.120 take. The
#: command's one home (AD-10): post.superfile reads a super file with it.
SECTION_DISTRIBUTION_COMMAND = "NEW_SURFACE_SECTION_DISTRIBUTION"
_SECTION_SYMMETRY_ARG = "include_symmetry"

#: Every command that adds a surface section or takes one away, the builder's
#: distribution among them. A script carrying none of them changes no section.
_SURFACE_SECTION_COMMANDS = frozenset(
    {
        SECTION_DISTRIBUTION_COMMAND,
        "CREATE_NEW_SURFACE_SECTION",
        "DELETE_SURFACE_SECTION",
        "DELETE_ALL_SURFACE_SECTIONS",
    }
)


def creates_surface_sections(text: str) -> bool:
    r"""Say whether a rendered script adds or removes a surface section.

    A script for which this is False changed no section, so the empty list is
    its whole section layout: the sections of its export, if any, are the ones
    the opened file carried. The run records that layout, and the post reads
    it off the recorded script of a record written before the run did. A line
    is read as a command by its first word, as the script renders one, and a
    ``#`` comment is not a command.

    Parameters
    ----------
    text : str
        A rendered script.

    Returns
    -------
    bool
        True when any line is ``NEW_SURFACE_SECTION_DISTRIBUTION``,
        ``CREATE_NEW_SURFACE_SECTION``, ``DELETE_SURFACE_SECTION`` or
        ``DELETE_ALL_SURFACE_SECTIONS``, whichever route wrote it.

    Examples
    --------
    >>> creates_surface_sections("START_SOLVER\nEXPORT_ALL_SURFACE_SECTIONS\nA_cp.txt\n")
    False
    >>> creates_surface_sections("# NEW_SURFACE_SECTION_DISTRIBUTION\nSTART_SOLVER\n")
    False
    >>> creates_surface_sections("NEW_SURFACE_SECTION_DISTRIBUTION\nFRAME 2\n")
    True
    """
    return any(
        line.split(" ", 1)[0].strip() in _SURFACE_SECTION_COMMANDS for line in text.splitlines()
    )


# --- FR-1046: the outputs and the section distributions the far field reads ---

#: The command of a surface section distribution the far field adds.
_SECTION_COMMAND = "NEW_SURFACE_SECTION_DISTRIBUTION"


def farfield_outputs(case: SimCase, workflow: str, names: Sequence[str]) -> list[str]:
    """Return ``names`` with the exports the far field reads added (FR-1046).

    An ``[exports]`` entry set to false that the far field needs is turned on
    for this row, with a WARNING naming the entry and the analysis.
    """
    entries = _entry_cases(case)
    if entries:
        for entry in entries:
            names = farfield_outputs(entry, workflow, names)
        return list(names)
    spec = _spec(case)
    if spec is None:
        return list(names)
    wanted = _wanted_exports(case, spec)
    out = list(names)
    present = classify_outputs(out)
    exports = dict(case.pproc.exports) if case.pproc is not None else {}
    for kind, template, analysis in wanted:
        if kind in present:
            continue
        if exports.get(kind) is False:
            warn(
                f"case {case.sim_id!r}: [exports] {kind} = false in the pproc artifact "
                f"{case.pproc_id!r}, and the far field's {analysis} needs it; it is turned on "
                "for this row (FR-1046).",
                PyflightstreamWarning,
                stacklevel=2,
            )
        out.append(template)
    return out


def _wanted_exports(case: SimCase, spec: FarfieldSpec) -> list[tuple[str, str, str]]:
    """Return the exports one entry reads: kind, file template and the analysis."""
    analyses = _analyses(spec, case)
    wanted: list[tuple[str, str, str]] = []
    if "trefftz:sections" in analyses:
        wanted.append(("sectional_loads", "{name}_sloads.txt", "trefftz:sections"))
    elif blade_loads_state(case, spec)[0] in ("reused", "added"):
        # P0470-FFR: the rotor's disk total-pressure correction reads the blade loads.
        wanted.append(("sectional_loads", "{name}_sloads.txt", "the rotor disk correction"))
    if "trefftz:wake" in analyses:
        wanted.append(("vtk", "{name}.vtk", "trefftz:wake"))
    if needs_fresh_probes(case):
        # FR-1052: the far field owns a conventional probe-points export,
        # independent of the declared entries' sampling kinds.
        wanted.append(("farfield_probes", "{name}_farfield_survey.txt", "trefftz:plane or ledgers"))
    return wanted


def _warn_few_stations(
    case: SimCase, inventory: Sequence[str], reused: Sequence[str], mirror: bool
) -> None:
    """Warn per reused family whose declared distribution has too few stations (FR-1019).

    The stations per side of a family are those of the densest declared
    distribution that covers it: its count on a mirrored half model, half its
    count on a full one, as the plan lays its own (``stations`` per side).
    """
    spec = _spec(case)
    if case.pproc is None or spec is None or spec.trefftz is None or not reused:
        return
    sections = case.pproc.sections
    aliases = _the_names_a_rotor_answers_to(case)
    per_side: dict[str, int] = {}
    for entry in sections.distributions:
        if "XZ" not in entry.planes or entry.frame.strip().upper() not in ("MRP", "REFERENCE"):
            continue
        count = int(entry.count or sections.count)
        side = count if mirror else count // 2
        for group in select_families(
            entry.families, inventory, case.pproc.is_blade, aliases, strict=False
        ):
            name = traced_family(group, inventory)
            if name is not None:
                per_side[name] = max(per_side.get(name, 0), side)
    for name in reused:
        few = few_stations_warning(name, per_side.get(name, 0), spec.trefftz.stations)
        if few:
            warn(f"case {case.sim_id!r}: {few}.", PyflightstreamWarning, stacklevel=3)


def farfield_sections(case: SimCase, script: Script, frames: Any) -> None:
    """Add the section distribution Trefftz A needs over the uncovered families (FR-1046)."""
    entries = _entry_cases(case)
    if entries:
        for entry in entries:
            farfield_sections(entry, script, frames)
        return
    spec = _spec(case)
    if spec is None or "trefftz:sections" not in _analyses(spec, case):
        return
    resolution = farfield_resolution(case, script)
    if resolution is None:
        return
    _refuse(case, resolution)
    inventory = _inventory(script)
    covered = _covered(case, inventory)
    selected = _selected(case, spec, inventory)
    if selected and spec.families is not None:
        # FR-3456: traced over the families the row carries; the plan names the others (FR-320).
        aliases = _the_names_a_rotor_answers_to(case)
        lacked = declared_names_the_geometry_lacks(spec.families, inventory, aliases)
        what = f"[[farfields]] entry {spec.name!r}"
        note_the_families_a_row_lacks(case.sim_id, _artifact_of(case), what, lacked)
    missing = [name for name in selected if name not in covered]
    stations = spec.trefftz.stations if spec.trefftz is not None else 80
    mirror = str(_variable(case, "SYMMETRY") or "").strip().upper() == "MIRROR"
    _warn_few_stations(case, inventory, [name for name in selected if name in covered], mirror)
    if not missing:
        return
    count = stations if mirror else 2 * stations
    frame = _pproc_frame(case, frames, "MRP", "the far-field section distribution", missing)
    args = {arg.name for arg in script.registry.for_version(script.version)[_SECTION_COMMAND].args}
    sections = spec_sections(case)
    first = max(len(sections.distributions), len(script.section_blocks))
    for offset, name in enumerate(missing, start=1):
        index = script.resolve_boundary(name, context="far-field section")
        script.section_blocks.append(
            {
                "distribution": first + offset,
                "distribution_families": [name],
                "families": [name],
                "plane": "XZ",
                "frame": "MRP",
                "count": count,
            }
        )
        script.emit(
            _SECTION_COMMAND,
            frame=frame,
            plane="XZ",
            num_sections=count,
            plot_direction=str(sections.plot_direction),
            **({"include_symmetry": "DISABLE"} if "include_symmetry" in args else {}),
            surfaces=1,
            surface_indices=[index],
        )


def farfield_blade_sections(case: SimCase, script: Script, frames: Any) -> None:
    """Add one distribution per blade in its own frame for a rotor's disk loading (P0470-FFR)."""
    done: set[str] = set()
    for entry in _entry_cases(case) or [case]:
        spec = _spec(entry)
        if spec is None or not {"ledgers", "trefftz:power"} & set(_analyses(spec, entry)):
            continue
        state, reason = blade_loads_state(entry, spec)
        if state == "not_applicable":
            warn(f"case {case.sim_id!r}: {reason}", PyflightstreamWarning, stacklevel=2)
        found = _blade_rotor(entry, spec)
        if state != "added" or found is None or found[0] in done:
            continue
        alias, block = found
        done.add(alias)
        span = block.blade1.zero.lstrip("+-").upper()
        plane = "".join(letter for letter in "XYZ" if letter != span)
        sections = spec_sections(case)
        args = {
            arg.name for arg in script.registry.for_version(script.version)[_SECTION_COMMAND].args
        }
        inventory = set(_inventory(script))
        for number, family in enumerate(block.families_blades, start=1):
            frame = frames.get(f"{alias}_RMRP{number}")
            if family not in inventory or not isinstance(frame, int):
                continue
            index = script.resolve_boundary(family, context="far-field blade section")
            script.section_blocks.append(
                {
                    "distribution": max(len(sections.distributions), len(script.section_blocks))
                    + 1,
                    "distribution_families": [family],
                    "families": [family],
                    "plane": plane,
                    "frame": f"{alias}_RMRP{number}",
                    "count": _BLADE_STATIONS,
                }
            )
            script.emit(
                _SECTION_COMMAND,
                frame=frame,
                plane=plane,
                num_sections=_BLADE_STATIONS,
                plot_direction=str(sections.plot_direction),
                **({"include_symmetry": "DISABLE"} if "include_symmetry" in args else {}),
                surfaces=1,
                surface_indices=[index],
            )


def spec_sections(case: SimCase) -> Any:
    """Return the row's ``[sections]`` table; a row with ``[[farfields]]`` has a pproc."""
    if case.pproc is None:
        raise CampaignConfigError(f"case {case.sim_id!r}: the far field needs a pproc artifact")
    return case.pproc.sections
