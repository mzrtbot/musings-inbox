"""Interop notes: the skill must install cleanly into every documented runtime layout."""

import re
import shutil
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
SKILL = REPO_ROOT / "SKILL.md"
INTEROP = REPO_ROOT / "docs" / "interop.md"


def _read(path):
    return path.read_text(encoding="utf-8")


def _frontmatter_from_doc():
    """Extract the YAML frontmatter block documented in docs/interop.md."""
    doc = _read(INTEROP)
    match = re.search(r"```yaml\n(.*?)```", doc, re.S)
    assert match, "docs/interop.md must show the frontmatter block as a fenced yaml snippet"
    fields = {}
    for line in match.group(1).splitlines():
        line = line.strip()
        if not line or line == "---":
            continue
        key, _, value = line.partition(":")
        fields[key.strip()] = value.strip()
    return fields


def test_root_skill_file_is_the_canonical_skill():
    """SKILL.md at the repo root is the self-contained protocol every layout installs."""
    assert SKILL.is_file(), "SKILL.md must sit at the repository root"
    text = _read(SKILL)
    for phrase in ("Musings", "随想", "## Filing protocol", "## Hard rules", "real clock"):
        assert phrase in text, f"SKILL.md must contain {phrase!r}"


def test_root_skill_ships_without_frontmatter():
    """The shipped copy stays plain Markdown; frontmatter is added only to installed copies."""
    first_line = _read(SKILL).splitlines()[0]
    assert first_line.startswith("# "), (
        "SKILL.md must start with a Markdown heading, not a YAML frontmatter fence"
    )


def test_interop_doc_covers_each_runtime_and_layout():
    """docs/interop.md must name every supported runtime and its skill-directory layout."""
    doc = _read(INTEROP)
    for runtime in ("OpenClaw", "AndyClaw", "Claude Code", "Codex"):
        assert runtime in doc, f"interop doc must cover {runtime}"
    for layout in (
        ".openclaw/skills/musings-inbox/SKILL.md",
        ".claude/skills/musings-inbox/SKILL.md",
        ".codex/skills/musings-inbox/SKILL.md",
    ):
        assert layout in doc, f"interop doc must document the layout {layout}"


def test_documented_frontmatter_parses():
    """The frontmatter block in the doc must name this skill and describe it."""
    fields = _frontmatter_from_doc()
    assert fields.get("name") == "musings-inbox", "frontmatter name must be musings-inbox"
    description = fields.get("description", "")
    assert description, "frontmatter must carry a non-empty description"
    assert "Musings" in description and "随想" in description, (
        "frontmatter description must mention both trigger words"
    )


# (label, documented install path relative to the runtime's base dir, needs frontmatter)
LAYOUTS = [
    ("openclaw", ".openclaw/skills/musings-inbox/SKILL.md", False),
    ("claude-code", ".claude/skills/musings-inbox/SKILL.md", True),
    ("codex", ".codex/skills/musings-inbox/SKILL.md", True),
]


@pytest.mark.parametrize("label, relpath, needs_frontmatter", LAYOUTS)
def test_documented_layout_installs_and_keeps_the_protocol(tmp_path, label, relpath, needs_frontmatter):
    """Installing SKILL.md at each documented path yields a working skill file."""
    installed = tmp_path / relpath
    installed.parent.mkdir(parents=True)
    text = _read(SKILL)
    if needs_frontmatter:
        fields = _frontmatter_from_doc()
        frontmatter = "---\n" + "".join(f"{k}: {v}\n" for k, v in fields.items()) + "---\n\n"
        text = frontmatter + text
    installed.write_text(text, encoding="utf-8")
    assert installed.is_file(), f"{label} install must land at {relpath}"
    installed_text = _read(installed)
    for phrase in ("Musings", "随想", "## Filing protocol", "## Hard rules"):
        assert phrase in installed_text, f"{label} install must keep {phrase!r}"
    if needs_frontmatter:
        assert installed_text.startswith("---\nname: musings-inbox\n"), (
            f"{label} install must start with the documented frontmatter"
        )


def test_interop_doc_paths_exist_in_repo():
    """Every repo file the interop doc names must actually be shipped."""
    for relpath in (
        "SKILL.md",
        "docs/protocol.md",
        "templates/en/",
        "templates/zh/",
        "src/musings_inbox/inbox.py",
    ):
        assert (REPO_ROOT / relpath).exists(), f"interop doc names {relpath}, which is missing"


def test_interop_doc_covers_sharing_one_inbox():
    """The doc must state the rules for several runtimes filing into one inbox."""
    doc = _read(INTEROP)
    for phrase in ("One writer at a time", "verify", "doctor", "Do not re-initialize"):
        assert phrase in doc, f"interop doc must cover {phrase!r}"


def test_readme_points_at_interop_doc():
    """README must point readers at the interop notes."""
    readme = _read(REPO_ROOT / "README.md")
    assert "docs/interop.md" in readme, "README must link to docs/interop.md"


def test_interop_doc_names_current_version():
    """The version-pinning example must track the current release, not a stale one."""
    doc = _read(INTEROP)
    pyproject = _read(REPO_ROOT / "pyproject.toml")
    version = re.search(r'^version\s*=\s*"([^"]+)"', pyproject, re.M).group(1)
    assert f"v{version}" in doc, (
        f"interop doc pins v{version} in its checkout example"
    )
    assert shutil.which("git"), "git must be available for the pinning example"
