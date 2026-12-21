"""Aggregation + next-action engine.

Reads the real local sources, summarises them honestly (missing sources
become warnings, never invented numbers), and ranks what to do next.
"""
from __future__ import annotations

import json
import os
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

from .health import portfolio_health, scan_projects
from .models import Application, Deadline, NextAction, deadline_status
from .parsers import (parse_checklist, parse_deadlines_file, parse_numbered_list,
                      parse_tracker, read_text)

DEFAULT_DAILY_TARGET = 30


class Config:
    """Paths are configurable; defaults match this workspace layout."""

    def __init__(self, workspace: Path | None = None, config_file: Path | None = None):
        env_ws = os.environ.get("CAREER_WORKSPACE")
        self.workspace = Path(workspace or env_ws or Path.home() / "workspace")
        self.daily_target = DEFAULT_DAILY_TARGET
        self.owner = "Career owner"
        self.profile = "Job seeker"
        overrides: dict = {}
        if config_file and config_file.exists():
            try:
                overrides = json.loads(config_file.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                overrides = {}
        if overrides.get("workspace"):
            self.workspace = Path(overrides["workspace"]).expanduser()
        self.daily_target = int(overrides.get("daily_target", self.daily_target))
        self.owner = str(overrides.get("owner", self.owner))
        self.profile = str(overrides.get("profile", self.profile))
        paths = overrides.get("paths", {})
        ws = self.workspace
        self.tracker = self._p(paths, "tracker", ws / "power-setup" / "JOB_APPLICATION_TRACKER.md")
        self.projects_dir = self._p(paths, "projects_dir", ws / "projects")
        self.portfolio_dir = self._p(paths, "portfolio_dir", ws / "projects" / "portfolio")
        self.study_file = self._p(
            paths, "study_file",
            ws / "goals" / "c-coding-for-placements" / "files" / "CPP_PROGRESS.md")
        self.freelancing_file = self._p(paths, "freelancing_file",
                                        ws / "power-setup" / "FREELANCING_PLAN.md")
        self.deadlines_file = self._p(
            paths, "deadlines_file",
            Path(__file__).resolve().parent.parent / "data" / "deadlines.json")

    @staticmethod
    def _p(paths: dict, key: str, default: Path) -> Path:
        return Path(paths[key]).expanduser() if paths.get(key) else default


def _deadlines_from_apps(apps: list[Application], today: date) -> list[Deadline]:
    out = []
    for a in apps:
        if not a.apply_by:
            continue
        due = date.fromisoformat(a.apply_by)
        if due < today or due > today + timedelta(days=21):
            continue  # already applied: past apply-by dates are not actions
        status, days = deadline_status(due, today)
        out.append(Deadline(title=f"{a.company} — {a.role} (apply-by)",
                            due=a.apply_by, kind="apply-by",
                            source="job tracker", status=status, days_left=days))
    return out


def build_report(cfg: Config, today: date) -> dict:
    warnings: list[str] = []

    tracker_text, warn = read_text(cfg.tracker)
    if warn:
        warnings.append(warn)
    apps, assessments, pending = parse_tracker(tracker_text) if tracker_text else ([], [], [])

    file_deadlines, warn = parse_deadlines_file(cfg.deadlines_file, today)
    if warn:
        warnings.append(warn)
    deadlines = sorted(file_deadlines + _deadlines_from_apps(apps, today),
                       key=lambda d: d.due)

    projects, warn = scan_projects(cfg.projects_dir, today)
    if warn:
        warnings.append(warn)
    portfolio = portfolio_health(cfg.portfolio_dir)
    if not portfolio["available"]:
        warnings.append(portfolio["warning"])

    study_text, warn = read_text(cfg.study_file)
    if warn:
        warnings.append(warn)
    study_done, study_todo = parse_checklist(study_text) if study_text else ([], [])
    # Respect removed items: a todo whose text says do-not-remind never surfaces.
    study_todo = [t for t in study_todo if "do not remind" not in t.lower()]

    free_text, warn = read_text(cfg.freelancing_file)
    if warn:
        warnings.append(warn)
    gigs = parse_numbered_list(free_text, "Best gigs") if free_text else []

    by_day = Counter(a.applied_on for a in apps if a.applied_on)
    by_portal = Counter(a.portal or "unknown" for a in apps)
    by_region = Counter(a.region for a in apps)
    today_count = by_day.get(today.isoformat(), 0)
    last_7 = sum(n for d, n in by_day.items()
                 if today - timedelta(days=6) <= date.fromisoformat(d) <= today)
    paid = [a for a in apps if a.pay_monthly_max]
    top_pay = sorted(paid, key=lambda a: -(a.pay_monthly_max or 0))[:8]

    report = {
        "generated_for": cfg.owner,
        "profile": cfg.profile,
        "today": today.isoformat(),
        "warnings": warnings,
        "applications": {
            "total_rows_parsed": len(apps),
            "today": today_count,
            "daily_target": cfg.daily_target,
            "today_gap": max(cfg.daily_target - today_count, 0),
            "last_7_days": last_7,
            "by_day": dict(sorted(by_day.items())),
            "by_portal": dict(by_portal.most_common()),
            "by_region": dict(by_region),
            "needs_verification": sum(1 for a in apps if a.needs_verification),
            "top_listed_pay": [a.to_dict() for a in top_pay],
            "recent": [a.to_dict() for a in apps[-30:]][::-1],
        },
        "assessments": [a.to_dict() for a in assessments],
        "pending_notes": pending[-5:],
        "deadlines": [d.to_dict() for d in deadlines],
        "projects": [p.to_dict() for p in projects],
        "portfolio": portfolio,
        "study": {"done": study_done, "todo": study_todo,
                  "next": study_todo[0] if study_todo else None},
        "freelancing": {"gig_ideas": gigs},
    }
    report["next_actions"] = [a.to_dict() for a in next_actions(report, today)]
    return report


def next_actions(report: dict, today: date) -> list[NextAction]:
    actions: list[NextAction] = []
    for d in report["deadlines"]:
        if d["status"] == "overdue" and d["kind"] != "apply-by":
            actions.append(NextAction(
                f"Overdue: {d['title']}", f"Was due {d['due']} ({-d['days_left']}d ago). "
                "Confirm whether it is still open before spending time on it.",
                100, "deadline", d["source"]))
        elif d["status"] == "today" and d["kind"] != "apply-by":
            actions.append(NextAction(
                f"Due today: {d['title']}", "Deadline is today; do this before new applications.",
                98, "deadline", d["source"]))
        elif 0 < d["days_left"] <= 3 and d["kind"] != "apply-by":
            actions.append(NextAction(
                f"Prepare: {d['title']}", f"Due {d['due']} ({d['days_left']}d left).",
                90 - d["days_left"], "deadline", d["source"]))
    for i, a in enumerate(report["assessments"][:10]):
        actions.append(NextAction(
            f"Clear assessment queue: {a['company']} ({a['kind']})",
            "Assessments convert applications into interview calls; oldest first. "
            "Prepare beforehand, attempt it yourself.",
            85 - i, "assessment", a["source"]))
    gap = report["applications"]["today_gap"]
    if gap:
        actions.append(NextAction(
            f"Apply to {gap} more eligible roles today",
            f"{report['applications']['today']} of {report['applications']['daily_target']} "
            "counted in the tracker for today. South India first; only verified eligible roles.",
            80, "applications", "job tracker"))
    if report["applications"]["needs_verification"]:
        actions.append(NextAction(
            "Verify unusually high listed pay before trusting it",
            f"{report['applications']['needs_verification']} tracker rows are flagged "
            "'verify'. Never pay a fee to apply or join.",
            60, "safety", "job tracker"))
    broken = report["portfolio"].get("broken_count", 0)
    if broken:
        actions.append(NextAction(
            f"Fix {broken} broken local portfolio link(s)",
            "A recruiter tapping a dead link is a lost first impression. "
            "See the portfolio section for the exact targets.",
            70, "portfolio", "portfolio folder"))
    weak = [p for p in report["projects"] if p["score"] < 70]
    if weak:
        p = min(weak, key=lambda x: x["score"])
        actions.append(NextAction(
            f"Strengthen project: {p['name']} (health {p['score']}/100)",
            p["gaps"][0] if p["gaps"] else "Review its gaps.",
            55, "github", p["path"]))
    if report["study"]["next"]:
        actions.append(NextAction(
            f"Study next: {report['study']['next']}",
            "One small lesson, write the code yourself, get it checked.",
            50, "study", "study progress file"))
    if report["freelancing"]["gig_ideas"]:
        actions.append(NextAction(
            "Freelancing: pitch one small gig today",
            f"Start with: {report['freelancing']['gig_ideas'][0]}. "
            "Platform escrow only; never pay to get work.",
            40, "freelancing", "freelancing plan"))
    return sorted(actions, key=lambda a: -a.priority)
