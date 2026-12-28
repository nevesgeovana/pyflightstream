"""Geometry command probes for the 0.59.0 catalog.

Pipeline role: registers self-contained geometry evidence instruments.
"""

from collections.abc import Callable
from math import cos, sin, tau
from pathlib import Path

import numpy as np

from pyflightstream._textio import write_text
from pyflightstream.qa._spec_0400_gapbase import _ccs_sections, _names, _obj
from pyflightstream.qa._spec_0400_gapkit import (
    _ROOT_3D,
    _SECTION_TXT,
    _TIP_3D,
    _cad_session_ccs,
    _export,
    _export_ccs,
    _iges_import,
    _import_box,
    _import_wing,
    _save,
    _wing_file,
    iges_two_sheets_text,
)
from pyflightstream.qa._spec_0590_solver_kit import _saved_field
from pyflightstream.qa._spec_kit import _emit, _emit_full, _named_frame, _seq, _spec
from pyflightstream.qa.geometry import write_stl
from pyflightstream.qa.probes import ProbeArtifacts, fsm_changed, fsm_gained
from pyflightstream.script import Script

__all__: list[str] = []

for _command, _target, _prelude in (
    ("DELETE_COORDINATE_SYSTEM", _emit("DELETE_COORDINATE_SYSTEM", 2), _named_frame("PYFS_FRAME")),
    (
        "DUPLICATE_COORDINATE_SYSTEM",
        _emit("DUPLICATE_COORDINATE_SYSTEM", 2),
        _named_frame("PYFS_FRAME"),
    ),
    (
        "MIRROR_COORDINATE_SYSTEM",
        _emit("MIRROR_COORDINATE_SYSTEM", 2, "YZ"),
        _named_frame("PYFS_FRAME"),
    ),
    (
        "NORMALIZE_COORDINATE_SYSTEM",
        _emit("NORMALIZE_COORDINATE_SYSTEM", 2),
        _seq(
            _named_frame("PYFS_FRAME"),
            _emit("SET_COORDINATE_SYSTEM_AXIS", 2, "X", 0.28, 0.96, 0.0, "FALSE"),
        ),
    ),
    (
        "ROTATE_COORDINATE_SYSTEM",
        _emit("ROTATE_COORDINATE_SYSTEM", frame=2, rotation_frame=1, rotation_axis="Z", angle=37.0),
        _named_frame("PYFS_FRAME"),
    ),
):
    _spec(
        command=_command,
        build_target=_target,
        prelude=_prelude,
        save_state=True,
        assert_effect=fsm_changed(strict=False),
        effect_note="the saved state changes; the affected frame fields are not read back",
    )

_spec(
    command="SET_COORDINATE_SYSTEM_NAME",
    build_target=_emit("SET_COORDINATE_SYSTEM_NAME", 2, "PYFS_RENAMED_FRAME"),
    prelude=_emit("CREATE_NEW_COORDINATE_SYSTEM"),
    save_state=True,
    assert_effect=fsm_gained("PYFS_RENAMED_FRAME", strict=False),
    effect_note="the renamed frame's distinctive name appears in the changed saved state",
)


def _origin(rows: list[str]) -> tuple[float, ...]:
    index = rows.index("User frame")
    return tuple(map(float, rows[index + 2].split(",")))


_spec(
    command="TRANSLATE_COORDINATE_SYSTEM",
    build_target=_emit("TRANSLATE_COORDINATE_SYSTEM", 2, 0.5511, 0.1, 0.2, "METER"),
    prelude=_emit("CREATE_NEW_COORDINATE_SYSTEM"),
    save_state=True,
    assert_effect=_saved_field("GLOBAL", _origin, (1.0, 0.0, 0.0), (1.5511, 0.1, 0.2)),
    effect_note="the user frame origin moves from (1,0,0) to (1.5511,0.1,0.2) m",
)


def _import_mesh(script: Script, workdir: Path) -> None:
    path = _wing_file(workdir, name="PYFS_IMPORT_WING")
    script.emit("IMPORT", "METER", "STL", path, clear=True)


_spec(
    command="IMPORT",
    prelude=_emit("NEW_SIMULATION"),
    build_target=_import_mesh,
    save_state=True,
    assert_effect=fsm_gained("PYFS_IMPORT_WING", strict=False),
    effect_note="the imported synthetic wing name appears in the changed saved state",
)


def _curve_coordinate_gained(artifacts: ProbeArtifacts) -> bool | None:
    before = _ccs_sections(artifacts.workdir / "reference.ccs")
    after = _ccs_sections(artifacts.workdir / "curve.ccs")
    if not before or not after or not all(before) or not all(after):
        return None
    before_points = {point for section in before for point in section}
    after_points = {point for section in after for point in section}
    return any(abs(point[0] - 4.25) < 1e-6 for point in after_points - before_points)


for _command, _args in (
    ("CAD_CREATE_CURVE_POINT", (4.25, 0.0, 0.0)),
    ("CAD_CREATE_CURVE_LINE", (4.25, 0.0, 0.0, 5.25, 0.0, 0.0)),
    ("CAD_CREATE_CURVE_ARC", (4.25, 0.0, 0.0, 4.25, 1.0, 0.0, 5.25, 0.0, 0.0)),
):
    _spec(
        command=_command,
        prelude=_seq(_cad_session_ccs(_SECTION_TXT), _export_ccs("reference.ccs")),
        build_target=_emit(_command, *_args),
        epilogue=_seq(_emit("CAD_CREATE_CURVE_SELECT", -1), _export_ccs("curve.ccs")),
        assert_effect=_curve_coordinate_gained,
        effect_note="the exported curves gain a point at the distinctive x coordinate 4.25",
        timeout_s=30.0,
    )


def _one_curve_after(artifacts: ProbeArtifacts) -> bool | None:
    before = _ccs_sections(artifacts.workdir / "reference.ccs")
    after = _ccs_sections(artifacts.workdir / "curve.ccs")
    if not before or not after or not all(before) or not all(after):
        return None
    return len(before) == 2 and len(after) == 1


_two_sections = _seq(_cad_session_ccs(_ROOT_3D, _TIP_3D), _export_ccs("reference.ccs"))
_export_curves = _seq(_emit("CAD_CREATE_CURVE_SELECT", -1), _export_ccs("curve.ccs"))


def _only_curve_at_y(expected: float) -> Callable[[ProbeArtifacts], bool | None]:
    def check(artifacts: ProbeArtifacts) -> bool | None:
        before = _ccs_sections(artifacts.workdir / "reference.ccs")
        after = _ccs_sections(artifacts.workdir / "curve.ccs")
        if not before or not after or not all(before) or not all(after):
            return None
        return (
            len(before) == 2
            and len(after) == 1
            and all(abs(point[1] - expected) < 1e-6 for point in after[0])
        )

    return check


for _command in ("CAD_CREATE_CURVE_DELETE_SELECTED", "CAD_CREATE_CURVE_DELETE_UNSELECTED"):
    _spec(
        command=_command,
        prelude=_seq(_two_sections, _emit("CAD_CREATE_CURVE_UNSELECT", 2)),
        build_target=_emit(_command),
        epilogue=_export_curves,
        assert_effect=_only_curve_at_y(2.0 if _command.endswith("_SELECTED") else 0.0),
        effect_note="only the intended root or tip curve remains in the export",
        timeout_s=30.0,
    )

_spec(
    command="CAD_CREATE_CURVE_DELETE_ALL",
    prelude=_two_sections,
    build_target=_emit("CAD_CREATE_CURVE_DELETE_ALL"),
    epilogue=_seq(_emit("CAD_CREATE_CURVE_LINE", 7.0, 0.0, 0.0, 8.0, 0.0, 0.0), _export_curves),
    assert_effect=_one_curve_after,
    effect_note="only the control curve added after deletion remains in the export",
    timeout_s=30.0,
)

_spec(
    command="CAD_CREATE_CONNECT_CURVES",
    prelude=_seq(
        _emit("NEW_SIMULATION"),
        _emit("CAD_CREATE_INITIALIZE"),
        _emit("CAD_CREATE_CURVE_LINE", 0.0, 0.0, 0.0, 1.0, 0.0, 0.0),
        _emit("CAD_CREATE_CURVE_LINE", 1.0, 0.0, 0.0, 2.0, 0.0, 0.0),
        _emit("CAD_CREATE_CURVE_SELECT", -1),
        _export_ccs("reference.ccs"),
    ),
    build_target=_emit("CAD_CREATE_CONNECT_CURVES"),
    epilogue=_export_curves,
    assert_effect=_one_curve_after,
    effect_note="two connected curves become one exported curve",
    timeout_s=30.0,
)


def _rotated_sheet(artifacts: ProbeArtifacts) -> bool | None:
    mesh = _obj(artifacts.workdir / "rotated.obj")
    if mesh is None or not mesh[0] or not mesh[1]:
        return None
    return min(point[0] for point in mesh[0]) < -0.9


_spec(
    command="CAD_BODY_ROTATE",
    prelude=_iges_import,
    build_target=_emit("CAD_BODY_ROTATE", 1, "Z", 90.0),
    epilogue=_seq(_emit("CONVERT_CAD_TO_MESH", 1), _export(1, "rotated.obj")),
    assert_effect=_rotated_sheet,
    effect_note="the converted sheet extends to x = -1 after a 90 degree rotation",
    timeout_s=30.0,
)


def _section_coordinate_gained(artifacts: ProbeArtifacts) -> bool | None:
    before = _ccs_sections(artifacts.workdir / "reference.ccs")
    after = _ccs_sections(artifacts.workdir / "curve.ccs")
    if not before or not after or not all(before) or not all(after):
        return None
    old = {point for section in before for point in section}
    new = {point for section in after for point in section}
    return any(abs(point[0] - 0.37) < 1e-6 for point in new - old)


_spec(
    command="CAD_CREATE_CROSS_SECTION",
    prelude=_seq(
        _import_box(hole=False, degenerate=False),
        _emit("CAD_CREATE_INITIALIZE"),
        _emit("CAD_CREATE_CURVE_LINE", 2.0, 0.0, 0.0, 3.0, 0.0, 0.0),
        _emit("CAD_CREATE_CURVE_SELECT", -1),
        _export_ccs("reference.ccs"),
    ),
    build_target=_emit_full(
        "CAD_CREATE_CROSS_SECTION", 1, "YZ", 0.37, 1, 0, tail=(("cad_mesh", "MESH"),)
    ),
    epilogue=_export_curves,
    assert_effect=_section_coordinate_gained,
    effect_note="the cut adds exported points at x = 0.37",
    timeout_s=30.0,
)


def _cad_target(script: Script, workdir: Path) -> None:
    path = workdir / "two_sheets.igs"
    write_text(path, iges_two_sheets_text())
    script.emit("IMPORT_CAD", "MEDIUM", "TRUE", 20, path)


def _add_control_wing(script: Script, workdir: Path) -> None:
    script.emit("IMPORT", "METER", "STL", _wing_file(workdir, name="PYFS_CONTROL"), clear=False)


def _boundary_added(artifacts: ProbeArtifacts) -> bool | None:
    before = _names(artifacts.workdir / "reference.fsm")
    after = _names(artifacts.workdir / "converted.fsm")
    if before is None or after is None:
        return None
    return len(after) > len(before)


_spec(
    command="IMPORT_CAD",
    prelude=_seq(_import_wing("PYFS_CONTROL"), _save("reference.fsm")),
    build_target=_cad_target,
    epilogue=_seq(_emit("CONVERT_CAD_TO_MESH", -1), _save("converted.fsm")),
    assert_effect=_boundary_added,
    effect_note="converting the imported CAD adds a boundary to the control wing",
    timeout_s=30.0,
)

_spec(
    command="CONVERT_CAD_TO_MESH",
    prelude=_seq(_iges_import, _add_control_wing, _save("reference.fsm")),
    build_target=_emit("CONVERT_CAD_TO_MESH", -1),
    epilogue=_save("converted.fsm"),
    assert_effect=_boundary_added,
    effect_note="the converted CAD adds a boundary to the control wing",
    timeout_s=30.0,
)


def _projected_point(artifacts: ProbeArtifacts) -> bool | None:
    before = _ccs_sections(artifacts.workdir / "reference.ccs")
    after = _ccs_sections(artifacts.workdir / "curve.ccs")
    if not before or not after or not all(before) or not all(after):
        return None
    old = {point for section in before for point in section}
    new = {point for section in after for point in section}
    return any(
        abs(point[0] - 1.0) < 1e-6 and abs(point[1]) < 1e-6 and abs(point[2]) < 1e-6
        for point in new - old
    )


_projection_input = _seq(
    _emit("NEW_SIMULATION"),
    _emit("CAD_CREATE_INITIALIZE"),
    _emit("CAD_CREATE_CURVE_LINE", 0.0, 0.0, 0.75, 1.0, 0.0, 0.75),
    _emit("CAD_CREATE_CURVE_LINE", 0.0, 0.0, 0.75, 0.0, 0.0, 0.0),
    _emit("CAD_CREATE_CURVE_SELECT", -1),
    _export_ccs("reference.ccs"),
)
for _command, _project_args in (
    ("CAD_CREATE_PROJECT_CURVE", (1, 1, "XY", 0.0, 0.0, -1.0, "RETAIN")),
    ("CAD_CREATE_PROJECT_MULTI_CURVE", (1, 2, 1, "XY", "RETAIN")),
):
    _spec(
        command=_command,
        prelude=_projection_input,
        build_target=_emit(_command, *_project_args),
        epilogue=_export_curves,
        assert_effect=_projected_point,
        effect_note="the exported curves gain the projected point at (1, 0, 0)",
        timeout_s=30.0,
    )


def _median_replaced(artifacts: ProbeArtifacts) -> bool | None:
    """Require one closed symmetric foil to become an open chordwise median."""
    before = _ccs_sections(artifacts.workdir / "reference.ccs")
    after = _ccs_sections(artifacts.workdir / "curve.ccs")
    if not before or not after or not all(before) or not all(after):
        return None
    if len(before) != 1 or len(after) != 1 or any(len(p) != 3 for p in before[0] + after[0]):
        return False
    if before == after:
        return False
    foil, median = before[0], after[0]
    if foil[0] != foil[-1] or max(p[2] for p in foil) < 0.05 or min(p[2] for p in foil) > -0.05:
        return None
    return (
        len(median) >= 3
        and abs(median[0][0] - median[-1][0]) > 0.99
        and all(abs(y) < 1e-6 and abs(z) < 0.005 for _, y, z in median)
    )


def _spindle(script: Script, workdir: Path) -> None:
    """Give concentric cuts an open bore and a closed wall around the X axis."""

    def point(x: float, radius: float, j: int) -> tuple[float, float, float]:
        angle = tau * (j % 32) / 32
        return x, radius * cos(angle), radius * sin(angle)

    # A solid cylinder offers only one radius along its barrel. This hollow
    # duct has a finite range of radii with an upstream and downstream rim.
    wall = ((-1.0, 0.3), (1.0, 0.3), (1.0, 1.0), (-1.0, 1.0), (-1.0, 0.3))
    triangles = []
    for first, last in zip(wall[:-1], wall[1:], strict=True):
        for j in range(32):
            a, b = point(*first, j), point(*first, j + 1)
            c, d = point(*last, j), point(*last, j + 1)
            triangles.extend([(a, b, c), (b, d, c)])
    path = write_stl(np.asarray(triangles), workdir / "spindle.stl", name="Spindle")
    script.emit("NEW_SIMULATION")
    script.emit("IMPORT", "METER", "STL", path, clear=True)


def _curve_count_increased(artifacts: ProbeArtifacts) -> bool | None:
    before = _ccs_sections(artifacts.workdir / "reference.ccs")
    after = _ccs_sections(artifacts.workdir / "curve.ccs")
    if not before or not after or not all(before) or not all(after):
        return None
    if before == after:
        # A line alone demonstrates line export only. Require the same mesh
        # to yield planar cuts before calling an empty annular result a failure.
        control = _ccs_sections(artifacts.workdir / "planar.ccs")
        if len(control) < 2 or not all(len(section) >= 3 for section in control):
            return None
        return False
    return (
        len(before) == 1
        and len(after) == 4
        and after.count(before[0]) == 1
        and len({tuple(curve) for curve in after}) == 4
        and all(
            len(curve) > 2 and all(abs(x) <= 1.001 and y * y + z * z <= 1.001 for x, y, z in curve)
            for curve in after
            if curve != before[0]
        )
    )


_spec(
    command="CAD_CREATE_SELF_MEDIAN_FROM_CURVES",
    prelude=_seq(_cad_session_ccs(_SECTION_TXT), _export_ccs("reference.ccs")),
    build_target=_emit("CAD_CREATE_SELF_MEDIAN_FROM_CURVES"),
    epilogue=_export_curves,
    assert_effect=_median_replaced,
    effect_note="one closed foil becomes one open median within 5 mm of the chord",
    timeout_s=30.0,
)

_spec(
    command="CAD_CREATE_AUTO_ANNULAR_CROSS_SECTIONS",
    preconditions=("CAD_CREATE_AUTO_CROSS_SECTIONS",),
    prelude=_seq(
        _spindle,
        _emit("CAD_CREATE_INITIALIZE"),
        _emit("CAD_CREATE_AUTO_CROSS_SECTIONS", 1, "X", 3, 1, "1", 1.0, "NONE", "MESH"),
        _emit("CAD_CREATE_CURVE_SELECT", -1),
        _export_ccs("planar.ccs"),
        _emit("CAD_CREATE_CURVE_DELETE_ALL"),
        _emit("CAD_CREATE_CURVE_LINE", 2.0, 0.0, 0.0, 3.0, 0.0, 0.0),
        _emit("CAD_CREATE_CURVE_SELECT", -1),
        _export_ccs("reference.ccs"),
        _emit("CAD_CREATE_CURVE_UNSELECT", -1),
    ),
    build_target=_emit("CAD_CREATE_AUTO_ANNULAR_CROSS_SECTIONS", 1, 3, 1),
    epilogue=_export_curves,
    assert_effect=_curve_count_increased,
    effect_note="three annular sections join the reference line on the hollow duct",
    timeout_s=30.0,
)


def _mesh_x_transform(factor: float, offset: float) -> Callable[[ProbeArtifacts], bool | None]:
    def check(artifacts: ProbeArtifacts) -> bool | None:
        before = _obj(artifacts.workdir / "reference.obj")
        after = _obj(artifacts.workdir / "transformed.obj")
        if before is None or after is None or not before[0] or not after[0]:
            return None
        old = sorted(p[0] * factor + offset for p in before[0])
        new = sorted(p[0] for p in after[0])
        return len(old) == len(new) and all(
            abs(a - b) < 1e-5 for a, b in zip(old, new, strict=True)
        )

    return check


for _command, _target, _prelude, _factor, _offset in (
    (
        "SURFACE_MIRROR",
        _emit("SURFACE_MIRROR", 1, 1, "1", "FALSE", "TRUE"),
        _import_wing("PYFS_SURFACE"),
        -1.0,
        0.0,
    ),
    (
        "SURFACE_SCALE",
        _emit("SURFACE_SCALE", 1, 2.371, 1.0, 1.0, 1),
        _import_wing("PYFS_SURFACE"),
        2.371,
        0.0,
    ),
    (
        "TRANSLATE_SURFACE_IN_FRAME",
        _emit("TRANSLATE_SURFACE_IN_FRAME", 1, 0.5511, 0.0, 0.0, "METER", 1, "DISABLE"),
        _import_wing("PYFS_SURFACE"),
        1.0,
        0.5511,
    ),
):
    _spec(
        command=_command,
        prelude=_seq(_prelude, _export(1, "reference.obj")),
        build_target=_target,
        epilogue=_export(1, "transformed.obj"),
        assert_effect=_mesh_x_transform(_factor, _offset),
        effect_note="the exported mesh x coordinates undergo the requested transform",
        timeout_s=30.0,
    )

_spec(
    command="SURFACE_INVERT",
    prelude=_import_wing("PYFS_SURFACE"),
    build_target=_emit("SURFACE_INVERT", 1),
    save_state=True,
    assert_effect=fsm_changed(strict=False),
    effect_note="the saved state changes after the surface normals are inverted",
)

_wrapper_wing = _import_wing("PYFS_WRAP")


def _local_control(script: Script, workdir: Path) -> None:
    """Create a control where the build has the command; elsewhere judge the name alone."""
    _wrapper_wing(script, workdir)
    if "WRAPPER_CREATE_LOCAL_CONTROL" in script.registry.for_version(script.version):
        script.emit("WRAPPER_CREATE_LOCAL_CONTROL")


_volume_control = _emit(
    "WRAPPER_NEW_VOLUME_CONTROL", 1, -1.0, -1.0, -1.0, 2.0, 2.0, 2.0, 0.2371, "PYFS_VOLUME"
)
_spec(
    command="WRAPPER_CREATE_LOCAL_CONTROL",
    prelude=_wrapper_wing,
    build_target=_emit("WRAPPER_CREATE_LOCAL_CONTROL"),
    epilogue=_seq(_emit("WRAPPER_EDIT_LOCAL_CONTROL", 1, 1, [1], 0.2371), _save("state_after.fsm")),
    save_state=True,
    assert_effect=fsm_gained("0.2371", strict=False),
    effect_note="the created control can be configured with the distinctive target size",
    timeout_s=30.0,
)
for _command, _prelude, _target, _effect, _note in (
    (
        "WRAPPER_DELETE_ALL_LOCAL_CONTROLS",
        _local_control,
        _emit("WRAPPER_DELETE_ALL_LOCAL_CONTROLS"),
        fsm_changed(strict=False),
        "the saved state changes when the local controls are deleted",
    ),
    (
        "WRAPPER_DELETE_ALL_VOLUME_CONTROLS",
        _seq(_wrapper_wing, _volume_control),
        _emit("WRAPPER_DELETE_ALL_VOLUME_CONTROLS"),
        fsm_changed(strict=False),
        "the saved state changes when the volume controls are deleted",
    ),
    (
        "WRAPPER_NEW_VOLUME_CONTROL",
        _wrapper_wing,
        _volume_control,
        fsm_gained("PYFS_VOLUME", strict=False),
        "the saved state gains the volume control name",
    ),
    (
        "WRAPPER_EDIT_LOCAL_CONTROL",
        _seq(_local_control, _emit("WRAPPER_EDIT_LOCAL_CONTROL", 1, 1, [1], 0.4)),
        _emit("WRAPPER_EDIT_LOCAL_CONTROL", 1, 1, [1], 0.2371),
        fsm_gained("0.2371", strict=False),
        "the saved state gains the local target size",
    ),
    (
        "WRAPPER_SET_ANISOTROPY",
        _seq(_wrapper_wing, _emit("WRAPPER_SET_ANISOTROPY", 1.0, 1.0, 1.0)),
        _emit("WRAPPER_SET_ANISOTROPY", 2.371, 1.0, 1.0),
        fsm_gained("2.371", strict=False),
        "the saved state gains the anisotropy ratio",
    ),
    (
        "WRAPPER_SET_GLOBAL_SIZE",
        _seq(_wrapper_wing, _emit("WRAPPER_SET_GLOBAL_SIZE", 0.4)),
        _emit("WRAPPER_SET_GLOBAL_SIZE", 0.2371),
        fsm_gained("0.2371", strict=False),
        "the saved state gains the global target size",
    ),
    (
        "WRAPPER_SET_INPUT",
        _seq(_wrapper_wing, _add_control_wing, _emit("WRAPPER_SET_INPUT", 1, [1])),
        _emit("WRAPPER_SET_INPUT", 1, [2]),
        fsm_changed(strict=False),
        "the saved state changes when the input binding changes",
    ),
    (
        "WRAPPER_SET_VERTEX_PROJECTION",
        _seq(_wrapper_wing, _emit("WRAPPER_SET_VERTEX_PROJECTION", "DISABLE")),
        _emit("WRAPPER_SET_VERTEX_PROJECTION", "ENABLE"),
        fsm_changed(strict=False),
        "the saved state changes when vertex projection is enabled",
    ),
):
    _spec(
        command=_command,
        prelude=_prelude,
        build_target=_target,
        save_state=True,
        assert_effect=_effect,
        effect_note=_note,
        timeout_s=30.0,
    )


def _wrapper_faces_changed(artifacts: ProbeArtifacts) -> bool | None:
    before = _obj(artifacts.workdir / "reference.obj")
    after = _obj(artifacts.workdir / "wrapped.obj")
    if before is None or after is None:
        return None
    return before[1] > 0 and after[1] > 0 and before[1] != after[1]


_spec(
    command="WRAPPER_EXECUTE",
    prelude=_seq(
        _wrapper_wing,
        _emit("WRAPPER_SET_INPUT", 1, [1]),
        _emit("WRAPPER_SET_GLOBAL_SIZE", 0.2371),
        _export(1, "reference.obj"),
    ),
    build_target=_emit("WRAPPER_EXECUTE"),
    epilogue=_seq(_emit("WRAPPER_TRANSFER", "RETAIN"), _export(2, "wrapped.obj")),
    preconditions=("WRAPPER_TRANSFER",),
    assert_effect=_wrapper_faces_changed,
    effect_note="surface 2 after transfer has a different face count from input surface 1",
    timeout_s=30.0,
)


def _transfer_added_boundary(artifacts: ProbeArtifacts) -> bool | None:
    before = _names(artifacts.workdir / "reference.fsm")
    after = _names(artifacts.workdir / "transferred.fsm")
    if before is None or after is None:
        return None
    return len(after) > len(before)


_spec(
    command="WRAPPER_TRANSFER",
    prelude=_seq(
        _wrapper_wing,
        _emit("WRAPPER_SET_INPUT", 1, [1]),
        _emit("WRAPPER_SET_GLOBAL_SIZE", 0.2371),
        _emit("WRAPPER_EXECUTE"),
        _save("reference.fsm"),
    ),
    build_target=_emit("WRAPPER_TRANSFER", "RETAIN"),
    epilogue=_save("transferred.fsm"),
    assert_effect=_transfer_added_boundary,
    effect_note="retaining the source adds a wrapped boundary to the simulation",
    timeout_s=30.0,
)
