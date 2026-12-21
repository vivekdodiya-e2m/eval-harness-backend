from fastapi.testclient import TestClient


def test_list_runs_and_filters(client: TestClient) -> None:
    res = client.get("/api/v1/runs")
    assert res.status_code == 200
    runs = res.json()
    assert len(runs) == 3
    # Ordered newest first: 2026-12-12 (v1), 2026-12-09 (v2), 2026-12-05 (v3)
    assert runs[0]["id"] == "RUN-20261215-001"
    assert len(runs[0]["results"]) == 40

    no_results = client.get("/api/v1/runs", params={"includeResults": "false"})
    assert no_results.status_code == 200
    assert no_results.json()[0]["results"] == []

    by_model = client.get("/api/v1/runs", params={"modelId": "gpt-4.1"})
    assert by_model.status_code == 200
    assert len(by_model.json()) == 2

    by_prompt = client.get("/api/v1/runs", params={"promptVersionId": "v3"})
    assert by_prompt.status_code == 200
    assert [r["id"] for r in by_prompt.json()] == ["RUN-20261208-001"]

    by_status = client.get("/api/v1/runs", params={"status": "passed"})
    assert by_status.status_code == 200
    assert all(r["status"] == "passed" for r in by_status.json())

    by_date = client.get(
        "/api/v1/runs", params={"dateFrom": "2026-12-08", "dateTo": "2026-12-10"}
    )
    assert by_date.status_code == 200
    assert [r["id"] for r in by_date.json()] == ["RUN-20261212-001"]

    by_search = client.get("/api/v1/runs", params={"search": "mini"})
    assert by_search.status_code == 200
    assert [r["id"] for r in by_search.json()] == ["RUN-20261215-001"]


def test_latest_and_single_run_detail(client: TestClient) -> None:
    latest = client.get("/api/v1/runs/latest")
    assert latest.status_code == 200
    assert latest.json()["id"] == "RUN-20261215-001"
    assert len(latest.json()["results"]) == 40

    one = client.get("/api/v1/runs/RUN-20261208-001")
    assert one.status_code == 200
    assert one.json()["promptVersionId"] == "v3"
    assert client.get("/api/v1/runs/RUN-DOES-NOT-EXIST").status_code == 404


def test_execute_run_persists_and_computes_deltas(client: TestClient) -> None:
    # Run v3 on core set (20 cases) with claude-sonnet
    core_res = client.post(
        "/api/v1/runs",
        json={
            "modelId": "claude-sonnet",
            "promptVersionId": "v3",
            "testSetId": "core",
        },
    )
    assert core_res.status_code == 201
    core_run = core_res.json()
    assert core_run["totalCases"] == 20
    assert len(core_run["results"]) == 20
    assert core_run["id"].startswith("RUN-")
    assert core_run["modelId"] == "claude-sonnet"

    # Run v2 on full set right after -> unique ID & detects refund regressions vs previous
    v2_res = client.post(
        "/api/v1/runs",
        json={
            "modelId": "gpt-4.1",
            "promptVersionId": "v2",
            "testSetId": "all",
        },
    )
    assert v2_res.status_code == 201
    v2_run = v2_res.json()
    assert v2_run["id"] != core_run["id"]
    assert v2_run["totalCases"] == 40
    by_case = {r["testCaseId"]: r for r in v2_run["results"]}
    assert by_case["TC-013"]["passed"] is False
    assert by_case["TC-014"]["passed"] is False

    # Verify fetchable inside same transaction
    assert client.get(f"/api/v1/runs/{v2_run['id']}").status_code == 200

    # Invalid references
    assert (
        client.post(
            "/api/v1/runs",
            json={"modelId": "bad", "promptVersionId": "v3", "testSetId": "all"},
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/v1/runs",
            json={"modelId": "gpt-4.1", "promptVersionId": "bad", "testSetId": "all"},
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/v1/runs",
            json={"modelId": "gpt-4.1", "promptVersionId": "v3", "testSetId": "bad"},
        ).status_code
        == 400
    )


def test_compare_runs_detects_refund_regression(client: TestClient) -> None:
    res = client.get(
        "/api/v1/runs/compare",
        params={"runA": "RUN-20261208-001", "runB": "RUN-20261212-001"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["runA"]["promptVersionId"] == "v3"
    assert data["runB"]["promptVersionId"] == "v2"
    assert data["summary"]["regressed"] >= 2
    rows_by_id = {r["testCaseId"]: r for r in data["rows"]}
    assert rows_by_id["TC-013"]["status"] == "regressed"
    assert rows_by_id["TC-014"]["status"] == "regressed"

    assert (
        client.get(
            "/api/v1/runs/compare",
            params={"runA": "MISSING", "runB": "RUN-20261212-001"},
        ).status_code
        == 404
    )


def test_saved_comparisons_crud_and_validation(client: TestClient) -> None:
    create_res = client.post(
        "/api/v1/comparisons",
        json={
            "promptAId": "v3",
            "promptBId": "v2",
            "runAId": "RUN-20261208-001",
            "runBId": "RUN-20261212-001",
        },
    )
    assert create_res.status_code == 201
    created = create_res.json()
    assert created["promptAId"] == "v3"
    assert created["promptBId"] == "v2"

    list_res = client.get("/api/v1/comparisons")
    assert list_res.status_code == 200
    assert any(c["id"] == created["id"] for c in list_res.json())

    assert (
        client.post(
            "/api/v1/comparisons", json={"promptAId": "bad", "promptBId": "v2"}
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/v1/comparisons",
            json={"promptAId": "v3", "promptBId": "v2", "runAId": "bad"},
        ).status_code
        == 400
    )


def test_overview_endpoint(client: TestClient) -> None:
    res = client.get("/api/v1/overview")
    assert res.status_code == 200
    data = res.json()
    assert data["totalRuns"] == 3
    assert data["totalCasesExecuted"] == 120
    assert data["latestRun"]["id"] == "RUN-20261215-001"
    assert data["passedRuns"] + data["failedRuns"] == 3
    assert data["storageStats"] == {
        "evaluationRuns": 3,
        "promptVersions": 3,
        "conversations": 0,
        "comparisons": 0,
    }
