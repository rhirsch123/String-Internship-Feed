"""Lever postings API: one request returns every posting (no pagination, no reported total)."""
from .base import Posting, SourceResult, iso_date, join_locations

URL = "https://api.lever.co/v0/postings/{slug}?mode=json"


def _description(job):
    """Lever splits a posting into intro, named lists (each with <li> content) and a closing section."""
    parts = [job.get("description") or ""]
    for item in job.get("lists") or []:
        parts.append(f"<h3>{item.get('text', '')}</h3><ul>{item.get('content', '')}</ul>")
    parts.append(job.get("additional") or "")
    return "\n".join(p for p in parts if p)


def fetch(company, fetcher, keep=None):  # keep is unused: one call returns everything
    jobs = fetcher.fetch(URL.format(slug=company["slug"]))
    postings = []
    for job in jobs:
        cats = job.get("categories") or {}
        postings.append(Posting(
            company=company["name"],
            source_job_id=job["id"],
            title=job["text"],
            location=join_locations(cats.get("location"), *(cats.get("allLocations") or [])),
            date_posted=iso_date(job.get("createdAt")),
            apply_url=job.get("applyUrl") or job.get("hostedUrl"),
            description=_description(job),
            employment_type=cats.get("commitment"),
            workplace_type=job.get("workplaceType"),
            raw=job,
        ))
    return SourceResult(postings, None)
