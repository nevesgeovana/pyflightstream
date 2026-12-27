"""Tier 1, 0.42.0 P2-1b: workflow declarations of outputs and the job clock.

Pipeline role: guards on :mod:`pyflightstream.cases.workflows` (FR-51, FR-98, FR-160).
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from pyflightstream.cases import PprocSpec
from pyflightstream.cases.workflows import (
    WALLTIME_CLOCK_ACTION,
    WALLTIME_CLOCK_PROGRAM,
    WALLTIME_CLOCK_STATE,
    WALLTIME_CLOCK_TEMPLATE,
    WALLTIME_STOP_SCRIPT,
    additional_outputs,
    job_start_state,
)
from pyflightstream.run import _points
from pyflightstream.run._executors import LocalExecutor


@pytest.mark.parametrize("unsteady", [False, True])
def test_p0420_an_additional_extraction_declares_the_native_tecplot_it_writes(unsteady):
    """PFS-2119.022: singularity_strength on adds the native Tecplot, off leaves it out."""
    on = PprocSpec.model_validate({"singularity_strength": True})
    off = PprocSpec.model_validate({})
    declared = additional_outputs(on, stem="P", unsteady=unsteady)
    # right after the Tecplot and the VTK it is written from, as a run's own declaration
    assert declared[declared.index("P.dat") + 1 : declared.index("P.dat") + 3] == (
        "P.vtk",
        "P_native_tecplot.dat",
    )
    assert not any(
        "native_tecplot" in name for name in additional_outputs(off, stem="P", unsteady=unsteady)
    )


# ---------------------------------------------------------------- PFS-2119.023


def _run_the_clock(folder: Path, *, state: dict | None, deadline: float) -> dict:
    """Write the clock program, optionally a state before it, run it once and read the state."""
    program = folder / WALLTIME_CLOCK_PROGRAM
    program.parent.mkdir(parents=True)
    program.write_text(
        WALLTIME_CLOCK_TEMPLATE.format(
            sim="9001",
            state_name=Path(WALLTIME_CLOCK_STATE).name,
            stop_name=Path(WALLTIME_STOP_SCRIPT).name,
            deadline=deadline,
            stop_text="CLOSE_FLIGHTSTREAM\n",
        ),
        encoding="utf-8",
    )
    if state is not None:
        (folder / WALLTIME_CLOCK_STATE).write_text(json.dumps(state), encoding="utf-8")
    subprocess.run(
        [sys.executable, str(program)], cwd=folder, check=True, timeout=30, env=dict(os.environ)
    )
    return json.loads((folder / WALLTIME_CLOCK_STATE).read_text(encoding="utf-8"))


def test_p0420_a_clock_given_the_job_start_counts_the_time_before_the_first_step(tmp_path):
    """PFS-2119.023: with the origin before the first call, the pre-march time is on the clock."""
    launched = time.time() - 100.0
    state = _run_the_clock(
        tmp_path / "given", state=json.loads(job_start_state(launched)), deadline=50.0
    )
    assert state["origin"] == "job-start" and state["first_invocation_offset_s"] >= 100.0
    assert state["fired"] and state["stopped_at"]["elapsed_s"] >= 100.0
    assert (tmp_path / "given" / WALLTIME_STOP_SCRIPT).is_file()


def test_p0420_a_clock_given_nothing_starts_at_its_first_invocation_and_says_so(tmp_path):
    """Control: no origin, the first call starts the clock and the state names that origin."""
    state = _run_the_clock(tmp_path / "bare", state=None, deadline=1e6)
    assert state["origin"] == "first-invocation" and "first_invocation_offset_s" not in state
    assert not state["fired"] and state["elapsed_s"] < 60.0


def test_p0420_the_origin_survives_the_next_invocations(tmp_path):
    folder = tmp_path / "twice"
    first = _run_the_clock(
        folder, state=json.loads(job_start_state(time.time() - 5.0)), deadline=1e6
    )
    subprocess.run(
        [sys.executable, str(folder / WALLTIME_CLOCK_PROGRAM)],
        cwd=folder,
        check=True,
        timeout=30,
        env=dict(os.environ),
    )
    second = json.loads((folder / WALLTIME_CLOCK_STATE).read_text(encoding="utf-8"))
    assert second["started_at"] == first["started_at"] and second["steps"] == 2
    assert second["first_invocation_offset_s"] == first["first_invocation_offset_s"]


def test_p0430_a_calendar_jump_between_steps_does_not_stop_the_run(tmp_path):
    """F-764: elapsed time adds the monotonic clock between invocations, not calendar time.

    The last invocation ran 10 s into the job; the calendar was then set ten hours
    forward. The clock read ten hours elapsed and stopped a run with an hour to go;
    it now adds the monotonic interval. Where the monotonic clock went back (a
    restart between invocations) the calendar interval stands in.
    """
    now = time.time()
    last = {
        "started_at": now - 36000.0,
        "steps": 3,
        "fired": False,
        "origin": "job-start",
        "first_invocation_offset_s": 1.0,
        "elapsed_s": 10.0,
        "mono": time.monotonic(),
        "wall": now - 36000.0,
    }
    jumped = _run_the_clock(tmp_path / "jumped", state=last, deadline=3600.0)
    assert not jumped["fired"] and 10.0 <= jumped["elapsed_s"] < 60.0, jumped
    assert jumped["steps"] == 4 and jumped["started_at"] == last["started_at"]
    rebooted = _run_the_clock(
        tmp_path / "rebooted",
        state={**last, "mono": time.monotonic() + 1e9, "wall": now - 20.0},
        deadline=3600.0,
    )
    assert not rebooted["fired"] and 30.0 <= rebooted["elapsed_s"] < 90.0, rebooted


# ---------------------------------------------------------------- PFS-2130.030


@pytest.mark.parametrize(
    "probes,creation",
    [
        (
            [
                {
                    "kind": "instantaneous",
                    "frame": "REFERENCE",
                    "field_formats": ["vtk"],
                    "rectangles": [
                        {
                            "origin": [0, -1, -2],
                            "along_u": [0, 1, -2],
                            "along_v": [0, -1, 2],
                            "points_u": 2,
                            "points_v": 2,
                        }
                    ],
                }
            ],
            "NEW_PROBE_POINT",
        ),
        (
            [
                {
                    "kind": "instantaneous",
                    "frame": "MRP",
                    "parameters": ["MACH"],
                    "points": 2,
                    "lines": [{"start": [0, 0, 0], "end": [1, 0, 0]}],
                }
            ],
            "NEW_PROBE_LINE",
        ),
    ],
    ids=["points", "line"],
)
def test_p0420_a_grouped_steady_job_deletes_the_probe_points_before_it_creates_them_again(
    tmp_path, probes, creation
):
    """PFS-2130.030: every block of a steady polar creates its probes once, after a delete.

    The points persist across REMOVE_INITIALIZATION as the sections do, so a block that
    created them again without a delete would export each point once per earlier block.
    The job text counts creations per block; the licensed probe that settles whether the
    delete (this) or dropping the creations is right is listed in the lane report.
    """
    from pyflightstream.cases.workflows import build_script
    from pyflightstream.cases.workflows._batch_script import JobPolar, assemble_job, job_point
    from pyflightstream.script import Script
    from tests.tier1_offline.test_workflows import _wb_geometry, _with_pproc, steady_case

    pproc = PprocSpec.model_validate({"groups": {"1": "all"}, "probes": probes})
    case = _with_pproc(steady_case(), _wb_geometry(tmp_path), pproc=pproc)
    points = []
    for alpha in (0, 2, 4):
        stem = f"P1-AL{alpha}"
        point_case = case.model_copy(
            update={
                "sim_id": "1",
                "point": {"alpha": float(alpha)},
                "outputs": [f"{stem}.txt", f"{stem}_probes.txt"],
            }
        )
        script = Script("26.124")
        with pytest.warns():
            build_script(point_case, script)
        points.append(
            job_point(
                point_case,
                run_id=f"m/sim_1/{stem}",
                text=script.render(),
                datapoint_dir=tmp_path / "1" / stem,
                version="26.124",
            )
        )
    job = assemble_job(
        [JobPolar("1", tuple(points))],
        kind="batch",
        version="26.124",
        job_log=None,
        job_dir=tmp_path,
    )
    lines = job.text.splitlines()
    assert len(job.blocks) == 3
    for block in job.blocks:
        mine = lines[block.first_line - 1 : block.last_line]
        made = [i for i, line in enumerate(mine) if line.startswith(creation)]
        assert made, "the block creates its probes"
        deleted = [i for i, line in enumerate(mine) if line == "DELETE_PROBE_POINTS"]
        assert deleted == [min(deleted)] and deleted[0] < made[0]
        assert sum(line == "UPDATE_PROBE_POINTS" for line in mine) == 1


# ---------------------------------------------------------------- PFS-2117.018


@pytest.mark.parametrize(
    "outputs,missing",
    [
        (["P.txt", "P.dat", "P_cp.txt"], "the VTK surface export"),
        (["P.txt", "P.vtk"], "the section-coordinate export"),
        (["P.txt"], "the section-coordinate export (the _cp.txt file) and the VTK"),
    ],
)
def test_p0420_the_boundary_layer_build_guard_asks_for_what_the_post_reads(
    tmp_path, outputs, missing
):
    """PFS-2117.018: VTK specifically, and the _cp.txt export; a Tecplot surface is not enough."""
    from pyflightstream.cases import CampaignConfigError
    from pyflightstream.cases.workflows import build_script
    from pyflightstream.script import Script
    from tests.tier1_offline.test_workflows import _wb_geometry, _with_pproc, steady_case

    case = _with_pproc(steady_case(), _wb_geometry(tmp_path))
    case.pproc.products.boundary_layer_integrals = True
    case = case.model_copy(update={"sim_id": "9001", "outputs": outputs})
    with pytest.raises(CampaignConfigError, match="boundary_layer_integrals requires") as refusal:
        build_script(case, Script("26.124"))
    text = str(refusal.value)
    assert missing in text and "'9001'" in text and "plan the point again" in text


def test_p0420_the_boundary_layer_post_refusals_spell_it_out_and_name_a_remedy(tmp_path):
    """PFS-2117.018: no 'BL' jargon, and every refusal of a missing export says what to do."""
    from pyflightstream.post import boundary_layer

    record = SimpleNamespace(outputs=["P.txt"], outputs_sha256={}, run_id="r")
    pproc = SimpleNamespace(products=SimpleNamespace(boundary_layer_integrals=True))
    skipped: dict[str, str] = {}
    written = boundary_layer.write_boundary_layer_products(
        sim_dir=tmp_path,
        record=record,
        stem="P",
        out=tmp_path,
        target=lambda path: path,
        skipped=skipped,
        step=None,
        pproc=pproc,
    )
    assert written == ([], {})
    (reason,) = skipped.values()
    assert "boundary-layer product needs one recorded P.vtk; found 0" in reason
    assert "BL " not in reason and "run" in reason and "again" in reason
    source = Path(boundary_layer.__file__).read_text(encoding="utf-8")
    assert "BL " not in source.replace("BL_COLUMNS", "")


def _job(tmp_path, executor, *, clock: bool):
    action = SimpleNamespace(name=WALLTIME_CLOCK_ACTION if clock else "other")
    return SimpleNamespace(
        executor=executor, work_dir=tmp_path, script=SimpleNamespace(unsteady_actions=[action])
    )


def test_p0420_a_local_run_writes_the_job_start_before_launching_the_solver(tmp_path):
    """The run layer hands the clock its origin; a scheduler-bound or clockless job gets none."""
    (tmp_path / "actions").mkdir()
    before = time.time()
    _points.start_the_wall_clock(_job(tmp_path, LocalExecutor(sys.executable), clock=True))
    written = json.loads((tmp_path / WALLTIME_CLOCK_STATE).read_text(encoding="utf-8"))
    assert before <= written["started_at"] <= time.time() and written["fired"] is False
    (tmp_path / WALLTIME_CLOCK_STATE).unlink()
    _points.start_the_wall_clock(_job(tmp_path, LocalExecutor(sys.executable), clock=False))
    _points.start_the_wall_clock(_job(tmp_path, SimpleNamespace(submit=True), clock=True))
    assert not (tmp_path / WALLTIME_CLOCK_STATE).exists()


def test_f5_0102_f030_a_stopped_rotor_on_an_explicit_clock_warns_instead_of_dividing_by_zero():
    """F-030: the plan's wake warnings on a rotor at rest name the length they cannot say."""
    from pyflightstream.cases.workflows._freestream import wake_termination_of, wake_warnings
    from tests.tier1_offline.test_workflows import rotor_case

    wake = wake_termination_of(rotor_case(RPM="0", VELOCITY="30.0"))
    assert wake.dtheta_rad == 0.0
    warnings_ = wake_warnings("row", wake)
    assert any("zero speed" in line for line in warnings_), warnings_


def test_f5_0102_f031_an_all_surface_distribution_counts_every_boundary():
    """F-031: duplicate-named boundaries are in the file's count, not in the label inventory."""
    from pyflightstream.cases import PprocSpec, ReferenceData
    from pyflightstream.cases.workflows import build_script
    from pyflightstream.script import Script
    from tests.tier1_offline.test_workflows import steady_case

    pproc = PprocSpec.model_validate(
        {
            "sections": {
                "count": 1,
                "distributions": [{"families": "all", "frame": "MRP", "planes": ["XZ"]}],
            }
        }
    )
    reference = ReferenceData(area=1.0, length=1.0, moment_point_m=(0.0, 0.0, 0.0))
    case = steady_case().model_copy(
        update={"pproc": pproc, "pproc_id": "p001", "reference": reference}
    )
    script = Script("26.124")
    # names A, D, D: the label inventory holds only A, the file holds three boundaries
    script.declare_existing(boundaries={"A": 1})
    script.declare_existing(boundaries=2)
    build_script(case, script)
    lines = script.render().splitlines()
    starts = [i for i, line in enumerate(lines) if line == "NEW_SURFACE_SECTION_DISTRIBUTION"]
    assert [lines[i + 6 : i + 8] for i in starts] == [
        ["SURFACES 1", "1"],
        ["SURFACES 1", "2"],
        ["SURFACES 1", "3"],
    ]


def test_f5_0102_f752_a_hub_only_inventory_cuts_no_section_in_a_rotor_frame():
    """F-752: sections are emitted over blades only, so a hub family alone cuts none."""
    from pyflightstream.cases import PprocSpec
    from pyflightstream.cases.workflows import row_outputs
    from tests.tier1_offline.test_workflows import FIXTURE_ROTOR, rotor_case

    rotor = FIXTURE_ROTOR.model_copy(
        update={"families_general": ["Hub"], "families_blades": ["Blade1"]}
    )
    pproc = PprocSpec.model_validate(
        {
            "sections": {
                "count": 1,
                "distributions": [{"families": ["Blade1"], "frame": "SMRP", "planes": ["XZ"]}],
            }
        }
    )
    case = rotor_case().model_copy(update={"rotors": {rotor.alias: rotor}, "pproc": pproc})
    plot = "{name}_plot_cp_sections.txt"
    hub_only = row_outputs(case.model_copy(update={"inventory": ("Hub", "Fuselage")}), "unsteady")
    with_blade = row_outputs(case.model_copy(update={"inventory": ("Hub", "Blade1")}), "unsteady")
    assert plot not in hub_only
    assert plot in with_blade


def test_f5_0102_f034_duplicate_named_boundaries_are_surfaces_the_rotor_does_not_own(tmp_path):
    """F-034: two boundaries sharing a name are no label, yet the geometry holds them."""
    from pyflightstream.cases import CampaignConfigError
    from tests.tier1_offline.test_goal035_qsteady_rotor import (
        _blade_obj,
        _case,
        _lines,
        _with_obj,
    )

    def sector(inventory):
        obj = _blade_obj(tmp_path / "sector.obj", blades=1)
        return _with_obj(_case(SYMMETRY="PERIODIC"), obj, inventory)

    # the file holds Blade1, Dup, Dup
    with pytest.raises(CampaignConfigError, match="Dup.*boundary 2.*used more than once"):
        _lines(sector(("Blade1", "Dup", "Dup")))
    _lines(sector(("Blade1",)))


def test_f5_0102_f036_the_sole_rotor_with_no_selector_keeps_its_hand():
    """F-036: the one rotor the reference declares turns the way its block says."""
    from pyflightstream.cases.workflows._rows import rotor_speed
    from tests.tier1_offline.test_workflows import FIXTURE_ROTOR, rotor_case

    left = FIXTURE_ROTOR.model_copy(update={"rpm_sign": -1})
    case = rotor_case().model_copy(update={"rotors": {left.alias: left}})
    assert rotor_speed(case).rpm == pytest.approx(-1200.0)
    right = rotor_case()
    assert rotor_speed(right).rpm == pytest.approx(1200.0)


def test_f5_0102_f037_the_advance_ratio_uses_the_rotor_blocks_own_diameter():
    """F-037: n = V / (J D) with D of the rotor block, not the reference's top-level diameter."""
    from pyflightstream.cases.workflows._rows import rotor_speed
    from tests.tier1_offline.test_workflows import FIXTURE_ROTOR, rotor_case

    block = FIXTURE_ROTOR.model_copy(update={"diameter_m": 2.0})
    case = rotor_case(RPM=None, ADVANCE_RATIO="0.5", VELOCITY="30.0")
    case = case.model_copy(update={"rotors": {block.alias: block}})
    assert rotor_speed(case).rpm == pytest.approx(round(60.0 * 30.0 / (0.5 * 2.0), 4))


def test_f5_0102_f755_a_steady_sweep_refuses_a_free_body_like_a_single_point():
    """F-755: a 6DOF body authored in Python on a steady case is refused by the sweep too."""
    from pyflightstream.cases import CampaignConfigError
    from pyflightstream.cases.workflows import build_script
    from pyflightstream.cases.workflows._steady import build_steady_sweep
    from pyflightstream.script import Script
    from tests.tier1_offline.test_workflows import steady_case

    case = steady_case().model_copy(update={"sixdof": object()})
    with pytest.raises(CampaignConfigError, match="6DOF body runs on the unsteady run type"):
        build_script(case, Script("26.124"))
    with pytest.raises(CampaignConfigError, match="6DOF body runs on the unsteady run type"):
        build_steady_sweep([case], Script("26.124"))


def test_p0430_f763_a_corrupt_clock_state_is_recorded(tmp_path):
    """F-760, F-763: an unreadable state file restarts the clock AND says so in the state."""
    folder = tmp_path / "bad"
    program = folder / WALLTIME_CLOCK_PROGRAM
    program.parent.mkdir(parents=True, exist_ok=True)
    (folder / WALLTIME_CLOCK_STATE).parent.mkdir(parents=True, exist_ok=True)
    (folder / WALLTIME_CLOCK_STATE).write_text("{broken", encoding="utf-8")
    program.write_text(
        WALLTIME_CLOCK_TEMPLATE.format(
            sim="9001",
            state_name=Path(WALLTIME_CLOCK_STATE).name,
            stop_name=Path(WALLTIME_STOP_SCRIPT).name,
            deadline=1e6,
            stop_text="CLOSE_FLIGHTSTREAM",
        ),
        encoding="utf-8",
    )
    done = subprocess.run(
        [sys.executable, str(program)],
        cwd=folder,
        check=True,
        timeout=30,
        env=dict(os.environ),
        capture_output=True,
        text=True,
    )
    state = json.loads((folder / WALLTIME_CLOCK_STATE).read_text(encoding="utf-8"))
    assert "reason" in state["state_unreadable"] and "unreadable" in done.stderr


def test_p0430_f1319_the_probe_gate_states_what_the_database_records_per_command():
    """F-1319: a command recorded broken or removed is not described as manual-only."""
    from pyflightstream.cases import CampaignConfigError, SimCase, SweepAxis
    from pyflightstream.cases.workflows._gap_evidence import (
        PROBE_GATED_COMMANDS,
        command_verified,
        refuse_unprobed_commands,
    )
    from pyflightstream.script import Script

    script = Script("26.124")
    by_status: dict[str, str] = {}
    for command in PROBE_GATED_COMMANDS:
        if not command_verified(script, command):
            record = script.registry.commands[command].status_in(script.version)
            by_status.setdefault(record.status.value, command)
    assert {"documented", "broken"} <= set(by_status)
    case = SimCase(
        sim_id="7001", aircraft="Wing", sweep=SweepAxis(type="alpha", values=[0.0]), recipe="steady"
    )
    for status, command in by_status.items():
        with pytest.raises(CampaignConfigError) as refused:
            refuse_unprobed_commands(case, script, [command], capability="[streamlines]")
        text = str(refused.value)
        # the manual-only wording belongs to a documented command alone
        assert ("run by no probe" in text) == (status == "documented"), (status, text)
        if status == "broken":
            assert "broken" in text
