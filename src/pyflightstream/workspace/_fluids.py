"""Fluid presets measured on 27.060, build 20261216-093b8967.

Source: reports/RPT-084_27060-fluid-presets_2026-12-27.md, the rows of each preset.
The simulation stores the five properties and a solver sonic velocity.
The last value is an air calculation even for water. It cannot supply
a reported Mach number.
"""

from __future__ import annotations

from typing import NamedTuple


class Properties(NamedTuple):
    """One selected state in SI units, before any explicit pins."""

    density: float
    viscosity: float
    sound: float
    temperature: float
    pressure: float
    heat_ratio: float


MEASURED = {
    ("27.060", "AIR"): Properties(
        1.2200000286102295, 1.779999911377672e-05, 347.2201618862483, 300.0, 101000.0, 1.4
    ),
    ("27.060", "WATER-LIQUID-SEA"): Properties(
        1022.0, 0.0010000000474974513, 337.238792510334, 283.0, 101000.0, 1.4
    ),
    ("27.060", "WATER-LIQUID-PURE"): Properties(
        1000.0, 0.0010000000474974513, 337.238792510334, 283.0, 101000.0, 1.4
    ),
    ("27.060", "WATER-GAS-VAPOR"): Properties(
        1.2699999809265137, 1.2999999853491317e-05, 337.238792510334, 283.0, 101000.0, 1.4
    ),
}
