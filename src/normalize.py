"""Posting -> schema record skeleton plus plain description text (Plan step 5)."""
import re
from html.parser import HTMLParser

BLOCK_TAGS = {"p", "div", "br", "li", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "h6", "tr"}


class _Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []

    def handle_starttag(self, tag, attrs):
        self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if tag in BLOCK_TAGS:
            self.parts.append("\n")

    def handle_data(self, data):
        self.parts.append(data)


def html_to_text(html):
    parser = _Text()
    parser.feed(html or "")
    lines = (re.sub(r"[ \t\xa0]+", " ", line).strip() for line in "".join(parser.parts).splitlines())
    return "\n".join(line for line in lines if line)


def clean(value):
    return re.sub(r"\s+", " ", value).strip() or None if value else None


def normalize(posting):
    """Return (record with extraction fields still null, plain description text)."""
    record = {
        "company": posting.company,
        "role": clean(posting.title),
        "location": clean(posting.location),
        "date_posted": posting.date_posted,
        "apply_url": posting.apply_url,
        "source_job_id": posting.source_job_id,
    }
    return record, html_to_text(posting.description)
