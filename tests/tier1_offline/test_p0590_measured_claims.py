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
