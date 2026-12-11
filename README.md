# Internship Openings Feed

Collects software-engineering internship postings from a handful of company career boards, fetched through the String Web Access API, and normalises them into `output/openings.json`. See `Plan.md` for the build plan and `Architecture.md` for the current design.

## Setup
```
pip install -r requirements.txt
cp .env.example .env   # add STRING_API_KEY and ANTHROPIC_API_KEY
```
A virtual environment is optional. It was skipped in this checkout because of a global pip `user=true` setting.

Status: scaffold only (Plan steps 0-1). Run instructions, the internship rule and known gaps will be added in step 11.
