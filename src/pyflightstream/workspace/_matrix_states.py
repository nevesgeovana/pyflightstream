"""The flow-state phase of matrix resolution: each row's condition, and each point's.

A row states its condition in a cell, in the pins of its setup, or as a rotor
speed with an advance ratio, and a sweep may change it at every point.
:func:`_bind_states` resolves all of them against the bound reference and writes
the result into the row's update, after :func:`_validate_medium` has refused the
inputs that only air can take. The order of the phases stays in
:mod:`pyflightstream.workspace._matrix_phases`.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any, cast

from pyflightstream._errors import InputArtifactError, PyflightstreamWarning, warn
from pyflightstream.cases import (
    POINT_AXIS_KEYS,
    FluidState,
    PointState,
    SolverSettings,
    point_state_key,
)
from pyflightstream.cases.matrix import (
    ATTITUDE_KEYS,
    SWEEP_WORD,
    VELOCITY_KEYS,
    MatrixError,
    MatrixRow,
)
from pyflightstream.workspace._matrix_binding import _Binding, condition_defaults_origin
from pyflightstream.workspace.flight_condition import (
    pinned_state_mismatch,
    resolve_flight_condition,
)

#: The cell keys this module reaches for by name.
ADVANCE_RATIO_KEY = "ADVANCE_RATIO"
RPM_KEY = "RPM"


def _derives_its_velocity(row: MatrixRow) -> bool:
    """Say whether this row's velocity comes from its rotor speed and advance ratio."""
    if any(key in row.flight_condition for key in VELOCITY_KEYS):
        return False
    first = next(row.sweep.points(), {})
    return (
        _attitude_at(row, ADVANCE_RATIO_KEY, first) is not None
        and _attitude_at(row, RPM_KEY, first) is not None
    )


def _swept_condition_key(row: MatrixRow) -> str | None:
    """Return the FLIGHT_CONDITION key this row sweeps, or None for an attitude.

    The angles, the advance ratio and the rotor speed are ATTITUDE: they reach
    the solver as they are. Every other key of the cell is the flow itself, and
    the swept one is the key whose value each point carries.
    """
    key = POINT_AXIS_KEYS.get(row.sweep.type)
    return None if key in ATTITUDE_KEYS else key


def _attitude_at(row: MatrixRow, key: str, point: Mapping[str, float]) -> float | None:
    """Return one attitude value of this row at one point: the point's, else the row's."""
    axis = next((axis for axis, cell in POINT_AXIS_KEYS.items() if cell == key), None)
    if axis is not None and axis in point:
        return float(point[axis])
    stated = row.variables.get(key)
    if stated is None or str(stated).strip().casefold() == SWEEP_WORD.casefold():
        return None
    try:
        return float(str(stated))
    except ValueError:
        return None


def _derived_velocity(
    row: MatrixRow, point: Mapping[str, float], *, diameter_m: float | None
) -> float | None:
    """Return the velocity V = J x (RPM/60) x D this point states, or None.

    A rotor study states the speed and
    the advance ratio and no velocity at all: the three are one relation, and
    the velocity is the one the run needs. The magnitude of the speed is what
    enters it; the sign is the HAND of the rotation and turns no free stream
    around.

    THE RELATION IS THE PROPELLER ADVANCE RATIO, J = V / (n D) with n in
    revolutions per SECOND, which is why the rev/min are divided by sixty. The
    rotorcraft advance ratio, mu = V / (Omega R), is a different number for the
    same inputs: mu = J / pi, since Omega = 2 pi n and R = D / 2. It is
    not what this package reads, but is
    named here because the vocabulary of this package spans both.

    A cell stating a velocity as well is refused where the cell is read, so by
    the time this is asked there is nothing to disagree with.
    """
    if any(key in row.flight_condition for key in VELOCITY_KEYS):
        return None
    ratio = _attitude_at(row, ADVANCE_RATIO_KEY, point)
    rpm = _attitude_at(row, RPM_KEY, point)
    if ratio is None or rpm is None:
        return None
    if diameter_m is None:
        raise MatrixError(
            f"POL {row.pol}: FLIGHT_CONDITION states RPM and ADVANCE_RATIO and no "
            "velocity, so the velocity is V = J x (RPM/60) x D and D is the diameter "
            "of the rotor the clock follows. This row names no CLOCK_MOTION rotor "
            "whose diameter can be read: write 'CLOCK_MOTION: <alias>' in "
            "VAR_NAMES_VALUES naming a rotor of this row's REF, and give that rotor a "
            "diameter_m in the reference artifact."
        )
    return ratio * (abs(rpm) / 60.0) * diameter_m


def _clock_rotor_diameter(row: MatrixRow, reference: Any) -> float | None:
    """Return the diameter of the rotor this row's CLOCK_MOTION names.

    THE CLOCK'S ROTOR AND NO OTHER: a configuration may
    carry several rotors of different diameters, and the one the row is about
    is the one whose clock it runs on. A row naming none has no answer here and
    the caller refuses by name rather than reaching for the reference's own
    single diameter, which would be a different rotor stated somewhere else.
    """
    alias = str(row.variables.get("CLOCK_MOTION") or "").strip()
    if not alias:
        return None
    for name, block in reference.rotors.items():
        if name.casefold() == alias.casefold():
            return block.diameter_m
    return None


def _stated_at(
    row: MatrixRow, point: Mapping[str, float], *, diameter_m: float | None = None
) -> dict[str, float]:
    """Return the condition this row states AT one point of its sweep.

    The row's cell with the swept key put back at this point's value, and the
    velocity the point's advance ratio and rotor speed work out to where the
    cell states no velocity of its own.
    """
    key = _swept_condition_key(row)
    stated = dict(row.flight_condition)
    if key is not None and row.sweep.type in point:
        stated[key] = float(point[row.sweep.type])
    velocity = _derived_velocity(row, point, diameter_m=diameter_m)
    if velocity is not None:
        stated["TASmps"] = velocity
    return stated


def _states_per_point(
    row: MatrixRow,
    *,
    reference_length_m: float | None,
    defaults: Mapping[str, float] | None,
    defaults_origin: str | None,
    diameter_m: float | None = None,
    fluid: str | None = None,
    build: str = "",
) -> dict[str, PointState]:
    """Resolve the flow state of every point of a row whose points differ in it.

    Empty for every row whose points share one state, which is every sweep of
    an attitude: carrying a copy of that one state per point would put the same
    numbers in the manifest as many times as the row has points. A row that
    sweeps a flow variable is one case; so is a row whose velocity is derived
    from a swept rotor speed or a swept advance ratio, which is why this asks
    what the points STATE rather than which axis carries the word.
    """
    points = list(row.sweep.points())
    stated_per_point = [_stated_at(row, point, diameter_m=diameter_m) for point in points]
    if len(points) < 2 or all(stated == stated_per_point[0] for stated in stated_per_point):
        return {}
    states: dict[str, PointState] = {}
    mismatches: list[str | None] = []
    for point, stated in zip(points, stated_per_point, strict=True):
        resolved = resolve_flight_condition(
            stated,
            pol=row.pol,
            reference_length_m=reference_length_m,
            defaults=defaults,
            defaults_origin=defaults_origin,
            fluid=fluid,
            build=build,
        )
        mismatches.append(pinned_state_mismatch(resolved, pol=row.pol))
        states[point_state_key(point)] = PointState(
            mach=resolved.mach,
            velocity=resolved.velocity_m_per_s,
            reynolds=resolved.reynolds,
            fluid=FluidState(
                velocity_m_per_s=resolved.velocity_m_per_s,
                density_kg_m3=resolved.density_kg_m3,
                pressure_pa=resolved.pressure_pa,
                temperature_k=resolved.temperature_k,
                viscosity_pa_s=resolved.viscosity_pa_s,
                sonic_velocity_m_per_s=resolved.sonic_velocity_m_per_s,
                heat_capacity_ratio=resolved.heat_capacity_ratio,
                source=resolved.density_source,
                fluid_name=fluid,
                emit_properties=fluid in (None, "AIR") or bool(resolved.pinned),
                reference_length_m=resolved.reference_length_m,
            ),
            flight_condition=stated,
            flight_condition_defaults=dict(resolved.defaulted),
            flight_condition_defaults_from=(
                (resolved.defaults_origin or "") if resolved.defaulted else ""
            ),
        )
    _warn_pinned_states(mismatches)
    return states


def _warn_pinned_states(mismatches: Iterable[str | None]) -> None:
    """Warn each distinct pinned-state mismatch once; refuse nothing."""
    for message in dict.fromkeys(message for message in mismatches if message):
        warn(message, PyflightstreamWarning, stacklevel=2)


def _validate_medium(binding: _Binding, row: MatrixRow, update: dict[str, object]) -> None:
    """Refuse air-only inputs before resolving a water sweep."""
    solver = cast(SolverSettings, update["solver"])
    fluid = solver.fluid
    if fluid is None or fluid == "AIR":
        return
    where = f"POL {row.pol} states fluid = {fluid}"
    if binding.solvers[row.set_code].fluid is None and binding.setup_pins[row.set_code]:
        keys = ", ".join(binding.setup_pins[row.set_code])
        raise InputArtifactError(
            f"{where} over air pins {keys}. Set fluid in the setup or remove the pins."
        )
    for key in ("solver_model", "legacy_solver_model"):
        model = getattr(solver, key)
        if model and model.upper() != "INCOMPRESSIBLE":
            raise InputArtifactError(f"{where}. Set {key} to INCOMPRESSIBLE.")
    if solver.freestream_input != "velocity" or solver.reference_mach is not None:
        raise InputArtifactError(
            f"{where}. Set freestream_input to velocity, remove reference_mach and state TASmps."
        )
    pproc = binding.pprocs.get(row.pproc_code)
    if (pproc is not None and pproc.noise is not None) or update.get("acoustic_observers_file"):
        raise InputArtifactError(f"{where}. Remove noise products or select AIR for noise.")
    if update.get("fsi") or update.get("fsi_external"):
        raise InputArtifactError(f"{where}. Select AIR for FSI or remove the coupling.")


def _bind_states(
    binding: _Binding, row: MatrixRow, update: dict[str, object], version: str
) -> None:
    """Resolve the row and each swept point against the bound reference length."""
    reference = binding.references[row.ref_code]
    # PFS-2027.02 and .04. THE POSITION IS LOAD-BEARING and it is not
    # a comment asking for an ordering: the reference is bound at the
    # top of this loop body and reaches the case only through the
    # `model_copy` below, so `case.reference` is still None here. The
    # resolver therefore takes the length from the LOCAL binding, and
    # a resolver moved above that binding would silently resolve
    # every Reynolds constraint against no length at all -- which is
    # the failure `.04` exists to prevent, and which
    # `tests/tier1_offline/test_flight_condition_resolution.py` fails on rather
    # than describing.
    fluid = cast(SolverSettings, update["solver"]).fluid
    if fluid is not None or row.flight_condition or _derives_its_velocity(row):
        # A SWEPT FLOW VARIABLE IS RESOLVED PER POINT. The row's
        # own cell holds every value but the swept one, so on such a row
        # the row-level state is the FIRST point's and each point's own
        # rides on `point_states`. Resolving once would emit the first
        # point's Mach number, density and velocity at every point of the
        # sweep, which is the whole of what a Mach sweep must not do.
        diameter_m = _clock_rotor_diameter(row, reference)
        update["point_states"] = _states_per_point(
            row,
            reference_length_m=reference.chord_m,
            defaults=binding.setup_pins[row.set_code],
            defaults_origin=condition_defaults_origin(row.set_code),
            diameter_m=diameter_m,
            fluid=fluid,
            build=version,
        )
        resolved = resolve_flight_condition(
            _stated_at(row, next(row.sweep.points(), {}), diameter_m=diameter_m),
            fluid=fluid,
            build=version,
            pol=row.pol,
            reference_length_m=reference.chord_m,
            # PFS-2030.08: the fluid constants of the campaign live in
            # the setup the row names, and the row states what varies.
            # The origin travels as WORDS because the resolver never
            # reaches an artifact and its refusals have to name the
            # file the reader must open.
            defaults=binding.setup_pins[row.set_code],
            defaults_origin=condition_defaults_origin(row.set_code),
        )
        binding.conditions[row.pol] = resolved
        # Warn once per row when a fully pinned state disagrees with p = rho R T;
        # a swept row is warned per point above.
        if not update["point_states"]:
            _warn_pinned_states([pinned_state_mismatch(resolved, pol=row.pol)])
        # The three the case already has fields for. The rest of the
        # state -- density, temperature, viscosity, the length it was
        # measured against and WHICH branch produced the density --
        # rides on `binding.conditions` rather than being flattened onto the
        # case, because the run record is what has to carry it and a
        # case is not a record.
        # WHICH PINS CAME FROM THE SETUP, carried onto the case so the
        # run record can say. Without it a row that states four fewer
        # keys because its setup states them would record a resolution
        # nothing in the record explains, and PFS-2027.05 asks the
        # record to be recomputable rather than trusted.
        update["flight_condition_defaults"] = dict(resolved.defaulted)
        # AND WHERE THEY CAME FROM. Two reviews found the origin dying
        # at this boundary while its own docstring claimed a record
        # role: the record carried four numbers and could not name the
        # file that supplied them, which is one hop short of the
        # recomputability PFS-2027.05 asks for.
        update["flight_condition_defaults_from"] = (
            resolved.defaults_origin if resolved.defaulted else ""
        )
        update["mach"] = resolved.mach
        update["velocity"] = resolved.velocity_m_per_s
        update["reynolds"] = resolved.reynolds
        # The whole resolved state, so a BUILDER can emit it. The
        # resolver lives here and a builder cannot import this layer,
        # so the value travels rather than the computation
        # (PFS-2025.02.05, PFS-2027.05).
        update["fluid"] = FluidState(
            velocity_m_per_s=resolved.velocity_m_per_s,
            density_kg_m3=resolved.density_kg_m3,
            pressure_pa=resolved.pressure_pa,
            temperature_k=resolved.temperature_k,
            viscosity_pa_s=resolved.viscosity_pa_s,
            sonic_velocity_m_per_s=resolved.sonic_velocity_m_per_s,
            heat_capacity_ratio=resolved.heat_capacity_ratio,
            source=resolved.density_source,
            fluid_name=fluid,
            emit_properties=fluid in (None, "AIR") or bool(resolved.pinned),
            reference_length_m=resolved.reference_length_m,
        )
