"""The reports of 0.59.0 state what was measured, under numbers that no other report holds."""

import csv
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
#: The last number that a report of this repository or of its private archive held before 0.59.0.
LAST_NUMBER = 173


def _report(slug):
    found = list((REPO / "reports").glob(f"RPT-*_{slug}_2026-12-27.md"))
    assert len(found) == 1
    return " ".join(found[0].read_text(encoding="utf-8").split())


def test_p0590_report_numbers_are_new():
    found = list((REPO / "reports").glob("RPT-*_2026-12-27.md"))
    assert len(found) >= 4
    for path in found:
        number = path.name[4:7]
        assert int(number) > LAST_NUMBER, path.name
        assert path.read_text(encoding="utf-8").startswith(f"# RPT-{number}:")


def test_p0590_modal_report_states_its_limits():
    text = _report("external-modal-program-wing")
    assert "just outside it in the two linear rows" in text
    assert "normal to the mirror plane" in text
    assert "Without it the rigid run opened a marked simulation" in text


def test_p0590_reopened_report_names_the_source_of_each_save():
    text = _report("reopened-coupled-simulations")
    assert "Each route was reopened on both builds" not in text
    assert "The save of 160 steps is from 26.127" in text


def test_p0590_compensation_report_holds_the_displacements_of_the_page():
    assert "differed by at most 0.0013 mm" in _report("27060-solver-frame-compensation")


@pytest.mark.parametrize(
    "name", ["docs/continuation-recovery.md", "src/pyflightstream/cases/_fsi_refusals.py"]
)
def test_p0590_a_reopened_direct_route_has_no_finite_point(name):
    text = " ".join((REPO / name).read_text(encoding="utf-8").split())
    assert "NaN" in text
    assert "mesh points become zero" not in text and "every mesh point at zero" not in text


def test_p0590_change_log_states_the_measurements():
    sources = [*(REPO / "changelog.d").glob("*.md"), REPO / "CHANGELOG.md"]
    text = " ".join(" ".join(p.read_text(encoding="utf-8").split()) for p in sources)
    for stale in (
        "Both candidate builds require licensed verification",
        "separate licensed verification for this half-wing exchange",
        "Every pair still awaits comparison",
    ):
        assert stale not in text


def test_p0590_the_coupling_limit_warning_has_a_requirement():
    with (REPO / "tests/requirements_l3.csv").open(encoding="utf-8", newline="") as stream:
        tests = [row["test"] for row in csv.DictReader(stream)]
    assert any(test.endswith("::test_p0590_coupling_unspecified") for test in tests)


def test_p0590_fr_1093_cites_the_test_of_its_build_clause():
    text = (REPO / "docs/unpublished/requirements/phys.md").read_text(encoding="utf-8")
    row = next(line for line in text.splitlines() if line.startswith("| FR-1093 |"))
    assert "test_p0590_build" in row


def test_p0590_no_text_denies_the_unattended_profile_that_two_builds_verify():
    from pyflightstream.commands import CommandRegistry

    commands = CommandRegistry.load().commands
    for name in ("EXPORT_BL_VELOCITY_PROFILE", "NEW_OFF_BODY_STREAMLINE"):
        for build in ("26.127", "27.060"):
            assert str(commands[name].versions[build].status) == "verified"
    stale = {
        "docs/gui-to-pyfs.md": "no positive unattended",
        "guide/latex-sources/03-gui-to-pyfs/text/07-basic-post.tex": "no positive unattended",
        "docs/boundary-layer-products.md": "No supported build currently has",
        "docs/definitions/the-boundary-layer-profile-is-not-produced.md": "evidence is absent",
        "src/pyflightstream/cases/pproc.py": "no supported build has a proved",
        "docs/streamlines.md": "aborts the solver on the current builds",
    }
    for name, words in stale.items():
        text = " ".join((REPO / name).read_text(encoding="utf-8").split())
        assert words not in text, name


def test_p0590_a_target_that_the_probe_skipped_is_not_reported_as_run(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from pyflightstream.qa import probes
    from pyflightstream.qa.specs import PROBE_SPECS

    monkeypatch.setattr("pyflightstream.qa._spec_0590_second.which", lambda _name: None)
    spec = PROBE_SPECS["BOOLEAN_UNITE_MESH"]
    script = tmp_path / "probe_script.txt"
    artifacts = SimpleNamespace(workdir=tmp_path, log_final=lambda: "")
    common = {"command": spec.command, "sentinel_before": True, "sentinel_after": True}
    common |= {"wall_time_s": 1.0, "return_code": 0, "script_sha256": "0" * 64}
    script.write_text("# BOOLEAN_UNITE_MESH skipped because OpenVSP is unavailable\n", "utf-8")
    skipped = probes._judge_effect(spec, artifacts, common, "")
    assert str(skipped.outcome) == "unprobed" and "the command ran" not in skipped.detail
    script.write_text("BOOLEAN_UNITE_MESH -1\n", "utf-8")
    assert "the command ran" in probes._judge_effect(spec, artifacts, common, "").detail


def test_p0590_the_newest_verdict_of_27060_is_in_its_row():
    from pyflightstream.commands import CommandRegistry
    from pyflightstream.qa.compat import read_compat_reports

    commands = CommandRegistry.load().commands
    for (name, build), judged in read_compat_reports(repo_root=REPO).items():
        if build != "27.060":
            continue
        row = commands[name].versions[build]
        newest = judged[-1]
        named = Path(newest.report).stem in (row.note or "")
        assert str(row.status) == str(newest.outcome) or named, name


def test_p0590_the_wave_export_of_26127_rests_on_its_own_run():
    from pyflightstream.commands import CommandRegistry

    row = CommandRegistry.load().commands["FREE_SURFACE_WAVE_PROFILE_EXPORT"].versions["26.127"]
    assert str(row.status) == "verified" and "inferred" not in row.note
    changes = (REPO / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "layout is inferred from 27.060" not in changes


def test_p0590_the_field_grid_probe_states_what_the_saves_showed():
    text = (REPO / "src/pyflightstream/qa/_spec_0590_solver.py").read_text(encoding="utf-8")
    assert "leaves no trace" not in text


def test_p0590_the_notes_detail_has_a_test_that_names_it():
    text = (REPO / "tests/tier1_offline/test_results.py").read_text(encoding="utf-8")
    assert 'requirement("FR-3917")' in text
