from micropen.fill.formatters import (
    country_candidates,
    format_country,
    format_date,
    format_date_info,
    is_valid_email,
    parse_date,
)


def test_date_iso():
    assert format_date("1990-04-12", "date", "en-GB") == "1990-04-12"


def test_date_locale():
    assert format_date("1990-04-12", "text", "en-GB") == "12/04/1990"
    assert format_date("1990-04-12", "text", "en-US") == "04/12/1990"
    assert format_date("1990-04-12", "text", "de-DE") == "1990-04-12"


def test_invalid_date():
    assert parse_date("not a date") is None
    assert format_date("", "text", "en-GB") is None


def test_country_lookup():
    assert "GB" in country_candidates("GB")
    assert "United Kingdom" in country_candidates("GB")
    assert format_country("GB") == "United Kingdom"
    assert format_country("GB", "Country code") == "GB"


def test_email_validation():
    assert is_valid_email("jane@example.com")
    assert not is_valid_email("jane.example.com")


def test_date_placeholder_formats():
    info = format_date_info("1990-04-12", "text", "en-GB", placeholder="DD.MM.YYYY")
    assert info.value == "12.04.1990"
    assert info.format_label == "DD.MM.YYYY"
    assert info.source == "placeholder"
    assert info.inferred is True


def test_date_pattern_formats():
    us = format_date_info("1990-04-12", "text", "en-US", pattern=r"^\d{2}/\d{2}/\d{4}$")
    assert us.value == "04/12/1990"
    assert us.format_label == "MM/DD/YYYY"
    assert us.source == "pattern"
    assert us.inferred is True

    iso = format_date_info("1990-04-12", "text", "en-GB", pattern=r"^\d{4}-\d{2}-\d{2}$")
    assert iso.value == "1990-04-12"
    assert iso.format_label == "YYYY-MM-DD"

    dotted = format_date_info("1990-04-12", "text", "en-GB", pattern=r"^\d{2}\.\d{2}\.\d{4}$")
    assert dotted.value == "12.04.1990"
    assert dotted.format_label == "DD.MM.YYYY"


def test_date_input_ignores_placeholder():
    info = format_date_info("1990-04-12", "date", "en-US", placeholder="MM/DD/YYYY")
    assert info.value == "1990-04-12"
    assert info.format_label == "YYYY-MM-DD"
    assert info.source == "date input"
    assert info.inferred is False
