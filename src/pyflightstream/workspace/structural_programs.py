"""Resolve an installed structural program before planning an external FSI run."""

from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from pyflightstream.fsi.errors import FsiInputError
from pyflightstream.workspace.sidecars import load_toml

__all__ = ["resolve_program"]


class _Registration(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    path: str = Field(min_length=1)
    interface: str
    version: str = Field(min_length=1)


def resolve_program(inputs: Path, name: str) -> tuple[Path, str]:
    """Return the installed launcher and registered version (FR-3898).

    Parameters
    ----------
    inputs : Path
        The workspace inputs folder.
    name : str
        The key of the external modal program.

    Returns
    -------
    Path
        Absolute launcher path after applying the local path override.
    str
        Version declared in the shared registry.

    Raises
    ------
    FsiInputError
        If the registration or local override is invalid, the program is unknown,
        or the launcher is missing or inside the workspace.
    InputArtifactError
        If a registry file cannot be read as UTF-8 TOML.
    """
    registry = inputs / "structural_programs.toml"
    overlay = inputs / "structural_programs.local.toml"
    if not registry.is_file():
        raise FsiInputError(f"Register {name!r} in {registry} before planning.")
    table = load_toml(registry, "structural program")
    local = load_toml(overlay, "structural program") if overlay.is_file() else {}
    for key, value in local.items():
        if key not in table or not isinstance(value, str):
            raise FsiInputError(f"{overlay}: supply only the path of a registered program: {key!r}")
    if name not in table:
        raise FsiInputError(f"Register {name!r} in {registry} before planning.")
    try:
        entry = _Registration.model_validate(table[name])
    except ValidationError as error:
        raise FsiInputError(f"{registry}: invalid registration for {name!r}: {error}") from error
    if name != "modal" or entry.interface != "modal":
        raise FsiInputError(f"{registry}: {name!r} requires program and interface 'modal'.")
    if not Path(entry.path).is_absolute():
        raise FsiInputError(f"{registry}: register an absolute path for {name!r}.")
    launcher = Path(local.get(name, entry.path))
    remedy = f"Set {name!r} to the absolute installed path outside the workspace in {overlay}."
    if not launcher.is_absolute():
        raise FsiInputError(remedy)
    launcher = launcher.resolve()
    if launcher.is_relative_to(inputs.parent.resolve()) or not launcher.is_file():
        raise FsiInputError(f"{launcher} is inside the workspace or missing. {remedy}")
    return launcher, entry.version
