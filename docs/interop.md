# Using this skill with other agent runtimes

The skill in this repository is one self-contained file, `SKILL.md`, plus
optional companions. It was written for an OpenClaw-family agent on a
dGEN1 device, but the protocol is plain Markdown and plain files, so any
agent runtime that can read a skill file and write local files can run
it. This note records the directory layout each runtime expects, so the
same skill installs the same way everywhere.

## The canonical layout

This repository's root **is** a skill directory (ClawHub-style): a
directory named after the skill, holding a `SKILL.md` at its top level.
That is the layout to preserve when you install it elsewhere — never
rename `SKILL.md`, and keep the skill in a directory called
`musings-inbox`, because runtimes discover skills by that file name
inside a directory of that name.

| File | Needed? | What it is |
|---|---|---|
| `SKILL.md` | Yes | The whole protocol: trigger words, classification, filing steps, hard rules. Self-contained — an agent that reads only this file can run the inbox. |
| `docs/protocol.md` | Optional | The full reference: every rule in one place. Point an agent at it when it needs more than the short edition. |
| `templates/en/`, `templates/zh/` | Optional | Guided starter category files and index. Copy the set you want into a fresh inbox directory. |
| `src/musings_inbox/inbox.py` | Optional | The reference CLI (`init` / `add` / `search` / `verify` / …). An agent may call it, or follow `SKILL.md` directly with its own file tools. |

## Layouts by runtime

### OpenClaw / AndyClaw (ClawHub-style)

Copy or link the whole repository (or just its `SKILL.md`) into the
skills directory as a directory named `musings-inbox`:

```bash
mkdir -p ~/.openclaw/skills
cp -r /path/to/musings-inbox ~/.openclaw/skills/musings-inbox
```

The skill is then available as `~/.openclaw/skills/musings-inbox/SKILL.md`.
No frontmatter is needed: the file is read as plain Markdown. This is
the layout the skill is developed in, so it is the reference install.

### Claude Code

Claude Code discovers project skills under `.claude/skills/` and
personal skills under `~/.claude/skills/`. Install into either:

```bash
mkdir -p .claude/skills/musings-inbox
cp SKILL.md .claude/skills/musings-inbox/SKILL.md
```

Claude Code requires YAML frontmatter with `name` and `description`
at the top of `SKILL.md`. Prepend this block (before the `# Skill`
heading) to the installed copy — the copy in this repository ships
without it, so it stays plain Markdown for runtimes that do not need
it:

```yaml
---
name: musings-inbox
description: File a life-log thought into a local Markdown inbox (facts, preferences, experience, materials) when a message starts with Musings or 随想, and answer later questions from the recorded entries.
---
```

### Codex

Codex discovers skills under `~/.codex/skills/` (personal) and
`.codex/skills/` (project). Install the same way:

```bash
mkdir -p ~/.codex/skills/musings-inbox
cp SKILL.md ~/.codex/skills/musings-inbox/SKILL.md
```

Add the same frontmatter block as for Claude Code (see above) to the
installed copy: Codex reads `name` and `description` from it to
describe the skill. The protocol below the frontmatter is unchanged.

### Any other file-capable agent

No install step exists. Point the agent at the skill file, or copy the
repository somewhere it can read:

```bash
git clone https://github.com/mzrtbot/musings-inbox.git
```

Then tell the agent, in its own instructions or configuration, to read
`<path>/SKILL.md` and follow it. The protocol needs nothing else: no
server, no account, no model call of its own. If the agent can run a
shell, the CLI under `src/` is available as an optional shortcut, but
the skill is written so the agent can do every step with plain file
reads and appends.

## One inbox, several runtimes

More than one runtime may file into the same inbox — that is the point
of keeping the log in plain files. The rules that keep it safe:

- **Same five files, same formats.** Every runtime writes the same
  entry line (`- [YYYYMMDD-NN] YYYY-MM-DD HH:MM — <text>`) into the
  same four category files and the same `index.md`. Do not let a
  runtime invent its own layout for the same inbox.
- **One writer at a time.** The protocol has no locking. If two agents
  could file at the same moment, serialize the turns; otherwise two
  appends can interleave.
- **Verify after another runtime writes.** After a runtime you did not
  watch has filed entries, run `musings-inbox --root <inbox> verify`
  (or `doctor`) before trusting the inbox: it checks entry and index
  formats, index consistency, and trailing newlines.
- **Do not re-initialize an existing inbox.** `init` is for a fresh
  directory. If the five files already exist, they are the inbox.

## Pinning a version

Installs that copy `SKILL.md` freeze the protocol at copy time. To
track a known release instead of the moving tip, check out the tag
before copying:

```bash
git checkout v0.4.2
cp SKILL.md ~/.openclaw/skills/musings-inbox/SKILL.md
```

The current version is named in `README.md` and `CHANGELOG.md`.
Re-copy after upgrading; a stale installed copy will not warn you.
