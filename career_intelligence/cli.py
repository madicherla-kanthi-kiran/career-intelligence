"""Command line interface.

  python -m career_intelligence summary     # human-readable brief
  python -m career_intelligence next        # ranked next actions only
  python -m career_intelligence json        # full report as JSON
  python -m career_intelligence dashboard   # write output/dashboard.html
  python -m career_intelligence serve       # local dashboard at 127.0.0.1:8765
  python -m career_intelligence check       # exit 1 if anything urgent is overdue
"""
from __future__ import annotations

import argparse
import json
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from .dashboard import render_dashboard
from .engine import Config, build_report
from .parsers import iso_today

ROOT = Path(__file__).resolve().parent.parent


def _report(args) -> dict:
    cfg = Config(workspace=Path(args.workspace) if args.workspace else None,
                 config_file=Path(args.config) if args.config else ROOT / "config.json")
    return build_report(cfg, iso_today(args.today))


def cmd_summary(report: dict) -> str:
    a = report["applications"]
    lines = [
        f"Career Intelligence — {report['generated_for']} ({report['today']})",
        f"Applications today: {a['today']}/{a['daily_target']} "
        f"(gap {a['today_gap']}) · last 7 days {a['last_7_days']} · "
        f"tracker rows {a['total_rows_parsed']}",
        f"Regions: {a['by_region']} · portals: {a['by_portal']}",
        f"Assessment queue: {len(report['assessments'])}",
    ]
    for item in report["assessments"][:8]:
        lines.append(f"  - {item['company']} ({item['kind']}, {item['requested_on'] or '?'})")
    lines.append("Deadlines (next 8):")
    for d in report["deadlines"][:8]:
        lines.append(f"  - {d['due']} [{d['status']}, {d['days_left']}d] {d['title']}")
    if report["projects"]:
        worst = min(report["projects"], key=lambda p: p["score"])
        best = max(report["projects"], key=lambda p: p["score"])
        lines.append(f"Projects: {len(report['projects'])} · best {best['name']} "
                     f"{best['score']}/100 · weakest {worst['name']} {worst['score']}/100")
    lines.append(f"Study next: {report['study']['next'] or '—'}")
    if report["warnings"]:
        lines.append("Warnings:")
        lines += [f"  ! {w}" for w in report["warnings"]]
    lines.append("\nNext actions:")
    lines += [f"  {x['priority']:>3}  {x['title']}" for x in report["next_actions"][:10]]
    return "\n".join(lines)


def make_handler(report: dict):
    html_body = render_dashboard(report).encode("utf-8")
    json_body = json.dumps(report, indent=2).encode("utf-8")

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802 - stdlib API
            if self.path in ("/", "/index.html"):
                body, ctype = html_body, "text/html; charset=utf-8"
            elif self.path == "/api/summary.json":
                body, ctype = json_body, "application/json"
            elif self.path == "/healthz":
                body, ctype = b'{"status":"ok"}', "application/json"
            else:
                self.send_response(404)
                self.end_headers()
                self.wfile.write(b"not found")
                return
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):  # keep the terminal quiet
            pass

    return Handler


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="career-intelligence",
                                     description="Local career dashboard and next-action engine.")
    parser.add_argument("--workspace", help="workspace root (default ~/workspace or $CAREER_WORKSPACE)")
    parser.add_argument("--config", help="config JSON (default ./config.json if present)")
    parser.add_argument("--today", help="override today, YYYY-MM-DD (for testing/replay)")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("summary")
    sub.add_parser("next")
    sub.add_parser("json")
    dash = sub.add_parser("dashboard")
    dash.add_argument("--out", default=str(ROOT / "output" / "dashboard.html"))
    serve = sub.add_parser("serve")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8765)
    sub.add_parser("check")
    args = parser.parse_args(argv)

    try:
        report = _report(args)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if args.command == "summary":
        print(cmd_summary(report))
    elif args.command == "next":
        for x in report["next_actions"]:
            print(f"{x['priority']:>3}  [{x['category']}] {x['title']}\n     {x['reason']}")
    elif args.command == "json":
        print(json.dumps(report, indent=2))
    elif args.command == "dashboard":
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(render_dashboard(report), encoding="utf-8")
        print(f"dashboard written: {out} ({out.stat().st_size:,} bytes)")
    elif args.command == "serve":
        server = HTTPServer((args.host, args.port), make_handler(report))
        print(f"Career Intelligence at http://{args.host}:{args.port}/  (Ctrl+C to stop)")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("\nstopped")
    elif args.command == "check":
        overdue = [d for d in report["deadlines"]
                   if d["status"] == "overdue" and d["kind"] != "apply-by"]
        due_today = [d for d in report["deadlines"]
                     if d["status"] == "today" and d["kind"] != "apply-by"]
        for d in overdue + due_today:
            print(f"{d['status'].upper()}: {d['due']} {d['title']}")
        print(f"check: {len(overdue)} overdue, {len(due_today)} due today, "
              f"{len(report['assessments'])} assessments queued")
        return 1 if overdue or due_today else 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
