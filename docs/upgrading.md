# Upgrading

## 0.59.0

Read every table by column name. The run block has a new column, `FLUID`, between `BETA` and
`MACH`, so `MACH` and all later columns move one place to the right, in air as well. `FLUID`
reads `AIR` unless the row or the setup names a preset. In water, `MACH`, `MTIP<id>` and
`MHEL<id>` read `NA`. `products.json` now gives `ALT` in ft, the unit it always had.

On 27.060 you can [run in water](flight-conditions.md#a-sweep-in-sea-water),
[keep notes in the simulation](workflow-input-library.md#reading-saved-notes) and
[mark transition trips from a file](mesh-inputs.md#transition-trips-from-edge-files).

A local run stopped by its wall clock now collects the exports of the stop step. When all
required outputs are present and the run passes its checks, the record reads
`WALLTIME_REACHED` and [`RESTART`](continuation-recovery.md#what-a-restart-row-continues)
can continue it. A row with `FSI` is the exception: its `RESTART` is refused, because the
solver loses the coupling data when it reopens the simulation. Run it from the start.

A steady coupled point whose flow converged now records `COMPLETED_MAX_ITER` instead of
`CONVERGED` when its coupling residual is above your threshold or unreadable at the call limit. If a
script selects points by status, include both. Without a threshold the status does not
change, and one warning gives the last residual. See
[how the steady coupling ended](fsi-external.md#how-the-steady-coupling-ended).

If you write 26.127 scripts through the Python commands, update these arguments. State `CAD`
or `MESH` for sections and `ENABLE` or `DISABLE` for free-surface symmetry. Give external
forces an origin frame and a force frame. Give streamline seeds a frame and a direction, and
streamline distributions a frame and the actual count, at least two. Use `FREE_SURFACE` for
the water colormap. A text curve import now makes a new curve unless you name one.

In [products.json](pproc/products-json.md), look up the file's `column_kind`
when present, otherwise its `kind`. The entry in `kinds` now describes
the exact column order, including separate layouts within one campaign.

Read columns by name in `structure/*_deflection.csv`, `structure/*_placement_check.csv`,
`acoustics/*.csv`, `noise/*.csv`, `tables/*_force_distributions.csv` and
`tables/*_surface_values.csv`. Their [run block](definitions/the-run-block.md)
precedes the data. The same order applies to `polars/GCI-*.csv` and
interpolated `polars/*_at_*.csv`.

Look for the condition in the dataset annotations of `fields/*.dat` and
`surfaces/*_time_average.dat`, and in the field data of `fields/*.vtk`,
`surfaces/*_time_average.vtk` and `streamlines/*_off_body.vtk`.

The `*_cn_slope.csv` file now keeps `ALPHA` in the run block and writes
`NA` where the incidences differ. Read `ALPHA_LOW` and `ALPHA_HIGH` by name.
The [rotor column guide](definitions/rotor-coefficients.md) lists the
family and group RCOEF headers.

Remove `polar_axes` from `[products]` in the pproc file before planning.
Read the frame suffix in ACOEF, for example `CLW` for wind and `CLS` for
stability. Each file carries W, S, B and each declared rotor frame R<id>.

Move each setup `[[ports]]` table to `[ports.<name>]` in the OBJ boundaries file. The table
name replaces `port`. Set `boundary` to the surface. Keep `kind`, the row variable names and
`remesh` there. Then run `pyfs-mesh mark-boundaries` again before planning. See the
[duct example](setup-standards.md#uniform-inlet-and-outlet-boundaries).

The opt-in solver-frame compensation now applies to Direct routes on 27.060
as well as 26.127. It remains off by default; existing configurations that
leave it off retain their serialized bytes and hash (FR-3415).

Each sections distribution covers one rotor, so both the table and its `_strips` companion retain the rotor alias.

Read equations over one rotor's plots in that rotor's RCOEF file. Equations over several rotors stay in TOTAL ACOEF.

`merged_polar = true` adds `<group ACOEF stem>_merge.csv` per group. Read `CT_PUSHER` even for a single rotor.

`rotor_cn_slope = true` writes `<RCOEF stem>_cn_slope.csv` from each rotor group's CFZ and shaft advance ratio.

`products.json` describes each recorded blade tip in the DIM and ACOEF group files.

Use `polars[POL]` in `products.json` to resolve family, group and rotor ids within each reference.

Read quasi-steady rotor loads from the FAM and group files. The post warns about the retired `_rotor.csv` file.

Select FlightStream 27.060 with `--fs-version 27.060` or set `FS_BUILD` to
`27.060` in your matrix. The banner prints `2706` and build `20261216-093b8967`.
The program filename still contains 2612. Check the banner when choosing
the executable. The command database has 390 rows for this build. Probes on the solver verified 322 commands, found 1 without the documented effect and 9 that the solver refuses. 57 rows rest on the manual, and 1 command was withdrawn before this build.

The solver of 27.060 refuses nine command names, and a script that uses one is refused when it is
built: `DETECT_LEADING_EDGES_WAKES_BY_SURFACE` (use `DETECT_LEADING_EDGE_WAKES_BY_SURFACE`),
`SET_OFF_BODY_STREAMLINE_LENGTH`, `SET_VORTICITY_LIFT_MODEL`, `SET_MOTION_FSI_EXECUTABLE`,
`SET_MOTION_FSI_STRUCTURAL_NODES`, `WRAPPER_SET_VERTEX_PROJECTION`,
`WRAPPER_CREATE_LOCAL_CONTROL`, `WRAPPER_EDIT_LOCAL_CONTROL` and
`WRAPPER_DELETE_ALL_LOCAL_CONTROLS`. `CAD_CREATE_AUTO_ANNULAR_CROSS_SECTIONS` ran without the
documented effect, so it needs `Script.allow_broken`. In a workspace on 27.060, remove
`vorticity_lift_model` from the setup, and `length_m` and `unrestricted` from `[streamlines]`.

On 27.060, specify `vortex_breakdown` as a boolean in each `axial_vortex_separation`
assignment. Each `stratford_bulk_separation` assignment accepts `pressure_coefficient`
with a default of 0.0. Both values precede the boundary list in the script. Leave
both keys out on 26.127 and earlier (FSM-27.060 p.356, FSM-26.127 p.354).

A periodic sector can omit `PERIODIC_COPIES` when the full rotor blade count divided by the meshed blade count gives a whole number of copies greater than one.

A `J_CLOCK` row warns when a rotor block gives a different diameter. The clock still uses `rotor_diameter_m` from `REFERENCE`.

`J_CLOCK` now rounds the derived speed to four decimal places, like `ADVANCE_RATIO`. The speed changes by at most 0.00005 rpm, which can change the time step.

A table in `MOTIONS` accepts `FRAME` to select a coordinate system. Omit it to keep the previous script. The solver's default frame has not been measured.

Scripts change when a `[[sections.distributions]]` entry selects several
families on the opened mesh in the same frame. Each family gets its own
cuts and `FAMILY` label. Regenerate those scripts and their section exports.
Rows with no section cuts or one family per resolved distribution and frame
keep the same script bytes.

FSI and `pyfs-mesh mark-boundaries` now accept an OBJ with a right-handed
`mesh_frame` in `boundaries.toml`. Supply trailing-edge and wake-termination
points in the OBJ frame. If you previously converted those files yourself,
use their original coordinates alongside the declared mesh. Keep reference
points and axes in the expected frame.

## 0.58.2

Power-off rows can now use `J_CLOCK` in `VAR_NAMES_VALUES` to set the time step
and revolution windows. See [the clock rotor](definitions/the-run-block.md#the-clock-rotor)
for the input rules and a worked example. Existing power-off `ADVANCE_RATIO`
rows keep their behavior.

## 0.58.1

An expanding-frame post-processing item selecting only families absent from a row
is warned and skipped on that row. For example, `families = ["Blade2"]` in
`LOCAL_AXIS` emits no section on a Blade1-only sector, while its Blade1 items
still emit. A family name that a row's mesh lacks is always warned and skipped
on that row, including a name that no row of the matrix declares (a misspelling
or a family of another matrix's meshes); it is never refused, and the row still
plans READY. Numbered names match exactly: `Blade12` is not `Blade1`.

A rotary row stating `ADVANCE_RATIO:sweep` in `FLIGHT_CONDITION` and its J values
in `SWEEP_VALUES` now plans with farfield revolution windows. Each point derives
its own speed from `n = V / (J D)`; no `RPM` workaround is needed. Output discovery
uses the first concrete point, including its resolved flow state. A row stating
neither `ADVANCE_RATIO` nor `RPM` still refuses the missing rotor speed.

`MESH_ROUTE` is an optional `VAR_NAMES_VALUES` variable, for example
`MESH_ROUTE: native`, `MESH_ROUTE: full_grid` or `MESH_ROUTE: quad_dominant`.
The matrix header has no `MESH_ROUTE` column. An absent variable states no route.
The column insertion step of `pyfs-workspace migrate` and the
`matrix.layout-0.56.0` retirement are removed; the nineteen-column header reads
without a layout warning. For a 0.58.0 matrix, copy each stated route into that row's `VAR_NAMES_VALUES`
as `MESH_ROUTE: <route>`, then remove the `MESH_ROUTE` column and its cells.
The reader refuses a matrix that still has that column and names the 19-column header.
The former `upgrade_layout_bytes` helper in `cases.matrix` and
`upgrade_matrix_layout` in `cases._matrix_upgrade` are removed with that step.

Accepted deprecated inputs show their replacements once with default warning
filters, including during a quiet post: change `[products] superfile_format`
to `polar_format` and `trim_moment = "CMB25"` to `"CmB"`. Other retained
`CR<f>25`, `CM<f>25` and `CN<f>25` moment names map to `Cl<f>`, `Cm<f>` and
`Cn<f>`. The FSI `--dir` flag names `--out`. Removed 0.58.0 forms remain
refusals. Filter `PyflightstreamDeprecationWarning` explicitly when needed;
it is now a `FutureWarning`, visible to TOML readers as well as CLI users.
Post logs still retain every warning when console warnings are disabled.

Geometry assembly checks source faces participating in a dominance operation
before fragmentation. A mean width below 20 um (two 10 um sewing tolerance
bands) fails `assembly.thin_feature`, naming the component and face. Increase
that face's width above the stated resolution; no floor is applied. A source
with no dominance operation and an inert moving or cove face retain their
current treatment. See [parametric geometry](geometry-parametrization.md).

## 0.58.0

Reduction rows with their own windows omit `WINDOW_PASSAGES`; `WINDOW_REVS`
counts revolutions in that row's own average. Read separate `FIRST_STEP` and
`LAST_STEP` columns for each azimuth's contributing steps. Readers locating
the end of a reduction run block now stop at `WINDOW_REVS`. Point-level window
fields keep their definitions. See [the window of a reduction
row](post-processing-definitions.md#the-window-of-a-reduction-row).

Every form that 0.57.0 and earlier still accepted with a deprecation warning is removed.
Each old form is now refused, and the refusal names the new spelling, so the migration is
one edit. The post tree changes too: see [0.58.0 post tree](#0580-post-tree).

A grouped job submitted by an earlier version, on a machine whose profile states
`[log] export_log = false`, ends without the closing marker line, so its last point has no
log of its own. `pyfs-workspace search-log-batch` writes the last point's log for such a job.

## Families absent from a row's mesh (0.58)

One reference, setup and pproc can serve a full aircraft and a wing-off model. Every
family-bearing plan declaration ignores names absent from that row's mesh, using the
existing pproc/ref selection and warning path. This includes rotor blocks on every row,
setup analysis and separation selections, thin boundaries, surface actions, motion
boundaries and pproc family selections. The plan names the ignored families, including
misspellings. A study vocabulary is optional; `--ignore-missing-families false` still
asks for refusals.

A declaration with no remaining family emits no entry, so an empty selection cannot
invoke a solver default or clear a saved selection. An explicitly empty clearing request
keeps its existing meaning. Since 0.58.1, groups selecting only declared families
absent from this mesh are warned and skipped even when none of the pproc's groups
remains. The row still plans READY and other items run. For example, a group selecting
spinner and blade families declared by the reference emits nothing on a power-off
body-only mesh. Family names that no row of the matrix declares are warned and skipped as well, never
refused; opt-in missing-family refusal (`--ignore-missing-families false`) still refuses.
Unreadable or contradictory inventories, ambiguous boundary IDs and
structural consistency checks retain their own diagnostics. Family lists need no edit.

## 0.58.0 post tree

The parity receipt names the replacement path for a moved history or reduction
CSV. It compares shared measurements exactly and checks added context against
the point's family polar block, with each reduction's own window.
For a retired average or blade table it checks the replacement's dimensional
MRP loads. For an aligned aft rotor it checks the documented coefficient
signs in the rotor group's RCOEF replacement.
That replacement must keep the rotor alias and the documented GROUP_ID for
its ROTOR_ID; renaming a row cannot pass as a coefficient sign migration.
The canonical block must come first. Shared payload columns keep their order,
with FAMILY first in the documented sections identity.
The log comparison retains warning multiplicity across the path moves and
requires the human log to agree with its JSON records. Added empty-group and
aft-rotor warnings must match their definitions and inventory evidence.
The manifest comparison preserves earlier source hashes, provenance, run
lists and windows. Its new schema metadata is checked for the documented
structure, units and agreement with CSV family and group identities.

The post writes one set of polar files per polar, in the same form for steady, unsteady
and unsteady-rotor rows. Each product is written to the folder named by its kind, and every
csv opens with the same run block. A file of the 0.57.0 layout already in `post/<matrix>/`
is left untouched and named once per kind in one warning that ends with a pointer to this
section; `products.json` lists it under `migrated`. A reader inside the package reads the
new path and falls back to the earlier one with the same warning. The catalogue of the new
layout is [the output catalogue](pproc/index.md).

### Polar files by family and by group

| 0.57.0 file or key | 0.58.0 |
| --- | --- |
| `polars/P<sim>-<sweep>_<GROUP>.csv`, one per Mach and group | the families in `polars/FAM-DIM-P<POL>.csv`, `FAM-ACOEF-P<POL>.csv` and `FAM-RCOEF-P<POL>.csv`; the group in `polars/P<POL>-<GROUP>-DIM.csv`, `-ACOEF.csv`, `-RCOEF.csv` |
| `polars/P<sim>-<sweep>_g<NN>.csv` | the group files of group `g<NN>`; name the group in `[groups]` to name its files |
| `polars/SUPER-<sim>-<sweep>_<group>.csv` | retired: every family is in the FAM files, the run condition in their run block, the setup codes in `settings/` |
| `polars/P<sim>_<name>_uns_avg.csv` | the FAM and group files, under the same names as a steady polar; an unsteady row is the window average |
| `polars/P<sim>-<ROTOR>_rotor.csv` | the rotor's own group file `P<POL>-<ROTOR>-RCOEF.csv`; `J`, `MTIP` and `MHEL` of rotor `<id>` are `J<id>`, `MTIP<id>`, `MHEL<id>` of the run block |
| rotor columns `CT_<ALIAS>`, `J_<ALIAS>`, ... | `CT`, `CQ`, `CP`, `ETA` in the rotor's RCOEF file; `J<id>` in the run block |
| `CN, CS, CMN, CMS` in the rotor axes | `CFZ = CN`, `CFY = -CS`, `CMZ = -CMN`, `CMY = -CMS` in the rotor frame `R<id>` |
| a rotor declared with its axis aft | thrust is counted positive forward: `CT`, `CQ`, `ETA`, `T` and the in-plane signs of that rotor are opposite to 0.57.0, and the post says so once |
| moment columns `CR<f>25`, `CM<f>25`, `CN<f>25` | `Cl<f>`, `Cm<f>`, `Cn<f>`; the block order is `W`, `S`, `B`, `R<id>` |
| `DESCRIPTION`, `GROUP` columns of a polar row | the group is the file (`GROUP`, `GROUP_ID` in a group file) |
| `[products] superfile_format` | `[products] polar_format`, same values, applied to the FAM and group files; the old key is read with a warning for one release |
| `[products] trim_moment = "CMB25"` (the default) | `"CmB"` (the default); `CMB25` is read as `CmB` with a warning for one release |
| `[products] polar_axes` | warned and skipped: ACOEF files already carry every frame, W, S and B; select the columns of the frame you need |
| `[products] rotor_cn_slope = true` | warned and skipped in `products.json`; the slope table is not written, and no replacement writer is available in 0.58.0 |
| `[groups] TOTAL = ...`, `AIRFRAME = ...` | refused: TOTAL and AIRFRAME are written for every polar; remove the entry |
| `[groups]` keys `FAM`, `GRP`, or opening with P and a digit | refused; choose another group name |
| two `[groups]` keys whose filenames coincide | refused, including case-only differences, `Left/Right` and `Left_Right`, and numbered twins such as `1`, `01` and `g01`; rename one |
| a `[groups]` key equal to a rotor alias | refused at the post: every rotor is a group by itself |
| several rotors with the same `id`, including omitted ids | give each rotor a distinct `id` from 0 to 89; an omitted id takes the default 0 |
| a rotor `id` of 90 or more | refused: the group of rotor `<id>` is numbered `10 + id` and the declared groups from 101 |
| a rotor alias whose file name equals `TOTAL`, `AIRFRAME` or another rotor's | refused when the reference is read; choose a distinct alias after filename normalization, ignoring case (for example, `Left/Right` and `Left_Right` collide) |
| `<polar>_trim.csv`, `<polar>_at_<name>.csv`, `<polar>.dat` | the same products beside each group ACOEF file, under its stem |

A record written by 0.57.0 has no per-family plot in its unsteady history: its family rows
are `NA`, said once, and its group rows come from the group plots it has.

If window-averaged ACOEF files were posted before the drag-split correction,
post the retained histories again to replace missing split values. The split uses
the loads' averaging window and the ACOEF reference dynamic pressure. Histories
that print `CDI` and `CDO` supply `CDI` and `CD0`; histories that print `CDP` and
`CDV` keep that pair. A genuinely absent family component remains `NA`.

The Python writers of the retired files are removed and refused by name:
`write_per_blade_table`, `per_blade_rows`, `write_rotor_table`, `write_superfiles`,
`write_unsteady_polar` and `swept_polar_file_name`. A script that called one reads the
FAM and group files the post writes instead. Five helpers left with them, refused by name
in the same way: `post.superfile.super_file_name` and `post.superfile.plots_last_row` (the
SUPER file), `post.qsteady.rotor_speed` (no successor: a row's speed is `RPM<id>` in the
run block), and `post.qsteady.validity_cells` and `post.axes.stability_force_coefficients`,
now private (the validity columns of the quasi-steady tables, and `CDS`, `CYS`, `CLS` of
every ACOEF file).

The public helpers that computed the columns of those writers are private too, and the old
names are refused by name: `GroupCoefficients`, `group_coefficients`, `polar_row`,
`polar_table_columns`, `polar_table_rows`, `drag_columned_rows`, `drag_columns_of` and
`group_polar_rows` of `post.polar`; `polar_axis_coefficients`, `rotor_in_plane_axes` and
`rotor_in_plane_loads` of `post.axes`; `rotor_coefficients` and `rotor_coefficient_columns`
of `post.rotor_table`; `unsteady_polar_file_name`; and `results.write_table`. Their values
are the columns of the FAM and group files (`post.axes.airframe_axis_coefficients` is the
public function of the axes columns), and a table is written with `results.to_csv`. Four
functions left with the SUPER file and the sweep table, refused by name in the same way:
`post.superfile.superfile_row`, `post.superfile.write_superfile_report`,
`post.superfile.union_the_workspace_knows` (every family is in `FAM-DIM` and `FAM-ACOEF`)
and `results.tables.write_sweep_table` (join the `TOTAL` group files; `Table.to_csv` writes
the derived `sweep_table`).

Those refusals also cover the former re-exports and bookkeeping helpers:
`results.tables.write_table`, `state_in_sweep_table` and `sweep_identifiers_held`;
`run.cli.SWEEP_TABLE_NAME` and `run.cli.write_sweep_table`; the old geometry
dispatcher `run.cli.GEOMETRY_COMMANDS` and `run.cli.cmd_geometry`; and the removed
forwarding promise `script.helpers.ANALYSIS_SETUP_VORTICITY_DRAG_BOUNDARIES`.
The current exception and warning classes, and the derived `sweep_table`
reader, keep their existing public bindings and object identity.
The `run.cli` and `script.helpers` reference pages now list their supported bindings
explicitly; the by-name retirement refusals remain available and require no further edit.

The writers of the 0.57.0 polar table and its file name are removed and refused by name,
in `post.polar`, `post.products` and `post`:

| 0.57.0 name | 0.58.0 |
| --- | --- |
| `write_polar_table`, one table with `DESCRIPTION`, `GROUP` and `CMB25` | the group files `polars/P<POL>-<GROUP>-DIM.csv`, `-ACOEF.csv` and `-RCOEF.csv` the post writes for each group |
| `write_recorded_polar`, the tables `<polar>_M<mach>_g<NN>.csv` of a recorded folder and its sections and plots tables | record the runs in a workspace and post them (`write_campaign_products` or `pyfs-matrix post`): the FAM and group files, `sections/` and `time_history/` |
| `polar_file_name`, `<polar>_M<mach>_g<NN>.csv` | `P<POL>-<GROUP>-<KIND>.csv`; a numbered group is `g<NN>` |
| `post.custom_polar.custom_polar_file_name` and its `post.products` re-export | `polars/P<POL>-<GROUP>-ACOEF.dat` beside the group CSV; the helper and its old alias are refused by name, while `read_custom_polar_format` and `write_custom_polar_format` remain available |
| `post.polar.POLAR_COLUMNS`, `post.products.POLAR_COLUMNS`, `post._sim.POLAR_COLUMNS` and `post.polar._POLAR_CONDITION_COLUMNS` | read `products.json` `run_block` and `kinds`, the column registry of the current files; the old tuples are refused by name |

### The tree

Repeated checks of the same coarse reference quantity and value now produce one
precision note per post. A later post reports its own note; mismatch warnings
and refusals keep their existing behavior. No input change is required.

| 0.57.0 file | 0.58.0 |
| --- | --- |
| `probes/<point>_plots.csv` | `time_history/<point>_plots.csv` |
| `probes/<point>_phase_locked[_<ALIAS>].csv` | `reductions/`, same name |
| `probes/<point>_per_revolution[_<ALIAS>].csv` | `reductions/`, same name |
| `sections/<point>_harmonics.csv` | `reductions/<point>_harmonics.csv` |
| `sections/<point>_disc_<ROTOR>_<QUANTITY>.csv` | `reductions/`, same name |
| `probes/<point>_time_average.csv` | retired: the window average of every family and group is its row in the polar files |
| `probes/<point>_per_blade_<ALIAS>.csv` | retired: each blade is a family row of `FAM-ACOEF` and `FAM-RCOEF` |
| `campaign_sweep.csv`, beside the products of a matrix | retired: each polar's `TOTAL` group files are complete, and [joining polars](pproc/index.md#joining-polars) stacks several |
| `probes/<point>_probes.csv`, `_probes_history.csv` | unchanged |
| `sections/<point>_sections.csv` | unchanged path; the identity columns changed, below |
| the solver's `_cp.txt`, a run record only | `sections/<point>_cp.csv`, new |
| `fields/`, `surfaces/`, `streamlines/`, `settings/`, `provenance/` | unchanged paths; the run block added where the file has a place for it |
| `products.json` | `schema_version` 2, and the tree, the kinds, the run block, the frames, the families, the groups and `migrated` |

The tables of `time_history/`, `reductions/`, `probes/`, `sections/`, `series/` and
`farfield/` take their header from the run block, then their own columns (a far-field
row takes the block of its point); a reduction that named its rotor by alias keeps
the alias and gains `ROTOR_ID` before it, and the sections table names it by `ROTOR_ID`
only (a rotor that declares no `id` is rotor 0). The averaged surface carries the run block as
Tecplot auxiliary data and VTK field data. The settings table opens each row with the run
block of its point, then `RUN_ID`; the `IDENTIFIERS` of the matrix follow `POL`. The
quasi-steady tables open each row with the block of its point.

| Earlier header | Now |
| --- | --- |
| `POL, REDUCTION, ROTOR, WINDOW, FIRST_STEP, LAST_STEP, STEPS, ...condition, XMOM...` | the run block, then `REDUCTION, ROTOR_ID, ROTOR, WINDOW` and the reduction's own columns; the window columns are in the block |
| `POL, STEP, FAMILY, PLANE, ROTOR, AZIMUTH, ...condition` of the sections table | the run block, then `FAMILY, FAMILY_ID, STEP, PLANE, ROTOR_ID, AZIMUTH`; `FAMILY` is the family as the OBJ or FSM names it and `FAMILY_ID` its index |
| `[sections]` with one file per point only | `[sections] split` chooses `point` (the default), `family` or `both`; any other value is refused naming the three |
| the plots history opening with `POL` and the export's header | the run block, then `Time-step` and the plotted columns |

The `time_average` and `per_blade` tables are no longer written, and a pproc that asks for
them is warned once. The file name of a reduction does not change.

## The mesh frame (0.58)

A mesh is expected in x aft, y right, z up. A mesh built in another axis-aligned
right-handed frame adds `mesh_frame = ["forward", "left", "up"]` (what its +x, +y and +z
point to) to its `boundaries.toml`, and is converted before the solver reads it. A mesh
that states nothing is read as before. A left-handed declaration, a saved simulation
declared in another frame and, before 0.59.0, an OBJ in another frame on the FSI
route or in `pyfs-mesh mark-boundaries` are refused.

## The averaging window spans whole blade passages (0.58)

The plan refuses an `unsteady_rotor` row whose `LAST_REVS_AVG` or `LAST_ITERS_AVG` is not a
whole number of blade passages, at least one, of every rotor the row turns. The refusal names
the nearest valid window; write it. A window that already spans whole passages needs no edit.

Rotor-block families absent from the mesh are ignored, by the same selection and plan-warning
rule as pproc families. One reference can list `families_blades = ["Blade1", "Blade2", "Blade3",
"Blade4"]` for both a wheel and a sector carrying only `Blade1`. On a `SYMMETRY: PERIODIC` row
the wheel count is the mesh-present blade families times `PERIODIC_COPIES`: that one-blade
sector with `PERIODIC_COPIES: 4` has four blades, not sixteen. No reference edit is needed.
The whole-passage gate, passage cuts, frames and qsteady records use that same count.
Rows omitting `PERIODIC_COPIES` retain the existing inference from the rotor block.

## The geometry commands move to pyfs-mesh, pyfs-geom and pyfs-fsi (0.58)

The `geometry` group of `pyfs-workspace` is gone: each of its verbs moved, with the same
arguments, defaults, outputs and exit codes, to the program for what it acts on. Mesh files and
the workspace geometry build go to `pyfs-mesh`, the IGES rewrite to `pyfs-geom`, the FSI beam
cut to `pyfs-fsi`. Every old form is refused by name, naming its new command, `--help`
included. Replace the program and keep the rest of the line.

| Old form | Write instead |
| --- | --- |
| `pyfs-workspace geometry refine`, `prepare-to-refine`, `audit`, `inventory`, `degenerate` | `pyfs-mesh refine`, `prepare-to-refine`, `audit`, `inventory`, `degenerate` |
| `pyfs-workspace geometry trailing-edge`, `convert2midnodes`, `identify-te`, `collapse-te` | `pyfs-mesh trailing-edge`, `convert2midnodes`, `identify-te`, `collapse-te` |
| `pyfs-workspace geometry visual-inspect`, `merge`, `scale`, `morph`, `repitch`, `hub-rings` | `pyfs-mesh visual-inspect`, `merge`, `scale`, `morph`, `repitch`, `hub-rings` |
| `pyfs-workspace geometry sector-to-wheel`, `sector-remesh`, `power-off-body`, `prop-slice` | `pyfs-mesh sector-to-wheel`, `sector-remesh`, `power-off-body`, `prop-slice` |
| `pyfs-workspace geometry iges-grid`, `mesh`, `mesh-generated` | `pyfs-mesh iges-grid`, `mesh`, `mesh-generated` |
| `pyfs-workspace geometry mark-boundaries`, `export-surface-mesh`, `build`, `accept`, `from-sidecar` | `pyfs-mesh mark-boundaries`, `export-surface-mesh`, `build`, `accept`, `from-sidecar` |
| `pyfs-workspace geometry iges-convert` | `pyfs-geom iges-convert` |
| `pyfs-workspace geometry beam` | `pyfs-fsi beam` |
| `pyfs-matrix refine`, `audit-mesh`, `inventory`, `degenerate` | `pyfs-mesh refine`, `audit`, `inventory`, `degenerate` |

Only `build`, `mark-boundaries` and `export-surface-mesh` with `--apply` need the solver; every
other `pyfs-mesh` verb runs without one. Scripts that call `pyflightstream.run.mesh_cli.main`,
`pyflightstream.run.geom_cli.main` or `pyflightstream.fsi.cli.main` take the same argument
lists without the leading `geometry`.

## The records, storage and query verbs move to pyfs-workspace (0.58)

`pyfs-matrix` keeps the verbs that need a matrix to know what to do, and `status`: `plan`
(and `inspect-setups`), `run`, `collect`, `post`, `noise`, `plot-sweeps`, `support` and
`status`. The verbs that act on what the workspace already holds, whichever matrix wrote
it, are `pyfs-workspace`'s, with the same names, arguments, defaults, outputs and exit
codes; the settings files, the two matrix homes of `--matrix`, the `--runs` check and the
live log of `sync`, `restore`, `free-space` and `delete-sims` apply as before. Every old
form, the flag form `pyfs-matrix --workspace W --free-space m001` included, is refused by
name, naming its new command. Replace the program and keep the rest of the line.

| Old form | Write instead |
| --- | --- |
| `pyfs-matrix space-in-use`, `free-space`, `delete-sims`, `sync` | `pyfs-workspace space-in-use`, `free-space`, `delete-sims`, `sync` |
| `pyfs-matrix --workspace W --free-space m001` (and `--space-in-use`, `--delete-sims`, `--sync`) | `pyfs-workspace --workspace W --free-space m001` |
| `pyfs-matrix restore`, `rebuild`, `mark-failed`, `mark-converged`, `search-log-batch` | `pyfs-workspace restore`, `rebuild`, `mark-failed`, `mark-converged`, `search-log-batch` |
| `pyfs-matrix show`, `log`, `trace`, `history`, `diff` | `pyfs-workspace show`, `log`, `trace`, `history`, `diff` |

## Removed forms (0.58)

| Old form | Write instead |
| --- | --- |
| `analysis_setup(script, vorticity_drag_boundaries=...)` | `solver_settings(script, vorticity_drag_boundaries=...)` |
| `plan_matrix(..., fs_version=...)`, `run_matrix(..., fs_version=...)` | `default_fs_version=...` (the `pyfs-matrix` option `--fs-version` is unchanged) |
| `pyfs-matrix refine`, `audit-mesh`, `inventory`, `degenerate` | `pyfs-mesh refine`, `audit`, `inventory`, `degenerate`, with the same arguments |
| `pyfs-matrix visual-inspect` | `pyfs-matrix plot-sweeps`, with the same arguments; the figure is still written to `post/visual-inspect/<name>.pdf`, and `pyfs-mesh visual-inspect` is unchanged |
| `pyflightstream.post.inflow_tools.StationHarmonics` | `InflowStationHarmonics` |
| `[hub_rings] width` | `[hub_rings] band_width` |
| `pyfs-mesh refine --chordwise`, `--spanwise`, `--keep-first-row`, `--out-dir` | `--normal`, `--parallel`, nothing (a row kept at an interface is its own family, selected by `--families`), `--out` |
| `pyfs-mesh audit --csv` | `--out` |
| `refine_mesh(chordwise=, spanwise=, keep_first_row=)`; family keys `chordwise`, `spanwise`, `keep_first_row` | `normal=`, `parallel=`; keys `normal_factor`, `parallel_factor`; a kept row is its own family |
| `kind = "normal"`, `kind = "unsteady"` of `[[probes]]` and `[volume_section]` | `kind = "default"`, `kind = "instantaneous"` |
| `pyfs-workspace archive ROOT SIM_ID` | `archive SIM_ID --workspace ROOT` |
| `sector_to_wheel(hub=...)`, `pyfs-mesh sector-to-wheel --hub` | `center=...`, `--center X Y Z` |
| `pyfs-matrix run --sweep-csv`, `run_matrix(..., sweep_csv=...)`, `run_campaign(..., sweep_csv=...)`, `pyflightstream.run.SWEEP_TABLE_NAME` | none: the run writes no campaign table; join the `TOTAL` group files of the polars ([joining polars](pproc/index.md#joining-polars)) |
| setup `physics_auto_trailing_edges`, `physics_auto_wake_nodes` | the boundaries file: a `[trailing_edges.<label>]` entry with `detect = "auto"` and `type = "STANDARD"`, and `wake_termination_nodes = "auto"` on that entry ([one home per condition](boundary-conditions.md#one-home-per-condition)) |
| setup `sonic_velocity_m_per_s` | nothing: the speed of sound follows from the air state of the flight-condition columns |
| setup `symmetry_loads` | the run matrix row's `SYMMETRY_LOADS` column (`true` or `false`) |
| pproc `base_regions` | `[base_regions.<family>]` in the boundaries file, or the row's `BASE_REGIONS` column for a per-row choice |
| setup `thin_boundaries` | `thin_boundaries = [...]` in the geometry's boundaries file, the same boundary names |

The setup keys `valarezo_separation_boundaries`, `crossflow_separation_boundaries` and
`axial_separation_families` remain accepted on older builds whose command database rows
carry their commands (26.100 and earlier). On 26.101 and later they are refused at plan;
declare separation through the named models `airfoil_separation`, `bulk_separation`,
`axial_vortex_separation`, `cylindrical_bulk_separation` or `stratford_bulk_separation`.
These are model declarations, not a direct rename of a boundary list; see
[boundary conditions](boundary-conditions.md).

## 0.57.0

The changes that need an action or a decision when moving from 0.56.0 to 0.57.0 follow, one section each.

## gmsh is a dependency of the package (0.57)

`pip install pyflightstream` now installs gmsh, the geometry kernel, so the whole geometry
path runs from a default install. Nothing changes in your commands. The `gmsh` extra still
resolves, installs nothing more, and is removed at 0.60.0; replace
`pip install "pyflightstream[gmsh]"` with `pip install pyflightstream`. gmsh is licensed
GPL-2.0-or-later and comes from its own distribution; the package code stays MIT and the
wheel does not embed gmsh. On Linux, gmsh needs the system libraries `libglu1-mesa`,
`libxcursor1`, `libxft2` and `libxinerama1`; without them the kernel stages stop with a
message naming the library that failed, and the stages before the kernel still run.
The floor is gmsh 4.15.1: the wing-body meshing of 0.57.0 fails on gmsh 4.13 and 4.15.0;
upgrade an older gmsh with `pip install "gmsh>=4.15.1,<5"`.

## IGES kernel runs in a worker (0.57)

`iges-grid` and `iges-convert` run the geometry kernel in a worker process. Results and
outputs are unchanged. A kernel fault now ends the command with a refusal that gives the
cause (exit code 2, nothing written) instead of ending the whole process; start the command
again after fixing the IGES file. Each run starts one extra Python process, a second or two
of start-up.

## Trailing-edge and base-region names (0.57)

A trailing-edge entry and a base region that share one name are no longer merged into one
declaration. The base region keeps its edge ordering and the entry keeps its own; wheel
point files written under one name for both now take the role in the second name
(`<out-stem>.base.<name>.te.txt`). Names that were unique keep their file names.

## IGES half-model symmetry (0.57)

`iges-grid` no longer infers a plane of symmetry from the open nodes. A half model that was
mirrored automatically now needs `[defaults] symmetry = "y"` (or `"x"`, `"z"`) in `grid.toml`;
the default `"none"` mirrors nothing, so a half model without it may keep or remove other
inner faces than in 0.56. The record states the `symmetry` used.

## IGES name encoding (0.57)

`geometry iges-grid` and `geometry iges-convert` take `--name-encoding` (Python:
`name_encoding=`), default `latin-1`, which keeps the former reading of every name. Names
written in UTF-8 now decode with `--name-encoding utf-8` instead of appearing as mojibake and
failing to match component tables. A name invalid in the stated encoding is refused, never
replaced.

## Coordinate and band names (0.57)

Use `[hub_rings] band_width` and `geometry sector-to-wheel --center X Y Z`; Python
callers use `sector_to_wheel(..., center=(x, y, z))`. The former `[hub_rings] width` key
and the former `--hub` flag and `hub=` argument were accepted with a warning in 0.57.0;
from 0.58.0 each is refused, and the refusal names the new spelling. Reports retain their
existing keys. Each hub-band route keeps its units, defaults and
capping. `wheel.center` remains independent of `repitch.reference_point`; a missing
center uses the origin, never the pitch datum.

The fixed synthetic trailing-edge QA probe now checks for a finite midpoint within
1e-6 metres per coordinate after confirming stored units and edge identity. This is
a fixed coordinate-identity allowance, not an aerodynamic accuracy claim.
The verdict uses unrounded saved midpoints; observation reports retain their existing rounding.
An empty or wrong-edge result is False; missing or incomparable saves and already-marked
baselines are None. Additional marked edges do not invalidate a target match.

## Generated-geometry records (0.57)

A row whose geometry cannot be generated is recorded with the status `GEOMETRY_FAILED`, and
a reader older than 0.57.0 refuses a `runs.json` that holds it. Read such a record with
0.57.0 or later.

## One-face tip cap (0.57)

The default `flat` tip and root cap of a lifting surface is one planar face bounded by the end
section outline, named `tip_cap` (`root_cap`), where earlier versions wrote three faces
(`tip_cap_nose`, `tip_cap_upper`, `tip_cap_lower`) and the mesher read nine patches. A script
or a mesh control that names the three old faces must name the one cap face. The `rounded`,
`ridged` and `exact_loft` cap types are unchanged.

## FSI torsion load and the section moment (0.57)

Without a separation model, the exported section `Moment`, and the sections table's `My_int`
that integrates it, is about the simulation's moment reference point, not each station's
quarter chord. A `My_int` read as a quarter-chord moment needs `X_QC Fz - Z_QC Fx` (times the
strip length) added. The fixed-wing FSI route now moves the moment to the quarter chord with
that transfer, and from there to the pitch axis, so `moment_pa_nm_per_m`,
`moment_ea_nm_per_m`, the beam's torsion load and the twist change for a wing whose cut frame
sits off the pitch axis: rerun such a fixed-wing FSI study. A cut frame on the pitch axis, the
rotor route and the values of the sections table are unchanged.

## Mesh controls and IGES model space (0.57)

`mesh_generated` (`geometry mesh-generated`) given mesh controls in the strategy form (explicit
chordwise and spanwise tables) now meshes by strategy 1; the earlier controls are still
accepted. An IGES export asked for model space (PREF 2) or either space (PREF 3) now writes
PREF 1, with a warning naming the replacement.

## New geometry commands (0.57)

`pyfs-geom` runs the geometry pipeline (`run`, `doe`, `validate`, `configurations`, `stages`,
`schema`, `identify`, `check`, `add-control-surface`, `split-symmetry`). It replaces the
`generate`, `identify`, `check` and `schema` verbs of `pyfs-workspace geometry`, which were
never released. `pyfs-workspace geometry` gains `mesh` (meshes a parametric configuration by
strategy 1), `scale` (scales an OBJ or an `.fsm` about a point) and `prop-slice` (cuts a
propeller at radial stations and writes the definition that rebuilds it). Nothing existing
changes; each is a new command.

## Which version are you on

Read the section for each release after the version used by the workspace, in
ascending order. The current package provides only `pyfs-workspace migrate`,
for the workspace format used since 0.38.0. Earlier conversion commands below
describe the older releases that supplied them.

## 0.56.0

`geometry repitch` now keeps the face order of an OBJ whose family returns after another
family. 0.55.1 wrote one block for each family there and moved faces with exit status 0;
results depend on face order, so run `repitch` again on such a source and rerun what used
its output.

The boundaries file `repitch` wrote beside an OBJ in 0.55.1 does not read back. Run
`pyfs-workspace geometry inventory <out.obj> --refresh` on it, or run `repitch` again to a
new `--out`; an output with a space in a family name needs the second.

`[repitch] hub_method` defaults to `"auto"`: a hub without two complete quad rings around a
root is remeshed around it where 0.55.1 refused. State `hub_method = "rings"` to keep the
refusal. A `[repitch]` table written for 0.55.1 otherwise reads and turns as before.

Mesh quality no longer stops `geometry repitch` or `geometry hub-rings`, and a face that
`geometry collapse-te` turns over no longer stops it: the mesh is written, the warning gives
the numbers, and the record's `checks.passed` is false with `checks.warnings` listing them. A
script that relied on exit status 2 and no file now reads `checks.passed`. Broken input and
broken invariants still refuse. The periodicity check of `repitch` reads the blades and the
hub only and warns where the source's blades and hub were not periodic either; the ring route
refuses an edge over two faces only at a node it moves.

`geometry mark-boundaries` marks explicit wake-termination nodes together with `merge_into`
on FlightStream 26.124, 26.125 and 26.127. On another build that pair is still refused, in
new words that name the measured builds.

`geometry power-off-body` on a sector marked with `merge_into` writes the body, with a warning
naming the merged families, where 0.55.1 wrote nothing and exited 2.

`geometry sector-to-wheel` states `wake_terminations`, `"carried"` or `"dropped"`, in
`<out>.wheel.json`. The OBJ route carries a sector's wake terminations by default, as before;
`--no-wake-terminations` drops them.

Saved simulations of FlightStream 26.127 are read by the saved-simulation readers and by the
saved routes of `sector-to-wheel`, `sector-remesh`, `power-off-body` and `repitch`, which write
their outputs in that build's form.

`geometry iges-grid` and `geometry iges-convert` need the optional extra:
`pip install "pyflightstream[gmsh]"`. The base install is unchanged.

## 0.55.1

Planning now refuses a full wheel whose `families_blades` list disagrees with
geometry by more than a quarter blade pitch. Write the computed order printed
by the refusal, then plan again. Family aliases and case-insensitive names
resolve to their selected surfaces. Changing `rpm_sign` does not fix an order.
Missing geometry and uneven spacing warn; a sector is not mistaken for a wheel.

On mirrored rows, `T_NEAR_N`, `Q_NEAR_NM`, `DT_WAKE_COUNTS` and
`DQ_WAKE_COUNTS` compare one rotor with one rotor. Torque is about the hub;
without suitable blade cuts or a surface re-cut it is unavailable. Friction is
stated separately from inviscid W. Repost stored exports. C on a mirror row
with `SYMMETRY_LOADS` false uses half-model coefficients and diagnostics.

Rotor sections use `induction = "all"` by default; select `"rotor"` for the
former rotor-only wake selection. Repost to update chord-line endpoint samples.
These changes do not make thrust independent of the surface solution.

`--force-rerun-all` can rerun SUBMITTED points. It warns but does not cancel
their queued jobs; check and cancel those jobs before resubmitting.

The polar and super-file migration below applies to every A/B/C/D/W method.
`<entry>` is replaced by the actual target (net becomes TOTAL); an entry suffix
follows the row's declared method count. Long-table column names are unchanged.

| Old polar/super column | New polar/super column |
|---|---|
| `CL_T_<method>_<entry>` | `CL_FF_<method>_<target>` |
| `CDI_T_<method>_<entry>` | `CDI_FF_<method>_<target>` |
| `E_T_<method>_<entry>` | `E_FF_<method>_<target>` |

Other fields were not projected by 0.55.0. Their new projections are:

| Existing long-table field | New polar/super column |
|---|---|
| `CY_T` | `CY_FF_<method>_<target>` |
| `CDI_T_ISOLATED` | `CDI_ISOLATED_FF_<method>_<target>` |
| `CDI_T_QERR` | `CDI_QERR_FF_<method>_<target>` |
| `CDI_T_VORT` | `CDI_VORT_FF_<method>_<target>` |
| `ETA_FF` | `ETA_FF_<method>_<target>` |
| `ETA_FF_CORRECTED` | `ETA_CORRECTED_FF_<method>_<target>` |
| `<other quantity>` | `<other quantity>_FF_<method>_<target>` |

The last rule preserves units, including `T_WAKE_N`, `Q_WAKE_NM`,
`T_NEAR_N`, `Q_NEAR_NM`, `P_AXIAL_W`, `P_SWIRL_W`, `P_CROSSFLOW_W`,
`P_TOTAL_W` and `P_TOTAL_CORRECTED_W`. Additional diagnostics now reach each
family, blade and rotor target; do not add a rotor aggregate to its blades.

A target whose spelling already contains an entry suffix can collide with a
generated name. The later cell now appends its entry name until unique, with
a warning naming both cells. No value is dropped and normal names are unchanged.
Collision checks also cover the table writer's comma and quote normalization.

Far-field columns in polars, unsteady polars, merged polars and super files now
use `<QUANTITY>_FF_<METHOD>_<TARGET>`, including family, blade and rotor targets.
For example, `CDI_T_B_wake` becomes `CDI_FF_B_TOTAL`; `CDI_FF_B_W` holds family W.
Repost stored exports and update selectors: every column of a method with multiple declared entries now keeps its entry suffix across all points, such as `CDI_FF_C_TOTAL_c05`, with missing cells empty.
Long far-field tables and
`rotor_sections` names retain their existing forms. See
[the quantity mapping](definitions/the-far-field-family.md).

Trefftz B now anchors rotor blade circulation at the free tip, following the wing
convention. W retains its own treatment. Run `pyfs-matrix post` on stored exports
to update B's blade, rotor and TOTAL values; no new solve or plan is needed.

## 0.55.0

A row may state `IDENTIFIERS: {FLAP:0,TESTE:10}` in `VAR_NAMES_VALUES`: columns of every table the
post writes for its polar, right after `POL` (and `ROTOR`), which nothing of the run reads. A matrix
that states none writes every product as before, and a plan keeps recording the plain SHA-256 of
that matrix as `matrix_sha256`, now with `matrix_form_sha256` beside it, so with a plan of this
release the key does not make the plan stale whatever spaces end the matrix's rows. A plan written by
an earlier release holds only the first. If some rows of the matrix end in spaces and others do not,
adding the key makes `pyfs-matrix run` refuse with "the matrix changed since it was planned"; one
`pyfs-matrix plan` settles it, and nothing runs again for it. A script that reads a table by position needs no change until a row states one, and
after that reads by name (FR-3560 to FR-3570).

`[products] merged_polar = true` (default false) writes
`polars/P<sim>_<name>_merge.csv` beside the unsteady polar: its rows with the columns of the
simulation's rotor tables, joined by run, and each `[products.rotate_columns]` entry,
`COLUMN = "<alias>:<AXIS>"`, as a column holding that `ROTATE` angle in degrees (FR-3511, FR-3512).

`pyfs-workspace geometry merge` no longer refuses an `--out` not named `.obj`: it warns and writes
that name's `.obj` form, so a script should read the `.obj` (FR-3543).

The saved route of `pyfs-workspace geometry sector-to-wheel`, `sector-remesh` and `power-off-body`
now reads a save whose first line is `2612,0` (build 10052026, 26.125) that holds base regions, which it warned as not recognized
(FR-3550). A wheel written earlier from such a save, with a single base region, off the blades, holds
`0,` in place of the last physics row `0`; write it again. The wheel now compares each row it copies
with the sector's and writes nothing if one differs, and rows after the codes outside the measured
layout are warned as not recognized. Wheels of the other heads are unchanged, byte for byte.

## 0.54.0

Every new verb and setting is off unless it is called or stated, so a workspace
upgraded from 0.53.x plans and runs as before, apart from the 26.100 warning
below.

New verbs of `pyfs-workspace geometry`, none of which starts a solver:

- `sector-to-wheel <sector.obj|sector.fsm> --copies N --blades FAMILY ...` copies
  one sector about an axis (`--axis`, `--center`) into a full wheel, merging the seam
  nodes within `--tolerance`. An OBJ gives an OBJ, a boundaries file, one rim
  points file per rim per blade and `<out stem>.wheel.json`; a saved simulation
  gives a saved wheel. A layout the reader does not recognize is warned, nothing
  is written and the exit code is 2 (FR-3460 to FR-3469).
- `merge a.obj b.obj --threshold T --adapt OBJ --out OBJ` joins two trimmed OBJ
  along their open boundaries and writes `<out stem>.merge.json`; a threshold
  that finds no interface warns, writes nothing and exits non-zero
  (FR-3480 to FR-3488).
- `sector-remesh <sector.fsm>` rebuilds a saved sector's blade, spinner and
  nacelle as full-quad surfaces and writes `<out stem>.remesh.json`;
  `power-off-body <sector.fsm>` writes the matching body, merged across
  `--copies` sectors, and `<out stem>.body.json`. Another topology is warned by
  name and writes nothing (FR-3490 to FR-3499).

`pyfs-workspace geometry inventory <mesh> --refresh` rewrites only `mesh_faces`,
`boundary_faces` and `mesh_sha256` of an existing OBJ sidecar and keeps every
other line. The marking errors for a missing or stale field name it (FR-3479).

New public names, importable from `pyflightstream.workspace`: `sector_to_wheel`
and `WheelResult`, `merge_objs` and `MergedMesh`, `sector_remesh`,
`power_off_body` and `RemeshResult`.

`[products] rotor_cn_slope = true` (default false) wrote
`polars/P<sim>-<ALIAS>_cn_slope.csv` beside each rotor table: per advance ratio,
the secant slope of `CN_<ALIAS>` against `ALPHA` between the two rows of lowest
distinct `|ALPHA|`. Since 0.58.0 the post writes no slope table: it warns and names
the skip under `polars/<sim>#rotor_cn_slope` in `products.json`, until PFS-2241 reads
the slope from the rotor group RCOEF files (FR-3839, FR-3502, FR-3503).

FlightStream 26.100: `geometry mark-boundaries` marks a file entry by one
vertex file and one `TRAILING_EDGES_IMPORT` per rim, all before the first base
region, and the probes of that build open `--apply` for it; detection entries and
`auto` wake-termination nodes stay refused at `--apply` until their commands are
verified there (FR-3470). Setting
`MARKING_ROUTE_26100` to `"direct"` makes the pass warn, name
`geometry sector-to-wheel` and write nothing (FR-3471). A row that states
`airfoil_separation` on 26.100 is warned with `NotApplicableWarning`, the command
is not emitted and the row runs with no separation model; 26.101 and later are
unchanged (FR-3476).

`pyfs-matrix restore products` and the copy of `post/` by `pyfs-matrix sync` now
replace `post/<matrix>/products.json` under the lock a post holds, and
`visual-inspect --finished-by` accepts only `products` or `sims` (FR-3500,
FR-3509).

## 0.53.0

Every new setting is off unless a row or the FSI input states it, so a workspace
upgraded from 0.52.x plans and runs as before, apart from the warnings below.

The matrix keys `FSI_START_REV` and `FSI_START_ITER` set when the structural
solver starts for one row, in place of the FSI input's
`wake_development_revolutions`. `FSI_START_ITER` is a time step that converts to
revolutions through the row's `DELTA_THETA`; a row stating both warns and uses
`FSI_START_ITER`. The start applies to `unsteady_rotor` rows and is warned and
skipped elsewhere. The effective provenance carries a `structural_start` record
when a row states one (FR-3412).

On 26.127, an `unsteady_rotor` row that morphs with RBF, the default route, is
emitted as before and warned once: the solver places the morphed blade at its
import azimuth once a non-zero field is written. Direct DEFLECTED with the
solver-frame compensation keeps the blade in place (FR-3413).

The solver-frame compensation of the Direct routes is requested with
`solver_frame_compensation = true` under the FSI input's `[config]`, and only
there. Requested on another build, on the
RBF route, on another workflow or on a rotor turning about -X, it is warned and
skipped. `fsi-provenance.json` records the value, its origin and whether the run
applied it (FR-3415).

`fsi-provenance.json` also carries a `blade_mesh` record (the mesh file's unit,
the hub and whether the row moves the mesh). Run a point again to stage it: the
new post product `placement_check`, written to
`structure/<point>_placement_check.csv` for every coupled `unsteady_rotor` point
that exported its section cuts each step, reads it, and a point staged without
it states its steps not judged with the reason and is warned once (FR-3416).

A coupled `unsteady_rotor` or `qsteady_rotor` row whose contours lie more than
5 mm off blade one's cut of an OBJ mesh is warned, naming each station; nothing
is refused. `pyflightstream.fsi.sections.place_on_mesh_cut` writes the input
with the contours moved onto the cut (FR-3417).

A refinement writes each level inside a staging folder named from the first
eight characters of the level's name (`wing_R2.partial-<random>` for `wing_R2`).
Level folders and files are named as before; a script that read the staging
folder by the full level name reads the shortened one (FR-3414).

## 0.52.1

A coupled `unsteady_rotor` row on a saved simulation, or with symmetry copies,
is planned and built, with a warning naming what is not measured; it was
refused. `export_surface_before_call = true` under the FSI input's `[config]`
exports the blade surface before each structural call (FR-3408).

A run whose solver log says `Unsteady solver run aborted!` is now
`FAILED_EXECUTION`, where it was recorded `CONVERGED`: run such a point again
(`pyfs-matrix run ... --force-rerun <point>`) before posting it (FR-3409).

Direct morphing reads the solver's aerodynamic nodes file as the solver
writes it; every direct morphing call failed at the first structural call
before. Rerun a direct morphing row that failed that way (FR-3410).

## 0.52.0

FlightStream 26.127 (vendor 26.12, the corrected build of 2026-10-30) is a
supported build. To run on it, add its executable to `inputs/executables.toml`
under `"26.127"` and set `FS_BUILD` to `26.127` in the matrix rows, or pass
`--fs-version 26.127`; then plan again. Its solver prints the same release and
build number as 26.126 (2612, build 10282026), so a log cannot tell the two
apart: name the executable of the build the rows state, and compare 26.126 and
26.127 results only as two builds, never as one series (FR-3406).

## 0.51.0

FlightStream 26.126 (vendor 26.12, build 10282026) is a supported build. To
run on it, add its executable to `inputs/executables.toml` under `"26.126"` and
set `FS_BUILD` to `26.126` in the matrix rows, or pass `--fs-version 26.126`;
then plan again. Results from 26.125 and 26.126 are separate builds: compare
them only as two builds, never as one series (FR-3402).

A refined level also writes `<level>.fs.nodes.txt` and
`<level>.<family>.fs.nodes.txt`; a boundaries file's `wake_termination_nodes`
can name one of them (FR-3401).

## 0.50.3

A level whose `[[perimeter]]` list names a front and a rear panel in
`te_families` now writes the rear panel's own trailing edge to its
`<level>.<family>.te.txt` and to the level's `te.txt`, where 0.50.2 wrote the
hinge; a curved trailing edge also keeps every coarsened interval. Refine the
level again to regenerate the trailing-edge files (FR-3400).

## 0.50.2

`refine --visual-inspect` now writes `<level>.refine-governors.pdf` beside the
level's `refine.json`, where it wrote `<level>.inspect.pdf`; open the new file
where the old one was read. It starts with a summary of the governing families
and one page per governing family and direction, then the patches and
directions pages as before. The standalone `visual-inspect` command still
writes `<mesh>.inspect.pdf` (FR-3398).

A grid family that was split into patches of one interval at a neighbour's
extra node now coarsens as the macro it came from; a level refined again with
0.50.2 can have fewer faces on such families than the same level refined with
0.50.1 (FR-3397).

A grid macro beside a one-element strip whose two long sides are reference
lines (a blunt trailing-edge base, or a strip between two lines of a
`[[perimeter]]` list) coarsens in the parallel direction again, as it did
before 0.49.0; from 0.49.0 to 0.50.1 every station was cut and the parallel
factor changed nothing. An undeclared strip follows its band's parallel count
with its one interval across. A level refined again can have fewer faces
on such families; state factor 1 on a family whose counts must hold (FR-3399).

## 0.50.1

A matrix row whose `ROTATE` or `TRANSLATE` AXIS is not of the form frame-axis
(as `NAC-Y`) now warns and is skipped while the other rows plan, where it
refused the whole matrix; correct the AXIS to plan the row. A malformed row of
another matrix of the workspace no longer stops a plan. Use
`--warning-refusals` to restore the refusal (FR-3391).

## 0.50.0

Use Python 3.12 or newer (`>=3.12`), with no Python upper bound.
The Python floor remains 3.12; CI tests Python 3.12.

Runtime dependencies and the `pandas`, `fsi` and `excel` extras now have
explicit upper bounds: NumPy and Pydantic `<3`, PyYAML `<7`, matplotlib `<4`,
rtree and SciPy `<2`, pandas `<3`, and PyNiteFEA `<4`. The existing trimesh
`<6` and XlsxWriter `<4` bounds remain. PyYAML gains the floor `>=6.0.1`; the NumPy
floor rises to `>=2.4` (PyNiteFEA 3, the `fsi` backend, requires it); and the
Pydantic and rtree floors rise to `>=2.10.4` (the package uses `ModelWrapValidatorHandler`,
first exported in 2.10.4) and `>=1.1` (rtree 1.0 offers no Python 3.12 wheel). See [installation](install.md) for the full
ranges. Recreate environments within these bounds before upgrading.

- Opt in to component-wide directional governors with `prepare-to-refine
  --keep-within-component` or `refine --keep-within-component`. Preparation
  persists `keep_within_component = true` under `[refine]`. Without the option
  or without `[components]`, refinement retains the earlier behavior (FR-3320).
  Tube governors count complete closed rings; inherited factors below a tube's
  representable minimum are raised with a warning (FR-3322).
- Use `refine --audit-off` or `refine_mesh(..., audit=False)` to defer the
  level audit. The record says it was skipped and the console prints how to
  run it later; auditing remains on by default (FR-3321).
- Colliding family output stems, such as `nodes`, are warned and renamed
  to a safe stem such as `nodes_family`. Read `renamed_family_outputs` in
  `refine.json` for the mapping; family identities are unchanged (FR-3319).
- The requirements now retire the remaining periodic-correspondence and
  keep-row tag promises from the routes removed in 0.48.0, keeping their IDs
  reserved. Remove the old `[periodic]`, `[trailing_edge]`, `keep_first_row`,
  `trailing_edge_direction`, `axial`, `circumferential`, `axis` and `origin`
  entries from refine files: each is warned and skipped, including empty
  values. Use `[[perimeter]]` for trailing-edge lists and a separate family
  with `method = "keep"` for an interface row (FR-3311 to FR-3317).
- A member whose own factors differ from its component governors' is warned,
  naming both (FR-3323).
- Power-off `unsteady` rows that declare a rotor and state its speed
  (`ADVANCE_RATIO` or `RPM`, with `CLOCK_MOTION` where several rotors are
  declared) run on the clock of their `unsteady_rotor` twin: the same step,
  revolution keys and averaging windows (FR-3360 to FR-3364). Without a speed,
  revolution keys warn and are skipped.
- Rotorless `unsteady` rows place every declared rotor's RMRP beside its hub;
  an explicit `RPM` turns the frame alone (FR-3350, FR-3351).
- `qsteady_rotor` W wake loads use the whole wheel's blade count on periodic
  sectors and the reversed qsteady circulation sense. Re-run the post of
  earlier qsteady W results; unsteady wake loads are unchanged (FR-3353).
- New and optional: `products.trim_moment` and `products.trim_axis` (defaults
  keep existing trim tables), and `[[polar_at]]` to sample finished polars
  (FR-3340 to FR-3349).
- `--warning-off` before the subcommand of any console program, `[log]
  warnings = false` or the `console_warnings` option hides warnings on the
  console; recorded warnings stay and refusals remain errors (FR-3395).
- Unknown keys, families and `--sims` ids name the closest known name; an
  unknown id beside known ones warns and is skipped (FR-3373, FR-3379 to
  FR-3384). An unregistered option key given to `set_option`,
  `reset_option` or `option_context` warns and is skipped (FR-3388).

Unregistered row keys, keys of another run type, and retired
`WINDOW_STEPS`, `WINDOW_REVOLUTIONS` and `WINDOW_DEGREES` entries now warn and
are skipped. Correct their spelling or use the replacement the warning
names. Required values and contradictory statements still refuse. Set
`warning_refusals=True` to restore the former refusal behavior.

Unknown keys and tables of a cost file or an HPC profile warn and are skipped
in the same way.

Use the global `--warning-refusals` flag before a `pyfs-matrix` or
`pyfs-workspace` subcommand to restore refusals for demoted input warnings.
Python callers can use `option_context("warning_refusals", True)` or the
`warning_refusals=True` keyword on `plan_matrix`, `run_matrix`,
`write_campaign_products`, `refine_mesh` and `prepare_to_refine`.
The keyword applies only during that call, including when it fails.

## 0.49.0

matplotlib, rtree and scipy come with the base install, so the `plot` and `geom`
extras no longer exist.

- Drop `plot` and `geom` from your install lines: `pip install
  "pyflightstream[dev,fsi]"` replaces `pip install
  "pyflightstream[dev,plot,geom,fsi]"`. An old line that still names them
  installs the package, and pip prints a warning that the extra does not exist.
- `--png` of `geometry build`, `geometry visual-inspect`, the probe geometry
  gate and the remesh of a refinement run on the base install; none refuses
  for a missing extra any more.
- `GeometryEngineMissingError` (of `pyflightstream.exceptions` and
  `pyflightstream.probes.geometry`) and `require_geometry_extra` (of
  `pyflightstream.probes.geometry`) are retired: reaching
  for one raises `RetiredAttributeError` with a message, because nothing raises
  or needs them (rtree and scipy are core dependencies). Drop the except clause
  or the call. `refuse_before_running` of the geometry build no longer takes
  `png`.
- `post` writes `superfile-<release>.json` and `sections-<release>.json` in
  `post/<matrix>/reports/` instead of the workspace's `reports/` folder.
  A workspace posted before keeps its `reports/` folder as it was, and a
  whole post writes the reports in the new folder. `superfile_report` and
  `sections_report` in `products.json` name the file the post kept, so a
  `post --sims` that leaves a report as it was still names the old folder
  until the next whole post.
- `refine` no longer refuses a grid factor below the least its grid allows: it
  is raised to that least with a warning. Pass `--strict-factors` to keep the
  refusal (`refine_mesh(force_factors=False)` in Python); `--force-factors` can be
  dropped from command lines.
- `geometry identify-te` without `--families` maps only the quad families
  (quadrilaterals at least 80 percent of the faces); pass `--all-families` for
  the earlier output.

- A refine file names the governing patches per direction:
  `governing_parallel = true` and `governing_normal = true` (both may sit on one
  patch). `governing = true` is still read as both, with a warning.
- A family the refine file does not declare, or one written `method = "keep"`,
  is copied unchanged unless a curve it shares with a refined family changes
  count; then a grid changes only the bands that cross that curve and a mixed
  family is remeshed only in the band beside it, recorded under `continuity` in
  `refine.json`. Write `method = "grid_auto"` to make a grid follow the governing
  factors in both directions; `prepare-to-refine` writes its followers that way.
- `prepare-to-refine --visual-inspect` and `refine --visual-inspect` write the
  inspection PDF (a patches page and a directions page per family); a refusal
  after the mesh is read writes `<stem>.refine-refusal.pdf` beside it.

## 0.48.0

The refinement is described by a reference perimeter and two factors along and
across it. Nothing below refuses an existing file: each earlier key is warned
and skipped, or read under its new name.

- A grid's two factors are `parallel_factor` (along the reference perimeter)
  and `normal_factor` (across it); the command takes `--parallel` and
  `--normal`. `spanwise` and `chordwise` (key, flag and keyword) are read as
  `parallel_factor` and `normal_factor`, with a warning; level tags are
  unchanged. They no longer need a trailing edge.
- Trailing edges come from `[[perimeter]]` node lists saved from an ANSA SET
  (`file`, `export_te_per_family`, `te_families`, `aft`). A `[trailing_edge]`
  table is skipped with a warning: list its nodes in a `[[perimeter]]` file
  with `export_te_per_family = true`, or convert a node list with
  `pyfs-workspace geometry convert2midnodes`.
- A family given a directional factor, or `method = "grid"`, whose grid is
  not recovered is refused unless `--accept-remesh` (`accept_remesh=True`)
  remeshes it with `factor`. An entry the refinement does not know (a table,
  a key, a family or a member the mesh does not hold) is refused unless
  `--accept-unknown` (`accept_unknown=True`) warns and skips it. A grid
  factor below the least its grid allows is refused unless `--force-factors`
  raises it to that least.
- `keep_first_row`, `trailing_edge_direction`, the body remesh keys (`axial`,
  `circumferential`, `axis`, `origin`) and the `[periodic]` table are no longer
  read. Each is warned and skipped; a row kept at an interface is a family of
  its own, and a sector is refined as any mesh.
- When a `[[perimeter]]` list exports the trailing edges and the source's
  boundaries file declares none, the level's `<level>.obj.boundaries.toml`
  declares one `[trailing_edges.<component>]` table per component, typed
  `STANDARD`; edit the types before `geometry mark-boundaries`. A source that
  declares its own trailing edges keeps them.
- New: `geometry prepare-to-refine`, `geometry identify-te` and
  `[refine] filename`; see
  [From an OBJ to a marked level](mesh/how-to.md#from-an-obj-to-a-marked-level).

## 0.47.0

Wake-window comparisons now require per-step loads exports matching the wake
snapshots. Restore those exports and reprocess for near-field comparisons and
B calibration; without them, W still reports dimensional wake loads.

Disk-pressure corrections are `NA` at a downstream plane with a stagnant or
reversed annular mean axial flow. Other planes retain their corrections.

Instantaneous rotor pressure corrections use the final blade-load export.
Window exports no longer replace that instant's loading; reprocess to update it.

Wake-window averages require matching rotor identities at every step. Incomplete
windows now produce a named skip; restore the missing exports before reprocessing.

Trefftz B on mixed wing and rotor rows uses the non-rotor families' lift for
calibration. Reprocess existing wake exports to update the wing coefficients.

Rotor wake products at hover retain dimensional thrust and torque. Their
free-stream-normalized differences in counts are `NA`; no input changes are needed.

### Far-field gates and wake loads on rotor rows

On `unsteady_rotor` rows the axial balance carries the disk-pressure
correction, and G4 (`SPURIOUS_COUNTS`) with `F_NEAR_N` is reported again
against it: the 0.46.0 note [Far-field gates on rotor lattices](#far-field-gates-on-rotor-lattices),
which states them `NA` on those rows, no longer applies to them. The new
`VARIANT = W` row accumulates each blade's bound circulation from the root
([the far-field family](definitions/the-far-field-family.md)). Reprocess to
write the new columns; nothing needs editing.

### Power-off rows place their rotors' hub frames

A steady or `unsteady` row whose reference declares a rotor now places
`<ALIAS>_SMRP` at that rotor's hub, so a pproc artifact written for the
power-on row serves the power-off row unchanged. Its script gains one
coordinate frame per declared rotor, created after the body frames
`<ALIAS>_BMRP` and the reference's own frames, whose indices do not move.
A pproc entry in a declared rotor's frame that the row does not place, such as
a probe table or a section distribution in `<ALIAS>_RMRP` on a steady row, is
now ignored on that row with one warning per campaign instead of blocking the
plan. Nothing needs editing.

An `unsteady_rotor` row that turns only some declared rotors also places the
inactive rotors' static hubs. Hub-frame probes on those rotors now emit normally;
their moving frames remain absent. Replan to include the added hubs and probes.

## 0.46.0

### Mark once, run the FSM

Replace OBJ `GEOMETRY` cells with the FSM produced by
`pyfs-workspace geometry mark-boundaries <mesh>.obj --apply`. Move old unnamed
marking tables to the [named declaration format](mesh/reference.md#named-boundary-declarations). Keep the
OBJ declarations in `<mesh>.obj.boundaries.toml` and the clean saved inventory
in `<mesh>.fsm.boundaries.toml`. Planning refuses declarations in its selected
FSM sidecar and stale marking inputs; repeat marking with `--apply --overwrite`
after changing an input. GUI-authored FSM files need no marking record. Build
mismatches warn once per campaign. Per-run raw imports, marking and wake-edge
import verdicts have been removed. Geometry build and the row `BASE_REGIONS`
selection on a saved simulation remain available. The order in which planning
reads the inventory is in [matrix geometry](geometry.md#matrix-geometry).

FSI rows keep their raw OBJ imports, because coupling needs the mesh at each
import. Move their marking tables to the named declarations of
`<mesh>.obj.boundaries.toml`; each import passes the same VERIFIED command
gate as `mark-boundaries`.

### Refinement reads its trailing edge from the refine file

Refinement reads trailing-edge points only from `[trailing_edge] file` in the
refine file, also when the factors come from the command line. It no longer
falls back to the boundaries sidecar or to a
`<stem>.te.txt` beside the mesh. Add the key to the refine file before keeping
an interface row or using directional factors. A level now writes
`<stem>_<tag>.obj.boundaries.toml` with the source's declarations preserved and
warns when a declared points file is stale; name the level's new `.te.txt` in
its `[trailing_edges.<label>] file` yourself
([the files of a level](mesh/reference.md#the-files-of-a-level)).

### The matrix row outranks setup flight-condition pins

A row stating `ALTFT` or `dISA` now drops all five setup pins, and a row
stating `REmi` alone drops the setup's `RHOkgm3` and `PPA` and keeps `TK`,
`MUPas` and `ASMPS`. A row stating `ALTFT` under a setup that pins `TK` and
`PPA` therefore resolves at its altitude where it used to take the tunnel
state. Plan warns once per campaign, naming each affected POL and dropped pin.
Pins written on the row itself keep their authority
([where a pin may live](flight-conditions.md#where-a-pin-may-live-the-row-or-the-setup-it-names)).

### Far-field gates on rotor lattices

G4 (`SPURIOUS_COUNTS`) now compares the far-field balance with the inviscid
near-field force: `F_NEAR_N` is the inviscid part and `F_NEAR_VISCOUS_N` the
projected viscous part, so their sum is the old total. Averaged G4 is `NA`
with a named skip when the history carries no whole-configuration viscous
drag. For a power entry naming `rotor = ...` and for every `unsteady_rotor` or
`qsteady_rotor` row, G4 and `F_NEAR_N` are `NA` with a named skip; wings keep
G4. On a rotor lattice of B blades, G3 (`SYMMETRY_FLOOR`) omits the orders B,
2B, ... through `m_max`, and the manifest's `symmetry_excluded_orders` lists
them. Readers that compared these columns across releases must expect the
new values ([the balances on the survey lattice](definitions/the-far-field-family.md#the-balances-on-the-survey-lattice)).

### Power entries refuse an undeclared station

A power far-field entry whose explicit `station` matches no declared lattice
station is now refused at load, naming the entry, the requested station and
the declared ones. Set `station` to one of the declared stations
([Trefftz D](definitions/the-far-field-family.md#trefftz-d-power-on-the-survey-lattice)).

## 0.45.1

Rotor frames keep the axis labels stated by the reference. For example,
`axis = "X"` and `blade1 = { azimuth_deg = 0, zero = "Y" }` now give SMRP
the global axes. Remove coordinate permutations that compensated for the
0.42.0 to 0.45.0 Z-shaft frame. `<ALIAS>_BMRP` provides global body axes at
the hub even when the shaft is tilted.

Replace bare vectors such as `axis = [0.996, 0, 0.087]` with
`axis = { shaft = "X", vector_wrt_global = [0.996, 0, 0.087] }`.
The shaft letter names the rotor-frame axis; the vector gives its direction
in global coordinates. The direction must be within 45 degrees of that
positive global axis. `blade1.zero` must name another axis, with an optional sign.

## 0.45.0

Pass `beta_deg` to `polar_row`, including `beta_deg=0.0` for zero sideslip.
The omitted-argument deprecation shim has been removed as promised.

`unsteady_samples` is no longer public; read far-field per-step surveys through post.

Replace `[farfield]` with `[[farfields]]`, one entry per analysis, as shown in
the [far-field definition](definitions/the-far-field-family.md#selecting-analyses).
`variant` is one word. Give repeated variants distinct names. Move `families`
to the `sections` entry alone, and the old ledger keys to a `power` entry.
The loader refuses the retired table and prints replacement entries, including
the distinction between the old rotor power channels and the velocity plane.
Far-field CSV readers must account for `ENTRY` immediately after `POL`.
Select `FAMILY = net` for B, C and D, replacing `TOTAL`; A retains its family
rows and `TOTAL`. B's 0.44.0 `sections/<point>_trefftz_TOTAL.csv` becomes
`sections/<point>_trefftz_net_<entry>.csv`, including `_trefftz_net_wake.csv`
for the default entry name. Named entries such as `near` and `far` each keep a file.
Rename entries whose names sanitize to the same file spelling ignoring case,
such as `a/b` and `a_b` or `near` and `NEAR`; validation now refuses these pairs
instead of allowing an overwrite. Accepted filenames keep the entry's own case.
Its manifest key changes with it. Super-file far-field columns now include
the entry name: `<quantity>_<VARIANT>_<ENTRY>`, for example `CL_T_A_wing`,
`CDI_T_A_tail` and `CDI_T_C_net`. Default entry names also appear, as in
`CDI_T_C_plane`. Update readers to select each entry's cells. The 0.55.1
section above supersedes these output names with the `_FF_` target form.

Far-field entries now default to the last unsteady step only. Set
`export_type = "avg_window"` to export and average a final window for A, C or D.
Use `last_revs` or `last_steps` only with that policy; they remain optional.
The row's `EXPORT_UNSTEADY_*` keys do not select far-field samples. C/D read
their dedicated `<point>_farfield_survey.txt` exports and
`<point>_farfield_survey_iteration=<step>.txt` window snapshots, so rerun the
plan to obtain them; old fluid-plot histories are not far-field inputs.

Validated `EXPORT_BL_VELOCITY_PROFILE` emission is now refused on FlightStream
26.125, including with `allow_broken`, following the modal measurement recorded
in `CMP-26125_2026-10-16_bl-profile`. Use `raw()` only for an explicitly
supervised interactive script, or use integrated viscous drag for unattended work.

## 0.44.0

### Surface deletion keeps survivor IDs

Regenerate scripts and additional-post products for cases using `delete_surfaces`.
Surviving surfaces keep their original IDs in all-boundary selections and reopened
simulations, as the solver numbers them; deleted IDs no longer cause valid isolated
rotors to be refused (RB7-35).

### `blade_stations` returns band widths

`pyflightstream.cases.qsteady.blade_stations` now returns radii, chords and the full
radial band width of each station. Unpack three values,
`radii, chords, widths = blade_stations(...)`, where two were unpacked before (PFS-2124.016).

### NumPy tables and optional pandas

`to_table`, `run_table` and `sweep_table` now return
`pyflightstream.results.tables.Table`, with ordered named NumPy columns.
Column names, row order, units, provenance and written product bytes stay the same.
`write_table` accepts these tables and still returns the written `Path`, as does
the module-level `to_csv` function. Function arguments are unchanged.

Use `table["CL"]` for a NumPy column, `table.to_dict("records")` for rows, and
`table.to_csv(path, index=False)` for ordinary CSV. Use `write_table(table, path)`
for the package's provenance checks and product formatting.
For dataframe operations, install `pip install "pyflightstream[pandas]"` and
call `table.to_pandas()`. The core install no longer requires pandas.

```python
from pyflightstream.results import parse_unsteady_plots, to_table

history = "Time (sec), CL\n0.0, 0.4,\n0.1, 0.5,\n" + "-" * 60
history += "\nSoftware : Flightstream version 26.1, build #7012026\n"
table = to_table(parse_unsteady_plots(history))
assert table["CL"].tolist() == [0.4, 0.5]
assert table.to_dict("records")[0]["CL"] == 0.4
```

### Missing recorded attitude

Missing recorded attitude no longer defaults to zero for shaft angle, ETAW or
unsteady axis coefficients. Supply explicit ALPHA and BETA to compute them;
MADV keeps its documented zero-angle exception (RB6-07).

### Probe-table sample Mach

The sample Mach column of steady and unsteady probe tables is now `MACH_LOCAL`.
The condition remains `MACH`. Update readers that selected the sample by `Mach`
or `MACH`; source solver exports and numbered plot names such as `MACH1` retain
their original names. This removes ambiguous duplicate headers (F-783).

### Wake-termination nodes

`mark_wake_termination_nodes = true` is now refused, because it selects no node. Name the
nodes with `wake_termination_nodes` on a named `[trailing_edges.<label>]` entry of
the mesh sidecar; see [the mesh reference](mesh/reference.md).

### Refinement levels

A level refined from a source whose grid families share nodes now keeps those families as grids
instead of remeshing them. State factors that agree on the shared curves; a curve whose two
families' factors give it different interval counts is refused naming both.

Refined-level selection tags now include the body axis and origin. Rerunning an existing
refinement may create a new level folder, so regenerate the paths and products that depend on it.
See [the mesh how-to](mesh/how-to.md).

## 0.43.0

### The documentation of the release a workspace uses

The site serves each edition under `/<version>/` and lists them in its version selector; a
bookmark of an earlier unversioned page opens the same page of the current edition. The
documentation of 0.43.0 and of each later release is also a zip among the release's assets
on GitHub; see [read the documentation offline](install.md#read-the-documentation-offline).

### Results that change

Archive the products of a workspace and post again before comparing them with
products of 0.42.0. These change with no change of input:

- On 26.125 a script that imports its wake edges now carries
  `AUTO_DETECT_WAKE_TERMINATION_NODES` instead of
  `DETECT_WAKE_TERMINATION_NODES_BY_SURFACE -1`. The lift of such a case rises by about 5
  percent and equals the 26.124 lift; re-run those 26.125 cases before comparing builds.
- `read_timestep_series` numbers its frames from solver step 1, so a window written against
  0-based steps moves by one step.
- An unstated `ALPHA` or `BETA` is 0.0 wherever a product reads the angle: the rotor table's
  shaft angle, `ETAW` and `MADV`, and the axis coefficients of the unsteady polar.
- `STEPS` of a `per_blade` row counts the frames that entered the average, and `FIRST_STEP`
  and `LAST_STEP` are the steps the history holds inside the window; a history with a gap
  gives a smaller `STEPS` than before.
- An unsteady polar whose window holds a gap or a repeated step is a named skip instead of a
  row.
- The normal-probe table's `FRAME` and the coordinates of a steady or normal probe export
  read `REFERENCE`, where they read `MRP`.
- A sections table whose frame the post cannot place writes `K_1P` and the load shares as
  `NA`.
- Far-field coverage in the ledger and the Trefftz plane is a fraction of area
  (`sample_area_coverage`); `sample_coverage` still counts samples.
- Signed radii are ordered by distance before strip weighting, which changes the affected
  reduced-frequency means, and inflow samples at a negative speed advance in the negative
  rotation sense.
- A historical super file's `RPM` is the recorded rotor speed.
- In the super file, a solver flag whose documented default the script never emitted reads
  `<value> (default)`, as `TRANSITIONAL (default)`; a reader that takes the cell as a value
  removes the suffix.

### Tables and records whose columns move

A reader that indexes these tables by position reads the wrong column; read them by column
name.

- The noise, structure deflection and boundary-layer tables, and the retabled surface and
  force CSV exports, open with `POL` and the condition block.
- The spanwise far-field tables carry the condition and reference block after `POL`.
- The probe positions file starts with the line `# pyflightstream probe positions`. A run
  replaces a file in the earlier layout once, with a warning, and refuses a file of your own
  with the same name.
- A run record omits the fields it never recorded (`probe_field_layout`,
  `surface_probe_layout`, `frame_motions`, `custom_field_coverage`, `freestream_units`)
  instead of writing `null`; a tool that read `null` reads a missing key.
- The `--cost` table's point column widens to the longest run id.

### Inputs to change

- A `[trailing_edges]` table with `file` now needs `type`, `VORTEX_SHEDDING` or `STANDARD`.
  Its former default was `STANDARD`, so add `type = "STANDARD"` beside `file` to keep what
  0.42.0 ran. A table without it is refused before any script is written, with the row and
  the sidecar's path before this message:

  ```text
  the [trailing_edges] table states file = 'wing.te.txt' and no type, and the edge type has no default: VORTEX_SHEDDING and STANDARD mark different edges. Add type = "VORTEX_SHEDDING" or type = "STANDARD" beside file.
  ```

  Since 0.58.0 the boundaries file that `pyfs-mesh mark-boundaries` reads takes named
  `[trailing_edges.<label>]` entries, each with its `type`, and refuses the unnamed table
  with `file` or `detect`.

- A `WakeEdgeImport` now needs `edge_type`; its former default was `VORTEX_SHEDDING`, so pass
  `edge_type="VORTEX_SHEDDING"` to keep the 0.42.0 import.
- Rename a cost file to `c<digits>.toml`; any other `c*.toml` in `inputs/costs/` is refused.
- Rename an artifact id or a simulation id holding a character other than letters, digits,
  `.`, `_` and `-`, an edge blank, a trailing dot, or a case-only difference from another.
- Remove a `ROTOR_AXIS` cell that disagrees with the single rotor block's axis, and a
  `VELOCITY` cell that contradicts the velocity the row resolves; both are refused.
- `--matrix wing.v2` now names the matrix `wing.v2`; only the final extension is removed.
- Remove the `[defaults]` block of an HPC profile: it is ignored with a warning.
- A grouped job run with `--local` and no `WALLTIME` stops at its cases' solver
  `timeout_s`, or, where no case states one, at the HPC profile's `max_walltime`; the plan
  refuses it when the profile has none. State `WALLTIME` for another limit.
- State `RE` in millions where a caller handed `context_row` an absolute Reynolds number.
- Matrix files are read as UTF-8 and refused otherwise; OBJ files are refused when they are
  not UTF-8.
- `refine` writes a new level folder name for a body with `axis` or `origin` and for a grid
  with an `elements` key, because the automatic tag changes. A sheet with no trailing-edge
  vertex is remeshed under `method = "auto"` and refused under `method = "grid"`; give it its
  trailing edge to keep it a grid ([which families stay grids](mesh/how-to.md#which-families-stay-grids)).
- A mesh audit that passed may now fail: warp and growth are judged against the larger of the
  source's value and the floor, G4 fails when two trailing-edge points share a mesh edge, G5
  fails a family that vanished, and G2 judges a closed shell split over several families.

### Commands and exit codes

- `pyfs-matrix mark-converged` without `--apply` exits 2 when its preview holds a refused
  point.
- `pyfs-qa physics` runs the applicable cases and reports the others `INAPPLICABLE`, instead
  of refusing the whole run.
- `pyfs-manual draft --write` refuses an existing `--out` unless `--overwrite` is given.
- `collect` reports a sweep job holding a refused point as `FAILED`, and
  `collect --watch-interval` refuses zero, negative and non-finite values with exit 2.
- `pyfs-matrix run` refuses a plan whose executable or geometry changed since it was made;
  plan again.

### Python API

- `pyflightstream.post.qsteady.clockings_of` and `mean_clocking_surfaces` raise
  `ProductError` where they returned the reason as a string; catch it instead of testing
  `isinstance(result, str)`.
- Caller errors of `pyflightstream.post.unsteady` and of the settings table raise
  `ProductError` instead of `MalformedOutputError`; `write_disc_map` needs `windows=` for
  `sample_column = "STEP"`.
- The public writers of `pyflightstream.post` take `overwrite` (default `True`);
  `overwrite=False` refuses an existing file with `ProductExistsError`. `write_table` raises
  `ProductExistsError` (still a `ValueError`) for an existing file.
- `read_manifest`, `GroupingReceipt.from_json`, a corrupt `additional.json` and
  `Ledger.status` or `Ledger.points` with an unknown status word raise `WorkspaceError`.
- The far-field and probe-geometry functions raise `FarfieldInputError` and
  `ProbeGeometryError` where they returned NaN.
- `pyflightstream.testing.assert_records_close` counts a NaN on either side as a violation.
- `hasattr` answers `False` for the names removed in 0.13.0; importing one still gives the
  migration instruction.
- `manual_editions()` returns a read-only mapping; copy it to change it.

### Deprecations

Calling `pyflightstream.post.polar.polar_row` without `beta_deg` still uses zero
sideslip and warns; from 0.45.0 the argument is required. Pass each point's
sideslip explicitly.

### Removed

- `airfoil_section_contour`, `solid_section_properties` and
  `blade_properties_from_sections` accept only keyword arguments after the primary
  input; a positional call raises `TypeError`. Name each argument, for example
  `airfoil_section_contour(unit, chord_m=0.1)`. `FsiArgumentError` is removed with
  that form; catch `TypeError` instead.
- `pyfs-matrix delete-sims` takes its simulations with `--sims ID [ID ...]` only;
  the positional ids are refused. Write `delete-sims --sims 4001 2009`.

## 0.42.0

### Script validation and manual registration

Inline string arguments must be one nonempty token. Replace spaces in solver
entity names with underscores. Supply `CREATE_NEW_ACTUATOR` subtype explicitly
and fill earlier optional positional slots before supplying later values.
Static toggle annotations accept `bool`, `ENABLE` and `DISABLE`; runtime readers
continue to normalize case and whitespace.

`solver_settings` validates scalar values and target command availability before
emitting any lines. Catch `CommandNotInVersionError` when a command is unavailable
for the selected build; the existing script remains intact after that refusal.

Maintainers using `pyfs-manual register --write` must supply `--commands-dir` with
the editable command database directory. Dry-run installation discovery requires
a real filesystem directory.

### Results and behaviour that changed

- Results of letter-path rotors with a non-default `blade1` datum change, because
  the solver now honours that datum. Re-run such cases before comparing them with
  earlier results.
- On 26.100 the unmarked Euclidean rotor motion uses the measured rev/min.
- Command emission validates enumerations, entity references and free labels before
  a script is written. Numeric rotor axes 1, 2 and 3 resolve to X, Y and Z;
  `SURFACE_MIRROR` accepts only the mirror planes 1, 2 and 3; surface deletion
  retains surviving boundary IDs as of 0.44.0, correcting the earlier
  renumbering behavior to match the PFS-2119.016 licensed observation.
- Public parking rejects absolute, drive-relative and parent-traversal paths.
- Undefined rotor coefficients raise `ProductError` and empty passage series raise
  `MalformedOutputError`. Catch `CampaignConfigError` for row and artifact naming
  refusals, and `SolverSetupError` or `PyflightstreamError` for unsupported setup
  entries; `RuntimeError` handlers still work.
- Reference lattice surveys require at least 14 azimuths for six stored harmonics.
- Workbook creation no longer accepts `python`.
- Positional calls of `airfoil_section_contour`, `solid_section_properties` and
  `blade_properties_from_sections` after the primary input still work and warn; use
  keyword arguments, because the positional form is removed in 0.43.0.

### Build-specific script forms

For 26.124 wake imports, use `edge_type=` for the third argument. The previous
`units=` keyword remains an alias, and the measured string values remain valid.
The `1`/`2` enumeration applies only to 26.125.

Validated 26.122 velocity-profile export refuses the measured modal operation
with RPT-027. The measured broken-operation refusal remains in place for 26.124.
The high-level velocity-profile product remains refused pending measurement on
26.125.

Rotor motions and rotor-speed rows now run on 26.100. The build takes the
angular velocity of an unmarked Euclidean motion in rev/min, and the package
writes it that way with no rotor mark. A plan that was refused on 26.100 for
its rotor speed in 0.40.0 now plans.

## 0.41.0

### Workspace input guide

The generated input glossary lives at `inputs/INPUTS.md`. Initialization,
planning and post-processing refresh only the block between
`<!-- pyflightstream:input-glossary:begin -->` and
`<!-- pyflightstream:input-glossary:end -->`, preserving notes outside it.
An existing page without markers keeps its content and gains the generated
block. Ambiguous or reversed markers are refused without overwriting the page.

Use this root-level guide for current input formats. An existing
`inputs/pproc/INPUTS.md` remains untouched as legacy content and is no longer
updated. Move any personal notes you want beside the current glossary outside
its marked block. The pproc-specific `VARIABLES.md` and `WRITING-EQUATIONS.md`
guides remain under `inputs/pproc/`.

### Run records

The run manifest is now an object with `schema_version: 4`, shared immutable
definitions and `runs`. Ordinary readers refuse the earlier array format;
they never rewrite a workspace on read.

For the workspace format used by 0.38.0 and 0.40.0, preview and then apply:

```text
pyfs-workspace migrate /path/to/workspace
pyfs-workspace migrate /path/to/workspace --apply
```

The preview prints each file, byte counts and backup name. Apply validates all
candidate root manifests first, keeps each exact original as `<name>.json.bak`,
then replaces each manifest atomically under its existing lease. A different
existing backup is refused. Repeating the command on a migrated workspace
changes nothing. Archives, solver state and scientific product files are not
rewritten. To inspect an older archived manifest through history, apply the same
command to its containing archive directory after previewing it. For compressed
archives, extract a separate copy first and migrate that copy. Older formats must
first reach 0.38.0 using an older package.

Raw JSON consumers now read `runs`, `id` in place of `run_id`, `build` in place
of `fs_build`, and the ordered `artifacts` list in place of `outputs` and
`outputs_sha256`. Shared `solver_setup`, `frame_motions` and geometry evidence
move to definitions referenced by id. Other record evidence lives in `details`.
The explicit migration also replaces `matrix` with `matrix_stem` and
`broken_commands` with `waived_commands`; conflicting copies are refused.
Typed record reads and the resolved run display join these definitions.

Migration leaves existing scientific products byte-for-byte unchanged.
Reposting a 0.38.0 workspace uses the coefficient precision already introduced
in 0.40.0. In the migration fixture, this affects `CDB`, `CLB`, `CMB25`, `CDS`,
`CLS`, `CMS25`, `CDW`, `CLW`, `CMW25`, `CD0` and `CDI` in the polar CSV;
the values retain more significant digits. The superfile bytes are unchanged.

The matrix is the sole campaign declaration. Authored campaign files, including
the former TOML file loaded from Python, are refused immediately; there is no
deprecation period. Move the cases into a workspace matrix and plan with
`pyfs-matrix plan <matrix> --workspace <workspace>` or the public Python
`plan_matrix` API. `load_campaign`, `convert_matrix` and `pyfs-matrix convert`
now refuse the retired form and name the matrix replacement. Ordinary Python
`Campaign`, `SimCase`, script builders and execution APIs remain available.
The four classic example pairs are in `examples/using-CLI/` and
`examples/using-API/`; use their solver-free plan steps before running.

## 0.40.0

### Who is affected

All workspaces with post products created by an earlier release.

### What changes in a workspace

By default, rebuilds overwrite products in place without an archive.
Use `pyfs-matrix post --archive` to preserve replaced products.
`--force-overwrite` explicitly selects no archive and adds a confirmation;
`--yes` answers that confirmation in a script.

The `pyfs-matrix refine`, `audit-mesh`, `inventory` and `degenerate` aliases
will be removed in v1.0.0. Use `pyfs-workspace geometry refine`, `audit`,
`inventory` and `degenerate`, respectively; see [Geometry](geometry.md).

The new `pyfs-fsi external` takes `--out` for its coupling directory.
It does not accept `--dir`; existing `init-dummy` and `step` calls retain that alias.
The new 6DOF input uses case-sensitive freedom keys and force enums, as listed
in [One row: a body free to move](sixdof-motion.md).

Integrated sectional loads now extend the first and last strip by half their
adjacent station spacing. Tip values for `Strip_length`, `Fx_int`, `Fz_int`,
and `My_int` therefore change. Interior strip lengths retain the midpoint
rule. Rebuild post products to apply the full span integration.

This release also changes documentation page URLs. Old page links do not
redirect and must be updated to the new site structure.

A rotor table of a row whose rotors turn at different speeds averages each
rotor over the row's `LAST_REVS_AVG` turns counted on that rotor's own
steps per revolution; the tables of rotors other than the clock rotor, and
the `windows` of their manifest entries, change when the campaign is posted
again. No re-run is needed.

The `reduction` and `reduction_window` columns say what a row of an unsteady
simulation is. A row read from the native unsteady export, in the sweep table
(`campaign_sweep.csv` and the tables of `pyflightstream.results`) and in the super polar
of an unsteady simulation, is its last time step: `last_step` over
`last_time_step`, where 0.39.0 wrote `time_average` over `not_printed`. A row
of the unsteady polar, `polars/P<sim>_<name>_uns_avg.csv`, is the package's
average over the window its `FIRST_STEP`, `LAST_STEP` and `STEPS` state:
`time_average` over the new `averaging_window` (code 4), where 0.39.0 wrote
`not_printed`, or `none` over `not_applicable` when the native export printed
a steady mode. Select an unsteady polar row by `reduction == "time_average"`
and a native-export row by `"last_step"`; the reductions are defined in
[the post-processing definitions](post-processing-definitions.md). Post again to
rebuild the products; no re-run is needed.

The settings table (`settings/*_settings.csv`) writes each value at its
shortest exact spelling (`30.0` where it wrote `30.00000`, `1e-05` where it
wrote `0.00001`); the values read back are unchanged or more exact.

The installed-frame copy of a product table negates `CQ` and `YMOM` and maps
each harmonic phase `H<k>_PHASE_DEG` to its mirror, so the copy keeps
`CP = 2 pi CQ sign(RPM)`.

A point that cannot make one group's polar is skipped under
`polars/<file>#<point>`, once per failing group, where a whole-run refusal
was recorded before.

`sector_offset_calibration` refuses a sector run whose recorded script does
not show whole-rotor loads, naming the run.

A requested free-stream velocity is compared with the loads export at half a
count of the last digit the export printed it with.

A rotor row on build 26.100 (`unsteady_rotor`, `qsteady_rotor`, a rotor speed, a
`rotary_motion` call) was refused at plan time in this release, because the unit
of that build's angular velocity was not yet measured. Release 0.42.0 lifted the
refusal: see the section on build-specific script forms above.

New capabilities, nothing to migrate: a pproc may state `[streamlines]`
([Streamlines from the pproc artifact](streamlines.md)); the `unsteady` row key
`SIXDOF: d<id>` names a 6DOF input of `inputs/sixdof/`
([One row: a body free to move](sixdof-motion.md)); an FSI input may state
`mode = "external"` ([FSI with a structural program of your own](fsi-external.md))
and `pyfs-fsi` gains the subcommand `external`. Output names ending in
`_sls.txt`, `_slo.txt` or `_trajectory_6dof.txt` are read as streamline and
trajectory exports; a row declaring its own outputs with those endings renames
them. `plan.json` gains the key `streamlines` on a point whose pproc seeds
off-body streamlines. The streamline and 6DOF commands are recorded from the
manual only until the licensed probes run; on such a build a row reaching them
is refused at plan, naming the command.

A point that pins `RHOkgm3`, `TK` and `PPA` all three (on the row or in its
setup) whose values disagree with `p = rho R T` by more than 0.5 percent now
draws a warning at plan and a WARNING line in `post.log`, naming the three
values, the gas constant and the mismatch. Nothing is refused and no number
changes; pin two of the three to silence it.

### 0.40.0 sweep corrections

Workspace settings refuse `runs` and `accept_unregistered_build`. Use `--runs`
per command, and accept builds on `inputs/executables.local.toml` entries or
with the typed flag. `fs_exe` and `local` belong only in `pyfs.local.toml`.
Periodic symmetry refuses nonzero angle of attack and sideslip. A numbered
boundary name selects that exact boundary and never its numbered siblings
(`Hub1` no longer selects `Hub2` and `Hub3`). Cited alone, in a matrix cell or
as a families or group entry of that one name, an absent numbered boundary
whose family the geometry carries is refused at plan by name (post warns and
skips it); select its unnumbered family instead. As a member of a longer
list, a group or an alias it is never refused for that: it is left out like
any other name the geometry lacks, so a sector row lacking some blades still
plans READY with the warning it gave before.
Long uniform refinement tags are shortened to the same summary form as other
long tags. Automatic trailing-edge detection on 26.125 requires a declared
inventory and emits explicit indices. Probe imports require their coordinate
unit. CDp and CDv physics metrics use independent pressure-drag references,
seeded through update-reference from a measured 26.125 report; old induced-drag
references are never substituted. Explicit zero wake or trailing-edge counts
and rotor efficiency above 1 warn in post.log and leave run status unchanged.
The maintenance programs `tests/tier3_licensed/actions_probe.py`, `duct.py`,
`mesh_routes.py` and `rotation_null.py` change behaviour: `actions_probe.py`
and `duct.py` start as scripts from any working directory with no `PYTHONPATH`
setting; `mesh_routes.py` applies a relative `1e-9` rounding slack to its
unit-conversion verdict and route comparisons, so a gap of one printed unit
reports `IMPORT CONVERTS`; `rotation_null.py` resolves the simulation ID from
the leading token of each point name, for both angle signs.

Geometry builds label their exported OBJ sidecars with `METER`, matching the
simulation unit set before export even when the source mesh uses another unit.
If an earlier 0.40.0 preview built a non-metre source, rebuild that geometry
with `--overwrite` before using its OBJ in a case; its old sidecar may scale
the exported coordinates incorrectly or fail the trailing-edge audit.

### Far-field signatures

`pyflightstream.farfield` takes and returns numpy arrays and small frozen
containers: `LatticeFields` for the survey samples and their coordinates, and
a result dataclass where a function returned an `xarray.Dataset`. `xarray` is
no longer a required dependency. Baseline results retain bit parity except
for the corrected sign of the right-handed z-axis in-plane moment. That parity
is verified on Windows AMD64 with CPython 3.12 and numpy 2.5.4; other platforms
remain unverified. Every far-field signature that changed, the 0.39.0 one beside the one
that replaces it; all are in `pyflightstream.farfield` except
`dataset_to_points`, which was `pyflightstream.post.dataset_to_points`:

| 0.39.0 | 0.40.0 |
|---|---|
| `axial_flux(ds: xr.Dataset, rho: float, v_inf: float) -> xr.DataArray` | `axial_flux(fields: LatticeFields, rho: float, v_inf: float) -> np.ndarray` |
| `axial_force(ds: xr.Dataset, rho: float, v_inf: float, *, inlet: float, outlet: float) -> float` | `axial_force(fields: LatticeFields, rho: float, v_inf: float, *, inlet: float, outlet: float) -> float` |
| `azimuthal_harmonics(da: xr.DataArray, *, m_max: int=6) -> xr.DataArray` | `azimuthal_harmonics(values: np.ndarray, *, psi: np.ndarray, m_max: int=6) -> np.ndarray` |
| `crossflow_kinetic_energy(ds: xr.Dataset, rho: float) -> xr.Dataset` | `crossflow_kinetic_energy(fields: LatticeFields, rho: float) -> CrossflowEnergy` |
| `cylindrical_components(ds: xr.Dataset) -> xr.Dataset` | `cylindrical_components(fields: LatticeFields) -> LatticeFields` |
| `in_plane_moment(ds: xr.Dataset, rho: float, v_inf: float, *, inlet: float, outlet: float, axis: str='y', method: str='quadrature') -> xr.Dataset` | `in_plane_moment(fields: LatticeFields, rho: float, v_inf: float, *, inlet: float, outlet: float, axis: str='y', method: str='quadrature') -> InPlaneMoment` |
| `irreversible_deficit(w_rel: xr.DataArray, delta_rothalpy: xr.DataArray, entropy_enthalpy_rise: xr.DataArray) -> xr.Dataset` | removed; no supported replacement (below) |
| `lattice_dataset(lattice: ProbeLattice, fields: Mapping[str, np.ndarray]) -> xr.Dataset` | `lattice_fields(lattice: ProbeLattice, *, fields: Mapping[str, np.ndarray], lateral: Mapping[str, np.ndarray] \| None=None) -> LatticeFields` |
| `mass_closure(ds: xr.Dataset, rho: float) -> xr.Dataset` | `mass_closure(fields: LatticeFields, rho: float) -> MassClosure` |
| `mass_flux(ds: xr.Dataset, rho: float) -> xr.DataArray` | `mass_flux(fields: LatticeFields, rho: float) -> np.ndarray` |
| `plane_integral(ds: xr.Dataset, integrand: xr.DataArray) -> xr.DataArray` | `plane_integral(fields: LatticeFields, integrand: np.ndarray) -> np.ndarray` |
| `ring_sample_weights(ds: xr.Dataset) -> xr.DataArray` | `ring_sample_weights(fields: LatticeFields) -> np.ndarray` |
| `rothalpy(h_total: xr.DataArray, omega: float, r: xr.DataArray, v_theta: xr.DataArray) -> xr.DataArray` | removed; no supported replacement (below) |
| `sample_coverage(integrand: xr.DataArray) -> xr.DataArray` | `sample_coverage(integrand: np.ndarray) -> np.ndarray` |
| `shaft_torque(ds: xr.Dataset, rho: float) -> xr.DataArray` | `shaft_torque(fields: LatticeFields, rho: float) -> np.ndarray` |
| `spurious_diagnostic(near_field: float, far_field: float, *, rho_inf: float, v_inf: float, s_ref: float=1.0) -> float` | `spurious_diagnostic(near_field: float, far_field: float, *, rho_inf: float, v_inf: float, s_ref: float) -> float` |
| `symmetry_floor(da: xr.DataArray, *, m_max: int=6) -> float` | `symmetry_floor(values: np.ndarray, *, psi: np.ndarray, m_max: int=6, excluded_orders: Sequence[int]=()) -> float` |
| `to_counts(delta: float, *, rho_inf: float, v_inf: float, s_ref: float=1.0) -> float` | `to_counts(delta: float, *, rho_inf: float, v_inf: float, s_ref: float) -> float` |
| `transverse_flux(ds: xr.Dataset, rho: float, *, component: str='w', method: str='quadrature') -> xr.DataArray` | `transverse_flux(fields: LatticeFields, rho: float, *, component: str='w', method: str='quadrature') -> np.ndarray` |
| `transverse_force(ds: xr.Dataset, rho: float, *, inlet: float, outlet: float, component: str='w', lateral_flux: float=0.0) -> xr.Dataset` | `transverse_force(fields: LatticeFields, rho: float, *, inlet: float, outlet: float, component: str='w', lateral_flux: float=0.0) -> TransverseForce` |
| `dataset_to_points(ds: xr.Dataset) -> tuple[np.ndarray, dict[str, np.ndarray]]` | `LatticeFields.points(self) -> tuple[np.ndarray, dict[str, np.ndarray]]` |

The new far-field and probe-layout functions take keyword-only inputs after
their first argument. Name the coordinates, samples and force components,
for example `trace_forces(y, z=z, gamma=gamma, rho=1.2, v_inf=30.0)` and
`farfield_plane(origin, direction=direction, distance=1.0, half_width=2.0,
half_height=1.0, spacing=0.1)`. The explicit azimuth array is likewise
`azimuthal_harmonics(values, psi=psi)` or `symmetry_floor(values, psi=psi)`.

A field read as `ds["u"]` is now `fields["u"]`, a numpy array shaped station,
ring, azimuth, and `ds.coords["psi"]` is `fields.psi`; `ds["u"].sel(station=x)`
is `fields["u"][fields.station_index(x)]`. A result read by key
(`mass_closure(...)["mdot"]`, `transverse_force(...)["total"]`) is read by
attribute (`.mdot`, `.total`). `to_counts` and `spurious_diagnostic` take
`s_ref` explicitly, with no safe default: it is the reference area in m2 used
by the load coefficients. Omitting it raises `TypeError` naming the area and unit.
The retired `lattice_dataset` and `dataset_to_points` refuse when
called, naming the replacement in this table.

`farfield.rothalpy` and `farfield.irreversible_deficit` were removed in 0.40.0,
with no deprecation release: both apply to an Euler CFD field, where total
enthalpy and entropy exist, and no FlightStream output carries total enthalpy
or entropy. A call refuses; there is no supported replacement in this package.

### The command that does it

Run `pyfs-matrix post` to rebuild products from recorded solver exports.

### Additional workspace and command-line migrations

- Use `pyfs-workspace archive SIM_ID --workspace ROOT`.
- Convert in-row CCS, IGES or STL geometry and sidecar scale, rename or mirror operations with `pyfs-workspace geometry from-sidecar <file> --apply`, then build the folder and name its FSM or OBJ in `GEOMETRY`; these routes warn now and are refused in 0.41.0.
- Move `CCS_SHEDDING` to `shedding` in the instruction's `[ccs]` table; changing the row to the built body changes its input set and runs its points again.
- `--png` draws with matplotlib, which the base install includes.
- Matrix selection precedes build and artifact resolution, so excluded rows no longer refuse a missing default build or change the selected run's `HIDDEN` mode.
- Run, post, collect and regeneration overwrite products without archiving by default; use `collect --archive` or `delete-sims --archive` to preserve replaced products.
- Continued per-step exports record predecessor `step_offset` and local `first_step`; `LAST` and `AFTER` use the continued counter and refuse already-run spans or unprovable predecessor counts.
- Rounded sweep point names keep binary half-even rounding; adjust sweep values whose rounded names collide, which now refuse before planning.
- Collection retains an optional wake VTK beside its declared surface export; no companion is required when the solver writes none.
- CSV dimensional and coefficient columns can use scientific notation; coefficients retain at least six significant figures when five decimals lose precision, while the legacy custom polar format uses up to five decimals within its fixed field width.
- Rebuild Trefftz B products for shed-circulation reconstruction at actual wake crossings; `GAMMA_SCALE`, induced drag and span efficiency change.
- Rotor plans and records gain `M_adv` and `mach_advancing`, and rotor tables append `MADV_<alias>`; planning warns at `M_adv >= 1`.
- Unsteady group polars with no resolvable window use the last time step, labelled `kind: instant`, with a warning in `post.log`.
- Custom polar fields retain a blank before each number; long values may lose decimal places to fit, and unrepresentable values raise `ProductError`.
- Replace `inflow_tools.StationHarmonics` with `InflowStationHarmonics`; the old import warns and remains available until 1.0.0.
- Resolve native file lists from the products folder containing `products.json`, matching product keys.
- Sections measurement expected and emitted lists include every block count, including duplicates.
- Place `EXPORT_6DOF_TRAJECTORY` after the march with other exports; trajectory columns retain solver units without conversion.
- Probe histories with `NA` or blank cells retain their other values; malformed reduction windows are listed under `skipped` and must contain two solver-step bounds.
- A rerun declaring zero sections or probe points retires its previous table; `--force-overwrite` removes the old file and records the skipped product.
- Harmonic fits require a maximum angular gap of 180 degrees; inspect omitted terms and `HarmonicFit.reason`.
- Far-field post uses the planning selector grammar, including numbered families and nested aliases, and creates separate distributions for missing Trefftz A families.
- Trefftz C converts `Cp_ref` with recorded reference dynamic pressure; its Bernoulli diagnostic changes when reference and freestream speeds differ.
- Geometry builds protect outputs used as run inputs and refuse unowned partial or mesh sibling folders; owned partial retries archive evidence under `.partial.previous`, and mesh rebuilds preserve unrecorded files.
- A failed geometry audit promotes nothing and retains outputs in the partial folder; `geometry build` exits 1 and prints inspection paths, including with `--overwrite`.
- Planning refuses legacy or incomplete geometry build records by name and missing input key; rebuild the geometry record before planning again.
- External FSI refuses reserved input and output names and checks structural-node digests before staging and every structural program call; correct conflicting names or changed nodes.
- Post matches each exported far-field position set exactly once to its recorded layout; unmatched layouts are skipped by name.
- `CDI_NEAR_PRESSURE` and `CDI_NEAR_VORTICITY` read the first printed drag-split column, `CDp` on 26.125; Trefftz A warns when traced lift differs from solver CL by more than 5 percent.
- Treat clock-stopped grouped jobs as ended for `delete-sims`, `free-space` and `sync`, as for `collect`; log-name matching is case-insensitive.
- `log --sims 20` selects recorded simulation identifiers and no longer matches `20-b` by text alone.
- A thin blade from a multi-body OBJ retains only applicable mesh operations; inspect its sidecar for operations left out.
- The wide settings table uses list lengths instead of the fill sentinel in `f<id>_value` and adds `f<id>_kind` to distinguish lengths from enumeration codes.
- Rows pinning `TK` without `ASMPS` or `MUPas` use the pinned temperature's atmosphere properties; pin `ASMPS` and `MUPas` to preserve the previous numbers.
- Rows stating `REmi` or pinning `RHOkgm3` without `PPA` emit pressure `rho R T`; rows pinning `PPA` without density use `PPA / (R T)`, so pin both to keep specific values.
- Detected trailing edges refined with `keep_first_row` write an explicit `<level>.te.txt` sidecar entry when the route covers only detected families; G4 now fails if a refined edge misses a source chain end.
- The far-field tables append `STATUS`; Trefftz C now writes its plane lift as `CL_T` while its `E_T` still uses solver CL.
- Use `post.farfield_fields.far_samples(samples, layout, *, per_m)` with a `FarLayout` instead of `lattice_m`, `plane_count` and `lattice_tail`.
- A known simulation ID containing an underscore takes precedence over a point alias, so `2006_1` selects that simulation when it exists.
- A grouped point its job never started records `FAILED_EXECUTION` even with a shared native log; `--resume` retries failed points while preserving successful siblings.
- `--hpc` accepts a file extension like `--cost-file`; both selections end with each CLI invocation.
- `mark-converged` refuses malformed manifest records and unknown statuses before changing a verdict; correct the manifest before retrying.
- Catch `PyflightstreamError` for ledger queries that now raise `WorkspaceError` instead of `ValueError`.
- Write `ENABLE` for a row cost flag; `1`, `ON` and `true` no longer apply its multiplier.
- Correct free-space recipes with misspelt keys, string `status` or negative or fractional `keep_latest`; they refuse before touching files.
- Regenerate refined meshes before comparison when large length units or one-row or one-column grids change face order; thin blades from blunt edges now end at the base midpoint.
- Negative speed and nonpositive Reynolds constraints refuse; zero speed without Reynolds remains valid for hover.
- A failed job propagates its verdict to unmarked points, which retain their own iteration limits and residual notes.
- Workspace settings parsers refuse abbreviated options; use complete option names.
- Refinement preserves exact listed trailing edges and wake gaps; incomplete grid lines use remeshing under `auto` and refuse an explicit `grid` route.
- Ambiguous detected sharp trailing edges require declared mesh units and a family `trailing_edge_direction` vector from leading to trailing edge; listed points retain precedence.
- `refine.json` schema is now 2; undeclared mesh units use `shared_edge_target_mesh_units`, and a missing remesh edge ratio is JSON null.
- A periodic body with unequal axial and circumferential refinement factors refuses; correct those factors.
- `pyfs-qa probe` and `pyfs-qa cost` use exit 2 for missing executables or unreadable evidence; malformed evidence raises `QaEvidenceError`.
- Probe labels must be portable filename tokens; correct separators, whitespace, control characters and Windows-forbidden characters.
- Executable identity remains `unknown` without a registry build number; record identity evidence before treating it as confirmed.
- Re-run saved-state probes whose evidence matched only a numeric substring; unsupported preludes or effect-instrument errors record affected probes as `unprobed`.
- Physics reduction refuses mixed executable identities, unknown incidence and PHY-01 polars without two distinct angles and a 4-degree point; reference promotion refuses unconverged or incomplete paired reports.
- Use an absolute reference band for a zero baseline; zero-centred relative bands refuse before updating references.
- `WingSpec` and `BladeSpec` refuse a cambered four-digit section whose camber-position digit is zero; correct the designation.
- Containment culling refuses an open mesh passed as an object, and position verification refuses non-finite exported rows; pass a closed mesh and re-export the probe positions.

## 0.39.0

A steady point stopped at its iteration limit without settling now records `MAX_ITER_REACHED`. Older readers refuse this status. Upgrade the reader before sharing new records. Quoted `--sims` lists now select multiple simulations. Mesh option aliases remain accepted; use the current option names in new commands. The reference artifact can declare study surfaces, and workspace defaults belong in `pyfs.toml` and `pyfs.local.toml`.

## 0.38.0

Existing workspace inputs retain their behavior. Use `pyfs-matrix refine` and `pyfs-matrix audit-mesh` for optional panel-mesh preparation. A new refinement artifact selects triangle or quad-dominant elements; existing matrices need no conversion.

## 0.37.0

Existing inputs remain accepted. Post again to obtain the settings table and updated rotor metadata. Readers of new records must understand `RAN_MISSING_LOG` and explicit convergence verdicts. Check the installed-frame product and per-step pruning declarations before enabling either.

## 0.36.0

Existing inputs and public Python paths remain accepted. Replan grouped campaigns: coupled steady and quasi-steady rows are excluded from `--batch` and `--polar-sweep` and require their coupling route. Reset vocabulary and documentation locations are updated.

## 0.35.1

Generate a new plan before using grouped run modes. Remove repeated `SWEEP_VALUES` and values that produce the same point name. Steady and quasi-steady polars join jobs of their own; grouped-mode limitations remain explicit in the plan.

## 0.35.0

Post-processing overwrites products without an archive by default. Pass `--archive` when preservation of replaced products is required. Continuations retain reopened solver state. Replan before adopting grouped runs, and retain the recorded point identities when collecting a batch. The query verbs and run-id aliases inspect recorded campaigns.

## 0.34.0

Generated text files use LF line endings. Actuator-disc swirl follows the rotor direction, and rotor rows default to four radii of wake. Replan and rerun affected cases when those changes alter their setup. Update guide links to the new numbering. Disabled setup switches now emit DISABLE; new posts can include native mesh face counts.

## 0.33.1

No matrix or post-processing input changes are required. Steady sweep points and body rows with wing-section artifacts no longer receive false incomplete-output failures. Inspect existing `runs.json` records before deciding which points require recovery or a new run.

## 0.33.0

Public Python paths remain supported after the internal package split. Both matrix homes are read. Unsteady rows record the step counter, and collection and post-processing can select simulations. Review row-level setup keys, missing-family diagnostics and continuation windows before rebuilding an affected plan.

## 0.32.0

Sync skips archive folders unless requested. Records are archived before replacement, and lost `runs.json` records can be restored or rebuilt. Post-processing and collection can read another manifest. Post again for corrected product values and new product columns, using the current [restore and rebuild guide](restore-and-rebuild.md) for missing records.

## 0.31.0

Quasi-steady rotor tables report the mean over clockings, with thrust and torque along the rotor axis. Post again to rebuild affected tables. Replan and rerun cases affected by blade-block azimuth placement. Clocked section exports require recorded clocking data; correction products remain optional and retain their validation limits.

## 0.30.0

FSI on `unsteady_rotor` remains refused. Review structural nodes, the RBF kernel and centrifugal softening before rebuilding coupled runs. Native nodal-strength export is opt-in with `singularity_strength = true`; an old run lacking the source requires a new run to obtain it. Storage, sync and pruning options are optional.

## 0.29.0

Steady attitude sweeps cold-start each point by default; declare warm starts explicitly where required. A volume section is sampled, and nodal strength accompanies the surface route. Replace retired `ROTOR_SHEDDING`, `legacy_solver_model` and `sonic_velocity_m_per_s` inputs with supported settings. Plans refuse `farfield_layers` above five. Review [setup standards](setup-standards.md), [surface products](surface-translation.md) and [continuation checks](continuation-recovery.md).

## 0.28.0

Unsteady rows refuse `COLD_START`. A forced rerun of one point in a steady job reruns the whole job. Submitted runs require later collection and post-processing. Review custom-field coverage warnings, OBJ boundary names, time-averaged surfaces and frame placement before regenerating plans or products.

## 0.27.0

Post again for corrected induced-drag missing values, moment references, warnings and output names. New runs are needed for solver exports not retained in existing records. A row may declare a raw mesh, custom free stream or additional post-processing artifact. Review roll and yaw rate signs before rerunning affected cases.

Rows written by 0.21.0 through 0.26.0 with `roll_rate` or `yaw_rate` emitted
the opposite rate; `pitch_rate` was unaffected. Existing coefficients belong
to those emitted rates. Inspect the recorded free-stream rotation and rerun
when the intended rate differs; posting cannot correct a solved flow field.

## 0.26.0

Python section writers use `step=` instead of `iteration=`, and campaign assessment uses `LoadsAssessor`. Replace `WINDOW_STEPS` with `LAST_ITERS_AVG`; replace `WINDOW_REVOLUTIONS` and `WINDOW_DEGREES` with the appropriate `LAST_REVS_AVG` declaration. Each post-processing group names one alias. Existing recorded manifests stay readable.

## 0.25.0

Post again to apply frozen-solve refusal and corrected probe sources. Unsteady probes require recorded fluid-plot histories; older instant-only profiles require a new run. Section and Cp products are separated by distribution. Records without distribution identities are skipped with a reason rather than split by inference.

## 0.24.0

Post again to rebuild corrected coefficients, shaft-angle quantities, section azimuths and reduction headers. Declare the averaging window on the matrix row. Outputs requiring missing plot histories or recording information need a new run; rebuilding products cannot recover solver evidence that was never retained.

## 0.23.0

Post again to rebuild output names, headers, missing-value tokens and polar groups. The averaging window belongs on the matrix row. Unsteady polar shapes and folders change. New rotor installation metadata may require a new run when the original record did not retain it.

## 0.22.0

Rotor speed on the row is a magnitude; direction belongs to the reference. Correct signed RPM declarations and the reference rotation sign, then replan. Rotor point names change, including previously recorded rotor points. Preserve the original workspace before renaming or rebuilding its records.

## 0.21.0

In the 0.21.0 package, `pyfs-matrix rename` converted 0.20.x point names before continuing existing campaigns. This command is absent from the current package. Declare the unit on `WALLTIME`, update the HPC profile `[log]` table, and review swept RPM and rotating-free-stream inputs. Unregistered builds require the explicit acceptance option rather than an inferred identity.

## Older layouts

The current package accepts workspaces in the 0.38.0 format for explicit
migration. For older layouts, preserve a copy and use the corresponding older
package releases to reach 0.38.0 first. The retired input-id, geometry-folder,
group-product, matrix-upgrade and point-rename helpers are not supplied by
the current package. The migration command does not reorganise geometry folders or rename
scientific products.

### Historical flight-condition conversion

The following concerns the older package releases used before reaching 0.38.0.

**Read this before you upgrade a campaign you have already run.** The
conversion is lossless as a FILE -- the values move across verbatim -- but
it is **not neutral as a RESULT**. Under v0.8.x the `RE` column was
recorded metadata that reached no emitted line, so a declared Reynolds
number changed nothing about what the solver was asked to do. `REmi` is a constraint that solves for density. Every legacy row
carried both `RE` and `MACH`, so every upgraded row now takes the
solved-density branch and emits an explicit fluid state it never emitted
before.

Measured on this repository's own committed fixture, a row at `RE 4.38`,
`MACH 0.1441` against a 1.2 m reference solves at 1.3319 kg/m3, **8.7
percent above sea level**, where the same row previously emitted no fluid
state at all. The numbers will differ, and they differ because the old
behaviour was the defect this release fixes.

**If you want the previous behaviour**, state the condition without
`REmi` and let the Reynolds number be derived: `MACH:0.1441` alone
resolves at the standard density for its altitude. Keep `REmi` when you
meant it as a constraint.
