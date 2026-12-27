## FAM-ACOEF: the airframe coefficients of every family

<a id="fam-acoef"></a>

`polars/FAM-ACOEF-P<POL>.csv`, one file per polar, beside
[FAM-DIM](fam-dim.md#fam-dim). One row per point and family.

| Columns | Content |
| --- | --- |
| the run block | [the run block](../definitions/the-run-block.md#the-run-block), in its order |
| `FAMILY`, `FAMILY_ID` | as in FAM-DIM |
| `CD<f>`, `CY<f>`, `CL<f>`, `Cl<f>`, `Cm<f>`, `Cn<f>` | for each frame `f` in the order `W`, `S`, `B`, then `R<id>` for every rotor the reference declares, id ascending |
| `CD0`, `CDI` (or `CDV`, `CDP`) | the export's drag split, as it prints it |
| `MESH_FACES` | last |

CD is positive aft and CL positive up in every frame; the moments are about
the moment reference point, right-hand about the frame's forward, right and
down axes ([airframe coefficients](../definitions/airframe-coefficients.md#airframe-coefficients),
[axes and signs](../definitions/axes-and-signs.md#axes-and-signs)). The
coefficients are taken against `q_ref = 0.5 RHO VREF^2`, the export's own
normalisation, so they are finite at a static point. The density cancels in
them: a steady point that records no density `RHO` states the export's own
coefficients, with its DIM rows and the RCOEF `T`, `Q` and `P` as `NA`, and is
warned. An unsteady point's loads are window-averaged plots in N, so without
`RHO` its coefficients read `NA`, warned naming `RHO`.

A family whose induced drag the solver did not compute writes `NA` in `CDI`
and in every coefficient the x force reaches at that point's angles; the
others keep their numbers.

A point that states no `ALPHA`, or one that is not a finite number, writes
`NA` in its `W` and `S` cells; without `BETA`, in its `W` cells. The `B` and
`R<id>` cells need no attitude and keep their numbers, and the points are
warned once per polar.

The post writes each unsteady `[equations]` result before `MESH_FACES` in the
[group files](group-files.md#group-files). A column derived from one rotor's
plots goes to its RCOEF file. A column combining rotors goes to TOTAL ACOEF.
For example, doubling `FZ_ROTOR_PUSHER` gives a column in PUSHER RCOEF.
Adding `FZ_ROTOR_LIFT` to that result gives a column in TOTAL ACOEF.
