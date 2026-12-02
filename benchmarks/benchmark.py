#!/usr/bin/env python3
"""Benchmark musings-inbox at scale (default: a 10,000-entry inbox).

The corpus is fully fictional and deterministic: the same entry count
always produces byte-identical inbox files, so runs are comparable
across machines and versions. The inbox is built by writing the five
Markdown files directly (setup cost is not part of the measurements),
then proven valid with ``verify()`` / ``doctor()`` before anything is
timed. Read operations are timed over several repeats and reported as
median/min milliseconds; single-entry ``add`` latency is measured last,
against the full-size inbox, because appends are the one operation
whose cost grows with the index.

Usage:
    python3 benchmarks/benchmark.py [--entries 10000] [--repeats 3]
    python3 benchmarks/benchmark.py --json results.json

Standard library only, like the core it measures. See
docs/performance.md for methodology and reference numbers.
"""
from __future__ import annotations

import argparse
import json
import platform
import statistics
import sys
import tempfile
import time
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from musings_inbox.inbox import CATEGORIES, Inbox  # noqa: E402

CATEGORY_ORDER = ("fact", "preference", "experience", "material")
TAGS = ("routine", "reading", "travel", "food", "灵感")
# Fictional sentence templates. Every entry names its own index so search
# hits are countable, and the rotating nouns keep substring / regex
# searches selective instead of matching the whole corpus.
TEMPLATES = (
    "Benchmark entry {i}: the fictional workshop opens at nine. #{tag}",
    "Benchmark entry {i}: the fictional night market opens at six. #{tag}",
    "Benchmark entry {i}: a fictional field guide lists harbour birds. #{tag}",
    "Benchmark entry {i}: the fictional library extends its hours. #{tag}",
    "Benchmark entry {i}: a fictional train timetable changes in spring. #{tag}",
    "Benchmark entry {i}: the fictional bakery tests a new recipe. #{tag}",
)
START = datetime(2025, 1, 6, 9, 0)
STEP = timedelta(minutes=105)  # ~14 entries/day; 10,000 entries span ~2 years
ADD_SAMPLES = 20


def generate_corpus(count: int) -> list[tuple[str, datetime, str]]:
    """Return ``count`` fictional (category, timestamp, text) entries.

    Deterministic and chronological: categories and tags rotate, and
    timestamps advance by a fixed step, so two calls with the same
    count return identical corpora.
    """
    if count < 1:
        raise ValueError(f"entry count must be positive, got {count}")
    corpus: list[tuple[str, datetime, str]] = []
    for i in range(count):
        category = CATEGORY_ORDER[i % len(CATEGORY_ORDER)]
        when = START + STEP * i
        text = TEMPLATES[i % len(TEMPLATES)].format(i=i, tag=TAGS[i % len(TAGS)])
        corpus.append((category, when, text))
    return corpus


def build_inbox(root: Path, corpus: list[tuple[str, datetime, str]]) -> Inbox:
    """Write the five inbox files for ``corpus`` and prove them valid.

    Files are written directly (not via ``Inbox.add``) so setup stays
    fast at 10,000 entries; the layout is exactly what ``add`` would
    have produced — same headers, entry lines, per-day IDs, and index
    rows — and ``verify()`` plus ``doctor()`` must both pass, or the
    benchmark refuses to time an invalid inbox.
    """
    root.mkdir(parents=True, exist_ok=True)
    per_day: dict[str, int] = {}
    by_category: dict[str, list[str]] = {cat: [] for cat in CATEGORY_ORDER}
    index_rows: list[str] = []
    for category, when, text in corpus:
        day = when.strftime("%Y%m%d")
        per_day[day] = per_day.get(day, 0) + 1
        entry_id = f"{day}-{per_day[day]:02d}"
        stamp = when.strftime("%Y-%m-%d %H:%M")
        by_category[category].append(f"- [{entry_id}] {stamp} — {text}")
        summary = text[:60].replace("|", "/")
        index_rows.append(f"| {entry_id} | {stamp} | {category} | {summary} |")
    for category, filename in CATEGORIES.items():
        title = filename.removesuffix(".md").title()
        lines = [f"# {title}", *by_category[category]]
        (root / filename).write_text("\n".join(lines) + "\n", encoding="utf-8")
    header = ["# Index", "", "| ID | Time | Category | Summary |", "|---|---|---|---|"]
    (root / "index.md").write_text("\n".join(header + index_rows) + "\n", encoding="utf-8")
    box = Inbox(root)
    box.verify()
    report = box.doctor()
    if not report.ok:
        problems = "; ".join(issue.message for issue in report.issues)
        raise RuntimeError(f"benchmark inbox failed doctor: {problems}")
    return box


def _timed(fn: Callable[[], int], repeats: int) -> dict:
    """Run ``fn`` ``repeats`` times; report median/min ms and its result.

    ``fn`` returns an integer (a count or a length) so every timed run
    also proves the operation did the expected amount of work.
    """
    samples: list[float] = []
    result = 0
    for _ in range(repeats):
        start = time.perf_counter()
        result = fn()
        samples.append((time.perf_counter() - start) * 1000)
    return {
        "median_ms": round(statistics.median(samples), 3),
        "min_ms": round(min(samples), 3),
        "result": result,
    }


def run_benchmark(entries: int = 10000, repeats: int = 3, root: Path | None = None) -> dict:
    """Build an ``entries``-entry inbox and time the core operations.

    Returns a JSON-serializable dict: corpus size, file sizes, and one
    entry per operation with median/min milliseconds over ``repeats``
    runs plus the operation's result count. ``add`` is timed last (it
    mutates the inbox) as ``ADD_SAMPLES`` single appends.
    """
    if repeats < 1:
        raise ValueError(f"repeats must be positive, got {repeats}")
    corpus = generate_corpus(entries)
    own_root = root is None
    if own_root:
        tmp = tempfile.TemporaryDirectory(prefix="musings-inbox-benchmark-")
        root = Path(tmp.name) / "inbox"
    try:
        box = build_inbox(root, corpus)
        mid_offset = max(0, entries // 2)
        # Middle third of the corpus span, so the filtered search is
        # selective at every scale (a fixed day range would fall
        # outside a small corpus entirely).
        range_since = corpus[entries // 3][1].strftime("%Y-%m-%d")
        range_until = corpus[(2 * entries) // 3][1].strftime("%Y-%m-%d")
        operations = {
            "list_all": lambda: len(box.list_entries()),
            "list_category": lambda: len(box.list_entries(category="fact")),
            "list_tag": lambda: len(box.list_entries(tag="routine")),
            "list_page": lambda: len(box.list_entries(limit=50, offset=mid_offset)),
            "search_plain": lambda: len(box.search("workshop")),
            "search_regex": lambda: len(box.search("workshop|market", regex=True)),
            "search_filtered": lambda: len(
                box.search("workshop", category="fact", since=range_since, until=range_until)
            ),
            "stats": lambda: box.stats().total,
            "export_markdown": lambda: len(box.export(format="markdown")),
            "export_json": lambda: len(box.export(format="json")),
            "export_csv": lambda: len(box.export(format="csv")),
            "export_html": lambda: len(box.export(format="html")),
            "verify": lambda: len(box.verify()),
            "doctor": lambda: int(box.doctor().ok),
        }
        results = {name: _timed(fn, repeats) for name, fn in operations.items()}
        add_base = corpus[-1][1] + timedelta(days=1)
        add_start = time.perf_counter()
        for i in range(ADD_SAMPLES):
            box.add("fact", f"Benchmark append {i}: timed single add. #routine",
                    now=add_base + timedelta(minutes=i))
        add_total_ms = (time.perf_counter() - add_start) * 1000
        results["add_single"] = {
            "median_ms": round(add_total_ms / ADD_SAMPLES, 3),
            "min_ms": round(add_total_ms / ADD_SAMPLES, 3),
            "result": ADD_SAMPLES,
            "note": f"mean of {ADD_SAMPLES} appends against the full inbox",
        }
        return {
            "entries": entries,
            "repeats": repeats,
            "python": platform.python_version(),
            "platform": platform.platform(),
            "file_sizes": {
                name: (root / name).stat().st_size
                for name in (*CATEGORIES.values(), "index.md")
            },
            "operations": results,
        }
    finally:
        if own_root:
            tmp.cleanup()


def format_markdown(report: dict) -> str:
    """Render a benchmark report as a Markdown table."""
    lines = [
        f"musings-inbox benchmark: {report['entries']} entries, "
        f"{report['repeats']} repeats, Python {report['python']}",
        "",
        "| Operation | Median (ms) | Min (ms) | Result |",
        "|---|---:|---:|---:|",
    ]
    for name, data in report["operations"].items():
        lines.append(f"| {name} | {data['median_ms']} | {data['min_ms']} | {data['result']} |")
    total_kib = sum(report["file_sizes"].values()) / 1024
    lines.append("")
    lines.append(f"Inbox size on disk: {total_kib:.1f} KiB across the five files.")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Benchmark musings-inbox at scale.")
    parser.add_argument("--entries", type=int, default=10000,
                        help="fictional entries to generate (default: 10000)")
    parser.add_argument("--repeats", type=int, default=3,
                        help="timed repeats per operation (default: 3)")
    parser.add_argument("--json", type=Path, default=None,
                        help="also write the full report as JSON to this path")
    args = parser.parse_args(argv)
    report = run_benchmark(entries=args.entries, repeats=args.repeats)
    print(format_markdown(report), end="")
    if args.json is not None:
        args.json.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                             encoding="utf-8")
        print(f"JSON report written to {args.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
