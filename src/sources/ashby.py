"""Ashby public posting API: one request per board, compensation included."""
from .base import Posting, SourceResult, iso_date, join_locations

URL = "https://api.ashbyhq.com/posting-api/job-board/{slug}?includeCompensation=true"


def fetch(company, fetcher, keep=None):  # keep is unused: one call returns everything
    data = fetcher.fetch(URL.format(slug=company["slug"]))
    postings = [
        Posting(
            company=company["name"],
            source_job_id=job["id"],
            title=job["title"],
            location=join_locations(job.get("location"),
                                    *(s.get("location") for s in job.get("secondaryLocations") or [])),
            date_posted=iso_date(job.get("publishedAt")),
            apply_url=job.get("applyUrl") or job.get("jobUrl"),
            description=job.get("descriptionHtml") or "",
            employment_type=job.get("employmentType"),
            workplace_type=job.get("workplaceType"),
            raw=job,  # includes the structured `compensation` block for the extractor
        )
        for job in data.get("jobs", [])
        if job.get("isListed", True)
    ]
    return SourceResult(postings, None)
