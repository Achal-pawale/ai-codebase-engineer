from types import SimpleNamespace

from app import services
from app.services import ask_codebase, build_repo_overview


def make_repo(tmp_path):
    (tmp_path / "README.md").write_text("# Demo\n\n[![Build](https://x/badge.svg)](https://x)\n\nDemo is a tool that converts CSV files to charts.", encoding="utf-8")
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "main.py").write_text("print('x')", encoding="utf-8")
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules" / "junk.js").write_text("x", encoding="utf-8")
    return tmp_path


def test_overview_has_readme_and_tree_but_skips_junk(tmp_path):
    overview, readme_name = build_repo_overview(make_repo(tmp_path))

    assert readme_name == "README.md"
    assert "converts CSV files to charts" in overview
    assert "badge.svg" not in overview
    assert "src/" in overview and "src/main.py" in overview
    assert "node_modules" not in overview


def test_overview_without_readme_still_lists_files(tmp_path):
    (tmp_path / "app.py").write_text("x", encoding="utf-8")

    overview, readme_name = build_repo_overview(tmp_path)

    assert readme_name is None
    assert "app.py" in overview


def test_general_question_prompt_contains_overview_even_with_no_chunks(tmp_path, monkeypatch):
    repo = make_repo(tmp_path)
    captured = {}

    def fake_gemini(prompt):
        captured["prompt"] = prompt
        return SimpleNamespace(text="ok")

    monkeypatch.setattr(services, "load_chunks", lambda _path: [])
    monkeypatch.setattr(services, "call_gemini_with_retry", fake_gemini)

    result = ask_codebase(repo, "What does this repo do?")

    assert "converts CSV files to charts" in captured["prompt"]
    assert "REPOSITORY OVERVIEW" in captured["prompt"]
    assert "README.md" in result["sources"]