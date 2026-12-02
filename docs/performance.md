# Performance

musings-inbox stores everything as plain Markdown and answers queries
with linear scans — no database, no binary index. That is a deliberate
trade: the files stay readable and portable forever, and in exchange
every operation costs time proportional to the size of the inbox. This
page measures what that trade actually costs at life-log scale, so the
claim "fast enough" is a number, not an adjective.

10,000 entries is a heavy personal log: at 5 entries a day it takes
about five and a half years to accumulate; at 20 a day, about sixteen
months. The benchmark also runs at 1,000 and 50,000 entries to show
how the costs scale.

## Reproduce it

```bash
python3 benchmarks/benchmark.py                      # 10,000 entries, 3 repeats
python3 benchmarks/benchmark.py --entries 50000      # larger scale
python3 benchmarks/benchmark.py --json results.json  # machine-readable report
```

The benchmark is standard-library only, like the core it measures. It
builds its inbox in a temporary directory and deletes it afterwards;
your own inbox is never touched.

## Methodology

- **Deterministic fictional corpus.** Entries are generated from fixed
  templates (invented workshops, markets, libraries — no real log
  content), rotating through the four categories and five `#tags`,
  with timestamps advancing by a fixed 105-minute step. The same entry
  count always produces byte-identical files, so runs are comparable
  across machines and versions. Entry texts are roughly 70 characters;
  longer entries cost proportionally more to parse.
- **Setup is excluded, validity is not.** The five files are written
  directly (the layout `add` would have produced: same headers, entry
  lines, per-day IDs, index rows), then `verify()` and `doctor()` must
  both pass before anything is timed. A benchmark that times an
  invalid inbox would measure the wrong thing.
- **Median of repeats.** Each operation runs 3 times under
  `time.perf_counter()`; the table reports the median and the minimum.
  Every timed call also returns a result count (entries listed, hits
  found, characters exported), so a fast-but-wrong run cannot hide.
- **`add` is measured last, at full size.** Appends mutate the inbox,
  and their cost grows with the index (each `add` scans the index to
  assign the next per-day ID, then read-back-verifies). The figure is
  the mean of 20 single appends against the full 10,000-entry inbox.
- **Warm cache.** Files are read repeatedly from a temporary directory,
  so the numbers reflect parsing and formatting cost, not cold-disk
  latency. Treat them as a reference point for your own run, not a
  guarantee for other hardware.

## Reference results (10,000 entries)

Measured 2026-12-03 on Linux x86_64, Python 3.12.3. The inbox on disk
is 2,133 KiB across the five files (index 1,092 KiB; each category
file roughly 270 KiB).

| Operation | Median (ms) | Min (ms) | Result |
|---|---:|---:|---:|
| list_all | 58.1 | 56.9 | 10,000 entries |
| list_category | 12.6 | 12.6 | 2,500 entries |
| list_tag | 49.0 | 48.5 | 2,000 entries |
| list_page | 53.2 | 52.8 | 50 entries |
| search_plain | 11.3 | 11.2 | 1,667 hits |
| search_regex | 26.0 | 25.9 | 3,334 hits |
| search_filtered | 3.8 | 3.8 | 279 hits |
| stats | 64.5 | 59.0 | 10,000 entries |
| export_markdown | 69.7 | 60.7 | 1,152,577 chars |
| export_json | 110.7 | 106.6 | 1,902,556 chars |
| export_csv | 73.7 | 70.6 | 1,092,586 chars |
| export_html | 71.0 | 70.1 | 1,603,600 chars |
| verify | 53.6 | 53.2 | 5 files |
| doctor | 100.1 | 99.3 | healthy |
| add_single | 3.8 | — | mean of 20 appends |

Every operation finishes well inside interactive latency: the slowest
(`export_json`, which formats a 1.9 MB document) takes about a tenth
of a second, and filing a new entry takes under 4 ms.

## How it scales

Median milliseconds at three scales (same machine and method):

| Operation | 1,000 | 10,000 | 50,000 |
|---|---:|---:|---:|
| list_all | 5.8 | 58.1 | 323.7 |
| search_plain | 1.5 | 11.3 | 58.9 |
| stats | 6.7 | 64.5 | 334.5 |
| export_json | 10.2 | 110.7 | 575.1 |
| doctor | 10.6 | 100.1 | 513.7 |
| add_single | 1.1 | 3.8 | 14.9 |

Costs grow roughly linearly with entry count, as expected from linear
scans. Even at 50,000 entries — about 27 years at 5 entries a day —
the slowest operation stays under 0.6 seconds.

## Reading the numbers

- **Category filters are the cheapest lever.** `list_category` reads
  one file instead of four and costs about a fifth of `list_all`.
  `search_filtered` (category + date range) is the cheapest search
  because most lines are rejected before any parsing.
- **Plain search beats listing.** `search_plain` matches substrings
  line by line without constructing or sorting entries, so it is
  about five times faster than `list_all`. Regex search costs roughly
  twice plain search; tag filtering costs nearly as much as a full
  list because every entry's tags are parsed.
- **Pagination saves output, not scanning.** `list_page` costs about
  the same as `list_all`: the filtered list is parsed and sorted
  before the page is sliced. `--limit` / `--offset` keep responses
  small; they do not make the query itself cheaper.
- **`doctor` is the most expensive read.** It parses every entry and
  index row and fingerprints every file — that thoroughness is the
  point of a health check, and at 100 ms for 10,000 entries it is
  cheap insurance.
- **Exports are output-bound.** JSON is the slowest export because it
  produces the largest document; all four formats scale with the size
  of what they write.
- **`add` stays interactive.** Appending scans the index (about 1 MB
  at 10,000 entries) to assign the next ID: 3.8 ms at 10,000 entries,
  14.9 ms at 50,000. Filing an entry never feels slow at these scales.

## Practical guidance

- **No tuning is needed for a personal log.** At any plausible
  life-log size, every command answers in well under a second.
- **Archive to keep the live files small.** `archive --before` moves
  old entries out of the five live files; every operation above then
  scans only what remains live. Archiving yearly keeps a decade-long
  log at one-year scan costs.
- **Know the design's limit.** Linear scans are the price of plain,
  portable Markdown. If an inbox ever reached hundreds of thousands
  of entries with sub-second interactive queries required, the format
  — not a tuning knob — would need to change. The benchmark exists so
  that day, if it comes, is visible in numbers first.
