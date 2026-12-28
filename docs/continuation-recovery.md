# Recovering a historical continuation frame

A stopped run can lack the analysis loads-frame
placement needed to translate its surface VTK into Tecplot. A RESTART row
now rehearses the original named workflow or supplied Python recipe offline.
The planner and runner use the same check before archiving the stopped point.

Recovery requires the recorded original script and its SHA256, the saved
simulation and its SHA256, every recorded native input identity and hash,
the same point, recipe and FlightStream version, and the same native
scientific commands. Comments and output serialization are excluded from
the command comparison: historical records may carry native Tecplot, while new runs
translate VTK. Frame placement and loads-frame selection remain compared.

A changed row reports the first differing native command or argument.
Changed or missing files identify the failed evidence. An ambiguous frame,
an unplaced restart chain, or unverifiable child-script/FSI dependencies
remain refused. Unit or placement corrections are never silently applied
to an old saved state. Restore the original evidence, or disable Tecplot
under the pproc artifact's exports table if that surface is not needed.

No solver is launched by recovery. Historical manifest frame metadata is
left unchanged. The new run stores the recovered frame and its proof under
surface_translations[].frame_recovery. Records that already contain a frame,
and continuations without Tecplot, retain their existing route.

## Executable offline example

[continuation_frame_recovery.py](examples/continuation_frame_recovery.md)
accepts an existing workspace, a resolved SimCase JSON, a point and a build.
It does not initialize a workspace or submit a solver. Save the resolved case
with case.model_dump_json(); the JSON must retain its RESTART request.

From the checkout root, use Python to avoid shell-specific JSON quoting.
The example source lives under `docs/examples/_sources/`; it is not an
installed package module:

<!-- skip: next -->
```python
from runpy import run_path

main = run_path("docs/examples/_sources/continuation_frame_recovery.py")["main"]

main([
    "campaign", "resolved-case.json",
    "--point", '{"alpha": 0.0}',
    "--fs-version", "26.123",
])
```

The example prints the resolved saved state and recovery evidence and runs
without a solver.
For handwritten recipes, call resolve_continuation with the actual recipe
callable, as the normal campaign runner does.

## What a RESTART row continues

### A rotor coupled to the structural driver

An `unsteady_rotor` row with `FSI` uses the same requests as an uncoupled row.
Use `RESTART: {FINISH_PENDING}` to finish the steps owed after a wall clock stop,
`RESTART: {ADDITIONAL_REVS=2}` to add two turns or `RESTART: {ADDITIONAL_ITERS=12}`
to add twelve steps. The eligibility table below applies to all three forms.
**Every build and morphing route is refused at present**, because FlightStream
loses the coupling data when it reopens a saved coupled simulation
(`reports/RPT-176_reopened-coupled-simulations_2026-12-27.md`). On 26.127 and
27.060 a Direct route aborts with no finite mesh point (NaN), and the RBF route
marches while the structure receives no load. The same files continue normally
without the coupling. Run a coupled row from the start, with a wall clock that
holds the whole march. The rest of this section says what the package will do on
a build that keeps the coupling. A fixed wing, an external
structural program and a failed or killed run require a fresh run.

The recorded solver step counts from the start of the first march. The plan
reports that step, the step in `state.json` and the action to align them.
The new run records them under `restart.structure`, with the source and digest.
For example, at solver step 51 the next callback is 52, even after a second
continuation.

| Printed action | Structural step when the solver stopped at 51 | Action before launch |
| --- | --- | --- |
| `keep` | 51 | Keep the state. |
| `replay` | 50 with sectional loads for 51 | Run call 51 with those loads. |
| `advance` | 50 without those loads, or earlier | Advance the counters to 51 and keep the last displacement. The log has a gap. |
| `trim` | Later than 51 | Return the counters to 51 and trim later load, revolution and twist samples. |

The point inherits the saved coupling and length unit. The row rebuilt from
the mesh must match the recorded geometry, nodes, node order, section order
and structural configuration. A changed interpreter updates only the structural
command. Restore a missing interpreter of the saved step counter before continuing.

After archiving, the driver resumes with the structural state and convergence log.
The previous displacement file stays in the archive. A missing log row stays a
gap. A gap in an averaging window in phases 2 and 3 leaves fewer samples.
The point fails if the solver advances farther than the structural calls.

### Eligibility by solver status

A row stating `RESTART` continues, point by point, the latest recorded run
of each point:

| latest run of the point | `{FINISH_PENDING}` | `{ADDITIONAL_ITERS=n}`, `{ADDITIONAL_REVS=n}` |
|---|---|---|
| stopped by its wall clock (`WALLTIME_REACHED`) | continued by the steps the row still owes | continued by n steps or n revolutions |
| at its iteration cap (`COMPLETED_MAX_ITER`) | refused: nothing records where it stopped | continued |
| `CONVERGED`, run type `unsteady` or `unsteady_rotor` | not run: nothing is pending | continued |
| `CONVERGED`, any other run type | not run: nothing to march | not run: nothing to march |
| a completed continuation of the same request | not run | not run: already continued |
| `SUBMITTED` | not run: collect it first | not run: collect it first |
| failed, or no run recorded | refused by name | refused by name |

**A converged march is continued, once per request.** For an unsteady run,
`CONVERGED` is the residual test at the last time step; an average may still
need more revolutions, and `{ADDITIONAL_REVS=n}` marches them from the saved
simulation instead of running the point again from the mesh. A revolution is
counted on the row's own clock, read from the record. The continuation's
record states the request it answered under `restart`, so running the matrix
again with the same request continues nothing more (the plan and the run say
`already continued by ADDITIONAL_REVS=1`); write another number to march
further. A continuation whose record states no request is read
off the steps it marched: it answered the request the row carries now when
that request asks the same steps of the run it continues, so running the same
matrix again adds nothing, and a changed number continues it as it continues
any other continuation.

**Every point that is not continued is said.** `pyfs-matrix plan` lists each
point of a RESTART row under `Continuations (RESTART)`, with what the
continuation does (`continuing a CONVERGED unsteady run, <run id>, by 1
revolution(s)`) or why it is not run, and `pyfs-matrix run` prints a `not run`
line for each point it does not continue.

**The average covers the end of the whole march.** The post joins the plots
history of the run and of each continuation, and every averaging window of the
point ends at the last step of the march; see
[the averaging window](post-processing-definitions.md#the-averaging-window).

## Saved simulation

The FlightStream scripting interface covers a subset of what the GUI can do.
The command database only ever contains commands the manual documents, or that
a committed probe report measured the solver accepting (each entry carries one
citation or the other), so a workflow step with no script command cannot be
emitted by the script builder, and no amount of library code changes that.
Geometry preparation and meshing use the registered CAD, CAD Create, Mesh
Operations and mesh-wrapper commands. The [mesh reference](mesh/reference.md)
describes operations between import and solver initialization. Scale, rename,
mirror, translate and rotate can also be declared with a raw mesh's geometry
and applied by a workflow row.

Coverage is bounded by the registered editions and their cited evidence. A
command being in the database means the script builder can emit and validate
it; it does not establish that every GUI operation has a scripted equivalent.
Use a saved simulation where the required preparation cannot be scripted.

## Archive and restore

See [Archive and restore](restore-and-rebuild.md#archive-and-restore) for the workspace record definitions and recovery routes.
