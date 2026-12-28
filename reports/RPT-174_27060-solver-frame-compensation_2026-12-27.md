# RPT-174: solver-frame compensation on 27.060

FlightStream 27.060, build 20261216-093b8967. Measured on 2026-12-27.

Each case ran 12 time steps three times: a rigid twin, the beam with
`solver_frame_compensation` off, and the beam with it on. The table gives the thrust
of the beam run against the rigid twin at the same step. NA: the run had ended.

| Case | Step | Off, % | On, % |
| --- | ---: | ---: | ---: |
| one blade, Direct DEFLECTED | 1 | -0.35 | -0.35 |
| one blade, Direct DEFLECTED | 2 | -0.35 | -0.35 |
| one blade, Direct DEFLECTED | 3 | -0.35 | -0.35 |
| one blade, Direct DEFLECTED | 4 | -0.74 | -0.66 |
| one blade, Direct DEFLECTED | 5 | -0.99 | -0.78 |
| one blade, Direct DEFLECTED | 6 | -0.60 | -0.38 |
| one blade, Direct DEFLECTED | 7 | -0.70 | -0.56 |
| one blade, Direct DEFLECTED | 8 | -1.05 | -0.81 |
| one blade, Direct DEFLECTED | 9 | -1.00 | -0.63 |
| one blade, Direct DEFLECTED | 10 | -0.54 | -0.39 |
| one blade, Direct DEFLECTED | 11 | -1.19 | -1.03 |
| one blade, Direct DEFLECTED | 12 | -0.93 | -0.82 |
| one blade, Direct RIGID | 1 | -0.35 | -0.37 |
| one blade, Direct RIGID | 2 | -0.35 | -0.38 |
| one blade, Direct RIGID | 3 | -0.35 | -0.41 |
| one blade, Direct RIGID | 4 | -0.54 | -0.71 |
| one blade, Direct RIGID | 5 | 6.53 | -0.81 |
| one blade, Direct RIGID | 6 | 19.71 | -0.41 |
| one blade, Direct RIGID | 7 | 13.29 | -0.59 |
| one blade, Direct RIGID | 8 | 3.99 | -0.84 |
| one blade, Direct RIGID | 9 | 8.91 | -0.64 |
| one blade, Direct RIGID | 10 | 9.71 | -0.41 |
| one blade, Direct RIGID | 11 | 9.73 | -1.05 |
| one blade, Direct RIGID | 12 | 10.47 | -0.84 |
| one sixth of the rotor with hub and nacelle, Direct RIGID | 1 | -0.28 | -0.32 |
| one sixth of the rotor with hub and nacelle, Direct RIGID | 2 | -0.27 | -0.32 |
| one sixth of the rotor with hub and nacelle, Direct RIGID | 3 | -0.28 | -0.03 |
| one sixth of the rotor with hub and nacelle, Direct RIGID | 4 | 462936893203883464991069280749173517868550840410479717282480128.00 | -0.47 |
| one sixth of the rotor with hub and nacelle, Direct RIGID | 5 | 11441541933642897216873039760675916913448581079303716864.00 | -1.11 |
| one sixth of the rotor with hub and nacelle, Direct RIGID | 6 | NA | -1.01 |
| one sixth of the rotor with hub and nacelle, Direct RIGID | 7 | NA | -0.16 |
| one sixth of the rotor with hub and nacelle, Direct RIGID | 8 | NA | -0.51 |
| one sixth of the rotor with hub and nacelle, Direct RIGID | 9 | NA | -1.03 |
| one sixth of the rotor with hub and nacelle, Direct RIGID | 10 | NA | -0.69 |
| one sixth of the rotor with hub and nacelle, Direct RIGID | 11 | NA | -0.67 |
| one sixth of the rotor with hub and nacelle, Direct RIGID | 12 | NA | -0.71 |

With the compensation, the blade alone stayed within 0.06 degrees of its prescribed azimuth
on both routes. The largest displacements of the two routes differed by at most 0.0013 mm at
the same step.

Azimuths from 20 to 60 degrees, rotation about +X. A full revolution and the opposite
rotation were not measured with the compensation.

## RBF, for comparison

The compensation does not apply to RBF. The table counts the steps with a structural field
after which the solver placed the blade at the azimuth of the imported mesh, and not at the
azimuth of the step.

| Case | Build | Steps with a field | Blade at the import azimuth |
| --- | --- | ---: | ---: |
| synthetic blade, prescribed field | 26.127 | 9 | 9 |
| one blade, prescribed field | 26.127 | 6 | 6 |
| one sixth of the rotor with hub and nacelle, prescribed field | 26.127 | 6 | 6 |
| one blade, beam | 26.127 | 9 | 9 |
| one sixth of the rotor with hub and nacelle, beam | 26.127 | 2 | 1 |
| synthetic blade, prescribed field | 27.060 | 9 | 9 |
| one blade, prescribed field | 27.060 | 6 | 6 |
| one sixth of the rotor with hub and nacelle, prescribed field | 27.060 | 6 | 6 |
| one blade, beam | 27.060 | 9 | 9 |
| one sixth of the rotor with hub and nacelle, beam | 27.060 | 2 | 1 |

The sector with the beam diverged. No position was read after its last step.
