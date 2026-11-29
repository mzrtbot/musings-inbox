# English template pack (templates/en/)

The guided English edition of the starter files: four category files plus an index, with English headers and usage notes. `templates/zh/` is the Chinese edition; the bare headers directly under `templates/` remain as minimal starters.

## Files

| File | Purpose |
|---|---|
| `facts.md` | Facts: people, dates, accounts, decisions made |
| `preferences.md` | Preferences: likes / dislikes, standing instructions |
| `experience.md` | Experience: lessons, post-mortems, practices verified to work |
| `materials.md` | Materials: links, quotes, reusable material |
| `index.md` | Index: ID \| time \| category \| summary |

## How to use

1. Copy the five template files into your inbox directory (choose this pack or `templates/zh/`, not both):
   ```bash
   cp templates/en/facts.md templates/en/preferences.md templates/en/experience.md templates/en/materials.md templates/en/index.md ./my-inbox/
   ```
2. From then on, append entries following the filing protocol in `docs/protocol.md`:
   `- [YYYYMMDD-NN] YYYY-MM-DD HH:MM — text`, with one matching row appended to the index.
3. The HTML comments (`<!-- ... -->`) in the templates are guidance for humans and do not disturb entry parsing — the parser only recognizes lines starting with `- [ID]`; hand-written comment lines are skipped.

## Notes

- Timestamps must come from a real clock read taken in the same turn; never estimate from memory;
- Check the file ends with a newline before appending, and read back to verify after writing (the CLI `add` command builds in both steps);
- Entry text may carry `#tags` (for example `#idea`); tags are Unicode-aware, case-insensitive, and deduplicated, and `search --tag` / `list --tag` filter by tag;
- The full protocol is in `docs/protocol.md`; for a quick start, see `SKILL.md`;
- Every example entry in this repository is fictional; never write real personal information into these files.
