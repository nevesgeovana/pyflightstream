"""Results into engineering data.

Pipeline role: the top of the pipeline, where parsed solver output
becomes something a report can carry. Public modules and private
ones, and the list is what EXISTS rather than what is planned
(a tier-1 test holds it to the modules on disk).
Each says whether it is reached through this package or through its own
module, which is stated rather than left to be discovered:

* :mod:`pyflightstream.post.rotor_section_frames` aligns recorded section cuts;
  reached by the rotor section product pipeline.
* :mod:`pyflightstream.post.rotor_sections_surface` cuts labelled blade surfaces;
  reached by the rotor section product pipeline.
* :mod:`pyflightstream.post.rotor_sections_products` writes blade-local wake products;
  reached by the workspace far-field pipeline.
* :mod:`pyflightstream.post.point_tables` writes declared solver tables;
  reached by the workspace pipeline.
* :mod:`pyflightstream.post._structure` writes structural response and tip columns;
  reached by the workspace pipeline.
* :mod:`pyflightstream.post.inflow_tools` registers plan-time inflow maps;
  reached by the workspace pipeline.
* :mod:`pyflightstream.post.corrections` registers calibration commands;
  reached by the workspace pipeline.
* :mod:`pyflightstream.post.polar` selects explicit polar axes;
  reached by the workspace pipeline.
* :mod:`pyflightstream.post._noise_products` writes opt-in exploratory loading noise;
  reached by the workspace pipeline.
* :mod:`pyflightstream.post._matrix_template` supplies the complete matrix example
  and its explanation to the workspace input guide.
* :mod:`pyflightstream.post.diagnostics` renders complete saved post logs as
  Markdown without executing stages or changing products. Its report renderer
  is re-exported here and registered through workspace for lower-layer
  callers; category presentation helpers remain in that module;
* :mod:`pyflightstream.post.probe_fields` exports sampled velocity
  and reusable inflow with explicit units and source provenance. Sampled volume
  uses the same probes/fluid-plots route and writes vertex clouds; native saved
  section indices remain a separate manual API concern. Re-exported here;
* :mod:`pyflightstream.post.field_frames` holds the coordinate and velocity
  transforms the sampled-field and boundary-layer products share, each with
  its native convention stated. Reached through its own module;
* :mod:`pyflightstream.post.boundary_layer` writes the raw VTK boundary-layer
  scalars at recorded surface-section cut points, with the source cell of
  each value. It never averages, interpolates to nodes, guesses a thickness
  unit or builds a wall-normal velocity profile. Reached through its own
  module;
* :mod:`pyflightstream.post.surfaces` averages the per-step surface exports
  of an unsteady window into one surface, the product a pproc's
  ``[time_averaging]`` asks for. Reached through its own module;
* :mod:`pyflightstream.post.section_distributions` tables the sectional
  loads and chordwise Cp, one table per recorded pproc distribution.
  Reached through its own module;
* :mod:`pyflightstream.post.farfield_fields` samples the far-field probe
  values of one point (the Trefftz C plane and the survey lattice), and
  :mod:`pyflightstream.post.farfield_products` writes the Trefftz-plane and
  balance tables of a simulation from them. Reached through their
  own modules;
* :mod:`pyflightstream.post.streamlines` writes the off-body streamlines of
  a point as a legacy VTK polydata file, from the solver's own export. Reached through its own
  module;
* :mod:`pyflightstream.post.qsteady` tables a quasi-steady rotor's steady
  clockings and their average, and gives its sections the 1P reduced
  frequency of each station. Reached through its own module;
* :mod:`pyflightstream.post.harmonics` fits each blade station's 0P, 1P and 2P
  load around the disc from the written sections. Reached through its
  own module;
* :mod:`pyflightstream.post.corrections` writes a quasi-steady wheel's
  corrected products beside the raw ones and its Theodorsen and Sears
  diagnostic, none of it validated. Reached through its own module;
* :mod:`pyflightstream.post.acoustics` reads a point's acoustic signals
  export into one signal per observer and writes, per observer, the pressure
  against time, the spectrum, the overall sound pressure level and the
  blade-passage harmonics, and the directivity when the observers lie on an
  arc. Reached through its own module;
* :mod:`pyflightstream.post.disc_maps` tables a rotor's sectional load by
  radius and azimuth over the disc, from a quasi-steady wheel's clockings or
  an unsteady rotor's last complete revolution. Reached through its
  own module;
* :mod:`pyflightstream.post.inflow_tools` writes a product table in the
  installed frame and the blade-view harmonics of a custom inflow.
  Reached through its own module;
* :mod:`pyflightstream.post.qsteady_noise` holds the exploratory
  quasi-steady rotor noise model: a blade's load reconstructed
  against azimuth from a quasi-steady wheel's clockings and propagated to an
  observer by a compact loading-noise model, reached by explicit exploratory opt-in.
  Its report writer,
  :func:`pyflightstream.post.qsteady_noise.write_qsteady_noise_report`, is
  an index of those exploratory signals in the current product manifest. Reached
  through its own module;
* :mod:`pyflightstream.post.custom_polar` and
  :mod:`pyflightstream.post.provenance` hold the custom polar format and the
  PROV-JSON writer that the products entry below names; their existing
  import spellings remain available through :mod:`pyflightstream.post.products`;
* :mod:`pyflightstream.post.writers` writes flow-visualization exports
  (VTK legacy ASCII and Tecplot ASCII), each beside a settings record
  that lets the file be read alone. Re-exported here;
* :mod:`pyflightstream.post.unsteady` reads a per-timestep field export
  back as an ordered series and averages it over a blade passage.
  Re-exported here;
* :mod:`pyflightstream.post.products` writes the campaign's CSV products,
  the polar table per group, the sections table and the plots table per
  point, from the collected exports and the manifest (PFS-2029.15); the
  custom polar format beside the polar table when asked (PFS-2014.01.01), its
  writer and reader re-exported here; and a PROV-JSON provenance document
  per recorded run (PFS-2012.08.01). Its other writers (the polar row, the
  rotor table, the per-blade table, the unsteady polar) and the header of an
  unsteady polar's axes are reached through :mod:`pyflightstream.post.products`
  itself and are not re-exported here. It is (AD-13) the campaign
  stage and the facade of the product FAMILIES, sibling modules each reached
  through its own module or through ``products``, which re-exports every name of
  their ``__all__`` at its public path:
  :mod:`pyflightstream.post.polar` (the group polar and its rows),
  :mod:`pyflightstream.post.rotor_table` (one coefficient table per rotor),
  :mod:`pyflightstream.post.unsteady_polar` (the time-averaged polar of an
  unsteady simulation) and :mod:`pyflightstream.post.point_tables` (the
  sections, plots, probes, reduction and per-revolution tables of a point);
* :mod:`pyflightstream.post.superfile` writes the SUPERFILE of each polar
  and group beside the polar table (FR-89), one row per converged point
  whose column set is a superset of everything the workspace knows about
  that simulation, and the measurement of what it wrote under
  ``reports/``. Reached through its own module rather than re-exported
  here: everything it offers is called by the products stage, and a
  reader wanting it wants its page;
* :mod:`pyflightstream.post.series` tables the stamped per-step exports
  of a windowed unsteady point, one table per export kind under the
  matrix's ``series/`` (PFS-2031.18.01); its ``write_point_series`` is
  re-exported here. It is not :func:`write_series` below, which writes the
  plots export's own history for the reductions;
* :mod:`pyflightstream.post.reductions` is the writing seam that keeps
  a reduction from overwriting the file it came from. Re-exported
  here, and it was the one this list omitted while naming the module
  below, which this package does NOT re-export;
* :mod:`pyflightstream.post.settings_table` projects a solver-flag
  snapshot into an all-numeric table, for tools that cannot read
  strings. Imported from its own module, because the projection is
  optional and lossy and a reader should meet its page first;
* :mod:`pyflightstream.post.axes` is the ONE home of the frame conventions:
  the export's frame, the body, stability and wind axes with sideslip, the
  eighteen axis coefficients of a polar row, and where a blade is at a step.
  Reached through its own module, because a reader asking which frame a
  published column is in wants that page and nothing else;
* :mod:`pyflightstream.post.equations` evaluates a pproc's ``[equations]``
  over the averaged columns of an unsteady polar. Reached through its own
  module: the products stage is its caller, and a user writing an equation
  reads the generated ``WRITING-EQUATIONS.md`` first;
* :mod:`pyflightstream.post.guides` writes the generated input guides beside
  a workspace's pproc artifacts: ``VARIABLES.md`` and ``WRITING-EQUATIONS.md``,
  and the input glossary ``INPUTS.md``, every key an input
  artifact may state (G08); also the input template
  ``input_template.md`` at the root of ``inputs/``, a complete example of
  every kind of input file (G47). Re-exported here. It (AD-11)
  writes the two pproc guides itself and re-exports the other two pages,
  :mod:`pyflightstream.post.glossary`, the input glossary with the parts the
  three pages share, and :mod:`pyflightstream.post.input_template`, the input
  template;
* :mod:`pyflightstream.post._tables` is PRIVATE: the table primitives
  (the condition block, the CSV writer, the column renaming) the product
  modules share, so that no two of them import each other;
* the PRIVATE modules of the post stage (AD-13), below the
  families or between them and the campaign stage:
  :mod:`pyflightstream.post._stage` (the products layout, the verdict of a
  frozen solve, the names a file may carry, the post log records and the
  partial post), :mod:`pyflightstream.post._condition` (what a recorded point
  states: its condition, state, clock, windows and reference),
  :mod:`pyflightstream.post._admit` (which records of a simulation can supply a
  product row), :mod:`pyflightstream.post._sim` (one simulation's post over its
  frozen context, the families called in the manifest's order),
  :mod:`pyflightstream.post._rotor_plan` (where a rotor's loads come from: its plot
  source and its recorded speed), :mod:`pyflightstream.post._reduction_stage` (the reductions of a
  point's plots table), :mod:`pyflightstream.post._rotor_products` (a point's
  series and its quasi-steady, harmonic, noise and disc-map products),
  :mod:`pyflightstream.post._additional` (the products of the additional post),
  :mod:`pyflightstream.post._transfer_functions` (the Bessel functions and the
  Theodorsen and Sears transfer functions the quasi-steady corrections apply),
  :mod:`pyflightstream.post._field_inputs` (the input template's far-field,
  streamline and probe-lattice example and its left-out reasons),
  :mod:`pyflightstream.post._products_campaign` (the campaign products'
  context, admission and native surface indexing, AD-23),
  :mod:`pyflightstream.post._settings_product` (the settings table and its
  codebook as a campaign product, FR-419) and
  :mod:`pyflightstream.post._installed_copies` (the installed-frame copies of
  the probes table and the reusable inflow profile, FR-420) and
  :mod:`pyflightstream.post._cn_slope` (the normal-force slope of a rotor against
  incidence from the rotor group RCOEF files, FR-3502) and
  :mod:`pyflightstream.post._merged_polar` (each group polar with its rotor coefficients
  and ROTATE angles on one row, FR-3511);
* the PRIVATE modules of the post tree (PFS-2231, PFS-2232):
  :mod:`pyflightstream.post._run_block` (the canonical run block, the columns every
  csv of the post opens with), :mod:`pyflightstream.post._block_scope` (that block at
  the head of every table written to the tree), :mod:`pyflightstream.post._point_stage`
  (the run block row of each point of a simulation),
  :mod:`pyflightstream.post._product_columns` (units and signs of product columns),
  :mod:`pyflightstream.post._file_kinds` (the ordered schema of each written table),
  :mod:`pyflightstream.post._template_examples` (the example files of the input template),
  :mod:`pyflightstream.post._family_columns` (the column registry of the family, group,
  sections and Cp files), :mod:`pyflightstream.post._family_polar` (the polar files by
  family and by group, FAM-DIM, FAM-ACOEF and FAM-RCOEF),
  :mod:`pyflightstream.post._polar_stage` (the polar step of one simulation's post),
  :mod:`pyflightstream.post._section_tables` (the sections and Cp tables keyed by
  FAMILY and FAMILY_ID), :mod:`pyflightstream.post._manifest_schema` (the
  machine-readable statement of the tree in ``products.json``: kinds, frames,
  families, groups), :mod:`pyflightstream.post._tree_migration` (what moved and what
  retired from the earlier layout, and the warning that says so) and
  :mod:`pyflightstream.post._retired_polars` (the polar files of the earlier layout
  found beside the new ones).

WHAT THIS LAYER DOES NOT HAVE, said plainly because this docstring
advertised it for three releases and a reader has no other way to find
out. There is no ``ResultArray`` facade: no ``interp_along``, no
``reparametrize``, no ``trim`` method. The trimmed polar is a product of its
own, :func:`write_trimmed_polar`, carried by FR-2302 and FR-2303 and asked for by the pproc's
``[products] trimmed_polar``. The ``[[polar_at]]`` entries expose linear
interpolation and re-parameterization as CSV products through
:func:`pyflightstream.post.polar.write_interpolated_polar` (FR-3343 to FR-3349).
Sweep assembly is not here either, it is
:mod:`pyflightstream.results.tables`.
"""

# The generated pproc guides. Re-exported here because a module under
# `post` that its package root cannot reach by import is a module a reader
# cannot find, and `tests/tier1_offline/test_results.py` refuses one by name
# unless `_UNREACHABLE_FROM_ITS_PACKAGE_ROOT` records why.
from pathlib import Path

from pyflightstream._deprecations import removed_names_hook
from pyflightstream.post.diagnostics import render_post_diagnostics
from pyflightstream.post.guides import (
    INPUT_GLOSSARY_NAME,
    INPUT_TEMPLATE_NAME,
    PPROC_GUIDE_NAMES,
    write_input_glossary,
    write_input_template,
    write_pproc_guides,
    write_workspace_input_glossary,
    write_workspace_input_template,
    write_workspace_pproc_guides,
)
from pyflightstream.post.probe_fields import write_probe_field
from pyflightstream.post.products import (
    CustomPolarTable,
    ProductError,
    ProductExistsError,
    ReferenceValues,
    read_csv_table,
    read_custom_polar_format,
    write_campaign_products,
    write_csv_table,
    write_custom_polar_format,
    write_plots_table,
    write_sections_table,
    write_trimmed_polar,
)
from pyflightstream.post.reductions import write_reduction, write_series
from pyflightstream.post.series import write_point_series
from pyflightstream.post.unsteady import (
    FrameAverage,
    TimestepSeries,
    blade_passage_average,
    passage_windows,
    read_timestep_series,
)
from pyflightstream.post.writers import (
    OutputProvenance,
    settings_records,
    write_tecplot_points,
    write_vtk_points,
)
from pyflightstream.workspace import (
    register_input_guide,
    register_post_diagnostics,
    register_post_stage,
)

# The polar format's REMOVED names are refused here too, naming the
# replacement, by the one hook both post modules install (AD-10).
__getattr__ = removed_names_hook(__name__)


__all__ = [
    "FrameAverage",
    "CustomPolarTable",
    "OutputProvenance",
    "ProductError",
    "ProductExistsError",
    "ReferenceValues",
    "TimestepSeries",
    "blade_passage_average",
    "passage_windows",
    "read_timestep_series",
    "render_post_diagnostics",
    "settings_records",
    "read_csv_table",
    "read_custom_polar_format",
    "write_campaign_products",
    "write_csv_table",
    "write_custom_polar_format",
    "write_plots_table",
    "INPUT_GLOSSARY_NAME",
    "INPUT_TEMPLATE_NAME",
    "PPROC_GUIDE_NAMES",
    "write_input_glossary",
    "write_input_template",
    "write_pproc_guides",
    "write_reduction",
    "write_sections_table",
    "write_point_series",
    "write_probe_field",
    "write_series",
    "write_tecplot_points",
    "write_vtk_points",
    "write_trimmed_polar",
]

# The products are the post stage a campaign leaves after collection
# (PFS-2029.15.03); registered here, below the run layer's reach, so the
# run calls it without importing this layer.
register_post_stage(write_campaign_products)
register_post_diagnostics(render_post_diagnostics)
# THE GENERATED PPROC GUIDES reach the workspace init and the plan, which live
# below this layer, through the same kind of registry the post stage uses.
register_input_guide(write_workspace_pproc_guides)
# THE INPUT GLOSSARY (G08), beside them and by the same registry.
register_input_guide(write_workspace_input_glossary)
# THE INPUT TEMPLATE (G47), at the root of `inputs/`, by the same registry.
register_input_guide(write_workspace_input_template)


def _the_guides_stage(workspace: object, **_options: object) -> list[Path]:
    """Refresh the generated input guides at post; a guide is not a product, so return none."""
    write_workspace_pproc_guides(workspace.inputs_dir)  # type: ignore[attr-defined]
    write_workspace_input_glossary(workspace.inputs_dir)  # type: ignore[attr-defined]
    write_workspace_input_template(workspace.inputs_dir)  # type: ignore[attr-defined]
    return []


register_post_stage(_the_guides_stage)

import pyflightstream.post.corrections  # noqa: E402, F401
import pyflightstream.post.inflow_tools  # noqa: E402, F401
