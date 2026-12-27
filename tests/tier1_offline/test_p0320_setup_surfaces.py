"""Tier 1: package H of 0.32.0, surface removal by name and the wake-stabilization key.

FR-275 to FR-279. Round 1 on 26.124 accepted ``DELETE_SURFACES 3`` on the
four-boundary twin mesh (inventory Body, Base, Blade1, Blade2 before and
Body, Base, Blade2 after) and accepted ``SET_MOTION_SLIPSTREAM_WAKE_STABILIZATION
1 DISABLE 1`` after an ENABLE. Every mesh here is synthetic.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from pyflightstream.cases import CampaignConfigError, SolverSettings
from pyflightstream.cases.setup_surfaces import emit_wake_stabilization
from pyflightstream.cases.workflows import build_script
from pyflightstream.script import Script
from pyflightstream.workspace.inputs import SetupArtifact
from pyflightstream.workspace.matrix import _solver_from_setup
from tests.tier1_offline.test_workflows import (
    _saved_simulation,
    rendered,
    rotor_case,
    steady_case,
)

TWIN = ["Body", "Base", "Blade1", "Blade2"]
STABILIZATION = "SET_MOTION_SLIPSTREAM_WAKE_STABILIZATION"


def _twin(tmp_path: Path) -> str:
    return str(_saved_simulation(tmp_path / "41_TWIN.fsm", TWIN))


def _built(case, build: str = "26.124") -> Script:
    script = Script(build)
    build_script(case, script)
    return script


def _with(case, **settings):
    return case.model_copy(update={"solver": SolverSettings(**settings)})


def _no_block(**overrides):
    """A rotor row whose reference declares no rotor block: the row alone states its count.

    Since 0.40.0 the sole rotor's block is the blade count (FR-68), so a row
    that states none has to come without a block to be a row with no count.
    """
    return rotor_case(**overrides).model_copy(update={"rotors": {}})


def _emitted(case, build: str) -> list[str]:
    """Emit the stabilization for motion 1 alone, the way the rotor builder calls it.

    Its two-argument form is read directly from the stabilization emitter.
    """
    script = Script(build)
    script.emit("CREATE_NEW_MOTION", "EUCLIDEAN")
    emit_wake_stabilization(script, case, 1, None)
    return script.render().splitlines()


@pytest.mark.requirement("FR-275")
def test_p0440_delete_surfaces_keeps_the_survivor_ids(tmp_path):
    """P0440-RB7-35: the committed PFS-2119.016 probe keeps Blade2 at ID 4."""
    case = _with(steady_case(geometry=_twin(tmp_path)), delete_surfaces=["Blade1"])
    script = _built(case)
    lines = script.render().splitlines()
    assert "DELETE_SURFACES 3" in lines
    assert lines.index("DELETE_SURFACES 3") > lines.index("OPEN")
    assert script.boundary_inventory == ("Body", "Base", "Blade2")
    assert script.entities.labels("boundaries") == {"Body": 1, "Base": 2, "Blade2": 4}
    assert script.num_boundaries == 3


def test_p0440_command_after_removal_cites_the_original_id(tmp_path):
    """P0440-RB7-35: later selections must preserve the measured survivor ID."""
    geometry = _twin(tmp_path)
    kept = rotor_case(BLADES=None, MOVING_BOUNDARIES="Blade2").model_copy(
        update={"geometry": geometry}
    )
    before = rendered(kept, build="26.124").splitlines()
    after = rendered(
        _with(kept, delete_surfaces=["Blade1"]),
        build="26.124",
    ).splitlines()
    assert any(line.startswith("SET_MOTION_BOUNDARIES") for line in before)
    moved_before = next(i for i, line in enumerate(before) if line.startswith("SET_MOTION_BOUN"))
    moved_after = next(i for i, line in enumerate(after) if line.startswith("SET_MOTION_BOUN"))
    assert before[moved_before] == "SET_MOTION_BOUNDARIES 1 1"
    assert before[moved_before + 1] == "4"
    assert after[moved_after] == "SET_MOTION_BOUNDARIES 1 1"
    assert after[moved_after + 1] == "4"


def test_p0440_rv2_deleted_body_does_not_block_an_isolated_wheel(tmp_path):
    from tests.tier1_offline.test_goal035_qsteady_rotor import _case

    geometry = _saved_simulation(tmp_path / "wheel.fsm", ["Body", "Blade1", "Blade2", "Blade3"])
    case = _with(_case().model_copy(update={"geometry": str(geometry)}), delete_surfaces=["Body"])
    script = _built(case)
    assert script.entities.labels("boundaries") == {"Blade1": 2, "Blade2": 3, "Blade3": 4}
    assert "START_SOLVER" in script.render()


def test_p0440_rv2_duplicate_names_still_refuse_non_rotor_survivors(tmp_path):
    from tests.tier1_offline.test_goal035_qsteady_rotor import _case

    geometry = _saved_simulation(
        tmp_path / "wheel.fsm", ["Body", "Blade1", "Blade2", "Blade3", "Other", "Other"]
    )
    case = _with(_case().model_copy(update={"geometry": str(geometry)}), delete_surfaces=["Body"])
    with pytest.warns(UserWarning, match="name.*used more than once"):
        with pytest.raises(CampaignConfigError) as refused:
            _built(case)
    assert "Other (boundary 5" in str(refused.value)
    assert "Other (boundary 6" in str(refused.value)


@pytest.mark.parametrize("additional", [False, True])
def test_p0440_rv2_sections_keep_sparse_surface_ids(tmp_path, additional):
    from pyflightstream.cases import PprocSpec, ReferenceData
    from pyflightstream.cases.workflows import build_additional_script

    case = _with(steady_case(geometry=_twin(tmp_path)), delete_surfaces=["Base", "Blade1"])
    case = case.model_copy(
        update={"reference": ReferenceData(area=1.0, length=1.0, moment_point_m=(0, 0, 0))}
    )
    pproc = PprocSpec.model_validate(
        {"sections": {"distributions": [{"families": "all", "frame": "MRP", "planes": ["XZ"]}]}}
    )
    if additional:
        shadow = _built(case)
        script = Script("26.124")
        build_additional_script(
            case.model_copy(update={"pproc": pproc}), script, saved="point.fsm", shadow=shadow
        )
        assert script.resolve_boundary("Blade2") == 4
        assert shadow.resolve_boundary("Blade2") == 4
    else:
        script = _built(case.model_copy(update={"pproc": pproc}))
    lines = script.render().splitlines()
    starts = [i for i, line in enumerate(lines) if line == "NEW_SURFACE_SECTION_DISTRIBUTION"]
    assert [lines[i + 6 : i + 8] for i in starts] == [["SURFACES 1", "1"], ["SURFACES 1", "4"]]
    if additional:
        script.entities._delete_boundary(4)
        assert shadow.entities.boundary_indices() == (1, 4)
        assert shadow.resolve_boundary("Blade2") == 4


def test_p0440_rv2_detection_uses_survivors_including_unlabelled_boundaries():
    from pyflightstream.script._build_forms import detect_every_boundary

    script = Script("26.125")
    script.declare_existing(boundaries=4)
    script.emit("DELETE_SURFACES", 2)
    detect_every_boundary(script, "trailing_edges")
    assert "SURFACES 3\n1,3,4" in script.render()


def test_a_family_removes_every_member_from_the_last_so_no_index_shifts_under_it(tmp_path):
    """P0320-G9-DELETE-SURFACES: the family Blade is Blade1 and Blade2, removed 4 then 3."""
    case = _with(steady_case(geometry=_twin(tmp_path)), delete_surfaces=["Blade"])
    script = _built(case)
    lines = script.render().splitlines()
    assert lines.index("DELETE_SURFACES 4") < lines.index("DELETE_SURFACES 3")
    assert script.boundary_inventory == ("Body", "Base")


def test_p0580_a_name_the_geometry_lacks_is_skipped_without_a_removal(tmp_path):
    """P0580: one setup serves geometries with and without the named surface."""
    case = _with(steady_case(geometry=_twin(tmp_path)), delete_surfaces=["Canopy"])
    assert "DELETE_SURFACES" not in rendered(case, build="26.124")


def test_removing_every_surface_is_refused(tmp_path):
    """P0320-G9-DELETE-SURFACES refusal: a mesh with no surface left is refused."""
    case = _with(
        steady_case(geometry=_twin(tmp_path)),
        delete_surfaces=["Body", "Base", "Blade"],
    )
    with pytest.raises(CampaignConfigError, match="every surface"):
        rendered(case, build="26.124")


def test_a_removal_with_no_geometry_inventory_is_refused(tmp_path):
    """P0320-G9-DELETE-SURFACES refusal: names need an inventory to resolve against."""
    case = _with(steady_case(), delete_surfaces=["Blade1"])
    with pytest.raises(CampaignConfigError, match="delete_surfaces"):
        rendered(case, build="26.124")


def test_a_setup_that_says_nothing_removes_nothing(tmp_path):
    """P0320-G9-DELETE-SURFACES control: absent is not empty, and nothing is emitted."""
    script = _built(steady_case(geometry=_twin(tmp_path)))
    assert "DELETE_SURFACES" not in script.render()
    assert script.boundary_inventory == tuple(TWIN)


def test_the_setup_key_reaches_the_solver_settings(tmp_path):
    """P0320-G9-DELETE-SURFACES and P0320-G4-WAKE-DISABLE: both keys parse from a setup table."""
    solver = _solver_from_setup(
        SetupArtifact(
            settings={"delete_surfaces": ["Blade1"], "slipstream_wake_stabilization": "DISABLE"}
        ),
        "s9xx",
    )
    assert solver.delete_surfaces == ["Blade1"]
    assert solver.slipstream_wake_stabilization is False


def test_the_wake_stabilization_disable_is_emitted_for_the_rotor_motion():
    """P0320-G4-WAKE-DISABLE: DISABLE reaches the solver, with the row's blade count."""
    case = _with(rotor_case(), slipstream_wake_stabilization=False)
    lines = rendered(case, build="26.124").splitlines()
    assert f"{STABILIZATION} 1 DISABLE 4" in lines
    assert lines.index(f"{STABILIZATION} 1 DISABLE 4") > lines.index("CREATE_NEW_MOTION ROTARY")


def test_the_wake_stabilization_disable_without_a_blade_count_states_one():
    """P0320-G4-WAKE-DISABLE: the round-1 form, the count is unread by a DISABLE."""
    row = _no_block(BLADES=None, PERIODIC_COPIES=None, LAST_REVS_AVG="0.25")
    case = _with(row, slipstream_wake_stabilization=False)
    lines = rendered(case, build="26.124").splitlines()
    assert f"{STABILIZATION} 1 DISABLE 1" in lines


def test_the_wake_stabilization_enable_is_emitted_with_the_count():
    """P0320-G4-WAKE-DISABLE: ENABLE is the same key with the other word."""
    case = _with(rotor_case(), slipstream_wake_stabilization=True)
    lines = rendered(case, build="26.124").splitlines()
    assert f"{STABILIZATION} 1 ENABLE 4" in lines


def test_the_february_edition_takes_two_arguments():
    """P0320-G4-WAKE-DISABLE: 26.100 documents no NUM_BLADES, so none is written."""
    case = _with(rotor_case(), slipstream_wake_stabilization=False)
    lines = _emitted(case, "26.100")
    assert f"{STABILIZATION} 1 DISABLE" in lines


def test_a_setup_that_says_nothing_emits_no_wake_stabilization():
    """P0320-G4-WAKE-DISABLE control: absent emits nothing, as every setup did before."""
    assert STABILIZATION not in rendered(rotor_case(), build="26.124")


def test_the_wake_stabilization_on_a_row_with_no_rotor_is_refused(tmp_path):
    """P0320-G4-WAKE-DISABLE refusal: a key reaching no motion is refused, not dropped."""
    case = _with(steady_case(), slipstream_wake_stabilization=False)
    with pytest.raises(CampaignConfigError, match="slipstream_wake_stabilization"):
        rendered(case, build="26.124")


def test_the_wake_stabilization_enable_without_a_blade_count_is_refused():
    """P0320-G4-WAKE-DISABLE refusal: an ENABLE needs the per-propeller blade count."""
    row = _no_block(BLADES=None, PERIODIC_COPIES=None)
    case = _with(row, slipstream_wake_stabilization=True)
    with pytest.raises(CampaignConfigError, match="blade count"):
        rendered(case, build="26.124")


def test_the_february_edition_enable_needs_no_blade_count_because_it_takes_none():
    """P0320-G4-WAKE-DISABLE: 26.100 reads no count, so none is required."""
    row = _no_block(BLADES=None, PERIODIC_COPIES=None)
    case = _with(row, slipstream_wake_stabilization=True)
    lines = _emitted(case, "26.100")
    assert f"{STABILIZATION} 1 ENABLE" in lines


def test_f1311_a_second_deletion_keeps_the_first_inventory_for_the_model(tmp_path):
    """F-1311: the model inventory is what the geometry opened with, however many removals ran."""
    from pyflightstream.cases.setup_surfaces import emit_setup_surfaces, the_model_inventory

    first = _with(steady_case(geometry=_twin(tmp_path)), delete_surfaces=["Blade1"])
    script = Script("26.124")
    script.declare_existing(boundaries={name: index for index, name in enumerate(TWIN, 1)})
    script.boundary_inventory = tuple(TWIN)
    emit_setup_surfaces(script, first)
    assert the_model_inventory(script) == TWIN
    emit_setup_surfaces(script, _with(first, delete_surfaces=["Blade2"]))
    assert script.boundary_inventory == ("Body", "Base")
    assert the_model_inventory(script) == TWIN


def test_p0430_an_empty_delete_list_is_not_every_name_skipped(tmp_path):
    """An empty list removed nothing, so its key reached nothing; it is not read as skipped."""
    from pyflightstream.cases import ReferenceData
    from pyflightstream.cases.setup_surfaces import refuse_setup_keys_that_reached_nothing

    reference = ReferenceData(area=1.0, length=1.0, study_surfaces=tuple(TWIN))
    case = steady_case(geometry=_twin(tmp_path)).model_copy(update={"reference": reference})
    script = Script("26.124")
    script.declare_existing(boundaries={"Body": 1})
    with pytest.raises(CampaignConfigError, match="opens no geometry"):
        refuse_setup_keys_that_reached_nothing(script, _with(case, delete_surfaces=[]))
