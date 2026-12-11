import copy
import json
from pathlib import Path

import pytest

from src.sources import fetch_company

FIXTURES = Path(__file__).parent / "fixtures"


def load(name):
    return json.loads((FIXTURES / f"{name}.json").read_text())


class FakeFetcher:
    """Maps a URL (or a (url, offset) pair for Workday list POSTs) to canned data."""

    def __init__(self, responses):
        self.responses = responses
        self.calls = []

    def fetch(self, url, method="GET", body=None, headers=None):
        self.calls.append((method, url, body))
        key = (url, body["offset"]) if body else url
        value = self.responses[key]
        if isinstance(value, Exception):
            raise value
        return value


def company(name):
    return {"name": name, "source": name.lower()}


def test_greenhouse_fixture():
    data = load("greenhouse_lyft")
    fetcher = FakeFetcher({"https://boards-api.greenhouse.io/v1/boards/lyft/jobs?content=true": data})
    result = fetch_company({"name": "Lyft", "source": "greenhouse", "slug": "lyft"}, fetcher)
    assert len(result.postings) == len(data["jobs"]) == 6
    assert result.reported_total == 143
    p = result.postings[0]
    assert (p.company, p.source_job_id) == ("Lyft", "8843341002")
    assert p.title == "Applied Scientist Intern, PhD (Summer 2027)"
    assert p.location == "San Francisco, CA"
    assert p.date_posted == "2026-09-28"  # first_published, not updated_at (2026-11-10)
    assert p.apply_url == "https://app.careerpuck.com/job-board/lyft/job/8843341002?gh_jid=8843341002"
    assert "&lt;" not in p.description and "<p>" in p.description  # HTML unescaped
    assert len(fetcher.calls) == 1


def test_lever_fixture():
    data = load("lever_palantir")
    fetcher = FakeFetcher({"https://api.lever.co/v0/postings/palantir?mode=json": data})
    result = fetch_company({"name": "Palantir", "source": "lever", "slug": "palantir"}, fetcher)
    assert len(result.postings) == len(data) == 6
    assert result.reported_total is None
    p = result.postings[0]
    assert p.source_job_id == "774cf5c9-bf6a-4d77-bf60-d50ef1beb1a0"
    assert p.title == "Deployment Strategist, Internship"
    assert p.location == "Paris, France"  # location and allLocations de-duplicated
    assert p.date_posted == "2026-05-11"
    assert (p.employment_type, p.workplace_type) == ("Internship", "onsite")
    assert p.apply_url.startswith("https://jobs.lever.co/palantir/")
    assert p.description


def test_lever_description_includes_lists_and_additional():
    job = copy.deepcopy(load("lever_palantir")[0])
    job.update(description="<div>intro</div>", additional="<div>closing</div>",
               lists=[{"text": "Requirements", "content": "<li>Python</li>"}])
    fetcher = FakeFetcher({"https://api.lever.co/v0/postings/x?mode=json": [job]})
    (p,) = fetch_company({"name": "X", "source": "lever", "slug": "x"}, fetcher).postings
    assert "intro" in p.description and "Requirements" in p.description
    assert "<li>Python</li>" in p.description and "closing" in p.description


@pytest.mark.parametrize("name,count", [("notion", 4), ("ramp", 6)])
def test_ashby_fixtures(name, count):
    data = load(f"ashby_{name}")
    url = f"https://api.ashbyhq.com/posting-api/job-board/{name}?includeCompensation=true"
    result = fetch_company({"name": name.title(), "source": "ashby", "slug": name}, FakeFetcher({url: data}))
    assert len(result.postings) == count
    assert result.reported_total is None
    p = result.postings[0]
    assert p.employment_type == "Intern" and p.date_posted and p.apply_url and p.description
    assert "compensation" in p.raw


def test_ashby_joins_secondary_locations_and_skips_unlisted():
    data = load("ashby_notion")
    assert data["jobs"][0]["secondaryLocations"]
    data["jobs"][1]["isListed"] = False
    url = "https://api.ashbyhq.com/posting-api/job-board/notion?includeCompensation=true"
    result = fetch_company({"name": "Notion", "source": "ashby", "slug": "notion"}, FakeFetcher({url: data}))
    assert len(result.postings) == 3
    assert result.postings[0].location == "San Francisco, California; New York, New York"
