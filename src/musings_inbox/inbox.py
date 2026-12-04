"""musings-inbox: local-first life-log / inspiration inbox for AI agents.

File-based, vendor-neutral memory: every entry is plain Markdown on disk,
timestamped only from a real clock read, appended with a trailing-newline
check, and verified by read-back + fingerprint. No database, no cloud lock-in.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import html
import io
import json
import os
import re
import shlex
import stat
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

CATEGORIES = {
    "fact": "facts.md",
    "preference": "preferences.md",
    "experience": "experience.md",
    "material": "materials.md",
}
INDEX_NAME = "index.md"
# Every file the inbox is ever allowed to touch. Category arguments map
# through CATEGORIES into this set; _file() refuses anything else, so a
# hostile category/filename can never become a path on disk.
KNOWN_FILES = {INDEX_NAME, *CATEGORIES.values()}
# Lines written by Inbox.add, e.g.:
# - [20261023-01] 2026-10-23 09:30 — The workshop opens at nine.
_ENTRY_LINE = re.compile(r"^-\s\[(\d{8}-\d+)\]\s(\d{4}-\d{2}-\d{2}\s\d{2}:\d{2})\s—\s(.*)$")
# Lines written by Inbox.export(format="markdown"), e.g.:
# - [20261023-01] 2026-10-23 09:30 [fact] The workshop opens at nine.
_EXPORT_LINE = re.compile(r"^-\s\[(\d{8}-\d+)\]\s(\d{4}-\d{2}-\d{2}\s\d{2}:\d{2})\s\[([A-Za-z]+)\]\s(.*)$")
# Index rows written by Inbox.add, e.g.:
# | 20261023-01 | 2026-10-23 09:30 | fact | The workshop opens at nine. |
_INDEX_ROW = re.compile(
    r"^\| (\d{8}-\d+) \| (\d{4}-\d{2}-\d{2} \d{2}:\d{2}) \| ([A-Za-z]+) \| (.*) \|$"
)
_INDEX_HEADER = "| ID | Time | Category | Summary |"
_INDEX_SEPARATOR = "|---|---|---|---|"
# so '#灵感' and '#inbox' both match; '#' must not be glued to a preceding
# word character, so "a#b" is not a tag). The '#' of a Markdown header
# ("# Title") followed by a space does not match either.
_TAG_RE = re.compile(r"(?<!\w)#(\w+)")


def parse_tags(text: str) -> list[str]:
    """Extract #tags from entry text.

    Tags are returned lowercased, deduplicated, in order of first
    appearance. A bare '#' with no word characters after it (or glued
    to a preceding word, as in "a#b") yields nothing.
    """
    seen: set[str] = set()
    tags: list[str] = []
    for match in _TAG_RE.finditer(text):
        tag = match.group(1).lower()
        if tag not in seen:
            seen.add(tag)
            tags.append(tag)
    return tags


def _normalize_tag(tag: str) -> str:
    """Accept 'trip' or '#trip'; normalize to the lowercase bare tag name."""
    return tag.lstrip("#").strip().lower()


def parse_batch_text(raw: str) -> list[str]:
    """Split batch input into entry texts.

    Entries are paragraphs separated by one or more blank lines. Lines
    starting with ``#`` are comments and are ignored, so an editor
    template can carry instructions. Within a paragraph, line breaks are
    folded to single spaces: entry lines in the inbox are single lines,
    so a wrapped paragraph becomes one entry. Empty paragraphs are
    dropped, so an empty (or all-comment) input yields no entries.
    """
    entries: list[str] = []
    paragraph: list[str] = []
    for ln in raw.splitlines():
        stripped = ln.strip()
        if not stripped:
            if paragraph:
                entries.append(" ".join(paragraph))
                paragraph = []
            continue
        if stripped.startswith("#"):
            continue
        paragraph.append(stripped)
    if paragraph:
        entries.append(" ".join(paragraph))
    return entries


def launch_editor(path: Path) -> None:
    """Open ``path`` in the user's editor and wait for it to close.

    The editor is ``$VISUAL``, then ``$EDITOR``, then ``vi``; a value
    with arguments (``"code --wait"``) is split on whitespace. A missing
    editor or a non-zero exit raises ``ValueError`` and nothing is filed.
    """
    editor = os.environ.get("VISUAL") or os.environ.get("EDITOR") or "vi"
    argv = shlex.split(editor)
    if not argv:
        raise ValueError("no editor configured (set $VISUAL or $EDITOR)")
    try:
        result = subprocess.run([*argv, str(path)])
    except FileNotFoundError:
        raise ValueError(f"editor not found: {argv[0]!r} (set $VISUAL or $EDITOR)") from None
    if result.returncode != 0:
        raise ValueError(
            f"editor {argv[0]!r} exited with status {result.returncode}; nothing was filed"
        )


def _edit_batch() -> str:
    """Let the user compose batch entries in their editor; return the text.

    The editor opens on a temporary file carrying short instructions as
    ``#`` comments (ignored by :func:`parse_batch_text`). The file is
    always deleted afterwards, whether the edit succeeded or not.
    """
    template = (
        "# Write one entry per paragraph, separated by blank lines.\n"
        "# Lines starting with # are ignored.\n"
        "# Save and close the editor to file the entries; leave this file\n"
        "# empty (or all comments) to file nothing.\n"
    )
    fd, tmp = tempfile.mkstemp(suffix=".md", prefix="musings-inbox-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(template)
        launch_editor(Path(tmp))
        return Path(tmp).read_text(encoding="utf-8")
    finally:
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass


def _validate_date(value: str) -> None:
    """Raise ValueError unless ``value`` is a valid YYYY-MM-DD date."""
    try:
        datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        raise ValueError(f"invalid date: {value!r} (expected YYYY-MM-DD)") from None


def _parse_timestamp(value: str) -> datetime:
    """Parse a ``YYYY-MM-DD HH:MM`` timestamp, or raise ValueError."""
    try:
        return datetime.strptime(value, "%Y-%m-%d %H:%M")
    except ValueError:
        raise ValueError(f"invalid timestamp: {value!r} (expected YYYY-MM-DD HH:MM)") from None


def _md5(path: Path) -> str:
    return hashlib.md5(path.read_bytes()).hexdigest()


def _ensure_trailing_newline(path: Path) -> None:
    """Rule learned the hard way: check the file tail before appending.

    If the file does not end with a newline, add one first, so the new
    entry never glues onto the previous line.
    """
    data = path.read_bytes()
    if data and not data.endswith(b"\n"):
        with path.open("ab") as fh:
            fh.write(b"\n")


def _today_id(index: Path, now: datetime) -> str:
    prefix = now.strftime("%Y%m%d")
    count = 0
    if index.exists():
        count = len(re.findall(rf"{prefix}-\d+", index.read_text(encoding="utf-8")))
    return f"{prefix}-{count + 1:02d}"


@dataclass
class Entry:
    entry_id: str
    category: str
    text: str
    timestamp: str
    tags: list[str] | None = None

    def __post_init__(self) -> None:
        if self.tags is None:
            self.tags = parse_tags(self.text)


@dataclass
class Stats:
    total: int
    by_category: dict[str, int]
    earliest: Entry | None
    latest: Entry | None
    total_chars: int
    by_month: dict[str, int]


@dataclass
class ImportResult:
    imported: list[Entry]
    duplicates: int
    dry_run: bool = False


@dataclass
class DoctorIssue:
    severity: str  # "error" | "warning"
    check: str
    message: str


@dataclass
class DoctorReport:
    ok: bool
    issues: list[DoctorIssue]
    fingerprints: dict[str, str]


@dataclass
class DoctorFixResult:
    fixed: list[str]
    report: DoctorReport
    dry_run: bool = False


@dataclass
class BackupResult:
    path: Path
    created: str
    fingerprints: dict[str, str]
    entries: int


@dataclass
class RestoreResult:
    restored: list[Entry]
    fingerprints: dict[str, str]
    dry_run: bool = False


@dataclass
class ArchiveResult:
    archived: list[Entry]
    files: dict[str, Path]
    dry_run: bool = False


@dataclass
class UnarchiveResult:
    restored: list[Entry]
    files: dict[str, Path]
    dry_run: bool = False


ARCHIVE_DIR = "archive"


BACKUP_MANIFEST = "manifest.json"
BACKUP_FORMAT = "musings-inbox-backup"
BACKUP_FORMAT_VERSION = 1


def _parse_import_json(raw: str) -> list[tuple[str, str, datetime]]:
    """Parse a JSON import file (the shape :meth:`Inbox.export` writes).

    The file must be a JSON array of objects with ``category`` (a known
    category), ``text`` (non-empty), and ``timestamp`` (``YYYY-MM-DD
    HH:MM``). ``entry_id`` is accepted when present but ignored: imported
    entries always get fresh IDs. Every problem is collected and reported
    together, so a bad file fails as a whole instead of importing halfway.
    """
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid JSON import file: {exc}") from None
    if not isinstance(payload, list):
        raise ValueError("JSON import file must contain a list of entries")
    candidates: list[tuple[str, str, datetime]] = []
    errors: list[str] = []
    for pos, item in enumerate(payload):
        if not isinstance(item, dict):
            errors.append(f"entry {pos}: expected an object, got {type(item).__name__}")
            continue
        category = item.get("category")
        text = item.get("text")
        stamp = item.get("timestamp")
        if category not in CATEGORIES:
            errors.append(
                f"entry {pos}: unknown category: {category!r} (choose from {sorted(CATEGORIES)})"
            )
            continue
        if not isinstance(text, str) or not text.strip():
            errors.append(f"entry {pos}: entry text must not be empty")
            continue
        if not isinstance(stamp, str):
            errors.append(f"entry {pos}: timestamp must be a string, got {type(stamp).__name__}")
            continue
        try:
            when = _parse_timestamp(stamp)
        except ValueError as exc:
            errors.append(f"entry {pos}: {exc}")
            continue
        candidates.append((category, text.strip(), when))
    if errors:
        raise ValueError("invalid import file:\n" + "\n".join(errors))
    return candidates


def _parse_import_markdown(raw: str, category: str | None) -> list[tuple[str, str, datetime]]:
    """Parse a Markdown import file: export output or a raw category file.

    Accepted lines are the ``export`` Markdown lines
    (``- [ID] timestamp [category] text``) and, when ``category`` is
    given, raw category-file lines (``- [ID] timestamp — text``). Blank
    lines, ``#`` headers, and the ``export`` header lines (``total: N``,
    ``no entries``) are skipped. Any other line is a format error, and
    all errors are reported together so a bad file fails as a whole.
    """
    candidates: list[tuple[str, str, datetime]] = []
    errors: list[str] = []
    for lineno, ln in enumerate(raw.splitlines(), start=1):
        stripped = ln.strip()
        if (
            not stripped
            or stripped.startswith("#")
            or stripped == "no entries"
            or re.fullmatch(r"total: \d+", stripped)
        ):
            continue
        cat: str | None = None
        text: str | None = None
        stamp: str | None = None
        match = _EXPORT_LINE.match(ln)
        if match is not None:
            _entry_id, stamp, cat, text = match.groups()
            if cat not in CATEGORIES:
                errors.append(
                    f"line {lineno}: unknown category: {cat!r} (choose from {sorted(CATEGORIES)})"
                )
                continue
        else:
            match = _ENTRY_LINE.match(ln)
            if match is None:
                errors.append(f"line {lineno}: unrecognized line: {ln!r}")
                continue
            if category is None:
                errors.append(
                    f"line {lineno}: category-file line needs --category "
                    "(the file has no [category] on its lines)"
                )
                continue
            _entry_id, stamp, text = match.groups()
            cat = category
        try:
            when = _parse_timestamp(stamp)
        except ValueError as exc:
            errors.append(f"line {lineno}: {exc}")
            continue
        if not text.strip():
            errors.append(f"line {lineno}: entry text must not be empty")
            continue
        candidates.append((cat, text.strip(), when))
    if errors:
        raise ValueError("invalid import file:\n" + "\n".join(errors))
    return candidates


CONFIG_DIR_NAME = "musings-inbox"
CONFIG_FILE_NAME = "config.toml"
# The only keys a config file may hold. Anything else is rejected, so a
# typo (e.g. "defualt_category") fails loudly instead of being silently
# ignored and leaving the user wondering why the default never applied.
# "root" / "default_category" are the top-level defaults; "profiles"
# holds named [profiles.<name>] tables (one per inbox), and
# "default_profile" names the profile used when --profile is not given.
CONFIG_KEYS = ("root", "default_category", "default_profile", "profiles")
# The only keys a [profiles.<name>] table may hold: a profile is a named
# bundle of the same two defaults the top level carries, so switching
# inboxes is switching which bundle supplies the root and category.
PROFILE_KEYS = ("root", "default_category")
# Profile names are plain identifiers, never paths: letters, digits,
# "-" and "_", starting with a letter or digit. Anything else (dots,
# slashes, spaces) is rejected, so a profile name can never be mistaken
# for a filesystem path or smuggle one in.
_PROFILE_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")


def _validate_profile_name(name: object) -> str:
    """Return ``name`` if it is a valid profile name, else raise ValueError."""
    if not isinstance(name, str) or not _PROFILE_NAME_RE.match(name):
        raise ValueError(
            f"invalid profile name: {name!r} "
            "(use letters, digits, '-' and '_', starting with a letter or digit)"
        )
    return name


def default_config_path() -> Path:
    """Where the config file lives when no --config is given.

    ``$XDG_CONFIG_HOME/musings-inbox/config.toml`` when XDG_CONFIG_HOME
    is set, otherwise ``~/.config/musings-inbox/config.toml``.
    """
    base = os.environ.get("XDG_CONFIG_HOME")
    if base:
        return Path(base).expanduser() / CONFIG_DIR_NAME / CONFIG_FILE_NAME
    return Path.home() / ".config" / CONFIG_DIR_NAME / CONFIG_FILE_NAME


def _parse_config_fallback(raw: str) -> dict:
    """Minimal parser for the flat config format, used only when neither
    ``tomllib`` (Python 3.11+) nor ``tomli`` is importable — the core
    stays dependency-free, so the config must still load on Python 3.10
    with no third-party package installed.

    Accepts only flat ``key = "value"`` lines (single or double quotes),
    blank lines, and ``#`` comments, at the top level and under
    ``[profiles.<name>]`` table headers. Any other table, arrays, and
    multi-line strings are rejected with a clear error instead of being
    half-parsed, and a repeated ``[profiles.<name>]`` header is an error
    rather than a silent merge.
    """
    data: dict = {}
    current: dict = data
    seen_profiles: set[str] = set()
    for lineno, ln in enumerate(raw.splitlines(), start=1):
        stripped = ln.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith("["):
            header = re.fullmatch(
                r"\[profiles\.([A-Za-z0-9][A-Za-z0-9_-]*)\]\s*(#.*)?$", stripped
            )
            if header is None:
                raise ValueError(
                    f"config line {lineno}: cannot parse {ln!r} "
                    "(the fallback parser only accepts flat key = \"value\" lines and "
                    "[profiles.<name>] tables; "
                    "install tomli or use Python 3.11+ for full TOML)"
                )
            name = header.group(1)
            if name in seen_profiles:
                raise ValueError(
                    f"config line {lineno}: duplicate profile table [profiles.{name}]"
                )
            seen_profiles.add(name)
            profiles = data.setdefault("profiles", {})
            if not isinstance(profiles, dict):
                raise ValueError(
                    f"config line {lineno}: cannot parse {ln!r} "
                    "('profiles' is already set to a value, not a table)"
                )
            current = profiles.setdefault(name, {})
            continue
        match = re.fullmatch(
            r"([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(\"[^\"]*\"|'[^']*')\s*(#.*)?$", stripped
        )
        if match is None:
            raise ValueError(
                f"config line {lineno}: cannot parse {ln!r} "
                "(the fallback parser only accepts flat key = \"value\" lines and "
                "[profiles.<name>] tables; "
                "install tomli or use Python 3.11+ for full TOML)"
            )
        key, quoted, _comment = match.groups()
        value = quoted[1:-1]
        if quoted.startswith('"'):
            # Best effort at basic-string escapes (\" and \\); a plain
            # path needs no unescaping at all.
            value = value.replace('\\"', '"').replace("\\\\", "\\")
        current[key] = value
    return data


def load_config(path: str | Path | None = None, *, explicit: bool = False) -> dict:
    """Load the config file and return the keys it sets (possibly none).

    ``path`` overrides the default location; ``explicit`` marks a
    user-supplied ``--config``, whose absence is an error, while a
    missing default file simply means "no config" and returns ``{}``.
    A present file must parse as TOML, hold only known keys, and give
    ``root`` a non-empty string and ``default_category`` a known
    category — anything else raises ``ValueError`` with the file named.
    ``[profiles.<name>]`` tables follow the same rules per profile
    (only ``root`` / ``default_category``, at least one of them set),
    profile names must be plain identifiers, and ``default_profile``
    must name a defined profile. The returned dict holds only the keys
    the file actually set; ``profiles`` maps each name to just the keys
    that profile set.
    """
    p = Path(path).expanduser() if path is not None else default_config_path()
    if not p.exists():
        if explicit:
            raise ValueError(f"config file not found: {p}")
        return {}
    if p.is_dir():
        raise ValueError(f"config path is a directory: {p}")
    raw = p.read_text(encoding="utf-8")
    parser = None
    try:
        import tomllib

        parser = tomllib
    except ModuleNotFoundError:
        try:
            import tomli as tomllib  # type: ignore[no-redef]

            parser = tomllib
        except ModuleNotFoundError:
            parser = None
    if parser is not None:
        try:
            data = parser.loads(raw)
        except Exception as exc:  # TOMLDecodeError from either library
            raise ValueError(f"invalid config file {p}: {exc}") from None
    else:
        try:
            data = _parse_config_fallback(raw)
        except ValueError as exc:
            raise ValueError(f"invalid config file {p}: {exc}") from None
    if not isinstance(data, dict):
        raise ValueError(f"invalid config file {p}: expected a TOML table at the top level")
    unknown = sorted(set(data) - set(CONFIG_KEYS))
    if unknown:
        raise ValueError(
            f"invalid config file {p}: unknown keys: {unknown} (known: {sorted(CONFIG_KEYS)})"
        )
    root = data.get("root")
    if root is not None and (not isinstance(root, str) or not root.strip()):
        raise ValueError(f"invalid config file {p}: 'root' must be a non-empty string")
    category = data.get("default_category")
    if category is not None and category not in CATEGORIES:
        raise ValueError(
            f"invalid config file {p}: 'default_category' must be one of "
            f"{sorted(CATEGORIES)}, got {category!r}"
        )
    default_profile = data.get("default_profile")
    if default_profile is not None:
        try:
            _validate_profile_name(default_profile)
        except ValueError as exc:
            raise ValueError(f"invalid config file {p}: {exc}") from None
    profiles = data.get("profiles")
    if profiles is not None:
        if not isinstance(profiles, dict):
            raise ValueError(
                f"invalid config file {p}: 'profiles' must be a table of "
                "[profiles.<name>] sections"
            )
        for name, profile in profiles.items():
            try:
                _validate_profile_name(name)
            except ValueError as exc:
                raise ValueError(f"invalid config file {p}: {exc}") from None
            if not isinstance(profile, dict):
                raise ValueError(
                    f"invalid config file {p}: profile {name!r} must be a "
                    "[profiles.<name>] table"
                )
            unknown_profile_keys = sorted(set(profile) - set(PROFILE_KEYS))
            if unknown_profile_keys:
                raise ValueError(
                    f"invalid config file {p}: profile {name!r} has unknown keys: "
                    f"{unknown_profile_keys} (known: {sorted(PROFILE_KEYS)})"
                )
            if not profile:
                raise ValueError(
                    f"invalid config file {p}: profile {name!r} must set "
                    "'root' and/or 'default_category'"
                )
            profile_root = profile.get("root")
            if profile_root is not None and (
                not isinstance(profile_root, str) or not profile_root.strip()
            ):
                raise ValueError(
                    f"invalid config file {p}: profile {name!r}: "
                    "'root' must be a non-empty string"
                )
            profile_category = profile.get("default_category")
            if profile_category is not None and profile_category not in CATEGORIES:
                raise ValueError(
                    f"invalid config file {p}: profile {name!r}: "
                    f"'default_category' must be one of {sorted(CATEGORIES)}, "
                    f"got {profile_category!r}"
                )
    if default_profile is not None and default_profile not in (profiles or {}):
        known = sorted(profiles) if profiles else []
        raise ValueError(
            f"invalid config file {p}: 'default_profile' names unknown profile "
            f"{default_profile!r} (known profiles: {known})"
        )
    result = {key: data[key] for key in CONFIG_KEYS if key in data}
    if profiles is not None:
        result["profiles"] = {
            name: {key: profile[key] for key in PROFILE_KEYS if key in profile}
            for name, profile in profiles.items()
        }
    return result


def resolve_profile(config: dict, profile: str | None = None) -> dict:
    """Resolve the effective defaults for the selected profile.

    Selection, highest first: the ``profile`` argument (the CLI
    ``--profile`` flag), then the config's ``default_profile``, then no
    profile at all — the plain top-level settings, exactly as before
    profiles existed. A selected profile's ``root`` /
    ``default_category`` override the top-level values; a key the
    profile does not set inherits the top-level value. The returned
    dict always carries ``profile`` (the selected name, or ``None``)
    plus ``root`` / ``default_category`` when they are effectively set.
    An invalid name raises ``ValueError``, and so does a name that no
    profile defines — the error lists the known profiles, so a typo
    fails loudly instead of silently filing into the wrong inbox.
    """
    profiles = config.get("profiles") or {}
    selected = profile if profile is not None else config.get("default_profile")
    effective: dict = {"profile": None}
    for key in PROFILE_KEYS:
        if key in config:
            effective[key] = config[key]
    if selected is None:
        return effective
    _validate_profile_name(selected)
    if selected not in profiles:
        known = sorted(profiles)
        detail = (
            f"known profiles: {known}" if known
            else "no profiles defined in the config file"
        )
        raise ValueError(f"unknown profile: {selected!r} ({detail})")
    effective["profile"] = selected
    for key in PROFILE_KEYS:
        if key in profiles[selected]:
            effective[key] = profiles[selected][key]
    return effective


class Inbox:
    def __init__(self, root: str | Path):
        if root is None or not str(root).strip():
            raise ValueError("inbox root must not be empty")
        p = Path(root).expanduser()
        # Symlink guard: no component of the existing root path may be a
        # symlink, otherwise files could silently land outside the visible
        # tree (e.g. --root pointing at a link into /etc or another inbox).
        for existing in (p, *p.parents):
            if existing.is_symlink():
                raise ValueError(f"refusing symlinked path in inbox root: {existing}")
        resolved = p.resolve()
        # Traversal guard: a relative --root must stay inside the working
        # directory; ".." segments that climb above it are rejected.
        # Absolute roots are the caller's explicit choice and are kept.
        if not p.is_absolute():
            try:
                resolved.relative_to(Path.cwd())
            except ValueError:
                raise ValueError(
                    f"relative inbox root escapes the working directory: {root!r}"
                ) from None
        self.root = p
        self._root_abs = resolved

    def _file(self, name: str) -> Path:
        """Return the path of a whitelisted inbox file, guarded.

        ``name`` must be one of the fixed inbox filenames (the four
        category files plus the index). The resolved path must stay
        inside the resolved inbox root and must not be a symlink — so a
        swapped-in link can never redirect a write outside the inbox.
        Violations raise ``ValueError`` (bad name) or ``OSError``
        (escape attempt / symlink).
        """
        if name not in KNOWN_FILES:
            raise ValueError(f"unexpected inbox filename: {name!r} (known: {sorted(KNOWN_FILES)})")
        p = self.root / name
        if p.is_symlink():
            raise OSError(f"refusing to follow symlink: {p}")
        resolved = p.resolve()
        try:
            resolved.relative_to(self._root_abs)
        except ValueError:
            raise OSError(f"inbox file escapes the inbox root: {p}") from None
        return p

    def init(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        for filename in CATEGORIES.values():
            p = self._file(filename)
            if not p.exists():
                title = filename.removesuffix(".md").title()
                p.write_text(f"# {title}\n", encoding="utf-8")
        index = self._file(INDEX_NAME)
        if not index.exists():
            index.write_text("# Index\n\n| ID | Time | Category | Summary |\n|---|---|---|---|\n", encoding="utf-8")

    def add(self, category: str, text: str, now: datetime | None = None) -> Entry:
        if category not in CATEGORIES:
            raise ValueError(f"unknown category: {category} (choose from {sorted(CATEGORIES)})")
        # Entry lines are single lines, so fold every run of whitespace
        # (newlines, tabs, repeated spaces) to one space — a multi-line
        # --text or a pasted paragraph files as one entry instead of
        # breaking the line format (and failing read-back).
        text = " ".join(text.split())
        if not text:
            raise ValueError("entry text must not be empty")
        self.init()
        now = now or datetime.now()  # the only permitted time source: a real clock read
        entry_id = _today_id(self._file(INDEX_NAME), now)
        timestamp = now.strftime("%Y-%m-%d %H:%M")
        target = self._file(CATEGORIES[category])
        _ensure_trailing_newline(target)
        line = f"- [{entry_id}] {timestamp} — {text}\n"
        with target.open("a", encoding="utf-8") as fh:
            fh.write(line)
        # read-back verification: the new entry must be its own line
        lines = target.read_text(encoding="utf-8").splitlines()
        if not lines or lines[-1] != line.rstrip("\n"):
            raise OSError("read-back failed: appended entry is not a standalone last line")
        index = self._file(INDEX_NAME)
        _ensure_trailing_newline(index)
        summary = text[:60].replace("|", "/")
        with index.open("a", encoding="utf-8") as fh:
            fh.write(f"| {entry_id} | {timestamp} | {category} | {summary} |\n")
        return Entry(entry_id, category, text, timestamp)

    def add_many(self, category: str, texts: list[str], now: datetime | None = None) -> list[Entry]:
        """Append several entries to one category, in order.

        Each text goes through :meth:`add` (same validation, sequential
        IDs, trailing-newline and read-back checks). An empty list writes
        nothing — not even ``init`` — so an empty batch leaves the disk
        untouched.
        """
        if category not in CATEGORIES:
            raise ValueError(f"unknown category: {category} (choose from {sorted(CATEGORIES)})")
        return [self.add(category, text, now=now) for text in texts]

    def list_entries(
        self,
        category: str | None = None,
        on_date: str | None = None,
        tag: str | None = None,
        limit: int | None = None,
        offset: int = 0,
    ) -> list[Entry]:
        """List entries, optionally filtered by category, date, and/or tag.

        ``category`` must be one of the known categories; ``on_date`` must
        be ``YYYY-MM-DD`` and matches the date part of the entry timestamp;
        ``tag`` matches a ``#tag`` in the entry text (case-insensitive,
        a leading '#' is accepted).
        Entries are returned in chronological order (timestamp, then ID),
        so listing is stable regardless of which category file they live in.
        Non-entry lines (headers, hand-written notes) are skipped, never
        treated as entries.

        ``limit`` caps how many entries are returned (``None`` means all);
        ``offset`` skips that many entries first, so ``limit`` + ``offset``
        page through the filtered list. ``limit`` must be a positive
        integer and ``offset`` a non-negative integer; pagination applies
        after filtering and sorting, so a page is always a stable slice
        of the filtered, chronological list.
        """
        if category is not None and category not in CATEGORIES:
            raise ValueError(f"unknown category: {category} (choose from {sorted(CATEGORIES)})")
        if on_date is not None:
            _validate_date(on_date)
        if limit is not None and (isinstance(limit, bool) or not isinstance(limit, int) or limit < 1):
            raise ValueError(f"invalid limit: {limit!r} (must be a positive integer)")
        if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
            raise ValueError(f"invalid offset: {offset!r} (must be a non-negative integer)")
        wanted = _normalize_tag(tag) if tag is not None else None
        categories = [category] if category is not None else list(CATEGORIES)
        entries: list[Entry] = []
        for cat in categories:
            p = self._file(CATEGORIES[cat])
            if not p.exists():
                continue
            for ln in p.read_text(encoding="utf-8").splitlines():
                match = _ENTRY_LINE.match(ln)
                if match is None:
                    continue
                entry_id, timestamp, text = match.groups()
                if on_date is not None and not timestamp.startswith(on_date):
                    continue
                entry = Entry(entry_id, cat, text, timestamp)
                if wanted is not None and wanted not in entry.tags:
                    continue
                entries.append(entry)
        entries.sort(key=lambda e: (e.timestamp, e.entry_id))
        if offset:
            entries = entries[offset:]
        if limit is not None:
            entries = entries[:limit]
        return entries

    def stats(self, since: str | None = None, until: str | None = None) -> Stats:
        """Summarize the inbox: per-category counts, earliest/latest
        entries, total entry-text characters, and per-month counts.

        ``by_category`` always lists every known category (zero when
        empty) so callers can rely on the keys. ``by_month`` counts
        entries per ``YYYY-MM`` month, in chronological order; it is
        empty for an empty (or empty-in-range) inbox. ``earliest`` /
        ``latest`` use the same chronological order as
        :meth:`list_entries` and are ``None`` for an empty inbox.
        ``total_chars`` counts entry text only, not IDs, timestamps, or
        Markdown markup.

        ``since`` / ``until`` (``YYYY-MM-DD``) restrict the summary to
        entries dated on or after ``since`` / on or before ``until`` —
        both boundary days are included. A range with ``since`` after
        ``until`` raises ``ValueError``.
        """
        if since is not None:
            _validate_date(since)
        if until is not None:
            _validate_date(until)
        if since is not None and until is not None and since > until:
            raise ValueError(f"invalid date range: since {since!r} is after until {until!r}")
        entries = [
            e for e in self.list_entries()
            if (since is None or e.timestamp[:10] >= since)
            and (until is None or e.timestamp[:10] <= until)
        ]
        by_category = {cat: 0 for cat in CATEGORIES}
        by_month: dict[str, int] = {}
        for entry in entries:
            by_category[entry.category] += 1
            month = entry.timestamp[:7]
            by_month[month] = by_month.get(month, 0) + 1
        return Stats(
            total=len(entries),
            by_category=by_category,
            earliest=entries[0] if entries else None,
            latest=entries[-1] if entries else None,
            total_chars=sum(len(entry.text) for entry in entries),
            by_month=by_month,
        )

    def export(
        self,
        format: str = "markdown",
        category: str | None = None,
        on_date: str | None = None,
    ) -> str:
        """Export the inbox as Markdown, JSON, HTML, or CSV.

        ``format`` is ``markdown`` (default), ``json``, ``html``, or
        ``csv``. The same ``category`` / ``on_date`` filters as
        :meth:`list_entries` apply, so callers get the same validation
        and chronological order. Markdown is one document with a header,
        a total line, and one ``- [ID] timestamp [category] text`` line
        per entry; JSON is a list of ``entry_id`` / ``category`` /
        ``text`` / ``timestamp`` objects; HTML is one self-contained
        offline-readable page with a table of contents, one anchored
        section per category, and every entry grouped under its category
        (inline styles only, no external resources, entry text
        HTML-escaped); CSV is a header row
        (``entry_id,category,timestamp,text``) plus one row per entry,
        written with the standard library ``csv`` module so commas,
        quotes, and other special characters in entry text are quoted
        correctly. An empty inbox exports as a Markdown header with
        ``no entries``, as ``[]``, as an HTML page with ``no entries``,
        or as a CSV header row alone — never as an error.
        """
        if format not in ("markdown", "json", "html", "csv"):
            raise ValueError(f"unknown export format: {format!r} (choose from markdown, json, html, csv)")
        entries = self.list_entries(category=category, on_date=on_date)
        if format == "csv":
            buffer = io.StringIO()
            writer = csv.writer(buffer, lineterminator="\n")
            writer.writerow(["entry_id", "category", "timestamp", "text"])
            for e in entries:
                writer.writerow([e.entry_id, e.category, e.timestamp, e.text])
            return buffer.getvalue()
        if format == "html":
            by_category: dict[str, list[Entry]] = {}
            for entry in entries:
                by_category.setdefault(entry.category, []).append(entry)
            parts = [
                "<!DOCTYPE html>",
                '<html lang="en">',
                "<head>",
                '<meta charset="utf-8">',
                '<meta name="viewport" content="width=device-width, initial-scale=1">',
                "<title>Musings Inbox Export</title>",
                "<style>",
                "body{font-family:system-ui,sans-serif;max-width:44em;margin:2em auto;padding:0 1em;line-height:1.5}",
                ".meta{color:#666;font-size:.9em}",
                "nav ul{list-style:none;padding-left:0}",
                "li{margin:.4em 0}",
                "</style>",
                "</head>",
                "<body>",
                "<h1>Musings Inbox Export</h1>",
                f"<p>total: {len(entries)}</p>",
            ]
            if entries:
                parts.append("<nav><h2>Contents</h2><ul>")
                for cat in CATEGORIES:
                    if cat in by_category:
                        parts.append(
                            f'<li><a href="#category-{html.escape(cat)}">'
                            f"{html.escape(cat)} ({len(by_category[cat])})</a></li>"
                        )
                parts.append("</ul></nav>")
                for cat in CATEGORIES:
                    grouped = by_category.get(cat)
                    if not grouped:
                        continue
                    parts.append(f'<section id="category-{html.escape(cat)}">')
                    parts.append(f"<h2>{html.escape(cat)} ({len(grouped)})</h2>")
                    parts.append("<ul>")
                    for entry in grouped:
                        parts.append(
                            f'<li id="entry-{html.escape(entry.entry_id)}">'
                            f'<span class="meta">[{html.escape(entry.entry_id)}] '
                            f"{html.escape(entry.timestamp)}</span> "
                            f"{html.escape(entry.text)}</li>"
                        )
                    parts.append("</ul>")
                    parts.append("</section>")
            else:
                parts.append("<p>no entries</p>")
            parts.append("</body>")
            parts.append("</html>")
            return "\n".join(parts) + "\n"
        if format == "json":
            payload = [
                {
                    "entry_id": e.entry_id,
                    "category": e.category,
                    "text": e.text,
                    "timestamp": e.timestamp,
                }
                for e in entries
            ]
            return json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
        lines = ["# Export", "", f"total: {len(entries)}", ""]
        if entries:
            for e in entries:
                lines.append(f"- [{e.entry_id}] {e.timestamp} [{e.category}] {e.text}")
        else:
            lines.append("no entries")
        return "\n".join(lines) + "\n"

    def import_entries(
        self,
        source: str | Path,
        format: str = "auto",
        category: str | None = None,
        dry_run: bool = False,
    ) -> ImportResult:
        """Import entries from an exported Markdown or JSON file.

        ``format`` is ``auto`` (default, detected from the file suffix:
        ``.json`` for JSON, ``.md`` / ``.markdown`` / ``.txt`` for
        Markdown), ``json``, or ``markdown``. Markdown accepts both the
        ``export`` output (``- [ID] timestamp [category] text``) and raw
        category-file lines (``- [ID] timestamp — text``); the latter
        needs ``category`` to say which category they belong to, and
        ``--category`` is rejected for JSON, whose entries carry their
        own category. Timestamps are preserved; entry IDs are always
        freshly assigned for the target inbox. An entry is a duplicate
        when the inbox already holds the same category, timestamp, and
        text — duplicates are counted and skipped, both against existing
        entries and within the file itself. The whole file is validated
        before anything is written, so a bad file imports nothing.
        With ``dry_run`` nothing is written (not even ``init``) and the
        returned entries carry the IDs they would have received.
        """
        if format not in ("auto", "json", "markdown"):
            raise ValueError(f"unknown import format: {format!r} (choose from auto, json, markdown)")
        if category is not None and category not in CATEGORIES:
            raise ValueError(f"unknown category: {category} (choose from {sorted(CATEGORIES)})")
        if format == "json" and category is not None:
            raise ValueError("--category only applies to Markdown category files, not JSON")
        path = Path(source)
        if format == "auto":
            suffix = path.suffix.lower()
            if suffix == ".json":
                format = "json"
            elif suffix in (".md", ".markdown", ".txt"):
                format = "markdown"
            else:
                raise ValueError(
                    f"cannot detect import format from {source!r} "
                    "(use --format json|markdown)"
                )
        raw = path.read_text(encoding="utf-8")
        if format == "json":
            candidates = _parse_import_json(raw)
        else:
            candidates = _parse_import_markdown(raw, category)
        seen = {(e.category, e.timestamp, e.text) for e in self.list_entries()}
        imported: list[Entry] = []
        duplicates = 0
        if dry_run:
            # Predict the IDs add() would assign, from the index alone,
            # without touching any file.
            index = self._file(INDEX_NAME)
            index_text = index.read_text(encoding="utf-8") if index.exists() else ""
            counts: dict[str, int] = {}
            for prefix in re.findall(r"(\d{8})-\d+", index_text):
                counts[prefix] = counts.get(prefix, 0) + 1
            for cat, text, when in candidates:
                stamp = when.strftime("%Y-%m-%d %H:%M")
                if (cat, stamp, text) in seen:
                    duplicates += 1
                    continue
                seen.add((cat, stamp, text))
                day = when.strftime("%Y%m%d")
                counts[day] = counts.get(day, 0) + 1
                imported.append(Entry(f"{day}-{counts[day]:02d}", cat, text, stamp))
        else:
            for cat, text, when in candidates:
                stamp = when.strftime("%Y-%m-%d %H:%M")
                if (cat, stamp, text) in seen:
                    duplicates += 1
                    continue
                seen.add((cat, stamp, text))
                imported.append(self.add(cat, text, now=when))
        return ImportResult(imported=imported, duplicates=duplicates, dry_run=dry_run)

    def _archive_file(self, category: str, month: str) -> Path:
        """Path of the archive file for one category in one month.

        Files live under ``archive/`` inside the inbox root and are
        named ``<category>-YYYY-MM.md`` (e.g. ``facts-2026-10.md``),
        so an archived file stays in the same entry-line format as a
        category file and can be read back with the same tooling (or
        re-imported with ``import --category``). Both parts of the name
        come from validated data (a known category, a ``YYYY-MM`` slice
        of a parsed timestamp), so the name can never be a traversal.
        """
        name = f"{category}-{month}.md"
        p = self.root / ARCHIVE_DIR / name
        if p.is_symlink():
            raise OSError(f"refusing to follow symlink: {p}")
        resolved = p.resolve()
        try:
            resolved.relative_to(self._root_abs)
        except ValueError:
            raise OSError(f"archive file escapes the inbox root: {p}") from None
        return p

    def archive(
        self, before: str, category: str | None = None, dry_run: bool = False
    ) -> ArchiveResult:
        """Move entries dated before ``before`` into ``archive/``.

        ``before`` is ``YYYY-MM-DD``; entries dated on or after that
        day stay — the boundary day is kept, the same convention as
        ``--since``. ``category`` restricts the move to one category;
        entries of every other category stay live however old they are.
        Archived entries are grouped by category and month
        into ``archive/<category>-YYYY-MM.md`` files (same entry-line
        format as the category files, with a header line when the file
        is first created), removed from their category files, and
        dropped from the index. Hand-written lines in the category
        files and the index header are kept. A second archive into the
        same month appends to the existing file. With ``dry_run``
        nothing is written and the returned entries carry the files
        they would have gone to. Archiving nothing writes nothing —
        not even the ``archive/`` directory. After writing, the inbox
        is verified by read-back: the index must agree with the
        remaining content and every archived line must be present in
        its archive file.
        """
        _validate_date(before)
        if category is not None and category not in CATEGORIES:
            raise ValueError(f"unknown category: {category} (choose from {sorted(CATEGORIES)})")
        to_archive = [
            e for e in self.list_entries(category=category)
            if e.timestamp[:10] < before
        ]
        if not to_archive:
            return ArchiveResult(archived=[], files={}, dry_run=dry_run)
        grouped: dict[tuple[str, str], list[Entry]] = {}
        for entry in to_archive:
            grouped.setdefault((entry.category, entry.timestamp[:7]), []).append(entry)
        files = {
            f"{cat}-{month}.md": self._archive_file(cat, month)
            for (cat, month) in grouped
        }
        if dry_run:
            return ArchiveResult(archived=to_archive, files=files, dry_run=True)
        archived_ids = {e.entry_id for e in to_archive}
        (self.root / ARCHIVE_DIR).mkdir(parents=True, exist_ok=True)
        for (cat, month), entries in sorted(grouped.items()):
            p = files[f"{cat}-{month}.md"]
            if not p.exists():
                title = CATEGORIES[cat].removesuffix(".md").title()
                p.write_text(f"# Archived {title} — {month}\n", encoding="utf-8")
            _ensure_trailing_newline(p)
            with p.open("a", encoding="utf-8") as fh:
                for entry in entries:
                    fh.write(f"- [{entry.entry_id}] {entry.timestamp} — {entry.text}\n")
        for cat in {e.category for e in to_archive}:
            p = self._file(CATEGORIES[cat])
            kept = []
            for ln in p.read_text(encoding="utf-8").splitlines():
                match = _ENTRY_LINE.match(ln)
                if match is None or match.group(1) not in archived_ids:
                    kept.append(ln)
            p.write_text("\n".join(kept) + "\n", encoding="utf-8")
        index = self._file(INDEX_NAME)
        kept_rows = []
        for ln in index.read_text(encoding="utf-8").splitlines():
            match = _INDEX_ROW.match(ln)
            if match is None or match.group(1) not in archived_ids:
                kept_rows.append(ln)
        index.write_text("\n".join(kept_rows) + "\n", encoding="utf-8")
        # Read-back verification: the inbox must verify cleanly, and
        # every archived entry must be present in its archive file.
        self.verify()
        for (cat, month), entries in grouped.items():
            text = files[f"{cat}-{month}.md"].read_text(encoding="utf-8")
            missing = [
                e.entry_id for e in entries
                if f"- [{e.entry_id}] {e.timestamp} — {e.text}" not in text
            ]
            if missing:
                raise OSError(
                    f"read-back failed: entries {missing} missing from "
                    f"archive file {files[f'{cat}-{month}.md']}"
                )
        return ArchiveResult(archived=to_archive, files=files, dry_run=False)

    def _archive_files(
        self, category: str | None = None
    ) -> list[tuple[str, str, Path]]:
        """Archive files in scope, as (category, month, path), sorted.

        Only files named ``<category>-YYYY-MM.md`` for a known category
        are archive files; anything else in ``archive/`` is not ours and
        is left alone. ``category`` restricts the scan to one category.
        A symlinked ``archive/`` directory is refused, and every file
        goes through :meth:`_archive_file`'s symlink/escape guards.
        """
        archive_dir = self.root / ARCHIVE_DIR
        if archive_dir.is_symlink():
            raise OSError(f"refusing to follow symlink: {archive_dir}")
        if not archive_dir.is_dir():
            return []
        found: list[tuple[str, str, Path]] = []
        for p in sorted(archive_dir.iterdir()):
            match = re.fullmatch(r"([A-Za-z]+)-(\d{4}-\d{2})\.md", p.name)
            if match is None:
                continue
            cat, month = match.groups()
            if cat not in CATEGORIES:
                continue
            if category is not None and cat != category:
                continue
            try:
                datetime.strptime(month, "%Y-%m")
            except ValueError:
                continue
            found.append((cat, month, self._archive_file(cat, month)))
        return found

    def unarchive(
        self, category: str | None = None, dry_run: bool = False
    ) -> UnarchiveResult:
        """Move archived entries back into the live inbox.

        The inverse of :meth:`archive`: entries are read from
        ``archive/<category>-YYYY-MM.md`` files and restored to their
        category files and the index with their original IDs and
        timestamps kept (unlike ``import``, which assigns fresh IDs),
        and their lines are removed from the archive files. An archive
        file left holding only its header is deleted; hand-written
        lines in an archive file are kept. ``category`` restricts the
        restore to one category.

        Every archive file in scope is validated before anything is
        written: entry lines must be well-formed with valid timestamps
        in the file's month, no entry ID may appear twice in the
        archive, and no restored ID may already be live (in a category
        file or the index) — a collision would duplicate the ID, so the
        whole restore is refused with the IDs named and nothing is
        written. With ``dry_run`` the same validation runs and the
        entries that would come back are reported, but nothing is
        written. Unarchiving nothing writes nothing. After writing,
        the inbox is verified by read-back: the index must agree with
        the content, every restored entry must be live, and no restored
        line may remain in an archive file.
        """
        if category is not None and category not in CATEGORIES:
            raise ValueError(f"unknown category: {category} (choose from {sorted(CATEGORIES)})")
        errors: list[str] = []
        restored: list[Entry] = []
        by_file: dict[Path, list[Entry]] = {}
        seen_ids: dict[str, str] = {}
        for cat, month, p in self._archive_files(category):
            for lineno, ln in enumerate(p.read_text(encoding="utf-8").splitlines(), start=1):
                if not ln.startswith("- ["):
                    continue
                match = _ENTRY_LINE.match(ln)
                if match is None:
                    errors.append(f"{p.name}:{lineno}: malformed entry line: {ln!r}")
                    continue
                entry_id, timestamp, text = match.groups()
                try:
                    _parse_timestamp(timestamp)
                except ValueError as exc:
                    errors.append(f"{p.name}:{lineno}: {exc}")
                    continue
                if timestamp[:7] != month:
                    errors.append(
                        f"{p.name}:{lineno}: entry {entry_id} is dated {timestamp}, "
                        f"outside the file's month {month}"
                    )
                    continue
                if not text.strip():
                    errors.append(f"{p.name}:{lineno}: entry text must not be empty")
                    continue
                if entry_id in seen_ids:
                    errors.append(
                        f"{p.name}:{lineno}: duplicate archived entry id {entry_id} "
                        f"(first seen in {seen_ids[entry_id]})"
                    )
                    continue
                seen_ids[entry_id] = p.name
                entry = Entry(entry_id, cat, text, timestamp)
                restored.append(entry)
                by_file.setdefault(p, []).append(entry)
        live_ids = {e.entry_id for e in self.list_entries()}
        index = self._file(INDEX_NAME)
        if index.exists():
            live_ids |= set(re.findall(r"\d{8}-\d+", index.read_text(encoding="utf-8")))
        collisions = sorted(set(seen_ids) & live_ids)
        if collisions:
            errors.append(
                "entry ids already live in the inbox, restoring would duplicate them: "
                f"{collisions}"
            )
        if errors:
            raise ValueError("cannot unarchive:\n" + "\n".join(errors))
        restored.sort(key=lambda e: (e.timestamp, e.entry_id))
        files = {p.name: p for p in by_file}
        if not restored or dry_run:
            return UnarchiveResult(restored=restored, files=files, dry_run=dry_run)
        self.init()
        for cat in CATEGORIES:
            entries = [e for e in restored if e.category == cat]
            if not entries:
                continue
            target = self._file(CATEGORIES[cat])
            _ensure_trailing_newline(target)
            with target.open("a", encoding="utf-8") as fh:
                for entry in entries:
                    fh.write(f"- [{entry.entry_id}] {entry.timestamp} — {entry.text}\n")
        _ensure_trailing_newline(index)
        with index.open("a", encoding="utf-8") as fh:
            for entry in restored:
                summary = entry.text[:60].replace("|", "/")
                fh.write(f"| {entry.entry_id} | {entry.timestamp} | {entry.category} | {summary} |\n")
        restored_ids = {e.entry_id for e in restored}
        for (cat, month, p) in self._archive_files(category):
            if p not in by_file:
                continue
            kept = []
            for ln in p.read_text(encoding="utf-8").splitlines():
                match = _ENTRY_LINE.match(ln)
                if match is None or match.group(1) not in restored_ids:
                    kept.append(ln)
            title = CATEGORIES[cat].removesuffix(".md").title()
            if [ln for ln in kept if ln.strip()] in ([], [f"# Archived {title} — {month}"]):
                p.unlink()
            else:
                p.write_text("\n".join(kept) + "\n", encoding="utf-8")
        # Read-back verification: the inbox must verify cleanly, every
        # restored entry must be live, and no restored line may remain
        # in an archive file.
        self.verify()
        live = {e.entry_id for e in self.list_entries()}
        missing = [e.entry_id for e in restored if e.entry_id not in live]
        if missing:
            raise OSError(f"read-back failed: entries {missing} not live after unarchive")
        for p in files.values():
            if not p.exists():
                continue
            text = p.read_text(encoding="utf-8")
            remaining = [
                e.entry_id for e in by_file[p]
                if f"- [{e.entry_id}] {e.timestamp} — {e.text}" in text
            ]
            if remaining:
                raise OSError(
                    f"read-back failed: entries {remaining} still in archive file {p}"
                )
        return UnarchiveResult(restored=restored, files=files, dry_run=False)

    def search(
        self,
        query: str,
        tag: str | None = None,
        category: str | None = None,
        since: str | None = None,
        until: str | None = None,
        regex: bool = False,
        case_sensitive: bool = False,
    ) -> list[str]:
        """Search entry lines for ``query`` (case-insensitive).

        ``tag`` additionally requires the hit to be an entry line whose
        parsed tags contain the tag (case-insensitive, a leading '#' is
        accepted). ``category`` restricts the search to one category
        file. ``since`` (``YYYY-MM-DD``) keeps only entries dated on or
        after that day, ``until`` (``YYYY-MM-DD``) keeps only entries
        dated on or before that day — both boundary days are included.
        A range with ``since`` after ``until`` raises ``ValueError``.
        Whenever any filter is given, hits must be entry lines (only
        they carry a category, a date, and tags); hand-written headers
        and notes never match a filtered search.

        ``regex`` treats ``query`` as a regular expression matched
        against the whole line (an invalid pattern raises
        ``ValueError``). ``case_sensitive`` makes the match exact-case:
        plain substring matches stop lowercasing both sides, and a
        regex is compiled without ``re.IGNORECASE``. Both default off,
        so an unflagged search behaves exactly as before.
        """
        if category is not None and category not in CATEGORIES:
            raise ValueError(f"unknown category: {category} (choose from {sorted(CATEGORIES)})")
        if since is not None:
            _validate_date(since)
        if until is not None:
            _validate_date(until)
        if since is not None and until is not None and since > until:
            raise ValueError(f"invalid date range: since {since!r} is after until {until!r}")
        wanted = _normalize_tag(tag) if tag is not None else None
        filtered = tag is not None or category is not None or since is not None or until is not None
        if regex:
            flags = 0 if case_sensitive else re.IGNORECASE
            try:
                pattern = re.compile(query, flags)
            except re.error as exc:
                raise ValueError(f"invalid regular expression: {query!r}: {exc}") from None

            def matches(ln: str) -> bool:
                return pattern.search(ln) is not None
        elif case_sensitive:

            def matches(ln: str) -> bool:
                return query in ln
        else:
            lowered = query.lower()

            def matches(ln: str) -> bool:
                return lowered in ln.lower()
        files = [CATEGORIES[category]] if category is not None else list(CATEGORIES.values())
        hits: list[str] = []
        for filename in files:
            p = self._file(filename)
            if p.exists():
                for ln in p.read_text(encoding="utf-8").splitlines():
                    if not matches(ln):
                        continue
                    if filtered:
                        match = _ENTRY_LINE.match(ln)
                        if match is None:
                            continue
                        if wanted is not None and wanted not in parse_tags(match.group(3)):
                            continue
                        # Timestamps are "YYYY-MM-DD HH:MM", so the date
                        # part compares lexicographically with ``since`` /
                        # ``until`` (both boundary days included).
                        if since is not None and match.group(2)[:10] < since:
                            continue
                        if until is not None and match.group(2)[:10] > until:
                            continue
                    hits.append(f"{filename}: {ln}")
        return hits

    def verify(self) -> dict[str, str]:
        """Return {filename: md5} for every inbox file; raise on index mismatch."""
        result = {}
        indexed_ids: set[str] = set()
        index = self._file(INDEX_NAME)
        if index.exists():
            indexed_ids = set(re.findall(r"\d{8}-\d+", index.read_text(encoding="utf-8")))
        found_ids: set[str] = set()
        for filename in list(CATEGORIES.values()) + [INDEX_NAME]:
            p = self._file(filename)
            if p.exists():
                result[filename] = _md5(p)
                if filename != INDEX_NAME:
                    found_ids |= set(re.findall(r"\d{8}-\d+", p.read_text(encoding="utf-8")))
        if indexed_ids != found_ids:
            raise OSError(f"index/content mismatch: indexed={sorted(indexed_ids)} found={sorted(found_ids)}")
        return result

    def doctor(self) -> DoctorReport:
        """Run a read-only health self-check over the inbox.

        Checks: every known file is present and reachable (not a symlink,
        inside the root); every non-empty file ends with a newline; every
        line that looks like an entry line (``- [ID] ...``) matches the
        entry format and no entry ID is used twice; every index row
        matches the row format and names a known category with a valid
        timestamp; the set of IDs in the index agrees with the set of IDs
        in the category files (checked only when every file is present,
        so a missing file reports just itself); no file is world-writable.
        (Group-writable is not flagged: a umask of 002 makes it the
        normal state of freshly created files.) The report also
        carries the md5 fingerprint of every file found — the same values
        :meth:`verify` returns. Nothing is written: a doctor run on an
        uninitialized inbox reports the missing files and leaves the disk
        untouched.
        """
        issues: list[DoctorIssue] = []
        fingerprints: dict[str, str] = {}
        found_ids: dict[str, int] = {}
        indexed_ids: dict[str, int] = {}
        all_present = True
        for filename in list(CATEGORIES.values()) + [INDEX_NAME]:
            try:
                p = self._file(filename)
            except (OSError, ValueError) as exc:
                issues.append(DoctorIssue("error", "file access", str(exc)))
                all_present = False
                continue
            if not p.exists():
                issues.append(DoctorIssue(
                    "error", "files present",
                    f"{filename} is missing (run `musings-inbox init` to create it)",
                ))
                all_present = False
                continue
            fingerprints[filename] = _md5(p)
            try:
                text = p.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                issues.append(DoctorIssue(
                    "error", "file access", f"{filename} is not valid UTF-8"
                ))
                continue
            if text and not text.endswith("\n"):
                issues.append(DoctorIssue(
                    "error", "trailing newline",
                    f"{filename} does not end with a newline",
                ))
            mode = stat.S_IMODE(p.stat().st_mode)
            if mode & 0o002:
                issues.append(DoctorIssue(
                    "error", "file permissions",
                    f"{filename} is world-writable (mode {mode:03o})",
                ))
            if filename != INDEX_NAME:
                for lineno, ln in enumerate(text.splitlines(), start=1):
                    if not ln.startswith("- ["):
                        continue
                    match = _ENTRY_LINE.match(ln)
                    if match is None:
                        issues.append(DoctorIssue(
                            "error", "entry format",
                            f"{filename}:{lineno}: malformed entry line: {ln!r}",
                        ))
                    else:
                        entry_id = match.group(1)
                        found_ids[entry_id] = found_ids.get(entry_id, 0) + 1
            else:
                for lineno, ln in enumerate(text.splitlines(), start=1):
                    if not ln.startswith("| "):
                        continue
                    if ln in (_INDEX_HEADER, _INDEX_SEPARATOR):
                        continue
                    match = _INDEX_ROW.match(ln)
                    if match is None:
                        issues.append(DoctorIssue(
                            "error", "index format",
                            f"{filename}:{lineno}: malformed index row: {ln!r}",
                        ))
                        continue
                    entry_id, timestamp, category, _summary = match.groups()
                    if category not in CATEGORIES:
                        issues.append(DoctorIssue(
                            "error", "index format",
                            f"{filename}:{lineno}: unknown category {category!r} in index row",
                        ))
                    try:
                        _parse_timestamp(timestamp)
                    except ValueError as exc:
                        issues.append(DoctorIssue(
                            "error", "index format", f"{filename}:{lineno}: {exc}",
                        ))
                    indexed_ids[entry_id] = indexed_ids.get(entry_id, 0) + 1
        for entry_id, count in sorted(found_ids.items()):
            if count > 1:
                issues.append(DoctorIssue(
                    "error", "duplicate entry ids",
                    f"{entry_id} appears {count} times in category files",
                ))
        for entry_id, count in sorted(indexed_ids.items()):
            if count > 1:
                issues.append(DoctorIssue(
                    "error", "duplicate entry ids",
                    f"{entry_id} appears {count} times in the index",
                ))
        if all_present:
            indexed = set(indexed_ids)
            found = set(found_ids)
            if indexed != found:
                detail = []
                if found - indexed:
                    detail.append(
                        "in category files but missing from index: "
                        f"{sorted(found - indexed)}"
                    )
                if indexed - found:
                    detail.append(
                        "indexed but not in any category file: "
                        f"{sorted(indexed - found)}"
                    )
                issues.append(DoctorIssue(
                    "error", "index consistency", "; ".join(detail),
                ))
        errors = sum(1 for issue in issues if issue.severity == "error")
        return DoctorReport(ok=errors == 0, issues=issues, fingerprints=fingerprints)

    def _rebuild_index(self, dry_run: bool = False) -> tuple[int, int]:
        """Rewrite the index rows from the category files.

        Returns ``(added, removed)``: rows added (entries in the files
        that had no identical row) and rows removed (rows naming entries
        that are not in any file, duplicate rows, or rows whose text no
        longer matches the entry). Non-row lines — the header, the
        separator, hand-written notes — are kept verbatim. Malformed
        rows (not matching the row format) are also kept: they are a
        format error for a human to decide on, not a row to silently
        rewrite. A duplicate entry ID in the category files is
        ambiguous, so the first (chronological) copy supplies the row
        and doctor keeps flagging the duplicate afterwards.
        """
        from collections import Counter

        entries: dict[str, Entry] = {}
        for cat in CATEGORIES:
            p = self._file(CATEGORIES[cat])
            for ln in p.read_text(encoding="utf-8").splitlines():
                match = _ENTRY_LINE.match(ln)
                if match is None:
                    continue
                entry_id, timestamp, text = match.groups()
                entries.setdefault(entry_id, Entry(entry_id, cat, text, timestamp))
        ordered = sorted(entries.values(), key=lambda e: (e.timestamp, e.entry_id))
        rows = [
            f"| {e.entry_id} | {e.timestamp} | {e.category} | "
            f"{e.text[:60].replace('|', '/')} |"
            for e in ordered
        ]
        index = self._file(INDEX_NAME)
        lines = index.read_text(encoding="utf-8").splitlines()
        kept = [ln for ln in lines if _INDEX_ROW.match(ln) is None]
        old_rows = [ln for ln in lines if _INDEX_ROW.match(ln) is not None]
        added = sum((Counter(rows) - Counter(old_rows)).values())
        removed = sum((Counter(old_rows) - Counter(rows)).values())
        if (added or removed) and not dry_run:
            index.write_text("\n".join(kept + rows) + "\n", encoding="utf-8")
        return added, removed

    def doctor_fix(self, dry_run: bool = False) -> DoctorFixResult:
        """Repair the issues :meth:`doctor` can fix, then re-check.

        Fixable, in order:
        1. Trailing newline — append ``\\n`` to any inbox file that
           lacks one (at the byte level, so a non-UTF-8 file is still
           repairable; a symlinked or missing file is skipped, doctor
           already reports it).
        2. Index consistency — rebuild the index rows from the
           category files (see :meth:`_rebuild_index`).

        Deliberately not fixed: a missing file is recreated by
        ``init``, never silently; a malformed line needs a human to
        decide what it should have said; duplicate entry IDs in the
        category files are ambiguous (which copy is the real one?);
        file permissions are the owner's call. Those issues stay in
        the returned report. The index is rebuilt only when every file
        is present — with a category file missing, rebuilding would
        drop that file's rows, which is data loss, not a repair.
        With ``dry_run`` nothing is written and ``fixed`` describes
        what would be repaired. The report is always a fresh
        :meth:`doctor` run after the fixes (or, for a dry run, of the
        unchanged inbox).
        """
        fixed: list[str] = []
        for filename in list(CATEGORIES.values()) + [INDEX_NAME]:
            try:
                p = self._file(filename)
            except (OSError, ValueError):
                continue
            if not p.exists():
                continue
            data = p.read_bytes()
            if data and not data.endswith(b"\n"):
                if not dry_run:
                    with p.open("ab") as fh:
                        fh.write(b"\n")
                fixed.append(f"trailing newline: {filename} now ends with a newline")
        present = True
        for filename in list(CATEGORIES.values()) + [INDEX_NAME]:
            try:
                p = self._file(filename)
            except (OSError, ValueError):
                present = False
                break
            if not p.exists():
                present = False
                break
        if present:
            try:
                added, removed = self._rebuild_index(dry_run=dry_run)
            except UnicodeDecodeError:
                # A non-UTF-8 file is already a doctor error; the index
                # cannot be rebuilt from unreadable content.
                added = removed = 0
            if added or removed:
                parts = []
                if added:
                    parts.append(f"added {added} row(s)")
                if removed:
                    parts.append(f"removed {removed} row(s)")
                fixed.append(
                    "index consistency: rebuilt index from category files "
                    f"({', '.join(parts)})"
                )
        return DoctorFixResult(fixed=fixed, report=self.doctor(), dry_run=dry_run)

    def backup(self, destination: str | Path | None = None, now: datetime | None = None) -> BackupResult:
        """Create a timestamped backup of the whole inbox.

        ``destination`` is the directory that receives the backup (created
        when needed; default ``./backups``). Inside it a new directory
        ``musings-inbox-backup-YYYYMMDD-HHMMSS`` is created holding a copy
        of every inbox file plus a ``manifest.json`` with the backup
        format version, the creation time, the md5 fingerprint of each
        file, and the entry count. The timestamp comes from a real clock
        read (or the injected ``now``, for tests). A second backup in the
        same second gets a ``-2``, ``-3`` suffix instead of overwriting
        the first. All five inbox files must be present — a missing file
        fails the backup before anything is written.
        """
        now = now or datetime.now()  # the only permitted time source: a real clock read
        missing = [name for name in list(CATEGORIES.values()) + [INDEX_NAME]
                   if not self._file(name).exists()]
        if missing:
            raise ValueError(
                f"cannot back up: missing inbox files: {missing} "
                "(run `musings-inbox init` to create them)"
            )
        dest = Path(destination) if destination is not None else Path("backups")
        stamp = now.strftime("%Y%m%d-%H%M%S")
        target = dest / f"musings-inbox-backup-{stamp}"
        suffix = 2
        while target.exists():
            target = dest / f"musings-inbox-backup-{stamp}-{suffix}"
            suffix += 1
        target.mkdir(parents=True)
        fingerprints: dict[str, str] = {}
        for name in list(CATEGORIES.values()) + [INDEX_NAME]:
            data = self._file(name).read_bytes()
            (target / name).write_bytes(data)
            fingerprints[name] = hashlib.md5(data).hexdigest()
        created = now.strftime("%Y-%m-%d %H:%M")
        manifest = {
            "format": BACKUP_FORMAT,
            "version": BACKUP_FORMAT_VERSION,
            "created": created,
            "files": fingerprints,
            "entries": len(self.list_entries()),
        }
        (target / BACKUP_MANIFEST).write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        return BackupResult(path=target, created=created,
                            fingerprints=fingerprints, entries=manifest["entries"])

    def restore(self, source: str | Path, dry_run: bool = False) -> RestoreResult:
        """Restore the inbox from a timestamped backup directory.

        ``source`` is a directory created by :meth:`backup` (the five
        inbox files plus ``manifest.json``). The backup is fully validated
        before anything is written: the manifest must exist, parse, and
        name this backup format at the supported version; every listed
        file must be present, inside the backup directory, not a symlink,
        and match the manifest's md5 fingerprint; every entry-looking line
        must match the entry format and every index row the row format;
        and the set of IDs in the index must agree with the set in the
        category files. Any problem raises ``ValueError`` listing every
        problem found, and nothing is written. A successful restore
        replaces the current inbox contents with the backup (timestamps
        and entry IDs are kept as backed up, not reassigned). With
        ``dry_run`` the backup is validated and the entries it would
        restore are reported, but the disk is left untouched.
        """
        source_dir = Path(source)
        errors: list[str] = []
        if not source_dir.is_dir():
            raise ValueError(f"backup not found: {source!r} is not a directory")
        resolved_source = source_dir.resolve()
        manifest_path = source_dir / BACKUP_MANIFEST
        manifest: dict = {}
        if manifest_path.is_symlink() or not manifest_path.is_file():
            errors.append(f"{BACKUP_MANIFEST} is missing from the backup")
        else:
            try:
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError) as exc:
                errors.append(f"{BACKUP_MANIFEST} does not parse: {exc}")
            if isinstance(manifest, dict):
                if manifest.get("format") != BACKUP_FORMAT:
                    errors.append(
                        f"{BACKUP_MANIFEST} names unknown backup format: "
                        f"{manifest.get('format')!r} (expected {BACKUP_FORMAT!r})"
                    )
                if manifest.get("version") != BACKUP_FORMAT_VERSION:
                    errors.append(
                        f"{BACKUP_MANIFEST} names unsupported backup version: "
                        f"{manifest.get('version')!r} (expected {BACKUP_FORMAT_VERSION})"
                    )
                listed = manifest.get("files")
                expected = {INDEX_NAME, *CATEGORIES.values()}
                if not isinstance(listed, dict) or set(listed) != expected:
                    errors.append(
                        f"{BACKUP_MANIFEST} must list md5 fingerprints for exactly "
                        f"{sorted(expected)}"
                    )
            else:
                errors.append(f"{BACKUP_MANIFEST} must contain a JSON object")
        # Read every backup file (guarded: no symlinks, stays inside the
        # backup directory) and check it against the manifest fingerprint.
        contents: dict[str, str] = {}
        fingerprints: dict[str, str] = {}
        for name in list(CATEGORIES.values()) + [INDEX_NAME]:
            p = source_dir / name
            if p.is_symlink():
                errors.append(f"{name} is a symlink; refusing to follow it")
                continue
            try:
                resolved = p.resolve()
                resolved.relative_to(resolved_source)
            except (ValueError, RuntimeError):
                errors.append(f"{name} escapes the backup directory")
                continue
            if not p.is_file():
                errors.append(f"{name} is missing from the backup")
                continue
            try:
                text = p.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                errors.append(f"{name} is not valid UTF-8")
                continue
            contents[name] = text
            digest = hashlib.md5(p.read_bytes()).hexdigest()
            fingerprints[name] = digest
            listed = manifest.get("files") if isinstance(manifest, dict) else None
            if isinstance(listed, dict) and name in listed and listed[name] != digest:
                errors.append(
                    f"{name} does not match the manifest fingerprint "
                    "(backup may be tampered with or damaged)"
                )
        if len(contents) == len(CATEGORIES) + 1:
            found_ids: set[str] = set()
            indexed_ids: set[str] = set()
            entries: list[Entry] = []
            for cat, filename in CATEGORIES.items():
                for lineno, ln in enumerate(contents[filename].splitlines(), start=1):
                    if not ln.startswith("- ["):
                        continue
                    match = _ENTRY_LINE.match(ln)
                    if match is None:
                        errors.append(
                            f"{filename}:{lineno}: malformed entry line: {ln!r}"
                        )
                        continue
                    entry_id, timestamp, text = match.groups()
                    found_ids.add(entry_id)
                    entries.append(Entry(entry_id, cat, text, timestamp))
            for lineno, ln in enumerate(contents[INDEX_NAME].splitlines(), start=1):
                if not ln.startswith("| "):
                    continue
                if ln in (_INDEX_HEADER, _INDEX_SEPARATOR):
                    continue
                match = _INDEX_ROW.match(ln)
                if match is None:
                    errors.append(
                        f"{INDEX_NAME}:{lineno}: malformed index row: {ln!r}"
                    )
                    continue
                entry_id, _timestamp, _category, _summary = match.groups()
                indexed_ids.add(entry_id)
            if indexed_ids != found_ids:
                detail = []
                if found_ids - indexed_ids:
                    detail.append(
                        "in category files but missing from index: "
                        f"{sorted(found_ids - indexed_ids)}"
                    )
                if indexed_ids - found_ids:
                    detail.append(
                        "indexed but not in any category file: "
                        f"{sorted(indexed_ids - found_ids)}"
                    )
                errors.append("index/content mismatch: " + "; ".join(detail))
        if errors:
            raise ValueError("invalid backup:\n" + "\n".join(errors))
        entries.sort(key=lambda e: (e.timestamp, e.entry_id))
        if dry_run:
            return RestoreResult(restored=entries, fingerprints=fingerprints, dry_run=True)
        self.root.mkdir(parents=True, exist_ok=True)
        for name in list(CATEGORIES.values()) + [INDEX_NAME]:
            self._file(name).write_text(contents[name], encoding="utf-8")
        # Read-back verification: the restored inbox must verify cleanly.
        self.verify()
        return RestoreResult(restored=self.list_entries(),
                             fingerprints=fingerprints, dry_run=False)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="musings-inbox", description=__doc__)
    ap.add_argument("--root", default=None,
                    help="inbox directory (default: from the selected profile or the "
                         "config file, else ./inbox)")
    ap.add_argument("--config", default=None,
                    help="config file to read (default: ~/.config/musings-inbox/config.toml)")
    ap.add_argument("--profile", default=None,
                    help="named inbox profile from the config file ([profiles.<name>]); "
                         "default: default_profile from the config file, else the "
                         "top-level settings")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init")
    p_add = sub.add_parser("add")
    p_add.add_argument("--type", dest="category", default=None, choices=sorted(CATEGORIES),
                       help="entry category (default: default_category from the "
                            "selected profile or the config file)")
    p_add_sources = p_add.add_mutually_exclusive_group(required=True)
    p_add_sources.add_argument("--text", dest="texts", action="append", default=None,
                               help="entry text (repeatable: each --text files one entry)")
    p_add_sources.add_argument("--stdin", dest="stdin", action="store_true",
                               help="read entries from stdin: one entry per paragraph, "
                                    "blank lines separate entries, # lines are comments")
    p_add_sources.add_argument("--editor", dest="editor", action="store_true",
                               help="compose entries in $VISUAL/$EDITOR (default vi): "
                                    "one entry per paragraph, blank lines separate entries")
    p_add_sources.add_argument("--file", dest="file", default=None,
                               help="read entries from a file: one entry per paragraph, "
                                    "blank lines separate entries, # lines are comments")
    p_search = sub.add_parser("search")
    p_search.add_argument("query")
    p_search.add_argument("--tag", dest="tag", default=None,
                          help="only match entries carrying this #tag")
    p_search.add_argument("--category", dest="category", default=None, choices=sorted(CATEGORIES),
                          help="only search this category")
    p_search.add_argument("--since", dest="since", default=None,
                          help="only entries on or after this date, YYYY-MM-DD")
    p_search.add_argument("--until", dest="until", default=None,
                          help="only entries on or before this date, YYYY-MM-DD")
    p_search.add_argument("--regex", dest="regex", action="store_true",
                          help="treat the query as a regular expression (matched against the whole line)")
    p_search.add_argument("--case-sensitive", dest="case_sensitive", action="store_true",
                          help="match case exactly (default: case-insensitive)")
    p_list = sub.add_parser("list", help="list entries, optionally filtered by category and/or date")
    p_list.add_argument("--category", dest="category", default=None, choices=sorted(CATEGORIES))
    p_list.add_argument("--date", dest="on_date", default=None, help="filter by date, YYYY-MM-DD")
    p_list.add_argument("--tag", dest="tag", default=None, help="filter by #tag in entry text")
    p_list.add_argument("--limit", dest="limit", type=int, default=None,
                        help="show at most this many entries (a positive integer)")
    p_list.add_argument("--offset", dest="offset", type=int, default=0,
                        help="skip this many entries first (a non-negative integer)")
    p_stats = sub.add_parser("stats", help="show per-category counts, earliest/latest entries, total characters, "
                                            "and per-month counts, optionally within a date range")
    p_stats.add_argument("--since", dest="since", default=None,
                         help="only entries on or after this date, YYYY-MM-DD")
    p_stats.add_argument("--until", dest="until", default=None,
                         help="only entries on or before this date, YYYY-MM-DD")
    p_export = sub.add_parser("export", help="export the inbox as Markdown, JSON, HTML, or CSV")
    p_export.add_argument("--format", dest="format", default="markdown", choices=["markdown", "json", "html", "csv"],
                          help="output format (default: markdown)")
    p_export.add_argument("--category", dest="category", default=None, choices=sorted(CATEGORIES))
    p_export.add_argument("--date", dest="on_date", default=None, help="filter by date, YYYY-MM-DD")
    p_export.add_argument("--output", dest="output", default=None,
                          help="write to this file instead of stdout")
    p_import = sub.add_parser("import", help="import entries from an exported Markdown or JSON file")
    p_import.add_argument("--file", dest="source", required=True,
                          help="Markdown or JSON file to import (usually an export output)")
    p_import.add_argument("--format", dest="format", default="auto", choices=["auto", "json", "markdown"],
                          help="input format; auto detects it from the file suffix (default: auto)")
    p_import.add_argument("--category", dest="category", default=None, choices=sorted(CATEGORIES),
                          help="category for Markdown category-file lines (the file has no [category] per line)")
    p_import.add_argument("--dry-run", dest="dry_run", action="store_true",
                          help="show what would be imported without writing anything")
    p_doctor = sub.add_parser("doctor", help="health self-check: trailing newlines, md5 fingerprints, "
                                              "index consistency, file permissions")
    p_doctor.add_argument("--fix", dest="fix", action="store_true",
                          help="repair what doctor can fix (trailing newlines, index inconsistency), "
                               "then re-check")
    p_doctor.add_argument("--dry-run", dest="dry_run", action="store_true",
                          help="with --fix, show what would be repaired without writing anything")
    p_backup = sub.add_parser("backup", help="create a timestamped backup of the whole inbox")
    p_backup.add_argument("--output", dest="output", default=None,
                          help="directory receiving the backup (default: ./backups)")
    p_restore = sub.add_parser("restore", help="restore the inbox from a backup, after checking it")
    p_restore.add_argument("--from", dest="source", required=True,
                           help="backup directory created by `backup`")
    p_restore.add_argument("--dry-run", dest="dry_run", action="store_true",
                           help="validate the backup without writing anything")
    p_archive = sub.add_parser("archive", help="move entries dated before a date into archive/ and update the index")
    p_archive.add_argument("--before", dest="before", required=True,
                           help="archive entries dated before this date, YYYY-MM-DD "
                                "(the day itself is kept)")
    p_archive.add_argument("--category", dest="category", default=None, choices=sorted(CATEGORIES),
                           help="only archive this category")
    p_archive.add_argument("--dry-run", dest="dry_run", action="store_true",
                           help="show what would be archived without writing anything")
    p_unarchive = sub.add_parser("unarchive", help="move archived entries back into the inbox, "
                                                    "keeping their original IDs and timestamps")
    p_unarchive.add_argument("--category", dest="category", default=None, choices=sorted(CATEGORIES),
                             help="only restore this category")
    p_unarchive.add_argument("--dry-run", dest="dry_run", action="store_true",
                             help="show what would be restored without writing anything")
    sub.add_parser("verify")
    args = ap.parse_args(argv)
    try:
        # Precedence, highest first: CLI flag, selected profile
        # (--profile, else default_profile), config file top level,
        # built-in default. A missing default config file is fine (no
        # config); a missing --config file is an error (the user asked
        # for it), and so is a --profile no profile defines.
        config = load_config(args.config, explicit=args.config is not None)
        settings = resolve_profile(config, args.profile)
        root = args.root or settings.get("root") or "inbox"
        inbox = Inbox(root)
        if args.cmd == "init":
            inbox.init()
            print(f"initialized: {inbox.root}")
        elif args.cmd == "add":
            category = args.category or settings.get("default_category")
            if category is None:
                raise ValueError(
                    "add needs --type (or set default_category in the config file "
                    "or the selected profile)"
                )
            if args.texts is not None:
                texts = args.texts
            elif args.stdin:
                texts = parse_batch_text(sys.stdin.read())
            elif args.editor:
                texts = parse_batch_text(_edit_batch())
            else:
                texts = parse_batch_text(Path(args.file).read_text(encoding="utf-8"))
            if not texts:
                print("no entries to add")
            else:
                for entry in inbox.add_many(category, texts):
                    print(f"{entry.entry_id} {entry.timestamp} [{entry.category}] {entry.text}")
                print(f"added: {len(texts)}")
        elif args.cmd == "search":
            hits = inbox.search(args.query, tag=args.tag, category=args.category,
                                since=args.since, until=args.until, regex=args.regex,
                                case_sensitive=args.case_sensitive)
            print("\n".join(hits) if hits else "no matches")
        elif args.cmd == "list":
            paginated = args.limit is not None or args.offset != 0
            if paginated:
                total = len(inbox.list_entries(category=args.category, on_date=args.on_date,
                                               tag=args.tag))
            entries = inbox.list_entries(category=args.category, on_date=args.on_date, tag=args.tag,
                                         limit=args.limit, offset=args.offset)
            if entries:
                for entry in entries:
                    print(f"{entry.entry_id} {entry.timestamp} [{entry.category}] {entry.text}")
            else:
                print("no entries")
            if paginated:
                window = f"showing {len(entries)} of {total}"
                if args.limit is not None:
                    window += f" (offset {args.offset}, limit {args.limit})"
                elif args.offset:
                    window += f" (offset {args.offset})"
                print(window)
        elif args.cmd == "stats":
            stats = inbox.stats(since=args.since, until=args.until)
            if args.since is not None and args.until is not None:
                print(f"range: {args.since} to {args.until}")
            elif args.since is not None:
                print(f"range: from {args.since}")
            elif args.until is not None:
                print(f"range: until {args.until}")
            print(f"total: {stats.total}")
            for cat in CATEGORIES:
                print(f"{cat}: {stats.by_category[cat]}")
            if stats.by_month:
                print("per month:")
                for month, count in stats.by_month.items():
                    print(f"  {month}: {count}")
            else:
                print("per month: none")
            if stats.earliest is not None:
                e = stats.earliest
                print(f"earliest: {e.entry_id} {e.timestamp} [{e.category}] {e.text}")
            else:
                print("earliest: none")
            if stats.latest is not None:
                e = stats.latest
                print(f"latest: {e.entry_id} {e.timestamp} [{e.category}] {e.text}")
            else:
                print("latest: none")
            print(f"total characters: {stats.total_chars}")
        elif args.cmd == "export":
            text = inbox.export(format=args.format, category=args.category, on_date=args.on_date)
            if args.output is not None:
                out_path = Path(args.output)
                if out_path.parent != Path("."):
                    out_path.parent.mkdir(parents=True, exist_ok=True)
                out_path.write_text(text, encoding="utf-8")
                print(f"exported: {out_path}")
            else:
                sys.stdout.write(text)
        elif args.cmd == "import":
            result = inbox.import_entries(
                args.source, format=args.format, category=args.category, dry_run=args.dry_run
            )
            if result.dry_run:
                print("dry run: no changes written")
            for entry in result.imported:
                print(f"{entry.entry_id} {entry.timestamp} [{entry.category}] {entry.text}")
            print(f"imported: {len(result.imported)}")
            print(f"duplicates skipped: {result.duplicates}")
        elif args.cmd == "doctor":
            if args.dry_run and not args.fix:
                raise ValueError("--dry-run only applies with --fix")
            if args.fix:
                result = inbox.doctor_fix(dry_run=args.dry_run)
                verb = "would fix" if args.dry_run else "fixed"
                if result.fixed:
                    for fix in result.fixed:
                        print(f"[{verb}] {fix}")
                else:
                    print("nothing to fix" if not args.dry_run else "nothing would be fixed")
                report = result.report
            else:
                report = inbox.doctor()
            checks = ["files present", "file access", "trailing newline",
                      "entry format", "index format", "index consistency",
                      "duplicate entry ids", "file permissions"]
            for check in checks:
                flagged = [i for i in report.issues if i.check == check]
                if not flagged:
                    print(f"[ok] {check}")
                else:
                    for issue in flagged:
                        print(f"[{issue.severity}] {check}: {issue.message}")
            if report.fingerprints:
                print("fingerprints:")
                for name in sorted(report.fingerprints):
                    print(f"  {name} {report.fingerprints[name]}")
            errors = sum(1 for i in report.issues if i.severity == "error")
            warnings = sum(1 for i in report.issues if i.severity == "warning")
            if errors == 0 and warnings == 0:
                print("OK: inbox is healthy")
            else:
                print(f"doctor found {errors} error(s) and {warnings} warning(s)")
                return 1
        elif args.cmd == "backup":
            result = inbox.backup(destination=args.output)
            print(f"backup: {result.path}")
            print(f"created: {result.created}")
            print(f"entries: {result.entries}")
            for name in sorted(result.fingerprints):
                print(f"  {name} {result.fingerprints[name]}")
        elif args.cmd == "restore":
            result = inbox.restore(args.source, dry_run=args.dry_run)
            if result.dry_run:
                print("dry run: no changes written")
            for entry in result.restored:
                print(f"{entry.entry_id} {entry.timestamp} [{entry.category}] {entry.text}")
            print(f"restored: {len(result.restored)}")
        elif args.cmd == "archive":
            result = inbox.archive(args.before, category=args.category, dry_run=args.dry_run)
            if result.dry_run:
                print("dry run: no changes written")
            if not result.archived:
                print("nothing to archive")
            for entry in result.archived:
                print(f"{entry.entry_id} {entry.timestamp} [{entry.category}] {entry.text}")
            for name in sorted(result.files):
                print(f"archive file: {result.files[name]}")
            print(f"archived: {len(result.archived)}")
        elif args.cmd == "unarchive":
            result = inbox.unarchive(category=args.category, dry_run=args.dry_run)
            if result.dry_run:
                print("dry run: no changes written")
            if not result.restored:
                print("nothing to unarchive")
            for entry in result.restored:
                print(f"{entry.entry_id} {entry.timestamp} [{entry.category}] {entry.text}")
            for name in sorted(result.files):
                print(f"archive file: {result.files[name]}")
            print(f"unarchived: {len(result.restored)}")
        elif args.cmd == "verify":
            for name, digest in inbox.verify().items():
                print(f"{name} {digest}")
            print("OK: index and content agree")
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
