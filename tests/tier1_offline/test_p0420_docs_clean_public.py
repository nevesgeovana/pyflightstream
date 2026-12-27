"""Public-documentation requirements from the docs-clean owner instructions.

Reproduction: inspect the published Markdown and the generated API docstrings.
The base exposes a deferred dependency, release narration and duplicate navigation.
"""

import ast
import io
import os
import re
import subprocess
import sys
import tokenize
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize("page", ["pproc-artifact.md", "definitions/the-unsteady-polar.md"])
def test_p0551_farfield_guides_state_declared_method_multiplicity(page):
    """P0551-R3: readers must not infer suffixes from a point's populated targets."""
    text = " ".join((ROOT / "docs" / page).read_text(encoding="utf-8").split())
    assert "more than one entry of a method" in text
    assert "declares" in text
    assert "Only entries that collide on the same point" not in text
    assert "Colliding entries append their name" not in text


def test_p0460_changelog_describes_changes_without_personal_attribution():
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    unreleased = text.split("## [Unreleased]", 1)[1].split("\n## [", 1)[0]
    assert not re.search(r"\bowner (?:decision|instruction|usability choice)\b", unreleased)


_UNTRACKED_DIRS = {".git", "_private", "site", ".venv", "__pycache__", "build", "dist"}


def _tracked_names():
    """Tracked paths from git, or every file of the tree where this is not a checkout."""
    try:
        listing = subprocess.check_output(
            ["git", "-C", str(ROOT), "ls-files", "-z"], env=os.environ.copy()
        )
    except (OSError, subprocess.CalledProcessError):
        for folder, dirnames, filenames in os.walk(ROOT):
            dirnames[:] = [name for name in dirnames if name not in _UNTRACKED_DIRS]
            for name in filenames:
                yield (Path(folder) / name).relative_to(ROOT).as_posix()
        return
    yield from (name for name in listing.decode("utf-8").split("\0") if name)


def tracked_texts():
    for name in _tracked_names():
        yield name, (ROOT / name).read_bytes().decode("utf-8", errors="replace")


def test_p0420_sweeps_walk_the_tree_where_git_is_absent(monkeypatch):
    """The sweeps run from an unpacked source archive, which carries no repository."""

    def no_git(*args, **kwargs):
        raise FileNotFoundError("git")

    monkeypatch.setattr(subprocess, "check_output", no_git)
    names = set(_tracked_names())
    assert "pyproject.toml" in names
    assert not any(name.startswith(".git/") for name in names)


def private_source_ids(sources):
    return [path for path, text in sources if re.search(r"\bSRC-\d+\b", text)]


def test_p0420_sweeps_no_private_source_ids():
    assert not (failures := private_source_ids(tracked_texts())), failures


#: The private study workspaces, whose names the shipped package never carries: a fact is
#: stated without its provenance.
STUDY_NAMES = re.compile(r"pyfs-debugging|fts-research")


#: The shipped trees the rule names: the package, its docs and its guide.
STUDY_SWEPT = ("src/", "docs/", "guide/")


def study_names_in_the_package(sources):
    return [
        path for path, text in sources if path.startswith(STUDY_SWEPT) and STUDY_NAMES.search(text)
    ]


def test_p0530_the_package_names_no_study():
    # REL-007, with a planted control so the sweep can say yes.
    assert not (failures := study_names_in_the_package(tracked_texts())), failures
    planted = [("src/fixture.py", "# measured on the pyfs-debugging register"), ("docs/a.md", "")]
    assert study_names_in_the_package(planted) == ["src/fixture.py"]


def test_p0530_the_study_sweep_reads_the_docs_and_the_guide_as_well():
    # REL-2-002: the owner's rule keeps a study name out of src, docs and the guide alike.
    planted = [
        ("docs/page.md", "measured on fts-research"),
        ("guide/step.md", "the pyfs-debugging register"),
        ("tests/test_x.py", "pyfs-debugging"),
    ]
    assert study_names_in_the_package(planted) == ["docs/page.md", "guide/step.md"]


def test_p0420_sweeps_private_source_id_planted_control(monkeypatch):
    planted = "SRC-" + "123"
    monkeypatch.setattr(sys.modules[__name__], "tracked_texts", lambda: [("fixture.txt", planted)])
    with pytest.raises(AssertionError, match="fixture.txt"):
        test_p0420_sweeps_no_private_source_ids()
    assert not private_source_ids([("fixture.txt", "FSM-26.125 p.12 and FSM-TEST p.1")])


LITERATURE = re.compile(
    r"\b10\.\d{4,9}/\S+|\bISBN(?:-1[03])?\s*:?\s*[\d-]+|"
    r"\b(?!(?:January|February|March|April|May|June|July|August|September|"
    r"October|November|December|Copyright)\b)"
    r"[A-Z][a-z'-]+(?:\s+(?:and|&)\s+[A-Z][a-z'-]+|\s+et al\.)?"
    r",?\s+\(?(?:18|19|20)\d{2}\b(?!-\d)|"
    r"\b(?:[A-Z]\.\s*)+[A-Z][a-z'-]+[^\n]{0,250}\b(?:18|19|20)\d{2}\b(?!-\d)|"
    r"\b(?:Gutin|Goldstein|Hanson|Farassat|Guyan|Steger|Bielawa|White)"
    r"[^\n]{0,100}\b(?:18|19|20)\d{2}\b(?!-\d)"
)

# These two files cite the package's own archived software, not literature.
SOFTWARE_CITATION_PATHS = frozenset(
    {"guide/LICENSE-AND-AUTHORSHIP.md", "guide/latex-sources/shared/info.tex"}
)


def citation_units(path, text):
    if path.endswith(".py"):

        def strings(node):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                yield node.value
            elif isinstance(node, ast.JoinedStr):
                # Keep citation and label together across interpolated values.
                yield "".join(
                    value.value if isinstance(value, ast.Constant) else " " for value in node.values
                )
            else:
                for child in ast.iter_child_nodes(node):
                    yield from strings(child)

        for value in strings(ast.parse(text)):
            yield from re.split(r"\n\s*\n", value)
    elif path.endswith((".yaml", ".yml")):

        def strings(value):
            if isinstance(value, str):
                yield value
            elif isinstance(value, dict):
                for child in value.values():
                    yield from strings(child)
            elif isinstance(value, list):
                for child in value:
                    yield from strings(child)

        yield from strings(yaml.safe_load(text))
    else:
        yield from re.split(r"\n\s*\n|(?=\\bibitem\{|\\item\b)|\r?\n(?=\|)", text)


def uncited_literature(sources):
    failures = []
    for path, text in sources:
        if path == "docs/references.md":
            continue
        if not (
            path.startswith(("docs/", "guide/"))
            or path.startswith("src/")
            and path.endswith(".py")
            or path.startswith("src/pyflightstream/commands/")
        ) or not path.endswith((".md", ".tex", ".py", ".yaml", ".yml")):
            continue
        if path in SOFTWARE_CITATION_PATHS:
            text = text.replace("10.5281/zenodo.21482924", "software archive")
        if path == "guide/pyflightstream_user_guide.tex":
            # The title-page author is document metadata, not a literature citation.
            text = re.sub(r"\\author(?:\[[^\]]*\])?\{[^}]*\}", "", text)
        for unit in citation_units(path, text):
            if LITERATURE.search(" ".join(unit.split())) and not re.search(r"\[REF-\d{2}\]", unit):
                failures.append((path, unit.strip()[:180]))
    return failures


def test_p0420_sweeps_literature_has_public_reference():
    assert not (failures := uncited_literature(tracked_texts())), failures


@pytest.mark.parametrize(
    "citation",
    [
        "Smith (1999)",
        "Smith, 1999",
        "Smith 1999",
        "J. Smith, A book,\n1999",
        "DOI 10.1234/example",
        "ISBN 978-1-234-56789-0",
    ],
)
def test_p0420_sweeps_literature_guard_planted_controls(monkeypatch, citation):
    for path in (
        "docs/fixture.md",
        "guide/fixture.tex",
        "src/fixture.py",
        "src/pyflightstream/commands/fixture.yaml",
    ):

        def content(value, path=path):
            if path.endswith(".py"):
                return f'"""{value}"""'
            if path.endswith(".yaml"):
                return yaml.safe_dump({"description": value})
            return value

        monkeypatch.setattr(
            sys.modules[__name__],
            "tracked_texts",
            lambda path=path, content=content: [(path, content(citation))],
        )
        with pytest.raises(AssertionError):
            test_p0420_sweeps_literature_has_public_reference()
        assert not uncited_literature([(path, content(citation + " [REF-01]"))])
    assert not uncited_literature([("docs/references.md", citation)])


@pytest.mark.parametrize(
    "citation",
    [
        "Smith (1999)",
        "Smith, 1999",
        "Smith 1999",
        "J. Smith, A book,\n1999",
        "DOI 10.1234/example",
        "ISBN 978-1-234-56789-0",
    ],
)
@pytest.mark.parametrize("formatted", [False, True])
def test_p0420_sweeps_runtime_literature_planted_controls(monkeypatch, citation, formatted):
    path = "src/fixture.py"
    expression = f"f{(citation + ' {value}')!r}" if formatted else repr(citation)
    source = f"def render(value=None):\n    return {expression}\n"
    monkeypatch.setattr(sys.modules[__name__], "tracked_texts", lambda: [(path, source)])
    with pytest.raises(AssertionError):
        test_p0420_sweeps_literature_has_public_reference()
    labeled = f"def render(value=None):\n    return {expression} ' [REF-01]'\n"
    assert not uncited_literature([(path, labeled)])


def test_p0420_sweeps_generated_setup_citation_planted_control(monkeypatch):
    path = "src/pyflightstream/workspace/setup_standards.py"
    source = (ROOT / path).read_text(encoding="utf-8")
    assert " [REF-16]" in source
    assert not uncited_literature([(path, source)])
    planted = source.replace(" [REF-16]", "")
    monkeypatch.setattr(sys.modules[__name__], "tracked_texts", lambda: [(path, planted)])
    with pytest.raises(AssertionError, match="setup_standards"):
        test_p0420_sweeps_literature_has_public_reference()


def published_pages():
    config = yaml.safe_load((ROOT / "properdocs.yml").read_text(encoding="utf-8"))
    excluded = config["exclude_docs"].split()
    for path in [
        ROOT / "README.md",
        *sorted((ROOT / "docs").rglob("*.md")),
        *sorted((ROOT / "docs/examples/_sources").glob("*.py")),
    ]:
        relative = path.relative_to(ROOT).as_posix().removeprefix("docs/")
        if relative != "srs/architecture-srs.md" and any(
            relative == entry.strip("/") or relative.startswith(entry.lstrip("/"))
            for entry in excluded
        ):
            continue
        yield path, path.read_text(encoding="utf-8")


def test_p0460_no_sister_library_in_runtime_strings():
    failures = [
        (path, node.lineno)
        for path, text in tracked_texts()
        if path.startswith("src/") and path.endswith(".py")
        for node in ast.walk(ast.parse(text))
        if isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and "itaca" in node.value.casefold()
    ]
    assert not failures, failures


def test_p0420_docs_clean_no_deferred_dependency_in_published_pages():
    failures = [
        str(path.relative_to(ROOT))
        for path, text in published_pages()
        if "itaca" in text.casefold()
    ]
    assert not failures, failures


RELEASE = re.compile(
    r"(?<![\w.])v0\.\d+\b|(?<![\w.])0\.\d+\.(?:\d+|x)\b|"
    r"\b(?:since|added in|release|version|as of)\s+v?0\.[1-9]\d?\b",
    re.IGNORECASE,
)


def api_docstrings(relative):
    tree = ast.parse((ROOT / relative).read_text(encoding="utf-8"))
    return "\n".join(
        doc
        for node in ast.walk(tree)
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
        if (doc := ast.get_docstring(node))
    )


# Sources covered by the public-prose cleanup; private re-export sources are separate work.
REFERENCE_SOURCES = (
    "src/pyflightstream/__init__.py",
    "src/pyflightstream/_errors.py",
    "src/pyflightstream/cases/__init__.py",
    "src/pyflightstream/cases/acoustics.py",
    "src/pyflightstream/cases/corrections.py",
    "src/pyflightstream/cases/freestream.py",
    "src/pyflightstream/cases/fsi_workspace.py",
    "src/pyflightstream/cases/matrix.py",
    "src/pyflightstream/cases/mesh.py",
    "src/pyflightstream/cases/naming.py",
    "src/pyflightstream/cases/pproc.py",
    "src/pyflightstream/cases/qsteady.py",
    "src/pyflightstream/cases/reference_blocks.py",
    "src/pyflightstream/cases/selection.py",
    "src/pyflightstream/cases/settings.py",
    "src/pyflightstream/cases/setup_surfaces.py",
    "src/pyflightstream/cases/sixdof.py",
    "src/pyflightstream/cases/windows.py",
    "src/pyflightstream/cases/workflows/__init__.py",
    "src/pyflightstream/commands/__init__.py",
    "src/pyflightstream/commands/_meta.yaml",
    "src/pyflightstream/commands/acoustics.yaml",
    "src/pyflightstream/commands/base_regions.yaml",
    "src/pyflightstream/commands/boundary_conditions.yaml",
    "src/pyflightstream/commands/cad.yaml",
    "src/pyflightstream/commands/ccs_fuselage_mesh.yaml",
    "src/pyflightstream/commands/ccs_wing_mesh.yaml",
    "src/pyflightstream/commands/mesh_import_export.yaml",
    "src/pyflightstream/commands/motion_definitions.yaml",
    "src/pyflightstream/commands/scenes.yaml",
    "src/pyflightstream/commands/solver_export.yaml",
    "src/pyflightstream/commands/solver_settings.yaml",
    "src/pyflightstream/commands/sweeper.yaml",
    "src/pyflightstream/exceptions.py",
    "src/pyflightstream/farfield/__init__.py",
    "src/pyflightstream/farfield/fields.py",
    "src/pyflightstream/fsi/README.md",
    "src/pyflightstream/fsi/__init__.py",
    "src/pyflightstream/fsi/centrifugal.py",
    "src/pyflightstream/fsi/config.py",
    "src/pyflightstream/fsi/driver.py",
    "src/pyflightstream/fsi/errors.py",
    "src/pyflightstream/fsi/external.py",
    "src/pyflightstream/fsi/loads.py",
    "src/pyflightstream/fsi/nodes.py",
    "src/pyflightstream/fsi/state.py",
    "src/pyflightstream/fsi/wing.py",
    "src/pyflightstream/overview.py",
    "src/pyflightstream/post/__init__.py",
    "src/pyflightstream/post/axes.py",
    "src/pyflightstream/post/corrections.py",
    "src/pyflightstream/post/custom_polar.py",
    "src/pyflightstream/post/disc_maps.py",
    "src/pyflightstream/post/glossary.py",
    "src/pyflightstream/post/guides.py",
    "src/pyflightstream/post/harmonics.py",
    "src/pyflightstream/post/inflow_tools.py",
    "src/pyflightstream/post/point_tables.py",
    "src/pyflightstream/post/polar.py",
    "src/pyflightstream/post/products.py",
    "src/pyflightstream/post/provenance.py",
    "src/pyflightstream/post/qsteady.py",
    "src/pyflightstream/post/qsteady_noise.py",
    "src/pyflightstream/post/reductions.py",
    "src/pyflightstream/post/rotor_table.py",
    "src/pyflightstream/post/section_distributions.py",
    "src/pyflightstream/post/series.py",
    "src/pyflightstream/post/settings_table.py",
    "src/pyflightstream/post/streamlines.py",
    "src/pyflightstream/post/superfile.py",
    "src/pyflightstream/post/surfaces.py",
    "src/pyflightstream/post/unsteady_polar.py",
    "src/pyflightstream/qa/__init__.py",
    "src/pyflightstream/qa/cost.py",
    "src/pyflightstream/qa/drift.py",
    "src/pyflightstream/qa/physics.py",
    "src/pyflightstream/results/__init__.py",
    "src/pyflightstream/results/core.py",
    "src/pyflightstream/results/exports.py",
    "src/pyflightstream/results/loads.py",
    "src/pyflightstream/results/log.py",
    "src/pyflightstream/results/native_surface.py",
    "src/pyflightstream/results/sectional_loads.py",
    "src/pyflightstream/results/surface.py",
    "src/pyflightstream/results/tables.py",
    "src/pyflightstream/run/__init__.py",
    "src/pyflightstream/run/cli.py",
    "src/pyflightstream/run/collect.py",
    "src/pyflightstream/run/matrix.py",
    "src/pyflightstream/run/records.py",
    "src/pyflightstream/script/__init__.py",
    "src/pyflightstream/script/entities.py",
    "src/pyflightstream/script/helpers.py",
    "src/pyflightstream/support.py",
    "src/pyflightstream/utils/__init__.py",
    "src/pyflightstream/utils/manual.py",
    "src/pyflightstream/versions.py",
    "src/pyflightstream/workspace/__init__.py",
    "src/pyflightstream/workspace/actuator_profiles.py",
    "src/pyflightstream/workspace/builds.py",
    "src/pyflightstream/workspace/cli.py",
    "src/pyflightstream/workspace/costs.py",
    "src/pyflightstream/workspace/fields.py",
    "src/pyflightstream/workspace/flight_condition.py",
    "src/pyflightstream/workspace/fsi_external_setup.py",
    "src/pyflightstream/workspace/hpc.py",
    "src/pyflightstream/workspace/inputs.py",
    "src/pyflightstream/workspace/ledger.py",
    "src/pyflightstream/workspace/manifest.py",
    "src/pyflightstream/workspace/matrix.py",
    "src/pyflightstream/workspace/migrate.py",
    "src/pyflightstream/workspace/naming.py",
    "src/pyflightstream/workspace/selections.py",
    "src/pyflightstream/workspace/setup_inspection.py",
    "src/pyflightstream/workspace/sidecars.py",
    "src/pyflightstream/workspace/sixdof_setup.py",
    "src/pyflightstream/workspace/storage.py",
    "src/pyflightstream/workspace/trailing_edges.py",
)


def reference_prose():
    for relative in REFERENCE_SOURCES:
        path = ROOT / relative
        if not relative.startswith("src/"):
            continue
        text = path.read_text(encoding="utf-8")
        if path.suffix == ".py":
            text = (
                api_docstrings(relative)
                + "\n"
                + "\n".join(
                    token.string
                    for token in tokenize.generate_tokens(io.StringIO(text).readline)
                    if token.type == tokenize.COMMENT and token.string.startswith("#:")
                )
            )
        elif path.suffix == ".yaml":

            def descriptions(value):
                if isinstance(value, dict):
                    for key, child in value.items():
                        if key in ("description", "note", "notes") and isinstance(child, str):
                            yield child
                        else:
                            yield from descriptions(child)
                elif isinstance(value, list):
                    for child in value:
                        yield from descriptions(child)

            text = "\n".join(descriptions(yaml.safe_load(text)))
        # Example record values and executable examples are data, not narration.
        text = "\n".join(
            line
            for line in text.splitlines()
            if not re.search(r">>>|\.\.\.|(?:package_version|schema_version)\s*[=:]", line)
        )
        yield relative, text


def test_p0420_docs_clean_generated_release_narration():
    failures = [path for path, text in reference_prose() if RELEASE.search(text)]
    assert not failures, failures


def test_p0420_docs_clean_release_narration():
    failures = []
    for path, text in published_pages():
        if path.name == "upgrading.md" or path.name.startswith("migrating-to-"):
            continue
        if RELEASE.search(text):
            failures.append(path.relative_to(ROOT).as_posix())
    assert not failures, failures
    assert not RELEASE.search(api_docstrings("src/pyflightstream/post/input_template.py"))


def test_p0420_docs_clean_release_guard_controls(monkeypatch):
    for text in ("since 0.29", "in 0.38.0", "added in 0.40.0", "as of 0.41"):
        assert RELEASE.search(text), text
        monkeypatch.setattr(
            sys.modules[__name__], "published_pages", lambda text=text: [(ROOT / "README.md", text)]
        )
        with pytest.raises(AssertionError):
            test_p0420_docs_clean_release_narration()
    for text in (
        "Mach 0.3",
        "radius 0.38 m",
        "FlightStream 26.124",
        "Chrome 151.0.7922.76",
        "since 0.05 cannot be a number of steps",
    ):
        assert not RELEASE.search(text), text


HISTORY = re.compile(
    r"\b(?:narrowed on|reworded on|decided on|changed on|amended|chosen|adopted|"
    r"decision of|rule of|dates from|since)\s+20\d{2}-\d{2}-\d{2}\b|"
    r"\b(?:used to say|renamed in)\s+(?:20\d{2}|v?0\.\d+)|"
    r"\buntil\s+20\d{2}-\d{2}-\d{2}\b",
    re.IGNORECASE,
)


def test_p0420_docs_clean_dated_narration():
    failures = [
        path.relative_to(ROOT).as_posix()
        for path, text in published_pages()
        if HISTORY.search(text)
    ]
    assert not failures, failures
    assert not HISTORY.search(api_docstrings("src/pyflightstream/probes/geometry.py"))


def test_p0420_docs_clean_generated_dated_narration():
    failures = [path for path, text in reference_prose() if HISTORY.search(text)]
    assert not failures, failures


def test_p0420_docs_clean_history_guard_controls(monkeypatch):
    for phrase in ("narrowed on", "reworded on", "decided on", "changed on", "renamed in"):
        text = f"The rule was {phrase} 2026-08-19."
        monkeypatch.setattr(
            sys.modules[__name__], "published_pages", lambda text=text: [(ROOT / "README.md", text)]
        )
        with pytest.raises(AssertionError):
            test_p0420_docs_clean_dated_narration()
    for text in ('"deleted_at": "2026-09-28T10:15:00+00:00"', "report_2026-09-27.md"):
        assert not HISTORY.search(text), text


# Match development chronology, not bare version values, build tables or
# deprecation deadlines. Whitespace normalization also covers wrapped prose.
SOURCE_HISTORY = re.compile(
    r"\b(?:since|until|added in|introduced in|before|as of)\s+(?:the\s+)?v?0\.\d+\.\d+\b|"
    r"\b(?:added|introduced|corrected|rewritten|measured)\s+20\d{2}-\d{2}-\d{2}\b|"
    r"\b(?:measured|verified)(?:\s+against the solver)?(?:\s+on)?[, ]+20\d{2}-\d{2}-\d{2}\b|"
    r"\b(?:used to|previously)\s+(?:accept|carry|return|write|read|raise|emit|"
    r"name|report|compare|hardcode|overwrite|replace|drop|sit|live|say)\b|"
    r"\b(?:first version|first repair)\b|\bcorrection of\s+20\d{2}\b|"
    # Provenance of a rule rather than the rule: cite the item, not who decided it.
    r"\bthe owner's\b|\(owner decision\b",
    re.IGNORECASE,
)


def source_history(sources):
    failures = []
    for path, text in sources:
        if not path.startswith("src/") or not path.endswith(".py"):
            continue
        tree = ast.parse(text)
        prose = [
            (node.lineno, node.value)
            for node in ast.walk(tree)
            if isinstance(node, ast.Constant) and isinstance(node.value, str)
        ]
        prose.extend(
            (token.start[0], token.string)
            for token in tokenize.generate_tokens(io.StringIO(text).readline)
            if token.type == tokenize.COMMENT
        )
        for line, value in prose:
            normalized = " ".join(value.split())
            if path in {"src/pyflightstream/fsi/cli.py", "src/pyflightstream/workspace/cli.py"}:
                normalized = normalized.replace("deprecated since 0.40.0", "deprecated")
            if SOURCE_HISTORY.search(normalized) or HISTORY.search(normalized):
                # These are recorded provenance values, not development prose.
                if (path, value) in {
                    (
                        "src/pyflightstream/script/motion.py",
                        "decision of 2026-10-01, not measured",
                    ),
                    (
                        "src/pyflightstream/post/field_frames.py",
                        "decision of 2026-10-01, not measured",
                    ),
                }:
                    continue
                failures.append((path, line, normalized[:180]))
    return failures


def test_p0420_sweeps_source_history_narration():
    assert not (failures := source_history(tracked_texts())), failures


@pytest.mark.parametrize(
    "phrase",
    [
        "Added in 0.24.0",
        "since the 0.24.0 review",
        "until 0.26.0 this returned a value",
        "Measured 2026-08-04",
        "measured against the solver on 2026-08-08",
        "verified 2026-10-12",
        "The first version used to accept a path",
        "the default (the owner's FR-69 decision)",
        "frames that entered (owner decision, as stated)",
    ],
)
def test_p0420_sweeps_source_history_planted_control(monkeypatch, phrase):
    for source in (f'"""{phrase}"""', f"raise ValueError({phrase!r})", f"# {phrase}\n"):
        monkeypatch.setattr(
            sys.modules[__name__],
            "tracked_texts",
            lambda source=source: [("src/fixture.py", source)],
        )
        with pytest.raises(AssertionError):
            test_p0420_sweeps_source_history_narration()
    for allowed in (
        "Migrate a 0.38.0 workspace",
        "Will be removed in 0.43.0",
        "FlightStream 26.125 build 10052026",
        "package_version = '0.42.0'",
    ):
        assert not source_history([("src/fixture.py", f'"""{allowed}"""')])


def nav_entries(items):
    for item in items:
        if isinstance(item, dict):
            for title, target in item.items():
                if isinstance(target, list):
                    yield from nav_entries(target)
                else:
                    yield title, target


def test_p0420_sweeps_reference_page_and_private_dataset_boundary():
    path = ROOT / "docs/references.md"
    assert path.is_file(), "The public reference register is missing"
    text = path.read_text(encoding="utf-8")
    ids = re.findall(r"^### (REF-\d+)$", text, re.MULTILINE)
    # REF-59 to REF-81 are the method-layer references of 0.43.0; REF-37 stays a gap.
    assert ids == [f"REF-{number:02}" for number in range(1, 82) if number != 37]
    dataset = text.split("### REF-58", 1)[1].split("\n### ", 1)[0]
    assert "https://zenodo.org/records/23025105" in dataset
    info = (ROOT / "guide/latex-sources/shared/info.tex").read_text(encoding="utf-8")
    assert "Zenodo, 2026. [REF-58]" in info
    for build in (
        "25.000",
        "25.100",
        "26.000",
        "26.100",
        "26.101",
        "26.120",
        "26.121",
        "26.122",
        "26.123",
        "26.124",
        "26.125",
    ):
        assert f"**FSM-{build}**" in text
    config = yaml.safe_load((ROOT / "properdocs.yml").read_text(encoding="utf-8"))
    reference = next(item["Reference"] for item in config["nav"] if "Reference" in item)
    assert ("References", "references.md") in list(nav_entries(reference))


def test_p0420_docs_clean_one_architecture_page():
    config = yaml.safe_load((ROOT / "properdocs.yml").read_text(encoding="utf-8"))
    entries = list(nav_entries(config["nav"]))
    architecture = [(title, target) for title, target in entries if "architecture" in title.lower()]
    assert architecture == [("Architecture", "architecture.md")], architecture
    contributing = next(item["Contributing"] for item in config["nav"] if "Contributing" in item)
    assert (
        "Contributor rules",
        config["site_url"] + "architecture/#architectural-decisions",
    ) in list(nav_entries(contributing))
    assert "/srs/architecture-srs.md" in config["exclude_docs"].split()
    core = (ROOT / "docs/srs/architecture-srs.md").read_text(encoding="utf-8")
    assert "## Architectural decisions" in core


# The names searched for are assembled here, so the guard does not find itself.
_ESTATE_GEOMETRY = re.compile("xpr" + "op", re.IGNORECASE)
_ESTATE_FOLDER = re.compile("Geo" + "verse(?=[A-Z])")
_ESTATE_NUMBER = re.compile(r"\bGEO" + r"-(?=\d|ART\b|XXX\b)")
_ARCHIVE_LOCATOR = "GEO" + "-106-PYFLIGHTSTREAM-INTERNAL-REPORTS"

#: True exceptions: a path and why it keeps a folder name or an identifier. No
#: exception covers the geometry name.
_ESTATE_EXCEPTIONS = {
    "tests/tier1_offline/test_goal033_delivery.py": "a guard pattern that names machine folders",
    "tests/tier1_offline/test_p0570_geometry_mesh.py": "a guard that asserts a folder is absent",
} | dict.fromkeys(
    (
        "reports/PFS-2003.07_late-setting-evidence_2026-10-16.md",
        "reports/PFS-2005.07_frame-index-evidence_2026-10-16.md",
        "reports/PFS-2006.02.01_reference-candidates_2026-10-16.md",
        "reports/PFS-2127.001_hover-normalization_2026-10-16.md",
        "reports/PFS-2131.001_build-comparison_2026-10-16.md",
        "reports/compat/CMP-26100_2026-10-16_altitude.md",
        "reports/compat/CMP-26100_2026-10-16_pfs-2001-03-02-altitude.yaml",
        "reports/compat/CMP-26100_2026-10-16_pfs-2003-10-01-altitude.yaml",
        "reports/compat/CMP-26100_2026-10-16_pfs-2003-10-02-altitude.yaml",
        "reports/compat/CMP-26124_2026-09-30_acoustics.yaml",
        "reports/compat/CMP-26124_2026-10-16_altitude.md",
        "reports/compat/CMP-26124_2026-10-16_pfs-2001-03-02-altitude.yaml",
        "reports/compat/CMP-26124_2026-10-16_pfs-2003-10-01-altitude.yaml",
        "reports/compat/CMP-26124_2026-10-16_pfs-2003-10-02-altitude.yaml",
        "reports/compat/CMP-26125_2026-10-16_altitude.md",
        "reports/compat/CMP-26125_2026-10-16_goal-033-g22-vorticity-lift-model.md",
        "reports/compat/CMP-26125_2026-10-16_goal-033-g22-vorticity-lift-model.yaml",
        "reports/compat/CMP-26125_2026-10-16_pfs-2001-03-02-altitude.yaml",
        "reports/compat/CMP-26125_2026-10-16_pfs-2003-10-01-altitude.yaml",
        "reports/compat/CMP-26125_2026-10-16_pfs-2003-10-02-altitude.yaml",
        "reports/physics/PHY-26125_2026-10-16_build-difference-against-26124.md",
    ),
    "a committed report, never edited",
)

#: A committed report and its record, never edited, excepted by their shared prefix.
_ESTATE_REPORT_PAIR = "reports/physics/PHY-26124_2026-10-16_"

#: TEMPORARY: owned by a lane in work. Remove each path after that lane merges.
_ESTATE_OWNED_BY_A_LANE = (
    "src/pyflightstream/cases/workflows/_vocabulary.py",
    "src/pyflightstream/post/_sim.py",
    "src/pyflightstream/post/_tables.py",
    "src/pyflightstream/post/provenance.py",
    "src/pyflightstream/post/qsteady_noise.py",
    "src/pyflightstream/qa/references/PHY-01.yaml",
    "src/pyflightstream/qa/references/PHY-02.yaml",
    "src/pyflightstream/qa/references/PHY-05.yaml",
    "src/pyflightstream/qa/references/PHY-06.yaml",
    "src/pyflightstream/qa/references/pressure-drag/PHY-01.yaml",
    "src/pyflightstream/qa/references/pressure-drag/PHY-02.yaml",
    "src/pyflightstream/qa/references/pressure-drag/PHY-05.yaml",
    "src/pyflightstream/qa/references/pressure-drag/PHY-06.yaml",
    "src/pyflightstream/run/_actions_counter.py",
    "src/pyflightstream/run/_campaign.py",
    "src/pyflightstream/run/_collect_notes.py",
    "src/pyflightstream/run/_executors.py",
    "src/pyflightstream/run/_points.py",
    "src/pyflightstream/run/_sweep.py",
    "src/pyflightstream/run/records.py",
    "src/pyflightstream/workspace/__init__.py",
    "src/pyflightstream/workspace/_mark_boundaries.py",
)

#: TEMPORARY: comments and records outside the files of the lane that widened
#: this guard, still to be cleaned.
_ESTATE_NOT_YET_CLEANED = (
    "pyproject.toml",
    "scripts/arch_metrics.py",
    "src/pyflightstream/results/tables.py",
    "src/pyflightstream/script/_ledger_tables.py",
    "tests/requirements_l3.csv",
    "tests/support_tier3.py",
    "tests/tier1_offline/_workflow_docs.py",
    "tests/tier1_offline/conftest.py",
    "tests/tier1_offline/fixtures/pfs2119_016_delete_surfaces_ids_2026-10-16.md",
    "tests/tier1_offline/test_conventions.py",
    "tests/tier1_offline/test_g05_volume_section.py",
    "tests/tier1_offline/test_goal022_translate.py",
    "tests/tier1_offline/test_matrix_run.py",
    "tests/tier1_offline/test_p0320_console.py",
    "tests/tier1_offline/test_p0320_e2_noise_emission.py",
    "tests/tier1_offline/test_p0320_fx1_restore_archive.py",
    "tests/tier1_offline/test_p0320_records.py",
    "tests/tier1_offline/test_p0330_docb_docstrings.py",
    "tests/tier1_offline/test_p0330_rows_and_homes.py",
    "tests/tier1_offline/test_p0340_run_usability.py",
    "tests/tier1_offline/test_post_products.py",
    "tests/tier1_offline/test_post_superfile.py",
    "tests/tier1_offline/test_probe_positions.py",
    "tests/tier1_offline/test_probes_planar.py",
    "tests/tier1_offline/test_tier3_offline.py",
    "tests/tier1_offline/test_unsteady_actions.py",
    "tests/tier1_offline/test_workflows.py",
    "tests/tier1_offline/test_workspace.py",
    "tools/shipped_surface.conf",
)

#: Paths that cite an archived report by the locator the command schema accepts.
#: Only that one string is passed over; any other folder or identifier fails.
_ESTATE_ARCHIVE_CITATIONS = (
    "scripts/build_command_coverage.py",
    "src/pyflightstream/commands/_schema.py",
    "src/pyflightstream/commands/actuators.yaml",
    "src/pyflightstream/commands/advanced_settings.yaml",
    "src/pyflightstream/commands/aeroelastic_coupling.yaml",
    "src/pyflightstream/commands/boundary_conditions.yaml",
    "src/pyflightstream/commands/motion_definitions.yaml",
    "src/pyflightstream/commands/probe_points.yaml",
    "src/pyflightstream/commands/solver_analysis.yaml",
    "src/pyflightstream/commands/solver_export.yaml",
    "src/pyflightstream/commands/solver_settings.yaml",
    "src/pyflightstream/commands/surface_sections.yaml",
    "src/pyflightstream/commands/unsteady_solver.yaml",
    "tests/tier1_offline/test_command_db.py",
    "tests/tier1_offline/test_p0390_r03.py",
    "tests/tier1_offline/test_regression_workspace_inputs_setup.py",
)


def estate_leaks(sources):
    """Path, line number (0 is the path itself) and kind of each leak."""
    passed_over = {*_ESTATE_EXCEPTIONS, *_ESTATE_OWNED_BY_A_LANE, *_ESTATE_NOT_YET_CLEANED}
    leaks = []
    for name, text in sources:
        for number, line in enumerate([name, *text.split("\n")]):
            if _ESTATE_GEOMETRY.search(line):
                leaks.append((name, number, "geometry name"))
            if name in passed_over or name.startswith(_ESTATE_REPORT_PAIR):
                continue
            if name in _ESTATE_ARCHIVE_CITATIONS:
                line = line.replace(_ARCHIVE_LOCATOR, "")
            if _ESTATE_FOLDER.search(line):
                leaks.append((name, number, "estate folder"))
            if _ESTATE_NUMBER.search(line):
                leaks.append((name, number, "estate identifier"))
    return leaks


def test_p0590_the_tracked_tree_names_nothing_private():
    assert not (leaks := estate_leaks(tracked_texts())), leaks


def test_p0590_the_estate_guard_planted_controls():
    geometry, folder, number = "xpr" + "op", "Geo" + "verseCloud", "GEO" + "-123"
    planted = f"{geometry}\n{folder}/file\n{number}\n{_ARCHIVE_LOCATOR}/reports/a.md"
    kinds = [(line, kind) for _, line, kind in estate_leaks([("tools/new.py", planted)])]
    assert kinds == [
        (1, "geometry name"),
        (2, "estate folder"),
        (3, "estate identifier"),
        (4, "estate identifier"),
    ]
    cited = "src/pyflightstream/commands/actuators.yaml"
    assert [line for _, line, _ in estate_leaks([(cited, planted)])] == [1, 2, 3]
    report = next(path for path in _ESTATE_EXCEPTIONS if path.startswith("reports/"))
    assert estate_leaks([(report, planted)]) == [(report, 1, "geometry name")]
    assert not estate_leaks([("README.md", "Geoverse Goddess, the public project name")])
