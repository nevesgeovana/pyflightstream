# Compat report: FlightStream 26.127 (2026-12-27)

Tier 2 command-validity evidence produced by the probe harness
(`pyfs-qa probe`); one evidence line per database command of this
version. Database statuses are promoted from this report only
through `pyfs-qa apply-compat`, never edited by hand (CONTRIBUTING.md
invariant 3). Probe scripts and logs are local scratch; this
report is the committed evidence.

## Setup

| Item | Value |
|---|---|
| Executable | Flightstream_2612.exe (sha256 withheld; build 10282026, local, `_private/exe/`, never committed) |
| Executor | LocalExecutor, `-hidden -script` (as run; mechanism FSM-26.120 pp.279-280; argument spelling RPT-023) |
| Package | pyflightstream 0.58.2 |
| Solver identity lines | Simcenter Flightstream version 2612, build #10282026 |

## Summary

16 verified, 1 broken, 0 removed, 361 unprobed.

## Evidence per command

| Command | Outcome | Evidence | Expected effect | Observation |
|---|---|---|---|---|
| ACOUSTIC_SOURCES | unprobed | not probed in this run | NA | missing |
| CREATE_NEW_ACOUSTIC_OBSERVER | unprobed | not probed in this run | NA | missing |
| ACOUSTIC_OBSERVERS_IMPORT | unprobed | not probed in this run | NA | missing |
| DELETE_ACOUSTIC_OBSERVER | unprobed | not probed in this run | NA | missing |
| DELETE_ALL_ACOUSTIC_OBSERVERS | unprobed | not probed in this run | NA | missing |
| SET_ACOUSTIC_OBSERVER_TIME | unprobed | not probed in this run | NA | missing |
| COMPUTE_ACOUSTIC_SIGNALS | unprobed | not probed in this run | NA | missing |
| EXPORT_ACOUSTIC_SIGNALS | unprobed | not probed in this run | NA | missing |
| CREATE_ACOUSTIC_SECTION | unprobed | not probed in this run | NA | missing |
| CREATE_NEW_ACTUATOR | unprobed | not probed in this run | NA | missing |
| SET_ACTUATOR_NAME | unprobed | not probed in this run | NA | missing |
| SET_ACTUATOR_AXIS | unprobed | not probed in this run | NA | missing |
| SET_ACTUATOR_RADIUS | unprobed | not probed in this run | NA | missing |
| SET_PROP_ACTUATOR_RPM | unprobed | not probed in this run | NA | missing |
| SET_PROP_ACTUATOR_PROFILE | unprobed | not probed in this run | NA | missing |
| SET_PROP_ACTUATOR_THRUST | unprobed | not probed in this run | NA | missing |
| SET_PROP_ACTUATOR_SWIRL | unprobed | not probed in this run | NA | missing |
| ENABLE_ACTUATOR | unprobed | not probed in this run | NA | missing |
| DELETE_ACTUATOR | unprobed | not probed in this run | NA | missing |
| SET_ACTUATOR_WAKE_TYPE | unprobed | not probed in this run | NA | missing |
| SET_SOLVER_CONVERGENCE_ITERATIONS | unprobed | not probed in this run | NA | missing |
| SOLVER_MINIMUM_CP | unprobed | not probed in this run | NA | missing |
| REYNOLDS_AVERAGED_DRAG_FORCES | unprobed | not probed in this run | NA | missing |
| SOLVER_SET_MESH_INDUCED_WAKE_VELOCITY | unprobed | not probed in this run | NA | missing |
| SOLVER_SET_FARFIELD_LAYERS | unprobed | not probed in this run | NA | missing |
| SOLVER_UNSTEADY_PRESSURE_AND_KUTTA | unprobed | not probed in this run | NA | missing |
| SET_WAKE_TERMINATION_TIME_STEPS | unprobed | not probed in this run | NA | missing |
| SET_WAKE_ON_WAKE_INDUCTION | unprobed | not probed in this run | NA | missing |
| ADDITIONAL_WAKE_RELAXATION_ITERATION | unprobed | not probed in this run | NA | missing |
| AEROELASTIC_RBF_TYPE | unprobed | not probed in this run | NA | missing |
| LAMINAR_SEPARATION | unprobed | not probed in this run | NA | missing |
| KUTTA_JOUKOWSKI_LIFT_FORCES | unprobed | not probed in this run | NA | missing |
| PRINT_ROTOR_INDUCED_VELOCITIES | unprobed | not probed in this run | NA | missing |
| SET_ADAPTIVE_FIELD_GRID_REFINEMENT | unprobed | not probed in this run | NA | missing |
| ROTOR_INDUCED_VELOCITY_BLENDING | unprobed | not probed in this run | NA | missing |
| SET_WAKE_NUMERICAL_RELAXATION | unprobed | not probed in this run | NA | missing |
| SET_JET_WAKE_DECAY_NORMALIZED_LENGTH | unprobed | not probed in this run | NA | missing |
| SET_WAKE_DECAY_CONSTANT | unprobed | not probed in this run | NA | missing |
| EXECUTE_AEROELASTIC_ANALYSIS | unprobed | not probed in this run | NA | missing |
| ASSIGN_AEROELASTIC_SURFACES | unprobed | not probed in this run | NA | missing |
| ASSIGN_AEROELASTIC_COORDINATE_SYSTEMS | unprobed | not probed in this run | NA | missing |
| IMPORT_AEROELASTIC_STRUCTURAL_NODES | unprobed | not probed in this run | NA | missing |
| DELETE_AEROELASTIC_STRUCTURAL_NODES | unprobed | not probed in this run | NA | missing |
| SET_AEROELASTIC_WORKING_DIRECTORY | unprobed | not probed in this run | NA | missing |
| SET_AEROELASTIC_POST_PROCESSING_SCRIPT | unprobed | not probed in this run | NA | missing |
| SET_AEROELASTIC_STRUCTURAL_EXECUTION_COMMAND | unprobed | not probed in this run | NA | missing |
| SET_AEROELASTIC_ITERATIONS | unprobed | not probed in this run | NA | missing |
| SET_AEROELASTIC_COUPLING_IN_UNSTEADY | unprobed | not probed in this run | NA | missing |
| SET_AEROELASTIC_CONVERGENCE_THRESHOLD | unprobed | not probed in this run | NA | missing |
| SET_DIRECT_AEROELASTIC_MESH_MORPHING | unprobed | not probed in this run | NA | missing |
| CREATE_NEW_BASE_REGION | unprobed | not probed in this run | NA | missing |
| SET_BASE_REGION_CP | unprobed | not probed in this run | NA | missing |
| SET_BASE_REGION_BENDING_ANGLE | unprobed | not probed in this run | NA | missing |
| DETECT_BASE_REGIONS_BY_SURFACE | unprobed | not probed in this run | NA | missing |
| SET_BASE_REGION_TRAILING_EDGES | unprobed | not probed in this run | NA | missing |
| DELETE_BASE_REGION | unprobed | not probed in this run | NA | missing |
| SELECT_BASE_REGION_FACES | unprobed | not probed in this run | NA | missing |
| REMESH_BASE_REGION | unprobed | not probed in this run | NA | missing |
| SET_OUTLET_TRAILING_EDGES | unprobed | not probed in this run | NA | missing |
| SET_TRAILING_EDGE_TYPE | unprobed | not probed in this run | NA | missing |
| DISABLE_WAKE_NODES_ON_TRAILING_EDGE | unprobed | not probed in this run | NA | missing |
| AUTO_DETECT_WAKE_TERMINATION_NODES | unprobed | not probed in this run | NA | missing |
| SET_FREESTREAM | unprobed | not probed in this run | NA | missing |
| FLUID_PROPERTIES | unprobed | not probed in this run | NA | missing |
| AIR_ALTITUDE | unprobed | not probed in this run | NA | missing |
| DETECT_TRAILING_EDGES_BY_SURFACE | unprobed | not probed in this run | NA | missing |
| DETECT_WAKE_TERMINATION_NODES_BY_SURFACE | unprobed | not probed in this run | NA | missing |
| MARK_WAKE_TERMINATION_NODES | unprobed | not probed in this run | NA | missing |
| DETECT_LEADING_EDGES_WAKES_BY_SURFACE | unprobed | not probed in this run | NA | missing |
| IMPORT_WAKE_EDGES_FROM_FILE | unprobed | not probed in this run | NA | missing |
| CAD_BODY_DELETE | unprobed | not probed in this run | NA | missing |
| CAD_BODY_MIRROR | unprobed | not probed in this run | NA | missing |
| CAD_BODY_ROTATE | unprobed | not probed in this run | NA | missing |
| CAD_BODY_SCALE | unprobed | not probed in this run | NA | missing |
| CAD_BODY_TRANSLATE | unprobed | not probed in this run | NA | missing |
| CAD_BODY_SELECT_BY_THRESHOLD | unprobed | not probed in this run | NA | missing |
| IMPORT_CAD | unprobed | not probed in this run | NA | missing |
| CONVERT_CAD_TO_MESH | unprobed | not probed in this run | NA | missing |
| CAD_CREATE_INITIALIZE | unprobed | not probed in this run | NA | missing |
| SET_CAD_CREATE_MERGE_TOLERANCE | unprobed | not probed in this run | NA | missing |
| SET_CAD_CREATE_SPLINE_SEGMENTS | unprobed | not probed in this run | NA | missing |
| SET_CAD_CREATE_SPLINE_LOFT | unprobed | not probed in this run | NA | missing |
| SET_CAD_CURVATURE_REFINEMENT | unprobed | not probed in this run | NA | missing |
| CAD_CREATE_BOX | unprobed | not probed in this run | NA | missing |
| CAD_CREATE_SPHERE | unprobed | not probed in this run | NA | missing |
| CAD_CREATE_CYLINDER | unprobed | not probed in this run | NA | missing |
| CAD_CREATE_SHEET | unprobed | not probed in this run | NA | missing |
| CAD_CREATE_CURVE_POINT | unprobed | not probed in this run | NA | missing |
| CAD_CREATE_CURVE_LINE | unprobed | not probed in this run | NA | missing |
| CAD_CREATE_CURVE_ARC | unprobed | not probed in this run | NA | missing |
| CAD_CREATE_CURVE_SELECT | unprobed | not probed in this run | NA | missing |
| CAD_CREATE_CURVE_UNSELECT | unprobed | not probed in this run | NA | missing |
| CAD_CREATE_CURVE_REVERSE | unprobed | not probed in this run | NA | missing |
| CAD_CREATE_CURVE_DELETE_ALL | unprobed | not probed in this run | NA | missing |
| CAD_CREATE_CURVE_DELETE_SELECTED | unprobed | not probed in this run | NA | missing |
| CAD_CREATE_CURVE_DELETE_UNSELECTED | unprobed | not probed in this run | NA | missing |
| CAD_CREATE_ROTATE_CURVES | unprobed | not probed in this run | NA | missing |
| CAD_CREATE_TRANSLATE_CURVES | unprobed | not probed in this run | NA | missing |
| CAD_CREATE_SCALE_CURVES | unprobed | not probed in this run | NA | missing |
| CAD_CREATE_PROJECT_CURVE | unprobed | not probed in this run | NA | missing |
| CAD_CREATE_PROJECT_MULTI_CURVE | unprobed | not probed in this run | NA | missing |
| CAD_CREATE_REORDER_CURVES | unprobed | not probed in this run | NA | missing |
| CAD_CREATE_CONNECT_CURVES | unprobed | not probed in this run | NA | missing |
| CAD_CREATE_SELF_MEDIAN_FROM_CURVES | unprobed | not probed in this run | NA | missing |
| CAD_CREATE_CURVE_EXPORT_CCS | unprobed | not probed in this run | NA | missing |
| CAD_CREATE_IMPORT_CURVE_TXT | verified | script processing continued past the command, no error between the sentinels, and the effect was observed: the curves exported after the import hold the section. The instrument read: state_before.fsm absent; state_after.fsm absent; length unit None; curve.ccs 1 sections [200pts x 0.001..1.000 y 0.000..0.000 z -0.060..0.060 first (1.000,0.000)]; head: Aircraft;Simcenter_Flightstream_CCS \|  | the curves exported after the import hold the section | state_before.fsm absent; state_after.fsm absent; length unit None; curve.ccs 1 sections [200pts x 0.001..1.000 y 0.000..0.000 z -0.060..0.060 first (1.000,0.000)]; head: Aircraft;Simcenter_Flightstream_CCS \|  |
| CAD_CREATE_IMPORT_CURVE_CCS | unprobed | not probed in this run | NA | missing |
| CAD_CREATE_IMPORT_CURVE_P3D | unprobed | not probed in this run | NA | missing |
| CAD_CREATE_CROSS_SECTION | unprobed | not probed in this run | NA | missing |
| CAD_CREATE_AUTO_CROSS_SECTIONS | broken | the command ran (script processing continued past it) but its effect was not observed; expected: the QA wing gains nine CAD Create cross-section curves after uniform cuts along Y; the saved state before the cutter and the unchanged control contain no curves; this counts curves only, not their geometric accuracy. The instrument read: CAD Create curves: before=0, after=15, control=0; expected 0,9,0 | the QA wing gains nine CAD Create cross-section curves after uniform cuts along Y; the saved state before the cutter and the unchanged control contain no curves; this counts curves only, not their geometric accuracy | CAD Create curves: before=0, after=15, control=0; expected 0,9,0 |
| CAD_CREATE_AUTO_ANNULAR_CROSS_SECTIONS | unprobed | not probed in this run | NA | missing |
| CAD_CREATE_WING_MESH_FROM_CCS | unprobed | not probed in this run | NA | missing |
| CAD_CREATE_FUSELAGE_MESH_FROM_CCS | unprobed | not probed in this run | NA | missing |
| CAD_CREATE_REVOLVE_MESH_FROM_CCS | unprobed | not probed in this run | NA | missing |
| CAD_CREATE_MIRROR_CURVES | unprobed | not probed in this run | NA | missing |
| SET_CCS_TE_BLEND_LENGTH | unprobed | not probed in this run | NA | missing |
| DEFAULT_CCS_FUSELAGE_MESH_SETTINGS | unprobed | not probed in this run | NA | missing |
| CCS_FUSELAGE_MESH_SUBDIVISIONS | unprobed | not probed in this run | NA | missing |
| CCS_FUSELAGE_MESH_GROWTH_SCHEME | unprobed | not probed in this run | NA | missing |
| CCS_FUSELAGE_MESH_GROWTH_RATE | unprobed | not probed in this run | NA | missing |
| CCS_FUSELAGE_MESH_PERIODICITY | unprobed | not probed in this run | NA | missing |
| NEW_CCS_FUSELAGE_REFINEMENT_ZONE | unprobed | not probed in this run | NA | missing |
| DELETE_CCS_FUSELAGE_REFINEMENT_ZONES | unprobed | not probed in this run | NA | missing |
| NEW_CCS_FUSELAGE_RELAXED_TE | unprobed | the command ran without a script abort or logged error, but its effect is not observable with the current instruments; asserted effect: a fuselage lofted after a relaxed trailing edge has a different mesh. The instrument read: reference 1975 vertices 1896 faces geometry digest 0c31847ca2475431; variant 1975 vertices 1896 faces geometry digest 0c31847ca2475431; variant geometry equals reference | a fuselage lofted after a relaxed trailing edge has a different mesh | reference 1975 vertices 1896 faces geometry digest 0c31847ca2475431; variant 1975 vertices 1896 faces geometry digest 0c31847ca2475431; variant geometry equals reference |
| DELETE_CCS_FUSELAGE_RELAXED_TE | unprobed | not probed in this run | NA | missing |
| EXPORT_FUSELAGE_CCS_FILE | verified | script processing continued past the command, no error between the sentinels, and the effect was observed: the CCS file the command names exists and is not empty, written from the six arguments of the signature heading. The instrument read: fuselage_export.csv written, 18255 bytes, 10 lines, first line 'Aircraft;CCS' | the CCS file the command names exists and is not empty, written from the six arguments of the signature heading | fuselage_export.csv written, 18255 bytes, 10 lines, first line 'Aircraft;CCS' |
| ASSIGN_SELECTED_CURVES_TO_CCS_FUSELAGE | unprobed | not probed in this run | NA | missing |
| DEFAULT_CCS_REVOLVE_MESH_SETTINGS | unprobed | not probed in this run | NA | missing |
| CCS_REVOLVE_MESH_SUBDIVISIONS | unprobed | not probed in this run | NA | missing |
| CCS_REVOLVE_MESH_GROWTH_SCHEME | unprobed | not probed in this run | NA | missing |
| CCS_REVOLVE_MESH_GROWTH_RATE | unprobed | not probed in this run | NA | missing |
| CCS_REVOLVE_MESH_PERIODICITY | unprobed | not probed in this run | NA | missing |
| NEW_CCS_REVOLVE_REFINEMENT_ZONE | unprobed | not probed in this run | NA | missing |
| DELETE_CCS_REVOLVE_REFINEMENT_ZONES | unprobed | not probed in this run | NA | missing |
| NEW_CCS_REVOLVE_RELAXED_TE | unprobed | the command ran without a script abort or logged error, but its effect is not observable with the current instruments; asserted effect: a revolve lofted after a relaxed trailing edge has a different mesh. The instrument read: reference 4584 vertices 4661 faces geometry digest eed1c745b483bd96; variant 4584 vertices 4661 faces geometry digest eed1c745b483bd96; variant geometry equals reference | a revolve lofted after a relaxed trailing edge has a different mesh | reference 4584 vertices 4661 faces geometry digest eed1c745b483bd96; variant 4584 vertices 4661 faces geometry digest eed1c745b483bd96; variant geometry equals reference |
| DELETE_CCS_REVOLVE_RELAXED_TE | unprobed | not probed in this run | NA | missing |
| EXPORT_REVOLVE_CCS_FILE | verified | script processing continued past the command, no error between the sentinels, and the effect was observed: the CCS file the command names exists and is not empty, written in the argument form the build's grammar states. The instrument read: revolve_export.csv written, 5526 bytes, 9 lines, first line 'Aircraft;CCS' | the CCS file the command names exists and is not empty, written in the argument form the build's grammar states | revolve_export.csv written, 5526 bytes, 9 lines, first line 'Aircraft;CCS' |
| ASSIGN_SELECTED_CURVES_TO_CCS_REVOLVE_BODY | unprobed | not probed in this run | NA | missing |
| NEW_CCS_WING_CONTROL_SURFACE | unprobed | not probed in this run | NA | missing |
| DEFAULT_CCS_WING_MESH_SETTINGS | unprobed | not probed in this run | NA | missing |
| CCS_WING_MESH_SUBDIVISIONS | unprobed | not probed in this run | NA | missing |
| CCS_WING_MESH_GROWTH_SCHEME | unprobed | not probed in this run | NA | missing |
| CCS_WING_MESH_GROWTH_RATE | unprobed | not probed in this run | NA | missing |
| CCS_WING_MESH_PERIODICITY | unprobed | not probed in this run | NA | missing |
| NEW_CCS_WING_REFINEMENT_ZONE | unprobed | not probed in this run | NA | missing |
| DELETE_CCS_WING_REFINEMENT_ZONES | unprobed | not probed in this run | NA | missing |
| NEW_CCS_WING_MORPHING_SURFACE | verified | script processing continued past the command, no error between the sentinels, and the effect was observed: a wing lofted after a morphing surface has a different mesh. The instrument read: reference 4484 vertices 4366 faces geometry digest 1006ce7d4d98544e; variant 3925 vertices 3750 faces geometry digest 0c4dab66a87fab94; variant geometry differs from reference | a wing lofted after a morphing surface has a different mesh | reference 4484 vertices 4366 faces geometry digest 1006ce7d4d98544e; variant 3925 vertices 3750 faces geometry digest 0c4dab66a87fab94; variant geometry differs from reference |
| NEW_CCS_WING_FLAP_COVE | verified | script processing continued past the command, no error between the sentinels, and the effect was observed: a wing lofted after a flap cove has a different mesh. The instrument read: reference 4484 vertices 4366 faces geometry digest 1006ce7d4d98544e; variant 3561 vertices 3358 faces geometry digest 99d243ef7da25bc3; variant geometry differs from reference | a wing lofted after a flap cove has a different mesh | reference 4484 vertices 4366 faces geometry digest 1006ce7d4d98544e; variant 3561 vertices 3358 faces geometry digest 99d243ef7da25bc3; variant geometry differs from reference |
| DELETE_CCS_WING_CONTROL_SURFACE | unprobed | not probed in this run | NA | missing |
| EXPORT_WING_CCS_FILE | verified | script processing continued past the command, no error between the sentinels, and the effect was observed: the CCS file the command names exists and is not empty, written from the six arguments of the signature heading. The instrument read: wing_export.csv written, 12706 bytes, 9 lines, first line 'Aircraft;CCS' | the CCS file the command names exists and is not empty, written from the six arguments of the signature heading | wing_export.csv written, 12706 bytes, 9 lines, first line 'Aircraft;CCS' |
| ASSIGN_SELECTED_CURVES_TO_CCS_WING | unprobed | not probed in this run | NA | missing |
| CREATE_NEW_COORDINATE_SYSTEM | unprobed | not probed in this run | NA | missing |
| EDIT_COORDINATE_SYSTEM | unprobed | not probed in this run | NA | missing |
| SET_COORDINATE_SYSTEM_ORIGIN | unprobed | not probed in this run | NA | missing |
| SET_COORDINATE_SYSTEM_AXIS | unprobed | not probed in this run | NA | missing |
| ROTATE_COORDINATE_SYSTEM | unprobed | not probed in this run | NA | missing |
| SET_COORDINATE_SYSTEM_NAME | unprobed | not probed in this run | NA | missing |
| NORMALIZE_COORDINATE_SYSTEM | unprobed | not probed in this run | NA | missing |
| TRANSLATE_COORDINATE_SYSTEM | unprobed | not probed in this run | NA | missing |
| DUPLICATE_COORDINATE_SYSTEM | unprobed | not probed in this run | NA | missing |
| MIRROR_COORDINATE_SYSTEM | unprobed | not probed in this run | NA | missing |
| DELETE_COORDINATE_SYSTEM | unprobed | not probed in this run | NA | missing |
| OPEN | unprobed | not probed in this run | NA | missing |
| SAVEAS | unprobed | not probed in this run | NA | missing |
| NEW_SIMULATION | unprobed | not probed in this run | NA | missing |
| CLOSE_FLIGHTSTREAM | unprobed | not probed in this run | NA | missing |
| EXPORT_LOG | unprobed | not probed in this run | NA | missing |
| OUTPUT_SETTINGS_AND_STATUS | unprobed | not probed in this run | NA | missing |
| CLEAR_LOG | unprobed | not probed in this run | NA | missing |
| OUTPUT_SURFACE_INDICES | unprobed | not probed in this run | NA | missing |
| CREATE_FREE_SURFACE_TFI_MESH | unprobed | not probed in this run | NA | missing |
| FREE_SURFACE_EXPORT_TYPE | unprobed | not probed in this run | NA | missing |
| DELETE_FREE_SURFACE | unprobed | not probed in this run | NA | missing |
| CREATE_NEW_INLET | unprobed | not probed in this run | NA | missing |
| SET_INLET_CUSTOM_PROFILE | unprobed | not probed in this run | NA | missing |
| REMESH_INLET | unprobed | not probed in this run | NA | missing |
| DELETE_INLET | unprobed | not probed in this run | NA | missing |
| CREATE_NEW_OUTLET | unprobed | not probed in this run | NA | missing |
| REMESH_OUTLET | unprobed | not probed in this run | NA | missing |
| DELETE_OUTLET | unprobed | not probed in this run | NA | missing |
| IMPORT | unprobed | not probed in this run | NA | missing |
| CCS_IMPORT | unprobed | not probed in this run | NA | missing |
| EXPORT_SURFACE_MESH | unprobed | not probed in this run | NA | missing |
| DELETE_SURFACES | unprobed | not probed in this run | NA | missing |
| TRANSLATE_SURFACE_IN_FRAME | unprobed | not probed in this run | NA | missing |
| TRANSLATE_SURFACE_BY_FRAME | unprobed | not probed in this run | NA | missing |
| SURFACE_SCALE | unprobed | not probed in this run | NA | missing |
| SURFACE_MIRROR | unprobed | not probed in this run | NA | missing |
| SURFACE_LINEAR_COPY_PASTE | unprobed | not probed in this run | NA | missing |
| SURFACE_CIRCULAR_COPY_PASTE | unprobed | not probed in this run | NA | missing |
| SURFACE_SELECT_BY_ID | unprobed | not probed in this run | NA | missing |
| SURFACE_SELECT_BY_THRESHOLD | unprobed | not probed in this run | NA | missing |
| CREATE_NEW_SURFACE_FROM_SELECTION | unprobed | not probed in this run | NA | missing |
| SURFACE_CUT_BY_PLANE | unprobed | not probed in this run | NA | missing |
| SURFACE_COMBINE | unprobed | not probed in this run | NA | missing |
| SURFACE_AUTO_HOLE_FILL | unprobed | not probed in this run | NA | missing |
| SURFACE_INVERT | unprobed | not probed in this run | NA | missing |
| SURFACE_RENAME | unprobed | not probed in this run | NA | missing |
| DELETE_SELECTED_FACES | unprobed | not probed in this run | NA | missing |
| DELETE_DEGENERATE_FACES | unprobed | not probed in this run | NA | missing |
| SELECT_MESH_NODE | unprobed | not probed in this run | NA | missing |
| TRANSFORM_SELECTED_NODES | unprobed | not probed in this run | NA | missing |
| ROTATE_SURFACE | unprobed | not probed in this run | NA | missing |
| BOOLEAN_UNITE_PATH | unprobed | not probed in this run | NA | missing |
| BOOLEAN_UNITE_MESH | unprobed | not probed in this run | NA | missing |
| WRAPPER_SET_INPUT | unprobed | not probed in this run | NA | missing |
| WRAPPER_SET_GLOBAL_SIZE | unprobed | not probed in this run | NA | missing |
| WRAPPER_SET_VERTEX_PROJECTION | unprobed | not probed in this run | NA | missing |
| WRAPPER_SET_ANISOTROPY | unprobed | not probed in this run | NA | missing |
| WRAPPER_CREATE_LOCAL_CONTROL | unprobed | not probed in this run | NA | missing |
| WRAPPER_EDIT_LOCAL_CONTROL | unprobed | not probed in this run | NA | missing |
| WRAPPER_DELETE_ALL_LOCAL_CONTROLS | unprobed | not probed in this run | NA | missing |
| WRAPPER_NEW_VOLUME_CONTROL | unprobed | not probed in this run | NA | missing |
| WRAPPER_DELETE_ALL_VOLUME_CONTROLS | unprobed | not probed in this run | NA | missing |
| WRAPPER_EXECUTE | unprobed | not probed in this run | NA | missing |
| WRAPPER_TRANSFER | unprobed | not probed in this run | NA | missing |
| CREATE_NEW_MOTION | unprobed | not probed in this run | NA | missing |
| SET_MOTION_BOUNDARIES | unprobed | not probed in this run | NA | missing |
| SET_MOTION_MOVING_FRAMES | unprobed | not probed in this run | NA | missing |
| SET_MOTION_COORDINATE_SYSTEM | unprobed | not probed in this run | NA | missing |
| SET_MOTION_START_TIME | unprobed | not probed in this run | NA | missing |
| SET_MOTION_ROTOR_AXIS | unprobed | not probed in this run | NA | missing |
| SET_MOTION_ROTOR_RPM | unprobed | not probed in this run | NA | missing |
| SET_MOTION_SLIPSTREAM_WAKE_STABILIZATION | unprobed | not probed in this run | NA | missing |
| DELETE_MOTION | unprobed | not probed in this run | NA | missing |
| SET_MOTION_MASS_PROPERTIES | unprobed | not probed in this run | NA | missing |
| SET_MOTION_GRAVITY | unprobed | not probed in this run | NA | missing |
| SET_MOTION_CUSTOM_TABLE | unprobed | not probed in this run | NA | missing |
| SET_MOTION_6DOF_INITIAL_VELOCITY | unprobed | not probed in this run | NA | missing |
| SET_MOTION_6DOF_INITIAL_ANGULAR_VELOCITY | unprobed | not probed in this run | NA | missing |
| SET_MOTION_6DOF_ACTIVE_VARIABLES | unprobed | not probed in this run | NA | missing |
| CREATE_NEW_6DOF_EXTERNAL_FORCE | verified | script processing continued past the command, no error between the sentinels, and the effect was observed: the saved simulation changes across the command; the trajectory is read by P4-06m. The instrument read: state_before.fsm 1 boundaries [Wing:288] 288 faces; state_after.fsm 1 boundaries [Wing:288] 288 faces; length unit METER | the saved simulation changes across the command; the trajectory is read by P4-06m | state_before.fsm 1 boundaries [Wing:288] 288 faces; state_after.fsm 1 boundaries [Wing:288] 288 faces; length unit METER |
| CREATE_NEW_6DOF_CUSTOM_FORCE | unprobed | not probed in this run | NA | missing |
| CREATE_NEW_6DOF_SPRING_FORCE | unprobed | not probed in this run | NA | missing |
| DELETE_6DOF_EXTERNAL_FORCE | unprobed | not probed in this run | NA | missing |
| SET_6DOF_MOTION_SYMMETRY_LOADS | unprobed | not probed in this run | NA | missing |
| EXPORT_6DOF_TRAJECTORY | unprobed | not probed in this run | NA | missing |
| SET_PLOT_TYPE | unprobed | not probed in this run | NA | missing |
| SAVE_PLOT_TO_FILE | unprobed | not probed in this run | NA | missing |
| NEW_PROBE_POINT | unprobed | not probed in this run | NA | missing |
| NEW_PROBE_LINE | unprobed | not probed in this run | NA | missing |
| UPDATE_PROBE_POINTS | unprobed | not probed in this run | NA | missing |
| PROBE_POINTS_IMPORT | unprobed | not probed in this run | NA | missing |
| EXPORT_PROBE_POINTS | unprobed | not probed in this run | NA | missing |
| DELETE_PROBE_POINTS | unprobed | not probed in this run | NA | missing |
| SOLVER_SET_AOA | unprobed | not probed in this run | NA | missing |
| SOLVER_SET_SIDESLIP | unprobed | not probed in this run | NA | missing |
| SOLVER_SET_VELOCITY | unprobed | not probed in this run | NA | missing |
| SOLVER_SET_MACH_NUMBER | unprobed | not probed in this run | NA | missing |
| SOLVER_SET_ITERATIONS | unprobed | not probed in this run | NA | missing |
| SOLVER_SET_CONVERGENCE | unprobed | not probed in this run | NA | missing |
| SOLVER_SET_FORCED_ITERATIONS | unprobed | not probed in this run | NA | missing |
| SOLVER_SET_REF_VELOCITY | unprobed | not probed in this run | NA | missing |
| SOLVER_SET_REF_MACH_NUMBER | unprobed | not probed in this run | NA | missing |
| SOLVER_SET_REF_AREA | unprobed | not probed in this run | NA | missing |
| SOLVER_SET_REF_LENGTH | unprobed | not probed in this run | NA | missing |
| SET_MAX_PARALLEL_THREADS | unprobed | not probed in this run | NA | missing |
| SET_SCENE_COLORMAP_TYPE | unprobed | the command ran without a script abort or logged error, but its effect is not observable with the current instruments; asserted effect: the hidden colour bar cannot be inspected; continuation does not verify it | the hidden colour bar cannot be inspected; continuation does not verify it | missing |
| SET_SCENE_COLORMAP_SIZE | unprobed | the command ran without a script abort or logged error, but its effect is not observable with the current instruments; asserted effect: the hidden colour bar cannot be inspected; continuation does not verify it | the hidden colour bar cannot be inspected; continuation does not verify it | missing |
| SET_SCENE_COLORMAP_POSITION | unprobed | the command ran without a script abort or logged error, but its effect is not observable with the current instruments; asserted effect: the hidden colour bar cannot be inspected; continuation does not verify it | the hidden colour bar cannot be inspected; continuation does not verify it | missing |
| SET_SCENE_COLORMAP_SHADING | unprobed | the command ran without a script abort or logged error, but its effect is not observable with the current instruments; asserted effect: the hidden colour bar cannot be inspected; continuation does not verify it | the hidden colour bar cannot be inspected; continuation does not verify it | missing |
| SET_SCENE_COLORMAP_CUSTOM_MODE | unprobed | the command ran without a script abort or logged error, but its effect is not observable with the current instruments; asserted effect: the hidden colour bar cannot be inspected; continuation does not verify it | the hidden colour bar cannot be inspected; continuation does not verify it | missing |
| SET_SCENE_COLORMAP_CUSTOM_RANGE | unprobed | the command ran without a script abort or logged error, but its effect is not observable with the current instruments; asserted effect: the hidden colour bar cannot be inspected; continuation does not verify it | the hidden colour bar cannot be inspected; continuation does not verify it | missing |
| VIEW_RESIZE | unprobed | not probed in this run | NA | missing |
| CHANGE_SCENE_TO_CAD | unprobed | not probed in this run | NA | missing |
| CHANGE_SCENE_TO_GEOMETRY | unprobed | not probed in this run | NA | missing |
| CHANGE_SCENE_TO_SOLVER | unprobed | not probed in this run | NA | missing |
| CHANGE_SCENE_TO_PLOTS | unprobed | not probed in this run | NA | missing |
| SAVE_SCENE_AS_IMAGE | unprobed | not probed in this run | NA | missing |
| SET_SCENE_DEFAULTVIEW | unprobed | not probed in this run | NA | missing |
| SET_SCENE_XY_POSITIVE | unprobed | not probed in this run | NA | missing |
| SET_SCENE_XY_NEGATIVE | unprobed | not probed in this run | NA | missing |
| SET_SCENE_XZ_POSITIVE | unprobed | not probed in this run | NA | missing |
| SET_SCENE_XZ_NEGATIVE | unprobed | not probed in this run | NA | missing |
| SET_SCENE_YZ_POSITIVE | unprobed | not probed in this run | NA | missing |
| SET_SCENE_YZ_NEGATIVE | unprobed | not probed in this run | NA | missing |
| STOP | unprobed | not probed in this run | NA | missing |
| PRINT | unprobed | not probed in this run | NA | missing |
| RUN_SCRIPT | unprobed | not probed in this run | NA | missing |
| SET_SIMULATION_LENGTH_UNITS | unprobed | not probed in this run | NA | missing |
| SET_SIGNIFICANT_DIGITS | unprobed | not probed in this run | NA | missing |
| SET_TRAILING_EDGE_SWEEP_ANGLE | unprobed | not probed in this run | NA | missing |
| SET_VERTEX_MERGE_TOLERANCE | unprobed | not probed in this run | NA | missing |
| SET_GEOMETRIC_EDGE_BLUNTNESS_ANGLE | unprobed | not probed in this run | NA | missing |
| SET_VORTICITY_DRAG_BOUNDARIES | unprobed | not probed in this run | NA | missing |
| DELETE_VORTICITY_DRAG_BOUNDARIES | unprobed | not probed in this run | NA | missing |
| SET_SOLVER_ANALYSIS_LOADS_FRAME | unprobed | not probed in this run | NA | missing |
| SET_ANALYSIS_MOMENTS_MODEL | unprobed | not probed in this run | NA | missing |
| SET_ANALYSIS_SYMMETRY_LOADS | unprobed | not probed in this run | NA | missing |
| SET_LOADS_AND_MOMENTS_UNITS | unprobed | not probed in this run | NA | missing |
| SET_SOLVER_ANALYSIS_BOUNDARIES | unprobed | not probed in this run | NA | missing |
| SET_INVISCID_LOADS | unprobed | not probed in this run | NA | missing |
| SET_SCENE_CONTOUR | unprobed | not probed in this run | NA | missing |
| EXPORT_SOLVER_ANALYSIS_SPREADSHEET | unprobed | not probed in this run | NA | missing |
| EXPORT_SOLVER_ANALYSIS_TECPLOT | unprobed | not probed in this run | NA | missing |
| EXPORT_SOLVER_ANALYSIS_VTK | unprobed | not probed in this run | NA | missing |
| SET_VTK_EXPORT_VARIABLES | unprobed | not probed in this run | NA | missing |
| EXPORT_SOLVER_ANALYSIS_CSV | unprobed | not probed in this run | NA | missing |
| EXPORT_SOLVER_ANALYSIS_PLOAD_BDF | unprobed | not probed in this run | NA | missing |
| EXPORT_SOLVER_ANALYSIS_FORCE_DISTRIBUTIONS | unprobed | not probed in this run | NA | missing |
| EXPORT_BL_VELOCITY_PROFILE | verified | script processing continued past the command, no error between the sentinels, and the effect was observed: the solved wing's upper midspan vertex yields a nonempty profile in a fresh folder and the script reaches the end marker | the solved wing's upper midspan vertex yields a nonempty profile in a fresh folder and the script reaches the end marker | missing |
| DELETE_BL_VELOCITY_PROFILE | unprobed | not probed in this run | NA | missing |
| INITIALIZE_SOLVER | unprobed | not probed in this run | NA | missing |
| SOLVER_PROXIMAL_BOUNDARIES | unprobed | not probed in this run | NA | missing |
| REMOVE_INITIALIZATION | unprobed | not probed in this run | NA | missing |
| START_SOLVER | unprobed | not probed in this run | NA | missing |
| CLEAR_SOLUTION | unprobed | not probed in this run | NA | missing |
| SET_SOLVER_STEADY | unprobed | not probed in this run | NA | missing |
| SET_SOLVER_UNSTEADY | unprobed | not probed in this run | NA | missing |
| SET_BOUNDARY_LAYER_TYPE | unprobed | not probed in this run | NA | missing |
| SET_SOLVER_VISCOUS_COUPLING | unprobed | not probed in this run | NA | missing |
| SET_VISCOUS_EXCLUDED_BOUNDARIES | unprobed | not probed in this run | NA | missing |
| DELETE_VISCOUS_EXCLUDED_BOUNDARIES | unprobed | not probed in this run | NA | missing |
| CREATE_AIRFOIL_SEPARATION | verified | script processing continued past the command, no error between the sentinels, and the effect was observed: a changed saved-state line gains the separation model name | a changed saved-state line gains the separation model name | missing |
| CREATE_AXIAL_VORTEX_SEPARATION | unprobed | not probed in this run | NA | missing |
| CREATE_CYLINDRICAL_BULK_SEPARATION | unprobed | not probed in this run | NA | missing |
| CREATE_STRATFORD_BULK_SEPARATION | unprobed | not probed in this run | NA | missing |
| DELETE_SEPARATION | unprobed | not probed in this run | NA | missing |
| SET_SURFACE_ROUGHNESS | unprobed | not probed in this run | NA | missing |
| SET_THIN_BOUNDARIES | unprobed | not probed in this run | NA | missing |
| DELETE_THIN_BOUNDARIES | unprobed | not probed in this run | NA | missing |
| SOLVER_STABILIZATION | unprobed | not probed in this run | NA | missing |
| DISABLE_SOLVER_REF_VELOCITY | unprobed | not probed in this run | NA | missing |
| STABILITY_TOOLBOX_SETTINGS | unprobed | not probed in this run | NA | missing |
| STABILITY_TOOLBOX_NEW_COEFFICIENT | unprobed | not probed in this run | NA | missing |
| STABILITY_TOOLBOX_DELETE_ALL | unprobed | not probed in this run | NA | missing |
| COMPUTE_STABILITY_COEFFICIENTS | unprobed | not probed in this run | NA | missing |
| STABILITY_TOOLBOX_EXPORT | unprobed | not probed in this run | NA | missing |
| STABILITY_TOOLBOX_ANGLE_INCREMENT | unprobed | not probed in this run | NA | missing |
| NEW_OFF_BODY_STREAMLINE | verified | script processing continued past the command, no error between the sentinels, and the effect was observed: the streamline export written after generation carries data for the seeded streamline | the streamline export written after generation carries data for the seeded streamline | missing |
| NEW_STREAMLINE_DISTRIBUTION | verified | script processing continued past the command, no error between the sentinels, and the effect was observed: the streamline export written after generation carries data for the seeded distribution | the streamline export written after generation carries data for the seeded distribution | missing |
| GENERATE_ALL_OFF_BODY_STREAMLINES | verified | script processing continued past the command, no error between the sentinels, and the effect was observed: the streamline export written afterwards carries generated data | the streamline export written afterwards carries generated data | missing |
| EXPORT_ALL_OFF_BODY_STREAMLINES | unprobed | not probed in this run | NA | missing |
| NEW_OFF_BODY_STREAMTUBE | verified | script processing continued past the command, no error between the sentinels, and the effect was observed: the off-body export after the streamtube holds numeric rows. The instrument read: state_before.fsm absent; state_after.fsm absent; length unit None; offbody.txt 26246 bytes, 198 numeric rows, widths [1, 10] ranges 0..39; head:  \|  \|  | the off-body export after the streamtube holds numeric rows | state_before.fsm absent; state_after.fsm absent; length unit None; offbody.txt 26246 bytes, 198 numeric rows, widths [1, 10] ranges 0..39; head:  \|  \|  |
| SET_OFF_BODY_STREAMLINE_LENGTH | unprobed | not probed in this run | NA | missing |
| SET_ALL_OFF_BODY_STREAMLINES_UPSTREAM | unprobed | not probed in this run | NA | missing |
| SET_ALL_OFF_BODY_STREAMLINES_DOWNSTREAM | unprobed | not probed in this run | NA | missing |
| DELETE_ALL_OFF_BODY_STREAMLINES | unprobed | not probed in this run | NA | missing |
| GENERATE_ALL_SURFACE_STREAMLINES | unprobed | not probed in this run | NA | missing |
| DELETE_ALL_SURFACE_STREAMLINES | unprobed | not probed in this run | NA | missing |
| EXPORT_ALL_SURFACE_STREAMLINES | unprobed | not probed in this run | NA | missing |
| CREATE_NEW_SURFACE_SECTION | unprobed | not probed in this run | NA | missing |
| NEW_SURFACE_SECTION_DISTRIBUTION | unprobed | not probed in this run | NA | missing |
| COMPUTE_SURFACE_SECTIONAL_LOADS | unprobed | not probed in this run | NA | missing |
| EXPORT_SURFACE_SECTIONAL_LOADS | unprobed | not probed in this run | NA | missing |
| UPDATE_ALL_SURFACE_SECTIONS | unprobed | not probed in this run | NA | missing |
| EXPORT_ALL_SURFACE_SECTIONS | unprobed | not probed in this run | NA | missing |
| EXPORT_SURFACE_SECTIONS | unprobed | not probed in this run | NA | missing |
| DELETE_SURFACE_SECTION | unprobed | not probed in this run | NA | missing |
| DELETE_ALL_SURFACE_SECTIONS | unprobed | not probed in this run | NA | missing |
| SWEEPER_SET_AOA_SWEEP | unprobed | not probed in this run | NA | missing |
| SWEEPER_SET_BETA_SWEEP | unprobed | not probed in this run | NA | missing |
| SWEEPER_SET_VELOCITY_SWEEP | unprobed | not probed in this run | NA | missing |
| SWEEPER_SET_MACH_SWEEP | unprobed | not probed in this run | NA | missing |
| SWEEPER_POST_RUN_SCRIPT | unprobed | not probed in this run | NA | missing |
| SWEEPER_CLEAR_SOLUTION | unprobed | not probed in this run | NA | missing |
| SWEEPER_START | unprobed | not probed in this run | NA | missing |
| SWEEPER_EXPORT_SPREADSHEET | unprobed | not probed in this run | NA | missing |
| RESET_SOLVER_SWEEPER | unprobed | not probed in this run | NA | missing |
| DELETE_TRANSITION_TRIP | unprobed | not probed in this run | NA | missing |
| UNSTEADY_SOLVER_NEW_FORCE_PLOT | unprobed | not probed in this run | NA | missing |
| UNSTEADY_SOLVER_NEW_FLUID_PLOT | unprobed | not probed in this run | NA | missing |
| UNSTEADY_SOLVER_DELETE_ALL_PLOTS | unprobed | not probed in this run | NA | missing |
| UNSTEADY_SOLVER_EXPORT_PLOTS | unprobed | not probed in this run | NA | missing |
| NEW_UNSTEADY_SOLVER_SURFACE_PROBE | unprobed | not probed in this run | NA | missing |
| UNSTEADY_SOLVER_ANIMATION | unprobed | not probed in this run | NA | missing |
| SET_NEW_UNSTEADY_SOLVER_ACTION | unprobed | not probed in this run | NA | missing |
| ENABLE_SOLVER_TIME_AVERAGING | verified | script processing continued past the command, no error between the sentinels, and the effect was observed: the saved simulation moves across the command under an unsteady state of three steps; a still file records unprobed. Killed after a minute, since the command it replaces hung 26.124 (C01) | the saved simulation moves across the command under an unsteady state of three steps; a still file records unprobed. Killed after a minute, since the command it replaces hung 26.124 (C01) | missing |
| DISABLE_SOLVER_TIME_AVERAGING | verified | script processing continued past the command, no error between the sentinels, and the effect was observed: the saved simulation moves across the command after the averaging was enabled; a still file records unprobed | the saved simulation moves across the command after the averaging was enabled; a still file records unprobed | missing |
| CREATE_NEW_RECTANGLE_VOLUME_SECTION | unprobed | not probed in this run | NA | missing |
| CREATE_NEW_CIRCLE_VOLUME_SECTION | unprobed | not probed in this run | NA | missing |
| UPDATE_ALL_VOLUME_SECTIONS | unprobed | not probed in this run | NA | missing |
| EXPORT_VOLUME_SECTION_VTK | verified | script processing continued past the command, no error between the sentinels, and the effect was observed: the VTK file the command names exists and is not empty | the VTK file the command names exists and is not empty | missing |
| EXPORT_VOLUME_SECTION_TECPLOT | unprobed | not probed in this run | NA | missing |
| DELETE_VOLUME_SECTION | unprobed | not probed in this run | NA | missing |
| DELETE_ALL_VOLUME_SECTIONS | unprobed | not probed in this run | NA | missing |
| VOLUME_SECTION_WIREFRAME | unprobed | not probed in this run | NA | missing |
| EXPORT_VOLUME_SECTION_2D_VTK | unprobed | not probed in this run | NA | missing |
