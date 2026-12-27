On FlightStream 26.127 and 27.060, SIXDOF external forces now name the body
frame for both the application point and the load. Streamline seed lines
use the reference frame after coordinate conversion and pass the requested
count directly. The workflow still requires at least two seeds per line.

FlightStream 27.060 now checks the automatic cross-section source against CAD
and MESH. Off-body streamtubes accept axis indices 1, 2 and 3 alongside X,
Y and Z (FSM-27.060 pp.302, 382).

The automatic section probe checks nine spanwise locations on the QA wing.
It also recognizes a centre section split into six skin fragments and the
trailing edge when the saved coordinates account for all seven parts.
