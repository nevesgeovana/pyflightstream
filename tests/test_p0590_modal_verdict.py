"""A completed aerodynamic analysis must account for the structural calls."""

import json

import pytest

from pyflightstream.run import _campaign
from pyflightstream.workspace import RunRecord, RunStatus


@pytest.mark.parametrize("reason", ["absent", "failed", "incomplete", "passed"])
def test_p0590_verdict(tmp_path, reason):
    from pyflightstream.fsi.external import ARCHIVE_RECORD, EXTERNAL_CALLS_LOG

    record = RunRecord.model_construct(status=RunStatus.CONVERGED, outputs_sha256={}, error=None)
    if reason != "absent":
        (tmp_path / EXTERNAL_CALLS_LOG).write_text("calls")
        for number in (1, 2, 3):
            folder = tmp_path / "fsi_archive" / f"call_{number:04d}"
            folder.mkdir(parents=True)
            if reason == "incomplete" and number == 2:
                continue
            (folder / ARCHIVE_RECORD).write_text(
                json.dumps(
                    {
                        "call": number,
                        "verdict": "failed" if number == 2 and reason == "failed" else "passed",
                        "reason": "tip missing",
                    }
                )
            )
    assert hasattr(_campaign, "_modal_verdict"), "a missing call must override solver success"
    result = _campaign._modal_verdict(tmp_path, record)
    if reason == "passed":
        assert result.status == RunStatus.CONVERGED
        assert EXTERNAL_CALLS_LOG in result.outputs_sha256
    else:
        assert result.status == RunStatus.FAILED_EXECUTION
        assert ("call 1" if reason == "absent" else "call 2") in result.error
        if reason == "failed":
            assert "tip missing" in result.error
