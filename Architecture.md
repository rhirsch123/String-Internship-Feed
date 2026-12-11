# Architecture

Status: Plan steps 0-7 done; the pipeline runs end to end (`python -m src.main`). Steps 8-10 (diff, eval, stretch fields) are not built.

## Pipeline modules
- `src/filter.py`: `is_intern(title, employment_type, description)` implements the intern rule with word-boundary regexes. `category(title)` returns the category, or `None` for non-software titles. It is also the `keep` pre-filter passed to Workday, so detail calls are skipped for unwanted titles.
- `src/normalize.py`: `normalize(posting)` returns the base record (company, role, location, date, url, id) and plain text from the HTML description.
- `src/extract.py`: `Extractor.extract` fills category, term, season, pay and work mode. Pay comes from Ashby's structured compensation, else regex. Work mode comes from the source label, then the location, then an unambiguous text mention. Term and season come from a regex on "Summer 2027"-style text. Only when regex finds no term does it make one `claude-haiku-4-5` tool-use call, whose answer is cached by content hash. Each model value needs evidence found verbatim in the text. Cost is tracked and the call is skipped past the budget.
- `src/main.py`: loads `.env`, runs fetch -> filter -> normalise -> extract per company, de-duplicates by company + source id, writes `output/openings.json` and prints the summary. A failed company is reported as a warning and the run continues. `RequestCapExceeded` stops the run but still writes what was collected.

## Stack
- Python 3.12, `requests`, `pyyaml`, `anthropic` (extraction LLM), `pytest`.
- No frontend yet. `output/openings.json` is the single source of truth, so a UI can read it later.

## Data flow
`companies.yaml` -> source adapter (`src/sources/`) -> intern filter -> normaliser -> extractor -> `output/openings.json` + CLI table.

## String Web Access (confirmed in recon)
- Every careers-site request goes through `POST https://request.usestring.ai/v1/fetch` with `Authorization: Bearer $STRING_API_KEY`.
- Body: `{"url": ...}`; for POSTs also `method`, `body`, `headers`.
- Default `format: json` returns `{statusCode, headers, data, finalUrl}`. `data` is already parsed JSON for API endpoints, and the destination's status is in `statusCode`.
- Rate limit is 15 req/s on the Free/Starter rate. A `429` carries `Retry-After-Ms`. Billing type is reported in `x-billed-request-type`.

## Fetch client (`src/fetcher.py`)
- `Fetcher(api_key=None, max_requests=150, cache_dir="cache")`; the key defaults to `STRING_API_KEY`.
- `fetch(url, method="GET", body=None, headers=None)` returns the destination's parsed `data`. Adapters never call `requests` directly.
- Cache: one JSON file per request in `cache/`, keyed by a hash of the String payload (url, method, body, headers). A hit costs no request and does not count toward the cap. Failures are never cached.
- Cap: `requests_made` counts every HTTP call to String, retries included. Exceeding `max_requests` raises `RequestCapExceeded` before anything is sent.
- Retry: up to 3 retries on 429, 500, 502, 503, 504 and network errors. It waits `Retry-After-Ms` when given, otherwise exponential backoff with jitter. The destination's `statusCode` inside the envelope is checked too, so a target 503 retries and a target 404 raises `FetchError` immediately. 401, 402 and 403 are not retried.
- No client-side rate limiter. Requests run sequentially, well under the 15 req/s limit.

## Source adapters (`src/sources/`)
- `fetch_company(company, fetcher, keep=None) -> SourceResult` dispatches on the company's `source` through the `ADAPTERS` dict. A new platform is one module plus one dict entry; a new company is a `companies.yaml` entry.
- Common shape: `Posting(company, source_job_id, title, location, date_posted, apply_url, description, employment_type, workplace_type, raw)`. `raw` keeps the original record (e.g. Ashby `compensation`) for later steps. `SourceResult(postings, reported_total, errors)`.
- `reported_total` is the site's own count (Greenhouse `meta.total`, Workday first-page `total`), or `None` for Lever and Ashby, which do not report one. `errors` lists postings skipped because their fetch failed or the list entry was malformed. Step 7 compares these to warn on mismatches.
- Adapters do no filtering or cleanup beyond what the source needs (Greenhouse content is HTML-unescaped). Intern filtering is step 4 and text/location cleanup is step 5.
- Workday: paginates 20 per page until `total` is reached (the API reports `total` only on offset 0). `keep(title)` skips the detail call for unwanted titles. A failed detail call is recorded in `errors` and the rest continue, but `RequestCapExceeded` propagates.
- `date_posted`: Greenhouse `first_published` (not `updated_at`), Lever `createdAt`, Ashby `publishedAt`, Workday `startDate` (the list only gives "Posted N Days Ago").

## Sources
| Company | Adapter | Endpoint | Requests per run |
|---|---|---|---|
| Lyft | greenhouse | `boards-api.greenhouse.io/v1/boards/lyft/jobs?content=true` | 1 |
| Palantir | lever | `api.lever.co/v0/postings/palantir?mode=json` | 1 |
| Notion, Ramp | ashby | `api.ashbyhq.com/posting-api/job-board/{slug}?includeCompensation=true` | 1 each |
| NVIDIA | workday | `{host}/wday/cxs/nvidia/NVIDIAExternalCareerSite/jobs` (POST, 20 per page, server-side intern facet) + one detail GET per posting | about 8 list + one detail per posting |

## Decisions
- Greenhouse, Lever and Ashby return every posting with its description in one call, which keeps the 150-request budget.
- Workday is the non-hosted-board source and is filtered server-side by the "Intern (Fixed Term)" facet to avoid needless detail calls.
- Fixtures in `tests/fixtures/` come from live String calls, so tests stay offline and free.
