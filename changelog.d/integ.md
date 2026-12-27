On FlightStream 26.127 and 27.060, SIXDOF external forces now name the body
frame for both the application point and the load. Streamline seed lines
use the reference frame after coordinate conversion and pass the requested
count directly. The workflow still requires at least two seeds per line.
