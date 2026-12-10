# Changelog

All notable changes to this project are documented here.
Format follows [Keep a Changelog](https://keepachangelog.com/), versions follow SemVer.

## [Unreleased]

## [0.5.0] - 2026-12-10

### Added
- This release consolidates the 0.4.1–0.4.2 batch: two increments developed and tested one by one since v0.4.0, released on GitHub here for the first time.
- Optional summarization script (`scripts/summarize.py`, v0.4.1, kept out of the dependency-free core): compresses entries dated before `--before YYYY-MM-DD` into one digest file per month, `digests/digest-YYYY-MM.md` — per-category counts and date spans, tag frequencies, and one condensed line per entry (first sentence, or the first 120 characters marked with an ellipsis), with entry IDs and timestamps kept so every line traces back to its source. `--category` restricts the digest to one category, `--dry-run` prints the digests without writing anything, and summarizing nothing writes nothing. The digest is deterministic (re-running regenerates byte-identical files), read-only on the live inbox, and guarded like `archive/`.
- Interop notes (`docs/interop.md`, v0.4.2): skill-directory layouts for more agent runtimes — OpenClaw/AndyClaw (ClawHub-style), Claude Code (with the required YAML frontmatter block), Codex, and any other file-capable agent (no install step, just point it at `SKILL.md`). The shipped `SKILL.md` stays plain Markdown without frontmatter; the documented frontmatter is added only to installed copies. The notes also cover sharing one inbox between runtimes and pinning an install to a release tag. 11 new tests install the skill into each documented layout and verify the protocol survives; the frontmatter block in the doc is parsed by the tests, so the example cannot drift from what is checked.
- Release hygiene: a test now requires a minor release's CHANGELOG section to name every patch version it consolidates, so a consolidation can never silently drop an increment.

## [0.4.2] - 2026-12-09

### Added
- Interop notes (`docs/interop.md`): skill-directory layouts for more agent runtimes — OpenClaw/AndyClaw (ClawHub-style, `~/.openclaw/skills/musings-inbox/SKILL.md`), Claude Code (`.claude/skills/` or `~/.claude/skills/`, with the required YAML frontmatter block), Codex (`~/.codex/skills/` or `.codex/skills/`, same frontmatter), and any other file-capable agent (no install step, just point it at `SKILL.md`). The shipped `SKILL.md` stays plain Markdown without frontmatter; the documented frontmatter is added only to installed copies. The notes also cover sharing one inbox between runtimes (same five files and formats, one writer at a time, `verify`/`doctor` after another runtime writes, never re-initialize an existing inbox) and pinning an install to a release tag. 11 new tests install the skill into each documented layout and verify the protocol survives; the frontmatter block in the doc is parsed by the tests, so the example cannot drift from what is checked.

## [0.4.1] - 2026-12-07

### Added
- Optional summarization script (`scripts/summarize.py`, kept out of the dependency-free core): compresses entries dated before `--before YYYY-MM-DD` (boundary day kept, same convention as `archive --before`) into one digest file per month, `digests/digest-YYYY-MM.md` — per-category counts and date spans, tag frequencies, and one condensed line per entry (first sentence, or the first 120 characters marked with an ellipsis), with entry IDs and timestamps kept so every line traces back to its source. `--category` restricts the digest to one category, `--dry-run` prints the digests without writing anything, and summarizing nothing writes nothing. The digest is deterministic (re-running regenerates byte-identical files), read-only on the live inbox (the five live files are never modified, digests are verified by read-back), and guarded like `archive/` (symlinked `digests/` or digest files refused). Documented in `docs/summarize.md`; 16 new tests.

## [0.4.0] - 2026-12-06

### Added
- This release consolidates the 0.3.1–0.3.9 batch: nine increments developed and tested one by one since v0.3.0, released on GitHub here for the first time.
- `list --limit` / `--offset`: page through the filtered, chronological entry list, with a `showing X of Y` footer when paging so a page is never mistaken for the whole inbox.
- `search --until YYYY-MM-DD`: keep only entries dated on or before that day, pairing with `--since` to form a closed date range; an inverted range raises an error naming the problem.
- `doctor --fix`: repair what the health check can fix — missing trailing newlines and index rows rebuilt from the category files (hand-written lines and the header kept) — then re-check, with `--dry-run` preview; issues it cannot fix stay in the report.
- `archive --category` (archive one category only) and `unarchive`: move archived entries back into the live inbox with their original IDs and timestamps kept, validated whole before any write, with `--category` / `--dry-run`.
- `export --format csv`: header row plus one row per entry (`entry_id,category,timestamp,text`) with standard CSV quoting, for spreadsheets and analysis tools.
- English template pack `templates/en/`: guided English editions of the four category templates, the index, and a usage README, mirroring `templates/zh/`; the bare headers under `templates/` remain as minimal starters.
- Performance benchmark (`benchmarks/benchmark.py`) and `docs/performance.md`: a deterministic fictional corpus builds an inbox of any size (default 10,000 entries), proves it valid, then times the core operations with median/min milliseconds and result counts.
- Multiple inbox profiles: `[profiles.<name>]` config tables switched with `--profile` (or selected by `default_profile`), each with its own `root` / `default_category`; CLI flags still win, and a config with no profiles behaves exactly as before.
- Release hygiene: a test now requires the ROADMAP to name the current release version, alongside the existing pyproject / package / CHANGELOG / README consistency checks.

### Changed
- CI now tests Python 3.13 alongside 3.10–3.12, and a dedicated lint job runs `ruff check src tests examples` with the rule set declared explicitly in `pyproject.toml`; existing code was brought in line with the declared rules with no behavior change.

## [0.3.9] - 2026-12-04

### Added
- Multiple inbox profiles: name several inboxes in the config file as `[profiles.<name>]` tables (each may set `root` and/or `default_category`) and switch between them with the global `--profile <name>` flag, so one config serves a work inbox, a personal inbox, and any other without repeating `--root`. `default_profile` in the config selects the profile used when `--profile` is not given. Precedence is CLI flag (`--root` / `--type`), then the selected profile, then the top-level config values, then the built-in defaults; a key a profile does not set inherits the top-level value, and a config with no profiles behaves exactly as before. Profile names are plain identifiers (letters, digits, `-`, `_`); an unknown or invalid profile, a `default_profile` naming no defined profile, unknown keys inside a profile, an empty profile, and bad per-profile values all fail with the problem named instead of silently filing into the wrong inbox. The dependency-free fallback TOML parser reads `[profiles.<name>]` tables too (and rejects a repeated profile table), so profiles work on Python 3.10 with no third-party package. Library function `resolve_profile()` returns the effective settings for a selection.

## [0.3.8] - 2026-12-03

### Added
- Performance benchmark (`benchmarks/benchmark.py`) and `docs/performance.md`: a deterministic, fully fictional corpus generator builds an inbox of any size (default 10,000 entries spanning about two years), proves it valid with `verify()` / `doctor()`, then times the core operations — list (all / category / tag / page), search (plain / regex / filtered), stats, all four exports, verify, doctor, and single-entry `add` against the full inbox — reporting median/min milliseconds over repeated runs plus a result count per operation, with an optional JSON report. The performance document records the methodology, reproduction commands, reference results at 10,000 entries (every operation under ~110 ms; `add` about 3.8 ms), a 1,000 / 10,000 / 50,000 scaling table, and practical guidance (category filters are the cheapest lever, pagination saves output rather than scanning, archiving keeps live files small). Standard library only, like the core; the benchmark runs in a temporary directory and never touches a real inbox.

## [0.3.7] - 2026-12-01

### Changed
- CI now tests Python 3.13 alongside 3.10–3.12, and a dedicated lint job runs `ruff check src tests examples` on every push and pull request. The ruff rule set is declared explicitly in `pyproject.toml` (`E`, `F`, `W`, `I`, `UP`, `B`; target Python 3.10, line length 120) so lint results do not drift with ruff's defaults, and `pytest` / `ruff` are available as the `dev` optional dependencies. Existing code was brought in line with the declared rules: `IOError` aliases became `OSError` (the same class in Python 3), a percent-format became an f-string, a pairwise `zip()` gained `strict=False`, and an unused test variable was dropped — no behavior change.

## [0.3.6] - 2026-11-30

### Added
- English template pack `templates/en/`: guided English editions of the four category templates, the index, and a `README.md` usage guide — same filenames and entry/index formats as `templates/zh/`, with English headers and guidance comments covering real-clock timestamps, the trailing-newline/read-back discipline, index sync, and `#tags`. The bare headers directly under `templates/` remain as minimal starters. Template tests now cover both language packs, including a drop-in check that files copied from `templates/en/` verify and accept a new entry.

## [0.3.5] - 2026-11-28

### Added
- `export --format csv`: export the inbox as CSV with a header row (`entry_id,category,timestamp,text`) and one row per entry in chronological order, written with the standard library `csv` module so commas, quotes, and other special characters in entry text are quoted correctly. The same `--category` / `--date` filters as the other export formats apply; an empty inbox exports as the header row alone. Library method `Inbox.export(format="csv")` returns the CSV text as a string.

## [0.3.4] - 2026-11-27

### Added
- `archive --category <category>`: restrict archiving to one category — entries of every other category stay live however old they are. Library method `Inbox.archive()` gains a matching `category` parameter.
- `unarchive`: move archived entries back into the live inbox, the inverse of `archive`. Entries return to their category files and the index with their original IDs and timestamps kept (unlike `import`, which assigns fresh IDs), and their lines are removed from the archive files; an archive file left holding only its header is deleted, hand-written lines in an archive file are kept. `--category` restricts the restore to one category, and `--dry-run` validates and previews without writing anything. Every archive file in scope is validated before any write — malformed entry lines, invalid timestamps, entries dated outside their file's month, duplicate archived IDs, and IDs that are already live all refuse the whole restore with the problem named and nothing written. After writing, the inbox is verified by read-back. Library method `Inbox.unarchive()` returns the restored entries, the archive files touched, and the dry-run flag.

## [0.3.3] - 2026-11-25

### Added
- `doctor --fix`: repair what the health check can fix — append a missing trailing newline to any inbox file, and rebuild the index rows from the category files (rows for entries that exist are added or corrected, rows for entries that do not exist are dropped, duplicate rows collapse to one; hand-written lines and the index header are kept). `--dry-run` previews the repairs without writing anything. After fixing, `doctor` re-checks and exits 1 while any error remains; issues it cannot fix on its own (a missing file, a malformed line, duplicate entry IDs in the category files, file permissions) stay in the report. The index is rebuilt only when every file is present, so a missing category file never costs its index rows. Library method `Inbox.doctor_fix()` returns the repairs made and the fresh report.

## [0.3.2] - 2026-11-24

### Added
- `search --until YYYY-MM-DD`: keep only entries dated on or before that day (boundary day included), pairing with `--since` to form a closed date range. Composes with `--tag` / `--category` / `--regex` / `--case-sensitive`; an inverted range (`--since` after `--until`) and invalid dates raise an error naming the problem. Library method `Inbox.search()` gains a matching `until` parameter.

## [0.3.1] - 2026-11-22

### Added
- `list --limit N` / `--offset N`: page through the filtered, chronological entry list (limit must be a positive integer, offset a non-negative one; a page past the end is empty, not an error). Library method `Inbox.list_entries()` takes the same `limit` / `offset` arguments, validated the same way. When either flag is given, `list` also prints a `showing X of Y` footer naming the window, so a page is never mistaken for the whole inbox.

## [0.3.0] - 2026-11-19

### Added
- This release consolidates the 0.2.2–0.2.10 batch: nine increments developed and tested one by one since v0.2.0, released on GitHub here for the first time.
- `import`: read an exported Markdown or JSON file back in (raw category files with `--category`), keeping the original timestamps, assigning fresh IDs, skipping duplicates, with `--dry-run` preview and whole-file validation before any write.
- `doctor`: read-only inbox health self-check (trailing newlines, md5 fingerprints, index consistency, entry/index line formats, duplicate IDs, file permissions), exiting 1 on any error.
- `backup` / `restore`: timestamped backups (all five files plus a `manifest.json` of md5 fingerprints) and restore with full integrity checks before any write, plus `--dry-run` validation.
- `stats --since` / `--until` date ranges (boundary days included) and per-month counts.
- `export --format html`: a single self-contained, offline-readable HTML page (table of contents, category anchors, escaped entry text).
- Config file support: `~/.config/musings-inbox/config.toml` (or `$XDG_CONFIG_HOME/...`, or `--config <path>`) for the default `--root` and default `--type` for `add`; CLI flags win over the config.
- `search --regex` (whole-line match, invalid patterns named) and `--case-sensitive`, composing with the other filters and leaving unflagged search unchanged.
- `add` with multi-line input: repeatable `--text`, `--stdin`, `--editor` (`$VISUAL` / `$EDITOR`, default `vi`), or `--file` — batch sources read one entry per blank-line-separated paragraph (`#` lines are comments, wrapped lines fold to spaces), and an empty batch writes nothing.
- `archive --before YYYY-MM-DD`: move entries dated before that day into `archive/<category>-YYYY-MM.md` (same entry-line format, re-importable with `import --category`), remove them from their category files, drop them from the index; the boundary day is kept, `--dry-run` previews, and the archive is verified by read-back.
- Release-hygiene tests: package `__version__` must match pyproject, the latest CHANGELOG section must carry a valid date, and the README must name the current version.

## [0.2.10] - 2026-11-18

### Added
- `archive --before YYYY-MM-DD`: move entries dated before that day into `archive/` and update the index — the boundary day itself is kept, the same convention as `--since`. Archived entries are grouped by category and month into `archive/<category>-YYYY-MM.md` files (same entry-line format as the category files, with a header line when the file is first created; a second archive into the same month appends). Archived entries are removed from their category files and dropped from the index; hand-written lines and the index header are kept. `--dry-run` reports what would be archived without writing anything, and archiving nothing writes nothing — not even the `archive/` directory. After writing, the inbox is verified by read-back (index/content agreement plus every archived line present in its archive file). Library method `Inbox.archive()` returns the archived entries, the archive files written, and the dry-run flag.

## [0.2.9] - 2026-11-16

### Added
- Multi-line input and batch append for `add`: `--text` is now repeatable (each `--text` files one entry), and exactly one input source is required — `--text`, `--stdin`, `--editor`, or `--file` (the four are mutually exclusive; `add` with none, or with more than one, is an error). `--stdin` and `--file` read entries as paragraphs separated by blank lines (`#` lines are comments and are ignored); `--editor` opens `$VISUAL` / `$EDITOR` (default `vi`, arguments allowed, e.g. `code --wait`) on a temporary file with the same paragraph format and files what is saved. A paragraph's wrapped lines are folded to single spaces, because entry lines in the inbox are single lines — `add` now also folds any run of whitespace (newlines, tabs, repeated spaces) in `--text` to single spaces instead of breaking the entry format. An empty batch (empty input, or all comments) prints `no entries to add` and writes nothing — not even `init`. A missing editor or a non-zero editor exit fails with the editor named and files nothing. Library functions `parse_batch_text()` / `launch_editor()` and method `Inbox.add_many()` back the new sources; the CLI prints each filed entry plus `added: N`.

## [0.2.8] - 2026-11-15

### Added
- Regex and case-sensitive search: `search --regex` treats the query as a regular expression matched against the whole line (an invalid pattern fails with the pattern named), and `search --case-sensitive` makes the match exact-case — plain substring matches stop lowercasing both sides and a regex is compiled without `re.IGNORECASE`. Both flags compose with `--tag` / `--category` / `--since`; without them search behaves exactly as before. Library method `Inbox.search()` gains matching `regex` / `case_sensitive` parameters.

## [0.2.7] - 2026-11-13

### Added
- Config file support: `~/.config/musings-inbox/config.toml` (or `$XDG_CONFIG_HOME/musings-inbox/config.toml`) may set `root` (default `--root`) and `default_category` (default `--type` for `add`), so repeated invocations need no flags. Precedence is CLI flag, then config file, then the built-in default (`./inbox` / `--type` required). `--config <path>` reads a different file (a missing `--config` file is an error; a missing default file simply means no config). A present config must parse as TOML, hold only the two known keys, and give `root` a non-empty string and `default_category` a known category — unknown keys, bad values, and malformed files all fail with the file named. `~` in `root` is expanded. TOML is read with the standard library `tomllib` on Python 3.11+, `tomli` when installed, or a minimal flat `key = "value"` parser on Python 3.10 with no third-party package, so the core stays dependency-free. Library functions `load_config()` / `default_config_path()`.

## [0.2.6] - 2026-11-12

### Added
- `export --format html`: one self-contained, offline-readable HTML page with a table of contents, one anchored section (`#category-<name>`) per category present, and every entry grouped under its category with its ID and timestamp (each entry carries an `entry-<id>` anchor). Inline styles only — no scripts, no external resources, no network calls — and entry text is HTML-escaped, so exported entries can never inject markup. The same `--category` / `--date` filters as the other export formats apply; an empty inbox exports as a valid page with `no entries`. Library method `Inbox.export(format="html")` returns the page as a string.

## [0.2.5] - 2026-11-12

### Added
- `stats` date ranges and per-month counts: `stats --since YYYY-MM-DD` / `--until YYYY-MM-DD` restrict the summary to entries dated on or after `since` / on or before `until` (both boundary days included), and every `stats` run now also prints per-month counts (`per month:` with one `YYYY-MM: N` line per month, or `per month: none` for an empty inbox or range). A filtered run prints its range first (`range: <since> to <until>`, or `range: from <since>` / `range: until <until>` when only one bound is given); earliest/latest entries, per-category counts, and total characters are all computed within the range. Library method `Inbox.stats(since=..., until=...)` gains the same parameters plus a `by_month` field on `Stats`; invalid dates and a `since` after `until` raise `ValueError`.

## [0.2.4] - 2026-11-10

### Added
- `backup` / `restore` commands: `backup` writes a timestamped directory (`musings-inbox-backup-YYYYMMDD-HHMMSS`, a `-2`/`-3` suffix when two backups land in the same second) holding a copy of every inbox file plus a `manifest.json` with the backup format version, creation time, md5 fingerprint of each file, and the entry count; the receiving directory is `--output` (default `./backups`). `restore --from <backup>` fully validates the backup before writing anything — manifest present and well-formed at the supported format version, every file present inside the backup directory and not a symlink, every md5 matching the manifest, every entry line and index row well-formed, and the index and category files holding the same set of IDs — then replaces the inbox contents with the backup, keeping the backed-up timestamps and entry IDs, and verifies the restored inbox by read-back. `--dry-run` validates and reports the entries it would restore without writing. A failed validation raises with every problem listed and writes nothing. Library methods `Inbox.backup()` / `Inbox.restore()` return the backup path, creation time, fingerprints, and entry count / the restored entries and fingerprints.

## [0.2.3] - 2026-11-09

### Added
- `doctor` command: read-only inbox health self-check (`Inbox.doctor()` returns a report with an ok flag, a list of issues, and md5 fingerprints). It checks that every known file is present and reachable (not a symlink, inside the root), that every non-empty file ends with a newline, that every entry-looking line matches the entry format and no entry ID is used twice, that every index row matches the row format with a known category and a valid timestamp, that the index and the category files hold the same set of IDs, and that no file is world-writable. A missing file reports just itself, not a cascade of consistency errors, and a doctor run never writes — an uninitialized inbox is reported and left untouched. The CLI prints one `[ok]` / `[error]` / `[warning]` line per check plus the fingerprints, ends with `OK: inbox is healthy` or `doctor found N error(s) and M warning(s)`, and exits 1 when any error is found.

## [0.2.2] - 2026-11-07

### Added
- `import` command: import entries from an exported Markdown or JSON file (`--file`, `--format auto|json|markdown` auto-detected from the suffix, `--dry-run` preview). Markdown accepts both the `export` output (`- [ID] timestamp [category] text`) and raw category-file lines (`- [ID] timestamp — text`, with `--category` naming the category). Timestamps are preserved, entry IDs are freshly assigned for the target inbox, and entries already present (same category, timestamp, and text) are counted as duplicates and skipped — both against the inbox and within the file. The whole file is validated before anything is written, so a bad file imports nothing; `--dry-run` writes nothing at all. Library method `Inbox.import_entries()` returns the imported entries, the duplicate count, and the dry-run flag.

## [0.2.1] - 2026-11-06

### Added
- Search filters: `search --since YYYY-MM-DD` keeps only entries dated on or after that day (boundary day included), `search --category` restricts the search to one category file; both compose with `--tag`. A filtered search matches entry lines only, so hand-written headers and notes never match. `Inbox.search()` gains matching `category` / `since` parameters; unknown categories and invalid dates raise `ValueError`.
- Worked example inbox: `examples/sample-inbox/` — 12 fully fictional entries across five days, covering all four categories and English plus Chinese `#tags`, generated by the new deterministic `examples/generate-sample-inbox.py` (re-running it produces byte-identical files).
- `docs/walkthrough.md`: a step-by-step walkthrough that queries the sample inbox (verify, stats, tag-filtered search, list filters, JSON/Markdown export) with exact expected output, then files entries into a fresh inbox; points onward to `docs/protocol.md` and `SKILL.md`.
- Test coverage for the worked example: `verify` on the shipped sample, byte-for-byte reproducibility of the generator, feature coverage (all categories, tag filters, chronological order), and walkthrough completeness.

## [0.2.0] - 2026-11-03

### Added
- GitHub issue templates (bug report, feature request) and a pull request template with a checklist (tests, CHANGELOG, docs, desensitization scan).
- Chinese template pack `templates/zh/`: Chinese editions of the four category templates, the index, and a `README.md` usage guide (same filenames, Chinese headers and guidance comments; drop-in over `templates/`).
- `docs/protocol.md`: the full protocol reference — trigger words, clock discipline, classification, the seven filing steps, entry/index line formats, tag syntax, query protocol, hard rules, and the security model. `SKILL.md` remains the short operational edition.
- Tag support: entry text may carry `#tags` (Unicode-aware, case-insensitive, deduplicated); `Inbox.list_entries(..., tag=...)` and `Inbox.search(query, tag=...)` filter by tag, `Entry.tags` exposes the parsed tags, and the CLI gains `search --tag` and `list --tag` (a leading '#' in the filter is accepted).
- `list` command: list entries, optionally filtered by `--category` and/or `--date` (YYYY-MM-DD), in chronological order; non-entry lines are skipped.
- `stats` command: total entries, per-category counts (all four categories, zero when empty), earliest/latest entries in chronological order, and total entry-text characters; empty inboxes report `earliest: none` / `latest: none`.
- `export` command: export the whole inbox as one Markdown document (default) or one JSON array (`--format json`), with the same `--category` / `--date` filters, to stdout or to `--output` file (parent directories are created); empty inboxes export as a Markdown header with `no entries` or as `[]`, with matching library method `Inbox.export()`.

### Security
- `--root` hardening: a symlinked inbox root (or a symlink anywhere in its existing parent prefix) is rejected; relative roots containing `..` that would climb above the working directory are rejected. Every file the inbox reads or writes must be one of the five whitelisted filenames (four category files + index), must resolve inside the resolved inbox root, and must not be a symlink — `add` / `verify` / `search` now raise instead of following a swapped-in link.

## [0.1.1] - 2026-10-23

### Added
- GitHub Actions CI: pytest on Python 3.10 / 3.11 / 3.12 plus a demo smoke test on every push and pull request.
- `ROADMAP.md` with the public development plan.
- This changelog.

## [0.1.0] - 2026-10-23

### Added
- Initial public release: `musings-inbox` CLI with `init` / `add` / `search` / `verify`.
- Protocol rules enforced in code: real-clock timestamps, trailing-newline check before append, read-back verification, index/content consistency check with md5 fingerprints.
- `SKILL.md`: the public edition of the agent protocol (trigger words, classification, verification discipline).
- Templates for the four category files and the index; fictional demo in `examples/`.
- Test suite (5 tests) including the glued-line regression test and an index-forgery detection test.
- MIT license.
