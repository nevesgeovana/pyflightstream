"""The example files the input template shows, one complete text per artifact.

Each example is a file that a user can copy into ``inputs/`` and that the
package reads. A value list named in a comment (``@HPC_FORMATS@``) is filled by
:func:`_filled` from the code that reads the value, so an example cannot list a
value that the package refuses. Which section shows an example, and the keys it
leaves out, are in :mod:`pyflightstream.post.input_template`.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import get_args

from pyflightstream.cases import FLAG_PHASES, RAW_PHASES, ActuatorBlock
from pyflightstream.workspace.hpc import HPC_FORMATS, WALLTIME_ARITHMETIC
from pyflightstream.workspace.wake_edges import edge_types


def _in_words(words: Sequence[str], last: str = "or") -> str:
    """Join a closed set of values as a sentence names it: ``a, b or c``."""
    listed = list(words)
    if len(listed) < 2:
        return "".join(listed)
    return f"{', '.join(listed[:-1])} {last} {listed[-1]}"


_SETUP_EXAMPLE = """\
# A setup artifact: the solver settings a row's SET column names by id. The id
# is the file name without .toml and begins with s, so this file is s001.
# A key is this package's name for a setting, or the solver's own name for it
# (NITER for iterations, max_parallel_threads for max_threads, ...). A key that
# names no setting, no alias and no reserved key is refused, naming the keys
# that apply. Top-level keys come before the first [table].

iterations = 500                  # solver iterations, a whole number >= 1
convergence = 1e-5                # the residual the solve stops at
boundary_layer = "TURBULENT"      # LAMINAR, TRANSITIONAL or TURBULENT
viscous_coupling = true           # true or false, or "ENABLE" or "DISABLE"
wall_collision_avoidance = true   # the solver's proximity avoidance
farfield_layers = 5               # the far-field layers; state them in every setup

# The solver's stabilization, switched and sized as a pair. The direct form,
# solver_stabilization = <strength>, is the other way to say it; a file states
# one of the two.
stabilization = true
stabilization_strength = 1.0

# fluid = "AIR"                   # on 27.060, before [flight_condition]
# [notes]                         # FlightStream 27.060, stored in the simulation
# text = ["Trim check"]           # one line per entry
# description = true              # add POL and DESCRIPTION
# file = "trial.txt"              # from inputs/notes/
# append_to_outputs = true        # final labelled exports only
# clear = false                   # true clears existing notes before adding any

# The FLUID every row citing this setup inherits: pins that replace what the
# standard atmosphere would supply. A row stating one of them wins, key by key,
# and a row that solves its own density (it states REmi) drops RHOkgm3.
[flight_condition]
RHOkgm3 = 1.225                   # density, kg/m^3
MUPas = 1.789e-5                  # dynamic viscosity, Pa s
ASMPS = 340.29                    # speed of sound, m/s
TK = 288.15                       # static temperature, K
PPA = 101325.0                    # static pressure, Pa

# A solver command line stated verbatim, arguments included, which every row
# citing this setup emits before the phase it names, one of:
# @RAW_PHASES@.
[[raw]]
command = "PRINT s001"
before = "init"

# A solver command this setup exposes to the matrix under a word of your own:
# a row citing this setup writes "digits: 6" in its VAR_NAMES_VALUES cell, and
# the script carries SET_SIGNIFICANT_DIGITS 6. The command is written bare; the
# row states the value. before is optional, one of @FLAG_PHASES@.
[[flags]]
name = "digits"
command = "SET_SIGNIFICANT_DIGITS"
before = "setup"
"""


_PPROC_EXAMPLE = """\
# A post-processing artifact: what a row's PPROC column names by id; the id
# begins with p, so this file is p001. It says what each point defines before
# the solve, which files each point exports, and which products are written
# after the run. Every table is optional. The columns the products write are
# in pproc/VARIABLES.md, and how to write an equation in
# pproc/WRITING-EQUATIONS.md; the input glossary is inputs/INPUTS.md.

# Top-level keys precede the first [table]; otherwise TOML assigns them to that table.
blade_pattern = '^Blade\\d+$'      # a regular expression telling a blade family from the airframe
vtk_variables = ["CP_FREESTREAM", "MACH", "VTOT"]   # what the VTK surface export writes
singularity_strength = false      # true: the Tecplot surface carries the nodal
                                  # Singularity_strength, from a second, native
                                  # Tecplot export per point

# The groups written beside TOTAL, AIRFRAME and each rotor, which need no key:
# each group's name to ONE alias of the reference, or to "all" where no
# boundary or alias has that name.
[groups]
WING = "lifting"

# Which files each point exports; simulation and loads cannot be switched off.
[exports]
simulation = true
loads = true
tecplot = true
vtk = true
csv = false
force_distributions = false       # the per-panel forces
debug_fsm = false                 # inspect the solver state before output setup
sections = true
sectional_loads = true
probes = true                     # steady rows
plots = true                      # the unsteady run types
plot_residuals = true             # steady rows: the solver's own plots
plot_loads = true
plot_sections_cp = true           # where [[sections.distributions]] declares any
log = true

# Surface sections cut before the solve, one distribution per entry and plane.
[sections]
count = 50                        # sections of every distribution that states none
plot_direction = 1                # 1 or 2
include_symmetry = false
split = "point"                   # files per point (default), "family" or "both"
[[sections.distributions]]
attach = "space"  # fixed in the undeformed REFERENCE space
families = "lifting"              # an alias, a family name, or a list of them
frame = "MRP"                     # MRP, a frame of the reference, or a rotor's
planes = ["XZ"]                   # XY, XZ or YZ, one distribution each
count = 40                        # this entry's own count
plot_direction = 1
integrate = true                  # append the strip integrals of the sectional loads

# One flow-field plane each point of a steady row cuts after its solve. A
# rectangle is shown; a circle states shape = "circle", radii_m = [r1, r2] and
# points = [ipts, jpts] in place of corners_m and refinement_layers.
[volume_section]
attach = "space"  # fixed in the undeformed REFERENCE space
shape = "rectangle"
frame = "MRP"
plane = "XZ"
offset_m = 0.0                    # along the plane's normal, from the frame's origin
corners_m = [-1.0, -1.0, 1.0, 1.0]   # x1, y1, x2, y2, two diagonal corners in the plane
refinement_layers = 1
format = "vtk"                    # vtk or tecplot
kind = "instantaneous"            # every step on unsteady rows; default samples only the last step

# The unsteady force plots: which parameters, over which groups of families.
[plots]
parameters = ["CL", "CD", "FX", "FZ", "MY"]

[[plots.groups]]
attach = "space"  # fixed in the undeformed REFERENCE space
name = "WING"
frame = "MRP"
families = "lifting"

# Fluid probes, one entry per frame sampled: lines, rectangles and circles of
# points in the entry's frame and scale. An unsteady entry samples the parameters
# listed; probe points (steady row, normal entry) export a fixed set, with a warning.
[[probes]]
attach = "space"  # fixed in the undeformed REFERENCE space
frame = "MRP"
parameters = ["VX", "VY", "VZ", "CP_FREE"]
points = 11                       # points per line, both ends included
scale = "m"                       # m, or rotor_radius
field_formats = []               # opt in with ["vtk", "tecplot"]
reusable_inflow = false           # requires a global YZ plane and proved SI vectors
kind = "instantaneous"           # every step on unsteady rows; default samples only the last step

[[probes.lines]]
start = [2.0, -1.0, 0.0]
end = [2.0, 1.0, 0.0]

[[probes.rectangles]]
origin = [3.0, -1.0, -0.5]        # three corners; the fourth follows from them
along_u = [3.0, 1.0, -0.5]
along_v = [3.0, -1.0, 0.5]
points_u = 5
points_v = 3

[[probes.circles]]
center = [3.0, 0.0, 0.0]
normal = [1.0, 0.0, 0.0]
radius = 0.5
points_radial = 3                 # from the centre to the rim, both included
points_azimuth = 8

# ... or a points file of inputs/profiles/, named without a folder, instead of drawing them.
[[probes]]
attach = "space"  # fixed in the undeformed REFERENCE space
frame = "REFERENCE"  # survey coordinates are global, in metres
parameters = ["VX", "VY", "VZ"]
points_file = "wake_survey.csv"

# The phase-locked reduction of an unsteady rotor row: generated when the row
# turns at least min_revolutions, averaged over the last revolutions.
[phase_locked]
min_revolutions = 4.0
last_revolutions_avg = 2.0

# A coefficient the post stage derives into the unsteady polar, about ONE
# plotted group: this one is the column CX_WING.
[equations.CX]
expression = "FX / (0.5 * RHO * VINF**2 * SREF)"
meshes_alias = "WING"

# What your own symbols mean, listed in pproc/VARIABLES.md beside the package's.
[glossary]
CX = "-. The axial force coefficient of the wing"

# A plot column of the unsteady polar renamed for a downstream tool.
[names]
CL_WING = "CL_W"

[products]  # Which products are written after the run.
polars = true
sections = true
plots = true
custom_polar_format = false
trimmed_polar = false  # beside each group ACOEF file, its row at zero pitching moment
rotor_cn_slope = false  # CFZ slope against ALPHA per J beside each rotor group RCOEF
merged_polar = false  # each group ACOEF row with rotor columns such as CT_PUSHER
rotate_columns = {}  # column = "<alias>:<AXIS>": a ROTATE angle in degrees, merged polar only
trim_moment = "CmB"  # numeric column whose zero defines trim
trim_axis = "ALPHA"  # numeric column ordering the trim search
# Raw native integrals at declared cuts; the distinct velocity profile is refused where unavailable.
boundary_layer_integrals = false
boundary_layer_velocity_profile = false
polar_format = "csv"  # the FAM and group files: csv or legacy_polar
settings_codebook = true
installed_frame = []  # "probes" and/or "inflow": copies mirrored through y = 0

[[polar_at]]  # interpolate every numeric column without extrapolating
axis = "CLB"  # re-parameterize by a numeric column of the finished polar
values = [0.1, 0.2]  # outside or multiply bracketed values produce NA rows
name = "lift"  # optional; default is the axis lower-cased
"""


_SURFACE_PROBE_EXAMPLE = """\
# Rows without an unsteady march warn and skip these entries. Coordinates are local metres.
# One artifact serves every row; this surface history is separate from off-body probes.
[[surface_probes]]
attach = "space"  # fixed in the undeformed REFERENCE space
name = "upper_cp"
parameter = "CP_FREE"
frame = "REFERENCE"
point_m = [0.25, 0.1, 0.02]

[[surface_probes]]
attach = "space"  # fixed in the undeformed REFERENCE space
name = "upper_speed"
parameter = "VELOCITY"
frame = "REFERENCE"
point_m = [0.25, 0.1, 0.02]

[products]
plots = true
"""


_REFERENCE_EXAMPLE = """\
# A reference artifact: what a row's REF column names by id; the id begins with r, so this
# file is r001. Reference lengths, moment point, frames, groups and rotor blocks follow.
# Native coefficients use the project's own area and chord, which may differ from these
# artifact values. Keep them consistent. Lengths are metres in the geometry's own frame.

area_m2 = 8.0                     # S_ref, m^2
chord_m = 1.0                     # c_ref, m
span_m = 8.0                      # b_ref, m
rotor_diameter_m = 1.2            # D, m: what an ADVANCE_RATIO and C_T divide by

[moment_point]                    # the moment reference point
x_m = 0.25
y_m = 0.0
z_m = 0.0

[body_axes]                       # the mesh axis each body rate turns about
roll = "X"
pitch = "Y"
yaw = "Z"

# Your own names for groups of boundaries, read wherever a boundary is cited:
# a pproc group, a families entry, a row's rotation. A member may be another
# alias, and a member the opened mesh does not carry is left out.
[aliases]
airframe = ["Wing", "Body", "Base"]
lifting = ["Wing"]

[study]                           # every surface the models of the study carry
surfaces = ["Wing", "Body", "Base"]  # a name one mesh lacks is skipped; any other, refused

# The recorded rotor; its position is the one field a builder reads.
[rotor]
radius_m = 0.6                    # optional; half of rotor_diameter_m when stated
hub_radius_m = 0.1
n_blades = 3                      # the blade count of the mesh a row opens
pitch_deg = 0.0                   # recorded
toe_deg = 0.0                     # recorded

[rotor.position]
x_m = -0.5
y_m = 0.0
z_m = 0.0

# Custom coordinate systems, in the order written: origin in metres, two axis directions,
# the third their right-handed cross product. A row's AXIS and a pproc entry's frame cite them.
[[frames]]
name = "DISC_HUB"
origin = [0.4, 3.0, 0.0]
x_axis = [1.0, 0.0, 0.0]
y_axis = [0.0, 1.0, 0.0]

# One block per rotor, a top-level table with kind = "rotor": the word a row moves.
[PROP]
kind = "rotor"
id = 0                            # integer, 0 or more, unique: the <id> of the frame R<id>
alias = "PROP"                    # optional; equal to the block's name
axis = "X"                        # X, Y or Z, or the shaft direction [x, y, z]
diameter_m = 1.2
x_m = -0.5
y_m = 0.0
z_m = 0.0
rpm_sign = 1                      # +1 is the right-hand rule about axis
families_general = ["Spinner"]    # what turns with the rotor and is not a blade
families_blades = ["Blade1", "Blade2", "Blade3"]   # one per blade, in order

[PROP.blade1]                     # where blade one is, and what its azimuth is measured from
azimuth_deg = 0.0
zero = "Y"                        # an axis letter, with at most one sign

# One block per actuator disc: a top-level table with kind = "actuator". A
# row's ACTUATOR names it; a disc no row names emits nothing.
[DISC]
kind = "actuator"
frame = "DISC_HUB"                # a frame of [[frames]], MRP, or a rotor's frame
axis = "X"                        # the frame's axis the disc turns about
offset_m = 0.0                    # along that axis, from the frame's origin
tip_radius_m = 0.5
hub_radius_m = 0.1
rpm_sign = 1
blades = 3                        # required by a row stating PROFILE
swirl = 0.5                       # the fraction of the swirl kept, 0 to 1
profile_units = "NEWTONS"         # @PROFILE_UNITS@
thrust_units = "NEWTONS"          # ACTUATOR_THRUST: NEWTONS, POUNDS or COEFFICIENT
wake_type = "RIGID"               # explicit wake model; RELAXED is the other choice

# A named point: a top-level table with a non-rotor kind, such as airframe. It is read and
# kept; a row that names a point finds it in inputs/reference_points.toml.
[ARP]
kind = "airframe"
x_m = 0.25
y_m = 0.0
z_m = 0.0
"""


_REFERENCE_POINTS_EXAMPLE = """\
# The named reference points of this workspace, one table per name: ARP is the
# airframe point, and a rotor point is ERP with one propulsor or ERP1 to ERPn
# with more. A row's ROTOR_ORIGIN may name a rotor point instead of stating
# coordinates. The coordinates are metres in the geometry's own frame.

[ARP]
x_m = 0.25
y_m = 0.0
z_m = 0.0

[ERP1]
kind = "rotor"                    # rotor or airframe; unstated, the name decides
x_m = -0.5
y_m = 0.0
z_m = 0.0
"""


_INVENTORY_EXAMPLE = """\
# The boundary inventory of aircraft.fsm, as `pyfs-mesh inventory` writes it from
# its mesh block: the solver's order (name i is boundary i), then the faces it counted there. A run
# whose sidecar disagrees with the file is refused before the solver starts; rewrite it with
# `pyfs-mesh inventory inputs/geometries/aircraft/aircraft.fsm --overwrite`.
file = "aircraft.fsm"
boundaries = [
    "Wing",
    "Body",
    "Base",
    "Spinner",
    "Blade1",
    "Blade2",
    "Blade3",
]
mesh_faces = 41216
boundary_faces = [12800, 9216, 512, 1536, 5718, 5717, 5717]
mesh_sha256 = "3f1c9a0e5b7d2c4f8a6e1b0d9c7f5a3e2d4b6c8a0f1e3d5c7b9a2e4f6d8c0b1a"
"""


_RAW_MESH_SIDECAR_EXAMPLE = """\
# Mark this OBJ once with mark-boundaries --apply; matrix GEOMETRY names wing_raw.fsm.
file = "wing_raw.obj"
fs_build = "26.124"
boundaries = ["naca"]
mesh_frame = ["aft", "right", "up"]
[import]
units = "MILLIMETER"
[[import.operations]]
op = "rename"
surface = "naca"
to = "Wing"
[trailing_edges.wing]
file = "wing_raw.te.txt"
type = "STANDARD"                 # @EDGE_TYPES@
tolerance = 0.0001                # metres
wake_termination_nodes = "auto"
"""


_DUCT_SIDECAR_EXAMPLE = """\
# Run pyfs-mesh inventory duct.obj first. Keep its counts and mesh_sha256.
# Then run pyfs-mesh mark-boundaries duct.obj --apply and select duct.fsm.
file = "duct.obj"
boundaries = ["Inlet", "Outlet", "Wall"]
fs_build = "26.127"
[import]
units = "METER"
[trailing_edges]
none = true
[ports.feed]
boundary = "Inlet"
kind = "inlet"
velocity_variable = "FEED_VELOCITY"
# profile_variable = "FEED_PROFILE"
[ports.exit]
boundary = "Outlet"
kind = "outlet"
velocity_variable = "EXIT_VELOCITY"
"""


_TRAILING_EDGE_POINTS_EXAMPLE = """\
MILLIMETER
1000.0,0.0,0.0
1000.0,2000.0,0.0
1000.0,4000.0,0.0
"""


_PROVENANCE_EXAMPLE = """\
# Where aircraft.fsm came from. The package reads no key of this file: it
# keeps the record beside its geometry, leaves it out of what a GEOMETRY cell
# can name, and moves it with the geometry. Write what a reader needs to trust
# or rebuild the mesh; these keys are a suggestion.
source = "exported from the CAD model, revision C"
prepared_with = "FlightStream 26.124"
prepared_on = "2026-01-15"
units = "METER"
sha256 = "the SHA-256 of aircraft.fsm, as `certutil -hashfile` or `sha256sum` prints it"
sidecar = "aircraft.boundaries.toml"
"""


_ACTUATOR_PROFILE_EXAMPLE = """\
0.2,0.0
0.3,84.2
0.4,110.3
0.5,123.3
0.6,127.3
0.7,123.3
0.8,110.3
0.9,84.2
1.0,0.0
"""


_PROBE_SURVEY_EXAMPLE = """\
3
2.0,-1.0,0.0,1
2.0,0.0,0.0,1
2.0,1.0,0.0,1
"""


_FREESTREAM_EXAMPLE = """\
3 3
-2.0 -5.0 -1.0 50.0 0.0 0.0
-2.0 -5.0 0.0 50.0 0.0 0.0
-2.0 -5.0 1.0 50.0 0.0 0.0
-2.0 0.0 -1.0 50.0 0.0 1.5
-2.0 0.0 0.0 50.0 0.0 1.5
-2.0 0.0 1.0 50.0 0.0 1.5
-2.0 5.0 -1.0 50.0 0.0 0.0
-2.0 5.0 0.0 50.0 0.0 0.0
-2.0 5.0 1.0 50.0 0.0 0.0
"""


#: 0.31.0 (P0310-CAL-SCHEMA): a quasi-steady wheel's calibration table, route 4,
#: two rows of one component over J; every number is a placeholder, and no
#: route is validated.
_CALIBRATION_EXAMPLE = """\
# A calibration table (route 4) a pproc's [qsteady_correction] names by its id.
# NOT VALIDATED: the numbers below are placeholders, not a recommendation.
route = "table"
description = "a discrepancy surface over J, constant in ALPHA and K_1P"

[[rows]]
COMPONENT = "THRUST"
J = 0.5
ALPHA = 0.0
K_1P = 0.05
OFFSET_0P = 0.0
GAIN_0P = 1.0
GAIN_1P = 1.0
PHASE_1P_DEG = 0.0

[[rows]]
COMPONENT = "THRUST"
J = 0.7
ALPHA = 0.0
K_1P = 0.05
OFFSET_0P = 0.0
GAIN_0P = 1.0
GAIN_1P = 1.0
PHASE_1P_DEG = 0.0
"""


_HPC_EXAMPLE = """\
# The profile of the cluster this workspace may be opened on. No row cites it: a run on Linux
# with one profile here submits each point to the scheduler. One profile per workspace.

application_id = "flightstream"   # the scheduler's own name for the application; required

# {walltime} carries, @WALLTIME_ARITHMETIC@: wall = the row's WALLTIME as written, seconds = 14400.
walltime_arithmetic = "wall"
max_walltime = "48:00:00"      # the longest wall clock the cluster grants a job
job_root = "{work_dir}"           # where a grouped job's script paths start

# The descriptor file written in each point's folder, and its fields: the keys this
# scheduler expects, each a text in which {name} is replaced by the point's value of that
# name: sim, point, fs_build, fs_build_alias, ncpus, walltime, walltime_s, walltime_written,
# application_id, script_path or work_dir. A name it cannot supply is refused, never empty.
[descriptor]
format = "yaml"                   # @HPC_FORMATS@
name = "submit.yaml"              # a plain file name

[descriptor.fields]
ApplicationId = "{application_id}"
job_name = "FTS{sim}"
master_file = "{script_path}"
workdir = "{work_dir}"
ncpus = "{ncpus}"
walltime = "{walltime}"
version = "{fs_build_alias}"

# The submission, argument by argument, never one shell string; {descriptor_path} is the file.
[submit]
command = ["esub", "{descriptor_path}"]

# Values kept beside the fields; a descriptor carries only what [descriptor.fields] writes.
[defaults]
walltime = 28800

# What this scheduler calls each build a row names, by canonical build. {fs_build_alias} writes it.
[builds]
"26.124" = "26.1"

# The application name per canonical build where it differs from application_id above.
[application_ids]
"26.124" = "Flightstream"

# The solver's log: export_log = false on a machine that aborts at EXPORT_LOG,
# the log it writes itself, and the files its scheduler writes when a job ends.
[log]
export_log = true
native_log = "FTS{sim}.l*"
job_end_files = ["FTS{sim}.o*", "FTS{sim}.e*"]
"""


_EXECUTABLES_EXAMPLE = """\
# The build registry: what each build id of a row's FS_BUILD cell means on
# this workspace, one entry per build. A path may be a placeholder in a
# workspace kept in version control, with this machine's real path in
# executables.local.toml beside this file.

# A bare path declares no version: the rows on this build are emitted under
# the campaign's default version.
"26.120" = "C:/path/to/FlightStream_26120/FlightStream.exe"

# A table declares the version the build's scripts are emitted under, which
# lets one matrix send rows to several builds. The version is a string.
"26.124" = { path = "C:/path/to/FlightStream_26124/FlightStream.exe", version = "26.124" }
"""


_LOCAL_EXECUTABLES_EXAMPLE = """\
# This machine's paths for the builds executables.toml declares, read over it; keep it
# unversioned. A bare path keeps the declared version, a table replaces the fields it states;
# a table, here only, may accept an installed build not registered. Undeclared builds are refused.
"26.124" = "C:/path/to/this/machine/FlightStream.exe"
"26.120" = { path = "C:/path/to/FlightStream.exe", accept_unregistered_build = true }
"""


def _filled(text: str) -> str:
    """Fill the value lists an example's comments name, from the code that reads them."""
    values = {
        "@RAW_PHASES@": _in_words(RAW_PHASES),
        "@FLAG_PHASES@": _in_words(FLAG_PHASES),
        "@PROFILE_UNITS@": _in_words(
            get_args(ActuatorBlock.model_fields["profile_units"].annotation)
        ),
        "@EDGE_TYPES@": _in_words(edge_types()),
        "@WALLTIME_ARITHMETIC@": _in_words(sorted(WALLTIME_ARITHMETIC)),
        "@HPC_FORMATS@": _in_words(HPC_FORMATS),
    }
    for token, value in values.items():
        text = text.replace(token, value)
    return text
