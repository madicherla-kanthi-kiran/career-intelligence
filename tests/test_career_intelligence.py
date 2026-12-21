"""Tests use synthetic fixtures only — never the owner's real tracker."""
import json
import sys
import tempfile
import threading
import unittest
import urllib.request
from datetime import date
from http.server import HTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from career_intelligence.cli import make_handler  # noqa: E402
from career_intelligence.dashboard import render_dashboard  # noqa: E402
from career_intelligence.engine import Config, build_report  # noqa: E402
from career_intelligence.health import portfolio_health, project_health  # noqa: E402
from career_intelligence.parsers import (classify_region, parse_date,  # noqa: E402
                                         parse_pay_monthly, parse_tracker, sanitize)

TRACKER = """# Tracker
## Batch 2026-12-21 — 2 submitted
| Company | Role | Location | Pay | Portal / apply-by |
|---|---|---|---|---|
| Acme | ML Intern | Hyderabad | Rs25-30k/mo | Internshala, by 17 Jan 27; SKILLS ASSESSMENT REQUESTED |
| Beta | SDE Intern | WFH | Rs3.5-6 LPA | LinkedIn |
| Acme | ML Intern | Hyderabad | Rs25-30k/mo | Internshala, by 17 Jan 27 |
Pending user: Internshala skills assessments Gamma, Delta; Epsilon AI interview.
Contact someone@example.com ref abcdef0123456789abcdef01 https://example.com/x
"""


class ParserTests(unittest.TestCase):
    def test_dates(self):
        self.assertEqual(parse_date("2026-12-21"), date(2026, 12, 21))
        self.assertEqual(parse_date("by 17 Jan 27"), date(2027, 1, 17))
        self.assertEqual(parse_date("by 25 Dec 2026"), date(2026, 12, 25))
        self.assertIsNone(parse_date("ASAP"))

    def test_pay(self):
        self.assertEqual(parse_pay_monthly("Rs25-30k/mo"), (25000, 30000))
        self.assertEqual(parse_pay_monthly("Rs1,00,000/mo"), (100000, 100000))
        lo, hi = parse_pay_monthly("Rs3.5-6 LPA")
        self.assertEqual((lo, hi), (29167, 50000))
        self.assertEqual(parse_pay_monthly("n/s"), (None, None))
        self.assertEqual(parse_pay_monthly("verify, amount not shown"), (None, None))

    def test_region(self):
        self.assertEqual(classify_region("Chennai"), "south")
        self.assertEqual(classify_region("WFH"), "remote")
        self.assertEqual(classify_region("Delhi onsite"), "other")
        self.assertEqual(classify_region("Hyderabad/Chennai/Bengaluru"), "south")

    def test_sanitize_hides_private_detail(self):
        out = sanitize("mail a@b.com id abcdef0123456789abcdef01 https://x.example/y")
        self.assertNotIn("a@b.com", out)
        self.assertNotIn("abcdef0123456789", out)
        self.assertNotIn("https://", out)

    def test_tracker_dedupe_and_assessments(self):
        apps, assessments, pending = parse_tracker(TRACKER)
        self.assertEqual(len(apps), 2)  # duplicate Acme row counted once
        self.assertEqual(apps[0].applied_on, "2026-12-21")
        self.assertEqual(apps[0].apply_by, "2027-01-17")
        self.assertEqual(apps[0].region, "south")
        names = {(a.company, a.kind) for a in assessments}
        self.assertIn(("Acme", "skills assessment"), names)
        self.assertIn(("Gamma", "skills assessment"), names)
        self.assertIn(("Delta", "skills assessment"), names)
        self.assertIn(("Epsilon", "ai interview"), names)
        self.assertEqual(len(pending), 1)


class EngineTests(unittest.TestCase):
    def _workspace(self, tmp: Path) -> Config:
        (tmp / "power-setup").mkdir(parents=True)
        (tmp / "power-setup" / "JOB_APPLICATION_TRACKER.md").write_text(TRACKER)
        (tmp / "power-setup" / "FREELANCING_PLAN.md").write_text(
            "# Plan\n## Best gigs to start\n1. Python automation scripts\n2. Simple websites\n")
        proj = tmp / "projects" / "demo"
        (proj / "tests").mkdir(parents=True)
        (proj / "README.md").write_text("# Demo\n")
        (proj / "LICENSE").write_text("MIT\n")
        (proj / "tests" / "test_demo.py").write_text("def test_x():\n    assert True\n")
        site = tmp / "projects" / "portfolio"
        site.mkdir(parents=True)
        (site / "index.html").write_text('<a href="projects.html">p</a><a href="gone.html">g</a>')
        (site / "projects.html").write_text("<p>ok</p>")
        study = tmp / "goals" / "c-coding-for-placements" / "files"
        study.mkdir(parents=True)
        (study / "CPP_PROGRESS.md").write_text(
            "- [x] Lesson 1: variables\n- [ ] Lesson 2: Input with cin\n")
        cfg = Config(workspace=tmp)
        cfg.deadlines_file = tmp / "deadlines.json"
        cfg.deadlines_file.write_text(json.dumps(
            [{"title": "Exam day", "due": "2026-12-21", "kind": "exam"}]))
        return cfg

    def test_report_end_to_end(self):
        with tempfile.TemporaryDirectory() as td:
            cfg = self._workspace(Path(td))
            report = build_report(cfg, date(2026, 12, 21))
            self.assertEqual(report["applications"]["today"], 2)
            self.assertEqual(report["applications"]["today_gap"], 28)
            self.assertEqual(report["study"]["next"], "Lesson 2: Input with cin")
            self.assertEqual(report["freelancing"]["gig_ideas"][0],
                             "Python automation scripts")
            self.assertEqual(report["portfolio"]["broken_count"], 1)
            self.assertTrue(any(d["status"] == "today" for d in report["deadlines"]))
            # Due-today exam outranks everything else.
            self.assertIn("Exam day", report["next_actions"][0]["title"])
            html = render_dashboard(report)
            self.assertIn("Career Intelligence", html)
            self.assertNotIn("someone@example.com", html)
            self.assertIn("Lesson 2", html)

    def test_missing_sources_warn_not_crash(self):
        with tempfile.TemporaryDirectory() as td:
            cfg = Config(workspace=Path(td) / "nope")
            cfg.deadlines_file = Path(td) / "absent.json"
            report = build_report(cfg, date(2026, 12, 21))
            self.assertEqual(report["applications"]["total_rows_parsed"], 0)
            self.assertGreaterEqual(len(report["warnings"]), 3)
            self.assertIn("Career Intelligence", render_dashboard(report))

    def test_project_health_scoring(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "README.md").write_text("# x\n")
            health = project_health(root, date.today())
            self.assertEqual(health.score, 25 + 10)  # readme + recent activity
            self.assertTrue(any("tests" in g for g in health.gaps))

    def test_portfolio_missing(self):
        result = portfolio_health(Path("/nonexistent-portfolio-dir"))
        self.assertFalse(result["available"])

    def test_http_server(self):
        with tempfile.TemporaryDirectory() as td:
            report = build_report(self._workspace(Path(td)), date(2026, 12, 21))
            server = HTTPServer(("127.0.0.1", 0), make_handler(report))
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                port = server.server_address[1]
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/healthz") as r:
                    self.assertEqual(json.load(r)["status"], "ok")
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/summary.json") as r:
                    self.assertEqual(json.load(r)["applications"]["today"], 2)
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/") as r:
                    self.assertIn(b"Career Intelligence", r.read())
            finally:
                server.shutdown()
                server.server_close()


if __name__ == "__main__":
    unittest.main()


class PrivacyDefaultTests(unittest.TestCase):
    def test_generic_owner_defaults(self):
        cfg = Config(workspace=Path("/tmp"))
        self.assertEqual(cfg.owner, "Career owner")
        self.assertEqual(cfg.profile, "Job seeker")
