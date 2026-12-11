# Plan: Internship Openings Feed

## 1. Core functionality

**Input**
- `companies.yaml`: one entry per company (name, source type, board URL or slug).
- Env vars: `STRING_API_KEY` and an LLM key (`ANTHROPIC_API_KEY`). `.env.example` documents both.

**Output**
- `output/openings.json`: a list of normalised records.
- A CLI table summary that also prints request and cost counts.

**Record schema**
```
company, role, location, date_posted, apply_url, source_job_id, category,
term, season, pay_min, pay_max, pay_currency, pay_period, work_mode
```
- `category` is one of: backend, frontend, full-stack, mobile, ML/AI, data, infrastructure, security, quant, hardware, other.
- Any field the text doesn't state is `null`. Nothing is guessed.
- Stretch fields: `visa_sponsorship`, `grad_years`.

## 2. Assumptions and ambiguities (also logged in ClineLog.md)

- **String Web Access API:** docs not yet read. Step 0 confirms endpoint, auth, response format (raw HTML vs rendered text), and JS rendering before the fetch layer is designed.
- **Companies:** 4-5, chosen for structured, login-free boards.
  - Greenhouse: `boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true` (one request returns all jobs with descriptions).
  - Lever: `api.lever.co/v0/postings/{slug}?mode=json`.
  - Ashby: public posting API (one request per board).
  - At least one non-hosted-board source (required): Workday (`/wday/cxs/.../jobs`, paginated, detail call per job) or a company's own careers site.
  - Final picks are made after checking each is reachable through String Web Access with no login.
- **"Fetched through String Web Access":** every HTTP call to a careers source goes through this API. No direct requests to those sites.
- **Internship rule** (to be written in the README):
  - Include if the title or job metadata contains `intern`, `internship`, `co-op`, `student`, `working student`, `apprentice` or `placement`, or the description states a fixed-term intern/student programme.
  - Exclude new-grad or university-grad full-time roles.
  - Non-"intern" titles pass a keyword prefilter, then a model check only when ambiguous.
- **Software engineering only:** non-engineering internships are filtered out.
- **Date posted:** the board's created/updated date where available (Greenhouse `updated_at` is not a true posting date, so this is a documented gap). Otherwise `null`.
- **Extraction:** regex for pay ranges and work mode. One small-model call per description for term, season and the rest. Strict JSON schema, "null if not stated".
- **Category:** title keyword rule first, model fallback if ambiguous.

## 3. Step-by-step build (each step testable)

0. **Recon:** read the String Web Access docs, make one live call, save samples to `tests/fixtures/`, pick companies.
1. **Scaffold:** `src/`, `tests/`, `README.md`, `Architecture.md`, `ClineLog.md`, `.env.example`, `requirements.txt`, MIT `LICENSE`, `.gitignore` (ignore `.env`, `cache/`, `output/`). Deps: `requests`, `pyyaml`, `pytest`, LLM SDK.
2. **Fetch client** (`src/fetcher.py`): String Web Access wrapper, request counter with hard cap (default 150), on-disk cache by URL, retry/backoff on 429/5xx.
   *Test:* mocked response, cache hit does not count, cap enforced.
3. **Source adapters** (`src/sources/`): greenhouse, lever, ashby, workday or custom site. Each returns raw postings in a common shape, handles pagination, and exposes the site's reported total.
   *Test:* parse saved fixtures, assert counts and fields.
4. **Intern filter** (`src/filter.py`): implements the written rule.
   *Test:* table of titles to include/exclude.
5. **Normaliser** (`src/normalize.py`): HTML to text, location cleanup, ISO dates, schema mapping.
6. **Extractor** (`src/extract.py`): regex first, then LLM for the rest. Tracks tokens and cost. Includes category.
   *Test:* regex unit tests plus mocked LLM.
7. **Pipeline and CLI** (`src/main.py`): fetch, filter, normalise, extract, write JSON, print table. Prints requests used/150, model cost/$2, and found vs site-reported totals.
8. **Snapshot diff** (stretch): key by `company + source_job_id`, report new, closed and changed (field-level diff).
9. **Accuracy eval** (stretch): 15 hand-labelled descriptions in `eval/labels.json`, `eval/run_eval.py` reports per-field accuracy.
10. **Stretch fields:** visa sponsorship, graduation years.
11. **README and handoff note:** setup, run, internship rule, known gaps, one failure case, AI output checked or corrected.
12. **Requirements-change buffer:** keep adapters and schema modular so a change touches one module.

## 4. Difficulties, edge cases, design decisions

- **Request budget:** prefer APIs that return the full listing with descriptions in one call. For Workday, filter server-side by "intern" before detail calls.
- **Completeness:** compare found count to the site's total and warn on mismatch.
- **Cost:** prefilter and regex run before any model call. Only intern postings reach the LLM. Use the cheapest suitable model. Cache extraction by description hash.
- **Messy data:** multiple locations, "Remote - US", mixed pay currencies/periods, "up to $X", terms like "Summer 2027" or "6 months", missing/odd dates, duplicate postings across locations, HTML-escaped text.
- **Hallucination:** require an evidence span per extracted field, verify it appears in the text, drop the field otherwise.
- **Safety:** read-only, no login/apply/submit, respect rate limits, secrets only in env vars.
- **Design decisions:** JSON is the single source of truth (a future frontend reads it, optionally via a thin API). Adapters are a plugin pattern, so a new company is a config entry. `null` is always preferred over a guess.

## 5. Testing and running locally

**Setup**
```
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # add keys
```

**Run**
```
python -m src.main --out output/openings.json
python -m src.main --diff        # compare to previous run
python -m eval.run_eval          # extraction accuracy
```

**Tests**
- `pytest`, using only saved fixtures and mocked network/LLM calls. Free and offline.
- Coverage: each adapter against its fixture, filter rule table, regex extractors, fetch cap and cache, diff logic, output schema validation.
- **Manual end-to-end check:** one live run, confirm request and cost counts, spot-check 5 records against the live pages.

