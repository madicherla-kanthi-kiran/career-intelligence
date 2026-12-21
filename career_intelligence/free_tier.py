"""Zero-cost operation: report caching and static (free-host) export.

Career Intelligence is local and read-only, so it never needed a paid
service. This module makes the free path the easy path:

* **Report cache** -- building a report re-reads and re-parses every
  source file. ``ReportCache`` keys the built report on the
  modification times and sizes of its source files, so repeat views
  are instant and a changed tracker automatically invalidates it.
  The cache lives in one JSON file next to the output; a corrupt or
  stale cache is ignored, never fatal.
* **Static export** -- ``export_static`` renders the dashboard to a
  single self-contained HTML file that any free static host (or a
  plain file open) can serve. No server process, no database.
* **Offline sample data** -- ``sample_deadlines`` returns the bundled
  example deadlines so a fresh clone shows a working dashboard with
  no personal data and no network.

Standard library only. Nothing here sends data anywhere.
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from pathlib import Path
from typing import Iterable, Optional

from .dashboard import render_dashboard

_SAMPLE_DEADLINES = [
    {"title": "Example assessment", "due": "2099-01-15",
     "kind": "assessment", "source": "sample data"},
    {"title": "Example application deadline", "due": "2099-01-31",
     "kind": "apply-by", "source": "sample data"},
]


def sample_deadlines() -> list[dict]:
    """Bundled example deadlines for offline demos (copies, not shared)."""
    return [dict(item) for item in _SAMPLE_DEADLINES]


def source_fingerprint(paths: Iterable[Path]) -> str:
    """Hash of (path, size, mtime) for each source; missing files noted.

    Two fingerprints match only when every source is unchanged, which
    is exactly when a cached report is still valid.
    """
    digest = hashlib.sha256()
    for path in sorted(Path(p) for p in paths):
        try:
            stat = path.stat()
            digest.update(f"{path}|{stat.st_size}|{stat.st_mtime_ns}\n".encode())
        except OSError:
            digest.update(f"{path}|missing\n".encode())
    return digest.hexdigest()


class ReportCache:
    """One-file JSON cache for a built report, keyed by fingerprint."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self._hits = 0
        self._misses = 0

    def get(self, fingerprint: str) -> Optional[dict]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self._misses += 1
            return None
        if not isinstance(data, dict) or data.get("fingerprint") != fingerprint:
            self._misses += 1
            return None
        report = data.get("report")
        if not isinstance(report, dict):
            self._misses += 1
            return None
        self._hits += 1
        return report

    def put(self, fingerprint: str, report: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=str(self.path.parent),
                                   prefix=self.path.name + ".", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump({"fingerprint": fingerprint, "report": report}, fh)
            os.replace(tmp, self.path)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise

    def clear(self) -> None:
        try:
            self.path.unlink()
        except FileNotFoundError:
            pass

    def stats(self) -> dict:
        total = self._hits + self._misses
        return {"hits": self._hits, "misses": self._misses,
                "hit_rate": round(self._hits / total, 4) if total else 0.0}


def cached_report(cache: ReportCache, sources: Iterable[Path],
                  builder) -> tuple[dict, bool]:
    """Return ``(report, from_cache)``, rebuilding only when sources change."""
    fingerprint = source_fingerprint(sources)
    report = cache.get(fingerprint)
    if report is not None:
        return report, True
    report = builder()
    cache.put(fingerprint, report)
    return report, False


def export_static(report: dict, out_path: Path) -> Path:
    """Write the dashboard as one self-contained HTML file.

    The result can be opened from disk or dropped on any free static
    host; it needs no server, build step or external assets.
    """
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(render_dashboard(report), encoding="utf-8")
    return out_path
