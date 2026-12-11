"""Common shape returned by every source adapter."""
from dataclasses import dataclass, field
from datetime import date, datetime, timezone


@dataclass
class Posting:
    company: str
    source_job_id: str
    title: str
    location: str | None
    date_posted: str | None  # YYYY-MM-DD, or None if the source does not state it
    apply_url: str | None
    description: str  # HTML as served by the source (entity-unescaped)
    employment_type: str | None = None  # source's own label, e.g. "Intern"
    workplace_type: str | None = None  # source's own label, e.g. "hybrid"
    raw: dict = field(default_factory=dict, repr=False)  # original record for later steps


@dataclass
class SourceResult:
    postings: list[Posting]
    reported_total: int | None  # the site's own count, None if it does not report one
    errors: list[str] = field(default_factory=list)  # postings skipped because their fetch failed


def iso_date(value):
    """Epoch milliseconds or an ISO-8601 string -> 'YYYY-MM-DD'; None if missing or unparseable."""
    try:
        if isinstance(value, (int, float)):
            return datetime.fromtimestamp(value / 1000, tz=timezone.utc).date().isoformat()
        if isinstance(value, str) and value:
            return date.fromisoformat(value[:10]).isoformat()
    except (ValueError, OverflowError, OSError):
        pass
    return None


def join_locations(*locations):
    """Join distinct, non-empty locations in order with '; '."""
    seen = []
    for loc in locations:
        if loc and loc not in seen:
            seen.append(loc)
    return "; ".join(seen) or None
