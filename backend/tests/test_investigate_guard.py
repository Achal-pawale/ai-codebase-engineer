from pathlib import Path

import pytest

from app import services
from app.services import investigate_bug, is_vague_bug_description


@pytest.mark.parametrize(
    "text",
    ["Something is broken", "it doesn't work", "bug", "", "There is a problem"],
)
def test_vague_descriptions_are_detected(text):
    assert is_vague_bug_description(text)


@pytest.mark.parametrize(
    "text",
    [
        "The prompt function does not hide the password when a user types it",
        "resolve_redirects raises TooManyRedirects too early",
    ],
)
def test_specific_descriptions_are_not_vague(text):
    assert not is_vague_bug_description(text)


def test_vague_description_never_calls_the_model(monkeypatch):
    def fail(*args, **kwargs):
        raise AssertionError("Gemini must not be called for a vague description")

    monkeypatch.setattr(services, "call_gemini_with_retry", fail)

    result = investigate_bug(Path("does-not-matter"), "Something is broken")

    assert result["success"] is True
    assert "CONFIDENCE:\nLow" in result["investigation"]
    assert result["sources"] == []
