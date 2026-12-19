from pathlib import Path

import pytest

from micropen.fill.mapper import Mapper
from micropen.profile.parser import load_profile
from micropen.profile.writer import set_fact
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
    items = {item.field_id: item for item in plan.unresolved}
    # Refused / unsafe fields stay unresolved and are never asked in chat.
    assert {"terms", "cv", "card"} <= set(items)
    assert all(not items[key].askable for key in ("terms", "cv", "card"))
    assert "Consent" in items["terms"].reason
    assert "safety" in items["card"].reason
    # Optional unmatched fields are skipped without prompting (D-025).
    assert plan.skipped_optional == 1
    assert "colour" not in items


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


def test_missing_required_field_is_askable_and_saved_answer_refills(profile):
    plan = plan_for(
        profile,
        [field("colour", "Favourite colour", required=True)],
    )
    item = plan.unresolved[0]
    assert item.askable is True
    assert item.key == "custom.favourite_colour"
    assert item.required is True

    set_fact(profile.path, item.key, "Blue")
    updated = load_profile(profile.path)
    replanned = plan_for(
        updated,
        [field("colour", "Favourite colour", required=True)],
    )
    proposal = by_field(replanned)["colour"]
    assert proposal.value == "Blue"
    assert proposal.key == "custom.favourite_colour"
    assert replanned.unresolved == []


def test_checkbox_preferences_and_refusals(profile):
    plan = plan_for(
        profile,
        [
            field("news", "Subscribe to newsletter", kind="checkbox", required=True),
            field("pay", "I agree to payment terms", kind="checkbox"),
            field("terms", "I agree to the terms", kind="checkbox"),
        ],
    )
    items = {item.field_id: item for item in plan.unresolved}
    assert items["news"].askable is True
    assert items["news"].key == "preferences.subscribe_to_newsletter"
    assert not items["pay"].askable
    assert "payment" in items["pay"].reason.lower()
    assert not items["terms"].askable
    assert "Consent" in items["terms"].reason

    set_fact(profile.path, "preferences.subscribe_to_newsletter", True)
    updated = load_profile(profile.path)
    replanned = plan_for(
        updated,
        [field("news", "Subscribe to newsletter", kind="checkbox", required=True)],
    )
    proposal = by_field(replanned)["news"]
    assert proposal.value == "on"
    assert proposal.option_label == "checked"
    assert proposal.action == "set_value"
    assert proposal.requires_confirmation is True

    set_fact(profile.path, "preferences.subscribe_to_newsletter", False)
    updated = load_profile(profile.path)
    replanned = plan_for(
        updated,
        [field("news", "Subscribe to newsletter", kind="checkbox", required=True)],
    )
    proposal = by_field(replanned)["news"]
    assert proposal.value == "off"
    assert proposal.option_label == "unchecked"


def test_completion_stats_track_required_and_skipped_optional(profile):
    plan = plan_for(
        profile,
        [
            field("given", "First name", required=True),
            field("email", "Email address", kind="email", required=True),
            field("colour", "Favourite colour", required=True),
            field("nickname", "Favourite nickname"),
            field("phone", "Mobile number"),
        ],
    )
    assert plan.total_fields == 5
    assert plan.required_fields == 3
    assert plan.optional_fields == 2
    assert plan.filled_required == 2
    assert plan.filled_optional == 1
    assert plan.skipped_optional == 1
    assert [item.field_id for item in plan.unresolved] == ["colour"]


def test_date_placeholder_inference_requires_confirmation(profile):
    plan = plan_for(
        profile,
        [
            field(
                "dob",
                "Date of birth",
                placeholder="MM/DD/YYYY",
                required=True,
            )
        ],
    )
    proposal = by_field(plan)["dob"]
    assert proposal.value == "04/12/1990"
    assert proposal.requires_confirmation is True
    assert "MM/DD/YYYY" in (proposal.notes or "")
    assert "placeholder" in (proposal.notes or "")
