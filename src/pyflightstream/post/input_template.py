"""The input template, ``input_template.md``: one section per kind of input file.

Written at the ROOT of a workspace's ``inputs`` folder: one
section per kind of input file a user writes, the files of ``profiles/``
among them, each with a complete example to copy. Every example is a file the
package reads as it stands, which its test holds by writing each one where its
title says and reading it with the reader the run uses; the matrix's header is
the layout's registry, the values a comment lists are read from the registries
that check them, and every key of the glossary's tables is either stated by an
example or named on the page as left out, with the reason.

The sections are one data table, :data:`_TEMPLATE_SECTIONS`, in the page's
order; the page is rendered from it by :func:`input_template_markdown`.

Size exemption: one data table of complete example files, each a literal the suite reads back.
Its length is the examples' own text; a cut would part an example from its section.

Every public name is re-exported by :mod:`pyflightstream.post.guides`.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType

from pyflightstream._errors import InputArtifactError
from pyflightstream.cases import TEMPLATE_SETTINGS_LEFT_OUT as _SETTINGS_LEFT_OUT
from pyflightstream.cases.corrections import CALIBRATIONS_DIR
from pyflightstream.cases.workflows import FREESTREAM_DIR, FREESTREAM_FORMS
from pyflightstream.post._field_inputs import field_example, field_left_out
from pyflightstream.post._matrix_template import _matrix_after, _matrix_example
from pyflightstream.post._template_examples import (
    _ACTUATOR_PROFILE_EXAMPLE,
    _CALIBRATION_EXAMPLE,
    _DUCT_SIDECAR_EXAMPLE,
    _EXECUTABLES_EXAMPLE,
    _FREESTREAM_EXAMPLE,
    _HPC_EXAMPLE,
    _INVENTORY_EXAMPLE,
    _LOCAL_EXECUTABLES_EXAMPLE,
    _PPROC_EXAMPLE,
    _PROBE_SURVEY_EXAMPLE,
    _PROVENANCE_EXAMPLE,
    _RAW_MESH_SIDECAR_EXAMPLE,
    _REFERENCE_EXAMPLE,
    _REFERENCE_POINTS_EXAMPLE,
    _SETUP_EXAMPLE,
    _SURFACE_PROBE_EXAMPLE,
    _TRAILING_EDGE_POINTS_EXAMPLE,
    _filled,
    _in_words,
)
from pyflightstream.post.glossary import (
    ARTIFACT_HEADINGS,
    GENERATED_BANNER,
    INPUT_GLOSSARY_NAME,
    page_link,
    write_if_different,
)
from pyflightstream.workspace import REFERENCE_POINTS_FILE
from pyflightstream.workspace.fsi_setup import FSI_TEMPLATE
from pyflightstream.workspace.hpc import HPC_DIR
from pyflightstream.workspace.inputs import EXECUTABLES_FILE, LOCAL_EXECUTABLES_FILE
from pyflightstream.workspace.wake_edges import length_scale, node_file_units

__all__ = [
    "INPUT_TEMPLATE_NAME",
    "TemplateExample",
    "TemplateSection",
    "input_template_markdown",
    "write_input_template",
    "write_workspace_input_template",
]


# --- the input template, input_template.md (G47) --------------------

#: The input template's file name. It is written at the ROOT of a workspace's
#: ``inputs/`` folder, where the files whose format it shows live, and it links
#: the input glossary, which shares this inputs root.
INPUT_TEMPLATE_NAME = "input_template.md"

#: The glossary shares the template's inputs root.
_GLOSSARY_LINK = f"[`{INPUT_GLOSSARY_NAME}`]({INPUT_GLOSSARY_NAME})"


@dataclass(frozen=True)
class TemplateExample:
    """One example file of the input template.

    Attributes
    ----------
    path : str
        Where the file goes, relative to the workspace root; the example
        block's title, so a reader copies it there and the suite writes it
        there before reading it back.
    language : str
        The language of the block's fence: ``toml``, ``text`` or ``csv``.
    text : str
        The file, ending in a newline.
    note : str
        What to know about this file before copying it, above the block.
    """

    path: str
    language: str
    text: str
    note: str = ""


@dataclass(frozen=True)
class TemplateSection:
    """One kind of input file on the input template.

    Attributes
    ----------
    heading : str
        The section's heading; for the five artifacts the glossary covers, the
        glossary's own heading of that artifact.
    intro : str
        What the file is for and where it lives.
    examples : tuple of TemplateExample
        The files the section shows, each complete and valid as it stands.
    after : str
        What the examples do not say by themselves, below them.
    left_out : mapping
        By the glossary's heading of a table, each reason to the keys of that
        table the examples leave out; an empty tuple of keys stands for every
        key of the table. It is written on the page, and the template's test
        holds that every key of every table is shown or named here.
    pages : tuple of (str, str)
        The documentation pages the section links, as (name, title): ``docs/<name>.md``.
    """

    heading: str
    intro: str
    examples: tuple[TemplateExample, ...]
    after: str = ""
    left_out: Mapping[str, Mapping[str, tuple[str, ...]]] = MappingProxyType({})
    pages: tuple[tuple[str, str], ...] = ()


def _scaled_units() -> tuple[str, ...]:
    """Return the length units a points file may name: the recorded ones with a scale."""
    scaled = []
    for unit in node_file_units():
        try:
            length_scale(unit, "METER")
        except InputArtifactError:
            continue
        scaled.append(unit)
    return tuple(scaled)


#: The reason a key of a left-out table is left out: its table is, for the reason above.
_ABOVE = "the table is left out, for the reason above"


#: The reason a key of a table is left out of every example because the
#: example shows the table's other form, and the comment beside it shows this.
_IN_THE_COMMENT = "the other form, shown in the comment above its table"


_RUNTIME_KEYS = ("max_threads", "affinity", "parallel", "licence_seats", "ram_floor_gb")

#: The setup tables the input template's example leaves out, each with the
#: reason and its keys: the separation models, whose assignment is
#: scenario-specific, and the per-step actions of FR-319.
_SETUP_TABLES_LEFT_OUT: Mapping[str, Mapping[str, tuple[str, ...]]] = {
    "`[runtime]`": MappingProxyType({"machine launch resources": _RUNTIME_KEYS}),
    "`[bulk_separation]`": MappingProxyType(
        {
            "scenario-specific assignment; select surfaces explicitly": (
                "name",
                "separation_type",
                "diameter",
                "boundaries",
            )
        }
    ),
    "`[[airfoil_separation]]`": MappingProxyType(
        {
            "scenario-specific assignment; select surfaces explicitly": (
                "name",
                "valarezo_criterion",
                "leading_edge_type",
                "boundaries",
            )
        }
    ),
    "`[[axial_vortex_separation]]`": MappingProxyType(
        {
            "scenario-specific assignment; select surfaces explicitly": (
                "name",
                "diameter",
                "frame",
                "body_axis",
                "sharp_nose_vortices",
                "vortex_breakdown",
                "boundaries",
            )
        }
    ),
    "`[[cylindrical_bulk_separation]]`": MappingProxyType(
        {
            "scenario-specific assignment; select surfaces explicitly": (
                "name",
                "diameter",
                "boundaries",
            )
        }
    ),
    "`[[stratford_bulk_separation]]`": MappingProxyType(
        {
            "scenario-specific assignment; select surfaces explicitly": (
                "name",
                "pressure_coefficient",
                "boundaries",
            )
        }
    ),
    "`[[unsteady_solver_actions]]`": MappingProxyType(
        {"optional, a marching row's per-step actions": ("type", "name", "filename")}
    ),
}


#: The sections of the input template, in the page's order: one per kind of
#: input file a user writes. The five artifacts the input glossary covers are
#: headed as it heads them, so a reader moving between the two pages meets one
#: name for each. A data table, evaluated once, since every value it reads is
#: a registry fixed at import.
_TEMPLATE_SECTIONS: tuple[TemplateSection, ...] = (
    TemplateSection(
        heading="The existing beam configuration, `inputs/fsi/f001.toml`",
        intro=(
            "A row selects this structural input with `FSI: f001` in VAR_NAMES_VALUES. "
            "Calculated mode integrates homogeneous solid contours using the established "
            "material dataset; supplied mode accepts the complete config.blade distributions. "
            "Dimensionless calibration defaults to unity; an explicit matrix factor replaces "
            "the file factor once."
        ),
        examples=(TemplateExample("inputs/fsi/f001.toml", "toml", FSI_TEMPLATE),),
        after=(
            "The run stages and hashes effective config.json, fsi-provenance.json and the "
            "original input per point. The existing coupling executable, node map and "
            "section-load setup remain explicit. No new section or coupled-physics "
            "validation is implied. See docs/fsi-workspace.md."
        ),
        pages=(("fsi-workspace", "FSI workspace inputs"),),
    ),
    TemplateSection(
        heading="Optional matrix folder, `inputs/matrices/<name>.fs`",
        intro=(
            "The Excel workbook supports matrices at the workspace root or in this folder. "
            "Every MATRIX filename is unique across those locations; new Excel-authored "
            "files use this folder."
        ),
        examples=(
            TemplateExample(
                "inputs/matrices/excel_campaign.fs",
                "text",
                _matrix_example()
                .replace("1001", "8001")
                .replace("1002", "8002")
                .replace("1003", "8003"),
            ),
        ),
        after=(
            "The optional macro-free workbook uses Runs and an editable Dictionary. "
            "Read and Write each require Preview followed by Apply or Cancel; neither "
            "runs a solver. See docs/excel-matrices.md."
        ),
        pages=(("excel-matrices", "Optional Excel matrix workbook"),),
    ),
    TemplateSection(
        heading="Storage recipe, `inputs/management/m<id>.toml`",
        intro=(
            "Optional: what `pyfs-workspace free-space m001 --workspace . --apply` runs. "
            "Up to four tables, each a list of steps run in this order."
        ),
        examples=(
            TemplateExample(
                "inputs/management/m001.toml",
                "toml",
                (
                    "[[prune_step_exports]]\n"
                    'sims = "all"\n'
                    "# keep_last = 12  (or: delete_steps = [5, 9])\n"
                    "\n"
                    "[[compact_sims]]\n"
                    'sims = "all"\n'
                    'status = ["CONVERGED"]\n'
                    "\n"
                    "[[delete_extensions]]\n"
                    'extensions = [".vtk"]\n'
                    "\n"
                    "[[post_archives]]\n"
                    'action = "delete"\n'
                    "keep_latest = 1\n"
                ),
            ),
        ),
        after=(
            "`[[prune_step_exports]]` deletes the per-step exports of an unsteady point but the "
            "last step of each export (`keep_last = 12` keeps the last 12 steps, `delete_steps = "
            "[5, 9]` deletes steps 5 to 9 and keeps the rest, never both); a later `post` refuses "
            "a product that needs a deleted step and names it. `[[compact_sims]]` zips a converged"
            " simulation folder to `sims/sim_<id>.zip`, restored automatically the next time "
            "`post`, `collect` or a continuation reads it. `[[delete_extensions]]` deletes files "
            "of the named extension under `sims/`; `.fsm`, scripts and logs are never deleted "
            "regardless. `[[post_archives]]` compacts or deletes the "
            "`post/<matrix>/archive/<stamp>/` folders a superseded product left, keeping the "
            "newest `keep_latest` of each matrix regardless of age. See docs/storage-and-sync.md."
        ),
        pages=(("storage-and-sync", "Storage and sync"),),
    ),
    TemplateSection(
        heading=ARTIFACT_HEADINGS["matrix"],
        intro=(
            "What to run: one row per simulation, each naming its flight condition, "
            "its sweep, its geometry and, by id, the three artifacts below. The "
            "matrix lives in the workspace ROOT, beside `inputs/`, under a name "
            "of your own ending in `.fs`; `pyfs-matrix plan <file> --workspace .` "
            "checks it without running anything, and `pyfs-matrix run` runs it."
        ),
        examples=(TemplateExample("campaign.fs", "text", _matrix_example()),),
        after=_matrix_after(),
        left_out=MappingProxyType(
            {
                "The `FLIGHT_CONDITION` cell": MappingProxyType(
                    {"a closed vocabulary, on the flight-conditions page": ()}
                ),
                "The row keys, by run type": MappingProxyType(
                    {"the vocabulary of every run type, with the run types that read each": ()}
                ),
            }
        ),
        pages=(
            ("workspace-and-workflows", "The workspace and the workflow"),
            ("flight-conditions", "Flight conditions"),
        ),
    ),
    TemplateSection(
        heading=ARTIFACT_HEADINGS["setup"],
        intro=(
            "The solver settings of a condition, shared by every row whose `SET` "
            "names it. One file per setup in `inputs/setups/`, named by its id."
        ),
        examples=(TemplateExample("inputs/setups/s001.toml", "toml", _filled(_SETUP_EXAMPLE)),),
        after=(
            "A key the package keeps in the file and sends nowhere is warned "
            "about, naming the key and why, every time the setup is read; "
            '`recorded_only = ["my_setting"]` declares one of your own that way.'
        ),
        left_out=MappingProxyType(
            {
                "Solver settings": MappingProxyType(
                    {
                        "optional; unstated, each keeps the default INPUTS.md gives": (
                            _SETTINGS_LEFT_OUT
                        ),
                        "the direct form of the stabilization pair the example states": (
                            "solver_stabilization",
                        ),
                    }
                ),
                **_SETUP_TABLES_LEFT_OUT,
                "`[[actuator_operations]]`": MappingProxyType(
                    {
                        "explicit actions require actual saved or created actuator names": (
                            "op",
                            "actuator",
                            "name",
                        )
                    }
                ),
                "`[[base_region_operations]]`": MappingProxyType(
                    {
                        "explicit ordered actions depend on existing base-region state": (
                            "operation",
                            "boundary",
                            "index",
                            "model",
                            "cp",
                            "mesh",
                        )
                    }
                ),
                "`[base_region_operations.mesh]`": MappingProxyType(
                    {
                        "radial mesh parameters apply to a remesh action only": (
                            "inner_radius_m",
                            "radial_faces",
                            "growth_scheme",
                            "growth_rate",
                        )
                    }
                ),
                "The solver's own names, read as aliases": MappingProxyType(
                    {"the solver's own spellings of the settings; either is read": ()}
                ),
                "Recorded, and emitting nothing": MappingProxyType(
                    {"kept in the file and sent nowhere, each warned about": ()}
                ),
                "Tables and reserved keys": MappingProxyType(
                    {
                        "names keys of your own to keep and send nowhere, each warned about": (
                            "recorded_only",
                        ),
                    }
                ),
            }
        ),
        pages=(
            ("settings-codebook", "The settings codebook"),
            ("flight-conditions", "Flight conditions"),
        ),
    ),
    TemplateSection(
        heading=ARTIFACT_HEADINGS["pproc"],
        intro=(
            "What each point defines before the solve, exports after it, and "
            "which products the campaign writes, shared by every row whose "
            "`PPROC` names it. One file per artifact in `inputs/pproc/`, beside "
            "the two generated guides. The input glossary is `inputs/INPUTS.md`."
        ),
        examples=(
            TemplateExample("inputs/pproc/p001.toml", "toml", _PPROC_EXAMPLE),
            TemplateExample("inputs/pproc/p002.toml", "toml", _SURFACE_PROBE_EXAMPLE),
            TemplateExample("inputs/pproc/p003.toml", "toml", field_example()),
        ),
        after=(
            "Some tables belong to one kind of run. The unsteady force plots, the "
            "phase-locked table and the equations serve the unsteady run types, "
            "and a steady row passes them over. Volume sampling supports both run "
            "types. Unsteady section Cp describes the final instant, not a time "
            "average. The residual and load plots are saved on both. "
            "The separate p002 example records native surface properties during an "
            "unsteady march, using SURFACE_<name> plot columns. A steady row refuses it. "
            "Every table is read and checked when the file is, so a mistake in one "
            "is refused on any row."
        ),
        left_out=MappingProxyType(
            {
                "The tables and top-level keys": MappingProxyType(
                    {
                        "an unsteady row's surface average, which a steady row refuses; "
                        "INPUTS.md names the builds": ("time_averaging",),
                        "exploratory loading noise requires an explicit opt-in": ("noise",),
                        "a study names the simulations of its levels": ("refinement",),
                        "an unsteady rotor's drift limit, 1 per cent where the table is absent": (
                            "per_revolution",
                        ),
                        "a quasi-steady wheel's correction route, off where the table "
                        "is absent; its calibration file has a section of its own": (
                            "qsteady_correction",
                        ),
                    }
                ),
                "`[refinement]`": MappingProxyType(
                    {_ABOVE: ("levels", "spacings", "safety_factor")}
                ),
                "`[per_revolution]`": MappingProxyType(
                    {"the table is left out, for the reason above": ("drift_limit_pct",)}
                ),
                "`[qsteady_correction]`": MappingProxyType(
                    {_ABOVE: ("route", "file", "diagnostic")}
                ),
                "`[time_averaging]`": MappingProxyType(
                    {
                        "the table is left out, for the reason above": ("last_revs", "last_iters"),
                    }
                ),
                "`[equations.<NAME>]`": MappingProxyType(
                    {
                        "a frame reads a column that names it, as the polar tables do; "
                        "the plot columns of the example name none": ("frame",),
                    }
                ),
                "`[volume_section]`": MappingProxyType(
                    {"a circle's keys, " + _IN_THE_COMMENT: ("radii_m", "points")}
                ),
                "`[noise]`": {
                    "exploratory wheel-only model; see exploratory-loading-noise": tuple(
                        "exploratory observers_m "
                        "hub_velocity_m_s observer_velocity_m_s sound_speed_m_s "
                        "samples_per_revolution orders "
                        "gutin_orders reference "
                        "axial_radius_m inplane_radius_m".split()
                    )
                },
                "`[[probes]]`": {"optional planar grids; see planar-workspace-probes": ("grids",)},
                "`[products]`": {
                    "retired key, refused at plan; ACOEF states every frame": ("polar_axes",)
                },
                "`[[probes.grids]]`": {
                    "optional planar grid; see planar-workspace-probes": (
                        "frame",
                        "u",
                        "v",
                        "refinement",
                    )
                },
                "`[probes.grids.frame]`": {
                    "optional planar grid; see planar-workspace-probes": (
                        "origin",
                        "x_axis",
                        "y_axis",
                    )
                },
                "`[probes.grids.u]`": {
                    "optional planar grid; see planar-workspace-probes": (
                        "start",
                        "stop",
                        "spacing",
                        "count",
                        "distribution",
                        "ratio",
                        "cluster",
                    )
                },
                "`[probes.grids.v]`": {
                    "optional planar grid; see planar-workspace-probes": (
                        "start",
                        "stop",
                        "spacing",
                        "count",
                        "distribution",
                        "ratio",
                        "cluster",
                    )
                },
                "`[probes.grids.refinement]`": {
                    "optional planar grid; see planar-workspace-probes": ("distance", "factor")
                },
                **field_left_out(),
            }
        ),
        pages=(
            ("post-processing-definitions", "The post-processing definitions"),
            ("workspace-and-workflows", "The workspace and the workflow"),
        ),
    ),
    TemplateSection(
        heading=ARTIFACT_HEADINGS["reference"],
        intro=(
            "What a configuration IS, shared by every row whose `REF` names it: "
            "the reference lengths, the moment point, the frames, your aliases, "
            "and one block per rotor, actuator disc and named point. One file "
            "per reference in `inputs/references/`."
        ),
        examples=(
            TemplateExample("inputs/references/r001.toml", "toml", _filled(_REFERENCE_EXAMPLE)),
        ),
        after=(
            "A block is told apart by its `kind`, so its NAME is yours: the word "
            "a row moves or names. A name may be no other block's, alias's or "
            "frame's, and a rotor's name may not carry `_SMRP` or `_RMRP`, the "
            "frames the package builds for it."
        ),
        left_out=MappingProxyType(
            {
                table: MappingProxyType(
                    {"the kind a named point states, which says nothing of this one": ("kind",)}
                )
                for table in ("`[moment_point]`", "`[rotor.position]`")
            }
        ),
        pages=(
            ("workspace-and-workflows", "The workspace and the workflow"),
            ("mesh-inputs", "Mesh inputs"),
        ),
    ),
    TemplateSection(
        heading="The named reference points, `inputs/reference_points.toml`",
        intro=(
            "Optional, one per workspace: the points a row may name instead of "
            "writing coordinates, written once for the whole campaign."
        ),
        examples=(
            TemplateExample(f"inputs/{REFERENCE_POINTS_FILE}", "toml", _REFERENCE_POINTS_EXAMPLE),
        ),
        after=(
            "A name outside the convention is refused, and a rotor motion may "
            "turn only about a rotor point. Every key a point takes is in the "
            f"example; {_GLOSSARY_LINK} lists the keys of the files a row cites."
        ),
        pages=(("workspace-and-workflows", "The workspace and the workflow"),),
    ),
    TemplateSection(
        heading=ARTIFACT_HEADINGS["geometry"],
        intro=(
            "A matrix names a saved FSM. Its clean inventory lives in "
            "<mesh>.fsm.boundaries.toml. Prepare OBJ declarations in "
            "<mesh>.obj.boundaries.toml and run pyfs-mesh mark-boundaries --apply "
            "once before planning. CAD import metadata belongs to pyfs-mesh build."
        ),
        examples=(
            TemplateExample(
                "inputs/geometries/aircraft/aircraft.boundaries.toml",
                "toml",
                _INVENTORY_EXAMPLE,
                note="Beside a saved simulation, `aircraft.fsm`:",
            ),
            TemplateExample(
                "inputs/geometries/wing_raw/wing_raw.obj.boundaries.toml",
                "toml",
                _filled(_RAW_MESH_SIDECAR_EXAMPLE),
                note="Beside a raw mesh, `wing_raw.obj`:",
            ),
            TemplateExample(
                "inputs/geometries/wing_cad/wing_cad.boundaries.toml",
                "toml",
                (
                    'file = "wing_cad.igs"\n'
                    'boundaries = ["Wing"]\n'
                    "\n"
                    "[import]\n"
                    'units = "FILE"\n'
                    "\n"
                    "[import.cad]\n"
                    'tessellation_density = "MEDIUM"\n'
                    "unreferenced_patches = true\n"
                    "num_curvature = 80\n"
                    "body_index = -1\n"
                    "\n"
                ),
                note="CAD conversion: inspect source dimensions and converted boundaries:",
            ),
            TemplateExample(
                "inputs/geometries/duct/duct.obj.boundaries.toml",
                "toml",
                _DUCT_SIDECAR_EXAMPLE,
                note="For a closed duct, state FEED_VELOCITY and EXIT_VELOCITY in each MATRIX row:",
            ),
        ),
        left_out=MappingProxyType(
            {
                "Top-level keys and tables": {
                    "retired run declarations; named marking tables are documented separately": (
                        "wake_termination",
                        "base_regions",
                    ),
                    "optional; shown on the mesh reference page": ("thin_boundaries",),
                    "optional, on 27.060; see Transition trips from edge files, "
                    "docs/mesh-inputs.md": ("transition_trips",),
                },
                "`[base_regions]`": {
                    "retired autodetection; use a named family declaration": ("detect",)
                },
                "`[[import.operations]]`": MappingProxyType(
                    {
                        "the keys of the other operations, shown in the comment": (
                            "factors",
                            "vector",
                            "axis",
                            "angle_deg",
                            "plane",
                        ),
                    }
                ),
                "`[trailing_edges]`": {
                    "use named entries; none is the explicit empty alternative": (
                        "files",
                        "none",
                        "detect",
                    )
                },
                "`[wake_termination]`": {
                    "retired table; use wake_termination_nodes on an entry": (
                        "file",
                        "tolerance",
                        "detect",
                    )
                },
                "`detect = { ... }` of `[trailing_edges]`": MappingProxyType(
                    {_IN_THE_COMMENT: ("surfaces", "sweep_angle", "bluntness_angle")}
                ),
                # Beside a CCS file only, which the
                # CCS geometry page shows with every key.
                "`[import]`": MappingProxyType(
                    {"beside a CCS file only, shown on the CCS geometry page": ("ccs",)}
                ),
                **{
                    table: MappingProxyType({"the table is left out, for the reason above": ()})
                    for table in (
                        "`[import.ccs]`",
                        "`[import.ccs.subdivisions]`",
                        "`[[import.ccs.control_surfaces]]`",
                        "`[[import.ccs.morphing_surfaces]]`",
                    )
                },
            }
        ),
        pages=(
            ("mesh-inputs", "Mesh inputs"),
            ("ccs-geometry", "CCS geometry"),
            ("workspace-and-workflows", "The workspace and the workflow"),
        ),
    ),
    TemplateSection(
        heading="The trailing-edge points file, beside a raw mesh's sidecar",
        intro=(
            "The mid-point of every trailing-edge edge of a raw mesh, named by "
            "the `file` key of a `[trailing_edges.<label>]` entry of the sidecar and kept "
            "beside the sidecar. It holds no comment: the first line names the "
            "length unit of the points, one of "
            f"{_in_words(_scaled_units())}, and every later line is one point, "
            "`x,y,z`, three numbers separated by commas. The unit is what lets "
            "the run convert the points to the simulation's metres; each point "
            "is matched to an edge of the mesh within the sidecar's `tolerance`."
        ),
        examples=(
            TemplateExample(
                "inputs/geometries/wing_raw/wing_raw.te.txt",
                "text",
                _TRAILING_EDGE_POINTS_EXAMPLE,
            ),
        ),
        after=(
            f"It has no keys of its own; the sidecar's are in {_GLOSSARY_LINK}. "
            "`pyflightstream.workspace.wake_edges.write_trailing_edge_points` "
            "writes one from a list of points."
        ),
        pages=(("mesh-inputs", "Mesh inputs"),),
    ),
    TemplateSection(
        heading="The provenance record, `<stem>.provenance.toml` beside a geometry",
        intro=(
            "Optional: where a geometry came from, kept beside it as TOML. The "
            "package reads no key of it, so the keys are yours; it keeps the "
            "record out of what a `GEOMETRY` cell can name. Keep it in the same "
            "folder as its geometry."
        ),
        examples=(
            TemplateExample(
                "inputs/geometries/aircraft/aircraft.provenance.toml",
                "toml",
                _PROVENANCE_EXAMPLE,
            ),
        ),
        after=f"No key of it is read, so none is in {_GLOSSARY_LINK}.",
        pages=(("workspace-and-workflows", "The workspace and the workflow"),),
    ),
    TemplateSection(
        heading="The actuator radial thrust profile, `inputs/profiles/<stem>.<ext>`",
        intro=(
            "The load of an actuator disc along its radius, for a row that names "
            "a disc and states `PROFILE: <stem>`, the file's name without its "
            "extension. One row per radial station, `r,F`: the station as a "
            "fraction of the tip radius, and the sectional thrust per unit span of "
            "ONE blade, in the force unit the disc block's `profile_units` names. "
            "The numbers pass to the solver as written. No header, no count "
            "and no comment: the solver reads every line as a point, so the file "
            "holds the rows and nothing else, at least two of them. The disc's "
            "`blades` says how many blades the distribution is per."
        ),
        examples=(
            TemplateExample("inputs/profiles/prop_thrust.txt", "text", _ACTUATOR_PROFILE_EXAMPLE),
        ),
        after=(
            "The file stays as your editor saved it: the run writes the copy the "
            "solver reads, with no final newline and no blank line, where the "
            f"point runs. The disc's keys are in {_GLOSSARY_LINK}, under the "
            "reference's actuator block, and the row's under the row keys."
        ),
        pages=(("workspace-and-workflows", "The workspace and the workflow"),),
    ),
    TemplateSection(
        heading="The probe survey, `inputs/profiles/<name>`",
        intro=(
            "Points to sample the flow at, for a pproc `[[probes]]` entry that "
            'states `points_file = "<name>"`, the file\'s name with its '
            "extension, instead of drawing lines and planes. The first line is "
            "the count of points; every later line is one point, `X,Y,Z,TYPE`, "
            "TYPE 0 for a point on the surface and 1 for one in the volume. No "
            "comment and no header."
        ),
        examples=(
            TemplateExample("inputs/profiles/wake_survey.csv", "csv", _PROBE_SURVEY_EXAMPLE),
        ),
        after=(
            "On a steady row the script imports the file where it lives, its "
            "coordinates in metres in the reference frame; on an unsteady row "
            "the plan reads it and places each point in the entry's `frame` and "
            f"`scale`. The entry's keys are in {_GLOSSARY_LINK}, under "
            "`[[probes]]`."
        ),
        pages=(("workspace-and-workflows", "The workspace and the workflow"),),
    ),
    TemplateSection(
        heading=f"The custom free stream, `inputs/{FREESTREAM_DIR}/<stem>.txt`",
        intro=(
            "A velocity field over the YZ plane of the global frame, for a row "
            "stating `FREESTREAM: <stem>`, which the run writes in place of the "
            "constant free stream. The extension is the form: "
            + _in_words(
                [f"`{suffix}` is {form}" for suffix, form in FREESTREAM_FORMS.items()],
                "and",
            )
            + ". The STRUCTURED form is shown: a first line `Npts Mpts`, two "
            "positive integers, then Npts x Mpts rows `x y z vx vy vz`, the first "
            "index outer and the second inner. This example is in metres and metres "
            "per second: state `FREESTREAM_UNITS: SI` to prepare a native-unit copy. "
            "`NATIVE` preserves already-native bytes; omission preserves legacy bytes. "
            "Every row states the same x, and the rows state at least two "
            "distinct y and two distinct z. The UNSTRUCTURED form is the rows "
            "alone, one per vertex, with no first line. No comment in either."
        ),
        examples=(
            TemplateExample(f"inputs/{FREESTREAM_DIR}/gust.txt", "text", _FREESTREAM_EXAMPLE),
        ),
        after=(
            "The field sets the flow's direction, so a row flying through one "
            "states zero angles of attack and sideslip, and no body rate: write an "
            "incidence into vy and vz. The body is then loaded as at that incidence, "
            "and the loads export prints CL and CDi in the axes of the zero angle the "
            "row states, so read the body forces Cx, Cy and Cz, or turn CL and CDi by "
            "the field's incidence. Make the grid reach past the body: beyond it the "
            "solver does not extend the field, and the plan warns when the body "
            "reaches outside a conservative transformed-body and rotary-sweep envelope. "
            "Grid-bounds containment alone does not certify interior interpolation. "
            "Source/effective hashes bind an explicitly converted copy. "
            "Both forms were run on FlightStream 26.124 (RPT-077, 2026-09-25, "
            "the unstructured rows read as the structured field). "
            f"The row key is in {_GLOSSARY_LINK}, under the row keys."
        ),
        pages=(("gui-to-pyfs", "From the GUI to pyfs"),),
    ),
    TemplateSection(
        heading=f"The quasi-steady wheel calibration, `inputs/{CALIBRATIONS_DIR}/<id>.toml`",
        intro=(
            "Optional: the calibration a pproc's `[qsteady_correction]` "
            'table names by its id, `file = "<id>"`, for a `qsteady_rotor` wheel. '
            "The post writes each corrected product beside its raw file, "
            "`<name>_corrected.csv`, and never over it; no route is validated. "
            "`route` is `table` (a surface you fitted) or `sector_offset` (a 0P "
            "offset from an axial unsteady sector run, which the file names in "
            "`source_run_id`). Each `[[rows]]` names a `COMPONENT`, its place on "
            "the axes `J`, `ALPHA` and `K_1P`, and `OFFSET_0P`, `GAIN_0P`, `GAIN_1P` "
            "and `PHASE_1P_DEG`; the rows of one component form a grid over the "
            "axes that vary."
        ),
        examples=(
            TemplateExample(f"inputs/{CALIBRATIONS_DIR}/c001.toml", "toml", _CALIBRATION_EXAMPLE),
        ),
        after=(
            "Inside the grid the coefficients are interpolated multilinearly; a point "
            "outside it is never extrapolated, and is named in `products.json` and "
            "`post.log`. The plan reads the file a row's pproc names and refuses it "
            "naming the line; the post reads it again, so a route is chosen or "
            "changed with no new run."
        ),
        pages=(("qsteady-corrections", "Quasi-steady wheel corrections"),),
    ),
    TemplateSection(
        heading=f"The HPC profile, `inputs/{HPC_DIR}/<name>.toml`",
        intro=(
            "How the cluster this workspace may be opened on is asked to run a "
            "job: the descriptor file it reads, the command that submits it, and "
            "what it calls each build. Optional, and at most one per workspace."
        ),
        examples=(TemplateExample(f"inputs/{HPC_DIR}/h001.toml", "toml", _filled(_HPC_EXAMPLE)),),
        after=(
            "A key the package does not read is refused, naming it, and so is "
            "`export_log` or `native_log` written under any table but `[log]`. "
            f"Every key a profile takes is in the example; {_GLOSSARY_LINK} lists "
            "the keys of the files a row cites."
        ),
        pages=(("workspace-and-workflows", "The workspace and the workflow"),),
    ),
    TemplateSection(
        heading=f"The build registry, `inputs/{EXECUTABLES_FILE}`",
        intro=(
            "What each build id a row's `FS_BUILD` names means: the solver's "
            "executable and, optionally, the version its scripts are emitted "
            "under. `pyfs-workspace init` writes a commented one; replace it with "
            "entries like these."
        ),
        examples=(TemplateExample(f"inputs/{EXECUTABLES_FILE}", "toml", _EXECUTABLES_EXAMPLE),),
        after=(
            "An entry is a path, or a table of `path` and `version` and nothing "
            "else; any other key is refused, naming it. Every key an entry takes "
            f"is in the example; {_GLOSSARY_LINK} lists the keys of the files a "
            "row cites."
        ),
        pages=(("workspace-and-workflows", "The workspace and the workflow"),),
    ),
    TemplateSection(
        heading=f"This machine's paths, `inputs/{LOCAL_EXECUTABLES_FILE}`",
        intro=(
            "Optional: the real paths of the builds on this machine, for a "
            "workspace whose registry keeps placeholders because it is in version "
            "control. Read over the registry; keep it out of version control."
        ),
        examples=(
            TemplateExample(f"inputs/{LOCAL_EXECUTABLES_FILE}", "toml", _LOCAL_EXECUTABLES_EXAMPLE),
        ),
        after=(
            f"Its entries take the registry's shapes; {_GLOSSARY_LINK} lists the "
            "keys of the files a row cites."
        ),
        pages=(("workspace-and-workflows", "The workspace and the workflow"),),
    ),
)


_TEMPLATE_INTRO = (
    "One section per kind of input file you write, each with what the file is "
    "for, where it lives, and a complete example to copy. Copy an example to the path its block's "
    "title names, relative to the workspace root, and edit the values: every example is a file the "
    "package reads as it stands, and the test suite writes each one where its title says and reads "
    "it with the function the run reads it with. The examples cite each other, so the matrix runs "
    "against the setup, the pproc, the reference, the geometry, the profile and the free stream "
    "shown here. What every key of the matrix row, the setup, the pproc, the reference and the "
    "geometry sidecar sets, with its unit and its values, is in the input glossary, "
    f"{_GLOSSARY_LINK}; a key an example leaves out is named under it, with the reason."
)


def _left_out_lines(section: TemplateSection) -> list[str]:
    if not section.left_out:
        return []
    lines = [
        "**Left out of the example.** Each is a key this file may state; what it sets, "
        f"its unit and its values are in {_GLOSSARY_LINK}, under the table named.",
        "",
    ]
    for table, reasons in section.left_out.items():
        for reason, keys in reasons.items():
            named = "every key" if not keys else ", ".join(f"`{key}`" for key in keys)
            lines.append(f"- **{table}** ({reason}): {named}.")
    lines.append("")
    return lines


def input_template_markdown() -> str:
    """Return the input template, ``input_template.md``, as Markdown.

    One section per kind of input file a user writes, each with what the file
    is for, where it lives and a complete example: the run matrix, the setup,
    the pproc, the reference, the named points, the geometry sidecar and the
    trailing-edge points file beside it, the provenance record, the actuator
    profile and the probe survey of ``profiles/``, the custom free stream, the
    HPC profile and the build registry with its overlay. Each example is a
    file the package reads as it stands, and the keys an example leaves out are
    named with the reason. Generated on every call.

    Returns
    -------
    str
        The Markdown page, ending with a newline.

    Examples
    --------
    >>> text = input_template_markdown()
    >>> text.splitlines()[0]
    '# Input templates'
    >>> 'title="inputs/setups/s001.toml"' in text
    True
    """
    sections = _TEMPLATE_SECTIONS
    lines = ["# Input templates", "", GENERATED_BANNER, "", _TEMPLATE_INTRO, "", "Sections:", ""]
    lines += [f"- {section.heading}" for section in sections]
    for section in sections:
        lines += ["", f"## {section.heading}", "", section.intro, ""]
        for example in section.examples:
            if example.note:
                lines += [example.note, ""]
            lines.append(f'```{example.language} title="{example.path}"')
            lines += [example.text.rstrip("\n"), "```", ""]
        if section.after:
            lines += [section.after, ""]
        lines += _left_out_lines(section)
        links = [_GLOSSARY_LINK] + [page_link(name, title) for name, title in section.pages]
        lines += [f"Read more: {'; '.join(links)}."]
    lines.append("")
    return "\n".join(lines)


def write_input_template(
    folder: str | Path, *, changed: list[Path] | None = None, overwrite: bool = True
) -> Path:
    """Write the input template, ``input_template.md``, into ``folder``; return its path.

    Rewritten only when its content would change, so the call is idempotent
    and leaves a versioned workspace clean.

    Parameters
    ----------
    folder : str or pathlib.Path
        Where to write it: the ``inputs`` folder of a workspace. Created if it
        is not there.
    changed : list, optional
        Receives the page when this call actually wrote it.
    overwrite : bool, optional
        Replace a file that already exists, as the writer always did (the default).
        False refuses an existing file, naming it, before it is replaced.

    Returns
    -------
    pathlib.Path
        The page, written or not.

    Examples
    --------
    >>> import tempfile
    >>> folder = tempfile.mkdtemp()
    >>> first: list = []
    >>> write_input_template(folder, changed=first).name
    'input_template.md'
    >>> again: list = []
    >>> _ = write_input_template(folder, changed=again)
    >>> len(first), len(again)
    (1, 0)
    """
    page = Path(folder) / INPUT_TEMPLATE_NAME
    page.parent.mkdir(parents=True, exist_ok=True)
    if write_if_different(page, input_template_markdown(), overwrite) and changed is not None:
        changed.append(page)
    return page


def write_workspace_input_template(inputs_dir: str | Path, *, overwrite: bool = True) -> list[Path]:
    """Write ``input_template.md`` at the root of ``inputs_dir``; return it if it CHANGED.

    The input-guide writer this package registers with
    :func:`pyflightstream.workspace.register_input_guide` beside the glossary,
    which is how ``pyfs-workspace init``, ``pyfs-matrix plan`` and
    ``pyfs-matrix post`` reach it.

    Parameters
    ----------
    inputs_dir : str or pathlib.Path
        The workspace's ``inputs`` root; created if absent.
    overwrite : bool, optional
        Replace a file that already exists, as the writer always did (the default).
        False refuses an existing file, naming it, before it is replaced.

    Returns
    -------
    list of pathlib.Path
        The page when this call wrote it, otherwise an empty list.
    """
    changed: list[Path] = []
    write_input_template(inputs_dir, changed=changed, overwrite=overwrite)
    return changed
