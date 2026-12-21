from types import SimpleNamespace

from app.api.routes import admin as admin_route


def test_admin_reset_disabled_by_default(client):
    response = client.post("/api/v1/admin/reset")
    assert response.status_code == 403
    assert "disabled" in response.json()["detail"].lower()


def test_admin_reset_enabled_restores_seeded_baseline(client, monkeypatch):
    monkeypatch.setattr(
        admin_route,
        "get_settings",
        lambda: SimpleNamespace(enable_demo_reset=True),
    )

    # Mutate data inside the rolled-back test transaction
    create_conv = client.post(
        "/api/v1/conversations",
        json={"title": "Temporary chat", "modelId": "gpt-4.1", "promptVersionId": "v3"},
    )
    assert create_conv.status_code == 201

    reset_resp = client.post("/api/v1/admin/reset")
    assert reset_resp.status_code == 200
    assert reset_resp.json()["status"] == "reset"

    convs = client.get("/api/v1/conversations")
    assert convs.status_code == 200
    assert convs.json() == []

    overview = client.get("/api/v1/overview")
    assert overview.status_code == 200
    data = overview.json()
    assert data["totalRuns"] == 3
    assert data["storageStats"]["evaluationRuns"] == 3
    assert data["storageStats"]["conversations"] == 0
