from micropen.bootstrap import ensure_profile
from micropen.profile.parser import load_profile


def test_template_profile_loads(tmp_path):
    target = ensure_profile(tmp_path / "profile.md")
    profile = load_profile(target)
    assert profile.schema == "micro-pen/profile@1"
    assert len(profile.facts) >= 20
    assert profile.full_name() == ""


def test_demo_profile_loads(tmp_path):
    target = ensure_profile(tmp_path / "profile.md", demo=True)
    profile = load_profile(target)
    assert profile.full_name() == "Jane Ann Doe"
    assert profile.facts["contact.email"].as_text() == "jane.doe@example.com"
    assert profile.facts["identity.date_of_birth"].sensitivity == "high"


def test_existing_profile_is_not_overwritten(tmp_path):
    target = tmp_path / "profile.md"
    target.write_text("keep me", encoding="utf-8")
    ensure_profile(target)
    assert target.read_text(encoding="utf-8") == "keep me"
    ensure_profile(target, force=True)
    assert target.read_text(encoding="utf-8").startswith("---\n")
