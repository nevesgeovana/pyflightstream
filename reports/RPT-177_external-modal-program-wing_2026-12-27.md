# RPT-177: a wing coupled with an external modal program

FlightStream 26.127 and 27.060. Measured on 2026-12-27.

Steady flow on a straight clamped wing, 30 calls per row. The table compares the forces that
the program received on its first call with a rigid run. With the mirror the rigid run used the same script. Without it the
rigid run opened a marked simulation and had another moment reference point. The package read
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

With the mirror, the mean deflection of the leading and trailing edges at the tip was inside
the accepted 5 percent of a private reference in the four rows. The leading edge alone was
inside it in the two large rows and just outside it in the two linear rows. The reference is
not public and does not state its point.
The largest displacement of a root vertex normal to the mirror plane, on the first and the
last call, was 0.21 and 0.23 mm in the linear rows and 0.011 and 0.012 mm in the large rows.
Every row ended at its limit of 30 calls. The convergence with the mesh was not studied.
The vertices on the mirror plane received twice their share of the panel forces. That is
0.046 N, 0.33 percent of the rigid force, and most of the difference with the mirror.
