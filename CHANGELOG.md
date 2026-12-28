# Changelog

All notable changes to pyflightstream. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versions
follow [SemVer](https://semver.org/) and are decoupled from
FlightStream versions.

## [Unreleased]

### Changed

`CITATION.cff` records the DOIs of 0.59.0, 0.58.2, 0.58.1, 0.45.0 to 0.54.0 and 0.2.0. migration: none.

## [0.59.0] - 2026-12-28

### Added

FlightStream 27.060 (alias 27.06) is registered with build `20261216-093b8967`. The banner prints `2706`, and the program filename still contains 2612. Scripts can select a fluid, import transition trips and manage user notes (FSM-27.060 pp.341, 342 and 391). The command database has 390 rows for this build. Probes on the solver verified 322 commands, found 1 without the documented effect and 9 that the solver refuses. 57 rows rest on the manual, and 1 command was withdrawn before this build. The setup key `leading_edge_wake_boundaries` writes the new name of its command on 27.060. The setup key `vorticity_lift_model` and the `[streamlines]` keys `length_m` and `unrestricted` are refused there: remove them. The [upgrade page](docs/upgrading.md) names each refused command. migration: select it with `--fs-version 27.060` or `FS_BUILD: 27.060`. On 27.060, set `vortex_breakdown` on axial vortex assignments (`axial_vortex_separation`). Stratford bulk assignments (`stratford_bulk_separation`) accept `pressure_coefficient` (default 0.0). Omit both on earlier builds (FSM-27.060 p.356 and FSM-26.127 p.354).

A setup selects air or a measured water preset with `fluid`; the water presets need 27.060 and the incompressible solver (RPT-175). The run block adds `FLUID` between `BETA` and `MACH`, so later columns move one place, and water Mach entries read `NA`. migration: read tables by column name.

On 27.060, a setup `[notes]` table stores text, an input file and the row description in the simulation; `append_to_outputs = true` labels the final exports. Labelled text exports from 27.060 are read even when the saved simulation appends notes.

Named `[transition_trips.<label>]` files in an OBJ boundaries file are read on 27.060; each row identifies a mesh edge by its midpoint or its two corners. Mark trip edges in the mesh frame and copy them around a wheel; the marking pass checks the imported counts before it saves its outputs. Repitch, hub rings, collapse-te and refinement drop `transition_trips` with a warning, and the matrix plan warns when a fully turbulent or laminar row ignores saved trips.

Declare inlets and outlets in the OBJ boundaries file, one `[ports.<name>]` table per surface, and run `pyfs-mesh mark-boundaries` to save them with the model. Each matrix row supplies every declared velocity and any inlet profile it selects. The command coverage table lists the five creation, remeshing and profile commands under `ports`. Explicit deletions use `delete_inlets` and `delete_outlets` in the setup file. The public module `pyflightstream.cases.ports` writes the declared inlets and outlets into a script.

The input template lists `transition_trips` for mesh marking and the optional `vortex_breakdown` and `pressure_coefficient` settings of the separation models on 27.060.

A periodic sector row that names one rotor can omit `PERIODIC_COPIES` when the full rotor blade count divided by the meshed blade count gives a whole number of copies greater than one.

A table in `MOTIONS` accepts `FRAME` to select a coordinate system: `REFERENCE`, or one that the row creates. Omit it to keep the previous script. The solver's default frame has not been measured.

A steady fixed wing can declare an external modal program, registered in `inputs/structural_programs.toml`, and exchange forces and translations per OBJ vertex, on FlightStream 26.127 and 27.060. Every other build is refused. On both builds the mean tip deflection of a straight half wing was within 5 percent of a private reference. Every run ended at its limit of 30 calls, and the effect of the mesh was not studied (RPT-177). The public module `pyflightstream.workspace.structural_programs` resolves the registered launcher and version, and `pyflightstream.fsi.modal_interface` holds the staging, the preparation and the call checks. The load reader accepts the reference speed and area with or without a colon in `FSInodes.txt`; for an offset moment reference point, the message explains how to move it to the origin or use a structural node file. A missing or failed call fails the point. A half wing states `SYMMETRY` as `MIRROR` with `SYMMETRY_LOADS` set to `false`; planning names the offending OBJ vertex when the wing crosses the plane or misses it at the root, and each call checks the exported vertex count and records the maximum absolute root displacement normal to the plane in meters.

A coupled point records the step and SHA256 of its structural state (`fsi_step`, `fsi_state_sha256`); older run records remain readable. A `RESTART` of a coupled rotor row is refused at plan, and the message states the cause: FlightStream 26.127 and 27.060 lose the coupling data when they reopen a coupled simulation (RPT-176). Run the row from the start.

Command probe specifications, buildable and tested offline, cover coordinate systems; synthetic mesh import; points, lines, arcs and curve deletion and connection; CAD import, conversion boundaries and rotation; mesh, projection, median and annular sections; mesh surface transformations; the mesh wrapper (settings, controls, execution, vertex projection and transfer); scene display, scene contours and color bars; surface index, plot, surface and volume section deletion, wireframe and 2D VTK exports; simulation controls; actuator wakes and profiles; custom motion tables; stability coefficients and settings; Mach sweep settings; unsteady surface probes, plot deletion and animation settings; advanced solver settings; aeroelastic coupling, including a bounded steady case and boundary layer profiles; base regions; inlet and outlet marking; separation models; solver boundary and separation settings; radial remeshing, base face selection and custom inlet profiles; and trailing edges, leading edge wakes and wake termination by surface. A specification is not a solver measurement.

The probes also read more back (FR-49): saved angles, roughness in meters, sweep velocity ratios, translated origins, termination records, imported inlet samples, and on 27.060 the saved fluid properties, force indices, counted notes, note footer and trip import count. They check leading edge wakes on a wing, trip deletion against an imported trip, stability derivatives against measured lift, annular cuts on a hollow duct with a planar section control, and rotor logs with printing disabled and enabled, with loads at two wake blending factors. The wrapper result is transferred before export and the replacement median is measured; annular cuts use a spindle, rotor trials a rotary wing with its span across the shaft, the outlet sits on the marked rim and the animation run has four steps. Marking trials are rendered on 27.060, with separation and CAD arguments from the build grammar. A missing external mesher can leave a trial inconclusive, Boolean union stays unobserved when OpenVSP is missing, and incomplete measurements stay open. On 27.060 a first bluntness request of 51.25 degrees was not stored: the save held 60 degrees before the second request.

### Changed

A steady coupled point records the structural call count, call limit, final coupling residual and stated threshold in `residual_note`. A point whose flow converged but whose coupling residual was above the stated threshold or unreadable at the call limit now records `COMPLETED_MAX_ITER` instead of `CONVERGED`. With no coupling threshold, reaching the call limit keeps the flow status and adds one warning with the last residual and the input key. migration: state `[coupling] convergence_threshold` (external program) or `aeroelastic_convergence_threshold` (setup) to have the structural residual judged.

FlightStream 26.127 now uses the argument forms of FSM-26.127 pp.299-301, 338, 346-347, 353, 363-364 and 380. Offline probes can emit the revised commands even when a previous run recorded the command as broken. migration: on 26.127, specify `CAD` or `MESH` for sections and `ENABLE` or `DISABLE` for free-surface symmetry. Text curve imports default to a new curve (-1). External forces need origin and force frames. Streamline seeds take a frame and direction, and distributions take a frame and the actual count (at least two). Use `FREE_SURFACE` for the water colormap. Airfoil separation also accepts `LOW_SWEEP` and `HIGH_SWEEP`. With these forms, 26.127 accepts the text curve import, the automatic cross sections, the free-surface mesh, the 6DOF external force and both streamline seed commands, which 0.58.2 refused. `CAD_CREATE_AUTO_ANNULAR_CROSS_SECTIONS` is now refused on 26.127 and 27.060, because the probe did not observe its effect.

The opt-in Direct solver-frame compensation now applies on FlightStream 27.060 as well as 26.127 (FR-3415, RPT-174). It remains off by default.

A coupled `unsteady_rotor` row that morphs with RBF now warns on 27.060 as it does on 26.127: the solver places the blade at its import azimuth. A run record rebuilt from its folder states the FlightStream version that the build registry declares, instead of the text of `FS_BUILD`.

A `[[sections.distributions]]` entry now cuts each selected family separately for each plane, and each distribution covers one rotor, so the table and its `_strips` companion keep the rotor alias. A combined distribution of a 0.26.0 script whose digest matches the run record can still be recovered. migration: where an entry selects several families in one frame, regenerate those scripts and their section exports.

A right-handed `mesh_frame` declared for an OBJ is now accepted on the FSI route and by `pyfs-mesh mark-boundaries`, which convert the OBJ and its trailing-edge and wake-termination coordinates together. migration: supply those points in the OBJ frame; if you converted the files yourself, use their original coordinates beside the declared mesh.

`J_CLOCK` now rounds the derived speed to four decimal places, like `ADVANCE_RATIO`; the speed changes by at most 0.00005 rpm, which can change the time step. A `J_CLOCK` row warns when a rotor block gives a different diameter; the clock still uses `rotor_diameter_m` from `REFERENCE`.

Every table and field dataset has its column definitions in `products.json`, with frame, sign convention and unit; look up a file's `column_kind` when present, otherwise its `kind`. The structure, acoustic, noise, export, GCI and interpolated polar tables now open with the run block, and probe fields, averaged surfaces and streamlines carry the condition in their dataset metadata. ACOEF files state every frame by suffix (wind, stability, body and each declared rotor). The rotor coefficient definitions list the family and group RCOEF headers. migration: read these tables by column name.

The post works on the family and group files. `polars[POL]` in `products.json` resolves the family, group and rotor ids within each reference, and `products.json` describes each recorded blade tip in the DIM and ACOEF group files. `rotor_cn_slope = true` writes `<RCOEF stem>_cn_slope.csv` in 1/deg, from each rotor group's CFZ and shaft advance ratio; the file keeps `ALPHA` in the run block, `NA` where the incidences differ. `merged_polar = true` adds `<group ACOEF stem>_merge.csv` per group, with `CT_PUSHER` even for a single rotor. Equations over one rotor's plots are in that rotor's RCOEF file, and equations over several rotors stay in the TOTAL ACOEF file. Quasi-steady rotor loads are in the FAM and group files, and the post warns about the retired `_rotor.csv` file. migration: update readers to these names; read `ALPHA_LOW` and `ALPHA_HIGH` by name in the slope file.

The automatic cross-section probe checks nine spanwise locations on the QA wing, and recognizes a center section split into six skin fragments and the trailing edge when the saved coordinates account for all seven parts. Free-surface probes are placed above the simulation, and creation and deletion are judged from the saved surface.

The package's public text no longer names private folders or files where a user reads, and a check reads every tracked file for them. Grouped runs now cite the requirements and offline log fixtures of the action and restart rules.

### Fixed

The messages and pages that sent a reader to the unnamed `[trailing_edges]` and `[wake_termination]` tables now name the form that the reader accepts. Guide decks 03 and 06 cover FlightStream 27.060. On 27.060 the setup record states the solver default of the normalized jet wake decay length as 10.0, not 100.0; no script line changes (FSM-27.060 p.360).

A local run stopped by its wall clock now collects the exports stamped at the stop step. When all required outputs are present and the run passes its checks, the record shows `WALLTIME_REACHED` and `RESTART` can reopen the saved simulation, except on a coupled row. If the clock stops a continuation, the package uses the step recorded by that continuation's clock.

On FlightStream 26.127 and 27.060, SIXDOF external forces now name the body frame for both the application point and the load. Streamline seed lines use the reference frame after coordinate conversion and pass the requested count directly; the workflow still requires at least two seeds per line.

FlightStream 27.060 now checks the automatic cross-section source against `CAD` and `MESH`, and off-body streamtubes accept axis indices 1, 2 and 3 alongside `X`, `Y` and `Z` (FSM-27.060 pp.302 and 382).

`FREE_SURFACE_WAVE_PROFILE_EXPORT` now writes its output path on the line after the plane and offset. The command census includes it on 26.127. The probes verified that layout on 26.127 and 27.060.

A refused `SET_OUTFLOW_TRAILING_EDGES` on FlightStream 27.060 now names `SET_OUTLET_TRAILING_EDGES` as its successor.

`products.json` lists `reports/` and its versioned JSON files in the post tree. Every group ACOEF file, `TOTAL` included, has the far-field targets before `MESH_FACES`. `[names]` applies to plotted quantities in reduction tables; plot histories and family and group polars keep their catalog names.

`products.json` gives the unit and frame of the source for each merged and far-field column, and `ALT` in feet, the unit it always had. An equation value with no row to hold it is named under `skipped`. A point without loads keeps its own number and fluid.

`pyfs-workspace` and `pyfs-matrix` read their command lists from one registry. A run matrix with a `MESH_ROUTE` column is refused with instructions to move each value into `VAR_NAMES_VALUES` and remove the column. The run block states the `J_CLOCK` input rules, the reference diameter and a worked example together.

Geometry export integrates curved patch areas before and after the IGES export; the relative read-back limit stays at 0.001, and a failure report identifies the check and gives a recovery step.

### Removed

`[products] polar_axes` is refused at plan. migration: remove `polar_axes` from `[products]` in the pproc file and read the frame suffix in ACOEF, for example `CLW` for wind and `CLS` for stability.

The setup `[[ports]]` form is refused, with a migration example. migration: move each `[[ports]]` to `[ports.<name>]` in the OBJ boundaries file, replace `port` with the table name, set `boundary` to its surface, keep `kind`, the row variable names and `remesh` there, then run `pyfs-mesh mark-boundaries` again before planning.

## [0.58.2] - 2026-11-17

### Added

Optional `J_CLOCK` in `VAR_NAMES_VALUES` gives no-turning unsteady rows a notional clock against the reference's top-level `rotor_diameter_m`, with `DELTA_THETA`, `REVOLUTIONS`, revolution windows and the existing clock output columns. It refuses conflicting clocks, turning rows, nonpositive or nonfinite values and missing reference diameter; steady rows warn and skip it. JCLOCK582. migration: existing power-off `ADVANCE_RATIO` rows keep their behavior; new rows can use `J_CLOCK` instead.

### Changed

The 0.58.1 entry for PFS-2236 is filed under Fixed, where it belongs. migration: none.

## [0.58.1] - 2026-11-16

### Fixed

Post-processing groups selecting only declared families absent from a row's mesh are warned and skipped even when every group is absent; the row still plans READY and other items run. migration: shared pproc files need no power-off-specific group edit.

A family name that a row's mesh lacks is always warned and skipped on that row, including a name that no row of the matrix declares; the plan no longer refuses it as a writing error, and the row still plans READY. Numbered names still match exactly. migration: none.

Expanding-frame post-processing items selecting only families absent from a row are warned and skipped, including `Blade2` in `LOCAL_AXIS` on a Blade1-only sector; other items still run. migration: shared pproc files need no sector-specific selection edit.

An `ADVANCE_RATIO:sweep` states each point's rotor speed during matrix planning, including farfield output discovery; swept RPM and flow conditions use the same concrete point view. migration: J sweeps need no RPM workaround.

Accepted deprecated TOML keys and CLI flags name their replacement once under default warning filters, including `superfile_format` and the former `trim_moment` spellings during a quiet post. The warnings remain in post logs, and explicit warning filters and `--warning-off` still apply. `PyflightstreamDeprecationWarning` now derives from `FutureWarning` so TOML readers see it outside the CLI too. Forms removed in 0.58.0 retain their named refusals. PFS-2229. migration: filter the package's deprecation category explicitly to suppress these messages.

A source face in a dominance operation whose mean width is below two sewing tolerance bands (20 um) stops assembly before fragmentation, naming its component and face, measured width, limit and remedy. A 20 um blunt trailing-edge base now fails `assembly.thin_feature` with a thin-feature cause instead of reaching a cut with a BUG cause. No floor changes the geometry; standalone thin sources and inert faces retain their treatment. PFS-2236. migration: increase the named face's mean width above 20 um before assembling it.

### Changed

`MESH_ROUTE` moves from a matrix column to an optional `VAR_NAMES_VALUES` variable (`MESH_ROUTE: native|quad_dominant|full_grid`); the header has nineteen columns. migration: delete the `MESH_ROUTE` column and its cells, and move any non-`NA` route into `VAR_NAMES_VALUES`.

`CITATION.cff` records the 0.58.0 DOI. migration: none.

### Removed

The `pyfs-workspace migrate` column-insertion step, the `matrix.layout-0.56.0` layout, `cases.matrix.upgrade_layout_bytes` and `cases._matrix_upgrade.upgrade_matrix_layout`. migration: as above.

## [0.58.0] - 2026-11-16

### Added

A motion driven by a table on the `unsteady` run type: a `MOTIONS` record `{ALIAS: <alias> / TABLE: <file> / TABLE_TYPE: POSITION-TIME or VELOCITY-TIME}` moves the boundaries of the alias by a table of the workspace's new `inputs/motions/` folder through `SET_MOTION_CUSTOM_TABLE`; the row states `CLOCK_MOTION` naming it and `DELTA_TIME`. The plan checks the table (seven finite numbers a row, the time increasing, reaching the run's end), records its SHA-256, and the run reads an exact copy, `<stem>.motion_table.txt`. Documented on every build, not yet measured on a licensed run. PFS-2254. migration: none.

The trailing-edge detection of a boundaries file takes `bluntness_angle` (degrees) beside `sweep_angle`: `[trailing_edges.<label>] detect = { surfaces = [...], bluntness_angle = 120 }` sets `SET_TRAILING_EDGE_BLUNTNESS_ANGLE` before the detection, on the builds whose command database row allows it (25.000 to 26.121), and a build with no row refuses it naming the command. PFS-2249. migration: none.

The propeller spinner (G17): an optional `[spinner]` table in the propeller definition (`shape` ellipse by default, ogive or points, `radius`, `nose_length`, `cylinder_length`, `nose_x`, `scale`, `aft` base or open, `hub_band`, `hub_margin_R`, `circle_tol`) builds one bicubic surface of revolution split by knot insertion at the hub band and into one sector per blade, seams midway between blades, sectors 2 to N the rotated nets of sector 1; the spinner dominates the blades, each blade cut along its junction with its hub face and its root cap removed, each hub face holed by its blade root. `Propeller.spinner()` returns the faces and their record; `pyfs-geom run` writes them with the rotor, or sector 1 with `output.blades = "one"`, and `<component>.spinner.json`; S8.P and S11.PS gain the `spinner.*` periodicity, split, circle, continuity and junction checks; the written-pcurve check holds iso trims to 1e-4 mm and the curved junction edges (`propeller.pcurve_3d_junction`) to the 0.01 mm sewing tolerance. migration: none; a definition without `[spinner]` builds as before.

A rotor block of the reference states an integer `id`, 0 or more, 0 when unwritten: the `<id>` of the rotor's frame `R<id>` and of its columns (`RPM0`, `CTR0`). `refuse_duplicate_rotor_ids` refuses two rotors of one reference that carry one id, two rotors without ids included, naming both aliases. migration: none for a reference with one rotor; a reference with several rotors gives each a distinct `id`.

The axes of the 0.58.0 polar files: `post.axes.rotor_frame` builds the frame `R<id>` of a rotor, its body axes turned by the toe and the pitch of the declared shaft, with the shaft's sense chosen so thrust is positive forward (up for a lift rotor); `frame_rotations` gives the frames W, S, B and every `R<id>` from the export frame, and `airframe_axis_coefficients` the six coefficients of each, `CD` positive aft and `CL` positive up in every frame. New definition pages: axes and signs, airframe coefficients. migration: read the corresponding FAM and group products described below.

The rotor coefficients of the 0.58.0 RCOEF files: `post.rotor_table.rotor_frame_coefficients` gives thrust, torque and power (kW), `CT`, `CQ`, `CP`, the in-plane `CFZ`, `CFY`, `CMZ`, `CMY` in the rotor frame, `ETA`, the disc loadings `TC` to `MC`, the airframe loadings `TCA` to `MCA`, and `CT<f>`, `CQ<f>`, `ETA<f>` in every frame, with the static-point and not-turning `NA` rules of the rotor coefficients page; `warn_rotor_declared_aft` warns that a rotor declared with its axis aft reads with the thrust sign opposite to 0.57.0. migration: read the rotor group RCOEF file; an aft-declared axis uses the forward-thrust signs described below.

The column registry of the 0.58.0 family, group, sections and Cp files (`post._family_columns`): the name, unit, frame, quantity, sign and definition of every column of the DIM, ACOEF and RCOEF files, of the sections and Cp identity, and the `GROUP_ID` numbering (0 TOTAL, 1 AIRFRAME, 10 + id a rotor, 100 + k a declared group). migration: read the corresponding FAM and group products described below.

The canonical run block of the current post tables (`post._run_block`): its columns in order, with the rotor columns by id (`RPM<id>`, `J<id>`, `MTIP<id>`, `MHEL<id>`, `D<id>`, `ADISC<id>`, `PITCH<id>`, `TOE<id>`), `NA` for a column that does not apply and the window `NA` on a steady row. New definition page: the run block, with `J_CLOCK` and `RPM_CLOCK`. migration: read the run block columns by name, as detailed below.

### Changed

The CLI helpers included in the API reference document their parameters, returned or yielded values and refusals at their definitions; the formatted-table example is runnable. NFR-30, FR-1147. migration: none.

Parity requires the canonical CSV block first and keeps shared payload columns in their original order, including the documented FAMILY-first sections identity. An unrelated column reordering is not a run-block migration. migration: none.

The parity comparison of a retired rotor table binds its old rotor alias to the replacement GROUP, ROTOR_ID and GROUP_ID, so a changed identity cannot pass as the documented sign migration. migration: none.

Parity checks name the canonical CSV run block and the documented history/reduction moves only when row counts and shared cells stay exact. Added metadata must match the point's family polar block; each reduction keeps its own window. PFS-2232. migration: parity receipts identify the replacement path and the definition of the row window.

Parity names the retirement of the rotor, uns_avg, time_average and per_blade tables only with the corresponding FAM/group replacements and matching dimensional loads or the defined aligned aft-rotor coefficient signs. PFS-2231. migration: the receipt cites the replacement definition instead of treating the missing table as unexplained.

Parity preserves the warning records across the reduction-folder migration and checks exact, inventory-backed aft-rotor and empty-group warnings. The human and JSON logs must agree. PFS-2232. migration: warning paths use reductions/; no unrelated warning is discarded.

Parity checks the products.json schema migration while keeping prior provenance, source hashes, run lists, windows and unrelated product metadata exact. Added polar and Cp entries inherit their source metadata and the catalogue is checked against the CSV identities. PFS-2232. migration: schema 2 and the documented FAM/group metadata replace the retired table entries.

Reduction rows with their own averaging windows now report `WINDOW_REVS` for that row's average and omit `WINDOW_PASSAGES`. Fixed-azimuth rows keep separate `FIRST_STEP` and `LAST_STEP` columns for the steps that row actually averaged, including interpolation support. Point-level window fields retain their definitions, and a corrected table preserves the raw product's recorded window block. PFS-2232. migration: read the reduction block through `WINDOW_REVS`; use the point block when a point's blade-passage count is needed.

Every family-bearing plan declaration uses the existing pproc/ref skip rule on every row: setup selections, separation assignments, thin boundaries, geometry actions and motion boundaries omit names the mesh lacks, and the plan names the skipped families with the existing warning. A wholly absent entry is left out rather than emitted as an empty selection; the existing refusal for a pproc whose groups share no name with the geometry remains. `--ignore-missing-families false` still asks for refusals. migration: one declaration set can serve a full aircraft and a wing-off mesh without editing its family lists; docs/upgrading.md#families-absent-from-a-rows-mesh-058.

Rotor-block families absent from the mesh are ignored through the existing pproc family selector and plan-warning path. On a `SYMMETRY: PERIODIC` row the wheel has the mesh-present blade families times `PERIODIC_COPIES` blades; the whole-passage check, every passage cut, the blade frames and the wake stabilization's blade count read that one count (NUM_BLADES is per propeller; how the solver reads it on a periodic sector is not measured on a licensed run), and a `qsteady_rotor` sector records it and its inflow harmonics use it. A shared block listing Blade1 to BladeN on a one-blade sector with N copies therefore counts N blades, not N squared, and planning names the skipped families with the existing warning. migration: keep one reference for the sector and wheel; no family-list edit is required; docs/upgrading.md#the-averaging-window-spans-whole-blade-passages-058.

The polar of every row, steady, unsteady or unsteady rotor, is one set of files under `polars/`: `FAM-DIM-P<POL>.csv`, `FAM-ACOEF-P<POL>.csv` and, where the reference declares a rotor, `FAM-RCOEF-P<POL>.csv`, one row per point and family keyed by `FAMILY` and `FAMILY_ID` (the family's 1-based position in the boundary inventory); and `P<POL>-<GROUP>-<KIND>.csv` for TOTAL, AIRFRAME, every rotor (under its alias) and every `[groups]` key, one row per point, formed from the sum of its members' dimensional loads. Every file opens with the run block. An unsteady row is the window average of the run's plots. The trimmed, interpolated and custom-format polars are written beside each group ACOEF file under its stem. migration: read the FAM and group files in place of `P<sim>-<sweep>_<GROUP>.csv`, `SUPER-*.csv`, `*_uns_avg.csv` and `P<sim>-<ROTOR>_rotor.csv`; docs/upgrading.md#0580-post-tree maps every file and column.

`[products] superfile_format` is now `[products] polar_format`, with the same values, applied to the FAM and group files; the old key is read with a warning for one release. `[products] trim_moment` defaults to `CmB`; `CMB25` (and every `CR<f>25`, `CM<f>25`, `CN<f>25`) is read under its new name with a warning for one release. migration: rename the keys.

`[groups]` refuses a key spelled `TOTAL` or `AIRFRAME` (any case), `FAM` or `GRP`, or opening with `P` and a digit; a key equal to a rotor alias is refused at the post and the rotor's own group is written. A reference refuses two rotors of one id, naming both, and a rotor id of 90 or more, naming the group id rule. migration: remove a `[groups] TOTAL` or `AIRFRAME` entry; give each rotor a distinct `id` from 0 to 89.

A file of the 0.57.0 polar layout found under `polars/` is left untouched, never archived or removed, and each kind is named once in one warning ending with the pointer to docs/upgrading.md#0580-post-tree. migration: none.

A command-line user of a deprecated key or flag now sees the deprecation, once, naming the new spelling, under the interpreter's default warning filters; the interpreter's default hid it, because the warning is a `DeprecationWarning` raised in library code. A warning option the user passes (`-W`, `PYTHONWARNINGS`) is left as chosen. migration: none.

The setup page now states how a Python user builds runtime settings: `SolverSettings(runtime={...})` validates a mapping, and `RuntimeSettings` stays a private type (naming it public would add it to the `pyflightstream.cases` root, whose names are fixed). migration: none.

A mesh declares its frame in its boundaries sidecar with the optional key `mesh_frame`, for example `mesh_frame = ["forward", "left", "up"]` (what the mesh's +x, +y and +z point to), and a mesh in another axis-aligned right-handed frame is converted to the expected one (x aft, y right, z up) before the solver reads it. The converted copy sits in the simulation's `mesh_frame/` folder, keeps the face order and the group names, and the run record carries `mesh_frame` (`declared`, `matrix`, `source_sha256`, `converted_sha256`). A left-handed declaration, a saved simulation declared in another frame, a mesh format other than OBJ declared in another frame, and an OBJ declared in another frame on the FSI route or in `pyfs-mesh mark-boundaries` (which do not convert yet) are refused, naming the declaration. migration: none for a mesh with no `mesh_frame` key, which is read as before.

The plan refuses an `unsteady_rotor` row whose averaging window is not a whole number of blade passages, at least one, of every rotor the row turns, naming the passages it spans and the nearest valid window. migration: write the nearest valid `LAST_REVS_AVG` or `LAST_ITERS_AVG` the refusal names; a row whose window already spans whole passages is unchanged.

The post tree names each product's folder by its kind: the plots history is written to `time_history/`, the phase_locked and per_revolution reductions, the harmonics and the disc maps to `reductions/`, and `probes/` holds probe tables only. A file of the earlier layout already in the tree is left untouched and named once per kind in one warning; `products.json` states `schema_version` 2, the tree, and under `migrated` each earlier path with its new one. A reader inside the package falls back to the earlier path with the same warning. New pages: the output catalogue `pproc/index.md` and one page per output file, with the definitions of the post gathered beside them. migration: read the files from the new folders; `docs/upgrading.md#0580-post-tree` maps every path.

Every csv written to `time_history/`, `reductions/`, `probes/`, `sections/`, `series/` and `farfield/` (each far-field row with its point's block), the settings table and the quasi-steady tables open with the canonical run block, `write_recorded_polar` writes the plots history of a recorded folder to `time_history/` with its sections table opened the same way, and the averaged surface carries it as Tecplot auxiliary data and VTK field data. A column the table and the block both state keeps the table's value in each row; a reduction that names its rotor by alias gains `ROTOR_ID` before it. migration: read columns by name; the identity and condition columns now come first, as the run block.

The sections table keys its rows by `FAMILY` (as the OBJ or FSM names the family) and `FAMILY_ID` (its 1-based index in the boundary inventory) and names its rotor by `ROTOR_ID` only, the alias no longer a column (a rotor that declares no `id` is rotor 0); a new `sections/<point>_cp.csv` carries the surface-section export keyed the same way. `[sections] split` chooses one file per point (the default), per family (`<point>_FAM-<FAMILY>_sections.csv`, `_cp.csv`) or both, and refuses any other value naming the three. migration: none for a pproc that states no `split`.

`products.json` states, beside the files, what the columns of the polar files, the sections table and the Cp table are: `kinds` (unit, frame, quantity, sign and definition of every column), `run_block`, `frames` (one `R<id>` per rotor, with its pitch and toe), `families`, `groups` (with their `GROUP_ID` and member family ids) and `polars` (description and run type), and each product entry names its `polar`; a 0.57.0 polar file found under `polars/` is listed under `migrated` with the file that replaces it. The polar files open with the same run block as every other table of the point. migration: none.

The `time_average` and `per_blade` reductions are no longer written, and a pproc that asks for one is warned once: the window average of every family and group is its row in the polar files. migration: read the window average from the polar files.

The geometry group of `pyfs-workspace` is split by what each verb acts on, mirroring `cfd-mesh` and `cfd-geom`: the new `pyfs-mesh` program takes the mesh verbs and the verbs that build, mark and export a workspace geometry (`refine`, `prepare-to-refine`, `audit`, `inventory`, `degenerate`, `trailing-edge`, `convert2midnodes`, `identify-te`, `collapse-te`, `visual-inspect`, `merge`, `scale`, `morph`, `repitch`, `hub-rings`, `sector-to-wheel`, `sector-remesh`, `power-off-body`, `prop-slice`, `iges-grid`, `mesh`, `mesh-generated`, `mark-boundaries`, `export-surface-mesh`, `build`, `accept`, `from-sidecar`), `pyfs-geom` takes `iges-convert` and `pyfs-fsi` takes `beam`; options, defaults, outputs and exit codes are unchanged, and only `build`, `mark-boundaries` and `export-surface-mesh` with `--apply` need the solver. Every `pyfs-workspace geometry <verb>` form, `--help` and leading global flags included, is refused by name naming its new command, and the four `pyfs-matrix` mesh verbs refused since this release name `pyfs-mesh`, wherever they sit after the global flags. migration: replace `pyfs-workspace geometry` with `pyfs-mesh`, or with `pyfs-geom` for `iges-convert` and `pyfs-fsi` for `beam` (docs/upgrading.md).

`pyfs-matrix` keeps the verbs that need a matrix to know what to do (`plan`, `run`, `collect`, `post`, `noise`, `plot-sweeps`, `support`) and `status`; the records, storage and query verbs move to `pyfs-workspace` under their own names (`space-in-use`, `free-space`, `delete-sims`, `sync`, `restore`, `rebuild`, `mark-failed`, `mark-converged`, `search-log-batch`, `show`, `log`, `trace`, `history`, `diff`), with their options, defaults, outputs and exit codes, the settings files, the two matrix homes of `--matrix`, the `--runs` check and the live log unchanged. Every old `pyfs-matrix` form, the storage flag form included, is refused by name naming its new command, and a removed verb is found wherever it stands after the global flags, so `pyfs-matrix --warning-refusals refine` is refused by name too. migration: replace `pyfs-matrix` with `pyfs-workspace` for those verbs (docs/upgrading.md).

`pyfs-matrix visual-inspect`, the pair plot of the design of experiments of the run matrices, is renamed `pyfs-matrix plot-sweeps`, so that `visual-inspect` means the mesh inspection of `pyfs-mesh` alone, which is unchanged. Arguments, defaults and the figure, still written to `post/visual-inspect/<name>.pdf`, are unchanged. The old name is refused by name, naming the new one, also after a global flag. migration: write `plot-sweeps` for `pyfs-matrix visual-inspect`.

### Removed

`post.custom_polar.custom_polar_file_name` and its `post.products` re-export are removed and refused by name; the older removed alias names the current artifact too. migration: read `polars/P<POL>-<GROUP>-ACOEF.dat` beside the group's ACOEF CSV; custom-format reading and writing are unchanged.

The retired polar table's `POLAR_COLUMNS` and `_POLAR_CONDITION_COLUMNS` registries are removed and refused by name. migration: read the current `run_block` and `kinds` column registry in `products.json`.

The run no longer writes `campaign_sweep.csv`: each polar's `TOTAL` group file is complete, and the guide's `Joining polars` stacks several. `pyfs-matrix run --sweep-csv`, the `sweep_csv` keyword of `run_matrix` and `run_campaign`, and `pyflightstream.run.SWEEP_TABLE_NAME` are removed and refused by name with that sentence; the post leaves a `campaign_sweep.csv` of an earlier layout as it finds it. FR-3777. migration: join the `TOTAL` group files (docs/upgrading.md#0580-post-tree).

The post no longer writes the super file (`SUPER-*.csv`) and its superset report, the unsteady polar (`*_uns_avg.csv`), the per-group polar split by Mach (`P<sim>-<sweep>_<GROUP>.csv`) or the standalone rotor table (`P<sim>-<ROTOR>_rotor.csv`): the FAM and group files carry what they held. migration: docs/upgrading.md#0580-post-tree.

The public writers of the products the 0.58.0 post tree retires are removed and refused by name, each naming the FAM and group files: `post.point_tables.write_per_blade_table` and `post.unsteady.per_blade_rows` (the per_blade table), `post.rotor_table.write_rotor_table` (the standalone rotor table), `post.superfile.write_superfiles` (the SUPER file), `post.unsteady_polar.write_unsteady_polar` (the uns_avg polar) and `post.polar.swept_polar_file_name` (the per-Mach polar file name), with their names re-exported by `post.products`. migration: read the FAM and group files; docs/upgrading.md#0580-post-tree.

Five public helpers that lost every caller with those products are removed and refused by name, each naming its successor: `post.superfile.super_file_name` and `post.superfile.plots_last_row` (the SUPER file), `post.qsteady.rotor_speed` (no successor: a row's speed is `RPM<id>` in the run block), and `post.qsteady.validity_cells` and `post.axes.stability_force_coefficients`, now private (the validity columns of the quasi-steady tables, and `CDS`, `CYS`, `CLS` of every ACOEF file). migration: read the FAM and group files; docs/upgrading.md#0580-post-tree.

The public helpers of the retired polar writers are now private, and the old public names are refused by name, each naming the FAM and group files whose columns they computed: in `post.polar` (and `post.products`) `GroupCoefficients`, `group_coefficients`, `polar_row`, `polar_table_columns`, `polar_table_rows`, `drag_columned_rows`, `drag_columns_of` and `group_polar_rows`; in `post.axes` `polar_axis_coefficients`, `rotor_in_plane_axes` and `rotor_in_plane_loads`; in `post.rotor_table` (and `post.products`) `rotor_coefficients` and `rotor_coefficient_columns`; `unsteady_polar_file_name` of `post.unsteady_polar` (and `post.products`); and `results.write_table`, whose successor is `results.to_csv(result, path)`. migration: read the FAM and group files; use `to_csv`; docs/upgrading.md#0580-post-tree.

Four public functions that lost every caller with the retired SUPER file and sweep table are removed and refused by name, each naming its successor: `post.superfile.superfile_row`, `post.superfile.write_superfile_report` and `post.superfile.union_the_workspace_knows` (the SUPER file and its superset report: every family is in FAM-DIM and FAM-ACOEF), and `results.tables.write_sweep_table` (the group files of each polar; `Table.to_csv` writes the derived `sweep_table`). migration: read the FAM and group files; docs/upgrading.md#0580-post-tree.

The writers of the 0.57.0 polar table are removed and refused by name in `post.polar`, `post.products` and `post`, each naming the FAM and group files: `write_polar_table` (the table with DESCRIPTION, GROUP and CMB25), `write_recorded_polar` (the `<polar>_M<mach>_g<NN>.csv` tables of a recorded folder) and `polar_file_name` (that file name). migration: post the recorded runs of a workspace and read `polars/P<POL>-<GROUP>-<KIND>.csv`; docs/upgrading.md#0580-post-tree.

Every deprecated form of the package is removed, and the old form is refused by name with the new spelling (the deprecation ledger holds no entry). Each refusal says what the form became.

`analysis_setup(vorticity_drag_boundaries=...)` is refused. migration: pass the selection to `solver_settings(vorticity_drag_boundaries=...)`.

`plan_matrix(fs_version=...)` and `run_matrix(fs_version=...)` are refused. migration: write `default_fs_version=`; the `pyfs-matrix` command line keeps `--fs-version`.

`pyfs-matrix refine`, `audit-mesh`, `inventory` and `degenerate` are refused. migration: write `pyfs-mesh refine`, `audit`, `inventory` and `degenerate`, which take the same arguments and give the same results.

`pyflightstream.post.inflow_tools.StationHarmonics` is refused. migration: write `InflowStationHarmonics`.

A run matrix at the header of v0.56.0 (no `MESH_ROUTE` column) is no longer read; the reader refuses it, naming the current header. migration: run `pyfs-workspace migrate --apply`, which inserts the column after `GEOMETRY` and changes nothing else.

The `[hub_rings]` key `width` is refused. migration: write `band_width`.

`pyfs-mesh refine --chordwise`, `--spanwise`, `--keep-first-row` and `--out-dir` are refused. migration: write `--normal`, `--parallel`, nothing (a row kept at an interface is its own family, which `--families` selects) and `--out`.

`refine_mesh(chordwise=, spanwise=, keep_first_row=)` and the family keys `chordwise`, `spanwise` and `keep_first_row` of a refinement file are refused. migration: write `normal=` and `parallel=` (keys `normal_factor` and `parallel_factor`); a row kept at an interface is its own family.

`pyfs-mesh audit --csv` is refused. migration: write `--out`.

`pyfs-workspace archive ROOT SIM_ID` is refused. migration: write `archive SIM_ID --workspace ROOT`.

The probe kinds `normal` and `unsteady` of a `[[probes]]` or `[volume_section]` entry are refused. migration: write `kind = "default"` and `kind = "instantaneous"`.

`sector_to_wheel(hub=...)` and `pyfs-mesh sector-to-wheel --hub` are refused. migration: write `center=` and `--center`.

The setup keys `physics_auto_trailing_edges` and `physics_auto_wake_nodes` (the `PHYSICS` command, which has no row on the current builds) are refused by name. PFS-2250. migration: declare the detection in the boundaries file, `[trailing_edges] detect = "auto"` and `[wake_termination] detect = "auto"` (`wake_termination_nodes = "auto"` on a named entry).

The setup key `sonic_velocity_m_per_s` (the `SONIC_VELOCITY` command, removed by build 26.101) is refused by name when the setup is read. PFS-2251. migration: remove the key; the speed of sound follows from the air state of the flight-condition columns.

The setup key `symmetry_loads` is refused by name, in a preset and on a row: whether the loads are the meshed half's or the whole model's is declared only by the run matrix row's `SYMMETRY_LOADS` column, the one route to `SET_ANALYSIS_SYMMETRY_LOADS`. `row_symmetry_loads` takes `from_setup` as optional; the package passes none. PFS-2255. migration: move the value into the row's `SYMMETRY_LOADS` column (`true` or `false`).

The per-mechanism separation keys `valarezo_separation_boundaries`, `crossflow_separation_boundaries` and `axial_separation_families` are accepted only on the builds whose command database rows carry their commands (26.100 and earlier); on a later build each is refused by name at plan, naming the named separation-model keys (`airfoil_separation`, `bulk_separation`, `axial_vortex_separation`, `cylindrical_bulk_separation`, `stratford_bulk_separation`) instead of the command's build refusal. PFS-2257. migration: on 26.101 and later, declare separation by the named models.

The pproc key `base_regions` is refused by name, empty or not: a base region is declared by `[base_regions.<family>]` in the boundaries file beside the geometry, by the run matrix row's `BASE_REGIONS` column for a per-row choice, or by the setup's `base_region_operations` on an opened simulation. Missing families follow the common skip rule; a skipped base that would renumber an indexed operation is still refused. PFS-2252. migration: move the list to the row's `BASE_REGIONS` column, or declare `[base_regions.<family>]` in the geometry's boundaries file.

Thin boundaries are declared with the geometry: `thin_boundaries = ["Wing"]` in the boundaries file emits `SET_THIN_BOUNDARIES` (an empty list `DELETE_THIN_BOUNDARIES`), read from the `thin_boundaries` key of the boundaries file the row binds (a value that is not a list of boundary names is refused at plan); the setup key `thin_boundaries` is refused by name, and the setup standard `s947` is retired (its ID is not reused). PFS-2256. migration: move the list from the setup to the geometry's boundaries file.

The rotor-row forms refused since 0.15.0 (`MOVING_BOUNDARIES` in a MOTIONS record, `FAMILIES` in a rotation record, `families = 'each_blade'`, `'airframe'` and `'blades'`) keep their refusals and their migration lines, which are now plain refusal texts and no longer entries of the deprecation ledger. migration: none.

### Fixed

The Python API reference lists the supported bindings of `run.cli` and `script.helpers` explicitly, preserving their existing package re-exports while keeping retirement hooks out of the documented surface. migration: no call-site edit; by-name retirement refusals are unchanged.

The CLI home cut keeps the current error and warning classes and the derived `sweep_table` reader at their earlier public import paths. Former re-exports and bookkeeping helpers of the retired sweep file, geometry dispatcher and analysis-setup forwarding promise now refuse by name with their replacement, rather than failing with an unexplained missing attribute. migration: follow the refusal to the current product or tool; docs/upgrading.md#0580-post-tree.

Repeated coarse reference checks emit one precision note per stated reference quantity and value in a post, with a fresh note on the next post. Reference mismatch checks are unchanged. PFS-2124.029. migration: none.

Window-averaged FAM and group ACOEF files retain the plotted drag split, including `CD0` and `CDI` on histories that print `CDO` and `CDI`, and `CDV` and `CDP` on histories that print that pair. The split uses the same window as the loads and the ACOEF reference dynamic pressure. P0580-XFIX-3. migration: post the retained histories again to replace the missing values; docs/upgrading.md#polar-files-by-family-and-by-group.

Correct the observed solver `CL` versus projected `CLW` differences: a retained steady case reaches 4.10 per cent above the projection, and a rotor history has the opposite sign. The projection definition is unchanged. P0580-XFIX-1, P0580-XFIX-2. migration: none.

The propeller slicer (`slice_propeller`, the prop-slice verb) no longer swaps the leading and trailing edge of a blade section whose two ends are equally sharp or round (widths at 5 percent of the chord within 5 percent of the wider): the end ahead in the blade's motion sense leads, so that station's `beta_deg` is no longer 180 degrees off; a section with a real round nose keeps the rounder-end rule unchanged; and a section whose beta then lies beyond 90 degrees in magnitude (ends just outside the tie, the rounder one behind in the motion) is turned about its mid-chord, so beta folds into (-90, 90] and a feathered or reversed blade is not supported. PFS-2262. migration: none.

The last point of a grouped job (`--batch`, `--polar-sweep`) on a machine whose profile states `[log] export_log = false` gets its log as every other point does (PFS-2258). Each point's log is cut from the scheduler's log at the `Solution cleared. Initialization removed.` line the next point's transition prints; the last point had no next one, so its segment never ended and `collect` left it without its log, its text at the end of the master log, until the job's end was shown. The job script now closes the last point with one more `REMOVE_INITIALIZATION` before `CLOSE_FLIGHTSTREAM` (checked against a stand-in scheduler; not yet confirmed on a real job); a job whose points export their logs is unchanged. migration: none; a job submitted by 0.57.0 or earlier keeps the old ending, and `pyfs-workspace search-log-batch` writes its last point's log.

The quasi-steady corrections of a rotor group's RCOEF file read the calibration's `THRUST` and `TORQUE` as its `T` and `Q`, and read every component with the sense of the rotor frame, so a 0.57.0 calibration of a rotor declared aft (whose RCOEF `CT`, `T` and in-plane set count opposite to 0.57.0) keeps the sign the corrections page gives (`CT' = GAIN_0P CT - OFFSET_0P` there); `CT` and `CQ` are `NA` where only `THRUST` or `TORQUE` is corrected. migration: none.

The route 2 helper (`sector_offset_calibration`, `pyfs-workspace calibrate`) states its offsets in the sense of the rotor's declared axis, as the corrections read them: for a rotor declared aft it writes the RCOEF difference of the sector and the wheel with the opposite sign, so the post applies the sector's own rise on the RCOEF file and on the average table. migration: none.

A group of the polar files that selects no family of one point's loads (a tail-only point and a `WING` group, a rotor whose blades one export does not state) has no row at that point and is named under `skipped` as `polars/P<POL>-<GROUP>-ACOEF.csv#<point>` with its selector, never a row of `NA`; `TOTAL` and `AIRFRAME` sum the families the point states, and a FAM file has no row for a family the point does not state. migration: none.

A point whose loads export states an analysis frame of unknown rotation is no row of the polar files, never an all-`NA` row: it is warned with the 0.57.0 reason (the frame it states) and named under each group's `polars/P<POL>-<GROUP>-ACOEF.csv#<point>`. migration: none.

A point of the polar files whose `ALPHA` or `BETA` is not a finite number writes `NA` in the frames the angle turns (`W` and `S` for `ALPHA`, `W` for `BETA`, with `CTW`, `CQW`, `ETAW` and the `S` set of the RCOEF files) instead of reading the angle as zero, and is warned once per polar; the `B` and `R<id>` cells keep their numbers. migration: none.

The static points of a polar with a rotor (`VINF = 0`) are warned once, naming them and the RCOEF cells they state as `NA` (`ETA`, `ETA<f>`, `TC` to `MCA`). migration: none.

A steady point that records no air density states its coefficients in the ACOEF and RCOEF files, which are the loads export's own (the density cancels), with its DIM rows and the RCOEF `T`, `Q` and `P` as `NA`, instead of `NA` everywhere; an unsteady point without a density keeps `NA` coefficients. Both are warned naming `RHO`. migration: none.

`FAMILY_ID` is the run record's `inventory` position, or the loads table's order for a record written without one, and no longer changes with whether a geometry file on disk still has the record's sha256; `FAM-RCOEF-P<POL>.csv` is written only where a family of the polar sits inside a rotor, never as a header with no row. migration: none.

`ETAW` of the RCOEF files counts the wind-axis force in the sense of the shaft, fixed once per rotor, as the rotor coefficients page defines it: a rotor whose shaft is square to the body's `+x` (a lift rotor) counts it along the stream, so its `ETAW` keeps the 0.57.0 sign instead of the opposite one. migration: none.

The post again warns when the rotor a row sweeps did not run at the advance ratio the row asked for, naming both, the run block's `J<id>` and the speed, free stream and diameter it comes from, now from the polar files of the rotor's group. migration: none.

A quasi-steady point whose `<point>_qsteady.json` record is missing, cannot be read or is of another schema is no row of the RCOEF files (the rotor's speed is the record's), named under `skipped` for each RCOEF file with the record's own reason and warned, instead of being read silently from its loads export as one clocking; its other polar rows are kept. migration: none.

The `products.json` entry of every steady polar file states its `source` again, as the 0.57.0 rotor table's did (`the loads export of a steady run`, or `mean of <k> clockings` with `clockings` for a quasi-steady wheel), and the entries of a rotor group's files name the rotor under `rotor`. migration: none.

The quasi-steady wheel's correction route and `pyfs-workspace calibrate` (`sector_offset_calibration`) read the rotor group's RCOEF file, `P<POL>-<ALIAS>-RCOEF.csv`, instead of the retired rotor table: the corrected file is `P<POL>-<ALIAS>-RCOEF_corrected.csv`, a calibration's `CN`, `CS`, `CMN`, `CMS` correct `CFZ`, `CFY`, `CMZ`, `CMY` with the signs of the R<id> axes, every RCOEF column formed from a corrected component is `NA`, and the rotor's `J<id>`, `RPM<id>` and `D<id>` are read from the run block; the correction runs after the polar files. migration: a calibration file is unchanged; read the corrected RCOEF file where the corrected rotor table was read.

A polar whose rotors cannot be planned, because the record's matrix has lost its row or the reference the row names cannot be resolved, is named under `skipped` as `polars/P<POL>#rotors` with the reason, instead of writing its files with no rotor and no word. migration: none.

A point that records one flat rotor speed while the reference declares several rotors is named under `skipped` (`polars/P<POL>#rotor_speed=<point>`, naming the rotors): nothing says whose speed it is, so each rotor's `RPM<id>` and the coefficients over its rate are `NA` there. migration: none.

A rotor whose record states `blades = 0` is refused by name in the polar files (`polars/P<POL>#rotor=<ALIAS>` and a warning): its RCOEF rows and its `R<id>` frame columns are not written. migration: none.

A row of a rotor group's RCOEF file whose `ETA` exceeds 1 is warned again, naming its run and the file, as the 0.57.0 rotor table did. migration: none.

A velocity whose square overflows a float (1e200 m/s in a damaged export) gives `NA` coefficients in the polar files instead of an `OverflowError` that cost the polar its files. migration: none.

The recorded FSI tip deflection and twist of each blade (`tip_deflection_m_blade_<n>`, `tip_twist_deg_blade_<n>`) are trailing columns of every group's DIM and ACOEF files again, one recorded run per row, as they were of the 0.57.0 group polars. migration: read them from the group files.

The far-field cells of a point (`<Q>_FF_<variant>_<target>`) are trailing values of every group ACOEF file again, before `MESH_FACES`, `NA` where a row has none, and a cell read off the row's window is named under `polars/<file>#farfield`. migration: read them from the group ACOEF files.

An `IDENTIFIERS` name spelled as a column the run block writes (`POL`, `ALPHA`, `RPM0`) is refused by name (`run_block/<POL>#identifiers` and a warning) and every table is written without it, instead of the simulation losing its run block and every polar file. migration: rename the identifier.

Two `[groups]` keys that are one file name after the rule of the group files (`Left/Right` and `Left_Right`) are refused when the pproc is read, naming both, instead of the second group's files overwriting the first's. migration: rename one of the keys.

Two `[groups]` keys that differ only in case (`Wing` and `WING`, one file on a Windows file system) or a numbered key and its `g<NN>` twin (`"1"`, `"01"`, `g01`) are refused when the pproc is read, naming both; a key that reaches the file name of a rotor's alias after the same rule (`PUSHER/` against `PUSHER`) is refused at the post, naming both, and the rotor's own group stands. migration: rename one of the keys.

The cuts of the geometry assembly (stage S10) keep a face thinner than their fuzzy value: no cut takes more than a tenth of the narrowest mean width of the faces its pieces bring to it, so a blunt trailing-edge base of 40 micrometres on a 2.5 m wing is no longer merged by the 50 micrometre value, with the junction curve across it. A kernel regression covers a body seam in the plane of a blunt base, at full size and as a small wing on a large body. migration: none for a model whose faces are all wider than 0.5 mm, where the fuzzy value is unchanged (checked on the CI wing; the wider geometry suite runs at the release). A base thinner still (20 micrometres on a 2.5 m wing) stops by name and is registered as PFS-2236.

## [0.57.0] - 2026-11-13

### Added

`pyfs-geom split-symmetry` and `split_symmetry` cut a full model at its symmetry plane (y = 0 by default) and write the positive half: the faces crossing the plane are cut on it by the kernel, the names are kept, the cut edges stay open on the plane, and the record gives the face counts, the cut length and the areas per component.

Add explicit runtime setup policies for topology-aware local thread counts and solver subprocess affinity, retaining the resolution in run evidence. Unset runtime settings preserve the existing serialized case and record shapes.

Clear stale Windows last-error state before enumerating solver windows, preserving refusal on a new enumeration error.

A campaign can run several of its simulations at once on one machine. `pyfs-matrix run --parallel N|auto`, `run_matrix(parallel=...)`, `run_campaign(parallel=...)` and the `parallel`, `licence_seats` and `ram_floor_gb` keys of the setup `[runtime]` block bound the solver runs alive at once (default 1, at most 8; `auto` is 2 on a multi-core machine, within the configured licence seats and the free memory). A further run waits while free memory is below the floor, and a run that fails on the licence lowers the bound to one and is repeated once. Every case is staged first, manifest appends are serialised, a read of `runs.json` in the process is kept out of its replace (on Windows a file held open cannot be replaced), a read or a replace that meets another process's brief hold of it on Windows is retried for about a second, and a failed run does not stop the others. migration: none; without the option or the key the run is serial and records the same rows.

Record unsteady callback wall timestamps, per-step intervals and the last-20 mean in run and cost evidence. A launch wrapper records timing separately from the count-only program, whose state remains only the step count.

Add `pyfs-matrix search-log-batch`, which writes the log of a batch point that has every other file but neither its log nor its cumulative log, cutting the segment of its order from the job's master log (`<job stem>.job-log.txt`, the scheduler's `FTS<first sim>.l*`, or the only `FTS*.l*`; a profile's `native_log` is read first). It previews unless `--apply` is given, leaves `runs.json` untouched so that `collect` then judges the point from its log, and names several candidate master logs, no master log or a master log with too few points without writing anything; `--master` chooses the file.

Added the `pyflightstream.geometry` package: a validated component parameter record (`ComponentRecord`, with an exported JSON Schema and SHA-256 pin check), a TOML geometry configuration boundary (`load_config`, `resolve_config`), and, in private modules behind them, NACA and CST sections, spanwise spline distributions, lifting surfaces with root fillet and flat, rounded or ridged tip caps and the B-spline patch exchange type. Pure numpy and scipy; no geometry kernel is imported.

Added generation of a named IGES file from a parametric configuration: bodies of revolution and superellipse bodies as a quadrilateral curve network, the wing-fuselage fairing, component placement with parent attachment, and `generate_iges` (public in `pyflightstream.workspace.geometry_pipeline`, run by `pyfs-geom run`; assembly by surface fragment with a transition ring, an edge audit, and one 406 NAME per component on its own level). Added `check_against_original` (same module, command `pyfs-geom check`), the forward and restricted reverse deviation of a rebuilt surface from an original under the named profile `study_default`. The OpenCASCADE parts use the gmsh kernel and stop with a message naming the library when it cannot load; the pure geometry math stays importable without it.

Added `mesh_generated` (public in `pyflightstream.workspace.geometry_pipeline`, command `geometry mesh-generated`), the all-quad surface mesh of a generated parametric configuration: structured patches meshed from their role (spanwise constant width with a refined tip, chordwise growth from the leading edge, constant azimuth and axial step on a body band), a planar all-quad flat tip cap, the wing-fuselage transition ring as the only triangles, orientation outward, the acceptance checks (inverted, degenerate, non-manifold, free edges off the symmetry plane, distance to the source) and OBJ output with one group per component. The spacing laws, rules and checks are pure numpy in `pyflightstream.geometry._mesh_rules` and `_mesh_topology`; the meshing uses the gmsh kernel and stops with a message naming the library when it cannot load. Equal to the research mesher node for node on a comparison test (tier 2).

Added the commands of the parametric aircraft pipeline: `pyfs-geom run` (a named IGES from a configuration), `pyfs-geom identify` (the planform and the root, middle and tip CST sections of a lifting surface read from an original IGES, with `--config-out` writing a configuration that rebuilds it), `pyfs-geom check` (forward and restricted reverse distance of a rebuilt IGES to an original under the named profile `study_default`; exit 1 when rejected), `pyfs-workspace geometry mesh-generated` (an all-quad OBJ with its acceptance checks) and `pyfs-geom schema` (the JSON Schema of `ComponentRecord`, or the validation of a record and its pins). Their Python entry points `generate_iges`, `check_against_original`, `mesh_generated` and `identify_lifting_surface` are public in `pyflightstream.workspace.geometry_pipeline` (provisional). Identification covers lifting surfaces; bodies, rings and propellers are not identified in this release. A page, `docs/geometry-parametrization.md`, describes the pipeline.

Fix the IGES reader-profile distance check for surfaces with unequal parameter
ranges and for points near a parameter bound.

migration: No input change; valid boundary curves near parameter bounds no longer
fail the surface-distance check because of finite-difference scaling.

Measure shared cap boundaries at S8, including the corner-cap side edges, and
stop the run with `closure.cap_edge_gap` when the gap exceeds 0.005 mm.

migration: IGES export writes PREF 1 for requests for either model space (2)
or either space (3), with a warning naming the replacement.

The closure stage measures lifting models handed to it by preceding custom
stages through `RunContext.state["lifting_models"]`; absent models are built
once and retained for subsequent checks.

The geometry run exports the retained assembly faces, with one IGES and layout
sidecar per source piece and a manifest recording its generated version,
surface identity, kept-face ownership and measured trimmed areas. Lifting
skins, fillets and blisters carry their original bases and UV loops into the
assembly instead of sampled layout patches.

migration: S11 writes `manifest.json`, per-piece IGES and layout files, and
isolated face files for read-back checks beside the combined IGES.

S11.V checks manifest membership, piece versions and source identities against
the selected registry and the separately retained generation record.

migration: A configuration now refuses variants excluded by its own registry
entry, even when the variant exists elsewhere in the configuration file.
Applied-control variant export is recorded as not yet supported, without
publishing clean geometry under the requested variant.

S11.R reimports every component and each isolated face in fresh kernel
processes, comparing face counts, sewn free edges and per-face trimmed areas.
It rejects a relative face-area difference above 1e-3 and component area
above the source area plus `acceptance.area_excess`.

migration: Read-back checks now have their own S11.R stage record and run-log
entries; `--until S11` stops after writing and does not claim read-back checks.

S11.S imports the combined file in one operation at each sewing tolerance,
1e-5 m and 5e-5 m. It reports introduced free edges against the input curves,
triple edges and new sub-5 mm slivers, listing the thin faces in each import.
Unassembled pieces now retain their original sliver count as well as their
free edges, so existing thin faces do not become export defects.

Source coverage checks the distance to kept faces in world space, respects
original trim exclusions and integrates cell areas against the kernel's
source area. It records covered, legitimately removed and missing areas,
including the largest missing region and its centroid.

migration: S10.D8b uses `acceptance.coverage_spacing` and reports
`coverage.area_sum` with a relative limit of 1e-3. A displaced face cannot
pass coverage merely because its parameter coordinates contain the source.

The export manifest uses `pyflightstream-geom-manifest/1`, with piece records,
file digests, parameter, surface and build identities, junction rows and
measured areas. Reimport fills its measured area; an unperformed measurement
stays null. Layout sidecars preserve the original base order and all source
trim loops, including those with no retained face.

migration: The provisional manifest's component mapping is now the specified
`pieces` list. Each piece has an integer `faces` count and a `face_records`
list containing its retained-face measurements.

S11 counts the faces actually emitted in every file and rejects solid
entities. S11.P measures reader compatibility, requires both boundary
curves with PREF 1 and parameter-space use 05, and compares the written
copies of each base at 1e-12. It independently verifies the sidecar's
original bases and loops against the generated source identity.

migration: Reader and shared-base checks have their own S11.P stage and log
record. `--until S11` performs the write audit; a complete run continues
through the profile, reimport and sewing audits.

S13.R stores the fitted defining sections as B-splines in resolved TOML,
reloads them in a pure regeneration, and compares every piece's bases and
trim loops with the independently retained source identities. This works
in a fresh process without a section refit. S13 independently identifies
written lifting pieces; unsupported component types are explicitly skipped.
Run reports retain the written surface and build identities.

migration: The regeneration and reverse identification checks have separate
S13.R and S13 records. Applied-control variants remain not yet supported.

S12.C exercises the existing IGES converter and checks retained face counts.
S12.G grids the retained named faces through the existing mesher, checks its
CAD boundary audit, and records a boundary reference. S12 re-reads that mesh
to reject introduced open seams and triple edges, then finds each lifting
piece's upper trailing-edge rim from its sidecar roles.

migration: Reader conversion, gridding and the final audit have separate
records and named checks. This diagnostic grid uses 16 cells in each
structured direction and does not replace a user's production grid.
Conversion checks reject a written face-count mismatch before invoking the
native IGES reader, returning a failed `gate.convert` check for a missing face.

Control-stage kernel support now splits imported faces along their own parameter
lines while retaining existing trims, and measures minimum clearance between
trimmed face sets with the native kernel distance operation.

The provisional geometry stages facade also supplies a pinned-skin partition:
stationary and moving pieces share the original skin through iso trims, with
separate exact boundary-matched closure bases. Physical gaps, motion and the
control-surface command are not supplied by this partition helper.

Migration: none for existing callers; two kernel adapter operations are additive.

Control sub-step checks measure written/read face counts, sewn free and triple
edges at 0.01 mm, native clearance to hosts, and named slot openings. Post-cut
checks accept named junction lengths and clean-reference lengths; their shared
trimmed-assembly integration remains pending.
Each F check has its own stage-table row and runner callback. Supplied control
boundaries produce stage records and geom-run.log lines; a failed check stops
the runner before the next sub-step.

Resolved plain-flap and aileron entries now produce stationary iso trims,
closed moving pieces, span gaps and rigid deflections in the placed component
frame. F0, F1, F2 and F4 read and measure those files; applied-controls.json
carries the numerical bases and trims for subsequent export integration.

The add-control-surface verb and API now apply plain controls to normalized
polynomial IGES skins. Native iso splitting retains source trims and unrelated
components; new boundary closures and rigid motions produce separate named
pieces. The returned record reports sewn closure and the input digest.

Configured body hosts now feed F3 automatically. Native face-set distances
and the source-file digests appear in the stage record and run log. Applicable
F5/F6 waits remain incomplete until the trimmed assembly boundary is supplied.

Combined checks now include one angle choice from every control, so a second
control cannot disappear from an otherwise closed main/control configuration.

Explicit exposed roots map eta into the planform semispan. Named engine
bounding sections split a control into closed inboard and outboard pieces;
missing bounds retain one piece with a recorded warning. Host-derived limits
without a measured boundary refuse instead of using an invented station.

Distinct control deflections retain distinct piece names even when they differ
after six significant digits. Integer angle labels such as `flap-d15` stay unchanged.

The body-generation example uses the unit-bearing configuration keys `length_mm` and
`radius_mm`, preserving the example's dimensions.

The patch sampler and stage-table lookup document their parameters and results;
the lookup also documents its typed refusal for an unknown stage.

The geometry stages facade imports its junction implementation directly and exposes
it under the existing public `junctions` name.

Assembly documentation states the dominance and removal requirements directly.

Comparing incompatible pole nets raises `InputValueError` naming `first` and `again`,
the incompatible sizes, and the matching-net requirement.

The parity fallback is documented by the dominant component's role.

The generated library graph includes the junction checks' typed-error dependency.

migration: incompatible pole-net comparisons raise the package's `InputValueError`,
which remains a `ValueError` subclass.

A named IGES file written by the package now imports directly into the solver's CAD import: every curve a trimming boundary (142) names in parameter space, and each member of its composite, carries entity use flag 05 (2D parametric), and the 142 itself 00. A face the kernel would write with no parameter-space outer boundary (a surface's natural boundary, or a plane or other analytic surface) is written as a B-spline copy that carries one; the copies leave the model after the write. The solver reads no face from a boundary that states PREF 2 (model space preferred), so a PREF 2 asked of the writer is warned about and written as PREF 1.

The IGES reader profile now states the degrees the solver was observed to read (1, 3 and 5 in either direction, from a licensed probe on build 26.127), so the degree warning no longer fires on the degrees a generated skin carries. It also records inner loops as read, so a face with inner boundaries is no longer warned about: the probe face with a hole read with the hole subtracted, converted and imported directly.

migration: none; a degree outside 1, 3 and 5 still warns.

The geometry TOML takes the keys of the one-skin parametrization. A lifting surface reads `sections.items` entries of the form `{eta, bspline}` (degree, clamped knots and 2-D poles, kept exact), `sections.form` (`bspline`, the only stored form; `cst` is read as an input route with a warning, `cubic` stays refused), `sections.continuity` (`C2`), `sections.tolerance` (2e-5 of chord for analytic sections, 1e-4 for a coordinates file), `sections.pin` (chordwise x/c lines), `spanwise.law` (`ruled` or `smooth`), `spanwise.lines` and `root` (`open` or a cap kind). A body reads `regions`, `nose_cap_fraction`, `tolerance` and `degree`. Planform parameters plus sections stay the input of every lifting surface, with flap and aileron spans and nacelle bounds stated as fractions of the semi-span. `base_strip` is removed: it is skipped with a warning like any unknown key. migration: delete `base_strip` from a geometry TOML; the trailing-edge strips follow the one-skin layout.

A geometry file takes the key names of the published input form. A lifting surface: `planform` with `sref_m2`, `aspect_ratio` and `taper` (or `semispan_mm`, `root_chord_mm` and `tip_chord_mm`; the semispan includes the tip cap; Sref is the published area of the whole surface, of one surface for a single fin on the plane), `root_le_mm`, `le_sweep_deg`, `dihedral_deg`, a `[surface]` table (`span_axis`, `twist_axis`, `model`, `section_type`), `[[stations]]` (`eta`, `twist_deg`, `section` of kind `bspline`, `naca`, `cst` or `coords`; a B-spline section may name a JSON file with `degree`, `knots` and `poles`), `[cap]` (`type`), `[[control]]` (`eta = [inner, outer]`) and `[[engine]]` (`eta_axis`, `half_width_mm`). `eta` is a fraction of the span station where the tip cap starts. A body: `length_mm`, `nose = {kind}`, `tail = {kind}`, `parts` and sections with `half_width_mm`, `half_height_mm`, `centre_z_mm` and `radius_mm`. A file with `[surface]` or `[body]` and no `type` is read as one component. The earlier names were never released and are refused with the new name; every message names the key as written. A key without an implementation yet (`[[bay]]`, a cap template, a tabulated flap cove, per-station trailing edge thickness, a nacelle spinner) warns by name and is skipped. migration: rename `planform.span`, `height`, `area`, `root_chord`, `tip_chord`, `sweep`, `dihedral`, `orientation` and `twist_axis`, `tip_cap` (with `kind`), `control_surfaces` (with `eta_in` and `eta_out`), `sections.items`, `sections.airfoils`, `sections.eta`, `sections.nacelle_bounds`, and a body's `length`, `rear`, `nose`, `stations` and section `width`, `height`, `centre_height`, `radius` to the names above; give one complete planform set.

Every `pyfs-geom` run and every doe set now writes `geom-run.log`, a plain-text log beside the stage records, written as the run proceeds. It names the configuration file and the package version, then lists each sub-step in order with its inputs, each check with its measured value, threshold, unit and verdict, its wall time and its warnings, and ends with the sub-step where the run stopped and why, or that it completed, with the sub-steps not reached and the checks not measured. A refused run, and a doe set whose worker faulted or was refused, now leave `report.json` and `geom-run.log` in their set folder, and a set run again into the same folder starts without the earlier run's report and log; a stage record carries its wall time.

migration: none; the log is a new file in the run folder.

Body regions for the geometry package: a fuselage is cut only where its definition changes and a nacelle in bays, each face fitted with the fewest spans that hold the law within a tolerance, and faces that share an edge share its curve so the tangent plane is continuous. Internal; no user-visible change until the body verb takes the new plan.

The geometry package stores a lifting-surface section as one direct degree 5 B-spline with C2 interior knots, converted from a NACA 4 or 5 digit designation, a coordinates file or CST coefficients on one common knot vector with the fewest spans that meet each conversion limit, or read exactly from a `bspline` input. A coordinates file with a sharp trailing edge takes the section base, with a warning, and the resolved input records the base each file section uses.

migration: no user-facing change yet; the lifting skin still reads the CST form until the skin switches to the B-spline form.

The geometry package builds a lifting surface as one B-spline skin from its defining sections, ruled by default (degree 1 spanwise, one pole row per defining section, a section inserted where the twist or a non-linear planform law departs from the ruled loft by more than the section tolerance) or smooth (cubic). Its upper and lower faces are trims of that skin in parameter space, cut at the nacelle bounds; the blunt trailing edge is a face of its own that shares both edges with the skin; the caps take the skin's tip curve as their rim; nacelle bounds, control-surface ends and listed span lines are iso lines of the skin, hinges are pinned iso lines; and the mesh layout is the skin split at those lines, recorded beside the geometry. The planform span includes the tip cap. The stage records add `law.ruled_twist`, `skin.section_exact`, `trim.closed`, `trim.in_domain`, `trim.iso_exact`, `trim.partition`, `trim.outer_only`, `closure.rim_shared` and `continuity.internal`, and the surface identity includes the faces' trim loops.

migration: generated lifting surfaces change shape within the section conversion limit (2e-5 chords), a surface with a rounded, ridged or lofted tip cap now ends its skin where the cap starts so that the cap ends at the stated half span, and nacelle bounds no longer add face edges to the generated faces.

The geometry package builds a `fillet` between a lifting surface and a body or a blister, and a `blister` under a body, and `generate` writes both. The fillet follows the line where the lifting surface meets its host, each section a cubic blend tangent to both and set by the laws `radius`, `handle` and `setback` (one value or a list along the spine; the radius defaults to 0.05 of the root chord); its base surface runs past both contact lines by `host_band` and `wing_band`, and its lower and upper faces are trims of that base, the lower one from the trailing edge unless `extend_lower_to_te = false`, which starts it at the thickest point. A closing face shuts the fillet at the trailing edge against the wing's blunt trailing-edge face and the host. The lifting surface may be rolled, so a fin fillet builds on both sides of a fin. On a blister the fillet lies on the blister's face, outside the body the blister lies on. The blister is a loft of sections in planes of constant x, superellipses or the sections of a `sections_file` (CSV columns `station`, `y`, `z` in metres whatever `[units]` declares, which a configuration with another length unit is warned about; keel to a point inside the host), closed in a pole at each end, split at its deepest station into a front and a rear base that share one edge, each running into the host and trimmed where it leaves it; `profile.depth` may be given per station, and `of = "host_length"` reads stations and depth as ratios of the host length. A `pyfs-geom` run builds each piece in its own sub-steps of the stage table, `S8.B1` to `S8.B3` for a blister and then `S8.F1` to `S8.F3` for a fillet, which may lie on a blister (build, trim by host, closure), each writing its record with the piece's inputs and stopping the run at its first failed check; a piece whose build cannot go on (hosts that do not meet, a blister section that does not enter its host) fails the run at the sub-step whose check that is, with the value measured. The checks are `fillet.spine`, `closure.tangent_host`, `closure.tangent_wing`, `closure.contact_gap_host`, `closure.contact_gap_wing`, `closure.base_present`, `fillet.host_footprint`, `fillet.contact_on_face`, `closure.free_edges`, `section.residual`, `continuity.bluff_jump`, `blister.crease_on_host`, `trim.closed`, `trim.in_domain` and `trim.area_removed`. The keys `mesh_zone` and `spine` of a fillet and `profile.plateau` and `profile.mirror_x` of a blister, which this version does not apply, are reported in the warnings and skipped, as are a blister's width, exponent and depth when a sections file gives its shape. A blister with fewer than three stations is warned about when the configuration is resolved and refused when it is built.

migration: a configuration with a fillet or a blister component, refused by `generate` before, now generates them.

The junction stage S10 of a `pyfs-geom` run now assembles the members of a configuration by its `[[dominance]]` rows, as a sequence of sub-steps each with its own measured check, record and log lines: the pieces loaded and touching, each piece regenerated, its symmetry edges, the open rims of a dominated piece buried in its dominant, the openings of a dominant on the piece it lets through, each piece alone written, read back and sewn at 0.01 mm and at 0.001 mm, body joins and cuts by one fragment per group of pieces (junction on both surfaces, chains closed, loops closed, one curve per junction, a shared vertex where faces meet, its parameter-space curve on each face, its length), groups of three pieces or more, projected junctions (a fillet's contact edges imprinted on its hosts and closing on the cut), the hosts split, the inside removed region by region from each piece's own exposed side with the area checked against what lies inside or under the dominants, the skin coverage of every source patch in parameter space, the joins written and sewn in one import, and the whole written, read back and sewn at 0.01 and 0.05 mm with the free edges, triple edges and slivers it introduced, and the clearance of pieces in no row. The run stops at the first failed check and names the sub-step and its class (strategy or bug). A configuration whose members no dominance row joins skips the sub-steps with that reason and opens no kernel.

migration: none; a run with no `[[dominance]]` row is unchanged, and S10 no longer reports its checks as not measured.

Sewn control checks use sub-step-specific IDs in the stage table, records and
run logs, such as `control.f1.free_edges` and `control.f2.free_edges`.
Migration: consumers of control topology check IDs must include `f1`, `f2`,
`f4`, `f5`, `f6` or `f7` after `control.`. Face-read and host-contact IDs are unchanged.

Stated Fowler entries now construct a square cove, an elliptic nose and a
closed nested flap. Cove faces split at every skin span knot. Each deployed
flap uses one rigid pivot-axis rotation and translation; gap and overlap are
measured on the polynomial section curves at 49 span stations. Exterior
identity is measured outside the nose and lip gap bands. The single cove p3
station specifies a constant normalized roof-wall height over the span.

Fowler cove bays, nesting, motion laws and retracted exterior each have a
separate stage record and run-log entry. The imported-skin edit also builds
the cove and nose, preserving source trims on the retained exterior faces.

F7 builds the requested registry variant automatically, retaining all selected
components and all angle combinations of the active controls. A standalone
vertical surface receives a planar root cap; its measured area and the
combined files' sewn free and triple edges appear in the F7 record.

Fowler measurements now inspect the actual applied bases. A changed flap
position, altered exterior, reduced nesting clearance or missing cove bay
fails its own check. A failing nesting check stops at FW2 before motion-law
records are written. The strict 0.01 percent chord law threshold is recorded.

F7 applies configured host junctions using exact restricted control faces
and the existing measured assembly operations. Junction lengths and the
assembly sub-step records accompany each angle combination; sewn closure
alone cannot stand in for a junction that was never formed.

Imported-control validation preserves caller tables. A swapped file/table
input raises InputValueError, and unknown nested keys remain visible in
the returned warnings without being removed from the caller's data.

For example, apply a stated Fowler entry to a normalized polynomial skin
whose lower trailing edge is u=0, leading edge u=0.5 and upper trailing edge
u=1, with v running along the span. This entry is exercised by the public
edit regression test:

```toml
[[control]]
name = "flap"
kind = "fowler"
eta = [0.2, 0.7]
chord_ratio = 0.25
gap_span = 0.01
deflection_deg = [0, 15]
cove = {wall_x = 0.72, lip_x = 0.94, p3 = {eta = 0.45, z_over_c = 0.035}}
nose = {kind = "elliptic", radius = 0.01}
nested_dz_pct = -0.2
clearance_pct = 0.1
kinematics = [{deflection_deg = 15, pivot_x = 0.75, pivot_z = -0.1, gap_pct = 2.0, overlap_pct = 1.0}]
```

Read the entry with `tomllib` and pass its `control` list to
`workspace.geometry_pipeline.add_control_surfaces("panel.igs", "panel", entries, "fowler.igs")`.
The returned record includes the Fowler measurements and warnings; the output
contains separately named main and angle alternatives. Registry variants
select the active controls and F7 checks each angle combination separately.

Add the CAD kernel interface of the geometry stages and its first adapter. The named IGES writer now fixes the time stamps and empties the author of the global section, so two processes write byte-identical files and no account name reaches a file; kernel initialization works off the main thread; a kernel library that is missing or cannot load raises `KernelUnavailableError`, a `MissingExtraError` that names the failing library; and a reader profile gate reports rational, unclamped, three-sided and unnamed faces and refuses solid entities.

migration: none; the kernel stages are unreleased and `MissingExtraError` handlers still catch the new error.

The new `pyfs-geom` command line runs the geometry pipeline as stages S0 to S13 (`run`, `doe`, `validate`, `configurations`, `stages`, `schema`, `identify`, `check`, `add-control-surface`, `split-symmetry`), and `run_geometry` and `run_doe` in `pyflightstream.workspace.geometry_pipeline` do the same from Python: a run stops at the first failed check and returns a report that names its stage and its check, a run with a check of the stage table not measured is `incomplete` (exit 3) and lists it under `not_run`, and a loop of parameter sets continues after a failed or refused set, each set in a worker process of its own. migration: none, `generate`, `identify`, `check` and `schema` of `pyfs-workspace geometry` were never released and are replaced by `pyfs-geom run`, `identify`, `check` and `schema`.

The lifting-surface sections of a geometry configuration can be given as CST coefficients (`cst_upper`, `cst_lower`, `te`) or as a file of x, z ordinates (`file`, read from the folder of the input, keeping the file's own trailing-edge thickness, against which the S1 residual is measured), beside a NACA designation; a section is held behind one `SectionForm` interface with CST as its stored form.

A section can also be given by its physical numbers, `sections.physical` with `nose_radius` (chord lengths), `boat_tail_deg` (each surface to the chord at the trailing edge) and `thickness_at` (the maximum thickness, chord lengths), all three required. `sections.nacelle_bounds` adds the two control sections that bound a nacelle.

A lifting surface takes `planform.slope_breaks` (interior stations where a supplied planform law changes slope without ringing), `planform.twist_axis` anywhere on the chord (0 to 1, default 0.25), `planform.height` with `planform.orientation = "vertical"` for a fin (with `height`, `planform.area` is the area of that one surface, not of a mirrored pair), `base_strip = "linear"` for a straight trailing-edge base (bicubic stays the default), and `tip_cap.kind = "exact_loft"` with `tip_cap.extent` to set the reach of a rounded or lofted cap in model units.

An identified wing with dihedral now rebuilds on the symmetry plane and to the tip end plane: the root is no longer lowered to the lowest sample along the tilted span axis, and the tip is extended to the end plane the leading edge reaches, as far as the dihedral explains, so the outer end of a rounded or lofted cap does not lengthen the span.

gmsh, the geometry kernel, is now a dependency of the package: a default install delivers the whole geometry path, the code stays MIT and the wheel does not embed gmsh. The `gmsh` extra stays, empty, and is removed at 0.60.0. A kernel library that cannot load stops each verb with a message that names the failing library and `pip install "gmsh>=4.15,<5"`, and that error keeps its type when it comes from the kernel worker.

migration: replace `pip install "pyflightstream[gmsh]"` with `pip install pyflightstream`; the old line still resolves until 0.60.0.

The IGES reader profile gate now reads each trimmed face from its parameter list and measures its outer boundary: the loop must close in the surface's parameter space, stay inside its domain and have a model-space curve that lies on the surface within the resolution the file states (`profile.loop_open`, `profile.loop_domain`, `profile.loop_surface`). A face with an inner boundary and a surface of revolution (120) warn. A foreign file with an associativity before its property pointers no longer fails `profile.name`. The profile observes degrees per direction and can state a net size limit. The CAD kernel interface adds trimmed faces from parameter-space loops, exact iso splits, edge reparametrization and the edge two faces share, and IGES export states the preference of every trimmed face (parameter space by default).

migration: none for a user; a written file now states PREF 1 on its trimmed faces.

Read IGES NAME properties byte for byte and decode them with an explicit `--name-encoding` (default `latin-1`) on `iges-grid` and `iges-convert`; names written in UTF-8 decode deterministically with `utf-8`, undecodable names are refused, and converted files count Hollerith lengths in bytes.

Make half-model symmetry explicit in `iges-grid`: `[defaults] symmetry` (`none` by default, or `x`, `y`, `z`) replaces the plane inferred from open-node counts, and the record states it.

`geometry iges-grid` takes `--component NAME` (repeatable; Python: `grid_iges(..., components=[...])`) to grid only the named components: a name is resolved against the 406 NAME index, an exact name wins, a name that differs only in case or blanks selects the one component it matches, and an unknown or ambiguous name is refused with the names found and nothing is written. The faces of the components left out leave the model before the join, and the healed faces keep their component when the first faces are dropped. The record now measures each junction of two components against the original faces of both (`junctions`) and lists the selection (`selection`); a junction past the join tolerance is warned.

`geometry iges-grid` reads the layout sidecar `<piece>.layout.json` that a generated wing carries beside its IGES. Each named face is cut along its base's iso lines (exact, the geometry file is never changed) before the four-sided test, so every layout block is meshed transfinite, and with `trailing_edge = "auto"` the trailing edge is the rim of the face with the `trailing_edge` role instead of the angle search. A sidecar that cannot be read, or that does not match the file (faces, component or area), is warned and the file is gridded as a foreign one; an IGES with no sidecar is gridded exactly as before. The record gains `layout` (the sidecars used, `null` when none) and `trailing_edges.<component>.source`. The sidecar reader `read_layout` returns the faces with their `u` and `v` lines in the shape the strategy 1 junction block classifier reads. A face with more than four curves is a block when exactly four of its points are corners (a skin edge the one-face tip cap cuts in two): the cells of a composite side are shared over its curves by length and the patch is given its corner points. The default join tolerance is taken from the faces' own extent, so a stray curve of an imported collapsed edge cannot inflate it.

Malformed numeric values, nonfinite coordinates or areas, and incomplete trim points in an IGES layout sidecar now produce the documented warning and foreign-file fallback instead of aborting the grid operation or admitting unusable layout data.

`geometry iges-grid` keeps the opposite sides of every four-sided patch at equal cell totals when a count imposed by a neighbouring component on a shared curve would make them differ: the side with fewer cells takes more, on a curve no other component asks for when it has one, and the change is warned. A patch that cannot hold equal totals is meshed quad-dominant with a warning. The record's `transfinite_patches` counts only the patches whose mesh is the planned structured grid, and every other planned patch is warned by face.

The geometry TOML reads the full key set of the parametrization: aircraft, units (m or mm, deg or rad), acceptance, reader, dominance rows, variants, a configuration registry with `extends`, section items, control surfaces, fillet and blister components, boat-tail rears and the exact-loft tip cap. An unknown key at any level is skipped and listed in `warnings` instead of refused; a `tip_cap.shape` key is skipped and listed in `findings`. The `hosts` default of a fairing and the component-name station defaults are gone, so no aircraft value or name is in library code. Resolved geometry carries a parameter identity (SHA-256 of the resolved values, data files by content), and stage records and run reports name the package version, the identity of the inputs, and each check with its limit and measured value. migration: a fairing, fillet or blister with no host is refused; an unknown key in a geometry TOML now warns instead of raising.

A body is now one skinned surface cut at its stations by knot insertion, not a surface per bay: the pieces are the same surface as the whole, so the tangent plane is continuous across every cut. New `geometry/_bspline.py` (knot insertion, patch split), `_skin.py` and `_continuity.py`, a jump audit of every shared edge that reports the turn per edge kind and passes under 1 degree, or within 1 degree of the angle of a declared crease; an edge two patches name as shared but that does not coincide fails. Body patches carry a `role` and the names of their four edges, so a mesher or an assembly reads them instead of list order. Bodies gain a boat-tail rear (`rear.boat_tail`, a closure law tangent to the run and limited in slope on the side, crown and keel), a `rings_file` of measured sections (CSV with x, width, height), a whole body about its axis (`symmetry = "full"`, azimuths 0 to 360, off-centre sections allowed) and open ends (`nose = "open"`, `rear = "open"`) whose rim a parent and a child can share. A cap quadrilateral and a band bay are sampled with a count that grows until the pole seams turn by at most 0.8 degrees. The research reference comparison of bodies is retired, because a body's patches are now the skinned form; a `rings_file` that is not a rings table warns and is skipped.

Applied control variants retain placed B-spline bases, UV trims, source versions
and surface identities through per-component export. The export records measure
the written profile, trimmed read-back areas and sewing against input openings.
Resolved B-spline sections regenerate the selected applied geometry without a fit.

migration: Applied variants with active controls now export their selected geometry.

F5 records the trimmed body-cut boundary, sewn free-edge change and junction
lengths against an independently assembled clean reference. Moving and cove
faces stay outside the host operations.
Curved source classification uses a finer parity hull away from near-face
decisions, retaining the independent removal-area limit. Failed references
stop before the applied cut.

Junction arc lengths integrate native curve derivatives at floating-point accuracy.

Triangular retained faces keep their original surface and use four exact boundary
segments in both coordinate spaces.

The reader profile uses bounded boundary parameters to initialize closest-point
searches on folded surfaces, retaining the closest measured iterate.

Fowler variants retain their fitted cove pins in the stored B-spline sections
for exact regeneration.

Reverse identification of applied control assemblies is reported as unsupported.
Regeneration from stored B-splines checks their source identity.

IGES conversion retains a compatible named NURBS source without rounding its
coefficients through another native write. A second kernel import still checks
the retained faces, names and geometry before output is written.

Every selected control position exports separately and runs all export checks.
Declared variants with no active control export their geometry. Trimmed assembly
records retain their inputs per position in the run log.

Selecting the body-cut sub-step alone no longer builds unrequested earlier
control geometry.

Body and engine cut records retain selected positions and native junction
integrals. The existing exact length comparison can reject native roundoff;
numerical acceptance of those cuts remains unresolved.

The run matrix gains a `MESH_ROUTE` column after `GEOMETRY` and a geometry row: a row whose `GEOMETRY` is a `.geom.toml` (or an IGES with a route) is generated by the same runner as the API, so a row and the API give one identity, into one folder of `inputs/geometries/` named by it that equal parameters reuse. The row reads `GEOM_CONFIGURATION`, `GEOM_VARIANT`, `GEOM_PARAMS` and `MESH_CONTROLS`; a route or one of these on a row that opens an FSM, OBJ or STL is warned and skipped, and an unknown route, a file with several configurations and none named, or an unknown parameter refuses that row only. A row whose generation fails is recorded as `GEOMETRY_FAILED` with its report path and the other rows run. migration: the 0.56.0 header (without `MESH_ROUTE`) still reads, with a warning promised to 0.60.0, every row reading as `NA`; `pyfs-workspace migrate --apply` rewrites the `*.fs` files of the workspace root with an exact `.bak`, and the tracked example, fixture and documentation matrices are migrated.

Generated matrix rows refuse a mesh whose acceptance checks fail, naming the failed checks and mesh record. No build instruction is written for that mesh.

Cache folders also distinguish the solver build and the bytes of the selected mesh controls, including the default sibling controls file. Changing either creates a fresh build folder while the geometry parameter identity stays unchanged.

Missing geometry inputs, malformed configuration files and mesher input errors are isolated to their matrix row and recorded as geometry failures; healthy rows still bind.

A generated matrix row passes its selected configuration, variant and route into the mesher's controls. These row selections take precedence over the controls file without modifying that file.

Workspace migration validates both record manifests and matrix backups before writing either kind of file. All original bytes are backed up before the first replacement.

The report, the persisted summary, the stage records and the run log of a generated matrix row name the outputs in the published geometry folder, both when the folder is first published and when it is reused. Input paths outside the folder and recorded hashes are kept as they were.

Mesh controls gain per-component schema validation before meshing, with named
input errors and warnings for ignored tables and keys.
Chordwise and spanwise tables build independent spacing laws, including root
and tip runs. Coarse distributions are computed again from their own controls.
Follower boundary plans preserve neighbour node identities and declared priority.
Surface acceptance measures structured cells, flow-aligned rows, the blunt base,
uniform fuselage stations and transition region and quality limits.
Fillet and fairing checks measure shared refinement, keel stations, boundary
rows, aft growth below 1.2, TE-cut continuity and mesh-only tip omission.
Body azimuth counts use measured half-perimeters and axial spacing, with the
junction-ring count as a floor; E14 measures the realized body edges.
Hinge nodes are pinned exactly while retaining the chordwise cell count.
Control surfaces inherit the parent's boundary distribution as full-quad followers.
An explicit first chord cell solves a fresh growth law with a plateau.

`pyfs-workspace geometry mesh` and `mesh_configuration` mesh a parametric
configuration by strategy 1 from per-component mesh controls, validated against
the configuration's membership and the IGES component names. `--dry-run` prints
the planned counts and warnings and writes nothing. A run measures the strategy 1
acceptance table on the realized mesh, including followers sharing a discovered
curve with each neighbour, surfaces only and the cells across each trailing-edge
base, and writes the OBJ, a generation record and, from a fresh saved simulation
as template, an FSM whose mesh and trailing-edge marks read back exactly.
Hinge rows pin the chord law of the route; a collapsed trailing edge closes the
blunt base within a stated tolerance in the mesh only.

migration: Mesh strategy controls use explicit chordwise and spanwise tables for
primary lifting surfaces. Legacy mesh-generated controls remain accepted; passing
strategy controls to mesh_generated now meshes by strategy 1.

Generated configuration meshing supports only `mesh.variant = "clean"`. Requests for `cs` or `csf` now refuse before opening the kernel instead of returning clean geometry under a control-variant label.

Strategy 1 meshes the wing and fuselage faces next to the fairing as structured
blocks of the layout when the junction leaves them four-sided, and meshes any
other such face with the fairing, quad-dominant; the record lists each decision
and its reason. A blunt trailing-edge base generated as two faces is left one
quad across. Tip caps may be quad-dominant and are reported apart from the
triangle and irregular-node rows. A body `azimuth_rule` derives the azimuth
count on this route and its realized band quads are measured against
`aspect_band`.

A body is no longer cut at a fairing end whose footprint is tangent to the
station ring there (the default rounded nose and tail), so no fuselage face
next to the fairing has a cusp; those faces stay four-sided and are meshed
structured. Strategy 1 meshes a fairing face again with the next quad-dominant
algorithm when its cells hold an inverted cell or a corner sine under 0.02, and
the record keeps the algorithms used and each pass's defective faces. The
planar tip cap restores every meshing option it sets, so a later pass meshes
the structured faces exactly as the first did. Strategy 2 meshes a
configuration whose tip cap is one face: the cap's collapsed leading-edge edge
takes no count, a planar face is measured against its plane, and the inverted
and degenerate rows name the faces holding those cells.

The strategy 1 quad aspect limit now applies to every cell except the one quad
across a blunt trailing-edge base (found from the trailing family of the face);
those cells are left out of the limit and reported with their count, faces and
largest aspect. Strategy 2 meshes the one-face tip cap apart from the blocks on
its rim nodes, quad-dominant as strategy 1 does: no inverted cell is left, the
cap's triangles are reported apart under E07 and are not counted with the
full-grid rows.

The `full_grid` value of `MESH_ROUTE` now meshes a generated configuration by
strategy 2, a full quad structured grid. Every face becomes a block with four
sides, a junction curve staying one side of the block it trims; one cell count
per edge holds opposite sides equal, the lifting root ring at twice the chordwise
cells plus the base cells on every side, the body azimuth ring at its count or
the count derived from the measured perimeter, and the cell width across every
junction under `defaults.junction.max_growth`. Controls with a triangle
allowance, a pole other than valence 3 or open, contradicting counts, a ring
that cannot hold, or carry rows above the growth limit are refused with E07 to
E11. The mesh record measures triangles, rings, opposite sides, carry growth,
valence 3 poles and the faces that are not full grid, by name.

A declared valence-three pole is checked even when its realized node has valence four. Ordinary four-valence interior nodes remain valid.

The native route of a generated matrix row is wired: `run_matrix` and the grouped run (`pyfs-matrix run`) build, with the solver, the `.fsm` of every `MESH_ROUTE native` row that has none yet (`pyfs-matrix plan` spends no licence and binds such a row only once it is built), reading the generated IGES directly through `IMPORT_CAD` and `CONVERT_CAD_TO_MESH`. The generation of a native row stops at the conversion check S12.C (the library gridding of the reader is not the solver route), and its instruction renames the one body the solver converts, `Model 0` (the component names of the IGES are not boundaries; measured on build 26.127), to one word. A build whose audit fails promotes nothing and the row is recorded as `GEOMETRY_FAILED` while the others run. The reader profile cites the licensed record `tests/tier3_licensed/data/g13-native-import.json`; `docs/geometry-parametrization.md` and `docs/geometry.md` describe the route.
The audit of a native build (a `[cad]` source) passes gate G1 when every zero-area face and every edge of more than two faces is the solver tessellation of a source seam, found on the edges and vertices of the source IGES and named by the source face in the build record; any zero-area face away from a source edge still fails. A native row ran end to end on build 26.127 (record `tests/tier3_licensed/data/g13-native-import.json`).

Added strict schema 1 propeller definitions under a `propeller` component's `definition` table. Invalid keys and units are refused by their dotted input name.

Added `geometry.Propeller` for planar, centroid-stacked sections, immutable pitch, skew and rake changes, cubic C2 radial lofts, blade and rotor surfaces, and measured numerical checks.

Standalone schema 1 TOML now runs through `pyfs-geom run` and `workspace.geometry_pipeline.run_geometry`, with separate fit, design-measure, placement, loft, closure, written-trim and sewn-topology records. IGES output uses the library writer with both trim curves and PREF 1.

Naturally sharp input profiles close directly without a zero-area trailing face.

Handedness and section-planarity checks measure every defining station, and the beta check bounds its magnitude on both sides of the propeller plane.

Runs without a propeller definition keep their existing stage sequence. Generic export-stage overrides remain generic; the runner selects propeller sub-steps from the complete registered table when required.

Resolved propeller metadata retains mm, pitch and declared distribution units, with supplied and default sources distinguished inside the definition.

Mixed file, CST and NACA stations retain their actual sharp or blunt open rim. A trailing face with a collapsed end keeps a reader-compatible wire without changing its surface.

Propeller IGES files honor schema 1 mm output through an optional unit setting in the library writer. The kernel model stays in metres and reimport preserves the physical size.

Explicit stage plans stop at the named `until` row even when the plan omits component-specific rows.

Pitch reference and 0.7 R are actual loft sections within the supplied span. Beta checks measure the surface chord, avoiding interpolation bias between defining sections.

migration: Existing deferred propeller parameters remain readable. New propeller designs use the `definition` table. Explicit stage-plan cutoffs follow the named row. Pitch checks measure the actual loft.

The default (`flat`) tip and root cap of a lifting surface is now one planar face bounded exactly by the end section outline: the suction side, the pressure side and, for a blunt trailing edge, the base segment. Its boundary curves are the skin's own end curves, so it is watertight with the side surfaces. The face is named `tip_cap` (`root_cap`), replacing the three Coons faces `tip_cap_nose`, `tip_cap_upper` and `tip_cap_lower`, and the patch list the mesher reads holds one cap patch in place of nine. The propeller blade tip cap, already one planar face, is now covered by the same tests. The `rounded`, `ridged` and `exact_loft` cap types remain as options because they are public configuration values.

`pyfs-workspace geometry scale <factor> --mesh <file>.obj|<file>.fsm [--out <folder>] [--about x,y,z] [--overwrite]` scales every vertex of an OBJ, or every node of a FlightStream .fsm, uniformly about the origin or a point, writing the scaled file under the input name and a `<name>.scale.json` record (input hash, factor, centre, counts, bounding boxes before and after) into an output folder it creates (default `<stem>_scaled<factor>` beside the input). The format follows the file suffix. For an OBJ, face order, groups, normals and comments are unchanged byte for byte; for an .fsm only the x, y and z node rows of the mesh block change and every other byte, line endings included, is kept (a `<stem>.boundaries.toml` beside it is not copied). The input is never overwritten, and a zero, negative or non-numeric factor, a missing file, an .fsm without a mesh block and an existing same-name output without `--overwrite` are refused. The Python entry is `pyflightstream.workspace.scale.scale_mesh`.

OBJ scaling also recognizes indented vertex and face records. Leading spaces and tabs are preserved, and every vertex is scaled even when the file mixes indented and unindented lines.

`pyfs-workspace geometry prop-slice` cuts one blade of a propeller OBJ
or IGES at radial stations and writes the propeller definition that rebuilds
it, one normalized profile per station, a table over r/R of chord, pitch angle,
maximum thickness, camber, skew and rake, and its record. Sections are cut in the
planes the propeller builder places them in, with the skew found so the area centroid
lies on the plane's radial line; an IGES is triangulated by the gmsh kernel and
every section point is projected onto its exact face. The blades are counted and
must match `--blades`; a hub and a spinner are excluded. Python:
`pyflightstream.workspace.prop_slice.slice_propeller`. A round trip on a
three-blade propeller recovers chord and thickness within 0.5 percent of the
tip chord, beta within 0.1 deg, and skew and rake within 0.5 percent of the
radius from an OBJ, five times closer from an IGES. An `--out` folder that
already holds any of its outputs is refused unless `--overwrite` is given.

### Changed

- The gmsh floor is 4.15.1: the wing-body meshing of 0.57.0 fails on gmsh 4.13 and 4.15.0.
- Hub-ring controls use `band_width`; `width` remains a deprecated alias.
- Sector-to-wheel uses CLI `--center` and Python `center=` for a rotor-axis point;
  `--hub` and `hub=` remain deprecated coordinate aliases. Equal duplicates are
  accepted, conflicts are refused, and report keys remain unchanged.
- The fixed synthetic trailing-edge QA probe uses a fixed absolute
  coordinate allowance of 1e-6 m, after checking units and edge identity, with
  presence-only True/False verdicts and None for unobservable saves.
- Release wheel tests run in three shards per operating system; executable examples run
  once per operating system.

### Fixed

Solve the cell counts of the wing-body full grid at the scipy floor 1.15: its integer solver's presolve called the junction ring rows infeasible (E08), so an infeasible verdict is now taken only from a solve without the presolve, which reaches the same counts as scipy 1.18.

Return an exception of the isolated geometry worker that is not a refusal of this package as its own type with the worker's traceback, instead of as an input refusal that dropped both; a failure the geometry kernel reports is still `InputArtifactError`, says the kernel failed and carries the traceback; `MissingExtraError` from the worker keeps its `extra`, `package` and `remedy`; a builtin warning of the worker stays `PyflightstreamWarning` and names its original category in the message.

Publish the outputs of an isolated geometry conversion (`iges-convert`, `iges-grid`) only after the worker has answered: they are written to a staging folder and moved beside the requested output, the record last, so a worker that is killed, times out or refuses part way leaves no partial outputs behind.

A finished point is no longer refused as `FAILED_INCOMPLETE_OUTPUT` with "those names are already in datapoints" when a junction makes an output's resolved path reach the Windows limit of 260 characters. `Path.resolve` returned that one file with the `\\?\` prefix, so it no longer compared as a child of its own folder, and collection read the file the run had just written as evidence of an earlier run. The records of such a point are now collected.

Correct the definition of the sections table's `My_int` (and the sloads `Moment` it integrates): without a separation model, the export's `Moment` is about the simulation's moment reference point, not each station's local quarter chord. On one wing on build 26.127, over 132 rows without separation, a section-pressure integration leaves a residual over dynamic pressure of mean +0.007 m^2, largest magnitude 0.013 m^2, about that point, against mean -0.186 m^2, largest magnitude 0.215 m^2, about the quarter chord. With airfoil separation on, the exported section Cp is the attached-flow Cp and the exported loads are not, so the integration does not decide the point. A rotating blade and a cut frame other than the loads frame are not measured.

Behaviour change: the fixed-wing FSI route now moves the cut's `Moment` to the section's quarter chord with `X_QC Fz - Z_QC Fx`, and from there to the pitch axis where the blade carries its section contours, so `moment_pa_nm_per_m`, `moment_ea_nm_per_m` and the beam's torsion load change for a wing whose cut frame sits off the pitch axis; a frame on the pitch axis is unaffected. The rotor route, `SectionBlock.moment_qc_nm_per_m` (the raw column, under its existing name) and every value of the sections table are unchanged.

migration: A `My_int` column read as a moment about the station's quarter chord is, without separation, a moment about the moment reference point; add `X_QC Fz - Z_QC Fx` (times the strip length) for the quarter chord. A fixed-wing FSI run whose cut frame is off the pitch axis gives a different torsion load and twist than before.

A row with airfoil separation on that exports the section Cp is warned when its script is built: `_cp.txt` stays the attached-flow Cp and does not match the exported loads. The definitions page says so. No solver value is altered.

`iges-grid` and `iges-convert` run the geometry kernel in a disposable worker process: a native kernel fault ends only the worker, is reported with its cause and nothing is written, and the kernel is never reused after a fault.

Keep trailing-edge entries and base regions in separate role-qualified namespaces: a shared name no longer overwrites a declaration, lends the entry the base ordering, or makes wheel point files replace one another (paths are collision-safe and case-insensitive).


- FSI load transfer warns about unverified rotor-frame and section-frame moment
  references, missing contour-based pitch-axis positions, and the unsupported
  multi-element quarter-chord assumption. Existing moment values are retained.
- Force-only quasi-steady rotor section corrections warn about the unverified
  reference of retained raw moments and record that limit in product provenance.
- Batch collection retains the last scheduler-log segment after the final point's
  exports settle when no scheduler end files are declared. Declared end files
  remain authoritative. An ended batch point without its log is reported as
  `RAN_MISSING_LOG` and accepts an explicit convergence mark after output checks.
- IGES component names retain embedded Latin-1 control bytes when records are read.
- IGES guidance clarifies the node-number tie-break and the limit for a blunt base
  with multiple cells across its thickness; marking probe descriptions cover supported builds.
- At gmsh 4.13, the geometry check, the trimmed host intersection and the mesh normals read
  correct surface parameters for a projection inside the surface's bounds; the check no longer
  accepts a projection beyond a trim.
- An IGES read stays in millimetres when an earlier gmsh session in the same process asked for
  another target unit, which scaled the geometry by that unit's factor.

## [0.56.0] - 2026-11-06

### Added

- `pyfs-workspace geometry iges-grid IGES... --grid FILE --out OUTPUT` grids IGES files whose
  components are named on levels into one OBJ, one family per component: faces are joined so
  junctions are conformal, four-sided patches follow the chord and span laws of the grid control
  file as quads, other patches are quad-dominant at the component's size, and the boundaries
  file it writes passes `geometry mark-boundaries`. Trailing edges are found sharp and facing
  downstream, or read from named IGES curves; of the two rims of a blunt trailing edge one is
  marked, the longer, since both diverged the solve of the SMI wing on 26.127. Where untrimmed
  components cross, the faces that lie inside the assembly are removed after the mesh, so the OBJ
  holds the outer skin, warned and recorded per component as `inner_faces_removed`;
  `[defaults] remove_inner_faces = false` keeps them. Cells grow from a curve shorter than the size, so
  a piece the join cuts off leaves no sliver. Quality is warned with its numbers, never refused,
  a face with a corner under 5 or over 175 degrees among it.
- `pyfs-workspace geometry iges-convert IGES... --out OUTPUT` rewrites IGES files as one IGES of
  B-spline faces, a surface of revolution included, with one NAME per component on its own
  level and the first file's unit, read back before it is kept.
- The optional `gmsh` extra, `pip install "pyflightstream[gmsh]"`, which both IGES commands
  need; without it they stop with that install line. gmsh is GPL-2.0-or-later and is never
  installed or imported by the base package.
- `pyfs-workspace geometry collapse-te MESH --morphing FILE --out OUTPUT` collapses the blunt
  trailing edge of named blades on an OBJ: each rim node pair is merged at its midpoint, the
  base strip leaves, the boundaries file gets one trailing-edge line for each blade, and every
  other node and face keeps its place. A `[collapse_te]` table sits beside `[repitch]` in the
  same control file. Run `repitch` first when both are wanted; `repitch` on a collapsed mesh
  now says so.
- `pyfs-workspace geometry morph MESH --morphing FILE --out OUTPUT` morphs a sector or a full
  wheel on the OBJ from one control file: `[hub_rings]`, `[repitch]`, `[collapse_te]` and, for a
  sector, `[wheel]`, applied in that fixed order, with `blades` and `hub` at the top of the file
  serving every table. `[wheel]` takes its axis from `[repitch] rotor_axis` when it states none
  and turns the copies about `center`, the origin when not stated, which is warned. One OBJ is
  written with its boundaries file and `<out>.morph.json`, and nothing when a step refuses.
- `pyfs-workspace geometry hub-rings MESH --morphing FILE --out OUTPUT` rebuilds a quad-dominant
  hub around each blade root as the complete rings of quads repitch needs, every other family
  and the seams kept to the bit; rings that do not fit are refused naming a width that fits.
- `[repitch]` takes `rotor_axis` and `reference_point`: each blade's pitch axis is its span
  direction projected on the plane perpendicular to the rotor axis, through the hub centre in
  the plane a scalar places, or through a stated point. A table written for 0.55.1 reads as
  before.
- `geometry sector-to-wheel --no-wake-terminations` (`wake_terminations=False`) drops the wake
  terminations an OBJ sector's trailing-edge entries declare. By default the OBJ route carries
  them into every copy, as the saved route does, and `<out>.wheel.json` now states
  `wake_terminations` as `"carried"` or `"dropped"`. On a saved sector the switch is warned as not
  applicable.
- A base region's rim given as a file takes `wake_termination_nodes` (a points file or
  `"auto"`) in its table, `trailing_edges = { file = ..., type = ..., wake_termination_nodes =
  ... }`: `geometry mark-boundaries` marks them as an entry's, with the same merge rules, and
  `geometry sector-to-wheel` turns them into every copy (dropped with
  `--no-wake-terminations`). A blunt rim declared once on its base region now carries its
  terminations, where only a second declaration of the same rim could.
- `[repitch] hub_method` chooses how the hub follows each turned blade: `"rings"` moves the
  complete quad rings around the root as before, `"remesh"` (OBJ only) remeshes the hub band
  around the turned root quad-dominant, every free node on the source hub and the kept faces in
  place and order, and `"auto"`, the default, takes the rings where every root has two complete
  quad rings and the remesh otherwise. `band_width` states the band; by default it is the
  root's largest move plus two local cells. The blades of a wheel are planned together, each
  band within its share of the gap to the nearest other root, with at least two rows of quads
  around every root (thinned before one is dropped), and each remesh is polished by
  quality-guarded node moves on the hub. Among its pass counts and up to three widths the
  remesh keeps the first band with no cell turned against the hub that meets its target (least
  scaled Jacobian at least half the source band's, largest aspect at most twice), else the
  closest, and warns of a miss with its numbers; the record gives the source band's quality
  beside the new band's, the share, the rows and the target. `geometry morph` reads both keys,
  so a quad-dominant sector or wheel morphs without `[hub_rings]`.

### Changed

- CI runs the suite in shards: three for Windows, dependency floors and all
  extras, and two for lean and dependency ceilings. The plain Ubuntu leg is gone, and
  lean and ceilings run only on release tags and weekly (Monday 06:00 UTC), because
  300 measured runs showed they caught no failure the other jobs missed. Every suite keeps its full test
  collection across the shards. Set `PYFS_SHARD=1/3` to select the first of three
  deterministic partitions locally; leave it unset to run the original collection.
- Mesh quality no longer refuses `geometry repitch` or `geometry hub-rings`: folded or reversed
  hub cells, a moved non-root hub node off the source hub, new cells folded or turned against
  the hub and a new node beyond the source's chord deviation are warned with their numbers
  (the count, the least scaled Jacobian, the worst node and its distance), the mesh is written,
  and `checks.passed` in the record is false with `checks.warnings` listing them. Broken input
  and broken invariants still refuse. `geometry collapse-te`, alone and inside `geometry
  morph`, warns of a face its merge turns over (count, worst cosine, place) and writes the
  mesh instead of refusing.
- The ring route of `geometry repitch` no longer refuses a mesh for an edge over two faces
  away from what it moves, such as an airframe imprinted on itself beside an installed rotor;
  such an edge at a moved hub or blade node still refuses.
- `geometry repitch` on a hub without two complete quad rings around a root now remeshes the
  hub around it (`hub_method = "auto"`) instead of refusing; state `hub_method = "rings"` for
  the refusal. A root with the closure triangle of a collapsed trailing edge still refuses,
  naming the order repitch, then collapse-te.
- The wheel periodicity of `geometry repitch` reads the blades and the hub only, so an installed
  wheel (a wing or a fuselage in the file) is no longer refused, and a source whose blades and
  hub were not periodic is warned instead of refused. Several blades named with `rotor_axis` turn
  the check on as a reference with several blades does.
- `geometry mark-boundaries` on FlightStream 26.127 imports a trailing-edge file one connected
  run of edges at a time, so the two sides of a blunt trailing edge declared in one file are two
  trailing-edge groups, as in a sector the solver saved, where one import made one group of
  both; the edges marked are the same, and the read-back expects one group per run. On that
  build every base region is created before the first wake-edge import, then every
  trailing-edge entry and rim file is imported and the `auto` rims follow: a wake-edge import
  placed before the first create was lost when the solver saved.
- `geometry mark-boundaries` warns, naming both, when two declarations (two entries, or an
  entry and a base region's rim) name the same edges, since a saved edge belongs to one group;
  the pass is still planned. On 26.124, 26.125 and 26.127 the read-back of missing edges no
  longer blames a second import replacing the first, which the marking probes there disprove.
- `pyfs-workspace geometry build --apply` runs a `[mesh]` build with no operation on 26.100 and
  on 26.124 to 26.127: `EXPORT_SURFACE_MESH` is verified on those builds by a new probe that
  reads the OBJ it writes (twelve faces over the eight vertices of an imported box), so the
  preview no longer names it as awaiting a licensed probe there (FR-3741,
  `reports/compat/CMP-<build>_2026-11-05_export-surface.yaml`).
- The `AUTO_DETECT_TRAILING_EDGES` probe reads the saved trailing edges before and after the
  command instead of a log line, and verifies the command on 26.124 (FR-3742,
  `reports/compat/CMP-26124_2026-11-05_autodetect-te.yaml`). The 26.127 solver still runs the
  command, which its manual no longer documents; no 26.127 row is written for it.
- On the remesh route of `geometry repitch`, a stated `band_width` above a wheel root's share of
  the gap to the nearest other root is lowered to the share and warned with both numbers, and a
  share that leaves no room beyond one local cell is warned and the band holds the marched rows
  only; such a root was refused naming a negative width.

### Fixed

- `geometry mark-boundaries` on FlightStream 26.127 writes each base region's rim file in
  descending order of the face outside the base that holds each edge: 26.127 drops an imported
  edge that touches an already marked edge whose face comes earlier in the mesh, which left a
  six-blade wheel 26 trailing-edge points short (742 of 768); 26.125 marks all 768 from the same
  files. Other builds and other trailing-edge entries keep the file's order.
- Saved simulations written by FlightStream 26.127 are read: that build writes the three
  per-face edge rows of the mesh block as integers (0, or the trailing-edge group's number) where
  earlier builds wrote T/F, and the reader refused every such file. The saved routes of
  `geometry sector-to-wheel`, `geometry sector-remesh`, `geometry power-off-body` and
  `geometry repitch` read such a sector and write their output in that form, each trailing edge
  naming its rim face's group (a copy's own group in a wheel), where they warned the layout as
  not recognized and wrote nothing.
- `geometry repitch` keeps the face order of an OBJ whose family returns after another; it wrote one
  block for each family, which moved faces with exit status 0 (PFS-2194).
- `geometry repitch` with a `[repitch]` reference whose rotor states no `axis` is refused in words
  naming the missing key, with exit status 2, instead of ending in a KeyError traceback (PFS-2194).
- The boundaries file beside an OBJ is read when it starts with a byte order mark, by the mesh
  refinement reader as by the others, instead of being refused as not TOML (PFS-2194).
- A TOML date, time or date-time in a boundaries file table the tools carry over is written back as
  it was read, instead of failing with a TypeError (PFS-2194).
- `geometry repitch` on its remesh route (taken by the default `hub_method = "auto"` on a
  quad-dominant hub) and `geometry hub-rings` keep the face order of an OBJ whose family returns
  after another, one `g` line for each run, each blade's new faces in the run of the first face
  they replace; both refused such an OBJ.
- The morphing file read by `geometry morph`, `hub-rings`, `repitch` and `collapse-te`, and the
  `[repitch]` reference file, are read when they start with a byte order mark; a file that is not
  TOML is refused naming it and saying that nothing was written, where the message named neither.
- A `[repitch]` value of the wrong kind (`angle_deg` or `max_angle_deg` as an array, `axes` as an
  array, `keep` as a number, `reference` as a number, `rotor` as an array) is refused naming the
  key, with exit status 2, instead of ending in a traceback.
- Submitted jobs remain protected against accidental reruns. Pass
  `redo_submitted=True` explicitly to repeat a submitted point; the old scheduler
  job is not cancelled and must be handled separately.
- The boundaries file `geometry repitch` writes beside an OBJ now reads back: `boundary_faces` is
  a list in family order and a key with a space is quoted, so `geometry mark-boundaries` and
  `geometry inventory --refresh` take it. An output of 0.55.1 is made readable by
  `geometry inventory <out.obj> --refresh`, which now rewrites its quoted counted keys, or by
  running `repitch` again to a new `--out`; an output of 0.55.1 with a space in a family name
  needs the second.
- `geometry mark-boundaries` marks explicit wake-termination nodes together with `merge_into` on
  FlightStream 26.124, 26.125 and 26.127, where a probe saved the mark across the merge on the same node,
  so the wheel `geometry sector-to-wheel` writes from an OBJ sector with explicit terminations and
  merged bases passes the preview. On another build the pair is still refused, now naming the
  measured builds and their reports.
- `geometry power-off-body` reads a sector marked with `merge_into`: the nacelle's base region
  and rim group, held under the merged family's name (`NBase` on `N`), become the body's, and a
  warning names every merged family, which the body keeps and which it removes with the blade.
  The verb used to write nothing on that sector.
- `geometry mark-boundaries` no longer stops at `SET_BASE_REGION_CP <n> EMPIRICAL <cp>` when a
  base region is declared on 26.124 to 26.127: an `EMPIRICAL` or `AXISYMMETRIC` base is stated
  by its `CREATE_NEW_BASE_REGION` alone on every build, as on 26.100, and a `USER` or `CUSTOM`
  base keeps `SET_BASE_REGION_CP <n> CUSTOM <cp>`. The setter with a Cp after those two models
  is a syntax error on all five builds, and its two-argument form saves a Cp of zero
  (FR-3740, `reports/compat/CMP-26127_2026-11-05_base-region-cp.md`).

## [0.55.1] - 2026-11-05

### Added

- Planning refuses rotor blade lists whose mesh azimuths disagree with the
  per-blade frames by more than a quarter pitch, and prints the computed list
  to write. Uneven spacing and unavailable mesh evidence warn (FR-3616,
  FR-3617). Migration: reorder `families_blades` as the refusal instructs;
  changing RPM sign does not repair blade order.
- Trefftz C planning reads saved geometry when no surface STL exists, placing
  `distance_bref` behind the body's downstream end. An unreadable extent warns
  with the moment point used instead; post repeats the recorded warning without
  moving samples (FR-3641). Migration: plan and sample a new survey to correct
  an old plane placed inside the geometry; reposting alone cannot relocate it.
- Experimental `rotor_sections` far fields combine blade surface loads with
  wake induction and write rotor and blade loads plus local strip diagnostics.
  Friction is removed before projection. Installed-row local angles and drag
  coefficients remain unvalidated (FR-3620 to FR-3624). W retains its raw loads and adds optional
  section-anchored repaired columns. Mirrored near torque requires measured
  blade cuts or a surface re-cut; otherwise it is unavailable.

- Wake products resolve whether each VTK uses the moment-point or geometry
  origin from saved mesh evidence before selecting rotors, blades and families.
  Ambiguous evidence warns with both distances; `products.json` records the
  decision. Migration: repost off-origin runs to recover W and correctly place
  B's rows and plane; W torque remains about the rotor hub (FR-3606, FR-3607).

- An HPC profile may state `[application_ids]`, keyed by canonical build like `[builds]`, for the
  application name its scheduler uses for that build: `{application_id}` writes it, and every build
  with no line keeps the top-level `application_id`. A profile without the table writes the same
  bytes as before, and the recorded `application_id` is the one written (FR-3571).
- Trefftz B writes `TOTAL`, surface-family rows, each declared blade, and each
  rotor alias. All included filaments contribute normalwash to every strip;
  calibration uses the whole near-field lift, with signed `GAMMA_SCALE`.
  Untraceable groups write `NA` and are named in TOTAL's warnings and manifest.
  Blade circulation accumulates from the tip; powered crossflow includes swirl.
  Migration: B's `net` row and spanwise filename become `TOTAL`; polar and super
  columns read TOTAL under the far-field naming rule below (FR-3601 to FR-3605).
  Surface families combine disconnected sheets; unresolved names retain warned
  `sheet<n>` labels. Closed rims and unsteady window products remain supported.

### Changed

- Rotor sections default to every row wake, including missing mirror images;
  `induction = "rotor"` retains rotor-only selection (FR-3630). The selected
  chord fraction retains each attachment and sample's measured span, including
  beyond the last load cut (FR-3632).

- Far-field columns in polars, unsteady polars, merged polars and super files
  use `<QUANTITY>_FF_<METHOD>_<TARGET>` and include all family, blade and rotor
  rows. Entry names are suffixes only on colliding targets (FR-1062).
  Migration: update column selectors and repost stored exports. Long far-field
  tables and rotor-sections columns keep their names.

- Trefftz B anchors rotor blade circulation at the free tip, following the wing
  convention. W retains its own treatment. Repost stored exports to update B's
  blade, rotor and TOTAL values; no new solve is needed (PFS-2187.21).

### Fixed

- Rotor section modules import without SciPy installed; requesting surface
  matching without SciPy gives an actionable package error. Blade-order and
  rotor section input refusals use package errors while retaining ValueError compatibility.
- Generated far-field column collisions retain both cells by appending the
  later entry name until unique, warning with both source cells (FR-1062).
  This includes names that collide after the table writer normalizes punctuation.

- Repitch accepts reference installation-axis tables and projects the blade
  datum into the shaft's normal plane, matching the rotor-frame convention.
  Automatic pitch axes and wheel periodicity use the same physical shaft.
  Finite nonzero direction vectors retain their direction at very small or
  large scales, without norm underflow or overflow.

- Boundary triangles remain readable when a saved mesh carries opaque integer
  edge tags, so blade-order and plane-body checks retain their geometry evidence.
  Edge-marking readers still refuse unknown marking codes.

- Blade-order checks resolve family selectors and case-insensitive surface
  names with the same rule as workflow selection (FR-3616).

- Combining `rotor_sections` with another far-field entry preserves both sets
  of polar and super-file columns (FR-3624).

- The recorded Trefftz B circulation regression now requires the missing-mesh
  attribution warnings while retaining its circulation-scale and efficiency
  checks. Unexpected skips or warnings still fail the test (FR-3640).

- Post warns once per point and entry when a C plane overlaps saved body
  triangle bounds, naming the plane and bodies. Migration: inspect this
  warning before interpreting the retained integral as a far-field load
  (FR-3615).

- Trefftz C now halves its force coefficients and integral diagnostics on
  mirror rows with `SYMMETRY_LOADS` false, matching A and B. Migration:
  repost those rows; C efficiency doubles for unchanged near loads (FR-3614).

- W compares one rotor's wake with one rotor's near loads on mirror rows.
  Hub-frame blade sections recover thrust and torque; absent sections leave
  torque unavailable with a warning. Near-field friction is stated beside
  the comparisons. Migration: repost stored exports to correct the near
  columns and wake differences (FR-3613).

- Trefftz A now includes a half-model section trace that reaches the mirror
  plane, retaining its plane station once. Migration: repost existing section
  exports to recover the previously skipped A row (FR-3612).

- `--force-rerun-all` redoes a point recorded as SUBMITTED, with or without `--sims`, instead of
  refusing it as still in a scheduler's queue. It warns, naming the points, that a point recorded
  as submitted may still be queued and is not cancelled by the run. A plain run and `--force-rerun`
  keep the refusal. This includes a point of a batch whose job has not ended: the warning names the
  point and the job's label. The run does not cancel that job, so check the scheduler and cancel it
  yourself. `run_campaign` takes this behaviour as `redo_submitted=True` (FR-3572).
- `pyfs-workspace geometry repitch` reads a morphing TOML, rotates blade nodes rigidly,
  and rebuilds the named hub's existing quad rings. Connectivity, face order and saved
  boundary markings are retained; checks refuse folded hubs before writing (FR-3608 to FR-3611).
- Repitch hub rebuilding carries the local root-cell orientation across all available rings,
  projects interior nodes onto source faces and safeguards smoothing against reduced minimum
  corner quality. Saved triangle-pair diagonals are retained during projection.
  Migration: inspect the reported rigid-root stand-off; above half a local cell edge
  it warns that the hub shape near the root changes by that amount. Every moved
  non-root hub node is checked against source faces at a tolerance of `1e-8` local
  edges; an escape refuses and names the node. Distances are printed and saved.

### Internal checks and corrections

Far-field table projection treats a declaration mapping containing only empty
entry lists as unavailable declarations, warns once and uses the table-entry union.

The parity allowance for unavailable blade contributions requires the diagnostic
key and message to name the same rotor in logs and product metadata.

The post-processing artifact and unsteady-polar guides now describe far-field
entry suffixes from the row's declared method count, including absent companions.

Internal post-processing refactor keeps far-field reference pressure and recorded
scalar copying in focused helpers. Products, column order and cell formatting are unchanged.

### Internal checks

- Keep architecture limits unchanged: test collision names through the public
  allocator, simplify blade-load selection and lower the improved reduction
  size baseline.
- Make mandatory regex captures explicit to the CI type checker in saved-file
  block parsing and refinement-product indexing, preserving runtime behavior.
- Name the 0.55.1 parity differences by unavailable B target columns, specific
  diagnostic records and equivalent-origin wake provenance. Keep every other
  cell and metadata field checked, with controls for unrelated changes.

### CI integration corrections

- Rotor section modules load on lean installations. Surface matching requires
  SciPy only when requested and names the missing dependency in a package error.
- Blade-order and rotor-section refusals use package errors and retain their
  ValueError base. Repitch and far-field warnings declare their package category.
- Shared wake arithmetic and reference dynamic pressure have internal homes;
  the wheel symmetry measurement is named for its returned result.
- The public module inventory, docstrings, dimensionless chord-fraction entry,
  input-template omissions and exact repitch hash representation are declared.
- The retained single-sheet wake crossing Python API is recorded separately
  from the workspace's multiple-sheet route.
- Product snapshots reflect FR-1062's polar stage following far-field projection.
  Only JSON manifest key order changes: every parsed JSON field and every other
  product byte is unchanged, including archived manifests.

Migration: no new numerical or input-format change. Code catching ValueError
continues to catch these input refusals. Submitted-point reruns require the
existing explicit `redo_submitted=True`; the old scheduler job is not cancelled.

Far-field polar and super columns retain one source identity across a simulation row: declared method multiplicity controls entry suffixes, and collision reservations use the row's target union. Missing projected cells are empty; table-only projection warns once and uses the union of entries.

migration: Repost stored exports and update selectors for methods with multiple declared entries; their columns keep entry suffixes even where a companion is absent.

## [0.55.0] - 2026-11-04

### Added

- `[products] merged_polar` writes `polars/P<sim>_<name>_merge.csv`: the unsteady polar with the
  columns of the simulation's rotor tables on each row, joined by run (FR-3511), and
  `[products.rotate_columns]` adds an angle of the row's `ROTATE` as a named column (FR-3512).
- Two files of one matrix in both homes that differ in their `IDENTIFIERS` or spaces alone are warned
  and read as one study, no longer refused.
- A row may state `IDENTIFIERS: {FLAP:0,TESTE:10}` in `VAR_NAMES_VALUES`: columns of every table the
  post writes for its polar, the value as text. Nothing of the run reads them, so stating, changing
  or removing one launches nothing and leaves a plan written by this release current, whatever spaces
  end the matrix's rows; a plan of an earlier release stays current unless the rows end differently,
  and then needs one `pyfs-matrix plan`. `pyfs-matrix post --sims <sim>` writes them on a posted
  simulation with no solver (FR-3560 to FR-3570).
- `plan.json` records `matrix_form_sha256` beside `matrix_sha256`: the digest of the matrix with
  `IDENTIFIERS` out, the pairs of each row's variables cell spaced one way and no space ending a row.
  A plan is current when either digest answers (FR-3561).

### Fixed

- An unsteady row's `polars/P<sim>_<name>_uns_avg.csv` now holds `CL_T_<VARIANT>_<ENTRY>`,
  `CDI_T_<VARIANT>_<ENTRY>` and `E_T_<VARIANT>_<ENTRY>`, as the super file does; they were computed
  and left out (FR-1062). A cell that is not the row's window average is warned and named in
  `products.json`. In both tables these cells now have the precision of the far-field tables.
- A `campaign_sweep.csv` a spreadsheet saved, in another encoding or with a UTF-8 signature, no longer
  stops a rebuild.
- `pyfs-workspace geometry sector-to-wheel`, `sector-remesh` and `power-off-body` read a save of head `2612,0` holding base regions: the model codes are found by the physics block's own counts, not taken from its last row, which on that head is a closing row. It was warned as not recognized, and with a single base region, off the blades the wheel was written with that last row altered; wheels of the other heads are unchanged, byte for byte (FR-3550).
- `pyfs-qa apply-compat` keeps a long probe detail as a complete note: its last complete clause inside the note limit, or its first clause when none ends there, naming the report that holds the full text, with no literal `[...]`; a note of any length holds no quoted phrase of two or more words, and promoting one detail again keeps one note naming the latest report (FR-3551).
- The 27 notes of the command database that ended in a literal `[...]` now end on the cited report's own last complete clause, with its measurement where it states one; a probe is named for the build whose report ran it (FR-3530).
- `pyfs-workspace geometry sector-to-wheel` and `sector-remesh` read a saved sector marked with `merge_into`, whose base regions and rim groups are named for no boundary: each follows the boundary its faces lie on. They warned the layout as not recognized and wrote nothing (FR-3540); `power-off-body` keeps needing a nacelle's own name and says so.
- `pyfs-workspace geometry mark-boundaries` on 26.100 places each edge between the rims by the nearest edge of all the entry's rims, so a rim across two families with an import operation on one of them keeps the read-back's check of those edges where the mesh is; the first rim's family could leave them unmoved (FR-3541).
- `pyfs-workspace geometry mark-boundaries --apply` warns, by name, of each output it replaces with its FSM absent and no `--overwrite`, such as a `.mark.json` of a deleted FSM; they were replaced with no word (FR-3542).
- `pyfs-workspace geometry merge` warns of an `--out` not named `.obj` and writes its `.obj` form, as `sector-to-wheel` and the remesh verbs do; it refused (FR-3543).
- `pyfs-workspace geometry merge` warns, naming both, when `--adapt` gives a folder and that path is not the part of that file name, which is the part adapted; the folder was ignored with no word (FR-3544).
- `docs/geometry.md` lists the warnings of the sector angle, of a stated tip radius and of merge's interface nodes moved past the threshold, in the words the verbs print.
- `pyfs-matrix post --force-overwrite` reads an end of input at its question as no confirmation;
  it ended in a traceback.
- `pyfs-workspace geometry sector-remesh` refuses, with nothing written and exit 2, a `--span-cell` that asks for more than 10000 span rows (`MAX_SPAN_ROWS`); `--span-cell 1e-05` went on to build millions of quads (FR-3522).
- `pyfs-workspace geometry mark-boundaries` refuses a command recorded broken with the finding, a pointer to the sidecar's `fs_build`, and exit 2; it printed the Python advice about `Script.allow_broken`.
- The notes of `CAD_CREATE_IMPORT_CURVE_TXT` and `CAD_CREATE_AUTO_CROSS_SECTIONS` that a refusal prints no longer end in a dangling `[...]`: the second is completed from its probe record, the first ends at its last complete clause.
- `sector-to-wheel --overwrite` to a wheel of fewer copies removes the `<stem>.*.te.txt` files the old
  wheel's record lists and the new one does not write, and no other file (FR-3521).
- The tip-radius warnings of `power-off-body` no longer speak of the rows of a remesh or of span rows, which that verb does not build.
- The warning of `sector-remesh` and `power-off-body` about a sector whose angle is not 360/N states the angle the asked copies need, and no longer says a whole N does not exist (a 60 degree sector with 2 copies) or points to a rotation check that reports nothing (FR-3520).
- `pyfs-workspace geometry build` refuses with exit 2, naming the command and pointing to `--build`,
  when a build lacks a command an operation needs or records it broken, and refuses with exit 2 an
  argument the build cannot render; the preview stopped there with a traceback and exit 1 (FR-1110).
- `pyfs-workspace geometry refine` names `identify-te` when a stale trailing-edge declaration meets a
  level that holds no points file; it named a file that was not written (FR-3510).
- The mesh how-to names `W1.te.txt`, the file `identify-te` writes for `[trailing_edges]`; the file it
  named, `W1.nodes.te.txt`, is refused by `mark-boundaries` (FR-3288).

## [0.54.0] - 2026-11-03

### Added

- `pyfs-workspace geometry sector-to-wheel <sector.obj|sector.fsm> --copies <n> --blades <family ...>`
  copies one sector about any axis (`--axis`, `--hub`) into a full wheel, merging the nodes of the
  seams within `--tolerance` (metres, default 1e-4) and keeping the sector's face order inside each
  copy (FR-3460 to FR-3466). An OBJ gives an OBJ, its boundaries file in the named form, one rim
  points file per rim per blade and `<out stem>.wheel.json`, which holds the area ratio, the open
  edges before and after the merge and the turn by 360/n degrees against a turn by one degree more
  (FR-3461 to FR-3464, FR-3469). A blunt trailing edge gets two rims and a base per blade, a sharp
  one a single rim and no base (FR-3465).
- The same verb on a saved sector writes a saved wheel with no solver, multiplying the base
  regions, trailing-edge groups and wake terminations of the physics block for the boundaries
  `--blades` names (FR-3467). The saved layout is inferred from saved files; a layout the reader
  does not recognize is warned, nothing is written and the exit code is 2 (FR-3468).
- `pyfs-workspace geometry mark-boundaries` runs the marking pass on FlightStream 26.100
  (FR-3470): a file entry is matched to mesh edges, split into rims and marked by
  `TRAILING_EDGES_IMPORT`, one vertex file and one import per rim, all before the first base
  region, so no file names both ends of an edge between the two sides of a blunt trailing edge.
  The read-back counts the saved trailing edges that join rim vertices without being rim edges
  and records it in `<mesh>.mark.json`. Detection entries and `auto` wake-termination nodes stay
  refused at `--apply` until their commands are verified there. A module constant, `MARKING_ROUTE_26100`, set to
  `"direct"` makes the pass warn, name `geometry sector-to-wheel` and write nothing (FR-3471).
- A row that states `airfoil_separation` on FlightStream 26.100 is warned (`NotApplicableWarning`,
  naming `axial_separation_families` and the User Guide, Flow separation) and the command is
  not emitted; the row runs with no separation model. 26.101 and later are unchanged (FR-3476).
- `pyfs-workspace geometry merge a.obj b.obj --threshold T --adapt b.obj --out out.obj` joins two trimmed OBJ along the open boundaries within the threshold. The part `--adapt` names takes the other's nodes along the interface, node for node where both chains match, otherwise by a band of two face layers remeshed on the kept nodes; the kept part's vertex coordinates and faces lead the output as the file wrote them and in its order (FR-3480 to FR-3487). It writes `<out stem>.merge.json`, the audit and the output's inventory; the boundary declarations of the two sources are not merged (FR-3488). A threshold that finds no interface warns, writes nothing and exits non-zero (FR-3487).
- `pyfs-workspace geometry sector-remesh` rebuilds the blade, spinner and nacelle of a saved
  sector as full-quad surfaces (chord clustered at the leading edge only, constant span cells,
  every row at one radius from mid blade outward, the spinner adapting to the root row), and
  `geometry power-off-body` writes the matching body: a closed spinner and the same nacelle,
  merged across `--copies` sectors. No solver. The topology is a blunt trailing edge, one blade
  per sector and a nacelle with a flat base; any other is warned by name and writes nothing
  (exit 2). The tip radius is the blade's largest radius about the axis unless stated, and the
  default is warned; the sector angle is read from the seams. The checks are printed and written
  to `<out stem>.remesh.json` and `<out stem>.body.json`. The saved layout is inferred from
  saved files. Python: `workspace.sector_remesh`, `power_off_body`, `RemeshResult`
  (FR-3490 to FR-3499).
- `[products] rotor_cn_slope = true` (default false) writes, beside each rotor table,
  `polars/P<sim>-<ALIAS>_cn_slope.csv`: per advance ratio J, the secant slope of `CN_<ALIAS>`
  against `ALPHA` between the two rows of lowest distinct `|ALPHA|`, with both incidences and
  both `CN` values. It reads the rotor table, so no solver run is added; a J with one incidence
  reads `NA` and is named under `skipped`. The manifest entry carries `kind: cn_slope`
  (FR-3502 to FR-3504). Defined in the rotor coefficients definitions.
- `pyfs-workspace geometry inventory <mesh> --refresh` rewrites only `mesh_faces`,
  `boundary_faces` and `mesh_sha256` of an existing OBJ sidecar, keeping every other line, and the
  marking errors for those fields name it (FR-3479).

### Changed

- Two `pyfs-matrix run <matrix> --sims A` and `--sims B` processes may run at once on one
  workspace and one plan; measured with a stand-in solver, both simulations are recorded and
  tabled, and the route is documented in the run matrix guide (FR-3501).
- The marking preview reports each stage on standard error (FR-3478).
- A probe of `TRAILING_EDGES_IMPORT` for 26.100: one rim per file, a second import, and both
  rims in one file, each against an unchanged control; the base-region, combine and rename
  probes accept 26.100.

### Fixed

- `sector-to-wheel` reads a saved sector whose second header value is above its last boundary id
  (as saved files carry it); it was refused as a layout not recognized (FR-3499).
- `pyfs-matrix restore products` and the copy of `post/` by `pyfs-matrix sync` replace
  `post/<matrix>/products.json` under the lock a post holds, so neither is refused on Windows nor
  loses a concurrent post's write; a lock held past the post's wait warns and skips that file
  (FR-3500).
- `visual-inspect --finished-by` with a value other than `products` or `sims` is refused with a
  sentence that names both values; `turned_about` is listed in `pyflightstream.script.__all__`
  (FR-3509).
- The marking preview compared every file point with every polygon edge in a Python loop and took
  558 seconds on a mesh of 91 thousand faces (12 seconds now); the points are now looked up in an index, with the
  same result (FR-3478).

## [0.53.0] - 2026-11-01

### Added

- `[[farfields]]` entries accept `export_type = "export_window"`: on an unsteady row that states
  `EXPORT_UNSTEADY_LAST_ITER` or `EXPORT_UNSTEADY_LAST_REV`, the far field is exported at every
  step of that window, one `_iteration=<step>` file per step, and post writes the per-step
  products beside the window average. A row without that window, or a steady row, warns and
  skips the entry; `last_revs` and `last_steps` with it are a grammar error.
  `EXPORT_UNSTEADY_AFTER_*` are not read.
- `[volume_section]` takes `kind`, with the values and aliases of `[[probes]]`. On an unsteady
  or rotor row, `"default"` samples the plane once, by probe points at the last time step, and
  post writes one field; `"instantaneous"` (the value when unstated, so existing inputs are
  unchanged) samples it by fluid plots at every step. A steady row samples once whatever the kind.
- `pyfs-matrix visual-inspect --matrices <names or all> --params <...>` draws the design of experiments of the workspace's run matrices as a pair plot: every active row is expanded into its points, and the PDF shows a scatter of each pair of parameters (FLIGHT_CONDITION keys, scalar VAR_NAMES_VALUES keys and ROTATE aliases, `alias:AXIS` when an alias turns about several axes) with a histogram on the diagonal and one colour and marker per matrix. With no `--params` it draws every parameter that varies; an unknown parameter is warned and skipped, listing those the matrices state. A row that declares no ADVANCE_RATIO has no ADVANCE_RATIO point. A point not yet finished is drawn larger, white-faced and on top, as `--finished-by products` (default: a row in its simulation's polar table under `post/<matrix>/polars/`) or `sims` (a finished run record) decides, and finished/total per matrix is printed. It reads the matrices and those results only and writes the required `--name` to `post/visual-inspect/<name>.pdf`, keeping an existing file with a warning unless `--overwrite` is given (FR-3440).
- Matrix keys `FSI_START_REV` and `FSI_START_ITER` set, for one row, when the structural
  solver starts, replacing the FSI input's `wake_development_revolutions` as the
  `FSI_<PROPERTY>_FACTOR` keys replace a calibration factor. `FSI_START_REV` states
  revolutions of rigid wake development; `FSI_START_ITER` states the first time step whose
  coupling call may write a non-zero field and converts to revolutions through the row's
  DELTA_THETA (72 steps a revolution at 5 deg), so `FSI_START_REV: 0.5` and
  `FSI_START_ITER: 36` write the first non-zero field at the same call. A row stating both
  warns and `FSI_START_ITER` is used. The effective provenance carries a `structural_start`
  record when a row states one. The start applies to `unsteady_rotor` rows: on another
  workflow, on an external FSI input, and for `FSI_START_ITER` on a row with no turning
  clock, the key is warned and skipped.
- An `unsteady_rotor` row whose FSI input morphs with RBF (the default route) on 26.127 is
  emitted as before and warned once: on 26.127 the solver places the morphed blade at its
  import azimuth once a non-zero field is written, and Direct DEFLECTED with the
  solver-frame compensation (`solver_frame_compensation = true` in the FSI input's
  `[config]`) is the route that keeps the blade in place, deformed by the beam; the
  warning names the setting. No refusal.
- The 26.127 solver-frame compensation of the Direct routes, off by default: the FSI
  input's `solver_frame_compensation = true` in `[config]` makes an `unsteady_rotor`
  row write its field in the frames 26.127 applies it in, so the blade lands where its
  motion puts it, deformed by the beam field. Direct RIGID turns the solver's listing back
  to the import geometry and writes the field from it, absolute, in every phase; Direct
  DEFLECTED writes the field turned by twice the blade's azimuth. Requested on another
  build, on the RBF route, on another workflow or on a rotor turning about -X, it is warned
  and skipped and the field is written uncompensated. `fsi-provenance.json` records the
  value, its origin (`file` or `default`) and whether the run applied it (FR-3415).
- The post product `placement_check`: for every coupled `unsteady_rotor` point that exported
  its section cuts each step, `structure/<point>_placement_check.csv` states per blade and
  step the median and 95th-percentile distance of the cuts to the blade's undeformed
  surface at its prescribed azimuth and at its import azimuth, and marks a step misplaced
  where the cuts lie more than 0.02 m from the first and nearer the second; post warns,
  naming the misplaced steps. The run stages in `fsi-provenance.json` (`blade_mesh`) the
  mesh file's unit, the hub and whether the row moves the mesh, and the check reads the
  imported OBJ, or the imported saved simulation (`.fsm`) in the unit it stores, by them;
  a run staged without them, or a row that moves the mesh, states its steps
  not judged with the reason and is warned once. Defined in the post-processing
  definitions (FR-3416).
- A coupled `unsteady_rotor` or `qsteady_rotor` row whose FSI input carries its section
  contours and whose geometry is an OBJ is warned where a contour, as the package places it
  (origin on the pitch axis), lies more than 5 mm off blade one's cut of the mesh: the
  warning names each station, its radius and its offset toward the leading edge and toward
  the suction side. Nothing is refused. `pyflightstream.fsi.sections.place_on_mesh_cut`
  writes the FSI input to the path given with its contours moved onto the mesh cut as
  `sections_m` (the input itself only when that is the path given) and returns them;
  `contour_mesh_offsets` and `obj_group_surface` are public beside it (FR-3417).
- A visible run (`HIDDEN 0`) starts its solver window minimized and without the keyboard
  focus on Windows, and keeps every window the solver opens minimized while it runs, so the
  run no longer covers the terminal. A hidden run is unchanged (FR-3441).

### Changed

- A `[[farfields]]` `sections` entry naming a family a row's geometry does not carry no
  longer stops the plan: it is warned and skipped on that row. An entry the row carries
  none of emits nothing there, and the warning names the entry, the absent families and the
  rows; an entry the row carries some of is traced over those, and the absent ones are
  warned. Every other entry and product of the row is written, and post skips that entry's
  Trefftz A on such a simulation and writes the rest. `families = "all"` is unchanged
  (FR-3456).
- Every workflow script switches the application to the plots scene (`CHANGE_SCENE_TO_PLOTS`) on the line before each `START_SOLVER`, so the solver runs with the plots scene active. Measured 12 percent faster on an unsteady 26.127 row with identical loads (FR-3442).
- `pyfs-matrix run` posts each simulation it ran as soon as its last point of the run is
  recorded, before the next simulation's points run, and only that simulation: every other
  simulation's product files and `products.json` entries stay as they were, and nothing is
  posted again at the end. `campaign_sweep.csv`, the settings table and the simulation's
  super files (under the column set the other super files carry) are rewritten each time, so
  `post/<matrix>/` holds every simulation finished so far. A failed post of one simulation
  is warned and the run goes on. `collect` posts only the simulations it collected or
  discarded. `post --sims` now writes the named simulations' super files too (FR-3443).
- Two runs or posts of one matrix at once, such as `pyfs-matrix run <matrix> --sims ...` in
  two terminals, keep each other's `products.json` entries: a post writes `products.json`
  under an operating-system lock on that file, re-reads it there and keeps every entry of a
  simulation it did not post as it finds it, and `campaign_sweep.csv` is derived and
  written under the same lock. A lock another post still holds after 10 minutes is warned
  and that write skipped, every file kept. `post.log` is appended, one block per post with
  its time and simulations, instead of rewritten; `--archive` still moves it under `archive/`.
- `pyfs-matrix post <matrix>` posts only the simulations whose rows state RUN = 1 (a
  RUN = 0 simulation keeps its products; a matrix with no RUN = 1 row is warned and
  nothing is posted), and with no other option only those not posted yet (a point with no
  provenance document, or one that ran again or changed status since). `--archive` and
  `--force-overwrite` rebuild every RUN = 1 simulation; `--sims` rebuilds exactly the named
  ones (FR-3443). migration: to rebuild everything, post with `--archive`.
- Sections cut from the mesh: an FSI input's `[sections]` may state `source = "mesh"` with
  the required `stations = <n>`, and the plan cuts blade one's sections from the row's mesh
  (OBJ or `.fsm`) at `n` radii evenly spaced from the first closed cut at the root to the
  last at the tip, into `inputs/geometries/<geometry>/<geometry>.<family>.beam.toml` beside
  the mesh. The file records the mesh's sha256, the count and the hub it was cut about: the
  same ones keep the file as it is, hand edits included; another sha256, count or hub is
  warned, the old file kept as
  `.beam.toml.bak` and the sections cut again. A station whose cut does not close is cut at
  the nearest radius that closes within half the distance to each neighbour, stated in the
  file and warned; one with none in that window is warned and left out. An input with no
  `stations`, or fewer than two usable stations, stops the plan. The beam is built from
  the file as from stated contours, which lie on the mesh cut, and the run's `blade_mesh`
  record names the file and its sha256. `pyfs-workspace geometry beam <geometry> --families
  <family ...> --stations <n> [--visual-inspection]` writes the same file on demand and
  draws `<geometry>.<family>.beam.pdf` (FR-3450 to FR-3454). Migration: none; an input
  with stated contours reads as before.

### Fixed

- A row whose `ROTATE` turns a rotor (`ALIAS: PUSHER`) no longer blocks the plan when a
  probe table or the sampled volume section lies in that rotor's `PUSHER_SMRP` or
  `PUSHER_RMRP` and is placed in reference coordinates (a steady row, or an unsteady row's
  `kind = "default"` entry). The package now follows the turn: the frame's origin turns
  about the origin of the frame named in `AXIS`, and its axes turn, right-handed about that
  axis by the row's angle, and a turn by 0 leaves the frame as it was. The entry is PLACED
  at the turned frame's position, so the probes and the disc turn with the rotor and the
  disc stays in the propeller plane of the tilted rotor (FR-3455). A power-off
  `unsteady_rotor` row whose geometry carries the spinner and none of the blades plans this
  way and spins the spinner at the record's advance ratio. The right-hand sense is the one
  the quasi-steady wheel already assumes; the manual does not state it, and one recorded
  solver export is to confirm it. Only an entry in a frame whose position the package does
  not know (one an opened project carries) is warned once per campaign and left out.

- A post without `--archive` removed every previous product it could not rebuild, so a post
  on a machine holding products brought by `sync` without the exports deleted them. `post`,
  `post --sims`, `collect` and the run's own post now keep such a product, file and entry,
  and warn; `--archive` moves it and a confirmed `--force-overwrite` removes it (FR-3443).
  A polar table the rebuild wrote under another name, and with `--check-frozen` a product
  the frozen check refuses, is not kept current: these posts move it under `archive/`.

- On Windows, `free-space`, `sync` and the archive move of a datapoint reach a file whose path
  passes the 260 characters of the system (an earlier attempt moved into `archive/<stamp>/`
  lengthens every path under it) by handing the file operation the extended-length spelling,
  and a file whose operation still fails is warned and skipped, counted in
  `storage_management.json`, where the first one stopped the whole command part way
  (`WinError 3`; FR-3418). File names, the archive layout and the recipes are unchanged.
- In a refinement file a list variable written alone as an item of an array is spliced
  into it: `Wing = ["${members}", "U"]` with `members = ["G", "T"]` reads
  `["G", "T", "U"]`, where the list sat inside the array and the family check refused it
  without saying why (FR-3396).
- The low findings of the 0.50.0 push review: the pydantic floor comment in
  `pyproject.toml` says why it is a patch release, two tests that skip on an absent extra
  name it, and the test conftest's extras map is pinned to the import-isolation test's.
- The requirements table `tests/requirements_l3.csv` names the reachability audit
  (FR-3411, PFS-2140.023, closed at 0.50.0 with no row) and the structural start keys,
  the RBF warning and the refine path of this release (FR-3412 to FR-3414), each with its
  code and its test.
- The refinement writes a level inside a folder of its own that keeps only the first eight
  characters of the level's name (`wing_R2.partial-<random>` for `wing_R2`), where it kept
  the whole name: the name stood three times in the staged path (the run's folder, the
  level folder and the file), and a deep user folder passed the 260 characters of Windows
  (WinError 3, 267 characters). The level folder and its files are named as before.
- The DEFLECTED direct route on the unsteady rotor (`morphing = "direct_deflected"`
  on an `unsteady_rotor` row) writes the relaxed total field at every call, as the
  RIGID route does (FR-3404). On 26.127 the solver morphs the turning blade by the
  file of the time step alone and lists the DEFLECTED nodes undeformed, so the
  increment over the total written before, which the steady route keeps
  (RPT-155, arm Q3), relaxed the blade back to rigid within a revolution.
- The rotating blade's inner twist and flap iteration may take up to 30 solves
  before its result is refused as unsettled (it took 8). The flap half contracts by
  about the softening over the bending stiffness, so a softer blade needs more
  solves to the same tolerance: a propeller blade at 20 percent stiffness had
  settled to 3.2e-10 m after nine solves and was refused after eight.

## [0.52.1] - 2026-10-31

### Fixed

- Direct morphing (`morphing = "direct"` or `"direct_deflected"`) reads the
  solver's aerodynamic nodes file as the solver writes it (FR-3410): the line of
  dashes below the column header is a separator and the one after the last row
  ends the table, before the footer of units, version and date. Every direct
  morphing call failed at its first structural call with "line 21 is not 9
  finite numbers" (measured on 26.125 and 26.127).

- A run whose solver log says `Unsteady solver run aborted!` is recorded
  `FAILED_EXECUTION`, quoting the line, at run and at collect (FR-3409). It was
  recorded `CONVERGED` from the converged residual table of the steady
  initialization before the march, and post then wrote products from a march
  that stopped at its first steps (measured on 26.127).
  migration: such a run is now a failed point; run it again.

### Changed

- A coupled `unsteady_rotor` row on a saved simulation (`.fsm`) is planned
  and built (FR-3408). The coupled blade's boundary ID is read from its record
  in the file's mesh block, and the surface sections the file carries, counted
  from its post block, open `fsi_family_map.json` as one family the structural
  solve does not read (`saved-file sections`); the plan warns that the ID and
  the section order are taken from the saved file and not proved by a fresh
  mesh import. Where the post block is not a shape the reader knows, the map
  holds the row's blades alone and the warning says so.
  migration: a coupled `unsteady_rotor` row on a saved simulation that the
  plan refused ("requires a fresh mesh import") now runs, with that warning.
- A coupled `unsteady_rotor` row with symmetry copies (for example a periodic
  sector with `PERIODIC_COPIES: 6`) is planned and built (FR-3408): the blade
  the rotor names is coupled in its own rotating frame and its copies are left
  to the solver's symmetry. The plan warns that the solver's treatment of the
  copies of a coupled blade is not measured; a run of a six-blade propeller sector
  diverged after the first non-zero structural call on two routes, measured
  on 26.126 only.
  migration: a coupled `unsteady_rotor` row with symmetry copies that the plan
  refused ("without symmetry copies") now runs, with that warning.

### Added

- `export_surface_before_call` in the FSI input's `[config]` (default false,
  FR-3408): on an `unsteady_rotor` row the aeroelastic post-processing script
  also exports the surface after the loads as `fsi_before_call.vtk`, and each
  structural call copies it into `fsi_archive/call_NNNN/`, so the blade before
  each call is kept beside the row's per-step surface after it. Another
  workflow warns and skips it; left false, `config.json` and its digest are
  unchanged.

## [0.52.0] - 2026-10-30

### Changed

- FSI on an `unsteady_rotor` row is planned and built (FR-3404): the
  Aeroelastic toolbox block (`AEROELASTIC_RBF_TYPE`, the structural nodes in
  each blade's rotating frame, the working directory, the post-processing
  script, the structural command, `SET_AEROELASTIC_ITERATIONS 1` and
  `SET_AEROELASTIC_COUPLING_IN_UNSTEADY ENABLE`) is emitted before
  `START_SOLVER`, and the plan warns that the solver applies the morph of a
  rotating blade at its imported azimuth (measured on 26.124 and 26.125).
  migration: a coupled `unsteady_rotor` row that the plan refused now runs,
  with that warning.
- `morphing = "direct"` is accepted on an `unsteady_rotor` row (FR-3404):
  `SET_DIRECT_AEROELASTIC_MESH_MORPHING <frame> RIGID` replaces the node
  import in the blade's rotating frame, and the structural program writes one
  row per listed vertex on every call of the march. On any build where the
  command database records the command documented and not verified, the plan
  warns, naming the command and the build, and emits it.
  A frozen replay with direct morphing is still refused: its file holds the
  structural node rows.
- `morphing = "direct_deflected"` is accepted (FR-3404): the script emits
  `SET_DIRECT_AEROELASTIC_MESH_MORPHING <frame> DEFLECTED`, and since the
  solver applies what is written to the surface already deflected, the
  structural program writes each call's increment over the total it wrote
  before. The plan warns that the route is not verified.
  migration: an FSI input stating `direct_deflected`, refused when read, now plans.
- The boundary marking of a coupled (FSI) row no longer refuses a marking
  command (for example `IMPORT_WAKE_EDGES_FROM_FILE` or
  `AUTO_DETECT_WAKE_TERMINATION_NODES`) that the command database records
  documented and not verified on the row's build (FR-3404): the plan warns,
  naming the commands and the build, and emits them.
  migration: such a row is planned with the warning where it was blocked.
- Normal probes (`kind = "default"`) of an `unsteady` or `unsteady_rotor` row
  are emitted on every build (FR-3404); on a build other than 26.124 and
  26.125, where they were measured, the plan warns, naming the build.
  migration: such a row is planned with the warning where it was refused.
- The setup keys `clear_vorticity_drag_boundaries`, `load_units`,
  `inviscid_loads` and `analysis_families` are accepted on `unsteady` and
  `unsteady_rotor` rows (FR-3404): `DELETE_VORTICITY_DRAG_BOUNDARIES`,
  `SET_LOADS_AND_MOMENTS_UNITS`, `SET_INVISCID_LOADS` and
  `SET_SOLVER_ANALYSIS_BOUNDARIES` are emitted before `START_SOLVER`, so every
  step export of the march reads them, and the plan warns, naming the
  commands, since no run has measured them in that position.
  migration: such a row is planned with the warning where it was refused.

### Fixed

- `--accept-unregistered-build` accepts a build the package does not register
  (FR-3405), such as a new vendor build mapped in `inputs/executables.toml`,
  wherever the run names it: in the rows' FS_BUILD, in `--fs-version` (rows
  with an empty FS_BUILD run on it), or in both. Plan and run refused it in
  all three forms ("FlightStream version ... is not registered"). It now runs
  on the executable of its entry, and its scripts are written for the version
  the entry declares (`version = "..."`), else with the command database of
  the newest registered version at or below it, which the plan names in a
  warning. A matrix whose first build entry declares a version now binds the
  campaign to that version rather than to the build id. Without the flag such
  a build stays refused.

### Added

- FlightStream 26.127 (vendor 26.12, the corrected build of 2026-10-30) is a
  supported build: `--fs-version 26.127` and `FS_BUILD 26.127` plan and run.
  Its solver prints the release and build number of 26.126 (2612, build
  10282026), so only the executable path tells the two apart. Its package
  ships a new manual edition, FSM-26.127: the 339 commands it describes as
  FSM-26.125 does are read from it, and the rest are carried from 26.126
  with their grammar, among them the nine Acoustics Toolbox commands it no
  longer prints, which keep their rows. Two probe campaigns on 26.127 then
  judged 191 commands (CMP-26127 reports: 182 verified, the Acoustics
  Toolbox among them), so 26.127 is `operational` on its own runs.
  Measured on 26.127 and refused by the planner on it:
  `SET_MOTION_FSI_EXECUTABLE`, `SET_MOTION_FSI_STRUCTURAL_NODES` and
  `SET_VORTICITY_LIFT_MODEL` (unrecognised names, though FSM-26.127 prints
  them), `CAD_CREATE_IMPORT_CURVE_TXT`, `CREATE_NEW_6DOF_EXTERNAL_FORCE`,
  `CREATE_FREE_SURFACE_TFI_MESH`, `NEW_OFF_BODY_STREAMLINE` and
  `NEW_STREAMLINE_DISTRIBUTION` (the script stops at them in the form the
  package writes) and `CAD_CREATE_AUTO_CROSS_SECTIONS` (it ran, and made
  more curves than the probe expected). Where 26.126 has its own script form
  (the trailing-edge detection form, the aeroelastic frame check, the
  marking order, the pressure-drag columns), 26.127 takes the same
  (FR-3406).
- A CCS export on 26.126 and 26.127 follows the selection of every curve
  and their assignment to the CCS component, as on 26.125: measured on
  26.127 with the vendor's two models, `EXPORT_WING_CCS_FILE` and
  `EXPORT_FUSELAGE_CCS_FILE` write their file after
  `ASSIGN_SELECTED_CURVES_TO_CCS_WING` or `_FUSELAGE` and silently write
  nothing without it (CMP-26127_2026-10-30_vendor-ccs-export). The package
  writes the step on every build whose database carries the assignment
  command (FR-3407).

## [0.51.0] - 2026-10-30

### Added

- FlightStream 26.126 (vendor 26.12, build 10282026, the end-of-October
  build) is a supported build: `--fs-version 26.126` and `FS_BUILD 26.126`
  plan and run. Its package ships an older manual edition than FSM-26.125,
  so every command row is carried from 26.125 citing FSM-26.125. A row whose
  26.125 status a run decided (verified, broken, or removed by a run) is
  documented on 26.126, its note naming the 26.125 report, until a run on
  26.126 judges it; documented rows and rows removed by an edition keep
  their status. Two probe campaigns on 26.126 then judged 188 commands
  (CMP-26126 reports), so 26.126 is `operational` on its own runs. Measured
  on 26.126 and refused by the planner on it: `SET_VORTICITY_LIFT_MODEL`
  (unrecognised, as on 26.124), `CREATE_NEW_6DOF_EXTERNAL_FORCE`,
  `NEW_STREAMLINE_DISTRIBUTION` and two CAD Create commands (the script
  stops at them).
  **Unsteady rotor results on 26.126 are under investigation; use 26.125
  for rotor campaigns until the vendor answers.** Measured with identical
  solver scripts on both builds: a synthetic periodic blade (J 1.7, 10 deg
  per step, 4 revolutions) gives a rotor thrust 30.7 percent and a torque
  25.0 percent higher in magnitude on 26.126; a six-copy periodic rotor
  sector (20 deg per step, 3 revolutions) gives a thrust 15.5 percent and a
  torque 12.0 percent lower, and in-plane rotor forces of a few newtons
  where 26.100, 26.124 and 26.125 agree within 4 percent on thrust and give
  in-plane forces below 0.1 N. The package does not compensate for it; do
  not mix 26.125 and 26.126 results in one series.
  Where 26.125 has its own script form (the trailing-edge detection form,
  the aeroelastic frame check, the marking order), 26.126 takes the same
  (FR-3402).
- A refined level with a trailing edge on a quad family also writes
  `<level>.fs.nodes.txt` and `<level>.<family>.fs.nodes.txt`: the trailing
  edge's nodes (the edges' end vertices, not their mid-points) in the solver
  file's layout, in the level's unit. A boundaries file's
  `wake_termination_nodes` accepts such a file, read in the `[import]` unit,
  so `mark-boundaries` marks those nodes as wake-termination nodes (FR-3401).

### Fixed

- A remesh in `refine` no longer writes faces of zero or near-zero area. A
  source polygon is cut with no sliver where one can be avoided, and after
  the remesh a triangle below 1e-3 of its family's median face area, or with
  an angle under 1 degree, is repaired by an edge flip or an edge collapse
  that never moves a node on a boundary, a trailing edge or `[[perimeter]]`
  line, a corner, or shared with another family. G1 counts a face below 1e-3
  of its family's median area as degenerate and fails on it
  (`faces_of_zero_area`; such a sliver of a fine family passed against the
  whole mesh's size), and counts a face with an angle under 1 degree
  (`faces_under_1_degree`) without judging it; `audit.json` lists both kinds
  under `degenerate_faces` with their family, face index, centroid,
  area ratio and least angle, `MeshAudit.degenerate_faces` exposes the same
  list, and `refine` warns with their count and the `audit.json` path
  (FR-3403).

## [0.50.3] - 2026-10-30

### Fixed

- Under `[[perimeter]]` `te_families`, a rear panel whose front edge is the
  listed rearmost line of the panel ahead (a hinge) writes its own trailing
  edge to `<level>.<family>.te.txt` and to the level's trailing-edge files,
  never the hinge: a family's line is taken from its own rearmost listed edges
  first, not from the longest listed piece on it. A coarsened interval on a
  curved listed line is kept by the ends of its edge, source nodes on the line,
  so no mid-point whose chord sits off the curve by more than the grid's
  surface distance is dropped. Export format and file names are unchanged
  (FR-3400).

## [0.50.2] - 2026-10-29

### Changed

- `refine --visual-inspect` writes `<level>.refine-governors.pdf` beside the
  level's `refine.json`, no longer `<level>.inspect.pdf`, so running
  `visual-inspect` on the level OBJ no longer replaces it. The PDF opens with a
  summary of the governing families and one page per governing family and
  direction: the aircraft outline faint, the governing family in a strong
  color, each family it governs in that direction (any component) in its own color, named in a legend with the governing one in bold,
  and a title saying PARALLEL or NORMAL with the bands, counts and factor. The
  patches and directions pages follow as before (FR-3398).
  Pages after the summary compare, per refined family and direction, the
  requested factor, the governor's factor and the achieved factor (intervals
  after over before), flagging a departure beyond rounding (FR-3398).
  migration: open `<level>.refine-governors.pdf` where `<level>.inspect.pdf` was read
  (the standalone `visual-inspect` command still writes `<mesh>.inspect.pdf`).

### Fixed

- A grid family beside a neighbour that holds an extra node on the curve
  between them (two edges where the family has one, in one station interval
  or in every one) coarsens like the same family beside a matching neighbour.
  The vertices where their boundaries only touched cut the family across its
  grid lines into patches of one interval, up to one patch per station, which
  no factor below 1 coarsened; such cut lines, between patches of one
  family and ending where the patch sides run straight on, are now joined
  across before counting (FR-3397).
- A grid macro beside a one-element strip whose two long sides are reference
  lines (a blunt trailing-edge base, a strip between two listed perimeters)
  coarsens in the parallel direction again, as before 0.49.0. Since the strip
  joined the layout (FR-3299), each edge across it, its two ends on reference
  nodes, was traced as a trailing edge: every station was cut, and the macro
  and the strip held their parallel counts at any factor. Only reference edges
  are traced now; an undeclared strip follows its band's parallel count and
  keeps its one interval across (FR-3399).
  migration: a level refined again can have fewer faces on such families than
  the same level refined with 0.49.0 to 0.50.1; state factor 1 on a family
  whose counts must hold.

## [0.50.1] - 2026-10-29

### Added

- Declare values once in a `[vars]` table of the refinement file and reference
  them later as `${name}`: a whole `"${name}"` keeps the value's type, so
  `factor = "${f_wing}"` is a number, and `${name}` inside a longer text is
  interpolated. An undefined reference or a cycle is warned and read as
  written; `warning_refusals` refuses it (FR-3396).

### Fixed

- A matrix row whose `ROTATE` or `TRANSLATE` AXIS is not of the form
  frame-axis is skipped with a `NotApplicableWarning` naming the file, the row
  and the POL, and the other rows plan; `--warning-refusals` restores the
  refusal. Planning one matrix reads the other matrices of the workspace for
  their POLs only, so a malformed row in one of them no longer stops the plan
  of every matrix, and it still claims its POL (FR-3391).
- `refine_mesh` documents its `None` return when no family is selected, the
  mesh reference says that selection is warned and skipped, the how-to
  example guards for `None`, and `pyfs-matrix refine` prints "no family
  selected: no level written" to stderr (FR-3385).
- The warning for a `force_rerun` name that matches no recorded point now says
  the name is skipped and the matched points still re-run (FR-3387).

## [0.50.0] - 2026-10-29

### Added

- Select a trimmed polar's moment and axis with `products.trim_moment` and
  `products.trim_axis`; defaults preserve existing trim tables. Unavailable
  columns warn and skip the trim (FR-3340 to FR-3342).
- Sample or re-parameterize finished polars with `[[polar_at]]`, selecting a
  numeric axis and values. Every numeric column is interpolated without
  extrapolation; ambiguous and outside values become warned NA rows. Product
  manifests retain axis and values, and colliding names warn and skip
  (FR-3343 to FR-3349).
- Rotorless `unsteady` rows place every declared rotor's RMRP beside its hub.
  An explicit `RPM` turns the frame alone, signed by the rotor block, with no
  moving boundary; absent RPM keeps it fixed with one campaign warning naming
  the rows. Frame entries are placed in both cases (FR-3350, FR-3351).
- Power-off `unsteady` rows run on the clock of their `unsteady_rotor` twin.
  A row whose reference declares a rotor and that states its speed
  (`ADVANCE_RATIO` or `RPM`, with `CLOCK_MOTION` naming the rotor where several
  are declared) resolves its step, step count, `EXPORT_UNSTEADY_AFTER_REV`,
  `EXPORT_UNSTEADY_LAST_REV`, `LAST_REVS_AVG` and far-field `last_revs` windows
  exactly as the twin with the same keys, so both export and average the same
  steps. Without a speed, those revolution keys warn as not applicable and are
  skipped; iteration keys are unchanged (FR-3360 to FR-3364).
  Migration: a power-off row stating revolution keys and no rotor speed now
  warns and skips them instead of refusing the row.
- Wake entries on `qsteady_rotor` rows export the final steady wake and write W
  thrust, torque and near-field comparisons using the signed rotating relative
  velocity. Multiple clockings use clocking 0 with a named skip note; A and B
  remain skipped (FR-3353). W uses the whole wheel's blade count on periodic
  sectors, including exports without blade tags, and reverses the qsteady
  export's circulation sense. Unsteady wake loads keep their existing sense.
- Refinement accepts `--audit-off` and `refine_mesh(..., audit=False)` to skip
  the level audit, record that choice and show how to audit later (FR-3321).
- `prepare-to-refine` and `refine` accept `--keep-within-component`, with matching
  Python arguments and a persisted refine key. One governor per direction supplies
  factors across a component's grid layouts, with warned own-orientation fallback
  and recorded governor names (FR-3320).
  A member whose own stated factors give way to its governors' is warned, naming
  both (FR-3323).
- Global `--warning-off` on all five console programs hides warnings while
  preserving progress, summaries, errors and recorded warnings. Matrix and
  workspace commands also read `[log] warnings`; Python console callers can
  set `console_warnings` (default true). Strict refusals remain errors (FR-3395).
- Typed demoted-refusal warning families and the `warning_refusals` runtime
  option. Both CLIs accept global `--warning-refusals`; matrix planning,
  execution, campaign products and refinement entry points accept the Python
  keyword and restore the previous option after the call (FR-3370).

### Changed

- A refine that selects no family, an empty `--sims` selection and a `force_rerun`
  name that matches no recorded point now warn (`EmptySelectionWarning`) and do
  nothing for it; `refine_mesh` returns `None` when it writes no level.
  `--warning-refusals` restores the refusals (FR-3385 to FR-3387).
- Bound every runtime dependency and user-facing extra, adding a PyYAML floor
  of 6.0.1 and raising the NumPy floor to 2.4, Pydantic to 2.10.4 and rtree to
  1.1, the oldest releases that install on Python 3.12 and provide what the
  package uses (FR-3333, FR-3336).
  CI resolves every floor from package metadata and exercises newest allowed
  releases in a new ceilings job (FR-3334, FR-3335).
- Support Python 3.12 or newer (`>=3.12`) without an upper bound, tested on
  Python 3.12 (FR-3330). See the 0.50.0 upgrade guidance.
- Run the complete offline tier in parallel in the lean CI job, with no
  user-facing extras installed (FR-3331, FR-3332).
- Retired stale periodic-sector and keep-row requirement promises, preserving their
  identifiers and split lineage; the retained connectivity, warning-and-skip and
  factor-tag contracts have explicit coverage (FR-3310, FR-3311, FR-3312, FR-3313,
  FR-3314, FR-3315, FR-3316, FR-3317, FR-3318).
- An unregistered option key given to `set_option`, `reset_option` or `option_context` now warns (UnknownKeyWarning, with the closest key) and is skipped; `--warning-refusals` restores the refusal (FR-3388).
- Refusals of the fsi, post, probes, farfield, options and utility modules that were bare `ValueError` or `TypeError` are now catalogued `PyflightstreamError` subclasses that keep their standard base, and name a remedy (FR-3389). A guard fails on a bare standard raise or an untyped `warnings.warn` under src (FR-3390).
- Unregistered matrix row keys and keys that belong to another run type now
  warn and are skipped. Retired averaging-window keys warn with their
  replacement names. `--warning-refusals` restores the original refusals
  (FR-3371, FR-3372).
- Unknown tables and keys of a cost file and of an HPC profile now warn,
  naming the closest known key, and are skipped; `--warning-refusals`
  restores the refusal (FR-3373).
- A repeated farfield Trefftz variant or ledger balance now warns
  (`DuplicateValueWarning`) and is read once; `--warning-refusals` restores the
  refusal (FR-3374). A preset family list that is empty or selects nothing stays
  a refusal: the solver default would cover boundaries the preset did not ask
  for (FR-3375).
- The input refusals of the cases subpackage that were bare `ValueError` now
  raise `InputValueError` (still a `ValueError`), and the ones that named no
  remedy state one; which inputs refuse is unchanged (FR-3376, FR-3377,
  FR-3378). An unknown pproc key names the closest known key (FR-3379,
  FR-3380).
- A `sims` selection that names a simulation the matrix does not carry, while
  naming another it does, now warns with `EmptySelectionWarning`, names the
  closest carried id and skips the unknown one; `--warning-refusals` restores
  the refusal, and a selection that carries none still refuses (FR-3381).
- Refusals in the workspace, run and script subpackages that were bare
  `ValueError` or `TypeError` are now `InputValueError` or `InputTypeError`,
  keeping the standard base, and each names what to change (FR-3382, FR-3383).
- A refinement request or file that names a family the mesh does not hold names
  the closest family (FR-3384).

### Fixed

- Component governors include each tube ring's closing edge in their side
  totals. Inherited tube factors below the representable minimum are raised
  with a warning, keeping coarsened levels writable (FR-3322).
- Empty or false-valued retired `trailing_edge` entries now warn when skipped,
  as other stated retired entries do (FR-3284).
- Refinement warns and renames colliding family output stems, including `nodes`,
  without overwriting combined trailing edges or another family's files. The
  rename is recorded in `refine.json`; OBJ family names stay unchanged (FR-3319).

## [0.49.0] - 2026-10-29

### Fixed

- Prepare-to-refine derives grid methods, directional governors and grid-auto
  followers from the refinement planner using its written node list. A short
  rearmost line and a tube touching a sheet no longer produce a demanded grid
  that refinement refuses. Each direction's lead has the greatest total side
  length in that direction, with source-order ties; the inspection PDF labels
  GOVERNING PARALLEL and GOVERNING NORMAL separately (FR-3298).
- Grid-auto refinement takes governing factors only from its own grid-connected
  layout. A mixed patch no longer transfers factors between separate grid groups;
  governing selection and curve counts use the same perimeter and source-order
  tie break (FR-3298).
- `geometry identify-te` without a node list follows a twisted blade's
  trailing edge to the tip: where the surface folds at a sharp trailing edge,
  the fold counts within 78 degrees of forward (the tip chord of a propeller
  lies near the rotation plane), and the contour a closed tip cap meets the
  blade along is no longer taken for the trailing edge. A blunt base keeps
  its rim (FR-3291).
- `geometry identify-te` without a node list takes a perimeter line whole
  when more than half of its edges are found, so a blade's trailing edge
  reaches its junction with the hub where it bends out of the rearmost
  tests. A line runs from corner to corner of the family's boundary and sharp
  edges; its edges are added within `--max-angle` (FR-3294).

### Added

- Undeclared families and `method = "keep"` retain their source mesh unless
  continuity needs a change. Grids change only the necessary count bands;
  mixed families remesh only beside changed curves. Refinement JSON records
  the directions, band labels and causing families. Keep factors are warned
  and skipped (FR-3299).
- Refinement layouts name their bands P1, P2 and N1, N2 in stable lead-family
  and arc order. The JSON records each label, direction, count, lead family
  and dominant arc (FR-3300).
- Preparation inspection PDFs include a separate directions page per original
  family, using planner arc directions and P/N band labels. Refinement accepts
  `refine --visual-inspect` to write the same views beside its output OBJ, with recorded
  continuity changes. Refusals after reading the source attempt a diagnostic PDF,
  `<stem>.refine-refusal.pdf`, beside it, highlighting structured family, node and point locations and naming
  the PDF in the error; a drawing failure preserves the original refusal.
- Refinement JSON records each family's parallel and normal arc counts and
  provenance histogram, plus each layout's band leads and their directions.
  Conflicting local orientations remain visible in these records (FR-3298).
- Families can govern parallel and normal bands independently with
  `governing_parallel = true` and `governing_normal = true`. Grid-auto followers
  take each factor from their layout's governing family in that direction.
  The earlier `governing = true` spelling still means both, with a warning.
  Conflicting governing patches retain their individual geometric orientations
  instead of propagating a family-wide all-parallel fallback (FR-3298).
- Governing families in the refine file (FR-3298). `governing = true` in a
  `[families.<name>]` table makes a family lead the grids it shares curves
  with: a curve two grids would count apart takes the governing family's count,
  else the count of the declared family of the largest perimeter, and the
  others follow with a warning instead of the refusal. `method = "grid_auto"`
  takes no factor and refines the family as a grid with its governing family's
  factors and its parallel and normal directions propagated through shared
  curves. Conflicting or unlinked directions warn and fall back to the family's
  own reference, recorded in `refine.json`. `prepare-to-refine` marks each grid-connected
  group's directional leads from the planner and declares the
  fully linked, conflict-free followers as `grid_auto`, with comments naming
  both governors; governing tables name their P/N bands. Other grid patches retain
  their own factor-1 table with a comment naming the reason.
  `prepare-to-refine --visual-inspect` (`visual_inspect=True`)
  also writes `<stem>_patches.inspect.pdf`: one page per original family, its
  patches colored and named, with GOVERNING PARALLEL and GOVERNING NORMAL labels.
- `geometry prepare-to-refine` reads an ANSA NASTRAN export (`.nas`, `.bdf`,
  `.dat`). With the FE perimeters written, each family is cut along them, so
  each patch is one meshing macro; without them the export is warned and cut
  at its sharp edges. `--unit` and `--obj-unit` set the export's length unit
  and the unit of the patches OBJ (FR-3289).
- `geometry visual-inspect` and `pyflightstream.workspace.visual_inspect`
  write a PDF of a mesh: the top, front, side and isometric views at one
  scale, one color per patch from `--cmap`, node lists and trailing-edge
  files over the surface and a table of faces and marked points per patch;
  `--png` also writes the views as PNG files (FR-3290).

### Changed

- matplotlib, rtree and scipy are core runtime dependencies (NFR-06). The
  `plot` and `geom` extras are gone: the geometry `--png`, `visual-inspect`,
  the containment and distance queries of the probe geometry gate, and the
  remesh of a refinement run on the base install. An install line that still
  names either extra installs the package and pip warns that the extra does
  not exist (see the 0.49.0 section of the upgrading page).
- `post` writes its measurement reports (`superfile-<release>.json` and
  `sections-<release>.json`) beside the matrix's products, in
  `post/<matrix>/reports/` (`post/products/reports/` without a matrix), and
  no longer in a `reports/` folder at the workspace root, where two matrices
  wrote over each other's reports. `superfile_report` and `sections_report`
  in `products.json` name the new place (FR-3292).
- `geometry identify-te` without `--families` maps only the quad families
  (quadrilaterals at least 80 percent of a family's faces). A tip cap or a
  fairing meshed in triangles no longer adds its contour to the trailing
  edges and the node list; it is warned and left out, and `--all-families`
  maps every family (FR-3293).
- A refined level writes the trailing edges of its quad families, all
  together and per family, in the solver's wake-edge import format
  (`<level>.nodes.te.txt`, `<level>.<family>.fs.te.txt`) and as ANSA node
  lists (`<level>.nodes.txt`, `<level>.<family>.nodes.txt`), beside its points
  files (FR-3296).
- `refine` orients a grid family with no trailing edge listed by the longest
  side of its boundary, warned, and no longer by a neighbouring family's
  trailing edge; a multiblock family with a directional factor and no
  trailing edge is no longer refused. The reference line is not written as a
  trailing edge. Each patch of a multiblock family is told by its own pair of
  opposite sides that runs more along the reference, so a patch whose sides
  all run near it is no longer refused (FR-3297).
- `refine` raises a grid factor below the least its grid allows to that
  least with a warning by default; `--strict-factors`
  (`refine_mesh(force_factors=False)`) refuses it. `--force-factors` is still
  read and is the default. Its messages name the normal and parallel factors
  (across and along the trailing edge, else the longest side), no longer
  chordwise and spanwise.

### Removed

- `GeometryEngineMissingError`, with the refusals for a missing spatial index
  or plotting library it served. FR-924 and FR-1496 are retired; FR-2227 warns
  only when the mesh is not watertight.
- The `png` keyword of the geometry build's `refuse_before_running`: nothing
  it checked can fail any more.
- The `plot` and `geom` entries of `pyflightstream.extras.EXTRAS`;
  `missing_extra("plot", ...)` and `missing_extra("geom", ...)` now raise
  `UnknownExtraError`.

## [0.48.0] - 2026-10-28

### Added

- Refinement reference perimeters: a refinement file takes any number of
  `[[perimeter]]` tables, each naming one node list saved from an ANSA SET's
  node window (`Id, Name, X, Y, Z`). One list may hold the perimeters of every
  component, in any node order; a listed node is matched to the mesh vertex
  within a quarter of that vertex's shortest edge, so rounded coordinates
  match. A family takes the first line that recovers its grid, the exported
  lists first: the whole of a list on the family, then each connected piece,
  then each piece cut at its corners, so a trailing edge and a root listed
  together are told apart. A list with `export_te_per_family = true` is a
  trailing edge: the level writes `<level>.te.txt` and
  `<level>.<family>.te.txt` from it. A node that matches no vertex, and a list
  that is missing or joins no edge, is warned and skipped.
- `pyfs-workspace geometry convert2midnodes NODES OUTPUT [--unit U]` writes a
  `.te.txt` from an ANSA SET node list in any node order: the nodes are ordered
  along their lines, a long jump starts a new line, and each neighbouring pair
  gives one mid-point. No mesh is needed. With `--per-family MESH` it writes
  `<OUTPUT stem>.<family>.te.txt` per family of the OBJ instead, from the mesh
  edges joining two listed nodes.
- `[[perimeter]] te_families = [...]`: one node list may hold every perimeter;
  the trailing edge of each named family (a family or a `[components]` name)
  is its rearmost line, the listed edges its surface lies forward of
  (`aft`, default +x, the nose to tail direction), and the level writes
  `<level>.<family>.te.txt` for it by output family. Every family's rearmost
  line is also the first one tried to orient its grid.
- `pyfs-workspace geometry prepare-to-refine OBJ [--max-angle DEG] [--aft X Y Z]`
  (`workspace.prepare_to_refine`), an optional step: writes `<stem>_patches.obj`
  with every family cut at its sharp edges into `<family>_<NNN>_grid` patches
  (the quadrilaterals the refinement recovers as a grid) and `_mixed` ones,
  numbered within each family from the largest extent along y;
  `<stem>_patches.refine.toml` with every patch at factor 1 (grid or remesh),
  `[components]` putting each family back together and a `[[perimeter]]` with
  `te_families`; and `<stem>_patches.nodes.txt`, the rearmost line of each grid
  patch, its edges within the maximum angle (default 45 degrees) of the plane
  across the aft direction (the yz plane for +x), as an ANSA SET node list.
- A level whose trailing edges a `[[perimeter]]` list exports declares them in
  its `<level>.obj.boundaries.toml`, one `[trailing_edges.<component>]` table
  per component (`file = "<level>.<component>.te.txt"`, `type = "STANDARD"`),
  for the user to edit before `mark-boundaries`; a source boundaries file that
  declares its own trailing edges keeps them.
- `[refine] filename = "name"` (or `"name.obj"`) names the level's folder and
  OBJ instead of `<stem>_<tag>`; with both, the filename wins and the tag is
  warned and skipped.
- `pyfs-workspace geometry identify-te OBJ [NODES] [--families A,B]
  [--max-angle DEG] [--aft X Y Z] [--unit U] [--simulation-unit U]` writes the
  trailing edges in the format the solver imports, for marking them without
  refining: `<obj stem>.nodes.te.txt` for every family, or
  `<obj stem>.<family>.fs.te.txt` per family with `--families`. Without NODES
  they are found from the mesh (each family cut at its sharp edges, its
  rearmost boundary edges within the maximum angle of the plane across the aft
  direction, the yz plane for +x) and also written
  as `<obj stem>.nodes.txt`, the ANSA node list a refine file reads; with an
  ANSA SET node list they are taken among its lines, on a refined level with
  merged families too.
  Beside each node file it writes the package's points file (`<obj stem>.te.txt`,
  or `<obj stem>.<family>.te.txt` with `--families`), the form a boundaries file's
  `[trailing_edges.<label>] file` reads.
- The trailing-edge nodes of a piece come from one perimeter only, the one reaching
  furthest aft (identify-te, prepare-to-refine and `te_families`): a hole's or another
  loop's rearmost edges are not added. Without a node list, identify-te reads a sharp
  trailing edge inside a closed wing whose leading edge is smooth.
- `--accept-remesh` (`refine_mesh(accept_remesh=True)`): a family given
  parallel or normal factors, or `method = "grid"`, whose grid is not
  recovered is remeshed with `factor`, with a warning, in place of being
  refused.
- `--accept-unknown` (`refine_mesh(accept_unknown=True)`): an unknown table
  or key of the refinement file, a family table or `[components]` member the
  mesh does not hold, a `--families` name it does not hold, a value of the
  refinement file it cannot read and an implicit refinement file that cannot
  be read are warned and skipped, in place of being refused.
- `--force-factors` (`refine_mesh(force_factors=True)`): a grid factor below
  the least its grid allows is raised to that least, with a warning.
- `--accept-empty` on `geometry convert2midnodes` and `geometry identify-te`
  (`accept_empty=True`): a node list with no usable node, or no trailing edge
  found, is warned, nothing is written and the command exits 0.

### Changed

- A grid's two factors are `parallel_factor` and `normal_factor` (along and
  across the family's reference perimeter); the command takes `--parallel` and
  `--normal`, and `refine_mesh` takes `parallel` and `normal`. Migration:
  `spanwise` and `chordwise` (key, flag and keyword) are still read, as
  `parallel_factor` and `normal_factor`, with a warning; level tags are
  unchanged.
- Parallel and normal factors no longer require a trailing edge. A grid family
  with none takes the side of its boundary that holds a neighbouring family's
  trailing edge, else its longest side, and warns which.
- An incomplete perimeter list on a sheet is completed from the grid line every
  listed edge lies on, with a warning naming the edges added.

### Removed

- The `[trailing_edge]` table of the refinement file (`file`, `per_family`,
  `point_fraction`): trailing edges come from `[[perimeter]]` lists. Migration:
  a file still stating the table is warned and the table skipped; list the
  trailing-edge nodes in a `[[perimeter]]` file with
  `export_te_per_family = true`.
- `keep_first_row` (key, `--keep-first-row`, keyword) and
  `trailing_edge_direction`, with the trailing-edge detection they used.
  Migration: a row kept at an interface is a family of its own; the earlier
  key, flag or keyword is warned and skipped.
- The body remesh along and around an axis (`axial`, `circumferential`,
  `axis`, `origin`). Migration: the keys are warned and skipped; a table that
  also states `factor` is refined by it, and one that does not is skipped.
- The periodic sector of the refinement (`[periodic]`: `axis`, `origin`,
  `copies`), which matched the two cut faces node for node. Migration: the
  table is warned and skipped, and a sector is refined as any mesh.

## [0.47.0] - 2026-10-27

### Added

- The far-field axial balance gains a disk-pressure correction on rotor rows:
  post reconstructs the disk
  total-pressure rise from the rotor's own blade sectional loads, maps the lattice
  stations to the disk by equal mass flow and writes `P_PRIME_CORRECTION_N`,
  `AXIAL_FLUX_CORRECTED_N`, `FX_CORRECTED_N`, `P_TOTAL_CORRECTED_W` and
  `ETA_FF_CORRECTED`; G4 (`SPURIOUS_COUNTS`) returns on rotor rows on the
  corrected balance. Not yet validated: on a recorded six-blade rotor it read
  0.93 to 0.97 of the near-field thrust, the shortfall being in the probe field. The plan adds one distribution per blade in its own frame on
  an `unsteady_rotor` row that declares none. Rows without a rotor keep their
  tables. The correction is an experimental reconstruction, not a guarantee of
  agreement with measured thrust. Migration: none; a rotor row without blade
  loads keeps the named G4 skip.

- Trefftz C on `qsteady_rotor` rows: the plan lays the velocity plane, and post
  converts its probe velocities to the hub frame as the survey lattice is
  converted (`v_hub = v_probe + Omega x (x - x_hub)`, the row's signed speed)
  before the crossflow energy, the vorticity drag, the Bernoulli residual and the
  plane lift. A wheel solved at several clockings writes the C row of clocking 0
  and names that as a skip; no clocking average is formed. Migration: a `plane`
  entry on a `qsteady_rotor` row, refused before, now plans and writes its C row.

- Rotor wake loads: a `variant = "wake"` far-field entry on a rotor row (steady
  with a rotor speed, `unsteady_rotor`) writes one `VARIANT = W`
  row per rotor with `T_WAKE_N` and `Q_WAKE_NM`, the Kutta-Joukowski thrust and
  torque of the circulation its blades shed, with Biot-Savart induced velocities
  from the same wake lines and no calibration to the near field, beside
  `T_NEAR_N`, `Q_NEAR_NM` and their differences in counts. The plan switches the
  wake on in the VTK export of such a row, and on `unsteady_rotor` under
  `"avg_window"` at every window step. Tables of rows without a rotor keep their
  columns. New core functions `pyflightstream.farfield.wake_rotor_loads` and
  `rotor_wake_lines`, and the result type `WakeLoads`.
- Trefftz B by family: on a row that holds a wing and a rotor, B traces only the
  wake lines that leave the wing, told apart by where each line starts; an
  isolated rotor's row writes no B row, with a named skip.

### Changed

- Trefftz A and B entries on a `qsteady_rotor` row are stated `not_applicable`
  with a WARNING and skipped, never refused, so the plan stays ready and one
  pproc serves the `unsteady_rotor` row that carries the lifting surfaces and the
  `qsteady_rotor` row of its rotor. Post names both as skips. Migration: a pproc
  whose A entry was refused on a quasi-steady row now plans; nothing to change.

### Fixed

- Incompressible turning-frame pressure conversion remains finite at zero
  free-stream speed, without evaluating an undefined Mach ratio.

- Rotor wake VTK lattices are read as trailing filaments, with the sign from
  their written direction and the blade count from their connected lattices.
  Shed cross-segments do not become extra wake lines.
- Window loads exports are omitted when the row names no file for that kind.
- Rotor wake loads accumulate each blade's bound circulation from the root. The
  solver's rotor lattice does not close at the tip, so the sum from the tip
  offset every strip and gave about a quarter of the near-field thrust; the sum
  from the root gives it within 3 percent on a recorded six-blade rotor.

- The rotor symmetry floor uses the recorded periodic wheel count even when
  reductions record only the meshed blade count or no blade count.

- Periodic rotor wake comparisons scale sector near-field thrust and torque to
  the whole wheel when `SYMMETRY_LOADS` is disabled, including window averages
  and their differences in counts.

- Wake-window near-field comparisons and B calibration read each step's own
  loads export. Missing step loads leave those comparisons `NA` with a warning;
  the dimensional W loads remain available.

- Disk-pressure corrections are `NA` at a downstream plane with a stagnant or
  reversed annular mean flow, where equal-mass-flow mapping is not one-to-one.

- A row that turns only some declared rotors also places the static hub frames
  of the inactive rotors, so their hub-frame probes remain available.

- Instantaneous disk-pressure corrections use final blade loads even when the
  row also has per-step exports for an averaging window.

- Wake-window averages check family and variant identities at every step and
  skip inconsistent windows instead of mixing different rotors' loads.

- Wing-only Trefftz B on a rotor row calibrates against non-rotor lift, so rotor
  lift does not rescale the wing's circulation or induced drag.

- Rotor wake loads remain available at hover; their free-stream-normalized
  differences in counts are `NA` when the free-stream speed is zero.

- The far-field lattice of a `qsteady_rotor` row converts the probe pressure
  with the velocity. The solver exports the turning frame's rothalpy pressure,
  scaled by Prandtl-Glauert at the frame's Mach, which holds the Euler term of
  the probe swirl; the lattice now states the pressure of the hub-frame
  velocity with the free-stream total pressure, as on an `unsteady_rotor` row,
  so its axial balance no longer grows with the station.

- The disk total-pressure rise warns and skips a blade distribution cut along
  the blade span, whose `Offset` is not the radius, instead of forming a
  loading inside the hub and adding zero. On a `SYMMETRY PERIODIC` row the
  loading is summed over at least the distinct exported blade families times the
  row's `PERIODIC_COPIES`, also where the plan recorded the modelled count.

- On a `SYMMETRY PERIODIC` row without `SYMMETRY_LOADS`, `F_NEAR_N` and
  `F_NEAR_VISCOUS_N` are the sector export times `PERIODIC_COPIES`, the wheel
  whose field the lattice reads, so G4 compares like with like.

- A row whose reference declares a rotor places that rotor's static hub frame
  `<ALIAS>_SMRP` at the hub, on the rotor's hub axes, also when the row turns
  no blades: steady rows (single and one-script sweeps) and `unsteady` rows.
  A probe, section distribution or plot in `<ALIAS>_SMRP` now lands on the
  power-off row as on the power-on row. Rows that already placed the frame
  emit the same script.

- A probe entry laid in a rotor frame its row does not place, such as
  `PUSHER_RMRP` on a steady row, no longer blocks the plan. The entry is
  ignored on that row and the plan warns once per campaign, naming the entry,
  the frame and the rows. A frame of an alias the reference does not declare
  is still refused.

- The same rule now covers section distributions, plot groups, surface
  probes, the sampled volume section and streamline seed lines and tubes that
  name a declared rotor's `<ALIAS>_SMRP`, `<ALIAS>_RMRP` or `<ALIAS>_RMRP<k>`
  on a row that does not place it: ignored on that row with one plan warning,
  never refused. A misspelt frame or an undeclared alias is still refused.

- A `[[farfields]]` entry whose survey lattice lies in such a rotor frame is
  ignored on that row too: no lattice is laid or reused, the plan states its
  analyses `not_applicable` and warns once, and post names the skip. A
  `[[probes]]` entry left out of the row is never reused by the far field.

- `[[surface_probes]]` on a row without an unsteady march (steady,
  `qsteady_rotor`) are skipped with one plan warning naming the rows, instead
  of refusing the plan, so one pproc artifact serves every row.

- `[streamlines]` on a row coupling a structure (FSI), and its off-body seed
  lines and tubes on a `qsteady_rotor` row, are skipped with one plan warning
  and left out of that row's exports, instead of refusing the plan; surface
  streamlines stay on `qsteady_rotor` rows.

- `[[farfields]]` entries a row cannot take are stated `not_applicable` on that
  row with one plan warning, instead of refusing the plan: an averaging window
  on a steady row or a `last_revs` window on a row with no rotor clock, the
  probes of a steady coupled (FSI) row, a coupled row's sections, and a wing
  entry's lattice on a rotor row. A window without `export_type =
  "avg_window"`, a family no geometry carries and a command the build lacks
  are still refused.

- `ADDITIONAL_PPROC` on a LEGACY row no longer refuses the matrix: the plan
  warns once naming the rows, and the additional post skips their points as
  `LEGACY_ROW`, even when another row resolves the same pproc ID, so one key
  and pproc serve every row.

## [0.46.0] - 2026-10-26

### Added

- Named boundary declarations for geometry marking, with independent trailing-edge
  types and termination nodes, and base regions with optional family merges.
  Migration: replace unnamed trailing-edge files with `[trailing_edges.<label>]`,
  move `[wake_termination]` onto the entry as `wake_termination_nodes`, and declare
  each base as `[base_regions.<family>]`. Declarations require `fs_build`.
- Geometry inventory writes `<mesh>.obj.boundaries.toml` for an OBJ and
  `<mesh>.fsm.boundaries.toml` for a saved simulation. Existing OBJ inventories
  are never overwritten.

### Changed

- Document the experimental Python boundary-marking API and its explicit runner contract.

- Refinement reads trailing-edge points only from `[trailing_edge] file` in
  its refine file, including with command-line factors. Kept rows and directional
  factors require that key. Levels write `.obj.boundaries.toml` with preserved
  marking declarations and warn about stale declared files. `per_family = true`
  also exports one `.te.txt` per output family with a trailing edge.
  Migration: move the refinement's trailing-edge file selection into the refine
  file; add the level's updated `.te.txt` to its boundaries declarations yourself.

- Matrix rows now require saved `.fsm` geometry. Mark OBJ boundaries once with
  `pyfs-workspace geometry mark-boundaries --apply`; plans read their inventory
  in the documented order ([matrix geometry](docs/geometry.md#matrix-geometry))
  and name it, refuse declaration tables and stale marking inputs, and warn once
  for build mismatches. Raw imports, boundary marking and wake-edge verdicts no
  longer run per point. CLI examples follow the prepare, mark, plan sequence, and
  CLI and API planning refuse an unmarked example. FSI rows keep their raw OBJ
  imports: each import reads the strict named declarations of
  `<mesh>.obj.boundaries.toml` and passes the same VERIFIED command gate as
  `mark-boundaries`.
  Migration: prepare every non-FSI mesh with `mark-boundaries` before planning.

- Rotor power entries and rotor recipes now report G4 (`SPURIOUS_COUNTS`)
  and `F_NEAR_N` as NA with a named skip: probe pressure carries no disk
  total-pressure jump. Flux and other ledger columns stay; wings retain G4
  (PFS-2180).

- Rotor-lattice G3 (`SYMMETRY_FLOOR`) excludes multiples of the blade count
  through `m_max`; the manifest lists excluded orders per point and entry.
  Non-rotor lattices retain every order (PFS-2179).

- G4 (`SPURIOUS_COUNTS`) now compares the far-field balance with inviscid
  near-field force. `F_NEAR_N` and `F_NEAR_VISCOUS_N` expose the split, with
  viscous drag projected along free stream. Averaged G4 is NA with a named
  skip when the history has no whole-configuration viscous drag (PFS-2178).

- Extract Script phase-order validation without changing ordinary-run ordering.

- Plan boundary markings in declaration order with transformed points, original OBJ
  node indices and per-command VERIFIED admission; run through an injected executor.

- Add `pyfs-workspace geometry mark-boundaries` preview and explicit apply,
  with executable build verification before a marking pass.
  Migration: use named declarations and explicit `fs_build` for this verb.

- Admit saved surface names, trailing-edge points and groups, termination
  counts and base records before publishing marking products; roll back a failed replacement.

- Publish a clean FSM inventory and provenance record alongside the marked
  FSM, script and log; authored declarations stay unchanged.

- Boundary-marking scripts can explicitly opt into the measured no-initialization
  ordering on 26.124 and 26.125; ordinary run scripts keep their phase guard.

### Fixed

- Runnable examples follow the prepare, mark, then plan workflow on prepared
  simulations; the boundary-marking errors are listed in the exceptions catalog.

- The generated input template states the global `REFERENCE` frame for its
  survey points, so its steady example matrices plan without requesting an
  absent rotor frame. Migration: set `frame = "REFERENCE"` on the
  `wake_survey.csv` probe entry of an existing generated template.

- `mark-boundaries` accepts zero wake-termination nodes from automatic detection,
  warns when none are marked, and records the count; explicit nodes retain their minimum.

- `mark-boundaries` gates only its marking commands on VERIFIED evidence;
  documented session and mesh-import commands no longer block preview or apply.

- Boundary-marking commands now carry VERIFIED evidence on builds 26.124 and
  26.125, enabling explicit wake-termination files.

- Matrix flight-condition constraints now outrank setup defaults. `ALTFT` or
  `dISA` drops all five setup pins; `REmi` alone drops density and pressure
  defaults, retaining tunnel temperature, viscosity and sonic velocity.
  Plan warns once per campaign, naming each affected POL and dropped pin.
  Migration: a row stating `ALTFT` under a `TK`/`PPA` setup now resolves at
  its altitude. Pins stated on the row retain their authority.

- Power far-field entries refuse a station absent from their lattice at load,
  naming the entry, requested station and declared stations.

- Retired far-field function diagnostics point only to external Euler CFD tools providing total enthalpy and entropy, with no supported replacement in this package (PFS-2144).

- Saved-state boundary-marking probes compare unchanged controls on 26.124 and 26.125, with separate initialization measurements and a combine-persistence observation.
  They accept route-dependent termination records, count added wake-edge
  midpoints and read the actual edge-type row. The automatic wake-termination
  probe marks the trailing edges of a synthetic sharp wing joined to a body
  before saving its unchanged control.

- Geometry build writes kind-qualified inventories with face counts and digests.
  Exported OBJ declarations include the build and a named `STANDARD` edge entry,
  ready for boundary marking; rebuilds preserve named termination and base settings.

- OBJ inventory guidance names the required build and named trailing-edge and
  base-region declarations, including the explicit no-edge form.

- `geometry mark-boundaries` prints readable entry, group, termination, base-region,
  merge and output-file lines after read-back; the JSON record retains its mapping.

- Planning refuses a probe entry whose rotor frame is absent from its row,
  naming the frame and row before any run.

- `pyfs-matrix plan` names the selected boundaries inventory once per row
  in its command-line output, including supported fallback filenames.

## [0.45.1] - 2026-10-25

### Added

- Optional `[exports] debug_fsm = true` saves `<point>_debug.fsm` before
  output setup, once at an unsteady export window's start or just after
  the solve otherwise. Quasi-steady wheels save one `_c<k>_debug.fsm` per clocking.
- Rotor `axis = { shaft, vector_wrt_global }` declarations and `<ALIAS>_BMRP`,
  a frame at every rotor hub with global body axes.

### Changed

- Bare rotor-axis vectors are refused with the explicit table translation,
  because a vector alone does not name the rotor-frame shaft axis.
- Probe `kind` values are `default` and `instantaneous`. Omitting `kind` now
  samples once after the march on unsteady rows. Migration: set
  `kind = "instantaneous"` to retain per-step fluid-plot histories. Both values
  keep the existing probe-point behavior on steady and quasi-steady rotor rows.

### Deprecated

- Probe kinds `normal` and `unsteady` remain accepted as aliases for `default`
  and `instantaneous`, respectively, with one warning per entry. Records use
  the canonical values.

### Fixed

- Probe import planning records each set's offsets as it appends the set,
  avoiding coordinate searches on large surveys. Distinct declarations with
  equal coordinates retain their own probe IDs.
- Rotor frames keep the user's axis labels again (0.42.0 to 0.45.0 put the
  shaft on SMRP Z for a non-native blade datum or a vector axis, moving probe
  coordinates).
- Unsteady far-field window actions import only the sets needed by averaging
  entries. Final-only sets join them after the march in a separate import.
  Shared sets are imported once, and layout records identify their exports.
- Mixed probe kinds on an unsteady row retain their fluid histories and their
  last-step probe table separately. Last-step declarations share one analysis
  import with the final-only far-field sets.

## [0.45.0] - 2026-10-24

### Removed

- `polar_row` no longer defaults to zero sideslip; pass `beta_deg` explicitly.
- `unsteady_samples` is no longer public; read far-field per-step surveys through post.

### Changed

- The far-field inputs of `plan.json` and the run record carry each input's `variant`
  beside its `entry`.
- A far-field entry refused for its lattice or plane keys lists every cause, each by the
  key it names.

### Fixed

- Campaign plan summaries name each far-field entry and variant, including the
  power entry requesting balances, instead of internal analysis identifiers.
- Far-field plane spacing refusals point to the `[[farfields]]` plane entry.
- Far-field station-count warnings name the requesting `[[farfields]]` sections entry.
- The inside-body far-field refusal directs geometry corrections to `[[farfields]]`.
- Duplicate far-field balances are refused using the entry's `balances` key.
- The sections refusal on a quasi-steady rotor row explains both supported remedies.
- Far-field lattice validation names the entry and offending key; unknown balances
  are refused at `balances`.
- Far-field `last_revs` validation follows the row's named `CLOCK_MOTION`,
  matching export scheduling on rows with multiple rotor speeds.
- Far-field continuation exports use the local march counter and retain the
  restart offset, so the final averaging window is exported at reachable steps.
- A corrupt snapshot outside the averaging window is ignored. A corrupt
  snapshot inside it suppresses the average while preserving the valid final instant.
- Far-field entry-name uniqueness is checked after Python model normalization,
  including model objects mixed with dictionaries.
- Averaged far-field `SPURIOUS_COUNTS` refuses a partial-configuration force
  history even when its user-defined plot group is named `MRP_TOTAL`.
- A far-field window containing a readable snapshot with missing plane or
  lattice points no longer writes a partial average. The valid final instant
  and the named missing-set outcome are retained.
- Missing far-field point sets retain their named plane or lattice skip in the
  product manifest, including when that set is the entry's only analysis.

### Added

- Regression coverage confirms that the 648-point lattice with radius 8,
  stations [-2, 4, 8], eight radial rings and 24 azimuths remains readable at
  four significant digits under the corrected printed-precision guard.

- Every far-field entry accepts `export_type`: `default` and `last_step` read
  only the last unsteady step; `avg_window` exports and averages the final
  window, independently of other export thresholds. Planes and lattices always
  use dedicated conventional probe exports: `<point>_farfield_survey.txt` and
  `<point>_farfield_survey_iteration=<step>.txt` for window snapshots.
  Manifests record each entry's policy and the survey input filenames.
- Per-entry `last_revs` or `last_steps` selects the far-field averaging window
  without changing instant products; manifests state each entry's window source.
- Trefftz D (`variant = "power"`) writes lattice power channels on rotor and
  power-off rows, with optional balance ledgers. Efficiency is `NA` at nonpositive
  useful propulsive power. These channels were the rotor reading of C in 0.44.0.

### Changed

- Far-field validation refuses distinct entry names that sanitize to the same
  filename ignoring case (for example `near` and `NEAR`), naming both entries and
  the shared spelling before products are written. Accepted filenames keep each entry's case.
  Python iterators and decoded byte-string names receive the same validation.

- The Trefftz C lift warning uses an absolute difference of 1e-3 when the
  near-field lift magnitude is below 1e-3, avoiding ratios of round-off values.

- Averaged far-field `SPURIOUS_COUNTS` now uses the near-field force history
  over the same steps as the far-field flux. Missing history produces `NA`
  with a named skip; instant ledger values retain the final loads comparison.

- Validated `EXPORT_BL_VELOCITY_PROFILE` emission is refused on FlightStream
  26.125, citing its recorded modal interruption in
  `CMP-26125_2026-10-16_bl-profile`. Use `raw()` only for an explicitly
  supervised interactive script, or use the integrated viscous drag.
- Trefftz B, C and D identify whole-flow rows with `FAMILY = net`. B's spanwise
  file and manifest key use `_trefftz_net_<entry>.csv` (default entry `wake`),
  preserving separate files for multiple B entries. A keeps its family
  rows and `TOTAL`. Super-file columns include each entry's name, for example
  `CL_T_A_wing` and `CDI_T_C_plane`, so repeated variants retain separate cells.
- Trefftz A accepts unsteady lifting-surface traces, including nonrotor families
  on rotor rows. Rotor-owned families are refused. Available per-step sectional
  exports supply the average; absent exports produce a named skip. In 0.44.0,
  A was limited to steady rows that turned no rotor.
- Trefftz C uses the whole-configuration plane on rotor rows as well as wing
  rows. Quasi-steady rotor rows refuse C and name `power` instead.
- Far-field requests use `[[farfields]]`, one named entry per analysis. Each
  variant accepts only the keys it reads; family selection belongs to sections
  alone. The retired `[farfield]` table is refused with replacement entries.
  Far-field Trefftz and ledger tables carry `ENTRY` immediately after `POL`.
- Release tools reach the sdist through MANIFEST.in and are no longer installed
  with the package (RV2-03).

### Fixed

- Power entries with an unstated `lateral_radius` use `max(2.5, r_outer)`;
  an explicitly smaller cylinder remains refused with a remedy.
- Ambiguous far-field lattice refusals name the required native spacing and
  the lattice keys that can change it, retaining the precision guard.
- Trefftz C accepts tilted planes within their exported coordinate precision,
  while still refusing probes that do not match the laid plane.
- An exploratory `[noise]` post writes `noise_report.json` with an `empty`
  outcome even when its simulations yield neither products nor skips (RXR-04).

## [0.44.0] - 2026-10-23

### Changed

- Result and campaign tables hold named NumPy columns; pandas is the optional
  `[pandas]` extra, used by `Table.to_pandas()`. CSV products retain their bytes
  and the writer functions retain their `Path` returns (PFS-2023.02).
- Probe sample Mach is `MACH_LOCAL` in steady and unsteady probe tables;
  condition Mach remains `MACH`, removing ambiguous duplicate headers (F-783).
- The setup key `mark_wake_termination_nodes = true` is refused, because it selects no node.
  migration: name the nodes in a `[wake_termination] file` (PFS-2149).

### Added

- The QA catalog includes an offline-tested `CAD_CREATE_AUTO_CROSS_SECTIONS` probe for
  26.124 and 26.125, checking nine saved curves against an empty before-state and control.
  Licensed validation and the `remesh_from_sections` evidence gate remain pending (PFS-2157).
- `pyfs-workspace geometry trailing-edge --from-nodes nodes.txt --out wing.te.txt`
  writes ordered neighbouring-node midpoints from an ANSA SET export without a mesh or solver.
  It preserves the coordinate unit and refuses malformed rows with their file and line (PFS-2156).
- Opt-in exploratory loading noise now includes blade-passage harmonic/Gutin
  tables and optional reference-signal comparisons. `pyfs-matrix noise` rebuilds
  selected simulations and lists noise products and skips (PFS-2155).
- `pyfs-workspace fsi campbell` writes structural Campbell frequencies, Southwell
  fits and a provenance/crossing report from an FSI input (PFS-2154).
- Raw-mesh `[trailing_edges] files` imports ordered files with separate types,
  checks every logged count and verifies their union in the saved simulation.
  Plans state that successive imports remain unmeasured (PFS-2149.01).
- Explicit `[wake_termination] file` matches chosen mesh vertices. Planning
  refuses `MARK_WAKE_TERMINATION_NODES` until the selected build has verified
  probe evidence (PFS-2149.01).
- Setup `trailing_edge_types` accepts `RELAXED`, checked against the selected
  build's command record (PFS-2149).
- Assessment warns when declared outputs are absent and it falls back to the
  whole selected output folder, naming the affected point and declarations (F-600).
- `post --check-frozen` and `collect --check-frozen` help now name the reference
  area/length mismatch policy, also stated in the post-processing definitions
  (PFS-2109.001).
- Runs compare resolved per-simulation builds and acceptance with their plan;
  equivalent defaults from different sources are accepted. Replan older receipts
  that lack this effective contract (C-S13-019).
- Grouped execution refuses unrecognised paths inside its staging root instead
  of delegating them to the real executor. Simulation folder readers share the
  workspace naming rule (PFS-2126.030).
- Release builds scan both built archives for forbidden identifiers before
  upload, with the scanner and its policy shipped as support files (X-F-0265).
- Export collection and loads-table documentation cite the measured solver
  evidence for wake companions and last-timestep loads (RB5-19).
- Staged external FSI provenance records portable file names and content digests,
  while live source validation retains original locations (X-F-1364).
- Base-region follow-up operations accept the boundary name used by an earlier
  create or named declaration, resolving its region index at build time (PFS-2122.002).
- `refine` reports its progress while it runs: one line per stage and per family (read, layout,
  grid, remesh, write, audit) on stderr, as `[refine HH:MM:SS +N.N s] <stage>`, so a long refinement
  shows it is moving; `--log-level quiet` hides them. In Python, `refine_mesh(..., progress=callable)`
  receives the same lines and stays silent without one.
- `refine` keeps every grid family a grid when grids share nodes (PFS-2151). Grid families of
  quadrilaterals that touch (sheets and multiblock families, a stabilizer, its centre strip and
  its junction strips, say) are resampled together as one layout: each curve two of them share is
  resampled once, both hold the same nodes on it, and each family keeps its own faces, orientation
  and face order. Before, only the first of them in the file's family order stayed a grid and the
  others were remeshed, or refused under `method = "grid"`. A curve whose two families' factors
  give it different interval counts is refused naming both families, the curve and both counts.
  `refine.json` names under `grouped_with` the families a grid was resampled with. A tube, a
  family with triangles, or a grid with `keep_first_row` joins no layout and keeps the earlier
  rule. migration: a level from a source whose grids share nodes now holds those families as
  grids instead of remeshed ones; state factors that agree on the shared curves.
- `--chordwise` and `--spanwise` (and the `chordwise` and `spanwise` keys) apply to a multiblock
  family, alone or in such a layout (PFS-2150). Each patch side is chordwise or spanwise by its
  direction against the family's trailing edge (within 45 degrees of it: spanwise), so a junction
  strip can be coarsened chordwise only. A family without a trailing edge, or a patch whose two
  directions cannot be told apart, is refused naming it; `factor` alone still applies to both.
  The exact 45-degree boundary counts as spanwise (absolute cosine tolerance 1e-14, PFS-2153).


### Fixed

- Surface deletion keeps original survivor IDs in section selections, additional
  post extraction, isolated-rotor checks and 26.125 trailing-edge detection (RV2-02).
- History and diff retain readable records and aliases when another manifest row is malformed (RV1-02).
- Table CSV writing retains every numeric column when sanitized headings coincide (RV1-01).
- Custom recipes without a registered workflow again record no reduction windows
  (PFS-2124.020). Registered run types retain consistent workflow selection.
- Unsteady histories require the observed trailing row commas, closing rule and
  software footer; reconstruction cross-checks the requested build (PFS-2130.049).
- Missing recorded attitude leaves shaft angle and ETAW unavailable and refuses
  unsteady axis coefficients; MADV retains its zero-angle exception (RB6-07).
- Mesh-based reduced-frequency and inflow-harmonic summaries weight each radial
  band by its full width, including root and tip. `blade_stations` now returns
  radii, chords and band widths; nodal section strips retain their rule (PFS-2124.016).
  migration: unpack three values from `blade_stations`, `radii, chords, widths = ...`.
- Plans warn which coefficient products dimensional load units omit; post keeps
  independent plots, probes and sectional products (PFS-2130.039).
- Execution and Excel sync share matrix comment and separator rules and accept
  an optional UTF-8 BOM while refusing invalid UTF-8 (PFS-2124.050).
- In-place matrix POL and artifact-code rewrites publish by atomic replacement,
  preserving the original when replacement fails (PFS-2119.015).
- Permuted body-axis declarations refuse with RPT-052/RPT-060 evidence limits;
  the supported rate mapping is roll=X, pitch=Y, yaw=Z (PFS-2126.043).
- MRP sectional radii subtract the hub relative to the recorded moment point, in steady
  and unsteady sectional harmonics; historical wheel records without that origin report
  unavailable radii (F-127).
- Unreadable saved-action metadata warns by file and row without being treated
  as known saved actions that block grouping (PFS-2119.012).
- The off-body streamline deletion probe keeps an empty export inconclusive
  without before-deletion evidence, rather than marking the effect verified (F-543).
- Per-blade documentation distinguishes the retained public passage-window
  helper from the campaign product's shared averaging window (F-073).
- Run-alias documentation states the retained recorded-first ordinal order
  rather than promising plan order alone (C-SRS-S11-064).
- Additional post accepts `--hpc NAME` to select among workspace profiles and
  refuses the flag without `--additional-pproc` (PFS-2119.067).
- Setup snapshot documentation distinguishes unemitted documented defaults
  from the effective state of a loaded simulation (C-SRS-S07-001, C-S13-021).
- HPC profiles refuse unknown descriptor keys, including the unused `template`
  key; scheduler-specific names remain valid under `descriptor.fields` (F-1526).
- CLI and ledger status filters share the workspace status-word validator (RB5-41).
- Excel preview documentation states that invalid directions preserve the prior
  batch and older-version batches are refused without replacement (RB5-50).
- The timestep-series reader documents its retained moving-point refusal and
  stationary-coordinate scope (RB5-30).
- Probe-table documentation states the retained REFERENCE-frame design and
  the outstanding licensed placement measurement (RB3-04).
- RPT-082 dates its 2026-10-21 custom-inflow supplement explicitly (RB5-16).
- Flight-condition documentation identifies external licensed evidence citations
  as private release records rather than public reports (RB4-28).
- Per-revolution means and unsteady sectional harmonics skip fractional clocks
  by name with their remainder, instead of silently rounding the period (PFS-2124.058).
  Integral clocks retain their products despite floating-point error within two ULPs.
- In-row geometry migration warnings state that the route still runs, instead
  of claiming a refusal since 0.41.0 (X-F-0188).
- Separation studies s950-s952 now select Body, and s948 compares with the
  Valarezo-enabled s933 baseline (PFS-2119.060).
- Surface deletion preserves survivor IDs, as measured by the PFS-2119.016
  licensed probe. Later boundary selections no longer shift to another surface (RB7-35).
- Phase-locked averaging depths below one revolution are refused when reading
  the pproc configuration, before a run can plan an unusable reduction (PFS-2130.026).
- Far-field products refuse steady probe velocities from non-metre simulations
  by name until their velocity units have measured conversion evidence (F-122).
- Far-field mass, symmetry, and energy ledger columns retain six significant
  digits when five decimal places would round small nonzero results to zero (X-F-0340).
- Section azimuths carry the recorded full rotor blade count through post-processing;
  a periodic sector no longer spaces its blades as if it were the full rotor (RB6-10).
- Quasi-steady noise fits identify the sample and whether its azimuth or value
  is non-finite (RB6-12).
- Superfile completeness checks refuse conflicting copies of a matrix instead of
  silently omitting its fields from the audit (RB3-12).
- Section integration retains raw loads and names the refusal when mesh length
  units are absent, instead of silently interpreting lengths as metres (RB3-11).
- Missing section frames are named as missing layout metadata in reduced-frequency
  diagnostics instead of being described as frame `None` (RB3-07).
- Time-averaging evidence notes link committed transcriptions and state the measured
  timeout bound without claiming an infinite hang (RB2-04, RED2-V1).
- Boundary declaration docs and range refusals explain mapping maxima and additive counts (PFS-2124.047).
- Multiplied-sweep refusals recommend the documented `ROTATE` and `ANGLE` form (RB4-18).
- History and diff accept run aliases; history, diff and log print aliases beside
  recorded run IDs (PFS-2130.050).
- A gained-token probe with no before-dump stays inconclusive instead of verified (RB4-16).
- `apply_reanalysis` documents its build-registration and evidence-location refusals (RB4-24).
- Read-only rebuild collection refuses grouped preparation and extraction completion
  through its write policy before they can change source files (PFS-2124.045).
- Workflow decisions use the declared run type consistently, including reduction
  windows for Python cases that state only `matrix_workflow` (PFS-2124.020).
- The missing custom-flag command diagnostic gives a supported command example (RB6-11).
- Invalid `RPM_SIGN` values beside a rotor block name the allowed values before
  checking agreement with the block (RB6-09).
- Non-finite coordinate-frame diagnostics name the offending axis (P0-A1).
- Geometry input-change refusals explain that hashes compare raw bytes, including line
  endings (X-F-0423).
- Post compaction records links as `.LINK.txt` notes without following their targets, and
  refuses a collision with an existing note name before removing the source (RB4-29).
- Point queries use the shared link guard, including on Python 3.11 (RB5-33).
- Deletion records use a unique call ID even within one clock tick, preserving archive ordering
  by the existing timestamp (RB5-26).
- Refinement sidecar rewrites escape DEL with the shared TOML writer (RB5-46).
- Naming refusals identify control characters among nonportable filename characters (RB5-27).
- HPC job-end glob refusals explain that paths must be relative to the job folder (RB5-24).
- Excel batch apply uses the shared token validation and recovery diagnostic (RB5-23).
- Documentation now states the manifest writer's lock lifetime, FSI flap softening and
  load-rotation conventions, sidecar refusal behavior, and partial storage application.
  OBJ and profile descriptions no longer make uncited solver claims.
- Thin-blade chord detection bounds temporary distance arrays for dense sections (RB4-30).
- Thin-blade extraction preserves `#` and repeated spaces in OBJ object names (RB5-25).
- External FSI call records retain loads-file presence at call start even when the
  structural program removes the file (RB4-23).
- External FSI steps refuse input/output filename collisions before removing stale outputs
  or running the program (RB4-21).
- `delete-sims` refuses a non-object `products.json` with `StorageError` before deletion
  and names the manifest and recovery route (RB5-43).
- Query problem filters retain failed outcomes recorded as a list (RB5-35).
- FSI records applied-twist lag verdicts in the run folder as well as the logger (RB4-15).
- Refined-level selection tags now include the body axis and origin in
  `canonical_selection`. A changed axis or origin therefore gives a different
  summary tag and level folder. migration: rerunning an existing refinement
  may create a new level folder; regenerate dependent paths and products.
- The unsteady polar's super content records `SET_SOLVER_UNSTEADY` with the
  row's own `time_iterations` and `delta_time`, marked explicit and emitted.
  Earlier releases wrote `NA` with unknown provenance and a null value.
  Existing products retain their recorded content; regenerating them records
  the row's settings.
- The boundaries file of a refined level states the level's own `mesh_faces`, `boundary_faces`
  and `mesh_sha256`, counted in and taken from the level's OBJ (after any `[components]` merge),
  where it copied the source's, and its header comment names the level OBJ's sha256; the source's
  digest appears nowhere in it. A source boundaries file without these keys gives a level file
  without them.
- `refine` no longer refuses a multiblock family when a patch side has too few intervals for its
  factor (the message said the side "would be left with none", while the resampling keeps at least
  one). Such a side is kept with `max(1, round(f m))` intervals, the rest of the family is resampled,
  and a warning and `kept_sides` in `refine.json` name each kept side and where its patch lies.

## [0.43.0] - 2026-10-22

### Added

- `op = "remesh_from_sections"` in the `[[operations]]` of a geometry instruction rebuilds a
  body from its own cross-sections: the solver cuts the named surface into `count` sections
  along `axis` and lofts them as a CCS `wing` or `fuselage` into the new surface `name`, beside
  the source. The cutter is evidence-gated: `pyfs-workspace geometry build --apply` runs it only
  on a build where a licensed probe verified it; the preview shows the script.
- Each release has its own documentation edition, `pyflightstream-docs-<version>.zip`, built
  by the release workflow from the tag's sources to be read from a folder without a server:
  open its `index.html`. The requirements, code and execution views work there; search does
  not, since it needs a server. The site serves each release that carries its zip under
  `/<version>/` beside the current build, with the theme's version selector; an address of
  the earlier unversioned site opens the same page of the current build, and a page of an
  older edition says which edition it is.
- `pyfs-workspace excel create|preview|apply|cancel|check` runs the matrix workbook
  commands, with `--workspace` defaulting to the current directory;
  `python -m pyflightstream.workspace.excel` is the same command.
- `plan.json` records each solver executable a matrix plan measured with its SHA-256
  (`instrument`) and the SHA-256 of every geometry file a row opens (`inputs_sha256`);
  `pyfs-matrix run` refuses a plan whose executable or geometry changed since, or a
  `--fs-exe` other than the planned one.
- A CCS wing's sidecar declares morphing surfaces in `[[import.ccs.morphing_surfaces]]`, and
  a matrix row deflects one with `MORPHING` and `MORPHING_ANGLE`
  (`NEW_CCS_WING_MORPHING_SURFACE`), without regenerating the CCS file.
- `write_polar_table` takes optional keyword-only `conditions`, which add `VINF`, `ALT` and
  `J` per row; a call without them writes the same bytes as before.
- `products.json` lists each polar's resolved equations under `polars/<file>#equations`, with
  `resolved_columns`.
- A reduction states the steps it averaged and how many: `FrameAverage.source_window`, and
  the bounds and sample count in the written reductions. A `FrameAverage` built by hand
  without them leaves the bounds blank.
- `mass_closure` reports `absolute_spread` and `status`; `MissingExtraError` carries
  `purpose`; `refuse_empty_selections` takes `rules=`; query rows of a continuation carry
  `run_id_alias`; ledger queries return the readable rows beside a corrupt one, with a
  diagnostic per row.
- The command database states the documented default of `SET_AEROELASTIC_CONVERGENCE_THRESHOLD`,
  0.001, and the 26.125 default of `SET_JET_WAKE_DECAY_NORMALIZED_LENGTH`, 10 jet diameters
  where the earlier editions document 100, each with its manual page. A default describes the
  solver; it never inserts an omitted argument.
- `pyfs-fsi` writes `fsi_convergence_verdicts.log` in the run folder, and the external step
  record carries `loads_file_present`. An external call that finds no loads file in the point
  folder fails before the program runs.
- A row that states no `ALPHA` or `BETA` flies that angle at 0.0 and says so: the plan summary
  shows `ALPHA = 0.0 (default)`, and the run record lists the angles in `angles_not_stated`.
- `[products] trimmed_polar = true` on a pproc artifact writes, beside every polar table,
  `<polar stem>_trim.csv`: the polar's row at zero pitching moment (`CMB25`), interpolated
  between the two points that bracket it and never extrapolated. A polar whose sampled
  moments do not change sign, or change sign more than once, is named under `skipped`.
  `pyflightstream.post.write_trimmed_polar` writes the same file from any polar table.
- A `[refinement]` table on a pproc artifact declares a three-level refinement study (mesh
  levels or time steps, finest first); the post writes `polars/GCI-P<finest>_g<group>.csv`
  with the observed order, the Richardson extrapolation, the grid convergence index and the
  numerical uncertainty of every coefficient of every point. `pyflightstream.post.polar.grid_convergence`
  computes one estimate.
- `pyfs-workspace` commands take `--log-level` and `--verbose`, as `pyfs-matrix` does; a level
  typed there wins over the `[log] console` of `pyfs.local.toml` and `pyfs.toml`. The geometry
  verbs `refine`, `audit`, `inventory` and `degenerate` take them too, and so do their
  `pyfs-matrix` twins, whose options they keep exactly.

### Changed

- FR-2115 now states the retained opt-in exploratory loading-noise post products;
  these products remain labelled not validated (F-485).

- Bare `mark_wake_termination_nodes = true` is refused because it selects no
  nodes. Use the geometry sidecar's `[wake_termination] file` route (PFS-2149).
- A run matrix whose header holds a column the layout does not know is refused naming that
  column and the closest known column.
- The install command a missing optional extra names is quoted,
  `pip install "pyflightstream[<extra>]"`, so a shell that expands brackets runs it as typed.
- `pyfs-qa probe` records a command `unprobed` with reason `licence-denied` when the solver
  raises its licence error dialog, and keeps the dialog's lines in the result's `log_errors`;
  before, that refusal stopped the probe at the baseline or read as a prelude failure.
- `pyfs-qa apply-compat` keeps, in the note of a command database row whose
  status a newer report changes, the outcome and the report it replaced
  (`This verdict supersedes <status> (<report>).`).
- In the super file, a solver flag whose documented default the script never emitted reads
  `<value> (default)` in its column, never as a value the run set.
- Every run record states `processor_count`, the processors the solver was given (the row's
  `NCPUS`, else the setup's thread count), and `machine`, a description of the machine it ran
  on without its name (`pyflightstream.workspace.naming.machine_description`); a submitted run
  and a rebuilt record state no machine.
- An unstated `ALPHA` or `BETA` is 0.0 in every product that reads the angle: the rotor table's
  shaft angle and `ETAW` and the axis coefficients of the unsteady polar are computed at it, and a
  warning or a note names the rows that took the default. Only an angle that is stated and is
  not a number reads `NA`.
- `pyfs-qa physics` runs the physics cases the selected build supports and reports each case it
  cannot run as INAPPLICABLE with its reason; the Markdown report summary states how many cases
  ran and how many were left out (`PhysicsRun.ran_count`, `PhysicsRun.inapplicable_count`).
- A grouped job that runs on this machine and states no `WALLTIME` and no `timeout_s` takes the
  HPC profile's `max_walltime` with a warning; the plan refuses it, naming `WALLTIME` and
  `timeout_s`, when the profile has none. It is never unbounded.
- An unsteady averaging window longer than the run is still cut to the whole run, and the
  window record now carries the span the row asked for (`ExportWindow.clipped_from_steps`).
- The public writers of `pyflightstream.post` that lacked it take `overwrite` (`True` by default,
  as they always replaced a file); `overwrite=False` refuses an existing file with
  `ProductExistsError`, and a writer of several files that meets one already there leaves
  none of the files of that call. The campaign writer is unchanged.
- A `ROTOR_AXIS` cell that disagrees with the axis of the single rotor block, and a `VELOCITY`
  cell that contradicts the velocity the row already resolves, are refused before any script is
  written, naming the cell and the resolved value. The `VELOCITY` case was a warning.
- A `--matrix` value loses only its final extension: `wing.v2.fs` and `wing.v2.toml` name the
  matrix `wing.v2`, and a bare `wing.v2` is no longer cut to `wing`.
- `HpcProfile.defaults` is removed. A profile that still carries a `[defaults]` block loads with
  a warning that the block is ignored.
- Only `c<digits>.toml` is a cost file: any other `c*.toml` in `inputs/costs/` is refused,
  naming the file and the pattern. A name given to `select_cost_file` loses only a final `.toml`.
- The wake-edge type has no default: a `[trailing_edges]` table with `file` and no `type`, and
  a `WakeEdgeImport` without `edge_type`, are refused naming VORTEX_SHEDDING and STANDARD.
  Sidecars written by the geometry converter now carry `type = "STANDARD"`.
- The refusal of an artifact id with a space, a bracket or another character outside letters,
  digits, `.`, `_` and `-` names the character and suggests the renamed id.
- `pyfs-matrix mark-converged` without `--apply` exits 2 when its preview holds a refused
  point, as `--apply` does; a preview without refusals still exits 0.
- Altitude and compatibility reports state that they analyse retained evidence, not probe
  harness output. The loft geometry digest printed in compatibility reports is now a SHA-256
  prefix, so digests in reports written before this change are not comparable.
- The `pyfs-matrix` install check is documented as `--help`, and the guide and documentation
  pages state what the code does.
- `pyflightstream.testing.assert_records_close` counts a NaN on either side, both sides
  included, as a violation, as its rule `|a - e| <= atol + rtol * |e|` reads: a golden that
  holds NaN no longer passes.
- The QA `--timeout` option keeps its behaviour, and its help states the limit each solved
  probe keeps: 180 s for a solving probe of the gap catalog, 240 s for a solving probe that
  carries it, and 60 s for the hang guards of build 26.125.
- FSI node and displacement inputs refuse what they would misread: non-finite values, a node
  clearance that rounds away and a path-like external manifest name. NACA names are four
  digits. The displacement reader accepts a byte-order mark and returns an empty `(0, 3)`
  array for an empty file.
- Probe controls capture the before state reliably and export each loft immediately before
  removing it. Applied-twist convergence, revolution history validation and the provenance of
  the actual external call are checked, and a failed UTF-8 call is archived.
- The withheld executable identity names the build the binary printed.
- A rotor whose recorded steps per revolution is infinite is a named skip of the harmonics
  product instead of aborting the point, and `last_complete_revolution` refuses a clock that is
  not finite with `ProductError`.
- Thin blade: unused vertices of the implicit group are ignored, an offset that leaves no
  section is refused, the chord ends are the exact farthest pair and OBJ vertices keep full
  precision. `torsion_constant` accepts numpy integers.
- Simulation archives record a file link as `<name>.LINK.txt` and never store the bytes it
  points at. A cloud-backed placeholder is not a link.
- `history` reports one corrupt archive as one identified row and no longer hides the readable
  records. Actuator profiles serialise the provenance record before the profile is written,
  the last station is the tip and a product key with parent segments is not read. A cost file
  flag multiplier must be positive.
- `pyflightstream.post.qsteady.clockings_of` and `mean_clocking_surfaces` raise `ProductError`
  naming the clocking and the reason when a clocking cannot be read, instead of returning the
  reason as a string in place of the result. Migration: catch `ProductError` where the code
  tested the result with `isinstance(result, str)`.
- The per-point quasi-steady validity file is written only for a point whose loads export is
  on disk, and a file already there is replaced only by a post called with `overwrite=True`
  (which `pyfs-matrix post` passes, archiving the old file with `--archive`); otherwise it is
  left in place and the point is named under `skipped`.
- An unexpected failure in one post product (an error that is not a package refusal) costs
  only that product: it is named under `skipped` with its type and message, and the
  independent products of the simulation and of its points are still written and indexed,
  instead of the failure ending the whole post.
- The rotor-coefficients definition of a static point now states what the rotor table
  does: coefficients are taken back to loads with the reference dynamic pressure
  `rho VREF^2 / 2`, so a static point with a positive `VREF` has `CT`, `CQ` and `CP`, and
  only a zero or unstated `VREF` reads `NA`; `VREF` also sets the Reynolds number in hover.
- The `--cost` table of `pyfs-matrix plan` never shortens a run id: its point column widens
  to the longest id, so two points whose ids differ only in the simulation part no longer
  print alike.
- A grouped job run with `--local` and no `WALLTIME` is limited by the solver `timeout_s` of
  its cases (the largest of them for each of its points) instead of running with no limit,
  and the grouped plan states the limit of every local job without a walltime. With no
  `timeout_s` either, it takes the profile's `max_walltime`, or is refused before it starts.
- `WorkflowConventions(animation_folder=...)` stays accepted and warns that it has no
  effect: no workflow writes animation frames into it.
- The probe positions file a run writes (`sims/<sim>/profiles/<sim>_probe_points.csv`) starts
  with the line `# pyflightstream probe positions`, and the run replaces only a file that
  starts with it: a file of your own with the same name and header is refused instead of
  overwritten. A file in the earlier layout (header first) is replaced once with a warning.
- On build 26.123, `TRAILING_EDGES_IMPORT` is refused as removed, citing the page of the
  26.123 edition that stops printing it, and names `IMPORT_WAKE_EDGES_FROM_FILE`, instead of
  being refused as a command with no evidence.
- On build 26.121, `SET_MOTION_START_TIME` is emitted as the edition documents it; it was
  refused as broken on a probe abort whose cause was the probe's own rotary motion.
- The `FRAME` column of the normal-probe table and the coordinates of a steady or normal probe
  export read `REFERENCE` (they read `MRP`); an unsteady history keeps the frame it recorded.
- A sections table whose frame the post cannot place (a setup frame, or a layout that names
  none) writes `K_1P` and the load shares as `NA`, with one warning in `post.log` per distinct
  reason, instead of a `K_1P` computed from `Offset`.
- An unsteady polar whose averaging window holds a gap or a repeated step is not written: it is
  a named skip, and `STEPS` of the unsteady polar keeps the declared span.
- The retabled surface and force CSV exports open with `POL` and the condition and reference
  columns; the native numeric cells are unchanged. A pproc with `polars = false` no longer
  writes the unsteady polar. The unsteady polar always writes its `reduction` and
  `reduction_window` cells, and the inflow harmonics table is always as wide as its shares.
- Equations whose frame is stated no longer fall back to an unqualified column, and the
  native setup coefficient fallback is removed.
- `context_row` no longer copies an absolute Reynolds number into `RE`: state `RE` in
  millions.
- A historical super file's `RPM` is the recorded rotor speed, ahead of the current matrix
  declaration; an exact rotor alias wins over a case-folded diameter match; signed radii are
  ordered by distance before strip weighting, which changes the affected reduced-frequency
  means; inflow samples at a negative speed advance in the negative rotation sense.
- A long joined distribution name uses a bounded index and a digest; the full selection stays
  in the manifest, and short names do not change.
- Fields a run record never recorded (`probe_field_layout`, `surface_probe_layout`,
  `frame_motions`, `custom_field_coverage`, `freestream_units`) are omitted from the record
  instead of written as `null`.
- `refine` no longer validates the factors of a `[families.<name>]` table the selection does
  not reach. The automatic level tag of a body with `axis` or `origin`, and of a grid with an
  `elements` key, changes, so such a level is written under a new folder name.
- A sheet is recovered as a grid only with a trailing edge, the grid line that fixes chordwise
  index 0: under `method = "auto"` a sheet with no trailing-edge vertex is remeshed, and under
  `method = "grid"` it is refused naming the reason. The audit's G4 fails when two
  trailing-edge points lie on one mesh edge (`points_sharing_an_edge`), `refine` and
  `audit-mesh` refuse a missing or non-file mesh in the same words, a trailing-edge points
  file whose first row is not a length unit is refused before any point is read, a boundaries
  file with `[trailing_edges] none = true` keeps a stale `<stem>.te.txt` from being read, and
  `MeshAudit.write_csv` refuses to write over a file the audit read.
- The plan's run-length line says that it is the nominal helical travel, not a measured wake
  length, and the quasi-steady plan warns separately when `k_eff` is exceeded.
- `pproc warning` totals on the terminal are one line per category, family and shape; the
  manifest's far-field entry names its inputs by export file and gains `reduced_from`.
- `collect` reports a sweep job holding a refused point as `FAILED`, `classify_executable`
  returns `UNKNOWN` when the printed build matches and the bytes differ from the recorded
  digest, and `cross_check_version` warns for 26.12 against 26.125.
- `manual_editions()` returns a read-only mapping, `resolve()` strips surrounding blanks, and
  a version identifier with a Unicode digit or a trailing newline is refused.
- Caller errors of `pyflightstream.post.unsteady` and of the settings table raise
  `ProductError` instead of `MalformedOutputError`, and `write_disc_map` needs `windows=` for
  `sample_column = "STEP"`.
- Disc map file names lose the leading and trailing dots and underscores of a rotor alias, and
  an acoustic observer's file name keeps its dots.
- The super file's release tag separates the three version numbers with hyphens when the
  major or the patch has more than one digit; an infinite cell of the super file is empty, as
  a NaN is. The quasi-steady `RPM_CLOCK` is stated where `J` is unknown, and a missing surface
  component of a quasi-steady point is a named refusal instead of 0.0.
- The definitions pages define the trimmed polar, the refinement-study uncertainty, the `STEPS`
  of every point table (the frames that entered the average), the clock the reductions read,
  the tables that open without `POL`, `BIN_OFFSET_BINS` and the settings table's kind columns;
  a sheet's need for a trailing edge is in the mesh guide.

### Removed

- Positional arguments after the primary input of `airfoil_section_contour`,
  `solid_section_properties` and `blade_properties_from_sections`, deprecated in 0.42.0;
  pass them as keyword arguments. `FsiArgumentError`, which only that positional form
  raised, goes with it; a positional call raises `TypeError`, its base.
- The positional ids of `pyfs-matrix delete-sims`, deprecated in 0.42.0; `--sims ID [ID ...]`
  is now required.


### Fixed

- An export found for a row that states no `BETA` (or no `ALPHA`) is its point only at 0.0,
  the angle the row is flown at: an export at another sideslip is refused when it is
  collected, as it already was for a row that states the angle.
- The refusal of an angle of attack or sideslip under `SYMMETRY PERIODIC` stays and states why:
  on 26.124 and 26.125 the solver solves an angle of attack there and silently resets a
  sideslip to 0.
- The `DELETE_ACOUSTIC_OBSERVER` probe of `pyfs-qa` requires the second observer to be the one
  left after deleting index 1, so deleting the wrong observer no longer reads as a deletion.
- The `SET_INVISCID_LOADS` probe of `pyfs-qa` judges the viscous drag column (field 6, named
  `CDo` on 26.124 and `CDv` on 26.125) only once the sheet header names it, so a sheet whose
  sixth column is another quantity is no longer verified or broken by it.
- The `DELETE_VOLUME_SECTION` probe of `pyfs-qa` exports the survivor at its new index 1 and
  identifies it by its offset, where it exported index 2, which the solver refuses after a
  deletion and which aborted the probe script.
- The wake-termination detection emits `AUTO_DETECT_WAKE_TERMINATION_NODES` on build 26.125 as
  on the other builds: both builds then give the same lift, where the by-surface `-1` form
  marked no node and lowered the 26.125 lift by about 5 percent. The command database carries a
  26.125 row for it.
- `read_timestep_series` numbers its frames from solver step 1 (the step axis is 1 plus the
  frame index times the frequency), as the solver writes animation frames: the first frame is
  step 1, and a frequency of 2 writes steps 1, 3 and 5. Windows read against it move with it.
- Reading and cleaning the unsteady solver actions saved in a geometry counts a command's
  length in bytes, as the solver saves it, so a saved action whose command holds a non-ASCII
  character is read instead of refusing the geometry.
- A probe drawn after an imported survey is numbered after the survey's points, as the solver
  numbers them (imported and drawn probes share one id space), and the survey's points are
  recorded under their ids.
- Build-all guide scripts exit 1 when the selector matches no guide.
- Geometry build treats a failed final overlay replace as a build error, records the sidecars
  it reads as inputs, honours the memory floor at each variant start and refuses an unreadable
  trailing-edge readback. `geometry accept` refuses a malformed record without stamping any
  and a partial folder name with a trailing separator. `geometry clean` never overwrites an
  existing backup, and `geometry from-sidecar` resolves `folder/name`, refuses a missing CAD
  or CCS sidecar and writes names that read back unchanged.
- `free-space` no longer fails an apply after files were deleted when `products.json` has the
  wrong shape, and its preview lists each file once.
- `delete-sims` treats a single id given as a string as one simulation, refuses product paths
  that leave the post folder (also through a linked folder), and restore never extracts
  through a planted staging link.
- Batch relocation refuses overlapping source and destination folders and a destination
  reached through a link, and a failed copy or move keeps the published file whole.
- `sync` at the `all` level brings the files of a job folder's subfolders.
- `free-space` keeps the staged inputs a record names by digest, and compacting a post archive
  never overwrites an existing archive.
- `history` and the product trace name the record that made an indexed product, not a later
  continuation of its point.
- The thin blade mesh and its sidecar are both prepared before either is written.
- A geometry rebuild stops on an unreadable retained sidecar instead of dropping its settings,
  and every string of the instruction `geometry from-sidecar` writes reads back unchanged.
- A `kind` key inside `[moment_point]` no longer reroutes the table.
- FSI refuses a revolution increment that is not positive and finite and non-finite inputs to
  the force closure and the load cross-check; the dummy step reports an unreadable
  `node_count` in its error log.
- `pyfs-qa probe` records a token the dump held before the target as unobservable, and a log
  without its BEGIN or END sentinel as unprobed rather than broken.
- Reading compatibility evidence (`read_compat_reports`, `apply_reanalysis`,
  `record_unprobed_build`, `cost_view`, `WingSpec`) refuses malformed input with
  `QaEvidenceError` instead of `AttributeError` or `KeyError`, and `WingSpec` refuses nan and
  inf lengths.
- `read_timestep_series` refuses irregular or duplicated solution times, non-finite times or
  coordinates, frames whose sample moves and a VTK POINTS record without a count, and refuses a
  frequency below 1 or an unknown order with `ProductError`. `per_blade` and `phase_locked`
  assign each column to its longest matching family suffix, and `phase_locked` takes
  REVOLUTIONS as the fewest samples of any column of the row.
- Far-field coverage in the ledger and the Trefftz plane is a fraction of area
  (`sample_area_coverage`); `sample_coverage` still counts samples.
- Sectional products of a point whose saved simulation is not in metres are not written, and a
  named skip says so; the additional post gains the skip reason `NO_SECTIONS_LAYOUT`.
- The probe points reader refuses a table with more rows than declared and reports fewer as
  incomplete, a sectional loads export printed twice is refused, and the residual history
  table gains `velocity_overflowed` and `pressure_overflowed`.
- A missing cell of every table `write_table` and `to_csv` write, the campaign sweep table
  included, is written as the NA token, not an empty field.
- `show` lists the outcome first and the record last; `diff` names the input a changed script
  line comes from; a rebuild refusal names every changed line; `history` reports an unreadable
  zip as an error row; `trace` refuses provenance outside the workspace.
- Reference point names such as `ERP01` and zero padded names are refused, and the point gap
  message lists at most 8 points; a fractional `STEP`, a non-positive CT tip radius and a
  two-station Betz-Prandtl profile are refused, the last with its remedy.
- The workspace reads a Windows reparse point that is not a symbolic link or a junction (a
  cloud-backed file) as the regular file it is.
- Output and manifest names with a drive, a colon, a control character or a reserved Windows
  device name are refused where names are rendered; a dangling link is not a free archive
  path. `Ledger.status` and `Ledger.points` refuse a status word no status takes.
- Storage TOML and JSON files that cannot be read are refused by path, a malformed storage
  register raises `StorageError`, `delete-sims` archives `products.json` before rewriting it,
  and restoring an archive whose hash table names a missing member raises `StorageError`; an
  archive without a hash table warns that nothing is verified.
- A `job_end_files` glob that starts at a root or a drive is refused where it is written, a
  dotted HPC profile name can be selected, a limit written under `[submit]` is an error
  instead of being dropped, and a string for `outputs` or `boundaries` of a geometry
  instruction is refused.
- Cost files: a NaN or non-positive processor count and an undefined size no longer give a
  finite or negative estimate, and a repeated flag multiplies once.
- Reference artifacts refuse NaN and infinite coordinates and divisors, and two folders that
  derive one mesh file name are refused by name.
- `write_script` refuses a name that is not a plain file name, `read_manifest` and
  `GroupingReceipt.from_json` raise `WorkspaceError`, `Preview` refuses a path that holds a
  file that is not a preview, and a recorded-only key is never applied.
- The mesh audit judges warp and growth against the larger of the source's value and the
  floor, a closed shell split over several families is judged on the whole mesh, a missing
  family fails G5, and the last line of the summary states how many checks were not judged.
- `refine` refuses an OBJ that is not UTF-8 and a file in the place of the level folder, and
  its refusals offer valid TOML for a value they cannot rewrite.
- `field time-mean --vinf` refuses non-finite and non-positive values, field provenance holds
  workspace-relative paths with sorted keys, a sidecar suffix is a dot and a plain name, and a
  pinned pressure beside a Reynolds number earns the `p = rho R T` warning.
- A corrupt `additional.json` raises `WorkspaceError`; `pyfs-workspace migrate` converts an
  empty named manifest and refuses a symbolic-link backup; the Excel workbook reader reads
  boolean cells as TRUE and FALSE and refuses an error cell by address; a workbook digest
  ignores save time stamps.
- A declined value is stated as NA in more tables: the series, reduction, inflow and
  installed-frame tables write NA, the fixed-width custom polar writes an infinite value as NA
  and keeps `nan` for a declined one, the readers take NA (and the historical dash) back as
  missing, and the custom polar refuses a header line holding a character outside ASCII,
  naming its line, and a column name of ten or more characters.
- The VTK and Tecplot probe writers refuse NaN and infinite values, an empty point set, repeated
  variable names and names, titles or zones that hold a blank, quote or line break (all
  `ProductError`, still a `ValueError`); they create their destination folder, write portable
  JSON for a non-finite sampling value, and `write_output_pair` withdraws the data file when its
  record cannot be written. An existing destination is one class for every writer.
- The settings table reader and writer hold to the frozen codebook: keys may arrive in any
  insertion order, a non-finite number or a repeated header label is refused, and a table from
  another codebook version is named.
- Post products name what they skip: a coupling history, an unreadable loads, sectional or probe
  export, a rotor in two planes, a non-finite clock or speed, and a simulation whose step cannot
  re-resolve each cost only themselves and are said once in `post.log`.
- Noise, structure and boundary-layer tables open with POL and the condition block; noise
  products are per observer, harmonics use the recorded blade count, and a constant record has no
  level.
- Disc maps refuse two rotors that share a file name, keep six significant digits for VALUE and
  keep a tiny negative azimuth below 360; per_blade STEPS counts the frames that entered the
  average.
- The reference check holds to the export's printed precision and says how coarsely a small
  model could be checked; a backwards recorded window is no window.
- Far-field tables: the wake calibration and E_T use the lift on one dynamic pressure basis,
  spanwise tables carry the condition and reference block, a plane refuses an empty selection,
  the window average needs the whole window, and the continuation join keeps an exact seam and
  the march end. Bessel and Theodorsen functions hold at the float extremes.
- Rotor tables and noise: false zeros are refused, a negative speed or zero shaft axis gives NA
  loads, zero density is a `ProductError`, subsonic moving rotors are accepted, comparisons
  stay finite at extreme scales, and the quasi-steady noise model refuses what it would drop.
  MADV is computed for a row that states no ALPHA or BETA, the angle taken as 0.0 (FR-69).
- Products: a wrong-shape `products.json` is refused with a remedy and a rebuild keeps the old
  inventory until replaced; provenance files are never shared between runs; the far-field
  columns BERNOULLI_RESIDUAL, W_M_S, GAMMA_M2_S, DI_N_M and ALPHA_I_DEG print six significant
  digits; the spanwise file name is made safe.
- Cases and workflows: an empty sweep axis, a held angle on an alpha_beta sweep, a non-finite
  rotation angle or free-stream speed, a negative rotor speed handed to a builder, a non-finite
  walltime margin and a rotor speed that differs from the row's are refused; a changed section
  definition in a grouped job is refused, shell paths with spaces are quoted, and the counter
  program refuses a corrupt count checkpoint and a foreign schedule. A row's `RPM_SIGN` beside
  a declared rotor block is accepted when it equals the block's hand and refused only when it
  disagrees.
- Matrix and setup files: a malformed matrix id is refused, GEOMETRY is a file name with its
  extension everywhere it is documented, direct `INITIALIZE_SOLVER` refuses periodic-copy mismatches and non-finite
  wake terminations, selections accept ALL, `SET_FREESTREAM` refuses another form's arguments,
  a parked input may not be a folder or device name, and airfoil separation on 26.125 takes
  `leading_edge_type`.
- Workspace files: a field stem Windows reads as another file, a trailing-edge points file that
  is not beside its sidecar, a frozen displacement file outside the FSI folder and a superscript
  digit POL are refused or named; `migrate` publishes its backup whole and no longer asks a user
  with another schema version to run itself.
- Field, motion and pproc inputs: a near-unit rotation axis is normalised, a constant rotation
  without a motion index is refused, a custom field file that is not UTF-8 is refused by name
  (a byte order mark is read), the field hash describes the bytes the rows came from, two plot
  groups writing one name are refused, and a pproc dump of groups and circle volume sections
  reads back.
- The input glossary states no solver command the package never emits, and its guides and
  defaults are placed and quoted as TOML.
- Result readers: a second export cut before its footer, a bare numeric unsteady table, a
  second table after the closing rule, repeated VTK or wake blocks, non-finite VTK and wake
  values, an unknown loads flag, undeclared probe rows and a file of separators are refused;
  residual columns follow the header names; the freeze detector reads spaced (k/N) markers,
  lists an interior step without a page as unjudged and diagnoses malformed residual cells;
  a wake line starting downstream, a malformed wake line and oversized wake tokens are named,
  and the wake constant-line tolerance is the line's own. `write_table` creates its file
  exclusively and raises `ProductExistsError`, and `loads_file` accepts a recorded path.
- Far field: the Trefftz trace no longer returns NaN for a zero-strength filament, refuses a
  trace point on a nonzero shed filament, coincident trace points and a wake whose strengths
  do not sum to zero; `symmetry_floor` refuses `m_max=0`; rotor coverage counts v, w and
  p_prime; the atmosphere refuses non-finite inputs; the far-field functions refuse
  malformed shapes, non-finite samples and invalid densities by name; `lateral_flux` refuses an
  outlet upstream of its inlet instead of returning 0.0.
- Probes: a lateral cylinder inside the outer ring edge, a non-(n, 3) points array, a probe
  layout count that divides by zero, an infinite extent and a lateral station list without a
  radius are refused; a geometric axis can neither overflow nor coincide; frames keep huge
  axes and a stored frame survives the JSON round trip exactly.
- Script helpers refuse a string row read as coordinates, actuator disc radii that enclose no
  area, a boolean swirl, a wake stabilization count below one, an unsteady regime that cannot
  advance in time, an empty `vtk_boundaries`, a `probe_line` with fewer than one point, a
  `coordinate_frame` origin that is not three numbers and a separation-model diameter that is
  not positive; an array is judged as a selection, not compared with `"all"`.
- FSI and structure: the dummy step refuses a node count below one and archives the solver's
  node list, a failed archive is an error-logged failure, swapped major and minor inertia
  lists are refused, and a material suitability note is kept in the provenance. Generated
  blades from materials with a note now carry `provenance.material.notes`, so their
  `config_sha256` changes; configs from materials with an empty note are unchanged.
- QA and physics: reference bands refuse inverted widths, unknown kinds and non-finite
  numbers; the physics pre-flight refuses a case the build has no evidence for and a matrix
  naming no case before a seat is spent; the physics YAML says `not recorded` for a run that
  took no digest; a withdrawal report without detail and a report without a build are
  `QaEvidenceError`; summaries count aborted cases; blade and wing end caps no longer face
  inward; the loft reference is exported before the second loft.
- Run layer: a collect sweep survives one simulation that cannot be expanded, retries a file
  error while completing an extraction and drops a point collected in a later sweep from the
  failed total; a submitted extraction keeps an earlier archive written in the same second;
  a profile placeholder an extraction cannot fill is a refusal; a crashed or timed-out local
  grouped job fails the run; `collect --watch-interval` refuses zero, negative and non-finite
  values with exit 2; `status --csv` keeps full float precision; `log --sims` takes
  blank-separated ids; a continuation refuses a replaced saved state; a relative `fs_exe`
  is resolved; descriptor strings are escaped in TOML and YAML; `reconstruct` expands a
  compacted simulation first; a rewritten point script keeps the replaced bytes under
  `scripts/archive/`; a live scheduler log is no proof that an extraction job ended.
- Removed names answer `hasattr` with False (the 0.13.0 names of `pyflightstream.run` and
  `pyflightstream.qa.physics`), and the import statement still gives the migration
  instruction; `report_paths` refuses a report label longer than 64 characters.
- Maintainer scripts and the manual register: `pyfs-manual` withholds measured-broken rows,
  `draft` accepts `--overwrite`, the corpus capture scripts exit non-zero when an export is
  missing or stale, and `build_living_physics` writes into a missing folder.
- An `[equations]` block evaluated in an order that reads an equation before it is evaluated,
  or holding an equation that reads itself, is refused before any derived column is written,
  instead of writing `NA` in the dependent column.
- `blade_passage_harmonics` and `write_acoustic_products` refuse a `harmonics` count that is
  not a positive integer, and `gutin_harmonic_rms` refuses a harmonic below 1, instead of
  tabling nothing or returning zero.
- `write_series` writes a solution time that is not finite as `NA`, as it already wrote a
  sample, and both reduction writers state their precision: finite values at full precision
  (the shortest decimal that reads back to the same number), unavailable values as `NA`.
- `probe_version` refuses a specification mapping that registers a probe under a name other
  than its own command, so two definitions never claim one probe; nothing is started.
- A table entry of `inputs/executables.local.toml` replaces only the fields it states: a
  committed `version` the overlay does not repeat is kept.
- The geometry clean refuses a saved simulation whose block markers nest or close a block
  that is not open, naming the block and the line, and writes nothing.
- `isa()` refuses a NaN or infinite `delta_isa_c`, and the inflow J map refuses a
  non-finite diameter, free-stream speed or advance ratio, each naming the value.
- `write_chapter` and `pyfs-manual draft --write` refuse an existing destination unless
  `overwrite=True` (`--overwrite`); the command refuses before the manual is read and
  leaves the file unchanged. A compacted simulation whose archive records another
  simulation or holds a file its table does not list is not restored, a compacted post
  archive is read back before its folder is deleted, and a file met at a refinement level's
  path during the run is refused as before the run.
- A point alias whose index is a digit-like Unicode character (a superscript two, for
  example) is not an alias and no longer stops the command with a conversion error.
- The `WALLTIME` watchdog of an unsteady row measures elapsed time with the monotonic clock
  between solver steps, so a system clock set forward or back during a run no longer stops
  it early or late.
- An unsteady or rotor row that continues a stopped run (`RESTART`) refuses a key its run type
  does not register, as a row that starts from a mesh does, instead of ignoring it.
- A per-blade row whose run history holds only part of the averaging window states the span
  it averaged: `FIRST_STEP` and `LAST_STEP` are the first and last step held inside the
  window, `STEPS` counts the steps that entered the average, and the azimuths are at those
  steps.
- An unreadable stamped file of one series kind costs that kind's series only: the loads,
  sections and probe series read from other files are still written and indexed, and the
  point's skip names the table that was not written.
- A continuation (`RESTART`) whose point is refused before the solver starts moves the
  stopped run's archived outputs back into the datapoint folder, so the stopped record
  still names files that exist.
- Matrix rows and files refuse what they would misread: a matrix file that is not valid UTF-8,
  a point name whose unsigned field holds a tiny negative such as `MACH -0.0004`, a
  `FREESTREAM_UNITS` other than `SI` or `NATIVE`, an observer stem with a folder part, a
  `points_file` with a colon, alias or `body_axes` names that differ only in case, a pproc
  with an infinite `min_revolutions`, `last_revolutions_avg` or `drift_limit_pct`, a planar
  grid on a row that states `ROTATE` or `TRANSLATE`, a revolution cap below one step, a
  simulation id with a reserved character, an edge blank, a trailing dot or a case-only
  difference from another, a flow-variable sweep point whose state is not resolved, a
  hand-edited solver snapshot with two modes or a mismatched key, `IGNORE_MISSING_FAMILIES`
  false with a missing family, and a row-level `RPM_SIGN` against a sole rotor block's hand.
  `GeometryInstruction` needs exactly one source table of its kind, and the custom field's
  structured header and row count are checked on the rotating-field path too.
- Run commands refuse a destructive verb on an alias whose plan evidence is gone, a
  force-rerun of a point the recorded job never ran, two assembled points that would share a
  run id, a continuation of a saved simulation whose bytes differ from its digest, and
  `parse_run_loads` refuses a continued run. A rebuilt converged job drops an
  `iterations_requested` left by an earlier maximum-iteration outcome.
- Workspace records: a malformed `points_ran` value fails the run record's validation naming
  the entry, a non-finite or negative lock timeout and a `runs.json` that is not a file raise
  `WorkspaceError`, an empty or blank executable argument list for a reconstruction is
  refused, `write_json` refuses a non-finite number before it touches the destination, a live
  manifest writer keeps its exclusivity after its heartbeat expires, and an abandoned lease is
  recoverable after its process exits. `--workspace` beside a positional root that names the
  same folder in another spelling is accepted.
- Geometry inputs: `geometry from-sidecar` refuses a bare name found in several geometry
  folders (write `folder/name`), an OBJ face index outside the defined vertices raises
  `ValueError` instead of truncating the geometry, an OBJ that starts with a byte order mark
  keeps its first vertex, `renumber_boundaries` refuses a boolean or non-integer count or
  index with `ScriptReferenceError`, and FSI boundary ids given after `delete_surfaces` are
  resolved by name from the opened inventory. An empty or `..` FSI output name is refused at
  setup.
- Post inputs: `field time-mean` refuses a non-finite step, an empty fluctuation report and a
  stray `--vinf`; a probe series refuses a step that prints other columns than the first; a
  VTK translation states `FRAME_VERIFICATION`, refuses a left-handed loads frame and averages
  a loads frame a motion moves with a warning; a translated Tecplot file reads its source hash
  after a header longer than 16 lines; an existing corrupt probe positions file is refused
  with its row; inconsistent per-record load columns are refused before anything is written;
  an empty clocking table is a named missing clocking; normalisation refuses a plot reference
  velocity it cannot read and a target speed that is not finite and positive; no selected
  surface is a named refusal instead of zero rotor loads; and every draft format is validated
  before any file is written. The completeness audit resolves matrices as the run does,
  `inputs/matrices` included.
- Far-field and ITACA-backed functions: the far-field functions and the probe geometry raise
  `FarfieldInputError` and `ProbeGeometryError` where they returned NaN or reshaped silently,
  `trace_forces(ends="station")` is refused, a wake export with a non-finite value or a weak
  line that changes sign is refused, an interior empty cell of a probe export is refused, and
  the rothalpy and irreversible-deficit refusals name ITACA.
- The export-surface-mesh preview prints its line, the rebuild summary labels a job waiting
  for the matrix that ran, and the help of `run`, `plan` and `collect` states what they do.

### Deprecated

- Calling `polar_row` without `beta_deg` is deprecated with a removal version: it keeps
  zero sideslip and warns until 0.45.0, which requires the argument.

## [0.42.0] - 2026-10-16

### Added

- The documentation site is organised around Workspace CLI, Python API, Reference and
  Understanding pyflightstream, with the owl theme. Linked requirement, code, execution
  and workspace-file data are generated from the approved SRS and the tagged checkout,
  with immutable source links and CI drift checks. A public references page enumerates
  the literature citations, and manual citations use public FSM build identifiers.
- The software requirements specification is organised by numerical laboratory stage,
  with eleven stage requirements, the workspace version-control principle, stable numeric
  identities and a complete migration table. Pending obligations tied to planning nodes
  may keep absent code and test anchors until they are implemented.
- The README support table ends with the vendor build number of each build, and the
  installation extras are explained. The experiment protocol versus the generated
  procedure, and the lifecycle of the version-controlled workspace files, are explained.
- The BPF CSV adds `BIN_OFFSET_BINS`; off-bin notes disclose the unwindowed amplitude bias.
- `window_from` states the rotor's own averaging span; reduction values are unchanged.
- `Script` exposes the carried-action and deferred-selection methods, and the averaging
  window types are public exports.
- Volume-section references require an existing section, and `declare_existing` accepts
  `volume_sections` for opened projects.
- `pyfs-matrix` selects simulations with one `--sims` grammar, and both marking commands
  accept point aliases. The positional ids of `delete-sims` still work and are deprecated
  in favour of `--sims`.
- Cost tables name each exact planned point and classify custom LEGACY recipes by their
  declared clock. Plans dry-build and render one-job steady sweeps, and a builder refusal
  blocks every point of its row.
- `pyfs-fsi` refuses recognizable command-line mistakes before running a step, and
  coupling JSON accepts a UTF-8 byte-order mark.
- Structural resume errors name mismatched arrays and validate persisted load shapes.
  Staged boundary totals are checked before coupling, and node clearance scales with the
  local section dimensions.

### Changed

- Command emission validates enumerations, entity references and free labels before a
  script is written. Numeric rotor axes 1, 2 and 3 resolve to X, Y and Z; toggles accept a
  boolean or the literal `ENABLE`/`DISABLE`; inline strings require one non-empty token;
  `PRINT` keeps its documented remainder-of-line message; `SURFACE_MIRROR` accepts only
  the mirror planes 1, 2 and 3; `BOOLEAN_UNITE_GEOMETRY` accepts the documented `-1` form.
- Skipped inline positional slots and required inline arguments after optional ones are
  refused, duplicate blade labels are rejected before emission, `CREATE_NEW_ACTUATOR`
  requires its subtype, and `EXECUTE_SOLVER_SWEEPER` requires `export_folder` exactly when
  per-step export is enabled. Surface deletion reduces known boundary counts and
  renumbers the surviving labels.
- Public parking rejects absolute, drive-relative and parent-traversal paths.
- Command metadata distinguishes `mixed_inline` from `inline`, and undeclared own-line
  inline arguments are refused. Older CAD import, contour and streamtube forms are
  emitted according to their own manual editions, and 26.122 and 26.123 accept the
  documented all-boundaries proximal selection.
- Workflow convergence alone no longer verifies a command: compatibility rows keep
  independent effect measurements or become explicitly inconclusive. The 26.122
  `SET_INVISCID_LOADS` claim is documented with direct inconclusive evidence, and the
  free-surface command is unprobed because its precondition was not established.
  Compatibility diagnostics distinguish a manual withdrawal from a command that was
  never documented.
- Validated 26.122 emission refuses the modal profile export; an explicitly supervised
  script may use the recorded raw bypass. Older unmeasured CCS revolve forms emit
  `PyflightstreamWarning`, and `emit_ccs_wing` refuses REAL controls.
- Use `edge_type=` for 26.124 wake imports; `units=` remains accepted as an alias.
- `pyfs-manual register --write` requires `--commands-dir`, and the manual comparison
  reports description changes beyond the former fixed windows. Operational support
  requires a buildable minimal workflow. Version-scoped reference pages show the target
  grammar.
- Workbook creation no longer accepts `python`; the inert Matrices and Python executable
  cells are removed.
- Reference lattice surveys require at least 14 azimuths for six stored harmonics, and
  `PHYSICS` flags may be omitted independently.
- Public documentation, docstrings, source prose and diagnostic messages state current
  behaviour without release history or dated editing history. Concepts holds the single
  architecture page, and the documentation delivery check resolves same-site section links.
- Results of letter-path rotors with a non-default `blade1` datum change, because the
  solver now honours that datum. The 26.100 unmarked Euclidean motion uses measured
  rev/min.
- Positional calls of `airfoil_section_contour`, `solid_section_properties` and
  `blade_properties_from_sections` after the primary input still work and warn; use
  keyword arguments. They are removed in 0.43.0.
- Coverage is measured by the release's frozen full suite, with the floor kept in
  `pyproject.toml`; push CI and the release workflow's wheel tests run without coverage
  instrumentation, and both release runners still test the built wheel. Contributor
  coverage evidence comes from the `suite-full` release receipt, run with
  `--cov --cov-branch`.
- Documentation builds print the last 80 LaTeX log lines and the first TeX error with its
  following 10 lines before failing, and failed guide logs are kept as a CI artifact. The
  docs workflow installs scalable T1 fonts (`cm-super`). A manual dispatch builds the site
  and the guides without publishing them; it publishes only from main with `deploy=true`,
  and a version tag still publishes the site.


### Fixed

- Undefined rotor coefficients raise `ProductError` instead of `ZeroDivisionError`, and
  empty passage series raise `MalformedOutputError` instead of `IndexError`. Catch
  `CampaignConfigError` for row and artifact naming refusals, and `SolverSetupError` or
  `PyflightstreamError` for unsupported setup entries; `RuntimeError` handlers still work.
- `per_blade_rows` is in `unsteady.__all__`, and its refusals derive from `ProductError`.
  Multi-plane rotor sections are skipped instead of pooled in harmonics and validity
  summaries, and rotorless unsteady marches apply the requested vorticity selection.
- `solver_settings` scalar and version refusals preserve the existing script content.
- Direct morphing refuses multiple blades and frozen coupling.
- Steady coupled completion recognizes stderr and polls appended output incrementally;
  discarding a steady job marks every one of its points failed.
- Extraction records launch exceptions, cleans local copies in `finally`, and archives
  previous scripts in collision-safe stamp folders. Per-mesh geometry discovery accepts
  derived thin-blade OBJ names beside their source.
- Surface probe coordinate systems cite their frames.

## [0.41.0] - 2026-10-15

### Added

- `pyfs-workspace geometry export-surface-mesh` previews or exports a saved body's surface to the mesh file probe planning reads; `--apply` runs the solver and `--overwrite` replaces an existing mesh after a successful export.

- `pyfs-matrix support [build]` reports evidence-derived build support without
  launching the solver; omit the build to list every registered version.
- Matching steady-wing, unsteady isolated-propeller, quasi-steady rotor and
  mesh-refinement examples under `examples/using-CLI/` and `examples/using-API/`
  include solver-free planning steps. Specialist examples are published as site pages.
- An explicit exploratory `[noise]` request writes compact loading-noise observer
  signals from recorded quasi-steady wheel loads, labelled as unvalidated.
  Its report indexes the generated signals, observer positions and source runs.
- `[products].polar_axes` selects wind or stability force coefficients while
  retaining explicit frame columns. Steady selections use `CD`, `CY` and `CL`;
  averaged unsteady selections retain their plot group under
  `selected_drag_coefficient_<group>`, `selected_side_force_coefficient_<group>`
  and `selected_lift_coefficient_<group>`.
- Coupled polar and rotor tables include each blade's last recorded tip deflection
  and twist; missing structural values remain `NA`. Averaged unsteady polars list
  these final displacements in contributing-point order, rather than time-averaging them.
- Located post-processing declarations accept `attach = "space" | "body"`.
  Coupled rows refuse unmeasured body attachment and warn about surface taps
  that remain at declared spatial locations.
- `plan --inflow-fft` writes per-point blade-view harmonic tables at the resolved
  advance ratio, including variance shares and effective reduced frequency.
- `pyfs-workspace geometry trailing-edge` extracts a mesh's trailing-edge midpoint
  file with explicit axis, hub and length unit.
- `pyfs-workspace calibrate` derives a sector-offset calibration from two recorded
  rotor points, retaining the evidence checks and unvalidated status.
- FSI workspace inputs can stage a checked frozen displacement file and explicitly
  allow configuration changes through the coupling driver controls.
- Workspace post-processing tables recorded force-distribution and surface CSV
  exports, preserving force units and explicitly unstated scalar identities.
- Workspace post-processing writes mapped and direct structural deflection, twist
  and available coupling history from admitted coupled points, with input-digest checks.
- Planar probe grids can be declared in `[[probes]]`, with reference-frame placement,
  axis distributions and near-surface refinement checked during plan. Saved
  simulations require a separate surface mesh export before this route plans.
- Calculated FSI sections accept unit-chord airfoils or NACA four-digit contours.
- Coupled plans report effective station properties, natural frequencies and
  rotational excitation warnings before a licensed run.

### Changed

- `--no-ignore-missing-families` explicitly disables missing-family tolerance.
  It is mutually exclusive with `--ignore-missing-families`, including an
  explicit false value; use exactly one form.
- Migration instructions live in `docs/upgrading.md`. Current help names the
  required input fields, geometry folders and supported migration routes.
  Upgrading guidance explains `inputs/INPUTS.md`, generated-block refresh and
  preservation of the legacy pproc copy.
- Run manifests use a versioned document with one status header, shared immutable
  solver/frame/geometry definitions and one ordered artifact list. Old record
  arrays are refused; `pyfs-workspace migrate` previews the 0.38.0-format conversion
  and `--apply` preserves exact backups. Resolved run display includes all record
  fields. Migration leaves scientific products unchanged. Reposting 0.38.0 data
  uses 0.40.0's coefficient precision; affected columns are named in `docs/upgrading.md`.
- Requirement references in diagnostics use stable child identifiers. Contributor
  requirement pages link the hierarchy, code anchors and behavioral tests, and
  reserve retired identifiers. Command names, options and configuration keys are unchanged.
- Contributor conventions describe current rules and evidence. Release notes are
  written directly in this changelog, which covers 0.38.0 onward.
- Maintainer CI skips duplicate, docs-only and dry-run branch runs and cancels
  superseded runs. Release requires the newest main CI run at its SHA to be green
  on its latest attempt, measures coverage in the tag's artifact tests, and deploys
  documentation on version tags.
- Numerical validation includes recorded acoustic blade-passage harmonics, numeric
  tables for both harmonic-fit campaigns and dependency checks for changed fit and
  FFT columns. These checks do not change production numerical behavior.
- Workspace coverage checks include sector-offset calibration and the quasi-steady
  noise report, with no additional exemption for an unreachable public name.
- Excel subcommand help explains workbook paths, preview direction,
  matrix selection and batch files.
- Drift help and API documentation state the default campaign
  name separately for each comparison workspace.
- Manual CLI documentation distinguishes reporting success,
  findings, missing dependencies and argument errors.
- The FSI calibration example checks its template edit and reports
  the factor read from the input file, with the matrix override kept separate.
- Setup and flight-condition pages include
  solver-free examples for separation assignments and requested/report binding.
- The Campbell example explains rotational harmonics and
  distinguishes them from blade-passing excitation.
- Refusal guidance distinguishes CCS file-import
  shedding from rotor wake direction and motion-record refusals from accepted
  flat rotor keys. The refusal catalog no longer lists unused entries.
- Rotor-table documentation describes rejected rows, static
  rows, reference and flight velocities, and both vertical shaft directions.
- The overview guide describes build-specific validity and
  the acoustics toolbox without categorically excluding acoustics.
- Torsion accuracy is checked numerically against analytic
  sections. The guide directs readers to grid convergence and the runnable
  blade-properties example instead of promising a shape-independent error.
- Versions, builds and evidence distinguishes command
  statuses from build support levels and links both definitions.
- Preserve existing products before reposting an older
  workspace. Post applies the current strip integration, rotor averaging
  windows, installed-frame transformations and coefficient precision to
  retained exports. Compare the recorded windows, units and references;
  rerun the solver only when required exports are missing or inputs change.
  The definitions page links the release-by-release upgrading guidance.
- Public entry pages describe
  current behavior, the cheatsheet states drift's per-side default names,
  and redundant cheatsheet wording is shortened to fit its page.

### Removed

- `cases.point_tag` and `cases.naming.point_tag`, the unused pre-0.21 naming
  helper. Use `point_name(case, point)` for current workspace point names.
- Authored campaign-file loading and matrix-to-campaign-file conversion, including
  `pyfs-matrix convert`. The matrix is the sole campaign declaration; use
  `pyfs-matrix plan` or the public `plan_matrix` API.


### Fixed

- Superfiles retain the recorded structural tip deflection and twist fields in ordinary polar row order, without replacing existing columns.
- Probe models refuse non-finite float fields with `ProbeGeometryError` naming
  the field, including nested and serialized inputs. Mapping and JSON validation
  preserve explicit `strict=True`, including nested grid axes, and refuse numeric
  strings in strict mode. Default coercion remains available.
- Setup reading refuses solver settings outside their declared model bounds,
  including output precision and stabilization strength, naming the setup file,
  field and bound.
- Generated setup headers distinguish boundary lists from family-selector keys;
  legacy native volume-section output refusals point to probe sampling and post fields.
- Sampled-field warnings name only velocity or rotation-timing conventions that
  lack evidence on the run's build.
- Refinement refusals name the selected configuration file when no factor is given.
  WALLTIME surface-average refusals describe the incomplete averaging window.
- Direct-morphing structural products use recorded applied station displacements
  with a matching configuration digest instead of refusing every direct-morphing point.
- Coupling projects spatial-cut loads using applied station slope and twist before
  elastic-axis moment transfer, including relaxed direct-morphing state.
  Station-force projection reports a changed node count before decoding restored displacements.
- Averaged unsteady polars preserve existing columns whose names match structural
  tip columns. A collision omits the tip block and records the conflicting names
  under `#structure` in `products.json`. Rename conflicting pproc names or equations
  to include the block; separate structural products remain available.
- The manual converter prints help for `--help` and `-h` without conversion
  inputs or optional conversion dependencies.
- Dummy FSI failures append to the error log, retaining earlier call evidence.
  Its API documentation distinguishes a nonzero exit from a confirmed solver abort.
- Loads-assessment documentation describes residual and iteration-limit verdicts.
  Default-output documentation explains unsteady normal probes and solver residual
  and load plots.
- Release compatibility checks compare complete batches and bound numeric CSV
  differences by the base writer's printed rounding while preserving rows, column
  order and unchanged text. Cost estimates exclude failed and incomplete runs.
- Public import bindings in `run.cli` and `script.helpers` remain available.
  Compatibility checks exclude private paths, scope retirements to fully qualified
  names and include the requirements-path helper needed by exported test collectors.
- Local-run progress tests use deterministic polling.

### Owed

- **The licensed confirmations of 0.34.0 are owed after the release.** By
  decision of 2026-10-02 they are made on the released package and
  recorded as post-release commits, outside the `[0.34.0]` section. Each lands
  as a commit of its own after the tag, so the 0.34.0 package does not change
  with it. RPT-130 is still owed. Five are
  paid, measured on 26.124 (build 8172026) with the released package; the
  requirements' evidence lines now cite them, FR-318 R5 records the answer to
  the question it left open, and only FR-338 and FR-340 change status, to
  implemented:
  - RPT-133 (FR-318 R5): the solver accepts the vorticity drag list before
    `START_SOLVER`, and every step export then carries it; in the order 0.34.0
    emits, only the final export does. Moving the list is done in 0.35.0
    (R6 of the same requirement).
  - RPT-134 (FR-96): when the reopened state is kept, a continuation's plots
    export holds the whole march numbered from 1, which the post joins with
    every step once. The continuation 0.34.0 emits does not keep that state
    (fixed in 0.35.0, FR-396).
  - RPT-135 (FR-312): 26.124 opens and runs a file whose blocks are reset to
    the 26.124 fresh import; the uncleaned control differs in its saved
    actions only, and the blocks are compared offline. Registering the 26.124
    table in the package is not in 0.35.0 and stays owed.
  - RPT-128 (FR-338, FR-340): `CDo` reads zero in a coupled FSI run because
    the solver prints it so, not because of the package's order, and the
    magnitude of the XZ cut moment is confirmed on a cambered wing. The FSI
    page states both, and the definitions page that `CD0` reads that zero in
    a coupled run; nothing the package emits changes.
  - RPT-126 (FR-334, FR-335): of 43 acoustic, CCS and surface-removal
    commands probed on 26.124, 26 are verified and 7 broken, and the command
    database follows the run's report. Ten CCS commands stay unprobed, the
    arity of the two CCS exports stays undetermined because neither wrote a
    file, and the REAL control-surface form stays refused: its failure follows
    the limits, not the REAL token. Citing RPT-126 in the refusal message is done in
    0.35.0 (FR-336 R4), and 0.35.0 adds the probe waiver (FR-333), which removes the
    two strict expected failures of the `DELETE_CCS_*_RELAXED_TE` probe scripts.
    Judging the ten unprobed commands and measuring the arity of the two CCS exports
    stay owed: the two strict expected failures of the CCS export arity case
    (`test_p0340_arity_2003_06`) remain until the arity is measured and the emitter
    corrected if needed.

- **The licensed confirmations of 0.35.0 are owed after the release.** The continuation the
  package emits no longer re-initializes a reopened state (FR-396); this is
  verified offline against RPT-134's resume arm, the hand-edited script that
  marched on, and the continuation the package itself emits has not run on a
  licensed seat. The continuation of a run the wall clock stopped shares the
  emission path and is not measured. The absolute paths of the grouped job
  scripts (FR-359) and the CCS mesh probe judges (FR-401) are likewise
  verified offline and wait for a licensed run.

- **`pyfs-qa apply-compat` writing a 26.124 row into a command's multi-line version block itself is owed.** In 0.35.0 the `SET_NEW_UNSTEADY_SOLVER_ACTION` row was folded by hand as the tool directs, and a tier-1 test checks the result (FR-342).

- **The Zenodo archive of v0.14.0 DOES NOT EXIST**, re-measured against
  Zenodo's own API on 2026-09-14, when the v0.18.0 archive row was paid: the
  concept record lists NINETEEN archived versions and v0.14.0 is not among
  them. The earlier reading of 2026-09-10 said the same and could not be
  confirmed for four days because the service was answering 504; it is
  confirmed now, so this is a fact about the archive rather than about its
  availability.
  THE RELEASE OBJECT FOR v0.14.0 EXISTS, published 2026-09-09, so the webhook
  had what it needs and the archive still has no version for it. Whatever
  failed, it failed silently, and re-triggering it is the repair.
  Until that row lands this section says so, because a shipped release that
  quietly stops being citable is the gap PFS-2024.09 is about. Cite that
  release by the concept DOI, which resolves to the newest archived version.

## [0.40.0] - 2026-10-14

### Added

- The far-field family (FR-450 to FR-456): the `[farfield]` table of the pproc artifact selects the Trefftz-plane analyses (`variant = "sections"`, `"wake"`, `"plane"`) and the survey balances (`[farfield.ledgers]`); `pyfs-matrix post` writes `farfield/<group>_trefftz.csv`, `farfield/<group>_ledgers.csv` and `sections/<point>_trefftz_<family>.csv`, each file of an unsteady row as `_instant` and `_average`, and the super file gains `CL_T_<V>`, `CDI_T_<V>` and `E_T_<V>` after every other column.
- `pyfs-matrix plan` reuses what the artifact declares for the far field, adds what is missing (a section distribution, the wake in the VTK export, the far-field plane or lattice as probe points) and refuses only the impossible, stating each input under the point's `farfield` key of `plan.json` (FR-455).
- A `[[probes]]` entry's `field_formats` takes `"tecplot-points"`: the post writes `fields/<point>_field_<entry>[_step_<step>]_points.dat`, every sample in one ordered Tecplot POINT zone, through `pyflightstream.post.write_tecplot_points`; the `"tecplot"` product, one zone per sample, is unchanged (FR-153).
- `results.wake.parse_wake_export` reads the solver's `<name>_wakes.vtk` (FR-452).
- A `[[probes]]` entry declares survey `lattices`; every probe point is checked against the body at plan, a package-added point inside it refused and a declared one warned (FR-459).
- A pproc `[streamlines]` table traces surface friction lines and off-body streamlines (seed lines and tubes) on every point of a row, exports them, and the post writes a VTK polyline product of the off-body lines; the plan states the count per point (FR-460).
- The `unsteady` row key `SIXDOF: d<id>` frees a body to move under its loads from an input of `inputs/sixdof/`: families, body frame, mass and inertia, gravity, initial state, free degrees, external, spring and custom forces, and the trajectory export (FR-461).
- An FSI input with `mode = "external"` couples a fixed wing to a structural program of the user's own through the step `pyfs-fsi external`, which runs the program per coupling iteration and archives and validates every call (FR-462).
- The streamline and 6DOF commands a row reaches are refused at plan on a build where no licensed run verified them, naming the command. (FR-460, FR-461)
- The geometry stage: `pyfs-workspace geometry build` reads `<name>.geometry.toml` (one source table, `[ccs]`, `[cad]`, `[create]` or `[mesh]`, then `[[operations]]` and `[trailing_edges]`), previews the build without running anything, and with `--apply` runs the solver once with no solve, reads the saved body back against the stated boundaries, audits it, and writes a ParaView preview and a `<name>.build.json` record (FR-470, FR-471).
- A control-surface deflection sweep builds one sibling geometry per angle, `<name>_<SURFACE><sign><tenths>` (FR-472).
- `pyfs-workspace geometry accept` records the inspection of a built body; `pyfs-matrix plan` refuses a row whose body is stale against its instruction and warns on a resaved, unaccepted, audit-failed or other-build body (FR-473).
- Mesh operations in the instruction file: circular and linear copies, a cut by a plane, hole filling, degenerate-face removal, face extraction and deletion by threshold, and node moves pinned to the mesh's sha256 (FR-474).
- CAD body operations before the conversion of an IGES file, and bodies and section-lofted wings built by the solver's CAD Create commands (FR-475).
- `pyfs-workspace geometry build --rows POL --matrix FILE` prints one whole matrix row per built variant, copied from the row `POL`; nothing is written into the matrix (FR-472).
- `pyfs-workspace geometry build --parallel 2` runs up to two variants of a sweep at once and reruns alone a variant that failed beside another (FR-472). If the optional `psutil` package is absent, free memory cannot be measured: the command warns and runs one variant at a time. See [geometry sweeps](docs/geometry.md) for the memory condition.
- A deflection sweep writes `<name>.sweep.vtk` in the base folder, the swept control surface of every variant overlaid (FR-472).
- `pyfs-matrix plan` warns on a row whose `SYMMETRY` is `MIRROR` and whose built body carries a deflected control surface, naming the surface and the angle (FR-473).
- A rebuilt mesh's sidecar keeps the `translate` and `rotate` operations, `[wake_termination]` and `[base_regions]` of the sidecar it replaces, or of its `[mesh]` source (FR-471).
- `pyfs-workspace geometry from-sidecar` writes the instruction of a geometry a matrix row builds today (FR-476).
- `pyfs-workspace geometry refine`, `audit`, `inventory` and `degenerate`, the homes of the `pyfs-matrix` verbs of the same results (FR-477).
- `cases.windows` exposes `ExportThresholdRecord`, `StoppedStepRecord` and `RESTART_STEP_OFFSET_VARIABLE`; the generated API reference classifies it as provisional (FR-409, NFR-29).
- The generated input template carries the example `inputs/pproc/p003.toml`,
  covering `[streamlines]` lines and tubes, `[[probes.lattices]]` and
  `[farfield]` with `trefftz` and `ledgers` (FR-460, FR-450).
- `farfield.plane_lift`: the Kutta-Joukowski lift of the streamwise vorticity a Trefftz C plane holds. The C row of a wing states it as `CL_T`, and post warns where it departs from the solver's CL by more than 10 percent: the probe field then does not hold the circulation the loads shed (FR-453 R9, PFS-2081.95, RPT-171).
- Every row of `farfield/<group>_trefftz.csv`, `farfield/<group>_ledgers.csv` and `sections/<point>_trefftz_<family>.csv` ends with `STATUS`, the point's solver termination status as `campaign_sweep.csv` writes it (FR-456 R10, PFS-2081.97).
- The run record carries `farfield_layout`, the far-field plane and lattice each point laid or reused (a steady job keys it by point name), and `plan.json` states it under the row's `farfield` `probes` (FR-455 R4, PFS-2081.58).

### Changed

- NFR-20, FR-457: New far-field and probe-layout functions require keywords after their primary argument, so coordinates, field arrays, forces and sampling scales cannot be exchanged silently by position. The numpy harmonic functions likewise take the new azimuth array as `psi=...`. See [far-field signatures](docs/upgrading.md#far-field-signatures) for migration examples.
- mypy recount 2026-10-13: 165 errors in 13 of 343 modules, on the 0.40.0 tree; the shipped
  configuration is green over all 343. Three exempted modules are clean and their overrides are
  deleted (`pyflightstream.farfield`, `pyflightstream.fsi.driver` and `pyflightstream.script.entities`),
  the exempted set falls from sixteen modules to thirteen, and the error total inside it moves from 159
  to 165 (`qa.probes` 79 to 92, `script.helpers` 2 to 4, `script` 17 to 13, `post.writers` 2 to 1). The
  forty-six modules the package gained since 0.39.0 are all clean and none is exempted (NFR-27, RPT-029).
- `pyflightstream.farfield` takes and returns numpy arrays and small frozen containers; `xarray` is no longer a required dependency (FR-457). Baseline bit parity has the z-axis moment exception and platform limits stated below.
- `farfield/<group>_ledgers.csv` takes `FY_LATERAL_N` and `FZ_LATERAL_N` from the transverse-force record of `pyflightstream.farfield.transverse_force` and computes `COVERAGE` with `pyflightstream.farfield.sample_coverage`, so the public balance functions are what the workspace runs; every value is unchanged to the last bit (FR-38).
- `pyflightstream.probes` is the one home of probe geometry: the line, rectangle and circle layouts, the survey lattice and the far-field plane (FR-459).
- A steady row creates its probe lines and its drawn probe points through `pyflightstream.script.helpers.probe_line` and `probe_points`, the helpers a Python script uses; the emitted script is unchanged (FR-79).
- A row's probe-points export is emitted through `pyflightstream.probes.emit_probe_export`, after the one `UPDATE_PROBE_POINTS` of the row's updates; the script is unchanged, and a second export to the same probes file is refused naming `emit_probe_export` (FR-81).
- The csv a steady row's plan stages for the far-field plane and lattice it adds is written by `pyflightstream.probes.write_points_csv`, byte for byte the text it was before, and `write_points_csv` also writes to an open text stream such as `io.StringIO` (FR-455, FR-459).
- `pyflightstream.probes.emit_probe_points` and `write_probe_csv` take an optional placement (`axis`, `origin`, `scale`) and `decimals`, the placement and rounding the plan applies; without them they give the lattice's own unrounded points as before. A steady reference-frame `[[probes]]` lattice is emitted by `emit_probe_points` and a far-field lattice the plan adds alone is staged by `write_probe_csv`; the scripts and staged files are unchanged byte for byte (FR-459).
- A row naming a CCS, IGES or STL file, or a sidecar whose import operations scale, rename or mirror, is warned at plan with its replacement; it still runs as before, and 0.41.0 refuses it (FR-476).
- `pyfs-matrix refine`, `audit-mesh`, `inventory` and `degenerate` warn that `pyfs-workspace geometry` is their home; their results are unchanged (FR-477).
- FR-32: a row of the unsteady polar, `polars/P<sim>_<name>_uns_avg.csv`,
  says `reduction = time_average` and `reduction_window = averaging_window`,
  a window token appended at code 4 for the averaging window the row's
  `FIRST_STEP`, `LAST_STEP` and `STEPS` state. It carried the provenance
  cells of the native export instead: `time_average` over `not_printed` in
  0.39.0, `none` over `not_applicable` where that export printed a steady
  mode.
- FR-32: a row read from a native unsteady export, in the sweep table and in
  the super polar of an unsteady simulation, says `reduction = last_step`
  and `reduction_window = last_time_step` (codes 3 and 3), the last time
  step it states, where 0.39.0 wrote `time_average` over `not_printed`.

- PFS-2029.25 (numbered boundary names): a post-processing entry whose
  `families` cites a numbered name the run's known geometry lacks (`Blade1`
  over `Blade11` and `Blade12`) matches no recorded block for integration;
  its raw columns are kept. Over a legacy layout's cuts alone, with no known
  geometry, the family reading is kept (FR-435).

- Restart records have declared ExportThresholdRecord and StoppedStepRecord
  types. The persisted export_window key remains compatible. (FR-409).
- Run, post, collect and regeneration overwrite products without an archive by
  default. collect --archive and delete-sims --archive preserve replaced products.
  post --force-overwrite explicitly selects no archive and still confirms it. (FR-397).
- Continued per-step exports record their predecessor step_offset and local
  first_step. LAST and AFTER thresholds reach the continued march's counter;
  thresholds in the span already run, or unprovable predecessor counts, refuse
  at plan. Additional marches resolve LAST windows against their new end. (FR-409).
- Point names retain the historical binary half-even rounding, so existing
datapoint folders remain readable after upgrading. A sweep whose rounded names
collide is refused before planning; 10.45 and 10.50 degrees keep AL+104 and AL+105. (FR-102, FR-408).

- Collection files and records an existing optional wake VTK beside its declared
surface export. No wake companion is required when the solver writes none. (FR-452).


- PFS-2081.49: Steady far-field planes and lattices append their points through
one bulk CSV import. The staged file keeps the recorded point order and the
simulation length unit; each distinct set has a content-derived filename.
The default 27,059-point solver timing still needs a licensed measurement. (FR-455).

- PFS-2081.51: The wake reader accepts empty polygon blocks and the solver's
point-coordinate scalars, preserving connected mirror halves and collapsed
lines. Post selects one mirror half before reflecting it once and warns when
zero-strength collapsed lines leave missing circulation in the export. (FR-452).

- PFS-2081.52: Trefftz B reconstructs strip circulation from the circulation
shed by each wake line. It integrates at the actual wake crossings, retaining
folded sheet topology. GAMMA_SCALE, induced drag and span efficiency change;
near-field lift calibration remains. The recorded fine-mesh comparison gives
raw lift within 3 percent of the near field and efficiency within 0.03 of
Trefftz A. The real solver fixture exports use LF line endings; their
coordinates, connectivity and scalar values are unchanged. (FR-452).
- The rotor Mach numbers gain the advancing-tip Mach number `M_adv = sqrt((Omega R + V_ip)^2 + V_ax^2) / a` (FR-176 R1): `M_hel` bounds the tip only in axial flow, and `M_adv` equals it there and is `(Omega R + V) / a` edgewise. `pyfs-matrix plan` prints an `M_adv` column and warns on `M_adv >= 1` (still a warning, never a refusal), `plan.json` and the run record carry `mach_advancing` beside `mach_helical`, and the rotor table gains `MADV_<alias>` as its last column. A row whose rotor axis cannot be resolved takes the edgewise bound and the plan line says so. `M_hel` is unchanged.
- EXPORT_6DOF_TRAJECTORY is now an export-phase command, and a row's SIXDOF trajectory is written after the march with the other exports, where it was written in the setup phase and held its header and no row on 26.124 and 26.125 (FR-461 R6, RPT-166 P4-04). A script of your own that places it before the march keeps working only through raw text.
- The 6DOF trajectory columns are in the solver's units, which the probes did not settle; the package does not convert them (docs/sixdof-motion.md). (FR-461)

When adopting 0.40.0, account for these changes in probe evidence, physics
references and command-line refusals.


- **PFS-2100.023, PFS-2104.015:** migration: `emit_probe_import` documents that
  coordinates use simulation length units and types `frame` as `int | str`.
  The unit of the CSV is now a required argument (no default). (FR-80)
- **PFS-2097.008, PFS-2095.022:** migration: containment culling now refuses an
  open mesh supplied as an object. Position verification refuses non-finite
  exported rows and accepts empty plans, including after JSON loading. (FR-459, FR-79)
- **PFS-2102.013:** migration: saved-state probe assertions require the correct
  numeric value, including sign and exponent. A substring of another number
  no longer verifies a command; re-run probes whose old evidence depended on it. (FR-25)
- **PFS-2102.033, PFS-2102.028:** migration: an unsupported prelude argument or
  an exception in an effect instrument records the affected probes as
  `unprobed` instead of terminating the probe run. (FR-25)
- **PFS-2102.005:** migration: `WingSpec` and `BladeSpec` refuse a cambered
  four-digit section with a zero camber-position digit at construction. (FR-27)
- **PFS-2102.003:** migration: executable identity is `unknown` when the version
  registry has no build number, even if the executable prints one. Record a
  build from identity evidence before treating the executable as confirmed. (FR-25)
- **PFS-2102.030, PFS-2102.010, PFS-2102.002:** migration: malformed compatibility
  reports and unreadable physics evidence now raise `QaEvidenceError`.
  Invalid reference fields are refused through the same error type.
  `pyfs-qa probe` reports missing executables and evidence refusals with exit 2;
  `pyfs-qa cost` reports unreadable manifests with exit 2. (FR-25)
- **PFS-2085.017, PFS-2102.007, PFS-2102.009:** migration: physics reduction
  refuses mixed executable identities, unknown incidence, and a PHY-01 polar
  without both two distinct angles and a 4-degree point. A failed case reduction
  is recorded as a case error; a failure after execution is reported as such. (FR-26)
- **PFS-2102.015:** migration: report labels must be portable file-name tokens,
  without separators, whitespace, control characters, or Windows-forbidden
  characters. Invalid labels are refused before the solver starts. (FR-25)
- **PFS-2102.036:** migration: a relative reference band centred on exactly zero
  is refused. Drift reports such a baseline without a reference band. Reference
  updates refuse a zero-centred relative band before replacing the reference. (FR-26)
- **PFS-2085.016, PFS-2102.011 (review correction):** migration: reference
  promotion checks the source report itself for unconverged steady points,
  including the steady half of PHY-06. Historical reports are checked too;
  completed unsteady points remain eligible. Incomplete paired-polar reports
  are refused. (FR-26)
- Far-field post now uses the planning selector grammar, including numbered
family stems and nested aliases. Missing Trefftz A families each receive their
own section distribution, so their exported loads can be attributed and posted. (FR-455).

- Trefftz C converts `Cp_ref` with the recorded reference dynamic pressure.
Its Bernoulli diagnostic changes when the reference and freestream speeds
differ. The public `bernoulli_residual` return documentation now states the
integrated Betz-Maskell diagnostic in N. (FR-453).

- Truncated and invalid wake count headers produce named reader refusals and a
far-field post skip. The signed shed-circulation requirement and its verification
now agree with the definitions page and the recorded wake evidence. (FR-452).
- post help states the overwrite default once and explains confirmation controls; geometry build protects outputs used as run inputs (FR-397, FR-471; PFS-2081.110, API-001).
- matrix geometry aliases name their ledger-backed removal in v1.0.0 (FR-477, NFR-20; PFS-2081.111, API-002).
- the new external FSI command and its generated callback use only --out; external help carries no requirement id (FR-462; PFS-2081.113, PFS-2081.114, API-004, API-005).
- Setup family lists can omit absent numbered siblings on sector geometries; the strict missing-family option still refuses them. (FR-435).
- OBJ-only geometry sweep previews print the OBJ filename used by matrix rows. (FR-472).
- Geometry builds refuse unowned partial and mesh sibling folders. Retrying an owned partial build archives its evidence under `.partial.previous`; rebuilding a mesh replaces only recorded outputs and preserves other files. (FR-471).
- External FSI refuses input and output names reserved by the coupling and checks structural node digests before staging and before every structural program call. Each call records the staged node digest. (FR-462).
- Far-field bit parity explicitly excepts the approved right-handed z-axis moment sign correction. All other baseline results remain exact. Verification is supported on Windows AMD64 with CPython 3.12 and numpy 2.5.4; other platforms are unverified. (FR-457).
- Trefftz B's requirement now defines the wake export as signed shed circulation
at strip edges, accumulated to bound circulation at strip midpoints. A wake
line value must not be supplied directly as bound strip circulation. This
corrects the requirement to the existing reconstruction and native fixtures. (FR-452).

- Planning resolves the far-field plane and lattice once, by frame and by the exact laid-out points: a declared `[[probes]]` shape identical after layout is reused (a key stated at its default is the same geometry), and a `[farfield]` table stating no geometry reuses the one declared lattice or rectangle that qualifies (FR-455 R2, PFS-2081.56).
- Post matches every exported far-field position to the recorded layout, each set exactly once, and integrates with the recorded grid; a set it cannot match is a named skip. A record without a layout is matched to the table as it stands, by shape for the plane and a frame's lattice (FR-455 R4, PFS-2081.58).
- Trefftz A warns, naming the families and both lifts, where the traced families' lift departs from the solver's CL by more than 5 percent (FR-451 R13, PFS-2081.96).
- The far-field comparison columns `CDI_NEAR_PRESSURE` and `CDI_NEAR_VORTICITY` read the first column of the printed drag split, `CDp` on 26.125 (FR-456 R2, FR-423, PFS-2081.98).
- Failed geometry audits retain the built outputs and record in the partial
folder and promote nothing, including when rebuilding with `--overwrite`.
The geometry build command exits 1 and prints the retained inspection paths. (FR-471).

- Matrix planning refuses legacy or incomplete geometry build records with a
message naming the record and missing input key, instead of raising KeyError. (FR-473).
- FR-471 R2: Geometry builds set the simulation length unit and mark trailing
  edges before saving the FSM and exporting the OBJ. The OBJ now always uses
  the explicitly stated unit, independent of the solver's initial default.
  `EXPORT_SURFACE_MESH` preserves the current script phase, so it may follow
  unit setup and `SAVEAS` as well as geometry operations.
- REL7-001, FR-471 R2: Generated OBJ sidecars now state the exported metre
  unit instead of the source mesh's import unit. Millimetre-source builds
  retain their physical dimensions on re-import and pass valid trailing-edge
  audits for both OBJ-only and FSM-plus-OBJ outputs.


### Fixed

- Trefftz-plane planning refuses a spacing that leaves fewer than three points on either axis, naming the spacing and half extents to adjust, before a solver run produces a plane that post cannot integrate.
- The PDF release receipt builder reads the cheatsheet build log from the
  checkout selected by `--repo`, so another checkout's stale log cannot be
  paired with the rebuilt PDF (NFR-46, REL10-001).

- External FSI refuses aliases of reserved files, including `call.json.` and names ending in spaces, when reading inputs, planning and executing a call. On Windows the archive's call record could overwrite a structural program's output while the call reported success (FR-462 R3, R4, REL8-001).
- PFS-2089.006: Public action-export renderers require explicit keyword-only version.
- PFS-2104.031: Walltime rescue respects EXPORT_LOG and LOG_OUTPUT routing.
- PFS-2104.039: Walltime rescue respects disabled log export.
- PFS-2095.041: Quasi-steady export thresholds are refused as steady-run thresholds.
- PFS-2104.004: Original hub copies preserve the placed origin and basis; unknown placement is refused.
- PFS-2104.005: Flat-row blade frames use the declared rotor hub and blade datum.
- PFS-2104.034: Negative blade datum directions retain their sign in hub axes.
- PFS-2104.007: Raw wake nodes and tolerance use the simulation length unit.
- PFS-2104.008: Vector-shaft MOTIONS hubs align local Z with the shaft.
- PFS-2104.009: Steady survey imports honor scale and frame; unsupported transformed surface surveys are refused.
- PFS-2104.010: Quasi-steady FFT native inflow uses the same simulation unit as the builder.
- PFS-2088.011: Each rotor passage product uses that rotor averaging span, including the fallback turn.
- PFS-2095.006: Signed RPM is treated as a magnitude for windows; stationary step windows have no revolution.
- PFS-2095.007: Uninterpretable averaging windows become post skips and invalid declared windows are refused at build.
- PFS-2098.002: Public export and reduction windows clamp to run length like recorded windows.
- PFS-2100.022: Recorded averaging-window text identifies clipping to run length.
- PFS-2104.011: Rotor block blade count takes precedence; contradictory row counts are refused.
- PFS-2093.009: Averaging windows must contain one valid positive count.
- PFS-2093.010: Unsupported WALLTIME suffixes name the full supplied unit.
- PFS-2095.042: NCPUS accepts integral decimal text such as 4.0.
- PFS-2097.003: Angles and body rates refuse nonfinite values with named row errors.
- PFS-2097.014: Resolved angles, body rates and wall clocks require finite numbers.
- PFS-2097.015: Additional iteration counts must be whole; additional revolutions round before ceiling.
- PFS-2097.004: Restart counts must be finite and positive; iteration counts must be whole.
- PFS-2104.012: Steady sweep builds apply ordinary build validations and boundary-layer frame stamps.
- PFS-2104.041: Every steady sweep section product receives its loads frame.
- PFS-2104.043: Body-rate sweeps run separate jobs; grouped scripts refuse changing rates.
- PFS-2104.037: Grouped motion restatements refuse duplicate later rotor creation.
- PFS-2104.003: Export thresholds and counters honor CLOCK_MOTION.
- PFS-2096.003: LOG_OUTPUT cannot overwrite any other exported output.
- PFS-2104.006: Undeclared custom inflow units outside metre simulations yield unknown coverage and a warning.
- PFS-2104.033: Normal probes are created for averaging-only export windows.
- PFS-2104.036: Steady sweep points replace the prior point probe objects.
- PFS-2104.040: Steady sweep points replace the prior point pproc probe objects.
- PFS-2104.038: Named-frame steady probes use normalized orthogonal axes.
- PFS-2105.027: Steady field layout records reference coordinates and preserves declared frame separately.
- PFS-2104.042: Every quasi-steady clocking executes row raw phase commands.
- PFS-2081.19: Passage cuts use cumulative physical boundaries without repeated rounded-step drift.
- PFS-2081.20: Rotor revolution spans use exact angular steps when declared.
- PFS-2081.33: A missing averaging clock is recorded as a post skip; its documentation now agrees.
- PFS-2093.001: Ignored matrix VELOCITY emits a warning naming TASmps or MACH as the velocity source.
- PFS-2095.008: Zero-RPM explicit clocks build without division by zero.
- PFS-2097.005: Explicit time step and iteration counts must be positive.
- Correct indexed mesh boundary lookup, station roundoff handling, odd-grid harmonic coverage, phase origins, and right-handed in-plane moments.
- Preserve requested post-processing diagnostics in quiet mode and require meaningful scales for aerodynamic counts.
- Preserve manual chapter bytes during version insertion and recover registration writes without overwriting unrelated temporary files.
- Require complete probe execution evidence, correct surface-section export filenames, and use the configured probe timeout in the Python API.
- Tighten release fragment folding, directed parity exceptions, mutation verdicts, and temporary mutation byte restoration.
- The tier-3 maintenance programs `tests/tier3_licensed/actions_probe.py` and `duct.py` start as scripts from
  another working directory with no `PYTHONPATH` setting.
- `tests/tier3_licensed/mesh_routes.py` applies the same relative `1e-9` rounding slack to its unit-conversion
  verdict and its route comparisons, so a gap of exactly one printed unit reports `IMPORT CONVERTS`.
- `tests/tier3_licensed/rotation_null.py` resolves the simulation ID from the leading token of each point name, for
  both angle signs, and scores the recorded products instead of raising `KeyError`.
- The measured-rate table again names the pitch and roll/yaw measurements in
  readable language after internal report locators were removed (FR-101).
- The additional-post guide again names its public skip reasons, which had
  been removed with internal test citations (FR-111).
- Integration guards follow the documented post confirmation controls and
  geometry command deprecations, retain the guarantee evidence outside public
  prose, and record the current architecture and type-check measurements
  (FR-397, FR-477, NFR-13, NFR-27).
- FR-68: a row stating `BLADES` equal to its rotor block's families times
  `PERIODIC_COPIES` (one meshed blade of a periodic rotor) plans again; any
  other disagreement with the block is still refused (PFS-2104.011).
- The FR-419 text in the functional requirements is valid UTF-8 again
  (it had been written double-encoded).
- FR-460: a pproc asking for surface streamlines exports them in the export
  block of the point, after the off-body analysis commands, where the
  surface-streamline export now belongs by its phase; it was emitted right
  after generation and the script was refused for an analysis command after
  the export phase.
- The stale-extraction message now names the full command, pyfs-matrix post <matrix stem> --additional-pproc, which the CLI accepts; the old text omitted the matrix and was refused.
- The frozen-window message names the rotor table by the one builder of its file name, with the alias sanitised, so the file named is the file written.
- A windowed rotor row whose average cannot be made into coefficients is left out of the table with its reason stated, instead of being written.
- The J-mismatch rotor warning now compares CLOCK_MOTION with the rotor alias ignoring case, so differently cased aliases no longer raise a false warning.
- A rotor record that states no Mach now takes the simulation's Mach, or NA where none is stated, never 0.0.
- An acoustic export that cannot be read or written is now skipped per point, under acoustics/<stem>_acoustics_summary.csv in products.json, so each point keeps its own reason.
- Unsteady harmonics and disc maps now end at the last step actually written, for example after a wall-clock stop, never at the planned last step.
- For an OBJ geometry the mesh-faces warning no longer suggests --overwrite; it points to the manual route in docs/mesh-inputs.md. A saved simulation still gets --overwrite.
- Recorded polar file-name helpers now raise ProductError, not a bare ValueError, when the group is a name; pass the group number, or use swept_polar_file_name.
- read_csv_table now reports the file's own line number in errors when lines are skipped before the header.
- Acoustic tables are written at round-trip float precision instead of five decimals. Rebuild acoustic tables to recover small amplitudes and exact time samples.
- A calibration correction now also invalidates derived columns that depend on the corrected components: ETAW now includes CN and CS, and THRUST, TORQUE and the rotor-state columns read NA unless their source forces are stated.
- read_custom_polar_format raises ProductError naming the line for non-numeric values or a bad reference count. It accepts non-ASCII input and transliterates its title, matching the writer.
- The generated input glossary page keeps the line endings the page already has, so a CRLF checkout is no longer rewritten with mixed endings on every plan or post.
- Mirroring an installed-frame table now also flips YMOM and maps azimuthal *_PHASE_DEG columns to their mirrored angles. C_PHASE_DEG and S_PHASE_DEG retain their transfer-function phases. Rebuild installed-frame copies from their source tables.
- Blade-view harmonics refuse a negative X rotor axis; specify positive X and signed omega.
- Probe fields, reductions and the probe table now read the Time-step clock through one reader; native fields are refused unless their steps are finite, whole and strictly increasing.
- At nonpositive free-stream velocity, plots coefficient columns read NA and post warns; physical forces remain exported values.
- write_probe_field and write_recorded_probe_fields test every destination first, so an existing file refuses before anything is written, not after a partial set.
- products.json is now written atomically, and an interrupted write leaves no truncated file; a cut-off manifest is named with its remedy (post again without --sims) instead of a bare JSON error.
- An unknown matrix stem is refused before post/<stem>/ or its log files are created.
- Section radii and torque arms are now measured from the hub for geometry-frame cuts. K_1P reads NA, with a warning, where the recorded frame and hub cannot place the station.
- A clocking export without a positive reference velocity is now skipped with its reason named, instead of being read at the free-stream velocity.
- The rotor table's ETAW sign is now fixed once per rotor against body +x, so it no longer flips between alpha -2 and +2 for a shaft square to the stream.
- Rotor table rows that state no ALPHA or BETA now write NA for shaft angle and ETAW, with a warning, instead of assuming level flight.
- A rotor row whose loads export states an unrecognised analysis frame is now refused with the frame named, and static points warn that rotor coefficients except J read NA.
- Warnings raised by the pproc builder while matching section distributions no longer appear in post output.
- Section-distribution tables now keep only stamped files inside the record's export window; files outside it are named in skipped.
- The sections series steps_tabled now lists only steps that produced rows; a step whose export declared no sections is no longer listed.
- The wide settings table no longer carries the fill sentinel in f<id>_value; a list-valued flag keeps its length, not 999.
- average_surface_exports now raises ProductError when the window ends before it starts, instead of failing later on an empty range.
- write_surface_average now tests both destinations first, so an existing file raises ProductExistsError before either the Tecplot or VTK file is written.
- Integrated tip Strip_length, Fx_int, Fz_int and My_int increase by the missing half strip; rebuild post products.
- On 26.125 exports, post.log now warns, once per point, for each surface on the vorticity drag list whose CDp is exactly 0 (the solver declined it, as earlier builds print CDi 0), naming the surface and the build. This replaces the former warning that the rule was not applied; build 26.124 cannot discriminate.
- docs/geometry.md states that the CAD section loft route is refused on 26.124 and 26.125 (CAD_CREATE_IMPORT_CURVE_TXT is broken there, RPT-166) and that the CCS route is the working one.
- Surface parsing reports out-of-range VTK polygon integers as malformed
  output, so translation records the problem instead of aborting with an
  uncatalogued overflow.
- Reusing a surface translation without a native source verifies its data
  against a fresh translation as well as checking its source and frame.
- A `TK` pin is the temperature of the whole flow state: the speed of sound (`sqrt(gamma R T)`), the Sutherland viscosity, the Mach to velocity conversion, the derived Reynolds number and the density now follow it, as they follow a `dISA`.
- The emitted density, pressure and temperature satisfy `p = rho R T`: a density solved from `REmi` or pinned by `RHOkgm3` is emitted beside its own ideal-gas pressure, and a `PPA` pin sets the density at the state's temperature.
- A refined level whose kept-row trailing edge was detected names its points file in its boundaries file (`file = "<level>.te.txt"` in place of `detect`) when every family the detection route covers was detected, so the run marks the line the refinement kept; otherwise a warning names the points file the run does not read.
- Audit gate G4 fails a trailing-edge line that a source chain no longer reaches (a shortened chain), and reports the level's and the source's trailing-edge lengths.
- omitted s_ref names the reference area and m2 unit without introducing a default area (FR-457; PFS-2081.112, API-003).
- 6DOF documentation lists case-sensitive freedom keys and force enums (FR-461; PFS-2081.115, API-006).
- the geometry build row-copy refusal names both required CLI options (FR-472; PFS-2081.116, API-007).
- Far-field post took a frame's lattice as the last points of the export and the plane by its point count, so a reused frame lattice followed by another probe entry, or a plane changed to another grid of the same count, was integrated with the wrong samples or the wrong area (FR-455 R4, PFS-2081.58).
- The far-field products of a `qsteady_rotor` point were skipped ("states no speed in the point's record"): the hub speed is read from the row's own quasi-steady record, as every other product reads it, signed once by the rotor's hand (FR-453 R8, PFS-2081.93).
- `CDI_NEAR_PRESSURE` and `CDI_NEAR_VORTICITY` were `NA` on every 26.125 point (FR-456 R2, FR-423, PFS-2081.98).
- Far-field post matched an unsteady run's probes without their recorded frames, taking the first coordinate convention that matched, so a declared lattice of a translated frame followed by a reference-frame entry at its reference positions read that entry's velocities. A set is now matched only among the points of the frame it was recorded in, in that frame's coordinates, and a set found twice is refused (FR-455 R4, PFS-2081.58, PFS-2081.102).
- The far-field matching tolerance grew with the distance from the origin, so a plane of another grid far from the origin was integrated with the recorded area. Each coordinate is now compared within the export's own printed precision, and a layout that precision cannot resolve is refused (FR-455 R4, PFS-2081.103).
- The plan said a rotor's Trefftz C added probe points while it reused the declared lattice the ledgers reuse; its state now follows the lattice it reads (FR-455 R4, PFS-2081.101).
- A declared `[[probes]]` lattice or plane the far field reused on an unsteady row kept only the histories it stated, so a `VX`-only declaration left `VY`, `VZ` and `CP_REF` absent and the balances `NA`. The plan now adds the missing histories at the same vertices, in the entry's frame, records them as `plots_added` and states their count (FR-455 R9, PFS-2081.99).
- Planning reused a declared section distribution over several families, or `all`, for Trefftz A while post traced only a block of one named family, so post skipped and said a new run would add the distribution. Plan and post now share one rule: a block cuts one family (`all` on a geometry of one family counts), and an aggregate of several covers none, so the plan adds their own (FR-455 R2, PFS-2081.100).
- An odd azimuth count refused the harmonic order just below half of it (order 6 on 13 azimuths) and so kept the sole declared lattice from being reused; the aliasing rule is now 2 m_max >= n_psi at load and in planning (FR-454 R2, FR-455 R2, PFS-2081.107).
- OBJ-only deflection sweeps now retain solver meshes until the required sweep overlay is produced. Unreadable or empty selected surfaces give an explicit failure, and a previous overlay cannot appear current after a failed build (FR-470 R1, FR-472 R7, PFS-2081.108, REL4-001).
- Filtered sweeps keep the original one-based angle_deg positions in the overlay's variant cell labels, including the third angle and noncontiguous selections (FR-472 R7, PFS-2081.109, REL4-002).
- Refuse an existing sweep overlay without `--overwrite`, including disjoint `--only` selections. Authorized replacements retain the old overlay as `.previous` evidence and publish the new overlay atomically (FR-471 R9, FR-472 R7, PFS-2081.117, REL5-001).
- Sweep overlays support the same exported OBJ fallback as individual previews for quadrilateral saved meshes, preserving control-surface families and original angle ordinals (FR-472 R7, PFS-2081.118, REL5-002).
- The `strip_edges` documentation now describes shape and ends-option checks, trace-order coordinates that may be constant or descending, and nonfinite propagation (FR-451 R3, PFS-2081.119, REL5-003).
- Geometry preflight checks every promoted artifact, including scripts, logs and sidecars. Sweep variants remain staged until all solver runs, audits and the overlay succeed, preserving prior outputs on failure (FR-471 R9, FR-472 R7, SWEEP-01, SWEEP-02).
- A geometry build, one body or every variant of a sweep, is one transaction: every geometry is built and judged in its partial folder, and nothing moves until all of them passed their audit and the sweep overlay is written. A record kept in a partial folder now names its files where they are, including for a variant that passed beside one that failed; the command says why such a variant was not promoted, offers `geometry accept` for promoted geometries only, and `accept` refuses a partial folder. Each record is written after its files and the overlay after the last variant, so an interrupted build never leaves a record naming an absent file, and `--overwrite` completes it (FR-471 R3, R8, FR-472 R8, FR-473 R1, PFS-2081.120, REL6-002).
- An external FSI input can no longer declare an input or output under a name the archiving step owns, such as `call.json`, which the step's record silently overwrote in every call's archive. The name is refused when the input is read, at plan, and by the step before the program runs (FR-462 R3, R4, PFS-2081.121, REL6-001).
- `pyfs-workspace init` on a bad root prints the refusal and exits 2 (PFS-2095.059).
- Staging replaces a dangling inputs link, every link removal falls back to a copy, a failed archive leaves no fragment, and collection names files by `collection_name` (PFS-2095.056, PFS-2095.062, PFS-2096.010, PFS-2094.042).
- `--cost-file` and `--hpc` end with the command that set them (PFS-2094.045).
- A cost flag counts only when its row value is True or ENABLE (PFS-2094.046).
- The cost file refuses a zero, negative, text or non-finite reference figure or curve entry, naming the table and key (PFS-2097.019).
- An encrypted or damaged workbook, and a short bridge record, are refused as `ExcelSyncError` (PFS-2095.060).
- Excel sync strips the MATRIX and POL cells, so `1001 ` no longer appends a duplicate row (PFS-2096.025).
- A reference artifact's `[frames]` table or non-list aliases are refused by name (PFS-2095.058).
- A manifest row whose `points_ran` entry has an unknown status or a non-text tag is unreadable when read (PFS-2093.005).
- POL renumbering counts compacted `sim_<id>.zip` and batch simulations as taken (PFS-2085.020).
- `rename_group_products` and `unmapped_group_numbers` read only products under `post/`, never links (PFS-2096.012).
- `write_inventory` quotes boundary names and the file name as TOML strings (PFS-2095.034).
- A free-space recipe is checked whole before its first step: unknown keys, shapes, statuses, extensions, actions and `keep_latest` are refused naming the recipe and table (PFS-2093.007, PFS-2096.028, PFS-2097.020).
- Sync refusals name the keyword `source (CLI: --from)` (PFS-2100.018).
- Trailing-edge extraction accepts a numpy integer section count (PFS-2095.061).
- A job-end glob that cannot be formatted with the job's values warns instead of keeping the batch running silently (PFS-2094.050).
- Cleaning a held saved simulation is refused naming the file and leaves no temporary file (PFS-2099.012).
- The ledger query readers raise `WorkspaceError`, as documented (PFS-2095.028).
- `ledger diff` finds a recorded script under its simulation folder (PFS-2103.039).
- A torn or malformed activity line, or a non-ISO timestamp, is skipped with a warning naming it (PFS-2081.25).
- A point card lists only its own archives (PFS-2094.020).
- A flat rotor row with a named `ROTOR_ORIGIN` keeps its row-setup keys out of the variables (PFS-2095.029).
- A refinement table stating only `keep_first_row` names the fix (PFS-2093.013).
- A refinement or trailing-edge points file that is not UTF-8 is refused (PFS-2099.004).
- An empty family selection is refused before anything is written (PFS-2099.005).
- cases.TEMPLATE_SETTINGS_LEFT_OUT and workspace.missing_log_warning are now public contracts for the post layer. (no requirement: PFS-2098.004 fix)
- Settings table adds an f<id>_kind column to distinguish enumeration codes from list lengths. Codebook version 1 retains its existing code meanings. (no requirement: PFS-2105.042 fix)
- `pyfs-workspace init` and `migrate-geometries` accept `--workspace PATH`, as every other subcommand but `archive` does; their positional root still works, and two different folders are refused (no requirement: PFS-2089.004 fix).
- A refinement file that selects a family with no `[families.<name>]` table warns, naming the family and the remedy, and `refine.json` records it under `missing_families_tables` (no requirement: PFS-2089.003 fix).
- `pyfs-workspace archive SIM_ID --workspace ROOT` names the campaign folder like the other subcommands; the positional `archive ROOT SIM_ID` still works and warns that it is deprecated (no requirement: the archive subcommand takes --workspace like the others).
- A `--png` request without matplotlib raises `MissingExtraError` naming
  `pyflightstream[plot]` (no requirement: integration fix of the geometry
  stage's hand-written remedy).
- `minimal_workflow("26.125")` declares its one imported boundary, so its
  trailing-edge detection writes `SURFACES 1` and `1` (no requirement:
  follows PFS-2104.051).
- The export verdicts name four export commands of 0.40.0:
  `EXPORT_VOLUME_SECTION_2D_VTK` is excluded like its 3D sibling;
  `EXPORT_ALL_SURFACE_STREAMLINES`, `EXPORT_6DOF_TRAJECTORY` and
  `STABILITY_TOOLBOX_EXPORT` are owed a parser (no requirement: export
  classification).
- PFS-2084.004, PFS-2084.005, PFS-2094.040, PFS-2100.019, PFS-2104.032, PFS-2104.035 (no requirement: identifiers retained from the correction fragment).
- Script.park_input_file applies the shared case-insensitive collision rule.
  Script.observe_commands records accepted emissions within a scope; cases use
  these public APIs and Script.entry instead of private builder state. (no requirement: shared script APIs for existing workflows).
- Matrix selection precedes build and artifact resolution; excluded rows do
  not refuse a missing default build or change the selected run's HIDDEN mode. (no requirement: correction of excluded-row handling).
- CSV coefficient columns now retain at least six significant figures when five
decimals lose precision, including small induced-drag values. Readers must
accept scientific notation. Settings retain their stated form and drift
percentages keep five decimals. The optional legacy custom polar format keeps
its external fixed-width contract, with up to five decimals and fewer when needed to retain a leading blank. (no requirement: preserve small coefficient values when writing CSV).
- Forced reruns support Windows archive paths longer than the ordinary path limit
and tolerate an output that disappears during archiving. An archive
failure retains the old manifest records, and a later failure restores any
superseded record for which no replacement was written. Existing output
archives remain available for recovery. (no requirement: preserve records during Windows archive failures).
- An unsteady simulation with no resolvable window keeps its group polars from the last time step, now labelled kind: instant in the table entries, and post.log warns once naming the simulation. (no requirement: PFS-2105.011 fix)
- Custom polar fields now always keep a blank before each number; long values may be written with fewer decimals or digits, and a value that cannot fit raises ProductError. (no requirement: PFS-2105.012 fix)
- The inflow result is renamed InflowStationHarmonics. The old inflow_tools.StationHarmonics import warns and remains available until 1.0.0. The loads-harmonics class keeps its name. (no requirement: PFS-2089.007 fix)
- Native file lists are now relative to the products folder, matching product keys. Resolve these paths from the folder containing products.json. (no requirement: PFS-2089.001 fix)
- Sections measurement expected and emitted now list all block counts, including duplicates. (no requirement: PFS-2105.021 fix)
- Small dimensional CSV values retain significant digits where five decimal
  places would lose precision. This covers viscosity, time (including the
  native plots clock), positions, sectional loads, velocities, boundary-layer
  lengths, and dimensional rotor and group columns. Coefficient precision
  follows the significant-digit rule above. Readers must accept scientific notation in physical columns. (no requirement: PFS-2105.041 fix)
- A probe history containing `NA` or blank cells keeps its other values and
  produces a probes table. Previously one such cell could skip the whole table. (no requirement: PFS-2105.016 fix)
- Malformed recorded reduction windows are listed under that reduction's
  `skipped` key instead of aborting the post. Each window must contain two
  bounds, the first and last solver steps. (no requirement: PFS-2095.016 fix)
- Truncated VTK vector blocks raise `IncompleteOutputError`; malformed vector
  rows and non-UTF-8 frames raise `MalformedOutputError`, instead of raw Python
  indexing, conversion or decoding exceptions. (no requirement: PFS-2095.020 fix)
- A failing post keeps its original exception if a log write, log close or
  interrupted-manifest write also fails, including when the log reader sees
  partial JSON from that failed rewrite. The secondary failure is attached
  as an exception note. A log failure after a successful post still raises. (no requirement: PFS-2086.002 fix)
- A rerun whose export now declares zero sections or zero probe points retires
  the previous table under both archive settings. Under `--force-overwrite` it
  removes the old file and records the skipped product. (no requirement: PFS-2100.004 fix)
- Harmonics now require angular coverage as well as distinct sample counts.
  See [the fit definition](definitions/the-per-station-harmonics.md) for the
  180-degree maximum-gap rule, omitted terms and `HarmonicFit.reason`. (no requirement: PFS-2086.007 fix)
- The CLI scheduler regression now exercises the scheduler on Windows and isolates its selected profile. The mark-failed mutation test follows the per-point implementation. Command parsing, record marking, renaming and sweep collection retain their behavior while shared steps are factored into helpers to satisfy source limits (no requirement: test and internal helper changes, no behaviour change).
- Workspace storage and batch commands read one end rule for a grouped job: the end record, the job log, every `job_end_files` glob, or a point whose wall-clock state says it fired; delete-sims, free-space and sync now treat a clock-stopped batch as ended, as collect does (no requirement: PFS-2094.041, PFS-2094.044 fix).
- Sync and free-space share one log-name rule: `FS_runtime_output.txt`, `FlightStreamLog.txt`, `*_log.txt`, `*-log.txt` and `*.log`, in any case (no requirement: PFS-2087.002 fix).
- `ledger diff` normalises each executed script against its own run root and words a changed command as `a ...` and `b ...` (no requirement: PFS-2103.013 fix).
- `show` reads only the end of an evidence file and reports a binary file by size and sha256 (no requirement: PFS-2101.004 fix).
- `log --sims 20` no longer selects simulation `20-b`; a row's own `sim_id` or `sims` decides before its text (no requirement: PFS-2094.043 fix).
- A thin blade's rows all run from the leading edge, and a blunt trailing edge ends the mean line at the midpoint of its base (no requirement: PFS-2099.001, PFS-2099.002 fix).
- A thin blade cut from a multi-body OBJ carries only the mesh operations that act on it, and names the ones left out in its sidecar (no requirement: PFS-2099.003, PFS-2099.013 fix).
- Refined meshes order faces within one source face by vertex index, then distance, so a millimetre mesh orders as a metre one does, and a one-row or one-column grid is written in the source's own run (no requirement: PFS-2099.019, PFS-2099.018 fix).

### Removed

- `farfield.rothalpy` and `farfield.irreversible_deficit`, with no deprecation release: both apply to an Euler CFD field, where total enthalpy and entropy exist, and no FlightStream output carries either; a call refuses, naming ITACA, where they went for evaluation (FR-458).
- `farfield.lattice_dataset` and `post.dataset_to_points`; a call refuses, naming the replacement (FR-457 R3).

## [0.39.0] - 2026-10-11

### Added

- **A grid can keep the spanwise width of its row of panels at another component**
  (FR-430). A grid family with a trailing edge asked to keep its first row refines the row
  between each end station that meets another component and the station next to it
  chordwise only, so the row's spanwise width and the mid-point of its trailing-edge edge are
  the source's at every factor; every other row is refined chordwise and spanwise as before.
  Three routes ask it and give the same level: `keep_first_row = true` in the family's
  `[families.<name>]` table of the refinement file, `pyfs-matrix refine --keep-first-row
  FAMILY[,FAMILY...]`, and `refine_mesh(..., keep_first_row=["Wing", "Tail"])`. An end
  station is an interface when an edge of it is shared with a family of another component.
  The trailing edge is the one listed in the points file, else the detected one, and the
  family's entry of `refine.json` states which (`trailing_edge`, `"points file"` or
  `"detected"`) and the kept end stations (`kept_rows`); a detected one adds
  `trailing_edge_points`, the mid-points of the line detected on the source, from which the
  audit counts the source's trailing-edge chains with the listed edges (G4), so a detected
  line that a listed edge continues is one chain. Refused before any work, ending
  "Nothing was written.": a remeshed, axial or circumferential, multiblock or unrecovered
  grid, a grid without a trailing edge or with no end at another component, a grid
  remeshed because it shares nodes with a grid refined first, kept rows that leave no
  spanwise interval, and a family the mesh does not hold or the selection leaves out.
- **`MAX_ITER_REACHED`, a terminal status for a steady point stopped at its requested
  iteration limit without settling** (FR-434, amending FR-46). It is recorded when the
  iteration counter of the point's evidence (the solver log, else the loads footer) equals
  the requested limit and the residual history of the solver log shows the final residual
  above the convergence limit. It is not a failure: the post writes every product of the
  point with one WARNING in `post.log` naming the point and the limit, `run --resume` does
  not run it again, `status` counts it apart from the converged points, and the cost
  estimate, `delete-sims` and the grouped collect read it as an ended run. The record keeps
  `iterations` for the counter reached and gains `iterations_requested`, written only for
  this status. A point that lacks either piece of evidence, and an unsteady point, keep
  `COMPLETED_MAX_ITER`.
- **A reference can declare the surfaces of a study, so one setup, pproc and reference
  serve every model of it** (FR-435, amending FR-275 and FR-73). A top-level `[study]` table
  of the reference artifact with one key, `surfaces`, declares the study's vocabulary. On a
  row citing such a reference, a name the vocabulary holds and the row's model does not
  carry is skipped, key by key, in the setup's `delete_surfaces`, `analysis_families`,
  `vorticity_drag_families`, `axial_separation_families` and `base_region_operations`
  boundaries and in the pproc's `base_regions` and `[groups]` members; the plan says each
  skip once per artifact, key and name as a WARNING naming every row concerned, and the run
  record of each point lists them in `skipped_names`. A name neither the vocabulary nor the
  model holds is a misspelling, and the row is BLOCKED naming the artifact, the key, the
  name and the vocabulary. A reference without `[study]` reads as before.
- **`pyfs.toml` and `pyfs.local.toml`, the workspace's defaults of the command options**
  (FR-436). `pyfs.toml` at the workspace root, meant to be versioned, and
  `pyfs.local.toml` beside it, this machine's overlay read over it key by key, hold an
  optional `schema_version = 1`, a `[defaults]` table (`fs_version`, `hpc`, `cost_file`,
  `runs`, `accept_unregistered_build`, `fs_exe`, `point_name`, `recipe`, `workflow`,
  `ignore_missing_families`, `check_frozen`, `progress_every`, `local`) and a `[log]` table
  (`console`, `pproc_warnings`). An option typed on the command line wins over
  `pyfs.local.toml`, which wins over `pyfs.toml`, which wins over the package default. A key
  that acts on one invocation, a key no command takes, `workspace`, another table, a value of
  the wrong type and invalid TOML are each refused before any work, naming the key and the
  file. `plan.json` and every run record name each value taken from a file and its source in
  `settings_sources`. `pyfs-workspace` reads the same files and takes the console level only.
- **The acceptance of an unregistered build by a file** (FR-436 R7).
  `accept_unregistered_build` in `[defaults]` accepts the installed build for the
  workspace, and `accept_unregistered_build = true` on a table entry of
  `inputs/executables.local.toml` accepts that entry's build only; the key is refused in
  `inputs/executables.toml`. The run warns as `--accept-unregistered-build` does, and the
  plan and the records name the source of the acceptance.
- **`--log-level quiet|normal|verbose` and the `--no-` form of every boolean a file can set**
  (FR-436 R5, R6). Every command that takes `--verbose` takes `--log-level`; `quiet` shows
  the errors, the final summary line and the package signature, and `logs/activity.log`
  keeps its full detail at every level. `--no-accept-unregistered-build`,
  `--no-check-frozen`, `--no-local` and `--no-pproc-warnings` set the option to false for
  one command whatever the files state; an option typed with its `--no-` form, and
  `--verbose` with another `--log-level`, are refused by the parser.
- **`pyfs-matrix refine --out DIR` and `pyfs-matrix audit-mesh --out FILE`** (NFR-45 R2),
  the option name their sibling commands use (`rebuild --out`, `pyfs-workspace ... --out`):
  the folder the level goes to, and the CSV of the audit's figures.

### Changed

- **A quoted `--sims` holding several ids is several ids** (NFR-45 R2). The commands that
  read `--sims` as one value (`mark-failed`, `rebuild`, `delete-sims`, `post`, `collect`,
  `status`, `log`) read a blank or a tab between ids as a comma: `--sims "2006 2007"` is
  the two ids 2006 and 2007, where it was the single id `20062007`. Every form accepted
  before (`2006,2007`, `[2006,2007]`, `2006, 2007`) reads the same ids.
- **A long automatic level tag is a summary and a short hash** (FR-433). A tag built from
  the selection keeps its form while it is at most 32 characters; a longer one becomes
  `R-<n>fam-<hash>`, the number of selected families and the first 8 hexadecimal
  characters of the SHA-256 of the canonical selection, so a selection of many families
  writes a folder name that fits on Windows instead of failing after its work.
  `refine.json` lists the selected families under `tag_selection` for such a tag. A
  family that keeps its first row writes `k` in its part of a short tag (FR-430 R8).
- **The refusal of a sweeper export with an unknown header names the column that differs**
  (NFR-45 R2): for each known layout, the first differing column with its position, the
  expected name and the name found, or the counts when the header is a prefix. The
  `mark-converged` help names the single quoted value and the mixed shape.
- **`refine` and `audit-mesh` refuse a `[trailing_edges] detect` the workflow refuses**
  (NFR-45 R3). Both read `detect` through the workflow's reader, so a shape it refuses (a
  word other than `"auto"`, a key it does not read, an empty surface list, `file` and
  `detect` together) is refused before any work in the same words, ending
  `Nothing was written.`; 0.38.0 ignored such a shape in the mesh verbs.
- **The user guide and the cheatsheet are built from the release sources** (NFR-46). The
  user guide compiles to its end, guide 04 compiles to the page count its source states
  with no overfull box, and each PDF names the release it was built from. The user guide
  PDF is available from the documentation downloads, and each of
  the two PDFs has its build log beside it.
- The mesh how-to and reference pages, the status pages, the reference artifact page and a
  new page on the workspace settings files describe the changes above (FR-430 to FR-436,
  NFR-45).

### Deprecated

- `pyfs-matrix refine --out-dir DIR` and `pyfs-matrix audit-mesh --csv FILE` (NFR-45 R2).
  Each is a deprecated alias of `--out` on its command, gives the identical result and
  warns once that it is deprecated; an alias given together with `--out` is refused, naming
  both.


### Fixed

- **A point submitted without a recorded list of its solver logs is still
  `RAN_MISSING_LOG` when its log is gone** (FR-413 R8). When a record carries no
  `submission["declared_logs"]`, the names of its solver logs are read from the job's own
  script on disk, so collect, the grouped collect and rebuild decide such a point as
  `RAN_MISSING_LOG` instead of waiting on it. A recorded list, an empty one included,
  stays authoritative and is never extended by the script's names.
- **A neighbour family the band covers whole is rebuilt whole at factor 1** (FR-431). When
  the band of two face layers beside a refined grid holds every face of an unchanged
  neighbour, the refinement wrote no level and stopped on an internal error; it now rebuilds
  that family whole at factor 1, as if stated `factor = 1`, `method = "remesh"`, warns once
  naming the family and its face count, and records in `refine.json` `"method":
  "rebuilt_whole"`, `"reason": "band_covers_family"`, `"band"` and `"faces"`.
- **A family rebuilt at factor 1 beside a refined side takes the spacing of the shared
  edge** (FR-432, RPT-164). The target size of the rebuilt family along the shared curve is the mean
  length of the new shared edges at each node, interpolated back to the family's own
  target over two face layers, so the edges crossing from that curve no longer stretch to
  several times the new shared edges and no face falls under the zero-area threshold of
  gate G1. `refine.json` records `shared_edge_target_m` (minimum, mean and maximum) under
  each rebuilt family and under the band of an unchanged neighbour; a family that shares no curve with a refined side is unchanged.

### Known limitations

- `MAX_ITER_REACHED` needs both the counter at the requested limit and a readable residual
  history: a point with no solver log, a run whose iterations are forced with no residual
  threshold, and a point whose evidence states no counter keep `COMPLETED_MAX_ITER`. A
  manifest holding the new status is refused by a 0.38.0 reader (FR-434 R2, R5).
- Keeping the first row holds a geometric invariant, the interface row's width and the
  place of its trailing-edge edge; it does not claim that a study holding it isolates the
  discretisation from every other effect of refinement (FR-430). The levels are verified
  offline on synthetic meshes; their confirmation on a real multi-component panel mesh is a
  release receipt outside the offline suite.
- The 8-character digest of a summary tag tells selections apart; it is not a guarantee
  against collision (FR-433 R3).

### Internal

- The tests of each requirement of the release carry its marker: FR-413 R8 by P0390-COLLECT,
  FR-430 by P0390-FIRSTROW, FR-431 by P0390-BANDSWALLOW, FR-432 by P0390-ZEROAREA,
  FR-433 by P0390-TAGLEN, FR-434 by P0390-ITERLIMIT, FR-435 by P0390-R02, FR-436 by
  P0390-R03, NFR-45 by P0390-REV38 and P0390-REV37, NFR-46 by P0390-PDFS.
  FR-413 is proved by the P0390-COLLECT tests.
  FR-430 is proved by the P0390-FIRSTROW tests.
  FR-431 is proved by the P0390-BANDSWALLOW tests.
  FR-432 is proved by the P0390-ZEROAREA tests.
  FR-433 is proved by the P0390-TAGLEN tests.
  FR-434 is proved by the P0390-ITERLIMIT tests.
  FR-435 is proved by the P0390-R02 tests.
  FR-436 is proved by the P0390-R03 tests.
  NFR-45 is proved by the P0390-REV38 tests (the 0.38 findings) and by the P0390-REV37
  tests; NFR-45 for the 0.37 findings: P0390-REV37.
- mypy recount 2026-10-11: 159 errors in 16 of 296 modules; the three new modules of 0.39.0,
  `workspace/_settings_file.py` and the two `workspace/_refine/_remesh_*` modules, are clean and not
  exempted (RPT-029).
- The registered findings of the 0.37.0 and 0.38.0 reviews are fixed, each with a test or
  a named page, or closed with a justification in the release's rigor register (NFR-45).
  The help of the simulation ids lives beside the one reader of `--sims`; the boundaries
  file's `[trailing_edges]` table has one reader; no private name crosses the package
  boundary of `pyflightstream.workspace`.
- PUSH-W12-QA-3: the history of the four FR-424 R7 cherry-picks that share one commit
  message is kept as published; a published branch is not rewritten, and the register
  records the justification (NFR-45 R5).
- R37-11: the original 26.125 probe-campaign exports behind the two fixtures of
  tests/tier1_offline/fixtures/s10_26125 were not found, so the fixtures are not compared
  with the originals byte for byte; their recorded source hashes in PROVENANCE.md stand
  (NFR-45 R5).

### Migration

- Read [Migrating to 0.39.0](docs/migrating-to-0.39.0.md). Nothing is removed. A
  workspace without `pyfs.toml`, `pyfs.local.toml` and a `[study]` table reads its inputs
  as before; the changed readings are the new status `MAX_ITER_REACHED`, which a 0.38.0
  reader refuses, a quoted `--sims` of several ids, and the summary tag of a long
  selection. `--out-dir` and `--csv` of the mesh verbs are deprecated aliases of `--out`.

## [0.38.0] - 2026-10-06

### Added

- `pyfs-matrix refine MESH [FACTOR] [--families A,B] [--chordwise F] [--spanwise F]
  [--config FILE] [--out-dir DIR] [--overwrite]` refines or coarsens a panel mesh from its
  OBJ into a new geometry folder, a level, `<out-dir>/<stem>_<tag>/` (by default beside the
  folder holding the source), and never modifies the source or its folder. FACTOR multiplies
  the intervals of each index direction of a grid family (2 doubles them, 0.5 halves them)
  and divides the target edge length of any other family; `--chordwise` and `--spanwise`
  replace it in one direction of the grid families, and `--families` selects the families to
  change. A family whose faces form a structured grid (a sheet, or a tube whose ends are open,
  closed by a pole fan or closed by a zipper) is resampled by a cubic spline that keeps the
  trailing edge, the leading edge and the end stations, and is written in the source's face
  order; any other family is remeshed into triangles projected onto the source surface,
  keeping open boundaries, the trailing edge and ridges as curves. The level holds
  `<stem>_<tag>.obj`, the trailing-edge points file rewritten from the new mesh, the
  boundaries file naming it, `<stem>_<tag>.refine.json` (per family the method, the reason,
  the layout and the counts before and after) and the audit. The tag is `R2`, `R0p5`,
  `R1c1p5s0p7` or `R-<family><factor>-...`, or the file's `[refine] tag`. Every refusal comes
  before any file is written and ends with "Nothing was written."; remeshing needs the
  `geom` extra. From Python: `pyflightstream.workspace.refine_mesh`, which returns a
  `RefinedMesh` (FR-424).
- The refinement file, `--config FILE` or `<stem>.refine.toml` beside the mesh, read for the
  factors when the command gives none: `[families.<name>]` tables with `factor`, `chordwise`,
  `spanwise` and `method` (`"auto"`, `"grid"` or `"remesh"`), and `[refine] tag`. A family
  that shares nodes with a refined grid is rebuilt on the grid's new nodes, an unchanged one in
  a band of two face layers, so the level stays one welded mesh with the source's open
  boundary loops. `[components]`, `NAME = ["A", "B"]`, writes several families as one family
  of the output OBJ and names it in the level's boundaries file: the dummy families that keep
  a region structured in the pre-processor reach the solver as the component (FR-424,
  FR-425).
- `pyfs-matrix audit-mesh OBJ [--against SOURCE] [--csv FILE]` audits any OBJ, alone or
  against its source, and writes `<stem>.audit.json` beside it: the gates G1 to G6 (topology,
  orientation, open boundary loops, trailing edge, shared nodes, the faces of a grid at factor
  1), relative checks of the 95th percentiles of skewness, warp and size growth against the
  source's, and figures reported and never judged (aspect ratio, the pre-processor's quality
  counts, the face quality ratio, faces on the plane y = 0). It exits 0 when every gate and
  check passes, 1 when one fails (the audit is still written) and 2 on a refusal; `--csv`
  writes one row per family and figure. Every `refine` audits its level against its source
  the same way and reports a failure as a warning. From Python:
  `pyflightstream.workspace.audit_mesh`, which returns a `MeshAudit` (FR-426). A level
  written with `[components]` is audited against the union of each component's members in the
  source, and a figure within 1e-6 of a limit or a floor meets it.
- A smooth tube, a tube of quadrilaterals with no trailing edge and no edge sharper than the
  ridge angle, is a grid family: its seam is the lowest source node index on its first end
  station, its circumferential direction is a periodic cubic spline, it writes no
  trailing-edge points, and at factor 1 it is the source (FR-424 R15).
- A multiblock family, an all-quadrilateral family cut into four-sided patches along the grid
  lines through its singular nodes, is recovered and resampled patch by patch with each shared
  side resampled once, so neighbouring patches hold the same nodes; `refine.json` reports the
  layout `multiblock`, the patches and each patch's rows and columns, and `--chordwise` and
  `--spanwise` are refused on it, naming it (FR-424 R16).
- `elements = "quad-dominant"`, in a family table or in `[refine]`, pairs the remeshed
  triangles of a family into convex quadrilaterals (angles 30 to 150 degrees, warp at most 10
  degrees), never across a curve, and reports the quads, the triangles and the quad share per
  family; `"triangles"` stays the default, and the key is ignored on a family that resolves to
  a grid (FR-424 R17).
- `[periodic]` in the refinement file, `axis`, `origin` and `copies`, refines a periodic
  sector so that its two cut faces still match node for node; a source whose cut faces do not
  match is refused naming the largest distance (FR-427).
- `axial`, `circumferential`, `axis` and optionally `origin` in a `[families.<name>]` table
  refine a body (a fuselage, a nacelle, a spinner) along its axis and around it
  independently; the tag carries them as `a<axial>t<circumferential>` (FR-428).
- `derive_thin_blade`, `ThinBlade` and `thin_blade_path` are public names of
  `pyflightstream.workspace`: a script derives the thin blade of `pyfs-matrix degenerate` with
  the command's files and refusals (FR-429).

### Changed

- **`pyfs-matrix degenerate` calls the public `derive_thin_blade`.** The command calls
  `pyflightstream.workspace.derive_thin_blade`; its files and its refusals are unchanged, and
  `pyflightstream.workspace._degenerate` stays importable with the same objects (FR-429).
- The Origin lines of the SRS that quoted a person or spoke in the first person name the
  scope item, the plan node or the report instead; no other text of a box changed (NFR-43).
- The `pyfs-matrix` cheatsheet names `refine` and `audit-mesh` with every option, and is one
  ten-page guide again (FR-328). The guides explain the grouped run: `plan` and `run` with
  `--batch N` or `--polar-sweep`, the batch folder and its collect, what a grouped plan leaves
  out, and `--hpc` among several profiles (FR-410).
- The mesh how-to and reference pages describe refining a mesh and its refinement file,
  and the audit's gates, checks and exit status (FR-424, FR-426).

### Known limitations

- The audit's relative checks warn only when a level's 95th percentile exceeds its limit:
  the skewness above the source's plus 0.05, the warp and the size growth above the larger
  of the source's and 10 degrees or 2 (FR-426 R3). A body refined with different `axial` and
  `circumferential` factors stretches its faces and can exceed the skewness limit: on the
  tested cylinder, axial 2 with circumferential 1 and the reverse both warned (95th
  percentile 0.42 and 0.49 against the source's 0.017, limit 0.067). The level is written;
  read the reported values before taking a warning for the stretch asked for (FR-428).
- A lateral grid that mixes quadrilateral and triangulated cells is remeshed under `auto` (a
  family of quadrilaterals only is recovered as one grid, a smooth tube or a multiblock), and
  refused under `method = "grid"` naming the reason (FR-424 R9).
- Pairing remeshed triangles into quadrilaterals can raise the audit's growth and skewness
  figures, a quadrilateral beside a triangle reading as a size jump and a paired rhombus as
  skewed: the tested two-family plate remeshed quad-dominant at factor 2 warned on both
  (skewness 0.47 to 0.50 against a limit of 0.35, growth 2.2 to 2.7 against a limit of 2).
  A quad-dominant level warns only when its figures exceed the limits; read the reported
  values (FR-424 R17, FR-426 R3).
- Across a multiblock patch side the surface is continuous, not smooth: no spline crosses it
  (FR-424 R16).
- A tube closed at both ends by pole fans is recovered as a grid only while each pole fan has
  its own size: when the fan size of a pole is shared by more than two nodes, or equals the
  valence of a near-pole ring (5 on split cells), the tube is not recovered as a grid and is
  remeshed, never refined as a wrong grid (FR-424 R9).
- A triangulated tip cap (any triangulation other than a pole fan or a zipper) is not part of
  a grid. Give it a family of its own in the pre-processor, refine the blade as a grid, and
  merge the two with `[components]` (FR-425).
- Whether a refined level gives the solver the result of a mesh made at that size in the
  pre-processor is validation, not verified offline: RPT-162 reports one isolated propeller
  on 26.124, where the level refined at factor 1 reproduces the source level.

### Internal

- mypy recount 2026-10-06: 159 errors in 16 of 293 modules, on `rel/0-38` with every package merged;
  the eleven new modules are clean and none is exempted (RPT-029).
- `python scripts/run_guards.py` runs the cross-cutting guard tests in one pytest invocation of
  four workers and prints each guard file's result: exit 1 when one fails or runs no test, 2
  when a listed file is missing. A test that pins the digest of rendered text holding a path
  folds every backslash to a forward slash first, so the digest is the same on Windows and on
  Linux (NFR-44).
- The refinement and the audit are the private package `pyflightstream.workspace._refine`;
  the command layer reaches it only through `refine_mesh` and `audit_mesh`. Grids and the
  audit need numpy alone; remeshing imports the `geom` extra's spatial index only when a family
  is remeshed (RPT-161).

### Migration

- Read [Migrating to 0.38.0](docs/migrating-to-0.38.0.md). Nothing is removed, and no input
  key, command or product of 0.37.0 changes. The release adds two verbs, `pyfs-matrix refine` and `pyfs-matrix audit-mesh`, and
  seven public names of `pyflightstream.workspace`; `pyflightstream.workspace._degenerate`
  stays importable.

[Unreleased]: https://github.com/nevesgeovana/pyflightstream/compare/v0.59.0...HEAD
[0.59.0]: https://github.com/nevesgeovana/pyflightstream/compare/v0.58.2...v0.59.0
[0.58.2]: https://github.com/nevesgeovana/pyflightstream/compare/v0.58.1...v0.58.2
[0.58.1]: https://github.com/nevesgeovana/pyflightstream/compare/v0.58.0...v0.58.1
[0.58.0]: https://github.com/nevesgeovana/pyflightstream/compare/v0.57.0...v0.58.0
[0.50.2]: https://github.com/nevesgeovana/pyflightstream/compare/v0.50.1...v0.50.2
[0.50.1]: https://github.com/nevesgeovana/pyflightstream/compare/v0.50.0...v0.50.1
[0.50.0]: https://github.com/nevesgeovana/pyflightstream/compare/v0.49.0...v0.50.0
[0.49.0]: https://github.com/nevesgeovana/pyflightstream/compare/v0.48.0...v0.49.0
[0.48.0]: https://github.com/nevesgeovana/pyflightstream/compare/v0.47.0...v0.48.0
[0.47.0]: https://github.com/nevesgeovana/pyflightstream/compare/v0.46.0...v0.47.0
[0.46.0]: https://github.com/nevesgeovana/pyflightstream/compare/v0.45.1...v0.46.0
[0.45.1]: https://github.com/nevesgeovana/pyflightstream/compare/v0.45.0...v0.45.1
[0.45.0]: https://github.com/nevesgeovana/pyflightstream/compare/v0.44.0...v0.45.0
[0.44.0]: https://github.com/nevesgeovana/pyflightstream/compare/v0.43.0...v0.44.0
[0.43.0]: https://github.com/nevesgeovana/pyflightstream/compare/v0.42.0...v0.43.0
[0.42.0]: https://github.com/nevesgeovana/pyflightstream/compare/v0.41.0...v0.42.0
[0.41.0]: https://github.com/nevesgeovana/pyflightstream/compare/v0.40.0...v0.41.0
[0.40.0]: https://github.com/nevesgeovana/pyflightstream/compare/v0.39.0...v0.40.0
[0.39.0]: https://github.com/nevesgeovana/pyflightstream/compare/v0.38.0...v0.39.0
[0.38.0]: https://github.com/nevesgeovana/pyflightstream/compare/v0.37.0...v0.38.0
[0.34.0]: https://github.com/nevesgeovana/pyflightstream/releases/tag/v0.34.0
