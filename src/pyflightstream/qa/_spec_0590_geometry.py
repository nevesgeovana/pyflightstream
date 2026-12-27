"""Geometry command probes for the 0.59.0 catalog.

Pipeline role: registers self-contained geometry evidence instruments.
"""

from pathlib import Path

from pyflightstream.qa._spec_0400_gapkit import _wing_file
from pyflightstream.qa._spec_kit import _emit, _named_frame, _seq, _spec
from pyflightstream.qa.probes import fsm_changed, fsm_gained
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
