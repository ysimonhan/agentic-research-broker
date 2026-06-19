from fastapi.testclient import TestClient

from r_broker.api.main import app


def test_health_returns_ok(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("PERPLEXITY_API_KEY", "")

    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "worker": "disabled_missing_provider_key"}


def test_research_endpoint_requires_bearer_token(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("BROKER_API_KEY", "test-key")
    monkeypatch.setenv("PERPLEXITY_API_KEY", "")

    with TestClient(app) as client:
        response = client.post(
            "/research",
            json={"prompt": "Analyze the synthetic market for demo purposes."},
        )

    assert response.status_code == 401


def test_create_and_fetch_research_job(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("BROKER_API_KEY", "test-key")
    monkeypatch.setenv("PERPLEXITY_API_KEY", "")
    headers = {"Authorization": "Bearer test-key"}

    with TestClient(app) as client:
        created = client.post(
            "/research",
            headers=headers,
            json={
                "prompt": "Analyze the synthetic market for demo purposes.",
                "preset": "deep-research",
                "model": "research-model",
                "max_steps": 5,
            },
        )
        job_id = created.json()["job_id"]
        fetched = client.get(f"/research/{job_id}", headers=headers)

    assert created.status_code == 200
    assert fetched.status_code == 200
    assert fetched.json()["status"] == "pending"
    assert fetched.json()["model"] == "research-model"
