import pytest

from src.filter import category, is_intern


@pytest.mark.parametrize("title,employment,expected", [
    ("Software Engineer Intern (Summer 2027)", None, True),
    ("Backend Engineering Co-op", None, True),
    ("Working Student, Platform", None, True),
    ("Software Engineer", "Internship", True),
    ("Software Engineer, New Grad", None, False),
    ("Internal Tools Engineer", None, False),  # word boundary: "Internal" is not "intern"
    ("International Software Engineer", None, False),
    ("Senior Software Engineer", None, False),
])
def test_is_intern(title, employment, expected):
    assert is_intern(title, employment) is expected


def test_is_intern_from_description():
    assert is_intern("Engineer", None, "Join us for this summer internship program.")
    assert not is_intern("Engineer", None, "Full-time role.")


@pytest.mark.parametrize("title,expected", [
    ("Software Engineering Intern, Frontend", "frontend"),
    ("Software Engineering Intern, iOS", "mobile"),
    ("Full Stack Engineer Intern", "full-stack"),
    ("Applied Scientist Intern, PhD", "ML/AI"),
    ("ASIC Physical Design Intern", "hardware"),
    ("Security Engineer Intern", "security"),
    ("Software Engineer Intern", "other"),
    ("Product Management MBA Intern", None),
    ("Technical Marketing Engineering Intern", None),
    ("Finance Operator Intern", None),
    ("Product Design Intern", None),
])
def test_category(title, expected):
    assert category(title) == expected
