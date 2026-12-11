"""Intern filter and title-based category (Plan step 4). The rule is documented in the README."""
import re

INTERN_RE = re.compile(
    r"\b(intern(ship)?s?|co-?ops?|working students?|students?|apprentice(ship)?s?|placements?)\b", re.I)
NEW_GRAD_RE = re.compile(r"\b(new[- ]?grad(uate)?s?|university grad(uate)?s?|early career)\b", re.I)
# The description must state a fixed-term intern programme for a title without a keyword to pass.
PROGRAMME_RE = re.compile(r"\b(this|the) (\w+ )?(internship|intern program(me)?)\b|fixed[- ]term intern", re.I)

ENGINEERING_RE = re.compile(
    r"engineer|developer|software|\bswe\b|\bsde\b|programmer|scientist|research|machine learning|\bml\b|\bai\b"
    r"|quant|firmware|silicon|\basic\b|\brtl\b|\bvlsi\b|security|devops|\bsre\b", re.I)
NON_SOFTWARE_RE = re.compile(
    r"mechanical|civil|sales|manufactur|solutions engineer|field engineer|marketing|product manage|\bmba\b"
    r"|relationship|strateg|recruit|finance operator", re.I)

# First match wins, so full-stack comes before frontend/backend.
CATEGORIES = [
    ("ML/AI", r"machine learning|\bml\b|\bai\b|deep learning|applied scientist|research scientist|\bllm\b"),
    ("mobile", r"\bios\b|android|mobile"),
    ("full-stack", r"full[- ]?stack"),
    ("frontend", r"front[- ]?end|\bui\b|\bweb\b"),
    ("backend", r"back[- ]?end|\bapi\b|server"),
    ("security", r"security"),
    ("quant", r"quant"),
    ("hardware", r"hardware|firmware|silicon|\basic\b|\brtl\b|\bvlsi\b|embedded|verification|chip|gpu architecture"),
    ("infrastructure", r"infrastructure|platform|devops|\bsre\b|reliability|systems?\b|cloud|\bnetwork"),
    ("data", r"\bdata\b|analytics"),
]
CATEGORIES = [(name, re.compile(rx, re.I)) for name, rx in CATEGORIES]


def category(title):
    """Category from the title, or None if the title is not a software-engineering role."""
    if not ENGINEERING_RE.search(title) or NON_SOFTWARE_RE.search(title):
        return None
    return next((name for name, rx in CATEGORIES if rx.search(title)), "other")


def is_software_title(title):
    return category(title) is not None


def is_intern(title, employment_type=None, description=""):
    if INTERN_RE.search(title) or (employment_type and INTERN_RE.search(employment_type)):
        return True
    if NEW_GRAD_RE.search(title):
        return False
    return bool(PROGRAMME_RE.search(description))
