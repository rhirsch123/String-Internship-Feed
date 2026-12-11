"""Field extraction (Plan step 6): regex first, then one small-model call only for what regex missed.

Nothing is guessed: a field the text does not state is None, and every model value must come with
an evidence span that is found verbatim in the text, or it is dropped.
"""
import hashlib
import json
import re
from pathlib import Path

MODEL = "claude-haiku-4-5"
PRICE_PER_MTOK = {"input": 1.00, "output": 5.00}  # USD, Claude Haiku 4.5
SEASONS = ["Summer", "Fall", "Winter", "Spring"]

AMOUNT = r"(\d{1,3}(?:,\d{3})+|\d+)(\.\d+)?\s*([kK])?"
PERIOD = r"(?:per|/|a|an|each)\s*(hour|hr|month|mo|year|yr|week|wk)\b|(hourly|monthly|annual(?:ly)?|yearly|weekly)"
RANGE_RE = re.compile(rf"([$£€])\s?{AMOUNT}\s*(?:-|–|—|to)\s*(?:[$£€])?\s?{AMOUNT}", re.I)
SINGLE_RE = re.compile(rf"([$£€])\s?{AMOUNT}(?=\s*(?:{PERIOD}))", re.I)
PERIOD_RE = re.compile(PERIOD, re.I)
CURRENCY = {"$": "USD", "£": "GBP", "€": "EUR"}
PERIODS = {"hour": "hour", "hr": "hour", "hourly": "hour", "week": "week", "wk": "week", "weekly": "week",
           "month": "month", "mo": "month", "monthly": "month", "year": "year", "yr": "year",
           "annual": "year", "annually": "year", "yearly": "year"}
SEASON_RE = re.compile(r"\b(Summer|Fall|Autumn|Winter|Spring)\s+(20\d\d)\b", re.I)
MODE_RES = {"remote": r"\bremote\b", "hybrid": r"\bhybrid\b", "onsite": r"\bon-?site\b|\bin-office\b"}
MODE_LABELS = {"remote": "remote", "hybrid": "hybrid", "onsite": "onsite", "on-site": "onsite"}

NO_PAY = dict(pay_min=None, pay_max=None, pay_currency=None, pay_period=None)


def _number(whole, frac, k):
    value = float(whole.replace(",", "") + (frac or "")) * (1000 if k else 1)
    return int(value) if value == int(value) else value


def _period(text):
    m = PERIOD_RE.search(text)
    return PERIODS[(m.group(1) or m.group(2)).lower()] if m else None


def pay_from_ashby(compensation):
    """Ashby's structured compensation block: the first Salary component."""
    for comp in (compensation or {}).get("summaryComponents") or []:
        if comp.get("compensationType") == "Salary" and comp.get("minValue") is not None:
            unit = (comp.get("interval") or "").split()[-1].lower()
            return dict(pay_min=comp["minValue"], pay_max=comp.get("maxValue"),
                        pay_currency=comp.get("currencyCode"), pay_period=PERIODS.get(unit))
    return None


def pay_from_text(text):
    """First pay range (or single amount with a period) in the text; fields it does not state are None."""
    m = RANGE_RE.search(text)
    if m:
        lo, hi = _number(*m.group(2, 3, 4)), _number(*m.group(5, 6, 7))
        if m.group(4) is None and m.group(7) and lo < 1000:  # "$40-50K": the k applies to both
            lo *= 1000
        return dict(pay_min=lo, pay_max=hi, pay_currency=CURRENCY[m.group(1)],
                    pay_period=_period(text[m.end():m.end() + 40]))
    m = SINGLE_RE.search(text)
    if m:
        value = _number(*m.group(2, 3, 4))
        return dict(pay_min=value, pay_max=value, pay_currency=CURRENCY[m.group(1)],
                    pay_period=_period(text[m.end():m.end() + 40]))
    return None


def work_mode(label, location, text):
    """Source label, then location, then a single unambiguous mode named in the text."""
    if label and label.lower() in MODE_LABELS:
        return MODE_LABELS[label.lower()]
    if location and re.search(MODE_RES["remote"], location, re.I):
        return "remote"
    found = {mode for mode, rx in MODE_RES.items() if re.search(rx, text, re.I)}
    return found.pop() if len(found) == 1 else None


def term_from_text(title, text):
    """('Summer 2027', 'Summer') from the title, else the description; (None, None) if absent."""
    m = SEASON_RE.search(title) or SEASON_RE.search(text)
    if not m:
        return None, None
    season = m.group(1).capitalize()
    return f"{season} {m.group(2)}", "Fall" if season == "Autumn" else season


SCHEMA = {
    "type": "object",
    "properties": {
        "term": {"type": ["object", "null"], "description": "Internship period as written, e.g. '12 weeks'",
                 "properties": {"value": {"type": "string"}, "evidence": {"type": "string"}},
                 "required": ["value", "evidence"]},
        "season": {"type": ["object", "null"], "description": "Summer, Fall, Winter or Spring",
                   "properties": {"value": {"type": "string", "enum": SEASONS}, "evidence": {"type": "string"}},
                   "required": ["value", "evidence"]},
    },
    "required": ["term", "season"],
}
PROMPT = ("Extract fields from this internship posting. Use null for any field the text does not state; "
          "never guess. 'evidence' must be an exact substring copied from the posting.\n\n"
          "Title: {title}\n\n{text}")


def _norm(s):
    return re.sub(r"\s+", " ", s).strip().lower()


class Extractor:
    def __init__(self, client=None, cache_dir="cache", budget=2.00, max_chars=6000):
        self.client, self.budget, self.max_chars = client, budget, max_chars
        self.cache_dir = Path(cache_dir)
        self.cost = 0.0
        self.calls = 0
        self.input_tokens = self.output_tokens = 0

    def _llm(self, title, text):
        """Raw model answer for term/season, cached by content hash. None if no model or over budget."""
        text = text[:self.max_chars]
        key = hashlib.sha256(f"{MODEL}\n{title}\n{text}".encode()).hexdigest()
        path = self.cache_dir / f"llm_{key}.json"
        if path.exists():
            return json.loads(path.read_text())
        if self.client is None or self.cost >= self.budget:
            return None
        resp = self.client.messages.create(
            model=MODEL, max_tokens=300,
            tools=[{"name": "record", "description": "Record the extracted fields", "input_schema": SCHEMA}],
            tool_choice={"type": "tool", "name": "record"},
            messages=[{"role": "user", "content": PROMPT.format(title=title, text=text)}])
        self.calls += 1
        self.input_tokens += resp.usage.input_tokens
        self.output_tokens += resp.usage.output_tokens
        self.cost += (resp.usage.input_tokens * PRICE_PER_MTOK["input"]
                      + resp.usage.output_tokens * PRICE_PER_MTOK["output"]) / 1e6
        answer = next((b.input for b in resp.content if b.type == "tool_use"), {})
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(answer))
        return answer

    @staticmethod
    def _verified(answer, name, text, title):
        field = answer.get(name) if isinstance(answer, dict) else None
        if not isinstance(field, dict):  # the model sometimes returns a bare string instead of {value, evidence}
            return None
        value, evidence = field.get("value"), field.get("evidence")
        if not isinstance(value, str) or not isinstance(evidence, str) or not value or not evidence:
            return None
        evidence = _norm(evidence)
        if evidence not in _norm(text) and evidence not in _norm(title):
            return None  # hallucination guard: evidence must appear in the source text
        return value if name != "season" or value in SEASONS else None

    def extract(self, posting, text, category):
        """Schema fields beyond the basics, for one posting whose description is already plain text."""
        compensation = posting.raw.get("compensation") if isinstance(posting.raw, dict) else None
        pay = pay_from_ashby(compensation) or pay_from_text(text) or NO_PAY
        term, season = term_from_text(posting.title, text)
        if term is None:
            answer = self._llm(posting.title, text)
            term = self._verified(answer, "term", text, posting.title)
            season = self._verified(answer, "season", text, posting.title)
        return {"category": category, "term": term, "season": season, **pay,
                "work_mode": work_mode(posting.workplace_type, posting.location, text)}

