# Career Intelligence

[![CI](https://github.com/madicherla-kanthi-kiran/career-intelligence/actions/workflows/ci.yml/badge.svg)](https://github.com/madicherla-kanthi-kiran/career-intelligence/actions/workflows/ci.yml) [![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
A local, read-only career dashboard and next-action engine for a single
job hunt: a daily application target, an assessment queue, exam deadlines,
project and portfolio health, study progress, and freelancing next steps —
all in one place. Owner/profile labels and every source path are
configuration, so no personal data is baked into the code.

It reads the real files that already track this work. It invents nothing:
a missing source becomes a visible warning, listed pay stays labelled as
listed pay, and private detail (e-mails, URLs, confirmation ids) is
stripped before anything renders.

## What it does

- **Applications** — parses the job tracker markdown (both table shapes it
  uses), de-duplicates company + role + date, counts today / last 7 days /
  by portal / by region (South India, remote, other), normalises listed
  pay to an approximate monthly range, and flags rows marked "verify".
- **Assessment queue** — extracts requested skills assessments, AI
  interviews and screeners from application rows and pending notes,
  de-duplicated and oldest-first, because assessments are what turn
  applications into interview calls.
- **Deadlines** — upcoming apply-by dates from the tracker plus an
  optional user-maintained `data/deadlines.json` for exams and
  assignments, with overdue / today / upcoming status.
- **Project health** — scores every local project folder out of 100
  (README, tests, license, CI, docs/examples, recent activity) and names
  the first gap to fix.
- **Portfolio health** — checks key pages exist and that local links in
  the HTML resolve on disk. This is a filesystem check only; the live
  site still gets opened and tapped before it is called verified.
- **Study + freelancing** — next unchecked lesson from the study progress
  file and the gig list from the freelancing plan.
- **Next actions** — one ranked list across all of the above: due-today
  deadlines first, then the assessment queue, the daily application gap,
  safety checks, portfolio fixes, the weakest project, study, freelancing.

## Quick start

No dependencies — Python 3.10+ standard library only, no network calls.

```bash
cd career-intelligence
python3 -m career_intelligence summary     # brief in the terminal
python3 -m career_intelligence next        # ranked next actions only
python3 -m career_intelligence dashboard   # writes output/dashboard.html
python3 -m career_intelligence serve       # http://127.0.0.1:8765/
python3 -m career_intelligence json        # full report as JSON
python3 -m career_intelligence check       # exit 1 if a deadline is overdue/due today
make test                                  # run the test suite
```

Useful flags: `--today YYYY-MM-DD` replays the report as of a date,
`--workspace PATH` points at a different workspace root (or set
`CAREER_WORKSPACE`), `--config PATH` loads a config file
(see `config.example.json`).

The dashboard is a single self-contained HTML file — dark, responsive,
works offline, with a live filter for recent applications. The local
server also exposes `/api/summary.json` and `/healthz`.

## Configuration

Defaults match this workspace layout:

| Source | Default path |
|---|---|
| Job tracker | `~/workspace/power-setup/JOB_APPLICATION_TRACKER.md` |
| Projects | `~/workspace/projects/` |
| Portfolio | `~/workspace/projects/portfolio/` |
| Study progress | `~/workspace/goals/c-coding-for-placements/files/CPP_PROGRESS.md` |
| Freelancing plan | `~/workspace/power-setup/FREELANCING_PLAN.md` |
| Deadlines | `./data/deadlines.json` (optional, git-ignored) |

Copy `config.example.json` to `config.json` to override the workspace,
daily target, or any individual path. Copy
`data/deadlines.example.json` to `data/deadlines.json` and list real exam
and assignment deadlines there; that file is git-ignored because it is
personal scheduling data.

## Design principles

- **Honest counts.** Only rows that exist in the tracker are counted;
  duplicates are removed, never padded.
- **Read-only.** Source files are never modified.
- **Private by default.** The server binds to `127.0.0.1`; e-mails, URLs
  and long ids are stripped from rendered output; personal deadline and
  config files are git-ignored.
- **Graceful.** Every source is optional. Missing files produce warnings
  in the report, not crashes or made-up numbers.
- **Safety notes stay visible.** Unusually high listed pay is flagged for
  verification, and the dashboard reminds you to never pay a fee to apply
  or join. Assessment preparation happens before the attempt; attempts
  are always your own work.

## Project layout

```
career_intelligence/
  models.py     dataclasses for applications, assessments, deadlines, actions
  parsers.py    tracker / checklist / deadlines parsing, pay + region logic
  health.py     project-folder scoring and portfolio link checks
  engine.py     report assembly and the next-action ranking
  dashboard.py  self-contained HTML rendering (escaped, offline)
  cli.py        summary / next / json / dashboard / serve / check
tests/          unittest suite with synthetic fixtures
docs/           architecture notes
data/           deadlines example (real file is git-ignored)
```

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for how the pieces fit
together and how the ranking works.

## Tests

16 tests.


```bash
python3 -m unittest discover -s tests -v
```

Tests use synthetic fixtures only — never a real tracker — and cover
date/pay/region parsing, de-duplication, assessment extraction, privacy
sanitising, missing-source behaviour, project scoring, dashboard
rendering, and the local HTTP server.

## Zero-cost mode

Report caching keyed on source files, single-file static export for
free hosting, and bundled sample data — see
[docs/FREE_TIER.md](docs/FREE_TIER.md).

## License

MIT — see [LICENSE](LICENSE).
