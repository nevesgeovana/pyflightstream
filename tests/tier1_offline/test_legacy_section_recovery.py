"""Legacy steady section products can be recovered without another solver run."""

from tests.tier1_offline.test_goal031_sections_layout_recorded import (
    _legacy_sections,
    _post,
    _splits_refused,
)


def test_legacy_026_section_layout_recovers_from_matching_script_and_pproc(tmp_path):
    # GOAL033:post:checks:legacy_compatibility
    # GOAL033:capability_ids:items:G40
    # One case covers both recorded shapes, a single point and a job of three,
    # so the obligation is proved by a case that is not named after one shape.
    for shape in ("point", "job"):
        root = tmp_path / shape
        root.mkdir()
        workspace = _legacy_sections(root, shape)
        before = workspace.manifest_path.read_bytes()
        manifest = _post(workspace)
        assert not _splits_refused(manifest), shape
        assert workspace.manifest_path.read_bytes() == before, shape
        folder = workspace.products_dir("warm") / "sections"
        assert list(folder.glob("*_cp_wing_left-B.csv")), shape
        assert list(folder.glob("*_sloads_wing_left-B.csv")), shape
