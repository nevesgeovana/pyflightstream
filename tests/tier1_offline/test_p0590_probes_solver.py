"""Offline contract for the 0.59.0 solver probe catalog additions."""

from types import SimpleNamespace

import pytest

from pyflightstream.qa.probes import generate_probe_script
from pyflightstream.qa.specs import PROBE_SPECS

ADVANCED = {
    "ADDITIONAL_WAKE_RELAXATION_ITERATION",
    "AEROELASTIC_RBF_TYPE",
    "KUTTA_JOUKOWSKI_LIFT_FORCES",
    "LAMINAR_SEPARATION",
    "PRINT_ROTOR_INDUCED_VELOCITIES",
    "REYNOLDS_AVERAGED_DRAG_FORCES",
    "ROTOR_INDUCED_VELOCITY_BLENDING",
    "SET_ADAPTIVE_FIELD_GRID_REFINEMENT",
    "SET_JET_WAKE_DECAY_NORMALIZED_LENGTH",
    "SET_WAKE_DECAY_CONSTANT",
    "SET_WAKE_NUMERICAL_RELAXATION",
    "SET_WAKE_ON_WAKE_INDUCTION",
    "SOLVER_SET_FARFIELD_LAYERS",
    "SOLVER_SET_MESH_INDUCED_WAKE_VELOCITY",
    "SOLVER_UNSTEADY_PRESSURE_AND_KUTTA",
}


def test_p0590_advanced_catalog_is_complete():
    assert ADVANCED <= PROBE_SPECS.keys()


@pytest.mark.parametrize("command", sorted(ADVANCED))
def test_p0590_advanced_builds_and_detects_change(command, tmp_path):
    spec = PROBE_SPECS[command]
    text = generate_probe_script(spec, "26.127", tmp_path, fsm=tmp_path / "input.fsm").render()
    target = text.split("PYFS_PROBE_BEGIN", 1)[1].split("PYFS_PROBE_END", 1)[0]
    assert sum(line.startswith(command + " ") for line in target.splitlines()) == 1
    assert spec.assert_effect is not None
    same = SimpleNamespace(saved_before=lambda: "old", saved_after=lambda: "old")
    changed = SimpleNamespace(saved_before=lambda: "old", saved_after=lambda: "new")
    assert spec.assert_effect(same) is False
    assert spec.assert_effect(changed) is True
