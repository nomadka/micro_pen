from micropen.fill.formatters import (
    country_candidates,
    format_country,
    format_date,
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
