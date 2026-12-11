import json
from types import SimpleNamespace

import pytest

from src.extract import Extractor, pay_from_ashby, pay_from_text, term_from_text, work_mode
from src.normalize import html_to_text
from src.sources.base import Posting

ASHBY = json.load(open("tests/fixtures/ashby_ramp.json"))["jobs"][0]["compensation"]


def posting(title="Software Engineer Intern", raw=None, **kw):
    return Posting("Co", "1", title, kw.get("location"), None, None, "", workplace_type=kw.get("mode"), raw=raw or {})


@pytest.mark.parametrize("text,expected", [
    ("Pay is $40 - $50 per hour.", (40, 50, "USD", "hour")),
    ("Salary $8,000-$10,000 a month", (8000, 10000, "USD", "month")),
    ("$40-50K annually", (40000, 50000, "USD", "year")),
    ("£20 to £25 hourly", (20, 25, "GBP", "hour")),
    ("We pay $45/hour", (45, 45, "USD", "hour")),
    ("$30 - $40", (30, 40, "USD", None)),  # period not stated -> null, not guessed
])
def test_pay_from_text(text, expected):
    pay = pay_from_text(text)
    assert (pay["pay_min"], pay["pay_max"], pay["pay_currency"], pay["pay_period"]) == expected


def test_pay_absent():
    assert pay_from_text("Competitive compensation and a $5M budget.") is None


def test_pay_from_ashby():
    assert pay_from_ashby(ASHBY) == dict(pay_min=12500, pay_max=12500, pay_currency="USD", pay_period="month")
    assert pay_from_ashby(None) is None


def test_term_and_mode():
    assert term_from_text("SWE Intern (Summer 2027)", "") == ("Summer 2027", "Summer")
    assert term_from_text("SWE Intern", "Starts Autumn 2027") == ("Autumn 2027", "Fall")
    assert term_from_text("SWE Intern", "no dates") == (None, None)
    assert work_mode("Hybrid", None, "") == "hybrid"
    assert work_mode(None, "UK, Remote", "") == "remote"
    assert work_mode(None, "NYC", "This role is hybrid or remote") is None  # ambiguous -> null
    assert work_mode(None, "NYC", "") is None


def test_html_to_text():
    assert html_to_text("<p>A &amp; B</p><ul><li>one</li><li>two</li></ul>") == "A & B\none\ntwo"


class FakeClient:
    def __init__(self, answer):
        self.answer, self.calls = answer, 0
        self.messages = SimpleNamespace(create=self.create)

    def create(self, **kw):
        self.calls += 1
        block = SimpleNamespace(type="tool_use", input=self.answer)
        return SimpleNamespace(content=[block], usage=SimpleNamespace(input_tokens=1000, output_tokens=100))


def test_llm_used_only_when_regex_misses_and_verified(tmp_path):
    answer = {"term": {"value": "12 weeks", "evidence": "twelve-week program"},
              "season": {"value": "Summer", "evidence": "made up phrase"}}  # evidence absent -> dropped
    client = FakeClient(answer)
    ex = Extractor(client, cache_dir=tmp_path)
    out = ex.extract(posting(), "A twelve-week program in NYC.", "backend")
    assert (out["term"], out["season"], client.calls) == ("12 weeks", None, 1)
    assert ex.cost == pytest.approx(0.0015)
    ex.extract(posting(), "A twelve-week program in NYC.", "backend")  # cached
    assert client.calls == 1
    ex.extract(posting("SWE Intern (Summer 2027)"), "x", "backend")  # regex hit: no call
    assert client.calls == 1


@pytest.mark.parametrize("answer", [
    {"term": "12 weeks", "season": "Summer"},  # bare strings instead of {value, evidence}
    {"term": {"value": 12, "evidence": "12 weeks"}, "season": ["Summer"]},  # wrong types
    "not a dict",
    None,
])
def test_malformed_llm_answers_become_null(tmp_path, answer):
    out = Extractor(FakeClient(answer), cache_dir=tmp_path).extract(posting(), "A 12 weeks program.", "other")
    assert (out["term"], out["season"]) == (None, None)


def test_no_client_and_budget_cap(tmp_path):
    assert Extractor(None, cache_dir=tmp_path).extract(posting(), "nothing", "other")["term"] is None
    client = FakeClient({"term": None, "season": None})
    ex = Extractor(client, cache_dir=tmp_path, budget=0.001)
    ex.extract(posting(), "first", "other")
    ex.extract(posting(), "second", "other")  # over budget: skipped
    assert client.calls == 1
