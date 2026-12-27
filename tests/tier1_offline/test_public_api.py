"""Tier 1: the public module list, affirmed (D3, scipy _public_api model).

Pipeline role: quality gate on the package's import surface. The list
below is the affirmative declaration of every public module: a module
is public because it appears here, deprecated because the ledger of
:mod:`pyflightstream._deprecations` records it, or private because its
name starts with an underscore. A newly added module that fits none of
the three fails the classification test, so the public surface only
grows by conscious decision (and, after the v0.3 surface freeze, by a
new release's decision). Lazy loading is deliberately not part of this
adoption (D3 resolution: it waits for heavy extras).
"""

from __future__ import annotations

import html
import importlib
import pkgutil
import re
import warnings
from pathlib import Path

import pyflightstream
from pyflightstream._deprecations import DEPRECATED_MODULES

#: The affirmed public import surface of the package. Order: sorted.
#: Every entry is a documented module a user may import directly; the
#: cli modules are listed public because the console entry points bind
#: to their dotted names.
PUBLIC_MODULES = [
    "pyflightstream.cases",
    # 0.32.0 preparation (P0): a contract module, its body filled by its work package.
    "pyflightstream.cases.acoustics",
    # 0.32.0 preparation (P0): a contract module, its body filled by its work package.
    "pyflightstream.cases.blade_order",
    "pyflightstream.cases.ccs_fuselage",
    # 0.32.0 preparation (P0): a contract module, its body filled by its work package.
    "pyflightstream.cases.ccs_revolution",
    # 0.32.0 preparation (P0): a contract module, its body filled by its work package.
    "pyflightstream.cases.ccs_wing",
    # 0.31.0 (P0310-CAL-SCHEMA): the quasi-steady wheel's correction choice and
    # its calibration file. PUBLIC deliberately: a user writing or checking a
    # calibration reads it with `read_calibration` here.
    "pyflightstream.cases.corrections",
    "pyflightstream.cases.farfield_inputs",
    "pyflightstream.cases.field_coverage",
    "pyflightstream.cases.freestream",
    "pyflightstream.cases.fsi_workspace",
    "pyflightstream.cases.matrix",
    # 0.34.0 (AD-16): a model module cut out of the root, which re-exports its names.
    "pyflightstream.cases.mesh",
    # 0.34.0 (AD-16): a model module cut out of the root, which re-exports its names.
    "pyflightstream.cases.naming",
    "pyflightstream.cases.ports",
    # 0.34.0 (AD-16): a model module cut out of the root, which re-exports its names.
    "pyflightstream.cases.pproc",
    # 0.30.0: the quasi-steady rotor's arithmetic, clocking and 1P reduced
    # frequency. PUBLIC deliberately: a user checking a blade's k by hand, or the
    # clockings of a wheel, calls it.
    "pyflightstream.cases.qsteady",
    # 0.34.0 (AD-16): a model module cut out of the root, which re-exports its names.
    "pyflightstream.cases.reference_blocks",
    # 0.34.0 (AD-16): a model module cut out of the root, which re-exports its names.
    # Restart wire types are a public import surface, separate from averaging windows.
    "pyflightstream.cases.selection",
    # 0.34.0 (AD-16): a model module cut out of the root, which re-exports its names.
    "pyflightstream.cases.settings",
    # 0.32.0 preparation (P0): a contract module, its body filled by its work package.
    "pyflightstream.cases.setup_surfaces",
    # The 6DOF input model; this checks public names rather than motion behavior.
    "pyflightstream.cases.sixdof",
    # 0.24.0: the one resolver of an unsteady row's averaging window. PUBLIC
    # deliberately: a post-processing choice needs no new run, so a user who
    # recomputes a window off a recorded plan calls `averaging_steps` here.
    "pyflightstream.cases.windows",
    "pyflightstream.cases.workflows",
    "pyflightstream.commands",
    "pyflightstream.exceptions",
    "pyflightstream.extras",
    # plane_lift is affirmed through the facade and trefftz __all__.
    "pyflightstream.farfield",
    "pyflightstream.farfield.balances",
    "pyflightstream.farfield.fields",
    "pyflightstream.farfield.quadrature",
    "pyflightstream.farfield.rotor_sections",
    "pyflightstream.farfield.trefftz",
    "pyflightstream.farfield.wake_sheets",
    "pyflightstream.fsi",
    "pyflightstream.fsi.beam",
    "pyflightstream.fsi.calibration",
    "pyflightstream.fsi.centrifugal",
    "pyflightstream.fsi.cli",
    "pyflightstream.fsi.config",
    "pyflightstream.fsi.driver",
    "pyflightstream.fsi.errors",
    "pyflightstream.fsi.external",
    "pyflightstream.fsi.kinematics",
    "pyflightstream.fsi.loads",
    # 0.28.0 (G41): the versioned materials database and the solid-section
    # calculator that turns a blade's geometry into its structural
    # distributions. PUBLIC deliberately, and NOT extra-gated: both need
    # numpy only, so a blade's properties can be generated on a base
    # install; the beam that consumes them is what needs `[fsi]`.
    "pyflightstream.fsi.materials",
    "pyflightstream.fsi.modal_interface",
    "pyflightstream.fsi.nodes",
    "pyflightstream.fsi.sections",
    "pyflightstream.fsi.state",
    # 0.30.0 (FSI-G): the fixed wing's structural solve, its own weight.
    "pyflightstream.fsi.wing",
    "pyflightstream.geometry",
    "pyflightstream.geometry.component",
    "pyflightstream.geometry.config",
    "pyflightstream.geometry.iges_profile",
    "pyflightstream.geometry.stages",
    "pyflightstream.options",
    "pyflightstream.overview",
    "pyflightstream.post",
    # 0.32.0 preparation (P0): a contract module, its body filled by its work package.
    "pyflightstream.post.acoustics",
    # 0.24.0: the one home of the frame conventions. PUBLIC deliberately: a
    # user checking which frame a published axis column is in, or turning a
    # vector of their own the way the polar does, calls `frame_rotations`.
    "pyflightstream.post.axes",
    "pyflightstream.post.boundary_layer",
    # 0.31.0 (P0310-ROUTE2): the quasi-steady wheel's corrected products and
    # diagnostic. PUBLIC deliberately: `sector_offset_calibration` is what a user
    # calls to build a route 2 file from her recorded runs.
    "pyflightstream.post.corrections",
    "pyflightstream.post.custom_polar",
    # 0.24.0: the evaluator of a pproc `[equations]` table. PUBLIC deliberately:
    # `resolve_symbol` IS the rule by which a symbol finds its column, the
    # generated guide and the workspace page both state it, and a user asking
    # why `CL` read `CL_WING` is who calls it.
    "pyflightstream.post.diagnostics",
    # 0.32.0 preparation (P0): a contract module, its body filled by its work package.
    "pyflightstream.post.disc_maps",
    "pyflightstream.post.equations",
    # FarLayout, recorded_layout and derived_layout are public layout readers.
    "pyflightstream.post.farfield_fields",
    "pyflightstream.post.farfield_products",
    # v0.23.0 item 11: the generated pproc guides. PUBLIC deliberately: a
    # user who wants the variable reference and the equation guide beside
    # her pproc is who calls it. It lives in `post` and not in `workspace`
    # because it documents the pproc spec AND the products, and the layer
    # test refused the other placement -- deferring an import to call time
    # does not change its direction.
    "pyflightstream.post.field_frames",
    # 0.33.0 (AD-11): the input glossary, cut out of post.guides, which
    # re-exports every public name of it at its 0.32.0 path.
    "pyflightstream.post.glossary",
    "pyflightstream.post.guides",
    # 0.31.0 (P0310-HARMONICS): the per-station harmonic product. PUBLIC
    # deliberately: its least-squares fit is what a user checks a station of
    # the product against, on samples of her own.
    "pyflightstream.post.harmonics",
    # 0.32.0 preparation (P0): a contract module, its body filled by its work package.
    "pyflightstream.post.inflow_tools",
    # 0.33.0 (AD-11): the input template, cut out of post.guides, which
    # re-exports every public name of it at its 0.32.0 path.
    "pyflightstream.post.input_template",
    # 0.33.0 (AD-13, WP5): the product families cut out of post.products, which
    # re-exports every name of their __all__ at its 0.32.0 path; with polar,
    # rotor_table and unsteady_polar below.
    "pyflightstream.post.point_tables",
    "pyflightstream.post.polar",
    "pyflightstream.post.probe_fields",
    "pyflightstream.post.products",
    "pyflightstream.post.provenance",
    # 0.30.0: the quasi-steady rotor's clockings and average tables. PUBLIC
    # deliberately: its readers of a point's record are what a user re-posting a
    # wheel by hand calls.
    "pyflightstream.post.qsteady",
    # 0.32.0 preparation (P0): a contract module, its body filled by its work package.
    "pyflightstream.post.qsteady_noise",
    "pyflightstream.post.reductions",
    "pyflightstream.post.rotor_section_frames",
    "pyflightstream.post.rotor_sections_products",
    "pyflightstream.post.rotor_sections_surface",
    "pyflightstream.post.rotor_table",
    "pyflightstream.post.section_distributions",
    "pyflightstream.post.series",
    "pyflightstream.post.settings_table",
    "pyflightstream.post.streamlines",
    "pyflightstream.post.superfile",
    # G25 of 0.28.0: the surface averaged by the package over a window of per-step
    # exports. PUBLIC deliberately: the average a campaign writes is one a user can
    # take of per-step exports of her own, with the writer every Tecplot uses.
    "pyflightstream.post.surfaces",
    "pyflightstream.post.unsteady",
    "pyflightstream.post.unsteady_polar",
    "pyflightstream.post.writers",
    "pyflightstream.probes",
    "pyflightstream.probes.errors",
    "pyflightstream.probes.geometry",
    "pyflightstream.probes.lattice",
    "pyflightstream.probes.layouts",
    "pyflightstream.probes.planar",
    "pyflightstream.qa",
    "pyflightstream.qa.cli",
    "pyflightstream.qa.compat",
    "pyflightstream.qa.cost",
    "pyflightstream.qa.drift",
    "pyflightstream.qa.errors",
    "pyflightstream.qa.geometry",
    # PFS-2031.17: the driver that reads the physics cases out of a
    # campaign workspace, the library half of `pyfs-qa physics`.
    "pyflightstream.qa.matrix",
    "pyflightstream.qa.physics",
    "pyflightstream.qa.probes",
    "pyflightstream.qa.reports",
    "pyflightstream.qa.specs",
    "pyflightstream.reference",
    "pyflightstream.results",
    "pyflightstream.results.conditions",
    # 0.33.0 (AD-11): the four modules cut out of the results root (core,
    # exports, loads, log), which re-exports every public name of them at
    # its 0.32.0 path.
    "pyflightstream.results.core",
    "pyflightstream.results.exports",
    "pyflightstream.results.loads",
    "pyflightstream.results.log",
    # G45 of 0.28.0: the surface solution read from the solver's VTK and written
    # as Tecplot. PUBLIC deliberately: the translation a campaign runs on every
    # point is one a user can run on a VTK of her own, and the time-averaged
    # surface is written by the same writer.
    "pyflightstream.results.native_surface",
    # 0.33.0 (AD-10, P0330-WP2): the sectional loads parser moved here from
    # fsi.loads, which re-exports it; PUBLIC because the export conversion
    # table names this module as the parser's home.
    "pyflightstream.results.sectional_loads",
    "pyflightstream.results.surface",
    "pyflightstream.results.tables",
    "pyflightstream.results.wake",
    "pyflightstream.run",
    "pyflightstream.run.cli",
    # FR-99 at 0.18.0. PUBLIC deliberately: the collect stage is a thing a
    # user drives, from `pyfs-matrix collect` or from a cron that imports
    # `collect_once` and schedules its own polling, which is half the point
    # of one-shot being the primitive.
    "pyflightstream.run.collect",
    "pyflightstream.run.geom_cli",
    "pyflightstream.run.matrix",
    # 0.58.0 (PFS-2260): the pyfs-mesh console script; PUBLIC as run.geom_cli is.
    "pyflightstream.run.mesh_cli",
    # 0.32.0 preparation (P0): a contract module, its body filled by its work package.
    "pyflightstream.run.records",
    # 0.21.0: the renaming command's module. PUBLIC deliberately, for the same
    # reason as the collect stage: `rename_workspace` is a thing a user drives,
    # from `pyfs-matrix rename` or from a script that moves several workspaces.
    "pyflightstream.script",
    "pyflightstream.script.entities",
    "pyflightstream.script.helpers",
    "pyflightstream.script.motion",
    "pyflightstream.script.rotor_vocabulary",
    "pyflightstream.script.solver_setup",
    "pyflightstream.script.toggles",
    "pyflightstream.support",
    "pyflightstream.testing",
    "pyflightstream.utils",
    "pyflightstream.utils.cli",
    "pyflightstream.utils.database",
    "pyflightstream.utils.errors",
    "pyflightstream.utils.manual",
    "pyflightstream.versions",
    "pyflightstream.workspace",
    # 0.34.0 (FR-347): the actuator-disc profiles behind `pyfs-workspace profile`.
    # PUBLIC deliberately, as `fields` is: a script builds and scales a profile.
    "pyflightstream.workspace.actuator_profiles",
    # 0.33.0 (AD-11): the build registry, cut out of workspace.inputs, which
    # re-exports every public name of it at its 0.32.0 path.
    "pyflightstream.workspace.builds",
    "pyflightstream.workspace.cli",
    "pyflightstream.workspace.collapse_te",
    # 0.35.0 (FR-398): the per-machine cost file `plan --cost` reads; PUBLIC
    # deliberately, a script reads a cost file with `read_cost_file`.
    "pyflightstream.workspace.costs",
    "pyflightstream.workspace.excel",
    "pyflightstream.workspace.excel_bridge",
    "pyflightstream.workspace.excel_file",
    "pyflightstream.workspace.excel_sync",
    # 0.31.0 (G3): the field operations behind `pyfs-workspace field` (mirror,
    # move, subtract, time mean) that build a custom free-stream file. PUBLIC
    # deliberately: a script composes them on fields it already holds, the
    # same reason `storage` is public.
    "pyflightstream.workspace.fields",
    "pyflightstream.workspace.flight_condition",
    "pyflightstream.workspace.fsi_external_setup",
    "pyflightstream.workspace.fsi_setup",
    # 0.57.0 (item 3, PFS-2211.01): generate, check, mesh and identify, behind `geometry generate`,
    # `check`, `mesh-generated` and `identify`.
    "pyflightstream.workspace.geometry_pipeline",
    # 0.33.0 (AD-11): the HPC profile, cut out of workspace.inputs, which
    # re-exports every public name of it at its 0.32.0 path.
    "pyflightstream.workspace.hpc",
    # 0.56.0 (PFS-2192): the hub rings around blade roots on the OBJ.
    "pyflightstream.workspace.hub_rings",
    # 0.56.0 (PFS-2198, PFS-2199): the IGES grid and converter behind `geometry iges-grid`
    # and `geometry iges-convert`; PUBLIC as collapse_te is, a script grids a configuration.
    "pyflightstream.workspace.iges_convert",
    "pyflightstream.workspace.iges_grid",
    "pyflightstream.workspace.inputs",
    # 0.35.0 (FR-388): the ledger, the Python mirror of the query verbs.
    "pyflightstream.workspace.ledger",
    "pyflightstream.workspace.manifest",
    "pyflightstream.workspace.matrix",
    "pyflightstream.workspace.migrate",
    # 0.56.0 (PFS-2193): the morphing chain on the OBJ.
    "pyflightstream.workspace.morph",
    "pyflightstream.workspace.naming",
    # 0.57.0 (PFS-2223): the propeller slicer behind `geometry prop-slice`.
    "pyflightstream.workspace.prop_slice",
    "pyflightstream.workspace.record_document",
    # v0.23.0 item 14: the migration that moves a workspace's polar products
    # from the numbered group suffix onto the group's own name. PUBLIC
    # deliberately: a user holding products from an earlier release is who
    # runs it, and a migration nobody can reach is a migration that does not
    # happen. Its changelog entry is in the [Unreleased] breaking section.
    # PFS-2025.20: the trailing-edge extraction. Public deliberately, and
    # NOT in EXTRA_GATED_MODULES: after the trimesh promotion it must
    # import on a base install with no extras, which is the whole point
    # of the promotion and what PFS-2025.20.03 measures.
    # 0.33.0 (AD-11): the rule on empty entity selections, cut out of
    # workspace.inputs, which re-exports every public name of it.
    "pyflightstream.workspace.repitch",
    # 0.57.0 (PFS-2222): the uniform mesh scale behind `geometry scale`.
    "pyflightstream.workspace.scale",
    "pyflightstream.workspace.selections",
    "pyflightstream.workspace.setup_inspection",
    "pyflightstream.workspace.setup_standards",
    # 0.33.0 (AD-11): the geometry sidecars, cut out of workspace.inputs,
    # which re-exports every public name of them at their 0.32.0 path.
    "pyflightstream.workspace.sidecars",
    "pyflightstream.workspace.sixdof_setup",
    # 0.30.0: the four `pyfs-matrix` storage commands (space-in-use,
    # free-space, delete-sims, sync). PUBLIC deliberately: it is the home of
    # the storage/sync functions a script calls directly, the same reason
    # `matrix` and `excel_sync` are public.
    "pyflightstream.workspace.storage",
    "pyflightstream.workspace.structural_programs",
    "pyflightstream.workspace.trailing_edges",
    "pyflightstream.workspace.wake_edges",
]

DEPRECATED_MODULE_NAMES = {entry.module for entry in DEPRECATED_MODULES}

#: Modules an optional extra legitimately gates at import time: these
#: alone may refuse to import, and only with the didactic message
#: naming the install remedy. Everything else in PUBLIC_MODULES must
#: import unconditionally on a base install; in particular the
#: exception catalog and the whole workspace/script/results core.
EXTRA_GATED_MODULES = {
    "pyflightstream.fsi.beam",  # PyNite at import, didactic re-raise
    "pyflightstream.fsi.centrifugal",  # imports beam
    "pyflightstream.fsi.driver",  # imports beam
    "pyflightstream.fsi.cli",  # imports driver
    "pyflightstream.fsi.wing",  # imports beam
}


def _discovered_modules() -> list[str]:
    """Walk the installed package and list every module.

    walk_packages imports subpackages to iterate them, which fires the
    deprecation shims' import warning; silenced here because listing is
    not use.
    """
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        return sorted(
            info.name for info in pkgutil.walk_packages(pyflightstream.__path__, "pyflightstream.")
        )


def _is_private(name: str) -> bool:
    # AD-20: workspace._matrix_binding and workspace._matrix_phases implement
    # the public workspace.matrix facade without adding a public module.
    # AD-23: post._products_campaign holds private campaign phases and their context.
    # FR-408: cases._sweep_names is private matrix sweep construction and name validation.
    # QV1: run._cli_query_point, workspace._query_files/_query_logs/_query_point
    # are deliberately private, including their shared warning grouping.
    # QV2 (FR-388/390/391): run._cli_query_history, workspace._ledger_api,
    # workspace._ledger_history and workspace._script_comparison are deliberately
    # private implementations; workspace.ledger is their public query surface.
    return any(part.startswith("_") for part in name.split(".")[1:])


# Existing exports covered by generated API reference, without an authored guide
# mention. Keep this explicit: a new export must earn a guide or a reviewed entry.
WORKSPACE_REFERENCE_ONLY = {
    "ADDITIONAL_DIR",
    "ADDITIONAL_MANIFEST",
    "ADDITIONAL_MANIFEST_SCHEMA",
    "ARCHIVE_DIR",
    "ARCHIVE_STAMP",
    "AdditionalRecord",
    "BrokenCommandRecord",
    "EXECUTABLES_FILE",
    "ExecutorRecord",
    "ExtractionStatus",
    "GEOMETRIES_README",
    "INPUT_KINDS",
    "KIND_LETTERS",
    "KNOWN_MANIFEST_SCHEMAS",
    "MANIFEST_SCHEMA",
    "MATRIX_FOLDERS",
    "NamingTemplate",
    "NamingTemplateError",
    "PointName",
    "PointXyz",
    "PprocArtifact",
    "REFERENCE_POINTS_FILE",
    "ReferencePoints",
    "RegisteredBuild",
    "RotorReference",
    "SIM_DATAPOINTS_DIR",
    "SOURCE_VERSION_REQUIRED_SINCE",
    "STEM_REGISTERED_KINDS",
    "SetupArtifact",
    "check_reference_point_names",
    "check_unique_stems",
    "collection_name",
    "datapoint_name_of",
    "expand_group",
    "find_matrix",
    "matrix_by_stem",
    "missing_log_warning",
    "post_diagnostics",
    "post_stages",
    "register_input_guide",
    "register_post_diagnostics",
    "register_post_stage",
    "selected_sims",
    "write_input_guides",
}


def test_p0460_workspace_exports_are_documented_or_allowlisted():
    from pyflightstream import workspace

    docs = Path(__file__).resolve().parents[2] / "docs"
    prose = "\n".join(
        html.unescape(path.read_text(encoding="utf-8")) for path in docs.rglob("*.md")
    )
    prose = re.sub(r"<!--.*?-->", "", prose, flags=re.DOTALL)
    words = set(re.findall(r"[A-Za-z_][A-Za-z_0-9]*", prose))
    exports = set(workspace.__all__)
    assert not WORKSPACE_REFERENCE_ONLY - exports, "remove stale allowlist entries"
    assert not exports - words - WORKSPACE_REFERENCE_ONLY


def test_p0580_the_mesh_frame_record_reader_is_not_public():
    """ARCH-A2: read_mesh_frame_record serves the run stage; it is on no public path."""
    from pyflightstream import workspace
    from pyflightstream.workspace import inputs, sidecars

    assert not hasattr(workspace, "read_mesh_frame_record")
    assert "read_mesh_frame_record" not in inputs.__all__
    assert "read_mesh_frame_record" not in sidecars.__all__


def test_p0460_boundary_marking_has_experimental_python_guidance():
    docs = Path(__file__).resolve().parents[2] / "docs" / "mesh-inputs.md"
    text = docs.read_text(encoding="utf-8")
    heading = "## Boundary marking from Python"
    assert heading in text
    section = text.split(heading, 1)[1].split("\n## ", 1)[0]
    assert "**Experimental**" in section
    for name in (
        "BoundaryMarkingError",
        "BoundaryMarkingPlan",
        "apply_mark_boundaries",
        "plan_mark_boundaries",
        "refuse_mark_boundaries",
    ):
        assert re.search(rf"`{name}(?:`|\()", section)


def test_every_module_is_classified():
    """Public, deprecated, or underscored: a fourth state does not exist."""
    unclassified = [
        name
        for name in _discovered_modules()
        if name not in PUBLIC_MODULES
        and name not in DEPRECATED_MODULE_NAMES
        and not _is_private(name)
    ]
    assert not unclassified, (
        f"modules {unclassified} are neither in the affirmed PUBLIC_MODULES "
        "list, nor in the deprecation ledger, nor underscore-private. "
        "Classify each one deliberately: add it to PUBLIC_MODULES (a public "
        "surface change, changelog entry required) or rename it with a "
        "leading underscore."
    )


def test_the_affirmed_list_matches_reality():
    """Every affirmed public module exists; the list never goes stale."""
    discovered = set(_discovered_modules())
    ghosts = [name for name in PUBLIC_MODULES if name not in discovered]
    assert not ghosts, (
        f"PUBLIC_MODULES lists {ghosts} but the package does not provide "
        "them; removing a public module is a breaking surface change that "
        "updates this list, the changelog, and the docs together (NFR-11)."
    )
    assert PUBLIC_MODULES == sorted(PUBLIC_MODULES), (
        "keep PUBLIC_MODULES sorted; the list is read as an inventory"
    )


def test_deprecated_modules_stay_out_of_the_public_list():
    overlap = DEPRECATED_MODULE_NAMES.intersection(PUBLIC_MODULES)
    assert not overlap, (
        f"{sorted(overlap)} are in both PUBLIC_MODULES and the deprecation "
        "ledger; a deprecated module is documented by the ledger alone."
    )


def test_public_modules_import_and_carry_a_docstring():
    """The affirmed surface imports cleanly and is didactically documented.

    Only the modules in EXTRA_GATED_MODULES may refuse the import, and
    only with the documented didactic message naming the install
    remedy; a core module refusing to import is a defect, whatever the
    message says (the architect finding of 2026-07-23: a wrong install
    remedy for a core need is worse than no message).
    """
    for name in PUBLIC_MODULES:
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", DeprecationWarning)
                module = importlib.import_module(name)
        except ImportError as error:
            assert name in EXTRA_GATED_MODULES, (
                f"core module {name} must import on a base install but raised: {error}"
            )
            assert "pip install" in str(error), (
                f"{name} failed to import without naming its install remedy: {error}"
            )
            continue
        assert module.__doc__ and module.__doc__.strip(), (
            f"public module {name} has no docstring; the didactic policy "
            "requires the module top-docstring to state its pipeline role."
        )


def test_p0580_propeller_spinner_is_public():
    """P0580-G17-SPIN-API: the spinner builder is reached through the public Propeller."""
    from pyflightstream.geometry import Propeller

    assert callable(Propeller.spinner)
    assert Propeller.spinner.__doc__ and "periodicity" in Propeller.spinner.__doc__
