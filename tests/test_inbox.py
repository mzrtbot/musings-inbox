import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from musings_inbox.inbox import Inbox  # noqa: E402

NOW = datetime(2026, 10, 23, 9, 30)


def test_add_and_search(tmp_path):
    box = Inbox(tmp_path / "inbox")
    entry = box.add("fact", "The workshop opens at nine.", now=NOW)
    assert entry.entry_id == "20261023-01"
    assert box.search("workshop")[0].startswith("facts.md:")


def test_append_never_glues_lines(tmp_path):
    """Regression test for the trailing-newline rule."""
    box = Inbox(tmp_path / "inbox")
    box.init()
    facts = box.root / "facts.md"
    facts.write_bytes(b"# Facts\n- old entry without trailing newline")
    entry = box.add("fact", "A brand new entry.", now=NOW)
    lines = facts.read_text(encoding="utf-8").splitlines()
    assert lines[-1].endswith("A brand new entry.")
    assert entry.entry_id in lines[-1]
    assert lines[-2].endswith("without trailing newline")


def test_ids_increment_within_a_day(tmp_path):
    box = Inbox(tmp_path / "inbox")
    first = box.add("preference", "Quiet mornings.", now=NOW)
    second = box.add("experience", "Fixed a glued index line by splitting it.", now=NOW)
    assert (first.entry_id, second.entry_id) == ("20261023-01", "20261023-02")


def test_verify_detects_index_mismatch(tmp_path):
    box = Inbox(tmp_path / "inbox")
    box.add("fact", "Something verifiable.", now=NOW)
    assert box.verify()  # passes when index and content agree
    (box.root / "facts.md").write_text("# Facts\n- [20260101-99] forged\n", encoding="utf-8")
    try:
        box.verify()
    except OSError:
        return
    raise AssertionError("verify() should have raised on mismatch")


def test_list_all_and_by_category(tmp_path):
    box = Inbox(tmp_path / "inbox")
    box.add("fact", "The workshop opens at nine.", now=NOW)
    box.add("preference", "Quiet mornings.", now=NOW)
    box.add("experience", "Fixed a glued index line.", now=NOW)
    all_entries = box.list_entries()
    assert [(e.entry_id, e.category) for e in all_entries] == [
        ("20261023-01", "fact"),
        ("20261023-02", "preference"),
        ("20261023-03", "experience"),
    ]
    facts = box.list_entries(category="fact")
    assert len(facts) == 1 and facts[0].text == "The workshop opens at nine."
    assert box.list_entries(category="material") == []


def test_list_by_date_and_chronological_order(tmp_path):
    box = Inbox(tmp_path / "inbox")
    box.add("fact", "First day note.", now=datetime(2026, 10, 22, 9, 0))
    box.add("fact", "Second day note.", now=datetime(2026, 10, 23, 9, 0))
    box.add("preference", "Second day preference.", now=datetime(2026, 10, 23, 8, 0))
    day23 = box.list_entries(on_date="2026-10-23")
    # Chronological, not file order: the 08:00 preference comes first.
    assert [e.entry_id for e in day23] == ["20261023-02", "20261023-01"]
    assert box.list_entries(on_date="2026-10-24") == []
    combined = box.list_entries(category="fact", on_date="2026-10-23")
    assert [e.text for e in combined] == ["Second day note."]


def test_list_rejects_bad_category_and_date(tmp_path):
    box = Inbox(tmp_path / "inbox")
    box.add("fact", "Something listable.", now=NOW)
    for bad_category, bad_date in [("diary", None), (None, "23-10-2026"), (None, "2026-13-01")]:
        try:
            box.list_entries(category=bad_category, on_date=bad_date)
        except ValueError:
            continue
        raise AssertionError(f"should reject {bad_category=} {bad_date=}")


def test_list_cli_prints_entries_and_empty(tmp_path, capsys):
    from musings_inbox.inbox import main

    root = str(tmp_path / "inbox")
    assert main(["--root", root, "list"]) == 0
    assert capsys.readouterr().out.strip() == "no entries"
    box = Inbox(tmp_path / "inbox")
    box.add("fact", "CLI-listed entry.", now=NOW)
    assert main(["--root", root, "list", "--category", "fact"]) == 0
    out = capsys.readouterr().out
    assert "20261023-01 2026-10-23 09:30 [fact] CLI-listed entry." in out


def test_list_pagination_limit_and_offset(tmp_path):
    box = Inbox(tmp_path / "inbox")
    for i, text in enumerate(["First.", "Second.", "Third.", "Fourth.", "Fifth."]):
        box.add("fact", text, now=datetime(2026, 10, 23, 9, i))
    all_ids = [f"20261023-0{n}" for n in range(1, 6)]
    assert [e.entry_id for e in box.list_entries()] == all_ids
    assert [e.entry_id for e in box.list_entries(limit=2)] == all_ids[:2]
    assert [e.entry_id for e in box.list_entries(offset=3)] == all_ids[3:]
    assert [e.entry_id for e in box.list_entries(limit=2, offset=2)] == all_ids[2:4]
    # A page past the end is empty, not an error.
    assert box.list_entries(limit=2, offset=5) == []
    assert box.list_entries(offset=99) == []
    # Limit larger than the inbox returns everything.
    assert [e.entry_id for e in box.list_entries(limit=99)] == all_ids
    # Pagination applies after filtering and sorting: the second page of
    # one category is a stable slice of that category's chronological list.
    assert [e.entry_id for e in box.list_entries(category="fact", limit=2, offset=1)] == all_ids[1:3]
    box.add("preference", "Other category.", now=datetime(2026, 10, 23, 9, 30))
    assert [e.entry_id for e in box.list_entries(limit=2, offset=4)] == ["20261023-05", "20261023-06"]


def test_list_pagination_rejects_bad_values(tmp_path):
    box = Inbox(tmp_path / "inbox")
    box.add("fact", "Something listable.", now=NOW)
    for bad_limit, bad_offset in [(0, 0), (-1, 0), (2.5, 0), ("2", 0), (None, -1),
                                  (None, 1.5), (None, "1"), (None, True), (False, 0)]:
        try:
            box.list_entries(limit=bad_limit, offset=bad_offset)
        except ValueError:
            continue
        raise AssertionError(f"should reject {bad_limit=} {bad_offset=}")


def test_list_cli_pagination_footer_and_errors(tmp_path, capsys):
    from musings_inbox.inbox import main

    root = str(tmp_path / "inbox")
    box = Inbox(tmp_path / "inbox")
    for i, text in enumerate(["First.", "Second.", "Third."]):
        box.add("fact", text, now=datetime(2026, 10, 23, 9, i))
    assert main(["--root", root, "list", "--limit", "2"]) == 0
    out = capsys.readouterr().out
    assert "20261023-01" in out and "20261023-02" in out
    assert "20261023-03" not in out
    assert "showing 2 of 3 (offset 0, limit 2)" in out
    assert main(["--root", root, "list", "--limit", "2", "--offset", "2"]) == 0
    out = capsys.readouterr().out
    assert "20261023-03" in out and "20261023-01" not in out
    assert "showing 1 of 3 (offset 2, limit 2)" in out
    assert main(["--root", root, "list", "--offset", "3"]) == 0
    out = capsys.readouterr().out
    assert "no entries" in out
    assert "showing 0 of 3 (offset 3)" in out
    # A page beyond the end combined with a filter reports the filtered total.
    assert main(["--root", root, "list", "--limit", "1", "--offset", "5",
                 "--category", "material"]) == 0
    out = capsys.readouterr().out
    assert "showing 0 of 0 (offset 5, limit 1)" in out
    # Bad pagination values fail with an error, exit code 1.
    assert main(["--root", root, "list", "--limit", "0"]) == 1
    assert "invalid limit" in capsys.readouterr().err
    assert main(["--root", root, "list", "--offset", "-1"]) == 1
    assert "invalid offset" in capsys.readouterr().err
    # Without pagination flags the output is unchanged (no footer line).
    assert main(["--root", root, "list"]) == 0
    out = capsys.readouterr().out
    assert "showing" not in out


def test_stats_counts_earliest_latest_and_total_chars(tmp_path):
    box = Inbox(tmp_path / "inbox")
    box.add("fact", "First day note.", now=datetime(2026, 10, 22, 9, 0))
    box.add("fact", "Second day note.", now=datetime(2026, 10, 23, 9, 0))
    box.add("preference", "Second day preference.", now=datetime(2026, 10, 23, 8, 0))
    stats = box.stats()
    assert stats.total == 3
    assert stats.by_category == {"fact": 2, "preference": 1, "experience": 0, "material": 0}
    # Chronological: the 08:00 preference is earliest, the 09:00 fact latest.
    assert stats.earliest.entry_id == "20261022-01"
    assert stats.latest.entry_id == "20261023-01"
    assert stats.total_chars == 15 + 16 + 22


def test_stats_empty_inbox(tmp_path):
    stats = Inbox(tmp_path / "inbox").stats()
    assert stats.total == 0
    assert stats.by_category == {"fact": 0, "preference": 0, "experience": 0, "material": 0}
    assert stats.earliest is None and stats.latest is None
    assert stats.total_chars == 0


def test_stats_cli_prints_summary_and_empty(tmp_path, capsys):
    from musings_inbox.inbox import main

    root = str(tmp_path / "inbox")
    assert main(["--root", root, "stats"]) == 0
    out = capsys.readouterr().out
    assert "total: 0" in out
    assert "earliest: none" in out and "latest: none" in out
    assert "total characters: 0" in out
    box = Inbox(tmp_path / "inbox")
    box.add("fact", "CLI-counted entry.", now=NOW)
    assert main(["--root", root, "stats"]) == 0
    out = capsys.readouterr().out
    assert "total: 1" in out and "fact: 1" in out and "preference: 0" in out
    assert "earliest: 20261023-01 2026-10-23 09:30 [fact] CLI-counted entry." in out
    assert "latest: 20261023-01 2026-10-23 09:30 [fact] CLI-counted entry." in out
    assert "total characters: 18" in out


def test_stats_since_until_filters_and_month_counts(tmp_path):
    box = Inbox(tmp_path / "inbox")
    box.add("fact", "First day note.", now=datetime(2026, 10, 22, 9, 0))
    box.add("fact", "Second day note.", now=datetime(2026, 10, 23, 9, 0))
    box.add("preference", "Second day preference.", now=datetime(2026, 10, 23, 8, 0))
    box.add("material", "November note here.", now=datetime(2026, 11, 5, 10, 0))
    stats = box.stats()
    assert stats.total == 4
    assert stats.by_month == {"2026-10": 3, "2026-11": 1}
    assert stats.earliest.entry_id == "20261022-01"
    assert stats.latest.entry_id == "20261105-01"
    assert stats.total_chars == 15 + 16 + 22 + 19
    # --since keeps the boundary day; the 08:00 preference is earliest in range.
    ranged = box.stats(since="2026-10-23")
    assert ranged.total == 3
    assert ranged.by_month == {"2026-10": 2, "2026-11": 1}
    assert ranged.earliest.entry_id == "20261023-02"
    assert ranged.latest.entry_id == "20261105-01"
    assert ranged.total_chars == 16 + 22 + 19
    # --until keeps its boundary day too.
    ranged = box.stats(until="2026-10-23")
    assert ranged.total == 3
    assert ranged.by_month == {"2026-10": 3}
    assert ranged.earliest.entry_id == "20261022-01"
    assert ranged.latest.entry_id == "20261023-01"
    assert ranged.total_chars == 15 + 16 + 22
    # Both bounds on one day: that day only.
    ranged = box.stats(since="2026-10-23", until="2026-10-23")
    assert ranged.total == 2
    assert ranged.by_month == {"2026-10": 2}
    assert ranged.by_category == {"fact": 1, "preference": 1, "experience": 0, "material": 0}
    # A range with no entries reports zeros, not an error.
    ranged = box.stats(since="2027-01-01")
    assert ranged.total == 0
    assert ranged.by_month == {}
    assert ranged.by_category == {"fact": 0, "preference": 0, "experience": 0, "material": 0}
    assert ranged.earliest is None and ranged.latest is None
    assert ranged.total_chars == 0


def test_stats_range_validation(tmp_path):
    box = Inbox(tmp_path / "inbox")
    box.add("fact", "First day note.", now=datetime(2026, 10, 22, 9, 0))
    for bad in ("2026-13-01", "2026-10-32", "22-10-2026", "not-a-date"):
        try:
            box.stats(since=bad)
        except ValueError:
            pass
        else:
            raise AssertionError(f"stats(since={bad!r}) should raise ValueError")
        try:
            box.stats(until=bad)
        except ValueError:
            pass
        else:
            raise AssertionError(f"stats(until={bad!r}) should raise ValueError")
    try:
        box.stats(since="2026-10-23", until="2026-10-22")
    except ValueError as exc:
        assert "after" in str(exc)
    else:
        raise AssertionError("stats(since > until) should raise ValueError")


def test_stats_cli_since_until_and_months(tmp_path, capsys):
    from musings_inbox.inbox import main

    box = Inbox(tmp_path / "inbox")
    box.add("fact", "First day note.", now=datetime(2026, 10, 22, 9, 0))
    box.add("fact", "Second day note.", now=datetime(2026, 10, 23, 9, 0))
    box.add("material", "November note here.", now=datetime(2026, 11, 5, 10, 0))
    root = str(tmp_path / "inbox")
    assert main(["--root", root, "stats"]) == 0
    out = capsys.readouterr().out
    assert "total: 3" in out
    assert "per month:\n  2026-10: 2\n  2026-11: 1" in out
    assert "range:" not in out
    assert main(["--root", root, "stats", "--since", "2026-10-23", "--until", "2026-10-23"]) == 0
    out = capsys.readouterr().out
    assert "range: 2026-10-23 to 2026-10-23" in out
    assert "total: 1" in out
    assert "per month:\n  2026-10: 1" in out
    assert "earliest: 20261023-01 2026-10-23 09:00 [fact] Second day note." in out
    assert main(["--root", root, "stats", "--since", "2026-11-01"]) == 0
    out = capsys.readouterr().out
    assert "range: from 2026-11-01" in out
    assert "total: 1" in out and "per month:\n  2026-11: 1" in out
    assert main(["--root", root, "stats", "--until", "2026-10-22"]) == 0
    out = capsys.readouterr().out
    assert "range: until 2026-10-22" in out
    assert "total: 1" in out and "per month:\n  2026-10: 1" in out
    # An invalid range exits 1 with an error, like the other commands.
    assert main(["--root", root, "stats", "--since", "2026-11-06", "--until", "2026-11-05"]) == 1
    err = capsys.readouterr().err
    assert "error: invalid date range" in err


def test_stats_cli_empty_inbox_shows_no_months(tmp_path, capsys):
    from musings_inbox.inbox import main

    root = str(tmp_path / "inbox")
    assert main(["--root", root, "stats"]) == 0
    out = capsys.readouterr().out
    assert "total: 0" in out
    assert "per month: none" in out


def test_export_markdown_chronological_and_filtered(tmp_path):
    box = Inbox(tmp_path / "inbox")
    box.add("fact", "First day note.", now=datetime(2026, 10, 22, 9, 0))
    box.add("fact", "Second day note.", now=datetime(2026, 10, 23, 9, 0))
    box.add("preference", "Second day preference.", now=datetime(2026, 10, 23, 8, 0))
    doc = box.export()
    assert doc.startswith("# Export\n\ntotal: 3\n")
    # Chronological, not file order: the 08:00 preference comes first.
    lines = [ln for ln in doc.splitlines() if ln.startswith("- [")]
    assert lines == [
        "- [20261022-01] 2026-10-22 09:00 [fact] First day note.",
        "- [20261023-02] 2026-10-23 08:00 [preference] Second day preference.",
        "- [20261023-01] 2026-10-23 09:00 [fact] Second day note.",
    ]
    day23 = box.export(category="fact", on_date="2026-10-23")
    assert "total: 1" in day23 and "Second day note." in day23
    assert "First day note." not in day23


def test_export_json_parses_and_is_one_array(tmp_path):
    import json

    box = Inbox(tmp_path / "inbox")
    box.add("fact", "The workshop opens at nine.", now=NOW)
    box.add("preference", "Quiet mornings.", now=NOW)
    payload = json.loads(box.export(format="json"))
    assert payload == [
        {"entry_id": "20261023-01", "category": "fact",
         "text": "The workshop opens at nine.", "timestamp": "2026-10-23 09:30"},
        {"entry_id": "20261023-02", "category": "preference",
         "text": "Quiet mornings.", "timestamp": "2026-10-23 09:30"},
    ]


def test_export_empty_inbox_and_bad_args(tmp_path):
    box = Inbox(tmp_path / "inbox")
    assert box.export() == "# Export\n\ntotal: 0\n\nno entries\n"
    assert box.export(format="json") == "[]\n"
    for kwargs in [dict(format="yaml"), dict(category="diary"), dict(on_date="23-10-2026")]:
        try:
            box.export(**kwargs)
        except ValueError:
            continue
        raise AssertionError(f"should reject {kwargs}")


def test_export_html_offline_toc_anchors_and_escaping(tmp_path):
    box = Inbox(tmp_path / "inbox")
    box.add("fact", "First day note.", now=datetime(2026, 10, 22, 9, 0))
    box.add("preference", "Second day preference.", now=datetime(2026, 10, 23, 8, 0))
    box.add("fact", '<script>alert(1)</script> & "quotes"', now=datetime(2026, 10, 23, 9, 0))
    doc = box.export(format="html")
    assert doc.startswith("<!DOCTYPE html>\n")
    assert doc.rstrip().endswith("</html>")
    assert "total: 3" in doc
    # Fully offline: no scripts, no external resources or links.
    assert "<script" not in doc
    assert "http://" not in doc and "https://" not in doc
    assert "<style>" in doc
    # Contents list links to one section per category, with counts.
    assert '<a href="#category-fact">fact (2)</a>' in doc
    assert '<a href="#category-preference">preference (1)</a>' in doc
    assert '<section id="category-fact">' in doc
    assert '<section id="category-preference">' in doc
    assert '<section id="category-experience">' not in doc
    # Entries keep their IDs and chronological order inside their section.
    assert '<li id="entry-20261022-01">' in doc
    assert doc.index("First day note.") < doc.index("&lt;script&gt;alert(1)&lt;/script&gt;")
    # Entry text is escaped, never emitted raw.
    assert "<script>alert(1)</script>" not in doc
    assert "&lt;script&gt;alert(1)&lt;/script&gt; &amp; &quot;quotes&quot;" in doc
    # Filters apply to HTML too.
    day23 = box.export(format="html", category="fact", on_date="2026-10-23")
    assert "total: 1" in day23 and "Second day preference." not in day23
    assert "category-preference" not in day23


def test_export_html_empty_inbox(tmp_path):
    box = Inbox(tmp_path / "inbox")
    doc = box.export(format="html")
    assert doc.startswith("<!DOCTYPE html>\n")
    assert "total: 0" in doc
    assert "<p>no entries</p>" in doc
    assert "<section" not in doc
    assert "<script" not in doc


def test_export_csv_header_quoting_order_and_filters(tmp_path):
    import csv
    import io

    box = Inbox(tmp_path / "inbox")
    box.add("fact", "First day note.", now=datetime(2026, 10, 22, 9, 0))
    box.add("fact", 'Tea, "green", at nine.', now=datetime(2026, 10, 23, 9, 0))
    box.add("preference", "Second day preference.", now=datetime(2026, 10, 23, 8, 0))
    doc = box.export(format="csv")
    assert doc.startswith("entry_id,category,timestamp,text\n")
    # Commas and quotes in entry text are quoted per RFC 4180.
    assert '"Tea, ""green"", at nine."' in doc
    reader = csv.DictReader(io.StringIO(doc))
    assert reader.fieldnames == ["entry_id", "category", "timestamp", "text"]
    rows = list(reader)
    # Chronological, not file order: the 08:00 preference comes second.
    assert rows == [
        {"entry_id": "20261022-01", "category": "fact",
         "timestamp": "2026-10-22 09:00", "text": "First day note."},
        {"entry_id": "20261023-02", "category": "preference",
         "timestamp": "2026-10-23 08:00", "text": "Second day preference."},
        {"entry_id": "20261023-01", "category": "fact",
         "timestamp": "2026-10-23 09:00", "text": 'Tea, "green", at nine.'},
    ]
    day23 = list(csv.DictReader(io.StringIO(
        box.export(format="csv", category="fact", on_date="2026-10-23"))))
    assert day23 == [
        {"entry_id": "20261023-01", "category": "fact",
         "timestamp": "2026-10-23 09:00", "text": 'Tea, "green", at nine.'},
    ]


def test_export_csv_empty_inbox_and_cli(tmp_path, capsys):
    import csv
    import io

    from musings_inbox.inbox import main

    box = Inbox(tmp_path / "inbox")
    assert box.export(format="csv") == "entry_id,category,timestamp,text\n"
    root = str(tmp_path / "inbox")
    box.add("fact", "CLI-exported entry.", now=NOW)
    assert main(["--root", root, "export", "--format", "csv"]) == 0
    rows = list(csv.DictReader(io.StringIO(capsys.readouterr().out)))
    assert rows == [
        {"entry_id": "20261023-01", "category": "fact",
         "timestamp": "2026-10-23 09:30", "text": "CLI-exported entry."},
    ]
    csv_file = tmp_path / "export.csv"
    assert main(["--root", root, "export", "--format", "csv",
                 "--output", str(csv_file)]) == 0
    assert "exported:" in capsys.readouterr().out
    assert csv_file.read_text(encoding="utf-8").startswith(
        "entry_id,category,timestamp,text\n")


def test_export_cli_stdout_and_output_file(tmp_path, capsys):
    import json

    from musings_inbox.inbox import main

    root = str(tmp_path / "inbox")
    box = Inbox(tmp_path / "inbox")
    box.add("fact", "CLI-exported entry.", now=NOW)
    assert main(["--root", root, "export", "--format", "json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload[0]["text"] == "CLI-exported entry."
    out_file = tmp_path / "nested" / "export.md"
    assert main(["--root", root, "export", "--output", str(out_file)]) == 0
    assert "exported:" in capsys.readouterr().out
    assert out_file.read_text(encoding="utf-8").startswith("# Export\n\ntotal: 1\n")
    assert "CLI-exported entry." in out_file.read_text(encoding="utf-8")
    html_file = tmp_path / "export.html"
    assert main(["--root", root, "export", "--format", "html", "--output", str(html_file)]) == 0
    assert "exported:" in capsys.readouterr().out
    html_doc = html_file.read_text(encoding="utf-8")
    assert html_doc.startswith("<!DOCTYPE html>\n")
    assert "CLI-exported entry." in html_doc
    assert main(["--root", root, "export", "--format", "html"]) == 0
    assert capsys.readouterr().out.startswith("<!DOCTYPE html>\n")


def test_rejects_empty_and_unknown(tmp_path):
    box = Inbox(tmp_path / "inbox")
    for bad in [("fact", "  "), ("diary", "hello")]:
        try:
            box.add(bad[0], bad[1], now=NOW)
        except ValueError:
            continue
        raise AssertionError(f"should reject {bad}")


def test_root_rejects_symlink(tmp_path):
    real = tmp_path / "real"
    real.mkdir()
    link = tmp_path / "link"
    link.symlink_to(real, target_is_directory=True)
    try:
        Inbox(link)
    except ValueError:
        return
    raise AssertionError("Inbox should reject a symlinked root")


def test_root_rejects_symlink_in_parent_prefix(tmp_path):
    real = tmp_path / "real"
    (real / "sub").mkdir(parents=True)
    link = tmp_path / "link"
    link.symlink_to(real, target_is_directory=True)
    try:
        Inbox(link / "sub")
    except ValueError:
        return
    raise AssertionError("Inbox should reject a symlink in the root's parent prefix")


def test_root_rejects_relative_escape(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    for bad in ["../outside", "a/../../outside", "../../x"]:
        try:
            Inbox(bad)
        except ValueError:
            continue
        raise AssertionError(f"Inbox should reject escaping relative root {bad!r}")


def test_root_accepts_absolute_and_nested_relative(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    box = Inbox(tmp_path / "abs-inbox")
    entry = box.add("fact", "Absolute roots are the caller's explicit choice.", now=NOW)
    assert entry.entry_id == "20261023-01"
    box2 = Inbox("nested/rel-inbox")
    box2.init()
    assert (tmp_path / "nested" / "rel-inbox" / "facts.md").exists()


def test_file_whitelist_rejects_unknown_names(tmp_path):
    box = Inbox(tmp_path / "inbox")
    for bad in ["evil.md", "../outside.md", "facts.md ", "FACTS.MD"]:
        try:
            box._file(bad)
        except ValueError:
            continue
        raise AssertionError(f"_file should reject {bad!r}")


def test_guarded_files_stay_inside_root(tmp_path):
    box = Inbox(tmp_path / "inbox")
    box.add("fact", "Guarded write.", now=NOW)
    for name in ("facts.md", "preferences.md", "experience.md", "materials.md", "index.md"):
        resolved = box._file(name).resolve()
        resolved.relative_to(box._root_abs)  # raises if outside


def test_symlinked_entry_file_is_refused(tmp_path):
    box = Inbox(tmp_path / "inbox")
    box.init()
    facts = box.root / "facts.md"
    facts.unlink()
    outside = tmp_path / "outside.txt"
    outside.write_text("redirected\n", encoding="utf-8")
    facts.symlink_to(outside)
    try:
        box.add("fact", "Should never land outside.", now=NOW)
    except OSError:
        pass
    else:
        raise AssertionError("add() should refuse a symlinked facts.md")
    try:
        box.verify()
    except OSError:
        return
    raise AssertionError("verify() should refuse a symlinked facts.md")


def test_cli_rejects_escaping_root(tmp_path, monkeypatch, capsys):
    from musings_inbox.inbox import main

    monkeypatch.chdir(tmp_path)
    assert main(["--root", "../escape", "init"]) == 1
    assert "escapes the working directory" in capsys.readouterr().err
    assert not (tmp_path.parent / "escape").exists()


def test_parse_tags_english_chinese_and_punctuation():
    from musings_inbox.inbox import parse_tags

    assert parse_tags("Morning walk #routine #quiet") == ["routine", "quiet"]
    assert parse_tags("一杯茶 #灵感 随后写作") == ["灵感"]
    assert parse_tags("#Trip notes, packed!") == ["trip"]
    assert parse_tags("#tag #TAG #Tag") == ["tag"]  # deduplicated, lowercased
    assert parse_tags("no tags here") == []
    assert parse_tags("# ") == []  # bare hash with no word after it
    assert parse_tags("a#b glued") == []  # glued to a word is not a tag


def test_list_entries_tag_filter(tmp_path):
    box = Inbox(tmp_path / "inbox")
    box.add("fact", "The workshop opens at nine. #routine", now=NOW)
    box.add("preference", "Quiet mornings. #Routine", now=NOW)
    box.add("experience", "No tags on this one.", now=NOW)
    tagged = box.list_entries(tag="routine")
    assert [e.entry_id for e in tagged] == ["20261023-01", "20261023-02"]
    assert all(e.tags == ["routine"] for e in tagged)
    assert [e.entry_id for e in box.list_entries(tag="#ROUTINE")] == ["20261023-01", "20261023-02"]
    assert box.list_entries(tag="missing") == []
    # tag composes with the other filters
    assert [e.entry_id for e in box.list_entries(category="fact", tag="routine")] == ["20261023-01"]
    assert box.list_entries(category="preference", tag="routine", on_date="2026-10-24") == []
    untagged = box.list_entries()
    assert untagged[2].tags == []


def test_search_tag_filter(tmp_path, capsys):
    from musings_inbox.inbox import main

    box = Inbox(tmp_path / "inbox")
    box.add("fact", "The workshop opens at nine. #routine", now=NOW)
    box.add("preference", "The workshop cat naps. No tag.", now=NOW)
    # library: tag narrows, non-entry lines never match with a tag given
    assert len(box.search("workshop")) == 2
    hits = box.search("workshop", tag="routine")
    assert len(hits) == 1 and "opens at nine" in hits[0]
    assert box.search("workshop", tag="missing") == []
    assert box.search("opens", tag="#ROUTINE") == box.search("opens", tag="routine")
    # CLI
    root = str(tmp_path / "inbox")
    assert main(["--root", root, "search", "workshop", "--tag", "routine"]) == 0
    out = capsys.readouterr().out
    assert "opens at nine" in out and "cat naps" not in out
    assert main(["--root", root, "search", "workshop", "--tag", "missing"]) == 0
    assert capsys.readouterr().out.strip() == "no matches"


def test_search_since_and_category_filters(tmp_path):
    box = Inbox(tmp_path / "inbox")
    box.add("fact", "The workshop opens at nine.", now=datetime(2026, 10, 22, 9, 0))
    box.add("fact", "The workshop kettle whistles. #routine", now=datetime(2026, 10, 23, 9, 0))
    box.add("preference", "The Workshop cat naps by the stove.", now=datetime(2026, 10, 23, 8, 0))
    box.add("experience", "The workshop roof leaked in the rain.", now=datetime(2026, 10, 24, 9, 0))
    assert len(box.search("workshop")) == 4
    # --since is inclusive: the boundary day itself is kept.
    since23 = box.search("workshop", since="2026-10-23")
    assert len(since23) == 3
    for entry_id in ("20261023-01", "20261023-02", "20261024-01"):
        assert any(entry_id in ln for ln in since23)
    assert box.search("workshop", since="2026-10-25") == []
    # --category restricts to one file.
    facts = box.search("workshop", category="fact")
    assert len(facts) == 2 and all(ln.startswith("facts.md:") for ln in facts)
    assert box.search("workshop", category="material") == []
    # filters compose: category + since + tag together.
    assert len(box.search("workshop", category="fact", since="2026-10-23")) == 1
    assert box.search("workshop", category="fact", since="2026-10-24") == []
    assert len(box.search("workshop", since="2026-10-23", tag="routine")) == 1
    assert box.search("workshop", category="preference", tag="routine") == []
    # a filtered search never returns a hand-written header or note line.
    (box.root / "facts.md").write_text(
        "# Workshop notes\n- [20261022-01] 2026-10-22 09:00 — The workshop opens at nine.\n"
        "- [20261023-01] 2026-10-23 09:00 — The workshop kettle whistles. #routine\n"
        "workshop scribbled in the margin\n",
        encoding="utf-8",
    )
    assert len(box.search("workshop", category="fact")) == 2


def test_search_until_pairs_with_since(tmp_path):
    box = Inbox(tmp_path / "inbox")
    box.add("fact", "The workshop opens at nine.", now=datetime(2026, 10, 22, 9, 0))
    box.add("fact", "The workshop kettle whistles. #routine", now=datetime(2026, 10, 23, 9, 0))
    box.add("preference", "The Workshop cat naps by the stove.", now=datetime(2026, 10, 23, 8, 0))
    box.add("experience", "The workshop roof leaked in the rain.", now=datetime(2026, 10, 24, 9, 0))
    # --until is inclusive: the boundary day itself is kept.
    until23 = box.search("workshop", until="2026-10-23")
    assert len(until23) == 3
    for entry_id in ("20261022-01", "20261023-01", "20261023-02"):
        assert any(entry_id in ln for ln in until23)
    assert box.search("workshop", until="2026-10-21") == []
    # since + until form a closed range; both boundary days are kept.
    window = box.search("workshop", since="2026-10-23", until="2026-10-23")
    assert len(window) == 2
    assert box.search("workshop", since="2026-10-23", until="2026-10-24") == box.search("workshop", since="2026-10-23")
    # an inverted range is an error, not an empty result.
    try:
        box.search("workshop", since="2026-10-24", until="2026-10-23")
    except ValueError:
        pass
    else:
        raise AssertionError("search(since > until) should raise ValueError")
    # until composes with the other filters.
    assert len(box.search("workshop", until="2026-10-23", category="fact")) == 2
    assert len(box.search("workshop", until="2026-10-22", category="fact")) == 1
    assert len(box.search("workshop", until="2026-10-23", tag="routine")) == 1
    assert len(box.search("workshop", until="2026-10-24", regex=True)) == 4


def test_search_rejects_bad_category_and_since(tmp_path):
    box = Inbox(tmp_path / "inbox")
    box.add("fact", "Something searchable.", now=NOW)
    for kwargs in [dict(category="diary"), dict(since="23-10-2026"),
                   dict(since="2026-13-01"), dict(since="2026-10-32"),
                   dict(until="23-10-2026"), dict(until="2026-02-30"),
                   dict(since="2026-10-24", until="2026-10-23")]:
        try:
            box.search("searchable", **kwargs)
        except ValueError:
            continue
        raise AssertionError(f"should reject {kwargs}")


def test_search_cli_since_and_category_filters(tmp_path, capsys):
    from musings_inbox.inbox import main

    root = str(tmp_path / "inbox")
    box = Inbox(tmp_path / "inbox")
    box.add("fact", "The workshop opens at nine.", now=datetime(2026, 10, 22, 9, 0))
    box.add("preference", "The workshop cat naps.", now=datetime(2026, 10, 23, 8, 0))
    assert main(["--root", root, "search", "workshop", "--since", "2026-10-23"]) == 0
    out = capsys.readouterr().out
    assert "cat naps" in out and "opens at nine" not in out
    assert main(["--root", root, "search", "workshop", "--category", "fact"]) == 0
    out = capsys.readouterr().out
    assert "opens at nine" in out and "cat naps" not in out
    assert main(["--root", root, "search", "workshop", "--since", "2026-10-24"]) == 0
    assert capsys.readouterr().out.strip() == "no matches"
    assert main(["--root", root, "search", "workshop", "--until", "2026-10-22"]) == 0
    out = capsys.readouterr().out
    assert "opens at nine" in out and "cat naps" not in out
    assert main(["--root", root, "search", "workshop", "--since", "2026-10-22",
                 "--until", "2026-10-22"]) == 0
    out = capsys.readouterr().out
    assert "opens at nine" in out and "cat naps" not in out
    assert main(["--root", root, "search", "workshop", "--since", "bad-date"]) == 1
    assert "invalid date" in capsys.readouterr().err
    assert main(["--root", root, "search", "workshop", "--until", "bad-date"]) == 1
    assert "invalid date" in capsys.readouterr().err
    assert main(["--root", root, "search", "workshop", "--since", "2026-10-23",
                 "--until", "2026-10-22"]) == 1
    assert "invalid date range" in capsys.readouterr().err


def test_search_regex(tmp_path):
    box = Inbox(tmp_path / "inbox")
    box.add("fact", "The Workshop opens at nine.", now=datetime(2026, 10, 22, 9, 0))
    box.add("fact", "The workshop kettle whistles twice. #routine", now=datetime(2026, 10, 23, 9, 0))
    box.add("preference", "The Workshop cat naps by the stove.", now=datetime(2026, 10, 23, 8, 0))
    box.add("experience", "The workshop roof leaked in the rain.", now=datetime(2026, 10, 24, 9, 0))
    # alternation and word matching across entries
    hits = box.search(r"opens|whistles", regex=True)
    assert len(hits) == 2
    assert any("opens at nine" in ln for ln in hits)
    assert any("kettle whistles" in ln for ln in hits)
    # a regex is matched against the whole line, so anchors work too
    assert len(box.search(r"— The workshop.*rain\.$", regex=True)) == 1
    assert box.search(r"^The workshop", regex=True) == []
    # regex is case-insensitive by default, like plain search
    assert len(box.search(r"WORKSHOP", regex=True)) == 4
    assert len(box.search(r"WORKSHOP", regex=True, case_sensitive=True)) == 0
    assert len(box.search(r"Workshop (opens|cat)", regex=True, case_sensitive=True)) == 2
    # a plain query containing regex syntax stays literal unless --regex
    assert box.search(r"opens|whistles") == []
    # regex composes with the other filters
    assert len(box.search(r"workshop", regex=True, category="fact")) == 2
    assert len(box.search(r"workshop", regex=True, since="2026-10-23")) == 3
    assert len(box.search(r"workshop", regex=True, tag="routine")) == 1
    assert len(box.search(r"workshop", regex=True, category="fact", since="2026-10-24")) == 0


def test_search_case_sensitive(tmp_path):
    box = Inbox(tmp_path / "inbox")
    box.add("fact", "The Workshop opens at nine.", now=NOW)
    box.add("fact", "the workshop kettle whistles.", now=NOW)
    # default: case-insensitive, both entries match either casing
    assert len(box.search("workshop")) == 2
    assert len(box.search("WORKSHOP")) == 2
    # case-sensitive: only the entry with the exact casing matches
    assert len(box.search("Workshop", case_sensitive=True)) == 1
    assert any("opens at nine" in ln for ln in box.search("Workshop", case_sensitive=True))
    assert len(box.search("workshop", case_sensitive=True)) == 1
    assert any("kettle whistles" in ln for ln in box.search("workshop", case_sensitive=True))
    assert box.search("WORKSHOP", case_sensitive=True) == []
    # case-sensitivity composes with the other filters
    assert len(box.search("Workshop", case_sensitive=True, category="fact")) == 1
    assert len(box.search("Workshop", case_sensitive=True, since="2026-10-24")) == 0


def test_search_regex_rejects_invalid_pattern(tmp_path):
    box = Inbox(tmp_path / "inbox")
    box.add("fact", "Something searchable.", now=NOW)
    for pattern in ["(", "[a-", "a{2,1}", "(?P<", "\\"]:
        try:
            box.search(pattern, regex=True)
        except ValueError as exc:
            assert "invalid regular expression" in str(exc)
            assert pattern in str(exc)
            continue
        raise AssertionError(f"should reject invalid regex {pattern!r}")


def test_search_cli_regex_and_case_sensitive(tmp_path, capsys):
    from musings_inbox.inbox import main

    root = str(tmp_path / "inbox")
    box = Inbox(tmp_path / "inbox")
    box.add("fact", "The Workshop opens at nine.", now=NOW)
    box.add("fact", "the workshop kettle whistles.", now=NOW)
    assert main(["--root", root, "search", r"opens|whistles", "--regex"]) == 0
    out = capsys.readouterr().out
    assert "opens at nine" in out and "kettle whistles" in out
    assert main(["--root", root, "search", "Workshop", "--case-sensitive"]) == 0
    out = capsys.readouterr().out
    assert "opens at nine" in out and "kettle whistles" not in out
    assert main(["--root", root, "search", r"WORKSHOP", "--regex", "--case-sensitive"]) == 0
    assert capsys.readouterr().out.strip() == "no matches"
    assert main(["--root", root, "search", "(", "--regex"]) == 1
    err = capsys.readouterr().err
    assert "invalid regular expression" in err


def test_list_cli_tag_filter(tmp_path, capsys):
    from musings_inbox.inbox import main

    root = str(tmp_path / "inbox")
    box = Inbox(tmp_path / "inbox")
    box.add("fact", "Tagged entry. #trip", now=NOW)
    box.add("fact", "Untagged entry.", now=NOW)
    assert main(["--root", root, "list", "--tag", "trip"]) == 0
    out = capsys.readouterr().out
    assert "Tagged entry." in out and "Untagged entry." not in out


REPO_ROOT = Path(__file__).resolve().parents[1]


def _read_shipped(path: Path) -> str:
    # Every shipped template/doc must honor the trailing-newline discipline
    # the protocol itself teaches, so read bytes and check the tail.
    data = path.read_bytes()
    assert data.endswith(b"\n"), f"{path} must end with a newline"
    return data.decode("utf-8")


def test_zh_template_pack_is_complete():
    zh = REPO_ROOT / "templates" / "zh"
    expected = {"facts.md", "preferences.md", "experience.md", "materials.md",
                "index.md", "README.md"}
    assert {p.name for p in zh.glob("*.md")} == expected
    headers = {"facts.md": "# 事实", "preferences.md": "# 偏好",
               "experience.md": "# 经验", "materials.md": "# 素材",
               "index.md": "# 索引"}
    for name, header in headers.items():
        text = _read_shipped(zh / name)
        assert text.startswith(header), f"{name} must start with {header}"
    index_text = _read_shipped(zh / "index.md")
    assert "| 编号 | 时间 | 类别 | 摘要 |" in index_text
    readme = _read_shipped(zh / "README.md")
    assert "docs/protocol.md" in readme


def test_zh_templates_carry_no_fictional_entries():
    # Templates ship guidance only; a "- [ID]" entry line must not appear.
    import re as _re

    zh = REPO_ROOT / "templates" / "zh"
    for name in ("facts.md", "preferences.md", "experience.md", "materials.md"):
        text = _read_shipped(zh / name)
        assert not _re.search(r"^-\s\[\d{8}-\d+\]", text, _re.M), \
            f"{name} must not contain an entry line"


def test_en_template_pack_is_complete():
    en = REPO_ROOT / "templates" / "en"
    expected = {"facts.md", "preferences.md", "experience.md", "materials.md",
                "index.md", "README.md"}
    assert {p.name for p in en.glob("*.md")} == expected
    headers = {"facts.md": "# Facts", "preferences.md": "# Preferences",
               "experience.md": "# Experience", "materials.md": "# Materials",
               "index.md": "# Index"}
    for name, header in headers.items():
        text = _read_shipped(en / name)
        assert text.startswith(header), f"{name} must start with {header}"
    index_text = _read_shipped(en / "index.md")
    assert "| ID | Time | Category | Summary |" in index_text
    readme = _read_shipped(en / "README.md")
    assert "docs/protocol.md" in readme
    assert "templates/en/" in readme
    assert "real clock" in readme
    assert "fictional" in readme
    for name in expected - {"README.md"}:
        assert name in readme, f"README should list {name}"


def test_en_templates_carry_no_entries():
    # Templates ship guidance only; a "- [ID]" entry line must not appear.
    import re as _re

    en = REPO_ROOT / "templates" / "en"
    for name in ("facts.md", "preferences.md", "experience.md", "materials.md"):
        text = _read_shipped(en / name)
        assert not _re.search(r"^-\s\[\d{8}-\d+\]", text, _re.M), \
            f"{name} must not contain an entry line"


def test_en_templates_are_drop_in_usable(tmp_path):
    import shutil

    en = REPO_ROOT / "templates" / "en"
    root = tmp_path / "inbox"
    root.mkdir()
    for name in ("facts.md", "preferences.md", "experience.md",
                 "materials.md", "index.md"):
        shutil.copyfile(en / name, root / name)
    box = Inbox(root)
    assert box.verify()
    entry = box.add("fact", "The workshop opens at nine. #routine", now=NOW)
    assert entry.entry_id == "20261023-01"
    assert box.verify()
    assert [e.entry_id for e in box.list_entries()] == ["20261023-01"]
    assert box.search("workshop")[0].startswith("facts.md:")


def test_protocol_doc_covers_the_protocol():
    doc = _read_shipped(REPO_ROOT / "docs" / "protocol.md")
    for phrase in [
        "Musings", "随想",
        "- [YYYYMMDD-NN] YYYY-MM-DD HH:MM",  # entry line format
        "| YYYYMMDD-NN |",                    # index row format
        "real clock",                         # time discipline
        "read-back",                          # verification discipline
        "whitelist",                          # security model
        "#tags",                              # tag syntax
        "--since",                            # search date filter
        "--category",                         # search category filter
        "backup",                             # timestamped backups
        "restore",                            # restore with integrity checks
        "SKILL.md",                           # relation to the short edition
    ]:
        assert phrase in doc, f"protocol.md should document {phrase!r}"


def _pyproject_version():
    import re

    text = (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    m = re.search(r'^version\s*=\s*"([^"]+)"', text, re.M)
    assert m, "could not find version in pyproject.toml"
    return m.group(1)


def test_release_version_is_consistent():
    """Release hygiene: pyproject version must match the latest CHANGELOG section."""
    version = _pyproject_version()
    changelog = (REPO_ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert f"## [{version}]" in changelog, (
        f"pyproject version {version} has no matching CHANGELOG section"
    )


def test_package_version_matches_pyproject():
    """Release hygiene: musings_inbox.__version__ must match pyproject."""
    import musings_inbox

    assert musings_inbox.__version__ == _pyproject_version(), (
        f"package version {musings_inbox.__version__!r} != "
        f"pyproject version {_pyproject_version()!r}"
    )


def test_latest_changelog_section_is_dated():
    """Release hygiene: the latest CHANGELOG section must carry a valid date."""
    import re

    changelog = (REPO_ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    sections = re.findall(r"^## \[(\d+\.\d+\.\d+)\] - (\d{4}-\d{2}-\d{2})$",
                          changelog, re.M)
    assert sections, "no dated CHANGELOG version section found"
    version, date_text = sections[0]
    assert version == _pyproject_version(), (
        f"latest CHANGELOG section is {version}, pyproject is "
        f"{_pyproject_version()}"
    )
    datetime.strptime(date_text, "%Y-%m-%d")  # raises on an invalid date


def test_readme_names_current_version():
    """Release hygiene: the README must name the current release version."""
    version = _pyproject_version()
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    assert f"v{version}" in readme, (
        f"README does not mention the current version v{version}"
    )


def test_roadmap_names_current_version():
    """Release hygiene: the ROADMAP must name the current release version."""
    version = _pyproject_version()
    roadmap = (REPO_ROOT / "ROADMAP.md").read_text(encoding="utf-8")
    assert f"v{version}" in roadmap, (
        f"ROADMAP does not mention the current version v{version}"
    )


def _changelog_sections(changelog):
    """Split the CHANGELOG into (version, body) pairs, newest first."""
    import re

    parts = re.split(r"^## \[(\d+\.\d+\.\d+)\] - \d{4}-\d{2}-\d{2}$",
                     changelog, flags=re.M)
    # parts: [preamble, version, body, version, body, ...]
    return [(parts[i], parts[i + 1])
            for i in range(1, len(parts) - 1, 2)]


def test_release_section_names_consolidated_versions():
    """Release hygiene: a minor release must name every patch it consolidates.

    The versions between the current release and the previous x.y.0
    release are the increments this release folds in; the current
    section must mention each of them, so none is silently dropped.
    """
    version = _pyproject_version()
    changelog = (REPO_ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    sections = _changelog_sections(changelog)
    assert sections and sections[0][0] == version, (
        f"latest CHANGELOG section is not v{version}"
    )
    current_body = sections[0][1]
    patch = int(version.split(".")[2])
    if patch != 0:
        return  # patch releases consolidate nothing
    consolidated = []
    for other, _body in sections[1:]:
        if int(other.split(".")[2]) == 0:
            break  # reached the previous minor release
        consolidated.append(other)
    for other in consolidated:
        assert other in current_body, (
            f"CHANGELOG section for v{version} does not name "
            f"consolidated version {other}"
        )


SAMPLE_INBOX = REPO_ROOT / "examples" / "sample-inbox"


def test_sample_inbox_verify_passes():
    """The shipped worked example must be a consistent, verifiable inbox."""
    from musings_inbox.inbox import Inbox

    fingerprints = Inbox(SAMPLE_INBOX).verify()
    assert set(fingerprints) == {"facts.md", "preferences.md", "experience.md",
                                 "materials.md", "index.md"}


def test_sample_inbox_is_reproducible(tmp_path):
    """The generator script must rebuild the shipped copy byte-for-byte."""
    import subprocess
    import sys

    out = subprocess.run(
        [sys.executable, str(REPO_ROOT / "examples" / "generate-sample-inbox.py"),
         str(tmp_path / "sample-inbox")],
        capture_output=True, text=True, cwd=REPO_ROOT,
    )
    assert out.returncode == 0, out.stderr
    for name in ("facts.md", "preferences.md", "experience.md",
                 "materials.md", "index.md"):
        rebuilt = tmp_path / "sample-inbox" / name
        shipped = SAMPLE_INBOX / name
        assert rebuilt.exists(), f"generator did not produce {name}"
        assert rebuilt.read_bytes() == shipped.read_bytes(), \
            f"shipped {name} drifted from the generator script"


def test_sample_inbox_coverage():
    """The example exercises every feature the walkthrough demonstrates."""
    from musings_inbox.inbox import Inbox

    box = Inbox(SAMPLE_INBOX)
    entries = box.list_entries()
    assert len(entries) == 12
    by_category = {}
    for entry in entries:
        by_category[entry.category] = by_category.get(entry.category, 0) + 1
    assert by_category == {"fact": 5, "preference": 2, "experience": 3, "material": 2}
    # tags: english and chinese, exercised by search/list --tag
    assert [e.entry_id for e in box.list_entries(tag="food")] == ["20261022-01", "20261023-01"]
    assert [e.entry_id for e in box.list_entries(tag="灵感")] == ["20261024-03"]
    assert box.search("workshop", tag="routine")
    # entry IDs ascend within each day in chronological order
    for a, b in zip(entries, entries[1:], strict=False):
        assert (a.timestamp, a.entry_id) <= (b.timestamp, b.entry_id)
    assert entries[0].entry_id == "20261020-01"
    assert entries[-1].entry_id == "20261024-03"


def test_walkthrough_doc_covers_steps():
    doc = _read_shipped(REPO_ROOT / "docs" / "walkthrough.md")
    for phrase in [
        "examples/sample-inbox",        # the worked example it queries
        "verify",                       # step 1: trust the disk
        "stats",                        # step 2: shape of the log
        "search workshop --tag",        # step 3: tag-filtered search
        "list --tag",                   # step 4: list filters
        "export --format json",         # step 5: backup/migration
        "add --type",                   # step 6: filing your own entries
        "docs/protocol.md",             # where the rules live
        "fictional",                    # all entries are invented
    ]:
        assert phrase in doc, f"walkthrough.md should cover {phrase!r}"
    assert "generate-sample-inbox.py" in doc  # reproducible, not hand-written


def _seeded_inbox(tmp_path, name="src"):
    """An inbox with three fictional entries across two days and tags."""
    box = Inbox(tmp_path / name)
    box.add("fact", "The workshop opens at nine. #routine", now=datetime(2026, 10, 22, 9, 0))
    box.add("preference", "Quiet mornings before the kettle boils.", now=datetime(2026, 10, 23, 8, 0))
    box.add("experience", "Fixed a glued index line by splitting it.", now=datetime(2026, 10, 23, 9, 30))
    return box


def test_import_json_round_trip(tmp_path):
    src = _seeded_inbox(tmp_path)
    payload = src.export(format="json")
    import_file = tmp_path / "export.json"
    import_file.write_text(payload, encoding="utf-8")
    dst = Inbox(tmp_path / "dst")
    result = dst.import_entries(import_file)
    assert result.duplicates == 0 and not result.dry_run
    assert [(e.category, e.text, e.timestamp) for e in result.imported] == [
        ("fact", "The workshop opens at nine. #routine", "2026-10-22 09:00"),
        ("preference", "Quiet mornings before the kettle boils.", "2026-10-23 08:00"),
        ("experience", "Fixed a glued index line by splitting it.", "2026-10-23 09:30"),
    ]
    # Timestamps are preserved; IDs are freshly assigned for the new inbox.
    assert [e.entry_id for e in result.imported] == ["20261022-01", "20261023-01", "20261023-02"]
    assert result.imported[0].tags == ["routine"]
    assert dst.verify()
    assert [e.text for e in dst.list_entries()] == [e.text for e in src.list_entries()]


def test_import_markdown_export_round_trip(tmp_path):
    src = _seeded_inbox(tmp_path)
    import_file = tmp_path / "export.md"
    import_file.write_text(src.export(), encoding="utf-8")
    dst = Inbox(tmp_path / "dst")
    result = dst.import_entries(import_file)
    assert len(result.imported) == 3 and result.duplicates == 0
    assert [e.entry_id for e in result.imported] == ["20261022-01", "20261023-01", "20261023-02"]
    assert dst.verify()
    # The empty export imports cleanly as zero entries.
    empty_file = tmp_path / "empty.md"
    empty_file.write_text(Inbox(tmp_path / "empty-src").export(), encoding="utf-8")
    empty_result = Inbox(tmp_path / "empty-dst").import_entries(empty_file)
    assert empty_result.imported == [] and empty_result.duplicates == 0


def test_import_deduplicates_on_reimport(tmp_path):
    src = _seeded_inbox(tmp_path)
    import_file = tmp_path / "export.json"
    import_file.write_text(src.export(format="json"), encoding="utf-8")
    dst = Inbox(tmp_path / "dst")
    first = dst.import_entries(import_file)
    assert len(first.imported) == 3
    second = dst.import_entries(import_file)
    assert second.imported == [] and second.duplicates == 3
    assert len(dst.list_entries()) == 3
    # Importing an inbox's own export into itself is all duplicates.
    own = src.import_entries(import_file)
    assert own.imported == [] and own.duplicates == 3
    # Duplicates inside one file are counted too.
    doubled = tmp_path / "doubled.json"
    doubled.write_text(src.export(format="json").replace("]\n", "") + ",\n"
                       + src.export(format="json").strip()[1:], encoding="utf-8")
    fresh = Inbox(tmp_path / "fresh")
    result = fresh.import_entries(doubled)
    assert len(result.imported) == 3 and result.duplicates == 3


def test_import_dry_run_writes_nothing(tmp_path):
    src = _seeded_inbox(tmp_path)
    import_file = tmp_path / "export.md"
    import_file.write_text(src.export(), encoding="utf-8")
    dst_root = tmp_path / "dst"
    dst = Inbox(dst_root)
    result = dst.import_entries(import_file, dry_run=True)
    assert result.dry_run and len(result.imported) == 3 and result.duplicates == 0
    assert result.imported[0].entry_id == "20261022-01"  # the ID it would receive
    assert not dst_root.exists()  # not even init() ran
    # Dry run against an inbox that already holds the entries: all duplicates.
    again = src.import_entries(import_file, dry_run=True)
    assert again.imported == [] and again.duplicates == 3
    assert len(src.list_entries()) == 3


def test_import_markdown_category_file(tmp_path):
    src = _seeded_inbox(tmp_path)
    category_file = tmp_path / "facts.md"
    category_file.write_text((src.root / "facts.md").read_text(encoding="utf-8"), encoding="utf-8")
    dst = Inbox(tmp_path / "dst")
    # Without --category the file has no category per line: rejected.
    try:
        dst.import_entries(category_file)
    except ValueError as exc:
        assert "--category" in str(exc)
    else:
        raise AssertionError("category-file import without --category should raise")
    assert not (tmp_path / "dst").exists()
    result = dst.import_entries(category_file, category="fact")
    assert len(result.imported) == 1 and result.imported[0].category == "fact"
    assert result.imported[0].timestamp == "2026-10-22 09:00"
    assert dst.verify()


def test_import_rejects_bad_json_and_writes_nothing(tmp_path):
    dst = Inbox(tmp_path / "dst")
    bad_cases = [
        "{not json",
        '{"entry_id": "20261023-01"}',  # not a list
        '[{"category": "diary", "text": "No such category.", "timestamp": "2026-10-23 09:00"}]',
        '[{"category": "fact", "text": "Bad month.", "timestamp": "2026-13-01 09:00"}]',
        '[{"category": "fact", "text": "Bad shape.", "timestamp": "23-10-2026 09:00"}]',
        '[{"category": "fact", "text": "   ", "timestamp": "2026-10-23 09:00"}]',
        '[{"category": "fact", "timestamp": "2026-10-23 09:00"}]',  # missing text
        '["just a string"]',
    ]
    for i, payload in enumerate(bad_cases):
        bad_file = tmp_path / f"bad{i}.json"
        bad_file.write_text(payload, encoding="utf-8")
        try:
            dst.import_entries(bad_file)
        except ValueError:
            continue
        raise AssertionError(f"bad JSON case {i} should raise ValueError")
    assert not (tmp_path / "dst").exists()
    assert dst.list_entries() == []


def test_import_rejects_bad_markdown_and_writes_nothing(tmp_path):
    dst = Inbox(tmp_path / "dst")
    bad = (
        "# Export\n\ntotal: 2\n\n"
        "- [20261023-01] 2026-10-23 09:00 [fact] A fine entry.\n"
        "this line matches no entry shape\n"
        "- [20261023-02] 2026-10-23 09:30 [diary] Unknown category.\n"
    )
    bad_file = tmp_path / "bad.md"
    bad_file.write_text(bad, encoding="utf-8")
    try:
        dst.import_entries(bad_file)
    except ValueError as exc:
        assert "line 6" in str(exc) and "line 7" in str(exc)
    else:
        raise AssertionError("bad Markdown import should raise ValueError")
    assert not (tmp_path / "dst").exists()
    # --format json on a Markdown file fails to parse as JSON.
    md_file = tmp_path / "export.md"
    md_file.write_text("- [20261023-01] 2026-10-23 09:00 [fact] Fine.\n", encoding="utf-8")
    try:
        dst.import_entries(md_file, format="json")
    except ValueError:
        pass
    else:
        raise AssertionError("--format json on Markdown should raise ValueError")
    # An undetectable suffix cannot auto-detect a format.
    dat_file = tmp_path / "export.dat"
    dat_file.write_text("[]", encoding="utf-8")
    try:
        dst.import_entries(dat_file)
    except ValueError as exc:
        assert "cannot detect import format" in str(exc)
    else:
        raise AssertionError("undetectable suffix should raise ValueError")
    assert not (tmp_path / "dst").exists()


def test_import_cli(tmp_path, capsys):
    from musings_inbox.inbox import main

    src = _seeded_inbox(tmp_path)
    import_file = tmp_path / "export.json"
    import_file.write_text(src.export(format="json"), encoding="utf-8")
    root = str(tmp_path / "dst")
    assert main(["--root", root, "import", "--file", str(import_file), "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "dry run: no changes written" in out
    assert "imported: 3" in out and "duplicates skipped: 0" in out
    assert not (tmp_path / "dst").exists()
    assert main(["--root", root, "import", "--file", str(import_file)]) == 0
    out = capsys.readouterr().out
    assert "imported: 3" in out
    assert "20261023-02" in out  # the imported entries are listed
    assert main(["--root", root, "import", "--file", str(import_file)]) == 0
    out = capsys.readouterr().out
    assert "imported: 0" in out and "duplicates skipped: 3" in out
    # A bad file fails through the CLI with exit code 1 and no partial import.
    bad_file = tmp_path / "bad.json"
    bad_file.write_text('[{"category": "fact", "text": "", "timestamp": "2026-10-23 09:00"}]', encoding="utf-8")
    assert main(["--root", root, "import", "--file", str(bad_file)]) == 1
    assert "error:" in capsys.readouterr().err
    assert len(Inbox(tmp_path / "dst").list_entries()) == 3


def _doctor_check_names(report, severity=None):
    """(check, message) pairs from a doctor report, optionally severity-filtered."""
    return [(i.check, i.message) for i in report.issues
            if severity is None or i.severity == severity]


def test_doctor_healthy_inbox(tmp_path):
    box = _seeded_inbox(tmp_path)
    report = box.doctor()
    assert report.ok and report.issues == []
    # Fingerprints are the same values verify() reports.
    assert report.fingerprints == box.verify()
    assert set(report.fingerprints) == {"facts.md", "preferences.md", "experience.md",
                                        "materials.md", "index.md"}


def test_doctor_empty_initialized_inbox_is_healthy(tmp_path):
    box = Inbox(tmp_path / "inbox")
    box.init()
    report = box.doctor()
    assert report.ok and report.issues == []
    assert len(report.fingerprints) == 5


def test_doctor_missing_trailing_newline(tmp_path):
    box = _seeded_inbox(tmp_path)
    facts = box.root / "facts.md"
    facts.write_bytes(facts.read_bytes().rstrip(b"\n"))
    report = box.doctor()
    assert not report.ok
    errors = _doctor_check_names(report, "error")
    assert ("trailing newline", "facts.md does not end with a newline") in errors
    assert all(check != "index consistency" for check, _ in errors)


def test_doctor_index_mismatch(tmp_path):
    box = _seeded_inbox(tmp_path)
    index = box.root / "index.md"
    lines = [ln for ln in index.read_text(encoding="utf-8").splitlines()
             if "20261022-01" not in ln]
    index.write_text("\n".join(lines) + "\n", encoding="utf-8")
    report = box.doctor()
    assert not report.ok
    errors = _doctor_check_names(report, "error")
    assert any(check == "index consistency" and "20261022-01" in msg
               and "missing from index" in msg for check, msg in errors)


def test_doctor_duplicate_entry_ids(tmp_path):
    box = _seeded_inbox(tmp_path)
    facts = box.root / "facts.md"
    line = [ln for ln in facts.read_text(encoding="utf-8").splitlines()
            if ln.startswith("- [")][0]
    with facts.open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")
    report = box.doctor()
    assert not report.ok
    errors = _doctor_check_names(report, "error")
    assert any(check == "duplicate entry ids" and "20261022-01" in msg
               and "2 times" in msg for check, msg in errors)


def test_doctor_malformed_entry_and_index_lines(tmp_path):
    box = _seeded_inbox(tmp_path)
    facts = box.root / "facts.md"
    with facts.open("a", encoding="utf-8") as fh:
        fh.write("- [20260101-99] forged\n")
    index = box.root / "index.md"
    with index.open("a", encoding="utf-8") as fh:
        fh.write("| 20261023-01 | not-a-date | fact | broken row |\n")
    report = box.doctor()
    assert not report.ok
    errors = _doctor_check_names(report, "error")
    assert any(check == "entry format" and "facts.md" in msg for check, msg in errors)
    assert any(check == "index format" and "index.md" in msg for check, msg in errors)


def test_doctor_missing_file(tmp_path):
    box = _seeded_inbox(tmp_path)
    (box.root / "materials.md").unlink()
    report = box.doctor()
    assert not report.ok
    errors = _doctor_check_names(report, "error")
    assert any(check == "files present" and "materials.md is missing" in msg
               for check, msg in errors)
    # A missing file reports just itself, not a cascade of consistency errors.
    assert all(check != "index consistency" for check, _ in errors)
    assert "materials.md" not in report.fingerprints


def test_doctor_file_permissions(tmp_path):
    import os

    box = _seeded_inbox(tmp_path)
    facts = box.root / "facts.md"
    os.chmod(facts, 0o666)  # world-writable: an error
    report = box.doctor()
    assert not report.ok
    assert any(check == "file permissions" and "world-writable" in msg
               for check, msg in _doctor_check_names(report, "error"))
    os.chmod(facts, 0o660)  # group-writable is the normal umask-002 state: fine
    report = box.doctor()
    assert report.ok and report.issues == []


def test_doctor_uninitialized_inbox_reports_missing_files(tmp_path):
    root = tmp_path / "inbox"
    box = Inbox(root)
    report = box.doctor()
    assert not report.ok
    errors = _doctor_check_names(report, "error")
    assert len([c for c, _ in errors if c == "files present"]) == 5
    assert report.fingerprints == {}
    assert not root.exists()  # doctor never writes


def test_doctor_symlinked_file(tmp_path):
    box = _seeded_inbox(tmp_path)
    facts = box.root / "facts.md"
    facts.unlink()
    outside = tmp_path / "outside.txt"
    outside.write_text("# Facts\n", encoding="utf-8")
    facts.symlink_to(outside)
    report = box.doctor()
    assert not report.ok
    assert any(check == "file access" and "symlink" in msg
               for check, msg in _doctor_check_names(report, "error"))


def test_doctor_does_not_write(tmp_path):
    box = _seeded_inbox(tmp_path)
    before = box.verify()
    report = box.doctor()
    assert report.ok
    assert box.verify() == before  # fingerprints unchanged: nothing was written


def test_doctor_cli(tmp_path, capsys):
    from musings_inbox.inbox import main

    root = str(tmp_path / "inbox")
    box = _seeded_inbox(tmp_path, name="inbox")
    assert main(["--root", root, "doctor"]) == 0
    out = capsys.readouterr().out
    assert "[ok] files present" in out
    assert "[ok] index consistency" in out
    assert "fingerprints:" in out and "facts.md " in out
    assert "OK: inbox is healthy" in out
    # Break it: strip the trailing newline and the CLI must fail loudly.
    facts = box.root / "facts.md"
    facts.write_bytes(facts.read_bytes().rstrip(b"\n"))
    assert main(["--root", root, "doctor"]) == 1
    out = capsys.readouterr().out
    assert "[error] trailing newline: facts.md does not end with a newline" in out
    assert "doctor found 1 error(s) and 0 warning(s)" in out
    assert "OK: inbox is healthy" not in out


def test_doctor_fix_repairs_trailing_newline(tmp_path):
    box = _seeded_inbox(tmp_path)
    facts = box.root / "facts.md"
    facts.write_bytes(facts.read_bytes().rstrip(b"\n"))
    assert not box.doctor().ok
    result = box.doctor_fix()
    assert not result.dry_run
    assert result.fixed == ["trailing newline: facts.md now ends with a newline"]
    assert result.report.ok and result.report.issues == []
    assert facts.read_bytes().endswith(b"\n")
    assert box.verify()


def test_doctor_fix_rebuilds_index_missing_row(tmp_path):
    box = _seeded_inbox(tmp_path)
    index = box.root / "index.md"
    lines = [ln for ln in index.read_text(encoding="utf-8").splitlines()
             if "20261022-01" not in ln]
    index.write_text("\n".join(lines) + "\n", encoding="utf-8")
    assert not box.doctor().ok
    result = box.doctor_fix()
    assert any(f.startswith("index consistency:") and "added 1 row(s)" in f
               for f in result.fixed)
    assert result.report.ok
    assert "20261022-01" in index.read_text(encoding="utf-8")
    assert box.verify()


def test_doctor_fix_drops_orphan_index_row(tmp_path):
    box = _seeded_inbox(tmp_path)
    index = box.root / "index.md"
    with index.open("a", encoding="utf-8") as fh:
        fh.write("| 20261022-99 | 2026-10-22 10:00 | fact | A row with no entry. |\n")
    result = box.doctor_fix()
    assert any("removed 1 row(s)" in f for f in result.fixed)
    assert result.report.ok
    assert "20261022-99" not in index.read_text(encoding="utf-8")
    assert box.verify()


def test_doctor_fix_dedupes_index_rows_and_keeps_notes(tmp_path):
    box = _seeded_inbox(tmp_path)
    index = box.root / "index.md"
    row = [ln for ln in index.read_text(encoding="utf-8").splitlines()
           if ln.startswith("| 20261022-01")][0]
    with index.open("a", encoding="utf-8") as fh:
        fh.write("# a hand-written note\n")
        fh.write(row + "\n")
    result = box.doctor_fix()
    text = index.read_text(encoding="utf-8")
    assert text.count(row) == 1
    assert "# a hand-written note" in text
    assert result.report.ok
    assert box.verify()


def test_doctor_fix_dry_run_writes_nothing(tmp_path):
    box = _seeded_inbox(tmp_path)
    facts = box.root / "facts.md"
    facts.write_bytes(facts.read_bytes().rstrip(b"\n"))
    index = box.root / "index.md"
    lines = [ln for ln in index.read_text(encoding="utf-8").splitlines()
             if "20261022-01" not in ln]
    index.write_text("\n".join(lines) + "\n", encoding="utf-8")
    facts_before = facts.read_bytes()
    index_before = index.read_bytes()
    result = box.doctor_fix(dry_run=True)
    assert result.dry_run
    assert len(result.fixed) == 2
    assert any(f.startswith("trailing newline:") for f in result.fixed)
    assert any(f.startswith("index consistency:") for f in result.fixed)
    assert not result.report.ok  # the inbox is still broken: nothing was written
    assert facts.read_bytes() == facts_before
    assert index.read_bytes() == index_before


def test_doctor_fix_leaves_unfixable_issues(tmp_path):
    box = _seeded_inbox(tmp_path)
    facts = box.root / "facts.md"
    with facts.open("a", encoding="utf-8") as fh:
        fh.write("- [20260101-99] forged\n")  # malformed entry line: not fixable
    line = [ln for ln in facts.read_text(encoding="utf-8").splitlines()
            if ln.startswith("- [")][0]
    with facts.open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")  # duplicate entry ID in the file: not fixable
    result = box.doctor_fix()
    assert result.fixed == []
    assert not result.report.ok
    checks = {i.check for i in result.report.issues if i.severity == "error"}
    assert "entry format" in checks
    assert "duplicate entry ids" in checks


def test_doctor_fix_does_not_rebuild_index_when_a_file_is_missing(tmp_path):
    box = _seeded_inbox(tmp_path)
    (box.root / "materials.md").unlink()
    result = box.doctor_fix()
    assert result.fixed == []
    assert not result.report.ok
    assert any(i.check == "files present" and "materials.md is missing" in i.message
               for i in result.report.issues)
    assert not (box.root / "materials.md").exists()  # --fix never recreates files


def test_doctor_fix_healthy_inbox_is_noop(tmp_path):
    box = _seeded_inbox(tmp_path)
    before = box.verify()
    result = box.doctor_fix()
    assert result.fixed == []
    assert result.report.ok and result.report.issues == []
    assert box.verify() == before


def test_doctor_fix_cli(tmp_path, capsys):
    from musings_inbox.inbox import main

    root = str(tmp_path / "inbox")
    box = _seeded_inbox(tmp_path, name="inbox")
    facts = box.root / "facts.md"
    facts.write_bytes(facts.read_bytes().rstrip(b"\n"))
    index = box.root / "index.md"
    lines = [ln for ln in index.read_text(encoding="utf-8").splitlines()
             if "20261022-01" not in ln]
    index.write_text("\n".join(lines) + "\n", encoding="utf-8")
    assert main(["--root", root, "doctor"]) == 1
    assert main(["--root", root, "doctor", "--fix"]) == 0
    out = capsys.readouterr().out
    assert "[fixed] trailing newline: facts.md now ends with a newline" in out
    assert "[fixed] index consistency:" in out and "added 1 row(s)" in out
    assert "OK: inbox is healthy" in out
    assert box.doctor().ok
    # --dry-run previews without writing, and the exit code still reports the errors.
    facts.write_bytes(facts.read_bytes().rstrip(b"\n"))
    assert main(["--root", root, "doctor", "--fix", "--dry-run"]) == 1
    out = capsys.readouterr().out
    assert "[would fix] trailing newline: facts.md now ends with a newline" in out
    assert not facts.read_bytes().endswith(b"\n")  # still broken: dry run wrote nothing
    assert "doctor found 1 error(s) and 0 warning(s)" in out
    # --dry-run without --fix is rejected, not silently ignored.
    assert main(["--root", root, "doctor", "--dry-run"]) == 1
    err = capsys.readouterr().err
    assert "--dry-run only applies with --fix" in err


def _backup_manifest(backup_dir: Path) -> dict:
    import json

    return json.loads((backup_dir / "manifest.json").read_text(encoding="utf-8"))


def _resign_manifest(backup_dir: Path) -> None:
    """Rewrite manifest.json fingerprints to match the files on disk.

    Used to build backups that are internally consistent except for the
    one defect the test wants to exercise (e.g. index/content mismatch).
    """
    import hashlib
    import json

    manifest = _backup_manifest(backup_dir)
    manifest["files"] = {
        name: hashlib.md5((backup_dir / name).read_bytes()).hexdigest()
        for name in ("facts.md", "preferences.md", "experience.md",
                     "materials.md", "index.md")
    }
    (backup_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def test_backup_creates_timestamped_dir_with_manifest(tmp_path):
    import hashlib

    box = _seeded_inbox(tmp_path)
    when = datetime(2026, 10, 23, 9, 30, 15)
    result = box.backup(tmp_path / "backups", now=when)
    assert result.path == tmp_path / "backups" / "musings-inbox-backup-20261023-093015"
    assert result.created == "2026-10-23 09:30"
    assert result.entries == 3
    manifest = _backup_manifest(result.path)
    assert manifest["format"] == "musings-inbox-backup"
    assert manifest["version"] == 1
    assert manifest["created"] == "2026-10-23 09:30"
    assert manifest["entries"] == 3
    assert set(manifest["files"]) == {"facts.md", "preferences.md", "experience.md",
                                      "materials.md", "index.md"}
    for name in ("facts.md", "preferences.md", "experience.md",
                 "materials.md", "index.md"):
        copied = result.path / name
        assert copied.read_bytes() == (box.root / name).read_bytes()
        assert manifest["files"][name] == hashlib.md5(copied.read_bytes()).hexdigest()
    assert result.fingerprints == manifest["files"]


def test_backup_same_second_gets_suffix(tmp_path):
    box = _seeded_inbox(tmp_path)
    when = datetime(2026, 10, 23, 9, 30, 15)
    first = box.backup(tmp_path / "backups", now=when)
    second = box.backup(tmp_path / "backups", now=when)
    assert first.path.name == "musings-inbox-backup-20261023-093015"
    assert second.path.name == "musings-inbox-backup-20261023-093015-2"
    assert first.path != second.path
    assert first.path.exists() and second.path.exists()


def test_backup_requires_complete_inbox(tmp_path):
    box = Inbox(tmp_path / "inbox")  # never initialized
    try:
        box.backup(tmp_path / "backups")
    except ValueError as exc:
        assert "missing inbox files" in str(exc)
    else:
        raise AssertionError("backup of an uninitialized inbox should raise")
    assert not (tmp_path / "backups").exists()
    # One file missing is enough to refuse.
    seeded = _seeded_inbox(tmp_path)
    (seeded.root / "materials.md").unlink()
    try:
        seeded.backup(tmp_path / "backups")
    except ValueError:
        pass
    else:
        raise AssertionError("backup with a missing file should raise")
    assert not (tmp_path / "backups").exists()


def test_restore_round_trip_keeps_ids_and_timestamps(tmp_path):
    src = _seeded_inbox(tmp_path)
    result = src.backup(tmp_path / "backups", now=datetime(2026, 10, 23, 9, 30, 15))
    dst = Inbox(tmp_path / "dst")
    restored = dst.restore(result.path)
    assert not restored.dry_run
    assert [(e.entry_id, e.category, e.text, e.timestamp) for e in restored.restored] == [
        ("20261022-01", "fact", "The workshop opens at nine. #routine", "2026-10-22 09:00"),
        ("20261023-01", "preference", "Quiet mornings before the kettle boils.", "2026-10-23 08:00"),
        ("20261023-02", "experience", "Fixed a glued index line by splitting it.", "2026-10-23 09:30"),
    ]
    assert dst.verify()
    assert [e.text for e in dst.list_entries()] == [e.text for e in src.list_entries()]
    assert restored.fingerprints == result.fingerprints


def test_restore_replaces_current_contents(tmp_path):
    src = _seeded_inbox(tmp_path)
    result = src.backup(tmp_path / "backups", now=datetime(2026, 10, 23, 9, 30, 15))
    dst = Inbox(tmp_path / "dst")
    dst.add("fact", "A later entry that must not survive the restore.",
            now=datetime(2026, 10, 24, 10, 0))
    assert len(dst.list_entries()) == 1
    restored = dst.restore(result.path)
    assert len(restored.restored) == 3
    assert [e.text for e in dst.list_entries()] == [e.text for e in src.list_entries()]
    assert dst.verify()


def test_restore_dry_run_writes_nothing(tmp_path):
    src = _seeded_inbox(tmp_path)
    result = src.backup(tmp_path / "backups", now=datetime(2026, 10, 23, 9, 30, 15))
    dst_root = tmp_path / "dst"
    dst = Inbox(dst_root)
    restored = dst.restore(result.path, dry_run=True)
    assert restored.dry_run and len(restored.restored) == 3
    assert restored.restored[0].entry_id == "20261022-01"  # the entry it would restore
    assert not dst_root.exists()
    # Dry run against an inbox that already holds the entries: no writes.
    before = src.verify()
    again = src.restore(result.path, dry_run=True)
    assert len(again.restored) == 3
    assert src.verify() == before


def test_restore_rejects_tampered_backup_and_writes_nothing(tmp_path):
    src = _seeded_inbox(tmp_path)
    result = src.backup(tmp_path / "backups", now=datetime(2026, 10, 23, 9, 30, 15))
    facts = result.path / "facts.md"
    with facts.open("a", encoding="utf-8") as fh:
        fh.write("- [20261024-99] 2026-10-24 09:00 — Tampered entry.\n")
    dst_root = tmp_path / "dst"
    dst = Inbox(dst_root)
    try:
        dst.restore(result.path)
    except ValueError as exc:
        assert "does not match the manifest fingerprint" in str(exc)
    else:
        raise AssertionError("restore of a tampered backup should raise")
    assert not dst_root.exists()


def test_restore_rejects_missing_manifest_and_missing_file(tmp_path):
    src = _seeded_inbox(tmp_path)
    result = src.backup(tmp_path / "backups", now=datetime(2026, 10, 23, 9, 30, 15))
    dst = Inbox(tmp_path / "dst")
    (result.path / "manifest.json").unlink()
    try:
        dst.restore(result.path)
    except ValueError as exc:
        assert "manifest.json is missing" in str(exc)
    else:
        raise AssertionError("restore without a manifest should raise")
    assert not (tmp_path / "dst").exists()
    # A backup missing one inbox file fails too.
    result2 = src.backup(tmp_path / "backups", now=datetime(2026, 10, 23, 9, 31, 0))
    (result2.path / "materials.md").unlink()
    try:
        dst.restore(result2.path)
    except ValueError as exc:
        assert "materials.md is missing" in str(exc)
    else:
        raise AssertionError("restore missing a file should raise")
    assert not (tmp_path / "dst").exists()
    # A path that is not a backup directory at all.
    try:
        dst.restore(tmp_path / "no-such-backup")
    except ValueError as exc:
        assert "not found" in str(exc)
    else:
        raise AssertionError("restore of a missing directory should raise")


def test_restore_rejects_index_mismatch(tmp_path):
    src = _seeded_inbox(tmp_path)
    result = src.backup(tmp_path / "backups", now=datetime(2026, 10, 23, 9, 30, 15))
    index = result.path / "index.md"
    lines = [ln for ln in index.read_text(encoding="utf-8").splitlines()
             if "20261022-01" not in ln]
    index.write_text("\n".join(lines) + "\n", encoding="utf-8")
    _resign_manifest(result.path)  # fingerprints now match; only the index is wrong
    dst = Inbox(tmp_path / "dst")
    try:
        dst.restore(result.path)
    except ValueError as exc:
        assert "index/content mismatch" in str(exc) and "20261022-01" in str(exc)
    else:
        raise AssertionError("restore with an inconsistent index should raise")
    assert not (tmp_path / "dst").exists()


def test_restore_rejects_unknown_format_and_version(tmp_path):
    import json

    src = _seeded_inbox(tmp_path)
    result = src.backup(tmp_path / "backups", now=datetime(2026, 10, 23, 9, 30, 15))
    dst = Inbox(tmp_path / "dst")
    manifest_path = result.path / "manifest.json"
    manifest = _backup_manifest(result.path)
    manifest["format"] = "some-other-backup"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                             encoding="utf-8")
    try:
        dst.restore(result.path)
    except ValueError as exc:
        assert "unknown backup format" in str(exc)
    else:
        raise AssertionError("restore with an unknown format should raise")
    manifest["format"] = "musings-inbox-backup"
    manifest["version"] = 99
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                             encoding="utf-8")
    try:
        dst.restore(result.path)
    except ValueError as exc:
        assert "unsupported backup version" in str(exc)
    else:
        raise AssertionError("restore with an unsupported version should raise")
    assert not (tmp_path / "dst").exists()


def test_restore_rejects_symlinked_backup_file(tmp_path):
    src = _seeded_inbox(tmp_path)
    result = src.backup(tmp_path / "backups", now=datetime(2026, 10, 23, 9, 30, 15))
    facts = result.path / "facts.md"
    facts.unlink()
    outside = tmp_path / "outside.txt"
    outside.write_text("# Facts\n", encoding="utf-8")
    facts.symlink_to(outside)
    dst = Inbox(tmp_path / "dst")
    try:
        dst.restore(result.path)
    except ValueError as exc:
        assert "symlink" in str(exc)
    else:
        raise AssertionError("restore with a symlinked backup file should raise")
    assert not (tmp_path / "dst").exists()


def test_backup_restore_cli(tmp_path, capsys):
    from musings_inbox.inbox import main

    _seeded_inbox(tmp_path, name="inbox")
    root = str(tmp_path / "inbox")
    backups = str(tmp_path / "backups")
    assert main(["--root", root, "backup", "--output", backups]) == 0
    out = capsys.readouterr().out
    assert "backup: " in out and "musings-inbox-backup-" in out
    assert "entries: 3" in out
    backup_dir = next((tmp_path / "backups").iterdir())
    dst_root = str(tmp_path / "dst")
    assert main(["--root", dst_root, "restore", "--from", str(backup_dir), "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "dry run: no changes written" in out
    assert "restored: 3" in out
    assert not (tmp_path / "dst").exists()
    assert main(["--root", dst_root, "restore", "--from", str(backup_dir)]) == 0
    out = capsys.readouterr().out
    assert "restored: 3" in out
    assert "20261023-02" in out
    assert Inbox(tmp_path / "dst").verify()
    # A tampered backup fails through the CLI with exit code 1 and no restore.
    facts = backup_dir / "facts.md"
    with facts.open("a", encoding="utf-8") as fh:
        fh.write("- [20261024-99] 2026-10-24 09:00 — Tampered entry.\n")
    assert main(["--root", str(tmp_path / "dst2"), "restore", "--from", str(backup_dir)]) == 1
    assert "error:" in capsys.readouterr().err
    assert not (tmp_path / "dst2").exists()


def _write_config(home: Path, text: str, *, xdg: Path | None = None) -> Path:
    """Write a config file under a fake HOME (or XDG_CONFIG_HOME) and return its path."""
    base = xdg if xdg is not None else home / ".config"
    path = base / "musings-inbox" / "config.toml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_config_default_root_and_category(tmp_path, monkeypatch, capsys):
    from musings_inbox.inbox import main

    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    monkeypatch.chdir(tmp_path)
    root = tmp_path / "my-inbox"
    _write_config(tmp_path, f'root = "{root}"\ndefault_category = "fact"\n')
    assert main(["add", "--text", "A configured entry."]) == 0
    out = capsys.readouterr().out
    assert "[fact] A configured entry." in out
    entries = Inbox(root).list_entries()
    assert len(entries) == 1 and entries[0].category == "fact"


def test_config_tilde_root_is_expanded(tmp_path, monkeypatch):
    from musings_inbox.inbox import main

    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    monkeypatch.chdir(tmp_path)
    _write_config(tmp_path, 'root = "~/my-inbox"\ndefault_category = "preference"\n')
    assert main(["add", "--text", "Tilde expands to home."]) == 0
    assert Inbox(tmp_path / "my-inbox").list_entries()[0].category == "preference"


def test_config_cli_flags_win_over_config(tmp_path, monkeypatch):
    from musings_inbox.inbox import main

    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    monkeypatch.chdir(tmp_path)
    _write_config(tmp_path, f'root = "{tmp_path / "config-inbox"}"\ndefault_category = "fact"\n')
    other = str(tmp_path / "cli-inbox")
    assert main(["--root", other, "add", "--type", "preference",
                 "--text", "CLI beats config."]) == 0
    assert len(Inbox(tmp_path / "cli-inbox").list_entries()) == 1
    assert not (tmp_path / "config-inbox").exists()


def test_config_xdg_config_home_is_honored(tmp_path, monkeypatch):
    from musings_inbox.inbox import main

    monkeypatch.setenv("HOME", str(tmp_path / "elsewhere"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    monkeypatch.chdir(tmp_path)
    _write_config(tmp_path, f'root = "{tmp_path / "xdg-inbox"}"\ndefault_category = "material"\n',
                  xdg=tmp_path / "xdg")
    assert main(["add", "--text", "Found through XDG."]) == 0
    assert Inbox(tmp_path / "xdg-inbox").list_entries()[0].category == "material"


def test_config_explicit_path_and_missing_explicit_path(tmp_path, monkeypatch, capsys):
    from musings_inbox.inbox import main

    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    monkeypatch.chdir(tmp_path)
    cfg = tmp_path / "elsewhere.toml"
    cfg.write_text(f'root = "{tmp_path / "explicit-inbox"}"\ndefault_category = "fact"\n',
                   encoding="utf-8")
    assert main(["--config", str(cfg), "add", "--text", "Explicit config wins."]) == 0
    assert len(Inbox(tmp_path / "explicit-inbox").list_entries()) == 1
    # A --config that does not exist is an error, not a silent default.
    assert main(["--config", str(tmp_path / "no-such.toml"), "init"]) == 1
    assert "config file not found" in capsys.readouterr().err


def test_config_missing_default_file_is_fine(tmp_path, monkeypatch):
    from musings_inbox.inbox import load_config, main

    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    monkeypatch.chdir(tmp_path)
    assert load_config() == {}
    assert main(["--root", str(tmp_path / "plain"), "init"]) == 0
    assert (tmp_path / "plain" / "index.md").exists()


def test_config_add_without_type_and_without_default_fails(tmp_path, monkeypatch, capsys):
    from musings_inbox.inbox import main

    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    monkeypatch.chdir(tmp_path)
    _write_config(tmp_path, f'root = "{tmp_path / "my-inbox"}"\n')
    assert main(["add", "--text", "No category anywhere."]) == 1
    assert "add needs --type" in capsys.readouterr().err
    assert not (tmp_path / "my-inbox").exists()


def test_config_rejects_unknown_keys_bad_values_and_bad_toml(tmp_path):
    from musings_inbox.inbox import load_config

    cases = [
        ('defualt_category = "fact"\n', "unknown keys"),
        ('default_category = "diary"\n', "default_category"),
        ('root = ""\n', "'root' must be a non-empty string"),
        ('root = 42\n', "'root' must be a non-empty string"),
        ('root = [\n', "invalid config file"),
    ]
    for text, fragment in cases:
        cfg = tmp_path / "bad.toml"
        cfg.write_text(text, encoding="utf-8")
        try:
            load_config(cfg)
        except ValueError as exc:
            assert fragment in str(exc), f"{text!r} raised {exc}, expected {fragment!r}"
        else:
            raise AssertionError(f"config {text!r} should have raised ValueError")


def test_config_load_returns_only_set_keys(tmp_path):
    from musings_inbox.inbox import load_config

    cfg = tmp_path / "only-root.toml"
    cfg.write_text(f'root = "{tmp_path / "somewhere"}"\n', encoding="utf-8")
    assert load_config(cfg) == {"root": str(tmp_path / "somewhere")}


def test_config_fallback_parser_accepts_flat_keys_and_rejects_tables():
    from musings_inbox.inbox import _parse_config_fallback

    parsed = _parse_config_fallback(
        '# a comment\nroot = "/tmp/fake-inbox"  # trailing comment\n'
        "default_category = 'fact'\n"
    )
    assert parsed == {"root": "/tmp/fake-inbox", "default_category": "fact"}
    try:
        _parse_config_fallback("[inbox]\nroot = \"/tmp/x\"\n")
    except ValueError as exc:
        assert "cannot parse" in str(exc)
    else:
        raise AssertionError("fallback parser should reject a [table] header")


def _write_profile_config(tmp_path: Path) -> dict[str, Path]:
    """Write a config with a top-level inbox plus work/personal profiles."""
    roots = {
        "top": tmp_path / "top-inbox",
        "work": tmp_path / "work-inbox",
        "personal": tmp_path / "personal-inbox",
    }
    _write_config(
        tmp_path,
        f'root = "{roots["top"]}"\n'
        'default_category = "fact"\n'
        "\n"
        "[profiles.work]\n"
        f'root = "{roots["work"]}"\n'
        'default_category = "experience"\n'
        "\n"
        "[profiles.personal]\n"
        f'root = "{roots["personal"]}"\n',
    )
    return roots


def test_profile_switches_root_and_category(tmp_path, monkeypatch, capsys):
    from musings_inbox.inbox import main

    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    monkeypatch.chdir(tmp_path)
    roots = _write_profile_config(tmp_path)
    assert main(["--profile", "work", "add", "--text", "Shipped the demo."]) == 0
    assert "[experience] Shipped the demo." in capsys.readouterr().out
    assert [e.text for e in Inbox(roots["work"]).list_entries()] == ["Shipped the demo."]
    # The top-level inbox was never touched.
    assert not roots["top"].exists()
    # personal sets no default_category, so it inherits the top-level one.
    assert main(["--profile", "personal", "add", "--text", "Train leaves at eight."]) == 0
    assert "[fact] Train leaves at eight." in capsys.readouterr().out
    # Reading through a profile sees only that profile's inbox.
    assert main(["--profile", "work", "list"]) == 0
    out = capsys.readouterr().out
    assert "Shipped the demo." in out and "Train leaves" not in out
    # Without --profile the top-level settings still apply, as before.
    assert main(["add", "--text", "Top-level entry."]) == 0
    capsys.readouterr()
    assert [e.text for e in Inbox(roots["top"]).list_entries()] == ["Top-level entry."]


def test_profile_default_profile_and_cli_precedence(tmp_path, monkeypatch, capsys):
    from musings_inbox.inbox import main

    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    monkeypatch.chdir(tmp_path)
    roots = _write_profile_config(tmp_path)
    cfg = tmp_path / ".config" / "musings-inbox" / "config.toml"
    cfg.write_text(
        cfg.read_text(encoding="utf-8").replace(
            'default_category = "fact"\n',
            'default_category = "fact"\ndefault_profile = "work"\n',
            1,
        ),
        encoding="utf-8",
    )
    # default_profile applies when --profile is not given.
    assert main(["add", "--text", "Filed by default profile."]) == 0
    assert "[experience] Filed by default profile." in capsys.readouterr().out
    assert [e.text for e in Inbox(roots["work"]).list_entries()] == [
        "Filed by default profile."
    ]
    # --profile beats default_profile.
    assert main(["--profile", "personal", "add", "--type", "material",
                 "--text", "A quote to reuse."]) == 0
    capsys.readouterr()
    assert Inbox(roots["personal"]).list_entries()[0].category == "material"
    # --root beats the profile root, but the profile category still applies.
    other = tmp_path / "cli-inbox"
    assert main(["--root", str(other), "--profile", "work", "add",
                 "--text", "Root from the CLI."]) == 0
    assert "[experience] Root from the CLI." in capsys.readouterr().out
    assert [e.text for e in Inbox(other).list_entries()] == ["Root from the CLI."]


def test_profile_unknown_or_invalid_name_fails_without_writing(tmp_path, monkeypatch, capsys):
    from musings_inbox.inbox import main

    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    monkeypatch.chdir(tmp_path)
    roots = _write_profile_config(tmp_path)
    assert main(["--profile", "nope", "init"]) == 1
    err = capsys.readouterr().err
    assert "unknown profile" in err and "personal" in err and "work" in err
    assert main(["--profile", "../evil", "init"]) == 1
    assert "invalid profile name" in capsys.readouterr().err
    assert not any(root.exists() for root in roots.values())


def test_profile_without_any_config_fails(tmp_path, monkeypatch, capsys):
    from musings_inbox.inbox import main

    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    monkeypatch.chdir(tmp_path)
    assert main(["--profile", "work", "init"]) == 1
    assert "no profiles defined" in capsys.readouterr().err
    assert not (tmp_path / "inbox").exists()


def test_profile_config_validation(tmp_path):
    from musings_inbox.inbox import load_config

    cases = [
        ('[profiles.work]\nrot = "/tmp/x"\n', "unknown keys"),
        ('[profiles.work]\ndefault_category = "diary"\n', "default_category"),
        ('[profiles.work]\nroot = ""\n', "'root' must be a non-empty string"),
        ("[profiles.work]\n", "must set 'root' and/or 'default_category'"),
        ('profiles = "work"\n', "'profiles' must be a table"),
        ('profiles = { work = "/tmp/x" }\n', "must be a [profiles.<name>] table"),
        ('[profiles."bad name"]\nroot = "/tmp/x"\n', "invalid profile name"),
        ('default_profile = "ghost"\n', "'default_profile' names unknown profile"),
        ('default_profile = "bad name"\n', "invalid profile name"),
    ]
    for text, fragment in cases:
        cfg = tmp_path / "bad.toml"
        cfg.write_text(text, encoding="utf-8")
        try:
            load_config(cfg)
        except ValueError as exc:
            assert fragment in str(exc), f"{text!r} raised {exc}, expected {fragment!r}"
        else:
            raise AssertionError(f"config {text!r} should have raised ValueError")


def test_profile_load_and_resolve(tmp_path):
    from musings_inbox.inbox import load_config, resolve_profile

    cfg = tmp_path / "profiles.toml"
    cfg.write_text(
        'root = "/tmp/top-inbox"\n'
        'default_category = "fact"\n'
        'default_profile = "work"\n'
        "\n"
        "[profiles.work]\n"
        'root = "/tmp/work-inbox"\n'
        "\n"
        "[profiles.notes]\n"
        'default_category = "material"\n',
        encoding="utf-8",
    )
    config = load_config(cfg)
    assert config["profiles"] == {
        "work": {"root": "/tmp/work-inbox"},
        "notes": {"default_category": "material"},
    }
    # default_profile is selected; the unset category inherits the top level.
    assert resolve_profile(config) == {
        "profile": "work",
        "root": "/tmp/work-inbox",
        "default_category": "fact",
    }
    # An explicit profile overrides only the keys it sets.
    assert resolve_profile(config, "notes") == {
        "profile": "notes",
        "root": "/tmp/top-inbox",
        "default_category": "material",
    }
    # No profile anywhere: the plain top-level settings, as before.
    assert resolve_profile({"root": "/tmp/top-inbox"}) == {
        "profile": None,
        "root": "/tmp/top-inbox",
    }
    try:
        resolve_profile(config, "ghost")
    except ValueError as exc:
        assert "unknown profile" in str(exc) and "notes" in str(exc)
    else:
        raise AssertionError("resolve_profile should reject an unknown profile")


def test_profile_fallback_parser_reads_profile_tables():
    from musings_inbox.inbox import _parse_config_fallback

    parsed = _parse_config_fallback(
        'root = "/tmp/top-inbox"\n'
        'default_profile = "work"\n'
        "\n"
        "[profiles.work]\n"
        'root = "/tmp/work-inbox"  # trailing comment\n'
        "default_category = 'experience'\n"
        "\n"
        "[profiles.personal]\n"
        'root = "/tmp/personal-inbox"\n'
    )
    assert parsed == {
        "root": "/tmp/top-inbox",
        "default_profile": "work",
        "profiles": {
            "work": {"root": "/tmp/work-inbox", "default_category": "experience"},
            "personal": {"root": "/tmp/personal-inbox"},
        },
    }
    try:
        _parse_config_fallback("[profiles.work]\n[profiles.work]\n")
    except ValueError as exc:
        assert "duplicate profile table" in str(exc)
    else:
        raise AssertionError("fallback parser should reject a repeated profile table")


def test_parse_batch_text_splits_paragraphs_and_ignores_comments():
    from musings_inbox.inbox import parse_batch_text

    raw = (
        "# editor instructions are ignored\n"
        "The workshop opens at nine. #routine\n"
        "\n"
        "\n"
        "Quiet mornings before the market wakes.\n"
        "  # a comment between paragraphs\n"
        "Fixed the glued index line.\n"
    )
    assert parse_batch_text(raw) == [
        "The workshop opens at nine. #routine",
        # A comment line inside a paragraph is skipped but does not split it.
        "Quiet mornings before the market wakes. Fixed the glued index line.",
    ]
    assert parse_batch_text("") == []
    assert parse_batch_text("# only comments\n\n# nothing else\n") == []


def test_parse_batch_text_joins_wrapped_lines():
    from musings_inbox.inbox import parse_batch_text

    raw = "A long thought that wraps\nacross two lines in the editor\nand keeps going.\n"
    assert parse_batch_text(raw) == [
        "A long thought that wraps across two lines in the editor and keeps going."
    ]


def test_add_many_assigns_sequential_ids(tmp_path):
    box = Inbox(tmp_path / "inbox")
    added = box.add_many("fact", [
        "The workshop opens at nine.",
        "The market bell rings at noon.",
    ], now=NOW)
    assert [e.entry_id for e in added] == ["20261023-01", "20261023-02"]
    assert [e.text for e in added] == [
        "The workshop opens at nine.",
        "The market bell rings at noon.",
    ]
    assert len(box.list_entries()) == 2
    assert box.verify()


def test_add_many_empty_writes_nothing(tmp_path):
    box = Inbox(tmp_path / "inbox")
    assert box.add_many("fact", []) == []
    assert not (tmp_path / "inbox").exists()


def test_add_collapses_newlines_and_repeated_whitespace(tmp_path):
    box = Inbox(tmp_path / "inbox")
    entry = box.add("fact", "First line\nsecond line\twith   spaces.", now=NOW)
    assert entry.text == "First line second line with spaces."
    lines = (box.root / "facts.md").read_text(encoding="utf-8").splitlines()
    assert lines[-1].endswith("First line second line with spaces.")
    assert box.verify()


def test_add_text_is_repeatable_cli(tmp_path, capsys):
    from musings_inbox.inbox import main

    root = str(tmp_path / "inbox")
    assert main(["--root", root, "add", "--type", "fact",
                 "--text", "The workshop opens at nine.",
                 "--text", "The market bell rings at noon."]) == 0
    out = capsys.readouterr().out
    assert "The workshop opens at nine." in out and "The market bell rings at noon." in out
    assert "added: 2" in out
    assert len(Inbox(tmp_path / "inbox").list_entries()) == 2


def test_add_stdin_cli(tmp_path, monkeypatch, capsys):
    import io

    from musings_inbox.inbox import main

    monkeypatch.setattr(sys, "stdin", io.StringIO(
        "The workshop opens at nine. #routine\n"
        "\n"
        "Quiet mornings before the market wakes.\n"
        "The kettle is already on.\n"
    ))
    root = str(tmp_path / "inbox")
    assert main(["--root", root, "add", "--type", "fact", "--stdin"]) == 0
    out = capsys.readouterr().out
    assert "added: 2" in out
    entries = Inbox(tmp_path / "inbox").list_entries()
    assert [e.text for e in entries] == [
        "The workshop opens at nine. #routine",
        "Quiet mornings before the market wakes. The kettle is already on.",
    ]


def test_add_stdin_empty_writes_nothing(tmp_path, monkeypatch, capsys):
    import io

    from musings_inbox.inbox import main

    monkeypatch.setattr(sys, "stdin", io.StringIO("# nothing but a comment\n"))
    root = str(tmp_path / "inbox")
    assert main(["--root", root, "add", "--type", "fact", "--stdin"]) == 0
    assert "no entries to add" in capsys.readouterr().out
    assert not (tmp_path / "inbox").exists()


def test_add_file_cli(tmp_path, capsys):
    from musings_inbox.inbox import main

    batch = tmp_path / "batch.md"
    batch.write_text(
        "# a morning's notes\n"
        "The workshop opens at nine.\n"
        "\n"
        "The market bell rings at noon.\n"
        "Bread is still warm then.\n"
        "\n"
        "Quiet evenings after the rain.\n",
        encoding="utf-8",
    )
    root = str(tmp_path / "inbox")
    assert main(["--root", root, "add", "--type", "experience", "--file", str(batch)]) == 0
    out = capsys.readouterr().out
    assert "added: 3" in out
    entries = Inbox(tmp_path / "inbox").list_entries()
    assert [e.category for e in entries] == ["experience"] * 3
    assert entries[1].text == "The market bell rings at noon. Bread is still warm then."


def test_add_file_missing_is_an_error(tmp_path, capsys):
    from musings_inbox.inbox import main

    root = str(tmp_path / "inbox")
    assert main(["--root", root, "add", "--type", "fact",
                 "--file", str(tmp_path / "no-such-file.md")]) == 1
    assert "error:" in capsys.readouterr().err
    assert not (tmp_path / "inbox").exists()


def _fake_editor(tmp_path, body: str) -> Path:
    """A fake $EDITOR: appends ``body`` to the file it is given."""
    script = tmp_path / "fake-editor.py"
    script.write_text(
        "import sys\n"
        "with open(sys.argv[1], 'a', encoding='utf-8') as fh:\n"
        f"    fh.write({body!r})\n",
        encoding="utf-8",
    )
    return script


def test_add_editor_cli(tmp_path, monkeypatch, capsys):
    from musings_inbox.inbox import main

    script = _fake_editor(tmp_path, "\nThe workshop opens at nine.\n\nQuiet mornings.\n")
    monkeypatch.delenv("VISUAL", raising=False)
    monkeypatch.setenv("EDITOR", f"{sys.executable} {script}")
    root = str(tmp_path / "inbox")
    assert main(["--root", root, "add", "--type", "fact", "--editor"]) == 0
    out = capsys.readouterr().out
    assert "added: 2" in out
    entries = Inbox(tmp_path / "inbox").list_entries()
    assert [e.text for e in entries] == [
        "The workshop opens at nine.",
        "Quiet mornings.",
    ]


def test_add_editor_empty_files_nothing(tmp_path, monkeypatch, capsys):
    from musings_inbox.inbox import main

    script = _fake_editor(tmp_path, "")
    monkeypatch.delenv("VISUAL", raising=False)
    monkeypatch.setenv("EDITOR", f"{sys.executable} {script}")
    root = str(tmp_path / "inbox")
    assert main(["--root", root, "add", "--type", "fact", "--editor"]) == 0
    assert "no entries to add" in capsys.readouterr().out
    assert not (tmp_path / "inbox").exists()


def test_add_editor_failure_files_nothing(tmp_path, monkeypatch, capsys):
    from musings_inbox.inbox import main

    monkeypatch.delenv("VISUAL", raising=False)
    monkeypatch.setenv("EDITOR", "false")
    root = str(tmp_path / "inbox")
    assert main(["--root", root, "add", "--type", "fact", "--editor"]) == 1
    assert "error:" in capsys.readouterr().err
    assert not (tmp_path / "inbox").exists()


def test_add_editor_missing_is_an_error(tmp_path, monkeypatch, capsys):
    from musings_inbox.inbox import main

    monkeypatch.delenv("VISUAL", raising=False)
    monkeypatch.setenv("EDITOR", "no-such-editor-xyz")
    root = str(tmp_path / "inbox")
    assert main(["--root", root, "add", "--type", "fact", "--editor"]) == 1
    assert "editor not found" in capsys.readouterr().err
    assert not (tmp_path / "inbox").exists()


def test_add_sources_are_mutually_exclusive(tmp_path, monkeypatch):
    import io

    import pytest

    from musings_inbox.inbox import main

    monkeypatch.setattr(sys, "stdin", io.StringIO("Some text.\n"))
    root = str(tmp_path / "inbox")
    with pytest.raises(SystemExit) as exc:
        main(["--root", root, "add", "--type", "fact",
              "--text", "One entry.", "--stdin"])
    assert exc.value.code == 2


def test_add_requires_exactly_one_source(tmp_path):
    import pytest

    from musings_inbox.inbox import main

    root = str(tmp_path / "inbox")
    with pytest.raises(SystemExit) as exc:
        main(["--root", root, "add", "--type", "fact"])
    assert exc.value.code == 2
    assert not (tmp_path / "inbox").exists()


def test_archive_moves_old_entries_and_updates_index(tmp_path):
    box = _seeded_inbox(tmp_path, name="inbox")
    result = box.archive("2026-10-23")
    assert [e.entry_id for e in result.archived] == ["20261022-01"]
    assert result.files == {"fact-2026-10.md": box.root / "archive" / "fact-2026-10.md"}
    assert not result.dry_run
    # The archived entry is gone from the live files and the index.
    assert "20261022-01" not in (box.root / "facts.md").read_text(encoding="utf-8")
    assert "20261022-01" not in (box.root / "index.md").read_text(encoding="utf-8")
    assert [e.entry_id for e in box.list_entries()] == ["20261023-01", "20261023-02"]
    # ... and present in the archive file, in the same line format.
    archived = (box.root / "archive" / "fact-2026-10.md").read_text(encoding="utf-8")
    assert archived.splitlines()[0] == "# Archived Facts — 2026-10"
    assert "- [20261022-01] 2026-10-22 09:00 — The workshop opens at nine. #routine" in archived
    assert box.verify()  # index and remaining content still agree


def test_archive_keeps_boundary_day(tmp_path):
    box = _seeded_inbox(tmp_path, name="inbox")
    result = box.archive("2026-10-22")
    assert result.archived == []
    assert not (box.root / "archive").exists()
    assert len(box.list_entries()) == 3


def test_archive_groups_by_month_and_category(tmp_path):
    box = Inbox(tmp_path / "inbox")
    box.add("fact", "October note one.", now=datetime(2026, 10, 20, 9, 0))
    box.add("fact", "October note two.", now=datetime(2026, 10, 21, 9, 0))
    box.add("fact", "November note.", now=datetime(2026, 11, 2, 9, 0))
    box.add("preference", "November preference.", now=datetime(2026, 11, 3, 9, 0))
    box.add("fact", "December note stays.", now=datetime(2026, 12, 1, 9, 0))
    result = box.archive("2026-12-01")
    assert len(result.archived) == 4
    assert sorted(result.files) == [
        "fact-2026-10.md",
        "fact-2026-11.md",
        "preference-2026-11.md",
    ]
    assert len((box.root / "archive" / "fact-2026-10.md").read_text(encoding="utf-8").splitlines()) == 3
    assert "November note." in (box.root / "archive" / "fact-2026-11.md").read_text(encoding="utf-8")
    assert [e.text for e in box.list_entries()] == ["December note stays."]


def test_archive_appends_to_existing_archive_file(tmp_path):
    box = _seeded_inbox(tmp_path, name="inbox")
    box.archive("2026-10-23")
    box.add("fact", "A later October note.", now=datetime(2026, 10, 15, 10, 0))
    result = box.archive("2026-10-23")
    assert len(result.archived) == 1
    lines = (box.root / "archive" / "fact-2026-10.md").read_text(encoding="utf-8").splitlines()
    assert lines.count("# Archived Facts — 2026-10") == 1  # header written once
    assert len(lines) == 3  # header + two archived entries
    assert box.verify()


def test_archive_dry_run_writes_nothing(tmp_path):
    box = _seeded_inbox(tmp_path, name="inbox")
    before = {name: p.read_bytes() for name, p in
              ((n, box.root / n) for n in ("facts.md", "preferences.md", "experience.md", "index.md"))}
    result = box.archive("2026-10-23", dry_run=True)
    assert result.dry_run
    assert [e.entry_id for e in result.archived] == ["20261022-01"]
    assert result.files == {"fact-2026-10.md": box.root / "archive" / "fact-2026-10.md"}
    assert not (box.root / "archive").exists()
    for name, data in before.items():
        assert (box.root / name).read_bytes() == data


def test_archive_nothing_to_archive_writes_nothing(tmp_path):
    box = _seeded_inbox(tmp_path, name="inbox")
    result = box.archive("2026-10-22")
    assert result.archived == [] and result.files == {}
    assert not (box.root / "archive").exists()


def test_archive_rejects_invalid_date(tmp_path):
    import pytest

    box = _seeded_inbox(tmp_path, name="inbox")
    with pytest.raises(ValueError):
        box.archive("2026-13-01")
    with pytest.raises(ValueError):
        box.archive("yesterday")


def test_archive_preserves_notes_and_index_header(tmp_path):
    box = _seeded_inbox(tmp_path, name="inbox")
    facts = box.root / "facts.md"
    facts.write_text(
        facts.read_text(encoding="utf-8") + "A hand-written note, not an entry.\n",
        encoding="utf-8",
    )
    box.archive("2026-10-23")
    text = facts.read_text(encoding="utf-8")
    assert text.splitlines() == ["# Facts", "A hand-written note, not an entry."]
    index = (box.root / "index.md").read_text(encoding="utf-8")
    assert index.startswith("# Index\n\n| ID | Time | Category | Summary |\n|---|---|---|---|\n")
    assert box.verify()


def test_archive_on_uninitialized_inbox_writes_nothing(tmp_path):
    box = Inbox(tmp_path / "inbox")
    result = box.archive("2026-10-23")
    assert result.archived == []
    assert not (tmp_path / "inbox").exists()


def test_archive_cli(tmp_path, capsys):
    from musings_inbox.inbox import main

    _seeded_inbox(tmp_path, name="inbox")
    root = str(tmp_path / "inbox")
    assert main(["--root", root, "archive", "--before", "2026-10-23"]) == 0
    out = capsys.readouterr().out
    assert "20261022-01 2026-10-22 09:00 [fact] The workshop opens at nine. #routine" in out
    assert "archive file: " in out and "fact-2026-10.md" in out
    assert "archived: 1" in out
    assert Inbox(tmp_path / "inbox").verify()
    assert len(Inbox(tmp_path / "inbox").list_entries()) == 2


def test_archive_cli_dry_run(tmp_path, capsys):
    from musings_inbox.inbox import main

    _seeded_inbox(tmp_path, name="inbox")
    root = str(tmp_path / "inbox")
    assert main(["--root", root, "archive", "--before", "2026-10-23", "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "dry run: no changes written" in out
    assert "archived: 1" in out
    assert not (tmp_path / "inbox" / "archive").exists()
    assert len(Inbox(tmp_path / "inbox").list_entries()) == 3


def test_archive_cli_requires_before(tmp_path):
    import pytest

    from musings_inbox.inbox import main

    _seeded_inbox(tmp_path, name="inbox")
    with pytest.raises(SystemExit) as exc:
        main(["--root", str(tmp_path / "inbox"), "archive"])
    assert exc.value.code == 2
    assert not (tmp_path / "inbox" / "archive").exists()


def test_archived_file_can_be_reimported(tmp_path):
    box = _seeded_inbox(tmp_path, name="inbox")
    box.archive("2026-10-23")
    result = box.import_entries(
        box.root / "archive" / "fact-2026-10.md", category="fact", dry_run=True
    )
    assert len(result.imported) == 1
    assert result.imported[0].text == "The workshop opens at nine. #routine"
    assert result.imported[0].timestamp == "2026-10-22 09:00"


def test_archive_category_filter(tmp_path):
    box = Inbox(tmp_path / "inbox")
    box.add("fact", "October fact.", now=datetime(2026, 10, 20, 9, 0))
    box.add("preference", "October preference.", now=datetime(2026, 10, 21, 9, 0))
    result = box.archive("2026-11-01", category="fact")
    assert [e.text for e in result.archived] == ["October fact."]
    assert sorted(result.files) == ["fact-2026-10.md"]
    # The preference is just as old, but the filter keeps it live.
    assert [e.text for e in box.list_entries()] == ["October preference."]
    assert not (box.root / "archive" / "preference-2026-10.md").exists()
    assert box.verify()


def test_archive_rejects_unknown_category(tmp_path):
    import pytest

    box = _seeded_inbox(tmp_path, name="inbox")
    with pytest.raises(ValueError):
        box.archive("2026-10-23", category="diary")
    assert not (box.root / "archive").exists()
    assert len(box.list_entries()) == 3


def test_archive_cli_category(tmp_path, capsys):
    from musings_inbox.inbox import main

    box = Inbox(tmp_path / "inbox")
    box.add("fact", "October fact.", now=datetime(2026, 10, 20, 9, 0))
    box.add("preference", "October preference.", now=datetime(2026, 10, 21, 9, 0))
    root = str(tmp_path / "inbox")
    assert main(["--root", root, "archive", "--before", "2026-11-01",
                 "--category", "preference"]) == 0
    out = capsys.readouterr().out
    assert "archived: 1" in out and "preference-2026-10.md" in out
    assert [e.text for e in Inbox(tmp_path / "inbox").list_entries()] == ["October fact."]


def test_unarchive_restores_entries_with_original_ids(tmp_path):
    box = _seeded_inbox(tmp_path, name="inbox")
    box.archive("2026-10-24")
    assert box.list_entries() == []
    result = box.unarchive()
    assert not result.dry_run
    assert [e.entry_id for e in result.restored] == [
        "20261022-01", "20261023-01", "20261023-02",
    ]
    assert sorted(result.files) == [
        "experience-2026-10.md", "fact-2026-10.md", "preference-2026-10.md",
    ]
    # Original IDs and timestamps are back, in the files and the index.
    assert [e.entry_id for e in box.list_entries()] == [
        "20261022-01", "20261023-01", "20261023-02",
    ]
    assert "| 20261022-01 | 2026-10-22 09:00 | fact |" in (
        box.root / "index.md").read_text(encoding="utf-8")
    # Archive files left holding only their header are removed.
    assert list((box.root / "archive").iterdir()) == []
    assert box.verify()


def test_unarchive_category_filter(tmp_path):
    box = _seeded_inbox(tmp_path, name="inbox")
    box.archive("2026-10-24")
    result = box.unarchive(category="fact")
    assert [e.entry_id for e in result.restored] == ["20261022-01"]
    assert [e.entry_id for e in box.list_entries()] == ["20261022-01"]
    # The other categories stay archived, files intact.
    assert (box.root / "archive" / "preference-2026-10.md").exists()
    assert (box.root / "archive" / "experience-2026-10.md").exists()
    assert not (box.root / "archive" / "fact-2026-10.md").exists()
    assert box.verify()


def test_unarchive_dry_run_writes_nothing(tmp_path):
    box = _seeded_inbox(tmp_path, name="inbox")
    box.archive("2026-10-23")
    before = {name: (box.root / name).read_bytes() for name in
              ("facts.md", "index.md", "archive/fact-2026-10.md")}
    result = box.unarchive(dry_run=True)
    assert result.dry_run
    assert [e.entry_id for e in result.restored] == ["20261022-01"]
    assert result.files == {"fact-2026-10.md": box.root / "archive" / "fact-2026-10.md"}
    assert [e.entry_id for e in box.list_entries()] == ["20261023-01", "20261023-02"]
    for name, data in before.items():
        assert (box.root / name).read_bytes() == data


def test_unarchive_nothing_writes_nothing(tmp_path):
    box = _seeded_inbox(tmp_path, name="inbox")
    result = box.unarchive()
    assert result.restored == [] and result.files == {}
    assert not (box.root / "archive").exists()
    assert len(box.list_entries()) == 3


def test_unarchive_on_uninitialized_inbox_writes_nothing(tmp_path):
    box = Inbox(tmp_path / "inbox")
    result = box.unarchive()
    assert result.restored == []
    assert not (tmp_path / "inbox").exists()


def test_unarchive_keeps_handwritten_archive_lines(tmp_path):
    box = _seeded_inbox(tmp_path, name="inbox")
    box.archive("2026-10-23")
    archive_file = box.root / "archive" / "fact-2026-10.md"
    archive_file.write_text(
        archive_file.read_text(encoding="utf-8") + "A hand-written note.\n",
        encoding="utf-8",
    )
    box.unarchive()
    # The entry line is gone, but the note keeps the file alive.
    assert archive_file.read_text(encoding="utf-8").splitlines() == [
        "# Archived Facts — 2026-10", "A hand-written note.",
    ]
    assert [e.entry_id for e in box.list_entries()] == [
        "20261022-01", "20261023-01", "20261023-02",
    ]


def test_unarchive_refuses_live_id_collision(tmp_path):
    import pytest

    box = _seeded_inbox(tmp_path, name="inbox")
    box.archive("2026-10-23")
    # Re-importing the archive file assigns a fresh ID, but a hand-copied
    # line brings the archived ID back live: unarchive must refuse.
    facts = box.root / "facts.md"
    facts.write_text(
        facts.read_text(encoding="utf-8")
        + "- [20261022-01] 2026-10-22 09:00 — The workshop opens at nine. #routine\n",
        encoding="utf-8",
    )
    index = box.root / "index.md"
    index.write_text(
        index.read_text(encoding="utf-8")
        + "| 20261022-01 | 2026-10-22 09:00 | fact | The workshop opens at nine. #routine |\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="20261022-01"):
        box.unarchive()
    # Nothing moved: the archive file still holds its entry.
    assert "20261022-01" in (box.root / "archive" / "fact-2026-10.md").read_text(
        encoding="utf-8")


def test_unarchive_refuses_malformed_archive_line(tmp_path):
    import pytest

    box = _seeded_inbox(tmp_path, name="inbox")
    box.archive("2026-10-23")
    archive_file = box.root / "archive" / "fact-2026-10.md"
    archive_file.write_text(
        archive_file.read_text(encoding="utf-8") + "- [20261022-02] not a timestamp\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="malformed entry line"):
        box.unarchive()
    assert [e.entry_id for e in box.list_entries()] == ["20261023-01", "20261023-02"]


def test_unarchive_refuses_entry_outside_file_month(tmp_path):
    import pytest

    box = _seeded_inbox(tmp_path, name="inbox")
    box.archive("2026-10-23")
    archive_file = box.root / "archive" / "fact-2026-10.md"
    archive_file.write_text(
        archive_file.read_text(encoding="utf-8")
        + "- [20261105-01] 2026-11-05 09:00 — A November line in an October file.\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="outside the file's month"):
        box.unarchive()
    assert [e.entry_id for e in box.list_entries()] == ["20261023-01", "20261023-02"]


def test_unarchive_rejects_unknown_category(tmp_path):
    import pytest

    box = _seeded_inbox(tmp_path, name="inbox")
    box.archive("2026-10-23")
    with pytest.raises(ValueError):
        box.unarchive(category="diary")
    assert (box.root / "archive" / "fact-2026-10.md").exists()


def test_unarchive_cli(tmp_path, capsys):
    from musings_inbox.inbox import main

    _seeded_inbox(tmp_path, name="inbox")
    root = str(tmp_path / "inbox")
    assert main(["--root", root, "archive", "--before", "2026-10-23"]) == 0
    capsys.readouterr()
    assert main(["--root", root, "unarchive"]) == 0
    out = capsys.readouterr().out
    assert "20261022-01 2026-10-22 09:00 [fact] The workshop opens at nine. #routine" in out
    assert "unarchived: 1" in out
    assert len(Inbox(tmp_path / "inbox").list_entries()) == 3
    assert Inbox(tmp_path / "inbox").verify()


def test_unarchive_cli_dry_run(tmp_path, capsys):
    from musings_inbox.inbox import main

    _seeded_inbox(tmp_path, name="inbox")
    root = str(tmp_path / "inbox")
    assert main(["--root", root, "archive", "--before", "2026-10-23"]) == 0
    capsys.readouterr()
    assert main(["--root", root, "unarchive", "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "dry run: no changes written" in out
    assert "unarchived: 1" in out
    assert len(Inbox(tmp_path / "inbox").list_entries()) == 2
    assert (tmp_path / "inbox" / "archive" / "fact-2026-10.md").exists()


def test_ci_matrix_covers_python_313_and_ruff():
    """CI hygiene: the workflow tests Python 3.10-3.13 and runs ruff."""
    workflow = (REPO_ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    for version in ("3.10", "3.11", "3.12", "3.13"):
        assert f'"{version}"' in workflow, f"CI matrix is missing Python {version}"
    assert "ruff check src tests examples" in workflow, "CI has no ruff lint step"


def test_ruff_rules_are_declared_in_pyproject():
    """CI hygiene: the ruff rule set is explicit, not left to ruff defaults."""
    pyproject = (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert "[tool.ruff]" in pyproject, "pyproject.toml has no [tool.ruff] section"
    assert 'target-version = "py310"' in pyproject, "ruff target-version must match requires-python"
    assert "[tool.ruff.lint]" in pyproject, "pyproject.toml has no [tool.ruff.lint] section"
    for rule in ('"E"', '"F"', '"W"', '"I"', '"UP"', '"B"'):
        assert rule in pyproject, f"ruff select is missing {rule}"


def test_dev_dependencies_cover_ci_tools():
    """CI hygiene: pytest and ruff are installable via the dev extra."""
    pyproject = (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert "[project.optional-dependencies]" in pyproject
    assert 'dev = ["pytest", "ruff"]' in pyproject


def _load_benchmark():
    """Load benchmarks/benchmark.py as a module (it is a script, not a package)."""
    import importlib.util

    path = REPO_ROOT / "benchmarks" / "benchmark.py"
    spec = importlib.util.spec_from_file_location("musings_benchmark", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_benchmark_corpus_is_deterministic_and_fictional():
    bench = _load_benchmark()
    first = bench.generate_corpus(40)
    assert first == bench.generate_corpus(40), "same count must give the same corpus"
    assert [when for _cat, when, _text in first] == sorted(
        when for _cat, when, _text in first
    ), "corpus timestamps must be chronological"
    counts = {}
    for category, _when, text in first:
        counts[category] = counts.get(category, 0) + 1
        assert text.startswith("Benchmark entry"), "corpus entries must be marked fictional"
        assert "#" in text, "every corpus entry carries a #tag for tag-filter timing"
    assert counts == {cat: 10 for cat in ("fact", "preference", "experience", "material")}


def test_benchmark_small_run_reports_every_operation():
    bench = _load_benchmark()
    report = bench.run_benchmark(entries=240, repeats=1)
    assert report["entries"] == 240
    expected = {
        "list_all", "list_category", "list_tag", "list_page",
        "search_plain", "search_regex", "search_filtered", "stats",
        "export_markdown", "export_json", "export_csv", "export_html",
        "verify", "doctor", "add_single",
    }
    assert set(report["operations"]) == expected
    ops = report["operations"]
    # Result counts prove each timed operation did the real work;
    # timings themselves are machine-dependent and never asserted.
    assert ops["list_all"]["result"] == 240
    assert ops["stats"]["result"] == 240
    assert ops["list_category"]["result"] == 60
    assert ops["list_page"]["result"] == 50
    assert ops["search_plain"]["result"] > 0
    assert ops["search_filtered"]["result"] > 0
    assert ops["doctor"]["result"] == 1, "benchmark inbox must be healthy"
    assert ops["add_single"]["result"] == bench.ADD_SAMPLES
    for data in ops.values():
        assert data["median_ms"] >= 0 and data["min_ms"] >= 0
    assert set(report["file_sizes"]) == {
        "facts.md", "preferences.md", "experience.md", "materials.md", "index.md",
    }
    assert all(size > 0 for size in report["file_sizes"].values())


def test_benchmark_builds_valid_10000_entry_inbox(tmp_path):
    bench = _load_benchmark()
    box = bench.build_inbox(tmp_path / "inbox", bench.generate_corpus(10000))
    assert box.verify(), "10,000-entry benchmark inbox must verify"
    stats = box.stats()
    assert stats.total == 10000
    assert stats.by_category == {
        "fact": 2500, "preference": 2500, "experience": 2500, "material": 2500,
    }
    assert len(box.list_entries(tag="routine")) == 2000
    assert box.doctor().ok


def test_performance_doc_documents_method_and_reproduction():
    doc = (REPO_ROOT / "docs" / "performance.md").read_text(encoding="utf-8")
    assert "10,000" in doc, "performance doc must state the benchmark scale"
    assert "benchmarks/benchmark.py" in doc, "performance doc must show how to reproduce"
    assert "Methodology" in doc
    for operation in ("list_all", "search_plain", "stats", "doctor", "add_single"):
        assert operation in doc, f"performance doc is missing {operation}"
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    assert "docs/performance.md" in readme, "README must point at the performance doc"
