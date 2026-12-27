- A steady coupled point records the structural call count, call limit,
  final coupling residual and stated threshold in `residual_note`.
- A steady coupled point whose flow converged but whose coupling residual
  stayed above the stated threshold at the call limit now records
  `COMPLETED_MAX_ITER` instead of `CONVERGED`.
- With no coupling threshold, reaching the structural call limit keeps the
  flow status and adds one warning with the last residual and the input key.
