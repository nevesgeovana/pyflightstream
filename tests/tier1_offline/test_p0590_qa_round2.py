"""Tier 1, 0.59.0: findings of the second review of the coupling and the exported areas."""

import numpy as np
import pytest

from pyflightstream.fsi import external
from pyflightstream.workspace import RunStatus
from tests.tier1_offline import test_p0590_coupling_status as status
from tests.tier1_offline import test_p0590_modal_exchange as exchange


@pytest.mark.requirement("FR-3870")
def test_p0590_collected_structure_without_a_counter(tmp_path, monkeypatch):
    """A job with no action counter is held to the steps of its window, as a local point is."""
    from pyflightstream.run.collect import collect_once
    from tests.tier1_offline.test_collect_stage import _submitted_workspace
    from tests.tier1_offline.test_goal028_hpc_collect import _loads

    ws, sim = _submitted_workspace(tmp_path, declared=("AL+000.txt",))
    work = sim / "datapoints" / "DP-AL+000"
    work.mkdir(parents=True)
    old = ws.read_manifest()[0]
    record = old.model_copy(
        update={
            "export_window": {"time_iterations": 40, "step_offset": 160},
            "continues": "camp/sim_9001/first",
            "restart": {"structure": {"solver_step": 160, "warnings": []}},
            "submission": {**old.submission, "working_dir": "datapoints/DP-AL+000"},
        }
    )
    (work / "state.json").write_text('{"step_count":161,"call_count":161}')
    (work / "AL+000.txt").write_text(_loads(0.0), encoding="utf-8")
    done = []
    monkeypatch.setattr(ws, "read_manifest", lambda: [record])
    monkeypatch.setattr(ws, "complete_submitted_record", done.append)
    collect_once(ws, interval=0, sleep=lambda _: None)
    assert done[0].status is RunStatus.FAILED_EXECUTION, done[0].status
    assert "39 missing calls" in done[0].error


@pytest.mark.requirement("FR-3911")
@pytest.mark.parametrize("last", ["NaN", "*****"])
def test_p0590_an_unreadable_residual_at_the_limit_is_warned(tmp_path, last):
    case = status._threshold(status.wing(tmp_path), 0.001)
    result = status._assess(tmp_path, case, status._calls(30, last))
    assert any("not a finite number" in line for line in result.warnings or [])


def test_p0590_a_call_that_never_started_archives_no_earlier_log(tmp_path, monkeypatch):
    work, structure, modal = exchange.point(tmp_path, monkeypatch)
    modal.prepare_modal(work, structure)
    (work / "FSInodes.txt").write_text(exchange.NODES)
    for stream in (modal.LOG, "fsi_external_stdout.txt"):
        (work / stream).write_text("the text of an earlier call")

    def absent(*args, **kwargs):
        raise FileNotFoundError("the launcher is gone")

    monkeypatch.setattr(external.subprocess, "run", absent)
    assert external.external_step(work) == 1
    archive = work / "fsi_archive/call_0001"
    assert (archive / "call.json").is_file()
    assert not (archive / modal.LOG).exists()
    assert not (archive / "fsi_external_stdout.txt").exists()


class _Creased:
    """A unit square that climbs at 45 degrees past one third of one parameter."""

    def __init__(self, axis):
        self.axis = axis

    def getType(self, dim, tag):  # noqa: N802
        return "BSpline surface"

    def getParametrizationBounds(self, dim, tag):  # noqa: N802
        return np.array([0.0, 0.0]), np.array([1.0, 1.0])

    def getDerivative(self, dim, tag, uv):  # noqa: N802
        at = np.asarray(uv).reshape(-1, 2)
        rows = np.zeros((len(at), 2, 3))
        rows[:, 0, 0] = rows[:, 1, 1] = 1.0
        rows[:, self.axis, 2] = at[:, self.axis] > 1 / 3
        return rows.ravel()


@pytest.mark.parametrize("axis", [0, 1])
def test_p0590_the_area_of_a_creased_face_converges(monkeypatch, axis):
    pytest.importorskip("scipy")
    from pyflightstream.workspace import _gmsh

    monkeypatch.setattr(_gmsh, "_full_rectangle", lambda *args: True)
    area = _gmsh._face_area(_Creased(axis), 1)
    assert area == pytest.approx(1 / 3 + 2 / 3 * 2**0.5, rel=1e-5)


@pytest.mark.requirement("FR-3902")
@pytest.mark.parametrize("build", ["26.127", "27.060"])
@pytest.mark.parametrize("mirror", [False, True])
def test_p0590_the_measured_builds_ship_open(tmp_path, build, mirror):
    """RPT-177 admits both builds; no test replaces the shipped sets here."""
    from tests.tier1_offline import test_p0590_modal_point as point

    point.validate((point.half if mirror else _whole)(tmp_path, build), build)


def _whole(tmp_path, build):
    return status.wing(tmp_path)


@pytest.mark.parametrize("build", ["26.127", "27.060"])
def test_p0590_each_rim_of_a_file_is_its_own_import(tmp_path, build):
    """Two unconnected edges in one file save two groups, so they import apart."""
    from pyflightstream.workspace import plan_mark_boundaries
    from pyflightstream.workspace.sidecars import write_inventory

    mesh = tmp_path / "w.obj"
    mesh.write_text(
        "v 0 0 0\nv 1 0 0\nv 0 1 0\nv 5 0 0\nv 6 0 0\nv 5 1 0\ng Wing\nf 1 2 3\nf 4 5 6\n"
    )
    (tmp_path / "te.txt").write_text("METER\n0.5,0,0\n5.5,0,0\n")
    with write_inventory(mesh).open("a") as stream:
        stream.write(
            f'\nfs_build="{build}"\n[import]\nunits="METER"\n'
            '[trailing_edges.a]\nfile="te.txt"\ntype="STANDARD"\n'
        )
    assert plan_mark_boundaries(mesh).script.count("IMPORT_WAKE_EDGES_FROM_FILE") == 2


def test_p0590_a_far_field_column_keeps_the_unit_and_frame_of_its_quantity():
    from pyflightstream.post._family_columns import ColumnSpec
    from pyflightstream.post._product_columns import product_column

    near = ColumnSpec("CDI", "-", "wind", "induced drag", "page", "positive aft")
    spec = product_column("CDI_FF_A_WING", "polars", {"CDI": near})
    assert (spec.frame, spec.sign) == ("wind", "positive aft")
    assert spec.quantity == "CDI of WING from the far field, method A"


def test_p0590_an_equation_value_with_no_rotor_row_is_named(monkeypatch):
    from types import SimpleNamespace

    from pyflightstream.post import _polar_stage as stage
    from pyflightstream.post import _rotor_plan
    from pyflightstream.post._family_polar import PolarFile

    columns = ("POINT_ID", "MESH_FACES")
    files = [
        PolarFile("P1-TOTAL-ACOEF.csv", "ACOEF", "TOTAL", columns, [(1, 9), (2, 9)]),
        PolarFile("P1-PROP-RCOEF.csv", "RCOEF", "PROP", columns, [(2, 9)]),
    ]
    monkeypatch.setattr(_rotor_plan, "plot_owners", lambda *args: {"FX_PROP": {"PROP"}})
    equations = {"K": SimpleNamespace(expression="2 * FX_PROP")}
    pproc = SimpleNamespace(equations=equations, equation_order=lambda: ("K",))
    ctx = SimpleNamespace(pproc=pproc, skipped={}, written_names={})
    with pytest.warns(UserWarning, match="no row for POINT_ID 1"):
        stage._equations(ctx, files, [{"FX_PROP": 1.0}, {"FX_PROP": 2.0}], [])
    assert any("no row for POINT_ID 1," in line for line in ctx.skipped.values())


@pytest.mark.parametrize(
    ("build", "lines"),
    [
        ("26.127", ["DETECT_LEADING_EDGES_WAKES_BY_SURFACE", "SURFACES 1", "2"]),
        ("27.060", ["DETECT_LEADING_EDGE_WAKES_BY_SURFACE 2"]),
    ],
)
def test_p0590_leading_edge_wakes_use_the_name_of_the_build(tmp_path, build, lines):
    """27.060 refuses the earlier name (CMP-27060_2026-12-28_final) and has the new one."""
    from tests.tier1_offline.test_goal031_g08_glossary_claims import SETTING_VARIATIONS
    from tests.tier1_offline.test_workflows import rendered

    case = SETTING_VARIATIONS["leading_edge_wake_boundaries"].second(tmp_path)
    text = rendered(case, build).splitlines()
    at = next(i for i, line in enumerate(text) if line.startswith("DETECT_LEADING_EDGE"))
    assert text[at : at + len(lines)] == lines


@pytest.mark.requirement("FR-3870")
@pytest.mark.parametrize(
    ("status", "update", "window", "failed"),
    [
        ("CONVERGED", {"time_steps": 40}, None, True),
        ("FAILED_DIVERGED", {}, {"time_iterations": 40}, False),
    ],
    ids=["the steps of the log", "a point that already failed"],
)
def test_p0590_the_steps_a_collected_structure_is_held_to(tmp_path, status, update, window, failed):
    """The log's steps are the last resort, and the window judges only a completed point."""
    from pyflightstream.run._coupling import judge_collected_structure
    from pyflightstream.workspace import RunStatus

    (tmp_path / "state.json").write_text('{"step_count":161,"call_count":161}')
    plan = {"structure": {"solver_step": 160, "warnings": []}}
    before = RunStatus[status]
    after = judge_collected_structure(tmp_path, plan, update, before, None, window=window)
    assert after is (RunStatus.FAILED_EXECUTION if failed else before)
    assert ("39 missing calls" in str(update.get("error"))) is failed
