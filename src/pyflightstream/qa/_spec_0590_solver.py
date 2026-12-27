"""Probe specifications for solver settings added in 0.59.0.

Pipeline role: register self-contained settings probes in the shared catalog.
"""

from pyflightstream.qa._spec_kit import _emit, _spec
from pyflightstream.qa.probes import fsm_changed

__all__: list[str] = []


def _setting(command: str, before: object, after: object) -> None:
    """Set a control value, then test whether another value changes the save."""
    _spec(
        command=command,
        prelude=_emit(command, before),
        preconditions=(command,),
        build_target=_emit(command, after),
        save_state=True,
        assert_effect=fsm_changed(strict=False),
        effect_note=(
            "the saved simulation changes after setting a value different from the "
            "control; the saved setting is not independently decoded"
        ),
    )


for _command in (
    "ADDITIONAL_WAKE_RELAXATION_ITERATION",
    "KUTTA_JOUKOWSKI_LIFT_FORCES",
    "LAMINAR_SEPARATION",
    "PRINT_ROTOR_INDUCED_VELOCITIES",
    "REYNOLDS_AVERAGED_DRAG_FORCES",
    "SET_ADAPTIVE_FIELD_GRID_REFINEMENT",
    "SET_WAKE_ON_WAKE_INDUCTION",
    "SOLVER_SET_MESH_INDUCED_WAKE_VELOCITY",
    "SOLVER_UNSTEADY_PRESSURE_AND_KUTTA",
):
    _setting(_command, "DISABLE", "ENABLE")

_setting("AEROELASTIC_RBF_TYPE", "WENDLAND_C2", "GAUSSIAN")
_setting("ROTOR_INDUCED_VELOCITY_BLENDING", 0.25, 0.73)
_setting("SET_JET_WAKE_DECAY_NORMALIZED_LENGTH", 100.0, 37.25)
_setting("SET_WAKE_DECAY_CONSTANT", 0.0, 0.073)
_setting("SET_WAKE_NUMERICAL_RELAXATION", 0.15, 0.67)
_setting("SOLVER_SET_FARFIELD_LAYERS", 3, 4)
