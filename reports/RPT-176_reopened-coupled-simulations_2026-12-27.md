# RPT-176: coupled simulations reopened by the solver

FlightStream 26.127 and 27.060. Measured on 2026-12-27.

A coupled rotor run was saved, reopened with its solver initialization, and asked for
three more steps.
`base` changes nothing after the reopening and `uncoupled` removes the coupling. Each
other form changes one thing. `morph` writes the Direct line again and `rigid` writes it as
RIGID. `block` writes the whole coupling again, `toggle` after switching it off, `late` after
one uncoupled step and `resave` after saving uncoupled and reopening. `disp` restores the last
displacement file. A vertex row is finite when no coordinate
or force in it is NaN. The number of steps is the length of the run
before the save. Each save of 12 steps was reopened on the build that wrote it. The save of
160 steps is from 26.127 and was reopened on both builds. The save of 288 steps is from
27.060 and was reopened there.

| Route | Build | Form | Vertex rows, finite of all | Load on the structure after the reopening | Matrix errors | Aborted |
| --- | --- | --- | ---: | --- | ---: | --- |
| DEFLECTED, 160 steps | 26.127 | base | 0 of 4072 | no structural call | 23 | yes |
| DEFLECTED, 160 steps | 26.127 | block | 0 of 4072 | no structural call | 23 | yes |
| DEFLECTED, 160 steps | 26.127 | disp | 0 of 4072 | no structural call | 23 | yes |
| DEFLECTED, 160 steps | 26.127 | late | 0 of 4072 | no structural call | 23 | yes |
| DEFLECTED, 160 steps | 26.127 | morph | 0 of 4072 | no structural call | 23 | yes |
| DEFLECTED, 160 steps | 26.127 | resave | 0 of 4072 | no structural call | 23 | yes |
| DEFLECTED, 160 steps | 26.127 | rigid | 0 of 4072 | no structural call | 23 | yes |
| DEFLECTED, 160 steps | 26.127 | toggle | 0 of 4072 | no structural call | 23 | yes |
| DEFLECTED, 160 steps | 26.127 | uncoupled | no table | not coupled | 0 | no |
| DEFLECTED, 160 steps, 26.127 save | 27.060 | base | 0 of 4072 | no structural call | 23 | yes |
| DEFLECTED, 160 steps, 26.127 save | 27.060 | block | 0 of 4072 | no structural call | 23 | yes |
| DEFLECTED, 288 steps | 27.060 | base | 0 of 4072 | no structural call | 23 | yes |
| DEFLECTED, 288 steps | 27.060 | block | 0 of 4072 | no structural call | 23 | yes |
| DEFLECTED, 288 steps | 27.060 | uncoupled | no table | not coupled | 0 | no |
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
| DEFLECTED, 12 steps | 26.127 | block | 0 of 4072 | no structural call | 23 | yes |
| DEFLECTED, 12 steps | 27.060 | base | 0 of 4072 | no structural call | 23 | yes |
| DEFLECTED, 12 steps | 27.060 | block | 0 of 4072 | no structural call | 23 | yes |
| DEFLECTED, 12 steps | 27.060 | uncoupled | no table | not coupled | 0 | no |
| DEFLECTED, 12 steps | 26.127 | base | 0 of 4072 | no structural call | 23 | yes |
| DEFLECTED, 12 steps | 26.127 | uncoupled | no table | not coupled | 0 | no |
