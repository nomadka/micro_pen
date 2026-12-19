from datetime import date

import pytest

from micropen.profile.parser import ProfileError, load_profile
from micropen.profile.writer import set_fact

PROFILE = """---
schema: micro-pen/profile@1
locale: en-GB
identity:
  name:
    given: Jane
    middle: Ann
    family: Doe
    order: given-family
  date_of_birth:
    value: 1990-04-12
    source: passport.pdf
    sensitivity: high
    confirm: each_use
contact:
  email: jane@example.com
choice_maps:
  gender:
    female: [Female, Woman]
documents:
  - path: ~/Documents/cv.pdf
    kind: cv
---

## About me

A short paragraph.

## Answer bank

Something else.
"""


def test_loads_facts_and_frontmatter(tmp_path):
    path = tmp_path / "profile.md"
    path.write_text(PROFILE, encoding="utf-8")
    profile = load_profile(path)

    assert profile.schema == "micro-pen/profile@1"
    assert profile.locale == "en-GB"
    assert profile.facts["identity.name.given"].as_text() == "Jane"
    assert profile.facts["identity.date_of_birth"].value == date(1990, 4, 12)
    assert profile.facts["identity.date_of_birth"].sensitivity == "high"
    assert profile.facts["identity.date_of_birth"].confirm == "each_use"
    assert profile.choice_maps["gender"]["female"] == ["Female", "Woman"]
    assert profile.documents[0]["kind"] == "cv"
    assert "A short paragraph." in profile.about
    assert "Something else." not in profile.about


def test_computes_full_name(tmp_path):
    path = tmp_path / "profile.md"
    path.write_text(PROFILE, encoding="utf-8")
    profile = load_profile(path)
    assert profile.full_name() == "Jane Ann Doe"


def test_family_given_name_order(tmp_path):
    text = PROFILE.replace("order: given-family", "order: family-given")
    path = tmp_path / "profile.md"
    path.write_text(text, encoding="utf-8")
    profile = load_profile(path)
    assert profile.full_name() == "Doe, Jane Ann"


def test_rejects_missing_frontmatter(tmp_path):
    path = tmp_path / "profile.md"
    path.write_text("# just markdown\n", encoding="utf-8")
    with pytest.raises(ProfileError):
        load_profile(path)


def test_rejects_unclosed_frontmatter(tmp_path):
    path = tmp_path / "profile.md"
    path.write_text("---\nschema: micro-pen/profile@1\n", encoding="utf-8")
    with pytest.raises(ProfileError):
        load_profile(path)


def test_reports_unknown_sensitivity(tmp_path):
    path = tmp_path / "profile.md"
    path.write_text(
        "---\nschema: micro-pen/profile@1\nidentity:\n  name:\n    given:\n      value: Jane\n      sensitivity: secret\n---\n",
        encoding="utf-8",
    )
    profile = load_profile(path)
    assert any("unknown sensitivity" in warning for warning in profile.warnings)


def test_set_fact_preserves_body_and_metadata(tmp_path):
    path = tmp_path / "profile.md"
    path.write_text(PROFILE, encoding="utf-8")

    updated = set_fact(path, "identity.date_of_birth", "1991-02-03")
    assert updated.text("identity.date_of_birth") == "1991-02-03"
    fact = updated.fact("identity.date_of_birth")
    assert fact.sensitivity == "high"
    assert fact.confirm == "each_use"
    assert fact.source == "passport.pdf"
    text = path.read_text(encoding="utf-8")
    assert "## About me" in text
    assert "A short paragraph." in text
    assert "## Answer bank" in text


def test_set_fact_creates_custom_and_preference_values(tmp_path):
    path = tmp_path / "profile.md"
    path.write_text(PROFILE, encoding="utf-8")

    set_fact(path, "custom.favourite_colour", "Blue")
    updated = set_fact(path, "preferences.newsletter", True)
    assert updated.text("custom.favourite_colour") == "Blue"
    assert updated.value("preferences.newsletter") is True


def test_set_fact_rejects_reserved_and_invalid_keys(tmp_path):
    path = tmp_path / "profile.md"
    path.write_text(PROFILE, encoding="utf-8")
    for key in ("schema", "locale", "documents.cv", "custom..x", "custom.bad key", ""):
        with pytest.raises(ProfileError):
            set_fact(path, key, "x")
