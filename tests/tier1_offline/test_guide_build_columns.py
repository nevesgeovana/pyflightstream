"""Keep guide build claims aligned with the page and command registry."""

from __future__ import annotations

import re
from pathlib import Path

from pyflightstream.commands import CommandRegistry, Status
from pyflightstream.versions import known_versions

ROOT = Path(__file__).resolve().parents[2]
DECKS = ROOT / "guide/latex-sources"
BUILDS = ("26.124", "26.127", "27.060")


def _plain(cell: str) -> str:
    """A page or deck cell without links and markup, to compare step names."""
    cell = re.sub(r" \((?:see )?\[[^\]]*\]\([^)]*\)\)", "", cell)
    cell = re.sub(r"\[([^\[\]]*)\]\([^)]*\)", r"\1", cell)
    cell = re.sub(r"\\code\{([^}]*)\}", r"\1", cell.replace("\\allowbreak ", ""))
    return cell.replace("`", "").replace("\\_", "_")


def _page_key(cell: str) -> str:
    """The "In pyfs" cell of a page row as the deck transcribes it: links dropped."""
    link = r"\[[^\]\[]*\]\([^)\s]*\)"
    cell = re.sub(rf" \((?:see )?(?:{link})(?:[,;] (?:{link}))*\)", "", cell)
    cell = re.sub(rf", {link}\)", ")", cell)
    cell = re.sub(r"\[([^\]\[]*)\]\([^)]*\)", r"\1", cell)
    return cell.replace("**", "").replace("`", "").replace("\\|", "|")


def _deck_key(cell: str) -> str:
    """The same cell of the deck, its TeX markup removed."""
    cell = cell.replace("\\allowbreak ", "")
    cell = cell.replace("\\textless{}", "<").replace("\\textgreater{}", ">")
    cell = cell.replace("\\{", "\x01").replace("\\}", "\x02")
    cell = re.sub(r"\\(?:code|textbf)\{([^{}]*)\}", r"\1", cell)
    cell = cell.replace("\\_", "_").replace("\\%", "%").replace("\\#", "#")
    return cell.replace("\x01", "{").replace("\x02", "}")


def _page_builds(cell: str) -> str:
    """``A (except `X`, `Y`)`` is ``A, except two`` in the deck."""
    words = ("one", "two", "three", "four")
    return re.sub(
        r" \(except (.*?)\)",
        lambda match: ", except " + words[match[1].count("`") // 2 - 1],
        cell,
    )


def test_gui_deck_builds_match_page():
    page = (ROOT / "docs/gui-to-pyfs.md").read_text(encoding="utf-8")
    keyed: list[tuple[str, str]] = []
    keys: dict[str, str] = {}
    not_yet: list[str] = []
    for line in page.splitlines():
        if not line.startswith("|"):
            continue
        cells = [cell.strip() for cell in re.split(r"(?<!\\)\|", line[1:-1])]
        if len(cells) != 4 or cells[0] == "In the GUI" or set(cells[0]) <= set("-: "):
            continue
        if cells[1].startswith("not yet"):
            not_yet.append(_plain(cells[0]))
        else:
            keyed.append((_plain(cells[0]), _page_builds(cells[3])))
            keys[_plain(cells[0])] = _page_key(cells[1])

    deck_rows: list[tuple[str, str]] = []
    deck_not_yet: list[str] = []
    deck_keys: dict[str, str] = {}
    for path in sorted((DECKS / "03-gui-to-pyfs/text").glob("*.tex")):
        text = path.read_text(encoding="utf-8")
        deck_not_yet += [_plain(step) for step in re.findall(r"\\notyet\{([^}]*)\}", text)]
        for table in re.findall(r"\\guihead\s*(.*?)\\bottomrule", text, re.S):
            for line in table.splitlines():
                cells = line.strip().removesuffix(r"\\").strip().split(" & ")
                assert len(cells) == 3, f"{path.name}: not a row of three cells: {line}"
                deck_rows.append((_plain(cells[0]), cells[2]))
                deck_keys[_plain(cells[0])] = _deck_key(cells[1])

    assert len(keyed) >= 100 and len(not_yet) >= 5, "the rows of the page were not parsed"
    assert len(deck_rows) == len(keyed) and len(deck_not_yet) == len(not_yet), (
        f"deck 03 has {len(deck_rows)} rows and {len(deck_not_yet)} not yet; "
        f"the page has {len(keyed)} and {len(not_yet)}"
    )
    assert sorted(deck_rows) == sorted(keyed), "deck 03 rows and builds must follow the page"
    assert sorted(deck_not_yet) == sorted(not_yet), "deck 03 not yet steps must follow the page"
    # One row is shortened on purpose: the fourteen FSI factor keys are named as a family.
    shortened = {step for step in keys if step.startswith("Couple the blade")}
    assert len(shortened) == 1, shortened
    stale = sorted(step for step in keys.keys() - shortened if deck_keys[step] != keys[step])
    assert not stale, f"deck 03 In pyfs cells differ from the page: {stale}"


def test_solver_deck_status_columns_match_database():
    registry = CommandRegistry.load().commands
    versions = {str(version): version for version in known_versions()}
    symbols = {
        Status.VERIFIED: "V",
        Status.DOCUMENTED: "D",
        Status.BROKEN: "broken",
        Status.REMOVED: "removed",
    }
    header = " / ".join(BUILDS)
    compared = 0
    errors = []
    for path in sorted((DECKS / "06-solver-setup/text").glob("*.tex")):
        text = path.read_text(encoding="utf-8")
        for table in re.findall(r"\\toprule\s*(.*?)\\bottomrule", text, re.S):
            lines = table.splitlines()
            if "26.123 / 26.124" in lines[0]:
                errors.append(f"{path.name}: outdated build header")
            elif header not in lines[0]:
                continue
            for line in lines[1:]:
                cells = line.strip().removesuffix(r"\\").strip().split(" & ")
                if len(cells) not in (4, 6):
                    continue
                command_cell = cells[2] if len(cells) == 6 else cells[0]
                command = re.search(r"\\code\{([^}]*)\}", command_cell)
                assert command, f"{path.name}: a status row names no command: {line}"
                name = command[1].replace(r"\allowbreak ", "").replace(r"\_", "_")
                expected = []
                for build in BUILDS:
                    status = registry[name].status_in(versions[build])
                    expected.append("refused" if status is None else symbols[status.status])
                actual = cells[-1].lower().split(" / ")
                if actual != [value.lower() for value in expected]:
                    errors.append(f"{name}: {actual} != {expected}")
                compared += 1
    assert compared >= 23, f"only {compared} solver rows parsed"
    assert not errors, "guide 06 status mismatch: " + "; ".join(errors)


def _deck_text(name: str) -> str:
    return (DECKS / name).read_text(encoding="utf-8")


def test_solver_deck_example_setup_resolves(tmp_path):
    from pyflightstream.workspace.inputs import resolve_setup

    text = _deck_text("06-solver-setup/text/07-example-and-checklist.tex")
    parts = re.findall(r"numbers=none\]\n(.*?)\\end\{lstlisting\}", text, re.S)
    assert len(parts) == 2
    (tmp_path / "setups").mkdir()
    (tmp_path / "setups/s901.toml").write_text("\n".join(parts), encoding="utf-8")
    resolve_setup(tmp_path, "s901")


def test_gui_deck_prints_no_refused_boundary_table():
    paths = sorted((DECKS / "03-gui-to-pyfs/text").glob("*.tex"))
    assert paths
    for path in paths:
        text = path.read_text(encoding="utf-8").replace(r"\allowbreak ", "")
        assert r"[trailing\_edges]" not in text, path.name
        assert r"[wake\_termination]" not in text, path.name


def test_solver_deck_does_not_refuse_loads_keys_on_a_march():
    text = _deck_text("06-solver-setup/text/08-loads-keys-and-rates.tex")
    assert r"stating one is \textbf{refused at plan}" not in text


def test_no_cad_geometry_is_given_as_a_step_without_a_key():
    paths = [ROOT / "docs/gui-to-pyfs.md", *(DECKS / "03-gui-to-pyfs/text").glob("*.tex")]
    assert len(paths) > 1
    for path in paths:
        text = path.read_text(encoding="utf-8")
        assert "geometry built from CAD" not in text, path.name
        assert "geometry from CAD" not in text, path.name


def test_solver_deck_defaults_match_database():
    registry = CommandRegistry.load().commands
    versions = {str(version): version for version in known_versions()}
    header = " / ".join(BUILDS)
    compared = 0
    errors = []
    for path in sorted((DECKS / "06-solver-setup/text").glob("*.tex")):
        text = path.read_text(encoding="utf-8")
        for table in re.findall(r"\\toprule\s*(.*?)\\bottomrule", text, re.S):
            lines = table.splitlines()
            if header not in lines[0]:
                continue
            for line in lines[1:]:
                cells = line.strip().removesuffix(r"\\").strip().split(" & ")
                if len(cells) not in (4, 6) or cells[-2] == "Not stated":
                    continue
                command = re.search(r"\\code\{([^}]*)\}", cells[2 if len(cells) == 6 else 0])
                assert command, f"{path.name}: a status row names no command: {line}"
                name = command[1].replace(r"\allowbreak ", "").replace(r"\_", "_")
                entry = registry[name]
                expected = []
                for build in BUILDS:
                    record = entry.status_in(versions[build])
                    override = record.default if record else None
                    expected.append(float(entry.default if override is None else override))
                stated = [float(value) for value in cells[-2].split(" / ")]
                if len(stated) == 1:
                    stated *= len(BUILDS)
                if stated != expected:
                    errors.append(f"{name}: {stated} != {expected}")
                compared += 1
    assert compared >= 5, f"only {compared} stated defaults parsed"
    assert not errors, "guide 06 default mismatch: " + "; ".join(errors)
