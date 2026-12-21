# Architecture

## Flow

```
real local files ──► parsers.py ──► engine.build_report() ──► cli.py (terminal / JSON)
(tracker, study,        │                    │                dashboard.py (HTML)
 freelancing,           ▼                    ▼                local HTTP server
 deadlines.json,    health.py          next_actions()
 projects/,         (project +
 portfolio/)         portfolio)
```

Everything is read-only and offline. The only writes are the generated
dashboard file and whatever the user explicitly maintains
(`config.json`, `data/deadlines.json`).

## Parsing rules worth knowing

- The tracker has two table shapes: an early
  `Date | Company | Role | Deadline | Status | Notes` table and dated
  batch tables `Company | Role | Location | Pay | Portal / apply-by`
  under `## Batch YYYY-MM-DD` headings. The parser tracks the current
  heading date and header row, so both shapes land in one model.
- De-duplication key is company + role + applied date, so a re-listed
  role submitted twice on the same day counts once.
- Assessment extraction trusts only explicit shapes: `SKILLS ASSESSMENT
  REQUESTED` / `AI INTERVIEW REQUESTED` in a row, a list after
  "skills assessments …", `Name AI interview`, slash lists of earlier
  assessments, and `Name … screener`. Ambiguous mentions are skipped
  rather than guessed, and entries merge across spellings
  (`Reducate` / `Reducate.ai`, `Cavius` / `Cavius Technologies`).
- Pay normalisation handles `Rs25-30k/mo`, `Rs1,00,000/mo`,
  `Rs3.5-6 LPA`, `Rs2M-3M/yr`. It is an approximation of *listed* pay;
  the original text and any "verify" flag stay visible.
- Region classification is South India city names first, then
  remote/WFH, else other — matching the search preference order.
- Sanitising strips e-mails, URLs and long hex ids from every string
  that can reach the dashboard or JSON.

## Next-action ranking

Priority bands, highest first:

| Band | Action |
|---|---|
| 100 | Overdue exam/assignment deadline |
| 98 | Deadline due today |
| 87–90 | Deadline within 3 days (prepare) |
| 76–85 | Assessment queue, oldest first (top 10) |
| 80 | Daily application gap |
| 70 | Broken local portfolio links |
| 60 | Verify unusually high listed pay |
| 55 | Weakest project below 70/100, first gap named |
| 50 | Next study lesson |
| 40 | One freelancing pitch |

Apply-by dates from the tracker are shown as information only — the
application is already submitted, so they never become urgent actions.

## Project health scoring

README 25 · tests 25 · license 15 · CI 15 · docs/examples 10 ·
changed in the last 30 days 10. The score describes the local folder;
it does not claim anything about a deployed site.

## Failure behaviour

Every source is optional. A missing or unreadable file adds a warning to
the report and contributes empty data. `check` exits non-zero only for
real overdue/due-today deadlines, so it can gate a morning routine or a
scheduled job without crying wolf over listing expiry dates.
