"""The setup keys of a preset: the command each reaches, and the tables some of them hold.

Pipeline role: vocabulary, read by :class:`pyflightstream.cases.SolverSettings`
while the package loads, by the generated input glossary, by the setup
standards and by the setup-key audit (FR-319). It imports pydantic, the
command database and modules below the cases only, so the package root may
import it at load time.

ONE TABLE, THE ONE THE AUDIT WALKS. :data:`SOLVER_SETTING_COMMANDS` names the
solver command every setup key reaches. The audit of the Solver Settings,
Advanced Settings, Runtime Settings, Unsteady Solver and Solver Analysis
chapters (RPT-106) reads it to decide which choosable command has a key, and
its test fails when a command marked covered names a key this table does not
route to that command.

THE TABLE ADDED BY FR-319 is the Unsteady Solver chapter's per-step action,
the one choosable command of that chapter the audit found with no key and a
command on 26.124. It is a TABLE in a preset, and it cannot be written in a
matrix cell (FR-316): the cell grammar separates records with a comma and
pairs with a slash, and a file name carries a slash of its own.

WHAT THIS MODULE DOES NOT DO: validate an enumerated value twice. The tokens a
command takes are the command database's, per build, and the emitter checks
them when the line is written; the moments model is the one enumerated key
read here, from the same database, because a preset naming a token the
command never takes is refused at load rather than at the first build.
"""

from __future__ import annotations

import re
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator, model_validator

from pyflightstream._errors import InputValueError
from pyflightstream._retired_names import retired_frame
from pyflightstream.commands import CommandRegistry, Phase
from pyflightstream.script.motion import SecondAxis

__all__ = [
    "DEFAULT_MOMENTS_MODEL",
    "SOLVER_SETTING_COMMANDS",
    "TEMPLATE_SETTINGS_LEFT_OUT",
    "FrameSpec",
    "MomentsModel",
    "RESERVED_FRAME_NAMES",
    "RESERVED_FRAME_PATTERN",
    "UnsteadyAction",
    "moments_models",
]

#: The moments model a script states when no key states one. It is BOTH the
#: default the command database records for SET_ANALYSIS_MOMENTS_MODEL (its
#: notes: "PRESSURE is the solver default", FSM-26.120 p.350) AND the value every
#: script of this package emitted before FR-317, so a setup naming none emits
#: the line it always emitted.
DEFAULT_MOMENTS_MODEL = "PRESSURE"


def moments_models() -> tuple[str, ...]:
    """Return the tokens SET_ANALYSIS_MOMENTS_MODEL takes, read off the database."""
    entry = CommandRegistry.load().commands["SET_ANALYSIS_MOMENTS_MODEL"]
    return tuple(str(token) for token in entry.args[0].values or ())


def _a_moments_model(value: str) -> str:
    """Return the database's spelling of a moments model, refusing any other word."""
    allowed = moments_models()
    if not allowed:
        # AN EMPTY LIST REFUSES EVERY WORD, and says why: a database entry that
        # lost its token list must not read as "your value is not one of ()".
        raise InputValueError(
            f"moments_model = {value!r} cannot be checked: the command database lists no "
            "token for SET_ANALYSIS_MOMENTS_MODEL (commands/solver_analysis.yaml)"
            " Choose another moments model."
        )
    for token in allowed:
        if token.upper() == str(value).strip().upper():
            return token
    raise InputValueError(
        f"moments_model = {value!r} is not one of {', '.join(allowed)} "
        "(SET_ANALYSIS_MOMENTS_MODEL, FSM-26.120 p.350)"
    )


#: A moments model as a setup states it, checked against the command database.
MomentsModel = Annotated[str, AfterValidator(_a_moments_model)]


def _fluid_name(value: str) -> str:
    """Match the spelling in the command registry (FSM-27.060 p.342)."""
    allowed = CommandRegistry.load().commands["SET_FLUID"].args[0].values or ()
    token = value.strip().upper()
    if token not in allowed:
        raise InputValueError(f"fluid = {value!r}. Choose one of {', '.join(map(str, allowed))}.")
    return token


FluidName = Annotated[str, AfterValidator(_fluid_name)]


class UserNotes(BaseModel):
    """One setup's simulation notes, including the optional file under inputs/notes."""

    model_config = ConfigDict(extra="forbid", strict=True)

    text: list[str] = Field(default_factory=list)
    file: str | None = None
    #: Add POL and DESCRIPTION after the individual entries.
    description: bool = False
    append_to_outputs: bool = False
    clear: bool = False

    @model_validator(mode="after")
    def _check_lines(self) -> UserNotes:
        if not (self.text or self.file or self.description or self.clear or self.append_to_outputs):
            raise InputValueError(
                "Empty [notes]. State text, file, description, clear or append_to_outputs."
            )
        for line in self.text:
            if not line.strip() or line.splitlines() != [line] or "\x00" in line:
                raise InputValueError("[notes] text requires one nonempty line per entry.")
        return self


class UnsteadyAction(BaseModel):
    """``[[unsteady_solver_actions]]``: SET_NEW_UNSTEADY_SOLVER_ACTION.

    First documented by the 26.122 edition of the manual (FSM-26.122 p.353, the
    reference the command database carries for it; 26.124 prints it on
    p.353 of FSM-26.124).

    One action the solver runs after every time step of an unsteady run,
    registered at the end of the solver settings, before the package's own
    counter and wall-clock actions; the solver runs actions in creation
    order. ``type`` is the command's token, SCRIPT or COMMAND_LINE, and the
    file is named as written: nothing here writes or checks it.

    Attributes
    ----------
    type : str
        SCRIPT runs a FlightStream script, COMMAND_LINE a shell command.
    name : str
        The action's name, unique within the script.
    filename : str
        The script file or the shell command the action runs.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    type: Literal["SCRIPT", "COMMAND_LINE"]
    name: str = Field(min_length=1)
    filename: str = Field(min_length=1)


#: The solver command each :class:`SolverSettings` field reaches, for the
#: generated input glossary ``INPUTS.md`` (G08), which reads the
#: builds a setting is accepted on off the command's own evidence, and for the
#: setup-key audit (FR-319). A field absent here reaches no command:
#: ``timeout_s`` is the executor's and ``walltime_margin_s`` the wall-clock
#: program's. Written out rather than matched by name against the helper's
#: flags, because two fields share a helper keyword's name and reach another
#: command: ``solver_model`` and ``wall_collision_avoidance`` are arguments of
#: ``INITIALIZE_SOLVER``.
SOLVER_SETTING_COMMANDS: dict[str, str] = {
    "simulation_length_unit": "SET_SIMULATION_LENGTH_UNITS",
    "vertex_merge_tolerance_m": "SET_VERTEX_MERGE_TOLERANCE",
    "geometric_edge_bluntness_angle_deg": "SET_GEOMETRIC_EDGE_BLUNTNESS_ANGLE",
    "iterations": "SOLVER_SET_ITERATIONS",
    "convergence": "SOLVER_SET_CONVERGENCE",
    "forced_iterations": "SOLVER_SET_FORCED_ITERATIONS",
    "boundary_layer": "SET_BOUNDARY_LAYER_TYPE",
    "viscous_coupling": "SET_SOLVER_VISCOUS_COUPLING",
    "viscous_excluded": "SET_VISCOUS_EXCLUDED_BOUNDARIES",
    "surface_roughness": "SET_SURFACE_ROUGHNESS",
    "bulk_separation": "CREATE_BULK_SEPARATION",
    "airfoil_separation": "CREATE_AIRFOIL_SEPARATION",
    "axial_vortex_separation": "CREATE_AXIAL_VORTEX_SEPARATION",
    "cylindrical_bulk_separation": "CREATE_CYLINDRICAL_BULK_SEPARATION",
    "stratford_bulk_separation": "CREATE_STRATFORD_BULK_SEPARATION",
    "delete_separations": "DELETE_SEPARATION",
    "valarezo_criterion": "VALAREZO_CRITERION",
    "valarezo_separation_boundaries": "SET_VALAREZO_SEPARATION_BOUNDARIES",
    "crossflow_separation_boundaries": "SET_CROSSFLOW_SEPARATION_BOUNDARIES",
    "crossflow_separation_diameter": "SET_CROSSFLOW_SEPARATION_DIAMETER",
    "crossflow_separation_mean_diameter": "SET_CROSSFLOW_SEPARATION_CP",
    "crossflow_separation_axisymmetric": "SET_CROSSFLOW_SEPARATION_AXISYMMETRIC",
    "legacy_solver_model": "SET_SOLVER_MODEL",
    "trailing_edge_types": "SET_TRAILING_EDGE_TYPE",
    "disabled_wake_trailing_edges": "DISABLE_WAKE_NODES_ON_TRAILING_EDGE",
    "leading_edge_wake_boundaries": "DETECT_LEADING_EDGES_WAKES_BY_SURFACE",
    "mark_wake_termination_nodes": "MARK_WAKE_TERMINATION_NODES",
    "delete_inlets": "DELETE_INLET",
    "delete_outlets": "DELETE_OUTLET",
    "proximal_boundaries": "SOLVER_PROXIMAL_BOUNDARIES",
    "remove_initialization": "REMOVE_INITIALIZATION",
    "base_region_bending_angle_deg": "SET_BASE_REGION_BENDING_ANGLE",
    "delete_transition_trips": "DELETE_TRANSITION_TRIP",
    "clear_vorticity_drag_boundaries": "DELETE_VORTICITY_DRAG_BOUNDARIES",
    "max_threads": "SET_MAX_PARALLEL_THREADS",
    "runtime": "SET_MAX_PARALLEL_THREADS",
    "solver_model": "INITIALIZE_SOLVER",
    "wall_collision_avoidance": "INITIALIZE_SOLVER",
    "convergence_iterations": "SET_SOLVER_CONVERGENCE_ITERATIONS",
    "minimum_cp": "SOLVER_MINIMUM_CP",
    "farfield_layers": "SOLVER_SET_FARFIELD_LAYERS",
    "mesh_induced_wake_velocity": "SOLVER_SET_MESH_INDUCED_WAKE_VELOCITY",
    "unsteady_pressure_and_kutta": "SOLVER_UNSTEADY_PRESSURE_AND_KUTTA",
    "wake_on_wake_induction": "SET_WAKE_ON_WAKE_INDUCTION",
    "additional_wake_relaxation": "ADDITIONAL_WAKE_RELAXATION_ITERATION",
    "reynolds_averaged_drag": "REYNOLDS_AVERAGED_DRAG_FORCES",
    "solver_stabilization": "SOLVER_STABILIZATION",
    "laminar_separation": "LAMINAR_SEPARATION",
    "kutta_joukowski_lift": "KUTTA_JOUKOWSKI_LIFT_FORCES",
    "aeroelastic_rbf_type": "AEROELASTIC_RBF_TYPE",
    "print_rotor_induced_velocities": "PRINT_ROTOR_INDUCED_VELOCITIES",
    "adaptive_field_grid_refinement": "SET_ADAPTIVE_FIELD_GRID_REFINEMENT",
    "rotor_induced_velocity_blending": "ROTOR_INDUCED_VELOCITY_BLENDING",
    "wake_numerical_relaxation": "SET_WAKE_NUMERICAL_RELAXATION",
    "wake_relaxation": "SET_WAKE_RELAXATION",
    "wake_decay_constant_per_m": "SET_WAKE_DECAY_CONSTANT",
    "wake_streamwise_agglomeration": "SET_WAKE_STREAMWISE_AGGLOMERATION",
    "jet_wake_decay_normalized_length": "SET_JET_WAKE_DECAY_NORMALIZED_LENGTH",
    "jet_wake_filaments_grid_induction": "SET_JET_WAKE_FILAMENTS_GRID_INDUCTION",
    "adverse_gradient_boundary_layer": "SOLVER_SET_ADVERSE_GRADIENT_BOUNDARY_LAYER",
    "vortex_ring_normalization": "SOLVER_VORTEX_RING_NORMALIZATION",
    "wake_termination_revolutions": "SET_WAKE_TERMINATION_TIME_STEPS",
    "wake_termination_steps": "SET_WAKE_TERMINATION_TIME_STEPS",
    "wake_termination_length": "SET_WAKE_TERMINATION_TIME_STEPS",
    "wake_termination_thrust_n": "SET_WAKE_TERMINATION_TIME_STEPS",
    "wake_termination_revolutions_cap": "SET_WAKE_TERMINATION_TIME_STEPS",
    "wake_termination_x_m": "INITIALIZE_SOLVER",
    "significant_digits": "SET_SIGNIFICANT_DIGITS",
    "reference_velocity_m_per_s": "SOLVER_SET_REF_VELOCITY",
    "freestream_input": "SOLVER_SET_MACH_NUMBER",
    "reference_mach": "SOLVER_SET_REF_MACH_NUMBER",
    "disable_reference_velocity": "DISABLE_SOLVER_REF_VELOCITY",
    "vorticity_drag_families": "SET_VORTICITY_DRAG_BOUNDARIES",
    "axial_separation_families": "SET_AXIAL_SEPARATION_BOUNDARIES",
    "delete_surfaces": "DELETE_SURFACES",
    "slipstream_wake_stabilization": "SET_MOTION_SLIPSTREAM_WAKE_STABILIZATION",
    "load_solver_initialization": "OPEN",
    "analysis_families": "SET_SOLVER_ANALYSIS_BOUNDARIES",
    "load_units": "SET_LOADS_AND_MOMENTS_UNITS",
    "inviscid_loads": "SET_INVISCID_LOADS",
    "vorticity_lift_model": "SET_VORTICITY_LIFT_MODEL",
    "unsteady_viscous_coupling_iteration": "SET_UNSTEADY_VISCOUS_COUPLING_ITERATION",
    "fluid": "SET_FLUID",
    "moments_model": "SET_ANALYSIS_MOMENTS_MODEL",
    "unsteady_solver_actions": "SET_NEW_UNSTEADY_SOLVER_ACTION",
    "aeroelastic_convergence_threshold": "SET_AEROELASTIC_CONVERGENCE_THRESHOLD",
    "solver_time_averaging": "ENABLE_SOLVER_TIME_AVERAGING",
}

#: The setup's solver settings the input template's example leaves at their
#: defaults (G47), read by :mod:`pyflightstream.post.guides`; a setup
#: key added to the package is stated by the example or named here.
TEMPLATE_SETTINGS_LEFT_OUT: tuple[str, ...] = (
    "runtime",
    "apply_trailing_edges",
    "apply_wake_termination",
    "apply_base_regions",
    "simulation_length_unit",
    "vertex_merge_tolerance_m",
    "geometric_edge_bluntness_angle_deg",
    "actuator_operations",
    "base_region_operations",
    "base_region_bending_angle_deg",
    "delete_inlets",
    "delete_outlets",
    "proximal_boundaries",
    "remove_initialization",
    "delete_transition_trips",
    "clear_vorticity_drag_boundaries",
    "viscous_excluded",
    "surface_roughness",
    "legacy_solver_model",
    "trailing_edge_types",
    "bulk_separation",
    "airfoil_separation",
    "axial_vortex_separation",
    "cylindrical_bulk_separation",
    "stratford_bulk_separation",
    "delete_separations",
    "valarezo_criterion",
    "valarezo_separation_boundaries",
    "crossflow_separation_boundaries",
    "crossflow_separation_diameter",
    "crossflow_separation_mean_diameter",
    "crossflow_separation_axisymmetric",
    "disabled_wake_trailing_edges",
    "leading_edge_wake_boundaries",
    "mark_wake_termination_nodes",
    "forced_iterations",
    "max_threads",
    "timeout_s",
    "walltime_margin_s",
    "solver_model",
    "convergence_iterations",
    "minimum_cp",
    "mesh_induced_wake_velocity",
    "unsteady_pressure_and_kutta",
    "wake_on_wake_induction",
    "additional_wake_relaxation",
    "reynolds_averaged_drag",
    "laminar_separation",
    "kutta_joukowski_lift",
    "aeroelastic_rbf_type",
    "print_rotor_induced_velocities",
    "adaptive_field_grid_refinement",
    "rotor_induced_velocity_blending",
    "wake_numerical_relaxation",
    "wake_relaxation",
    "wake_decay_constant_per_m",
    "wake_streamwise_agglomeration",
    "jet_wake_decay_normalized_length",
    "jet_wake_filaments_grid_induction",
    "adverse_gradient_boundary_layer",
    "vortex_ring_normalization",
    "wake_termination_revolutions",
    "wake_termination_steps",
    "wake_termination_length",
    "wake_termination_thrust_n",
    "wake_termination_revolutions_cap",
    "wake_termination_x_m",
    "significant_digits",
    "reference_velocity_m_per_s",
    "freestream_input",
    "reference_mach",
    "disable_reference_velocity",
    "vorticity_drag_families",
    "axial_separation_families",
    "load_solver_initialization",
    "analysis_families",
    "load_units",
    "inviscid_loads",
    "vorticity_lift_model",
    "unsteady_viscous_coupling_iteration",
    "delete_surfaces",
    "slipstream_wake_stabilization",
    "fluid",
    "moments_model",
    "unsteady_solver_actions",
    "aeroelastic_convergence_threshold",
    "solver_time_averaging",
)


#: The phases a raw command may be declared before (PFS-2033.01):
#: ``control`` for a line at the head of the script, since a control
#: command may appear anywhere, then the command database's own in the
#: order the script layer enforces, read off the enum rather than
#: restated (the architecture lens of REL-0140).
RAW_PHASES: tuple[str, ...] = (
    Phase.CONTROL.value,
    *(phase.value for phase in Phase if phase is not Phase.CONTROL),
)

#: The three pre-run seams a custom flag may reach. Later phases belong
#: to the run emitted by the package. The model and builder share this
#: vocabulary so an invalid seam is refused at input validation.
FLAG_PHASES: tuple[str, ...] = ("control", "geometry", "setup")


class CustomFlag(BaseModel):
    """One solver command a setup exposes to the matrix under a name (PFS-2035.20).

    a setup declares the FlightStream
    command and the word a row uses for it, and the row then states the
    VALUE. RAW states a whole line and every row citing that setup emits
    the same one; a flag states the command and lets the row sweep what
    it is set to, which is what makes RAW the escape for a particular
    case rather than the ordinary way to reach a setting.

    Attributes
    ----------
    name : str
        The word a matrix row writes in its VAR_NAMES_VALUES cell. It is
        read case folded, as every other row key is.
    command : str
        The FlightStream command the flag becomes, bare: the row supplies
        the arguments. A line with arguments is refused, because the
        value would then be stated twice and the two could disagree.
    before : str or None
        The phase the command is emitted before. None takes the phase the
        command's own database entry declares, which is the answer for
        every command that has one; state it only to move a CONTROL
        command, whose phase the database leaves open.
    setup : str or None
        The artifact the declaration came from, bound by the workspace
        for the run record and for the refusal.
    """

    model_config = ConfigDict(extra="forbid")

    name: str
    command: str
    before: str | None = None
    setup: str | None = None

    @field_validator("name", "command", mode="before")
    @classmethod
    def _stripped(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value

    @model_validator(mode="after")
    def _a_name_and_a_bare_command(self) -> CustomFlag:
        if not self.name:
            raise InputValueError("a flag needs a name, the word a matrix row writes for it")
        if not self.command:
            raise InputValueError(
                f"the flag {self.name!r} names no command; write the FlightStream "
                'command it becomes, bare, as command = "SET_SIGNIFICANT_DIGITS"'
            )
        if len(self.command.split()) > 1:
            raise InputValueError(
                f"the flag {self.name!r} states command = {self.command!r}, which carries "
                "arguments. A flag is the command alone and the ROW states the value; a "
                "line with its arguments already in it is a [[raw]] entry, which is what "
                "that table is for."
            )
        if self.before is not None and self.before not in FLAG_PHASES:
            raise InputValueError(
                f"the flag {self.name!r} is declared before {self.before!r}, which is not a "
                f"seam a flag reaches; a flag is emitted before one of "
                f"{', '.join(FLAG_PHASES)}, three of the seven a [[raw]] entry reaches. "
                "Leave it out to take the phase the command's own entry declares. A "
                "setting of a later phase is part of the RUN rather than of its setting "
                "up, and a row that needs one states it in the [[raw]] table."
            )
        return self


class RawCommand(BaseModel):
    """One solver command a setup artifact states verbatim (PFS-2033.01).

    (design/69): the user writes the command
    line as the solver reads it, arguments included, and names the phase
    it goes before; the builders emit it through the same emitter every
    curated helper uses, so the database's grammar, version, argument
    and phase checks apply to it unchanged. ``setup`` is the artifact
    the entry came from, bound by the workspace for the run record.

    Attributes
    ----------
    command : str
        The command line as the solver reads it, arguments included.
    before : str
        The phase the line is emitted before: ``control`` for a line at the
        head of the script, or one of the command database's phases.
    setup : str or None
        The artifact the entry came from, bound by the workspace.
    source : str or None
        Where the line came from, for the run record and a refusal.
    """

    model_config = ConfigDict(extra="forbid")

    command: str
    before: str
    setup: str | None = None
    #: WHERE THIS LINE CAME FROM, for the run record and for the refusal
    #: (FR-67). A setup's id, the word ``matrix`` for a line written in the
    #: row's own cell, or ``<path>:<line number>`` for a line read out of a
    #: file of the workspace. The last is why this exists at all: a file
    #: carrying a command the build lacks must be refused naming THE FILE
    #: and THE LINE, not the cell that pointed at it, because the cell
    #: holds a path and the mistake is thirty lines away.
    source: str | None = None

    @field_validator("command", mode="before")
    @classmethod
    def _stripped(cls, value: object) -> object:
        # On both construction paths (the QA lens of REL-0140 measured the
        # constructor keeping the padding the validate path stripped).
        return value.strip() if isinstance(value, str) else value

    @model_validator(mode="after")
    def _one_line_before_a_known_phase(self) -> RawCommand:
        line = self.command
        if not line:
            raise InputValueError(
                "a raw entry needs a command, the line as the solver reads it"
                ". State the command key."
            )
        if "\n" in line or "\r" in line:
            raise InputValueError(
                f"the raw command {self.command!r} spans several lines; an entry is one "
                "command line, and a command that is a block is not carried here"
            )
        if self.before not in RAW_PHASES:
            raise InputValueError(
                f"the raw command {line!r} is declared before {self.before!r}, which is not a "
                f"phase; write one of {', '.join(RAW_PHASES[1:])}, or control for a line at "
                "the head of the script"
            )
        return self


#: Frame names the package creates itself (PFS-2030.03.02); a setup may
#: not define one of these, because the row's rotation and the pproc
#: definitions resolve them to the package's own frames. The rotor run
#: type also creates each rotor's ``<ALIAS>_SMRP`` and ``BladeAxis<k>``,
#: one per record or blade family, refused by pattern below (the
#: interface lens of REL-0140: a setup defining ROTOR_MRP1 was shadowed).
#: `ROTOR_MRP` LEFT THIS TUPLE with the frame itself. Reserving
#: a name no builder creates refused a setup frame for colliding with
#: nothing, which is a refusal a user cannot act on. A rotor's own frames
#: are protected by the two-sided guard in `workspace.inputs`, which
#: composes `<ALIAS>_SMRP` forward rather than reading a shape backward.
RESERVED_FRAME_NAMES: tuple[str, ...] = ("MRP",)
RESERVED_FRAME_PATTERN = re.compile(r"^BLADEAXIS\d+$")


class FrameSpec(BaseModel):
    """One custom coordinate system the reference's ``[[frames]]`` defines (PFS-2034.01, FR-72).

    The row's rotation names an axis as ``<frame>-<X|Y|Z>``, and the frame
    is one the reference defines here or one the package creates (``MRP``). The origin
    is in the geometry's own frame, the solver's reference frame, in metres, and the two
    axes are direction vectors in that frame, free in length, refused when zero, parallel
    or not orthogonal (cosine beyond 1e-8), naming the frame and both vectors; the third
    axis is their right-handed cross product, as
    :func:`pyflightstream.script.helpers.coordinate_frame` computes it.

    Attributes
    ----------
    name : str
        The frame's name, which a row's ``AXIS`` and a pproc entry's
        ``frame`` cite.
    origin : tuple of three floats
        The frame's origin, in the geometry's own frame, in metres.
    x_axis : tuple of three floats
        The direction of the frame's first axis.
    y_axis : tuple of three floats
        The direction of the frame's second axis; the third is their
        right-handed cross product.
    """

    model_config = ConfigDict(extra="forbid")

    name: str
    origin: tuple[float, float, float]
    x_axis: tuple[float, float, float] = (1.0, 0.0, 0.0)
    y_axis: SecondAxis = Field(default=(0.0, 1.0, 0.0), validate_default=True)

    @field_validator("name", mode="before")
    @classmethod
    def _stripped(cls, value: object) -> object:
        # The name the solver shows and a row's AXIS token cites, stored as
        # validated (the architecture lens of REL-0140: " NAC " passed and
        # no token could then resolve it).
        return value.strip() if isinstance(value, str) else value

    @model_validator(mode="after")
    def _a_name_of_its_own(self) -> FrameSpec:
        name = self.name
        if not name:
            raise InputValueError("a frame needs a name")
        retired = retired_frame(name)
        if retired is not None:
            # REFUSED WHERE IT IS WRITTEN, not only where it is cited. A reference
            # may not declare a retired frame spelling such as PROP_MRP and then
            # encounter the retirement only when another artifact cites it.
            raise InputValueError(retired.message(wrote=name))
        if name.upper() in RESERVED_FRAME_NAMES or RESERVED_FRAME_PATTERN.match(name.upper()):
            raise InputValueError(
                f"the frame name {self.name!r} is one the package creates itself "
                f"({', '.join(RESERVED_FRAME_NAMES)}, and BladeAxis<k> on a rotor "
                "row); choose another name. A rotor's own frames are protected "
                "separately, by the guard that composes <ALIAS>_SMRP forward from the "
                "rotors the reference declares"
            )
        return self
