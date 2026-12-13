from pathlib import Path

import pytest

from micropen.fill.mapper import Mapper
from micropen.profile.parser import load_profile
from micropen.protocol import FieldSnapshot, Option, PageSnapshot

PROFILE = """---
schema: micro-pen/profile@1
locale: en-GB
identity:
  name:
    given: Jane
    middle: Ann
    family: Doe
  honorific: Ms
  gender: female
  date_of_birth:
    value: 1990-04-12
    sensitivity: high
contact:
  email: jane@example.com
  phone: "+44 7700 900123"
address:
  line1: 12 Example Street
  city: Bristol
  postcode: BS1 4AA
  country: GB
work:
  current_employer: Northwind Traders
  current_title: Data Analyst
---
## About me
Data analyst.
"""


@pytest.fixture()
def profile(tmp_path):
    path = tmp_path / "profile.md"
    path.write_text(PROFILE, encoding="utf-8")
    return load_profile(path)


def field(field_id: str, label: str, kind: str = "text", **kwargs) -> FieldSnapshot:
    return FieldSnapshot(id=field_id, label=label, kind=kind, **kwargs)


def plan_for(profile, fields: list[FieldSnapshot]):
    snapshot = PageSnapshot(url="https://example.com/apply", title="Apply", fields=fields)
    return Mapper(profile).plan(snapshot)


def by_field(plan):
    return {proposal.field_id: proposal for proposal in plan.proposals}


def unresolved_ids(plan):
    return {item.field_id for item in plan.unresolved}


def test_maps_common_fields(profile):
    plan = plan_for(
        profile,
        [
            field("given", "First name", autocomplete="given-name"),
            field("family", "Last name"),
            field("email", "Email address", kind="email"),
            field("phone", "Mobile number", kind="tel"),
            field("city", "Town"),
            field("company", "Company name"),
        ],
    )
    proposals = by_field(plan)
    assert proposals["given"].value == "Jane"
    assert proposals["family"].value == "Doe"
    assert proposals["email"].value == "jane@example.com"
    assert proposals["phone"].value == "+44 7700 900123"
    assert proposals["city"].value == "Bristol"
    assert proposals["company"].value == "Northwind Traders"


def test_full_name_is_composed(profile):
    plan = plan_for(profile, [field("name", "Full name")])
    assert by_field(plan)["name"].value == "Jane Ann Doe"


def test_gender_uses_real_options(profile):
    plan = plan_for(
        profile,
        [
            field(
                "gender",
                "Gender",
                kind="select",
                options=[
                    Option(value="", label="Please choose"),
                    Option(value="M", label="Male"),
                    Option(value="F", label="Female"),
                ],
            )
        ],
    )
    proposal = by_field(plan)["gender"]
    assert proposal.value == "F"
    assert proposal.action == "select_option"
    assert proposal.sensitivity == "medium"


def test_gender_without_truthful_option_is_unresolved(profile):
    plan = plan_for(
        profile,
        [
            field(
                "gender",
                "Gender",
                kind="select",
                options=[Option(value="M", label="Male"), Option(value="X", label="X")],
            )
        ],
    )
    assert "gender" in unresolved_ids(plan)


def test_country_select_matches_name(profile):
    plan = plan_for(
        profile,
        [
            field(
                "country",
                "Country",
                kind="select",
                options=[
                    Option(value="FR", label="France"),
                    Option(value="GB", label="United Kingdom"),
                ],
            )
        ],
    )
    assert by_field(plan)["country"].value == "GB"


def test_date_is_sensitive_and_formatted(profile):
    plan = plan_for(profile, [field("dob", "Date of birth", kind="date")])
    proposal = by_field(plan)["dob"]
    assert proposal.value == "1990-04-12"
    assert proposal.requires_confirmation is True
    assert proposal.sensitivity == "high"


def test_consent_file_and_unknown_are_left_to_human(profile):
    plan = plan_for(
        profile,
        [
            field("terms", "I agree to the terms and conditions", kind="checkbox"),
            field("cv", "Upload your CV", kind="file"),
            field("colour", "Favourite colour"),
            field("card", "Card number"),
        ],
    )
    unresolved = unresolved_ids(plan)
    assert {"terms", "cv", "colour", "card"} <= unresolved


def test_long_value_is_not_truncated(profile):
    plan = plan_for(profile, [field("email", "Email", kind="email", max_length=5)])
    assert "email" in unresolved_ids(plan)


def test_sex_maps_to_sex_at_birth_when_known(tmp_path):
    text = PROFILE.replace(
        "  date_of_birth:",
        "  sex_at_birth: female\n  date_of_birth:",
    )
    path = tmp_path / "profile.md"
    path.write_text(text, encoding="utf-8")
    profile = load_profile(path)
    plan = plan_for(profile, [field("sex", "Sex", kind="select", options=[
        Option(value="F", label="Female"),
        Option(value="M", label="Male"),
    ])])
    assert by_field(plan)["sex"].key == "identity.sex_at_birth"


def test_about_me_comes_from_markdown(profile):
    plan = plan_for(profile, [field("about", "About me", kind="textarea")])
    assert by_field(plan)["about"].value == "Data analyst."
