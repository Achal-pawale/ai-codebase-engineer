import pytest
from fastapi.testclient import TestClient

from app.main import app, check_github_url, safe_repo_path

client = TestClient(app)


@pytest.mark.parametrize(
    "url",
    [
        "https://github.com/pallets/click",
        "https://github.com/pallets/click.git",
        "https://github.com/psf/requests/",
    ],
)
def test_github_urls_are_accepted(url):
    assert check_github_url(url)


@pytest.mark.parametrize(
    "url",
    [
        "C:\\Users\\Admin\\secret",
        "/etc",
        "file:///etc/passwd",
        "--upload-pack=touch /tmp/x",
        "https://evil.example.com/pallets/click",
        "http://github.com/pallets/click",
        "hello",
    ],
)
def test_other_urls_are_rejected(url):
    with pytest.raises(ValueError):
        check_github_url(url)


def test_ingest_rejects_non_github_url():
    response = client.post("/ingest", json={"repo_url": "/etc"})
    assert response.status_code == 422


def test_paths_outside_workspace_are_rejected():
    response = client.post("/analyze", json={"cloned_to": "/etc"})
    assert response.status_code == 400


def test_workspace_path_is_accepted():
    from app.services import WORKSPACE_DIR

    assert safe_repo_path(str(WORKSPACE_DIR / "demo")) == (WORKSPACE_DIR / "demo").resolve()


def test_validate_is_blocked_when_disabled(monkeypatch):
    from app.services import WORKSPACE_DIR

    monkeypatch.setenv("ALLOW_TEST_EXECUTION", "false")
    response = client.post("/validate", json={"repo_path": str(WORKSPACE_DIR / "demo")})
    assert response.status_code == 403