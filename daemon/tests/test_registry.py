from micropen.profile.registry import Registry, autocomplete_key, normalize, normalize_identifier

REGISTRY = Registry.load()


def key(text: str) -> str | None:
    match = REGISTRY.match(text)
    return match.key if match else None


def test_simple_labels():
    assert key("First Name") == "identity.name.given"
    assert key("Last name") == "identity.name.family"
    assert key("E-mail address") == "contact.email"
    assert key("Postcode") == "address.postcode"
    assert key("Mobile number") == "contact.phone"
    assert key("Date of Birth") == "identity.date_of_birth"
    assert key("Gender") == "identity.gender"


def test_never_confuses_company_name_with_personal_name():
    assert key("Company name") == "work.current_employer"
    assert key("Name of institution") is None
    assert key("Emergency contact first name") is None
    assert key("Reference email") is None


def test_job_title_beats_honorific():
    assert key("Job title") == "work.current_title"
    assert key("Title") == "identity.honorific"


def test_full_name_only_for_generic_name():
    assert key("Name") == "identity.name.full"
    assert key("Full name") == "identity.name.full"


def test_autocomplete_tokens():
    assert autocomplete_key("given-name") == "identity.name.given"
    assert autocomplete_key("section-blue shipping address-line1") == "address.line1"
    assert autocomplete_key("shipping country") == "address.country"
    assert autocomplete_key("") is None


def test_normalisation_helpers():
    assert normalize("Prénom") == "prenom"
    assert normalize_identifier("firstName") == "first name"
    assert normalize_identifier("postal_code") == "postal code"
