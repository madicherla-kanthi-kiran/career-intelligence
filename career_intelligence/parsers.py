"""Parsers for the real local files this tool reads.

Design rules:
- Read-only. Nothing here writes to source files.
- Graceful: a missing file yields empty data plus a warning, never a crash.
- No invented rows: every record comes from a line that exists in a file.
- Privacy: e-mails, long confirmation ids and URLs are stripped from
  anything that reaches the dashboard.
"""
from __future__ import annotations

import json
import re
from datetime import date, datetime
from pathlib import Path

from .models import Application, Assessment, Deadline, deadline_status

SOUTH_CITIES = (
    "hyderabad", "chennai", "bengaluru", "bangalore", "kochi", "coimbatore",
    "calicut", "kozhikode", "guntur", "vijayawada", "visakhapatnam", "vizag",
    "madurai", "trichy", "tiruchirappalli", "mysuru", "mysore", "mangaluru",
    "mangalore", "thiruvananthapuram", "trivandrum", "warangal", "nellore",
    "tambaram", "chengalpattu", "amaravati", "rajahmundry", "kakinada",
    "tirupati", "salem", "erode", "pondicherry", "puducherry", "hubli",
    "belagavi",
)
REMOTE_WORDS = ("wfh", "remote", "work from home")

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
_URL = re.compile(r"https?://\S+")
_LONG_ID = re.compile(r"\b[0-9a-f]{16,}\b", re.I)
_MONTHS = {m: i + 1 for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}


def sanitize(text: str) -> str:
    """Strip e-mails, URLs and long ids so private detail never renders."""
    text = _EMAIL.sub("[email hidden]", text or "")
    text = _URL.sub("[link hidden]", text)
    text = _LONG_ID.sub("[id hidden]", text)
    return re.sub(r"\s+", " ", text).strip()


def parse_date(text: str) -> date | None:
    """Parse ISO dates and tracker styles like '17 Jan 27' / 'by 25 Dec 26'."""
    if not text:
        return None
    m = re.search(r"\b(20\d{2})-(\d{2})-(\d{2})\b", text)
    if m:
        try:
            return date(int(m[1]), int(m[2]), int(m[3]))
        except ValueError:
            return None
    m = re.search(r"\b(\d{1,2})\s+(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)"
                  r"(?:uary|ruary|ch|il|e|y|ust|tember|ober|ember)?\s+'?(\d{2,4})\b",
                  text, re.I)
    if m:
        year = int(m[3])
        if year < 100:
            year += 2000
        try:
            return date(year, _MONTHS[m[2].lower()[:3]], int(m[1]))
        except ValueError:
            return None
    return None


def _num(s: str) -> float:
    return float(s.replace(",", ""))


def parse_pay_monthly(pay_text: str) -> tuple[int | None, int | None]:
    """Normalise listed pay to an approximate monthly range in rupees.

    Handles 'Rs25-30k/mo', 'Rs1,00,000/mo', 'Rs3.5-6 LPA', 'Rs2M-3M/yr'.
    Returns (None, None) when pay is not stated. This is listed pay only;
    callers must keep the original text visible and flag verification.
    """
    t = (pay_text or "").lower().replace("₹", "rs")
    if not t or t.strip() in {"n/s", "n/d", "not stated", "not disclosed", "-"}:
        return None, None
    # Range or single value, optional k / lakh / M suffix per side.
    m = re.search(
        r"(\d[\d,]*(?:\.\d+)?)\s*(k|lakh|lac|m)?\s*(?:-|–|to)\s*"
        r"(\d[\d,]*(?:\.\d+)?)\s*(k|lakh|lac|m)?", t)
    single = None if m else re.search(r"(\d[\d,]*(?:\.\d+)?)\s*(k|lakh|lac|m)?", t)
    if not m and not single:
        return None, None

    def scale(value: float, suffix: str | None, fallback: str | None) -> float:
        s = suffix or fallback or ""
        if s == "k":
            return value * 1_000
        if s in ("lakh", "lac"):
            return value * 100_000
        if s == "m":
            return value * 1_000_000
        return value

    if m:
        lo = scale(_num(m[1]), m[2], m[4])
        hi = scale(_num(m[3]), m[4], m[2])
    else:
        lo = hi = scale(_num(single[1]), single[2], None)
    if "lpa" in t or "/yr" in t or "per year" in t or "p.a" in t:
        # LPA figures are already in lakhs: 3.5 LPA = 350,000/yr.
        if "lpa" in t and lo < 100:
            lo, hi = lo * 100_000, hi * 100_000
        lo, hi = lo / 12, hi / 12
    elif "lakh" in t and "/mo" not in t and "month" not in t:
        lo, hi = lo / 12, hi / 12
    if lo <= 0:
        return None, None
    return int(round(lo)), int(round(max(hi, lo)))


def classify_region(location: str) -> str:
    loc = (location or "").lower()
    if any(c in loc for c in SOUTH_CITIES):
        return "south"
    if any(w in loc for w in REMOTE_WORDS):
        return "remote"
    return "other"


def _split_row(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def _is_separator(cells: list[str]) -> bool:
    return all(re.fullmatch(r":?-{2,}:?", c or "-") for c in cells)


def parse_tracker(text: str) -> tuple[list[Application], list[Assessment], list[str]]:
    """Parse the job application tracker markdown.

    Understands the two table shapes used in the real tracker:
      | Date | Company | Role | Deadline | Status | Notes |
      | Company | Role | Location | Pay | Portal / apply-by |
    under dated batch headings like '## Batch 2026-12-21 ...'.
    Returns (applications, assessments, pending_notes).
    """
    apps: list[Application] = []
    assessments: list[Assessment] = []
    pending: list[str] = []
    section_date: date | None = None
    header: list[str] | None = None

    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("## "):
            section_date = parse_date(line) or section_date
            header = None
            continue
        if line.lower().startswith(("pending user", "pending:")):
            pending.append(sanitize(line))
            assessments.extend(_assessments_from_pending(line, section_date))
            continue
        if not line.startswith("|"):
            continue
        cells = _split_row(line)
        if _is_separator(cells):
            continue
        lowered = [c.lower() for c in cells]
        if "company" in lowered and "role" in lowered:
            header = lowered
            continue
        if header is None or len(cells) < 2:
            continue
        row = dict(zip(header, cells))
        company = sanitize(row.get("company", ""))
        role = sanitize(row.get("role", ""))
        if not company or not role or company.lower() == "company":
            continue

        applied = parse_date(row.get("date", "")) or section_date
        portal_cell = row.get("portal / apply-by") or row.get("portal") or ""
        apply_by = parse_date(portal_cell) or parse_date(row.get("deadline", ""))
        pay_text = sanitize(row.get("pay") or row.get("pay listed") or "")
        notes = sanitize(" ".join(filter(None, [row.get("status", ""), row.get("notes", ""),
                                                portal_cell])))
        lo, hi = parse_pay_monthly(pay_text)
        app = Application(
            company=company, role=role,
            location=sanitize(row.get("location", "")),
            pay_text=pay_text,
            portal=sanitize(re.split(r"[,;(]", portal_cell)[0]),
            applied_on=applied.isoformat() if applied else None,
            apply_by=apply_by.isoformat() if apply_by else None,
            notes=notes, pay_monthly_min=lo, pay_monthly_max=hi,
            region=classify_region(row.get("location", "")),
            needs_verification=bool(re.search(r"verify|unusually|claimed", notes + pay_text, re.I)),
        )
        apps.append(app)
        kind = _assessment_kind(notes)
        if kind:
            assessments.append(Assessment(company=company, kind=kind,
                                          requested_on=app.applied_on,
                                          source=f"{role} application row"))
    return _dedupe_apps(apps), _dedupe_assessments(assessments), pending


def _assessment_kind(text: str) -> str | None:
    t = text.lower()
    if "ai interview" in t:
        return "ai interview"
    if "skills assessment" in t or "assessment requested" in t:
        return "skills assessment"
    if "screener" in t:
        return "screener"
    return None


def _assessments_from_pending(line: str, when: date | None) -> list[Assessment]:
    """Extract named pending assessments from tracker pending notes.

    Only explicit shapes are trusted (a list after 'skills assessments',
    'Name AI interview', 'Name/Name + Name AI interview', 'assessments
    unchanged: A, B, C'). Anything ambiguous is skipped rather than guessed.
    """
    out: list[Assessment] = []
    seen: set[tuple] = set()
    role_words = {"Data", "Analytics", "ML", "AI", "Intern", "Development",
                  "Web", "Full", "Stack", "New", "Earlier"}

    def add(name: str, kind: str) -> None:
        parts = [w for w in re.split(r"\s+", name.strip(" .,()")) if w]
        while parts and parts[-1] in role_words:
            parts.pop()
        clean = sanitize(" ".join(parts))
        if len(clean) < 3 or clean.lower() in {"internshala", "indeed", "pending"}:
            return
        key = (clean.lower(), kind)
        if key not in seen:
            seen.add(key)
            out.append(Assessment(company=clean, kind=kind,
                                  requested_on=when.isoformat() if when else None,
                                  source="tracker pending note"))

    body = re.sub(r"^pending( user)?[^:]*:\s*", "", line.strip(), flags=re.I)
    # "skills assessments Echotalk + EvoNexis Data Analytics (new) and Finflock ..."
    for m in re.finditer(r"skills assessments?\s+([^;()]+)", body, re.I):
        for name in re.split(r",|\+|\band\b", m[1]):
            add(name, "skills assessment")
    # "assessments unchanged: ClearTax (prep first), Finflock, Cavius, Echotalk"
    for m in re.finditer(r"assessments?[^:;]*:\s*([^;.]+)", body, re.I):
        for name in re.split(r",|\+|\band\b", m[1]):
            add(re.sub(r"\([^)]*\)", "", name), "skills assessment")
    # "UpTalkk AI interview", "TalentJoin Step 2 AI interview",
    # "ClearTax/Cavius/Reducate/Accredian/Unigrad + UpTalkk AI interview"
    for m in re.finditer(
            r"([A-Z][\w.]*(?:/[A-Z][\w.]*)*)(?:\s*\+\s*([A-Z][\w.]*))?"
            r"(?:\s+Step\s+\d+)?\s+AI interview", body):
        # A slash list before '+ X AI interview' names earlier skills
        # assessments; only the final name owns the AI interview.
        slash_kind = "skills assessment" if "/" in m[1] else "ai interview"
        for name in m[1].split("/"):
            add(name, slash_kind)
        if m[2]:
            add(m[2], "ai interview")
    # "DataVinci skills assessment", "Entrupy ML Intern Indeed screener"
    for m in re.finditer(r"\b([A-Z][\w.]*)\s+skills assessment\b", body):
        add(m[1], "skills assessment")
    for m in re.finditer(r"\b([A-Z][\w.]*)\b[^;.]{0,40}?\bscreener\b", body):
        add(m[1], "screener")
    return out


def _dedupe_apps(apps: list[Application]) -> list[Application]:
    seen: dict[tuple, Application] = {}
    for a in apps:
        key = (a.company.lower(), a.role.lower(), a.applied_on)
        seen.setdefault(key, a)
    return sorted(seen.values(), key=lambda a: (a.applied_on or "", a.company.lower()))


def _company_key(name: str) -> str:
    key = re.sub(r"\.ai\b", "", name.lower())
    key = re.sub(r"\b(technologies|systems|solutions|labs|india)\b", "", key)
    return re.sub(r"[^a-z0-9]", "", key)


def _dedupe_assessments(items: list[Assessment]) -> list[Assessment]:
    """One queue entry per company+kind. Prefer the application-row record
    (exact company spelling) over a pending-note mention; then most recent."""
    best: dict[tuple, Assessment] = {}
    for a in items:
        key = (_company_key(a.company), a.kind)
        cur = best.get(key)
        if cur is None:
            best[key] = a
            continue
        a_row = a.source.endswith("application row")
        cur_row = cur.source.endswith("application row")
        if (a_row and not cur_row) or (a_row == cur_row
                                       and (a.requested_on or "") > (cur.requested_on or "")):
            best[key] = a
    return sorted(best.values(), key=lambda a: (a.requested_on or "", a.company.lower()))


def parse_deadlines_file(path: Path, today: date) -> tuple[list[Deadline], str | None]:
    """Optional user-maintained deadlines.json: [{title, due, kind, source}]."""
    if not path.exists():
        return [], f"deadlines file not found: {path} (optional)"
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [], f"could not read deadlines file {path}: {exc}"
    out: list[Deadline] = []
    for item in raw if isinstance(raw, list) else []:
        due = parse_date(str(item.get("due", "")))
        title = sanitize(str(item.get("title", "")))
        if not due or not title:
            continue
        status, days = deadline_status(due, today)
        out.append(Deadline(title=title, due=due.isoformat(),
                            kind=sanitize(str(item.get("kind", "deadline"))),
                            source=sanitize(str(item.get("source", "deadlines file"))),
                            status=status, days_left=days))
    return sorted(out, key=lambda d: d.due), None


def parse_checklist(text: str) -> tuple[list[str], list[str]]:
    """Return (done, todo) from markdown '- [x]' / '- [ ]' lines."""
    done, todo = [], []
    for line in text.splitlines():
        m = re.match(r"\s*-\s*\[(x|X| )\]\s*(.+)", line)
        if m:
            (done if m[1].lower() == "x" else todo).append(sanitize(m[2]))
    return done, todo


def parse_numbered_list(text: str, heading_hint: str = "") -> list[str]:
    """Numbered items, optionally only under a heading containing the hint."""
    items, active = [], not heading_hint
    for line in text.splitlines():
        if line.startswith("#"):
            active = heading_hint.lower() in line.lower() if heading_hint else True
            continue
        if active:
            m = re.match(r"\s*\d+\.\s+(.+)", line)
            if m:
                items.append(sanitize(m[1]))
    return items


def read_text(path: Path) -> tuple[str, str | None]:
    if not path.exists():
        return "", f"file not found: {path}"
    try:
        return path.read_text(encoding="utf-8", errors="replace"), None
    except OSError as exc:
        return "", f"could not read {path}: {exc}"


def iso_today(value: str | None) -> date:
    if value:
        parsed = parse_date(value)
        if parsed:
            return parsed
        raise ValueError(f"invalid --today date: {value!r} (use YYYY-MM-DD)")
    return datetime.now().date()
