"""Greenhouse job board API: one request returns every job with its description."""
import html

from .base import Posting, SourceResult, iso_date

URL = "https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true"


def fetch(company, fetcher, keep=None):  # keep is unused: one call returns everything
    data = fetcher.fetch(URL.format(slug=company["slug"]))
    jobs = data.get("jobs", [])
    postings = [
        Posting(
            company=company["name"],
            source_job_id=str(job["id"]),
            title=job["title"],
            location=(job.get("location") or {}).get("name"),
            # first_published is the real posting date; updated_at is not
            date_posted=iso_date(job.get("first_published")),
            apply_url=job.get("absolute_url"),
            description=html.unescape(job.get("content") or ""),  # Greenhouse serves HTML escaped
            raw=job,
        )
        for job in jobs
    ]
    return SourceResult(postings, (data.get("meta") or {}).get("total"))
