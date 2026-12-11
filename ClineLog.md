# ClineLog

Ambiguities resolved independently.

| Ambiguity | Decision | Why |
|---|---|---|
| String Web Access API shape is unknown | Read the docs and make one live call before designing the fetch layer (Plan step 0) | Avoids building on a wrong assumption; request budget is small |
| What counts as an internship when the title lacks "intern" | Keyword rule (co-op, student, apprentice, placement) plus description check; new-grad roles excluded | Simple, explainable, and easy to document in the README |
| Only software engineering internships? | Yes, non-engineering interns are filtered out | Problem is aimed at SWE-internship seekers |
| Meaning of "date posted" when a board lacks it | Use created/updated date if present, else `null` | "Leave empty when not stated"; gap documented |
| Output format | JSON file first, CLI table summary | Matches the request; easy to put a frontend on later |
| Which LLM for extraction | Cheapest suitable model with a JSON schema, regex first | $2 model budget |
| Which companies (Plan step 0) | Lyft (Greenhouse), Palantir (Lever), Notion and Ramp (Ashby), NVIDIA (Workday) | Each was probed live through String. Each has real SWE-intern postings and a date field. Lyft, Palantir, Notion and Ramp expose pay in the text or a compensation field. NVIDIA covers the required non-hosted-board source and has a server-side intern facet. |
| NVIDIA postings state no pay, work mode or duration | Kept NVIDIA anyway; those fields will be `null` | Shows the "null, never guess" rule on real data. The other four companies cover the pay fields. |
| Virtual environment | Skipped. Dependencies are installed globally | The global pip config (`user=true`) blocked venv installs, and the user said to install globally. This overrides Plan step 1's venv instruction. |
| Where the String API key lives | Local `.env`, which is gitignored. `.env.example` has a blank placeholder | Follows the no-secrets-in-code rule. |
| Does a retry count toward the 150-request cap? | Yes. `requests_made` counts every HTTP call to String, and the cap is checked before each attempt | The cap is a hard budget on calls to String, and retried calls are billed too (a billed-failure rule is unverified) |
| Should failed responses be cached? | No, only successful `data` is cached | A cached error would hide a transient failure on the next run |
| Cache key | Hash of the whole String payload (url, method, body, headers), not just the URL | Workday list pages are POSTs to one URL with different bodies. A URL-only key would collide. |
| Destination 4xx (e.g. 404) inside a 200 String envelope | Raise `FetchError` immediately, no retry | A missing board will not fix itself and a retry wastes budget. Destination 5xx and 429 still retry. |
| Client-side rate limiting | Not built | Sequential calls stay far below 15 req/s, and a 429 is handled by retry. Add one if the pipeline is parallelised. |
| Keyless String access | Not used. A key is required, and a missing one raises `FetchError` | The Plan's request cap and billing assume the project key |
| `.env.example` holds what look like real keys | Left unchanged and flagged to the user | Editing it is outside step 2, and the user may have put them there on purpose. This contradicts the "blank placeholder" entry above. |
| Which Greenhouse date is "date posted" | `first_published`, not `updated_at` | It is the real publish date, which improves on the gap the Plan expected. Verified in the fixture (2026-09-28 vs 2026-11-10). |
| Workday has no absolute posting date in the list | Use the detail's `startDate`, which matched "Posted N Days Ago" in the fixture | It is the only machine-readable date. The assumption is unverified against a long-lived posting. |
| Workday list entry with no `title` or `externalPath` | Skip it and record it in `SourceResult.errors` | Seen live (offset 80, one entry with only `bulletFields`). There is no detail URL, so it can't be fetched. NVIDIA therefore yields at most 142 of its reported 143. |
| Workday `total` is 0 on pages after the first | Capture `total` at offset 0 only and stop when a page is short or `offset >= total` | Observed live. Trusting later pages would have ended pagination too early. |
| Multiple locations in one posting | Joined with `; `, de-duplicated (Lever `allLocations`, Ashby `secondaryLocations`) | Keeps one record per posting. Splitting into records is left to step 5 if needed. |
| Ashby postings with `isListed: false` | Dropped | They are not publicly visible, so they are not openings. |
| Leading whitespace in titles (e.g. Ramp " Software Engineer, Security") | Adapters keep raw titles | Cleanup belongs to the step 5 normaliser. |
| Greenhouse `absolute_url` points to a careerpuck.com redirect, not greenhouse.io | Use it as `apply_url` as served | It is the board's own canonical link. |
| Secret in `.clinerules` (line 57) | Not committed. Flagged to the user | I did not edit the user's rules file, and the key is also in the ignored `.env`. |
| Keyword filter matches "Internal"/"International" | The filter (step 4) must use word boundaries, e.g. `\bintern(ship)?s?\b` | Found during recon. A bare substring match gave false positives. |
| Which model for term/season | `claude-haiku-4-5` via tool-use with a JSON schema; prices hard-coded in `extract.py` | Cheapest suitable model. The price constants may drift, so update them if pricing changes. |
| Run without `ANTHROPIC_API_KEY` | Run anyway with regex-only extraction and print a warning | The key was blank in `.env`, and the pipeline should still produce a feed. The LLM path is covered by mocked tests only and was not run live. |
| Which fields use the LLM | Only `term` and `season`, and only when regex finds no season-year in the title or text | Pay and work mode come reliably from structured data or regex. The model is only needed for phrasing like "12 weeks", which keeps cost near zero. |
| Pay from Ashby vs text | Ashby's `compensation.summaryComponents` Salary entry wins over text regex | Structured data is more reliable than parsing prose. |
| Work mode when text names several modes | `null` | "Hybrid or remote" does not state one mode, and a guess would break the null rule. |
| Non-software titles | Dropped by a title blocklist (marketing, product management, MBA, sales, strategy, ...) after an engineering keyword check | Cheap and explainable. Some edge titles will be misjudged, and the README says so. |
| Category for generic titles | `other` (e.g. "Software Engineer Intern") | The title states no specialty. The Plan's model fallback for category is not built, to keep this bare-bones. |

