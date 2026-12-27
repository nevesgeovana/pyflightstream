"""Geometry command probes for the 0.59.0 catalog.

Pipeline role: registers self-contained geometry evidence instruments.
"""

from pathlib import Path

from pyflightstream.qa._spec_0400_gapbase import _ccs_sections
from pyflightstream.qa._spec_0400_gapkit import (
    _ROOT_3D,
    _SECTION_TXT,
    _TIP_3D,
    _cad_session_ccs,
    _export_ccs,
    _wing_file,
)
from pyflightstream.qa._spec_kit import _emit, _named_frame, _seq, _spec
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
_spec(
    command="TRANSLATE_COORDINATE_SYSTEM",
    build_target=_emit("TRANSLATE_COORDINATE_SYSTEM", 2, 0.5511, 0.1, 0.2, "METER"),
    prelude=_emit("CREATE_NEW_COORDINATE_SYSTEM"),
    save_state=True,
    assert_effect=fsm_gained("0.5511", "0.1", "0.2", strict=False),
    effect_note="the changed saved state carries the distinctive frame translation",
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
for _command in ("CAD_CREATE_CURVE_DELETE_SELECTED", "CAD_CREATE_CURVE_DELETE_UNSELECTED"):
    _spec(
        command=_command,
        prelude=_seq(_two_sections, _emit("CAD_CREATE_CURVE_UNSELECT", 2)),
        build_target=_emit(_command),
        epilogue=_export_curves,
        assert_effect=_one_curve_after,
        effect_note="the exported curve count falls from two to one",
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
