"""Tier 1, 0.59.0: findings of the review of the coupling, the continuation and the stop."""

import json
import subprocess

from pyflightstream.fsi import external
from pyflightstream.workspace import RunStatus
from tests.tier1_offline import test_p0590_modal_exchange as ex
from tests.tier1_offline import test_restart_continuation as rc


def test_f1_absolute_stamp(tmp_path):
    ws = rc._fr96_converged_continuation___workspace(tmp_path)
    rc._run_to_p0590_stop(
        ws, rc._fr96_converged_continuation___rotor_row(tmp_path, sweep="0.0"), 160
    )
    m = rc._fr96_converged_continuation___rotor_row(
        tmp_path, sweep="0.0", extra=" / RESTART: {ADDITIONAL_ITERS=40}"
    )
    stub = rc._p0590_stop(7)
    assert "stamp = 7 +" in stub.code
    stub.code = stub.code.replace("stamp = 7 +", "stamp = 167 +")
    try:
        (second,) = rc._fr96_converged_continuation___run(ws, m, stub)
    except rc.CampaignErrors as exc:
        (second,) = exc.records
    assert second.stopped_at["step"] == 7
    assert second.status is RunStatus.WALLTIME_REACHED, (second.status, second.error)


def test_f5_seventeen_digits(tmp_path, monkeypatch):
    monkeypatch.setattr(ex, "OBJ", ex.OBJ.replace("v 1 0 0", "v 0.30000000000000004 0 0"))
    work, st, modal = ex.point(tmp_path, monkeypatch)
    modal.prepare_modal(work, st)
    (work / "FSInodes.txt").write_text(
        ex.NODES.replace("1,0,0,0,0,1", "0.3000000000000000E+00,0,0,0,0,1")
    )
    code = external.external_step(work)
    assert code == 0, json.loads((work / "fsi_archive/call_0001/call.json").read_text())["reason"]


def test_f6_timeout_diagnostic(tmp_path, monkeypatch):
    work, st, modal = ex.point(tmp_path, monkeypatch)
    modal.prepare_modal(work, st)
    (work / "FSInodes.txt").write_text(ex.NODES)

    def slow(cmd, **k):
        raise subprocess.TimeoutExpired(cmd, 1, output=b"mode 3 diverged", stderr=b"")

    monkeypatch.setattr(external.subprocess, "run", slow)
    assert external.external_step(work) == 1
    files = list((work / "fsi_archive/call_0001").iterdir())
    text = "".join(p.read_text(errors="replace") for p in files)
    assert "diverged" in text


def test_f2_collected_continuation(tmp_path, monkeypatch):
    from pyflightstream.run.collect import collect_once
    from tests.tier1_offline.test_collect_stage import _submitted_workspace
    from tests.tier1_offline.test_goal028_hpc_collect import _loads

    ws, sim = _submitted_workspace(tmp_path, declared=("AL+000.txt",))
    work = sim / "datapoints" / "DP-AL+000"
    work.mkdir(parents=True)
    old = ws.read_manifest()[0]
    record = old.model_copy(
        update={
            "action_count": 40,
            "continues": "camp/sim_9001/first",
            "restart": {
                "form": "ADDITIONAL_ITERS",
                "structure": {"solver_step": 160, "structural_step": 160, "warnings": []},
            },
            "submission": {**old.submission, "working_dir": "datapoints/DP-AL+000"},
        }
    )
    # The structure stopped after one of forty continued steps.
    (work / "state.json").write_text('{"step_count":161,"call_count":161}')
    (work / "AL+000.txt").write_text(_loads(0.0), encoding="utf-8")
    done = []
    monkeypatch.setattr(ws, "read_manifest", lambda: [record])
    monkeypatch.setattr(ws, "complete_submitted_record", done.append)
    report = collect_once(ws, interval=0, sleep=lambda _: None)
    assert done, report.lines()
    assert (done[0].status, done[0].fsi_step) == (RunStatus.FAILED_EXECUTION, 161), done[0].status
