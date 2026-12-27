"""Emit the inlet and outlet commands shared by mesh marking and case setup."""

from __future__ import annotations

from hashlib import sha256
from pathlib import Path, PurePath

from pyflightstream.cases import CampaignConfigError, PortBoundary, SimCase
from pyflightstream.script import Script

from ._rows import _from_metres
from ._vocabulary import SIMULATION_SUFFIX

__all__ = ["emit_port"]


def _park_the_inlet_profile(
    case: SimCase, script: Script, port: PortBoundary, port_index: int, name: str
) -> str:
    """Read a port's inlet profile, verify it and park it; return the parked file name."""
    if name != "inlets":
        raise CampaignConfigError("an outlet profile has no documented native command")
    profile = Path(str(port.profile))
    try:
        payload = profile.read_bytes()
    except OSError as error:
        raise CampaignConfigError(
            f"case {case.sim_id!r}: the inlet profile {profile} of port "
            f"{port.boundary!r} cannot be read ({error.strerror or error}); "
            "restore the file the matrix row names, or drop the profile."
        ) from error
    digest = sha256(payload).hexdigest()
    if port.profile_sha256 and digest != port.profile_sha256:
        raise CampaignConfigError(f"inlet profile changed after binding: {profile}")
    if not payload:
        raise CampaignConfigError(f"inlet profile is empty: {profile}")
    profile_name = f"pfs_inlet_{port_index}_{digest[:16]}.txt"
    script.park_input_file(profile_name, payload)
    return profile_name


def emit_port(
    case: SimCase | None, script: Script, port: PortBoundary, index: int, boundary: int
) -> None:
    """Create one selected port, then remesh and attach its staged profile in native order.

    Parameters
    ----------
    case : SimCase or None
        Matrix case for setup, or None when marking an imported mesh in metres.
    script : Script
        Script receiving the commands and any staged inlet profile.
    port : PortBoundary
        Bound inlet or outlet with its signed velocity.
    index : int
        One-based port index for remeshing and profile selection.
    boundary : int
        One-based boundary index after merges.
    """
    name = "inlets" if port.kind == "inlet" else "outlets"
    command = "CREATE_NEW_INLET" if port.kind == "inlet" else "CREATE_NEW_OUTLET"
    profile = (
        _park_the_inlet_profile(case, script, port, index, name)
        if case is not None and port.profile is not None
        else None
    )
    script.emit(command, boundary, port.velocity)
    # The mesh saved by mark-boundaries survives port replacement.
    saved = case and case.geometry and PurePath(case.geometry).suffix.lower() == SIMULATION_SUFFIX
    if port.remesh is not None and not saved:
        mesh = port.remesh
        # The marking pass sets metres immediately after import.
        unit_scale = 1.0 if case is None else _from_metres(case, script, f"{name} remesh radius")
        script.emit(
            "REMESH_INLET" if name == "inlets" else "REMESH_OUTLET",
            index,
            inner_radius=mesh.inner_radius_m * unit_scale,
            elements=mesh.radial_faces,
            growth_scheme="1" if mesh.growth_scheme == "successive" else "2",
            growth_rate=mesh.growth_rate,
        )
    if profile is not None:
        script.emit("SET_INLET_CUSTOM_PROFILE", index, profile)
