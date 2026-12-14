FRONTEND_ORIGIN = "http://localhost:5173"


def test_openapi_schema_has_project_title(client):
    response = client.get("/openapi.json")
    assert response.status_code == 200
    assert response.json()["info"]["title"] == "AI-Assisted Phishing Triage API"


def test_openapi_schema_lists_health_endpoint(client):
    paths = client.get("/openapi.json").json()["paths"]
    assert "get" in paths["/health"]


def test_interactive_docs_are_available(client):
    response = client.get("/docs")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]


def test_cors_allows_frontend_origin_on_simple_request(client):
    response = client.get("/health", headers={"Origin": FRONTEND_ORIGIN})
    assert response.headers["access-control-allow-origin"] in (FRONTEND_ORIGIN, "*")


def test_cors_preflight_from_frontend_succeeds(client):
    response = client.options(
        "/health",
        headers={
            "Origin": FRONTEND_ORIGIN,
            "Access-Control-Request-Method": "GET",
        },
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] in (FRONTEND_ORIGIN, "*")
