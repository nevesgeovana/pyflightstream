"""Resolving a flight condition into one flow state (PFS-2027.02, .04).

Pipeline role: the workspace layer, beside :func:`resolve_matrix`, which
is where a matrix row is bound to the input library.

The resolver imports :mod:`pyflightstream._atmosphere` and
:mod:`pyflightstream._errors`. Reference length arrives as a float; the
module does not read artifacts. It defines :class:`FlightConditionError`,
which the public exception catalog re-exports.

The resolver is placed with its caller, downstream of
reference binding, so that no layer below the workspace can resolve a
Reynolds constraint before a reference exists to measure it against.
That guarantee is structural rather than asserted: a caller in a lower
layer cannot import this module.

The physics/resolution split is a separate and independent argument, and
it stands: the physics can be checked against published tables with no
case and no matrix, and the resolution against a trivial atmosphere. In
one module neither half is testable on its own.

THE WHOLE DESIGN, in one sentence. A flight condition is a SET OF
CONSTRAINTS on one flow state, and the keys given decide WHICH QUANTITY
IS SOLVED FOR. It is not a record with optional fields and it is not a
lookup: the same resolver answers ``MACH:0.20, REmi:5.5`` and
``TASmps:68.08, ALTFT:10000, dISA:5`` by solving for a different unknown
each time.

WHAT EACH KEY DOES TO THE STATE:

* ``ALTFT`` and ``dISA`` fix TEMPERATURE, and therefore the speed of
  sound and the viscosity. Both have defaults, sea level and zero, and
  those defaults are what make a short constraint set legal at all.
  A ``TK`` pin replaces that temperature, and the speed of sound
  (``sqrt(gamma R T)``), the Sutherland viscosity, the Mach conversion
  and the density follow the pinned value exactly as they follow a
  ``dISA``; only an ``ASMPS`` or ``MUPas`` pin of its own replaces them.
* ``MACH`` or ``TASmps`` fixes VELOCITY. Exactly one of them, always:
  none leaves the state under-determined, both is a contradiction the
  resolver refuses rather than silently preferring one.
* ``REmi`` fixes DENSITY, by solving the Reynolds definition for it. If
  it is absent, density is the equation of state at the altitude's
  pressure (or a ``PPA`` pin) and the state's temperature, which is the
  atmosphere's own value when nothing is pinned, and the Reynolds number
  becomes an OUTCOME instead.

THE SOLVED-DENSITY STATE IS NOT A POINT IN ANY ATMOSPHERE, and that is
the design rather than a defect. Holding Mach and Reynolds together at a
fixed temperature is what a wind tunnel does and what a validation case
needs. With ``MACH:0.20, REmi:5.5`` against a one-metre reference the
solved density is about 1.446 kg/m3 against a sea-level 1.225, so the
pressure is not sea level's: the state carries ``p = rho R T``, about
119.6 kPa at the sea-level temperature (PFS-2104.050).

THE EMITTED TRIPLE IS CONSISTENT. Whenever the density is solved
(``REmi``) or pinned (``RHOkgm3``), ``pressure_pa`` is the ideal-gas
pressure of that density at the state's temperature, unless a ``PPA``
pin states the pressure itself; whenever the density is not, it is the
ideal-gas density of the pressure and temperature. So density, pressure
and temperature satisfy ``p = rho R T`` unless the writer pinned all
three, and whichever two of them the solver reads it meets the same
state. Pins are emitted as written: a writer who pins all three owns
their agreement, and the plan and the post WARN when the
three disagree with ``p = rho R T`` by more than half a percent
(:func:`pinned_state_mismatch`); nothing is refused or withheld.

A solved state is still not an altitude, and a consumer that reads
it as one is misled, which is why :attr:`ResolvedCondition.density_source`
exists, and why the run record carries both it and the inputs as
written, in ``density_source`` and ``flight_condition``.

WHERE A PIN MAY LIVE (PFS-2030.08). The five pins state constants of
the fluid, and a constant of the fluid is usually a constant of the
CAMPAIGN rather than of the point: one campaign's thirteen-point polar
would otherwise repeat the same four numbers thirteen times down the
FLIGHT_CONDITION column, where a single mistyped digit on one row is a
physics nobody selected on that row alone. So a setup artifact may carry
them, and this resolver takes them as ``defaults``: a row that states a
pin overrides the setup's, key by key. Setup pins are only defaults: a row
stating ALTFT or dISA supersedes all five; a Reynolds-only row supersedes
density and pressure but keeps the tunnel temperature, viscosity and sonic
velocity. A row stating none of these constraints inherits every pin.

WHAT MAY NOT BE DEFAULTED, and the line is the design rather than
caution. The velocity keys and ``REmi`` are what the resolver solves
FOR, and a preset several rows share cannot state them: a row inheriting
a Mach number would be a case nobody wrote, and it would look exactly
like a row that stated one. ``ALTFT`` and ``dISA`` select a point IN the
atmosphere, which the pins exist to replace rather than to locate. So
the defaults table holds pins and nothing else, and anything else in it
is refused naming where it came from.

SETUP DEFAULTS CAN BE SUPERSEDED WITHOUT CONTRADICTING ANYTHING.
``ALTFT`` or ``dISA`` drops all five setup pins so the row resolves at its
own atmosphere point. ``REmi`` without either drops ``RHOkgm3`` and ``PPA``:
density is solved and pressure follows ``p = rho R T``. The other three
setup pins remain. Row-stated pins are never dropped by this rule; a ROW
stating both ``RHOkgm3`` and ``REmi`` is still refused. The omitted defaults
are recorded in :attr:`ResolvedCondition.dropped_defaults`, so planning can
name every affected POL in one campaign warning.

WHY A REYNOLDS CONSTRAINT NEEDS THE REFERENCE (PFS-2027.04). A Reynolds
number is meaningless without a length, and the dependency is not
academic: the same ``MACH:0.20, REmi:5.5`` against a unit chord gives a
density about 18 percent above sea level, and against a rotor's mean
face length of about 0.15 m gives nearly eight times sea level, at an
implied pressure near 797 kPa. Both figures are computed at sea level
from the constants in ``_atmosphere``; the ratio BETWEEN those two
states is neither of those numbers, it is the ratio of the two lengths,
because on this branch density is inversely proportional to the length
and to nothing else. Same inputs, same resolver, a state that is ordinary or
absurd depending on a number that comes from somewhere else entirely. So
a condition carrying ``REmi`` on a row carrying no reference is REFUSED
naming both, the length actually used is recorded beside the resolved
state, and the resolver runs AFTER reference resolution.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import NamedTuple

from pyflightstream._atmosphere import (
    ISA,
    METRES_PER_FOOT,
    AtmosphereError,
    feet_to_metres,
    isa,
    speed_of_sound,
    sutherland_viscosity,
)
from pyflightstream._atmosphere import density as ideal_gas_density
from pyflightstream._errors import PyflightstreamError
from pyflightstream.cases.matrix import VELOCITY_KEYS
from pyflightstream.versions import UnknownVersionError, resolve

__all__ = [
    "DENSITY_KEY",
    "FlightConditionError",
    "PINNED_KEYS",
    "PINNED_STATE_TOLERANCE",
    "ResolvedCondition",
    "canonical_condition_defaults",
    "resolve_flight_condition",
    "pinned_state_mismatch",
]

# The keys that fix velocity, VELOCITY_KEYS, of which exactly one is required,
# always, have their one home in the matrix reader (AD-10).

#: The key that fixes density by solving the Reynolds definition.
DENSITY_KEY = "REmi"

#: The five pins of FR-54: a row may state the constants the standard
#: atmosphere would otherwise supply, so the emitted fluid block carries the
#: numbers its writer pinned. Each key names the resolved field it replaces.
PINNED_KEYS = {
    "RHOkgm3": "density_kg_m3",
    "MUPas": "viscosity_pa_s",
    "ASMPS": "sonic_velocity_m_per_s",
    "TK": "temperature_k",
    "PPA": "pressure_pa",
}


#: What a defaults table may NOT hold, with the reason each refusal
#: states. Built from the tables above so the two cannot drift: a key
#: added to the velocity set is refused here the day it is added.
_UNDEFAULTABLE = {
    **{
        key: (
            "states the VELOCITY, which is what makes a point that point; a row "
            "inheriting it from a preset several rows share would be a case nobody "
            "wrote, and would look exactly like a row that stated one"
        )
        for key in VELOCITY_KEYS
    },
    DENSITY_KEY: (
        "is a constraint the resolver solves the DENSITY from, not a constant of the "
        "fluid; it belongs on the row whose point it describes"
    ),
    "ALTFT": (
        "is an ALTITUDE, and an altitude locates a point IN the atmosphere; the pins "
        "exist to replace what that atmosphere supplies rather than to choose where "
        "in it to stand"
    ),
    "dISA": (
        "is a TEMPERATURE OFFSET on the standard atmosphere, and offsetting an "
        "atmosphere is choosing a point in it; the pins exist to replace what that "
        "atmosphere supplies rather than to move it"
    ),
}

_UNDEFAULTABLE_CANONICAL = {key.upper(): key for key in _UNDEFAULTABLE}


#: Canonical spelling by upper-cased key, for the pins and for what may
#: not be defaulted. Built from the tables so the three cannot drift.
#: THE TABLE MATCHES CASE-INSENSITIVELY, exactly as a FLIGHT_CONDITION
#: cell does and for the same reason: ``MUPas``, ``ASMPS`` and ``TASmps``
#: carry deliberate internal capitals that a user types from memory, and
#: refusing ``mupas`` in a file while accepting it in a cell would teach
#: two rules for one vocabulary.
_PIN_CANONICAL = {key.upper(): key for key in PINNED_KEYS}


class FlightConditionError(PyflightstreamError, ValueError):
    """A flight condition does not determine exactly one flow state.

    Catalogued (SRS FR-39) rather than a bare :class:`ValueError`, and
    raised BEFORE any script is emitted and before any solver exists,
    which is the whole point of stating a condition declaratively.
    """


def canonical_condition_defaults(
    defaults: Mapping[str, float] | None, origin: str
) -> dict[str, float]:
    """Judge a defaults table's VOCABULARY, and answer in canonical keys.

    Validate pins when reading the file, independently of the rows that later resolve a flight
    condition.

    Parameters
    ----------
    defaults : mapping or None
        The table as written, keys in whatever case its writer typed.
    origin : str
        Where it came from, named in every refusal, for example
        ``"setup 's001' (inputs/setups/s001.toml)"``.

    Returns
    -------
    dict
        Canonical pin key to float, in the order written.

    Raises
    ------
    FlightConditionError
        A key that states the POINT rather than the fluid, a key that is
        no pin at all, the same pin twice in two spellings, or a pin that
        is not positive.
    """
    supplied: dict[str, float] = {}
    for key, value in (defaults or {}).items():
        upper = key.strip().upper()
        stated_point = _UNDEFAULTABLE_CANONICAL.get(upper)
        if stated_point is not None:
            raise FlightConditionError(
                f"{origin} states {stated_point}, and {stated_point} "
                f"{_UNDEFAULTABLE[stated_point]}. A defaults table holds the fluid "
                f"pins and nothing else: {', '.join(PINNED_KEYS)}. State "
                f"{stated_point} on the row it describes."
            )
        canonical = _PIN_CANONICAL.get(upper)
        if canonical is None:
            raise FlightConditionError(
                f"{origin} states {key!r}, which is not a flight-condition pin. A "
                f"defaults table holds the fluid pins and nothing else: "
                f"{', '.join(PINNED_KEYS)}."
            )
        if canonical in supplied:
            # THE SAME PIN IN TWO SPELLINGS, which case-insensitive
            # matching makes possible and TOML does not: `MUPas` and
            # `mupas` are two keys to a TOML reader and one constant to
            # this one. Refused rather than last-wins, exactly as the
            # cell parser refuses a repeated key, because a silently
            # dropped constant changes what is solved.
            raise FlightConditionError(
                f"{origin} names the pin {canonical} more than once, as "
                f"{supplied[canonical]:g} and {value:g}. Pin names match "
                "case-insensitively, so two spellings of one pin are one pin. "
                "State it once."
            )
        if not math.isfinite(value) or value <= 0.0:
            raise FlightConditionError(
                f"{origin} pins {canonical}:{value:g}, and {canonical} is a positive, finite "
                "quantity."
            )
        supplied[canonical] = float(value)
    return supplied


@dataclass(frozen=True)
class ResolvedCondition:
    """Hold one flow state, and enough of its provenance to recompute it.

    Every field carries its unit in its name. ``stated`` is the
    condition AS WRITTEN, kept so a reader can recompute the resolution
    rather than trust it (PFS-2027.05).
    """

    velocity_m_per_s: float
    density_kg_m3: float
    temperature_k: float
    viscosity_pa_s: float
    pressure_pa: float
    sonic_velocity_m_per_s: float
    #: The ratio of specific heats the sonic velocity above was computed
    #: WITH, carried rather than restated. An emitter on a build that
    #: takes the ratio instead of the sonic velocity must emit the same
    #: gas the rest of this state was derived from; a second literal
    #: would let the two drift the moment the floor constant moved, and
    #: the two builds would then solve different gases from one case.
    heat_capacity_ratio: float
    mach: float | None
    altitude_ft: float
    delta_isa_c: float
    #: Which branch produced the density, and it is not decoration: it is
    #: what stops a later reader treating a solved state as an altitude.
    density_source: str
    #: Absolute Reynolds number. None when nothing determined it, which
    #: happens when no REmi was stated and the row names no reference.
    fluid: str | None = None
    reynolds: float | None = None
    #: The length the Reynolds number is against, in metres. Recorded
    #: because the state cannot be checked without it.
    reference_length_m: float | None = None
    stated: dict[str, float] = field(default_factory=dict)
    #: Which PIN KEYS were pinned rather than derived, in the order
    #: :data:`PINNED_KEYS` declares them, WHEREVER the pin came from. The
    #: KEYS and not the resolved field names those keys map to: an
    #: interface review read this as ``viscosity_pa_s`` and got
    #: ``MUPas``. Empty for a
    #: condition that pins nothing, which is every condition written
    #: in legacy releases. What it answers is which quantities were pinned;
    #: :attr:`defaulted` answers where from.
    pinned: tuple[str, ...] = ()
    #: The pins that came from the DEFAULTS rather than from the row, with
    #: the values used. ``stated`` stays as the row wrote it, so a record
    #: carrying both is recomputable: without this, a row that states four
    #: fewer keys because its setup states them would record a resolution
    #: nothing in the record explains.
    defaulted: dict[str, float] = field(default_factory=dict)
    #: Where those defaults came from, as the caller named it, for
    #: example ``"setup 's001' (inputs/setups/s001.toml)"``. None when
    #: none were supplied. It travels as WORDS because this module never
    #: reaches an artifact and its refusals have to name the file a
    #: reader must open; the workspace layer carries it on to the run
    #: record, so a record whose row states four fewer keys names the
    #: file that supplied them.
    defaults_origin: str | None = None
    #: Setup pins superseded by atmospheric row constraints, excluding pins
    #: explicitly replaced by the same row key. Values are the discarded defaults.
    dropped_defaults: dict[str, float] = field(default_factory=dict)


def _ideal_gas_pressure(density: float, temperature: float) -> float:
    """Return the pressure ``p = rho R T`` of a density at a temperature (Pa).

    The inverse of the floor's ``density``, with the same gas constant, so a
    solved or pinned density is emitted beside the pressure that agrees with
    it and the state's temperature (PFS-2104.050).
    """
    return density * ISA.gas_constant_j_per_kg_k * temperature


#: The relative mismatch ``|p - rho R T| / p`` above which a point that pins
#: density, temperature and pressure all three is warned about (a
#: consistency diagnostic). Half a percent is
#: above the rounding of a pin written to three or four significant figures
#: and below any disagreement that moves a coefficient visibly.
PINNED_STATE_TOLERANCE = 0.005

#: The three pins whose agreement the ideal-gas law states.
_STATE_PINS = ("RHOkgm3", "TK", "PPA")


def pinned_state_mismatch(resolved: ResolvedCondition, *, pol: str) -> str | None:
    """Return the warning a fully pinned, inconsistent state earns, else None.

    Checked when density, temperature and pressure are ALL pinned (by the
    row or by its setup's defaults), and when the pressure is pinned beside a
    density solved from a Reynolds number; a state with any of the three
    derived from the others satisfies ``p = rho R T`` by construction and is
    never checked. The one
    check the plan and the post both call, so the two cannot disagree. Nothing
    is refused: the pins are emitted as written.

    Parameters
    ----------
    resolved : ResolvedCondition
        The resolved state of one point.
    pol : str
        The POL (or simulation) the message names.

    Returns
    -------
    str or None
        The message naming the three values, the gas constant and the
        relative mismatch, or None when the state is not fully pinned or
        agrees within :data:`PINNED_STATE_TOLERANCE`.
    """
    # A density solved from a Reynolds number is derived from the speed, the viscosity and the
    # length, not from the pressure, so a pinned pressure can disagree with it as a pinned
    # density can: the pressure pin alone makes that state checkable.
    if resolved.fluid not in (None, "AIR"):
        return None
    solved = resolved.density_source == "solved-from-reynolds"
    if not all(key in resolved.pinned for key in (("PPA",) if solved else _STATE_PINS)):
        return None
    implied = _ideal_gas_pressure(resolved.density_kg_m3, resolved.temperature_k)
    mismatch = abs(resolved.pressure_pa - implied) / resolved.pressure_pa
    if mismatch <= PINNED_STATE_TOLERANCE:
        return None
    if solved:
        temperature = "pins" if "TK" in resolved.pinned else "takes from the atmosphere"
        subject = (
            f"solves RHOkgm3:{resolved.density_kg_m3:g} from its Reynolds number, "
            f"{temperature} TK:{resolved.temperature_k:g} and pins PPA:{resolved.pressure_pa:g}"
        )
        remedy = (
            "The pins are emitted as written; drop the pressure pin and let it be derived, "
            "or correct the one that is wrong."
        )
    else:
        subject = (
            f"pins RHOkgm3:{resolved.density_kg_m3:g}, TK:{resolved.temperature_k:g} "
            f"and PPA:{resolved.pressure_pa:g}"
        )
        remedy = (
            "The pins are emitted as written; pin two of the three and let the third be "
            "derived, or correct the one that is wrong."
        )
    return (
        f"the flight condition of POL {pol} {subject}, which disagree "
        f"with p = rho R T (R = {ISA.gas_constant_j_per_kg_k} J/(kg K), rho R T = "
        f"{implied:g} Pa) by a relative mismatch of {mismatch:.2%}, above "
        f"{PINNED_STATE_TOLERANCE:.1%}. {remedy}"
    )


def _density_from_reynolds(
    effective: Mapping[str, float],
    *,
    pol: str,
    velocity: float,
    viscosity: float,
    reference_length_m: float | None,
) -> tuple[float, float]:
    """Return ``(reynolds, density)`` solved from a stated ``REmi``, or refuse.

    density = Re mu / (V L): refused without the reference length L, and
    refused at no positive speed V, naming the POL and the cells.
    """
    if reference_length_m is None:
        raise FlightConditionError(
            f"the flight condition of POL {pol} states "
            f"{DENSITY_KEY}:{effective[DENSITY_KEY]}, and a Reynolds number is "
            "meaningless without the reference LENGTH it is measured against, "
            "which lives in the reference artifact the row's REF cell names. "
            "That row names no reference. Give it one, or state the condition "
            "without a Reynolds number and let it be derived. The dependency is "
            "not bookkeeping: on this branch density is inversely proportional "
            "to the length and to nothing else, so the same Reynolds number "
            "against a unit chord and against a rotor's mean face length of "
            "about 0.15 m gives densities differing by the ratio of the two "
            "lengths, near a factor of seven."
        )
    if velocity <= 0.0:
        # Density solved from a Reynolds number divides by the speed: a
        # hover row (TASmps:0 or MACH:0) has no Reynolds number to solve
        # from, and a negative speed would give a negative density.
        stated_velocity = next(key for key in VELOCITY_KEYS if key in effective)
        raise FlightConditionError(
            f"the flight condition of POL {pol} states "
            f"{stated_velocity}:{effective[stated_velocity]:g} with "
            f"{DENSITY_KEY}:{effective[DENSITY_KEY]:g}, and a Reynolds number "
            "solves the density only at a positive speed: density = Re mu / "
            "(V L). State the density another way, ALTFT (with dISA) or "
            "RHOkgm3, and drop REmi."
        )
    reynolds = effective[DENSITY_KEY] * 1e6
    return reynolds, reynolds * viscosity / (velocity * reference_length_m)


def _refuse_a_bad_reference_length(reference_length_m: float | None, pol: str) -> None:
    """Refuse a reference length that is not a positive, finite length (F-342)."""
    if reference_length_m is None:
        return
    if not (math.isfinite(reference_length_m) and reference_length_m > 0.0):
        raise FlightConditionError(
            f"the flight condition of POL {pol} is resolved against the reference length "
            f"{reference_length_m:g} m, and a reference length is a positive, finite length: "
            "a Reynolds number divides by it. Correct the reference the row's REF cell names."
        )


def _refuse_signs(effective: Mapping[str, float], speed_key: str, pol: str) -> None:
    """Refuse a negative speed and a Reynolds number at or below zero, before any solve.

    Either resolves into a negative or zero velocity or density that nothing
    downstream refuses. Zero speed is hover and stays legal. Beside a Reynolds
    number a speed at or below zero is the Reynolds refusal's, which names both.
    """
    if DENSITY_KEY not in effective and effective[speed_key] < 0.0:
        raise FlightConditionError(
            f"the flight condition of POL {pol} states {speed_key}:{effective[speed_key]:g}, "
            f"and {speed_key} is a speed, a magnitude: the flow's direction is ALPHA and "
            "BETA. State it zero (hover) or positive."
        )
    if DENSITY_KEY in effective and effective[DENSITY_KEY] <= 0.0:
        raise FlightConditionError(
            f"the flight condition of POL {pol} states "
            f"{DENSITY_KEY}:{effective[DENSITY_KEY]:g}, and a Reynolds number is a positive "
            "quantity: it would solve a zero or negative density. State it positive, or "
            f"drop {DENSITY_KEY} and let the density come from the atmosphere."
        )


def _density_and_pressure(
    effective: dict[str, float],
    *,
    pol: str,
    velocity: float,
    viscosity: float,
    temperature: float,
    atmosphere_pressure_pa: float,
    reference_length_m: float | None,
) -> tuple[float | None, float, str, float]:
    """Reynolds, density, density source and pressure of the resolved state."""
    reynolds: float | None
    if DENSITY_KEY in effective:
        reynolds, density = _density_from_reynolds(
            effective,
            pol=pol,
            velocity=velocity,
            viscosity=viscosity,
            reference_length_m=reference_length_m,
        )
        density_source = "solved-from-reynolds"
        pressure = effective.get("PPA", _ideal_gas_pressure(density, temperature))
    else:
        if "RHOkgm3" in effective:
            density = effective["RHOkgm3"]
            density_source = "pinned"
            pressure = effective.get("PPA", _ideal_gas_pressure(density, temperature))
        else:
            # The altitude's pressure (or the PPA pin) at the state's
            # temperature: isa()'s own expression, so unpinned it is the
            # atmosphere's density to the bit.
            pressure = effective.get("PPA", atmosphere_pressure_pa)
            density = ideal_gas_density(pressure, temperature)
            density_source = "atmosphere"
        reynolds = (
            None
            if reference_length_m is None
            else density * velocity * reference_length_m / viscosity
        )
    return reynolds, density, density_source, pressure


class _MeasuredFluid(NamedTuple):
    """One selected state in SI units, before any explicit pins."""

    density: float
    viscosity: float
    sound: float
    temperature: float
    pressure: float
    heat_ratio: float


#: The fluid presets measured on 27.060, build 20261216-093b8967, by build and
#: preset. Source: reports/RPT-084_27060-fluid-presets_2026-12-27.md, the rows
#: of each preset. The simulation stores the five properties and a solver
#: sonic velocity. That velocity is an air calculation even for water, so it
#: cannot supply a reported Mach number.
_MEASURED_FLUIDS = {
    ("27.060", "AIR"): _MeasuredFluid(
        1.2200000286102295, 1.779999911377672e-05, 347.2201618862483, 300.0, 101000.0, 1.4
    ),
    ("27.060", "WATER-LIQUID-SEA"): _MeasuredFluid(
        1022.0, 0.0010000000474974513, 337.238792510334, 283.0, 101000.0, 1.4
    ),
    ("27.060", "WATER-LIQUID-PURE"): _MeasuredFluid(
        1000.0, 0.0010000000474974513, 337.238792510334, 283.0, 101000.0, 1.4
    ),
    ("27.060", "WATER-GAS-VAPOR"): _MeasuredFluid(
        1.2699999809265137, 1.2999999853491317e-05, 337.238792510334, 283.0, 101000.0, 1.4
    ),
}


def _water(
    stated: dict[str, float],
    defaults: Mapping[str, float],
    *,
    fluid: str,
    build: str,
    pol: str,
    length: float | None,
    origin: str | None,
) -> ResolvedCondition:
    """Resolve a measured preset directly, without visiting the air atmosphere."""
    try:
        build = resolve(build).canonical
    except UnknownVersionError:
        pass  # refused below: an unregistered build has no measured state
    measured = _MEASURED_FLUIDS.get((build, fluid))
    where = f"POL {pol} states fluid = {fluid}"
    if measured is None:
        raise FlightConditionError(
            f"{where}. FlightStream {build} has no measured state for this fluid. "
            "Set FS_BUILD to 27.060 or remove fluid to run in air."
        )
    defaulted = {key: value for key, value in defaults.items() if key not in stated}
    values = {**defaulted, **stated}
    forbidden = sorted(values.keys() & {"MACH", DENSITY_KEY, "ALTFT", "dISA", "ASMPS"})
    if forbidden:
        raise FlightConditionError(
            f"{where}. Remove {', '.join(forbidden)} and state TASmps. "
            "Water accepts TASmps, RHOkgm3, MUPas, TK and PPA. Reynolds follows from the state."
        )
    if "TASmps" not in stated:
        raise FlightConditionError(f"{where}. State TASmps in FLIGHT_CONDITION.")
    if "TK" in values and not {"RHOkgm3", "MUPas"} <= values.keys():
        raise FlightConditionError(
            f"{where} with TK. State RHOkgm3 and MUPas at that temperature or drop TK."
        )
    _refuse_a_bad_reference_length(length, pol)
    _refuse_signs(values, "TASmps", pol)
    pinned = tuple(key for key in PINNED_KEYS if key in values)
    for key in pinned:
        if not math.isfinite(values[key]) or values[key] <= 0:
            raise FlightConditionError(f"{where}. State a finite positive {key}.")
    speed = values["TASmps"]
    density = values.get("RHOkgm3", measured.density)
    viscosity = values.get("MUPas", measured.viscosity)
    return ResolvedCondition(
        fluid=fluid,
        velocity_m_per_s=speed,
        density_kg_m3=density,
        temperature_k=values.get("TK", measured.temperature),
        pressure_pa=values.get("PPA", measured.pressure),
        viscosity_pa_s=viscosity,
        sonic_velocity_m_per_s=measured.sound,
        heat_capacity_ratio=measured.heat_ratio,
        mach=None,
        altitude_ft=0.0,
        delta_isa_c=0.0,
        density_source="pinned" if "RHOkgm3" in values else "measured",
        reynolds=None if length is None else density * speed * length / viscosity,
        reference_length_m=length,
        stated=dict(stated),
        pinned=pinned,
        defaulted=defaulted,
        defaults_origin=origin,
    )


def resolve_flight_condition(
    stated: dict[str, float],
    *,
    pol: str,
    reference_length_m: float | None = None,
    defaults: Mapping[str, float] | None = None,
    defaults_origin: str | None = None,
    fluid: str | None = None,
    build: str = "",
) -> ResolvedCondition:
    """Resolve a parsed flight condition into one flow state.

    Parameters
    ----------
    fluid : str, optional
        The selected solver preset. Omission resolves air.
    build : str, optional
        Canonical solver version for the measured preset.
    stated : dict
        The parsed condition, canonical key to value, in the units the
        keys name. An empty mapping is not resolvable and is refused;
        deciding whether a row is ALLOWED to state none belongs to the
        caller, which knows whether the workflow needs a state.
    pol : str
        The row's POL, named in every refusal so the reader knows which
        cell to edit.
    reference_length_m : float or None
        The reference length the row's REF artifact carries. Required
        only when ``REmi`` is stated, and refused-for by name when it is
        stated and this is None.
    defaults : mapping or None
        Pins the row's SETUP artifact supplies, applied to the keys the
        row does not state (PFS-2030.08). Only the five pins may appear;
        anything else is refused naming ``defaults_origin``. A
        row stating ``ALTFT`` or ``dISA`` drops all setup pins. A row stating
        only ``REmi`` drops density and pressure defaults. Row-stated pins stay.
    defaults_origin : str or None
        Where those defaults came from, in words a reader can act on, for
        example ``"setup s001"``. Named in every refusal about the table,
        and recorded on the resolved state. Required in practice whenever
        ``defaults`` is given: this module never reaches an artifact, so
        without it a refusal cannot say which file to edit.

    Returns
    -------
    ResolvedCondition

    Raises
    ------
    FlightConditionError
        The set is under-determined, over-determined, states nothing at
        all, or states a Reynolds number with no reference length to
        measure it against.
    AtmosphereError
        The set is well formed and the atmosphere has no answer for it:
        an ``ALTFT`` outside the modelled range, or a ``dISA`` driving
        the temperature to or below absolute zero. Named here because a
        caller writing ``except FlightConditionError`` from this
        docstring alone would not catch a refusal the documentation
        elsewhere tells them to expect; ``except PyflightstreamError``
        catches both.

    Examples
    --------
    The first documented example: no altitude, so sea-level temperature, and the
    DENSITY is what moves to meet the Reynolds number.

    >>> state = resolve_flight_condition(
    ...     {"MACH": 0.20, "REmi": 5.5}, pol="P1", reference_length_m=1.0
    ... )
    >>> round(state.velocity_m_per_s, 4)
    68.0588
    >>> state.density_source
    'solved-from-reynolds'

    The second: an atmosphere point, with Reynolds derived.

    >>> point = resolve_flight_condition(
    ...     {"TASmps": 68.08, "ALTFT": 10000, "dISA": 5},
    ...     pol="P1",
    ...     reference_length_m=1.0,
    ... )
    >>> round(point.mach, 4)
    0.2054
    >>> point.density_source
    'atmosphere'
    """
    if not stated and fluid in (None, "AIR"):
        raise FlightConditionError(
            f"POL {pol} states no flight condition, so there is no flow state to "
            f"resolve. State one in FLIGHT_CONDITION, for example "
            f"'MACH:0.20, REmi:5.5' or 'TASmps:68.08, ALTFT:10000, dISA:5'."
        )

    # THE DEFAULTS ARE JUDGED FIRST, before anything about this row, and
    # for the reason that they are not about this row: a setup several
    # rows share is one file, and refusing it at the first row that reads
    # it names the file rather than whichever point happened to be first.
    #
    # THE RULE LIVES IN ONE FUNCTION and this is its second caller: the
    # workspace judges the FILE once per setup, and this judges whatever
    # a direct caller passed. Both reach the same list.
    supplied = canonical_condition_defaults(defaults, defaults_origin or "the defaults")
    if fluid and fluid != "AIR":
        return _water(
            stated,
            supplied,
            fluid=fluid,
            build=build,
            pol=pol,
            length=reference_length_m,
            origin=defaults_origin,
        )
    return _air(
        stated,
        supplied,
        fluid=fluid,
        pol=pol,
        reference_length_m=reference_length_m,
        defaults_origin=defaults_origin,
    )


def _air(
    stated: dict[str, float],
    supplied: Mapping[str, float],
    *,
    fluid: str | None,
    pol: str,
    reference_length_m: float | None,
    defaults_origin: str | None,
) -> ResolvedCondition:
    """Resolve a condition in air: the atmosphere supplies what neither row nor setup pins."""
    superseded = (
        set(PINNED_KEYS)
        if "ALTFT" in stated or "dISA" in stated
        else {"RHOkgm3", "PPA"}
        if DENSITY_KEY in stated
        else set()
    )
    dropped_defaults = {
        key: value for key, value in supplied.items() if key not in stated and key in superseded
    }
    defaulted = {
        key: value for key, value in supplied.items() if key not in stated and key not in superseded
    }
    # The row wins key by key in the comprehension above: stated keys never
    # enter defaulted, so the two mappings are disjoint. Retain stated unchanged
    # in the record so resolution can be reproduced from the row and the file
    # named by origin; subsequent calculations use the merged mapping.
    effective = {**defaulted, **stated}

    given_velocity = [key for key in VELOCITY_KEYS if key in effective]
    if not given_velocity:
        raise FlightConditionError(
            f"the flight condition of POL {pol} determines no VELOCITY, so the flow "
            f"state is under-determined. State exactly one of "
            f"{' or '.join(VELOCITY_KEYS)}: MACH is dimensionless and is taken "
            f"against the speed of sound at the state's own temperature, TASmps is "
            f"true airspeed in metres per second."
        )
    if len(given_velocity) > 1:
        raise FlightConditionError(
            f"the flight condition of POL {pol} states both "
            f"{' and '.join(f'{key}:{effective[key]}' for key in given_velocity)}, and "
            "each fixes the velocity on its own, so the two together are a "
            "contradiction rather than more information. Preferring one silently "
            "would solve a condition nobody asked for; state one and delete the "
            "other."
        )
    _refuse_a_bad_reference_length(reference_length_m, pol)
    _refuse_signs(effective, given_velocity[0], pol)

    altitude_ft = effective.get("ALTFT", 0.0)
    delta_isa_c = effective.get("dISA", 0.0)
    # The floor speaks metres, because the model is defined in metres,
    # and the user wrote feet. Re-raise here rather than letting the
    # floor's message reach a matrix user unchanged: this is the layer
    # that still knows the POL and the unit the cell was written in, and
    # a release whose whole premise is that a unit must not be lost
    # cannot answer an ALTFT in metres and name no cell.
    altitude_m = feet_to_metres(altitude_ft)
    if not ISA.floor_altitude_m <= altitude_m <= ISA.ceiling_altitude_m:
        # Answered in FEET, because feet is what the cell says. The range
        # is stated in both units so the reader can check the conversion
        # rather than take it.
        # ROUNDED INWARD, both ends. A round-two review found this
        # printing -6562 ft and 65617 ft, which are -2000.1 m and
        # 20000.06 m: both OUTSIDE the model, so a reader who retyped the
        # bound the message gave them met the same refusal. A range in a
        # refusal is an instruction, and every value in it has to resolve.
        floor_ft = math.ceil(ISA.floor_altitude_m / METRES_PER_FOOT)
        ceiling_ft = math.floor(ISA.ceiling_altitude_m / METRES_PER_FOOT)
        raise AtmosphereError(
            f"the flight condition of POL {pol} states ALTFT:{altitude_ft:g}, "
            "which is outside the range this atmosphere models: "
            f"{floor_ft} ft to {ceiling_ft} ft "
            f"({ISA.floor_altitude_m:g} m to {ISA.ceiling_altitude_m:g} m). "
            "ISO 2533 continues above that ceiling with layers this package [REF-01] "
            "does not implement, and extrapolating past it would be wrong in a "
            "way you could not see."
        )
    try:
        atmosphere = isa(altitude_m, delta_isa_c=delta_isa_c)
    except AtmosphereError as refused:
        # Anything else the atmosphere refuses, most reachably a dISA
        # that drives the temperature to absolute zero. Named with the
        # cell that caused it and NOT with the altitude range, which is
        # not the cause here.
        raise AtmosphereError(
            f"the flight condition of POL {pol} states ALTFT:{altitude_ft:g} "
            f"with dISA:{delta_isa_c:g}, which the atmosphere refuses. "
            f"{refused}"
        ) from refused

    # THE PINS OVERRIDE THE ATMOSPHERE, field by field (FR-54, PFS-2030.02).
    # A pinned viscosity is what a Reynolds constraint solves the density
    # against; a pinned sonic velocity is what MACH is taken against; a
    # pinned density wins over the atmosphere, and beside REmi it is a
    # contradiction that is refused rather than silently ignored.
    pinned = tuple(key for key in PINNED_KEYS if key in effective)
    # ON THE ROW, and deliberately not on the merged mapping: this is the
    # contradiction of stating both, and a setup's density under a row's
    # Reynolds number is not that statement. The drop above is what makes
    # the distinction, and it makes this check unreachable for a default.
    if "RHOkgm3" in stated and DENSITY_KEY in stated:
        raise FlightConditionError(
            f"the flight condition of POL {pol} states both RHOkgm3:{stated['RHOkgm3']} "
            f"and {DENSITY_KEY}:{stated[DENSITY_KEY]}, and each fixes the density on its "
            "own: the first pins it and the second solves it. State one."
        )
    for key in pinned:
        if not math.isfinite(effective[key]) or effective[key] <= 0.0:
            raise FlightConditionError(
                f"the flight condition of POL {pol} pins {key}:{effective[key]:g}, and "
                f"{key} is a positive, finite quantity."
            )
    # THE STATE'S TEMPERATURE GOVERNS EVERYTHING DERIVED FROM IT (PFS-2081.23).
    # A TK pin is the temperature of the state, so the speed of sound and the
    # viscosity are those of the pinned temperature, exactly as a dISA moves
    # them; only their own pins replace them. Unpinned, these are the same
    # functions isa() calls on the same temperature, so the bits do not move.
    temperature = effective.get("TK", atmosphere.temperature_k)
    sonic_velocity = effective.get("ASMPS", speed_of_sound(temperature))
    viscosity = effective.get("MUPas", sutherland_viscosity(temperature))
    if "MACH" in effective:
        velocity = effective["MACH"] * sonic_velocity
    else:
        velocity = effective["TASmps"]
    mach = velocity / sonic_velocity

    reynolds, density, density_source, pressure = _density_and_pressure(
        effective,
        pol=pol,
        velocity=velocity,
        viscosity=viscosity,
        temperature=temperature,
        atmosphere_pressure_pa=atmosphere.pressure_pa,
        reference_length_m=reference_length_m,
    )

    return ResolvedCondition(
        fluid=fluid,
        velocity_m_per_s=velocity,
        density_kg_m3=density,
        temperature_k=temperature,
        viscosity_pa_s=viscosity,
        pressure_pa=pressure,
        sonic_velocity_m_per_s=sonic_velocity,
        heat_capacity_ratio=ISA.heat_capacity_ratio,
        mach=mach,
        altitude_ft=altitude_ft,
        delta_isa_c=delta_isa_c,
        density_source=density_source,
        reynolds=reynolds,
        reference_length_m=reference_length_m,
        stated=dict(stated),
        pinned=pinned,
        defaulted=defaulted,
        defaults_origin=defaults_origin,
        dropped_defaults=dropped_defaults,
    )
