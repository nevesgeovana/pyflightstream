"""Second review of the 0.59.0 interface: frames, builds and remedies in refusals."""

import json
from pathlib import Path

import pytest

from pyflightstream._errors import PyflightstreamError
from pyflightstream.cases import CampaignConfigError, FrameSpec
from pyflightstream.cases import _fsi_external as wiring
from pyflightstream.fsi.errors import FsiInputError
from pyflightstream.fsi.external import ModalProgram
from pyflightstream.script import Script
from pyflightstream.workspace.fsi_external_setup import resolve_external_fsi
from tests.tier1_offline.test_fsig_fixed_wing import steady_wing_case
from tests.tier1_offline.test_p0580_custom_motion_table import _flap, _script
from tests.tier1_offline.test_p0590_coupling_status import _assess, _calls
from tests.tier1_offline.test_p0590_modal_inputs import ROW, modal_input
from tests.tier1_offline.test_p0590_modal_loads import NODES, grid_point
from tests.tier1_offline.test_p0590_modal_point import half, wing


def test_r1_a_declared_frame_wins_over_the_word_reference(tmp_path):
    case, _ = _flap(tmp_path)
    case.custom_motions[0]["FRAME"] = "Reference"
    declared = FrameSpec(name="Reference", origin=(1.0, 2.0, 3.0))
    _, text = _script(case.model_copy(update={"frames": [declared]}))
    assert "SET_MOTION_COORDINATE_SYSTEM 1 2" in text.splitlines()


def test_r1_the_refusal_and_the_page_offer_the_reference_frame(tmp_path):
    case, _ = _flap(tmp_path)
    case.custom_motions[0]["FRAME"] = "Missing"
    with pytest.raises(CampaignConfigError, match="FRAME: REFERENCE"):
        _script(case)
    page = Path(__file__).parents[2] / "docs/workflow-unsteady.md"
    assert "FRAME: REFERENCE" in page.read_text(encoding="utf-8")


@pytest.mark.parametrize("make", [wing, lambda folder: half(folder, "26.126")])
def test_r2_a_modal_build_refusal_names_the_measured_builds(tmp_path, make):
    script = Script("26.126")
    script._simulation_length_unit = "METER"
    with pytest.raises(CampaignConfigError, match="Set FS_BUILD to 26.127 or 27.060") as refused:
        wiring.validate_external_fsi(make(tmp_path), script, workflow="steady", continuation=False)
    assert "until verified" not in str(refused.value)


@pytest.mark.parametrize("mirror", [False, True])
def test_r3_extra_vertices_never_ask_for_what_the_plan_requires(tmp_path, mirror):
    from pyflightstream.fsi._nodal_exchange import MIRROR_ROOT, write_loads

    work, structure = grid_point(tmp_path)
    if mirror:
        hashes = {**structure.inputs_sha256, MIRROR_ROOT: "0" * 64}
        structure = structure.model_copy(update={"inputs_sha256": hashes})
    table = NODES.replace("nodes: 3", "nodes: 4").replace("0.05\n", "0.05\n0,-4,0,0,0,1,0,0,0\n")
    (work / "FSInodes.txt").write_text(table)
    with pytest.raises(FsiInputError) as refused:
        write_loads(work, structure, 1)
    assert "SYMMETRY_LOADS" not in str(refused.value)
    assert ("SYMMETRY to NONE" in str(refused.value)) is mirror


def test_r4_a_settings_refusal_names_the_input_file(tmp_path):
    row = ROW.replace("[coupling]", '[external.settings]\naero.grid = "x"\n[coupling]')
    with pytest.raises(PyflightstreamError, match=r"f020\.toml: Remove external\.settings"):
        resolve_external_fsi(modal_input(tmp_path, row))


def test_r5_the_coupling_warning_names_the_first_build_with_the_key(tmp_path):
    result = _assess(tmp_path, steady_wing_case(tmp_path), _calls(50))
    assert "26.125 or later" in result.warnings[0]


def test_r6_the_density_has_one_name():
    program = ModalProgram(version="1.2", settings={}, density_kg_m3=1.2)
    assert json.loads(program.model_dump_json(by_alias=True))["density_kg_m3"] == 1.2
    with pytest.raises(ValueError, match="density"):
        ModalProgram(version="1.2", settings={}, density=1.2)
