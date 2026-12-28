"""Tier 1: version registry behavior.

Ordering must come from the list position in ``commands/_meta.yaml``,
never from string or float comparison of the identifiers.

The alias tests below are the structural half of PFS-8. The vendor ships
every hotfix of a minor release under one release name, so two entries
legitimately carry the alias "26.12". Before the fix ``resolve`` matched
canonical-or-alias and returned the FIRST hit in release order, which
handed back the pre-hotfix build 26.120 for that name with no error at
all. Nothing noticed that two entries shared a name once the data was
allowed to contain one.
"""

import pytest

from pyflightstream import versions
from pyflightstream.commands import CommandNotInVersionError
from pyflightstream.versions import (
    AmbiguousVersionAliasError,
    FsVersion,
    UnknownVersionError,
    _candidate_note,
    known_versions,
    resolve,
)


def test_p0430_fd02_manual_editions_cannot_poison_later_reads():
    """Mutating manual_editions() must not change the process registry."""
    editions = versions.manual_editions()
    original = dict(editions)
    with pytest.raises(TypeError):
        editions["26.125"] = "untrusted replacement"
    try:
        assert dict(versions.manual_editions()) == original
    finally:
        versions.manual_editions.cache_clear()


def test_p0440_manual_editions_test_requires_assignment_refusal():
    import ast
    import inspect

    tree = ast.parse(inspect.getsource(test_p0430_fd02_manual_editions_cannot_poison_later_reads))
    contexts = [
        item.context_expr
        for node in ast.walk(tree)
        if isinstance(node, ast.With)
        for item in node.items
    ]
    assert any(ast.unparse(call) == "pytest.raises(TypeError)" for call in contexts)


@pytest.mark.parametrize("obsolete", ["two lru caches", "_versions.manual_editions"])
def test_p0440_mutable_inventory_describes_only_the_remaining_cache(obsolete):
    import inspect

    from tests.tier1_offline.conftest import _mutable_module_state

    text = inspect.getsource(_mutable_module_state)
    assert obsolete not in text


@pytest.mark.parametrize("value", [26.124, 26.120, None, 26, True])
def test_p0430_fd02_resolve_names_the_string_remedy(value):
    """resolve(26.120) must explain the information lost by a float."""
    with pytest.raises(UnknownVersionError) as caught:
        resolve(value)
    assert "pass the canonical identifier as a string" in str(caught.value)
    assert "float cannot hold 26.120" in str(caught.value)
    assert type(value).__name__ in str(caught.value)


@pytest.mark.parametrize("value", [" 26.124 ", "\t26.124\n"])
def test_p0430_fd02_resolve_strips_surrounding_whitespace(value):
    assert resolve(value) is resolve("26.124")


@pytest.mark.parametrize("value", ["26.121\n", "２６.１２１", "٢٦.١٢١"])
def test_p0430_fd02_value_object_requires_complete_ascii_identifier(value):
    with pytest.raises(UnknownVersionError, match="canonical YY.XXX"):
        FsVersion(value, "26.12", 0, inherits_base=True)


@pytest.mark.parametrize("section", ["versions", "manual_editions"])
def test_p0430_fd02_yaml_identifiers_must_be_quoted(section, tmp_path, monkeypatch):
    """An unquoted 26.120 must be refused before its zero is lost."""
    text = (
        "versions: [{canonical: 26.120, alias: '26.12'}]"
        if section == "versions"
        else "manual_editions: {26.120: 'manual'}"
    )
    (tmp_path / "_meta.yaml").write_text(text, encoding="utf-8")
    reader = versions.known_versions if section == "versions" else versions.manual_editions
    reader.cache_clear()
    with monkeypatch.context() as patch:
        patch.setattr(versions.resources, "files", lambda _: tmp_path)
        try:
            with pytest.raises(UnknownVersionError, match="quoted.*string"):
                reader()
        finally:
            reader.cache_clear()


def test_known_versions_ordered_by_list_position():
    """Release order, and the 25 series is at the FRONT.

    Registering 25.000 and 25.100 on 2026-08-09 is what makes this list
    worth pinning rather than merely long. They were obtained after
    every 26 build and belong before all of them, so the append-only
    rule was exercised in the direction that reads like a violation and
    is not: nothing was dropped, and the list is ordered by RELEASE
    order, which is why an entry can arrive at the front.
    """
    versions = known_versions()
    assert [v.canonical for v in versions] == [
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
        "26.126",
        "26.127",
        "27.060",
    ]
    assert [v.index for v in versions] == list(range(len(versions)))
    # strict=False on purpose: this zips the list against itself
    # shifted by one, so the shorter tail is the pairing, not a bug.
    pairs = list(zip(versions, versions[1:], strict=False))
    assert len(pairs) == len(versions) - 1
    assert all(a < b for a, b in pairs)
    assert all(b >= a for a, b in pairs)


def test_resolve_accepts_canonical_and_instance():
    """The alias is no longer among them, and that is the point.

    Until 2026-08-04 ``resolve("26.1")`` returned 26.100, because only one
    registered build carried that vendor name. The February 2026 build was
    then added and the May build appended beside it, so two builds share
    "26.1" exactly as 26.120 and 26.121 share "26.12". The alias stopped
    selecting one and the refusal below is what a caller now gets. The
    companion test asserts that refusal names both candidates.
    """
    by_canonical = resolve("26.100")
    assert by_canonical.canonical == "26.100"
    assert by_canonical.alias == "26.1"
    assert resolve(by_canonical) is by_canonical
    assert resolve("26.101").canonical == "26.101"


def test_resolve_unknown_version_lists_known_ones():
    with pytest.raises(UnknownVersionError) as excinfo:
        resolve("25.3")
    message = str(excinfo.value)
    assert "25.3" in message
    # Derived, not listed: the hardcoded five here silently stopped
    # covering the registry when the 25 series was registered, and a
    # message that omits a known version is exactly what this test is
    # for.
    for version in known_versions():
        assert version.canonical in message, (version.canonical, message)


def test_ordering_is_not_string_or_float_ordering():
    # "26.1" < "26.12" would hold for strings and floats alike; the
    # registry must order by release position even if the scheme changed.
    # By canonical, not by alias: "26.1" stopped selecting one build on
    # 2026-08-04, when the February 2026 install was registered beside
    # the May one.
    v26_100 = resolve("26.100")
    v26_120 = resolve("26.120")
    assert v26_100 < v26_120
    assert sorted([v26_120, v26_100]) == [v26_100, v26_120]


def test_str_returns_canonical():
    assert str(resolve("26.120")) == "26.120"


def test_hand_built_version_must_follow_the_scheme():
    with pytest.raises(UnknownVersionError):
        FsVersion(canonical="26.12", alias="26.12", index=0)


def test_comparison_with_other_types_is_rejected():
    with pytest.raises(TypeError):
        resolve("26.120") < "26.120"  # noqa: B015


# --------------------------------------------------------------------------
# The ambiguous-alias guard (PFS-8, 2026-08-02, implementing
# SEAT-FTSALIAS as the author answered it).
# --------------------------------------------------------------------------


def _aliases_by_count() -> tuple[dict[str, list[str]], dict[str, list[str]]]:
    """Split registered aliases into the unique ones and the shared ones.

    Returns
    -------
    tuple of dict
        ``(unique, shared)``, each mapping an alias to the canonical
        identifiers carrying it. Derived from the live registry, so the
        assertions below keep covering every version ever appended.
    """
    by_alias: dict[str, list[str]] = {}
    for version in known_versions():
        by_alias.setdefault(version.alias, []).append(version.canonical)
    unique = {alias: names for alias, names in by_alias.items() if len(names) == 1}
    shared = {alias: names for alias, names in by_alias.items() if len(names) > 1}
    return unique, shared


def test_the_registry_actually_contains_a_shared_alias():
    # Guards the two tests below against passing vacuously. 26.120 and
    # 26.121 are both shipped as "26.12"; if a later edit made every
    # alias unique again, the sharing test would assert over an empty
    # set and could no longer fail.
    _, shared = _aliases_by_count()
    assert shared, (
        "no registered alias is shared, so test_a_shared_alias_is_refused proves "
        "nothing; if the vendor stopped reusing release names, delete both tests "
        "deliberately rather than leaving one that cannot fail"
    )


def test_a_shared_alias_is_refused_and_names_every_candidate():
    _, shared = _aliases_by_count()
    for alias, canonicals in shared.items():
        with pytest.raises(AmbiguousVersionAliasError) as excinfo:
            resolve(alias)
        message = str(excinfo.value)
        for canonical in canonicals:
            assert canonical in message, (
                f"the refusal for {alias!r} must name {canonical} so the caller "
                f"can choose; it said: {message}"
            )
        assert excinfo.value.alias == alias
        assert set(excinfo.value.candidates) == set(canonicals)


def test_the_refusal_says_which_candidate_is_which_build():
    """Naming the candidates is not enough; the caller has to choose.

    The parenthetical after each identifier is the only thing in the
    message that distinguishes the builds, so it is the operative
    content. A QA pass measured it unasserted: making the note return
    one constant left the whole suite green while the refusal named two
    candidates and helped with neither.

    What the parenthetical CARRIES changed on 2026-08-05. It used to
    read "the official release" and "hotfix build N", which is a
    statement about the identifier, and for the 26.1 pair that statement
    is false: 26.100 and 26.101 are the February and May 2026 releases,
    not a release and its hotfix, which is the whole reason
    `FsVersion.inherits_base` exists. The refusal was teaching the
    descent claim the registry had just been changed to deny. It carries
    the vendor build number now, which is what the two solvers print and
    the only thing a user holding two installs can match.
    """
    with pytest.raises(AmbiguousVersionAliasError) as excinfo:
        resolve("26.12")
    message = str(excinfo.value)
    assert "26.120 (vendor build 7012026)" in message, message
    assert "26.121 (vendor build 7262026)" in message, message
    assert "hotfix build" not in message, message

    # The 26.1 pair is the case the wording was corrected for. Both of
    # its builds carry a number since 2026-08-09, so this pair no longer
    # exercises the unrecorded branch; the test below does that directly
    # rather than letting the branch go quietly uncovered.
    with pytest.raises(AmbiguousVersionAliasError) as excinfo:
        resolve("26.1")
    message = str(excinfo.value)
    assert "26.100 (vendor build 2122026)" in message, message
    assert "26.101 (vendor build 5012026)" in message, message


def test_a_candidate_with_no_recorded_build_says_so():
    """The unrecorded branch outlived the registry state that reached it.

    Every registered build carries a number as of 2026-08-09, so no
    ambiguous alias can produce this phrasing from the real registry any
    more. The branch is still live: a build is registered before it is
    ever run, and the evening this was written three builds sat in the
    registry without numbers. Asserting it on a synthetic entry keeps it
    covered without pretending the registry can still reach it.
    """
    unrecorded = FsVersion(canonical="27.000", alias="27.0", index=99, build=None)
    assert _candidate_note(unrecorded) == "27.000 (no vendor build recorded here yet)"

    recorded = FsVersion(canonical="27.000", alias="27.0", index=99, build="1012027")
    assert _candidate_note(recorded) == "27.000 (vendor build 1012027)"


@pytest.mark.parametrize(
    ("canonical", "expected"),
    [
        ("26.000", "the official release"),
        ("26.120", "the official release"),
        ("26.121", "hotfix build 1"),
        ("26.125", "hotfix build 5"),
    ],
)
def test_the_hotfix_digit_reads_as_the_build_it_indexes(canonical, expected):
    assert versions._build_note(canonical) == expected


def test_a_unique_alias_still_resolves_to_its_own_entry():
    unique, _ = _aliases_by_count()
    assert unique, "the registry must keep at least one unambiguous alias"
    for alias, (canonical,) in unique.items():
        assert resolve(alias).canonical == canonical


def test_every_canonical_resolves_to_itself():
    for version in known_versions():
        assert resolve(version.canonical) is version


def test_a_canonical_is_not_shadowed_by_an_earlier_entrys_alias(monkeypatch):
    # Canonical identifiers are matched across the WHOLE registry before
    # any alias is considered. The real registry cannot exercise that
    # ordering today (no alias equals another entry's canonical), so the
    # test above would pass on the pre-fix first-match-wins body and is a
    # regression check rather than a guard. This one is the guard: a
    # synthetic registry in which the first entry's alias is the second
    # entry's canonical. First-match-wins returns the wrong build here.
    shadowing = (
        FsVersion(canonical="26.900", alias="26.910", index=0),
        FsVersion(canonical="26.910", alias="26.91", index=1),
    )
    monkeypatch.setattr(versions, "known_versions", lambda: shadowing)
    assert resolve("26.910").canonical == "26.910"
    assert resolve("26.91").canonical == "26.910"
    assert resolve("26.900").canonical == "26.900"


def test_a_hand_built_hotfix_version_must_state_its_descent():
    """The refusal has to live on the VALUE OBJECT, not only in the loader.

    Round 1 of this review put it in the YAML reader alone. `FsVersion`
    kept `inherits_base = True` as its default, `Script` accepts an
    `FsVersion` in its documented signature, and `resolve` returns a
    hand-built one unchanged, so the original defect stayed reachable
    through the public surface:
    `Script(FsVersion(canonical="26.101", ...))` emitted
    SET_AXIAL_SEPARATION_BOUNDARIES, a February-only command, onto a May
    build. The attribute docstring said the silent default had been
    removed while line 168 offered it.
    """
    with pytest.raises(UnknownVersionError, match="states no inherits_base"):
        FsVersion(canonical="26.101", alias="26.1", index=2)
    # Stating it either way is accepted: the refusal is against silence,
    # not against inheriting.
    assert FsVersion(canonical="26.101", alias="26.1", index=2, inherits_base=True).inherits_base
    assert not FsVersion(
        canonical="26.101", alias="26.1", index=2, inherits_base=False
    ).inherits_base
    # A base release has nothing to inherit from, so it needs no flag and
    # settles to True inert. Without this control the fix could have been
    # "refuse every version that omits the flag", which would refuse the
    # three quarters of the registry that cannot use it.
    assert FsVersion(canonical="26.120", alias="26.12", index=3).inherits_base


def test_the_emitter_refuses_a_february_command_on_a_hand_built_may_version():
    """The defect end to end, through the public constructor.

    `Script` documents `str | FsVersion`, so this is the supported input
    type rather than a back door, and it is how the round-1 fix was
    measured incomplete.
    """
    from pyflightstream.script import Script, helpers

    with pytest.raises(UnknownVersionError, match="states no inherits_base"):
        Script(version=FsVersion(canonical="26.101", alias="26.1", index=2))

    stated = FsVersion(canonical="26.101", alias="26.1", index=2, inherits_base=False)
    script = Script(version=stated)
    with pytest.raises(CommandNotInVersionError, match="SET_AXIAL_SEPARATION_BOUNDARIES"):
        helpers.solver_settings(script, axial_separation_boundaries=[1])


def test_resolve_replaces_a_hand_built_version_that_names_a_registered_build():
    """The constructor refusal rejects SILENCE; this rejects a wrong statement.

    Round two put the refusal in `FsVersion.__post_init__`, so a hotfix
    index had to state `inherits_base`. It could state it wrongly:
    `FsVersion(canonical="26.101", ..., inherits_base=True)` passed the
    constructor, `resolve` handed it straight back, and the emitter wrote
    the February commands onto a May build again, one keyword away from
    the guard. The registry is the authority for every field that
    describes a BUILD rather than an identifier, so resolve returns the
    registry's own object for a registered canonical.
    """
    lying = FsVersion(canonical="26.101", alias="26.1", index=99, inherits_base=True)
    resolved = resolve(lying)
    assert resolved.inherits_base is False
    assert resolved.index == resolve("26.101").index
    assert resolved.build == "5012026"
    assert resolved is resolve("26.101")


def test_an_unregistered_version_object_passes_through_unchanged():
    """The control, and the reason reconciliation is not a refusal.

    Synthetic versions are built deliberately by the test suites of this
    package, and refusing them would make a fixture registry impossible.
    Only a REGISTERED canonical is replaced.
    """
    synthetic = FsVersion(canonical="26.900", alias="26.9", index=42)
    assert resolve(synthetic) is synthetic


def test_the_emitter_cannot_be_told_a_registered_build_inherits_when_it_does_not():
    """End to end, through the documented `Script(version=...)` input."""
    from pyflightstream.script import Script, helpers

    lying = FsVersion(canonical="26.101", alias="26.1", index=2, inherits_base=True)
    script = Script(version=lying)
    with pytest.raises(CommandNotInVersionError, match="SET_AXIAL_SEPARATION_BOUNDARIES"):
        helpers.solver_settings(script, axial_separation_boundaries=[1])


def test_a_version_the_registry_does_not_know_inherits_nothing():
    """One index over from where round three closed it.

    `resolve` reconciles a REGISTERED canonical against the registry and
    passes an unregistered one through, which is what fixture registries
    need. An unregistered hotfix index then inherited its base release's
    whole record set: 26.122 received 148 commands from 26.120, and
    26.102 emitted the February-only separation family, while the string
    forms of both raised for not being registered. The two documented
    input types of one parameter disagreed about whether a build exists.

    26.122 was registered on 2026-08-10 and stopped being an example of
    the thing this test is about, so the pair below moved up the series.
    The original numbers stay in this paragraph because they are what
    the defect did, and 26.102 is kept as the second case for the same
    reason it was chosen: it is a hotfix index of the OTHER release.

    The registry answers now, in the layer that consumes the fact, so a
    build it has never heard of has no recorded descent.
    """
    from pyflightstream.commands import CommandRegistry
    from pyflightstream.script import Script

    registry = CommandRegistry.load()
    for canonical in ("26.199", "26.102"):
        unregistered = FsVersion(canonical=canonical, alias="26.1", index=99, inherits_base=True)
        view = registry.for_version(unregistered)
        assert sum(1 for _ in view) == 0, f"{canonical} sees commands it has no evidence for"
        with pytest.raises(CommandNotInVersionError):
            Script(version=unregistered).emit("SET_BOUNDARY_LAYER_TYPE", "TURBULENT")

    # The control: a REGISTERED hotfix still inherits, or the fix would
    # have emptied the 26.121 column of the compatibility matrix.
    registered = resolve("26.121")
    assert sum(1 for _ in registry.for_version(registered)) > 100


def test_the_registry_overrides_what_a_hand_built_version_claims_either_way():
    """Reading the flag off the argument let the caller decide a registry fact."""
    from pyflightstream.commands import CommandRegistry

    registry = CommandRegistry.load()
    # A witness is found rather than named: this test named
    # SET_BOUNDARY_LAYER_TYPE until the 2026-08-08 backfill gave that
    # command its own 26.121 row, and the test then failed over correct
    # work rather than over the rule it guards.
    name = next(
        name
        for name, entry in sorted(registry.commands.items())
        if "26.121" not in entry.versions and "26.120" in entry.versions
    )
    entry = registry.commands[name]
    denying = FsVersion(canonical="26.121", alias="26.12", index=4, inherits_base=False)
    evidence = entry.evidence_in(denying)
    assert evidence is not None and evidence.inherited and evidence.source == "26.120", name


def test_p0510_26126_is_registered_with_the_build_its_log_prints():
    """FR-3402: 26.126 is registered with build 10282026, after 26.125, inheriting nothing.

    Control: 26.125 keeps its own build.
    """
    v126, v125 = resolve("26.126"), resolve("26.125")
    assert (v126.build, v126.prints, v126.inherits_base) == ("10282026", "2612", False)
    assert v125.build == "10052026" and v125 < v126


def test_p0510_every_26125_row_is_carried_to_26126_with_its_status_mapped():
    """FR-3402: each command with a 26.125 row has a 26.126 row; verified becomes documented,
    the rest keep their status, and every carried note says it was carried.

    A status a 26.125 run decided (verified, broken, or removed citing its
    report) is documented on 26.126 and cites no report, because a citation
    must be a run on its own build; the note names the 26.125 report instead.

    Control: no command gains a 26.126 row without a 26.125 one.
    """
    from pyflightstream.commands import CommandRegistry

    registry = CommandRegistry.load()
    v126, v125 = resolve("26.126"), resolve("26.125")
    carried = judged = 0
    for name, entry in registry.commands.items():
        old, new = entry.versions.get("26.125"), entry.versions.get("26.126")
        assert (old is None) == (new is None), name
        if old is None:
            continue
        assert entry.status_in(v126) == new and entry.status_in(v125) == old
        if new.report is not None:
            # judged by a run on 26.126 itself (the 2026-10-30 probe campaign)
            assert new.report.startswith("reports/compat/CMP-26126_"), name
            judged += 1
            continue
        carried += 1
        run_decided = str(old.status) in {"verified", "broken"} or (
            str(old.status) == "removed" and old.report is not None
        )
        expected = "documented" if run_decided else str(old.status)
        assert str(new.status) == expected, name
        if old.report is not None and str(old.status) != "verified":
            assert old.report in new.note, name
        assert new.note.startswith("Carried from 26.125"), name
    assert carried + judged > 370 and judged > 150


def test_p0510_26126_is_operational_on_its_own_runs():
    """FR-3402: 26.126 is operational on evidence measured on 26.126 itself: the probe
    campaigns of 2026-10-30 judged its commands and the minimal workflow builds.

    Control: 26.125, whose rows cite its own runs, stays operational.
    """
    import pyflightstream

    rows = {r.canonical: r for r in pyflightstream.support_table()}
    assert "26.126 is operational" in rows["26.126"].summary
    assert rows["26.126"].commands_probed > 150 and not rows["26.126"].workflow_missing
    assert "26.125 is operational" in rows["26.125"].summary


def test_p0510_the_commands_26126_refuses_are_recorded_by_name():
    """FR-3402: the probe campaigns on 26.126 measured one name refused and six commands that
    stop the script; each is recorded so on 26.126 and cites a 26.126 run.

    Control: the rotor and solver commands the unsteady rotor workflow emits are verified.
    """
    from pyflightstream.commands import CommandRegistry

    commands = CommandRegistry.load().commands
    v126 = resolve("26.126")
    broken = {
        "CAD_CREATE_IMPORT_CURVE_TXT",
        "CAD_CREATE_AUTO_CROSS_SECTIONS",
        "CREATE_NEW_6DOF_EXTERNAL_FORCE",
        "NEW_STREAMLINE_DISTRIBUTION",
        "CREATE_FREE_SURFACE_TFI_MESH",
        "NEW_OFF_BODY_STREAMLINE",
    }
    for name in broken:
        record = commands[name].status_in(v126)
        assert str(record.status) == "broken" and record.report.startswith(
            "reports/compat/CMP-26126_"
        ), name
    removed = commands["SET_VORTICITY_LIFT_MODEL"].status_in(v126)
    assert str(removed.status) == "removed" and "CMP-26126_" in removed.report
    assert str(commands["SOLVER_SET_AOA"].status_in(v126).status) == "verified"


def test_p0520_26127_is_registered_with_the_build_its_banner_prints():
    """FR-3406: 26.127 follows 26.126, inherits nothing, and is registered with the build its
    banner printed, which is 26.126's build number: the two cannot be told apart by a log.

    Control: 26.125 keeps its own, different build.
    """
    v127, v126, v125 = resolve("26.127"), resolve("26.126"), resolve("26.125")
    assert (v127.build, v127.prints, v127.inherits_base) == ("10282026", "2612", False)
    assert v126 < v127 and v127.build == v126.build
    assert v125.build != v127.build


def test_p0520_every_26126_command_has_a_26127_row_read_or_carried_with_its_grammar():
    """FR-3406: retain the previous form unless the new edition states a change.
    Each reading cites its own page and every run cites its own build.

    Control: every new row has an edition citation and the commands FSM-26.127 stops
    printing keep a row (an edition is not a run).
    """
    from pyflightstream.commands import CommandRegistry

    registry = CommandRegistry.load()
    v127, v126 = resolve("26.127"), resolve("26.126")
    on126, on127 = registry.for_version(v126), registry.for_version(v127)
    additions = {"FREE_SURFACE_WAVE_PROFILE_EXPORT": "FSM-26.127 p.338"}
    assert {
        name
        for name, entry in registry.commands.items()
        if "26.127" in entry.versions and "26.126" not in entry.versions
    } == additions.keys()
    read = carried = judged = 0
    for name, entry in registry.commands.items():
        old, new = entry.versions.get("26.126"), entry.versions.get("26.127")
        if old is not None:
            assert new is not None, name
        if new is None:
            continue
        if name in additions:
            assert name in on127 and new.note.startswith(additions[name]), name
            # Its own run of 2026-12-27 judged it; the page omits the output path.
            assert new.report.startswith("reports/compat/CMP-26127_"), name
            assert str(new.status) == "verified", name
            judged += 1
            continue
        if name in on126 and name in on127:
            before, after = on126[name], on127[name]
            if before.args != after.args or before.layout != after.layout:
                assert new.note.startswith("FSM-26.127 p."), name
                assert "unchanged from" not in new.note and "Wording only" not in new.note, name
        if new.report is not None:
            assert new.report.startswith("reports/compat/CMP-26127_"), name
            assert "no run on 26.127" not in new.note, name
            judged += 1
        elif new.note.startswith("FSM-26.127 p."):
            assert str(new.status) == "documented", name
            assert any(
                text in new.note for text in ("unchanged from FSM-26.125", "No run on 26.127 yet")
            ), name
            read += 1
        else:
            assert new.note.startswith("Carried from 26.126"), name
            carried += 1
    assert read + carried + judged == 383 and judged > 150
    for dropped in ("ACOUSTIC_SOURCES", "DETECT_LEADING_EDGES_WAKES_BY_SURFACE"):
        assert dropped in on127, dropped


def test_p0520_26127_is_operational_on_its_own_runs():
    """FR-3406: 26.127 is operational on evidence measured on 26.127 itself: the probe
    campaigns of 2026-10-30 judged its commands and the minimal workflow builds.

    Control: 26.126 stays operational on its own runs.
    """
    import pyflightstream

    rows = {r.canonical: r for r in pyflightstream.support_table()}
    assert "26.127 is operational" in rows["26.127"].summary
    assert rows["26.127"].commands_probed > 150 and not rows["26.127"].workflow_missing
    assert "26.126 is operational" in rows["26.126"].summary


def test_p0520_the_commands_26127_refuses_are_recorded_by_name():
    """FR-3406: the probe campaigns on 26.127 measured three names refused and one command
    that misses its effect; each is recorded so on 26.127 and cites a
    26.127 run. The Acoustics Toolbox, which FSM-26.127 no longer prints, ran.

    Control: the rotor and solver commands the unsteady rotor workflow emits are verified.
    """
    from pyflightstream.commands import CommandRegistry

    commands = CommandRegistry.load().commands
    v127 = resolve("26.127")
    expected = {
        "CAD_CREATE_AUTO_ANNULAR_CROSS_SECTIONS": "broken",
        "SET_MOTION_FSI_EXECUTABLE": "removed",
        "SET_MOTION_FSI_STRUCTURAL_NODES": "removed",
        "SET_VORTICITY_LIFT_MODEL": "removed",
    }
    for name, status in expected.items():
        record = commands[name].status_in(v127)
        assert str(record.status) == status, name
        assert record.report.startswith("reports/compat/CMP-26127_"), name
    for name in ("SOLVER_SET_AOA", "ACOUSTIC_SOURCES"):
        assert str(commands[name].status_in(v127).status) == "verified", name


def test_p0590_command_evidence_starts_over_on_27060():
    """FR-3837: retain the previous scope and grammar except for reviewed edition differences."""
    from pyflightstream.commands import CommandRegistry

    registry = CommandRegistry.load()
    before = registry.for_version(resolve("26.127"))
    after = registry.for_version(resolve("27.060"))
    changed = {
        "CAD_CREATE_AUTO_CROSS_SECTIONS",
        "NEW_OFF_BODY_STREAMTUBE",
        "CREATE_AIRFOIL_SEPARATION",
        "CREATE_AXIAL_VORTEX_SEPARATION",
        "CREATE_STRATFORD_BULK_SEPARATION",
    }
    for name, entry in registry.commands.items():
        old, new = entry.versions.get("26.127"), entry.versions.get("27.060")
        if old is not None:
            assert new is not None, name
        if new is None:
            continue
        if str(new.status) in ("verified", "broken") or new.report:
            assert new.report and "/CMP-27060_" in new.report, name
        else:
            assert new.report is None and new.probe_ref is None, name
            expected = "removed" if name == "SET_OUTFLOW_TRAILING_EDGES" else "documented"
            assert str(new.status) == expected, name
        refused = str(new.status) == "removed" and new.report is not None
        opening = ("FSM-27.060 p.", "Carried from 26.127")
        assert new.note, name
        assert new.note.startswith(opening) or (refused and "the solver refused" in new.note), name
        if refused:
            assert name not in after, name
        elif old is not None and str(old.status) != "removed" and name not in changed:
            assert after[name].args == before[name].args, name
            assert after[name].layout == before[name].layout, name
    # FREE_SURFACE_WAVE_PROFILE_EXPORT (FSM-26.127 p.338) also has a 26.127 row.
    assert sum("26.127" in entry.versions for entry in registry.commands.values()) == 383


def test_p0590_latest_build_of_each_release_has_no_unread_differences():
    """The registry orders builds within each release, including repeated aliases."""
    from pyflightstream.commands import CommandRegistry

    latest = {version.alias: version.canonical for version in known_versions()}
    registry = CommandRegistry.load()
    unread = [
        (build, name)
        for build in latest.values()
        for name, entry in registry.commands.items()
        if (row := entry.versions.get(build))
        and ("until that difference is read" in (row.note or "") or "unread" in (row.note or ""))
    ]
    assert not unread, unread
