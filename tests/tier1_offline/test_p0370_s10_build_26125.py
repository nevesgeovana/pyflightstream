"""Tier 1: FlightStream 26.125 is a supported build (FR-423).

The version registry knows it, every command of the database carries a 26.125
row read from its manual (FSM-26.125) or a documented reason for none, the
thirteen commands the edition adds are entered and reachable, and the emitter
writes each request in the form 26.125 documents while every 26.124 script
stays as it was.
"""

from __future__ import annotations

import dataclasses
import warnings

import pytest

from pyflightstream._errors import PyflightstreamWarning
from pyflightstream.cases import (
    MeshImport,
    SolverSettings,
)
from pyflightstream.cases.pproc import FORCE_PLOT_PARAMETERS
from pyflightstream.cases.workflows import build_script
from pyflightstream.commands import CommandNotInVersionError, CommandRegistry, Status
from pyflightstream.qa.specs import PROBE_SPECS
from pyflightstream.script import CommandArgumentError, Script, helpers
from pyflightstream.support import minimal_workflow, version_support
from pyflightstream.versions import known_versions, manual_editions, resolve
from tests.tier1_offline.test_workflows import steady_case, unsteady_case

#: Twelve of the thirteen commands FSM-26.125 is the first edition to document; the
#: thirteenth, SET_DIRECT_AEROELASTIC_MESH_MORPHING, is item S6's.
NEW_IN_26125 = (
    "ASSIGN_SELECTED_CURVES_TO_CCS_FUSELAGE",
    "ASSIGN_SELECTED_CURVES_TO_CCS_REVOLVE_BODY",
    "ASSIGN_SELECTED_CURVES_TO_CCS_WING",
    "CREATE_FREE_SURFACE_TFI_MESH",
    "DELETE_FREE_SURFACE",
    "DISABLE_SOLVER_TIME_AVERAGING",
    "ENABLE_SOLVER_TIME_AVERAGING",
    "FREE_SURFACE_EXPORT_TYPE",
    "RESET_SOLVER_SWEEPER",
    "SET_AEROELASTIC_CONVERGENCE_THRESHOLD",
    "SET_CCS_TE_BLEND_LENGTH",
    "STABILITY_TOOLBOX_ANGLE_INCREMENT",
)

#: The compat report of the 26.125 probe campaign (2026-10-05).
CAMPAIGN = "reports/compat/CMP-26125_2026-10-05_probe-campaign.yaml"


def test_p0420_g52_profile_receipt_preparation_preserves_product_hold(tmp_path):
    from pyflightstream.cases.pproc import ProductsSpec
    from pyflightstream.qa.probes import generate_probe_script, unattended_profile_spec

    spec = unattended_profile_spec((0.25, 0.4, 0.03))
    # P0450-G52: the committed receipt closes the unmeasured 26.125 path.
    with pytest.raises(CommandArgumentError, match="CMP-26125_2026-10-16_bl-profile"):
        generate_probe_script(spec, "26.125", tmp_path, fsm=tmp_path / "solved.fsm")
    with pytest.raises(CommandArgumentError, match="RPT-027"):
        generate_probe_script(PROBE_SPECS["EXPORT_BL_VELOCITY_PROFILE"], "26.122", tmp_path)
    assert spec.timeout_s == 120.0
    assert "EXPORT_BL_VELOCITY_PROFILE" in PROBE_SPECS
    with pytest.raises(ValueError, match="unattended"):
        ProductsSpec(boundary_layer_velocity_profile=True)


@pytest.mark.requirement("FR-49")
def test_p0590_integ_profile_hold_records_unprobed_and_continues(tmp_path):
    """An offline campaign accounts for the modal export and still runs PRINT."""
    from pyflightstream.qa import ProbeOutcome, probe_version
    from tests.tier1_offline.test_qa_probes import FakeFlightStream

    export = "EXPORT_BL_VELOCITY_PROFILE"
    delete = "DELETE_BL_VELOCITY_PROFILE"
    run = probe_version(
        "26.125", workroot=tmp_path, executor=FakeFlightStream(), commands=[export, delete, "PRINT"]
    )
    results = {result.command: result for result in run.results}
    for command in (export, delete):
        assert results[command].outcome is ProbeOutcome.UNPROBED
        assert "CMP-26125_2026-10-16_bl-profile" in results[command].detail
        assert results[command].script_sha256 is None
    assert results["PRINT"].outcome is ProbeOutcome.VERIFIED


def test_p0420_g52_profile_effect_requires_nonempty_output(tmp_path):
    from types import SimpleNamespace

    from pyflightstream.qa.probes import unattended_profile_spec

    spec = unattended_profile_spec((0.25, 0.4, 0.03))
    artifacts = SimpleNamespace(workdir=tmp_path)
    assert spec.assert_effect(artifacts) is False
    (tmp_path / "profile.txt").write_text("", encoding="utf-8")
    assert spec.assert_effect(artifacts) is False
    (tmp_path / "profile.txt").write_text(
        "synthetic output, not a solver format fixture", encoding="utf-8"
    )
    assert spec.assert_effect(artifacts) is True
    assert "not yet accepted" in spec.observe(artifacts)


#: The commands FSM-26.125 stops printing, absent on 26.125. The wake-termination
#: detection is no longer one of them: the L4 licensed run (PFS-2131.001) had 26.125
#: accept it, so its row is entered.
DROPPED_BY_26125 = (
    "AUTO_DETECT_BASE_REGIONS",
    "AUTO_DETECT_TRAILING_EDGES",
    "SOLVER_TIME_AVERAGING",
)


def _raw_mesh_auto(tmp_path):
    """A raw mesh whose sidecar asks for every automatic detection."""
    return steady_case().model_copy(
        update={
            "geometry": str(tmp_path / "wing.obj"),
            "mesh_import": MeshImport(units="METER"),
            "inventory": ("Wing", "Base"),
            "inventory_source": "sidecar",
        }
    )


def _lines(case, build: str) -> list[str]:
    script = Script(build)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        build_script(case, script)
    return script.render().splitlines()


@pytest.mark.requirement("FR-423")
def test_the_registry_knows_26125_with_its_printed_release_and_build():
    """P0370-S10-REGISTRY (FR-423): 26.125 follows 26.124, build 10052026, printing 2612."""
    version = resolve("26.125")
    # It was last until 26.126 was registered after it (FR-3402); the order it entered holds.
    canonicals = [known.canonical for known in known_versions()]
    assert canonicals[canonicals.index("26.124") + 1] == "26.125"
    assert (version.build, version.prints, version.alias) == ("10052026", "2612", "26.12")
    assert version.inherits_base is False
    assert manual_editions()["26.125"].startswith("FSM-26.125")


@pytest.mark.requirement("FR-423")
def test_every_command_carries_a_26125_row_or_a_documented_absence():
    """P0370-S10-STATUSES (FR-423): 381 rows including S6; absences are accounted for.

    380 documented rows, including the direct morphing command item S6
    enters, and the removed row of
    the renamed SET_OUTFLOW_TRAILING_EDGES. Every command without a row is one
    FSM-26.125 stopped printing, named in the edition's registration, or one
    neither FSM-26.124 nor FSM-26.125 prints and 26.124 does not answer either.
    """
    registry = CommandRegistry.load()
    rows = {
        name: e.versions["26.125"]
        for name, e in registry.commands.items()
        if "26.125" in e.versions
    }
    # 381 since item S6 entered SET_DIRECT_AEROELASTIC_MESH_MORPHING with its 26.125
    # row; the probe campaign of 2026-10-05 moved 141 to verified and 2 to broken, and the
    # second gap-probes round of 2026-10-12 (RPT-166, CMP-26125_2026-10-12_gap-probes) moved
    # 44 more to verified, 3 more to broken and 3 more to removed (the FSI executable and
    # structural-nodes motion commands and the off-body streamline length).
    assert len(rows) == 382
    counts = {status: 0 for status in Status}
    for row in rows.values():
        counts[row.status] += 1
    # CMP-26125_2026-10-16_free-surface-precondition-reanalysis withdraws one
    # broken judgement: the aborted probe did not establish its precondition.
    # GOAL-033:G52 records the measured profile modal as broken on this build.
    # P0460-INT: EV promotes seven documented rows with the accepted measurements
    # in reports/compat/CMP-26125_2026-10-26_marking.yaml (PFS-2149.01 / PFS-2175).
    # FR-3350: CMP-26125_2026-10-12_pfs2135-items adds five measured motion rows.
    # PFS-2187.04: CMP-26125_2026-11-05_export-surface verifies EXPORT_SURFACE_MESH (198).
    assert (counts[Status.VERIFIED], counts[Status.BROKEN], counts[Status.REMOVED]) == (198, 5, 4)
    assert counts[Status.DOCUMENTED] == 175
    assert rows["SET_DIRECT_AEROELASTIC_MESH_MORPHING"].status is Status.DOCUMENTED
    assert rows["SET_OUTFLOW_TRAILING_EDGES"].status is Status.REMOVED
    edition = manual_editions()["26.125"]
    for name in DROPPED_BY_26125:
        assert name not in rows and name in edition, name
    for name, entry in registry.commands.items():
        if name in rows or name in DROPPED_BY_26125:
            continue
        row = entry.versions.get("26.124")
        assert row is None or row.status is Status.REMOVED, name


@pytest.mark.requirement("FR-423")
def test_the_new_commands_are_entered_on_26125_alone_with_a_probe_each():
    """P0370-S10-NEW-COMMANDS (FR-423): one entry, one FSM-26.125 page, one probe spec each."""
    registry = CommandRegistry.load()
    for name in NEW_IN_26125:
        entry = registry.commands[name]
        # 26.126 carries every 26.125 row (FR-3402) and 26.127 every 26.126 row
        # (FR-3406); no build before 26.125 gains one.
        assert set(entry.versions) == {"26.125", "26.126", "26.127", "27.060"}, name
        row = entry.versions["26.125"]
        assert row.status is Status.DOCUMENTED or row.report.endswith(CAMPAIGN), name
        assert entry.manual_ref.startswith("FSM-26.125 p."), name
        assert name in PROBE_SPECS, name
    with pytest.raises(CommandNotInVersionError):
        Script("26.124").emit("RESET_SOLVER_SWEEPER")


@pytest.mark.requirement("FR-423")
def test_every_boundary_detection_takes_the_form_each_build_documents():
    """P0370-S10-DETECTION (FR-423): AUTO_DETECT on 26.124, the by-surface form on 26.125.

    Trailing edges on 26.125 list the declared boundaries (a count beside their indices): the
    solver marked zero edges with ``SURFACES -1`` (sweep-1), so an undeclared inventory is
    refused and the base regions keep their -1 form. The wake-termination nodes take the
    same automatic command on both builds (PFS-2131.001: 26.125 accepts it, and both builds
    then give the same lift; the -1 form marked no node).
    """
    old, new = Script("26.124"), Script("26.125")
    with pytest.raises(CommandArgumentError, match="declared boundary inventory"):
        helpers.detect_every_boundary(Script("26.125"), "trailing_edges")
    new.declare_existing(boundaries=2)
    for kind in ("trailing_edges", "base_regions", "wake_termination_nodes"):
        helpers.detect_every_boundary(old, kind)
        helpers.detect_every_boundary(new, kind)
    # PFS-2131.001 (L4): both builds emit the same wake-termination command.
    assert old.render().splitlines() == [
        "AUTO_DETECT_TRAILING_EDGES",
        "AUTO_DETECT_BASE_REGIONS",
        "AUTO_DETECT_WAKE_TERMINATION_NODES",
    ]
    assert new.render().splitlines() == [
        "DETECT_TRAILING_EDGES_BY_SURFACE",
        "SURFACES 2",
        "1,2",
        "",
        "DETECT_BASE_REGIONS_BY_SURFACE -1",
        "AUTO_DETECT_WAKE_TERMINATION_NODES",
    ]


@pytest.mark.requirement("FR-423")
def test_the_minimal_workflow_builds_on_26125_and_names_no_missing_link():
    """P0370-S10-DETECTION (FR-423): the support ladder sees the 26.125 detection form."""
    text = minimal_workflow("26.125").render()
    assert "DETECT_TRAILING_EDGES_BY_SURFACE\nSURFACES 1\n1" in text
    assert version_support("26.125").workflow_missing == ()
    assert "AUTO_DETECT_TRAILING_EDGES" in minimal_workflow("26.124").render()


@pytest.mark.requirement("FR-423")
def test_the_wake_edge_import_writes_edge_type_one_on_26125_and_the_unit_on_26124():
    """P0370-S10-WAKE-TOKEN (FR-423): FSM-26.125 p.329 names the third token EDGE_TYPE."""
    points = [(1.0, -3.75, 0.0), (1.0, -3.25, 0.0)]
    rendered = {}
    for build in ("26.124", "26.125"):
        script = Script(build)
        script.emit("SET_SIMULATION_LENGTH_UNITS", "METER")
        helpers.mark_wake_edges(
            script,
            edge_type="STANDARD",
            tolerance=0.0001,
            units="METER",
            node_file="wing.wake_nodes.txt",
            midpoints=points,
        )
        rendered[build] = script.render().splitlines()[1]
    assert rendered["26.124"] == "IMPORT_WAKE_EDGES_FROM_FILE STANDARD 0.0001 METER"
    assert rendered["26.125"] == "IMPORT_WAKE_EDGES_FROM_FILE STANDARD 0.0001 1"


@pytest.mark.requirement("FR-423")
@pytest.mark.parametrize(
    "command",
    [
        "CAD_CREATE_INITIALIZE",
        "CAD_CREATE_IMPORT_CURVE_CCS",
        "CAD_CREATE_CURVE_SELECT",
        "CCS_WING_MESH_SUBDIVISIONS",
        "SET_CCS_TE_BLEND_LENGTH",
    ],
)
def test_p0420_p2_1a_ccs_probe_assigns_each_selected_loft(command, tmp_path):
    """Every 26.125 loft follows a fresh curve assignment in the generated probe."""
    from pyflightstream.qa.probes import generate_probe_script
    from pyflightstream.qa.specs import PROBE_SPECS

    lines = generate_probe_script(PROBE_SPECS[command], "26.125", tmp_path).render().splitlines()
    assigned = False
    lofts = 0
    for line in lines:
        if line.startswith("CAD_CREATE_CURVE_SELECT"):
            assigned = False
        if line == "ASSIGN_SELECTED_CURVES_TO_CCS_WING":
            assigned = True
        if line.startswith("CAD_CREATE_WING_MESH_FROM_CCS"):
            assert assigned, command
            lofts += 1
    assert lofts > 0


def test_the_ccs_curve_assignment_is_written_where_the_build_carries_it():
    """P0370-S10-CCS-ASSIGN (FR-423): one line per component on 26.125, none on 26.124."""
    for kind, command in (
        ("wing", "ASSIGN_SELECTED_CURVES_TO_CCS_WING"),
        ("fuselage", "ASSIGN_SELECTED_CURVES_TO_CCS_FUSELAGE"),
        ("revolution", "ASSIGN_SELECTED_CURVES_TO_CCS_REVOLVE_BODY"),
    ):
        old, new = Script("26.124"), Script("26.125")
        assert helpers.assign_selected_ccs_curves(old, kind) is None
        assert helpers.assign_selected_ccs_curves(new, kind) == command
        assert old.render().strip() == "" and new.render().strip() == command


#: FR-3407: each CCS export and the curve assignment that must precede it. On
#: 2026-10-30 the vendor's export sequence ran on 26.127 with its two models: after
#: CAD_CREATE_CURVE_SELECT -1 and the assignment the file is written, and without the
#: assignment the script runs on and no file appears
#: (reports/compat/CMP-26127_2026-10-30_vendor-ccs-export.md). The builds that get the
#: step are the ones whose database carries the assignment command, verified by the
#: probe campaigns of 26.125, 26.126 and 26.127.
CCS_EXPORTS = {
    "EXPORT_WING_CCS_FILE": "ASSIGN_SELECTED_CURVES_TO_CCS_WING",
    "EXPORT_FUSELAGE_CCS_FILE": "ASSIGN_SELECTED_CURVES_TO_CCS_FUSELAGE",
}


@pytest.mark.requirement("FR-3407")
@pytest.mark.parametrize("build", ["26.126", "26.127"])
@pytest.mark.parametrize("export", sorted(CCS_EXPORTS))
def test_p0520_a_ccs_export_follows_the_select_and_assign_step(build, export, tmp_path):
    """FR-3407: the export's script selects every curve, assigns them to the component and
    only then exports, on both builds the vendor's sequence applies to.

    Control: 26.124, whose database carries no assignment command, writes none.
    """
    from pyflightstream.qa.probes import generate_probe_script

    lines = generate_probe_script(PROBE_SPECS[export], build, tmp_path).render().splitlines()
    select = lines.index("CAD_CREATE_CURVE_SELECT -1")
    assign = lines.index(CCS_EXPORTS[export])
    written = next(i for i, line in enumerate(lines) if line.startswith(export))
    assert select < assign < written, (build, export)
    (tmp_path / "old").mkdir()
    old = generate_probe_script(PROBE_SPECS[export], "26.124", tmp_path / "old")
    assert CCS_EXPORTS[export] not in old.render().splitlines()


@pytest.mark.requirement("FR-3407")
def test_p0520_the_ccs_case_emitters_assign_on_26127():
    """FR-3407: the helper the CCS case emitters call writes the assignment on 26.127.

    Control: none on 26.124.
    """
    for kind, command in (
        ("wing", "ASSIGN_SELECTED_CURVES_TO_CCS_WING"),
        ("fuselage", "ASSIGN_SELECTED_CURVES_TO_CCS_FUSELAGE"),
        ("revolution", "ASSIGN_SELECTED_CURVES_TO_CCS_REVOLVE_BODY"),
    ):
        new, old = Script("26.127"), Script("26.124")
        assert helpers.assign_selected_ccs_curves(new, kind) == command
        assert new.render().strip() == command
        assert helpers.assign_selected_ccs_curves(old, kind) is None


@pytest.mark.requirement("FR-423")
def test_the_26125_setup_keys_write_their_lines_and_nothing_unstated():
    """P0370-S10-SETUP-KEYS (FR-423): each key reaches its command; unstated, no line moves."""
    plain = unsteady_case()
    stated = plain.model_copy(
        update={
            "solver": SolverSettings(
                solver_time_averaging=[2, 9], aeroelastic_convergence_threshold=1e-5
            )
        }
    )
    base, keyed = _lines(plain, "26.125"), _lines(stated, "26.125")
    added = [line for line in keyed if line not in base]
    assert added == [
        "ENABLE_SOLVER_TIME_AVERAGING 2 9",
        "SET_AEROELASTIC_CONVERGENCE_THRESHOLD 1e-05",
    ]
    assert len(keyed) == len(base) + 2
    # On 26.124 the stated keys have no recorded evidence: the build refuses them by
    # name instead of writing the lines, and the unstated case still builds.
    with pytest.raises(CommandNotInVersionError, match="ENABLE_SOLVER_TIME_AVERAGING"):
        _lines(stated, "26.124")
    assert not any("ENABLE_SOLVER_TIME_AVERAGING" in line for line in _lines(plain, "26.124"))


@pytest.mark.requirement("FR-423")
def test_the_solver_average_warns_where_no_run_verified_it_and_refuses_a_steady_row():
    """P0370-S10-SETUP-KEYS (FR-423): the hang of its predecessor is said, and steady refuses.

    The campaign verified the command on 26.125, so the build itself warns
    nothing; a database where its row is only documented warns.
    """
    with warnings.catch_warnings():
        warnings.simplefilter("error", PyflightstreamWarning)
        helpers.solver_time_averaging(Script("26.125"), (1, 3))
    database = CommandRegistry.load()
    entry = database.commands["ENABLE_SOLVER_TIME_AVERAGING"]
    documented = entry.versions["26.125"].model_copy(
        update={"status": Status.DOCUMENTED, "report": None}
    )
    unverified = dataclasses.replace(
        database,
        commands={
            **database.commands,
            entry.name: entry.model_copy(update={"versions": {"26.125": documented}}),
        },
    )
    script = Script("26.125", registry=unverified)
    with pytest.warns(PyflightstreamWarning, match="hung the 26.124 solver"):
        helpers.solver_time_averaging(script, (1, 3))
    from pyflightstream.script import CommandArgumentError

    with pytest.raises(CommandArgumentError, match="is not a window"):
        helpers.solver_time_averaging(Script("26.125"), (5, 3))
    steady = steady_case().model_copy(
        update={"solver": SolverSettings(solver_time_averaging=[1, 3])}
    )
    from pyflightstream.cases import CampaignConfigError

    with pytest.raises(CampaignConfigError, match="solver_time_averaging"):
        _lines(steady, "26.125")


@pytest.mark.requirement("FR-423")
def test_the_force_plot_takes_the_split_26125_names_and_the_two_it_ran():
    """P0370-S10-FORCE-PLOT (FR-423): CDP and CDV offered, CDI and CDO still accepted."""
    assert FORCE_PLOT_PARAMETERS["CDP"] == ("CDP", "COEFFICIENTS")
    assert FORCE_PLOT_PARAMETERS["CDV"] == ("CDV", "COEFFICIENTS")
    grammar = CommandRegistry.load().for_version("26.125")["UNSTEADY_SOLVER_NEW_FORCE_PLOT"]
    parameter = next(arg for arg in grammar.args if arg.name == "parameter")
    assert {"CDI", "CDO", "CDP", "CDV"} <= set(parameter.values)
    old = CommandRegistry.load().for_version("26.124")["UNSTEADY_SOLVER_NEW_FORCE_PLOT"]
    assert "CDP" not in next(arg for arg in old.args if arg.name == "parameter").values


@pytest.mark.requirement("FR-423")
def test_every_probe_specification_builds_its_script_on_26125(tmp_path):
    """P0370-S10-PROBE-SCRIPTS (FR-423): build or record the measured modal hold."""
    from pyflightstream.qa.probes import generate_probe_script

    fsm = tmp_path / "x.fsm"
    fsm.write_text("x", encoding="utf-8")
    view = CommandRegistry.load().for_version("26.125")
    built = 0
    for name, spec in sorted(PROBE_SPECS.items()):
        if name not in view:
            continue
        workdir = tmp_path / name
        workdir.mkdir()
        if name in {"EXPORT_BL_VELOCITY_PROFILE", "DELETE_BL_VELOCITY_PROFILE"}:
            with pytest.raises(CommandArgumentError, match="CMP-26125_2026-10-16_bl-profile"):
                generate_probe_script(spec, "26.125", workdir, fsm=fsm)
            continue
        text = generate_probe_script(spec, "26.125", workdir, fsm=fsm).render()
        # The wake-termination detection is accepted by 26.125 (PFS-2131.001).
        assert "AUTO_DETECT" not in text.replace("AUTO_DETECT_WAKE_TERMINATION_NODES", ""), name
        built += 1
    # PFS-2279: 378 catalog entries on 26.125, including the two held profile scripts.
    assert built == 376
