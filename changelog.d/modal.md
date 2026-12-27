- A steady fixed wing can declare an external modal program and exchange
  forces and translations per OBJ vertex. The public module
  `pyflightstream.workspace.structural_programs` resolves the registered
  launcher and version. Preparation checks the registered
  version. The load reader accepts reference speed and area with or without
  a colon in `FSInodes.txt`. For an offset moment reference point, the message
  explains how to move it to the origin or use a structural node file.
  Missing or failed calls fail the point. Both candidate builds require
  licensed verification before use.
- A steady wing with an external modal program can specify `SYMMETRY`
  as `MIRROR` with `SYMMETRY_LOADS` set to `false`. Each build needs
  separate licensed verification for this half-wing exchange.
  Planning identifies the offending OBJ vertex if the wing crosses the
  plane or misses it at the root.
  Each call checks the exported vertex count and records the maximum
  absolute root displacement normal to the plane in metres.
