"""P0590. A rotor continues with the structure at the aerodynamic step."""

import pytest

from pyflightstream import _fsm
from pyflightstream.cases import fsi_workspace
from pyflightstream.cases.fsi_workspace import validate_workspace_fsi
from pyflightstream.cases.workflows import (
    RESTART_FROM_VARIABLE,
    RESTART_ITERATIONS_VARIABLE,
    RESTART_VARIABLE,
    build_script,
)
from pyflightstream.script import Script
from tests.tier1_offline.test_aeroelastic_typed_setup import coupled_case
from tests.tier1_offline.test_fsig_fixed_wing import steady_wing_case


def saved(path, route="mapped", enabled="T", mapped=12, command='"old" "fsi_callback.py"'):
    nodes = {"mapped": "1,0,0,1,1", "direct": "4,2,1,0,1", "direct_deflected": "4,2,2,0,1"}
    body = [
        f"1,{mapped},1,1,4",
        "F,F,1,2",
        ".",
        command,
        nodes[route],
        "0,0,0",
        enabled,
        "fsi_post.txt",
        "0",
    ]
    path.write_text(
        "$GLOBAL_START$\n1\n5\n$GLOBAL_END$\n$AEROELASTIC_START$\n"
        + "\n".join(body)
        + "\n$AEROELASTIC_END$\n"
    )
    return path


@pytest.mark.requirement("FR-3863")
@pytest.mark.parametrize("route", ["mapped", "direct", "direct_deflected"])
def test_p0590_saved_coupling(tmp_path, route):
    path = saved(tmp_path / "blade.fsm", route)
    assert hasattr(_fsm, "saved_coupling")
    block = _fsm.saved_coupling(path)
    assert block.route == route and block.mapped == 12 and block.enabled
    assert block.command == '"old" "fsi_callback.py"'
    assert not _fsm.saved_coupling(saved(path, enabled="F")).enabled
    assert _fsm.saved_coupling(saved(path, mapped=0)).mapped == 0
    path.write_text("$AEROELASTIC_START$\n1,10\n$AEROELASTIC_END$")
    with pytest.raises(ValueError, match="AEROELASTIC"):
        _fsm.saved_coupling(path)


def test_p0410_coupled_continuation_refuses_before_emission(tmp_path):
    case = steady_wing_case(tmp_path)
    script = Script(version="26.125")
    before = script.render()
    with pytest.raises(ValueError, match="compatible structural state and section order"):
        validate_workspace_fsi(case, script, workflow="steady", continuation=True)
    assert script.render() == before


def resume(case, path):
    return case.model_copy(
        update={
            "variables": {
                **case.variables,
                RESTART_VARIABLE: "{ADDITIONAL_ITERS=3}",
                RESTART_FROM_VARIABLE: str(path),
                RESTART_ITERATIONS_VARIABLE: "3",
            }
        }
    )


def probe(monkeypatch):
    import functools

    check = getattr(fsi_workspace, "_check_continuation_route", None)
    if check:
        monkeypatch.setattr(
            fsi_workspace,
            "_check_continuation_route",
            functools.partial(check, licensed_probe=True),
        )


@pytest.mark.requirement("FR-3864")
def test_p0590_reopen(tmp_path, monkeypatch):
    case = coupled_case(tmp_path)
    path = saved(tmp_path / "prior.fsm")
    row = resume(case, path)
    with pytest.raises(ValueError, match="not measured.*26.124.*mapped"):
        build_script(row, Script("26.124"))
    probe(monkeypatch)
    fresh = Script("26.124")
    build_script(case, fresh)
    key = "SET_AEROELASTIC_STRUCTURAL_EXECUTION_COMMAND"
    before = fresh.render().splitlines()
    command = before[before.index(key) + 1]
    for previous in [command, '"old" "fsi_callback.py"']:
        saved(path, command=previous)
        script = Script("26.124")
        build_script(row, script)
        text = script.render()
        assert text.startswith(f"OPEN\n{path}\n")
        assert "LOAD_SOLVER_INITIALIZATION ENABLE" in text.splitlines()[:5]
        assert "INITIALIZE_SOLVER" not in text
        lines = [line.strip() for line in text.splitlines() if "AEROELASTIC" in line]
        assert lines == ([] if command == previous else [key])
        if command != previous:
            assert f"{key}\n{command}" in text
        for name in (
            "fsi_nodes.csv",
            "fsi_node_map.json",
            "fsi_family_map.json",
            "fsi_callback.py",
        ):
            assert script.pending_input_files[name] == fresh.pending_input_files[name]
