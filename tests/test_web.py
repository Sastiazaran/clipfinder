import json

import jsonschema
from fastapi.testclient import TestClient

from clipfinder.paths import SCHEMA_PATH
from clipfinder.webapp import app


def test_index_and_health() -> None:
    client = TestClient(app)
    page = client.get("/")
    assert page.status_code == 200
    assert "Clipfinder" in page.text
    assert "Run the sample episode" in page.text
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["grok_configured"] is False


def test_demo_returns_schema_valid_clips() -> None:
    client = TestClient(app)
    response = client.get(
        "/api/demo",
        params={"top": 5, "min_seconds": 30, "max_seconds": 60, "scorer": "heuristic"},
    )
    assert response.status_code == 200
    payload = response.json()
    document = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    jsonschema.validate(payload, document)
    assert payload["params"]["scorer"] == "heuristic"
    assert payload["source"]["input"] == "sample-transcript"
    assert payload["clips"]


def test_non_youtube_url_is_rejected_without_leaving_the_process() -> None:
    client = TestClient(app)
    response = client.post("/api/clips", json={"url": "https://example.com/watch?v=abcdefghijk"})
    assert response.status_code == 400
    assert "YouTube" in response.json()["detail"]
