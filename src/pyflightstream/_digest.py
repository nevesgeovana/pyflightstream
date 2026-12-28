"""The sha256 this package uses to say two runs used the same inputs.

Pipeline role: below every layer, imported by all of them. It imports
nothing from this package, which is the whole reason it exists as a
separate module and is exactly why :mod:`pyflightstream._errors` does
too: the workspace layer and the run layer both need this digest, and
neither may import the other to get it.

ONE DEFINITION FOR EVERY CALLER. NFR-07 requires two runs with the same
inputs to be recognisably the same run. Workspace, run and QA callers use
this module's file and text digests so that their provenance records agree
without importing a private helper across a layer boundary.

THE TWO FILE FUNCTIONS DIFFER ONLY IN THEIR FAILURE POLICY, and that is
why there are two rather than a flag. :func:`file_sha256` raises;
:func:`optional_file_sha256` returns ``None``. A caller who picks the
wrong one gets either a run that dies on a provenance field or a
manifest that silently records nothing, so the policy is carried by the
NAME and stated in both docstrings rather than left to a keyword a
reader has to look up.

WHAT IS DELIBERATELY NOT HERE. ``fsi.config.config_sha256`` also computes
a sha256, over a canonical JSON rendering of a configuration. It is not
a file digest and not the manifest checksum this module is about, and
folding it in would put a domain rule, what the canonical form of a
configuration IS, inside a module whose whole purpose is to hold no
domain rule. It is named rather than skipped so the omission does not
read as an oversight.

THE HASHING RULE ITSELF (NFR-15), stated here because this is the module
that answers for it. Three parts, and the second is the one that was
missing:

* THE ALGORITHM is sha256, everywhere, and it is :data:`ALGORITHM`
  rather than a sentence, so a test can spend it. Nothing in this
  package computes a digest under another algorithm, and none picks its
  constructor at run time: an algorithm chosen from a variable is a
  property of the input rather than of the code, and a value written
  into a committed manifest and cited by a publication cannot be that.
* THE CANONICAL FORM is per digest, and that is why it is a MAPPING and
  not a paragraph. "sha256" says nothing about whether two identical
  runs agree; what decides that is the exact byte string fed to the
  hash. :data:`CANONICAL_FORMS` names it for every module in this
  package that computes one, and ``tests/tier1_offline/test_digest.py`` fails when a
  module hashes without declaring one. A rule written only as prose
  cannot notice a fourth site appearing.
* EXTERNAL METADATA, :data:`EXCLUDED_EXTERNAL_METADATA`, is not added by
  this module's file and text hash functions. They do not incorporate a
  filesystem timestamp, source location, clock reading or environment.
  Metadata embedded in the supplied bytes or text IS hashed unchanged,
  including timestamps, absolute paths and machine or user names. Other
  digest kinds follow their own canonical forms below; this is not a
  universal content-filtering promise. Each external exclusion is tested:
  ``tests/tier1_offline/test_digest.py`` requires one demonstration per entry, three
  of them by hashing (a modification time that moves, the same bytes
  under two names, two files hashed in both orders) and two by scanning
  this module's own source, because no fixture can show that a clock
  was not read. An exclusion cannot be added, narrowed or deleted
  without a measurement moving with it.

WHERE THE RULE IS STATED FOR A USER. This docstring is the home of the
rule, and a user staging a mesh does not read it. ``docs/mesh-inputs.md``
is the page that asks a reader to rely on the manifest checksum, so it
names the algorithm and the exclusions in prose and points back here;
``tests/tier1_offline/test_digest.py`` fails on a docs page that promises a content
hash and names neither, so the page cannot go stale quietly and a
changed :data:`ALGORITHM` breaks it rather than agreeing with it.

The boundary, stated rather than implied: the digest is reproducible for
one canonical form, not across platforms for one CONCEPT. A file digest
reads bytes, so a text file checked out with different line endings on
two platforms is a different file and hashes differently. That is the
digest being correct about the file rather than wrong about the content,
and the choice is deliberate; where a comparison must survive that,
:func:`text_sha256` over decoded text is the tool.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

#: Bytes read per block. Not a tuning parameter: it is the value all
#: three former implementations already used, kept so that every digest
#: this package has ever written stays reproducible. The digest of a
#: file does not depend on it, but pinning it here stops a later reader
#: from thinking it might.
_BLOCK = 65536

#: The one hash algorithm this package computes, as a value a test can
#: spend rather than a word in a docstring. Changing it changes every
#: digest in every committed manifest, so it is a public break with a
#: changelog entry, never an edit.
ALGORITHM = "sha256"

#: External metadata not added by file_sha256 and text_sha256. Metadata
#: already embedded in their input remains part of the digest.
EXCLUDED_EXTERNAL_METADATA = (
    "filesystem modification timestamps",
    "the clock at hashing time",
    "the source file's location and name",
    "the hashing process's machine, user and environment",
    "the order of independent hash calls",
)

#: The canonical form each digest-computing module of this package feeds
#: to :data:`ALGORITHM`, keyed by module path under ``src/pyflightstream``.
#:
#: This is the part of the rule that was never written down, and the
#: reason it is a mapping is that "sha256" alone decides nothing: two
#: runs agree exactly when the BYTE STRING handed to the hash agrees, and
#: that is chosen at the call site. ``tests/tier1_offline/test_digest.py`` walks the
#: package for every ``hashlib`` call and fails on a module absent here,
#: so a new digest cannot enter with its canonical form unstated.
CANONICAL_FORMS = {
    "fsi/modal_interface.py": (
        "the exact payload bytes of each staged modal input before writing: the vertex "
        "table, the UTF-8 YAML configuration and, for a mirrored wing, the UTF-8 JSON mirror "
        "root; no decoding, normalization, path or filesystem metadata is added."
    ),
    "geometry/_identity.py": (
        "the ASCII encoding of canonical JSON: sorted keys, compact separators, ensure_ascii, "
        "every number written by float.hex with a positive zero. parameter_id hashes the resolved "
        "configuration without file paths, source markers, comments and findings, with member and "
        "dominance names sorted, each named data file entering by the SHA-256 of its content and "
        "the identity schema major version added; surface_id hashes the control nets, knots, "
        "multiplicities and degrees of every patch ordered by component name and patch index; "
        "build_id hashes the parameter identity with the package version and the kernel name "
        "and version."
    ),
    "workspace/_repitch_io.py": (
        "the exact output OBJ payload bytes prepared by repitch, collapse-te or hub-rings, "
        "before writing; "
        "no decoding, normalization, path or filesystem metadata is added."
    ),
    "_matrix_identifiers.py": (
        "the UTF-8 encoding of a matrix file with the IDENTIFIERS pairs taken out of its "
        "VAR_NAMES_VALUES cells, so a matrix stating none hashes to the plain SHA-256 of its file. "
        "matrix_run_digests also hashes the forms that differ in what follows a row's last cell "
        "and in the spaces around the pairs beside a removed key; matrix_form_digest spaces those "
        "pairs one way and takes the spaces ending each row. A file that is not UTF-8 hashes as "
        "raw bytes."
    ),
    "workspace/record_document.py": (
        "the UTF-8 encoding of JSON with sorted keys, compact comma/colon separators "
        "and ensure_ascii=True for each shared solver, frame or geometry definition. "
        "The full SHA-256 names the immutable definition in its workspace registry."
    ),
    "_digest.py": (
        "the raw bytes of a file, read in blocks and never decoded; or the "
        "UTF-8 encoding of a string. Nothing else is read: not the path, not "
        "the size, not filesystem timestamps. Embedded metadata is included "
        "unchanged. This is the manifest checksum, the one "
        "every input, output, staged script and solver executable is recorded "
        "under."
    ),
    "cases/freestream.py": (
        "the exact source-file bytes, and separately the effective solver payload. "
        "An SI field converted to native units is UTF-8 text: optional structured "
        "grid counts, then space-separated .17g finite values, LF between rows "
        "and one final LF. Source/effective paths are provenance, not hash input."
    ),
    "qa/_spec_ccs_noise.py": (
        "the ASCII encoding of the repr of the sorted vertex tuples and sorted face "
        "tuples of an OBJ loft, read as floats with negative zero normalized; the "
        "first eight bytes of the SHA-256 are printed in the compat reports."
    ),
    "run/_batch_exec.py": (
        "the UTF-8 encoding of the grouping receipt's JSON form, rendered with "
        "sorted keys and ASCII escaping, so the same receipt always hashes alike. "
        "No path or clock enters the text."
    ),
    "run/_continuation_frame.py": (
        "pending input bytes unchanged, or UTF-8 encoded pending text. For text, "
        "both the unmodified encoding and its LF-to-CRLF replacement are compared "
        "with the recorded hash to recognize historical Windows writes. The "
        "reconstructed script digest uses its UTF-8 text without newline conversion."
    ),
    "workspace/excel_file.py": (
        "the saved workbook before preview and after apply: every ZIP member's name "
        "and uncompressed bytes in name order, each length-prefixed, with the "
        "created, modified and TotalTime elements of the docProps members removed, "
        "so the ZIP envelope and a save's clock stamps do not change it. A file that "
        "is not a ZIP archive is hashed as it is. This detects any change of the "
        "workbook's content; its location is recorded outside the digest."
    ),
    "workspace/excel_sync.py": (
        "the exact matrix-file bytes, or UTF-8 JSON of asdict(WorkbookSnapshot) "
        "with sorted mapping keys, ensure_ascii=False and json.dumps default "
        "separators. Snapshot row/header/dictionary order, cell strings, formula "
        "flags and baseline values are preserved; no filesystem metadata is added."
    ),
    "workspace/fsi_setup.py": (
        "the exact source FSI TOML bytes before decoding or model validation, "
        "including any BOM and line endings. File path, matrix calibration and "
        "the resolved effective properties are recorded separately, not hashed here."
    ),
    "workspace/fsi_external_setup.py": (
        "the exact source external-structure TOML bytes before decoding or model "
        "validation, and separately the raw bytes of the structural program, of its "
        "structural-nodes file and of each staged input file, each read whole and "
        "never decoded. File paths are recorded beside the digests, not hashed."
    ),
    "cases/_fsi_external.py": (
        "the raw bytes of the structural-nodes file, read whole and never decoded, "
        "compared with the digest the plan recorded; those same bytes are the ones "
        "staged for the program. No external path or clock reading is added."
    ),
    "fsi/external.py": (
        "the raw bytes of a file read whole and never decoded: the structural "
        "program, a staged input, the loads file of a call and each file the "
        "program produced. The digest is compared with the one recorded at setup "
        "or written into the call's receipt; no external path or clock reading is added."
    ),
    "workspace/sixdof_setup.py": (
        "the exact source 6DOF TOML bytes before decoding or model validation, "
        "and separately the raw bytes of each force file the input names, each "
        "read whole and never decoded. File paths are provenance, not hash input."
    ),
    "fsi/config.py": (
        "the JSON rendering of a validated FsiConfig with sorted keys and no "
        "whitespace, UTF-8 encoded. A domain rule rather than a file digest: "
        "it says two CONFIGURATIONS are the same physics, so it is deliberately "
        "independent of field order and formatting, which a byte digest of "
        "config.json would not be."
    ),
    "workspace/storage.py": (
        "the raw bytes of a file, read in blocks and never decoded, the same "
        "canonical form as the manifest checksum above: whole-file bytes for a "
        "sync-copied file, for a compacted simulation's zip member (both when "
        "writing the archive and when verifying or restoring it) and for a "
        "storage recipe (inputs/management/m<id>.toml), always the source file's "
        "bytes and never a JSON rendering of its parsed content."
    ),
    "workspace/_free_space.py": (
        "the raw bytes of a file, read in blocks and never decoded: the same "
        "canonical form as workspace/storage.py, whose sync, compaction and "
        "restore steps call this helper. It holds the function and writes "
        "nothing of its own."
    ),
    "workspace/_query_files.py": (
        "the raw bytes of an evidence file, or of a ZIP member read from its "
        "stream in blocks, never decoded: the same canonical form as "
        "workspace/storage.py. It is shown for binary evidence only and "
        "writes nothing."
    ),
    "workspace/_ledger_history.py": (
        "the raw bytes of a recorded script file, read whole and never decoded, "
        "compared with the script_sha256 the run record states: the same "
        "canonical form as the manifest checksum above. It selects which script "
        "to compare and writes nothing."
    ),
    "workspace/_refine/_config.py": (
        "the UTF-8 bytes of the canonical selection text of a refinement: one "
        "line per selected family in the source's family order, joined by a "
        "newline, 'name key=value ...' with the keys sorted, factor always "
        "written and every other option only when it is not its default, a "
        "number as the shortest text that reads back to the same float without "
        "a trailing '.0' (FR-970). The first 8 hexadecimal characters name a "
        "level folder whose automatic tag is too long; refine.json lists the "
        "selected families as tag_selection, not the text."
    ),
    "workspace/_geometry_mesh.py": (
        "controls_sha256: the raw bytes of the mesh controls file as read, or, for controls "
        "passed as a mapping, the UTF-8 bytes of json.dumps with sorted keys and default=str; "
        "each written mesh file enters by file_sha256 of its raw bytes. No path or filesystem "
        "metadata is added."
    ),
    "workspace/_geometry_mesh_s2.py": (
        "controls_sha256: the raw bytes of the mesh controls file as read, or, for controls "
        "passed as a mapping, the UTF-8 bytes of json.dumps with sorted keys and default=str; "
        "each written mesh file enters by file_sha256 of its raw bytes. No path or filesystem "
        "metadata is added."
    ),
    "workspace/_geometry_row.py": (
        "the parameter id is the SHA-256 of the raw bytes of the row's GEOMETRY source file; the "
        "build key is the SHA-256 of the UTF-8 encoding of json.dumps, sorted keys, of the "
        "parameter id, configuration, variant, route, fs_build and the SHA-256 of the raw mesh "
        "controls bytes (null on the native route), shortened for the folder name."
    ),
}

__all__ = [
    "aliased_name_fault",
    "file_sha256",
    "one_file_key",
    "optional_file_sha256",
    "text_sha256",
]


def file_sha256(path: str | Path) -> str:
    """Return the sha256 of a file's bytes, reading it in blocks.

    Parameters
    ----------
    path : str or Path
        The file to hash. It is opened in binary mode and never
        decoded, so a text file's line endings are part of the digest,
        which is what makes the digest a statement about the FILE
        rather than about its content as read on one platform.

    Returns
    -------
    str
        Lowercase hexadecimal sha256.

    Raises
    ------
    OSError
        If the file cannot be opened or read. That is deliberate and is
        the whole difference from :func:`optional_file_sha256`: a
        workspace staging an input it cannot read has nothing to record
        and must say so, where a run recording the provenance of a
        solver executable must not die over it.

    See Also
    --------
    optional_file_sha256 : the same digest, ``None`` on ``OSError``.
    """
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(_BLOCK), b""):
            digest.update(block)
    return digest.hexdigest()


def optional_file_sha256(path: str | Path) -> str | None:
    """Return the sha256 of a file's bytes, or ``None`` when unreadable.

    Parameters
    ----------
    path : str or Path
        The file to hash.

    Returns
    -------
    str or None
        Lowercase hexadecimal sha256, or ``None`` if the file could not
        be opened or read.

    Notes
    -----
    ``None`` rather than a raise, and the reason is a policy rather than
    a convenience: a missing or unreadable solver executable is the
    executor's problem to report, with the diagnosis it can give, and a
    PROVENANCE field must never be the thing that fails a run. A caller
    who needs the digest to exist wants :func:`file_sha256` instead.

    Where the digest is absent the record says so with ``None``, which
    is a different claim from recording a digest of nothing.
    """
    try:
        return file_sha256(path)
    except OSError:
        return None


def text_sha256(text: str) -> str:
    """Return the sha256 of a string's UTF-8 encoding.

    Parameters
    ----------
    text : str
        The text to hash, for example a rendered script or the source
        of a recipe function.

    Returns
    -------
    str
        Lowercase hexadecimal sha256.

    Notes
    -----
    UTF-8 is named here rather than left to a default because the
    digest is written into committed records: an encoding chosen by the
    platform would make the same text hash differently on two machines,
    which is the opposite of what a same-inputs claim needs.
    """
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def one_file_key(path: str | Path) -> str:
    """Return one key for every spelling of the file ``path`` names.

    For the record's rule that one key of ``inputs_sha256`` is one file:
    the real path, so a parent folder, a symbolic link or an existing
    8.3 short name folds into the file it names; each part without a trailing
    dot or space, which Windows drops; and case-folded, because a
    case-insensitive file system reads names equal but for case as one file.

    Parameters
    ----------
    path : str or Path
        The file, relative to the working directory or absolute.

    Returns
    -------
    str
        The key; two paths with the same key are one file where the run writes.
    """
    real = str(Path(path).resolve())
    parts = re.split(r"[\\/]", real)
    return "/".join(part.rstrip(" .") or part for part in parts).casefold()


def aliased_name_fault(name: str) -> str | None:
    """Say why ``name`` would be read as another file's alias, or None.

    A name ending in a dot or a space is the same file without them on Windows;
    ``~`` and a digit is the form of an 8.3 short name; a colon names a stream
    of another file. A file the run writes under such a name could replace a
    file the record hashed under the plain one.

    Parameters
    ----------
    name : str
        The file's name, the last part of its path.

    Returns
    -------
    str or None
        The reason, or None for a plain name.
    """
    if name.endswith((".", " ")):
        return "ends with a dot or a space, which Windows drops, so it is another file's name"
    if ":" in name:
        return "carries a colon, which names a stream of another file on Windows"
    if re.search(r"~\d", name):
        return "has the form of an 8.3 short name, which Windows reads as another file's alias"
    return None
