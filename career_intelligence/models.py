"""Data models for Career Intelligence. Stdlib only, no network, no secrets."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date
from typing import Any


@dataclass
class Application:
    company: str
    role: str
    location: str = ""
    pay_text: str = ""
    portal: str = ""
    applied_on: str | None = None  # ISO date
    apply_by: str | None = None  # ISO date
    notes: str = ""
    pay_monthly_min: int | None = None
    pay_monthly_max: int | None = None
    region: str = "other"  # south | remote | other
    needs_verification: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Assessment:
    company: str
    kind: str  # skills assessment | ai interview | screener | assignment | other
    requested_on: str | None = None
    source: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Deadline:
    title: str
    due: str  # ISO date
    kind: str = "deadline"
    source: str = ""
    status: str = "upcoming"  # overdue | today | upcoming
    days_left: int = 0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ProjectHealth:
    name: str
    path: str
    score: int
    checks: dict[str, bool] = field(default_factory=dict)
    gaps: list[str] = field(default_factory=list)
    file_count: int = 0
    last_modified: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class NextAction:
    title: str
    reason: str
    priority: int  # higher = sooner
    category: str
    source: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def deadline_status(due: date, today: date) -> tuple[str, int]:
    days = (due - today).days
    if days < 0:
        return "overdue", days
    if days == 0:
        return "today", 0
    return "upcoming", days
