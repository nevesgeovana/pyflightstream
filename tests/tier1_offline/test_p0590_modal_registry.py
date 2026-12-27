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
