"""Offline registration and external FSI input contracts."""

from pathlib import Path

import pytest


def registry(tmp_path: Path) -> tuple[Path, Path]:
    inputs = tmp_path / "workspace" / "inputs"
    (inputs / "fsi").mkdir(parents=True)
    exe = tmp_path / "program.exe"
    exe.write_bytes(b"stand-in")
    (inputs / "structural_programs.toml").write_text(
        'modal = {path="C:/tools/modal/program.exe", interface="modal", version="1.2"}'
    )
    (inputs / "structural_programs.local.toml").write_text(f'modal = "{exe.as_posix()}"')
    return inputs, exe


def test_p0590_registry(tmp_path):
    import pyflightstream.workspace as workspace

    inputs, exe = registry(tmp_path)
    assert (
        hasattr(workspace, "structural_programs")
        or (Path(workspace.__file__).parent / "structural_programs.py").is_file()
    ), "no registration outside the workspace"
    from pyflightstream.workspace.structural_programs import resolve_program

    assert resolve_program(inputs, "modal") == (exe, "1.2")
    with pytest.raises(ValueError, match="unknown"):
        resolve_program(inputs, "unknown")
    overlay = inputs / "structural_programs.local.toml"
    overlay.write_text(f'other = "{exe.as_posix()}"')
    with pytest.raises(ValueError, match="other"):
        resolve_program(inputs, "modal")
    local = inputs / "tool.exe"
    local.write_bytes(b"local")
    overlay.write_text(f'modal = "{local.as_posix()}"')
    with pytest.raises(ValueError, match="outside"):
        resolve_program(inputs, "modal")
    overlay.write_text('modal = "relative.exe"')
    with pytest.raises(ValueError, match="absolute"):
        resolve_program(inputs, "modal")
    overlay.write_text(f'modal = "{exe.as_posix()}.missing"')
    with pytest.raises(ValueError, match="local.toml"):
        resolve_program(inputs, "modal")


@pytest.mark.parametrize("registered", ["C:/tools/modal/program.exe", "/opt/modal/program"])
def test_p0590_a_registry_of_another_system_resolves_by_the_overlay(tmp_path, registered):
    from pyflightstream.workspace.structural_programs import resolve_program

    inputs, exe = registry(tmp_path)
    shared = inputs / "structural_programs.toml"
    shared.write_text(f'modal = {{path="{registered}", interface="modal", version="1.2"}}')
    assert resolve_program(inputs, "modal") == (exe, "1.2")
    (inputs / "structural_programs.local.toml").unlink()
    with pytest.raises(ValueError, match="structural_programs.local.toml"):
        resolve_program(inputs, "modal")


def test_p0590_a_relative_registered_path_is_refused_with_an_overlay(tmp_path):
    from pyflightstream.workspace.structural_programs import resolve_program

    inputs, _exe = registry(tmp_path)
    shared = inputs / "structural_programs.toml"
    shared.write_text('modal = {path="tools/program.exe", interface="modal", version="1.2"}')
    with pytest.raises(ValueError, match="register an absolute path for 'modal'"):
        resolve_program(inputs, "modal")
