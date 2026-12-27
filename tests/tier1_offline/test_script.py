"""Tier 1: script builder validation, phase ordering, and goldens."""

import re
from pathlib import Path
from typing import TypedDict

import pytest
from pydantic import ValidationError

from pyflightstream.commands import (
    ArgSpec,
    CommandEntry,
    CommandNotInVersionError,
    CommandRegistry,
    Phase,
    Status,
)
from pyflightstream.script import (
    BrokenCommandError,
    CommandArgumentError,
    Script,
    ScriptLineBreakError,
    ScriptOrderError,
    ScriptReferenceError,
    _check_list,
    helpers,
)
from pyflightstream.versions import known_versions

GOLDENS = Path(__file__).parent / "goldens"


@pytest.mark.parametrize("version", ["26.124", "26.125"])
@pytest.mark.parametrize("marking", [False, True])
def test_p0460_marking_order_is_explicit_and_keeps_run_guard(version, marking):
    """D3: late selections and combines need the marking-only constructor."""
    factory = getattr(Script, "for_marking", Script) if marking else Script
    script = factory(version)
    script.emit("NEW_SIMULATION")
    script.emit("SET_SIMULATION_LENGTH_UNITS", "METER")
    helpers.mark_wake_edges(
        script,
        edge_type="STANDARD",
        tolerance=0.0001,
        units="METER",
        node_file="edges.txt",
        midpoints=[(0, 0, 0)],
    )
    script.emit("CREATE_NEW_BASE_REGION", 2, "EMPIRICAL", -0.2)
    script.emit("SET_BASE_REGION_CP", 1, "EMPIRICAL", -0.2)
    script.emit("SET_BASE_REGION_TRAILING_EDGES", 1)
    if not marking:
        with pytest.raises(ScriptOrderError):
            script.emit("SELECT_MESH_NODE", 1)
        return
    try:
        script.emit("AUTO_DETECT_WAKE_TERMINATION_NODES")
        script.emit("SELECT_MESH_NODE", 1)
        script.emit("MARK_WAKE_TERMINATION_NODES")
        script.emit("SURFACE_COMBINE", 2, [2, 1])
        script.emit("SURFACE_RENAME", 1, "wing")
    except ScriptOrderError as error:
        pytest.fail(f"D3 marking order must be accepted: {error}")
    assert "INITIALIZE_SOLVER" not in script.render()
    with pytest.raises(ScriptOrderError):
        helpers.initialize_solver(script)


def test_p0460_marking_policy_does_not_open_other_geometry_commands():
    script = getattr(Script, "for_marking", Script)("26.125")
    script.emit("SET_SIMULATION_LENGTH_UNITS", "METER")
    with pytest.raises(ScriptOrderError):
        script.emit("IMPORT", "METER", "OBJ", "mesh.obj", clear=True)


@pytest.mark.parametrize("total,index", [(2, 1.5), (2, True), (2.5, 1), (True, 1)])
def test_p0430_f1471_renumber_requires_integer_inventory(total, index):
    from pyflightstream.script.entities import EntityRegistry

    registry = EntityRegistry()
    registry.declare_boundaries({"blade": 2})
    with pytest.raises(ScriptReferenceError, match="integer"):
        registry.renumber_boundaries({"blade": index}, total)
    assert registry.count("boundaries") == 2
    assert registry.resolve("boundaries", "blade", context="test") == 2


@pytest.mark.parametrize("version", ["26.124", "26.125"])
def test_p0420_p2_1a_minimum_cp_can_follow_initialization(version):
    """Existing init-phase placement permits the measured late-before-start setting."""
    script = Script(version)
    script.emit("SOLVER_MINIMUM_CP", -20)
    helpers.initialize_solver(script)
    script.emit("SOLVER_MINIMUM_CP", 0)
    script.emit("START_SOLVER")
    lines = script.render().splitlines()
    assert lines.index("INITIALIZE_SOLVER") < lines.index("SOLVER_MINIMUM_CP 0")
    assert lines.index("SOLVER_MINIMUM_CP 0") < lines.index("START_SOLVER")


@pytest.mark.parametrize("version", ["26.124", "26.125"])
def test_p0420_p2_1a_aeroelastic_refuses_index_one_not_count_one(version):
    """Measured builds accept one local frame and refuse the reference index."""
    script = Script(version)
    script.emit("CREATE_NEW_COORDINATE_SYSTEM")
    script.emit("CREATE_NEW_COORDINATE_SYSTEM")
    script.emit("ASSIGN_AEROELASTIC_COORDINATE_SYSTEMS", 1, [2])
    script.emit("ASSIGN_AEROELASTIC_COORDINATE_SYSTEMS", 2, [2, 3])
    before = script.render()
    with pytest.raises(CommandArgumentError, match="reference frame"):
        script.emit("ASSIGN_AEROELASTIC_COORDINATE_SYSTEMS", 2, [1, 2])
    assert script.render() == before


def test_p0420_interactive_profile_is_refused_without_relabelling_the_build():
    """P0420-P1-1b, FR-48: RPT-027's modal export cannot enter a validated batch."""
    script = Script("26.122")
    before = script.render()
    with pytest.raises(CommandArgumentError, match="RPT-027"):
        script.emit("EXPORT_BL_VELOCITY_PROFILE", 1, 0.5, 0.0, 0.1, "profile.txt")
    assert script.render() == before
    assert (
        script.entry("EXPORT_BL_VELOCITY_PROFILE").status_in(script.version).status
        is Status.DOCUMENTED
    )


@pytest.mark.parametrize("version", ["26.123", "26.125"])
def test_p0420_profile_refusal_does_not_invent_measurements_on_other_builds(version):
    """P0450-RV2-04: only the still-unmeasured build retains validated emission."""
    script = Script(version)
    if version == "26.125":
        before = script.render()
        with pytest.raises(BrokenCommandError, match="CMP-26125_2026-10-16_bl-profile"):
            script.emit("EXPORT_BL_VELOCITY_PROFILE", 1, 0.5, 0.0, 0.1, "profile.txt")
        assert script.render() == before
        return
    script.emit("EXPORT_BL_VELOCITY_PROFILE", 1, 0.5, 0.0, 0.1, "profile.txt")
    assert "EXPORT_BL_VELOCITY_PROFILE" in script.render()


@pytest.mark.parametrize("version", ["26.120", "26.121", "26.122", "26.123"])
@pytest.mark.parametrize(
    ("command", "args"),
    [
        ("NEW_CCS_REVOLVE_RELAXED_TE", (0.2, 0.1, 0.8)),
        ("EXPORT_REVOLVE_CCS_FILE", ("body", "TRUE", "SHARP", "OPEN", "C2", "C2", "body.ccs")),
    ],
)
def test_p0420_unmeasured_ccs_grammar_warns_without_inventing_a_broken_status(
    version, command, args
):
    """P0420-P1-1b, FR-03: a later abort flags risk, not a measurement of this build."""
    from pyflightstream._errors import PyflightstreamWarning

    script = Script(version)
    with pytest.warns(PyflightstreamWarning, match="unmeasured.*26.124"):
        script.emit(command, *args)
    assert command in script.render()
    assert script.registry.commands[command].status_in(script.version).status is Status.DOCUMENTED


def test_p0420_wake_import_names_the_edge_token_and_keeps_the_old_keyword():
    """P0420-P1-1b, FR-01: edge identity is not a coordinate unit."""
    script = Script("26.124")
    assert script.entry("IMPORT_WAKE_EDGES_FROM_FILE").args[2].name == "edge_type"
    assert helpers.wake_edge_import_token(script, "METER") == "METER"
    script.emit(
        "IMPORT_WAKE_EDGES_FROM_FILE",
        type="STANDARD",
        tolerance=0.0001,
        edge_type="METER",
        file="nodes.txt",
    )
    legacy = Script("26.124")
    legacy.emit(
        "IMPORT_WAKE_EDGES_FROM_FILE",
        type="STANDARD",
        tolerance=0.0001,
        units="METER",
        file="nodes.txt",
    )
    assert legacy.render() == script.render()
    before = legacy.render()
    with pytest.raises(CommandArgumentError, match="given twice"):
        legacy.emit(
            "IMPORT_WAKE_EDGES_FROM_FILE",
            type="STANDARD",
            tolerance=0.0001,
            edge_type="METER",
            units="METER",
            file="nodes.txt",
        )
    assert legacy.render() == before
    assert helpers.wake_edge_import_token(Script("26.125"), "METER") == "1"


def test_p0420_ccs_risk_warning_does_not_cover_new_grammar_or_refused_inputs():
    """P0420-P1-1b: controls keep the warning confined to accepted older forms."""
    import warnings

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        Script("26.125").emit("NEW_CCS_REVOLVE_RELAXED_TE", 0.2, 0.1, 0.8, "0")
        with pytest.raises(CommandArgumentError):
            Script("26.123").emit("NEW_CCS_REVOLVE_RELAXED_TE", "invalid", 0.1, 0.8)
    assert not caught


def classify_count_spellings(label, args):
    """Report count-versus-list defects in one argument grammar.

    Extracted from the walk below so a FIXTURE can reach it. The walk
    itself cannot prove the rule: every count in the live database is
    correctly spelled, so the `unspelled` branch has no positive case
    and blinding it left the whole suite green. A guard whose only
    witness is data that happens not to exercise it is not a guard.

    Returns the unspelled findings, the interleaved findings, and how
    many list arguments were seen.
    """
    from pyflightstream.commands import ArgType
    from pyflightstream.script import _COUNT_ARG_NAMES

    unspelled: list[str] = []
    interleaved: list[str] = []
    lists = 0
    governing: str | None = None
    pending: list[ArgSpec] = []
    for spec in args:
        if spec.is_list:
            lists += 1
            # An ENTITY id before a list is not a count that went
            # unspelled, and naming it in _COUNT_ARG_NAMES would make the
            # emitter compare a motion index against the payload length.
            # SET_MOTION_6DOF_ACTIVE_VARIABLES is the case: six
            # preformatted toggle lines that nothing counts.
            #
            # The exemption reads the argument's OWN declaration and not
            # its name. It used to test membership of
            # _SCALAR_REFERENCE_ARGS, and the 2026-08-07 QA pass proved
            # that blind: renaming a real count to 'surface' left the
            # whole suite green while the emitter stopped checking it,
            # because 'surface' is a reference spelling somewhere else.
            # A name is a guess about an argument; `cites` is the
            # argument saying so.
            genuine = [held for held in pending if held.cites is None]
            if governing is None:
                if genuine:
                    unspelled.append(f"{label}: {genuine[-1].name!r} introduces {spec.name!r}")
            else:
                for candidate in genuine:
                    interleaved.append(
                        f"{label}: {candidate.name!r} sits between {governing!r} and {spec.name!r}"
                    )
            governing, pending = None, []
        elif spec.name in _COUNT_ARG_NAMES:
            governing, pending = spec.name, []
        elif spec.type is ArgType.INT:
            pending.append(spec)
    return unspelled, interleaved, lists


def build_steady_polar(script: Script) -> None:
    script.comment("Golden: minimal steady polar point for FlightStream 26.120")
    script.emit("OPEN", "C:/cases/wing.fsm")
    script.emit("SET_SIMULATION_LENGTH_UNITS", "METER")
    script.emit("AUTO_DETECT_TRAILING_EDGES")
    script.emit("AUTO_DETECT_WAKE_TERMINATION_NODES")
    script.emit("SET_FREESTREAM", "CONSTANT")
    # AIR_ALTITUDE is recorded broken on 26.120, so the emitter refuses
    # it without a waiver (FR-48). Waived here at zero, the one altitude
    # the recorded METERS-as-FEET defect cannot change. The golden text
    # is unchanged by this call, which is the point of asserting it
    # below: a waiver records a fact about the run and emits no line.
    script.allow_broken(
        "AIR_ALTITUDE",
        reason="sea level, where the recorded units defect changes nothing",
    )
    script.emit("AIR_ALTITUDE", 0.0, "METERS")
    script.emit(
        "INITIALIZE_SOLVER",
        solver_model="INCOMPRESSIBLE",
        surfaces=-1,
        wake_termination_x="DEFAULT",
        symmetry="MIRROR",
        wall_collision_avoidance="DISABLE",
    )
    script.emit("SOLVER_SET_AOA", 2.0)
    script.emit("SOLVER_SET_VELOCITY", 30.0)
    script.emit("SOLVER_SET_REF_VELOCITY", 30.0)
    script.emit("SOLVER_SET_REF_AREA", 11.5)
    script.emit("SOLVER_SET_REF_LENGTH", 1.5)
    script.emit("SOLVER_SET_ITERATIONS", 500)
    script.emit("SOLVER_SET_CONVERGENCE", 1e-5)
    script.emit("START_SOLVER")
    script.emit("SET_VORTICITY_DRAG_BOUNDARIES", -1)
    script.emit("SET_LOADS_AND_MOMENTS_UNITS", "COEFFICIENTS")
    script.emit("EXPORT_SOLVER_ANALYSIS_SPREADSHEET", "C:/cases/out/loads.txt")
    script.emit("CLOSE_FLIGHTSTREAM")


@pytest.mark.requirement("FR-06")
def test_steady_polar_matches_the_golden():
    script = Script(version="26.120")
    build_steady_polar(script)
    golden = (GOLDENS / "steady_polar_26.120.txt").read_text(encoding="utf-8")
    assert script.render() == golden
    assert not script.raw_flag


def test_removed_command_raises_with_citation():
    script = Script(version="26.120")
    with pytest.raises(CommandNotInVersionError, match=r"FSM-26\.120 p\.328"):
        script.emit("SONIC_VELOCITY", 340.0)


@pytest.mark.requirement("FR-08a")
def test_phase_order_is_enforced_with_a_didactic_message():
    script = Script(version="26.120")
    script.emit(
        "INITIALIZE_SOLVER",
        solver_model="INCOMPRESSIBLE",
        surfaces=-1,
        wake_termination_x="DEFAULT",
        symmetry="NONE",
    )
    with pytest.raises(ScriptOrderError, match="INITIALIZE_SOLVER at line"):
        script.emit("CREATE_NEW_COORDINATE_SYSTEM")


# --- G02: one setup command on an initialised solver, which initialises again ---


class _Initialization(TypedDict):
    solver_model: str
    surfaces: int
    wake_termination_x: str
    symmetry: str


_INITIALIZATION: _Initialization = {
    "solver_model": "INCOMPRESSIBLE",
    "surfaces": -1,
    "wake_termination_x": "DEFAULT",
    "symmetry": "NONE",
}


def _initialized() -> Script:
    script = Script(version="26.124")
    script.emit("INITIALIZE_SOLVER", **_INITIALIZATION)
    return script


def test_a_setup_command_passes_an_initialised_solver_through_its_door_only():
    """The guard still refuses it through emit(); the door carries it, and the solver
    is initialised again before it starts (T07 on 26.124)."""
    script = _initialized()
    with pytest.raises(ScriptOrderError, match="INITIALIZE_SOLVER at line 1"):
        script.emit("AUTO_DETECT_WAKE_TERMINATION_NODES")
    script.emit_after_initialization("AUTO_DETECT_WAKE_TERMINATION_NODES")
    script.emit("INITIALIZE_SOLVER", **_INITIALIZATION)
    script.emit("START_SOLVER")
    lines = script.render().splitlines()
    detected = lines.index("AUTO_DETECT_WAKE_TERMINATION_NODES")
    initializations = [at for at, line in enumerate(lines) if line == "INITIALIZE_SOLVER"]
    assert initializations[0] < detected < initializations[1] < lines.index("START_SOLVER")


def test_the_door_leaves_the_phase_where_it_was():
    """A frame after the door is refused as it was before it: the door moves nothing."""
    script = _initialized()
    script.emit_after_initialization("AUTO_DETECT_WAKE_TERMINATION_NODES")
    with pytest.raises(ScriptOrderError, match="init phase"):
        script.emit("CREATE_NEW_COORDINATE_SYSTEM")


def test_a_solver_started_before_it_initialises_again_is_refused_naming_what_waits():
    script = _initialized()
    script.emit_after_initialization("AUTO_DETECT_WAKE_TERMINATION_NODES")
    script.emit("SOLVER_SET_AOA", 2.0)  # an init command may still come between
    with pytest.raises(ScriptOrderError) as caught:
        script.emit("START_SOLVER")
    message = str(caught.value)
    waiting = "AUTO_DETECT_WAKE_TERMINATION_NODES at line 7"
    for needle in ("START_SOLVER belongs to the exec phase", waiting, "INITIALIZE_SOLVER"):
        assert needle in message, message


@pytest.mark.parametrize(
    ("before", "name", "needle"),
    [
        ([], "AUTO_DETECT_WAKE_TERMINATION_NODES", "no INITIALIZE_SOLVER precedes it"),
        (["INITIALIZE_SOLVER"], "SOLVER_SET_AOA", "SOLVER_SET_AOA belongs to the init phase"),
        (["INITIALIZE_SOLVER"], "NEW_SIMULATION", "NEW_SIMULATION belongs to the geometry"),
        (["INITIALIZE_SOLVER", "START_SOLVER"], "AUTO_DETECT_WAKE_TERMINATION_NODES", "exec phase"),
    ],
    ids=["not-initialised", "an-init-command", "a-geometry-command", "solver-started"],
)
def test_the_door_refuses_what_it_is_not_for(before, name, needle):
    script = Script(version="26.124")
    for command in before:
        if command == "INITIALIZE_SOLVER":
            script.emit(command, **_INITIALIZATION)
        else:
            script.emit(command)
    arguments = (2.0,) if name == "SOLVER_SET_AOA" else ()
    with pytest.raises(ScriptOrderError, match=re.escape(needle)):
        script.emit_after_initialization(name, *arguments)
    assert name not in script.render().splitlines(), "a refused command reached the script"


def test_control_commands_are_exempt_from_phase_ordering():
    script = Script(version="26.120")
    script.emit("START_SOLVER")
    script.emit("PRINT", "solver finished")
    script.emit("SAVEAS", "C:/cases/wing_done.fsm")
    assert "PRINT solver finished" in script.render()


def test_enum_membership_and_case_normalization():
    script = Script(version="26.120")
    script.emit("SET_SOLVER_STEADY")
    script.emit("SET_BOUNDARY_LAYER_TYPE", "transitional")
    assert "SET_BOUNDARY_LAYER_TYPE TRANSITIONAL" in script.render()
    with pytest.raises(CommandArgumentError, match="LAMINAR, TRANSITIONAL, TURBULENT"):
        script.emit("SET_BOUNDARY_LAYER_TYPE", "INVISCID")


def test_argument_type_errors_cite_the_manual():
    script = Script(version="26.120")
    with pytest.raises(CommandArgumentError, match=r"FSM-26\.120 p\.339"):
        script.emit("SOLVER_SET_ITERATIONS", "many")
    with pytest.raises(CommandArgumentError, match="requires argument"):
        script.emit("SET_TRAILING_EDGE_TYPE", 1)
    with pytest.raises(CommandArgumentError, match="no argument"):
        script.emit("SOLVER_SET_AOA", angle_of_attack=2.0)


def test_count_versus_list_consistency():
    script = Script(version="26.120")
    with pytest.raises(CommandArgumentError, match="declared count is 2"):
        script.emit("SET_VTK_EXPORT_VARIABLES", 2, "DISABLE", ["VX", "VY", "VZ"])


def test_payload_lines_rendering_with_newline_separator():
    script = Script(version="26.120")
    script.emit("SET_VTK_EXPORT_VARIABLES", 3, "DISABLE", ["CP_REFERENCE", "VX", "VTOT"])
    assert script.render() == ("SET_VTK_EXPORT_VARIABLES 3 DISABLE\nCP_REFERENCE\nVX\nVTOT\n\n")


def test_param_lines_rendering_mixes_keys_and_bare_paths():
    script = Script(version="26.120")
    script.emit("PROBE_POINTS_IMPORT", "INCH", 1, "C:/probes/lattice.txt")
    assert script.render() == (
        "PROBE_POINTS_IMPORT\nUNITS INCH\nFRAME 1\nC:/probes/lattice.txt\n\n"
    )


def test_inline_own_line_path_renders_after_the_command():
    script = Script(version="26.120")
    script.declare_existing(actuators=2)
    script.emit("SET_PROP_ACTUATOR_PROFILE", 2, "NEWTONS", 4, "C:/props/thrust.txt")
    assert script.render() == ("SET_PROP_ACTUATOR_PROFILE 2 NEWTONS 4\nC:/props/thrust.txt\n\n")


def test_comma_separated_payload_list():
    script = Script(version="26.120")
    script.declare_existing(motions=1)
    script.emit("SET_MOTION_BOUNDARIES", 1, 4, [1, 2, 3, 5])
    assert script.render() == "SET_MOTION_BOUNDARIES 1 4\n1,2,3,5\n\n"


def test_import_renders_the_manual_keyword_block():
    script = Script(version="26.120")
    script.emit("IMPORT", "METER", "STL", "C:/geometry/wing.stl", clear=True)
    assert script.render() == (
        "IMPORT\nUNITS METER\nFILE_TYPE STL\nFILE C:/geometry/wing.stl\nCLEAR\n\n"
    )


def test_import_without_clear_omits_the_presence_keyword():
    script = Script(version="26.120")
    script.emit("IMPORT", "METER", "TRI", "C:/geometry/wing.tri")
    rendered = script.render()
    assert "CLEAR" not in rendered
    assert "FILE_TYPE TRI" in rendered


def test_import_clear_must_be_a_bool():
    script = Script(version="26.120")
    with pytest.raises(CommandArgumentError, match="True or False"):
        script.emit("IMPORT", "METER", "STL", "C:/geometry/wing.stl", clear="CLEAR")


def test_ccs_import_renders_its_toggles_and_path():
    script = Script(version="26.120")
    script.emit("CCS_IMPORT", "ENABLE", "DISABLE", "ENABLE", "C:/geometry/model.csv")
    assert script.render() == (
        "CCS_IMPORT\nCLOSE_COMPONENT_ENDS ENABLE\nUPDATE_PROPERTIES DISABLE\n"
        "CLEAR_EXISTING ENABLE\nFILE C:/geometry/model.csv\n\n"
    )


def test_export_surface_mesh_takes_the_path_on_its_own_line():
    script = Script(version="26.120")
    script.emit("EXPORT_SURFACE_MESH", "OBJ", -1, "C:/geometry/all.obj")
    assert script.render() == "EXPORT_SURFACE_MESH OBJ -1\nC:/geometry/all.obj\n\n"


@pytest.mark.requirement("FR-07")
def test_raw_bypasses_validation_and_sets_the_flag():
    script = Script(version="26.120")
    script.raw("SOME_UNKNOWN_COMMAND 1 2")
    assert script.raw_flag
    assert "SOME_UNKNOWN_COMMAND 1 2" in script.render()


def test_two_scripts_do_not_share_state():
    first = Script(version="26.120")
    second = Script(version="26.120")
    first.emit("START_SOLVER")
    second.emit("CREATE_NEW_COORDINATE_SYSTEM")
    assert "CREATE_NEW_COORDINATE_SYSTEM" not in first.render()


def test_unsteady_monitoring_commands_render_the_manual_grammar():
    # 2026-07-21 case-reproduction backfill (FSM-26.120 pp.344-348, 355): the
    # unsteady plot blocks render exactly as the manual samples.
    script = Script(version="26.120")
    script.emit("NEW_SIMULATION")
    script.emit(
        "UNSTEADY_SOLVER_NEW_FORCE_PLOT",
        frame=1,
        units="NEWTONS",
        parameter="FORCE_X",
        name="Propeller_thrust",
        boundaries=3,
        boundary_indices=[1, 2, 4],
    )
    script.emit(
        "UNSTEADY_SOLVER_NEW_FLUID_PLOT",
        frame=1,
        parameter="VELOCITY",
        name="Propeller_slipstream",
        vertex="-2.0 1.4 0.0",
    )
    script.emit("SOLVER_SET_FARFIELD_LAYERS", 5)
    script.emit("SET_WAKE_TERMINATION_TIME_STEPS", -36)
    text = script.render()
    assert "UNSTEADY_SOLVER_NEW_FORCE_PLOT\nFRAME 1\nUNITS NEWTONS\n" in text
    assert "BOUNDARIES 3\n1,2,4\n" in text
    assert "VERTEX -2.0 1.4 0.0\n" in text
    assert "SOLVER_SET_FARFIELD_LAYERS 5\n" in text
    assert "SET_WAKE_TERMINATION_TIME_STEPS -36\n" in text


def test_bulk_separation_renders_the_grammar_of_its_target_version():
    # 26.1 versus 26.12 manual delta (FSM-26.101 p.341 / FSM-26.120 p.342):
    # 26.12 inserts SEPARATION_TYPE as the second argument.
    later = Script(version="26.120")
    # Broken on 26.120 since 2026-10-12 (RPT-166); the waiver keeps this a test
    # of the grammar the renderer writes, which is all it ever was.
    later.allow_broken("CREATE_BULK_SEPARATION", reason="grammar test, no solver")
    later.emit("CREATE_BULK_SEPARATION", "GEAR", "FLAT_PLATE", 3, 0.2, [1, 3, 5])
    assert later.render() == "CREATE_BULK_SEPARATION GEAR FLAT_PLATE 3 0.2\n1,3,5\n\n"
    earlier = Script(version="26.101")
    earlier.emit("CREATE_BULK_SEPARATION", "GEAR", -1, 0.2)
    assert earlier.render() == "CREATE_BULK_SEPARATION GEAR -1 0.2\n\n"
    with pytest.raises(CommandArgumentError, match="no argument 'separation_type'"):
        Script(version="26.101").emit(
            "CREATE_BULK_SEPARATION",
            "GEAR",
            separation_type="FLAT_PLATE",
            num_boundaries=-1,
            diameter=0.2,
        )


def test_export_surface_sections_exists_only_from_26120():
    later = Script(version="26.120")
    later.emit("EXPORT_SURFACE_SECTIONS", 2, "section.txt")
    assert "EXPORT_SURFACE_SECTIONS 2" in later.render()
    with pytest.raises(CommandNotInVersionError, match="no recorded evidence"):
        Script(version="26.101").emit("EXPORT_SURFACE_SECTIONS", 2, "section.txt")


def test_volume_section_boundary_layer_is_removed_at_26120():
    earlier = Script(version="26.101")
    earlier.declare_existing(volume_sections=2)
    earlier.emit("VOLUME_SECTION_BOUNDARY_LAYER", 2, "DISABLE")
    assert "VOLUME_SECTION_BOUNDARY_LAYER 2 DISABLE" in earlier.render()
    with pytest.raises(CommandNotInVersionError, match=r"FSM-26\.101 p\.365"):
        Script(version="26.120").emit("VOLUME_SECTION_BOUNDARY_LAYER", 2, "DISABLE")


def test_ccs_control_surface_space_axis_pair_is_26120_only():
    later = Script(version="26.120")
    later.emit(
        "NEW_CCS_WING_CONTROL_SURFACE",
        name="Aileron",
        v0=0.5,
        v1=0.7,
        u0=0.15,
        u1=0.15,
        hinge_height=0.5,
        angle=20.0,
        slot_gap=0.001,
        space="REAL",
        axis="Y",
    )
    assert (
        "NEW_CCS_WING_CONTROL_SURFACE Aileron 0.5 0.7 0.15 0.15 0.5 20.0 0.001 REAL Y"
        in later.render()
    )
    earlier = Script(version="26.101")
    earlier.emit("NEW_CCS_WING_CONTROL_SURFACE", "Aileron", 0.5, 0.7, 0.15, 0.15, 0.5, 20.0, 0.001)
    with pytest.raises(CommandArgumentError, match="no argument 'space'"):
        Script(version="26.101").emit(
            "NEW_CCS_WING_CONTROL_SURFACE",
            "Aileron",
            0.5,
            0.7,
            0.15,
            0.15,
            0.5,
            20.0,
            0.001,
            space="REAL",
        )


def test_probe_family_is_available_in_26100():
    # TSR evidence: the probe family grammar is unchanged between 26.1
    # and 26.12 (FSM-26.101 pp.361-362 / FSM-26.120 pp.362-363).
    script = Script(version="26.101")
    script.emit("NEW_PROBE_POINT", "VOLUME", 1.0, 0.5, 0.0)
    script.emit("UPDATE_PROBE_POINTS")
    script.emit("EXPORT_PROBE_POINTS", "C:/probes/out.txt")
    text = script.render()
    assert "NEW_PROBE_POINT VOLUME 1.0 0.5 0.0" in text
    assert "EXPORT_PROBE_POINTS\nC:/probes/out.txt" in text


# PYFS-001, the review REV-002 blocker reproduced at ecc212e. The published
# probe is reproduced verbatim as the first case, so a reader can compare
# this file against the review without translating anything.
#
# The defect: _check_scalar type-checked a STR and returned it unexamined,
# _format_scalar was str(value), and render() joins with "\n". So a newline
# inside any string or path argument became a LINE BOUNDARY, the text after
# it became the next command, and raw_flag stayed False, which is the flag
# whose entire job is to record that a script contains something nobody
# validated (FR-06, FR-07, FR-08a).
#
# Structural fix in three parts, and the third is the one that closes the
# class rather than the case: the two text argument types reject a line
# terminator with a message naming the consequence; comment() prefixes every
# physical line; and emit() checks the RENDERED block, so a future argument
# type or layout cannot reopen the hole without tripping it.


def test_a_newline_in_a_path_argument_cannot_inject_a_command():
    """The review's published probe, verbatim.

    ``s.emit("IMPORT", "METER", "STL", "wing.stl\nSTART_SOLVER", clear=True)``
    used to render START_SOLVER as its own line with ``raw_flag`` False.
    """
    script = Script("26.120")
    with pytest.raises(ScriptLineBreakError) as caught:
        script.emit("IMPORT", "METER", "STL", "wing.stl\nSTART_SOLVER", clear=True)
    message = str(caught.value)
    # The message must name the injected command, not merely say "invalid".
    assert "START_SOLVER" in message
    assert "raw" in message
    # Nothing was appended: the refusal happens before the script is touched.
    assert "START_SOLVER" not in script.render()
    assert script.raw_flag is False


def test_a_newline_in_a_comment_cannot_inject_a_command():
    """``comment("hello\nSTART_SOLVER")`` used to emit a bare command line.

    A comment is not refused, because commenting every line is what the
    caller meant. What must not survive is an uncommented second line.
    """
    script = Script("26.120")
    script.comment("hello\nSTART_SOLVER")
    lines = script.render().splitlines()
    assert lines == ["# hello", "# START_SOLVER"]
    assert script.raw_flag is False


def test_every_line_of_a_multi_line_comment_is_commented():
    """Including the blank one, which becomes a bare ``#`` and not a gap."""
    script = Script("26.120")
    script.comment("first\n\nthird")
    assert script.render().splitlines() == ["# first", "#", "# third"]


@pytest.mark.parametrize(
    "terminator",
    ["\n", "\r\n", "\r", "\x0b", "\x0c", "\x1c", "\x85", "\u2028", "\u2029"],
    ids=["lf", "crlf", "cr", "vt", "ff", "fs", "nel", "line-sep", "para-sep"],
)
def test_every_line_terminator_python_knows_is_refused(terminator):
    """Not just ``\n``.

    The guard is defined by ``str.splitlines`` rather than by a denylist of
    characters, precisely so this parametrization passes. A denylist written
    against CR and LF would let the other seven through, and they still
    arrive as two lines because ``render`` joins what ``splitlines`` split.
    """
    script = Script("26.120")
    with pytest.raises(ScriptLineBreakError) as caught:
        script.emit("IMPORT", "METER", "STL", f"wing.stl{terminator}START_SOLVER")
    # Assert the MESSAGE too, not only the type. The role-review QA pass
    # measured that the refusal named the wrong cause for seven of these
    # nine: it partitioned on a newline, found nothing for CR, VT, FF, FS,
    # NEL and the two Unicode separators, and so reported "the value ends with a
    # line break" while quoting the whole injected string back as the safe
    # prefix. Only the LF case asserted the text, so nothing noticed.
    message = str(caught.value)
    assert "START_SOLVER" in message, message
    assert "would render as 2 script lines" in message, message


def test_a_trailing_line_terminator_is_refused_too():
    """``"wing.stl\n"`` injects nothing by itself and still must not pass.

    It carries no second command, so a check asking "is there text after the
    break" would allow it, and the next command would then be appended to
    this line's own physical line. The invariant is one line, not one command.
    """
    script = Script("26.120")
    with pytest.raises(ScriptLineBreakError):
        script.emit("IMPORT", "METER", "STL", "wing.stl\n")


def test_raw_remains_the_sanctioned_route_and_still_flags():
    """The refusal has an answer, and the answer is the one that records itself.

    This is the control for the whole group: if unvalidated text could not be
    appended at all, the fix would have removed a capability rather than
    closed a hole.
    """
    script = Script("26.120")
    script.raw("START_SOLVER")
    assert "START_SOLVER" in script.render()
    assert script.raw_flag is True


def test_an_ordinary_path_still_emits_unchanged():
    """The guard must not cost a legitimate call anything."""
    script = Script("26.120")
    script.emit("IMPORT", "METER", "STL", "C:/cases/wing.stl")
    assert "C:/cases/wing.stl" in script.render()
    assert script.raw_flag is False


def test_the_emit_choke_point_catches_what_the_argument_checks_miss(monkeypatch):
    """The guard that closes the CLASS rather than the case, exercised.

    The argument-level checks cover the two text types that exist today. The
    loop in emit() covers the invariant: one element of _lines renders as one
    physical line, whatever produced it. The role-review QA pass measured that
    deleting that loop left the whole suite green, which is precisely the
    recurrence the structural-fix rule requires a proven guard against, so the
    formatter is monkeypatched to smuggle a break past the type checks.
    """
    import pyflightstream.script as script_module

    original = script_module.Script._format_scalar

    def leaky(self, value):
        rendered = original(self, value)
        return rendered.replace("wing.stl", "wing.stl\nSTART_SOLVER")

    monkeypatch.setattr(script_module.Script, "_format_scalar", leaky)
    script = Script("26.120")
    with pytest.raises(ScriptLineBreakError) as caught:
        script.emit("IMPORT", "METER", "STL", "wing.stl")
    assert "START_SOLVER" in str(caught.value)
    assert "START_SOLVER" not in script.render()


def test_every_declared_count_is_a_known_count_name():
    """A count argument the emitter does not recognise checks nothing.

    The count-versus-list consistency check keys on the ARGUMENT NAME
    (`_COUNT_ARG_NAMES`), because the vendor spells the count
    differently per command. So a command whose count carries a new
    spelling is emitted with no consistency check at all, and the
    solver, which reads the count and then that many tokens, consumes
    the following command line as data. That is a silent corruption of
    the script, not a syntax error, and nothing reported it.

    This walks the whole database and fails on any list argument the
    emitter would reach without a recognised count, so the next new
    spelling fails the suite instead of shipping unchecked. Two commands
    were escaping when it was written (PFS-8, 2026-08-02):
    UNSTEADY_SOLVER_NEW_FORCE_PLOT (`boundaries`) and
    ASSIGN_AEROELASTIC_COORDINATE_SYSTEMS (`num_index`).

    The walk mirrors `Script._check_counts` rather than approximating
    it, which is the correction of 2026-08-05. The approximation asked
    whether the LAST int before the list was a known count name, and the
    emitter asks whether a known count name was seen at all since the
    previous list; the two agree only while the count sits immediately
    before its list. CREATE_AXIAL_VORTEX_SEPARATION is the first entry
    where it does not (`num_boundaries` is the second argument and the
    index line is the last), so the approximation reported a defect the
    emitter does not have.

    Reading the emitter honestly opens a second question the
    approximation was accidentally answering, so it is asserted
    separately rather than folded in: an int scalar sitting BETWEEN the
    governing count and its list is a candidate for being the real
    count, in which case the emitter checks the list against the wrong
    number. Those are allowed only where the name is a recorded entity
    reference (`_SCALAR_REFERENCE_ARGS`, the frame and actuator indices),
    because that ledger is maintained for its own reasons and says what
    the argument is. An unrecognised int there fails.

    The walk covers the PER-VERSION argument overrides as well as the
    entry-level grammar, which the same pass added. The emitter runs
    against the per-version view, so an override is emitted and count
    checked like any other grammar, while the walk read only the
    entry-level tuple: a count spelled anew inside an override was the
    one shape of this defect the guard could not see.

    One divergence from the emitter is left standing and is asserted
    dormant rather than described. `_check_counts` never resets its
    governing count after consuming a list, and this walk does, so on a
    grammar with TWO list arguments the emitter would check the second
    list against the first list's count while the walk reports nothing.
    No such grammar exists today, and the floor below fails the moment
    one is written, which is the point at which the two behaviours have
    to be reconciled deliberately.
    """
    unspelled: list[str] = []
    interleaved: list[str] = []
    lists_walked = 0
    grammars_walked = 0
    for name, entry in sorted(CommandRegistry.load().commands.items()):
        grammars = [(name, entry.args)]
        grammars += [
            (f"{name} ({version} override)", record.args)
            for version, record in sorted(entry.versions.items())
            if record.args
        ]
        for label, args in grammars:
            grammars_walked += 1
            found_unspelled, found_interleaved, lists = classify_count_spellings(label, args)
            unspelled += found_unspelled
            interleaved += found_interleaved
            lists_walked += lists
    assert not unspelled, (
        "these int arguments introduce a list with no recognised count before them, so "
        "their count is never checked against the list it declares; add the spelling to "
        "_COUNT_ARG_NAMES: " + "; ".join(unspelled)
    )
    assert not interleaved, (
        "these int arguments sit between a count and the list it governs, so if one of "
        "them is the real count the emitter is checking the list against the wrong "
        "number; name it in _COUNT_ARG_NAMES, or record it in _SCALAR_REFERENCE_ARGS if "
        "it cites an entity: " + "; ".join(interleaved)
    )
    # The walk is the guard, so its extent is asserted against a number
    # DERIVED FROM THE DATABASE rather than against a frozen literal.
    # The frozen form was measured to be worthless: `grammars_walked`
    # counts 162 commands plus 3 overrides, so the whole margin above a
    # literal floor of 165 is the override population, and three new
    # commands satisfy the floor with the override walk deleted. A
    # repository whose roadmap is 386 commands erases a frozen floor by
    # working.
    registry = CommandRegistry.load()
    expected_overrides = sum(
        1
        for entry in registry.commands.values()
        for record in entry.versions.values()
        if record.args
    )
    assert grammars_walked == len(registry.commands) + expected_overrides, (
        f"the walk reached {grammars_walked} grammars where the database holds "
        f"{len(registry.commands)} commands and {expected_overrides} per-version argument "
        "overrides; the overrides are the half that is easy to drop silently, and the "
        "emitter runs against them"
    )
    assert lists_walked == sum(
        1
        for entry in registry.commands.values()
        for args in [entry.args, *(r.args for r in entry.versions.values() if r.args)]
        for spec in args
        if spec.is_list
    ), "the walk did not reach every list argument the database declares"
    multi_list = sorted(
        name
        for name, entry in registry.commands.items()
        for args in [entry.args, *(r.args for r in entry.versions.values() if r.args)]
        if sum(1 for spec in args if spec.is_list) > 1
    )
    assert not multi_list, (
        f"grammars {multi_list} declare more than one list argument, where this walk and "
        "Script._check_counts diverge: the emitter keeps the governing count across a "
        "list and this walk resets it. Reconcile the two before the first such command "
        "ships, or the emitter checks the second list against the first list's count"
    )


@pytest.mark.parametrize(
    ("command", "kwargs", "list_arg"),
    [
        (
            "UNSTEADY_SOLVER_NEW_FORCE_PLOT",
            {
                "frame": 1,
                "units": "NEWTONS",
                "parameter": "CL",
                "name": "thrust",
                "boundaries": 2,
                "boundary_indices": [1, 2, 3],
            },
            "boundary_indices",
        ),
        (
            "ASSIGN_AEROELASTIC_COORDINATE_SYSTEMS",
            {"num_index": 2, "frame_indices": [2, 3, 4]},
            "frame_indices",
        ),
    ],
)
def test_the_two_commands_that_escaped_the_count_check_now_refuse(command, kwargs, list_arg):
    """The consequence of the fix, not just the shape of it.

    test_every_declared_count_is_a_known_count_name proves the argument
    NAME is in the checked set. That is the structural half and it would
    stay green if _check_counts itself regressed. These two pin the
    refusal on the exact commands that were escaping, so the check is
    tied to the commands rather than to a set literal.

    The consequence being prevented is not a syntax error: the solver
    reads the declared count and then that many tokens, so a short list
    makes it consume the following command line as data.
    """
    script = Script(version="26.120")
    script.entities.declare_boundaries(6)
    script.entities.declare("frames", 6)
    with pytest.raises(CommandArgumentError) as caught:
        script.emit(command, **kwargs)
    message = str(caught.value)
    assert "the declared count is 2" in message, message
    assert list_arg in message, message
    assert "FSM-26.120" in message, message


# --- FR-48: a command a probe measured broken is refused at emission ----
#
# PYFS-002 of the independent review. VersionView.__getitem__ refuses a
# REMOVED command and a command with no recorded evidence, and had no
# branch at all for BROKEN, so the one status backed by a probe that
# WATCHED the command fail was the one status the emitter ignored. The
# consequence is not a crash: the solver accepts the line, the run
# returns numbers, and nothing distinguishes them from right ones.


def _broken_pairs():
    """Every (canonical version, command) the database records broken.

    Read from the database rather than listed here, so a command
    promoted to broken by a future probe joins the guard on the day the
    promotion lands, with nobody remembering to add it.
    """
    registry = CommandRegistry.load()
    return [
        (version.canonical, name)
        for version in known_versions()
        for name, entry in sorted(registry.commands.items())
        if (record := entry.status_in(version)) is not None and record.status is Status.BROKEN
    ]


def test_the_broken_refusal_has_something_to_refuse():
    """Guard the guard: an empty parametrization passes silently.

    test_every_broken_record_is_refused_at_emission is parametrized from
    the database, so it would report green over zero cases if the last
    broken record were ever promoted away or lost in an edit. That is
    the failure mode where a guard stops guarding without failing, so
    the count is asserted separately.
    """
    pairs = _broken_pairs()
    assert len(pairs) >= 3, (
        "no command is recorded broken in any version, so the FR-48 refusal has "
        f"nothing to prove itself against; pairs found: {pairs}"
    )


@pytest.mark.requirement("FR-48")
@pytest.mark.parametrize(("canonical", "command"), _broken_pairs())
def test_every_broken_record_is_refused_at_emission(canonical, command):
    """The whole class, not the one command the review happened to name.

    Emitted with NO arguments on purpose. These commands share no
    grammar, and the refusal is a fact about the command rather than
    about the call, so it fires before argument binding; passing nothing
    is what lets one guard cover every one of them. If the check were
    ever moved below _bind, this test would report a
    CommandArgumentError instead and fail.

    The control at the end is not decoration. Without it, a mutation
    that refuses EVERY command (say, dropping the status test) leaves
    this test green while the emitter refuses to build anything.
    """
    script = Script(version=canonical)
    with pytest.raises(BrokenCommandError):
        script.emit(command)
    script.emit("NEW_SIMULATION")
    assert script.render().splitlines() == ["NEW_SIMULATION"], (
        "the refusal must not consume the script: nothing was appended for the "
        "refused command, and an unrelated command still emits"
    )
    assert script.waived_commands == ()


def test_the_broken_refusal_names_its_evidence_and_the_way_through():
    """A refusal the reader cannot act on is a refusal they will delete.

    Four things have to be in the message: which version (the same
    command is verified in 26.121), what was observed, the committed
    report that observed it, and the call that proceeds anyway. The
    manual citation comes along because every emission error carries
    one.
    """
    script = Script(version="26.120")
    with pytest.raises(BrokenCommandError) as caught:
        script.emit("AIR_ALTITUDE", 5000.0, "METERS")
    message = str(caught.value)
    assert "26.120" in message, message
    assert "reports/compat/CMP-26120_2026-08-08_full.yaml" in message, message
    assert "FSM-26.120 p.328" in message, message
    assert "allow_broken" in message, message


def test_the_same_command_emits_freely_in_the_version_that_fixed_it():
    """26.121 verified AIR_ALTITUDE, so 26.121 must not refuse it.

    The refusal reads the record of the TARGET version, not of the
    command. A guard keyed on the command name would pass every test
    above and quietly block the hotfix that repaired it.
    """
    script = Script(version="26.121")
    script.emit("AIR_ALTITUDE", 5000.0, "METERS")
    assert script.render().splitlines() == ["AIR_ALTITUDE 5000.0 METERS"]
    assert script.waived_commands == ()


def test_a_waiver_lets_the_command_emit_and_records_what_it_waived():
    """The second half of the assertion PYFS-002 owes.

    Refusing alone would be no fix: the probe layer must emit these
    commands, and an operator may know the defect misses their case. So
    the waiver emits, and what it emits is recorded with the evidence
    and the justification, which is what a manifest reader needs to
    judge the numbers later.
    """
    script = Script(version="26.120")
    script.allow_broken("AIR_ALTITUDE", reason="re-probing the units defect")
    script.emit("AIR_ALTITUDE", 5000.0, "METERS")
    assert script.render().splitlines() == ["AIR_ALTITUDE 5000.0 METERS"]
    (use,) = script.waived_commands
    assert use.command == "AIR_ALTITUDE"
    assert use.version == "26.120"
    assert use.report == "reports/compat/CMP-26120_2026-08-08_full.yaml"
    assert use.reason == "re-probing the units defect"
    assert use.note and "1.056 kg/m^3" in use.note and "0.736 kg/m^3" in use.note


def test_a_waiver_records_one_entry_however_often_the_command_is_emitted():
    """One entry per command, and ``first_line`` holds the FIRST of them.

    The fields describing the breakage are properties of the command,
    the version and the waiver, so a second emission adds no fact.
    ``first_line`` is the exception and is why this test emits three
    different altitudes rather than the same one: the waiver is written
    for a particular call, a script-lifetime waiver covers every later
    one, and a reader who has only the reason cannot tell which emission
    it was written for. This assertion is what makes FIRST mean first;
    the field's other test emits once, so a last-wins implementation
    satisfies it.
    """
    script = Script(version="26.120")
    script.allow_broken("AIR_ALTITUDE", reason="re-probing the units defect")
    for altitude in (0.0, 1000.0, 5000.0):
        script.emit("AIR_ALTITUDE", altitude, "METERS")
    assert len(script.render().splitlines()) == 3
    assert len(script.waived_commands) == 1
    assert script.waived_commands[0].first_line == "AIR_ALTITUDE 0.0 METERS", (
        "first_line must hold the FIRST waived emission, not the latest; got "
        f"{script.waived_commands[0].first_line!r}"
    )


def test_a_waiver_needs_a_justification():
    """The reason is the only field nothing else can supply.

    A waiver without one records that the run leaned on a broken command
    and gives the reader no way to tell whether that was considered, so
    it is worth less than the refusal it replaces.
    """
    script = Script(version="26.120")
    with pytest.raises(CommandArgumentError, match="needs a reason"):
        script.allow_broken("AIR_ALTITUDE", reason="   ")
    with pytest.raises(BrokenCommandError):
        script.emit("AIR_ALTITUDE", 5000.0, "METERS")


def test_a_waiver_for_an_unknown_command_fails_where_the_typo_was_made():
    """Resolved through the version view, so a typo cannot sit silent.

    Left unchecked, `allow_broken("AIR_ALTITUD", ...)` would register a
    waiver nothing ever matches and the emission would refuse with a
    message about the command being broken, sending the reader to look
    at the database instead of at their own line.
    """
    script = Script(version="26.120")
    with pytest.raises(CommandNotInVersionError):
        script.allow_broken("AIR_ALTITUD", reason="typo")


def test_a_waiver_for_a_command_that_is_not_broken_here_records_nothing():
    """A recipe is version portable and the waiver has to be too.

    AIR_ALTITUDE is broken in 26.120 and verified in 26.121. One recipe
    is meant to run against both, so the waiver it carries for the first
    must be accepted by the second, and must NOT make the second report
    a dependency on a broken command that this version does not have.
    """
    script = Script(version="26.121")
    script.allow_broken("AIR_ALTITUDE", reason="broken in 26.120, harmless here")
    script.emit("AIR_ALTITUDE", 5000.0, "METERS")
    assert script.render().splitlines() == ["AIR_ALTITUDE 5000.0 METERS"]
    assert script.waived_commands == ()


# --- REV010-004: emit() type checked a FLOAT and NaN IS a float ------------
#
# Rendering is str(value), so the review's reproduction,
# Script("26.121").emit("SOLVER_SET_CONVERGENCE", math.nan), produced the
# line "SOLVER_SET_CONVERGENCE nan". SolverSettings guards finiteness at the
# layer above; emit is a documented public interface and goes past it.

_NON_FINITE = (float("nan"), float("inf"), float("-inf"))


@pytest.mark.parametrize("bad", _NON_FINITE)
def test_a_non_finite_float_argument_is_refused_at_emission(bad):
    script = Script("26.121")
    with pytest.raises(CommandArgumentError, match="not a finite number"):
        script.emit("SOLVER_SET_CONVERGENCE", bad)
    # And nothing reached the script: a refusal that still emitted would be
    # worse than no refusal, because the line would carry a reason for it.
    assert "nan" not in script.render().lower()
    assert "inf" not in script.render().lower()


@pytest.mark.parametrize("bad", _NON_FINITE)
def test_one_non_finite_element_of_a_float_list_is_refused(bad):
    """Per element: one NaN among finite neighbours is the case that reads
    as ordinary in the emitted line.

    Driven through the list validator with a REAL entry and a REAL spec
    taken from the command database, rather than through ``emit`` on a
    guessed argument order: the only FLOAT_LIST command in the registry
    takes an enum first, and a test that fought that would be testing
    argument dispatch instead of the finiteness rule.
    """
    entry, spec = _first_float_list_spec()
    assert spec is not None, "the registry has no FLOAT_LIST argument to drive"
    with pytest.raises(CommandArgumentError, match="not a finite number"):
        _check_list(entry, spec, [1.0, bad, 2.0])


def test_a_finite_float_list_passes_the_same_validator():
    """The control for the parametrized refusal above."""
    entry, spec = _first_float_list_spec()
    assert _check_list(entry, spec, [1.0, 2.0]) == [1.0, 2.0]


def _first_float_list_spec():
    """Return a real (entry, spec) pair with a FLOAT_LIST argument."""
    from pyflightstream.commands import ArgType

    for _, entry in sorted(CommandRegistry.load().commands.items()):
        for spec in entry.args:
            if spec.type is ArgType.FLOAT_LIST:
                return entry, spec
    return None, None


def test_a_finite_float_still_emits():
    """The control. Without it the refusals above would pass on a validator
    that rejected every float."""
    script = Script("26.121")
    script.emit("SOLVER_SET_CONVERGENCE", 1e-5)
    assert "SOLVER_SET_CONVERGENCE" in script.render()
    assert "1e-05" in script.render() or "0.00001" in script.render()


# --- the CAD body family ----------------------------------------------------
#
# The first chapter entered from a manual reading rather than from a case
# that needed it, so the tests are shaped by what could go wrong in that
# route: a per-edition citation carried across editions, an enum token
# read out of prose, and a phase that lets a geometry command follow the
# solver.


@pytest.mark.parametrize("version", ["26.100", "26.101", "26.120", "26.121"])
def test_the_cad_body_family_emits_on_every_registered_build(version):
    """Documented unchanged in all four editions, so all four must emit.

    A family recorded from one edition and cited from another is the
    defect the per-edition notes exist to prevent, and the cheapest way
    to notice it is to build the same script on every build.
    """
    script = Script(version=version)
    script.emit("CAD_BODY_DELETE", -1)
    script.emit("CAD_BODY_MIRROR", 1, "XZ")
    script.emit("CAD_BODY_ROTATE", 1, "Z", 15.0)
    script.emit("CAD_BODY_SCALE", 1, 0.001)
    script.emit("CAD_BODY_TRANSLATE", 1, 0.0, 0.5, 0.0, "METER")
    script.emit("CAD_BODY_SELECT_BY_THRESHOLD", 1, "Z", 0.0, "BELOW", "DELETE")
    text = script.render()
    assert "CAD_BODY_ROTATE 1 Z 15.0" in text
    assert "CAD_BODY_TRANSLATE 1 0.0 0.5 0.0 METER" in text
    assert "CAD_BODY_SELECT_BY_THRESHOLD 1 Z 0.0 BELOW DELETE" in text


@pytest.mark.parametrize(
    ("command", "args", "expected"),
    [
        ("CAD_BODY_MIRROR", (1, "XY_PLANE"), "XY, XZ, YZ"),
        ("CAD_BODY_ROTATE", (1, "W", 15.0), "X, Y, Z"),
        ("CAD_BODY_SELECT_BY_THRESHOLD", (1, "Z", 0.0, "OVER", "DELETE"), "ABOVE, BELOW"),
        ("CAD_BODY_SELECT_BY_THRESHOLD", (1, "Z", 0.0, "ABOVE", "KEEP"), "SELECT, DELETE"),
    ],
)
def test_a_cad_token_outside_the_documented_set_is_refused(command, args, expected):
    """The token lists were read from the manual's parameter table.

    Two of them (LOGIC and ACTION) were drafted with an extra token by
    the reading tool, which took CAD out of the sentence after the one
    that lists them, so these rows are the shape that defect would take
    if it reached a committed entry.
    """
    script = Script(version="26.120")
    with pytest.raises(CommandArgumentError, match=expected):
        script.emit(command, *args)


# --- an axis printed as a digit is accepted as an integer (PFS-2003.04) -------
#
# A caller transcribing CAD_BODY_ROTATE 1 2 15.0 off the manual page has
# two integers and a float in front of them, and until 0.13.0 exactly
# one of the integers had to be written in quotes: the refusal listed
# the digit among the accepted values and rejected it, naming no remedy.
# An integer that prints as an accepted digit is now accepted and
# printed as that digit; a value outside the set is refused by a message
# that names the accepted spellings, digits included, and the int form.


@pytest.mark.parametrize(
    ("command", "args", "line"),
    [
        ("CAD_BODY_ROTATE", (1, 2, 15.0), "CAD_BODY_ROTATE 1 2 15.0"),
        ("CAD_BODY_ROTATE", (1, "2", 15.0), "CAD_BODY_ROTATE 1 2 15.0"),
        ("CAD_CREATE_ROTATE_CURVES", (1, 3, 20.0, "RETAIN"), "CAD_CREATE_ROTATE_CURVES 1 3 20.0"),
    ],
)
def test_an_axis_given_as_an_integer_is_accepted_and_printed_as_the_digit(command, args, line):
    """RED on the base tree: the int 2 was refused, the string "2" accepted."""
    script = Script(version="26.120")
    script.emit(command, *args)
    assert line in script.render()


def test_an_axis_outside_the_set_is_refused_naming_the_digits_and_the_int_form():
    script = Script(version="26.120")
    with pytest.raises(CommandArgumentError, match=r"one of X, Y, Z, 1, 2, 3.*as an int") as caught:
        script.emit("CAD_BODY_ROTATE", 1, 4, 15.0)
    assert "got 4" in str(caught.value)


def test_a_boolean_is_not_an_axis_even_though_it_is_an_int():
    """True == 1 in Python; it is not the digit 1 on the manual page."""
    with pytest.raises(CommandArgumentError, match="one of X, Y, Z, 1, 2, 3"):
        Script(version="26.120").emit("CAD_BODY_ROTATE", 1, True, 15.0)


def test_an_integer_is_still_refused_where_the_enum_lists_no_digit():
    """The letters-only family keeps refusing an index: the page names letters."""
    with pytest.raises(CommandArgumentError, match="one of X, Y, Z") as caught:
        Script(version="26.120").emit("CAD_BODY_SELECT_BY_THRESHOLD", 1, 3, 0.0, "ABOVE", "DELETE")
    assert "got 3" in str(caught.value)


def test_a_cad_body_command_is_refused_after_the_solver_is_initialized():
    """Phase geometry: a CAD body exists before the mesh does."""
    script = Script(version="26.120")
    script.emit(
        "INITIALIZE_SOLVER",
        solver_model="INCOMPRESSIBLE",
        surfaces=-1,
        wake_termination_x="DEFAULT",
        symmetry="NONE",
    )
    with pytest.raises(ScriptOrderError, match="geometry"):
        script.emit("CAD_BODY_ROTATE", 1, "Z", 15.0)


def test_the_threshold_command_can_only_cite_the_reference_frame():
    """A narrowing this package chose, pinned so it is not a surprise.

    The command's FRAME argument is a coordinate system, and under the
    phase ordering it can only ever be the reference one: the CAD family
    is phase geometry, CREATE_NEW_COORDINATE_SYSTEM is phase setup, so a
    local frame created before the threshold command is refused and one
    created after cannot be cited by a line already emitted.

    Whether the SOLVER allows the other order is unmeasured
    (PLN-20260806-0900). Until it is, this is what the library does, and
    a test says so rather than a comment.
    """
    script = Script(version="26.120")
    script.emit("CAD_BODY_SELECT_BY_THRESHOLD", 1, "Z", 0.0, "BELOW", "DELETE")
    assert "CAD_BODY_SELECT_BY_THRESHOLD 1 Z 0.0 BELOW DELETE" in script.render()

    ordered = Script(version="26.120")
    ordered.emit("CREATE_NEW_COORDINATE_SYSTEM", label="body_axes")
    with pytest.raises(ScriptOrderError, match="geometry"):
        ordered.emit("CAD_BODY_SELECT_BY_THRESHOLD", "body_axes", "Z", 0.0, "BELOW", "DELETE")


# --- CAD Create: the pane settings and the basic shapes ---------------------


@pytest.mark.parametrize("version", ["26.100", "26.101", "26.120", "26.121"])
def test_the_cad_create_basics_emit_on_every_registered_build(version):
    """Documented unchanged in all four editions, so all four must emit."""
    script = Script(version=version)
    script.emit("CAD_CREATE_INITIALIZE")
    script.emit("SET_CAD_CREATE_MERGE_TOLERANCE", 10.0)
    script.emit("SET_CAD_CREATE_SPLINE_SEGMENTS", 250)
    script.emit("SET_CAD_CREATE_SPLINE_LOFT", "C0")
    script.emit("SET_CAD_CURVATURE_REFINEMENT", 120)
    script.emit("CAD_CREATE_BOX", 1, 0.5, 0.5, 0.5, 2.0, 2.0, 1.0)
    script.emit("CAD_CREATE_SPHERE", 1, 0.0, 0.0, 0.0, 2.0)
    script.emit("CAD_CREATE_CYLINDER", 1, 0.0, 0.0, 0.0, 0.1, 1.0, 3.0)
    script.emit("CAD_CREATE_SHEET", 1, "XZ", -0.5, 2.0, 3.0)
    text = script.render()
    assert "CAD_CREATE_BOX 1 0.5 0.5 0.5 2.0 2.0 1.0" in text
    assert "CAD_CREATE_CYLINDER 1 0.0 0.0 0.0 0.1 1.0 3.0" in text
    # A negative offset is documented and must survive rendering: the
    # sheet sits on either side of its plane.
    assert "CAD_CREATE_SHEET 1 XZ -0.5 2.0 3.0" in text


@pytest.mark.parametrize(
    ("command", "expected_default"),
    [
        ("SET_CAD_CREATE_MERGE_TOLERANCE", 1.0),
        ("SET_CAD_CREATE_SPLINE_SEGMENTS", 200),
        ("SET_CAD_CREATE_SPLINE_LOFT", "C2"),
        ("SET_CAD_CURVATURE_REFINEMENT", 80),
    ],
)
def test_the_cad_create_settings_record_the_default_the_manual_states(command, expected_default):
    """A documented default is evidence and is recorded with its citation.

    The four pane settings are the first CAD entries to carry `default`,
    and the field is only ever written where the manual states the value
    (invariant 3), which is why the citation travels with it.
    """
    entry = CommandRegistry.load().commands[command]
    assert entry.default == expected_default
    assert entry.default_ref, f"{command} records a default with no citation"
    assert entry.default_ref.startswith("FSM-")


def test_the_loft_type_takes_the_two_documented_tokens_and_no_other():
    script = Script(version="26.120")
    script.emit("SET_CAD_CREATE_SPLINE_LOFT", "C2")
    with pytest.raises(CommandArgumentError, match="C2, C0"):
        script.emit("SET_CAD_CREATE_SPLINE_LOFT", "C1")


def test_a_basic_shape_is_refused_after_the_solver_is_initialized():
    """Phase geometry: a CAD primitive is built before the mesh exists."""
    script = Script(version="26.120")
    script.emit(
        "INITIALIZE_SOLVER",
        solver_model="INCOMPRESSIBLE",
        surfaces=-1,
        wake_termination_x="DEFAULT",
        symmetry="NONE",
    )
    with pytest.raises(ScriptOrderError, match="geometry"):
        script.emit("CAD_CREATE_SPHERE", 1, 0.0, 0.0, 0.0, 1.0)


# --- CAD Create: virtual curves ---------------------------------------------


@pytest.mark.parametrize("version", ["26.100", "26.101", "26.120", "26.121"])
def test_the_virtual_curve_family_emits_on_every_registered_build(version):
    script = Script(version=version)
    script.emit("CAD_CREATE_CURVE_POINT", 0.0, 1.0, 0.0)
    script.emit("CAD_CREATE_CURVE_LINE", 0.0, 1.0, 0.0, 0.0, 2.0, 1.0)
    script.emit("CAD_CREATE_CURVE_ARC", 0.0, 0.0, 0.0, -1.0, 0.0, 0.0, 0.0, 1.0, 0.0)
    script.emit("CAD_CREATE_CURVE_SELECT", 2)
    script.emit("CAD_CREATE_CURVE_UNSELECT", -1)
    script.emit("CAD_CREATE_CURVE_REVERSE", 1)
    script.emit("CAD_CREATE_CURVE_DELETE_UNSELECTED")
    text = script.render()
    # The arc's nine coordinates in the manual's own sample order, whose
    # first triple is the ORIGIN and not a vertex.
    assert "CAD_CREATE_CURVE_ARC 0.0 0.0 0.0 -1.0 0.0 0.0 0.0 1.0 0.0" in text
    assert "CAD_CREATE_CURVE_SELECT 2" in text


@pytest.mark.parametrize(
    "command",
    ["CAD_CREATE_CURVE_SELECT", "CAD_CREATE_CURVE_UNSELECT", "CAD_CREATE_CURVE_REVERSE"],
)
def test_the_curve_index_commands_take_minus_one_for_every_curve(command):
    """-1 is the documented all-form and must not be refused as an index.

    Nothing in the emitter treats a curve index as an entity citation,
    deliberately: a virtual curve is not a mesh boundary and no
    inventory tracks it, so the value passes as an integer and the
    solver owns the range.
    """
    script = Script(version="26.120")
    script.emit(command, -1)
    assert f"{command} -1" in script.render()


@pytest.mark.parametrize(
    "command",
    [
        "CAD_CREATE_CURVE_DELETE_ALL",
        "CAD_CREATE_CURVE_DELETE_SELECTED",
        "CAD_CREATE_CURVE_DELETE_UNSELECTED",
    ],
)
def test_the_three_curve_deletes_take_no_argument(command):
    """They differ only in the set they act on, which is why none has one."""
    script = Script(version="26.120")
    script.emit(command)
    assert script.render().strip() == command
    with pytest.raises(CommandArgumentError, match="at most 0 arguments"):
        Script(version="26.120").emit(command, 1)


def test_the_curve_constructors_take_no_frame():
    """Unlike the basic shapes, which all take one.

    Pinned because the difference is invisible in the argument names and
    a reader coming from CAD_CREATE_BOX would reasonably pass a frame
    first, which would then be read as the X coordinate.
    """
    entries = CommandRegistry.load().commands
    for name in ("CAD_CREATE_CURVE_POINT", "CAD_CREATE_CURVE_LINE", "CAD_CREATE_CURVE_ARC"):
        assert not any(arg.name == "frame" for arg in entries[name].args), name
    for name in ("CAD_CREATE_BOX", "CAD_CREATE_SPHERE", "CAD_CREATE_CYLINDER"):
        assert entries[name].args[0].name == "frame", name


# --- CAD Create: transforming virtual curves ---------------------------------


@pytest.mark.parametrize("version", ["26.100", "26.101", "26.120", "26.121"])
def test_the_curve_transform_family_emits_on_every_registered_build(version):
    """Eight commands, one grammar, four editions.

    Each line here is the manual's own sample for that command, so the
    test doubles as the record that the emitter reproduces them.
    """
    script = Script(version=version)
    script.emit("CAD_CREATE_ROTATE_CURVES", 1, "2", 20.0, "DELETE")
    script.emit("CAD_CREATE_TRANSLATE_CURVES", 0.5, 0.5, -2.0, "DELETE")
    script.emit("CAD_CREATE_SCALE_CURVES", 2.5, "DELETE")
    script.emit("CAD_CREATE_PROJECT_CURVE", 6, 1, "XZ", 0.0, -1.0, 0.0, "RETAIN")
    script.emit("CAD_CREATE_PROJECT_MULTI_CURVE", 2, 3, 1, "XZ", "RETAIN")
    script.emit("CAD_CREATE_REORDER_CURVES", 1, "+Y")
    script.emit("CAD_CREATE_SELF_MEDIAN_FROM_CURVES")
    script.emit("CAD_CREATE_CONNECT_CURVES")
    text = script.render()
    assert "CAD_CREATE_PROJECT_MULTI_CURVE 2 3 1 XZ RETAIN" in text
    assert "CAD_CREATE_REORDER_CURVES 1 +Y" in text


def test_the_reorder_direction_is_signed_and_a_bare_axis_is_refused():
    """Six tokens, not three: the sign is half the instruction.

    Every other axis argument in this family takes a bare letter, so a
    caller reaching for consistency writes Y and means +Y. The manual
    lists only the signed forms, and a sort direction with no direction
    is not a thing the command can do.
    """
    script = Script(version="26.120")
    script.emit("CAD_CREATE_REORDER_CURVES", 1, "-Z")
    assert "CAD_CREATE_REORDER_CURVES 1 -Z" in script.render()
    with pytest.raises(CommandArgumentError, match="expects one of"):
        Script(version="26.120").emit("CAD_CREATE_REORDER_CURVES", 1, "Y")


def test_the_curve_rotation_takes_the_axis_index_as_well_as_the_letter():
    """The manual's own sample passes the index; the table names letters.

    Same reading as CAD_BODY_ROTATE, and pinned separately because the
    two entries are in different files and a later narrowing of one
    would not touch the other.
    """
    for axis in ("Y", "2"):
        script = Script(version="26.120")
        script.emit("CAD_CREATE_ROTATE_CURVES", 1, axis, 20.0, "RETAIN")
        assert f"CAD_CREATE_ROTATE_CURVES 1 {axis} 20.0 RETAIN" in script.render()


def test_the_projection_direction_is_not_optional():
    """Seven arguments, and the three in the middle are the vector.

    A caller who reads PROJECT_MULTI_CURVE first, which takes no vector
    because its guide curve supplies one, would reasonably try the same
    five-argument shape here and get a projection onto the plane along
    an unstated direction.

    Bound BY KEYWORD deliberately. Written positionally, the fourth
    value lands on `nx` and what fires is the float type check on the
    string, not the required-ness check this test is named for: marking
    nx, ny and nz optional would leave it green. The keyword form has no
    other argument to land on, and the match pins which refusal ran.
    """
    with pytest.raises(CommandArgumentError, match="requires argument 'nx'"):
        Script(version="26.120").emit(
            "CAD_CREATE_PROJECT_CURVE",
            curve_index=6,
            frame=1,
            plane="XZ",
            retain_curve="RETAIN",
        )


def test_exporting_curves_does_not_close_the_geometry_phase():
    """The judgement behind CAD_CREATE_CURVE_EXPORT_CCS carrying phase geometry.

    A phase is the position the ordering rule assigns a command, not a
    description of what it does. Filing a curve export under `export`
    because its name says EXPORT would let a script emit it once and
    then refuse every remaining CAD Create command, which is backwards
    for curves: export a set, build more, export another. The precedent
    is that writing a file does not necessarily end geometry construction.
    """
    script = Script(version="26.120")
    script.emit("CAD_CREATE_CURVE_SELECT", -1)
    script.emit("CAD_CREATE_CURVE_EXPORT_CCS", "first.csv")
    script.emit("CAD_CREATE_CURVE_LINE", 0.0, 0.0, 0.0, 1.0, 0.0, 0.0)
    script.emit("CAD_CREATE_CURVE_EXPORT_CCS", "second.csv")
    text = script.render()
    assert text.index("first.csv") < text.index("CAD_CREATE_CURVE_LINE") < text.index("second.csv")
    entries = CommandRegistry.load().commands
    assert entries["CAD_CREATE_CURVE_EXPORT_CCS"].phase == Phase.GEOMETRY
    assert entries["EXPORT_SURFACE_MESH"].phase == Phase.CONTROL


def test_the_two_projections_disagree_about_where_their_curves_come_from():
    """Everything else in the family acts on the selection; these take indices.

    Pinned as a pair because the difference is the reason both exist,
    and because a reader who has just written CAD_CREATE_CURVE_SELECT
    would expect the projection to honour it.

    The selection-driven set is DERIVED rather than listed. Written as a
    six-name tuple it excluded whatever was added next, and the mirror
    command is already known to be coming: a transform landing outside
    the tuple would be silently unchecked by a test whose name claims to
    cover the family.
    """
    entries = CommandRegistry.load().commands
    transforms = {
        name
        for name in entries
        if name.startswith("CAD_CREATE_")
        and any(
            token in name
            for token in ("ROTATE", "TRANSLATE", "SCALE", "MIRROR", "PROJECT", "REORDER")
        )
    }
    projections = {"CAD_CREATE_PROJECT_CURVE", "CAD_CREATE_PROJECT_MULTI_CURVE"}
    assert projections <= transforms, "the derivation stopped finding the projections"
    for name in sorted(transforms - projections):
        assert not any("curve_index" in arg.name for arg in entries[name].args), (
            f"{name} names a curve by index; every transform but the two projections "
            "acts on the selection, and this one is outside that rule"
        )
    assert [arg.name for arg in entries["CAD_CREATE_PROJECT_CURVE"].args][0] == "curve_index"
    assert [arg.name for arg in entries["CAD_CREATE_PROJECT_MULTI_CURVE"].args][:2] == [
        "curve_index_1",
        "curve_index_2",
    ]


def test_every_cad_command_is_available_on_every_registered_build():
    """The four-build claim, walked from the chapter rather than listed.

    Three chapter tests above name their commands by hand, which is what
    a readable emission test should do. What they cannot do is carry the
    claim the chapter headers and the CHANGELOG make about the WHOLE
    chapter, and three of the entries entered with them
    (CAD_CREATE_CURVE_DELETE_ALL, CAD_CREATE_CURVE_DELETE_SELECTED,
    CAD_CREATE_CURVE_EXPORT_CCS) are exercised on 26.120 alone. An entry
    added tomorrow joins no hand-written list at all.

    So this derives the set from the chapter field and asserts the claim
    directly. It is not a duplicate of the emission tests: those check
    what a command renders, this checks that the chapter says what it
    says about every member of itself.
    """
    registry = CommandRegistry.load()
    # SET_CCS_TE_BLEND_LENGTH is the one member that arrives LATER, with the
    # 26.125 edition (FR-423, FSM-26.125 p.298); it is pinned to that build here
    # and kept out of the chapter the claim below is about. 26.126 carries the
    # 26.125 rows (FR-3402), and 26.127 its FSM-26.127 reading (FR-3406).
    later = {"SET_CCS_TE_BLEND_LENGTH"}
    assert set(registry.commands["SET_CCS_TE_BLEND_LENGTH"].versions) == {
        "26.125",
        "26.126",
        "26.127",
        "27.060",
    }
    members = sorted(
        name
        for name, entry in registry.commands.items()
        if entry.chapter in {"cad", "cad_create"} and name not in later
    )
    assert len(members) >= 33, (
        f"the CAD chapters hold {len(members)} entries; the walk found fewer than the "
        "33 entered by 2026-08-06, so the chapter filter has stopped matching"
    )
    # The claim is about the builds the chapter ARRIVED on, and the
    # chapter arrived at 26.100: the CAD and cross-section families are
    # 75 of the commands 26.100 gained over 26.000 (RPT-024). So the
    # builds split in two and each half is pinned, rather than one being
    # skipped by name.
    #
    # Twice now a wider skip would have hidden something. The first
    # version skipped 26.000 by name and would have skipped three more
    # when they were registered. The second asserted the three carried
    # NO command at all, which was true for one day and stopped being
    # true the moment their own editions were read.
    available: dict[str, list[str]] = {}
    for version in known_versions():
        view = registry.for_version(version.canonical)
        available[version.canonical] = [name for name in members if name in view]

    whole = sorted(c for c, names in available.items() if len(names) == len(members))
    assert whole == [
        "26.100",
        "26.101",
        "26.120",
        "26.121",
        "26.122",
        "26.123",
        "26.124",
        "26.125",
        "26.126",
        "26.127",
        "27.060",
    ], (
        "the builds carrying the CAD chapter WHOLE are " + ", ".join(whole) + "; the "
        "chapter arrives at 26.100 and every build from there on documents all of it"
    )

    # The older half carries a PART, and the part is pinned by size so
    # that a build losing rows shows up here. Zero would mean the build
    # was never read; the full 45 would mean the chapter did not arrive
    # at 26.100 after all.
    # 25.000 went from 15 to 16 when CAD_CREATE_AUTO_CROSS_SECTIONS was
    # read page against page. The mechanical sweep had withheld that row
    # because the declared arity disagreed with the heading, and the
    # disagreement was the finding rather than the error: that edition
    # takes one argument fewer, and the row it now carries states so.
    # By NAME and not only by count. The previous form asserted three
    # numbers, so swapping one CAD command for another on 25.000 passed
    # while the set changed underneath it; the count is what moved when
    # a row was recovered, and the names are what the claim is about.
    # A build with NO ROWS AT ALL is a third state and is asserted here
    # rather than lumped with the partial ones, because the two mean
    # opposite things. A pre-26.100 build carries a PART of the chapter
    # because its own edition documents a part, which is a measured fact
    # about that edition and should never change. A build carrying NONE
    # is one registered with inheritance off before any row was written
    # for it, which is a transient.
    #
    # THE ASSERTION STAYS EVEN THOUGH THE LIST IS NOW EMPTY, and the
    # reason is that deleting it was the mistake. 26.123 was registered
    # on 2026-08-17 carrying no CAD row, was pinned here, and gained its
    # rows the same day; the bucket was then removed rather than emptied,
    # and a skeptic pointed out that nothing else in this test can see a
    # zero-row build at all. `whole` is a pinned list a new build is
    # simply absent from, and `named` and `partial` both filter zero-row
    # builds out before comparing. An empty literal is a real assertion:
    # the next build registered with inheritance off appears here on the
    # day it is registered, which is exactly when somebody should see it.
    empty = sorted(canonical for canonical, names in available.items() if not names)
    assert empty == [], (
        "these registered builds carry NO CAD command at all: "
        + ", ".join(empty)
        + ". That is the state a build registered with inheritance off sits in until "
        "its documented rows are written, so if one was just registered this is "
        "expected and the fix is to write its rows. If it is a build that HAD rows, "
        "it has lost every one of them"
    )

    named = {c: tuple(sorted(names)) for c, names in available.items() if c not in whole and names}
    assert named["25.000"] == named["25.100"] == named["26.000"], (
        "the three pre-26.100 builds carry different parts of the CAD chapter: "
        f"{ {c: v for c, v in named.items()} }. They are supposed to carry the same "
        "eighteen, the chapter arriving whole only at 26.100"
    )
    assert named["25.000"] == (
        "CAD_CREATE_AUTO_ANNULAR_CROSS_SECTIONS",
        "CAD_CREATE_AUTO_CROSS_SECTIONS",
        "CAD_CREATE_CROSS_SECTION",
        "CAD_CREATE_CURVE_ARC",
        "CAD_CREATE_CURVE_DELETE_ALL",
        "CAD_CREATE_CURVE_DELETE_SELECTED",
        "CAD_CREATE_CURVE_DELETE_UNSELECTED",
        "CAD_CREATE_CURVE_EXPORT_CCS",
        "CAD_CREATE_CURVE_LINE",
        "CAD_CREATE_CURVE_POINT",
        "CAD_CREATE_CURVE_REVERSE",
        "CAD_CREATE_CURVE_SELECT",
        "CAD_CREATE_CURVE_UNSELECT",
        "CAD_CREATE_IMPORT_CURVE_CCS",
        "CAD_CREATE_IMPORT_CURVE_TXT",
        "CAD_CREATE_INITIALIZE",
        "CONVERT_CAD_TO_MESH",
        "IMPORT_CAD",
    ), f"the CAD commands the older builds carry are now {named['25.000']}"
    partial = {c: len(names) for c, names in available.items() if c not in whole and names}
    assert partial == {"25.000": 18, "25.100": 18, "26.000": 18}, (
        f"the pre-26.100 builds carry {partial} of the {len(members)} CAD commands; "
        "each of those counts is a measured edition surface, so a change here is "
        "either a sweep that found more or a row that was lost"
    )

    # And what they carry must be a SUBSET of the whole chapter, not a
    # different set: a command on an old build and on no new one would
    # mean the chapter is not simply growing.
    for canonical, names in available.items():
        assert set(names) <= set(members), canonical


# --- CAD Create: imports, cross-sections and the lofted meshes --------------


@pytest.mark.parametrize("version", ["26.100", "26.101", "26.120", "26.121"])
def test_the_remaining_cad_create_families_emit_on_every_registered_build(version):
    """Every line below is the manual's own sample for that command.

    The frame is declared rather than created: the samples cite frame 2
    and CREATE_NEW_COORDINATE_SYSTEM is a setup command, so a geometry
    command cannot follow one (PLN-20260806-0900).
    """
    script = Script(version=version)
    script.declare_existing(frames=2)
    script.emit("CAD_CREATE_IMPORT_CURVE_TXT", "METER", "2D", 2, "XZ", "curve.txt")
    script.emit("CAD_CREATE_IMPORT_CURVE_CCS", "FEET", 1, -1, "model.csv")
    script.emit("CAD_CREATE_IMPORT_CURVE_P3D", "METER", "FALSE", 2, -1, "grid.p3d")
    script.emit("CAD_CREATE_CROSS_SECTION", 1, "XZ", 0.0, 1, 3)
    script.emit("CAD_CREATE_AUTO_CROSS_SECTIONS", 1, "Y", 20, 1, "3", 1.2, "NONE", "MESH")
    script.emit("CAD_CREATE_AUTO_ANNULAR_CROSS_SECTIONS", 1, 20, 2)
    script.emit("CAD_CREATE_WING_MESH_FROM_CCS", "Wing", "TRUE", "BLUNT", "TRUE", "C2", "C0")
    script.emit("CAD_CREATE_FUSELAGE_MESH_FROM_CCS", "Fuselage", "TRUE", "C2", "C0")
    script.emit("CAD_CREATE_REVOLVE_MESH_FROM_CCS", "Pod", 1, "X", 0.0, 360.0, "TRUE", "C2", "C0")
    text = script.render()
    assert "CAD_CREATE_AUTO_CROSS_SECTIONS 1 Y 20 1 3 1.2 NONE MESH" in text
    assert "CAD_CREATE_IMPORT_CURVE_TXT METER 2D 2 XZ\ncurve.txt" in text


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        ("CAD_CREATE_AUTO_CROSS_SECTIONS", 8),
        ("CAD_CREATE_REVOLVE_MESH_FROM_CCS", 8),
    ],
)
def test_the_two_wrapped_signatures_carry_all_eight_arguments(command, expected):
    """Their manual headings WRAP, and the signature parser reports seven.

    `CAD_CREATE_AUTO_CROSS_SECTIONS` puts CAD_MESH alone on the second
    line and `CAD_CREATE_REVOLVE_MESH_FROM_CCS` puts LOFT_TYPE_V there,
    so a database drafted from the parsed signature would be one
    argument short on both and the shortfall would be silent: the
    emitter would accept a seven-token call and the solver would read
    the line differently. Both samples pass eight tokens, which is what
    settles it, and this pins the count against a future redraft.
    """
    entry = CommandRegistry.load().commands[command]
    assert len(entry.args) == expected, [arg.name for arg in entry.args]


def test_the_loft_direction_names_mean_different_things_per_command():
    """U and V index the component's parametric directions, not the model's.

    On the wing they are chordwise and spanwise; on the fuselage and the
    body of revolution they are radial and axial. The argument names are
    identical across the three, so a value carried across from one to
    another means something else, which is the reason this is a test and
    not only a note.
    """
    entries = CommandRegistry.load().commands
    for name in (
        "CAD_CREATE_WING_MESH_FROM_CCS",
        "CAD_CREATE_FUSELAGE_MESH_FROM_CCS",
        "CAD_CREATE_REVOLVE_MESH_FROM_CCS",
    ):
        names = [arg.name for arg in entries[name].args]
        assert names[-2:] == ["loft_type_u", "loft_type_v"], name
    assert "CHORDWISE" in entries["CAD_CREATE_WING_MESH_FROM_CCS"].notes.upper()
    assert "RADIAL" in entries["CAD_CREATE_FUSELAGE_MESH_FROM_CCS"].notes.upper()
    assert "RADIAL" in entries["CAD_CREATE_REVOLVE_MESH_FROM_CCS"].notes.upper()


def test_close_ends_accepts_the_documented_pair_and_the_printed_token():
    """The tables say OPEN or CLOSED and all three samples pass TRUE.

    Refusing either side would refuse something the manual states, so
    all three are accepted and the note records that only TRUE is
    evidenced by a printed call. Pinned because a later narrowing to the
    table's pair alone would silently reject every sample in the
    chapter.
    """
    for value in ("TRUE", "OPEN", "CLOSED"):
        script = Script(version="26.120")
        script.emit("CAD_CREATE_FUSELAGE_MESH_FROM_CCS", "Fuselage", value, "C2", "C0")
        assert f"CAD_CREATE_FUSELAGE_MESH_FROM_CCS Fuselage {value} C2 C0" in script.render()


def test_close_ends_does_not_accept_the_neighbouring_arguments_token():
    """FALSE belongs to MARK_TRAILING_EDGES and was pasted into CLOSE_ENDS.

    It shipped in the commit that entered these three commands, in the
    same file whose CAD_MESH argument refuses an invented token by name.
    No CLOSE_ENDS table and no CLOSE_ENDS sample carries FALSE in any of
    the four editions; MARK_TRAILING_EDGES, two rows above on the wing
    command, is where it comes from and legitimately keeps it.
    """
    entries = CommandRegistry.load().commands
    for name in (
        "CAD_CREATE_WING_MESH_FROM_CCS",
        "CAD_CREATE_FUSELAGE_MESH_FROM_CCS",
        "CAD_CREATE_REVOLVE_MESH_FROM_CCS",
    ):
        close_ends = next(a for a in entries[name].args if a.name == "close_ends")
        assert "FALSE" not in (close_ends.values or ()), name
    wing = entries["CAD_CREATE_WING_MESH_FROM_CCS"]
    marks = next(a for a in wing.args if a.name == "mark_trailing_edges")
    assert set(marks.values or ()) == {"TRUE", "FALSE"}, (
        "the control: the argument the token really belongs to must keep it"
    )
    with pytest.raises(CommandArgumentError, match="expects one of"):
        Script(version="26.120").emit(
            "CAD_CREATE_FUSELAGE_MESH_FROM_CCS", "Fuselage", "FALSE", "C2", "C0"
        )


def test_the_cad_mesh_selector_is_not_given_an_invented_token_set():
    """Only MESH is ever printed; the other spelling is a probe question.

    The manual describes the argument in prose and enumerates nothing,
    so an enum here would mean inventing the CAD token. This chapter
    made that mistake twice before the entries were reviewed, which is
    why the absence is pinned rather than left to a reader's judgement.
    """
    entry = CommandRegistry.load().commands["CAD_CREATE_AUTO_CROSS_SECTIONS"]
    cad_mesh = next(arg for arg in entry.args if arg.name == "cad_mesh")
    assert cad_mesh.values is None, (
        "cad_mesh was given a value set; the manual enumerates none and only MESH "
        "is printed, so any set here is invented rather than cited"
    )
    script = Script(version="26.120")
    script.emit("CAD_CREATE_AUTO_CROSS_SECTIONS", 1, "Y", 20, 1, "3", 1.2, "NONE", "CAD")
    assert "NONE CAD" in script.render()


# --- Mesh Operations --------------------------------------------------------


@pytest.mark.parametrize(
    ("version", "command"), [("26.120", "SURFACE_ROTATE"), ("26.123", "ROTATE_SURFACE")]
)
def test_a_mesh_rotation_may_cite_a_frame_created_before_it(version, command):
    """PFS-2034.02: the rotation cites a frame, and the manual's own sample cites
    a created one, so the command is phase setup and follows the frame it names;
    a rotation about the reference frame still leads a script. RED on bf9fe31:
    ScriptOrderError, a geometry command after the setup phase."""
    script = Script(version=version)
    script.declare_existing(boundaries={"Blade1": 1, "S": 2})
    frame = helpers.coordinate_frame(
        script, name="NAC", origin=(0.4, 0.0, 0.1), x_axis=(1, 0, 0), y_axis=(0, 1, 0)
    )
    helpers.rotate_surfaces(script, frame=frame, axis="Y", angle_deg=3.0, boundaries=[1, 2])
    lines = script.render().splitlines()
    assert lines.index("NAME NAC") < next(
        i for i, line in enumerate(lines) if line.startswith(command)
    )
    assert CommandRegistry.load().commands[command].phase is Phase.SETUP


@pytest.mark.parametrize("version", ["26.100", "26.101", "26.120", "26.121"])
def test_the_mesh_operations_chapter_emits_on_every_registered_build(version):
    """Each line is the manual's own sample, including the two blocks.

    The frame is declared because the samples cite frame 3 and a
    coordinate system is created in the setup phase, which cannot
    precede a geometry command (PLN-20260806-0900); the rotation, a
    setup command since 0.14.0 (PFS-2034.02), and the translation in a
    frame, one since 0.19.0 (FR-100), could follow a created frame, and
    are emitted LAST here so the geometry samples before them keep their
    phase; the golden moved with them.
    """
    script = Script(version=version)
    script.declare_existing(frames=3)
    script.emit("TRANSLATE_SURFACE_BY_FRAME", 1, 3, 2)
    script.emit("SURFACE_SCALE", 1, 1.0, 0.5, 0.5, 2)
    script.emit("SURFACE_MIRROR", 1, 2, 2, "TRUE", "FALSE")
    script.emit("SURFACE_LINEAR_COPY_PASTE", 1, 4, 2, "METER", 0.5, -2.0, 0.0)
    script.emit("SURFACE_CIRCULAR_COPY_PASTE", 1, 2, "1", 10, 90.0)
    script.emit("SURFACE_COMBINE", 2, [1, 3])
    script.emit("SURFACE_AUTO_HOLE_FILL", 2)
    script.emit("SURFACE_INVERT", 2)
    script.emit("SURFACE_RENAME", 2, "Fuselage")
    script.emit("SELECT_MESH_NODE", 3)
    script.emit("TRANSFORM_SELECTED_NODES", 1, "TRANSLATION", -1.0, 0.0, 0.0)
    script.emit("TRANSLATE_SURFACE_IN_FRAME", 1, 0.0, 1.0, 1.4, "INCH", 3, "ENABLE")
    script.emit(
        "SURFACE_ROTATE",
        frame=3,
        axis="X",
        angle=-20.0,
        surfaces=1,
        surface_indices=[2],
        split_vertices="DISABLE",
        adaptive_mesh="DISABLE",
        detach_normal_to_axis="ENABLE",
    )
    # Byte-exact, not spot checks. Three substrings out of thirteen
    # emitted commands left ten of the manual's own sample lines
    # asserted only for "does not raise", and the 2026-08-07 QA pass
    # measured what that costs: flipping SURFACE_SCALE to keyword_block
    # rendered a six-line block where the manual prints one inline line,
    # and the whole suite stayed green. These are deterministic ASCII.
    #
    # One golden for all four builds is the stronger claim: the four
    # editions document this chapter with the same grammar throughout,
    # so a per-version difference appearing here is itself the finding.
    golden = (GOLDENS / "mesh_operations_chapter.txt").read_text(encoding="utf-8")
    assert script.render() == golden


def test_the_all_surfaces_sentinel_is_zero_on_the_two_translations():
    """Minus one everywhere else, zero on these two, per the manual.

    The chapter never contrasts them, so a script reaching for -1 out of
    habit translates surface -1 rather than every surface.

    This test asserted only that the notes SAID so, on the reasoning
    that "nothing can refuse it, since both are valid integers". That
    reasoning was wrong and the 2026-08-07 review measured how wrong:
    the emitter refused the documented 0 and accepted the meaningless
    -1, exactly inverted, and the refusal message steered the caller to
    -1. The sentinel is a per-command fact, so it now lives on the
    argument (ArgSpec.all_sentinel) instead of being fixed per entity
    kind in the emitter, and this asserts the behaviour rather than the
    prose.
    """
    entries = CommandRegistry.load().commands

    for name, args in (
        ("TRANSLATE_SURFACE_IN_FRAME", (1, 0.0, 1.0, 1.4, "INCH")),
        ("TRANSLATE_SURFACE_BY_FRAME", (1, 2)),
    ):
        assert entries[name].args[-1 if name.endswith("BY_FRAME") else -2].all_sentinel == 0
        tail = ("ENABLE",) if name.endswith("IN_FRAME") else ()
        script = Script(version="26.120")
        script.declare_existing(boundaries=6, frames=2)
        script.emit(name, *args, 0, *tail)
        assert f"{name} " in script.render(), f"{name} must accept its documented 0"

        script = Script(version="26.120")
        script.declare_existing(boundaries=6, frames=2)
        with pytest.raises(ScriptReferenceError, match="0 selecting all boundaries"):
            script.emit(name, *args, -1, *tail)

    # The converse, so the two are not both simply permissive: every
    # other surface argument in the chapter keeps -1 and refuses 0.
    # Every command whose page states the -1 form, so none of the nine
    # declarations rests on the inventory literal in test_command_db
    # alone. The 2026-08-07 QA pass showed that literal is not a guard:
    # editing a declaration and its row together left the suite green
    # while the documented all-form became refused.
    for version, name, args, rendered in (
        ("26.120", "SURFACE_SCALE", (1, 2.0, 2.0, 2.0), "SURFACE_SCALE 1 2.0 2.0 2.0 -1"),
        ("26.120", "SURFACE_CUT_BY_PLANE", (1, "XZ", 0.5), "SURFACE -1"),
        ("26.120", "SURFACE_SELECT_BY_ID", (), "SURFACE_SELECT_BY_ID -1"),
        ("26.120", "SURFACE_INVERT", (), "SURFACE_INVERT -1"),
        ("26.100", "SELECT_GEOMETRY_BY_ID", (), "SELECT_GEOMETRY_BY_ID -1"),
        ("26.121", "DELETE_SURFACES", (), "DELETE_SURFACES -1"),
    ):
        script = Script(version=version)
        script.declare_existing(boundaries=6, frames=2)
        script.emit(name, *args, -1)
        assert rendered in script.render(), f"{name} must accept its documented -1"

        script = Script(version=version)
        script.declare_existing(boundaries=6, frames=2)
        with pytest.raises(ScriptReferenceError, match="-1 selecting all boundaries"):
            script.emit(name, *args, 0)

    # EXPORT_SURFACE_MESH separately: its path argument follows the
    # index, so it does not fit the trailing-index shape above.
    exporting = Script(version="26.120")
    exporting.declare_existing(boundaries=6)
    exporting.emit("EXPORT_SURFACE_MESH", "STL", -1, "all_surfaces.stl")
    assert "EXPORT_SURFACE_MESH STL -1" in exporting.render()
    refusing = Script(version="26.120")
    refusing.declare_existing(boundaries=6)
    with pytest.raises(ScriptReferenceError, match="-1 selecting all boundaries"):
        refusing.emit("EXPORT_SURFACE_MESH", "STL", 0, "x.stl")


def test_the_mirror_plane_is_an_index_and_refuses_a_plane_name():
    """The one plane argument in the database that is not a letter pair.

    FSM-26.120 p.311 gives 1 for YZ, 2 for XZ and 3 for XY. Every
    neighbouring command spells a plane with letters, so passing XZ here
    is the natural mistake and it must not silently become something
    else.
    """
    script = Script(version="26.120")
    script.declare_existing(boundaries=6, frames=2)
    script.emit("SURFACE_MIRROR", 1, 2, 2, "TRUE", "FALSE")
    assert "SURFACE_MIRROR 1 2 2 TRUE FALSE" in script.render()
    with pytest.raises(CommandArgumentError, match="expects one of 1, 2, 3"):
        Script(version="26.120").emit("SURFACE_MIRROR", 1, 2, "XZ", "TRUE", "FALSE")


def test_the_renamed_selection_command_is_recorded_once_per_edition():
    """A rename the manual performs without ever stating a removal.

    SELECT_GEOMETRY_BY_ID is documented up to and including the February
    edition and SURFACE_SELECT_BY_ID in every edition after it, with the
    same argument and the same sample. Each carries only the versions
    that document it, so emitting the wrong one for a build is refused
    rather than silently accepted.

    The earlier half of that sentence was written as "the February
    edition alone" while 26.100 was the OLDEST registered build, which
    made a fact about the registry read as a fact about the vendor. The
    25 series and 26.000 document it too, so the boundary is where it
    STOPS, and that is what is asserted now.
    """
    registry = CommandRegistry.load()
    assert sorted(registry.commands["SELECT_GEOMETRY_BY_ID"].versions) == [
        "25.000",
        "25.100",
        "26.000",
        "26.100",
    ]
    assert sorted(registry.commands["SURFACE_SELECT_BY_ID"].versions) == [
        "26.101",
        "26.120",
        "26.121",
        # 26.122 is absent and reaches this command by inheritance; 26.123
        # is present because it inherits nothing, so every row it carries
        # was written from a reading of its own edition.
        "26.123",
        # 26.124 carries the 26.123 manual itself, so its row was carried on that identity.
        "26.124",
        # 26.125 reads it unchanged in its own edition (FSM-26.125, FR-423).
        "26.125",
        # 26.126 is read from FSM-26.125 and carries its row (FR-3402).
        "26.126",
        # 26.127 reads it unchanged in its own edition (FSM-26.127, FR-3406).
        "26.127",
        "27.060",
    ]
    Script(version="26.100").emit("SELECT_GEOMETRY_BY_ID", 2)
    Script(version="26.120").emit("SURFACE_SELECT_BY_ID", 2)
    with pytest.raises(CommandNotInVersionError):
        Script(version="26.120").emit("SELECT_GEOMETRY_BY_ID", 2)
    with pytest.raises(CommandNotInVersionError):
        Script(version="26.100").emit("SURFACE_SELECT_BY_ID", 2)


def test_the_two_surface_deletes_stop_at_the_edition_that_replaced_them():
    """SURFACE_DELETE and SURFACE_CLEARALL give way to DELETE_SURFACES.

    Six editions document the pair and the seventh documents the
    replacement instead. Neither is `removed`: this database promotes to
    that status only when a manual STATES a removal, and FSM-26.121 states
    nothing, it simply stops printing them.

    "Three editions" here meant the three registered when it was
    written. The 25 series and 26.000 document the pair too, so the fact
    is older than the registry was, and the boundary that matters is
    unchanged: the replacement arrives at 26.121.

    AND THE EMITTER STILL ACCEPTS THEM ON 26.121, which is asserted here
    rather than wished away. 26.121 is a real hotfix of 26.120 and
    inherits its records; inheritance is per version and cannot be
    denied per command, so a database that knows the 26.121 manual
    dropped these two has no way to say so (PLN-20260807-1010). Pinning
    the permissive behaviour is what makes the plan row's fix visible
    when it lands: this test will have to change.
    """
    registry = CommandRegistry.load()
    for name in ("SURFACE_DELETE", "SURFACE_CLEARALL"):
        entry = registry.commands[name]
        assert sorted(entry.versions) == [
            "25.000",
            "25.100",
            "26.000",
            "26.100",
            "26.101",
            "26.120",
        ], name
        assert all(r.status is Status.DOCUMENTED for r in entry.versions.values()), name
        evidence = entry.evidence_in(next(v for v in known_versions() if v.canonical == "26.121"))
        assert evidence is not None and evidence.inherited, (
            f"{name} reaches 26.121 by inheritance; if that stops being true the "
            "plan row has landed and this test states the old behaviour"
        )
    # Its replacement is documented by every edition from 26.121 on,
    # which is the whole life of the command so far. The list is pinned
    # rather than counted so that a build joining it is a decision.
    # 26.123 joined on 2026-08-17 with a row of its own rather than by
    # inheritance, which is what a build registered inheriting nothing
    # gives every command it documents.
    assert sorted(registry.commands["DELETE_SURFACES"].versions) == [
        "26.121",
        "26.122",
        "26.123",
        "26.124",
        "26.125",
        "26.126",
        "26.127",
        "27.060",
    ]


def test_the_untyped_axis_of_the_circular_pattern_has_no_invented_value_set():
    """Its parameter table enumerates nothing and only the index 1 is printed.

    SURFACE_ROTATE four entries above documents the dual letter-or-index
    form outright, so the likely set is not a mystery; it is uncited for
    THIS command, and this database has already shipped one invented
    token set by accident.
    """
    entry = CommandRegistry.load().commands["SURFACE_CIRCULAR_COPY_PASTE"]
    axis = next(arg for arg in entry.args if arg.name == "axis")
    assert axis.values is None
    rotate = CommandRegistry.load().commands["SURFACE_ROTATE"]
    rotate_axis = next(arg for arg in rotate.args if arg.name == "axis")
    assert set(rotate_axis.values or ()) == {"X", "Y", "Z", "1", "2", "3"}, (
        "the control: the sibling whose table DOES enumerate must carry the set"
    )


# --- Motion Definitions -----------------------------------------------------


def test_the_6dof_family_emits_the_manual_samples():
    """Every line here is the manual's own printed call."""
    script = Script(version="26.120")
    script.declare_existing(motions=1)
    script.emit("SET_MOTION_MASS_PROPERTIES", 1, 1200.5, 12.5, 45.3, 0.3, 0.0, 12.4, 13.5)
    script.emit("SET_MOTION_GRAVITY", 1, 0.0, 0.0, -9.81)
    script.emit("SET_MOTION_CUSTOM_TABLE", "VELOCITY-TIME", 1, "motion.txt")
    script.emit("SET_MOTION_6DOF_INITIAL_VELOCITY", 1, 10.0, 0.0, -25.0)
    script.emit("SET_MOTION_6DOF_INITIAL_ANGULAR_VELOCITY", 1, 0.0, 0.0, -0.25)
    script.emit(
        "SET_MOTION_6DOF_ACTIVE_VARIABLES",
        1,
        ["U DISABLE", "V DISABLE", "W DISABLE", "P DISABLE", "Q ENABLE", "R ENABLE"],
    )
    script.emit("SET_6DOF_MOTION_SYMMETRY_LOADS", 1, "ENABLE")
    script.emit("CREATE_NEW_6DOF_EXTERNAL_FORCE", 1, 0.0, -0.2, 1.2, 0.0, 0.25, -3000.0, 0.0, 0.0)
    script.emit("CREATE_NEW_6DOF_CUSTOM_FORCE", 1, "FORCE_VS_TIME", "profile.txt")
    script.emit(
        "CREATE_NEW_6DOF_SPRING_FORCE", 1, 0.0, -0.2, 1.2, 0.0, 0.0, -1.0, 0.1, 0.05, 0.06, 1e5
    )
    script.emit("DELETE_6DOF_EXTERNAL_FORCE", 1, 1)
    script.emit("EXPORT_6DOF_TRAJECTORY", 1, "traj.txt")
    # Byte-exact for the same reason as the Mesh Operations chapter
    # above: two substrings out of twelve commands checked two lines and
    # left ten asserted only for "does not raise".
    golden = (GOLDENS / "motion_6dof_family_26.120.txt").read_text(encoding="utf-8")
    assert script.render() == golden


def test_the_spring_force_carries_all_eleven_arguments():
    """Its heading wraps with SPRING_RATE alone on the second line.

    The third of the five wrapped signatures in the scripting reference
    and the largest shortfall of them after the rectangle volume
    section. A ten-argument entry would load and the emitter would
    accept a ten-token call.
    """
    entry = CommandRegistry.load().commands["CREATE_NEW_6DOF_SPRING_FORCE"]
    assert len(entry.args) == 11, [arg.name for arg in entry.args]
    rate = entry.args[-1]
    assert rate.name == "spring_rate" and rate.unit == "N/m"


def test_the_custom_table_takes_its_type_before_the_motion_id():
    """The only command in the chapter that does not open with MOTION_ID.

    Every sibling opens with the motion index, so writing it first here
    is the natural mistake. It is refused rather than misread, because
    an integer is not one of the two type tokens, and this pins that the
    order is the manual's and not a transcription slip.
    """
    entry = CommandRegistry.load().commands["SET_MOTION_CUSTOM_TABLE"]
    assert [arg.name for arg in entry.args][:2] == ["type", "motion_id"]
    script = Script(version="26.120")
    script.declare_existing(motions=1)
    with pytest.raises(CommandArgumentError, match="expects one of"):
        script.emit("SET_MOTION_CUSTOM_TABLE", 1, "VELOCITY-TIME", "motion.txt")


def test_the_three_motion_frames_are_each_recorded_where_they_apply():
    """Gravity is in the reference frame, the 6DOF state in the body frame.

    Three coordinate systems appear in this chapter and no argument name
    distinguishes them, so the notes are the only carrier. A script that
    sets gravity and an initial velocity writes two vectors into two
    different systems.
    """
    entries = CommandRegistry.load().commands
    assert "REFERENCE" in entries["SET_MOTION_GRAVITY"].notes.upper()
    for name in (
        "SET_MOTION_6DOF_INITIAL_VELOCITY",
        "SET_MOTION_6DOF_INITIAL_ANGULAR_VELOCITY",
        "CREATE_NEW_6DOF_EXTERNAL_FORCE",
    ):
        assert "BODY" in entries[name].notes.upper(), name
    assert "MOTION DEFINITION" in entries["SET_MOTION_VELOCITY"].notes.upper()


def test_the_pre_may_kinematic_family_stops_at_the_february_build():
    """Five commands with no successor, because the capability changed.

    The EUCLIDEAN motion of every edition up to February is set by
    velocity and acceleration directly; May's ROTARY motion is set by
    axis and RPM. So these are not renamed, they are gone, and the two
    rotor commands that replace the capability exist in no earlier
    edition.

    The name of this test said "that build alone" and meant it about
    26.100, which was the oldest registered build when it was written.
    Registering the 25 series and 26.000 showed the family reaching back
    through all of them, so the fact was never about February: it is
    about where the capability STOPS, which is unchanged.
    """
    registry = CommandRegistry.load()
    pre_may = (
        "SET_MOTION_VELOCITY",
        "SET_MOTION_ACCELERATION",
        "SET_MOTION_ANGULAR_VELOCITY",
        "SET_MOTION_ANGULAR_ACCELERATION",
        "SET_MOTION_IS_ROTOR",
    )
    for name in pre_may:
        assert sorted(registry.commands[name].versions) == [
            "25.000",
            "25.100",
            "26.000",
            "26.100",
        ], name
        # The command IS written on its last build: the four of the family on 26.100, and
        # the rotor flag on 26.000 (26.100 removed it, measured 2026-09-15).
        from pyflightstream.commands import ArgType

        last_build = "26.000" if name == "SET_MOTION_IS_ROTOR" else "26.100"
        values = [
            1 if spec.type is ArgType.INT else 1.0 if spec.type is ArgType.FLOAT else spec.values[0]
            for spec in registry.commands[name].args
        ]
        script = Script(version=last_build)
        script.declare_existing(motions=1)
        script.emit(name, *values)
        assert script.render().split()[0] == name, (name, last_build)
        with pytest.raises(CommandNotInVersionError):
            Script(version="26.120").emit(name, 1)
    for name in ("SET_MOTION_ROTOR_AXIS", "SET_MOTION_ROTOR_RPM"):
        assert "26.100" not in registry.commands[name].versions, name


def test_the_slipstream_stabilization_takes_two_arguments_in_february():
    """NUM_BLADES arrives with the rotary motion in the May edition.

    The entry carried the three-argument form and a 26.120 row alone, so
    the February grammar was neither recorded nor reachable. Emitting
    the blade count onto a February script passes an argument that build
    does not read.
    """
    february = Script(version="26.100")
    february.declare_existing(motions=1)
    february.emit("SET_MOTION_SLIPSTREAM_WAKE_STABILIZATION", 1, "ENABLE")
    assert february.render().strip() == "SET_MOTION_SLIPSTREAM_WAKE_STABILIZATION 1 ENABLE"
    with pytest.raises(CommandArgumentError, match="at most 2"):
        second = Script(version="26.100")
        second.declare_existing(motions=1)
        second.emit("SET_MOTION_SLIPSTREAM_WAKE_STABILIZATION", 1, "ENABLE", 4)

    current = Script(version="26.120")
    current.declare_existing(motions=1)
    current.emit("SET_MOTION_SLIPSTREAM_WAKE_STABILIZATION", 1, "ENABLE", 4)
    assert current.render().strip().endswith("ENABLE 4")


def test_the_count_spelling_rule_catches_a_real_unspelled_count():
    """The fixture the live walk cannot supply.

    Every count in the database is correctly spelled, so the walk's
    `unspelled` branch has no positive case and blinding it left the
    whole suite green. These two grammars are the two sides of the rule.
    """
    from pyflightstream.commands import ArgSpec

    unspelled, _, lists = classify_count_spellings(
        "X_CMD",
        [
            ArgSpec(name="how_many", type="int"),
            ArgSpec(name="values", type="int_list"),
        ],
    )
    assert lists == 1
    assert unspelled == ["X_CMD: 'how_many' introduces 'values'"], (
        "an int with an unrecognised name introducing a list is the defect this "
        "rule exists for, and it must be reported"
    )


def test_an_entity_id_before_a_list_is_not_an_unspelled_count():
    """The control, and the reason the rule was widened on 2026-08-07.

    SET_MOTION_6DOF_ACTIVE_VARIABLES puts a motion id before six
    preformatted toggle lines that nothing counts. Naming motion_id in
    _COUNT_ARG_NAMES to quiet the guard would have made the emitter
    compare a motion index against the payload length.

    The exemption is earned by the DECLARATION, not by the name: the
    same argument without ``cites`` is reported, which is the assertion
    below it.
    """
    from pyflightstream.commands import ArgSpec

    unspelled, interleaved, _ = classify_count_spellings(
        "X_CMD",
        [
            ArgSpec(name="motion_id", type="int", cites="motions"),
            ArgSpec(name="variables", type="str_list", separator="newline"),
        ],
    )
    assert unspelled == [] and interleaved == []


def test_an_undeclared_int_before_a_list_is_reported_whatever_it_is_called():
    """The hole the 2026-08-07 QA pass proved, now closed.

    The exemption used to test the argument's NAME against
    _SCALAR_REFERENCE_ARGS, so renaming a genuine count to a spelling
    that cites an entity somewhere else in the database silenced the
    guard while the emitter stopped comparing the count to its list. The
    mutation left the whole suite green.

    Both spellings below are entity-reference names. Neither declares
    ``cites``, so neither is exempt.
    """
    from pyflightstream.commands import ArgSpec

    for spelling in ("surface", "motion_id"):
        unspelled, _, _ = classify_count_spellings(
            "X_CMD",
            [
                ArgSpec(name=spelling, type="int"),
                ArgSpec(name="boundary_indices", type="int_list"),
            ],
        )
        assert unspelled, (
            f"an int named {spelling!r} introducing a list is exempt only when the "
            "argument declares the entity it cites; a name is a guess"
        )


def test_a_recognised_count_still_governs_its_list():
    """The other control: a correct grammar must report nothing.

    Without this the two tests above pass under a rule that reported
    every list, or none.
    """
    from pyflightstream.commands import ArgSpec

    unspelled, interleaved, _ = classify_count_spellings(
        "X_CMD",
        [
            ArgSpec(name="num_boundaries", type="int"),
            ArgSpec(name="boundary_indices", type="int_list"),
        ],
    )
    assert unspelled == [] and interleaved == []


# --- Solver Settings: the last three ----------------------------------------


@pytest.mark.parametrize("version", ["26.101", "26.120", "26.121"])
def test_the_thin_boundary_commands_emit_both_documented_forms(version):
    """The counted list and the -1 form, which takes no index line."""
    script = Script(version=version)
    script.declare_existing(boundaries=6)
    script.emit("SET_THIN_BOUNDARIES", 3, [1, 2, 4])
    script.emit("SET_THIN_BOUNDARIES", -1)
    script.emit("DELETE_THIN_BOUNDARIES")
    text = script.render()
    assert "SET_THIN_BOUNDARIES 3\n1,2,4\n" in text
    assert "SET_THIN_BOUNDARIES -1\n\n" in text


def test_thin_boundaries_are_absent_from_the_february_build():
    """They arrive with the May separation redesign, like the rest of it."""
    registry = CommandRegistry.load()
    for name in ("SET_THIN_BOUNDARIES", "DELETE_THIN_BOUNDARIES"):
        assert "26.100" not in registry.commands[name].versions, name
        with pytest.raises(CommandNotInVersionError):
            Script(version="26.100").emit(name)


def test_the_surface_roughness_height_is_recorded_in_nanometres():
    """Every other length in this database is metres or a frame's own unit.

    The manual states nanometres and the sample passes 23.5. Read as
    millimetres that is a roughness forty million times too large, and
    nothing downstream would object, so the unit is the fact worth
    pinning rather than the range.
    """
    entry = CommandRegistry.load().commands["SET_SURFACE_ROUGHNESS"]
    assert entry.args[0].unit == "nm"
    script = Script(version="26.120")
    script.emit("SET_SURFACE_ROUGHNESS", 23.5)
    assert script.render().strip() == "SET_SURFACE_ROUGHNESS 23.5"


def test_the_index_misspelling_is_not_mistaken_for_a_missing_command():
    """The Script Index spells the Stratford separation STARTFORD.

    A coverage sweep driven from the index reports that name as absent
    in every edition. The command is present under the spelling its
    chapter body and its sample use, which RPT-015 measured the solver
    accepting, so the gap is the index's and entering the misspelling
    would put a command that does not exist into the public surface.
    """
    registry = CommandRegistry.load()
    assert "CREATE_STRATFORD_BULK_SEPARATION" in registry.commands
    assert "CREATE_STARTFORD_BULK_SEPARATION" not in registry.commands


def test_the_entity_kinds_the_database_declares_are_the_ones_the_tracker_tracks():
    """Two enumerations of one set, across a layer boundary that cannot import.

    ``ArgSpec.cites`` names an entity kind, and the emitter looks that
    name up in the tracker. The dependency runs script -> commands and
    never the other way (CONTRIBUTING.md layout rule), so ``EntityKind``
    restates the tracker's own tuple rather than importing it, and two
    restatements of one set drift.

    This is the assertion ``EntityKind``'s docstring promises. It did
    not exist when that docstring was written, which is the defect
    class this repository keeps finding and is why it is written down
    here rather than trusted: a kind added to the tracker and not to the
    enum is unusable from the database, and a kind added to the enum and
    not to the tracker is a validated ``cites`` that raises
    ScriptReferenceError at emission time instead of at load time.
    """
    from pyflightstream.commands import EntityKind
    from pyflightstream.script.entities import ENTITY_KINDS

    assert {kind.value for kind in EntityKind} == set(ENTITY_KINDS), (
        "commands.EntityKind and script.entities.ENTITY_KINDS name different sets; "
        "they are one set written twice because the layering forbids the import, "
        "so a kind added to either must be added to both in the same change"
    )


def test_every_declared_citation_reaches_a_kind_the_tracker_accepts():
    """The database half of the same agreement, on live entries.

    The test above compares two literals. This one walks what the
    database actually declares, so a `cites` value that validates
    against the enum and still fails at emission is caught at rest.
    """
    from pyflightstream.script.entities import EntityRegistry

    tracker = EntityRegistry()
    for entry in CommandRegistry.load().commands.values():
        grammars = [entry.args]
        grammars += [record.args for record in entry.versions.values() if record.args]
        for args in grammars:
            for spec in args:
                if spec.cites is None:
                    continue
                # Raises ScriptReferenceError for an unknown kind, which
                # is the failure this asserts cannot happen at emission.
                tracker.count(str(spec.cites))


# --- what the 2026-08-07 QA pass proved untested -----------------------------


def test_a_declared_citation_resolves_labels_and_checks_ranges():
    """The four `cites` declarations, asserted as behaviour.

    Deleting all four from the yaml left the whole suite green when the
    QA pass measured it, which is the commit's own headline defect
    reinstated silently: SURFACE_INVERT refusing a declared label while
    SURFACE_DELETE accepted one, and SURFACE_COMBINE's index list range
    checked against nothing.

    Both halves are asserted per command, because a declaration that
    resolves labels but skips the range check, or the reverse, is half a
    fix.
    """
    labelled = {"wing": 1, "tail": 2, "fin": 3}

    # Scalar surface citations under three different spellings.
    for name, args, expected in (
        ("SURFACE_INVERT", ("tail",), "SURFACE_INVERT 2"),
        ("SURFACE_RENAME", ("tail", "Fuselage"), "SURFACE_RENAME 2 Fuselage"),
        ("SURFACE_AUTO_HOLE_FILL", ("fin",), "SURFACE_AUTO_HOLE_FILL 3"),
    ):
        script = Script(version="26.120")
        script.declare_existing(boundaries=labelled)
        script.emit(name, *args)
        assert expected in script.render(), f"{name} must resolve a declared label"

        script = Script(version="26.120")
        script.declare_existing(boundaries=labelled)
        with pytest.raises(ScriptReferenceError, match="mesh boundary"):
            script.emit(name, *(99, *args[1:]))

    # The list spelling, which reached neither map before.
    script = Script(version="26.120")
    script.declare_existing(boundaries=labelled)
    script.emit("SURFACE_COMBINE", 2, ["wing", "fin"])
    assert "SURFACE_COMBINE 2\n1,3\n" in script.render()

    script = Script(version="26.120")
    script.declare_existing(boundaries=labelled)
    with pytest.raises(ScriptReferenceError, match="mesh boundary"):
        script.emit("SURFACE_COMBINE", 2, [1, 99])

    # And a frame citation, so the fix is not surface-only.
    script = Script(version="26.120")
    script.declare_existing(boundaries=labelled, frames=2)
    with pytest.raises(ScriptReferenceError, match="local coordinate system"):
        script.emit("TRANSLATE_SURFACE_BY_FRAME", 1, 99, 1)


def test_a_payload_of_the_wrong_length_is_refused_naming_the_corruption():
    """The six toggle lines, asserted as behaviour.

    Deleting the whole `fixed_length` branch left the suite green when
    the QA pass measured it. The defect it lets through is not an arity
    complaint: nothing counts these lines, so a short payload makes the
    solver read the NEXT COMMAND as data, and the message has to say so
    rather than report a number.
    """
    six = ["U DISABLE", "V DISABLE", "W DISABLE", "P DISABLE", "Q ENABLE", "R ENABLE"]

    for payload in (six[:5], [*six, "S ENABLE"]):
        script = Script(version="26.120")
        script.declare_existing(motions=1)
        with pytest.raises(CommandArgumentError, match="read the NEXT COMMAND as data"):
            script.emit("SET_MOTION_6DOF_ACTIVE_VARIABLES", 1, payload)

    control = Script(version="26.120")
    control.declare_existing(motions=1)
    control.emit("SET_MOTION_6DOF_ACTIVE_VARIABLES", 1, six)
    assert "U DISABLE\nV DISABLE\nW DISABLE\nP DISABLE\nQ ENABLE\nR ENABLE\n" in control.render()

    # The residue, asserted as residue rather than left to be assumed:
    # str_list validates the SHAPE and not the content, so six lines
    # naming the wrong variables still emit. The entry notes say so and
    # this pins which half of that sentence is true.
    loose = Script(version="26.120")
    loose.declare_existing(motions=1)
    loose.emit("SET_MOTION_6DOF_ACTIVE_VARIABLES", 1, ["U ENABLE"] * 6)
    assert "U ENABLE\nU ENABLE\n" in loose.render()


@pytest.mark.parametrize(
    ("command", "version", "args"),
    [
        ("SET_MOTION_BOUNDARIES", "26.100", (1, 4, [1, 2, 3, 5])),
        ("SET_MOTION_MOVING_FRAMES", "26.100", (1, -1)),
        ("SET_MOTION_COORDINATE_SYSTEM", "26.100", (1, 1)),
        ("SET_MOTION_START_TIME", "26.100", (1, 0.5)),
        # SET_MOTION_FSI_EXECUTABLE and SET_MOTION_FSI_STRUCTURAL_NODES left
        # this list on 2026-10-12: the 26.100 solver refuses both names as
        # unrecognised (RPT-166), so their rows are removed and the emitter
        # refuses them, which test_p0400_probes_database.py pins.
        ("DELETE_MOTION", "26.100", (1,)),
        ("SET_MOTION_ROTOR_AXIS", "26.101", (1, "X")),
        ("SET_MOTION_ROTOR_RPM", "26.101", (1, -1000.0)),
        ("SET_SOLVER_STEADY", "26.100", ()),
        ("SET_SOLVER_UNSTEADY", "26.100", (200, 0.001)),
        ("SET_BOUNDARY_LAYER_TYPE", "26.100", ("TRANSITIONAL",)),
        ("SET_SOLVER_VISCOUS_COUPLING", "26.100", ("ENABLE",)),
    ],
)
def test_the_backfilled_early_build_rows_are_emittable(command, version, args):
    """Thirteen rows added on 2026-08-07, eleven still emittable, asserted one by one.

    Each is a command the February or May 2026 manual documents whose
    entry carried no row for that build, so the emitter refused it
    there. Deleting the rows again left the suite green when the QA pass
    measured it, which made the repair as invisible as the defect had
    been.

    The version named is the EARLIEST the command is documented in, so
    the assertion is that the earliest documented build emits, not
    merely that some build does.
    """
    script = Script(version=version)
    script.declare_existing(boundaries=6, frames=3, motions=1)
    script.emit(command, *args)
    assert command in script.render()


def test_the_sentinel_holds_before_any_inventory_is_declared():
    """An inventory bounds an index from above, 1-based bounds it below.

    `check_index` used to return the moment the boundary inventory was
    unknown, which is right for the upper bound and threw away the lower
    one with it. So -1 on a zero-sentinel command emitted silently on any
    script that had not called declare_existing, which is most scripts
    at the point these geometry commands run (2026-08-07 API pass).

    Both directions, because a check that refuses everything below 1
    would pass the first half of this and break every documented
    all-form.
    """
    for name, args, tail in (
        ("TRANSLATE_SURFACE_IN_FRAME", (1, 0.0, 1.0, 1.4, "INCH"), ("ENABLE",)),
        ("TRANSLATE_SURFACE_BY_FRAME", (1, 2), ()),
    ):
        accepted = Script(version="26.120")
        accepted.declare_existing(frames=2)
        accepted.emit(name, *args, 0, *tail)
        assert name in accepted.render(), "the documented 0 must still emit"
        refused = Script(version="26.120")
        refused.declare_existing(frames=2)
        with pytest.raises(ScriptReferenceError, match="1-based"):
            refused.emit(name, *args, -1, *tail)

    accepted = Script(version="26.120")
    accepted.emit("SURFACE_SCALE", 1, 2.0, 2.0, 2.0, -1)
    assert "SURFACE_SCALE" in accepted.render(), "the documented -1 must still emit"
    with pytest.raises(ScriptReferenceError, match="1-based"):
        Script(version="26.120").emit("SURFACE_SCALE", 1, 2.0, 2.0, 2.0, 0)


def test_only_the_boundary_inventory_can_be_unknown():
    """What lets the undeclared-inventory refusal name its sentinel.

    That message interpolates the sentinel, which is None for a kind
    with no documented all-form. It is unreachable for those kinds
    because their limit is an int from the start, and this pins the
    reason rather than leaving the message one entity kind away from
    printing the word None at a user.
    """
    from pyflightstream.script.entities import ENTITY_KINDS, EntityRegistry

    registry = EntityRegistry()
    unknown = [kind for kind in ENTITY_KINDS if registry.limit(kind) is None]
    assert unknown == ["boundaries"], (
        "a second entity kind can now have an unknown limit; the undeclared-inventory "
        "refusal in _reject_index names a sentinel that is None for any kind without a "
        "documented all-form, so give that kind one or branch the message"
    )


def test_a_command_with_no_documented_all_form_refuses_minus_one():
    """Absent means the page states no all-form, not "the default".

    The emitter treated -1 as the all-surfaces value for every boundary
    index, so SURFACE_RENAME renamed "all surfaces" to one name,
    SURFACE_MIRROR mirrored them, and the refusal text OFFERED -1 on
    pages that never mention it. That is the same inversion the sentinel
    was introduced to fix, and the 2026-08-07 API pass found it a third
    time, in the commit whose changelog entry claimed it closed.

    FSM-26.120 pp.309-313 were read command by command. Six boundary
    indices in this chapter state no all-form and each is asserted here;
    the ones that do state one are asserted in the sentinel test above,
    so neither half can be satisfied by a rule that simply says yes or
    simply says no.
    """
    for name, args in (
        ("SURFACE_RENAME", (-1, "Wing")),
        ("SURFACE_MIRROR", (-1, 2, 2, "TRUE", "FALSE")),
        ("SURFACE_AUTO_HOLE_FILL", (-1,)),
        ("SURFACE_LINEAR_COPY_PASTE", (-1, 4, 2, "METER", 0.5, -2.0, 0.0)),
        ("SURFACE_CIRCULAR_COPY_PASTE", (-1, 2, "1", 10, 90.0)),
        ("SURFACE_DELETE", (-1,)),
    ):
        script = Script(version="26.120")
        script.declare_existing(boundaries=6, frames=3)
        with pytest.raises(ScriptReferenceError, match="mesh boundary -1"):
            script.emit(name, *args)

        # And with NO inventory declared, which is the state most
        # scripts are in when these geometry commands run. The 2026-08-07
        # QA pass proved this branch untested: every case above declared
        # an inventory first, so restoring the early return left the
        # whole suite green while -1 emitted silently again.
        undeclared = Script(version="26.120")
        undeclared.declare_existing(frames=3)
        with pytest.raises(ScriptReferenceError) as caught:
            undeclared.emit(name, *args)
        message = str(caught.value)
        assert "None" not in message, f"{name}: the refusal must not print None"
        assert "-1 selecting" not in message and "0 selecting" not in message, (
            f"{name}: the refusal must not offer an all-form this page does not state"
        )

        # The control, so this is not passing because the command is
        # broken in some unrelated way: a real index emits.
        working = Script(version="26.120")
        working.declare_existing(boundaries=6, frames=3)
        working.emit(name, *(2, *args[1:]))
        assert name in working.render()


def test_the_refusal_never_offers_an_all_form_the_page_does_not_state():
    """The message is where the previous inversion did its damage.

    A caller who passes 0 to SURFACE_RENAME was told to try -1, which
    the emitter then accepted. So the wording is asserted, not only the
    accept-or-refuse decision.
    """
    quiet = Script(version="26.120")
    quiet.declare_existing(boundaries=6)
    with pytest.raises(ScriptReferenceError) as caught:
        quiet.emit("SURFACE_RENAME", 0, "Wing")
    message = str(caught.value)
    assert "-1 selecting" not in message and "0 selecting" not in message, (
        "SURFACE_RENAME states no all-form, so its refusal must not offer a VALUE for "
        f"one; the caller would pass it and the emitter would accept it. Got: {message}"
    )
    assert "no value selecting all of them" in message, (
        "and it must say so positively, rather than leaving the caller to infer it"
    )

    loud = Script(version="26.120")
    loud.declare_existing(boundaries=6)
    with pytest.raises(ScriptReferenceError) as caught:
        loud.emit("SURFACE_INVERT", 0)
    assert "-1 selecting all boundaries" in str(caught.value), (
        "SURFACE_INVERT does state one (FSM-26.120 p.310), so its refusal must name it"
    )


def test_no_golden_carries_a_carriage_return():
    """ "Byte-exact" is a claim, and read_text was quietly not honouring it.

    Every golden comparison in this suite reads with read_text, whose
    universal-newline translation turns CRLF into LF before the string
    is compared. So a checkout that rewrote the line endings passed for
    a reason unrelated to the emitter being right, and the phrase
    byte-exact was not true of any of them. `.gitattributes` pins the
    directory to LF, but a git setting is a checkout property rather
    than a guard, and the 2026-08-07 QA pass found three goldens sitting
    CRLF on disk in a worktree checked out before the pin.

    This asserts the property directly, so the pin is checked rather
    than trusted.
    """
    # RECURSIVE since 0.8.1, when tests/tier1_offline/goldens/workflows/ arrived. The
    # flat `iterdir()` would have raised on the new subdirectory rather
    # than skipping it, so this had to move either way; walking is the
    # version that also keeps covering whatever lands there next.
    offenders = [
        str(path.relative_to(GOLDENS).as_posix())
        for path in sorted(GOLDENS.rglob("*"))
        if path.is_file() and b"\r" in path.read_bytes()
    ]
    assert not offenders, (
        f"these goldens carry a carriage return: {offenders}. Their bytes are the "
        "assertion, and read_text hides the difference, so a line-ending rewrite would "
        "pass while changing the file. Re-save as LF; .gitattributes pins the directory"
    )


def test_the_rotate_all_form_takes_no_index_line():
    """The one all-form in the chapter carried on a COUNT, not an index.

    FSM-26.120 p.309 states -1 in SURFACE_ROTATE's count row selects every
    surface for rotation, and the index line then has nothing to list.
    The list argument was required, so the documented call was refused
    outright; supplying an empty list instead emitted a stray blank line
    into the middle of the keyword block, which is a malformed script
    rather than a refusal (2026-08-07 V&V pass).
    """
    script = Script(version="26.120")
    script.declare_existing(frames=3)
    script.emit(
        "SURFACE_ROTATE",
        frame=3,
        axis="X",
        angle=-20.0,
        surfaces=-1,
        split_vertices="DISABLE",
        adaptive_mesh="DISABLE",
        detach_normal_to_axis="ENABLE",
    )
    assert "SURFACES -1\nSPLIT_VERTICES DISABLE" in script.render(), (
        "the all-form must be followed by the next keyword, with no index line "
        "and no blank line between them"
    )

    # The counted form still carries its list, so making the argument
    # optional did not make the count meaningless.
    counted = Script(version="26.120")
    counted.declare_existing(frames=3)
    counted.emit(
        "SURFACE_ROTATE",
        frame=3,
        axis="X",
        angle=-20.0,
        surfaces=2,
        surface_indices=[1, 3],
        split_vertices="DISABLE",
        adaptive_mesh="DISABLE",
        detach_normal_to_axis="ENABLE",
    )
    assert "SURFACES 2\n1,3\n" in counted.render()

    # And a count that disagrees with its list is still refused, which
    # the same pass found `>= 0` had disabled for every negative.
    with pytest.raises(CommandArgumentError, match="declared count"):
        wrong = Script(version="26.120")
        wrong.declare_existing(frames=3)
        wrong.emit(
            "SURFACE_ROTATE",
            frame=3,
            axis="X",
            angle=-20.0,
            surfaces=-2,
            surface_indices=[1, 3],
            split_vertices="DISABLE",
            adaptive_mesh="DISABLE",
            detach_normal_to_axis="ENABLE",
        )


# --- CCS Wing Mesh ------------------------------------------------------------


@pytest.mark.parametrize("version", ["26.100", "26.101", "26.120", "26.121"])
def test_the_ccs_wing_chapter_emits_on_every_registered_build(version):
    """Each line is the manual's own printed sample.

    The gapped control surface is left out of this walk because its
    grammar differs by build (eight arguments before 26.120, ten from
    it), and it has its own test below.
    """
    script = Script(version=version)
    script.emit("DEFAULT_CCS_WING_MESH_SETTINGS", "SPAN")
    script.emit("CCS_WING_MESH_SUBDIVISIONS", "CHORD", 120)
    script.emit("CCS_WING_MESH_GROWTH_SCHEME", "CHORD", "DUAL-SIDED")
    script.emit("CCS_WING_MESH_GROWTH_RATE", "CHORD", 1.2)
    script.emit("CCS_WING_MESH_PERIODICITY", "SPAN", 2)
    script.emit("NEW_CCS_WING_REFINEMENT_ZONE", 0.2, 0.4, 20)
    script.emit("DELETE_CCS_WING_REFINEMENT_ZONES", -1)
    script.emit("NEW_CCS_WING_MORPHING_SURFACE", "Aileron", 0.5, 0.7, 0.15, 0.15, 0.5, 20.0)
    script.emit("NEW_CCS_WING_FLAP_COVE", "Cove", 0.1, 0.3, 0.15, 0.15, "1")
    script.emit("DELETE_CCS_WING_CONTROL_SURFACE", -1)
    script.emit("EXPORT_WING_CCS_FILE", "Wing", "TRUE", "BLUNT", "TRUE", "C2", "C0", "wing_ccs.csv")
    golden = (GOLDENS / "ccs_wing_chapter.txt").read_text(encoding="utf-8")
    assert script.render() == golden


def test_the_gapped_control_surface_has_two_arities_and_the_earlier_one_refuses_the_axis():
    """SPACE and AXIS arrive at 26.120 (FSM-26.120 p.299).

    Before that the spanwise limits are parametric only, so the two
    trailing arguments name a capability the older builds do not have,
    and passing them would send tokens the solver never reads.
    """
    for early in ("26.100", "26.101"):
        script = Script(version=early)
        script.emit(
            "NEW_CCS_WING_CONTROL_SURFACE", "Aileron", 0.5, 0.7, 0.15, 0.15, 0.5, 20.0, 0.001
        )
        assert "NEW_CCS_WING_CONTROL_SURFACE Aileron 0.5 0.7 0.15 0.15 0.5 20.0 0.001" in (
            script.render()
        )
        with pytest.raises(CommandArgumentError):
            Script(version=early).emit(
                "NEW_CCS_WING_CONTROL_SURFACE",
                "Aileron",
                0.5,
                0.7,
                0.15,
                0.15,
                0.5,
                20.0,
                0.001,
                "REAL",
                "Y",
            )

    late = Script(version="26.120")
    late.emit(
        "NEW_CCS_WING_CONTROL_SURFACE",
        "Aileron",
        0.5,
        0.7,
        0.15,
        0.15,
        0.5,
        20.0,
        0.001,
        "REAL",
        "Y",
    )
    assert "0.001 REAL Y" in late.render()

    # The two are optional even where they exist, which the manual's own
    # sample relies on: it prints eight arguments on the ten-argument
    # page. That is the sample-versus-heading class, and here the table
    # settles it by making both conditional on SPACE being REAL.
    parametric = Script(version="26.120")
    parametric.emit(
        "NEW_CCS_WING_CONTROL_SURFACE", "Aileron", 0.5, 0.7, 0.15, 0.15, 0.5, 20.0, 0.001
    )
    assert parametric.render().rstrip().endswith("0.001")


def test_the_flap_cove_type_is_an_index_and_refuses_a_word():
    """One numbered shape argument among a family of tokens.

    FSM-26.120 p.300 gives 1 for a blended Bezier cove and 2 for a
    rectangular one, while every neighbouring shape argument in the
    family is spelled as a word, so BEZIER is the natural mistake.
    """
    script = Script(version="26.120")
    with pytest.raises(CommandArgumentError, match="expects one of"):
        script.emit("NEW_CCS_WING_FLAP_COVE", "Cove", 0.1, 0.3, 0.15, 0.15, "BEZIER")


def test_the_ccs_wing_delete_commands_take_their_documented_minus_one():
    """The -1 is in the notes rather than declared, so this pins it.

    A refinement zone and a control surface belong to the parametric
    definition and not to the loaded geometry, so the builder tracks
    neither and nothing range checks these indices. That makes the
    manual's own all-form untested unless a test says so.
    """
    registry = CommandRegistry.load()
    for name, argument in (
        ("DELETE_CCS_WING_REFINEMENT_ZONES", "zone_index"),
        ("DELETE_CCS_WING_CONTROL_SURFACE", "control_index"),
    ):
        entry = registry.commands[name]
        assert [spec.name for spec in entry.args] == [argument]
        assert entry.args[0].all_sentinel is None, (
            f"{name} cites no tracked entity, so a declared sentinel would be inert; "
            "the -1 belongs in the notes until the object becomes tracked"
        )
        assert "-1" in entry.notes
        script = Script(version="26.120")
        script.emit(name, -1)
        assert f"{name} -1" in script.render()


# --- CCS Fuselage Mesh and CCS Body of Revolution Mesh ------------------------


@pytest.mark.parametrize("version", ["26.100", "26.101", "26.120", "26.121"])
def test_the_ccs_fuselage_chapter_emits_on_every_registered_build(version):
    """Each line is the manual's own printed sample, where it prints one.

    The two exports are not here: their samples are the neighbouring
    create command's, which is the finding the chapter records, so they
    have their own test below.
    """
    script = Script(version=version)
    script.emit("DEFAULT_CCS_FUSELAGE_MESH_SETTINGS", "AXIAL")
    script.emit("CCS_FUSELAGE_MESH_SUBDIVISIONS", "RADIAL", 80)
    script.emit("CCS_FUSELAGE_MESH_GROWTH_SCHEME", "AXIAL", "DUAL-SIDED")
    script.emit("CCS_FUSELAGE_MESH_GROWTH_RATE", "AXIAL", 1.2)
    script.emit("CCS_FUSELAGE_MESH_PERIODICITY", "RADIAL", 2)
    script.emit("NEW_CCS_FUSELAGE_REFINEMENT_ZONE", 0.2, 0.4, 20)
    script.emit("DELETE_CCS_FUSELAGE_REFINEMENT_ZONES", -1)
    script.emit("NEW_CCS_FUSELAGE_RELAXED_TE", 0.2, 0.4, 0.5)
    script.emit("DELETE_CCS_FUSELAGE_RELAXED_TE", -1)
    golden = (GOLDENS / "ccs_fuselage_chapter.txt").read_text(encoding="utf-8")
    assert script.render() == golden


@pytest.mark.parametrize("version", ["26.100", "26.101", "26.120", "26.121"])
def test_the_ccs_revolve_chapter_emits_on_every_registered_build(version):
    """The parallel walk, and the parallel is the point.

    The two chapters are line for line the same commands over a
    different second direction, so the same walk with AZIMUTH for
    RADIAL is what proves the enums were not shared by accident.
    """
    script = Script(version=version)
    script.emit("DEFAULT_CCS_REVOLVE_MESH_SETTINGS", "AXIAL")
    script.emit("CCS_REVOLVE_MESH_SUBDIVISIONS", "AZIMUTH", 80)
    script.emit("CCS_REVOLVE_MESH_GROWTH_SCHEME", "AXIAL", "DUAL-SIDED")
    script.emit("CCS_REVOLVE_MESH_GROWTH_RATE", "AXIAL", 1.2)
    script.emit("CCS_REVOLVE_MESH_PERIODICITY", "AZIMUTH", 2)
    script.emit("NEW_CCS_REVOLVE_REFINEMENT_ZONE", 0.2, 0.4, 20)
    script.emit("DELETE_CCS_REVOLVE_REFINEMENT_ZONES", -1)
    script.emit("NEW_CCS_REVOLVE_RELAXED_TE", 0.2, 0.4, 0.5)
    script.emit("DELETE_CCS_REVOLVE_RELAXED_TE", -1)
    golden = (GOLDENS / "ccs_revolve_chapter.txt").read_text(encoding="utf-8")
    assert script.render() == golden


@pytest.mark.parametrize(
    ("command", "wrong", "right"),
    [
        ("CCS_FUSELAGE_MESH_SUBDIVISIONS", "AZIMUTH", "RADIAL"),
        ("CCS_REVOLVE_MESH_SUBDIVISIONS", "RADIAL", "AZIMUTH"),
    ],
)
def test_the_two_ccs_components_do_not_share_a_second_direction(command, wrong, right):
    """AXIAL is common to both; the other direction is not.

    The two chapters are otherwise identical, which makes a value
    carried across from one to the other the easy mistake and an
    invisible one: RADIAL and AZIMUTH are both plausible words for a
    body of revolution, and only one is accepted.
    """
    script = Script(version="26.120")
    with pytest.raises(CommandArgumentError, match="expects one of"):
        script.emit(command, wrong, 80)
    script.emit(command, right, 80)
    assert f"{command} {right} 80" in script.render()


def test_the_ccs_exports_take_the_six_of_their_heading_not_the_four_of_their_table():
    """The three-way disagreement, pinned so a later reader cannot undo it quietly.

    On both pages the signature heading prints six placeholders, the
    parameter table documents four, and the sample is the neighbouring
    create command's with the name swapped. The heading is recorded, so
    the six-argument call must build and the four-argument one must
    refuse; without this test the entry could be trimmed to the table
    and every test would still pass.
    """
    registry = CommandRegistry.load()
    for name in ("EXPORT_FUSELAGE_CCS_FILE", "EXPORT_REVOLVE_CCS_FILE"):
        entry = registry.commands[name]
        assert [spec.name for spec in entry.args] == [
            "name",
            "mark_trailing_edges",
            "te_geometry",
            "close_ends",
            "loft_type_u",
            "loft_type_v",
            "file",
        ]
        script = Script(version="26.120")
        script.emit(name, "Body", "TRUE", "BLUNT", "TRUE", "C2", "C0", "body_ccs.csv")
        # Line-exact, not a substring: both substrings hold with or
        # without `own_line`, so the weaker form passed on an entry that
        # wrote the destination onto the command line.
        assert script.render().splitlines()[:2] == [
            f"{name} Body TRUE BLUNT TRUE C2 C0",
            "body_ccs.csv",
        ]
        with pytest.raises(CommandArgumentError):
            Script(version="26.120").emit(name, "Body", "TRUE", "C2", "C0")


def test_the_ccs_export_close_ends_accepts_the_word_its_own_sample_passes():
    """TRUE as well as OPEN and CLOSED, the contradiction the family carries.

    The table states two words and every sample in the family passes a
    third. Both readings are recorded because refusing the sample's own
    value would refuse the only form the vendor has written as a
    runnable line.
    """
    for token in ("TRUE", "OPEN", "CLOSED"):
        script = Script(version="26.120")
        script.emit("EXPORT_FUSELAGE_CCS_FILE", "Body", "TRUE", "BLUNT", token, "C2", "C0", "b.csv")
        assert f"BLUNT {token} C2 C0" in script.render()


# --- Scenes and Scene Settings ------------------------------------------------


@pytest.mark.parametrize("version", ["26.100", "26.101", "26.120", "26.121"])
def test_the_scenes_chapter_emits_on_every_registered_build(version):
    """Twelve display actions, eleven of which take nothing at all."""
    script = Script(version=version)
    script.emit("VIEW_RESIZE")
    for scene in ("CAD", "GEOMETRY", "SOLVER", "PLOTS"):
        script.emit(f"CHANGE_SCENE_TO_{scene}")
    script.emit("SET_SCENE_DEFAULTVIEW")
    for plane in ("XY", "XZ", "YZ"):
        script.emit(f"SET_SCENE_{plane}_POSITIVE")
        script.emit(f"SET_SCENE_{plane}_NEGATIVE")
    script.emit("SAVE_SCENE_AS_IMAGE", "Test.bmp")
    golden = (GOLDENS / "scenes_chapter.txt").read_text(encoding="utf-8")
    assert script.render() == golden


@pytest.mark.parametrize("version", ["26.100", "26.101", "26.120", "26.121"])
def test_the_scene_settings_chapter_emits_on_every_registered_build(version):
    """Six keyword blocks, each selecting its scale with the same first keyword."""
    script = Script(version=version)
    script.emit("SET_SCENE_COLORMAP_TYPE", colormap="PRIMARY", type="BLACKBODY_STANDARD")
    script.emit("SET_SCENE_COLORMAP_SIZE", colormap="PRIMARY", thickness=300, height=15)
    script.emit("SET_SCENE_COLORMAP_POSITION", colormap="PRIMARY", x=450, y=75)
    script.emit(
        "SET_SCENE_COLORMAP_SHADING", colormap="PRIMARY", reverse="DISABLE", smooth="ENABLE"
    )
    script.emit("SET_SCENE_COLORMAP_CUSTOM_MODE", colormap="PRIMARY", custom_range="ENABLE")
    script.emit(
        "SET_SCENE_COLORMAP_CUSTOM_RANGE",
        colormap="PRIMARY",
        cut_off_mode="ABOVE_MAX",
        maximum=1.0,
        minimum=-1.5,
    )
    golden = (GOLDENS / "scene_settings_chapter.txt").read_text(encoding="utf-8")
    assert script.render() == golden


def test_the_colormap_cut_off_mode_keeps_its_off_as_a_word():
    """YAML 1.1 reads a bare OFF as the boolean false.

    The schema refuses a non-string enum value, so the mistake is loud
    rather than silent, but a later edit that unquotes it would take the
    token out of the closed set. This is what would catch that.
    """
    entry = CommandRegistry.load().commands["SET_SCENE_COLORMAP_CUSTOM_RANGE"]
    (mode,) = [spec for spec in entry.args if spec.name == "cut_off_mode"]
    assert "OFF" in mode.values
    script = Script(version="26.120")
    script.emit(
        "SET_SCENE_COLORMAP_CUSTOM_RANGE",
        colormap="PRIMARY",
        cut_off_mode="OFF",
        maximum=1.0,
        minimum=0.0,
    )
    assert "CUT_OFF_MODE OFF" in script.render()


def test_the_bare_scene_commands_refuse_an_argument():
    """The manual prints these as a heading and nothing else.

    A bare command that quietly accepted an argument would let a caller
    write a line the solver reads as something other than what they
    meant, and twelve of the chapter's thirteen commands share the
    shape, so one test covers the class rather than each member.
    """
    registry = CommandRegistry.load()
    bare = [
        name
        for name, entry in registry.commands.items()
        if entry.chapter == "scenes" and not entry.args
    ]
    assert len(bare) == 12, bare
    for name in bare:
        with pytest.raises(CommandArgumentError):
            Script(version="26.120").emit(name, "PRIMARY")


# --- Mesh Wrapper -------------------------------------------------------------


@pytest.mark.parametrize("version", ["26.100", "26.101", "26.120", "26.121"])
def test_the_mesh_wrapper_chapter_emits_on_every_registered_build(version):
    """The whole chapter, every line the manual's own printed sample."""
    script = Script(version=version)
    script.emit("WRAPPER_SET_INPUT", 5, [1, 2, 3, 5, 6])
    script.emit("WRAPPER_SET_GLOBAL_SIZE", 0.15)
    script.emit("WRAPPER_SET_VERTEX_PROJECTION", "ENABLE")
    script.emit("WRAPPER_SET_ANISOTROPY", 2.0, 1.0, 1.0)
    script.emit("WRAPPER_CREATE_LOCAL_CONTROL")
    script.emit(
        "WRAPPER_EDIT_LOCAL_CONTROL",
        control_id=2,
        surfaces=3,
        surface_indices=[1, 2, 6],
        target_size=0.25,
    )
    script.emit("WRAPPER_DELETE_ALL_LOCAL_CONTROLS")
    script.emit(
        "WRAPPER_NEW_VOLUME_CONTROL",
        frame=1,
        vertex_1=0.5,
        vertex_1_y=0.3,
        vertex_1_z=1.0,
        vertex_2=1.5,
        vertex_2_y=0.6,
        vertex_2_z=2.3,
        target_size=0.25,
        name="Airplane_nose",
    )
    script.emit("WRAPPER_DELETE_ALL_VOLUME_CONTROLS")
    script.emit("WRAPPER_EXECUTE")
    script.emit("WRAPPER_TRANSFER", "REPLACE")
    golden = (GOLDENS / "mesh_wrapper_chapter.txt").read_text(encoding="utf-8")
    assert script.render() == golden


def test_a_keyword_block_argument_can_sit_on_the_command_line():
    """`on_command_line` exists because one command needs it and nothing else could say it.

    WRAPPER_EDIT_LOCAL_CONTROL takes its control id on the command's own
    line and everything else as keyword lines. Spelling that with
    `joins_previous` is refused by the schema, correctly: in first
    position there is no preceding argument line to append to. The two
    flags name two different lines and only one of them is true here.
    """
    script = Script(version="26.120")
    script.emit(
        "WRAPPER_EDIT_LOCAL_CONTROL",
        control_id=2,
        surfaces=1,
        surface_indices=[4],
        target_size=0.25,
    )
    lines = script.render().splitlines()
    assert lines[0] == "WRAPPER_EDIT_LOCAL_CONTROL 2", (
        "the id belongs on the command line; a CONTROL_ID keyword line would be a "
        "line the solver never reads"
    )
    assert lines[1] == "SURFACES 1"


@pytest.mark.parametrize(
    ("spec", "message"),
    [
        ({"name": "a", "type": "int_list", "on_command_line": True}, "is a list"),
        (
            {"name": "a", "type": "int", "on_command_line": True, "joins_previous": True},
            "two different lines",
        ),
    ],
)
def test_on_command_line_refuses_the_shapes_it_cannot_render(spec, message):
    """The argument-level half of the rule."""
    with pytest.raises(ValidationError, match=message):
        ArgSpec(**spec)


def test_on_command_line_must_lead_and_needs_a_keyword_block():
    """The entry-level half: the command line is written first and once.

    An `on_command_line` argument after a keyword line would have to
    append to a line already emitted, so the schema holds them to the
    leading positions rather than letting the renderer produce a script
    whose arguments are in an order nobody wrote.
    """
    leading = {"name": "id", "type": "int", "on_command_line": True}
    keyword = {"name": "size", "type": "float"}
    with pytest.raises(ValidationError, match="a keyword line precedes it"):
        CommandEntry(
            name="X_CMD",
            chapter="test",
            layout="keyword_block",
            phase="geometry",
            args=[keyword, leading],
            manual_ref="FSM-26.120 p.1",
            versions={"26.120": {"status": "documented"}},
        )
    with pytest.raises(ValidationError, match="only a keyword_block needs"):
        CommandEntry(
            name="X_CMD",
            chapter="test",
            layout="inline",
            phase="geometry",
            args=[leading],
            manual_ref="FSM-26.120 p.1",
            versions={"26.120": {"status": "documented"}},
        )


# --- Acoustics Toolbox and Base Regions ---------------------------------------


@pytest.mark.parametrize("version", ["26.100", "26.101", "26.120", "26.121"])
def test_the_acoustics_chapter_emits_on_every_registered_build(version):
    """Each line the manual's own sample, in the phase order the emitter holds."""
    script = Script(version=version)
    script.emit("ACOUSTIC_SOURCES", "ENABLE")
    script.emit("CREATE_NEW_ACOUSTIC_OBSERVER", "Observer-1", 0.0, -0.5, 2.0)
    script.emit("ACOUSTIC_OBSERVERS_IMPORT", "Observers.txt")
    script.emit("DELETE_ACOUSTIC_OBSERVER", 2)
    script.emit("DELETE_ALL_ACOUSTIC_OBSERVERS")
    script.emit("SET_ACOUSTIC_OBSERVER_TIME", 0.0, 0.2, 300)
    script.emit("COMPUTE_ACOUSTIC_SIGNALS")
    script.emit("EXPORT_ACOUSTIC_SIGNALS", "Acoustic_signals.txt")
    script.emit(
        "CREATE_ACOUSTIC_SECTION",
        frame=1,
        plane="XZ",
        offset=-2.0,
        radial_observers=20,
        azimuth_observers=40,
        inner_radius=0.0,
        outer_radius=3.0,
        storage_path="Acoustic_Output/",
    )
    golden = (GOLDENS / "acoustics_chapter.txt").read_text(encoding="utf-8")
    assert script.render() == golden


@pytest.mark.parametrize("version", ["26.100", "26.101", "26.120", "26.121"])
def test_the_base_regions_chapter_emits_on_every_registered_build(version):
    """The remesh leads, being the one geometry command in a setup chapter."""
    script = Script(version=version)
    script.emit(
        "REMESH_BASE_REGION",
        base_region=1,
        inner_radius=0.1,
        elements=10,
        growth_scheme="2",
        growth_rate=1.2,
    )
    script.emit("SET_BASE_REGION_BENDING_ANGLE", 25.0)
    script.emit("AUTO_DETECT_BASE_REGIONS")
    script.emit("DETECT_BASE_REGIONS_BY_SURFACE", 2)
    script.emit("CREATE_NEW_BASE_REGION", 3, "USER", -0.2)
    script.emit("SET_BASE_REGION_CP", 1, "CUSTOM", -0.2)
    script.emit("SET_BASE_REGION_TRAILING_EDGES", -1)
    script.emit("SELECT_BASE_REGION_FACES", -1)
    script.emit("DELETE_BASE_REGION", 2)
    golden = (GOLDENS / "base_regions_chapter.txt").read_text(encoding="utf-8")
    assert script.render() == golden


def test_the_base_region_cp_is_optional_only_where_a_sample_proves_it():
    """Two commands, one manual page, and only one prints the short form.

    Both say CP is ignored under the empirical model. Only
    SET_BASE_REGION_CP prints a sample passing two arguments, so only it
    records the argument as optional. CREATE_NEW_BASE_REGION's own
    sample passes three and no edition prints a shorter one, so dropping
    it there would be an inference rather than a reading.
    """
    short = Script(version="26.120")
    short.emit("SET_BASE_REGION_CP", 1, "EMPIRICAL")
    assert short.render().strip() == "SET_BASE_REGION_CP 1 EMPIRICAL"

    with pytest.raises(CommandArgumentError):
        Script(version="26.120").emit("CREATE_NEW_BASE_REGION", 3, "EMPIRICAL")


def test_the_two_base_region_commands_have_different_model_vocabularies():
    """Measured, and the asymmetry is real (RPT-021, 2026-08-08).

    The two pages spell the user-specified model differently, USER on
    the creator and CUSTOM on the setter, two commands apart. This test
    used to assert that each refuses the other's token, which was the
    reading of the pages; the probe found the creator taking EITHER
    word and the setter taking CUSTOM alone.

    So the manual is right about the setter and incomplete about the
    creator, and the asymmetry that looked like a documentation slip is
    the solver's own.
    """
    for token in ("USER", "CUSTOM"):
        Script(version="26.120").emit("CREATE_NEW_BASE_REGION", 3, token, -0.2)
    Script(version="26.120").emit("SET_BASE_REGION_CP", 1, "CUSTOM", -0.2)
    with pytest.raises(CommandArgumentError, match="expects one of"):
        Script(version="26.120").emit("SET_BASE_REGION_CP", 1, "USER", -0.2)


def test_the_bending_angle_is_read_from_the_page_that_documents_it():
    """One command, two pages, and the empty heading is not the evidence.

    The Base Regions chapter prints a signature heading with nothing
    beneath it, and p.284 gives the command a table, a range and a
    sample passing a value. An empty heading means a bare command only
    where nothing in the manual argues with it, and here the same manual
    does.
    """
    entry = CommandRegistry.load().commands["SET_BASE_REGION_BENDING_ANGLE"]
    assert [spec.name for spec in entry.args] == ["angle"]
    assert entry.manual_ref == "FSM-26.120 p.284"
    script = Script(version="26.120")
    script.emit("SET_BASE_REGION_BENDING_ANGLE", 25.0)
    assert "SET_BASE_REGION_BENDING_ANGLE 25.0" in script.render()
    with pytest.raises(CommandArgumentError):
        Script(version="26.120").emit("SET_BASE_REGION_BENDING_ANGLE")


def test_the_base_region_remesh_growth_scheme_is_a_number_and_refuses_the_word():
    """The one place this database spells a growth scheme numerically.

    The three CCS chapters spell the same two schemes SUCCESSIVE and
    DUAL-SIDED, so the word is the natural mistake and it would be
    written into a script the solver does not read.
    """
    with pytest.raises(CommandArgumentError, match="expects one of"):
        Script(version="26.120").emit(
            "REMESH_BASE_REGION",
            base_region=1,
            inner_radius=0.1,
            elements=10,
            growth_scheme="DUAL-SIDED",
            growth_rate=1.2,
        )


# --- Advanced Settings and Inlets and Outlets ---------------------------------


def test_the_advanced_settings_toggles_emit_on_the_editions_that_document_them():
    """The one chapter of the sweep whose version rows differ per command."""
    for version in ("26.100", "26.101", "26.120", "26.121"):
        script = Script(version=version)
        script.emit("KUTTA_JOUKOWSKI_LIFT_FORCES", "ENABLE")
        script.emit("PRINT_ROTOR_INDUCED_VELOCITIES", "ENABLE")
        script.emit("SET_ADAPTIVE_FIELD_GRID_REFINEMENT", "DISABLE")
        assert script.render().splitlines() == [
            "KUTTA_JOUKOWSKI_LIFT_FORCES ENABLE",
            "PRINT_ROTOR_INDUCED_VELOCITIES ENABLE",
            "SET_ADAPTIVE_FIELD_GRID_REFINEMENT DISABLE",
        ]

    # The four the February edition does not document. The count and the
    # tuple disagreed until the 2026-08-08 QA pass: SOLVER_STABILIZATION
    # is the fourth and was missing, so it shipped with no test at all.
    for name, value in (
        ("ROTOR_INDUCED_VELOCITY_BLENDING", 0.5),
        ("SET_WAKE_NUMERICAL_RELAXATION", 0.5),
        ("SET_JET_WAKE_DECAY_NORMALIZED_LENGTH", 25.5),
        ("SOLVER_STABILIZATION", 0.5),
    ):
        with pytest.raises(CommandNotInVersionError):
            Script(version="26.100").emit(name, value)
        later = Script(version="26.101")
        later.emit(name, value)
        assert name in later.render()


def test_the_wake_decay_constant_exists_in_the_hotfix_series_alone():
    """New in 26.121 and carried by 26.122; documented by no earlier edition.

    It was one row until 2026-08-10 and gained a third on 2026-08-17.
    Every one of the three is EXPLICIT rather than inherited, and that is
    what the assertion is about: inheritance runs from the base release,
    and 26.120 is the edition that does not have this command, so a row
    here can only have come from reading an edition that does.
    """
    entry = CommandRegistry.load().commands["SET_WAKE_DECAY_CONSTANT"]
    assert set(entry.versions) == {
        "26.121",
        "26.122",
        "26.123",
        "26.124",
        "26.125",
        "26.126",
        "26.127",
        "27.060",
    }
    assert entry.manual_ref.startswith("FSM-26.121"), (
        "a command the flagship edition does not document cites the edition that does"
    )
    assert entry.args[0].unit == "1/m", (
        "the unit is derived from the manual's formula and printed nowhere; a decay "
        "constant computed with the length scale in the wrong units is not detectable "
        "from the number"
    )
    for earlier in ("26.100", "26.101", "26.120"):
        with pytest.raises(CommandNotInVersionError):
            Script(version=earlier).emit("SET_WAKE_DECAY_CONSTANT", 120.125)


def test_a_command_the_hotfix_build_dropped_is_refused_there():
    """Measured: 26.121 does not know it (RPT-021, 2026-08-08).

    SET_JET_WAKE_FILAMENTS_GRID_INDUCTION is documented by 26.101 and
    26.120 and by neither neighbour. It had no 26.121 row and was NOT
    marked removed, because a document going quiet is not a statement
    about a solver, and this test asserted the consequence: the command
    emitted on 26.121 by hotfix inheritance.

    That was true and it was wrong. The probe emitted it against the
    26.121 build and the log answered with an unrecognised command, so
    the emitter had been building a line the solver rejects. The row is
    `removed` now, promoted from the report.

    Kept, inverted, because the pair of facts is the point: absence from
    a manual justified inheritance, and only a measurement could
    overturn it.
    """
    entry = CommandRegistry.load().commands["SET_JET_WAKE_FILAMENTS_GRID_INDUCTION"]
    assert set(entry.versions) == {"26.101", "26.120", "26.121", "26.122"}
    # 26.122 joined on 2026-08-10 and its row is the same lesson a step
    # further on. That build inherits from the BASE release, not from
    # the sibling hotfix, so without a row of its own it would have
    # resolved 26.120's documented record and the emitter would have
    # gone back to writing the line the 26.121 run refused. The row
    # rests on the newer edition's silence rather than on a run, because
    # no probe has asked this build; that is weaker evidence and it is
    # still the right way round.
    assert entry.versions["26.122"].status is Status.REMOVED
    assert entry.versions["26.121"].status is Status.REMOVED

    with pytest.raises(CommandNotInVersionError, match="removed"):
        Script(version="26.121").emit("SET_JET_WAKE_FILAMENTS_GRID_INDUCTION", "ENABLE")

    working = Script(version="26.120")
    working.emit("SET_JET_WAKE_FILAMENTS_GRID_INDUCTION", "ENABLE")
    assert "SET_JET_WAKE_FILAMENTS_GRID_INDUCTION ENABLE" in working.render()

    with pytest.raises(CommandNotInVersionError):
        Script(version="26.100").emit("SET_JET_WAKE_FILAMENTS_GRID_INDUCTION", "ENABLE")


@pytest.mark.parametrize("version", ["26.100", "26.101", "26.120", "26.121"])
def test_the_inlets_and_outlets_chapter_emits_on_every_registered_build(version):
    """Both halves, the remesh blocks first, being the geometry-phase pair."""
    script = Script(version=version)
    script.emit(
        "REMESH_INLET",
        inlet=1,
        inner_radius=0.1,
        elements=10,
        growth_scheme="2",
        growth_rate=1.2,
    )
    script.emit(
        "REMESH_OUTLET",
        outlet=1,
        inner_radius=0.1,
        elements=10,
        growth_scheme="2",
        growth_rate=1.2,
    )
    script.emit("CREATE_NEW_INLET", 3, 101.0)
    script.emit("SET_INLET_CUSTOM_PROFILE", 1, "custom_inlet_profile.txt")
    script.emit("DELETE_INLET", 1)
    script.emit("CREATE_NEW_OUTLET", 3, 101.0)
    script.emit("DELETE_OUTLET", 1)
    golden = (GOLDENS / "inlets_outlets_chapter.txt").read_text(encoding="utf-8")
    assert script.render() == golden


def test_an_outlet_has_no_custom_profile_command_in_any_edition():
    """The asymmetry is the manual's, and it bounds what a case can ask for.

    An inlet takes a profile from a file and an outlet is always
    uniform. Asserted rather than left implicit, because the natural
    reading of a symmetric chapter is that the symmetric command exists
    and was missed by the sweep.
    """
    commands = CommandRegistry.load().commands
    assert "SET_INLET_CUSTOM_PROFILE" in commands
    assert "SET_OUTLET_CUSTOM_PROFILE" not in commands


# --- Coordinate Systems, streamlines, Stability and Control -------------------


@pytest.mark.parametrize("version", ["26.100", "26.101", "26.120", "26.121"])
def test_the_coordinate_system_chapter_emits_on_every_registered_build(version):
    """The six that entered on 2026-08-08, on a script that made its frame."""
    script = Script(version=version)
    script.emit("CREATE_NEW_COORDINATE_SYSTEM")
    script.emit("SET_COORDINATE_SYSTEM_NAME", 2, "Propeller_Axis")
    script.emit("NORMALIZE_COORDINATE_SYSTEM", 2)
    script.emit("TRANSLATE_COORDINATE_SYSTEM", 2, 1.0, 0.0, 0.0, "METER")
    script.emit("DUPLICATE_COORDINATE_SYSTEM", 2)
    script.emit("MIRROR_COORDINATE_SYSTEM", 2, "XZ")
    script.emit("DELETE_COORDINATE_SYSTEM", 2)
    golden = (GOLDENS / "coordinate_systems_chapter.txt").read_text(encoding="utf-8")
    assert script.render() == golden


def test_normalize_coordinate_system_takes_the_index_its_sample_passes():
    """Heading with no placeholder, table reading N/A, sample passing 2.

    The same shape as ENABLE_ACTUATOR on the February edition, and read
    the same way: recording zero arguments would refuse the only
    runnable line the vendor prints for the command.
    """
    entry = CommandRegistry.load().commands["NORMALIZE_COORDINATE_SYSTEM"]
    assert [spec.name for spec in entry.args] == ["frame"]
    script = Script(version="26.120")
    script.emit("CREATE_NEW_COORDINATE_SYSTEM")
    script.emit("NORMALIZE_COORDINATE_SYSTEM", 2)
    assert "NORMALIZE_COORDINATE_SYSTEM 2" in script.render()


@pytest.mark.parametrize("version", ["26.100", "26.101", "26.120", "26.121"])
def test_the_streamline_chapter_emits_on_every_registered_build(version):
    """Both families: off-body seeds and on-body friction lines."""
    script = Script(version=version)
    script.emit("CREATE_NEW_COORDINATE_SYSTEM")
    script.emit("NEW_OFF_BODY_STREAMTUBE", 2, "X", 0.0, 0.0, 0.0, 0.5, 5, 8)
    script.emit("SET_OFF_BODY_STREAMLINE_LENGTH", set_length=5.0)
    script.emit("SET_ALL_OFF_BODY_STREAMLINES_UPSTREAM")
    script.emit("SET_ALL_OFF_BODY_STREAMLINES_DOWNSTREAM")
    script.emit("DELETE_ALL_OFF_BODY_STREAMLINES")
    script.emit("DELETE_ALL_SURFACE_STREAMLINES")
    script.emit("GENERATE_ALL_SURFACE_STREAMLINES")
    script.emit("EXPORT_ALL_SURFACE_STREAMLINES", "Test_streamlines.txt")
    golden = (GOLDENS / "streamline_families.txt").read_text(encoding="utf-8")
    assert script.render().rstrip("\n") == golden.rstrip("\n")


def test_the_off_body_streamline_length_writes_one_alternative_or_the_other():
    """Two keywords the manual states as alternatives, so both are optional.

    SET_UNRESTRICTED_LENGTH is a bare presence keyword taking no value,
    which is what the bool type renders. Nothing refuses both at once:
    the manual states the alternation and not what the solver does when
    given both, so a refusal would be this database inventing a rule.
    """
    bounded = Script(version="26.120")
    bounded.emit("SET_OFF_BODY_STREAMLINE_LENGTH", set_length=5.0)
    assert bounded.render().splitlines()[1] == "SET_LENGTH 5.0"

    unbounded = Script(version="26.120")
    unbounded.emit("SET_OFF_BODY_STREAMLINE_LENGTH", set_unrestricted_length=True)
    assert unbounded.render().splitlines()[1] == "SET_UNRESTRICTED_LENGTH"

    off = Script(version="26.120")
    off.emit("SET_OFF_BODY_STREAMLINE_LENGTH", set_unrestricted_length=False)
    assert off.render().strip() == "SET_OFF_BODY_STREAMLINE_LENGTH", (
        "a false presence keyword writes nothing, rather than writing the keyword "
        "with a value the solver would read as a length"
    )


@pytest.mark.parametrize("version", ["26.100", "26.101", "26.120", "26.121"])
def test_the_stability_toolbox_emits_both_of_its_boundary_forms(version):
    """The two printed samples, which differ in how they name boundaries."""
    script = Script(version=version)
    script.emit("CREATE_NEW_COORDINATE_SYSTEM")
    script.emit("CREATE_NEW_COORDINATE_SYSTEM")
    script.emit("STABILITY_TOOLBOX_DELETE_ALL")
    script.emit("STABILITY_TOOLBOX_SETTINGS", 3, "PER_RADIAN", "DISABLE", 0.2)
    script.emit(
        "STABILITY_TOOLBOX_NEW_COEFFICIENT",
        name="CLq",
        numerator="CL",
        denominator="ROTY",
        frame=2,
        units="COEFFICIENTS",
        constant=208.7682672,
        boundaries=-1,
    )
    script.emit(
        "STABILITY_TOOLBOX_NEW_COEFFICIENT",
        name="CZq",
        numerator="FORCE_Z",
        denominator="ROTY",
        frame=2,
        units="COEFFICIENTS",
        constant=208.7682672,
        boundaries=3,
        boundary_indices=[1, 3, 4],
    )
    script.emit("COMPUTE_STABILITY_COEFFICIENTS")
    script.emit("STABILITY_TOOLBOX_EXPORT", "test_stability.txt")
    golden = (GOLDENS / "stability_toolbox_chapter.txt").read_text(encoding="utf-8")
    assert script.render().rstrip("\n") == golden.rstrip("\n")


def test_the_stability_coefficient_keywords_follow_the_samples_not_the_table():
    """Two printed samples agree on an order the parameter table does not use.

    The table lists FRAME and UNITS before DENOMINATOR; both samples
    write DENOMINATOR first. Two agreeing runnable lines beat a table's
    layout, and the order is pinned here because it is a judgement:
    whether the solver reads keyword order at all is untested
    (PLN-20260808-2200).
    """
    entry = CommandRegistry.load().commands["STABILITY_TOOLBOX_NEW_COEFFICIENT"]
    assert [spec.name for spec in entry.args] == [
        "name",
        "numerator",
        "denominator",
        "frame",
        "units",
        "constant",
        "boundaries",
        "boundary_indices",
    ]


# --- The tail chapters of 2026-08-08 ------------------------------------------
#
# One walk per chapter file, as every other chapter of the sweep has. The
# tail landed as 28 commands across 21 sections with no emission test at
# all, which the QA pass caught: the schema walk sees an entry, and only
# a render sees the argument ORDER, the own_line placement and the
# count-and-list pairing.


@pytest.mark.parametrize("version", ["26.100", "26.101", "26.120", "26.121"])
def test_the_mesh_unite_chapter_emits_on_every_registered_build(version):
    """The path command first, which the manual says must precede the unite."""
    script = Script(version=version)
    script.emit("BOOLEAN_UNITE_PATH", openvsp_path="VSP/")
    script.emit("BOOLEAN_UNITE_MESH", 5, [1, 2, 3, 4, 5])
    script.emit("BOOLEAN_UNITE_MESH", -1)
    golden = (GOLDENS / "mesh_unite_chapter.txt").read_text(encoding="utf-8")
    assert script.render() == golden


def test_the_unite_list_is_space_separated_where_its_neighbours_use_commas():
    """The separator is emitted literally, so the difference is per command.

    Both samples on the Mesh Unite page print spaces, where SURFACE_COMBINE
    and WRAPPER_SET_INPUT print commas for the same count-then-payload
    shape. Harmonising them would send the solver a line it does not read.
    """
    unite = Script(version="26.120")
    unite.emit("BOOLEAN_UNITE_MESH", 3, [1, 3, 4])
    assert unite.render().splitlines()[1] == "1 3 4"

    combine = Script(version="26.120")
    combine.emit("SURFACE_COMBINE", 3, [1, 3, 4])
    assert combine.render().splitlines()[1] == "1,3,4"


@pytest.mark.parametrize("version", ["26.100", "26.101", "26.120", "26.121"])
def test_the_tail_of_the_cad_and_control_chapters_emits(version):
    """IMPORT_CAD through the log and index commands, in phase order."""
    script = Script(version=version)
    script.emit("IMPORT_CAD", "MEDIUM", "TRUE", 80, "sample.igs")
    script.emit("CONVERT_CAD_TO_MESH", -1)
    script.emit("CAD_CREATE_MIRROR_CURVES", 1, "XZ", "DELETE")
    script.emit("SET_TRAILING_EDGE_SWEEP_ANGLE", 45.0)
    script.emit("SET_TRAILING_EDGE_BLUNTNESS_ANGLE", 85.0)
    script.emit("SET_VERTEX_MERGE_TOLERANCE", 1e-5)
    script.emit("DELETE_TRANSITION_TRIP", 2)
    script.emit("CLEAR_LOG")
    script.emit("OUTPUT_SURFACE_INDICES", "indices.csv")
    golden = (GOLDENS / "tail_cad_and_controls.txt").read_text(encoding="utf-8")
    assert script.render() == golden


def test_the_surface_index_report_writes_to_the_log_when_given_no_path():
    """The rare own_line argument that is not required.

    The manual states the path is optional in as many words, and the two
    forms do different things: with a path the report is a file, without
    one it is log output. A required argument would make the second
    unreachable.
    """
    with_file = Script(version="26.120")
    with_file.emit("OUTPUT_SURFACE_INDICES", "indices.csv")
    assert with_file.render().splitlines()[:2] == ["OUTPUT_SURFACE_INDICES", "indices.csv"]

    to_log = Script(version="26.120")
    to_log.emit("OUTPUT_SURFACE_INDICES")
    assert to_log.render().strip() == "OUTPUT_SURFACE_INDICES"


@pytest.mark.parametrize("version", ["26.100", "26.101", "26.120", "26.121"])
def test_the_tail_of_the_edge_and_section_chapters_emits(version):
    """Trailing edges, wake nodes, and the section deletes and exports.

    The plot pair comes LAST since 0.27.0: both commands are export-phase on
    RPT-067's measurement, and the phase guard refuses the analysis-phase
    section commands after them.
    """
    script = Script(version=version)
    script.emit("DETECT_TRAILING_EDGES_BY_SURFACE", surfaces=2, surface_indices=[2, 4])
    script.emit("TRAILING_EDGES_IMPORT", "trailing_edges.csv")
    script.emit("DETECT_WAKE_TERMINATION_NODES_BY_SURFACE", 2)
    script.emit("SET_VORTICITY_LIFT_MODEL", "ENABLE")
    script.emit("SET_SCENE_CONTOUR", "mach_number")
    script.declare_existing(volume_sections=2)
    script.emit("VOLUME_SECTION_WIREFRAME", 2, "ENABLE")
    script.emit("DELETE_ALL_SURFACE_SECTIONS")
    script.emit("DELETE_ALL_VOLUME_SECTIONS")
    script.emit("SET_PLOT_TYPE", "FORCE_Z_AXIS_Y")
    script.declare_existing(volume_sections=2)
    script.emit("EXPORT_VOLUME_SECTION_2D_VTK", 2, "section_2d.vtk")
    script.emit("SAVE_PLOT_TO_FILE", "Test_Plot.txt")
    golden = (GOLDENS / "tail_edges_and_sections.txt").read_text(encoding="utf-8")
    assert script.render() == golden


def test_the_scene_contour_emits_the_lower_case_spelling_its_page_prints():
    """The one lowercase closed set in the database, and it is the page's own.

    Every other closed set here is uppercase because that is how the
    manual prints it; this page prints these 32 in lower case. What
    reaches the script is the DECLARED spelling either way: enum
    matching is case-insensitive and normalises to the member, so a
    caller writing MACH_NUMBER still emits mach_number.

    Pinned because harmonising the values to uppercase is the natural
    tidying edit, and it would silently change what every one of these
    32 tokens puts in a script.

    The count said 33 here and in the entry's own notes until
    2026-08-19, when the list was counted rather than copied. Nothing
    about the guard moves with the correction, and the 26.123 edition
    adds four values of its own that are NOT lower case, which is why
    the sentence above is scoped to this page rather than to the
    command.
    """
    for written in ("mach_number", "MACH_NUMBER", "Mach_Number"):
        script = Script(version="26.120")
        script.emit("SET_SCENE_CONTOUR", written)
        assert script.render().strip() == "SET_SCENE_CONTOUR mach_number", written

    with pytest.raises(CommandArgumentError, match="expects one of"):
        Script(version="26.120").emit("SET_SCENE_CONTOUR", "not_a_contour")


def test_the_plot_type_list_holds_the_duplicate_only_once():
    """The page prints RESIDUALS twice, in every edition.

    A duplicate in a closed set is dropped rather than recorded, there
    being nothing a second identical token could mean, so the command
    takes 23 tokens and not the 24 rows printed.
    """
    entry = CommandRegistry.load().commands["SET_PLOT_TYPE"]
    (plot_type,) = entry.args
    assert len(plot_type.values) == len(set(plot_type.values)) == 23


@pytest.mark.parametrize("version", ["26.100", "26.101", "26.120", "26.121"])
def test_the_unsteady_animation_writes_both_of_its_printed_forms(version):
    """Two samples: four keyword lines when enabling, one bare line when not.

    Every keyword is optional because of that second sample, and the
    mode sits on the command line, which is the second use of
    `on_command_line` in the database.
    """
    enabling = Script(version=version)
    enabling.emit(
        "UNSTEADY_SOLVER_ANIMATION",
        mode="ENABLE",
        folder="animation_files",
        filetype="PARAVIEW_VTK",
        frequency=1,
        volume_sections="ENABLE",
        volume_sections_format="VTK2D",
    )
    assert enabling.render().rstrip().splitlines() == [
        "UNSTEADY_SOLVER_ANIMATION ENABLE",
        "FOLDER animation_files",
        "FILETYPE PARAVIEW_VTK",
        "FREQUENCY 1",
        "VOLUME_SECTIONS ENABLE VTK2D",
    ]

    disabling = Script(version=version)
    disabling.emit("UNSTEADY_SOLVER_ANIMATION", mode="DISABLE")
    assert disabling.render().strip() == "UNSTEADY_SOLVER_ANIMATION DISABLE"


def test_the_pre_may_commands_refuse_on_every_later_build():
    """Two commands every edition up to February documents and no later one does.

    Written as "the February edition" while 26.100 was the oldest build
    registered. Both reach back to 25.000; what the test is for, that
    they refuse on every build after February, is unchanged.
    """
    for name, args in (("DISABLE_ACTUATOR", (2,)), ("EXECUTE_SOLVER_SWEEPER", ())):
        entry = CommandRegistry.load().commands[name]
        assert sorted(entry.versions) == ["25.000", "25.100", "26.000", "26.100"], name
        for later in ("26.101", "26.120", "26.121"):
            with pytest.raises(CommandNotInVersionError):
                Script(version=later).emit(name, *args)

    early = Script(version="26.100")
    early.emit("CREATE_NEW_ACTUATOR", "PROPELLER", "ELLIPTICAL", "Prop-1")
    early.emit("CREATE_NEW_ACTUATOR", "PROPELLER", "ELLIPTICAL", "Prop-2")
    early.emit("DISABLE_ACTUATOR", 2)
    assert "DISABLE_ACTUATOR 2" in early.render(), (
        "its heading prints no placeholder and its own sample passes an index; "
        "recording zero arguments would refuse the only runnable line the edition has"
    )


def test_the_solver_sweeper_writes_its_two_paths_as_bare_lines():
    """The 21-parameter command, and the shape a reader cannot tell apart.

    Two paths are written unlabelled: a FOLDER after the per-step export
    format, and the results FILE last. Only their position distinguishes
    them, so the order is pinned.
    """
    script = Script(version="26.100")
    script.emit(
        "EXECUTE_SOLVER_SWEEPER",
        angle_of_attack="ENABLE",
        side_slip_angle="DISABLE",
        velocity="DISABLE",
        angle_of_attack_start=0.0,
        angle_of_attack_stop=10.0,
        angle_of_attack_delta=1.0,
        side_slip_angle_start=0.0,
        side_slip_angle_stop=0.0,
        side_slip_angle_delta=1.0,
        export_surface_data_per_step="VTK",
        export_folder="sweep_results/",
        clear_solution_after_each_run="ENABLE",
        reference_velocity_equals_freestream="ENABLE",
        append_to_existing_sweep="DISABLE",
        file="sweep_results/test_sweep.txt",
    )
    lines = script.render().rstrip().splitlines()
    assert lines[0] == "EXECUTE_SOLVER_SWEEPER"
    assert lines[lines.index("EXPORT_SURFACE_DATA_PER_STEP VTK") + 1] == "sweep_results/"
    assert lines[-1] == "sweep_results/test_sweep.txt"


def test_the_two_new_count_spellings_are_checked_against_their_own_lists():
    """The structural guard says the spelling is known; this says it is USED.

    A count disagreeing with its list makes the solver read the next
    command line as data, silently. `test_every_declared_count_is_a_known
    _count_name` would stay green if `_check_counts` regressed, which is
    why the behavioural half exists per spelling.
    """
    for name, kwargs in (
        ("WRAPPER_SET_INPUT", {"num_surfaces": 2, "surface_indices": [1, 2, 3]}),
        ("BOOLEAN_UNITE_MESH", {"num_bodies": 2, "body_indices": [1, 2, 3]}),
    ):
        with pytest.raises(CommandArgumentError):
            Script(version="26.120").emit(name, **kwargs)

    good = Script(version="26.120")
    good.emit("BOOLEAN_UNITE_MESH", num_bodies=3, body_indices=[1, 2, 3])
    assert good.render().splitlines()[:2] == ["BOOLEAN_UNITE_MESH 3", "1 2 3"]


def test_a_keyword_block_is_closed_by_a_blank_line():
    """The terminator, measured by breaking it (RPT-019, 2026-08-08).

    A keyword block ends at a blank line. Without one the solver reads
    the FOLLOWING command as another keyword line and desynchronises,
    and the error it logs names that following command rather than the
    block, so the diagnosis points at the wrong line.

    The emitter has always written the separator, which is why no script
    this library builds has hit it, and why nothing asserted it either.
    Two hand-written probe scripts hit it in the same hour.
    """
    script = Script(version="26.120")
    script.emit(
        "FLUID_PROPERTIES",
        density=1.179,
        pressure=98765.4,
        temperature=291.55,
        viscosity=1.85e-05,
        specific_heat_ratio=1.31,
    )
    script.emit("SOLVER_SET_AOA", 3.0)
    lines = script.render().splitlines()
    assert lines[-3] == "SPECIFIC_HEAT_RATIO 1.31"
    assert lines[-2] == "", (
        "a keyword block must be followed by a blank line; without it the solver "
        "reads the next command as a keyword line (RPT-019)"
    )
    assert lines[-1] == "SOLVER_SET_AOA 3.0"


def test_the_wake_edge_import_takes_no_path_and_the_entry_says_so():
    """The command named FROM_FILE takes no file, in either edition.

    Its name, and a note describing an imported coordinate matched to a
    mesh edge, both read as though a path went somewhere. Both editions
    that document it print the signature with two placeholders and a
    sample call with two values, and neither states where the node file
    comes from. That is a fact about the page rather than a hole in this
    record, so it is written down: a reader who does not find it here
    goes and reads the page again.

    The emitted line is compared against the manual's own printed call,
    which is the only check available for a command no run has exercised.
    """
    from pyflightstream.commands import ArgType

    entry = CommandRegistry.load().commands["IMPORT_WAKE_EDGES_FROM_FILE"]
    assert [arg.name for arg in entry.args] == ["type", "tolerance"], (
        "the wake-edge import's argument list moved. Adding a path argument is the "
        "edit this note exists to prevent: neither edition prints one, so an emitter "
        "writing a third value writes a line the manual does not document"
    )
    assert not [arg for arg in entry.args if arg.type is ArgType.PATH], (
        "the wake-edge import declares a path argument and no edition prints one"
    )

    notes = " ".join((entry.notes or "").split())
    for citation in ("FSM-26.122 p.324", "FSM-26.123 p.323"):
        assert citation in notes, (
            f"the entry does not cite {citation}. BOTH editions were read for this "
            "question and both are silent; citing one leaves the next reader to "
            "check the other"
        )
    assert "TRAILING_EDGES_IMPORT" in notes, (
        "the entry does not name the one command in this chapter that DOES take a "
        "path, on its own line. Naming it is what turns the silence from an "
        "incomplete record into a finding"
    )

    script = Script(version="26.122")
    script.emit("IMPORT_WAKE_EDGES_FROM_FILE", "VORTEX_SHEDDING", 0.0001)
    assert script.render().strip() == "IMPORT_WAKE_EDGES_FROM_FILE VORTEX_SHEDDING 0.0001"


def test_the_wake_edge_tolerance_carries_a_unit_and_the_vendors_own_default():
    """A distance argument with no unit, beside a default nobody could source.

    TOLERANCE decides whether an imported coordinate is matched to a
    mesh edge at all, so it sits between a correct extraction and a
    silently empty marking. The unit is DERIVED rather than printed:
    the page describes a distance between a mesh edge mid-point and an
    imported node and states no unit anywhere, and the simulation length
    unit is the only one either quantity is expressed in.

    The default is the vendor's own number and is recorded with the page
    that prints it, so nobody has to reverse-engineer where it came from.
    """
    entry = CommandRegistry.load().commands["IMPORT_WAKE_EDGES_FROM_FILE"]
    by_name = {arg.name: arg for arg in entry.args}
    assert by_name["tolerance"].unit == "simulation length units", (
        "the wake-edge tolerance states no unit. It is a distance, and a distance "
        "argument with no unit is one a caller supplies in whatever unit they were "
        "thinking in"
    )
    assert by_name["type"].values == ("STANDARD", "RELAXED", "JET_OUTFLOW", "VORTEX_SHEDDING")

    notes = " ".join((entry.notes or "").split())
    assert "0.0001" in notes, (
        "the entry does not record the default value the page prints. A default "
        "this package hands a caller has to name the page it came from, or it is a "
        "number this package invented"
    )


def test_the_displacement_contours_emit_on_the_edition_that_prints_them():
    """Four values one edition adds, refused everywhere else.

    FSM-26.123 appends FSI_dx, FSI_dy, FSI_dz and FSI_displacement to the
    scene-contour enumeration. A value set is per version here, so the
    26.123 row restates the whole list: the pre-parse fill merges
    argument KEYS and never merges list items, so a row stating only the
    four would leave a caller with four values and no velocity_magnitude.

    Refusal on an older build is the half that matters at emission time.
    A contour token is a bare word, so a script carrying FSI_dx to a
    build that does not know it is a script the solver reads and ignores
    or rejects at run time, far from the line that wrote it.
    """
    additions = ("FSI_dx", "FSI_dy", "FSI_dz", "FSI_displacement")

    emitted = []
    for value in additions:
        script = Script(version="26.123")
        try:
            script.emit("SET_SCENE_CONTOUR", value)
        except (CommandArgumentError, CommandNotInVersionError):
            continue
        emitted.append(script.render().strip())
    assert emitted == [f"SET_SCENE_CONTOUR {value}" for value in additions], (
        "26.123 does not emit the four displacement contours its own edition prints. "
        "Either the build carries no row for the command at all, or the row inherits "
        "the 32-value base set"
    )

    # And the base set still emits on the build that documents the row.
    script = Script(version="26.123")
    script.emit("SET_SCENE_CONTOUR", "velocity_magnitude")
    assert script.render().strip() == "SET_SCENE_CONTOUR velocity_magnitude", (
        "the 26.123 row states the four additions and lost the 32 it was built on"
    )

    for older in ("26.000", "26.100", "26.101", "26.120", "26.121", "26.122"):
        with pytest.raises(CommandArgumentError, match="expects one of"):
            Script(version=older).emit("SET_SCENE_CONTOUR", "FSI_dx")


# --- PFS-2012.05: the snapshot describes the script's own database -----------


def test_the_snapshot_reads_the_database_the_script_was_built_with():
    """The provenance record must describe THIS script, not the default.

    Reproduction, the shortest call that exhibited the defect: a Script
    built with a database that carries no evidence at all for
    SET_VORTICITY_DRAG_BOUNDARIES still produced a snapshot claiming the
    documented solver default for it, because ``build_setup`` loaded the
    packaged database itself and never saw the one the emitter honoured.
    The snapshot rides the run manifest a publication cites, so the
    manifest asserted a per-version fact read out of a database the run
    never used.
    """
    from pyflightstream.script import helpers
    from pyflightstream.script.solver_setup import VORTICITY_COMMAND
    from tests.tier1_offline._no_evidence import registry_without

    silent = registry_without(VORTICITY_COMMAND)
    script = Script(version="26.120", registry=silent)
    setup = helpers.solver_settings(script, aoa=3.0)

    record = setup.flags[VORTICITY_COMMAND]
    assert record.provenance == "unknown", (
        "the snapshot claims a per-version fact about "
        f"{VORTICITY_COMMAND} that the database this script was built with does not "
        "carry, so build_setup read the packaged database instead of the script's"
    )
    assert record.value is None and record.evidence is None and not record.emitted


def test_the_minimum_cp_default_asks_the_script_and_not_the_packaged_database():
    """A database omitting SOLVER_MINIMUM_CP records the flag absent.

    The library minimum-Cp default is emitted only where the command
    exists, and the availability question was asked of
    ``CommandRegistry.load()`` while a Script with its own database was
    in hand. The two answers can differ, and when they do the helper
    emits a line the script's own build does not carry.
    """
    from pyflightstream.commands import CommandNotInVersionError
    from pyflightstream.script import helpers
    from tests.tier1_offline._no_evidence import registry_without

    silent = registry_without("SOLVER_MINIMUM_CP")
    script = Script(version="26.120", registry=silent)
    try:
        setup = helpers.solver_settings(script, aoa=3.0)
    except CommandNotInVersionError as error:  # pragma: no cover - the defect
        # Not an incidental error: this IS the defect, and stating it as
        # a failure rather than letting the exception escape keeps the
        # measurement on the behaviour instead of on a traceback.
        pytest.fail(
            "solver_settings asked the packaged database whether SOLVER_MINIMUM_CP "
            "exists and emitted the library default, on a script whose own database "
            f"does not carry the command: {error}"
        )

    assert "SOLVER_MINIMUM_CP" not in script.render()
    assert setup.flags["SOLVER_MINIMUM_CP"].provenance == "unknown", (
        "a database omitting SOLVER_MINIMUM_CP must record the flag as absent rather "
        "than as the library default"
    )


def test_a_script_exposes_the_database_it_validates_against():
    """The registry is reachable, so no caller has to reach for load().

    Public because the snapshot builder and any later provenance reader
    need the database the script actually used; a private attribute
    would be reached through anyway.
    """
    from tests.tier1_offline._no_evidence import registry_without

    silent = registry_without("SOLVER_MINIMUM_CP")
    assert Script(version="26.120", registry=silent).registry is silent
    assert Script(version="26.120").registry is CommandRegistry.load()


# --- PFS-2012.03: a waiver record cannot be built without its origin --------
#
# `source_version` names the build whose database record says the command
# is broken, which is the build the cited probe report was run on. It was
# `str | None = None`, and the default was the only route to an empty one:
# the single construction site has always passed the evidence's own source.


def test_a_waiver_record_refuses_to_exist_without_its_source_version():
    """The field the acceptance names, refused by name."""
    from pyflightstream.script import BrokenCommandUse

    with pytest.raises(ValidationError) as caught:
        BrokenCommandUse(
            command="AIR_ALTITUDE",
            version="26.120",
            report="reports/compat/CMP-26120_2026-08-08_full.yaml",
            reason="re-probing the units defect",
        )
    message = str(caught.value)
    assert "source_version" in message, (
        "the refusal must name the missing field; a waiver that does not say "
        f"which build's record it leaned on asserts nothing. Got: {message}"
    )
    # The CONTROL, without which the assertion above is satisfied by a model
    # that refuses everything: the same call WITH the field is accepted.
    complete = BrokenCommandUse(
        command="AIR_ALTITUDE",
        version="26.120",
        source_version="26.120",
        report="reports/compat/CMP-26120_2026-08-08_full.yaml",
        reason="re-probing the units defect",
    )
    assert complete.source_version == "26.120"


def test_none_is_no_longer_a_value_the_waiver_record_accepts():
    """Explicitly passing None is the other route to an empty field."""
    from pyflightstream.script import BrokenCommandUse

    with pytest.raises(ValidationError, match="source_version"):
        BrokenCommandUse(
            command="AIR_ALTITUDE",
            version="26.120",
            source_version=None,
            report="reports/compat/CMP-26120_2026-08-08_full.yaml",
            reason="re-probing the units defect",
        )


def test_the_empty_string_is_no_longer_a_value_the_waiver_record_accepts():
    """Requiredness alone still admits ``""``, and the reader refuses it.

    ``CampaignWorkspace.read_manifest`` treats an empty ``source_version``
    exactly as it treats a missing one. So a model that accepted the empty
    string would let a waiver be built, written, and then refused by the
    reader of the same release, which is the shape PFS-2012.03 exists to
    remove. The refusal must still name the field, because that is what
    tells a caller which of the seven it got wrong.
    """
    from pyflightstream.script import BrokenCommandUse

    with pytest.raises(ValidationError) as caught:
        BrokenCommandUse(
            command="AIR_ALTITUDE",
            version="26.120",
            source_version="",
            report="reports/compat/CMP-26120_2026-08-08_full.yaml",
            reason="re-probing the units defect",
        )
    assert "source_version" in str(caught.value), (
        f"the refusal must name the empty field: {caught.value}"
    )
    # The CONTROL: a one-character source is accepted, so the constraint
    # is emptiness and not some new rule about what a version may look
    # like. The version vocabulary is the versions layer's to police.
    assert (
        BrokenCommandUse(
            command="AIR_ALTITUDE",
            version="26.120",
            source_version="x",
            report="reports/compat/CMP-26120_2026-08-08_full.yaml",
            reason="re-probing the units defect",
        ).source_version
        == "x"
    )


def test_a_blank_source_version_is_refused_as_firmly_as_an_empty_one():
    """The hostile pass's finding against ``min_length=1`` alone.

    ``" "`` is truthy and one character long, so requiredness and a
    minimum length both accept it, and it names a build exactly as well
    as ``""`` does. It was accepted by the model, by the manifest writer
    and by the manifest reader until this test existed.
    """
    from pyflightstream.script import BrokenCommandUse

    for blank in (" ", "\t", "\n", "   "):
        with pytest.raises(ValidationError, match="source_version"):
            BrokenCommandUse(
                command="AIR_ALTITUDE",
                version="26.120",
                source_version=blank,
                report="reports/compat/CMP-26120_2026-08-08_full.yaml",
                reason="re-probing the units defect",
            )
    # The CONTROL: surrounding whitespace is not the offence, and the
    # value is stored as given. A stored identifier is evidence, and a
    # model that quietly rewrote it to make it pass would be editing the
    # evidence rather than judging it.
    padded = BrokenCommandUse(
        command="AIR_ALTITUDE",
        version="26.120",
        source_version=" 26.120 ",
        report="reports/compat/CMP-26120_2026-08-08_full.yaml",
        reason="re-probing the units defect",
    )
    assert padded.source_version == " 26.120 ", "the model rewrote the evidence it was given"


def test_the_live_waiver_path_still_records_a_source_version():
    """The construction site the field's requiredness rests on.

    The claim behind the change is that no live path ever wrote None. If
    that is wrong, this test is where it shows, because `allow_broken`
    plus one emission is the only way a `BrokenCommandUse` is built.
    """
    script = Script(version="26.120")
    script.allow_broken("AIR_ALTITUDE", reason="re-probing the units defect")
    script.emit("AIR_ALTITUDE", 0.0, "METERS")
    (use,) = script.waived_commands
    assert use.source_version, (
        "the one live construction site produced a waiver with no source_version, "
        "so making the field required breaks a path the change assumed was dead"
    )


def test_a_mesh_rotation_ends_the_geometry_phase_and_a_geometry_command_after_it_is_refused():
    """QA-6 of REL-0140: the cost of the two rotations' move to the setup phase,
    asserted rather than implied by a reordered golden. A user who rotates a mesh
    and then renames a surface is refused by the order guard naming the rotation;
    whether that order is in scope for the seat run is the author's call."""
    script = Script(version="26.120")
    script.declare_existing(boundaries=2)
    helpers.rotate_surfaces(script, frame=1, axis="X", angle_deg=5.0, boundaries=[1])
    with pytest.raises(
        ScriptOrderError, match="SURFACE_RENAME is a geometry command.*SURFACE_ROTATE"
    ):
        script.emit("SURFACE_RENAME", 2, "Fuselage")


def test_emit_line_carries_a_one_line_command_through_every_check_of_emit():
    """AR-3 and AR-4 of REL-0140: the emitter owns the line. A typed line lands as
    emit would emit it; a block is refused naming the layout; a token that is not
    the number its position declares is refused naming the argument."""
    script = Script(version="26.123")
    script.emit_line("SOLVER_SET_AOA 1.0")
    script.emit_line("SOLVER_SET_ITERATIONS 350")
    assert script.render().splitlines() == ["SOLVER_SET_AOA 1.0", "SOLVER_SET_ITERATIONS 350"]
    assert script.entry("SOLVER_SET_AOA").name == "SOLVER_SET_AOA"
    with pytest.raises(CommandArgumentError, match="keyword block"):
        Script(version="26.120").emit_line("SURFACE_ROTATE 1 X 20")
    with pytest.raises(CommandArgumentError, match="'one'.*float.*such as 1.0"):
        Script(version="26.123").emit_line("SOLVER_SET_AOA one")
    with pytest.raises(CommandNotInVersionError):
        Script(version="26.120").emit_line("SET_NEW_UNSTEADY_SOLVER_ACTION COMMAND_LINE")


@pytest.mark.parametrize("value", ["", "two words", "tab\tname"])
def test_p0420_inline_strings_keep_one_token(value):
    script = Script("26.124")
    with pytest.raises(CommandArgumentError):
        script.emit("NEW_UNSTEADY_SOLVER_SURFACE_PROBE", value, "MACH", 1, 0, 0, 0)
    assert not script.render().strip()


@pytest.mark.parametrize(
    "path", ["../escape", "/absolute", "C:relative", "C:/absolute", "folder/", "NUL", "con.txt"]
)
def test_p0420_parked_inputs_stay_in_point_folder(path):
    script = Script("26.124")
    with pytest.raises(CommandArgumentError):
        script.park_input_file(path, "data")
    assert not script.pending_input_files


def test_p0420_surface_probe_refuses_unknown_frame():
    script = Script("26.124")
    with pytest.raises(ScriptReferenceError):
        script.emit("NEW_UNSTEADY_SOLVER_SURFACE_PROBE", "probe", "MACH", 7, 0, 0, 0)
    assert not script.render().strip()


@pytest.mark.parametrize("plane", [0, 4])
def test_p0420_mirror_plane_closed_set(plane):
    script = Script("26.124")
    with pytest.raises(CommandArgumentError):
        script.emit("SURFACE_MIRROR", 1, 1, plane, "FALSE", "FALSE")
    assert not script.render().strip()


def test_p0420_boolean_unite_all_has_no_body_payload():
    script = Script("25.000")
    script.emit("BOOLEAN_UNITE_GEOMETRY", bodies=-1, openvsp_path="openvsp")
    assert script.render().strip().splitlines() == [
        "BOOLEAN_UNITE_GEOMETRY",
        "BODIES -1",
        "OPENVSP_PATH openvsp",
    ]


def test_p0420_optional_inline_gap_is_refused():
    script = Script("26.124")
    with pytest.raises(CommandArgumentError):
        script.emit("NEW_CCS_WING_CONTROL_SURFACE", "flap", 0, 1, 0, 1, 0, 10, 0, axis="X")


@pytest.mark.parametrize("mode,folder", [("VTK", None), ("DISABLE", "surfaces")])
def test_p0420_sweeper_folder_matches_export_mode(mode, folder):
    script = Script("26.100")
    args = dict(
        angle_of_attack="ENABLE",
        side_slip_angle="DISABLE",
        velocity="DISABLE",
        angle_of_attack_start=0,
        angle_of_attack_stop=2,
        angle_of_attack_delta=1,
        side_slip_angle_start=0,
        side_slip_angle_stop=0,
        side_slip_angle_delta=1,
        export_surface_data_per_step=mode,
        clear_solution_after_each_run="DISABLE",
        reference_velocity_equals_freestream="DISABLE",
        append_to_existing_sweep="DISABLE",
        file="sweep.txt",
    )
    if folder is not None:
        args["export_folder"] = folder
    with pytest.raises(CommandArgumentError):
        script.emit("EXECUTE_SOLVER_SWEEPER", **args)


def test_p0420_physics_presence_keywords_can_be_omitted():
    script = Script("25.000")
    script.emit("PHYSICS")
    assert "PHYSICS\nEND" in script.render()


def test_p0420_carried_actions_use_atomic_file_conflict_checks():
    carried = Script("26.124")
    helpers.unsteady_action(
        carried,
        name="counter",
        kind="SCRIPT",
        filename="actions/count.txt",
        action_script="PRINT step",
    )
    target = Script("26.124")
    target.park_input_file("actions/COUNT.txt", "input data")
    before = target.render()
    with pytest.raises(CommandArgumentError, match="conflicts"):
        target.carry_unsteady_actions(carried.unsteady_actions, carried.pending_action_scripts)
    assert target.unsteady_actions == ()
    assert target.pending_action_scripts == {}
    assert target.render() == before
    clean = Script("26.124")
    clean.carry_unsteady_actions(carried.unsteady_actions, carried.pending_action_scripts)
    assert clean.unsteady_actions == carried.unsteady_actions
    assert clean.pending_action_scripts == carried.pending_action_scripts
    assert "SET_NEW_UNSTEADY_SOLVER_ACTION" not in clean.render()


def test_p0420_deferred_vorticity_does_not_bypass_an_already_completed_solve():
    script = Script("26.124")
    script.emit("START_SOLVER")
    before = script.render()
    with pytest.raises(ScriptOrderError, match="precede"):
        script.emit_deferred_vorticity_before_solve()
    assert script.render() == before


@pytest.mark.parametrize("index", [-1, 0, 1, 7])
def test_p0420_volume_section_cannot_cite_an_uncreated_index(index):
    with pytest.raises(ScriptReferenceError, match="volume.section"):
        Script("26.124").emit("DELETE_VOLUME_SECTION", index)


def test_p0420_volume_section_inventory_follows_deletion_and_clear():
    script = Script("26.124")
    script.declare_existing(volume_sections=3)
    script.emit("DELETE_VOLUME_SECTION", 2)
    assert script.volume_sections == 2
    with pytest.raises(ScriptReferenceError, match="volume section"):
        script.emit("DELETE_VOLUME_SECTION", 3)
    script.emit("DELETE_VOLUME_SECTION", 2)
    assert script.volume_sections == 1
    script.emit("DELETE_ALL_VOLUME_SECTIONS")
    assert script.volume_sections == 0
    with pytest.raises(ScriptReferenceError, match="volume section"):
        script.emit("DELETE_VOLUME_SECTION", 1)


@pytest.mark.parametrize("build", ["26.122", "26.123"])
def test_p0420_later_documented_proximal_all_boundaries_form(build):
    """The samples in both editions, pp.342-343, retain the count -1 form."""
    script = Script(build)
    script.emit("SOLVER_PROXIMAL_BOUNDARIES", -1)
    assert "SOLVER_PROXIMAL_BOUNDARIES -1" in script.render()


def test_p0420_solver_minimum_cp_is_accepted_between_initialization_and_start_only():
    """PFS-2003.07: the measured window, the init phase, with the evidence cited in the record.

    On 26.124 and 26.125 the command issued after INITIALIZE_SOLVER and before START_SOLVER
    gave the exported coefficients of the early setting; the database keeps it in the init
    phase, which accepts exactly that order and refuses the command once the solver started.
    """
    import pytest

    from pyflightstream.commands import CommandRegistry, Phase
    from pyflightstream.script import ScriptOrderError

    entry = CommandRegistry.load().commands["SOLVER_MINIMUM_CP"]
    assert entry.phase is Phase.INIT
    for build in ("26.124", "26.125"):
        script = Script(build)
        script.emit(
            "INITIALIZE_SOLVER",
            solver_model="INCOMPRESSIBLE",
            surfaces=-1,
            wake_termination_x="DEFAULT",
            symmetry="NONE",
        )
        script.emit("SOLVER_MINIMUM_CP", 0.0)
        script.emit("START_SOLVER")
        assert script.render().index("SOLVER_MINIMUM_CP 0.0") < script.render().index(
            "START_SOLVER"
        )
        with pytest.raises(ScriptOrderError, match="exec phase"):
            script.emit("SOLVER_MINIMUM_CP", -5.0)
    assert "READ AFTER INITIALIZATION" in entry.notes and "8.2e-7" in entry.notes


@pytest.mark.requirement("FR-05")
def test_f5_0304_fr05_no_mutable_builder_state_is_shared_between_builders():
    """FR-05: entities, phase, motion ledger and every container belong to one builder."""
    first = Script(version="26.120")
    second = Script(version="26.120")
    shared = [
        name
        for name, value in vars(first).items()
        if isinstance(value, (list, dict, set)) or hasattr(value, "__dict__")
        if value is vars(second).get(name) and value is not None and not callable(value)
    ]
    # The command registry is read-only and loaded once; nothing else may be shared.
    assert set(shared) <= {"_registry", "_view", "version"}, shared
    assert first.entities is not second.entities
    assert first._motion_ledger is not second._motion_ledger
    solo = Script(version="26.120")
    solo.emit("NEW_SIMULATION")
    solo.emit("START_SOLVER")
    first.emit("NEW_SIMULATION")
    second.emit("NEW_SIMULATION")
    second.emit("START_SOLVER")
    first.emit("START_SOLVER")
    assert first.render() == solo.render()


_F5_INIT = {"solver_model": "INCOMPRESSIBLE", "surfaces": -1, "wake_termination_x": "DEFAULT"}


class TestDirectInitializationAndScriptGuards:
    """F5-1314: the direct emission is held to what the helper enforces."""

    @staticmethod
    def test_f1467_copies_are_present_exactly_for_periodic():
        script = Script("26.124")
        with pytest.raises(CommandArgumentError, match="symmetry_copies"):
            script.emit("INITIALIZE_SOLVER", **_F5_INIT, symmetry="PERIODIC")
        with pytest.raises(CommandArgumentError, match="symmetry_copies"):
            script.emit("INITIALIZE_SOLVER", **_F5_INIT, symmetry="NONE", symmetry_copies=3)
        assert script.render().strip() == ""
        script.emit("INITIALIZE_SOLVER", **_F5_INIT, symmetry="PERIODIC", symmetry_copies=3)
        assert script.periodic_copies == 3

    @staticmethod
    @pytest.mark.parametrize("copies", [0, -2])
    def test_f269_a_non_positive_copy_count_is_refused(copies):
        script = Script("26.124")
        with pytest.raises(CommandArgumentError, match="positive count"):
            script.emit(
                "INITIALIZE_SOLVER", **_F5_INIT, symmetry="PERIODIC", symmetry_copies=copies
            )

    @staticmethod
    @pytest.mark.parametrize("token", ["nan", "inf", "somewhere"])
    def test_f267_wake_termination_is_default_or_a_finite_number(token):
        script = Script("26.124")
        init = {**_F5_INIT, "wake_termination_x": token}
        with pytest.raises(CommandArgumentError, match="wake_termination_x"):
            script.emit("INITIALIZE_SOLVER", **init, symmetry="NONE")
        script.emit(
            "INITIALIZE_SOLVER", **{**_F5_INIT, "wake_termination_x": "-1.5"}, symmetry="NONE"
        )

    @staticmethod
    def test_f1468_surface_toggle_rows_are_checked_like_references():
        script = Script("26.124")
        script.declare_existing(boundaries=2)
        init = {**_F5_INIT, "surfaces": 1, "symmetry": "NONE"}
        for row in ("9,ENABLE", "ghost,ENABLE", "1,MAYBE", "-1,ENABLE", "1"):
            with pytest.raises((CommandArgumentError, ScriptReferenceError)):
                script.emit("INITIALIZE_SOLVER", **init, surface_toggles=[row])
        assert script.render().strip() == ""
        script.emit("INITIALIZE_SOLVER", **init, surface_toggles=["2, enable"])
        assert "2,ENABLE" in script.render()

    @staticmethod
    def test_f844_a_declared_volume_section_blocks_a_model_replacement():
        script = Script("26.124")
        script.declare_existing(volume_sections=1)
        with pytest.raises(CommandArgumentError, match="cannot replace a model"):
            script.emit("NEW_SIMULATION")

    @staticmethod
    def test_f270_raw_text_that_sets_the_unit_leaves_no_known_unit():
        script = Script("26.124")
        script.emit("SET_SIMULATION_LENGTH_UNITS", "MILLIMETER")
        script.raw("PRINT harmless")
        assert script.simulation_length_unit == "MILLIMETER"
        script.raw("SET_SIMULATION_LENGTH_UNITS INCH")
        assert script.simulation_length_unit is None

    @staticmethod
    def test_f1470_a_pathlike_renders_as_its_path_not_its_repr():
        class Located:
            def __fspath__(self) -> str:
                return "C:/runs/wing.fsm"

            def __str__(self) -> str:
                return "<Located wing>"

        script = Script("26.124")
        script.emit("OPEN", Located())
        assert "C:/runs/wing.fsm" in script.render()
        assert "<Located" not in script.render()

    @staticmethod
    def test_f1469_a_freestream_form_refuses_the_arguments_of_another():
        script = Script("26.124")
        with pytest.raises(CommandArgumentError, match="does not take"):
            script.emit("SET_FREESTREAM", "CONSTANT", frame=1, axis="X", angular_velocity=2.0)
        assert script.render().strip() == ""
        script.emit("SET_FREESTREAM", "ROTATION", frame=1, axis="X", angular_velocity=2.0)

    @staticmethod
    def test_f718_a_line_break_in_a_relaxed_te_field_is_refused():
        from pyflightstream.script._relaxed_te import RelaxedTrailingEdge

        with pytest.raises(CommandArgumentError, match="line break"):
            RelaxedTrailingEdge(("0.5" + chr(10) + "START_SOLVER", "0", "1"))

    @staticmethod
    def test_f271_f272_a_set_selection_is_written_in_a_fixed_order():
        def written(selection) -> list[str]:
            script = Script("26.124")
            script.declare_existing(boundaries={"root": 1, "tip": 2, "mid": 3, "aft": 4})
            helpers.solver_settings(script, vorticity_drag_boundaries=selection)
            helpers.start_solver(script)
            return script.render().splitlines()

        assert "1,2,3" in written({3, 1, 2})
        # Indices first, ascending, then labels alphabetically: 4, then root (1), then tip (2).
        assert "4,1,2" in written(frozenset({"tip", "root", 4}))
        # A sequence keeps the order the caller wrote.
        assert "3,1,2" in written((3, 1, 2))

    @staticmethod
    def test_f845_the_settings_preflight_refuses_incidence_under_periodic_symmetry():
        script = Script("26.124")
        helpers.initialize_solver(script, symmetry="PERIODIC", periodic_copies=3)
        before = script.render()
        with pytest.raises(CommandArgumentError, match="PERIODIC refuses"):
            helpers.solver_settings(script, mode="STEADY", aoa=5.0)
        assert script.render() == before

    @staticmethod
    def test_x_f_0179_the_periodic_refusal_cites_what_the_solver_does_with_incidence():
        """X-F-0179 (L4, 26.124 and 26.125): the refusal stays and states the measurement."""
        script = Script("26.124")
        helpers.initialize_solver(script, symmetry="PERIODIC", periodic_copies=3)
        with pytest.raises(CommandArgumentError) as refusal:
            helpers.solver_settings(script, mode="STEADY", aoa=5.0)
        message = str(refusal.value)
        assert "sideslip is silently reset to 0" in message
        assert "angle of attack is accepted" in message


class TestSelectionTokensAndExportRegister:
    """F5-1314: PFS-2130.052 and PFS-2130.054."""

    @staticmethod
    @pytest.mark.parametrize("word", ["all", "ALL", "All"])
    def test_pfs2130_052_all_is_read_in_any_case(word):
        script = Script("26.124")
        script.declare_existing(boundaries=2)
        helpers.initialize_solver(script, surfaces=word)
        helpers.solver_settings(script, vorticity_drag_boundaries=word)
        helpers.start_solver(script)
        lines = script.render().splitlines()
        assert "SET_VORTICITY_DRAG_BOUNDARIES -1" in lines
        assert "SURFACES -1" in lines

    @staticmethod
    def test_pfs2130_054_every_export_command_meets_the_one_register():
        script = Script("26.124")
        helpers.initialize_solver(script, symmetry="NONE")
        script.emit("SWEEPER_EXPORT_SPREADSHEET", "a.csv")
        with pytest.raises(CommandArgumentError, match="already exports"):
            script.emit("SWEEPER_EXPORT_SPREADSHEET", "A.csv")
        script2 = Script("26.124")
        helpers.initialize_solver(script2, symmetry="NONE")
        helpers.start_solver(script2)
        helpers.export_results(script2, spreadsheet="r.csv")
        with pytest.raises(CommandArgumentError, match="already exports"):
            helpers.export_results(script2, tecplot="R.csv")


class TestAirfoilSeparationByBuild:
    """PFS-2119.053: the airfoil separation model follows the build's grammar."""

    @staticmethod
    def test_26125_writes_leading_edge_type_and_refuses_the_old_field():
        from pyflightstream.script.solver_setup import AirfoilSeparation

        script = Script("26.125")
        script.declare_existing(boundaries=2)
        helpers.solver_settings(
            script,
            airfoil_separation=[
                AirfoilSeparation(name="W", leading_edge_type="SHARP", boundaries=[1])
            ],
        )
        assert "CREATE_AIRFOIL_SEPARATION W 1 SHARP" in script.render().splitlines()
        for model in (
            AirfoilSeparation(name="W", boundaries=[1]),
            AirfoilSeparation(name="W", valarezo_criterion=True, boundaries=[1]),
        ):
            fresh = Script("26.125")
            fresh.declare_existing(boundaries=2)
            with pytest.raises(CommandArgumentError, match="leading_edge_type"):
                helpers.solver_settings(fresh, airfoil_separation=[model])
            assert fresh.render().strip() == ""

    @staticmethod
    def test_26124_keeps_valarezo_and_refuses_leading_edge_type():
        from pyflightstream.script.solver_setup import AirfoilSeparation

        script = Script("26.124")
        script.declare_existing(boundaries=2)
        helpers.solver_settings(
            script,
            airfoil_separation=[
                AirfoilSeparation(name="W", valarezo_criterion=True, boundaries=[1])
            ],
        )
        assert "CREATE_AIRFOIL_SEPARATION W 1 ENABLE" in script.render().splitlines()
        fresh = Script("26.124")
        fresh.declare_existing(boundaries=2)
        with pytest.raises(CommandArgumentError, match="does not take"):
            helpers.solver_settings(
                fresh,
                airfoil_separation=[
                    AirfoilSeparation(name="W", leading_edge_type="SHARP", boundaries=[1])
                ],
            )


def test_fr2308_a_second_input_to_one_destination_with_other_bytes_is_refused():
    script = Script("26.124")
    script.park_input_file("data/a.txt", "one")
    script.park_input_file("DATA/A.txt", "one")
    with pytest.raises(CommandArgumentError, match="collides"):
        script.park_input_file("data/a.txt", "two")
    assert list(script.pending_input_files.values()) == ["one"]


# --- P0430 F5-1920: refusals that escaped as raw exceptions or misdescribed their cause.


def test_p0430_f1478_an_int_past_the_double_range_is_refused_not_overflowed():
    """``float(10**400)`` raised OverflowError; an int is an accepted FLOAT value."""
    script = Script("26.124")
    with pytest.raises(CommandArgumentError, match="range of a double"):
        script.emit("SOLVER_SET_CONVERGENCE", 10**400)


def test_p0430_f1479_a_float_list_element_past_the_double_range_is_refused():
    script = Script("26.124")
    with pytest.raises(CommandArgumentError, match="range of a double"):
        script.emit("SWEEPER_SET_AOA_SWEEP", "CUSTOM", [1.0, 10**400], "aoa.txt")


def test_p0430_f1904_a_trailing_break_is_described_as_an_empty_line():
    """render joins with a newline: the break adds a blank line, nothing merges."""
    script = Script("26.120")
    with pytest.raises(ScriptLineBreakError) as caught:
        script.emit("IMPORT", "METER", "STL", "wing.stl\n")
    message = str(caught.value)
    assert "empty line" in message, message
    assert "appended to this line" not in message, message


def test_p0430_x_f1236_a_payload_lines_string_scalar_must_be_one_token():
    """A name with a space shifted the solver's token slots on a payload-lines command."""
    script = Script("26.124")
    with pytest.raises(CommandArgumentError, match="one nonempty token"):
        script.emit("CREATE_STRATFORD_BULK_SEPARATION", "a b", 1, [1])


@pytest.mark.parametrize(
    ("command", "args", "expected"),
    [
        (
            "FREE_SURFACE_WAVE_PROFILE_EXPORT",
            ("XZ", 0.17, "wave.txt"),
            "FREE_SURFACE_WAVE_PROFILE_EXPORT XZ 0.17\nwave.txt",
        ),
        (
            "DETECT_LEADING_EDGE_WAKES_BY_SURFACE",
            ([2, 6],),
            "DETECT_LEADING_EDGE_WAKES_BY_SURFACE 2 6",
        ),
        (
            "DETECT_LEADING_EDGE_WAKES_BY_SURFACE",
            ([-1],),
            "DETECT_LEADING_EDGE_WAKES_BY_SURFACE -1",
        ),
        ("SET_FLUID", ("WATER-LIQUID-PURE",), "SET_FLUID WATER-LIQUID-PURE"),
        (
            "IMPORT_TRIP_EDGES_FROM_FILE",
            (0.002, "CORNERS", "edges.dat"),
            "IMPORT_TRIP_EDGES_FROM_FILE 0.002 CORNERS\nedges.dat",
        ),
        ("ADD_USER_NOTE", ("check mesh settings",), "ADD_USER_NOTE\ncheck mesh settings"),
        ("IMPORT_USER_NOTE", ("case.txt",), "IMPORT_USER_NOTE\ncase.txt"),
        ("USER_NOTES_APPEND_TO_OUTPUT", ("DISABLE",), "USER_NOTES_APPEND_TO_OUTPUT DISABLE"),
        ("DELETE_USER_NOTE", (), "DELETE_USER_NOTE"),
    ],
)
def test_p0590_new_commands(command, args, expected):
    """FSM-27.060 pp.331, 340-342 and 391. A note or file occupies its own line."""
    script = Script("27.060")
    script.emit(command, *args)
    assert script.render().rstrip("\n") == expected
    if command == "FREE_SURFACE_WAVE_PROFILE_EXPORT":
        older = Script("26.127")
        older.emit(command, *args)
        assert older.render() == script.render()
    else:
        with pytest.raises(CommandNotInVersionError):
            Script("26.127").emit(command, *args)


@pytest.mark.parametrize(
    ("command", "old", "extra", "head"),
    [
        (
            "CREATE_AXIAL_VORTEX_SEPARATION",
            ("Body", 2, 1, "Y", 0.45, "DISABLE"),
            "ENABLE",
            "Body 2 1 Y 0.45 DISABLE",
        ),
        ("CREATE_STRATFORD_BULK_SEPARATION", ("Body", 2), -0.36, "Body 2"),
    ],
)
def test_p0590_separation(command, old, extra, head):
    """FSM-26.127 p.354 and FSM-27.060 p.356. Keep the boundary list on its own line."""
    previous = Script("26.127")
    previous.emit(command, *old, [2, 6])
    assert previous.render() == f"{command} {head}\n2,6\n\n"
    current = Script("27.060")
    current.emit(command, *old, extra, [2, 6])
    assert current.render() == f"{command} {head} {extra}\n2,6\n\n"


@pytest.mark.parametrize(
    ("command", "args", "expected"),
    [
        (
            "CREATE_FREE_SURFACE_TFI_MESH",
            (1.0, 0.0, 4.0, 3.0, 8, 5, "DISABLE"),
            "1.0 0.0 4.0 3.0 8 5 DISABLE",
        ),
        (
            "CAD_CREATE_IMPORT_CURVE_TXT",
            ("METER", "2D", 1, "XY", 2, "a.txt"),
            "METER 2D 1 XY 2\na.txt",
        ),
        (
            "CAD_CREATE_IMPORT_CURVE_TXT",
            ("METER", "2D", 1, "XY", "a.txt"),
            "METER 2D 1 XY -1\na.txt",
        ),
        ("CAD_CREATE_CROSS_SECTION", (1, "XY", 0.0, 2, 0, "MESH"), "1 XY 0.0 2 0 MESH"),
        (
            "CREATE_NEW_6DOF_EXTERNAL_FORCE",
            (1, 1.0, 2.0, 3.0, 0.0, 1.0, 4.0, 5.0, 6.0, 2, 1),
            "1 1.0 2.0 3.0 0.0 1.0 4.0 5.0 6.0 2 1",
        ),
        ("NEW_OFF_BODY_STREAMLINE", (1, 2.0, 3.0, 4.0, "UPSTREAM"), "1 2.0 3.0 4.0 UPSTREAM"),
        (
            "NEW_STREAMLINE_DISTRIBUTION",
            (1, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8),
            "1 2.0 3.0 4.0 5.0 6.0 7.0 8",
        ),
        ("SET_SCENE_COLORMAP_TYPE", ("FREE_SURFACE", "TURBO"), "FREE_SURFACE TURBO"),
        ("SET_SCENE_COLORMAP_SIZE", ("FREE_SURFACE", 200, 10), "FREE_SURFACE 200 10"),
        ("SET_SCENE_COLORMAP_POSITION", ("FREE_SURFACE", 20, 10), "FREE_SURFACE 20 10"),
        (
            "SET_SCENE_COLORMAP_SHADING",
            ("FREE_SURFACE", "ENABLE", "DISABLE"),
            "FREE_SURFACE ENABLE DISABLE",
        ),
        ("SET_SCENE_COLORMAP_CUSTOM_MODE", ("FREE_SURFACE", "ENABLE"), "FREE_SURFACE ENABLE"),
        (
            "SET_SCENE_COLORMAP_CUSTOM_RANGE",
            ("FREE_SURFACE", "ABOVE_MAX", 2.0, 1.0),
            "FREE_SURFACE ABOVE_MAX 2.0 1.0",
        ),
        ("CREATE_AIRFOIL_SEPARATION", ("Wing", -1, "LOW_SWEEP"), "Wing -1 LOW_SWEEP"),
        ("CREATE_AIRFOIL_SEPARATION", ("Wing", -1, "HIGH_SWEEP"), "Wing -1 HIGH_SWEEP"),
    ],
)
@pytest.mark.parametrize("build", ["26.127", "27.060"])
def test_p0590_edition_signatures(build, command, args, expected):
    """FSM-26.127 pp.299-301, 338, 346-347, 353, 363-364, 380 and FSM-27.060 two pages later."""
    script = Script(build)
    script.allow_broken(command, reason="Inspect the documented form offline")
    script.declare_existing(frames=1, motions=1)
    script.emit(command, *args)
    assert script.render().strip() == f"{command} {expected}"


@pytest.mark.parametrize(
    ("command", "args", "expected"),
    [
        (
            "CAD_CREATE_AUTO_CROSS_SECTIONS",
            (1, "X", 6, 2, 1, 1.0, "NONE", "MESH"),
            "1 X 6 2 1 1.0 NONE MESH",
        ),
        ("NEW_OFF_BODY_STREAMTUBE", (1, 1, 0.5, 0.0, 0.0, 0.1, 3, 6), "1 1 0.5 0.0 0.0 0.1 3 6"),
        ("EXPORT_BL_VELOCITY_PROFILE", (1, 0.1, 0.0, 0.3, "wall.txt"), "1 0.1 0.0 0.3\nwall.txt"),
    ],
)
def test_p0590_forms26127_selectors_and_profile(command, args, expected):
    """FSM-26.127 pp.300-301, 380 and 383. The profile path stays on its own line."""
    script = Script("26.127")
    script.allow_broken(command, reason="Inspect the documented form offline")
    script.emit(command, *args)
    assert script.render().strip() == f"{command} {expected}"


@pytest.mark.parametrize(
    ("command", "args"),
    [
        ("CAD_CREATE_CROSS_SECTION", (1, "XY", 0.0, 1, 0, "BODY")),
        ("CAD_CREATE_AUTO_CROSS_SECTIONS", (1, "X", 6, 2, 1, 1.0, "NONE", "BODY")),
        ("SET_SCENE_COLORMAP_TYPE", ("SECONDARY", "TURBO")),
        ("NEW_OFF_BODY_STREAMLINE", (1, 0.0, 0.0, 0.0, "ENABLE")),
        ("NEW_STREAMLINE_DISTRIBUTION", (1, 0.0, 0.1, 0.2, 1.0, 0.1, 0.2, 1)),
    ],
)
def test_p0590_forms26127_refuses_invalid_choices(command, args):
    script = Script("26.127")
    script.allow_broken(command, reason="Check argument validation offline")
    with pytest.raises(CommandArgumentError):
        script.emit(command, *args)
