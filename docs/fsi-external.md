# FSI with a structural program of your own

An FSI input with `mode = "external"` couples a fixed wing to a structural
program of your own (a finite-element model behind a small wrapper, an in-house
beam code) instead of the package's beam. The row names it as any FSI input,
`FSI: f<id>`, and everything the workspace gives stays: the inputs staged and
hashed, the point named by its row, and every call of your program archived and
checked.

## How the steady coupling ended

For a steady wing with the package beam or an external program, read
`residual_note` in the point record. It gives the number of structural calls
reported by the solver, the call limit, the final coupling residual and the
convergence threshold you specified. The `residual` field holds the flow residual.
If the log has no coupling line for this run, the coupling residual is unknown.

Set `convergence_threshold` under `[coupling]` for an external program, or
`aeroelastic_convergence_threshold` in the solver setup. Both need FlightStream
26.125 or later. When the flow has
converged and the last coupling residual exceeds that threshold or is unreadable at
the call limit, the point records `COMPLETED_MAX_ITER`. If you omit the
threshold, the flow verdict stands. At the call limit you get one warning
with the limit, the last coupling residual and the setting to use.

## Section frame and moment reference point

For a modal wing, cut the sections in `MRP` with the reference axes at the
mesh origin. In the row's [reference file](workflow-reference-artifact.md),
set `x_m`, `y_m` and `z_m` under `[moment_point]` to `0.0`. The vertex forces
and the OBJ coordinates must use the same frame.

If the moment reference point must stay away from the origin, use the
[structural node file](#external-program-with-a-structural-node-file) route.
Supply node coordinates in the reference frame.

## External modal program for a steady wing

**Availability.** Use 26.127 or 27.060. Planning refuses every other build. The
complete exchange was measured on both with a straight wing
(`reports/RPT-177_external-modal-program-wing_2026-12-27.md`). You must hold a licence for your own
external modal program. Install it outside the workspace, which you may share.

Use one straight fixed wing in steady flow, one family, one section distribution, an OBJ mesh
in metres. Use the full span with `SYMMETRY` set to `NONE` or follow the
half-wing instructions below. Specify the fluid density
in kg per cubic metre. Rotor and unsteady rows are refused. Check the program's validity
for your structure, supports, units, interpolation and deflection range.
Swept wings have no validation here.

### Half wing with a mirror at the root

The mirror was measured on 26.127 and 27.060. The solver writes twice the share
of the panel force at the vertices on the mirror plane. On the measured wing the
first force was 0.36 to 0.37 percent above the rigid run, most of it from this
double share at the clamped root
(`reports/RPT-177_external-modal-program-wing_2026-12-27.md`). The package passes
the solver's forces on unchanged.

Mesh one half with an open root in the XZ plane at `y = 0`. Keep sideslip
at zero. The package treats a vertex within 0.000001 m of the plane as
a root vertex. Planning requires at least one such vertex and refuses a
mesh that extends beyond this tolerance on both sides. The diagnostic
gives the OBJ vertex number and distance in metres.

In the run matrix set `SYMMETRY` to `MIRROR` and `SYMMETRY_LOADS`
to `false` so the program receives the forces on the meshed half alone.
For coefficients based on the meshed half, set `area_m2` in the
[reference file](workflow-reference-artifact.md) to the half-wing
planform area. The package passes that value to the solver. If you
specify the full-wing area, the same half-wing force gives half the
coefficient. Force conversion uses the area in `FSInodes.txt` directly,
with no factor of two.

### Example for a wing

Register the version you installed. Set the real path on each machine in
the local file and add it to `.gitignore`.

```toml
# inputs/structural_programs.toml
modal = {path = "C:/tools/modal/program.exe", interface = "modal", version = "1.2"}
```

```toml
# inputs/structural_programs.local.toml
modal = "C:/tools/modal/program.exe"
```

For a steady row with `FSI: f020` and one section distribution on `Wing`,
put the structural files next to the following input under `inputs/fsi/`.
The external modal program reads the settings. File names there must match
the names staged from `inputs`.

```toml
# inputs/fsi/f020.toml
mode = "external"

[external]
program = "modal"
inputs = ["wing_modes.dat", "wing_nodes.csv"]
timeout_s = 120

[external.settings.structural]
punch = "wing_modes.dat"
coords = "wing_nodes.csv"
units = "mm-N-t-s"

[external.settings.modes]
policy = "frequency_cutoff"
cutoff_hz = 120.0

[coupling]
families = ["Wing"]
max_iterations = 30
```

The package supplies `aero`, `output`, `runtime.load_file` and
`runtime.iteration_source`. Omit those entries from your settings.
The launcher and each input are checked against their planned digests.
Preparation runs once per point. Check `modal_prep.txt` if it fails or
the manifest reports a different version. The solver starts only after
preparation passes.

With Direct RIGID the exchange follows OBJ vertex order. For example, at
1.2 kg per cubic metre, 10 m/s and 2 square metres, a vertical force coefficient of 0.05 gives
6 N. Each call uses the reference speed and area in `FSInodes.txt` and the
density of the row. The package compares coordinates on the first call and
counts vertices on every call. The original coordinates accompany the
forces. It reads three finite translations in metres per vertex from a
fresh `FSIDisp.txt`.

For a mirrored wing, `FSInodes.txt` must contain exactly one row per
OBJ vertex on every call. Extra rows may be a mirror copy. The step
refuses the exchange before sending those loads to the modal program.
The plan saves the original root vertex numbers in `modal_root.txt`.
Each valid answer adds `max_root_normal_displacement_m` to that call's
`call.json`. This is the largest absolute displacement along y in
metres among those vertices. The step passes the displacements through
as written and leaves the assessment of root motion to you.

The point's `fsi-provenance.json` records the preparation identity and input
digests. Each `fsi_archive/call_NNNN/` holds the loads and call record.
A missing or failed call makes the point `FAILED_EXECUTION` and the record
names the first failure.

### Result of a call

The package checks the load and answer files at every step. To diagnose an
error, open the first failed call's `call.json`. Compare the returned code
with the captured program output and the three force components in
`fsi_nodal_loads.txt`.

## External program with a structural node file

### How a call runs

The command accepts `--out` for the coupling run directory, for example
`pyfs-fsi external --out point`; it does not accept `--dir`.

The solver's aeroelastic coupling calls the package's step `pyfs-fsi external`
in the point folder at every coupling iteration, and that step:

1. verifies that your program and its declared inputs are the files the plan
   hashed, and that the solver wrote the loads file (a call without it fails,
   and its record says `loads_file_present: false`);
2. runs your program in the point folder, with no console window and the
   input's timeout;
3. checks what it wrote: a return code of 0, a displacement file with one row
   per structural node, every value finite;
4. archives the call under `fsi_archive/call_NNNN/` (the loads file, the
   displacement file, your declared outputs and `call.json`, the record of the
   call) and appends one row to `fsi_external_calls.csv`.

A call that fails a check writes `pyfs_fsi_error.log` and returns a nonzero
code. How the solver responds to that code has not been measured.

### The file exchange

It is the exchange the package's own beam uses:

| file | written by | content |
|---|---|---|
| `FS_SurfaceSection_Loads.txt` | the solver, before each call | the section loads of the row's one section distribution over the coupled family |
| `FSIDisp.txt` | your program, at each call | one `dx,dy,dz` row per structural node, in metres, comma separated, in the node file's order |
| the node file | you, once | one `x,y,z` row per node, in metres, in the reference frame |

### The input

```toml
# inputs/fsi/f010.toml
mode = "external"

[external]
executable = "bin/struct_wrapper.exe"   # under inputs/fsi/, hashed by the plan
arguments = []                          # passed after the program's path
structural_nodes = "f010.nodes.txt"     # under inputs/fsi/
inputs = ["f010.model.dat"]             # files it reads, staged in the point folder
outputs = ["struct_log.txt"]            # files it writes per call, archived each call
timeout_s = 3600

[coupling]
families = ["Wing"]                     # the one coupled family
max_iterations = 50                     # a steady row's cap
convergence_threshold = 1.0e-4          # on builds that carry the command
```

The row's pproc declares one section distribution over the coupled family, in a
frame the run creates, as for the package's fixed-wing beam. A steady row ends
at the aeroelastic analysis and runs its exports in the post-processing script;
an unsteady row couples once per time step inside the march.

The point folder receives `fsi-provenance.json`: the digests of the program, the
node file and every declared input, and the route taken.

### What is refused

- A program, node file or declared input that is not a file under
  `inputs/fsi/`; a node file with no node.
- `show_console` (a window per call on your desktop) and `morphing`.
- Any `FSI_*_FACTOR` row key: the package does not know your model's properties.
- A declared input or output named as a file the step owns, in any letter
  case: `call.json`, `fsi_archive`, `fsi_external.json`,
  `fsi_external_calls.csv`, `fsi_external_nodes.csv`,
  `fsi_external_stdout.txt`, `pyfs_fsi_error.log`,
  `FS_SurfaceSection_Loads.txt` and `FSIDisp.txt` (the exchange files are
  archived anyway). The step's record and your program's file would overwrite
  each other, so the input is refused when it is read, the plan refuses it
  with the files it stages, and the step refuses such a manifest before your
  program runs. Names ending in a dot or space are compared as Windows reads
  them: `call.json.` and `call.json` identify the same file and are both refused.
- A run type other than `steady` or `unsteady`; more than one coupled family;
  symmetry copies; a continuation; a geometry that is not a fresh OBJ or STL
  import; a simulation not in metres.
