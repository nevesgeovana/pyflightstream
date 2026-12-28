"""The refusals of a coupled row that do not depend on how it is wired.

``check_continuation_route`` refuses a coupled continuation on every build and
morphing route that is not in the accepted set. The set is empty, because the
solver loses the coupling when it reopens the saved run (RPT-085). The workspace
adapter and the run layer both ask it.
``_refuse_a_frame_other_than_the_reference`` checks the frame a cut is made in,
for the built-in routes and for the external structural program.
``_check_output_attachment`` holds back products that would have to follow the
deformed surface.
"""

from __future__ import annotations

from collections.abc import Sequence

from pyflightstream._errors import PyflightstreamWarning, warn
from pyflightstream.cases import CampaignConfigError, SimCase
from pyflightstream.script import Script

#: How far a cut frame's axes may stray from the reference's and still be read
#: as the reference's, and how far its origin may sit off the wing's origin
#: along the span (FSI-G). Both are round-off, never a tolerance of geometry.
_AXES_TOLERANCE = 1.0e-12
_ORIGIN_TOLERANCE_M = 1.0e-9


# No pair works: the solver loses the coupling when it reopens the saved run (RPT-085).
_MEASURED_CONTINUATIONS: frozenset[tuple[str, str]] = frozenset()


def check_continuation_route(build: str, route: str, *, licensed_probe: bool = False) -> None:
    """Reserve the unmeasured route for the licensed comparison harness."""
    if not licensed_probe and (build, route) not in _MEASURED_CONTINUATIONS:
        raise CampaignConfigError(
            f"Coupled continuation is refused on {build} with {route}: when FlightStream reopens "
            "a coupled simulation it loses the coupling data. Measured on 26.127 and 27.060: with "
            "a Direct route the mesh points become zero and the run aborts; with RBF the run "
            "marches but the structure receives no load. Remove RESTART and run from the start."
        )


def _refuse_a_frame_other_than_the_reference(
    case: SimCase, script: Script, frame: int, *, what: str, origin: Sequence[float]
) -> None:
    """Refuse a cut frame whose axes are not the reference's or whose origin is not ``origin``."""
    placement = script.frame_placements.get(frame)
    identity = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))
    if (
        placement is None
        or placement.origin is None
        or placement.axes is None
        or any(
            abs(float(a) - b) > _AXES_TOLERANCE
            for axis, unit in zip(placement.axes, identity, strict=True)
            for a, b in zip(axis, unit, strict=True)
        )
        or any(
            abs(float(a) - float(b)) > _ORIGIN_TOLERANCE_M
            for a, b in zip(placement.origin, origin, strict=True)
        )
    ):
        if case.fsi_external is not None:
            raise CampaignConfigError(
                f"case {case.sim_id!r}: {what} in frame {frame} must use the reference axes "
                f"at {tuple(origin)} m so the vertex forces align with the OBJ mesh. "
                "Set the row's moment reference point to (0.0, 0.0, 0.0) m and cut the sections "
                "in MRP. If you need an offset moment reference point, use a structural node file."
            )
        raise CampaignConfigError(
            f"case {case.sim_id!r}: {what} are cut in frame {frame}, which is not known to be "
            f"placed with the reference axes at {tuple(origin)} m. The scripted import stores "
            "the structural nodes in the reference frame (FSI-1), so the frame the blade is "
            "linked to must coincide with it for the nodes and the loads to describe one blade."
        )


def _check_output_attachment(case: SimCase) -> None:
    """Refuse unmeasured material attachment and warn about fixed surface taps."""
    if case.pproc is None:
        return

    def inspect(value: object, location: str) -> None:
        if isinstance(value, dict):
            if value.get("attach") == "body":
                raise CampaignConfigError(
                    f"{location}: attach='body' on an FSI row requires measured moving "
                    "station frames; use attach='space' until the licensed frame probes pass."
                )
            for name, child in value.items():
                inspect(child, f"{location}.{name}")
        elif isinstance(value, list):
            for index, child in enumerate(value):
                inspect(child, f"{location}[{index}]")

    inspect(case.pproc.model_dump(), "pproc")
    if case.pproc.surface_probes:
        warn(
            "Surface taps on an FSI row remain at their declared spatial locations; "
            "they do not follow material points as the surface deforms.",
            PyflightstreamWarning,
            stacklevel=2,
        )
