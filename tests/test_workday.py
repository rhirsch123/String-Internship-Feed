import pytest

from src.fetcher import FetchError, RequestCapExceeded
from src.sources import fetch_company
from src.sources.base import iso_date, join_locations
from src.sources.workday import PAGE_SIZE
from test_sources import FakeFetcher, load

BASE = "https://nvidia.wd5.myworkdayjobs.com/wday/cxs/nvidia/NVIDIAExternalCareerSite"
COMPANY = {"name": "NVIDIA", "source": "workday", "host": "nvidia.wd5.myworkdayjobs.com",
           "tenant": "nvidia", "site": "NVIDIAExternalCareerSite", "search_text": "software",
           "facets": {"workerSubType": ["0c40f6bd1d8f10adf6dae42e46d44a17"]}}


def entry(i, title=None):
    return {"title": title or f"Software Intern {i}", "externalPath": f"/job/x/Intern-{i}",
            "locationsText": "US", "postedOn": "Posted 1 Day Ago", "bulletFields": [f"JR{i}"]}


def paged(n, total=None):
    """List pages for n entries; like the real API, only offset 0 reports the total."""
    entries = [entry(i) for i in range(n)]
    responses = {}
    for offset in range(0, max(n, 1), PAGE_SIZE):
        responses[(f"{BASE}/jobs", offset)] = {
            "total": (n if total is None else total) if offset == 0 else 0,
            "jobPostings": entries[offset:offset + PAGE_SIZE]}
    for e in entries:
        responses[BASE + e["externalPath"]] = {"jobPostingInfo": {
            "title": e["title"], "jobReqId": e["bulletFields"][0], "location": "US, CA, Santa Clara",
            "startDate": "2026-11-25", "jobDescription": "<p>d</p>", "externalUrl": "https://x/" + e["bulletFields"][0]}}
    return responses


def test_fixture_list_and_detail():
    list_page = load("workday_nvidia")["list"]
    detail = load("workday_nvidia")["detail"]
    first = list_page["jobPostings"][0]
    responses = {(f"{BASE}/jobs", 0): {**list_page, "jobPostings": [first]},
                 BASE + first["externalPath"]: detail}
    fetcher = FakeFetcher(responses)
    result = fetch_company(COMPANY, fetcher)
    assert result.reported_total == 143
    (p,) = result.postings
    assert p.source_job_id == "JR2023492"
    assert p.title == "NVIDIA 2027 Internships: Systems Software Engineering"
    assert p.location == "US, CA, Santa Clara"
    assert p.date_posted == "2026-11-25"
    assert p.apply_url.startswith("https://nvidia.wd5.myworkdayjobs.com/")
    assert "12-week" in p.description
    # first call is the list POST with the server-side intern facet and search text
    method, url, body = fetcher.calls[0]
    assert (method, url) == ("POST", f"{BASE}/jobs")
    assert body["appliedFacets"] == COMPANY["facets"] and body["searchText"] == "software"
    assert fetcher.calls[1][:2] == ("GET", BASE + first["externalPath"])


def test_fixture_page_has_expected_shape():
    page = load("workday_nvidia")["list"]
    assert len(page["jobPostings"]) == PAGE_SIZE and page["total"] == 143


def test_paginates_until_all_pages_read():
    fetcher = FakeFetcher(paged(45))
    result = fetch_company(COMPANY, fetcher)
    assert len(result.postings) == 45 and result.reported_total == 45
    assert [c[2]["offset"] for c in fetcher.calls if c[0] == "POST"] == [0, 20, 40]
    assert len(fetcher.calls) == 3 + 45  # 3 list pages + one detail per posting


def test_exact_multiple_of_page_size_stops_without_extra_page():
    fetcher = FakeFetcher(paged(40))
    assert len(fetch_company(COMPANY, fetcher).postings) == 40
    assert [c[2]["offset"] for c in fetcher.calls if c[0] == "POST"] == [0, 20]


def test_empty_result():
    result = fetch_company(COMPANY, FakeFetcher({(f"{BASE}/jobs", 0): {"total": 0, "jobPostings": []}}))
    assert result.postings == [] and result.reported_total == 0


def test_keep_filter_skips_detail_calls():
    fetcher = FakeFetcher(paged(25))
    result = fetch_company(COMPANY, fetcher, keep=lambda title: title.endswith(("1", "2")))
    assert len(result.postings) == 6  # indexes 1, 2, 11, 12, 21, 22
    assert len([c for c in fetcher.calls if c[0] == "GET"]) == 6


def test_failed_detail_is_recorded_and_others_kept():
    responses = paged(3)
    responses[BASE + "/job/x/Intern-1"] = FetchError("404")
    result = fetch_company(COMPANY, FakeFetcher(responses))
    assert [p.source_job_id for p in result.postings] == ["JR0", "JR2"]
    assert result.errors == ["404"]


def test_list_entry_without_title_or_path_is_recorded_not_fatal():
    responses = paged(3)
    responses[(f"{BASE}/jobs", 0)]["jobPostings"][1] = {"bulletFields": ["JR1"]}  # seen live on NVIDIA
    result = fetch_company(COMPANY, FakeFetcher(responses), keep=lambda title: True)
    assert [p.source_job_id for p in result.postings] == ["JR0", "JR2"]
    assert result.errors == ["list entry without title/externalPath: ['JR1']"]


def test_request_cap_during_details_propagates():
    responses = paged(3)
    responses[BASE + "/job/x/Intern-1"] = RequestCapExceeded("cap")
    with pytest.raises(RequestCapExceeded):
        fetch_company(COMPANY, FakeFetcher(responses))


def test_unknown_source_raises():
    with pytest.raises(ValueError, match="unknown source"):
        fetch_company({"name": "X", "source": "taleo"}, FakeFetcher({}))


def test_helpers():
    assert iso_date(1778517108152) == "2026-05-11"
    assert iso_date("2026-09-28T17:44:14-04:00") == "2026-09-28"
    assert iso_date(None) is None and iso_date("") is None and iso_date("garbage") is None
    assert join_locations("A", None, "A", "B") == "A; B"
    assert join_locations(None, "") is None
