from app.services import score_chunks


def make_chunk(file, name, content="", **extra):
    chunk = {
        "file": file,
        "name": name,
        "type": "function",
        "content": content,
        "imports": [],
        "references": [],
        "start_line": 1,
        "end_line": 10,
    }
    chunk.update(extra)
    return chunk


def test_test_files_rank_below_source_files():
    source = make_chunk(
        "src/pkg/sessions.py",
        "resolve_redirects",
        "def resolve_redirects(): handle redirects",
    )
    test = make_chunk(
        "tests/test_sessions.py",
        "test_redirects",
        "redirects redirects redirects handled redirects",
        references=["redirects", "handled", "redirects"],
    )

    results = score_chunks([test, source], "handled redirects", top_k=2)

    assert results[0]["chunk"]["file"] == "src/pkg/sessions.py"


def test_filler_words_do_not_outrank_the_real_match():
    real = make_chunk("src/pkg/models.py", "Response", "class Response: pass")
    noise = make_chunk(
        "src/pkg/other.py",
        "helper",
        "where is the value",
        references=["where", "is", "the"],
    )

    results = score_chunks([noise, real], "Where is the Response class?", top_k=2)

    assert results[0]["chunk"]["name"] == "Response"


def test_punctuation_in_query_does_not_block_matching():
    chunk = make_chunk("src/pkg/models.py", "Response", "class Response: pass")

    results = score_chunks([chunk], "Response class?", top_k=1)

    assert results and results[0]["chunk"]["name"] == "Response"


def test_query_of_only_filler_words_returns_nothing():
    chunk = make_chunk("src/pkg/models.py", "Response", "this is where it ends")

    assert score_chunks([chunk], "where is the?", top_k=3) == []