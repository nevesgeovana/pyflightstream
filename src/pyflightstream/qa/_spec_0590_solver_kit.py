"""Build solver probe fixtures and read their saved boundary and coupling evidence."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from pyflightstream._textio import write_text
from pyflightstream.qa._spec_0400_gapbase import _AFTER, _BEFORE, _faces, _names
from pyflightstream.qa._spec_0400_gapkit import (
    _NODES,
    _WING,
    _windowless_python,
    _write_post,
    _write_standin,
)
from pyflightstream.qa._spec_0460_marking import (
    _POINTS,
    _geometry,
    _invoke,
    _section,
    _state,
    _tokens,
)
from pyflightstream.qa.geometry import wing_triangles
from pyflightstream.qa.probes import ProbeArtifacts, _read_log, file_effect
from pyflightstream.script import Script
from pyflightstream.script.helpers import initialize_solver

__all__: list[str] = []


def _cap_counts(path: Path) -> tuple[int, int] | None:
    """Read the box by boundary name, allowing a deleted rim to leave an empty slot."""
    mesh = _faces(path)
    names = _names(path)
    if mesh is None or mesh[1] is None or not names or len(names) != len(mesh[1]):
        return None
    counts = dict(zip(names, mesh[1], strict=True))
    if len(counts) != len(names) or set(counts) - {"Body", "Rim"} or "Body" not in counts:
        return None
    return counts["Body"], counts.get("Rim", 0)


def _remeshed(artifacts: ProbeArtifacts) -> bool | None:
    before = _cap_counts(artifacts.workdir / _BEFORE)
    after = _cap_counts(artifacts.workdir / _AFTER)
    if before != (10, 2) or after is None:
        return None
    body, rim = after
    return body == before[0] and rim > before[1]


def _select_control(script: Script, workdir: Path) -> None:
    """Reopen the base so the creation command cannot leave a live face selection."""
    path = workdir / "base.fsm"

    def create(inner: Script) -> None:
        _geometry(inner, workdir)
        inner.emit("CREATE_NEW_BASE_REGION", 2, "EMPIRICAL", 0.0)
        inner.emit("SAVEAS", path)

    _invoke(script, workdir, "create_base", create)
    script.emit("OPEN", path)
    script.declare_existing(boundaries=2)


def _delete_selection(script: Script, workdir: Path) -> None:
    """Run the geometry instrument in its own script after setup-phase selection."""
    _invoke(script, workdir, "delete_selection", lambda inner: inner.emit("DELETE_SELECTED_FACES"))
    script.emit("SAVEAS", workdir / "selected.fsm")


def _selected(artifacts: ProbeArtifacts) -> bool | None:
    before = _cap_counts(artifacts.workdir / _BEFORE)
    deleted = _cap_counts(artifacts.workdir / "selected.fsm")
    if before != (10, 2) or deleted is None:
        return None
    return deleted == (10, 0)


def _custom_profile(script: Script, workdir: Path) -> None:
    """Map a nonuniform speed in m/s to the four rim vertices in metres (GUI p.190)."""
    path = workdir / "inlet.csv"
    rows = [
        f"{x},{y},{z},{velocity}"
        for (x, y, z), velocity in zip(_POINTS[4:], (23.125, 25.375, 27.625, 29.875), strict=True)
    ]
    write_text(path, "\n".join(rows) + "\n", encoding="ascii")
    script.emit("SET_INLET_CUSTOM_PROFILE", 1, path)


def _wing_body(script: Script, workdir: Path) -> None:
    _geometry(script, workdir, wing_body=True)


def _wing_mark(point: tuple[float, float, float]) -> Callable[[ProbeArtifacts], bool | None]:
    """Require a new mark on the chosen spanwise edge of the diamond wing."""

    def check(artifacts: ProbeArtifacts) -> bool | None:
        before = _state(artifacts.workdir / _BEFORE)
        after = _state(artifacts.workdir / _AFTER)
        if before is None or after is None or before.names != ("Wing", "Body"):
            return None
        if before.edges or after.names != before.names or before.vertices != after.vertices:
            return None
        return any(midpoint == point for midpoint, _ in after.edges)

    return check


def _root_mark(artifacts: ProbeArtifacts) -> bool | None:
    """Read the saved node coordinates at the wing/body junction, independent of OBJ order."""
    before = _state(artifacts.workdir / _BEFORE)
    path = artifacts.workdir / _AFTER
    after = _state(path)
    if before is None or after is None or before.termination:
        return None
    if (
        before.names != ("Wing", "Body")
        or before.names != after.names
        or before.vertices != after.vertices
        or before.edges != after.edges
    ):
        return None
    if (2.0, 2.0, 0.0) not in {point for point, _ in before.edges}:
        return None
    if not after.termination:
        return False
    # _state checked the sized termination record at the end of MESH.
    rows = _section(path.read_text(encoding="utf-8"), "MESH")
    nodes = _tokens(rows[-3])
    return any(after.vertices[int(index) - 1] == (2.0, 1.0, 0.0) for index in nodes)


def _steady_coupling(script: Script, workdir: Path) -> None:
    """Adapt the gap probe's zero-displacement callback to one steady coupling step."""
    executable = _write_standin(workdir)
    script.emit("DELETE_AEROELASTIC_STRUCTURAL_NODES")
    script.emit("ASSIGN_AEROELASTIC_SURFACES", 1, [1])
    script.emit("ASSIGN_AEROELASTIC_COORDINATE_SYSTEMS", 1, [2])
    script.emit("IMPORT_AEROELASTIC_STRUCTURAL_NODES", 2, "DISABLE", workdir / _NODES)
    script.emit("SET_AEROELASTIC_WORKING_DIRECTORY", workdir)
    _write_post(script, workdir)
    script.emit(
        "SET_AEROELASTIC_STRUCTURAL_EXECUTION_COMMAND", f'"{_windowless_python()}" "{executable}"'
    )
    script.emit("SET_AEROELASTIC_ITERATIONS", 1)
    initialize_solver(script)
    script.emit(
        "NEW_SURFACE_SECTION_DISTRIBUTION",
        frame=2,
        plane="XZ",
        num_sections=8,
        plot_direction="1",
        include_symmetry="DISABLE",
        surfaces=-1,
    )


def _export_profile(script: Script, workdir: Path) -> None:
    """Use an upper-skin vertex of the same unit-chord STL at midspan, in metres."""
    points = wing_triangles(_WING).reshape(-1, 3)
    section = points[points[:, 1] == 0.0]
    x, y, z = section[section[:, 2].argmax()]
    script.emit(
        "EXPORT_BL_VELOCITY_PROFILE", 1, float(x), float(y), float(z), workdir / "profile.txt"
    )


def _profile_removed(artifacts: ProbeArtifacts) -> bool | None:
    """Require a created export and removal of its saved record back to the solved control."""
    clean = artifacts.workdir / "clean.fsm"
    if not clean.is_file() or not file_effect("profile.txt")(artifacts):
        return None
    baseline = _read_log(clean)
    before, after = artifacts.saved_before(), artifacts.saved_after()
    if not baseline or not before or not after or before == baseline:
        return None
    return after == baseline
