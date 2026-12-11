"""Workday CXS API: paginated list (POST) plus one detail GET per posting.

The list call reports `total` only on the first page (later pages return 0), so it is captured
from offset 0. `keep(title)` lets the caller drop postings before their detail call, which is
what keeps a run inside the request budget.
"""
from .base import Posting, SourceResult, iso_date, join_locations
from ..fetcher import FetchError, RequestCapExceeded

PAGE_SIZE = 20
BASE = "https://{host}/wday/cxs/{tenant}/{site}"


def fetch(company, fetcher, keep=None):
    base = BASE.format(host=company["host"], tenant=company["tenant"], site=company["site"])
    entries, total, offset = [], None, 0
    while True:
        body = {"appliedFacets": company.get("facets") or {}, "limit": PAGE_SIZE, "offset": offset,
                "searchText": company.get("search_text", "")}
        page = fetcher.fetch(f"{base}/jobs", method="POST", body=body,
                             headers={"Content-Type": "application/json"})
        if offset == 0:
            total = page.get("total")
        jobs = page.get("jobPostings") or []
        entries += jobs
        offset += PAGE_SIZE
        if len(jobs) < PAGE_SIZE or (total is not None and offset >= total):
            break

    postings, errors = [], []
    for entry in entries:
        if "title" not in entry or "externalPath" not in entry:
            # Seen live: a list entry with only bulletFields. No detail URL, so it cannot be fetched.
            errors.append(f"list entry without title/externalPath: {entry.get('bulletFields')}")
            continue
        if keep and not keep(entry["title"]):
            continue
        try:
            info = (fetcher.fetch(f"{base}{entry['externalPath']}") or {}).get("jobPostingInfo") or {}
        except RequestCapExceeded:
            raise
        except FetchError as e:  # one bad posting should not lose the whole company
            errors.append(str(e))
            continue
        postings.append(Posting(
            company=company["name"],
            source_job_id=info.get("jobReqId") or entry["bulletFields"][0],
            title=info.get("title") or entry["title"],
            location=join_locations(info.get("location"), *(info.get("additionalLocations") or [])),
            date_posted=iso_date(info.get("startDate")),  # matches "Posted N Days Ago" in the list
            apply_url=info.get("externalUrl"),
            description=info.get("jobDescription") or "",
            employment_type=info.get("timeType"),
            raw=info,
        ))
    return SourceResult(postings, total, errors)
