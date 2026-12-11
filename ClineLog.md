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
| Keyword filter matches "Internal"/"International" | The filter (step 4) must use word boundaries, e.g. `\bintern(ship)?s?\b` | Found during recon. A bare substring match gave false positives. |
