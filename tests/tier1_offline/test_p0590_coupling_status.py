"""P0590-COUPLING: a steady wing has a structural history beside its flow history."""

import pytest

from pyflightstream.results.log import RESTART_MARKER
from pyflightstream.run import LoadsAssessor
from pyflightstream.workspace import RunStatus
from tests.tier1_offline.test_fsig_fixed_wing import steady_wing_case
from tests.tier1_offline.test_goal028_hpc_log_completeness import _log
from tests.tier1_offline.test_p0390_iterlimit import STEADY, UNSTEADY
from tests.tier1_offline.test_p0590_modal_point import wing
from tests.tier1_offline.test_run_campaign import make_collected


def _assess(tmp_path, case, calls, *, loads=STEADY, flow=None):
    case = case.model_copy(
        update={"point": {}, "velocity": None, "outputs": ["loads.txt", "log.txt"]}
    )
    make_collected(tmp_path, "", text=loads)
    if calls is not None:
        log = (flow or _log(ends_at=312)) + "\n" + calls
        make_collected(tmp_path, "", name="log.txt", text=log)
    return LoadsAssessor("loads.txt")(case, None, tmp_path)


def _calls(count, final="3.1398E-3"):
    return "".join(
        f"Aeroelastic solver residual for FSI iteration-{i} is  "
        f"{final if i == count else '2.2200E+3'}\n"
        for i in range(1, count + 1)
    )


def _threshold(case, value):
    if case.fsi_external is not None:
        structure = case.fsi_external.model_copy(update={"convergence_threshold": value})
        return case.model_copy(update={"fsi_external": structure})
    solver = case.solver.model_copy(update={"aeroelastic_convergence_threshold": value})
    return case.model_copy(update={"solver": solver})


@pytest.mark.requirement("FR-3911")
@pytest.mark.parametrize(("make", "limit"), [(steady_wing_case, 50), (wing, 30)])
def test_p0590_coupling_details(tmp_path, make, limit):
    result = _assess(tmp_path, _threshold(make(tmp_path), 0.004), _calls(7))
    assert result.status is RunStatus.CONVERGED, result.error
    note = result.residual_note or ""
    assert "7 of " + str(limit) in note and "0.0031398" in note and "0.004" in note
    assert result.residual < 1e-5


@pytest.mark.parametrize("calls", [None, "", _calls(30) + RESTART_MARKER + "\n"])
def test_p0590_coupling_unknown(tmp_path, calls):
    result = _assess(tmp_path, _threshold(wing(tmp_path), 0.001), calls)
    assert result.status is RunStatus.CONVERGED, result.error
    assert "coupling residual unknown" in (result.residual_note or "")


@pytest.mark.parametrize("coupled", [False, True])
def test_p0590_coupling_steady_only(tmp_path, coupled):
    case = _threshold(wing(tmp_path), 0.001)
    if coupled:
        result = _assess(tmp_path, case, _calls(30), loads=UNSTEADY, flow=_log())
    else:
        result = _assess(tmp_path, case.model_copy(update={"fsi_external": None}), _calls(30))
    assert result.status is RunStatus.CONVERGED, result.error
    assert result.residual_note is None and not result.warnings


def test_p0590_coupling_failed(tmp_path):
    case = _threshold(wing(tmp_path), 0.001)
    result = _assess(tmp_path, case, _calls(30), flow=_log(ends_at=312, final_velocity="NaN"))
    assert result.status is RunStatus.FAILED_DIVERGED
    assert result.residual_note is None and not result.warnings


@pytest.mark.requirement("FR-3912")
@pytest.mark.parametrize(("make", "limit"), [(steady_wing_case, 50), (wing, 30)])
def test_p0590_coupling_limit(tmp_path, make, limit):
    result = _assess(tmp_path, _threshold(make(tmp_path), 0.001), _calls(limit))
    assert result.status is RunStatus.COMPLETED_MAX_ITER, result.error
    assert "0.0031398" in result.residual_note and "0.001" in result.residual_note
    assert "above" in result.residual_note and not result.warnings


@pytest.mark.parametrize("boundary", ["", RESTART_MARKER + "\n"])
def test_p0590_coupling_last_run(tmp_path, boundary):
    result = _assess(tmp_path, _threshold(wing(tmp_path), 0.001), _calls(30) + boundary + _calls(2))
    assert result.status is RunStatus.CONVERGED
    assert "2 of 30" in (result.residual_note or "") and not result.warnings


def test_p0590_coupling_at_threshold(tmp_path):
    result = _assess(tmp_path, _threshold(wing(tmp_path), 0.0031398), _calls(30))
    assert result.status is RunStatus.CONVERGED and not result.warnings
    assert "30 of 30" in (result.residual_note or "")


@pytest.mark.requirement("FR-3916")
@pytest.mark.parametrize(
    ("make", "limit", "key"),
    [
        (steady_wing_case, 50, "aeroelastic_convergence_threshold"),
        (wing, 30, "convergence_threshold"),
    ],
)
def test_p0590_coupling_unspecified(tmp_path, make, limit, key):
    result = _assess(tmp_path, make(tmp_path), _calls(limit))
    assert result.status is RunStatus.CONVERGED
    assert "threshold not specified" in (result.residual_note or "")
    assert len(result.warnings) == 1
    warning = result.warnings[0]
    assert key in warning and str(limit) in warning and "0.0031398" in warning


@pytest.mark.requirement("FR-3912")
@pytest.mark.parametrize("last", ["NaN", "inf", "*******"])
def test_p0590_unreadable_residual_at_limit(tmp_path, last):
    result = _assess(tmp_path, _threshold(wing(tmp_path), 0.001), _calls(30, last))
    assert result.status is RunStatus.COMPLETED_MAX_ITER
    assert result.warnings == [
        "Steady coupling reached its limit of 30 calls and its last coupling residual "
        "is not a finite number. Structural convergence to 0.001 is not shown."
    ]
    assert "coupling residual unknown, threshold 0.001" in (result.residual_note or "")


@pytest.mark.requirement("FR-3912")
def test_p0590_unreadable_residual_below_limit_and_without_threshold(tmp_path):
    case = wing(tmp_path)
    below = _assess(tmp_path, _threshold(case, 0.001), _calls(29, "NaN"))
    assert below.status is RunStatus.CONVERGED
    no_threshold = _assess(tmp_path, case, _calls(30, "NaN"))
    assert no_threshold.status is RunStatus.CONVERGED


@pytest.mark.requirement("FR-3912")
@pytest.mark.parametrize("flow_status", [RunStatus.COMPLETED_MAX_ITER, RunStatus.MAX_ITER_REACHED])
def test_p0590_unreadable_residual_preserves_other_flow_statuses(tmp_path, flow_status):
    from pyflightstream.run._coupling import with_coupling

    log = tmp_path / "coupling.log"
    log.write_text(_calls(30, "NaN"))
    result = with_coupling(
        _threshold(wing(tmp_path), 0.001),
        "steady",
        log,
        flow_status,
        residual_note=None,
        warnings=None,
    )
    assert result is not None
    assert result.status is flow_status
    assert any("not a finite number" in warning for warning in result.warnings or [])
