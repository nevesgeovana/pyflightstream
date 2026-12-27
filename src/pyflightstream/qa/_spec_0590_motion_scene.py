"""Register hidden-run probes for scene display commands.

Pipeline role: provide continuation-only probes where the hidden view cannot
be inspected by the current instruments. Continuation does not verify a view.
"""

from difflib import SequenceMatcher
from pathlib import Path

from pyflightstream._textio import write_text
from pyflightstream.qa._spec_0400_gapkit import _flow, _import_wing, _start, _units_and_edges
from pyflightstream.qa._spec_0460_marking import _geometry
from pyflightstream.qa._spec_0590_solver_kit import _angle, _saved_field
from pyflightstream.qa._spec_catalog_b import _CREATE_RECT_VSECTION
from pyflightstream.qa._spec_kit import _emit, _seq, _spec, _unobservable
from pyflightstream.qa.probes import (
    ProbeArtifacts,
    emit_solver_setup,
    file_effect,
    fsm_changed,
    fsm_gained,
)
from pyflightstream.script import Script
from pyflightstream.script.helpers import initialize_solver

__all__: list[str] = []

_ACTUATOR = _seq(
    _geometry,
    _emit("CREATE_NEW_COORDINATE_SYSTEM"),
    _emit("CREATE_NEW_ACTUATOR", "PROPELLER", subtype="ELLIPTICAL", name="PYFS_ACT_BASE"),
)


def _profile(script: Script, workdir: Path) -> None:
    path = workdir / "profile.txt"
    write_text(path, "0.2,12.345\n0.8,23.456", encoding="ascii")
    script.emit("SET_PROP_ACTUATOR_PROFILE", 1, "NEWTONS", 3, path)


_spec(
    command="SET_ACTUATOR_WAKE_TYPE",
    prelude=_seq(_ACTUATOR, _emit("SET_ACTUATOR_WAKE_TYPE", 1, "RIGID")),
    build_target=_emit("SET_ACTUATOR_WAKE_TYPE", 1, "RELAXED"),
    save_state=True,
    assert_effect=fsm_changed(),
    effect_note="the saved state changes when the wake mode changes",
)
_spec(
    command="SET_PROP_ACTUATOR_PROFILE",
    prelude=_ACTUATOR,
    build_target=_profile,
    save_state=True,
    assert_effect=fsm_changed(),
    effect_note="the saved state changes after binding the synthetic profile",
    timeout_s=30.0,
)


def _motion_table(script: Script, workdir: Path) -> None:
    path = workdir / "motion.txt"
    write_text(path, "0,0,0,0,0,0,0\n1,0.1234,0,0,0,0,0\n", encoding="ascii")
    script.emit("SET_MOTION_CUSTOM_TABLE", "POSITION-TIME", 1, path)


_spec(
    command="SET_MOTION_CUSTOM_TABLE",
    prelude=_seq(_geometry, _emit("CREATE_NEW_MOTION", "CUSTOM")),
    build_target=_motion_table,
    save_state=True,
    assert_effect=fsm_changed(),
    effect_note="the saved state changes after binding the synthetic motion table",
    timeout_s=30.0,
)


def _solved(script: Script, workdir: Path) -> None:
    _geometry(script, workdir)
    emit_solver_setup(script)
    initialize_solver(script)
    script.emit("START_SOLVER")


def _residual_plot(artifacts: ProbeArtifacts) -> bool | None:
    path = artifacts.workdir / "plot.txt"
    if not path.is_file():
        return None
    return "Residual Velocity_X" in path.read_text(encoding="utf-8", errors="replace")


_spec(
    command="SET_PLOT_TYPE",
    prelude=_seq(_solved, _emit("SET_PLOT_TYPE", "LOADS")),
    build_target=_emit("SET_PLOT_TYPE", "RESIDUALS"),
    epilogue=lambda script, workdir: script.emit("SAVE_PLOT_TO_FILE", workdir / "plot.txt"),
    assert_effect=_residual_plot,
    effect_note="the exported plot has the residual velocity column, rather than loads",
    timeout_s=120.0,
)
_spec(
    command="SAVE_PLOT_TO_FILE",
    prelude=_seq(_solved, _emit("SET_PLOT_TYPE", "RESIDUALS")),
    build_target=lambda script, workdir: script.emit("SAVE_PLOT_TO_FILE", workdir / "plot.txt"),
    assert_effect=file_effect("plot.txt"),
    effect_note="the plot file exists and has content after the solve",
    timeout_s=120.0,
)

_COEFFICIENT = _emit(
    "STABILITY_TOOLBOX_NEW_COEFFICIENT",
    "PYFS_DERIVATIVE",
    "CL",
    "AOA",
    1,
    "COEFFICIENTS",
    1.0,
    -1,
)

_spec(
    command="STABILITY_TOOLBOX_NEW_COEFFICIENT",
    prelude=_geometry,
    build_target=_COEFFICIENT,
    save_state=True,
    assert_effect=fsm_gained("PYFS_DERIVATIVE"),
    effect_note="the saved state gains the named coefficient",
)
_spec(
    command="STABILITY_TOOLBOX_DELETE_ALL",
    prelude=_seq(_geometry, _COEFFICIENT),
    build_target=_emit("STABILITY_TOOLBOX_DELETE_ALL"),
    save_state=True,
    assert_effect=fsm_changed(),
    effect_note="the saved state changes after deleting the coefficient",
)
_spec(
    command="STABILITY_TOOLBOX_EXPORT",
    prelude=_seq(_solved, _COEFFICIENT, _emit("COMPUTE_STABILITY_COEFFICIENTS")),
    build_target=lambda script, workdir: script.emit(
        "STABILITY_TOOLBOX_EXPORT", workdir / "stability.txt"
    ),
    assert_effect=file_effect("stability.txt"),
    effect_note="the stability export exists and has content after computation",
    timeout_s=180.0,
)
_spec(
    command="STABILITY_TOOLBOX_SETTINGS",
    prelude=_seq(_geometry, _emit("STABILITY_TOOLBOX_SETTINGS", 1, "PER_RADIAN", "DISABLE", 0.125)),
    build_target=_emit("STABILITY_TOOLBOX_SETTINGS", 1, "PER_RADIAN", "DISABLE", 0.375),
    save_state=True,
    assert_effect=fsm_gained("0.375"),
    effect_note="the saved state gains the requested angular rate increment 0.375",
)

_spec(
    command="DELETE_ALL_SURFACE_SECTIONS",
    prelude=_seq(_solved, _emit("CREATE_NEW_SURFACE_SECTION", 1, "XZ", 0.05, "1", "DISABLE", -1)),
    build_target=_emit("DELETE_ALL_SURFACE_SECTIONS"),
    save_state=True,
    assert_effect=fsm_changed(),
    effect_note="the saved state changes after deleting the synthetic surface section",
    timeout_s=120.0,
)


def _sweep(rows: list[str]) -> tuple[float, ...]:
    """Cancel the common sound speed in the two stored velocities."""
    a, b = map(float, rows[-1].strip().rstrip(",").split(","))
    if rows[-2].strip() != "0,0,2" or not 0 < a < b:
        return ()
    return (round(a / b, 5),)


_spec(
    command="SWEEPER_SET_MACH_SWEEP",
    prelude=_seq(_geometry, _emit("SWEEPER_SET_MACH_SWEEP", "CUSTOM", [0.11, 0.22])),
    build_target=_emit("SWEEPER_SET_MACH_SWEEP", "CUSTOM", [0.37, 0.63]),
    save_state=True,
    assert_effect=_saved_field("GLOBAL", _sweep, (0.5,), (round(0.37 / 0.63, 5),)),
    effect_note="the velocity pair changes from ratio 0.11/0.22 to 0.37/0.63",
)

_UNSTEADY_PROBE = _emit(
    "NEW_UNSTEADY_SOLVER_SURFACE_PROBE", "PYFS_SURFACE_PROBE", "CP_FREE", 1, 0.25, 0.1, 0.02
)
_spec(
    command="NEW_UNSTEADY_SOLVER_SURFACE_PROBE",
    prelude=_geometry,
    build_target=_UNSTEADY_PROBE,
    save_state=True,
    assert_effect=fsm_gained("PYFS_SURFACE_PROBE"),
    effect_note="the saved state gains the named unsteady surface probe",
)
_spec(
    command="UNSTEADY_SOLVER_DELETE_ALL_PLOTS",
    prelude=_seq(
        _geometry,
        _emit(
            "UNSTEADY_SOLVER_NEW_FORCE_PLOT",
            frame=1,
            units="COEFFICIENTS",
            parameter="CL",
            name="PYFS_FORCE_PLOT",
            boundaries=-1,
        ),
    ),
    build_target=_emit("UNSTEADY_SOLVER_DELETE_ALL_PLOTS"),
    save_state=True,
    assert_effect=fsm_changed(),
    effect_note="the saved state changes after deleting the unsteady plot",
)


def _animate(script: Script, workdir: Path) -> None:
    folder = workdir / "pyfs_animation"
    folder.mkdir(exist_ok=True)
    script.emit(
        "UNSTEADY_SOLVER_ANIMATION", "ENABLE", folder=folder, filetype="PARAVIEW_VTK", frequency=1
    )


def _animation(artifacts: ProbeArtifacts) -> bool:
    folder = artifacts.workdir / "pyfs_animation"
    return any(b"DATASET " in path.read_bytes()[:256] for path in folder.rglob("*.vtk"))


_spec(
    command="UNSTEADY_SOLVER_ANIMATION",
    prelude=_seq(
        _import_wing(),
        _units_and_edges,
        _flow(steady=False, steps=4),
        _emit("UNSTEADY_SOLVER_ANIMATION", "DISABLE"),
    ),
    build_target=_animate,
    epilogue=_start(),
    assert_effect=_animation,
    effect_note="a four-step unsteady solve writes a VTK dataset to the animation folder",
    timeout_s=180.0,
)

_VOLUME = _seq(_solved, _CREATE_RECT_VSECTION)
_spec(
    command="DELETE_ALL_VOLUME_SECTIONS",
    prelude=_VOLUME,
    build_target=_emit("DELETE_ALL_VOLUME_SECTIONS"),
    save_state=True,
    assert_effect=fsm_changed(),
    effect_note="the saved state changes after deleting the synthetic volume section",
    timeout_s=120.0,
)
_spec(
    command="VOLUME_SECTION_WIREFRAME",
    prelude=_seq(_VOLUME, _emit("VOLUME_SECTION_WIREFRAME", 1, "DISABLE")),
    build_target=_emit("VOLUME_SECTION_WIREFRAME", 1, "ENABLE"),
    save_state=True,
    assert_effect=fsm_changed(),
    effect_note="the saved state changes after enabling wireframe; the view is not inspected",
    timeout_s=120.0,
)
_spec(
    command="EXPORT_VOLUME_SECTION_2D_VTK",
    prelude=_VOLUME,
    build_target=lambda script, workdir: script.emit(
        "EXPORT_VOLUME_SECTION_2D_VTK", 1, workdir / "section2d.vtk"
    ),
    assert_effect=file_effect("section2d.vtk"),
    effect_note="the named 2D VTK export exists and has content",
    timeout_s=120.0,
)

for _command in (
    "CHANGE_SCENE_TO_CAD",
    "CHANGE_SCENE_TO_GEOMETRY",
    "CHANGE_SCENE_TO_PLOTS",
    "CHANGE_SCENE_TO_SOLVER",
    "SET_SCENE_DEFAULTVIEW",
    "SET_SCENE_XY_NEGATIVE",
    "SET_SCENE_XY_POSITIVE",
    "SET_SCENE_XZ_NEGATIVE",
    "SET_SCENE_XZ_POSITIVE",
    "SET_SCENE_YZ_NEGATIVE",
    "SET_SCENE_YZ_POSITIVE",
    "VIEW_RESIZE",
):
    _spec(
        command=_command,
        build_target=_emit(_command),
        assert_effect=_unobservable,
        effect_note="the hidden view cannot be inspected; continuation does not verify its effect",
    )

_spec(
    command="SAVE_SCENE_AS_IMAGE",
    prelude=lambda script, workdir: _geometry(script, workdir),
    build_target=lambda script, workdir: script.emit("SAVE_SCENE_AS_IMAGE", workdir / "scene.bmp"),
    assert_effect=file_effect("scene.bmp"),
    effect_note="the image file exists and has content; its visual contents are not judged",
    timeout_s=30.0,
)

_spec(
    command="OUTPUT_SURFACE_INDICES",
    prelude=_geometry,
    build_target=lambda script, workdir: script.emit(
        "OUTPUT_SURFACE_INDICES", workdir / "indices.txt"
    ),
    assert_effect=file_effect("indices.txt"),
    effect_note="the surface index file exists and has content",
)


def _precision_effect(artifacts: ProbeArtifacts) -> bool:
    before = artifacts.saved_before()
    after = artifacts.saved_after()
    if not before or not after:
        return False
    old, new = before.splitlines(), after.splitlines()
    return any(
        line.strip() == "7"
        for tag, _, _, start, end in SequenceMatcher(None, old, new, autojunk=False).get_opcodes()
        if tag in ("insert", "replace")
        for line in new[start:end]
    )


_spec(
    command="SET_SIGNIFICANT_DIGITS",
    prelude=_seq(_geometry, _emit("SET_SIGNIFICANT_DIGITS", 3)),
    build_target=_emit("SET_SIGNIFICANT_DIGITS", 7),
    save_state=True,
    assert_effect=_precision_effect,
    effect_note="a changed saved-state line contains the requested precision 7",
)

# On 27.060 the first requested bluntness (51.25 degrees) was not stored.
# The control held 60 degrees. The second save has five significant digits.
for _command, _control, _value, _judge in (
    ("SET_GEOMETRIC_EDGE_BLUNTNESS_ANGLE", 51.25, 137.625, _angle(0, 60, 137.62)),
    ("SET_TRAILING_EDGE_SWEEP_ANGLE", 12.5, 63.75, _angle(1, 12.5, 63.75)),
    ("SET_VERTEX_MERGE_TOLERANCE", 0.00123, 0.004567, fsm_gained("0.004567")),
):
    _spec(
        command=_command,
        prelude=_seq(_geometry, _emit(_command, _control)),
        build_target=_emit(_command, _value),
        save_state=True,
        assert_effect=_judge,
        effect_note=(
            "the initial 51.25 was not stored (60 saved), then 137.625 saves as 137.62"
            if _control == 51.25
            else f"the saved state gains the requested setting {_value}"
        ),
    )

for _command, _args in (
    ("SET_SCENE_COLORMAP_CUSTOM_MODE", ("PRIMARY", "ENABLE")),
    ("SET_SCENE_COLORMAP_CUSTOM_RANGE", ("PRIMARY", "ABOVE_AND_BELOW", 2.75, -1.25)),
    ("SET_SCENE_COLORMAP_POSITION", ("PRIMARY", 123, 87)),
    ("SET_SCENE_COLORMAP_SHADING", ("PRIMARY", "ENABLE", "DISABLE")),
    ("SET_SCENE_COLORMAP_SIZE", ("PRIMARY", 271, 23)),
    ("SET_SCENE_COLORMAP_TYPE", ("PRIMARY", "GRAYSCALE")),
):
    _spec(
        command=_command,
        build_target=_emit(_command, *_args),
        assert_effect=_unobservable,
        effect_note="the hidden colour bar cannot be inspected; continuation does not verify it",
    )
