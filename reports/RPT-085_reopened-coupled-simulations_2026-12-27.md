# RPT-085: coupled simulations reopened by the solver

FlightStream 26.127 and 27.060. Measured on 2026-12-27.

A coupled rotor run was saved, reopened with its solver initialization, and marched on.
`base` changes nothing after the reopening and `uncoupled` removes the coupling. The other
forms write the coupling again in different ways. A vertex row is finite when no coordinate
or force in it is NaN.

| Route | Build | Form | Vertex rows, finite of all | Load on the structure after the reopening | Matrix errors | Aborted |
| --- | --- | --- | ---: | --- | ---: | --- |
| Direct, 160 steps | 26.127 | base | 0 of 4072 | no structural call | 23 | yes |
| Direct, 160 steps | 26.127 | block | 0 of 4072 | no structural call | 23 | yes |
| Direct, 160 steps | 26.127 | disp | 0 of 4072 | no structural call | 23 | yes |
| Direct, 160 steps | 26.127 | late | 0 of 4072 | no structural call | 23 | yes |
| Direct, 160 steps | 26.127 | morph | 0 of 4072 | no structural call | 23 | yes |
| Direct, 160 steps | 26.127 | resave | 0 of 4072 | no structural call | 23 | yes |
| Direct, 160 steps | 26.127 | rigid | 0 of 4072 | no structural call | 23 | yes |
| Direct, 160 steps | 26.127 | toggle | 0 of 4072 | no structural call | 23 | yes |
| Direct, 160 steps | 26.127 | uncoupled | no table | not coupled | 0 | no |
| Direct, 160 steps, 26.127 save | 27.060 | base | 0 of 4072 | no structural call | 23 | yes |
| Direct, 160 steps, 26.127 save | 27.060 | block | 0 of 4072 | no structural call | 23 | yes |
| RBF, 12 steps | 26.127 | base | no table | 0 N | 69 | no |
| RBF, 12 steps | 26.127 | block | no table | 0 N | 69 | no |
| RBF, 12 steps | 26.127 | uncoupled | no table | not coupled | 0 | no |
| RBF, 12 steps | 27.060 | base | no table | 0 N | 69 | no |
| RBF, 12 steps | 27.060 | block | no table | 0 N | 69 | no |
| RBF, 12 steps | 27.060 | uncoupled | no table | not coupled | 0 | no |
| RIGID, 12 steps | 26.127 | base | 0 of 4072 | no structural call | 23 | yes |
| RIGID, 12 steps | 26.127 | block | 0 of 4072 | no structural call | 23 | yes |
| RIGID, 12 steps | 26.127 | uncoupled | no table | not coupled | 0 | no |
| RIGID, 12 steps | 27.060 | base | 0 of 4072 | no structural call | 23 | yes |
| RIGID, 12 steps | 27.060 | block | 0 of 4072 | no structural call | 23 | yes |
| RIGID, 12 steps | 27.060 | uncoupled | no table | not coupled | 0 | no |
