- A coupled unsteady rotor row names the FlightStream build and morphing
  route when continuation has yet to be measured. Every pair still awaits
  comparison. Remove `RESTART` to run from the start.
- A coupled point records the step and SHA256 of its structural state.
  Older run records remain readable.
- Rotor continuation checks the original structural inputs and aligns
  the driver before starting the solver. An incomplete sequence of
  structural calls fails the continued point.
