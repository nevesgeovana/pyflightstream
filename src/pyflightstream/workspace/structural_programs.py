"""Resolve an installed structural program before planning an external FSI run."""

from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from pyflightstream.fsi.errors import FsiInputError
from pyflightstream.fsi.modal_interface import LOADS
from pyflightstream.workspace.sidecars import load_toml

__all__ = ["resolve_program"]


class ModalTable(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    program: str = Field(min_length=1)
    inputs: list[str]
    settings: dict[str, Any]
    timeout_s: float = Field(default=3600.0, gt=0.0)

    def checked_settings(self, staged: dict[str, str]) -> dict[str, Any]:
        """Validate the program's settings against its staged input names."""
        settings = self.settings
        for group, value in settings.items():
            if group in ("aero", "output"):
                keys = (
                    ", ".join(f"{group}.{key}" for key in value) if isinstance(value, dict) else ""
                )
                raise FsiInputError(
                    f"Remove external.settings.{group} ({keys}). The package supplies the SI "
                    "grid in the global frame, force_scale = 1.0, the basis, log, state and "
                    "FSIDisp.txt with three columns."
                )
            if not isinstance(value, dict):
                raise FsiInputError(f"external.settings.{group} must be a table.")
        runtime = settings.get("runtime", {})
        for key, fixed in (("load_file", LOADS), ("iteration_source", "header")):
            if key in runtime:
                raise FsiInputError(f"Remove runtime.{key}. The package sets it to {fixed}.")
        structural = settings.get("structural", {})
        for key in ("op2", "punch", "coords", "mass_distribution"):
            if key in structural and (
                not isinstance(structural[key], str) or structural[key] not in staged
            ):
                raise FsiInputError(
                    f"structural.{key}: declare {structural[key]!r} by staged name in inputs."
                )
        return settings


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
    register = (
        f"Register {name!r} in {registry} before planning: "
        f'{name} = {{ path = "C:/path/to/program.exe", interface = "modal", version = "1.2" }}. '
        f"Put the path of this machine in {overlay.name}."
    )
    if not registry.is_file():
        raise FsiInputError(register)
    table = load_toml(registry, "structural program")
    local = load_toml(overlay, "structural program") if overlay.is_file() else {}
    for key, value in local.items():
        if key not in table or not isinstance(value, str):
            raise FsiInputError(f"{overlay}: supply only the path of a registered program: {key!r}")
    if name not in table:
        raise FsiInputError(register)
    try:
        entry = _Registration.model_validate(table[name])
    except ValidationError as error:
        raise FsiInputError(f"{registry}: invalid registration for {name!r}: {error}") from error
    if entry.interface != "modal":
        raise FsiInputError(f"{registry}: {name!r} requires interface = 'modal'.")
    # The registry travels with the workspace; the overlay holds the path of this machine.
    if not any(kind(entry.path).is_absolute() for kind in (PureWindowsPath, PurePosixPath)):
        raise FsiInputError(f"{registry}: register an absolute path for {name!r}.")
    launcher = Path(local.get(name, entry.path))
    remedy = f"Set {name!r} to the absolute installed path outside the workspace in {overlay}."
    if not launcher.is_absolute():
        raise FsiInputError(remedy)
    launcher = launcher.resolve()
    if launcher.is_relative_to(inputs.parent.resolve()) or not launcher.is_file():
        raise FsiInputError(f"{launcher} is inside the workspace or missing. {remedy}")
    return launcher, entry.version
