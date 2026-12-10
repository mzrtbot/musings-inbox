# musings-inbox

[![CI](https://github.com/mzrtbot/musings-inbox/actions/workflows/ci.yml/badge.svg)](https://github.com/mzrtbot/musings-inbox/actions/workflows/ci.yml)

**A local-first life-log ("inspiration inbox") for AI agents — plain Markdown files, no vendor lock-in.**

You say one trigger word to your agent — `Musings:` in English, `随想：` in Chinese — and it files the thought away: classified, timestamped from a real clock read, indexed, and verifiable months later. When you ask a question, the agent answers from *your own recorded history*, not from a cloud profile you cannot inspect.

Built and used daily on a dGEN1 device running AndyClaw (an OpenClaw-family agent), and designed to work with any agent that can read and write local files: OpenClaw, AndyClaw, Codex, Claude Code, or a plain shell.

## Why this exists

Agent memory products usually lock your life-log inside one vendor's cloud and one model's ecosystem. This project takes the opposite position — **architecture is the stance**:

| Layer | Choice | Replaceable? |
|---|---|---|
| Storage | Plain Markdown files on your device | Yes — read them with any editor |
| Format | One file per category + one index | Yes — no database to migrate |
| Agent | Any file-capable agent / skill runtime | Yes |
| Model | Any LLM behind the agent | Yes |

Every layer can be swapped without losing the log.

## The rules that make it trustworthy

These were not designed on a whiteboard; each one is a scar from real use:

1. **Real-clock timestamps only.** Entry IDs and times come from a clock read taken in the same turn. An agent must never invent, round, or reconstruct a time.
2. **Trailing-newline check before every append.** Check the file tail first; if it does not end with a newline, add one. After writing, read back and confirm the new entry is a standalone line. (This rule exists because appends kept gluing entries together.)
3. **Verify the disk, not the agent's word.** Acceptance means: full path + real read-back + md5 fingerprint. A claim in chat is a lead, never proof.
4. **Index is generated, never hand-waved.** The index is rebuilt/checked against content; a mismatch fails verification loudly.
5. **Deletes are named, never numbered.** Entry numbers are temporary seat numbers. Deletion (a human-only operation in our workflow) always names full filenames and paths, with a stop-if-mismatch rule.

## Quick start

```bash
git clone https://github.com/mzrtbot/musings-inbox.git
cd musings-inbox
python3 -m pip install -e .

musings-inbox --root ./my-inbox init
musings-inbox --root ./my-inbox add --type fact --text "The workshop opens at nine. #routine"
musings-inbox --root ./my-inbox add --type fact --text "First note." --text "Second note."  # repeatable --text files both
printf 'First note.\n\nSecond note.\n' | musings-inbox --root ./my-inbox add --type fact --stdin  # one entry per paragraph
musings-inbox --root ./my-inbox add --type fact --editor  # compose in $VISUAL/$EDITOR, one entry per paragraph
musings-inbox --root ./my-inbox add --type fact --file ./notes.md  # same paragraph format from a file
musings-inbox --root ./my-inbox search workshop
musings-inbox --root ./my-inbox search workshop --tag routine  # entries carrying #routine only
musings-inbox --root ./my-inbox search workshop --since 2026-10-22 --until 2026-10-23 --category fact  # recent facts only
musings-inbox --root ./my-inbox search "opens|whistles" --regex  # either phrase
musings-inbox --root ./my-inbox search Workshop --case-sensitive  # exact casing only
musings-inbox --root ./my-inbox list --category fact --date 2026-10-23
musings-inbox --root ./my-inbox list --tag routine
musings-inbox --root ./my-inbox list --limit 10 --offset 20  # page 3 of the filtered list
musings-inbox --root ./my-inbox stats
musings-inbox --root ./my-inbox stats --since 2026-10-01 --until 2026-10-31  # one month only, with per-month counts
musings-inbox --root ./my-inbox export --format json --output ./my-inbox-export.json
musings-inbox --root ./my-inbox export  # one Markdown document on stdout
musings-inbox --root ./my-inbox export --format html --output ./my-inbox.html  # one offline-readable HTML page
musings-inbox --root ./my-inbox export --format csv --output ./my-inbox.csv  # one CSV row per entry, for spreadsheets
musings-inbox --root ./my-inbox import --file ./my-inbox-export.json --dry-run  # preview, writes nothing
musings-inbox --root ./my-inbox import --file ./my-inbox-export.json  # timestamps kept, fresh IDs, duplicates skipped
musings-inbox --root ./my-inbox verify
musings-inbox --root ./my-inbox doctor  # health self-check: newlines, fingerprints, index, permissions (read-only)
musings-inbox --root ./my-inbox doctor --fix  # repair trailing newlines and index inconsistency, then re-check
musings-inbox --root ./my-inbox doctor --fix --dry-run  # preview the repairs, writes nothing
musings-inbox --root ./my-inbox backup --output ./backups  # timestamped backup + manifest.json with md5 fingerprints
musings-inbox --root ./my-inbox restore --from ./backups/musings-inbox-backup-20261110-133945 --dry-run  # validate only, writes nothing
musings-inbox --root ./my-inbox restore --from ./backups/musings-inbox-backup-20261110-133945  # replace the inbox with the backup, after full validation
musings-inbox --root ./my-inbox archive --before 2026-11-01 --dry-run  # preview: entries dated before 2026-11-01 (the day itself is kept)
musings-inbox --root ./my-inbox archive --before 2026-11-01  # move them into archive/<category>-YYYY-MM.md and update the index
musings-inbox --root ./my-inbox archive --before 2026-11-01 --category fact  # archive old facts only, other categories stay live
musings-inbox --root ./my-inbox unarchive --dry-run  # preview: archived entries that would come back, writes nothing
musings-inbox --root ./my-inbox unarchive  # move archived entries back, original IDs and timestamps kept
python3 scripts/summarize.py --root ./my-inbox --before 2026-11-01  # digest of older entries, one file per month under digests/
python3 scripts/summarize.py --root ./my-inbox --before 2026-11-01 --dry-run  # preview the digests, writes nothing
```

No installation? The core is a single dependency-free module:

```bash
PYTHONPATH=src python -m musings_inbox.inbox --root ./my-inbox add --type fact --text "Hello, inbox."
```

## Layout of an inbox

```
my-inbox/
  facts.md         # what is true: people, dates, accounts, decisions
  preferences.md   # what you like / dislike, standing instructions
  experience.md    # lessons, post-mortems, what worked
  materials.md     # links, quotes, things to reuse
  index.md         # generated index: ID | time | category | summary
  archive/         # archived entries, one <category>-YYYY-MM.md file per category and month
  digests/         # monthly digests of older entries, one digest-YYYY-MM.md per month (generated by scripts/summarize.py, read-only view)
```

## Config file

If you file into the same inbox every day, stop repeating `--root` and `--type`. Create `~/.config/musings-inbox/config.toml` (or `$XDG_CONFIG_HOME/musings-inbox/config.toml`):

```toml
root = "~/my-inbox"
default_category = "fact"
```

Then `musings-inbox add --text "The workshop opens at nine."` files a `fact` into `~/my-inbox` with no flags. Precedence is CLI flag, then config file, then the built-in default (`./inbox`; `add` still requires `--type` when no default category is set). `--config <path>` reads a different file instead — a missing `--config` file is an error, while a missing default file simply means no config. Only the known keys are allowed: an unknown key, a bad category, or a malformed file fails with the file named, so a typo never silently goes ignored. TOML parsing uses the standard library on Python 3.11+, `tomli` when installed, or a minimal flat `key = "value"` parser otherwise — the core stays dependency-free.

### Multiple inboxes: profiles

Keep several inboxes side by side by naming them as profiles in the same config file:

```toml
root = "~/my-inbox"
default_category = "fact"
default_profile = "work"

[profiles.work]
root = "~/inboxes/work"
default_category = "experience"

[profiles.personal]
root = "~/inboxes/personal"
```

`musings-inbox --profile work add --text "Shipped the demo."` files an `experience` into `~/inboxes/work`; `--profile personal` switches to the personal inbox (its category inherits the top-level `fact`, since the profile does not set one). Without `--profile`, `default_profile` applies; without either, the top-level settings apply exactly as before. Precedence is CLI flag (`--root` / `--type`), then the selected profile, then the top-level config values, then the built-in defaults — so `--root` still wins over a profile's root while the profile's category applies. Profile names are plain identifiers (letters, digits, `-`, `_`); an unknown or invalid profile name fails with the known profiles listed, rather than silently filing into the wrong inbox. Each profile must set `root` and/or `default_category`, and unknown keys inside a profile fail the same way unknown top-level keys do.

## Using it as an agent skill

`SKILL.md` in this repo is the public edition of the skill that drives the workflow above (trigger words, classification, read/write discipline, verification). Drop it into your agent's skills directory (ClawHub-compatible layout) and your agent can run the same protocol. The full reference is `docs/protocol.md` — every rule in one place: trigger words, clock discipline, classification, the filing steps, entry and index formats, tag syntax, the query protocol, hard rules, and the security model. For runtimes beyond OpenClaw-style — Claude Code, Codex, or any other file-capable agent — see `docs/interop.md`: the skill-directory layout each runtime expects, the frontmatter block to prepend to installed copies, and the rules for sharing one inbox between runtimes.

Starter files: `templates/en/` (English) and `templates/zh/` (Chinese) hold guided drop-in category files and index — headers plus usage notes — while the bare headers directly under `templates/` remain as minimal starters; copy the set you want into your inbox directory. For a guided tour, read `docs/walkthrough.md` — it works through `examples/sample-inbox/`, a fully fictional 12-entry inbox you can query right away. All example entries in this repo are fictional.

## Status

v0.5.0 — the CLI implements init / add / search / list / stats / export / import / verify / doctor / backup / restore / archive / unarchive with the newline and read-back rules enforced in code and covered by tests. Interop notes (`docs/interop.md`) record the skill-directory layout for OpenClaw/AndyClaw, Claude Code, Codex, and any other file-capable agent, including the frontmatter block for runtimes that require it and the rules for sharing one inbox between runtimes. `add` takes exactly one input source: repeatable `--text`, `--stdin`, `--editor` (`$VISUAL` / `$EDITOR`, default `vi`), or `--file` — the batch sources read one entry per blank-line-separated paragraph (`#` lines are comments; wrapped lines fold to spaces), and an empty batch writes nothing. A config file at `~/.config/musings-inbox/config.toml` (or `$XDG_CONFIG_HOME/...`, or `--config <path>`) may set the default `--root` and the default `--type` for `add`, and may name several inboxes as `[profiles.<name>]` tables switched with `--profile <name>` (or selected by `default_profile`); CLI flags always win over the selected profile, which wins over the top-level config values. Entry text may carry `#tags` (Unicode, case-insensitive); `search --tag` and `list --tag` filter entries by tag. `search` also filters by `--category` and/or `--since` / `--until` `YYYY-MM-DD` (entries on or after / on or before that day, boundary days included); a filtered search matches entry lines only. `search --regex` treats the query as a regular expression matched against the whole line, and `search --case-sensitive` makes the match exact-case; both compose with the other filters and leave unflagged search unchanged. `list` filters by `--category` and/or `--date` (YYYY-MM-DD) and prints entries in chronological order; `--limit N` / `--offset N` page through the filtered list and print a `showing X of Y` footer, so a page is never mistaken for the whole inbox. `stats` reports per-category counts, earliest/latest entries, total entry-text characters, and per-month counts (`YYYY-MM: N`); `--since` / `--until` (YYYY-MM-DD, boundary days included) restrict the summary to a date range. `export` writes the whole inbox as one Markdown document, one JSON array, one self-contained offline-readable HTML page (table of contents, category anchors, escaped entry text), or one CSV file (header row plus one row per entry, standard quoting), with the same `--category` / `--date` filters, to stdout or `--output` file. `import` reads an exported Markdown or JSON file back in (raw category files too, with `--category`), keeps the original timestamps, assigns fresh IDs, skips duplicates, and previews with `--dry-run` without writing anything. `doctor` is a read-only health self-check: trailing newlines, md5 fingerprints, index consistency, entry/index line formats, duplicate IDs, and file permissions, exiting 1 when any error is found. `doctor --fix` repairs what the check can fix (a missing trailing newline, and index rows rebuilt from the category files, keeping hand-written lines and the header) and then re-checks, with `--dry-run` previewing the repairs without writing anything; issues it cannot fix on its own (a missing file, a malformed line, duplicate entry IDs in the files, file permissions) stay in the report. `backup` writes a timestamped copy of the whole inbox (all five files plus a `manifest.json` of md5 fingerprints) into a directory you choose; `restore` validates a backup completely — manifest, fingerprints, entry and index formats, index consistency — before replacing the inbox with it, and `--dry-run` validates without writing anything. `archive --before YYYY-MM-DD` moves entries dated before that day into `archive/<category>-YYYY-MM.md` files (same entry-line format, so they can be re-imported with `import --category`), removes them from their category files, and drops them from the index; the boundary day is kept, `--category` restricts the move to one category, `--dry-run` previews without writing, and the archive is verified by read-back. `unarchive` is the inverse: archived entries return to their category files and the index with their original IDs and timestamps kept, their lines leave the archive files (a file left holding only its header is deleted), `--category` restricts the restore, and a malformed archive line or an ID that is already live refuses the whole restore before anything is written. Archived files are outside the five live inbox files, so `doctor` / `backup` do not cover them. An optional script, `scripts/summarize.py`, compresses entries dated before a date into one `digests/digest-YYYY-MM.md` file per month (per-category counts and date spans, tag frequencies, one condensed line per entry — first sentence, or the first 120 characters marked with an ellipsis — traceable by ID and timestamp); it never touches the live files, `--dry-run` prints the digest instead of writing it, re-running regenerates byte-identical files, and digests sit outside `doctor` / `backup` coverage like archived files — see `docs/summarize.md`. Performance at scale is measured, not asserted: `benchmarks/benchmark.py` builds a deterministic fictional 10,000-entry inbox and times every core operation (all under ~110 ms in the reference run; see `docs/performance.md`). The skill protocol is at v1.0.13 in daily on-device use; this repo is its public, sanitized edition (no private log content is included — `examples/` uses fictional entries).

## 中文简介

随手记 + 长期记忆 + 基于自己历史的决策辅助。触发词「随想：」或 "Musings:"，agent 即把一句话归类落盘：事实 / 偏好 / 经验 / 素材四类 Markdown 文件 + 一份索引。时间只许来自当轮真实时钟读数；追加前先查文件末尾换行、写后回读验指纹；验收认盘不认嘴。数据全在自己设备上，不锁定任何厂商模型或云。

## License

MIT — see `LICENSE`.
