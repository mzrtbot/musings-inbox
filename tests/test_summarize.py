"""Tests for scripts/summarize.py — the optional digest script.

The script lives outside the dependency-free core (like
benchmarks/benchmark.py) and is loaded the same way: by path, not as a
package. All example entries are fictional.
"""
import hashlib
import importlib.util
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from musings_inbox.inbox import Inbox  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[1]

NOW = datetime(2026, 10, 23, 9, 30)


def _load_summarize():
    """Load scripts/summarize.py as a module (it is a script, not a package)."""
    path = REPO_ROOT / "scripts" / "summarize.py"
    spec = importlib.util.spec_from_file_location("musings_summarize", path)
    module = importlib.util.module_from_spec(spec)
    # Register before exec: the script defines @dataclass types, and the
    # dataclass machinery looks the module up in sys.modules.
    sys.modules["musings_summarize"] = module
    spec.loader.exec_module(module)
    return module


def _seeded_box(tmp_path):
    """An inbox with fictional entries across two months and categories."""
    box = Inbox(tmp_path / "inbox")
    box.add("fact", "The workshop opens at nine. Doors open early for setup.", now=datetime(2026, 10, 2, 9, 30))
    box.add("fact", "The reading room stays quiet after lunch. #routine", now=datetime(2026, 10, 5, 12, 0))
    box.add("preference", "Quiet mornings, strong tea. #routine #morning", now=datetime(2026, 10, 5, 8, 0))
    box.add("experience", "Fixed a glued index line by splitting it.",
              now=datetime(2026, 10, 28, 17, 45))
    box.add("fact", "November notes begin here. #routine", now=datetime(2026, 11, 3, 10, 0))
    return box


def _five_fingerprints(box):
    from musings_inbox.inbox import CATEGORIES, INDEX_NAME

    names = {INDEX_NAME, *CATEGORIES.values()}
    return {name: hashlib.md5((box.root / name).read_bytes()).hexdigest() for name in names}


def test_condense_keeps_first_sentence():
    summarize = _load_summarize()
    assert summarize.condense("The workshop opens at nine. Doors open early.") == (
        "The workshop opens at nine."
    )
    assert summarize.condense("Quiet mornings! Strong tea follows.") == "Quiet mornings!"
    assert summarize.condense("Is the room open? Nobody answered.") == "Is the room open?"


def test_condense_short_text_unchanged():
    summarize = _load_summarize()
    assert summarize.condense("Quiet mornings.") == "Quiet mornings."
    assert summarize.condense("No sentence end here") == "No sentence end here"


def test_condense_truncates_long_text_with_ellipsis():
    summarize = _load_summarize()
    long_text = "Word " * 40  # one sentence, far past the 120-character limit
    condensed = summarize.condense(long_text)
    assert condensed.endswith("…"), "a truncated digest line must be marked as incomplete"
    assert len(condensed) <= 121, "condensed line must stay near the 120-character limit"
    assert "Word" in condensed


def test_summarize_writes_monthly_digest_files(tmp_path):
    summarize = _load_summarize()
    box = _seeded_box(tmp_path)
    result = summarize.summarize(box.root, "2026-11-01")
    assert result.entries == 4, "only the four October entries are before 2026-11-01"
    assert list(result.digests) == ["2026-10"]
    digest = (box.root / "digests" / "digest-2026-10.md").read_text(encoding="utf-8")
    assert digest.startswith("# Digest — 2026-10\n")
    assert "entries dated before 2026-11-01" in digest
    assert "Source entries stay in the inbox" in digest
    assert "total: 4 entries" in digest
    assert "## fact — 2 entries, 2026-10-02 to 2026-10-05" in digest
    assert "## preference — 1 entry, 2026-10-05 to 2026-10-05" in digest
    assert "## experience — 1 entry, 2026-10-28 to 2026-10-28" in digest
    # Tag frequencies are counted per section, most frequent first.
    assert "tags: #routine (1)" in digest  # fact section: one #routine entry
    assert "tags: #morning (1), #routine (1)" in digest  # preference section
    # Every digest line traces back to its source entry by ID and time.
    assert "- [20261002-01] 2026-10-02 09:30 — The workshop opens at nine." in digest
    assert "- [20261005-02] 2026-10-05 08:00 — Quiet mornings, strong tea." in digest
    assert "20261103" not in digest, "the November entry belongs to another month's digest"


def test_summarize_groups_by_month(tmp_path):
    summarize = _load_summarize()
    box = _seeded_box(tmp_path)
    result = summarize.summarize(box.root, "2026-12-01")
    assert result.entries == 5
    assert sorted(result.digests) == ["2026-10", "2026-11"]
    november = (box.root / "digests" / "digest-2026-11.md").read_text(encoding="utf-8")
    assert "total: 1 entry" in november
    assert "- [20261103-01] 2026-11-03 10:00 — November notes begin here." in november


def test_summarize_keeps_boundary_day(tmp_path):
    summarize = _load_summarize()
    box = _seeded_box(tmp_path)
    result = summarize.summarize(box.root, "2026-10-05")
    assert result.entries == 1, "only entries strictly before the boundary day are summarized"
    digest = (box.root / "digests" / "digest-2026-10.md").read_text(encoding="utf-8")
    assert "20261002-01" in digest
    assert "20261005" not in digest


def test_summarize_category_filter(tmp_path):
    summarize = _load_summarize()
    box = _seeded_box(tmp_path)
    result = summarize.summarize(box.root, "2026-11-01", category="fact")
    assert result.entries == 2
    digest = (box.root / "digests" / "digest-2026-10.md").read_text(encoding="utf-8")
    assert "## fact" in digest
    assert "## preference" not in digest
    assert "## experience" not in digest


def test_summarize_dry_run_writes_nothing(tmp_path):
    summarize = _load_summarize()
    box = _seeded_box(tmp_path)
    before = _five_fingerprints(box)
    result = summarize.summarize(box.root, "2026-11-01", dry_run=True)
    assert result.dry_run
    assert result.entries == 4
    assert "2026-10" in result.texts
    assert "The workshop opens at nine." in result.texts["2026-10"]
    assert not (box.root / "digests").exists(), "a dry run must not create the digests directory"
    assert _five_fingerprints(box) == before, "a dry run must not touch the live inbox"


def test_summarize_nothing_to_summarize_writes_nothing(tmp_path):
    summarize = _load_summarize()
    box = Inbox(tmp_path / "inbox")
    box.add("fact", "The workshop opens at nine.", now=NOW)
    result = summarize.summarize(box.root, "2026-01-01")
    assert result.entries == 0
    assert result.digests == {}
    assert not (box.root / "digests").exists()


def test_summarize_is_idempotent(tmp_path):
    summarize = _load_summarize()
    box = _seeded_box(tmp_path)
    first = summarize.summarize(box.root, "2026-11-01")
    first_bytes = {
        month: path.read_bytes() for month, path in first.digests.items()
    }
    second = summarize.summarize(box.root, "2026-11-01")
    assert second.digests == first.digests
    for month, path in second.digests.items():
        assert path.read_bytes() == first_bytes[month], "re-running must regenerate identical bytes"


def test_summarize_leaves_live_inbox_untouched(tmp_path):
    summarize = _load_summarize()
    box = _seeded_box(tmp_path)
    before = _five_fingerprints(box)
    summarize.summarize(box.root, "2026-12-01")
    assert _five_fingerprints(box) == before, "summarizing must never modify the five live files"
    assert box.verify(), "the inbox must still verify after summarizing"


def test_summarize_rejects_invalid_date(tmp_path):
    summarize = _load_summarize()
    box = _seeded_box(tmp_path)
    try:
        summarize.summarize(box.root, "2026-13-01")
    except ValueError as exc:
        assert "invalid date" in str(exc)
        return
    raise AssertionError("summarize() should have raised on an invalid --before date")


def test_summarize_rejects_unknown_category(tmp_path):
    summarize = _load_summarize()
    box = _seeded_box(tmp_path)
    try:
        summarize.summarize(box.root, "2026-11-01", category="diary")
    except ValueError as exc:
        assert "unknown category" in str(exc)
        return
    raise AssertionError("summarize() should have raised on an unknown category")


def test_summarize_cli(tmp_path, capsys):
    summarize = _load_summarize()
    box = _seeded_box(tmp_path)
    assert summarize.main(["--root", str(box.root), "--before", "2026-11-01", "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "# Digest — 2026-10" in out
    assert "dry run: no changes written" in out
    assert not (box.root / "digests").exists()
    assert summarize.main(["--root", str(box.root), "--before", "2026-11-01"]) == 0
    out = capsys.readouterr().out
    assert "digest:" in out and "digest-2026-10.md" in out
    assert "summarized: 4 entries into 1 digest" in out
    assert (box.root / "digests" / "digest-2026-10.md").exists()
    assert summarize.main(["--root", str(box.root), "--before", "2026-01-01"]) == 0
    assert "nothing to summarize" in capsys.readouterr().out


def test_summarize_cli_rejects_bad_date(tmp_path, capsys):
    summarize = _load_summarize()
    box = _seeded_box(tmp_path)
    assert summarize.main(["--root", str(box.root), "--before", "not-a-date"]) == 1
    assert "error: invalid date" in capsys.readouterr().err


def test_summarize_doc_documents_usage_and_format():
    doc = (REPO_ROOT / "docs" / "summarize.md").read_text(encoding="utf-8")
    assert "scripts/summarize.py --root" in doc, "the doc must show how to run the script"
    assert "--before" in doc
    assert "--dry-run" in doc
    assert "120" in doc, "the doc must state the condensing limit"
    assert "deterministic" in doc.lower() or "byte-identical" in doc
    assert "digests/digest-YYYY-MM.md" in doc
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    assert "scripts/summarize.py" in readme, "README must point at the summarize script"
    assert "docs/summarize.md" in readme
