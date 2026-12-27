# Select the polar force axes

Remove `polar_axes` from `[products]` in the pproc file. From 0.59.0
the plan refuses both `wind` and `stability` by name.

Read the suffix of each coefficient in the [ACOEF files](pproc/fam-acoef.md).
For example, `CLW` gives lift in wind axes and `CLS` gives lift in stability
axes on the same row. Each file carries wind (`W`), stability (`S`), body
(`B`) and every declared rotor frame (`R<id>`).
