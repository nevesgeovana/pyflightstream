"""Registration, input and plan refusals for the external modal program."""

import hashlib
import re
import sys
from pathlib import Path

import pytest

from pyflightstream.workspace.fsi_external_setup import resolve_external_fsi

ROW = """mode = "external"
[external]
program = "modal"
inputs = ["wing.pch"]
[external.settings.structural]
punch = "wing.pch"
[coupling]
families = ["Wing"]
max_iterations = 30
"""


def modal_input(tmp_path: Path, row: str = ROW) -> Path:
    inputs = tmp_path / "wing" / "inputs"
    folder = inputs / "fsi"
    folder.mkdir(parents=True)
    (inputs / "structural_programs.toml").write_text(
        'modal = {path="C:/tools/modal/program.exe",interface="modal",version="1.2"}'
    )
    (inputs / "structural_programs.local.toml").write_text(
        f'modal = "{Path(sys.executable).as_posix()}"'
    )
    (folder / "wing.pch").write_bytes(b"EI = 100")
    source = folder / "f020.toml"
    source.write_text(row)
    return source


def test_p0590_program(tmp_path):
    structure = resolve_external_fsi(modal_input(tmp_path))
    assert (
        structure.executable_sha256 == hashlib.sha256(Path(sys.executable).read_bytes()).hexdigest()
    )
    assert structure.inputs_sha256 == {"wing.pch": hashlib.sha256(b"EI = 100").hexdigest()}
    assert structure.provenance(portable=True)["version"] == "1.2"
    assert structure.max_iterations == 30


@pytest.mark.parametrize(
    "key", ["aero.grid", "output.log", "runtime.load_file", "runtime.iteration_source"]
)
def test_p0590_owned(tmp_path, key):
    row = ROW.replace("[coupling]", f'[external.settings]\n{key} = "override"\n[coupling]')
    with pytest.raises(ValueError, match=f"Remove .*{re.escape(key)}"):
        resolve_external_fsi(modal_input(tmp_path, row))


@pytest.mark.parametrize(
    ("old", "new", "reason"),
    [
        ('wing.pch"', '../wing.pch"', "use a relative name"),
        ('"wing.pch"\n[coupling]', '"other.pch"\n[coupling]', "other.pch"),
        ('"Wing"', '"Wing","Tail"', "famil"),
        ("program =", 'structural_nodes = "wing.pch"\nprogram =', "structural_nodes"),
        ("program =", 'executable = "evil"\nprogram =', "executable"),
    ],
)
def test_p0590_inputs(tmp_path, old, new, reason):
    with pytest.raises(ValueError, match=reason):
        resolve_external_fsi(modal_input(tmp_path, ROW.replace(old, new)))
