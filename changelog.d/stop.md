- A local run stopped by its wall clock now collects the exports stamped
  at the stop step. When all required outputs are present and the run
  passes its checks, the record shows `WALLTIME_REACHED` and `RESTART`
  can reopen the saved simulation. If the clock stops a continuation,
  the package uses the step recorded by that continuation's clock.
