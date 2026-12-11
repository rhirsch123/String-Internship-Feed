# Internship Openings Feed

Collects software-engineering internship postings from a handful of company career boards, fetched through the String Web Access API, and normalises them into `output/openings.json`. See `Plan.md` for the build plan and `Architecture.md` for the current design.

## Setup
```
pip install -r requirements.txt
cp .env.example .env   # add STRING_API_KEY and ANTHROPIC_API_KEY
```
A virtual environment is optional. It was skipped in this checkout because of a global pip `user=true` setting.

## Run
```
python -m src.main                  # writes output/openings.json and prints a summary table
python -m src.main --max-requests 150 --budget 2.00
pytest                              # offline: fixtures and mocked network/LLM
```
The summary prints String requests used (hard cap 150), model cost (cap $2), and found vs site-reported totals. Without `ANTHROPIC_API_KEY` the run still works; `term`/`season` then come from regex only. Responses are cached in `cache/`, so a rerun costs no requests.

## Internship rule
- Included if the title or the source's employment type contains `intern`, `internship`, `co-op`, `student`, `working student`, `apprentice` or `placement` (whole words, so "Internal" and "International" do not match), or the description says "this internship"/"fixed-term intern".
- Excluded: new-grad / university-grad titles without an intern keyword.
- Software engineering only: the title must look like an engineering/research role, and marketing, product management, MBA, sales, strategy and similar titles are dropped.
- Any field the posting does not state is `null`. Model-extracted values must quote evidence that appears in the posting, otherwise they are dropped.

## Known gaps
- Plan steps 8-10 (snapshot diff, accuracy eval, visa/grad-year fields) are not built.
- `category` is a title keyword rule, so e.g. "Software Engineer Intern" is `other`, and "AI Developer Technology" is `ML/AI`.
- NVIDIA pay, work mode and duration are mostly `null` because the postings do not state them. One NVIDIA list entry has no detail URL and is skipped (143 reported, 142 reachable).
- Palantir "Forward Deployed Software Engineer" internships are included as software roles; whether they count is a judgement call.
- Greenhouse reports its own total, but Lever, Ashby and Workday-after-filtering cannot be checked against a site total.
