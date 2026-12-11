"""Pipeline and CLI (Plan step 7): fetch -> filter -> normalise -> extract -> JSON + summary table."""
import argparse
import json
import os
from pathlib import Path

import yaml

from .extract import Extractor
from .fetcher import FetchError, Fetcher, RequestCapExceeded
from .filter import category, is_intern, is_software_title
from .normalize import normalize
from .sources import fetch_company

FIELDS = ["company", "role", "location", "date_posted", "apply_url", "source_job_id", "category", "term",
          "season", "pay_min", "pay_max", "pay_currency", "pay_period", "work_mode"]


def load_env(path=".env"):
    """Minimal .env loader (no extra dependency); real environment variables win."""
    if Path(path).exists():
        for line in Path(path).read_text().splitlines():
            key, sep, value = line.partition("=")
            if sep and not line.lstrip().startswith("#"):
                os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


def make_client():
    if not os.environ.get("ANTHROPIC_API_KEY"):
        return None
    import anthropic
    return anthropic.Anthropic()


def run(companies, fetcher, extractor):
    """Return (records, per-company stats, warnings)."""
    records, stats, warnings, seen = [], [], [], set()
    for company in companies:
        stat = {"company": company["name"], "fetched": 0, "reported": None, "kept": 0}
        stats.append(stat)
        try:
            result = fetch_company(company, fetcher, keep=is_software_title)
        except RequestCapExceeded as e:
            warnings.append(f"{company['name']}: {e}; stopping")
            break
        except FetchError as e:
            warnings.append(f"{company['name']}: {e}")
            continue
        stat["fetched"], stat["reported"] = len(result.postings), result.reported_total
        warnings += [f"{company['name']}: skipped posting: {e}" for e in result.errors]
        for posting in result.postings:
            record, text = normalize(posting)
            cat = category(record["role"] or "")
            if cat is None or not is_intern(record["role"], posting.employment_type, text):
                continue
            if (posting.company, posting.source_job_id) in seen:
                continue
            seen.add((posting.company, posting.source_job_id))
            record.update(extractor.extract(posting, text, cat))
            records.append({f: record.get(f) for f in FIELDS})
            stat["kept"] += 1
    return records, stats, warnings


def print_summary(records, stats, warnings, fetcher, extractor):
    def pay(r):
        if r["pay_min"] is None:
            return "-"
        rng = f"{r['pay_min']:g}" + (f"-{r['pay_max']:g}" if r["pay_max"] != r["pay_min"] else "")
        return f"{r['pay_currency'] or ''} {rng}/{r['pay_period'] or '?'}".strip()

    rows = [(r["company"], (r["role"] or "")[:44], (r["location"] or "-")[:26], r["category"],
             r["term"] or "-", r["work_mode"] or "-", pay(r)) for r in records]
    header = ("Company", "Role", "Location", "Category", "Term", "Mode", "Pay")
    widths = [max(len(str(x)) for x in col) for col in zip(header, *rows)]
    for row in [header, *rows]:
        print("  ".join(str(x).ljust(w) for x, w in zip(row, widths)))
    print(f"\n{len(records)} internship openings")
    for s in stats:
        reported = "n/a" if s["reported"] is None else s["reported"]
        print(f"  {s['company']}: kept {s['kept']} of {s['fetched']} fetched (site reports {reported} total)")
    for w in warnings:
        print(f"WARNING: {w}")
    print(f"String requests: {fetcher.requests_made}/{fetcher.max_requests} (cache hits {fetcher.cache_hits})")
    print(f"Model: {extractor.calls} calls, {extractor.input_tokens} in / {extractor.output_tokens} out tokens, "
          f"cost ${extractor.cost:.4f}/${extractor.budget:.2f}")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Collect SWE internship openings into JSON.")
    parser.add_argument("--companies", default="companies.yaml")
    parser.add_argument("--out", default="output/openings.json")
    parser.add_argument("--max-requests", type=int, default=150)
    parser.add_argument("--budget", type=float, default=2.00, help="model spend cap in USD")
    args = parser.parse_args(argv)

    load_env()
    companies = yaml.safe_load(Path(args.companies).read_text())["companies"]
    fetcher = Fetcher(max_requests=args.max_requests)
    extractor = Extractor(client=make_client(), budget=args.budget)
    if extractor.client is None:
        print("WARNING: ANTHROPIC_API_KEY not set; term/season come from regex only")

    records, stats, warnings = run(companies, fetcher, extractor)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(records, indent=2, ensure_ascii=False) + "\n")
    print_summary(records, stats, warnings, fetcher, extractor)
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()
