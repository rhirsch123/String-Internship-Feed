"""Source adapters. Each module exposes `fetch(company, fetcher) -> SourceResult`.

Adding a company is a `companies.yaml` entry; adding a platform is one module plus one line here.
"""
from . import ashby, greenhouse, lever, workday

ADAPTERS = {"greenhouse": greenhouse, "lever": lever, "ashby": ashby, "workday": workday}


def fetch_company(company, fetcher, keep=None):
    """Dispatch to the adapter named by `source`. `keep(title)` pre-filters before per-posting calls (Workday)."""
    try:
        adapter = ADAPTERS[company["source"]]
    except KeyError:
        raise ValueError(f"unknown source {company['source']!r} for {company['name']}") from None
    return adapter.fetch(company, fetcher, keep)
