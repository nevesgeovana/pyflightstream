"""One remedy in the refusal of a coupled continuation."""

from types import SimpleNamespace

import pytest

from pyflightstream.cases.workflows import RESTART_VARIABLE
from pyflightstream.run import _continuation
from tests.tier1_offline.test_p0410_fx6_continuation import stopped_rotor


@pytest.mark.requirement("FR-3868")
def test_f6_an_unmeasured_route_never_asks_to_restore_files(tmp_path, monkeypatch):
    case, prior, path = stopped_rotor(tmp_path)
    case = case.model_copy(
        update={"variables": {**case.variables, RESTART_VARIABLE: "{FINISH_PENDING}"}}
    )
    prior = prior.model_copy(
        update={
            "sim_id": case.sim_id,
            "outputs": [path.relative_to(tmp_path).as_posix()],
            "export_window": {"time_iterations": 7, "step_offset": 2, "step_deg": 5.0},
            "stopped_at": {"step": 1},
        }
    )
    workspace = SimpleNamespace(
        root=tmp_path, sim_dir=lambda sim: tmp_path, read_manifest=lambda: [prior]
    )
    monkeypatch.setattr(_continuation, "refuse_what_cannot_continue", lambda *args: prior)
    with pytest.raises(ValueError, match="loses the coupling") as refused:
        _continuation.resolve_continuation(
            workspace, case, case.point, run_id="probe", expand=False
        )
    assert "Restore" not in str(refused.value)
    assert str(refused.value).lower().count("remove restart") == 1
