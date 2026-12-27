# RPT-086: a wing coupled with an external modal program

FlightStream 26.127 and 27.060. Measured on 2026-12-27.

Steady flow on a straight clamped wing, 30 calls per row. The table compares the forces that
the program received on its first call with a rigid run of the same script. The package read
one row for each vertex of the mesh in every call.

| Build | Symmetry | Displacement | Calls passed | First force minus rigid, N | Same, % |
| --- | --- | --- | ---: | ---: | ---: |
| 26.127 | MIRROR | linear | 30 of 30 | 0.052 | 0.37 |
| 26.127 | MIRROR | large | 30 of 30 | 0.052 | 0.37 |
| 27.060 | MIRROR | linear | 30 of 30 | 0.050 | 0.36 |
| 27.060 | MIRROR | large | 30 of 30 | 0.050 | 0.36 |
| 26.127 | NONE | linear | 30 of 30 | 0.005 | 0.04 |
| 26.127 | NONE | large | 30 of 30 | 0.005 | 0.04 |
| 27.060 | NONE | linear | 30 of 30 | -0.009 | -0.08 |
| 27.060 | NONE | large | 30 of 30 | -0.009 | -0.08 |

With the mirror, the tip deflection on both builds was inside the accepted 5 percent of a
private reference for the same wing. The reference is not public.
Every row ended at its limit of 30 calls. The convergence with the mesh was not studied.
Most of the force difference with the mirror is the solver's double share at the vertices on
the mirror plane.
