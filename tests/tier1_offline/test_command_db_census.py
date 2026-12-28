"""Tier 1: the per-build census, pinned so a silent loss of rows fails.

The database's evidence rows are checked one at a time everywhere else:
a citation exists, a status matches its report, an override differs from
its base. Nothing checked the TOTAL, and the total is what the release
notes, the SRS and the support levels all quote.

That gap has a shape. 122 version rows were written in one pass during
v0.5.0 from manual pages that cannot be committed, so no test in this
repository can re-derive them; a later edit deleting a chapter's worth
would leave every per-row guard green while the emitter quietly began
refusing commands the caller's own manual documents, which is the exact
failure those rows were written to end. A census cannot tell a right row
from a wrong one, but it can tell 345 from 305, and the drop is the
thing that goes unnoticed.
"""

import pytest

from pyflightstream.commands import CommandNotInVersionError, CommandRegistry, Status
from pyflightstream.support import SupportLevel, support_table
from pyflightstream.versions import known_versions

#: Measured 2026-08-08 on the v0.5.0 tree, and the three oldest builds
#: moved on 2026-08-10 when their own manual pages were read command by
#: command. Emittable means the version view returns the entry: present
#: with recorded evidence, of any status except `removed`, hotfix
#: inheritance honoured.
#:
#: The rise decomposes three times over, and stating the arithmetic is
#: the point of pinning the numbers: a rise that does not decompose into
#: named work is a rise nobody can account for. Reading the three
#: editions' own pages gave nineteen per-version grammar rows, +10, +5
#: and +4. Entering the sixteen commands only those editions document
#: gave +16, +8 and +7. And the row-level completeness measure found one
#: command missing its row on each of the three, +1 each: the coverage
#: sweep compares entry NAMES and cannot see an entry missing an
#: edition, so EXPORT_ALL_SURFACE_STREAMLINES read as covered while
#: three builds could not emit it.
#:
#: 26.100 FELL by one on 2026-09-15, a measured removal and not a lost row:
#: its solver ends a script at SET_MOTION_IS_ROTOR in every form and its
#: executable carries no such command (RPT-049). The row stays, as removed.
EMITTABLE = {
    # PFS-2003.11, commit 8dbf817b: edition-specific IMPORT_CAD and
    # CAD_CREATE_IMPORT_CURVE_CCS on all three; SET_SCENE_CONTOUR and
    # NEW_OFF_BODY_STREAMTUBE on the two 25.x editions. No solver promotion.
    "25.000": 272,
    "25.100": 274,
    "26.000": 276,
    # 2026-10-12, measured removals and not lost rows (RPT-166): the solver
    # refuses SET_MOTION_FSI_EXECUTABLE and SET_MOTION_FSI_STRUCTURAL_NODES as
    # unrecognised on 26.100, 26.101, 26.120, 26.124 and 26.125, and
    # DELETE_VALAREZO_CRITERION_BOUNDARIES on 26.100
    # (CMP-<build>_2026-10-12_pfs2135-items, _gap-probes). The rows stay, as
    # removed: 26.100 344 to 341, 26.101 and 26.120 363 to 361.
    "26.100": 341,
    "26.101": 361,
    "26.120": 361,
    # 2026-10-12: CREATE_BULK_SEPARATION removed by the edition, which prints
    # CREATE_CYLINDRICAL_BULK_SEPARATION instead (FSM-26.121 pp.345-346): 368 to 367.
    "26.121": 367,
    # Registered 2026-08-10. Ten entries of its own, six rows catching up
    # with what 26.121 added (inheritance runs from the base release, so
    # a sibling hotfix's rows do not reach here), and the rest inherited
    # from 26.120 less FOUR: the two commands this edition replaces, and
    # two that the preceding hotfix has a negative record for, which
    # inheritance from the base would otherwise have overturned.
    # 2026-10-12: CREATE_BULK_SEPARATION removed by the edition (FSM-26.122 p.347),
    # 375 to 374. The FSI pair and SET_MOTION_START_TIME gained documented
    # rows of their own, so the 26.120 records no longer reach here.
    "26.122": 374,
    # Registered 2026-08-17 inheriting NOTHING, so it started at zero and
    # every one of these is a row somebody wrote or measured on THIS
    # build. That is the whole point of the flag: the other two hotfixes
    # entered this table already carrying most of 26.120's surface.
    #
    # 369 of the 371 its own edition documents, written the same day by
    # `pyfs-manual register`, which compares WHAT THE TWO EDITIONS SAY
    # about each command rather than which page they say it on. The two
    # it leaves are the work of their own nodes: SET_SCENE_CONTOUR,
    # which the edition describes differently, and
    # SET_OUTLET_TRAILING_EDGES, which it documents and this database
    # does not carry at all.
    #
    # IT WAS 368 FOR AN HOUR and the third exclusion was an artefact of
    # the reader rather than a fact about the edition.
    # DISABLE_WAKE_NODES_ON_TRAILING_EDGE is word for word what it was;
    # the new edition simply breaks the page in the middle of its block,
    # and the reader was page-local, so it compared a full record
    # against a truncation. The reader now reads the chapter as one
    # stream and the exclusion is gone.
    #
    # BOTH OF THE TWO IT LEFT LANDED ON 2026-08-19, so the figure is 371
    # and is now the whole surface the edition documents. SET_SCENE_CONTOUR
    # gained a row whose argument override restates all 36 contour
    # values, the 32 the older editions print plus the four displacement
    # ones this one adds; SET_OUTLET_TRAILING_EDGES arrived as an entry of
    # its own, the 26.123 spelling of SET_OUTFLOW_TRAILING_EDGES.
    #
    # THE RENAME MOVES THIS FIGURE BY ONE AND NOT BY TWO, which is worth a
    # sentence because it looks as though it should move by none or by
    # two. The old spelling gained a 26.123 row too, status `removed`, and
    # a removed row is evidence rather than availability: the view refused
    # the name before the row and refuses it after, so it was never
    # counted here. What its row changes is the REFUSAL, which now names
    # the successor, and the absent-command enumeration, which stops
    # listing a command the database has an answer for.
    # FELL by one on 2026-09-25, a measured removal and not a lost row: the
    # build answers SOLVER_TIME_AVERAGING as an unrecognized command, the same
    # line that runs on 26.122 (RPT-079, CMP-26123_2026-09-25_time-averaging).
    # The row stays, as removed.
    "26.123": 370,
    # 2026-09-14, registered with the 26.123 manual itself (FSM-26.124 is the
    # FSM-26.123 file), so every row 26.123 documents was carried and the count
    # is the same 371, the removed spelling again not counted.
    # FELL by one on 2026-09-24, a measured removal and not a lost row: the
    # build answers SET_VORTICITY_LIFT_MODEL as an unrecognized command
    # (RPT-068). The row stays, as removed. SET_UNSTEADY_VISCOUS_COUPLING_
    # ITERATION gained a removed row on the same run and was never counted here.
    # FELL by three on 2026-10-12, measured removals (RPT-166): the FSI motion
    # pair and SET_OFF_BODY_STREAMLINE_LENGTH, refused as unrecognised
    # (CMP-26124_2026-10-12_gap-probes). The rows stay, as removed.
    "26.124": 367,
    # 2026-10-05 (item S10), registered with its own edition, FSM-26.125, which
    # documents 380 commands: 330 carried word for word from FSM-26.124, 37 read
    # anew, 12 entered for the first time; the thirteenth new one,
    # SET_DIRECT_AEROELASTIC_MESH_MORPHING, is entered by item S6.
    # The four FSM-26.125 stops printing answer absent, and
    # SET_OUTFLOW_TRAILING_EDGES keeps its removed row naming the successor,
    # so it is not counted. 380 since S6 entered the thirteenth on its
    # FSM-26.125 p.388 row.
    # FELL by three on 2026-10-12, the same three measured removals as 26.124,
    # printed by 26.125 on its standard output (CMP-26125_2026-10-12_gap-probes).
    # ROSE by one: AUTO_DETECT_WAKE_TERMINATION_NODES is entered on 26.125, which
    # accepted it in the L4 licensed run (PFS-2131.001).
    "26.125": 378,
    # 2026-10-30 (FR-3402): carried from 26.125, whose FSM-26.125 stays the
    # reading (the 26.126 package ships an older edition). The three rows
    # measured removed on 26.125 are documented here, since no run on this
    # build has judged them yet: 378 plus three. Then -1: the probe campaign of
    # 2026-10-30 measured SET_VORTICITY_LIFT_MODEL refused
    # (CMP-26126_2026-10-30_probe-campaign-fsm): 380.
    "26.126": 380,
    # 2026-10-30 (FR-3406): 339 rows read from FSM-26.127 and 43 carried from
    # 26.126, the measured-removed SET_VORTICITY_LIFT_MODEL documented again (no
    # run on this build yet) and one row removed by an edition: 381. Then -3: the
    # probe campaigns of 2026-10-30 measured SET_MOTION_FSI_EXECUTABLE,
    # SET_MOTION_FSI_STRUCTURAL_NODES and SET_VORTICITY_LIFT_MODEL refused
    # (CMP-26127_2026-10-30_probe-campaign and -fsm): 378.
    # FREE_SURFACE_WAVE_PROFILE_EXPORT (FSM-26.127 p.338) adds one emittable row.
    "26.127": 379,
    # Only the earlier documentary withdrawal stays removed on the new line.
    # 381 carried or read plus eight entries from this edition: 389. Then -9: the solver
    # refused nine names (CMP-27060_2026-12-28_final and -local-controls): 380.
    "27.060": 380,
}

#: Rows recording `verified` per build, measured the same day. Pinned
#: beside the emittable counts because the release notes quote a
#: TRANSITION in this figure ("from 66 verified to 84") and nothing
#: checked either endpoint: the shipped sentence said 67, which is not
#: what the full run of that day recorded, and the arithmetic then did
#: not close against its own two compat reports.
VERIFIED = {
    "25.000": 0,
    "25.100": 0,
    "26.000": 0,
    # 13 until 2026-11-02; the two 26.100 marking probes (CMP-26100_2026-11-02_mark-26100-base,
    # CMP-26100_2026-11-02_mark-26100-vertex) then verified six more rows: 19.
    # +1 on 2026-11-05: EXPORT_SURFACE_MESH by the 0.56.0 export probe
    # (CMP-26100_2026-11-05_export-surface): 20.
    "26.100": 20,
    "26.101": 35,
    # 66 until 2026-09-08; the rotor path's thirteen solver-setting
    # emitters were then measured through the workflow on this build
    # (RPT-043, CMP-26120_2026-09-08_rotor-path), all thirteen documented
    # to verified: 79.
    # +1 on 2026-10-12: SET_MOTION_START_TIME on a 6DOF motion
    # (CMP-26120_2026-10-12_pfs2135-items, RPT-166): 80.
    # PFS-2138.065/069: CMP-26120_2026-10-16_rotor-effect-reanalysis
    # withdraws thirteen workflow-only effect judgments; evidence is retained.
    "26.120": 67,
    "26.121": 84,
    # It had zero of its own until 2026-08-11, deriving `operational`
    # from 26.120's records by hotfix inheritance, and the comment here
    # said a reader should be able to see that the first probe run had
    # not happened yet. It has now: CMP-26122_2026-08-11_full promoted
    # 84 statuses, 83 verified and one broken.
    #
    # And the run refuted the inheritance once, which is the argument
    # for measuring a hotfix rather than deriving it. AIR_ALTITUDE is
    # `broken` on 26.100, 26.101 and 26.120, where the solver reads its
    # METERS argument as feet, and this build reports the 5000 m
    # standard-atmosphere density correctly, so the inherited status was
    # PESSIMISTIC and the user guide was about to tell a reader to avoid
    # a command that works. The one broken row confirmed its
    # inheritance instead: NEW_OFF_BODY_STREAMLINE was already broken on
    # both older builds and crashes this one too (0xC0000005).
    # ROSE by one on 2026-09-25: SOLVER_TIME_AVERAGING ran here and averaged the
    # surface over the time steps it names (RPT-079,
    # CMP-26122_2026-09-25_time-averaging): 84.
    "26.122": 84,
    # Measured 2026-08-17, the first probe run on this build, and the
    # figure to read it against is 26.122's 83: one MORE, and the one is
    # SET_INVISCID_LOADS, which was unprobed there. Nothing 26.122
    # verified is unverified here, so the newer build refuses nothing the
    # older one accepted (CMP-26123_2026-08-17_full-sim).
    # 84 until 2026-09-08, then the same sweep on this build
    # (CMP-26123_2026-09-08_rotor-path): eight of the thirteen were
    # documented here and are verified now, five were already: 92.
    # Same analysis-only withdrawal: CMP-26123_2026-10-16_rotor-effect-reanalysis.
    # Eight direct verifications return to documented; no rows are removed.
    "26.123": 84,
    # Measured 2026-09-14 on the build's first sweep, against the synthetic wing
    # of the tier-3 workspace (CMP-26124_2026-09-14_full-sim): 86. Read it
    # against 26.123's first sweep of 84: three MORE, the unsteady plot commands
    # that carry a probe specification since, and one FEWER, SET_INVISCID_LOADS,
    # recorded unprobed because its effect was not observable on that wing.
    # The rotor-path sweep 26.123 received is not yet run on this build.
    # +1 on 2026-09-24: IMPORT_WAKE_EDGES_FROM_FILE, verified by the compat probe
    # CMP-26124_2026-09-24_wake-edge-import (the qa wing's sixteen edges): 87.
    # +2 the same day: SET_PLOT_TYPE and SAVE_PLOT_TO_FILE, verified from the
    # compat-format transcription of RPT-067's run (CMP-26124_2026-09-24_plots): 89.
    # The 0.32.0 acoustic toolbox is NOT counted: the six rows were promoted
    # from the release harness's transcription (CMP-26124_2026-09-30_acoustics)
    # and reverted to documented, because promotion goes only through a
    # qa.specs entry and a pyfs-qa probe run (RPT-096, RPT-098): 89.
    # +26 on 2026-10-02, after the 0.34.0 release: the pyfs-qa probe run of
    # RPT-126 (CMP-26124_2026-10-02_qa-promote) verified the nine acoustic
    # commands, CCS_IMPORT, DELETE_SURFACES and fifteen CCS meshing commands: 115.
    # +3 in 0.35.0 (FR-342): the pyfs-qa probe run of RPT-127
    # (CMP-26124_2026-10-02_t1-probe) verified ROTATE_SURFACE,
    # SET_NEW_UNSTEADY_SOLVER_ACTION and SET_WAKE_TERMINATION_TIME_STEPS: 118.
    # +44 on 2026-10-12 (RPT-166): 43 registered command-gap probes
    # (CMP-26124_2026-10-12_gap-probes) and SET_MOTION_START_TIME
    # (CMP-26124_2026-10-12_pfs2135-items): 162.
    # +1 the same day: EXPORT_6DOF_TRAJECTORY, verified after the march (RPT-167): 163.
    # Seven marking promotions: CMP-26124_2026-10-26_marking.yaml.
    # FR-3350: five motion rows promoted by CMP-26124_2026-10-12_pfs2135-items.
    # +2 on 2026-11-05: EXPORT_SURFACE_MESH by the 0.56.0 export probe
    # (CMP-26124_2026-11-05_export-surface), and
    # AUTO_DETECT_TRAILING_EDGES from its saved edges (CMP-26124_2026-11-05_autodetect-te): 177.
    "26.124": 177,
    # 2026-10-05 (item S10): the probe campaign of 0.37.0 on 26.125, far field 5
    # (CMP-26125_2026-10-05_probe-campaign, five lines re-probed the same day): 141.
    # +44 on 2026-10-12, the same runs on this build (CMP-26125_2026-10-12_*): 185.
    # -1 the same day: EXPORT_SURFACE_SECTIONS back to documented, its earlier
    # probe having read the END sentinel as the filename (RPT-036b finding 1): 184.
    # +1 the same day: EXPORT_6DOF_TRAJECTORY, verified after the march (RPT-167): 185.
    # Seven marking promotions: CMP-26125_2026-10-26_marking.yaml.
    # FR-3350: five motion rows promoted by CMP-26125_2026-10-12_pfs2135-items.
    # +1 on 2026-11-05: EXPORT_SURFACE_MESH by the 0.56.0 export probe
    # (CMP-26125_2026-11-05_export-surface): 198.
    "26.125": 198,
    # 2026-10-30 (FR-3402): registered with no run of its own; every row
    # verified on 26.125 is documented here until a run on this build promotes it.
    # +93 and +89 the same day, the two probe campaigns on this build
    # (CMP-26126_2026-10-30_probe-campaign and -fsm): 182.
    # +1 on 2026-11-05: EXPORT_SURFACE_MESH by the 0.56.0 export probe
    # (CMP-26126_2026-11-05_export-surface): 183.
    "26.126": 183,
    # 2026-10-30 (FR-3406): registered with no run of its own; every row is
    # documented here until a run on this build promotes it. +93 and +89 the same
    # day, the two probe campaigns on this build (CMP-26127_2026-10-30_probe-campaign
    # and -fsm): 182.
    # +1 on 2026-11-05: EXPORT_SURFACE_MESH by the 0.56.0 export probe
    # (CMP-26127_2026-11-05_export-surface): 183.
    # +8: the marking commands, CMP-26127_2026-11-06_marking.yaml (0.56.0): 191.
    # +15 in 0.59.0: the forms measured again (CMP-26127_2026-12-27_campaign-3, _campaign-4,
    # _forms-and-bugs and CMP-26127_2026-12-28_final): 206.
    "26.127": 206,
    # A new release line needs its own runs: CMP-27060_2026-12-28_final.
    "27.060": 322,
}

#: 388 at v0.5.0, then +16 on 2026-08-10 for the commands only the
#: pre-26.100 editions document and +10 the same day for the ones the
#: 26.122 edition is the first to document. The sixteen are absent from
#: every edition after the one that drops them, so none of them raises
#: the newest builds' counts by anything.
#:
#: +1 on 2026-08-19: SET_OUTLET_TRAILING_EDGES, which is the 26.123
#: spelling of a command this database already carried under its 26.122
#: name. A rename with no transitional spelling is modelled as two keys
#: here, so a rename RAISES this figure even though the vendor's own
#: surface did not grow; the older name keeps its rows and gains a
#: `removed` one naming the successor.
#:
#: +12 on 2026-10-05 (item S10): the commands the 26.125 edition (FSM-26.125) is
#: the first to document, but the one item S6 enters.
#:
#: +1 on 2026-10-05: SET_DIRECT_AEROELASTIC_MESH_MORPHING (route C), whose
#: 26.124 row is `removed` on the probe that found the build refusing it; it
#: raises no emittable count of a build registered before 26.125.
#: FR-3837: six new headings and two earlier headings missing from the database.
ENTRIES = 436


def _emittable(canonical: str) -> int:
    registry = CommandRegistry.load()
    version = next(v for v in known_versions() if v.canonical == canonical)
    view = registry.for_version(version)
    total = 0
    for name in registry.commands:
        try:
            view[name]
        except CommandNotInVersionError:
            continue
        total += 1
    return total


def test_the_database_holds_every_command_the_registered_editions_document():
    """The figure the release notes and the SRS both quote."""
    assert len(CommandRegistry.load().commands) == ENTRIES, (
        "the entry count moved. If a chapter was added the figure rises and this "
        "line moves with it; if it FELL, a chapter file stopped loading and every "
        "per-entry guard is still green"
    )


def test_both_census_tables_cover_every_registered_build():
    """The tables are parametrized over their OWN keys, so a gap is silent.

    Every other guard in this file walks `sorted(EMITTABLE)` or
    `sorted(VERIFIED)`, which means a build registered without a row in
    either table passes all of them: there is simply one fewer case. The
    file's whole subject is a loss nothing notices, and its own coverage
    was the one loss it could not notice.

    Found by a skeptic reading this file during the 26.123 registration,
    not by the file failing. Both tables did gain their row that day; the
    point is that nothing would have said so.
    """
    registered = {version.canonical for version in known_versions()}
    for label, table in (("EMITTABLE", EMITTABLE), ("VERIFIED", VERIFIED)):
        missing = sorted(registered - set(table))
        extra = sorted(set(table) - registered)
        assert not missing, (
            f"{label} has no row for {', '.join(missing)}, which the ordering "
            "authority registers. Every guard here iterates this table's own keys, "
            "so the build is not merely unpinned, it is unwalked. Add the row with "
            "the measured number, and zero is a legitimate number for a build "
            "registered with inheritance off"
        )
        assert not extra, (
            f"{label} pins {', '.join(extra)}, which is not a registered build. "
            "Versions are only ever added, never dropped (CONTRIBUTING.md invariant 4), "
            "so this is a typo in the table rather than a version that went away"
        )


@pytest.mark.parametrize("canonical", sorted(EMITTABLE))
def test_each_build_emits_the_number_of_commands_it_did_at_release(canonical):
    """A per-build count, because a loss is never spread evenly.

    The 122 backfilled pairs were concentrated: forty on the February
    build alone. A deletion would be concentrated the same way, and a
    single total across all builds would absorb it.
    """
    assert _emittable(canonical) == EMITTABLE[canonical], (
        f"{canonical} emits a different number of commands than it did at v0.5.0. A "
        "RISE is new evidence and this table moves with it. A FALL means rows were "
        "lost, and the manual pages they were read from are not committed, so "
        "nothing in this repository can put them back"
    )


def test_the_february_build_is_not_quietly_behind_its_successors_again():
    """26.100 reached `operational` by gaining rows, not by anything solver-side.

    It sat at `verified` for most of this database's life because forty
    of its rows were missing, and the level is derived, so the shortfall
    read as a property of the build. Deleting those rows would put it
    back without touching a single status.
    """
    levels = {row.canonical: row.level for row in support_table()}
    assert levels["26.100"] is SupportLevel.OPERATIONAL, (
        "26.100 is no longer operational. Check for lost version rows before "
        "reading this as a fact about the solver"
    )
    assert {levels[canonical] for canonical in ("26.100", "26.101", "26.120", "26.121")} == {
        SupportLevel.OPERATIONAL
    }, "the four documented builds are all operational at v0.5.0"


@pytest.mark.parametrize("canonical", sorted(VERIFIED))
def test_each_build_records_the_verified_count_it_did_at_release(canonical):
    """The figure the release notes quote as a transition.

    `verified` is the only status a probe run can raise, so this count
    is what a licensed session moves and what the notes report moving.
    It was reported wrongly at this release, as 67 to 84 where the full
    run of that day recorded 66, and the error survived because the
    endpoints lived only in prose while the reports that produce them
    lived in `reports/compat/`.
    """
    registry = CommandRegistry.load()
    version = next(v for v in known_versions() if v.canonical == canonical)
    counted = sum(
        1
        for entry in registry.commands.values()
        if (evidence := entry.evidence_in(version)) is not None
        and not evidence.inherited
        and evidence.record.status is Status.VERIFIED
    )
    assert counted == VERIFIED[canonical], (
        f"{canonical} records {counted} verified rows and this table says "
        f"{VERIFIED[canonical]}. A RISE is a licensed run and this table moves with "
        "it, citing the compat report; a FALL is evidence lost"
    )
