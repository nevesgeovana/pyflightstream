- `RESTART` on a coupled unsteady rotor row is refused on every build. Measured
  on 26.127 and 27.060, FlightStream loses the coupling when it reopens the
  saved simulation (RPT-176). Remove `RESTART` to run from the start.
- A coupled point records the step and SHA256 of its structural state.
  Older run records remain readable.
- Rotor continuation checks the original structural inputs and aligns
  the driver before starting the solver. An incomplete sequence of
  structural calls fails the continued point.
