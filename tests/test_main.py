import json
from pathlib import Path

from src.extract import Extractor
from src.main import FIELDS, run

FIXTURES = Path(__file__).parent / "fixtures"


class FakeFetcher:
    def fetch(self, url, method="GET", body=None, headers=None):
        return json.loads((FIXTURES / "ashby_ramp.json").read_text())


def test_pipeline_filters_and_matches_schema(tmp_path):
    companies = [{"name": "Ramp", "source": "ashby", "slug": "ramp"}]
    records, stats, warnings = run(companies, FakeFetcher(), Extractor(None, cache_dir=tmp_path))
    roles = [r["role"].strip() for r in records]
    assert "Risk Strategy Intern" not in roles and "Applied Scientist Intern" in roles
    assert all(list(r) == FIELDS for r in records)
    assert stats[0]["fetched"] == 6 and stats[0]["kept"] == len(records) == 5
    assert records[0]["pay_period"] == "month" and records[0]["work_mode"] == "hybrid"
    assert not warnings
