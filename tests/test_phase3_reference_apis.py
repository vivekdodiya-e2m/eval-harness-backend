from fastapi.testclient import TestClient


def test_list_models_and_history(client: TestClient) -> None:
    res = client.get("/api/v1/models")
    assert res.status_code == 200
    models = res.json()
    assert len(models) == 3
    assert {m["id"] for m in models} == {"gpt-4.1", "gpt-4.1-mini", "claude-sonnet"}

    hist_res = client.get("/api/v1/models/history")
    assert hist_res.status_code == 200
    hist = {m["id"]: m for m in hist_res.json()}
    assert hist["gpt-4.1"]["runCount"] == 2
    assert hist["gpt-4.1"]["bestPromptVersionId"] == "v3"
    assert hist["gpt-4.1-mini"]["runCount"] == 1
    assert hist["claude-sonnet"]["runCount"] == 0
    assert hist["claude-sonnet"]["avgScore"] is None


def test_prompts_read_create_append_only_and_runs(client: TestClient) -> None:
    list_res = client.get("/api/v1/prompts")
    assert list_res.status_code == 200
    prompts = list_res.json()
    assert [p["id"] for p in prompts[:3]] == ["v1", "v2", "v3"]
    assert "previousVersionId" in prompts[1]

    # Single get & 404
    assert client.get("/api/v1/prompts/v2").status_code == 200
    assert client.get("/api/v1/prompts/missing").status_code == 404

    # Runs for v3
    runs_res = client.get("/api/v1/prompts/v3/runs")
    assert runs_res.status_code == 200
    runs = runs_res.json()
    assert len(runs) == 1
    assert runs[0]["id"] == "RUN-20261208-001"
    assert client.get("/api/v1/prompts/missing/runs").status_code == 404

    # Create new prompt (auto-assigns v4) — rolled back after test
    create_res = client.post(
        "/api/v1/prompts",
        json={
            "name": "Tightened refund prompt",
            "content": "Be strict on refunds.",
            "model": "gpt-4.1",
            "description": "Test prompt creation.",
            "previousVersionId": "v3",
        },
    )
    assert create_res.status_code == 201
    created = create_res.json()
    assert created["id"] == "v4"
    assert created["previousVersionId"] == "v3"
    assert created["model"] == "gpt-4.1"

    # Append-only conflict
    dup_res = client.post(
        "/api/v1/prompts",
        json={"id": "v1", "name": "Overwrite attempt", "content": "Nope"},
    )
    assert dup_res.status_code == 409

    # Invalid model / previousVersionId
    bad_model = client.post(
        "/api/v1/prompts",
        json={"name": "Bad model", "content": "x", "model": "nonexistent"},
    )
    assert bad_model.status_code == 400
    bad_prev = client.post(
        "/api/v1/prompts",
        json={
            "name": "Bad prev",
            "content": "x",
            "previousVersionId": "v999",
        },
    )
    assert bad_prev.status_code == 400


def test_test_cases_filters_and_test_sets_and_agency(client: TestClient) -> None:
    all_res = client.get("/api/v1/test-cases")
    assert all_res.status_code == 200
    cases = all_res.json()
    assert len(cases) == 40
    assert "requiresExactMatch" in cases[0]
    assert "expectedBehavior" in cases[0]

    cat_res = client.get("/api/v1/test-cases", params={"category": "refunds"})
    assert cat_res.status_code == 200
    assert len(cat_res.json()) == 4

    search_res = client.get("/api/v1/test-cases", params={"search": "Shopify"})
    assert search_res.status_code == 200
    assert any(c["id"] == "TC-002" for c in search_res.json())

    status_map_res = client.get("/api/v1/test-cases/latest-status")
    assert status_map_res.status_code == 200
    status_map = status_map_res.json()
    assert len(status_map) == 40
    assert "runId" in status_map["TC-001"]

    passed_res = client.get("/api/v1/test-cases", params={"status": "passed"})
    failed_res = client.get("/api/v1/test-cases", params={"status": "failed"})
    assert len(passed_res.json()) + len(failed_res.json()) == 40

    sets_res = client.get("/api/v1/test-sets")
    assert sets_res.status_code == 200
    sets = {s["id"]: s for s in sets_res.json()}
    assert sets["all"]["testCaseIds"] == "all"
    assert len(sets["core"]["testCaseIds"]) == 20
    assert len(sets["security"]["testCaseIds"]) == 20

    agency_res = client.get("/api/v1/agency/info")
    assert agency_res.status_code == 200
    agency = agency_res.json()
    assert agency["name"] == "Northbeam Digital"
    assert len(agency["suggestedQuestions"]) >= 1


def test_settings_read_and_patch(client: TestClient) -> None:
    get_res = client.get("/api/v1/settings")
    assert get_res.status_code == 200
    assert get_res.json() == {
        "theme": "light",
        "selectedModelId": "gpt-4.1",
        "selectedPromptVersionId": "v3",
        "autoScrollChat": True,
        "passThreshold": 80,
    }

    patch_res = client.patch(
        "/api/v1/settings",
        json={
            "theme": "dark",
            "selectedModelId": "claude-sonnet",
            "passThreshold": 85,
            "autoScrollChat": False,
        },
    )
    assert patch_res.status_code == 200
    updated = patch_res.json()
    assert updated["theme"] == "dark"
    assert updated["selectedModelId"] == "claude-sonnet"
    assert updated["passThreshold"] == 85
    assert updated["autoScrollChat"] is False

    # Invalid references / threshold
    assert (
        client.patch("/api/v1/settings", json={"selectedModelId": "bad"}).status_code
        == 400
    )
    assert (
        client.patch(
            "/api/v1/settings", json={"selectedPromptVersionId": "bad"}
        ).status_code
        == 400
    )
    assert client.patch("/api/v1/settings", json={"passThreshold": 120}).status_code == 422
