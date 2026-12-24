def test_health_returns_200(client):
    response = client.get("/health")
    assert response.status_code == 200


def test_health_returns_expected_body(client):
    response = client.get("/health")
    assert response.json() == {"status": "ok", "service": "phishing-triage-backend"}


def test_health_returns_json(client):
    response = client.get("/health")
    assert response.headers["content-type"].startswith("application/json")


def test_health_rejects_post(client):
    response = client.post("/health")
    assert response.status_code == 405


def test_unknown_path_returns_404(client):
    response = client.get("/does-not-exist")
    assert response.status_code == 404
