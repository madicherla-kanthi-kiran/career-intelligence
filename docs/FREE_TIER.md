# Running at zero cost

Career Intelligence is local and read-only; it never needed a paid
service. `career_intelligence.free_tier` makes the free path easy:

- **`ReportCache` / `cached_report`** — the built report is cached in
  one JSON file, keyed on the size and modification time of its
  source files. Repeat views are instant; editing the tracker
  invalidates the cache automatically. A corrupt cache is a miss,
  never a crash.
- **`export_static`** — renders the dashboard to a single
  self-contained HTML file that can be opened from disk or dropped
  on any free static host. No server process, no database, no
  external assets.
- **`sample_deadlines`** — bundled example data so a fresh clone
  shows a working dashboard offline, with no personal data.

```python
from pathlib import Path
from career_intelligence.free_tier import ReportCache, cached_report, export_static

cache = ReportCache(Path("output/report-cache.json"))
report, from_cache = cached_report(cache, [tracker_path], build)
export_static(report, Path("output/index.html"))
```

Nothing here sends data anywhere. If the static export is published,
remember it contains whatever the report contains — check it first.
