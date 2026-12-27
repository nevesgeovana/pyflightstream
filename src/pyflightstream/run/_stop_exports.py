"""File the exports of a local or grouped wall-clock stop before collection."""

import shutil
from collections.abc import Iterable
from pathlib import Path


def adopt_stop_exports(paths: Iterable[Path], step: int) -> None:
    """Copy missing declared outputs from the action stamp at the point's clock step.

    The stop action stamps each export, including the saved simulation and log
    (FR-370, FR-3910). Keep the stamped originals and any existing plain files.

    Parameters
    ----------
    paths : iterable of Path
        Solver exports under their declared names in the working directory.
    step : int
        Step recorded by this point's clock when it fired.
    """
    for path in paths:
        stamped = path.with_name(f"{path.stem}_iteration={step}{path.suffix}")
        if not path.exists() and stamped.is_file():
            shutil.copy2(stamped, path)
