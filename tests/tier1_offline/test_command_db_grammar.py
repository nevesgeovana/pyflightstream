"""Tier 1: the per-version grammar overrides, pinned as data.

Seventeen entries state a grammar for some build that differs from the
one the rest use, across twenty-nine rows. Each was hand-written from a
manual page read side by side with another edition's page, which is the
most expensive evidence in this database and the least mechanical:
nothing regenerates it, and until this module nothing pinned it either.
A bulk edit could quietly restore the base grammar and the emitter
would go on writing a line the older solver refuses, silently, for that
build alone.

The nineteen rows added when the three pre-26.100 editions were read
were all NEW rows and not one was a replacement, which is worth stating
because it was not arranged. The mechanical sweep that wrote the other
version rows withheld exactly the commands whose declared arity
disagreed with the page, and those are precisely the commands whose
grammar differs. The two passes were built independently and agree on
which commands are the hard ones.

The delta is the fact worth keeping, so the delta is what the table
below states, rather than a copy of each argument list.
"""

from importlib import resources
from pathlib import Path

import pytest

from pyflightstream.commands import CommandRegistry

# command -> version -> the delta the manual pages showed, in the four
# forms it takes: `names` for an argument set that differs, `enum:<arg>`
# for a value set that differs, `unit:<arg>` for a unit that differs,
# and `optional` for an argument a newer build stopped requiring.
#
# `enum:` said "a value list that GREW" until 2026-08-10 and that was
# wrong for two of the three rows it then carried:
# SET_TRAILING_EDGE_TYPE on 26.100 SHRANK from four tokens to three, and
# CREATE_NEW_MOTION on 26.100 renamed one, ROTARY becoming EUCLIDEAN.
# Three more value deltas were missing from the table entirely, so the
# claim below that this is the review record of every pair of pages read
# twice was false while it was being made.
PER_VERSION_GRAMMAR: dict[str, dict[str, dict[str, object]]] = {
    "CREATE_NEW_MOTION": {
        "25.100": {"enum:type": ("EUCLIDEAN", "6DOF", "CUSTOM")},
        "26.000": {"enum:type": ("EUCLIDEAN", "6DOF", "CUSTOM")},
        "26.100": {"enum:type": ("EUCLIDEAN", "6DOF", "CUSTOM")},
    },
    "SET_TRAILING_EDGE_TYPE": {
        "26.100": {"enum:type": ("STANDARD", "RELAXED", "JET_OUTFLOW")},
    },
    "SET_MOTION_SLIPSTREAM_WAKE_STABILIZATION": {
        "26.100": {"names": ("motion_id", "wake_stabilization")},
    },
    "CREATE_BULK_SEPARATION": {
        "26.101": {"names": ("name", "num_boundaries", "diameter", "boundary_indices")},
    },
    "NEW_CCS_WING_CONTROL_SURFACE": {
        "26.100": {"names": ("name", "v0", "v1", "u0", "u1", "hinge_height", "angle", "slot_gap")},
        "26.101": {"names": ("name", "v0", "v1", "u0", "u1", "hinge_height", "angle", "slot_gap")},
    },
    "NEW_SURFACE_SECTION_DISTRIBUTION": {
        # Five of the seven builds state this list, and the entry-level
        # grammar belongs to the two newest alone. That is the shape the
        # convention produces, the entry recording what the newest
        # edition documents, and it is left visible here rather than
        # inverted: the majority is not the authority, the newest
        # edition is.
        version: {
            "names": (
                "frame",
                "plane",
                "num_sections",
                "plot_direction",
                "surfaces",
                "surface_indices",
            )
        }
        for version in ("25.000", "25.100", "26.000", "26.100", "26.101")
    },
    "AIR_ALTITUDE": {
        # The unit is a manual claim and it belongs in a delta table
        # rather than in the code. The base grammar carries a units
        # TOKEN and so states no unit on the value; this edition takes
        # no token and its page states the value is in feet on the
        # parameter row itself (FSM-25.000 p.286). Same call, factor of
        # 3.28, which is why the helper refuses silence on this build.
        "25.000": {"names": ("value",), "unit:value": "ft"},
    },
    "BOOLEAN_UNITE_MESH": {
        version: {"names": ("num_bodies", "body_unite_types")}
        for version in ("25.000", "25.100", "26.000")
    },
    "CAD_CREATE_AUTO_CROSS_SECTIONS": {
        "25.000": {
            "names": (
                "frame",
                "axis",
                "sections",
                "body_index",
                "growth_scheme",
                "growth_rate",
                "symmetry",
            )
        },
    },
    "EXPORT_SOLVER_ANALYSIS_CSV": {
        "25.000": {
            "names": ("filename", "format", "units", "surfaces", "boundary_indices"),
            "enum:format": (
                "CP-FREESTREAM",
                "CP-REFERENCE",
                "PRESSURE",
                "DIFFERENCE-PRESSURE",
            ),
        },
    },
    "FLUID_PROPERTIES": {
        version: {"names": ("density", "pressure", "sonic_velocity", "temperature", "viscosity")}
        for version in ("25.000", "25.100", "26.000")
    },
    "INITIALIZE_SOLVER": {
        "25.000": {
            "names": (
                "surfaces",
                "surface_toggles",
                "wake_termination_x",
                "symmetry_type",
                "symmetry_periodicity",
                "load_frame",
                "proximity_avoidance",
                "stabilization",
                "stabilization_strength",
                "fast_multipole",
            )
        },
        **{
            version: {
                "names": (
                    "solver_model",
                    "surfaces",
                    "surface_toggles",
                    "wake_termination_x",
                    "symmetry",
                    "symmetry_copies",
                    "wall_collision_avoidance",
                    "stabilization",
                    "stabilization_strength",
                ),
                "enum:solver_model": (
                    "INCOMPRESSIBLE",
                    "SUBSONIC_PRANDTL_GLAUERT",
                    "TRANSONIC_FIELD_PANEL",
                    "SUPERSONIC_LINEAR_DOUBLET",
                    "TANGENT_CONE",
                    "MODIFIED_NEWTONIAN",
                ),
            }
            for version in ("25.100", "26.000")
        },
    },
    "OPEN": {
        "25.000": {"names": ("filename", "reset_parallel_cores", "load_solver_initialization")},
    },
    "SET_PROP_ACTUATOR_PROFILE": {
        version: {"names": ("actuator_index", "units_type", "file_name")}
        for version in ("25.000", "25.100")
    },
    "SURFACE_CIRCULAR_COPY_PASTE": {
        "25.000": {"names": ("surface", "coordinate_system", "axis", "num_copies")},
    },
    "SOLVER_PROXIMAL_BOUNDARIES": {
        "26.121": {"optional": ("boundary_indices",)},
        "26.122": {"optional": ("boundary_indices",)},
        "26.123": {"optional": ("boundary_indices",)},
    },
    "UNSTEADY_SOLVER_NEW_FLUID_PLOT": {
        "26.121": {
            "enum:parameter": (
                "CP_FREE",
                "CP_REF",
                "MACH",
                "VELOCITY",
                "VX",
                "VY",
                "VZ",
                "STATIC_PRESSURE_RATIO",
                "BL_MOMENTUM_THICKNESS",
                "BL_DISPLACEMENT_THICKNESS",
                "BL_TOTAL_THICKNESS",
                "BL_SHAPE_FACTOR",
                "BL_SKIN_FRICTION",
                "BL_TRANSITION_MARKER",
            )
        },
        # 0.25.0 F05: FSM-26.122/751 p.352; 26.124 carries 26.123 (RPT-050).
        "26.122": {
            "enum:parameter": (
                "CP_FREE",
                "CP_REF",
                "MACH",
                "VELOCITY",
                "VX",
                "VY",
                "VZ",
                "STATIC_PRESSURE_RATIO",
                "BL_MOMENTUM_THICKNESS",
                "BL_DISPLACEMENT_THICKNESS",
                "BL_TOTAL_THICKNESS",
                "BL_SHAPE_FACTOR",
                "BL_SKIN_FRICTION",
                "BL_TRANSITION_MARKER",
            )
        },
        # 0.25.0 F05: FSM-26.122/751 p.352; 26.124 carries 26.123 (RPT-050).
        "26.123": {
            "enum:parameter": (
                "CP_FREE",
                "CP_REF",
                "MACH",
                "VELOCITY",
                "VX",
                "VY",
                "VZ",
                "STATIC_PRESSURE_RATIO",
                "BL_MOMENTUM_THICKNESS",
                "BL_DISPLACEMENT_THICKNESS",
                "BL_TOTAL_THICKNESS",
                "BL_SHAPE_FACTOR",
                "BL_SKIN_FRICTION",
                "BL_TRANSITION_MARKER",
            )
        },
        # 0.25.0 F05: FSM-26.122/751 p.352; 26.124 carries 26.123 (RPT-050).
        "26.124": {
            "enum:parameter": (
                "CP_FREE",
                "CP_REF",
                "MACH",
                "VELOCITY",
                "VX",
                "VY",
                "VZ",
                "STATIC_PRESSURE_RATIO",
                "BL_MOMENTUM_THICKNESS",
                "BL_DISPLACEMENT_THICKNESS",
                "BL_TOTAL_THICKNESS",
                "BL_SHAPE_FACTOR",
                "BL_SKIN_FRICTION",
                "BL_TRANSITION_MARKER",
            )
        },
    },
    "SET_SCENE_CONTOUR": {
        # The only value delta in this table that GREW rather than shrank
        # or renamed. FSM-26.123 p.355 appends four displacement values to
        # the 32 the four earlier editions print, and prints them mixed
        # case in a table whose other 32 are lower case, so the whole
        # list is restated here: a per-version override merges argument
        # KEYS and never merges list items, so a partial list would
        # replace the 32 rather than extend them.
        "26.123": {
            "enum:variable": (
                "none",
                "x",
                "y",
                "z",
                "face_area",
                "face_quality",
                "pressure_coefficient_freestream",
                "pressure_coefficient_reference",
                "static_pressure_ratio",
                "mach_number",
                "velocity_x",
                "velocity_y",
                "velocity_z",
                "velocity_magnitude",
                "onset_velocity_x",
                "onset_velocity_y",
                "onset_velocity_z",
                "onset_velocity_magnitude",
                "solver_partition",
                "skin_friction_coefficient",
                "attachment_lines",
                "displacement_thickness",
                "momentum_thickness",
                "shape_factor",
                "streamline_length",
                "transition",
                "transpiration_velocity",
                "separation",
                "doublet_strength",
                "source_strength",
                "stabilization",
                "proximity",
                "FSI_dx",
                "FSI_dy",
                "FSI_dz",
                "FSI_displacement",
            )
        },
    },
}
# 26.124 STATES THE SAME SET_SCENE_CONTOUR GRAMMAR AS 26.123 BECAUSE IT CARRIES THE
# SAME MANUAL: its package's user guide is byte-identical to FSM-26.123, so the
# pages read twice for 26.123 are the pages of 26.124 (FSM-26.124, 2026-09-14).
PER_VERSION_GRAMMAR["SET_SCENE_CONTOUR"]["26.124"] = PER_VERSION_GRAMMAR["SET_SCENE_CONTOUR"][
    "26.123"
]
# 26.124 STATES ITS OWN WAKE-EDGE IMPORT GRAMMAR BECAUSE THE BUILD WAS RUN, not because
# its page changed: FSM-26.124 p.323 still prints the two-value line, and the build refuses
# that line as a syntax error and reads the node list from the path on the next line only
# when the command line carries a third token (RPT-061). The one override here whose
# difference comes from a run rather than from a page.
PER_VERSION_GRAMMAR["IMPORT_WAKE_EDGES_FROM_FILE"] = {
    "26.124": {"names": ("type", "tolerance", "edge_type", "file")},
}

#: Which arguments each override leaves OPTIONAL, stated exhaustively
#: rather than as the exceptions. The `names` tuples above pin the
#: argument SEQUENCE and nothing else, so deleting `required: false`
#: from one argument of one build left the whole tier 1 suite green
#: while turning an omissible keyword into one the emitter writes into
#: every script for that build. Arity versus optionality is exactly what
#: reading the pre-26.100 pages against each other found, so it is the
#: half worth pinning beside the names.
#:
#: A row absent from this mapping asserts that its override leaves NOTHING
#: optional, which is why the check below reads the mapping with a default
#: rather than skipping what it does not find.
PER_VERSION_OPTIONAL: dict[tuple[str, str], tuple[str, ...]] = {
    ("BOOLEAN_UNITE_MESH", "25.000"): ("body_unite_types",),
    ("BOOLEAN_UNITE_MESH", "25.100"): ("body_unite_types",),
    ("BOOLEAN_UNITE_MESH", "26.000"): ("body_unite_types",),
    ("CREATE_BULK_SEPARATION", "26.101"): ("boundary_indices",),
    ("EXPORT_SOLVER_ANALYSIS_CSV", "25.000"): ("boundary_indices",),
    ("INITIALIZE_SOLVER", "25.000"): ("surface_toggles",),
    ("INITIALIZE_SOLVER", "25.100"): (
        "surface_toggles",
        "wake_termination_x",
        "symmetry_copies",
        "wall_collision_avoidance",
        "stabilization",
        "stabilization_strength",
    ),
    ("INITIALIZE_SOLVER", "26.000"): (
        "surface_toggles",
        "wake_termination_x",
        "symmetry_copies",
        "wall_collision_avoidance",
        "stabilization",
        "stabilization_strength",
    ),
    ("NEW_SURFACE_SECTION_DISTRIBUTION", "25.000"): ("surface_indices",),
    ("NEW_SURFACE_SECTION_DISTRIBUTION", "25.100"): ("surface_indices",),
    ("NEW_SURFACE_SECTION_DISTRIBUTION", "26.000"): ("surface_indices",),
    ("NEW_SURFACE_SECTION_DISTRIBUTION", "26.100"): ("surface_indices",),
    ("NEW_SURFACE_SECTION_DISTRIBUTION", "26.101"): ("surface_indices",),
    ("OPEN", "25.000"): ("reset_parallel_cores", "load_solver_initialization"),
    ("SOLVER_PROXIMAL_BOUNDARIES", "26.121"): ("boundary_indices",),
    ("SOLVER_PROXIMAL_BOUNDARIES", "26.122"): ("boundary_indices",),
    ("SOLVER_PROXIMAL_BOUNDARIES", "26.123"): ("boundary_indices",),
}

# 26.125 (item S10): THE EDITION READ AGAINST 26.124's, page against page
# (FSM-26.125 against FSM-26.124, `pyfs-manual register`). Thirty-seven commands
# read differently; these are the ones whose GRAMMAR moved, each a row of its
# own, and the commands whose text moved without a grammar change carry a
# plain row with the reading in its note. Two new delta forms arrive with
# this edition: `sentinel:<arg>`, an index that gains the -1 every-boundary
# form, and `command_line`, a keyword block whose every argument moves onto
# the command line (the six colour-map commands).
_FORCE_SPLIT_125 = (
    "CL",
    "CDP",
    "CDV",
    "CD",
    "FORCE_X",
    "FORCE_Y",
    "FORCE_Z",
    "MOMENT_X",
    "MOMENT_Y",
    "MOMENT_Z",
)
_TE_GEOMETRIES_125 = ("SHARP", "BLUNT", "BLEND", "ROUNDED_BLEND", "OPEN")
PER_VERSION_GRAMMAR_26125: dict[str, dict[str, object]] = {
    "CAD_CREATE_WING_MESH_FROM_CCS": {"enum:te_geometry": _TE_GEOMETRIES_125},
    "EXPORT_WING_CCS_FILE": {"enum:te_geometry": _TE_GEOMETRIES_125},
    "CREATE_AIRFOIL_SEPARATION": {
        "names": ("name", "num_boundaries", "leading_edge_type", "boundary_indices")
    },
    "CREATE_NEW_ACTUATOR": {"enum:subtype": ("CUSTOM", "ELLIPTICAL", "GENERIC")},
    "DETECT_BASE_REGIONS_BY_SURFACE": {"sentinel:boundary_index": -1},
    "DETECT_WAKE_TERMINATION_NODES_BY_SURFACE": {"sentinel:surface_id": -1},
    "DETECT_TRAILING_EDGES_BY_SURFACE": {"optional": ("surface_indices",)},
    "SURFACE_COMBINE": {"optional": ("surface_indices",)},
    "IMPORT": {
        "enum:file_type": (
            "STL",
            "TRI",
            "P3D",
            "INP",
            "STRUCTURED_QUAD",
            "UNSTRUCTURED_QUAD",
            "LAWGS",
            "VTK",
            "AC",
            "FAC",
            "OBJ",
            "NX_NAS_DAT",
            "NAS",
        )
    },
    "IMPORT_WAKE_EDGES_FROM_FILE": {"names": ("type", "tolerance", "edge_type", "file")},
    # The page's sample form, after the heading's form aborted on 26.124 and 26.125
    # and the sample's ran (the probe campaign of 2026-10-05, re-probed).
    "EXPORT_REVOLVE_CCS_FILE": {
        "names": (
            "name",
            "frame",
            "axis",
            "start_angle",
            "end_angle",
            "close_ends",
            "loft_type_u",
            "loft_type_v",
            "file",
        )
    },
    "NEW_CCS_FUSELAGE_RELAXED_TE": {"names": ("u", "v0", "v1", "direction")},
    "NEW_CCS_REVOLVE_RELAXED_TE": {"names": ("u", "v0", "v1", "direction")},
    "NEW_CCS_WING_FLAP_COVE": {
        "names": ("name", "v0", "v1", "u00", "u01", "cove_type", "space", "axis")
    },
    "NEW_CCS_WING_MORPHING_SURFACE": {
        "names": ("name", "v0", "v1", "u0", "u1", "hinge_height", "angle", "space", "axis")
    },
    "SET_SCENE_COLORMAP_CUSTOM_MODE": {"command_line": ("colormap", "custom_range")},
    "SET_SCENE_COLORMAP_CUSTOM_RANGE": {
        "command_line": ("colormap", "cut_off_mode", "maximum", "minimum")
    },
    "SET_SCENE_COLORMAP_POSITION": {"command_line": ("colormap", "x", "y")},
    "SET_SCENE_COLORMAP_SHADING": {"command_line": ("colormap", "reverse", "smooth")},
    "SET_SCENE_COLORMAP_SIZE": {"command_line": ("colormap", "thickness", "height")},
    "SET_SCENE_COLORMAP_TYPE": {"command_line": ("colormap", "type")},
    "SET_VTK_EXPORT_VARIABLES": {
        "enum:variables": (
            "X",
            "Y",
            "Z",
            "CF",
            "CP",
            "CP_REFERENCE",
            "CP_FREESTREAM",
            "MACH",
            "VX",
            "VY",
            "VZ",
            "VTOT",
            "PSTATIC",
            "BLMOM",
            "BLDISP",
            "BLTHICK",
            "SHAPEFACTOR",
            "TRANS",
            "SEP",
            "BLLENGTH",
            "AREA",
            "VORTICITY",
            "C_H",
            "Q_FLUX",
            "WALL_TEMP",
        )
    },
    "STABILITY_TOOLBOX_NEW_COEFFICIENT": {"enum:numerator": _FORCE_SPLIT_125},
    # CDI and CDO stay: the 26.125 solver ran them (RPT-160) beside the CDP and
    # CDV its page lists.
    "UNSTEADY_SOLVER_NEW_FORCE_PLOT": {
        "enum:parameter": ("CL", "CDI", "CDO", "CDP", "CDV", *_FORCE_SPLIT_125[3:])
    },
    # The two whose 26.125 page reads as 26.124's, carried with the text.
    "SET_SCENE_CONTOUR": PER_VERSION_GRAMMAR["SET_SCENE_CONTOUR"]["26.124"],
    "UNSTEADY_SOLVER_NEW_FLUID_PLOT": PER_VERSION_GRAMMAR["UNSTEADY_SOLVER_NEW_FLUID_PLOT"][
        "26.124"
    ],
}
for _command, _delta in PER_VERSION_GRAMMAR_26125.items():
    PER_VERSION_GRAMMAR.setdefault(_command, {})["26.125"] = _delta
PER_VERSION_OPTIONAL.update(
    {
        ("CREATE_AIRFOIL_SEPARATION", "26.125"): ("boundary_indices",),
        ("CREATE_NEW_ACTUATOR", "26.125"): (),
        ("DETECT_TRAILING_EDGES_BY_SURFACE", "26.125"): ("surface_indices",),
        ("IMPORT", "26.125"): ("clear",),
        ("SET_VTK_EXPORT_VARIABLES", "26.125"): ("variables",),
        ("STABILITY_TOOLBOX_NEW_COEFFICIENT", "26.125"): ("boundary_indices",),
        ("SURFACE_COMBINE", "26.125"): ("surface_indices",),
        ("UNSTEADY_SOLVER_NEW_FORCE_PLOT", "26.125"): ("boundary_indices",),
    }
)


# P0420, PFS-2003.11: FSM-25.000/25.100/26.000, ten formerly withheld rows.
for _command in ("IMPORT_CAD", "CAD_CREATE_IMPORT_CURVE_CCS"):
    PER_VERSION_GRAMMAR.setdefault(_command, {}).update(
        {version: {"names": ("file",)} for version in ("25.000", "25.100", "26.000")}
    )
for _version in ("25.000", "25.100"):
    PER_VERSION_GRAMMAR.setdefault("SET_SCENE_CONTOUR", {})[_version] = {
        "enum:variable": tuple(str(n) for n in range(26))
    }
    PER_VERSION_GRAMMAR.setdefault("NEW_OFF_BODY_STREAMTUBE", {})[_version] = {
        "names": ("radius", "frame", "axis", "radial_subdivisions", "azimuth_subdivisions"),
        "enum:axis": ("1", "2", "3"),
    }


# 26.126 (FR-3402): NO EDITION OF ITS OWN IS READ. Its package ships an older
# edition than FSM-26.125, so its rows are carried from 26.125 word for word,
# argument overrides included, and every 26.125 delta and optionality line is
# its delta and optionality line too. Derived from the 26.125 rows rather than
# retyped, so the two builds cannot drift apart here while the database keeps
# them equal; a 26.126 reading that moves a grammar becomes its own line.
for _command, _rows in PER_VERSION_GRAMMAR.items():
    if "26.125" in _rows:
        _rows["26.126"] = _rows["26.125"]
PER_VERSION_OPTIONAL.update(
    {
        (_command, "26.126"): _optional
        for (_command, _version), _optional in list(PER_VERSION_OPTIONAL.items())
        if _version == "26.125"
    }
)

# FSM-26.127 inherits the 26.126 forms except for the readings below.
for _command, _rows in PER_VERSION_GRAMMAR.items():
    if "26.126" in _rows:
        _rows["26.127"] = _rows["26.126"]
PER_VERSION_OPTIONAL.update(
    {
        (_command, "26.127"): _optional
        for (_command, _version), _optional in list(PER_VERSION_OPTIONAL.items())
        if _version == "26.126"
    }
)


# Start with the 26.127 overrides and refine them below. The two changed separation
# commands used the base grammar through 26.127.
for _command, _rows in PER_VERSION_GRAMMAR.items():
    if "26.127" in _rows:
        _rows["27.060"] = _rows["26.127"]
PER_VERSION_OPTIONAL.update(
    {
        (_command, "27.060"): _optional
        for (_command, _version), _optional in list(PER_VERSION_OPTIONAL.items())
        if _version == "26.127"
    }
)


PER_VERSION_GRAMMAR["CREATE_AXIAL_VORTEX_SEPARATION"] = {
    "27.060": {
        "names": (
            "name",
            "num_boundaries",
            "frame",
            "body_axis",
            "diameter",
            "sharp_nose_vortices",
            "vortex_breakdown",
            "boundary_indices",
        )
    }
}
PER_VERSION_OPTIONAL[("CREATE_AXIAL_VORTEX_SEPARATION", "27.060")] = ("boundary_indices",)


PER_VERSION_GRAMMAR["CREATE_STRATFORD_BULK_SEPARATION"] = {
    "27.060": {"names": ("name", "num_boundaries", "pressure_coefficient", "boundary_indices")}
}
PER_VERSION_OPTIONAL[("CREATE_STRATFORD_BULK_SEPARATION", "27.060")] = ("boundary_indices",)


# FSM-27.060 pp.301-303, 340, 348-349, 365-366 and 382.
PER_VERSION_GRAMMAR["CREATE_FREE_SURFACE_TFI_MESH"] = {
    "27.060": {
        "names": (
            "z_offset",
            "x_min",
            "x_max",
            "y_length",
            "hull_points",
            "lateral_points",
            "symmetry_faces",
        )
    }
}
PER_VERSION_GRAMMAR["CAD_CREATE_IMPORT_CURVE_TXT"] = {
    "27.060": {"names": ("units", "dimensions", "frame", "plane", "replace_curve_index", "file")}
}
PER_VERSION_GRAMMAR["CAD_CREATE_CROSS_SECTION"] = {
    "27.060": {"names": ("frame", "plane", "offset", "body_index", "quadrant", "cad_mesh")}
}
PER_VERSION_GRAMMAR["CREATE_NEW_6DOF_EXTERNAL_FORCE"] = {
    "27.060": {
        "names": (
            "motion_id",
            "x",
            "y",
            "z",
            "t_start",
            "delta_t",
            "fx",
            "fy",
            "fz",
            "origin_frame",
            "force_frame",
        )
    }
}
PER_VERSION_GRAMMAR["NEW_OFF_BODY_STREAMLINE"] = {
    "27.060": {"names": ("frame_index", "position_x", "position_y", "position_z", "direction")}
}
PER_VERSION_GRAMMAR["NEW_STREAMLINE_DISTRIBUTION"] = {
    "27.060": {
        "names": (
            "frame_index",
            "position_1_x",
            "position_1_y",
            "position_1_z",
            "position_2_x",
            "position_2_y",
            "position_2_z",
            "num_streamlines",
        )
    }
}
for _command, _rows in PER_VERSION_GRAMMAR.items():
    if _command.startswith("SET_SCENE_COLORMAP_"):
        _rows["27.060"] = {**_rows["27.060"], "enum:colormap": ("PRIMARY", "FREE_SURFACE")}

# FSM-26.127 pp.299-301, 338, 346-347, 353, 363-364 and 380. These changes
# already appear in this edition. The two new separation commands above
# belong to 27.060 alone (FSM-27.060 p.356).
for _command, _rows in PER_VERSION_GRAMMAR.items():
    if _command.startswith("SET_SCENE_COLORMAP_") or _command in {
        "CAD_CREATE_IMPORT_CURVE_TXT",
        "CAD_CREATE_CROSS_SECTION",
        "CREATE_AIRFOIL_SEPARATION",
        "CREATE_FREE_SURFACE_TFI_MESH",
        "CREATE_NEW_6DOF_EXTERNAL_FORCE",
        "NEW_OFF_BODY_STREAMLINE",
        "NEW_STREAMLINE_DISTRIBUTION",
    }:
        _rows["26.127"] = _rows["27.060"]
# FSM-26.127 pp.300, 380 and FSM-27.060 pp.302, 382.
for _version in ("26.127", "27.060"):
    PER_VERSION_GRAMMAR["CAD_CREATE_AUTO_CROSS_SECTIONS"][_version] = {
        "enum:cad_mesh": ("CAD", "MESH")
    }
    PER_VERSION_GRAMMAR["NEW_OFF_BODY_STREAMTUBE"][_version] = {
        "enum:axis": ("X", "Y", "Z", "1", "2", "3")
    }


def _layout_delta(command: str, version: str, arg: str, field: str) -> bool:
    """Say whether a delta table names this field of this argument (the 26.125 forms)."""
    delta = PER_VERSION_GRAMMAR.get(command, {}).get(version, {})
    if field == "type":
        return (
            command == "CAD_CREATE_AUTO_CROSS_SECTIONS"
            and version in {"26.127", "27.060"}
            and arg == "cad_mesh"
        )
    if field == "all_sentinel":
        return f"sentinel:{arg}" in delta
    if field == "on_command_line":
        command_line = delta.get("command_line", ())
        return isinstance(command_line, tuple) and arg in command_line
    return False


def _overrides():
    """Return the registry and every (command, version) row stating args."""
    registry = CommandRegistry.load()
    found: dict[str, dict[str, tuple]] = {}
    for name, entry in registry.commands.items():
        for version, row in entry.versions.items():
            if row.args:
                found.setdefault(name, {})[version] = row.args
    return registry, found


def test_the_set_of_per_version_grammars_is_the_set_this_table_states():
    """A tenth override arriving unlisted is a finding, not a pass.

    The table is the review record of every pair of pages read twice. An
    override added without a line here was written by nobody's reading,
    and this is the assertion that makes adding one cost a sentence.
    """
    _, found = _overrides()
    listed = {(name, version) for name, rows in PER_VERSION_GRAMMAR.items() for version in rows}
    actual = {(name, version) for name, rows in found.items() for version in rows}
    assert actual == listed, (
        "the database and this table disagree about which builds state their own "
        f"grammar; only in the database: {sorted(actual - listed)}; only in the "
        f"table: {sorted(listed - actual)}"
    )


@pytest.mark.parametrize("command", sorted(PER_VERSION_GRAMMAR))
def test_a_per_version_grammar_actually_differs_from_the_base(command):
    """An override equal to the base is dead weight that reads as evidence.

    A reader who sees a row stating its own grammar concludes the
    editions were compared and found to differ. If the two are
    identical, that conclusion is wrong, and the row should be deleted
    rather than left to mislead.
    """
    registry, found = _overrides()

    def shape(a):
        return (a.name, a.required, a.values, a.all_sentinel, a.on_command_line)

    base = tuple(shape(a) for a in registry.commands[command].args)
    for version, args in found[command].items():
        override = tuple(shape(a) for a in args)
        assert override != base, (
            f"{command} states a grammar for {version} that is identical to the base "
            "grammar, so it claims a difference it does not have"
        )


@pytest.mark.parametrize("command", sorted(PER_VERSION_GRAMMAR))
def test_a_per_version_grammar_differs_in_the_way_the_manual_says(command):
    """The delta itself, per pair, in each of the three forms."""
    registry, found = _overrides()
    entry = registry.commands[command]
    for version, expected in PER_VERSION_GRAMMAR[command].items():
        by_name = {a.name: a for a in found[command][version]}
        if "names" in expected:
            assert tuple(by_name) == expected["names"], (
                f"{command} on {version} takes a different argument list than recorded"
            )
        for arg_name in expected.get("optional", ()):
            assert by_name[arg_name].required is False, (
                f"{command} on {version} must leave {arg_name} optional; that build "
                "documents a call form omitting it entirely"
            )
            base_arg = next(a for a in entry.args if a.name == arg_name)
            assert base_arg.required is True, (
                f"{command} already leaves {arg_name} optional in the base grammar, "
                "so the override records nothing"
            )
        for key, unit in expected.items():
            if not key.startswith("unit:"):
                continue
            arg_name = key.removeprefix("unit:")
            assert by_name[arg_name].unit == unit, (
                f"{command} on {version} states a different unit for {arg_name} than "
                "recorded; a unit is a manual claim and moves with its page"
            )
            base_arg = next(a for a in entry.args if a.name == arg_name)
            assert base_arg.unit != unit, (
                f"{command} records the same {arg_name} unit for {version} as for "
                "every other build, so the row claims a difference it does not have"
            )
        for key, sentinel in expected.items():
            if not key.startswith("sentinel:"):
                continue
            arg_name = key.removeprefix("sentinel:")
            assert by_name[arg_name].all_sentinel == sentinel, (
                f"{command} on {version} must take {sentinel} for every boundary in "
                f"{arg_name}; that build's page prints the form"
            )
        for arg_name in expected.get("command_line", ()):
            assert by_name[arg_name].on_command_line is True, (
                f"{command} on {version} writes {arg_name} on the command line, as that "
                "build's page prints the command on one line"
            )
        for key, values in expected.items():
            if not key.startswith("enum:"):
                continue
            arg_name = key.removeprefix("enum:")
            assert by_name[arg_name].values == values, (
                f"{command} on {version} accepts a different value set than recorded"
            )
            base_arg = next(a for a in entry.args if a.name == arg_name)
            assert base_arg.values != values, (
                f"{command} records the same {arg_name} values for {version} as for "
                "every other build"
            )


def test_a_list_argument_keeps_its_separator_across_a_per_version_override():
    """The one defect this family has actually produced.

    A 26.121 override of SOLVER_PROXIMAL_BOUNDARIES was written with a
    comma separator while every other build writes one index per line.
    Restating a whole argument in order to change one flag is how a
    second flag changes by accident, and the emitted line was wrong for
    that build alone, which no single-version test would have caught.
    """
    registry, found = _overrides()
    for command, rows in found.items():
        base = {a.name: a for a in registry.commands[command].args}
        for version, args in rows.items():
            for arg in args:
                if arg.name not in base or base[arg.name].separator is None:
                    continue
                assert arg.separator == base[arg.name].separator, (
                    f"{command} on {version} writes {arg.name} with the {arg.separator} "
                    f"separator while every other build uses {base[arg.name].separator}; "
                    "a per-version override is for the difference the manual states, "
                    "not for the flags around it"
                )


def test_every_field_an_override_leaves_unstated_is_filled_from_the_base():
    """The inheritance itself, pinned, rather than two of its outcomes.

    Two guards in this repository catch a lost `separator` and a lost
    `cites`, and both were written after that field went missing. They
    are the only two, and the fill covers more: measured on the shipped
    database, 29 override arguments inherit at least one key, across
    `cites`, `unit`, `separator` and `joins_previous`.

    Narrowing the fill to skip `joins_previous` and `unit` left the whole
    tier 1 suite green while changing what INITIALIZE_SOLVER emits on
    two builds, from one line to two:

        SYMMETRY MIRROR 2   becomes   SYMMETRY MIRROR
                                      SYMMETRY_COPIES 2

    A wrong script for those builds alone, silently, which is the defect
    class the validator was added to end. So this asserts the MECHANISM
    and not a list of fields: for every key the base declares and the
    override does not write, the loaded value must equal the base's.

    It reads the raw YAML because that is where "did not write it" is
    observable at all; on the parsed models an omitted field and one
    stated at its default are the same value, which is the whole reason
    the validator runs before parsing.
    """
    import yaml  # noqa: PLC0415

    registry = CommandRegistry.load()
    checked = 0
    for path in resources.files("pyflightstream.commands").iterdir():
        if not path.name.endswith(".yaml") or path.name == "_meta.yaml":
            continue
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        for name, body in raw.items():
            base_raw = {arg["name"]: arg for arg in body.get("args") or []}
            if not base_raw:
                continue
            entry = registry.commands[name]
            base_parsed = {arg.name: arg for arg in entry.args}
            for version, row in (body.get("versions") or {}).items():
                if not isinstance(row, dict) or not row.get("args"):
                    continue
                loaded = {arg.name: arg for arg in entry.versions[version].args}
                for written in row["args"]:
                    inherited_from = base_raw.get(written["name"])
                    if inherited_from is None:
                        continue
                    for key in inherited_from:
                        if key in written or key == "name":
                            continue
                        checked += 1
                        assert getattr(loaded[written["name"]], key) == getattr(
                            base_parsed[written["name"]], key
                        ), (
                            f"{name} on {version} states no {key!r} for argument "
                            f"{written['name']!r}, so it must carry the base entry's "
                            "value; an override states its difference and inherits "
                            "everything else"
                        )
    # 33 fields inherit in the shipped database, distributed cites 12,
    # unit 12, separator 7 and joins_previous 2. The floor was written
    # as 25 against a stated 29, so its message contradicted its own
    # output and its slack was 8 rather than the 4 intended: a 24
    # percent silent-drop budget on a guard whose subject is drops.
    # Deleting a whole ROW is caught by the set assertion above, so this
    # floor's real job is only that the walk still reaches the chapter
    # files, and it sits near the true value.
    # EXACT, not a floor. Two floors were tried, at 25 against a stated
    # 29 and then at 30 against a measured 33, and both had slack enough
    # for whole chapter files to drop out of the walk unnoticed: four of
    # seven, at the second. Deleting a row is caught by the set
    # assertion above, so all this has left to say is that the walk
    # still reaches everything, and a number says it. It moves when an
    # override is added, which costs a sentence in a delta table anyway.
    # 0.25.0 F05: three fluid-plot overrides (26.122, 26.123, 26.124).
    # 0.27.0 G02: the IMPORT_WAKE_EDGES_FROM_FILE 26.124 override (RPT-061) names
    # type and tolerance by name alone, which inherit type and values, and type and
    # unit: four fields.
    # 0.37.0 item S10: the twenty-five 26.125 overrides name their arguments
    # and inherit the rest, 142 fields more.
    # P0420: the ten manual layout readings add two inherited fields.
    # FR-3402: the 26.125 overrides carried to 26.126 word for word, 141 more.
    # FR-3406: the same overrides carried again to 26.127, 141 more.
    # FR-3837 carries 141 fields and inherits 20 across the two new signatures.
    # Six further edition signatures inherit 46 fields.
    # PFS-2279: reconciled forms add 74, the two 27.060 rows another 28.
    assert checked == 771, (
        f"{checked} inherited fields were checked instead of 771. "
        "A change "
        "here is an override that stopped inheriting or started, both of which are "
        "readable in the diff; a DROP with no such diff means the walk stopped "
        "reaching a chapter file"
    )


def test_each_override_leaves_optional_exactly_what_this_table_says():
    """Optionality, pinned per row, because the names tuples do not pin it.

    Deleting `required: false` from `wake_termination_x` in the 25.100
    INITIALIZE_SOLVER override left the whole suite green. That change
    makes the emitter demand a keyword on one build that the build's own
    manual documents a call form without, so a caller who omits it is
    refused for a reason the manual contradicts.
    """
    _, found = _overrides()
    for command, rows in sorted(found.items()):
        for version, args in sorted(rows.items()):
            optional = tuple(arg.name for arg in args if not arg.required)
            expected = PER_VERSION_OPTIONAL.get((command, version), ())
            assert optional == expected, (
                f"{command} on {version} leaves {optional} optional and this table "
                f"says {expected}. A change here is a claim about a call form the "
                "manual prints, so it moves with the page rather than with the code"
            )


#: The fields on which an override argument may differ from the base
#: argument of the same name, each of them named per row by a delta
#: table above. Measured across the shipped database on 2026-08-10:
#: `required` in three places, `values` in six, and `unit` in one. The
#: unit joined the same day and by this guard firing on it, which is the
#: intended way for a tenth field to arrive: as a finding a reader
#: answers, not as a silent difference. Every other field is identical
#: everywhere.
_FIELDS_A_DELTA_MAY_TOUCH = frozenset({"required", "values", "unit"})

#: Every field an ArgSpec carries that the check below compares.
_COMPARED_FIELDS = (
    "type",
    "values",
    "required",
    "unit",
    "separator",
    "cites",
    "own_line",
    "joins_previous",
    "on_command_line",
    "fixed_length",
    "all_sentinel",
)


def test_an_override_differs_from_its_base_only_where_a_delta_table_says_so():
    """Everything the two delta tables do not name, pinned in one loop.

    `PER_VERSION_GRAMMAR` pins argument NAMES and value sets;
    `PER_VERSION_OPTIONAL` pins optionality. Between them they leave
    `type`, `unit`, `separator`, `cites`, `own_line`, `joins_previous`,
    `on_command_line`, `fixed_length` and `all_sentinel` unguarded
    across 136 override argument declarations, and retyping one
    argument of one build from int to float left the whole tier 1 suite
    green while making the emitter render 3.0 where that build's page
    prints 3.

    Closed as one loop rather than nine table columns because the data
    allows it: measured over the shipped database, an override differs
    from its base on `required` and `values` and on nothing else, ever.
    A tenth field starting to differ is a finding for a reader, which is
    what this says when it fires.
    """
    registry, found = _overrides()
    compared = 0
    for command, rows in sorted(found.items()):
        base = {arg.name: arg for arg in registry.commands[command].args}
        for version, args in sorted(rows.items()):
            for arg in args:
                inherited = base.get(arg.name)
                if inherited is None:
                    continue
                for field in _COMPARED_FIELDS:
                    if field in _FIELDS_A_DELTA_MAY_TOUCH:
                        continue
                    if _layout_delta(command, version, arg.name, field):
                        if field == "type":
                            assert arg.type.value == "enum" and inherited.type.value == "str"
                        continue
                    compared += 1
                    assert getattr(arg, field) == getattr(inherited, field), (
                        f"{command} on {version} gives {arg.name!r} a different {field!r} "
                        f"from the base grammar. Only required and values have ever "
                        "differed in this database; a change here is either a manual "
                        "claim that needs its page and a line in a delta table, or an "
                        "edit nobody meant"
                    )
    # EXACT, for the reason the sibling floor above gives. At 900 the
    # slack was 162 and sixteen of the seventeen commands could vanish
    # from the walk with it green, on a guard whose subject is silent
    # drops. 944 is 118 override arguments with a base counterpart times
    # the eight fields no delta table may name; the other 18 arguments
    # name nothing the base carries and are skipped. It was 1062 before
    # `unit` became a delta form, which is one fewer compared field.
    # 952 since 2026-08-19: the SET_SCENE_CONTOUR 26.123 override adds one
    # argument the base also carries, times the same eight fields.
    # 960 since 2026-09-14: the same override carried to 26.124, whose manual
    # is the 26.123 file, adds the same argument once more.
    # 976 since 2026-09-15: CREATE_NEW_MOTION gains the EUCLIDEAN override on
    # 25.100 and 26.000, whose pages name that type (FSM-25.100 p.306, FSM-26.000
    # p.305), one argument each.
    # 0.25.0 F05: three fluid-plot overrides (26.122, 26.123, 26.124).
    # 0.27.0 G02: the IMPORT_WAKE_EDGES_FROM_FILE 26.124 override (RPT-061) carries
    # two arguments the base also carries, type and tolerance, times the eight fields.
    # 0.37.0 item S10: the 26.125 overrides add 693 comparisons; the fields a
    # `sentinel:` or `command_line` delta names are skipped for that argument only.
    # 1821 since the 26.125 revolve export override (five arguments the base carries).
    # 2682 since FR-3402: the 26.125 overrides carried to 26.126 word for word add
    # the 733 comparisons they make on 26.125. 3415 since FR-3406: carried again to
    # 26.127, the same 733.
    # FR-3837 carries 733 and compares eight fields on ten separation arguments.
    # Six further edition signatures share 34 arguments with the base.
    # PFS-2279: reconciled forms add 399, the two 27.060 rows another 127.
    assert compared == 5026, (
        f"{compared} field comparisons ran instead of 5026. "
        "A rise is an override gaining an argument the base also carries, a fall is "
        "one losing it or the walk losing a chapter file"
    )


def test_every_value_delta_in_the_database_is_one_this_table_names():
    """The other direction, which the pair check does not cover.

    `test_the_set_of_per_version_grammars_is_the_set_this_table_states`
    compares (command, version) PAIRS, so a value set differing on a row
    already listed for some other reason is invisible to it. Appending
    an invented token to one override's value list passed the whole
    suite, on a row the table names for its argument set.

    `required` has had this guard since PER_VERSION_OPTIONAL, which
    reads with a default so a row absent from it asserts nothing is
    optional. This is the same shape for values.
    """
    registry, found = _overrides()
    measured = set()
    for command, rows in found.items():
        base = {arg.name: arg for arg in registry.commands[command].args}
        for version, args in rows.items():
            for arg in args:
                inherited = base.get(arg.name)
                if inherited is not None and arg.values != inherited.values:
                    measured.add((command, version, arg.name))
    listed = {
        (command, version, key.removeprefix("enum:"))
        for command, rows in PER_VERSION_GRAMMAR.items()
        for version, delta in rows.items()
        for key in delta
        if key.startswith("enum:")
    }
    assert measured == listed, (
        "the database and this table disagree about which overrides state their own "
        f"value set; only in the database: {sorted(measured - listed)}; only in the "
        f"table: {sorted(listed - measured)}. A value set is a manual claim and costs "
        "a line here"
    )


# --- what an enum's `values` list MEANS (PFS-2003.03) -------------------------
#
# Measured on 2026-09-09 over every enum of the database: the only
# arguments whose value list mixes names and digits are the AXIS family,
# six of them, each listing X, Y, Z beside 1, 2, 3. Ten more axis
# arguments list the letters alone. Nothing else in the database mixes
# the two alphabets, so the rule below is written for the family it was
# measured on, and the pins name every member of both halves so a
# reading that moves one is a line here.
#
# The rule, decided in the session's seat under the author's night
# authorization of 2026-09-08 and written in docs/srs/data-model.md:
# `values` is the ACCEPTED vocabulary, everything the manual says the
# solver takes for that argument, digits included. A narrowing this
# library chooses to offer belongs to the helper that offers it, never
# to `values`, because the emitter reads `values` to refuse and a
# refusal of a token the solver accepts is a false refusal.

#: Axis arguments whose page, as read on 2026-08-06, states or samples
#: the index form beside the letters (the notes at CAD_BODY_ROTATE and
#: SURFACE_ROTATE record the two ways a page says so).
AXIS_WITH_INDEX_FORM = {
    ("CAD_BODY_ROTATE", "axis"),
    ("CAD_CREATE_ROTATE_CURVES", "axis"),
    ("ROTATE_COORDINATE_SYSTEM", "rotation_axis"),
    ("SURFACE_ROTATE", "axis"),
    ("SET_MOTION_ROTOR_AXIS", "axis"),
    ("CREATE_AXIAL_VORTEX_SEPARATION", "body_axis"),
}

#: Axis arguments whose page, as read then, names the letters alone. A
#: later reading that finds a digit on one of these pages moves the row
#: to the set above and adds the digits to `values`; it never leaves the
#: digits to a helper.
AXIS_LETTERS_ONLY = {
    ("SET_ACTUATOR_AXIS", "axis"),
    ("SET_FREESTREAM", "axis"),
    ("CAD_BODY_SELECT_BY_THRESHOLD", "parameter"),
    ("CAD_CREATE_AUTO_CROSS_SECTIONS", "axis"),
    ("CAD_CREATE_REVOLVE_MESH_FROM_CCS", "axis"),
    ("NEW_CCS_WING_CONTROL_SURFACE", "axis"),
    ("SET_COORDINATE_SYSTEM_AXIS", "axis"),
    ("NEW_OFF_BODY_STREAMTUBE", "axis"),
    ("ROTATE_SURFACE", "axis"),
    ("SET_MOTION_IS_ROTOR", "axis"),
}

LETTERS = ("X", "Y", "Z")
DIGITS = ("1", "2", "3")


def _axis_enums() -> dict[tuple[str, str], tuple[str, ...]]:
    """Every enum argument whose NAMED values are exactly the three axis letters.

    Digits are set aside before comparing, so the family is the one
    whose names are X, Y and Z and nothing else; a contour variable or
    an export variable list that happens to contain the three letters
    among a dozen others is not an axis.
    """
    registry = CommandRegistry.load()
    return {
        (name, arg.name): arg.values
        for name, entry in registry.commands.items()
        for arg in entry.args
        if arg.values and {v.upper() for v in arg.values if not v.isdigit()} == set(LETTERS)
    }


def test_the_enums_mixing_names_and_digits_are_pinned():
    """The measurement the rule rests on, re-taken on every run."""
    registry = CommandRegistry.load()
    mixed = {
        (name, arg.name)
        for name, entry in registry.commands.items()
        for arg in entry.args
        if arg.values
        and any(v.isdigit() for v in arg.values)
        and any(not v.isdigit() for v in arg.values)
    }
    expected = AXIS_WITH_INDEX_FORM | {("AEROELASTIC_RBF_TYPE", "rbf_type")}
    assert mixed == expected, (
        "an enum outside the pinned axis and RBF families mixes names and digits: "
        f"{sorted(mixed ^ expected)}. Read the rule in "
        "docs/srs/data-model.md and pin the new member here"
    )


def test_every_axis_enum_is_pinned_in_one_of_the_two_sets():
    found = set(_axis_enums())
    assert found == AXIS_WITH_INDEX_FORM | AXIS_LETTERS_ONLY, (
        f"axis enums not pinned here: {sorted(found - AXIS_WITH_INDEX_FORM - AXIS_LETTERS_ONLY)}; "
        f"pinned but gone: {sorted((AXIS_WITH_INDEX_FORM | AXIS_LETTERS_ONLY) - found)}"
    )


@pytest.mark.parametrize("row", sorted(AXIS_WITH_INDEX_FORM), ids=lambda r: r[0])
def test_an_axis_enum_whose_page_states_the_index_form_carries_all_three_digits(row):
    """`values` is the accepted vocabulary: a page that takes 2 takes 1 and 3."""
    values = _axis_enums()[row]
    assert set(DIGITS) <= set(values) and set(LETTERS) <= set(values), (
        f"{row[0]}.{row[1]} lists {values}; the page states the index form, so the "
        "accepted vocabulary is the three letters and the three digits"
    )


@pytest.mark.parametrize("row", sorted(AXIS_LETTERS_ONLY), ids=lambda r: r[0])
def test_an_axis_enum_whose_page_names_letters_alone_lists_letters_alone(row):
    values = _axis_enums()[row]
    assert set(values) == set(LETTERS), (
        f"{row[0]}.{row[1]} lists {values}; the page was read as naming the letters "
        "alone. If a reading found the index form, move the row to AXIS_WITH_INDEX_FORM"
    )


def test_the_data_model_page_states_what_values_means():
    """RED on the base tree: the rule in force was unwritten.

    The page is reached from this file, not through the installed package:
    release.yml tests the WHEEL, whose parent is site-packages, and the
    v0.13.0 tag run went red here on both platforms (FileNotFoundError
    under the interpreter's Lib) with nothing else wrong.
    """
    page = Path(__file__).resolve().parents[2] / "docs" / "srs" / "data-model.md"
    text = page.read_text(encoding="utf-8")
    assert "`values` is the accepted vocabulary" in text, (
        "docs/srs/data-model.md does not state that `values` is the accepted vocabulary"
    )
    assert "`offered`" in text, "the page does not say where a narrowing the library chooses goes"
