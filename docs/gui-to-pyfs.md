# From the GUI to pyfs

A FlightStream session in the GUI is a sequence of steps: load the geometry,
mark where its wakes leave it, place frames and set things turning, state the
flight condition and the solver, run, and export what you need. This page
takes those steps in that order and says, for each one, what does the same in
a workspace, with no Python: the key that does it, the solver commands that
key writes into the script, and the builds those commands are verified on. A
step pyfs does not take yet says **not yet**, and names the commands
[the raw route](#the-raw-route) would state instead.

How to read a line:

- **In pyfs** says which file the key lives in. A *row key* is a key of a
  matrix row, in its own column or in the `VAR_NAMES_VALUES` cell
  ([what a run matrix is](workflow-run-matrix.md#what-a-run-matrix-is));
  a *setup key* or *setup table* is in the solver preset the row's `SET`
  names; a *pproc table* or *pproc key* in the post-processing artifact its
  `PPROC` names; a *reference* table or block in the reference its `REF`
  names; and a *sidecar table* or *sidecar key* in `<stem>.boundaries.toml`,
  beside the geometry file. The link goes to the page that documents it.
- **Solver commands** are the lines the key writes into the script. Each one
  is in the [command reference](reference/index.md), with its evidence on
  every build.
- **Verified on** lists the builds on which the command database records a
  probe run of every command of the line, apart from the commands it names in
  brackets; `none` where it records none. A command with no probe run is still
  documented by its build's manual, and a key is refused, naming the build,
  where a command it needs does not exist.
  [Which build do I have](builds.md) maps your solver to these numbers.

## Workspace preparation

Generate [complete setup standards and their guide](setup-standards.md) with
`plan --setup-standards --setup-guidelines`. Inspect resolved values with
`inspect-setups` before execution. An [optional Excel workbook](excel-matrices.md)
uses Dictionary-based Preview, Apply and Cancel; no synchronization runs on open.

## Geometry and mesh

See [Saved simulation](continuation-recovery.md#saved-simulation) for the route from GUI preparation to scripted runs.

A raw mesh is imported in the unit its file is written in.

| In the GUI | In pyfs | Solver commands | Verified on |
|---|---|---|---|
| Open a saved simulation | row key `GEOMETRY` naming a `.fsm` ([what a run matrix is](workflow-run-matrix.md#what-a-run-matrix-is)); setup key `load_solver_initialization` loads the solver state it was saved with | `OPEN` | 26.100 to 26.127, 27.060 |
| See the boundaries a saved simulation carries, in its order | sidecar key `boundaries`, which `pyfs-mesh inventory` writes from the file ([the boundary inventory sidecar](mesh/reference.md#the-boundary-inventory-sidecar)) | none | none |
| Start a new simulation and import a mesh file in its length unit | `pyfs-mesh mark-boundaries <mesh>.obj --apply` imports an OBJ once and saves the `.fsm` that row key `GEOMETRY` names; an STL is first prepared into a saved body or an OBJ ([matrix geometry](geometry.md#matrix-geometry)); sidecar table `[import]` with its `units`, and sidecar key `boundaries`, the file's surface names in its order, which `pyfs-mesh inventory` writes from an OBJ's groups ([starting from an OBJ or STL](mesh/how-to.md#starting-from-an-obj-or-stl)); setup key `simulation_length_unit` states the simulation's own length unit ([simulation units and geometry thresholds](geometry-units-and-starts.md#simulation-geometry-controls)) | `NEW_SIMULATION`, `IMPORT`, `SET_SIMULATION_LENGTH_UNITS` | 26.101 to 26.125, 27.060 (except `IMPORT`) |
| Scale, mirror, rename, move or turn a surface of the imported mesh | sidecar table `[[import.operations]]`, one per operation ([the mesh operations of an import](mesh/reference.md#the-mesh-operations-of-an-import)) | `SURFACE_SCALE`, `SURFACE_MIRROR`, `SURFACE_RENAME`, `TRANSLATE_SURFACE_IN_FRAME`, `ROTATE_SURFACE`, `SURFACE_ROTATE` | none |
| Turn part of the geometry for one row: a flap, a blade's pitch | row key `ROTATE` ([one row, one geometry, turned](workflow-row-geometry-motion.md#one-row-one-geometry-turned)) | `ROTATE_SURFACE`, `SURFACE_ROTATE`, `ROTATE_COORDINATE_SYSTEM` | none |
| Move part of the geometry for one row | row key `TRANSLATE` ([one row, one geometry, moved](workflow-row-geometry-motion.md#one-row-one-geometry-moved)) | `TRANSLATE_SURFACE_IN_FRAME`, `SET_COORDINATE_SYSTEM_ORIGIN` | 27.060 |
| Name the configuration you loaded | row key `CONFIGURATION`, a label the script carries as a comment on its first line | none | none |
| Import CAD geometry | sidecar `[import]` with `units = "FILE"` and `[import.cad]` for IGES; STEP is refused ([CAD inputs](cad-inputs.md)) | `IMPORT_CAD`, `CONVERT_CAD_TO_MESH` | 27.060 |
| Build a wing, a fuselage or a body of revolution from cross-section curves | row key `GEOMETRY` naming a CCS file, with the sidecar table `[import]` and its `[import.ccs]` table choosing the kind; row key `CCS_SHEDDING` chooses the shedding direction of a relaxed trailing edge ([CCS geometry](ccs-geometry.md)) | `CCS_IMPORT`, `CAD_CREATE_WING_MESH_FROM_CCS`, `CAD_CREATE_FUSELAGE_MESH_FROM_CCS`, `CAD_CREATE_REVOLVE_MESH_FROM_CCS` | 26.125 to 26.127, 27.060 |
| Wrap or unite meshes into one closed surface | not yet: setup table `[[raw]]` ([the raw route](#the-raw-route)) carries `WRAPPER_EXECUTE`, which is one line; `BOOLEAN_UNITE_MESH` is a list of surfaces, a block the raw route refuses, so unite in the GUI and save a `.fsm` ([GUI once, script everything after](mesh/how-to.md#the-saved-simulation-gui-once-script-everything-after)) | `WRAPPER_EXECUTE`, `BOOLEAN_UNITE_MESH` | none |
| Repair a surface: delete, combine, invert, cut by a plane, fill holes | delete by name with setup key `delete_surfaces`, which writes the one-line `DELETE_SURFACES` and preserves surviving boundary IDs ([removing surfaces](removing-surfaces.md)); `SURFACE_DELETE` is another command, a keyword block the raw route refuses; not yet for the rest: setup table `[[raw]]` ([the raw route](#the-raw-route)) carries `SURFACE_INVERT`, `SURFACE_AUTO_HOLE_FILL` and `DELETE_DEGENERATE_FACES`, which are one line each; `SURFACE_COMBINE` and `SURFACE_CUT_BY_PLANE` are blocks the raw route refuses, so do them once in the GUI and save a `.fsm` | `DELETE_SURFACES`, `SURFACE_DELETE`, `SURFACE_COMBINE`, `SURFACE_INVERT`, `SURFACE_CUT_BY_PLANE`, `SURFACE_AUTO_HOLE_FILL`, `DELETE_DEGENERATE_FACES` | none |
| Copy a surface around an axis or along a line | not yet: setup table `[[raw]]` ([the raw route](#the-raw-route)) | `SURFACE_CIRCULAR_COPY_PASTE`, `SURFACE_LINEAR_COPY_PASTE` | 26.124 to 26.127, 27.060 |
| Export the surface mesh | a geometry build writes the OBJ of every boundary (`pyfs-mesh build`, [geometry](geometry.md)); on a run, setup table `[[raw]]` ([the raw route](#the-raw-route)) | `EXPORT_SURFACE_MESH` | 26.100, 26.124 to 26.127, 27.060 |

## Boundary conditions

A saved simulation carries the trailing edges, wake-termination nodes and base
regions it was saved with. A raw mesh carries none: its OBJ sidecar declares
them as named entries, and `pyfs-mesh mark-boundaries` marks them
once into the saved simulation a row names
([applying named boundary declarations](mesh/reference.md#applying-named-boundary-declarations)).
A row's `BASE_REGIONS` marks base regions on the saved simulation.

| In the GUI | In pyfs | Solver commands | Verified on |
|---|---|---|---|
| Mark the trailing edges from a file of edge points | sidecar table `[trailing_edges.<label>]`, one per points file, with `file` and its required `type`, and `tolerance` where not the default ([named boundary declarations](mesh/reference.md#named-boundary-declarations)) | `IMPORT_WAKE_EDGES_FROM_FILE` | 26.124 to 26.125, 26.127, 27.060 |
| Detect the trailing edges over the whole mesh | sidecar table `[trailing_edges.<label>]` with `detect = "auto"` and `type = "STANDARD"` | `AUTO_DETECT_TRAILING_EDGES`; on 26.125, whose manual prints no automatic detection, `DETECT_TRAILING_EDGES_BY_SURFACE` over every surface (a surface list of -1) | 26.101 to 26.122, 26.124 (except `DETECT_TRAILING_EDGES_BY_SURFACE`) |
| Detect the trailing edges of the surfaces you name, above a sweep angle | sidecar table `[trailing_edges.<label>]` with `detect = { surfaces = [...], sweep_angle = ... }` and `type = "STANDARD"` | `DETECT_TRAILING_EDGES_BY_SURFACE`, `SET_TRAILING_EDGE_SWEEP_ANGLE` | 27.060 |
| Set the bluntness angle by which the trailing-edge detection rejects a blunt edge | sidecar table `[trailing_edges.<label>]` with `detect = { surfaces = [...], bluntness_angle = ... }`; refused on a build whose command database has no row for the command | `SET_TRAILING_EDGE_BLUNTNESS_ANGLE` | none |
| Mark the wake-termination nodes, over the whole mesh or by surface | over the whole mesh, `wake_termination_nodes = "auto"` in a sidecar table `[trailing_edges.<label>]` ([named boundary declarations](mesh/reference.md#named-boundary-declarations)); by surface, not yet | `AUTO_DETECT_WAKE_TERMINATION_NODES`, `DETECT_WAKE_TERMINATION_NODES_BY_SURFACE` | 26.124 to 26.125, 26.127, 27.060 (except `DETECT_WAKE_TERMINATION_NODES_BY_SURFACE`) |
| Make the boundaries you name base regions | row key `BASE_REGIONS` (a per-row choice; the home is the sidecar's `[base_regions.<family>]`), naming the base and not the body that carries it ([the boundary conditions of a raw mesh](mesh/reference.md#the-boundary-conditions-of-a-raw-mesh)) | `DETECT_BASE_REGIONS_BY_SURFACE` | 27.060 |
| Make a boundary a base region, set its pressure model and mark its rim | sidecar table `[base_regions.<family>]`, one per base family, with `model`, `cp` and its rim `trailing_edges = "auto"` or a points-file entry; detection over the whole mesh has no declaration ([named boundary declarations](mesh/reference.md#named-boundary-declarations)) | `CREATE_NEW_BASE_REGION`, `SET_BASE_REGION_CP`, `SET_BASE_REGION_TRAILING_EDGES` | 26.100, 26.124 to 26.125, 26.127, 27.060 |
| Apply or skip the trailing edges, wake-termination nodes and base regions the geometry declares | setup keys `apply_trailing_edges`, `apply_wake_termination` and `apply_base_regions`; `false` skips the redefinition and never clears saved state ([applying existing boundary declarations](setup-standards.md#applying-existing-boundary-declarations)) | the commands of the declaration lines above | none |
| Change one trailing edge's type: relaxed, jet outflow, vortex shedding | setup key `trailing_edge_types`, each trailing-edge index with its type ([setup standards](setup-standards.md)) | `SET_TRAILING_EDGE_TYPE` | 26.121 to 26.127, 27.060 |
| Mark wake-termination nodes by hand, or stop a trailing edge's wake | `wake_termination_nodes` naming a points file in a sidecar table `[trailing_edges.<label>]`, and setup key `disabled_wake_trailing_edges` | `MARK_WAKE_TERMINATION_NODES`, `DISABLE_WAKE_NODES_ON_TRAILING_EDGE` | 26.121 to 26.127, 27.060 (except `MARK_WAKE_TERMINATION_NODES`) |
| Shed wakes from the leading edges of a surface | setup key `leading_edge_wake_boundaries`; 27.060 takes the second command | `DETECT_LEADING_EDGES_WAKES_BY_SURFACE`, `DETECT_LEADING_EDGE_WAKES_BY_SURFACE` | 27.060 (except `DETECT_LEADING_EDGES_WAKES_BY_SURFACE`) |
| Create, remesh, delete or bend a base region, set its pressure, select its faces or mark its trailing or outflow edges | setup key `base_region_operations`, applied in the written order, and setup key `base_region_bending_angle_deg` for the detection angle ([ordered base-region actions](boundary-conditions.md#ordered-base-region-actions)) | `CREATE_NEW_BASE_REGION`, `REMESH_BASE_REGION`, `SET_BASE_REGION_BENDING_ANGLE`, `SET_BASE_REGION_CP`, `DELETE_BASE_REGION`, `SELECT_BASE_REGION_FACES`, `SET_BASE_REGION_TRAILING_EDGES`, `SET_OUTLET_TRAILING_EDGES`, `SET_OUTFLOW_TRAILING_EDGES` | none |
| Add an inlet or an outlet | Declare `[ports.<name>]` in the OBJ boundaries file. The matrix row supplies the velocity and optional inlet profile ([duct example](setup-standards.md#uniform-inlet-and-outlet-boundaries)). | `CREATE_NEW_INLET`, `CREATE_NEW_OUTLET`, `SET_INLET_CUSTOM_PROFILE` | 27.060 |
| Delete an existing inlet or outlet | setup keys `delete_inlets` and `delete_outlets`, port indices in the written order ([explicit setup actions](boundary-conditions.md#explicit-setup-actions)) | `DELETE_INLET`, `DELETE_OUTLET` | 27.060 |
| Set the edge bluntness angles and the vertex merge tolerance | setup keys `geometric_edge_bluntness_angle_deg` and `vertex_merge_tolerance_m` ([simulation units and geometry thresholds](geometry-units-and-starts.md#simulation-geometry-controls)); the trailing-edge bluntness angle through setup table `[[flags]]`, which gives a one-value command a word of your own, or setup table `[[raw]]` ([the raw route](#the-raw-route)) | `SET_GEOMETRIC_EDGE_BLUNTNESS_ANGLE`, `SET_TRAILING_EDGE_BLUNTNESS_ANGLE`, `SET_VERTEX_MERGE_TOLERANCE` | none |

## Frames, motion and actuators

| In the GUI | In pyfs | Solver commands | Verified on |
|---|---|---|---|
| Create a coordinate system | reference table `[[frames]]` ([the reference declares the study's vocabulary](workflow-reference-artifact.md#the-reference-declares-the-studys-vocabulary)) | `CREATE_NEW_COORDINATE_SYSTEM`, `EDIT_COORDINATE_SYSTEM` | 26.120 to 26.127, 27.060 |
| Create a rotor's hub and blade frames | reference block `kind = "rotor"`: its hub, `axis` and `families_blades` | `CREATE_NEW_COORDINATE_SYSTEM`, `EDIT_COORDINATE_SYSTEM` | 26.120 to 26.127, 27.060 |
| Turn a rotor: a rotary motion about its axis, at its speed, moving its blades and frames | row keys `RPM` or `ADVANCE_RATIO`, `ROTOR_AXIS`, `ROTOR_ORIGIN` and `MOVING_BOUNDARIES`; the hand of the rotation is the rotor block's `rpm_sign` in the reference, and a row stating row key `RPM_SIGN` is refused at plan whether or not it agrees with the block ([the rotor speed, the advance ratio and the velocity](flight-conditions.md#the-rotor-speed-the-advance-ratio-and-the-velocity)) | `CREATE_NEW_MOTION`, `SET_MOTION_BOUNDARIES`, `SET_MOTION_MOVING_FRAMES`, `SET_MOTION_COORDINATE_SYSTEM`, `SET_MOTION_ROTOR_AXIS`, `SET_MOTION_ROTOR_RPM`, `SET_MOTION_ANGULAR_VELOCITY`, `SET_MOTION_IS_ROTOR` | none |
| Hold the blades still and turn the free stream about the shaft: a rotor solved steady | the `WORKFLOW` column `qsteady_rotor`, for an isolated, axisymmetric rotor: a sector where the row states row key `SYMMETRY` periodic with row key `PERIODIC_COPIES`, else the whole wheel; row key `PASSAGE_POSITIONS`, mandatory for a wheel at an angle or in a custom inflow, the number of clockings inside one blade passage ([the quasi-steady rotor](workflow-qsteady-rotor.md#the-quasi-steady-rotor-qsteady_rotor)) | `SET_FREESTREAM`, `ROTATE_SURFACE`, `INITIALIZE_SOLVER` | none |
| Turn several rotors in one run | row keys `MOTIONS` and `CLOCK_MOTION`: one record per rotor, and the rotor whose turn sets the time step ([one row, several rotors](workflow-unsteady-rotor.md#one-row-several-rotors)) | `CREATE_NEW_MOTION`, `SET_MOTION_BOUNDARIES`, `SET_MOTION_MOVING_FRAMES`, `SET_MOTION_COORDINATE_SYSTEM`, `SET_MOTION_ROTOR_AXIS`, `SET_MOTION_ROTOR_RPM` | 26.124 to 26.125 |
| Set the shedding digit in an imported CCS component file | row key `CCS_SHEDDING` on the [CCS file-import route](ccs-geometry.md); `ROTOR_SHEDDING` is refused and this is not a general rotor wake-direction switch | `CCS_IMPORT` | 26.124 to 26.127, 27.060 |
| Turn the free stream: a roll, pitch or yaw rate | row keys `roll_rate`, `pitch_rate` and `yaw_rate` in the `FLIGHT_CONDITION` cell; reference table `[body_axes]` ([a rotating free stream](flight-conditions.md#a-rotating-free-stream)) | `SET_FREESTREAM` | none |
| Create an actuator disc: its axis, radius, speed and swirl | reference block `kind = "actuator"`; row keys `ACTUATOR` and `ACTUATOR_RPM` ([one row, one actuator disc](workflow-row-flow-inputs.md#one-row-one-actuator-disc)) | `CREATE_NEW_ACTUATOR`, `SET_ACTUATOR_AXIS`, `SET_ACTUATOR_RADIUS`, `SET_PROP_ACTUATOR_RPM`, `SET_PROP_ACTUATOR_SWIRL`, `ENABLE_ACTUATOR` | 26.121 to 26.127, 27.060 (except `ENABLE_ACTUATOR`) |
| Load the disc by its thrust | row key `ACTUATOR_THRUST` | `SET_PROP_ACTUATOR_THRUST` | none |
| Load the disc by a radial profile | row key `PROFILE`, a file of `inputs/profiles/` | `SET_PROP_ACTUATOR_PROFILE` | 27.060 |
| Rename or delete a disc | setup key `actuator_operations`, each naming one disc by its exact current name ([multiple actuator discs](setup-standards.md#multiple-actuator-discs)) | `SET_ACTUATOR_NAME`, `DELETE_ACTUATOR` | 26.120 to 26.127, 27.060 |
| Enable or disable a disc, or change its wake | setup key `actuator_operations` with `op` set to `enable` or `disable` (`disable` is refused on a build whose command database does not carry `DISABLE_ACTUATOR`, which only the earlier editions document); the wake is the reference block's `wake_type`, `RIGID` or `RELAXED` ([multiple actuator discs](setup-standards.md#multiple-actuator-discs)) | `ENABLE_ACTUATOR`, `DISABLE_ACTUATOR`, `SET_ACTUATOR_WAKE_TYPE` | none |
| Duplicate, mirror or delete a coordinate system | not yet: setup table `[[raw]]` ([the raw route](#the-raw-route)) | `DUPLICATE_COORDINATE_SYSTEM`, `MIRROR_COORDINATE_SYSTEM`, `DELETE_COORDINATE_SYSTEM` | 27.060 |
| A motion of six degrees of freedom, with its mass, forces and gravity | row key `SIXDOF`, naming a motion artifact on an unsteady row ([six degrees of freedom](sixdof-motion.md)) | `CREATE_NEW_MOTION_6DOF`, `SET_MOTION_MASS_PROPERTIES`, `CREATE_NEW_6DOF_EXTERNAL_FORCE`, `SET_MOTION_GRAVITY` | none |
| A prescribed motion: a velocity, an acceleration, or a table in time | not yet: setup table `[[raw]]` ([the raw route](#the-raw-route)) | `CREATE_NEW_MOTION_EUCLIDEAN`, `SET_MOTION_VELOCITY`, `SET_MOTION_ACCELERATION`, `CREATE_NEW_MOTION_CUSTOM`, `SET_MOTION_CUSTOM_TABLE` | none |
| Start a motion after the run has started | not yet: setup table `[[raw]]` ([the raw route](#the-raw-route)) | `SET_MOTION_START_TIME` | 26.120, 26.124 to 26.127, 27.060 |

## Flight conditions and solver

| In the GUI | In pyfs | Solver commands | Verified on |
|---|---|---|---|
| Set the free stream: its speed, angle of attack and sideslip | row keys `ALPHA` and `BETA` in the `FLIGHT_CONDITION` cell, whose `MACH` or `TASmps` gives the speed ([flight conditions](flight-conditions.md)); row key `VELOCITY` from Python alone | `SET_FREESTREAM`, `SOLVER_SET_AOA`, `SOLVER_SET_SIDESLIP`, `SOLVER_SET_VELOCITY` | 26.120 to 26.127, 27.060 (except `SET_FREESTREAM`) |
| Set a custom free stream: import a velocity field over the YZ plane from a file | row key `FREESTREAM`, the stem of a file of `inputs/freestreams/`, a `.txt` in the STRUCTURED form or a `.dat` in the UNSTRUCTURED form, in m and m/s; the field is the flow's direction, so the row's angle of attack and sideslip are 0 ([one row, one custom free stream](workflow-row-flow-inputs.md#one-row-one-custom-free-stream)) | `SET_FREESTREAM` | none |
| Sweep the angle of attack or the sideslip | `ALPHA:sweep` or `BETA:sweep` in the `FLIGHT_CONDITION` cell, with the `SWEEP_VALUES` column: one script; every point starts cold, clearing the solution before it, and row key `COLD_START` set to `false` keeps the earlier warm start from the last point ([geometry units and steady starts](geometry-units-and-starts.md)) ([one sweep per row](workflow-steady.md#one-sweep-per-row-and-the-geometry-variant-that-is-its-own-row)) | `SOLVER_SET_AOA`, `SOLVER_SET_SIDESLIP`, `CLEAR_SOLUTION` | 26.120 to 26.127, 27.060 |
| Set the fluid: density, pressure, temperature, viscosity, speed of sound | the `FLIGHT_CONDITION` cell, or the setup's `[flight_condition]` table ([where a pin may live](flight-conditions.md#where-a-pin-may-live-the-row-or-the-setup-it-names)) | `FLUID_PROPERTIES` | 26.101 to 26.127, 27.060 |
| Choose a fluid preset, such as sea water | setup key `fluid`, or the same key on the row ([a sweep in sea water](flight-conditions.md#a-sweep-in-sea-water)) | `SET_FLUID` | 27.060 |
| Write user notes in the simulation | setup table `[notes]`, with an optional file of `inputs/notes/` ([saved notes](workflow-input-library.md#reading-saved-notes)) | `ADD_USER_NOTE`, `IMPORT_USER_NOTE`, `DELETE_USER_NOTE`, `USER_NOTES_APPEND_TO_OUTPUT` | 27.060 |
| Mark transition trips on mesh edges | `[transition_trips.<label>]` in the OBJ boundaries file ([edge files](mesh-inputs.md#transition-trips-from-edge-files)) | the trip import of the marking pass | none |
| Set the reference area, length and velocity | reference lengths ([what a reference artifact holds](workflow-reference-artifact.md#what-a-reference-artifact-holds-beyond-the-three-lengths)); setup key `reference_velocity_m_per_s` | `SOLVER_SET_REF_AREA`, `SOLVER_SET_REF_LENGTH`, `SOLVER_SET_REF_VELOCITY` | 26.101 to 26.127, 27.060 |
| Give the free stream as a Mach number, set the reference Mach number, or switch the reference velocity off | setup keys `freestream_input`, `reference_mach` and `disable_reference_velocity`; the speed of sound follows from the air state of the flight-condition columns ([velocity, Mach and coefficient normalization](setup-standards.md#velocity-mach-and-coefficient-normalization)) | `SOLVER_SET_MACH_NUMBER`, `SOLVER_SET_REF_MACH_NUMBER`, `DISABLE_SOLVER_REF_VELOCITY` | 26.120 to 26.127, 27.060 (except `DISABLE_SOLVER_REF_VELOCITY`) |
| State the units of a custom free-stream file | row key `FREESTREAM_UNITS`: `SI` for metres and metres per second, which the package scales once into the simulation's unit, or `NATIVE` for a file already in it ([custom-field units](workflow-row-flow-inputs.md#custom-field-units)) | `SET_FREESTREAM` | none |
| Choose steady or unsteady, the time step and the number of steps | the `WORKFLOW` column: `steady`, `unsteady`, `unsteady_rotor` or `qsteady_rotor`; row keys `DELTA_TIME` and `TIME_ITERATIONS`, or `DELTA_THETA` and `REVOLUTIONS` on a rotor row, or, for the run length as a target wake length in rotor radii, row key `RUN_WAKE_LENGTH_R` with `DELTA_THETA` or `DELTA_TIME` on a rotor row ([the unsteady rotor workflow](workflow-unsteady-rotor.md#a-rotor-row-states-the-decisions-and-the-arithmetic-is-derived)) ([writing no Python at all](workspace-and-workflows.md#writing-no-python-at-all-the-workflow)) | `SET_SOLVER_UNSTEADY` | 26.100 to 26.127, 27.060 |
| Solve an isolated, axisymmetric rotor steady, its blades held still and the free stream turning at its speed | the `WORKFLOW` column: `qsteady_rotor`; row key `PASSAGE_POSITIONS`, how many clockings the whole wheel is solved at and averaged, refused on a periodic sector, which has one ([the quasi-steady rotor](workflow-qsteady-rotor.md#the-quasi-steady-rotor-qsteady_rotor)) | none | none |
| Set the iterations and the convergence threshold | setup keys `iterations`, `convergence`, `forced_iterations` and `convergence_iterations` ([what a solver preset may say](workflow-input-library.md#what-a-solver-preset-may-say-and-what-happens-to-a-key-that-reaches-nothing)) | `SOLVER_SET_ITERATIONS`, `SOLVER_SET_CONVERGENCE`, `SOLVER_SET_FORCED_ITERATIONS`, `SET_SOLVER_CONVERGENCE_ITERATIONS` | 26.121 to 26.127, 27.060 |
| Set the number of processors | row key `NCPUS`, or setup key `max_threads` | `SET_MAX_PARALLEL_THREADS` | 26.121 to 26.127, 27.060 |
| Choose the boundary layer and its coupling | setup keys `boundary_layer` and `viscous_coupling` | `SET_BOUNDARY_LAYER_TYPE`, `SET_SOLVER_VISCOUS_COUPLING` | 26.121 to 26.127, 27.060 |
| Switch the viscous coupling on at a time step of an unsteady run | setup key `unsteady_viscous_coupling_iteration`, refused on 26.124, which does not answer the command | `SET_UNSTEADY_VISCOUS_COUPLING_ITERATION` | none |
| Initialise the solver: the compressibility model, wall-collision avoidance, a mirror plane or periodic copies | setup keys `solver_model` and `wall_collision_avoidance`; row keys `SYMMETRY` and `PERIODIC_COPIES`; setup key `legacy_solver_model`, the older model command, refused on every build: only 25.000 documents `SET_SOLVER_MODEL` and no workflow writes that edition's `INITIALIZE_SOLVER` | `INITIALIZE_SOLVER`, `SET_SOLVER_MODEL` | 26.101 to 26.127, 27.060 (except `SET_SOLVER_MODEL`) |
| Remove a saved initialization, mark proximal boundaries, or delete transition trips | setup keys `remove_initialization`, `proximal_boundaries` and `delete_transition_trips` ([explicit setup actions](boundary-conditions.md#explicit-setup-actions)); the automatic trailing-edge and wake-node detection is declared in the boundaries file, a `[trailing_edges.<label>]` entry with `detect = "auto"` and `type = "STANDARD"`, and `wake_termination_nodes = "auto"` on that entry | `REMOVE_INITIALIZATION`, `SOLVER_PROXIMAL_BOUNDARIES`, `DELETE_TRANSITION_TRIP` | 26.121 to 26.127, 27.060 (except `DELETE_TRANSITION_TRIP`) |
| Advanced settings: far-field layers, the mesh-induced wake velocity, wake-on-wake induction, a further wake relaxation | setup keys `farfield_layers`, `mesh_induced_wake_velocity`, `wake_on_wake_induction` and `additional_wake_relaxation` | `SOLVER_SET_FARFIELD_LAYERS`, `SOLVER_SET_MESH_INDUCED_WAKE_VELOCITY`, `SET_WAKE_ON_WAKE_INDUCTION`, `ADDITIONAL_WAKE_RELAXATION_ITERATION` | 27.060 |
| Advanced settings: the minimum pressure coefficient, stabilisation, unsteady pressure and Kutta condition, Reynolds-averaged drag | setup keys `minimum_cp`, `solver_stabilization`, `unsteady_pressure_and_kutta` and `reynolds_averaged_drag` | `SOLVER_MINIMUM_CP`, `SOLVER_STABILIZATION`, `SOLVER_UNSTEADY_PRESSURE_AND_KUTTA`, `REYNOLDS_AVERAGED_DRAG_FORCES` | 27.060 |
| Advanced settings: wake relaxation, decay and agglomeration, and jet wakes | setup keys `wake_relaxation`, `wake_numerical_relaxation`, `wake_decay_constant_per_m`, `wake_streamwise_agglomeration`, `jet_wake_decay_normalized_length` and `jet_wake_filaments_grid_induction` | `SET_WAKE_RELAXATION`, `SET_WAKE_NUMERICAL_RELAXATION`, `SET_WAKE_DECAY_CONSTANT`, `SET_WAKE_STREAMWISE_AGGLOMERATION`, `SET_JET_WAKE_DECAY_NORMALIZED_LENGTH`, `SET_JET_WAKE_FILAMENTS_GRID_INDUCTION` | none |
| Advanced settings: where the wake ends | setup keys `wake_termination_length`, `wake_termination_revolutions` or `wake_termination_steps`, one of the three (a length in rotor radii is converted into steps, 4 by default on a rotor row); near hover, setup keys `wake_termination_thrust_n` or `wake_termination_revolutions_cap` | `SET_WAKE_TERMINATION_TIME_STEPS` | 26.124 to 26.127, 27.060 |
| Initialise the solver: the wake end plane | setup key `wake_termination_x_m`, an X in metres in the simulation's frame, or `DEFAULT` | `INITIALIZE_SOLVER` | 26.101 to 26.127, 27.060 |
| Advanced settings: the lift and separation models | setup keys `kutta_joukowski_lift`, `vorticity_lift_model`, `laminar_separation`, `adverse_gradient_boundary_layer`, `vortex_ring_normalization` and `axial_separation_families` | `KUTTA_JOUKOWSKI_LIFT_FORCES`, `SET_VORTICITY_LIFT_MODEL`, `LAMINAR_SEPARATION`, `SOLVER_SET_ADVERSE_GRADIENT_BOUNDARY_LAYER`, `SOLVER_VORTEX_RING_NORMALIZATION`, `SET_AXIAL_SEPARATION_BOUNDARIES` | none |
| Advanced settings: rotor-induced velocities, field-grid refinement, the aeroelastic interpolation | setup keys `print_rotor_induced_velocities`, `rotor_induced_velocity_blending`, `adaptive_field_grid_refinement` and `aeroelastic_rbf_type` | `PRINT_ROTOR_INDUCED_VELOCITIES`, `ROTOR_INDUCED_VELOCITY_BLENDING`, `SET_ADAPTIVE_FIELD_GRID_REFINEMENT`, `AEROELASTIC_RBF_TYPE` | 27.060 |
| Create or delete a separation model: bulk, airfoil, axial vortex, cylindrical, Stratford | setup keys `bulk_separation`, `airfoil_separation`, `axial_vortex_separation`, `cylindrical_bulk_separation`, `stratford_bulk_separation` and `delete_separations` ([setup standards](setup-standards.md)) | `CREATE_BULK_SEPARATION`, `CREATE_AIRFOIL_SEPARATION`, `CREATE_AXIAL_VORTEX_SEPARATION`, `CREATE_CYLINDRICAL_BULK_SEPARATION`, `CREATE_STRATFORD_BULK_SEPARATION`, `DELETE_SEPARATION` | none |
| Set the Valarezo and crossflow separation criteria | setup keys `valarezo_criterion`, `valarezo_separation_boundaries`, `crossflow_separation_boundaries`, `crossflow_separation_diameter`, `crossflow_separation_mean_diameter` and `crossflow_separation_axisymmetric`; the per-mechanism lists are 26.100's and are refused on later builds, which declare separation by the named models ([setup standards](setup-standards.md)) | `VALAREZO_CRITERION`, `SET_VALAREZO_SEPARATION_BOUNDARIES`, `SET_CROSSFLOW_SEPARATION_BOUNDARIES`, `SET_CROSSFLOW_SEPARATION_DIAMETER`, `SET_CROSSFLOW_SEPARATION_CP`, `SET_CROSSFLOW_SEPARATION_AXISYMMETRIC` | none |
| Mark thin boundaries | sidecar key `thin_boundaries`, a list of boundary names, with the geometry ([one home per condition](boundary-conditions.md#one-home-per-condition)) | `SET_THIN_BOUNDARIES` | 27.060 |
| Mark viscous-excluded boundaries, or set a surface roughness | setup keys `viscous_excluded` and `surface_roughness` | `SET_VISCOUS_EXCLUDED_BOUNDARIES`, `SET_SURFACE_ROUGHNESS` | 26.121 to 26.127, 27.060 (except `SET_SURFACE_ROUGHNESS`) |
| Couple the blade's structure to the aerodynamics (FSI) | row key `FSI`, naming a structural configuration of `inputs/fsi/`, and row keys `FSI_BENDING_STIFFNESS_N_M2_FACTOR`, `FSI_TORSION_STIFFNESS_N_M2_FACTOR`, `FSI_MASS_PER_LENGTH_KG_PER_M_FACTOR`, `FSI_INERTIA_MAJOR_KG_M_FACTOR`, `FSI_INERTIA_MINOR_KG_M_FACTOR`, `FSI_CG_OFFSET_CHORDWISE_M_FACTOR`, `FSI_CG_OFFSET_NORMAL_M_FACTOR`, `FSI_ELASTIC_AXIS_OFFSET_CHORDWISE_M_FACTOR`, `FSI_ELASTIC_AXIS_OFFSET_NORMAL_M_FACTOR`, `FSI_GEOMETRIC_PITCH_DEG_FACTOR`, `FSI_DENSITY_KG_PER_M3_FACTOR`, `FSI_YOUNGS_MODULUS_PA_FACTOR`, `FSI_SHEAR_MODULUS_PA_FACTOR` and `FSI_POISSON_RATIO_FACTOR`, each scaling one structural property of it ([FSI workspace inputs](fsi-workspace.md)) | none | none |

## The run

| In the GUI | In pyfs | Solver commands | Verified on |
|---|---|---|---|
| Start the solver | `pyfs-matrix plan`, then `pyfs-matrix run` ([writing no Python at all](workspace-and-workflows.md#writing-no-python-at-all-the-workflow)) | `START_SOLVER` | 26.101 to 26.127, 27.060 |
| Close FlightStream when the script ends | every run type | `CLOSE_FLIGHTSTREAM` | 26.100 to 26.127, 27.060 |
| Choose the build | the `FS_BUILD` column ([the build is an input](workflow-builds-and-hpc.md#the-build-is-an-input)) | none | none |
| Run on this machine | `pyfs-matrix run`; on Linux with an HPC profile, `pyfs-matrix run --local` ([keeping a Linux run local](workflow-builds-and-hpc.md#keeping-a-linux-run-local)) | none | none |
| Submit to a cluster | `pyfs-matrix run` on Linux with an HPC profile under `inputs/hpc/`, then `pyfs-matrix collect`; row keys `NCPUS` and `WALLTIME` ([where a submitted point runs](workflow-builds-and-hpc.md#where-a-submitted-point-runs)) | none | none |
| Stop an unsteady run before its wall clock does, so it can be continued | row key `WALLTIME`, with its unit; setup key `walltime_margin_s` | `SET_NEW_UNSTEADY_SOLVER_ACTION`, `STOP` | 26.124 to 26.127, 27.060 |
| Run a script or a shell command of your own after every time step of an unsteady run | setup key `unsteady_solver_actions`, an array of tables each with `type`, `name` and `filename` ([setup standards](setup-standards.md)) | `SET_NEW_UNSTEADY_SOLVER_ACTION` | 26.124 to 26.127, 27.060 |
| Have the solver average the surface flow over a window of time steps (26.125) | setup key `solver_time_averaging`, the first and the last time iteration as a list of two, unsteady rows only; a build where no run verified the command warns | `ENABLE_SOLVER_TIME_AVERAGING` | 26.125 to 26.127, 27.060 |
| The convergence threshold of an aeroelastic coupling run (26.125) | setup key `aeroelastic_convergence_threshold` | `SET_AEROELASTIC_CONVERGENCE_THRESHOLD` | 26.125 to 26.127, 27.060 |
| The 26.125 commands no run type writes: free surfaces, the sweeper reset, the stability toolbox angle step | the row's `RAW` column, or `Script.emit` | `CREATE_FREE_SURFACE_TFI_MESH`, `FREE_SURFACE_EXPORT_TYPE`, `DELETE_FREE_SURFACE`, `RESET_SOLVER_SWEEPER`, `STABILITY_TOOLBOX_ANGLE_INCREMENT`, `DISABLE_SOLVER_TIME_AVERAGING` | 27.060 |
| Sweep the angle of attack or sideslip with the Sweeper toolbox, and read its spreadsheet | no run type: the workspace sweeps with one matrix row per angle; a hand-written script calls `pyflightstream.script.helpers.sweep`, and `pyflightstream.results.parse_sweep_spreadsheet` reads the spreadsheet the toolbox writes | `SWEEPER_SET_AOA_SWEEP`, `SWEEPER_SET_BETA_SWEEP`, `SWEEPER_START` | 26.101 to 26.127, 27.060 |
| Continue an unsteady run where it stopped, or march a converged one further (see Continuation and recovery) | row key `RESTART`: `{FINISH_PENDING}`, `{ADDITIONAL_ITERS=n}` or `{ADDITIONAL_REVS=n}` | `OPEN`, `SET_SOLVER_UNSTEADY` | 26.100 to 26.127, 27.060 |
| Limit one point's wall clock on this machine | setup key `timeout_s`, which pyfs enforces around the solver process | none | none |
| Run only the points not run yet | `pyfs-matrix run --resume` | none | none |
| Redo a point already run | `pyfs-matrix run --force-rerun <point>` ([redoing a point whose row was wrong](workflow-run-matrix.md#redoing-a-point-whose-row-was-wrong)) | none | none |
| Skip or refuse a family the mesh does not carry | `--ignore-missing-families` of `plan` and `run`, which reaches each case as row key `IGNORE_MISSING_FAMILIES` ([what the post-processing artifact holds](pproc-artifact.md#what-the-post-processing-artifact-holds)) | none | none |

## Basic post

| In the GUI | In pyfs | Solver commands | Verified on |
|---|---|---|---|
| Export the loads table | pproc table `[exports]`: `loads`, always on ([what the post-processing artifact holds](pproc-artifact.md#what-the-post-processing-artifact-holds)) | `EXPORT_SOLVER_ANALYSIS_SPREADSHEET` | 26.101 to 26.127, 27.060 |
| Save the solved simulation | pproc table `[exports]`: `simulation`, always on | `SAVEAS` | 26.100 to 26.127, 27.060 |
| Place the moment reference point and take the loads about it | reference table `[moment_point]`, which creates the frame `MRP` | `CREATE_NEW_COORDINATE_SYSTEM`, `EDIT_COORDINATE_SYSTEM`, `SET_SOLVER_ANALYSIS_LOADS_FRAME`, `SET_ANALYSIS_MOMENTS_MODEL` | 26.121 to 26.127, 27.060 |
| Report the loads of the meshed half or sector, or of the whole | row key `SYMMETRY_LOADS`, the one route ([one home per condition](boundary-conditions.md#one-home-per-condition)) | `SET_ANALYSIS_SYMMETRY_LOADS` | none |
| Take the induced drag from the vorticity of the surfaces you name | setup key `vorticity_drag_families`; setup key `clear_vorticity_drag_boundaries` clears the selection (after a steady solve, before an unsteady one) ([explicit setup actions](boundary-conditions.md#explicit-setup-actions)) | `SET_VORTICITY_DRAG_BOUNDARIES`, `DELETE_VORTICITY_DRAG_BOUNDARIES` | 26.121 to 26.127, 27.060 (except `DELETE_VORTICITY_DRAG_BOUNDARIES`) |
| Compute the moments by surface pressure or by vorticity | setup key `moments_model`, PRESSURE unless stated; on a row turning a rotor whose setup states `vorticity_drag_families`, an unstated model follows them to VORTICITY and PRESSURE is refused ([setup standards](setup-standards.md)) | `SET_ANALYSIS_MOMENTS_MODEL` | 26.121 to 26.127, 27.060 |
| Delete surfaces of the mesh, by the names you give them ([removing surfaces](removing-surfaces.md)) | setup key `delete_surfaces` | `DELETE_SURFACES` | 26.124 to 26.127, 27.060 |
| Switch the slipstream wake stabilization of a rotor motion on or off ([removing surfaces](removing-surfaces.md#the-slipstream-wake-stabilization)) | setup key `slipstream_wake_stabilization` | `SET_MOTION_SLIPSTREAM_WAKE_STABILIZATION` | 26.125 to 26.127, 27.060 |
| Loads in newtons rather than coefficients, inviscid loads, or boundaries left out of the loads (after the solve on a steady row, before it on an unsteady row, which the plan warns) | setup keys `load_units`, `inviscid_loads` and `analysis_families`; inviscid loads on 26.122 remain documented with inconclusive effect evidence ([probe record](https://github.com/nevesgeovana/pyflightstream/blob/9e53a8cc77e0df5cb8f40a636eaeec9edd5e5319/reports/compat/CMP-26122_2026-08-11_full.yaml)) | `SET_LOADS_AND_MOMENTS_UNITS`, `SET_INVISCID_LOADS`, `SET_SOLVER_ANALYSIS_BOUNDARIES` | 26.120, 26.123 (except `SET_SOLVER_ANALYSIS_BOUNDARIES`) |
| Print more significant digits | setup key `significant_digits` | `SET_SIGNIFICANT_DIGITS` | 27.060 |
| Export the surface solution as Tecplot, VTK or CSV, with the VTK variables you choose | pproc table `[exports]`: `tecplot` (on unless switched off), `vtk` and `csv` (off unless switched on); pproc key `vtk_variables` ([native surface flow exports](post-processing-definitions.md#native-surface-flow-exports)). The package preserves VTK cell values; pproc key `singularity_strength` (off unless set to true) adds same-step native nodal `Singularity_strength` after a unique geometry/topology match ([surface translation](surface-translation.md)) | `EXPORT_SOLVER_ANALYSIS_VTK`, `EXPORT_SOLVER_ANALYSIS_TECPLOT`, `EXPORT_SOLVER_ANALYSIS_CSV`, `SET_VTK_EXPORT_VARIABLES` | 26.120 to 26.127, 27.060 (except `SET_VTK_EXPORT_VARIABLES`) |
| Export the force distribution, panel by panel | pproc table `[exports]`: `force_distributions`, off unless switched on | `EXPORT_SOLVER_ANALYSIS_FORCE_DISTRIBUTIONS` | 26.120 to 26.127, 27.060 |
| Average the surface solution over the last steps of an unsteady run | pproc table `[time_averaging]`: the row exports its surface at every step of the window and `pyfs-matrix post` averages them, cell by cell ([the time-averaged surface is the package's](post-processing-definitions.md#the-time-averaged-surface-is-the-packages-since-0280)) | `SET_NEW_UNSTEADY_SOLVER_ACTION`, `EXPORT_SOLVER_ANALYSIS_VTK` | 26.124 to 26.127, 27.060 |
| Read boundary-layer integrals along configured cuts | pproc `[products]`: `boundary_layer_integrals = true`; original VTK cell values at recorded section cuts ([boundary-layer products](boundary-layer-products.md)). A fixed-frame native comparison exists on 26.124; other conventions need their own evidence | the VTK and section exports of the lines above | none |
| Write sampled velocity fields as VTK, Tecplot or reusable inflow | pproc `[[probes]]`: `field_formats` and `reusable_inflow` ([sampled fields](sampled-fields.md)); volume sections use the same probe sampling route. Evidence is specific to the export, the build and the unit; the guide states it | the probe-point exports or unsteady fluid plots of the lines below | none |
| Cut surface sections and export their Cp and sectional loads | pproc table `[sections]` ([the sections table](post-processing-definitions.md#the-sections-table-and-which-row-is-which)) | `NEW_SURFACE_SECTION_DISTRIBUTION`, `UPDATE_ALL_SURFACE_SECTIONS`, `COMPUTE_SURFACE_SECTIONAL_LOADS`, `EXPORT_ALL_SURFACE_SECTIONS`, `EXPORT_SURFACE_SECTIONAL_LOADS` | 26.120 to 26.127, 27.060 (except `UPDATE_ALL_SURFACE_SECTIONS`) |
| Sample a flow-field plane and export velocity | pproc table `[volume_section]` ([a volume section](pproc-artifact.md#a-volume-section)); steady probes or unsteady/rotor fluid plots become package-written point fields; evidence is specific to the export, the build and the unit ([sampled fields](sampled-fields.md)) | `NEW_PROBE_POINT`, `UPDATE_PROBE_POINTS`, `EXPORT_PROBE_POINTS`, or `UNSTEADY_SOLVER_NEW_FLUID_PLOT` / `UNSTEADY_SOLVER_EXPORT_PLOTS` | 26.124 to 26.127, 27.060 (except `UPDATE_PROBE_POINTS`) |
| Probe the flow at points and along lines (steady rows) | pproc table `[[probes]]` ([the probes table](post-processing-definitions.md#the-probes-table)) | `NEW_PROBE_POINT`, `NEW_PROBE_LINE`, `UPDATE_PROBE_POINTS`, `EXPORT_PROBE_POINTS` | 26.101 to 26.127, 27.060 (except `UPDATE_PROBE_POINTS`) |
| Probe the flow through an unsteady run | pproc table `[[probes]]`, sampled as fluid plots | `UNSTEADY_SOLVER_NEW_FLUID_PLOT`, `UNSTEADY_SOLVER_EXPORT_PLOTS` | 26.124 to 26.127, 27.060 |
| Plot the forces through an unsteady run | pproc table `[plots]` | `UNSTEADY_SOLVER_NEW_FORCE_PLOT`, `UNSTEADY_SOLVER_EXPORT_PLOTS` | 26.124 to 26.127, 27.060 |
| Save residual, load and final section Cp plots | pproc table `[exports]`: `plot_residuals`, `plot_loads` and `plot_sections_cp` ([unsteady plots and averages](unsteady-postprocessing.md)); section Cp is exported once after the march, never at every STEP | `SET_PLOT_TYPE`, `SAVE_PLOT_TO_FILE` | 26.124, 27.060 |
| Export the solver log | pproc table `[exports]`: `log`; row key `EXPORT_LOG`, which the HPC profile's `[log]` table writes, and row key `LOG_OUTPUT` from Python alone | `EXPORT_LOG` | 26.100 to 26.127, 27.060 |
| Export at every step of an unsteady run, from a step on | row keys `EXPORT_UNSTEADY_AFTER_ITER` and `EXPORT_UNSTEADY_AFTER_REV`; counted back from the end of the run, row keys `EXPORT_UNSTEADY_LAST_ITER` and `EXPORT_UNSTEADY_LAST_REV` ([exports that begin after a threshold](workflow-unsteady-rotor.md#exports-that-begin-after-a-threshold)) | `SET_NEW_UNSTEADY_SOLVER_ACTION` | 26.124 to 26.127, 27.060 |
| Sum the loads of groups of surfaces into polars | pproc tables `[groups]` and `[products]` ([what the products are](pproc-artifact.md#what-the-products-are)) | none | none |
| Average an unsteady run over its last steps, per blade and at each azimuth | row keys `LAST_ITERS_AVG` or `LAST_REVS_AVG`, and `BLADES`; pproc tables `[phase_locked]`, `[equations]`, `[glossary]` and `[names]`, and pproc key `blade_pattern` ([post-processing definitions](post-processing-definitions.md)) | none | none |
| Check that a rotor's load has settled from one revolution to the next | pproc table `[per_revolution]`, whose `drift_limit_pct` is the warning threshold ([definition of record](post-processing-definitions.md#per_revolution)) | none | none |
| Correct a quasi-steady wheel's loads with a calibration of your own, beside the raw products, or look at the Theodorsen and Sears functions of each station (not validated) | pproc key `qsteady_correction`, the table `[qsteady_correction]` naming a route, a calibration file of `inputs/calibrations/` and a diagnostic ([Quasi-steady wheel corrections](qsteady-corrections.md)) | none | none |
| Post-process a saved simulation again, without solving it again | row key `ADDITIONAL_PPROC`, naming a second pproc of sections, sectional loads and surface exports, which `pyfs-matrix post --additional-pproc` extracts from each recorded point's final `.fsm` with no solve ([extracting more from a finished point](workflow-additional-post.md#extracting-more-from-a-finished-point-the-additional-post)) | `OPEN`, `NEW_SURFACE_SECTION_DISTRIBUTION`, `UPDATE_ALL_SURFACE_SECTIONS`, `COMPUTE_SURFACE_SECTIONAL_LOADS`, `EXPORT_SOLVER_ANALYSIS_SPREADSHEET`, `EXPORT_ALL_SURFACE_SECTIONS`, `EXPORT_SURFACE_SECTIONAL_LOADS` | 26.120 to 26.127, 27.060 (except `UPDATE_ALL_SURFACE_SECTIONS`) |
| Trace streamlines, on the surface or through the field | pproc table `[streamlines]`, with surface families, seed lines or tubes; commands require verified evidence on the selected build ([streamlines](streamlines.md)) | `GENERATE_ALL_SURFACE_STREAMLINES`, `NEW_OFF_BODY_STREAMLINE`, `EXPORT_ALL_SURFACE_STREAMLINES`, `EXPORT_ALL_OFF_BODY_STREAMLINES` | none |
| Compute far-field forces and conservation ledgers | pproc `[[farfields]]` entries, one per analysis ([far-field products](definitions/the-far-field-family.md)) | none | none |
| Save a picture of the scene, coloured by a variable | not yet: setup table `[[raw]]` ([the raw route](#the-raw-route)) | `SET_SCENE_CONTOUR`, `SAVE_SCENE_AS_IMAGE` | none |
| Export a boundary-layer velocity profile | Separate pproc `[products]` flag `boundary_layer_velocity_profile`; currently refused by name before execution ([profile limits](boundary-layer-products.md#the-separate-velocity-profile-request)). Integral products are not a substitute. The command wrote a profile unattended on 26.127 and 27.060 (one probe on each build); the package does not write or read this file yet. It opens a modal dialog on 26.122 and 26.125 and stops the script on 26.124 | `EXPORT_BL_VELOCITY_PROFILE` | 26.127, 27.060 |
| Export the surface pressures as structural loads | not yet: `EXPORT_SOLVER_ANALYSIS_PLOAD_BDF` is a parameter list, a block the [raw route](#the-raw-route) refuses; a recipe of your own, in Python (a `LEGACY` row) | `EXPORT_SOLVER_ANALYSIS_PLOAD_BDF` | 26.120 to 26.127, 27.060 |
| Import probe points from a file | pproc table `[[probes]]`, whose `points_file` names a file of `inputs/profiles/`: a steady row imports it, an unsteady row turns its points into fluid-plot vertices ([the probes table](post-processing-definitions.md#the-probes-table)) | `PROBE_POINTS_IMPORT` | 26.101 to 26.127, 27.060 |
| Probe a surface property through an unsteady run | pproc table `[[surface_probes]]`, one per named point, parameter and frame ([surface-property histories](sampled-fields.md#surface-property-histories)) | `NEW_UNSTEADY_SOLVER_SURFACE_PROBE` | 27.060 |
| Compute the acoustic signal at observer points, or on a grid of them, from an unsteady run | row keys `ACOUSTIC_SOURCES`, `ACOUSTIC_OBSERVERS`, `ACOUSTIC_OBSERVERS_FILE`, `ACOUSTIC_OBSERVER_TIME` and `ACOUSTIC_SECTION` on an `unsteady` or `unsteady_rotor` row ([acoustic signals](acoustic-emission.md)) | `ACOUSTIC_SOURCES`, `CREATE_NEW_ACOUSTIC_OBSERVER`, `ACOUSTIC_OBSERVERS_IMPORT`, `SET_ACOUSTIC_OBSERVER_TIME`, `COMPUTE_ACOUSTIC_SIGNALS`, `EXPORT_ACOUSTIC_SIGNALS`, `CREATE_ACOUSTIC_SECTION` | 26.124 to 26.127, 27.060 |
| Animate a surface through an unsteady run | not yet: `UNSTEADY_SOLVER_ANIMATION` is a keyword block, which the [raw route](#the-raw-route) refuses; a recipe of your own, in Python (a `LEGACY` row) | `UNSTEADY_SOLVER_ANIMATION` | 27.060 |

## The raw route

A step marked **not yet** has no key of its own. A workflow row can still take
it, in one of three ways, when the command is one line as the solver reads it
(a bare or an inline command). A command that takes a block (a keyword block, a
list of data lines or a list of parameter lines) is refused by the raw route
before anything runs, and the raw table does not carry it: the step says so, and
the way left is a `.fsm` prepared once in the GUI, or a recipe of your own.

**A `[[raw]]` line in the setup preset**: the command as the solver reads it,
and the phase it goes before. Every row naming the preset emits it.

```toml
[[raw]]
command = "SET_TRAILING_EDGE_TYPE 3 RELAXED"
before = "init"
```

**A `RAW` record in the row's own cell**, for that row alone:
`RAW: {COMMAND: SET_TRAILING_EDGE_TYPE 3 RELAXED / BEFORE: init}`.

**A custom flag**, for a command that takes one value: the setup's `[[flags]]`
table gives the command a word of your own, and each row states its value
under that word, here `base_bending: 12.5`.

```toml
[[flags]]
name = "base_bending"
command = "SET_BASE_REGION_BENDING_ANGLE"
```

Each line passes the checks a curated line passes: the command exists on the
row's build, its arguments have the types the command database gives them, and
it keeps the script's phase order. A line that fails is refused at
`pyfs-matrix plan`, before any solver time is spent. A raw line names what it
acts on by index, a fact about one mesh file, so keep it to the case it is
written for. The whole grammar is under
[what a solver preset may say](workflow-input-library.md#what-a-solver-preset-may-say-and-what-happens-to-a-key-that-reaches-nothing).
A step that is more than a few lines, such as meshes united into one surface, is
done once in the GUI and saved as a `.fsm`
([GUI once, script everything after](mesh/how-to.md#the-saved-simulation-gui-once-script-everything-after)),
and a `LEGACY` row runs a recipe of your own, in Python.
