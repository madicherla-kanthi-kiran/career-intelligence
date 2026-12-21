"""Self-contained HTML dashboard. No external assets, works offline.

All dynamic text is HTML-escaped; source data was already sanitised by the
parsers (no e-mails, URLs or confirmation ids reach this layer).
"""
from __future__ import annotations

import html
import json


def e(value) -> str:
    return html.escape(str(value if value is not None else ""), quote=True)


def _bars(data: dict, limit: int = 14) -> str:
    items = list(data.items())[-limit:]
    if not items:
        return '<p class="muted">No data yet.</p>'
    peak = max(v for _, v in items) or 1
    rows = "".join(
        f'<div class="bar-row"><span class="bar-label">{e(k)}</span>'
        f'<span class="bar-track"><span class="bar-fill" style="width:{max(v / peak * 100, 2):.0f}%"></span></span>'
        f'<span class="bar-value">{e(v)}</span></div>'
        for k, v in items)
    return f'<div class="bars">{rows}</div>'


def _table(headers: list[str], rows: list[list], empty: str) -> str:
    if not rows:
        return f'<p class="muted">{e(empty)}</p>'
    head = "".join(f"<th>{e(h)}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in row) + "</tr>" for row in rows)
    return f'<div class="table-wrap"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def _badge(text: str, cls: str = "") -> str:
    return f'<span class="badge {cls}">{e(text)}</span>'


def render_dashboard(report: dict) -> str:
    apps = report["applications"]
    today_pct = min(100, round(apps["today"] / max(apps["daily_target"], 1) * 100))
    overdue = sum(1 for d in report["deadlines"] if d["status"] == "overdue")
    due_soon = sum(1 for d in report["deadlines"] if 0 <= d["days_left"] <= 7)
    avg_health = (round(sum(p["score"] for p in report["projects"]) / len(report["projects"]))
                  if report["projects"] else 0)

    cards = [
        ("Applications today", f"{apps['today']} / {apps['daily_target']}",
         f"{today_pct}% of daily target"),
        ("Last 7 days", apps["last_7_days"], f"{apps['total_rows_parsed']} tracker rows parsed"),
        ("Assessment queue", len(report["assessments"]), "oldest first below"),
        ("Deadlines ≤ 7 days", due_soon, f"{overdue} overdue"),
        ("South / remote share",
         f"{apps['by_region'].get('south', 0) + apps['by_region'].get('remote', 0)}"
         f" / {apps['total_rows_parsed']}", "South India first"),
        ("Project health avg", f"{avg_health}/100", f"{len(report['projects'])} local projects"),
    ]
    card_html = "".join(
        f'<section class="card"><h3>{e(t)}</h3><p class="big">{e(v)}</p>'
        f'<p class="muted">{e(s)}</p></section>' for t, v, s in cards)

    actions = "".join(
        f'<li><span class="prio">{e(a["priority"])}</span><div>'
        f'<strong>{e(a["title"])}</strong> {_badge(a["category"])}'
        f'<p class="muted">{e(a["reason"])}</p></div></li>'
        for a in report["next_actions"]) or '<li class="muted">Nothing queued.</li>'

    deadline_rows = [[
        e(d["due"]), e(d["title"]), e(d["kind"]),
        _badge(d["status"], "bad" if d["status"] == "overdue"
               else "warn" if d["days_left"] <= 3 else "ok"),
        e(d["days_left"]),
    ] for d in report["deadlines"][:25]]

    assess_rows = [[e(a["company"]), e(a["kind"]), e(a["requested_on"] or "—"),
                    e(a["source"])] for a in report["assessments"]]

    def pay_cell(a):
        if a["pay_monthly_max"]:
            txt = (f"₹{a['pay_monthly_min']:,}–₹{a['pay_monthly_max']:,}/mo listed"
                   if a["pay_monthly_min"] != a["pay_monthly_max"]
                   else f"₹{a['pay_monthly_max']:,}/mo listed")
        else:
            txt = a["pay_text"] or "not stated"
        return e(txt) + (" " + _badge("verify", "warn") if a["needs_verification"] else "")

    recent_rows = [[e(a["applied_on"] or "—"), e(a["company"]), e(a["role"]),
                    e(a["location"]), pay_cell(a), e(a["portal"])]
                   for a in apps["recent"]]
    top_rows = [[e(a["company"]), e(a["role"]), e(a["location"]), pay_cell(a)]
                for a in apps["top_listed_pay"]]

    project_rows = []
    for p in report["projects"]:
        checks = " ".join(
            _badge(name.replace("_", " "), "ok" if ok else "bad")
            for name, ok in p["checks"].items())
        project_rows.append([e(p["name"]), f"<strong>{e(p['score'])}</strong>/100",
                             checks, e(p["gaps"][0] if p["gaps"] else "—"),
                             e(p["last_modified"] or "—")])

    portfolio = report["portfolio"]
    if portfolio.get("available"):
        page_badges = " ".join(_badge(name, "ok" if ok else "bad")
                               for name, ok in portfolio["pages"].items())
        broken = portfolio.get("broken_local_links", [])
        broken_html = ("".join(f"<li>{e(b)}</li>" for b in broken)
                       or '<li class="muted">No broken local links found.</li>')
        portfolio_html = (f"<p>{page_badges}</p><h4>Broken local links "
                          f"({e(portfolio.get('broken_count', 0))})</h4><ul>{broken_html}</ul>"
                          '<p class="muted">Filesystem check only — open the live site '
                          "and tap every card before calling it verified.</p>")
    else:
        portfolio_html = f'<p class="muted">{e(portfolio.get("warning", "Unavailable"))}</p>'

    study = report["study"]
    study_html = (f'<p><strong>Next:</strong> {e(study["next"] or "—")}</p>'
                  f'<p class="muted">{len(study["done"])} done · {len(study["todo"])} to go</p>'
                  "<ul>" + "".join(f"<li>{e(t)}</li>" for t in study["todo"][:8]) + "</ul>")
    gigs_html = "<ol>" + "".join(f"<li>{e(g)}</li>"
                                 for g in report["freelancing"]["gig_ideas"]) + "</ol>" \
        if report["freelancing"]["gig_ideas"] else '<p class="muted">No freelancing plan found.</p>'
    warnings_html = "".join(f"<li>{e(w)}</li>" for w in report["warnings"]) \
        or '<li class="muted">All configured sources were readable.</li>'
    embedded = json.dumps(report).replace("</", "<\\/")

    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Career Intelligence — {e(report['generated_for'])}</title>
<style>
:root{{--bg:#0b1220;--panel:#111a2e;--text:#e8eefc;--muted:#93a4c4;--line:#22304f;
--accent:#38bdf8;--ok:#34d399;--warn:#fbbf24;--bad:#f87171}}
*{{box-sizing:border-box}}body{{margin:0;font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;
background:var(--bg);color:var(--text);line-height:1.5}}
main{{max-width:1180px;margin:0 auto;padding:24px 16px 64px}}
h1{{margin:0 0 4px;font-size:1.9rem}}h2{{margin:36px 0 12px;font-size:1.25rem}}
.muted{{color:var(--muted)}}.grid{{display:grid;gap:14px;
grid-template-columns:repeat(auto-fit,minmax(170px,1fr))}}
.card,.panel{{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:16px}}
.card h3{{margin:0;font-size:.85rem;color:var(--muted);text-transform:uppercase;letter-spacing:.05em}}
.big{{font-size:1.8rem;font-weight:700;margin:6px 0 2px}}
.progress{{height:10px;background:#1c2a47;border-radius:99px;overflow:hidden;margin:14px 0 4px}}
.progress span{{display:block;height:100%;background:linear-gradient(90deg,var(--accent),var(--ok))}}
ol.actions{{list-style:none;padding:0;margin:0;display:grid;gap:10px}}
ol.actions li{{display:flex;gap:12px;background:var(--panel);border:1px solid var(--line);
border-radius:12px;padding:12px 14px}}ol.actions p{{margin:2px 0 0}}
.prio{{font-weight:800;color:var(--accent);min-width:2ch;text-align:right}}
.badge{{display:inline-block;padding:1px 8px;border-radius:99px;font-size:.75rem;
border:1px solid var(--line);color:var(--muted);white-space:nowrap}}
.badge.ok{{color:var(--ok);border-color:var(--ok)}}.badge.warn{{color:var(--warn);border-color:var(--warn)}}
.badge.bad{{color:var(--bad);border-color:var(--bad)}}
.table-wrap{{overflow-x:auto;background:var(--panel);border:1px solid var(--line);border-radius:14px}}
table{{border-collapse:collapse;width:100%;font-size:.92rem}}
th,td{{text-align:left;padding:9px 12px;border-bottom:1px solid var(--line);vertical-align:top}}
th{{color:var(--muted);font-size:.78rem;text-transform:uppercase;letter-spacing:.05em}}
.bars{{display:grid;gap:6px;background:var(--panel);border:1px solid var(--line);
border-radius:14px;padding:16px}}
.bar-row{{display:grid;grid-template-columns:110px 1fr 3ch;gap:10px;align-items:center;font-size:.88rem}}
.bar-track{{height:12px;background:#1c2a47;border-radius:99px;overflow:hidden}}
.bar-fill{{display:block;height:100%;background:var(--accent)}}
.two{{display:grid;gap:14px;grid-template-columns:repeat(auto-fit,minmax(300px,1fr))}}
input[type=search]{{width:100%;padding:11px 14px;border-radius:10px;border:1px solid var(--line);
background:var(--panel);color:var(--text);font-size:1rem}}
footer{{margin-top:40px;color:var(--muted);font-size:.88rem}}
@media(max-width:560px){{.bar-row{{grid-template-columns:84px 1fr 3ch}}h1{{font-size:1.5rem}}}}
</style></head><body><main>
<header><h1>Career Intelligence</h1>
<p class="muted">{e(report['generated_for'])} · {e(report['profile'])} · {e(report['today'])}</p>
<div class="progress" role="img" aria-label="Daily application progress {today_pct} percent">
<span style="width:{today_pct}%"></span></div>
<p class="muted">{e(apps['today'])} of {e(apps['daily_target'])} applications counted today
({today_pct}%). Counts come from the tracker file only — nothing is invented.</p></header>

<section class="grid">{card_html}</section>

<h2>Next actions (ranked)</h2><ol class="actions">{actions}</ol>

<h2>Deadlines</h2>
{_table(['Due', 'What', 'Kind', 'Status', 'Days left'], deadline_rows, 'No upcoming deadlines found.')}

<h2>Assessment queue</h2>
{_table(['Company', 'Kind', 'Requested', 'Source'], assess_rows, 'Queue is clear.')}

<h2>Applications by day</h2>{_bars(apps['by_day'])}
<h2>Applications by portal</h2>{_bars(apps['by_portal'], 10)}

<h2>Top listed pay (verify before trusting)</h2>
{_table(['Company', 'Role', 'Location', 'Listed pay'], top_rows, 'No pay data parsed.')}

<h2>Recent applications</h2>
<p><input type="search" id="filter" placeholder="Filter recent applications by company, role, place…"
aria-label="Filter recent applications"></p>
<div id="recent">{_table(['Date', 'Company', 'Role', 'Location', 'Listed pay', 'Portal'],
                         recent_rows, 'No applications parsed.')}</div>

<h2>Project health (local folders)</h2>
{_table(['Project', 'Score', 'Checks', 'First gap', 'Last change'], project_rows,
        'No projects found.')}

<div class="two">
<section><h2>Portfolio (local)</h2><div class="panel">{portfolio_html}</div></section>
<section><h2>Study</h2><div class="panel">{study_html}</div></section>
<section><h2>Freelancing gigs</h2><div class="panel">{gigs_html}</div></section>
<section><h2>Source warnings</h2><div class="panel"><ul>{warnings_html}</ul></div></section>
</div>

<footer>Local, read-only report generated from your own files. Listed pay is what the
tracker recorded, not a promise — verify terms if contacted and never pay a fee.
Assessment preparation happens before the attempt; attempts are always your own work.</footer>
</main>
<script>
const input=document.getElementById('filter');
input.addEventListener('input',()=>{{const q=input.value.toLowerCase();
document.querySelectorAll('#recent tbody tr').forEach(r=>{{
r.style.display=r.textContent.toLowerCase().includes(q)?'':'none';}});}});
window.__careerReport={embedded};
</script></body></html>
"""
