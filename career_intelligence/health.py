"""Local health checks for project folders and the portfolio site.

Everything is a filesystem check: no network calls, so results are honest
about what is on disk and never claim a live site works.
"""
from __future__ import annotations

import re
from datetime import date, datetime
from pathlib import Path

from .models import ProjectHealth

SKIP_DIRS = {"__pycache__", ".git", "node_modules", ".venv", "venv"}
# (check name, points, gap message)
CHECKS = [
    ("readme", 25, "Add a README with what it does, how to run it, and an example"),
    ("tests", 25, "Add automated tests and note how to run them"),
    ("license", 15, "Add a LICENSE file"),
    ("ci", 15, "Add CI so every push is verified"),
    ("docs_or_examples", 10, "Add docs/ or examples/ so a reviewer can go deeper"),
    ("recent_activity", 10, "No recent local change; ship one small verified improvement"),
]


def _file_count_and_mtime(root: Path) -> tuple[int, float]:
    count, newest = 0, 0.0
    for p in root.rglob("*"):
        if any(part in SKIP_DIRS for part in p.parts):
            continue
        if p.is_file():
            count += 1
            try:
                newest = max(newest, p.stat().st_mtime)
            except OSError:
                pass
    return count, newest


def project_health(path: Path, today: date) -> ProjectHealth:
    count, newest = _file_count_and_mtime(path)
    last = datetime.fromtimestamp(newest).date() if newest else None
    checks = {
        "readme": (path / "README.md").exists(),
        "tests": (path / "tests").is_dir() and any((path / "tests").glob("test_*.py")),
        "license": any((path / n).exists() for n in ("LICENSE", "LICENSE.md", "LICENSE.txt")),
        "ci": (path / ".github" / "workflows").is_dir()
              and any((path / ".github" / "workflows").glob("*.y*ml")),
        "docs_or_examples": (path / "docs").is_dir() or (path / "examples").is_dir(),
        "recent_activity": bool(last and 0 <= (today - last).days <= 30),
    }
    score = sum(points for name, points, _ in CHECKS if checks[name])
    gaps = [msg for name, _, msg in CHECKS if not checks[name]]
    return ProjectHealth(name=path.name, path=str(path), score=score, checks=checks,
                         gaps=gaps, file_count=count,
                         last_modified=last.isoformat() if last else None)


def scan_projects(projects_dir: Path, today: date,
                  exclude: set[str] | None = None) -> tuple[list[ProjectHealth], str | None]:
    if not projects_dir.is_dir():
        return [], f"projects folder not found: {projects_dir}"
    exclude = exclude or set()
    results = [project_health(p, today) for p in sorted(projects_dir.iterdir())
               if p.is_dir() and p.name not in exclude and not p.name.startswith(".")]
    return sorted(results, key=lambda r: (-r.score, r.name)), None


_LINK = re.compile(r"""(?:href|src)\s*=\s*["']([^"'#]+)["']""", re.I)


def portfolio_health(portfolio_dir: Path) -> dict:
    """Check key pages exist and local links in them resolve on disk."""
    if not portfolio_dir.is_dir():
        return {"available": False, "warning": f"portfolio folder not found: {portfolio_dir}",
                "pages": {}, "broken_local_links": []}
    pages = {}
    for name in ("index.html", "projects.html", "demo.html", "resume.pdf",
                 "robots.txt", "sitemap.xml"):
        pages[name] = (portfolio_dir / name).exists()
    broken: list[str] = []
    for html in portfolio_dir.glob("*.html"):
        try:
            text = html.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for target in _LINK.findall(text):
            if re.match(r"^(https?:|mailto:|tel:|data:|javascript:|//)", target):
                continue
            clean = target.split("?")[0].split("#")[0].lstrip("/")
            if clean and not (portfolio_dir / clean).exists():
                broken.append(f"{html.name} -> {clean}")
    return {"available": True, "pages": pages,
            "broken_local_links": sorted(set(broken))[:50],
            "broken_count": len(set(broken))}
