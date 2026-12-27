"""Tier 1: every FLIGHT_CONDITION variable sweeps (0.21.0, GOAL-024 arm 4).

Until 0.20.x a row could vary the two angles and the advance ratio, and a row
writing ``sweep`` against a Mach number was refused naming those three. The
rule always licensed any key of the cell; this is the release that implements
it.

A SWEPT FLOW VARIABLE IS RESOLVED PER POINT, and that is what these tests
measure rather than the plan's list of names alone: a Mach sweep whose points
all carry the first point's velocity would produce distinct names over
identical runs, which is worse than the refusal it replaces.

This module is the evidence of FR-104.

The test names carry ``goal024_sweep_any_variable`` so the goal's checker can
select them.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from pyflightstream.cases import CampaignConfigError, case_at_point
from pyflightstream.cases.matrix import MATRIX_COLUMNS, MatrixError, read_matrix, to_campaign
from pyflightstream.cases.workflows import build_script, workflow_registry
from pyflightstream.run import PlanStatus
from pyflightstream.run.matrix import plan_matrix
from pyflightstream.script import Script
from pyflightstream.workspace import CampaignWorkspace
from pyflightstream.workspace.matrix import resolve_matrix
from tests.support_helpers import saved_mesh_fixture
from tests.tier1_offline.test_goal024_point_name import RECIPES, _matrix

#: The axes a configuration declares, so a row may state a body rate.
AXES = '\n[body_axes]\nroll = "X"\npitch = "Y"\nyaw = "Z"\n'


def _plan(workspace, matrix):
    return plan_matrix(
        matrix,
        workspace,
        name="swept",
        default_fs_version="26.120",
        recipes=RECIPES,
        recipe_registry=workflow_registry(),
        write_plan=False,
    )


def _resolved(workspace, matrix):
    """Bind the matrix to the workspace's library, which is what a plan does first."""
    from pyflightstream.workspace.matrix import resolve_matrix

    return resolve_matrix(
        matrix,
        workspace,
        name="swept",
        fs_version="26.120",
        recipes=RECIPES,
    )


def _names(workspace, matrix) -> list[str]:
    plan = _plan(workspace, matrix)
    assert not plan.blocked, plan.summary()
    return [point.run_id.rsplit("/", 1)[-1] for point in plan.points]


def test_goal024_sweep_any_variable_a_mach_sweep_plans_and_names_its_points(tmp_path):
    """MACH:sweep: three points, three names, the Mach number in each."""
    workspace, matrix = _matrix(
        tmp_path,
        condition="MACH:sweep, REmi:2.3, ALPHA:0.0",
        values="0.1,0.2,0.3",
    )
    assert _names(workspace, matrix) == [
        "M100RE230AL+000",
        "M200RE230AL+000",
        "M300RE230AL+000",
    ]


def test_goal024_sweep_any_variable_a_reynolds_sweep_plans_and_names_its_points(tmp_path):
    """REmi:sweep, the constraint that solves for density: three points, three names."""
    workspace, matrix = _matrix(
        tmp_path,
        condition="MACH:0.2, REmi:sweep, ALPHA:0.0",
        values="2.3,4.6",
    )
    assert _names(workspace, matrix) == ["M200RE230AL+000", "M200RE460AL+000"]


def test_goal024_sweep_any_variable_an_altitude_sweep_plans_and_names_its_points(tmp_path):
    """ALTFT:sweep, which moves the pressure and the temperature with it."""
    workspace, matrix = _matrix(
        tmp_path,
        condition="MACH:0.2, ALTFT:sweep, ALPHA:0.0",
        values="0,10000",
    )
    assert _names(workspace, matrix) == ["M200ALT00000AL+000", "M200ALT10000AL+000"]


@pytest.mark.requirement("FR-104")
def test_goal024_sweep_any_variable_each_point_carries_its_own_resolved_state(tmp_path):
    """The half that matters: the points differ in the FLOW, not only in the name.

    A Mach sweep at a fixed Reynolds number moves the velocity AND the density,
    because the Reynolds number is what fixes the density. Resolving the row
    once would give every point the first point's numbers, and the names would
    still come out distinct: that is the defect this asserts against.
    """
    workspace, matrix = _matrix(
        tmp_path,
        condition="MACH:sweep, REmi:2.3, ALPHA:0.0",
        values="0.1,0.3",
    )
    (case,) = _resolved(workspace, matrix).campaign.sims
    states = [case.point_states[key] for key in sorted(case.point_states)]
    assert len(states) == 2, case.point_states
    # The Mach number a state carries is the RESOLVED one, taken against the
    # speed of sound of that state, so it is the stated value to within the
    # arithmetic and not the stated string.
    assert [state.mach for state in states] == pytest.approx([0.1, 0.3])
    velocities = [state.fluid.velocity_m_per_s for state in states]
    assert velocities[1] > velocities[0] * 2.5, velocities
    densities = [state.fluid.density_kg_m3 for state in states]
    assert densities[0] > densities[1] * 2.5, (
        f"at a held Reynolds number the density falls as the velocity rises; got {densities}"
    )
    # The case the run hands the builder is the case AT the point, so what the
    # script carries is the point's own state and not the row's.
    from pyflightstream.cases import case_at_point

    at_fast = case_at_point(case, {"MACH": 0.3, "alpha": 0.0})
    at_slow = case_at_point(case, {"MACH": 0.1, "alpha": 0.0})
    assert at_fast.mach == pytest.approx(0.3)
    assert at_slow.mach == pytest.approx(0.1)
    assert at_fast.flight_condition["MACH"] == 0.3
    assert at_slow.flight_condition["MACH"] == 0.1
    assert at_fast.fluid.velocity_m_per_s > at_slow.fluid.velocity_m_per_s * 2.5


def test_goal024_sweep_any_variable_the_emitted_script_states_the_point_s_own_flow(tmp_path):
    """Through the workflow: the fluid block of each script carries that point's numbers."""
    workspace, matrix = _matrix(
        tmp_path,
        condition="MACH:sweep, REmi:2.3, ALPHA:0.0",
        values="0.1,0.3",
    )
    # A ROW THAT SWEEPS THE FLOW IS ONE JOB PER POINT: the air state is a setup
    # command the solver takes before it is initialised, so a warm sweep cannot
    # carry two of them. Each point therefore has its own script, and what is
    # asserted is that each states its own air.
    from pyflightstream.cases.workflows import workflow_registry
    from pyflightstream.run.matrix import run_matrix
    from tests.tier1_offline.test_matrix_run import (
        WRITES_EVERY_EXPORT,
        CountingStub,
        converged,
    )

    run_matrix(
        matrix,
        workspace,
        name="swept",
        default_fs_version="26.120",
        recipes=RECIPES,
        recipe_registry=workflow_registry(),
        assess=converged,
        executor=CountingStub(WRITES_EVERY_EXPORT),
    )
    scripts = sorted((workspace.sim_dir("3207") / "scripts").glob("*.txt"))
    assert [path.stem for path in scripts] == [
        "P3207-M100RE230AL+000",
        "P3207-M300RE230AL+000",
    ], scripts
    slow_text, fast_text = (path.read_text(encoding="utf-8") for path in scripts)
    slow = float(_every_value(slow_text, "SOLVER_SET_VELOCITY")[0])
    fast = float(_every_value(fast_text, "SOLVER_SET_VELOCITY")[0])
    assert fast > slow * 2.5, (slow, fast)
    # The DENSITY moves with it, because the Reynolds number is held and it is
    # the density that solves for it.
    slow_rho = float(_every_value(slow_text, "DENSITY")[0])
    fast_rho = float(_every_value(fast_text, "DENSITY")[0])
    assert slow_rho > fast_rho * 2.5, (slow_rho, fast_rho)


def _every_value(text: str, command: str) -> list[str]:
    """Return the value of every occurrence of ``command`` in a script.

    The emitter writes some commands with their value on the same line
    (``SOLVER_SET_VELOCITY 34.029``) and some with it on the next, so both
    shapes are read here rather than one of them being assumed.
    """
    lines = [line.strip() for line in text.splitlines()]
    values = []
    for index, line in enumerate(lines):
        head, _, tail = line.partition(" ")
        if head != command:
            continue
        if tail:
            values.append(tail.strip())
        elif index + 1 < len(lines):
            values.append(lines[index + 1])
    if not values:
        raise AssertionError(f"{command} is not in the script")
    return values


def test_goal024_sweep_any_variable_a_key_outside_the_cell_is_still_refused_by_name(tmp_path):
    """Widening the set is not opening it: a key the cell has no meaning for is refused."""
    workspace, matrix = _matrix(
        tmp_path,
        condition="MACH:0.2, REmi:2.3, ALPHA:0.0",
        values="1,2",
    )
    text = matrix.read_text(encoding="utf-8")
    matrix.write_text(text.replace("REmi:2.3", "NOT_A_KEY:sweep"), encoding="utf-8")
    with pytest.raises(MatrixError, match="NOT_A_KEY"):
        read_matrix(matrix)


def test_goal024_sweep_any_variable_a_row_still_sweeps_one_variable(tmp_path):
    """Two swept keys are refused by name, as they were before the set widened."""
    workspace, matrix = _matrix(
        tmp_path,
        condition="MACH:sweep, REmi:sweep, ALPHA:0.0",
        values="0.1,0.2",
    )
    with pytest.raises(MatrixError, match="MACH, REmi"):
        read_matrix(matrix)


def test_goal024_sweep_any_variable_a_campaign_written_in_python_sweeps_them_too(tmp_path):
    """The library takes the same axes: the matrix is one door into the sweep, not the only one."""
    workspace, matrix = _matrix(
        tmp_path,
        condition="MACH:sweep, REmi:2.3, ALPHA:0.0",
        values="0.1,0.2",
    )
    campaign = to_campaign(
        matrix,
        name="swept",
        fs_version="26.120",
        fs_exe="C:/fs/FS.exe",
        recipes=RECIPES,
        require_outputs=False,
    )
    (case,) = campaign.sims
    assert case.sweep.type == "MACH"
    assert [point["MACH"] for point in case.sweep.points()] == [0.1, 0.2]


def test_goal024_sweep_any_variable_a_body_rate_sweeps_too(tmp_path):
    """A rate is a variable of the cell like any other, so it sweeps like any other.

    The cluster's own case: hold the flow, vary the pull-up. The points differ
    in the FREE STREAM rather than in the air, so each is named for its rate.
    """
    workspace, matrix = _matrix(
        tmp_path,
        condition="MACH:0.2, REmi:2.3, ALPHA:0.0, pitch_rate:sweep",
        values="0.0,4.0",
    )
    reference = workspace.inputs_dir / "references" / "r003.toml"
    reference.write_text(reference.read_text(encoding="utf-8") + AXES, encoding="utf-8")
    assert _names(workspace, matrix) == ["M200RE230AL+000Q+000", "M200RE230AL+000Q+040"]


def test_f5_0304_fr104_each_point_state_follows_the_gas_law_and_its_own_mach(tmp_path):
    """FR-104: per point, velocity = Mach x the state's own speed of sound, p = rho R T."""
    workspace, matrix = _matrix(
        tmp_path,
        condition="MACH:sweep, REmi:2.3, ALPHA:0.0",
        values="0.1,0.3",
    )
    (case,) = _resolved(workspace, matrix).campaign.sims
    states = [case.point_states[key] for key in sorted(case.point_states)]
    assert len(states) == 2
    gas_constant = 287.05287
    for state, mach in zip(states, (0.1, 0.3), strict=True):
        fluid = state.fluid
        assert fluid.velocity_m_per_s == pytest.approx(
            mach * (1.4 * gas_constant * fluid.temperature_k) ** 0.5, rel=2e-3
        )
        assert fluid.pressure_pa == pytest.approx(
            fluid.density_kg_m3 * gas_constant * fluid.temperature_k, rel=2e-3
        )


# P0581-JSWEEP: farfield output planning reads a concrete rotor point.


def _jsweep_fixture(tmp_path: Path, axis: str, values: str) -> tuple[CampaignWorkspace, Path]:
    workspace = CampaignWorkspace.init(tmp_path / "campaign")
    inputs = workspace.inputs_dir
    (inputs / "references/r001.toml").write_text(
        "area_m2 = 1.0\nchord_m = 1.0\nspan_m = 2.0\n"
        '[ROTOR]\nkind = "rotor"\naxis = "X"\nrpm_sign = 1\n'
        'diameter_m = 2.0\nfamilies_blades = ["Blade1"]\n'
        'blade1 = {azimuth_deg = 0.0, zero = "Z"}\n',
        encoding="utf-8",
    )
    (inputs / "setups/s001.toml").write_text("iterations = 10\n", encoding="utf-8")
    (inputs / "pproc/p001.toml").write_text(
        '[groups]\n"1" = "all"\n[[farfields]]\nname = "wake"\n'
        'variant = "wake"\nexport_type = "export_window"\n',
        encoding="utf-8",
    )
    saved_mesh_fixture(inputs / "geometries/rotor.fsm", ["Blade1"])
    condition = {"TASmps": "30", "REmi": "1.2", "ALPHA": "0", "BETA": "0"}
    if axis != "NONE":
        condition["RPM" if axis != "ADVANCE_RATIO" else "ADVANCE_RATIO"] = "1200"
        condition[axis] = "sweep"
    else:
        condition["ALPHA"] = "sweep"
    row = {
        "POL": "1001",
        "HIDDEN": "1",
        "RUN": "1",
        "AIRCRAFT": "RotorRig",
        "FLIGHT_CONDITION": ", ".join(f"{key}:{value}" for key, value in condition.items()),
        "SWEEP_VALUES": values,
        "GEOMETRY": "rotor.fsm",
        "REF": "r001",
        "SET": "s001",
        "PPROC": "p001",
        "FS_BUILD": "26.127",
        "WORKFLOW": "unsteady_rotor",
        "VAR_NAMES_VALUES": "CLOCK_MOTION: ROTOR / MOTIONS: {MOVING_BC_ALIAS: ROTOR} / "
        "DELTA_THETA: 5 / REVOLUTIONS: 2 / LAST_REVS_AVG: 1 / EXPORT_UNSTEADY_LAST_REV: 1",
    }
    matrix = workspace.root / "rotor.fs"
    matrix.write_text(
        " | ".join(MATRIX_COLUMNS)
        + "\n"
        + " | ".join(row.get(key, "-") for key in MATRIX_COLUMNS)
        + "\n",
        encoding="utf-8",
    )
    return workspace, matrix


@pytest.mark.parametrize(
    ("axis", "values", "expected_rpm"),
    [
        ("ADVANCE_RATIO", "0.8,1,1.4", [1125, 900, 642.8571]),
        ("RPM", "900,1200,1800", [900, 1200, 1800]),
        ("TASmps", "20,30,40", [1200, 1200, 1200]),
        ("MACH", "0.1,0.2,0.3", [1200, 1200, 1200]),
        ("REmi", "1,2,3", [1200, 1200, 1200]),
        ("ALPHA", "0,2,4", [1200, 1200, 1200]),
        ("BETA", "0,2,4", [1200, 1200, 1200]),
    ],
    ids=lambda value: f"P0581-JSWEEP-{value}" if isinstance(value, str) else None,
)
def test_p0581_jsweep_plans_and_emits_each_points_own_rotor_speed(
    tmp_path, axis, values, expected_rpm
):
    workspace, matrix = _jsweep_fixture(tmp_path, axis, values)
    # A Mach sweep states its velocity through MACH alone.
    if axis == "MACH":
        matrix.write_text(
            matrix.read_text(encoding="utf-8").replace("TASmps:30, ", ""), encoding="utf-8"
        )
    options = {"name": "rotor", "recipes": {}, "fs_exe": "unused-solver.exe"}
    try:
        plan = plan_matrix(
            matrix,
            workspace,
            default_fs_version="26.127",
            write_plan=False,
            recipe_registry=workflow_registry(),
            **options,
        )
    except CampaignConfigError as exc:
        raise AssertionError(f"The {axis} sweep states its rotor speed: {exc}") from exc
    assert [point.status for point in plan.points] == [PlanStatus.READY] * 3, plan.summary()
    resolved = resolve_matrix(matrix, workspace, fs_version="26.127", **options)
    (case,) = resolved.campaign.sims
    speeds = []
    for point, expected in zip(case.sweep.points(), expected_rpm, strict=True):
        concrete = case_at_point(case, point)
        if axis == "ADVANCE_RATIO":
            assert concrete.point["advance_ratio"] == point["advance_ratio"]
        script = Script("26.127")
        build_script(concrete, script)
        emitted = [
            line.split()
            for line in script.render().splitlines()
            if line.startswith("SET_MOTION_ROTOR_RPM ")
        ]
        assert [float(line[2]) for line in emitted] == pytest.approx([expected])
        speeds.append(float(emitted[0][2]))
    assert speeds == pytest.approx(expected_rpm)


def test_p0581_jsweep_a_row_stating_neither_speed_form_is_still_refused(tmp_path):
    workspace, matrix = _jsweep_fixture(tmp_path, "NONE", "0,2,4")
    with pytest.raises(CampaignConfigError, match="states no rotor speed"):
        plan_matrix(
            matrix,
            workspace,
            name="rotor",
            recipes={},
            fs_exe="unused-solver.exe",
            default_fs_version="26.127",
            write_plan=False,
        )


SEA = "WATER-LIQUID-SEA"


def _medium(
    tmp_path,
    *,
    setup="",
    condition="TASmps:sweep, ALPHA:0",
    values="4,8",
    cell="",
    version="27.060",
):
    workspace, matrix = _matrix(tmp_path, condition=condition, values=values, cell=cell)
    matrix.write_text(matrix.read_text().replace("26.120", version))
    (workspace.inputs_dir / "setups/s002.toml").write_text(setup, encoding="utf-8")
    return workspace, matrix


def _wet_plan(tmp_path, **kw):
    workspace, matrix = _medium(tmp_path, **kw)
    return resolve_matrix(
        matrix,
        workspace,
        name="water",
        fs_version=kw.get("version", "27.060"),
        fs_exe="offline.exe",
        recipes=RECIPES,
    ).campaign.sims[0]


def _fluid_script(case, version="27.060"):
    script = Script(version)
    build_script(case_at_point(case, next(iter(case.sweep.points()))), script)
    return script.render()


@pytest.mark.requirement("FR-3848")
def test_p0590_fluid_selection(tmp_path):
    case = _wet_plan(tmp_path, cell="fluid:water-liquid-sea")
    text = _fluid_script(case)
    assert "SET_FLUID WATER-LIQUID-SEA" in text
    assert "FLUID_PROPERTIES" not in text
    assert case.fluid.density_kg_m3 == 1022
    assert case.fluid.velocity_m_per_s == 4


@pytest.mark.requirement("FR-3849")
@pytest.mark.parametrize(
    ("name", "rho", "mu"),
    [
        (SEA, 1022, 0.0010000000474974513),
        ("WATER-LIQUID-PURE", 1000, 0.0010000000474974513),
        ("WATER-GAS-VAPOR", 1.2699999809265137, 1.2999999853491317e-05),
    ],
)
def test_p0590_measured_states(tmp_path, name, rho, mu):
    case = _wet_plan(tmp_path, setup=f'fluid="{name}"')
    assert case.fluid.density_kg_m3 == rho
    assert case.fluid.viscosity_pa_s == mu
    assert case.fluid.pressure_pa == 101000
    assert case.fluid.temperature_k == 283
    assert case.fluid.heat_capacity_ratio == 1.4
    for point in case.sweep.points():
        concrete = case_at_point(case, point)
        assert concrete.fluid.density_kg_m3 == rho
        assert concrete.reynolds == pytest.approx(rho * concrete.velocity * 1.2 / mu)


@pytest.mark.requirement("FR-3849")
def test_p0590_pinned_water(tmp_path):
    case = _wet_plan(
        tmp_path,
        setup=f'fluid="{SEA}"\n[flight_condition]\nPPA=99000',
        condition="TASmps:sweep, RHOkgm3:990, MUPas:0.003, TK:270",
    )
    text = _fluid_script(case)
    assert text.index("SET_FLUID") < text.index("FLUID_PROPERTIES")
    for name, value in (
        ("DENSITY", 990),
        ("PRESSURE", 99000),
        ("TEMPERATURE", 270),
        ("VISCOSITY", 0.003),
        ("SPECIFIC_HEAT_RATIO", 1.4),
    ):
        assert [float(v) for v in _every_value(text, name)] == [value], name
    assert case.fluid.temperature_k == 270
    assert case.fluid.pressure_pa == 99000
    assert case.fluid.viscosity_pa_s == 0.003


@pytest.mark.requirement("FR-3850")
@pytest.mark.parametrize("key", ["MACH", "REmi", "ALTFT", "dISA", "ASMPS", "TK"])
def test_p0590_water_keys(tmp_path, key):
    from pyflightstream._errors import PyflightstreamError

    with pytest.raises(PyflightstreamError, match=key):
        _wet_plan(tmp_path, setup=f'fluid="{SEA}"', condition=f"TASmps:sweep, {key}:1")


@pytest.mark.requirement("FR-3850")
@pytest.mark.parametrize(
    ("setup", "key"),
    [
        ('freestream_input="mach"', "freestream_input"),
        ("reference_mach=0.1", "reference_mach"),
        ('solver_model="SUBSONIC_PRANDTL_GLAUERT"', "solver_model"),
    ],
)
def test_p0590_water_settings(tmp_path, setup, key):
    from pyflightstream._errors import PyflightstreamError

    with pytest.raises(PyflightstreamError, match=key):
        _wet_plan(tmp_path, setup=f'fluid="{SEA}"\n' + setup)


@pytest.mark.requirement("FR-3848")
def test_p0590_water_build(tmp_path):
    from pyflightstream._errors import PyflightstreamError

    with pytest.raises(PyflightstreamError, match="26.120.*27.060"):
        _wet_plan(tmp_path, setup=f'fluid="{SEA}"', version="26.120")


@pytest.mark.requirement("FR-3848")
def test_p0590_air_pins(tmp_path):
    from pyflightstream._errors import PyflightstreamError

    with pytest.raises(PyflightstreamError, match="MUPas"):
        _wet_plan(tmp_path, setup="[flight_condition]\nMUPas=0.00002", cell="fluid:" + SEA)


@pytest.mark.requirement("FR-3848")
def test_p0590_air_identity(tmp_path):
    base = _wet_plan(tmp_path, condition="TASmps:sweep, ALTFT:0, ALPHA:0")
    assert _fluid_script(base, "26.120") == _fluid_script(
        base.model_copy(update={"solver": base.solver.model_copy(update={"fluid": "AIR"})}),
        "26.120",
    )
    air = _fluid_script(
        base.model_copy(update={"solver": base.solver.model_copy(update={"fluid": "AIR"})})
    )
    assert air.replace("SET_FLUID AIR\n", "") == _fluid_script(base)
    assert "SET_FLUID AIR" in air


@pytest.mark.requirement("FR-3849")
def test_p0590_water_records(tmp_path):
    from types import SimpleNamespace

    from pyflightstream.post._condition import point_condition, point_state
    from pyflightstream.run.matrix import run_matrix
    from tests.tier1_offline.test_matrix_run import WRITES_EVERY_EXPORT, CountingStub, converged

    workspace, matrix = _medium(tmp_path, setup=f'fluid="{SEA}"')
    run_matrix(
        matrix,
        workspace,
        name="water",
        default_fs_version="27.060",
        fs_exe="offline.exe",
        recipes=RECIPES,
        recipe_registry=workflow_registry(),
        assess=converged,
        executor=CountingStub(WRITES_EVERY_EXPORT),
    )
    records = workspace.read_manifest()
    assert len(records) == 2
    for record in records:
        assert record.fluid == SEA
        assert record.density_kg_m3 == 1022
        state = point_state(record)
        assert state.density_kg_m3 == 1022
        condition = point_condition(
            SimpleNamespace(point=record.point, state=state, loads=None), mach=0.024
        )
        assert condition["FLUID"] == SEA
        assert condition["MACH"] == "NA"
        assert condition["RHO"] == 1022


@pytest.mark.requirement("FR-3849")
def test_p0590_water_rebuild(tmp_path):
    from pyflightstream.run.records import assemble_records
    from tests.tier1_offline.test_p0320_b3_post_records import _from_sims_workspace

    workspace = _from_sims_workspace(tmp_path, printed_velocity="8.000")
    matrix = workspace.root / "matriz.fs"
    row = (
        matrix.read_text()
        .replace("26.123", "27.060")
        .replace("MACH:0.2, REmi:11.7716754", "TASmps:8.0")
    )
    matrix.write_text(row)
    (workspace.inputs_dir / "setups/s001.toml").write_text(f'fluid="{SEA}"')
    records, refusals = assemble_records(workspace.root, "matriz")
    assert records, refusals
    water = [record for record in records if record.sim_id == "6001"]
    assert water
    assert all(record.fluid == SEA and record.density_kg_m3 == 1022.0 for record in water)


@pytest.mark.requirement("FR-3848")
def test_p0590_cell_agrees(tmp_path):
    from pyflightstream._errors import PyflightstreamError

    with pytest.raises(PyflightstreamError, match="fluid"):
        _wet_plan(tmp_path, setup=f'fluid="{SEA}"', cell="fluid:AIR")


@pytest.mark.requirement("FR-3849")
def test_p0590_run_block_water():
    from pyflightstream.post._run_block import run_block_row

    block = run_block_row(
        pol="091",
        point_id=1,
        point="V0040",
        run_type="steady",
        condition={"FLUID": SEA, "MACH": "NA", "RHO": 1022.0},
    )
    assert block["FLUID"] == SEA
    assert block["MACH"] == "NA"
    assert block["RHO"] == 1022.0


@pytest.mark.requirement("FR-3850")
def test_p0590_unmeasured_water(tmp_path):
    from pyflightstream._errors import PyflightstreamError

    with pytest.raises(PyflightstreamError, match="fluid"):
        _wet_plan(tmp_path, setup='fluid="WATER-LIQUID-UNKNOWN"')


@pytest.mark.requirement("FR-3849")
def test_p0590_water_forces(tmp_path):
    from types import SimpleNamespace

    from pyflightstream.post._condition import _q_ref
    from pyflightstream.post._family_polar import steady_family_loads
    from pyflightstream.post._reduction_stage import _flow
    from pyflightstream.post.rotor_table import _rotor_coefficients

    case = _wet_plan(tmp_path, setup=f'fluid="{SEA}"')
    for point in case.sweep.points():
        wet = case_at_point(case, point)
        density = wet.fluid.density_kg_m3
        velocity = wet.velocity
        load = 0.5 * 1022 * velocity**2 * 2
        surface = {"Cx": 0.0, "Cy": 0.0, "Cz": 1.0, "CMx": 0.0, "CMy": 0.0, "CMz": 0.0}
        family = steady_family_loads(
            {"foil": surface}, density_kg_m3=density, vref_m_s=velocity, sref_m2=2, cref_m=1
        )
        assert family["foil"][0][2] == pytest.approx(load)
        coefficients = _rotor_coefficients(
            thrust_n=load,
            torque_nm=1,
            rps=2,
            diameter_m=1,
            density_kg_m3=density,
            speed_m_s=velocity,
        )
        assert float(coefficients["CT"]) * 1022 * 2**2 == pytest.approx(load)
        report = SimpleNamespace(
            freestream_velocity_m_s=velocity,
            reference_velocity_m_s=None,
            angle_of_attack_deg=0,
            sideslip_deg=0,
        )
        sample = SimpleNamespace(state=wet.fluid, loads=report)
        rho, speed, _, _ = _flow(sample)
        assert _q_ref(sample, rho) * 2 == pytest.approx(load)
        assert speed == velocity


@pytest.mark.requirement("FR-3849")
def test_p0590_water_mach_columns():
    from pyflightstream.post._run_block import RotorRunValues, run_block_row

    rotor = RotorRunValues(1, 2.0, 0.0, 0.0, rpm=120, mtip=0.35, mhel=0.36)
    block = run_block_row(
        pol="091",
        point_id=1,
        point="V0040",
        run_type="steady",
        condition={"FLUID": SEA, "MACH": 0.03},
        rotors=(rotor,),
    )
    for column in ("MACH", "MTIP1", "MHEL1"):
        assert block[column] == "NA"
