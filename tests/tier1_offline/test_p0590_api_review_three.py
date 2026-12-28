"""Third review of the 0.59.0 interface: what a user of 27.060 reads for a refused command."""

from pathlib import Path

import pytest

from pyflightstream.cases import CampaignConfigError, PprocSpec, SolverSettings
from pyflightstream.commands import CommandNotInVersionError
from pyflightstream.script import (
    BrokenCommandError,
    CommandArgumentError,
    Script,
    helpers,
)
from tests.tier1_offline.test_goal031_g08_glossary_claims import _over_wing
from tests.tier1_offline.test_workflows import rendered

DOCS = Path(__file__).parents[2] / "docs"
LINE = {"frame": "REFERENCE", "start": [0, 0, 0], "end": [0, 1, 0], "count": 3}


@pytest.mark.parametrize(
    ("build", "block"),
    [
        ("26.127", "DETECT_LEADING_EDGES_WAKES_BY_SURFACE\nSURFACES 1\n1"),
        ("27.060", "DETECT_LEADING_EDGE_WAKES_BY_SURFACE 1\n"),
    ],
)
def test_s1_the_leading_edge_key_writes_the_name_its_build_takes(tmp_path, build, block):
    solver = SolverSettings(leading_edge_wake_boundaries=[1])
    text = rendered(_over_wing(tmp_path).model_copy(update={"solver": solver}), build)
    assert block in text


@pytest.mark.parametrize("extra", [{"length_m": 2.0}, {"unrestricted": True}])
def test_s2_a_refused_streamline_length_says_remove_the_key(tmp_path, extra):
    pproc = PprocSpec(streamlines={"lines": [LINE], **extra})
    case = _over_wing(tmp_path).model_copy(update={"pproc": pproc, "pproc_id": "p1"})
    with pytest.raises(CampaignConfigError, match=f"Remove {next(iter(extra))};") as refused:
        rendered(case, "27.060")
    assert "CMP-27060_2026-12-28_final" in str(refused.value)
    assert "until" not in str(refused.value)


def test_s3_a_refused_lift_model_names_the_setup_key(tmp_path):
    case = _over_wing(tmp_path).model_copy(
        update={"solver": SolverSettings(vorticity_lift_model=True)}
    )
    with pytest.raises(CampaignConfigError, match="remove vorticity_lift_model from its setup"):
        rendered(case, "27.060")


def test_s4_a_refusal_without_successor_says_what_to_do():
    with pytest.raises(CommandNotInVersionError, match="Remove WRAPPER_CREATE_LOCAL_CONTROL"):
        Script("27.060").emit("WRAPPER_CREATE_LOCAL_CONTROL")


def test_s5_the_upgrade_page_names_every_refused_command_of_27060():
    script = Script("27.060")
    page = (DOCS / "upgrading.md").read_text(encoding="utf-8")
    for name, entry in script.registry.commands.items():
        row = entry.versions.get("27.060")
        if row is not None and row.report and row.status.value in {"removed", "broken"}:
            assert f"`{name}`" in page, name


def test_s6_a_broken_refusal_is_punctuated_once():
    with pytest.raises(BrokenCommandError) as refused:
        Script("27.060").emit("CAD_CREATE_AUTO_ANNULAR_CROSS_SECTIONS")
    assert ".." not in str(refused.value).replace("...", "")


def test_s7_the_detection_refusal_names_the_build_of_the_script():
    with pytest.raises(CommandArgumentError, match=r"detection on 27\.060 needs"):
        helpers.detect_every_boundary(Script("27.060"), "trailing_edges")
