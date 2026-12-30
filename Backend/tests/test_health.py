"""The health endpoint reports status and the deployed commit."""


def test_health_reports_deployed_commit(client, monkeypatch):
    monkeypatch.setenv("RENDER_GIT_COMMIT", "abc123")
    body = client.get("/health").json()
    assert body["status"] == "ok"
    assert body["commit"] == "abc123"


def test_health_commit_is_null_outside_render(client, monkeypatch):
    monkeypatch.delenv("RENDER_GIT_COMMIT", raising=False)
    assert client.get("/health").json()["commit"] is None
