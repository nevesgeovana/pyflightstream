## Rotor coefficients

Read `polars/FAM-RCOEF-P<POL>.csv` for one row per point and family
inside a rotor. Read `polars/P<POL>-<GROUP>-RCOEF.csv` for a group
whose members belong to one rotor. The group row uses their summed loads.
The separate `P<POL>-<alias>_rotor.csv` table is retired.

### Reading a header

The [run block](the-run-block.md) gives the condition, including the requested
`J` and the measured `J<id>`. The following example uses the family and group files of polar 6002,
with a single rotor PUSHER of id 0. For several rotors the triplets repeat in ascending id order.
Use `ROTOR_ID` to choose the row's speed and diameter.

**FAMILY header** `FAMILY`, `FAMILY_ID`, `ROTOR_ID`, `T`, `Q`, `P`, `CT`, `CQ`, `CP`, `CFZ`, `CFY`, `CMZ`, `CMY`, `ETA`, `TC`, `YC`, `ZC`, `QC`, `NC`, `MC`, `TCA`, `YCA`, `ZCA`, `QCA`, `NCA`, `MCA`, `CTW`, `CQW`, `ETAW`, `CTS`, `CQS`, `ETAS`, `CTB`, `CQB`, `ETAB`, `CTR0`, `CQR0`, `ETAR0`, `MESH_FACES`.

**GROUP header** `GROUP`, `GROUP_ID`, `ROTOR_ID`, `T`, `Q`, `P`, `CT`, `CQ`, `CP`, `CFZ`, `CFY`, `CMZ`, `CMY`, `ETA`, `TC`, `YC`, `ZC`, `QC`, `NC`, `MC`, `TCA`, `YCA`, `ZCA`, `QCA`, `NCA`, `MCA`, `CTW`, `CQW`, `ETAW`, `CTS`, `CQS`, `ETAS`, `CTB`, `CQB`, `ETAB`, `CTR0`, `CQR0`, `ETAR0`, `MESH_FACES`.

<a id="where-an-unsteady-points-numbers-come-from"></a>

In an unsteady run the post averages each family's six load components over
the recorded window before forming the coefficients. A quasi-steady point
uses the mean loads over its clockings. The companion
`P<POL>-<alias>_qs_positions.csv` and `P<POL>-<alias>_qs_avg.csv` give
the individual positions and their average. A corrected file appends
`CORRECTION_ROUTE` and `CALIBRATION_SHA256`.

<a id="etaw"></a>

### Wind-axis efficiency

`ETAW` uses the wind-axis projection of the force, `CTW`, with the shaft
power coefficient `CP` of the same row. The full vector enters the rotation
into wind axes, including the in-plane loads.

### A static point

At zero free-stream speed the useful propulsive power is zero. Read
`J<id>` as zero for a turning shaft and all efficiencies as `NA`.
The dimensional loads come from the exported coefficients using
`qref = rho VREF^2 / 2`. A positive `VREF` allows the post to recover them
even in hover. The reference velocity also enters the Reynolds number.
The hover normalisation report under `reports/` records the comparison.

### The normal-force slope against incidence

`[products] rotor_cn_slope = true` writes `<RCOEF stem>_cn_slope.csv` beside each
rotor group's coefficient file. The post reads `CFZ` (called `CN` in the slope table)
against `ALPHA` in degrees, using the shaft's measured `J<id>` for each group.
The option defaults to false. The calculation uses steady loads, an unsteady window average or the mean over
clockings, according to the run type.

- **One row per distinct `J<id>` of the table**, in ascending `J`. Rows of
  the table with the same `J<id>` (rounded to six decimals) form one
  group. The run block carries the values shared by the group.
  `J` in this table holds the group's measured `J<id>`. The remaining columns are `ROTOR`, `ALPHA_LOW`, `ALPHA_HIGH`,
  `CN_LOW`, `CN_HIGH` and `CN_SLOPE_PER_DEG`. A context column holds its value when every
  row of the group states the same one and `NA` otherwise.
- **The slope is the secant between the two rows of lowest distinct `|ALPHA|`
  at that `J`.** `ALPHA_LOW` and `CN_LOW` are the row of smaller `|ALPHA|`,
  `ALPHA_HIGH` and `CN_HIGH` the other, and
  `CN_SLOPE_PER_DEG = (CN_HIGH - CN_LOW) / (ALPHA_HIGH - ALPHA_LOW)` with
  `ALPHA` in degrees as the table states it and `CN` as the table states it,
  unchanged. Two rows with the same `|ALPHA|` (for example `+2` and `-2`)
  count as one value of `|ALPHA|`, the positive one being taken. A row whose
  `ALPHA` or `CFZ` is `NA` is not a candidate.
- **A row of the table that states no `J<id>` belongs to no group.** It gives no slope row and
  the products manifest names it under `skipped` for the table.
- **A `J` with one usable `|ALPHA|` only is not an error**, and that includes a
  `J` sampled at `+2` and `-2` alone. Its row is written with `NA` in the two
  `ALPHA`/`CN` pairs and in the slope, and the products manifest names it under
  `skipped` for the table, with the `J` and the reason. A table with no usable
  group still writes its file, every slope `NA`.
- The manifest entry states `kind: cn_slope`, `rotor` and the `runs` the
  table was read from. The slope is a secant of two sampled rows, not a fit and
  not the derivative at zero incidence: its value depends on which two
  incidences the sweep sampled, which is why both are in the row.

<a id="the-rotor-frame-set"></a>

### The rotor frame set (`RCOEF`)

The `RCOEF` polar files hold the coefficients of every family inside a rotor
(one row per point and family) and of every group whose members all sit inside
one rotor (one row per point). After the run block and the family or group columns
comes `ROTOR_ID`, then the columns below, then `MESH_FACES`. Every value is in
the frame `R<id>` of the row's own rotor
([the rotor frame](axes-and-signs.md#the-rotor-frame)) except the per-frame
set, which repeats three of them in every frame.

The symbols: `F_R` and `M_R` are the force and the moment about the rotor's
hub (`x_m, y_m, z_m`, transferred from the moment reference point by
`M_hub = M_mrp + (r_mrp - r_hub) x F`), in the axes of `R<id>`; `n` is the
rate in rev/s, signed about `x_R` (`n = s RPM<id> / 60`, see the sense rule);
`D = D<id>`; `A = ADISC<id> = pi D^2 / 4`; `q = 0.5 RHO VINF^2`, the free
stream's dynamic pressure, which is zero at a static point; and
`J<id> = VINF / (|n| D)`. In the equations below, `J` denotes this measured ratio.

<a id="rotor-id"></a>

`ROTOR_ID` is the rotor's declared `id`, 0 when the rotor block writes none.

<a id="thrust-torque-and-power"></a>

**Thrust, torque and power.** `T = F_R,x` in N, the thrust, positive forward;
`Q = M_R,x` in N m, the torque about the hub, right-hand about `x_R`; and
`P = 2 pi n Q / 1000` in kW, the shaft power, by the sign rule
`CP = 2 pi CQ sign(n)`. The thrust and torque use the axes of the shaft.

<a id="rotor-frame-coefficients"></a>

**The rotor coefficients.**

```text
CT  = T / (RHO n^2 D^4)
CQ  = Q / (RHO n^2 D^5)
CP  = 2 pi CQ sign(n)
ETA = J CT / CP
```

<a id="the-in-plane-coefficients"></a>

<a id="in-plane-coefficients-in-r"></a>

**The in-plane coefficients**, with `Z = -F_R,z` (positive up),
`Y = F_R,y` (positive right), `N = M_R,z` and `M = M_R,y`:

```text
CFZ = Z / (RHO n^2 D^4)      CFY = Y / (RHO n^2 D^4)
CMZ = N / (RHO n^2 D^5)      CMY = M / (RHO n^2 D^5)
```

They replace the retired rotor table's `CN, CS, CMN, CMS` of the rotor's `(T, S, N)` axes:
`CFZ = CN`, `CFY = -CS`, `CMZ = -CMN`, `CMY = -CMS`.

<a id="disc-loadings"></a>

**The loadings over the disc.**

```text
TC = T / (q A)      YC = Y / (q A)      ZC = Z / (q A)
QC = Q / (q A D)    NC = N / (q A D)    MC = M / (q A D)
```

<a id="airframe-loadings"></a>

**The loadings over the airframe reference.**

```text
TCA = T / (q SREF)      YCA = Y / (q SREF)      ZCA = Z / (q SREF)
QCA = Q / (q SREF BREF) NCA = N / (q SREF BREF) MCA = M / (q SREF CREF)
```

<a id="per-frame"></a>

**The per-frame set.** For every frame f of the file, W, S, B, R0, R1, ...:

```text
CT<f>  = F_f,x / (RHO n^2 D^4)
CQ<f>  = M_hub,f,x / (RHO n^2 D^5)
ETA<f> = J CT<f> / CP
```

with `x_f` the frame's forward axis. In the row's own rotor frame they repeat
the bare values: `CTR<id> = CT`, `CQR<id> = CQ`, `ETAR<id> = ETA`. In another
rotor's frame (`CTR1` of a blade of rotor 0) the value is the same force along
that rotor's axis, still normalised by the row's own rotor's `n` and `D`.
`ETAW`, the efficiency in wind axes, is the `ETA<f>` of
`f = W`. The remaining load components follow the rotor frame.

<a id="na-rules-of-the-rotor-frame-set"></a>

**When a value does not exist (`NA`).**

- A static point, `VINF = 0` (so `q = 0` and `J = 0`): `ETA`, every
  `ETA<f>`, and `TC` to `MCA` are `NA`; `T`, `Q`, `P`, `CT`, `CQ`, `CP`,
  `CFZ`, `CFY`, `CMZ`, `CMY` and every `CT<f>` and `CQ<f>` are written.
- A rotor not turning, or of unknown speed (`RPM<id>` is 0 or `NA`): every
  coefficient over `n^2` and `ETA` are `NA`; `T` and `Q` are written; `P` is 0
  at `RPM<id> = 0` and `NA` when the speed is unknown; `TC` to `MCA` are
  written when `q > 0`.
- Loads the export states in a frame that is not a translation of the
  geometry's give `NA` loads, and every value formed from them is `NA`.
