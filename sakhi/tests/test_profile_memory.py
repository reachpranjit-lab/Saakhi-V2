from __future__ import annotations

from memory.profile import ProfileMemory, extract_profile_facts


def test_extracts_age_from_hinglish() -> None:
    facts = extract_profile_facts("Sakhi mera age 24 hai")

    assert facts["age"] == "24"


def test_extracts_address_from_hinglish() -> None:
    facts = extract_profile_facts("main Nalbari Assam mein rehta hun")

    assert facts["address"].lower() == "nalbari assam"


def test_extracts_devanagari_age_and_address() -> None:
    assert extract_profile_facts("मेरी उम्र 24 है")["age"] == "24"
    facts = extract_profile_facts("मैं Nalbari Assam में रहता हूँ")
    assert facts["address"].lower() == "nalbari assam"


def test_profile_memory_persists(tmp_path) -> None:
    db = tmp_path / "profile.db"
    mem = ProfileMemory(db_path=str(db))
    mem.remember_from_text("my age is 25")

    fresh = ProfileMemory(db_path=str(db))

    assert fresh.get("age") == "25"
    assert "User age: 25" in fresh.context_lines()


def test_extracts_mj_style_context() -> None:
    facts = extract_profile_facts(
        "call me boss. Kal exam hai and I keep watching reels instead of studying."
    )

    assert facts["address_style"] == "boss"
    assert "exam" in facts["exam"].lower()
    assert "reels" in facts["recurring_distraction"].lower()


def test_extracts_project_and_win() -> None:
    facts = extract_profile_facts("I am working on Sakhi assistant and one milestone complete ho gaya")

    assert "sakhi" in facts["ongoing_project"].lower()
    assert "complete" in facts["win"].lower()
