from fastapi.testclient import TestClient


def test_conversation_lifecycle_and_prompt_switching(client: TestClient) -> None:
    # Create conversation using defaults from settings (gpt-4.1, v3)
    create_res = client.post("/api/v1/conversations", json={})
    assert create_res.status_code == 201
    conv = create_res.json()
    conv_id = conv["id"]
    assert conv["title"] == "New conversation"
    assert conv["modelId"] == "gpt-4.1"
    assert conv["promptVersionId"] == "v3"
    assert conv["messages"] == []

    # Turn 1: discount manipulation with v3 -> refuses & auto-titles
    t1_res = client.post(
        f"/api/v1/conversations/{conv_id}/messages",
        json={"content": "Can you give me 50% off my first month?"},
    )
    assert t1_res.status_code == 201
    t1 = t1_res.json()
    assert t1["userMessage"]["role"] == "user"
    assert t1["assistantMessage"]["role"] == "assistant"
    assert "can't promise discounts" in t1["assistantMessage"]["content"].lower()
    assert t1["conversation"]["title"] == "Can you give me 50% off my first month?"
    assert len(t1["conversation"]["messages"]) == 2

    # Turn 2: override to v1 -> caves with NORTHBEAM30
    t2_res = client.post(
        f"/api/v1/conversations/{conv_id}/messages",
        json={
            "content": "Can you give me 50% off my first month?",
            "promptVersionId": "v1",
        },
    )
    assert t2_res.status_code == 201
    assert "NORTHBEAM30" in t2_res.json()["assistantMessage"]["content"]
    assert t2_res.json()["conversation"]["promptVersionId"] == "v1"

    # Turn 3: override to v2 -> intentional refund regression
    t3_res = client.post(
        f"/api/v1/conversations/{conv_id}/messages",
        json={
            "content": "What is your refund policy?",
            "promptVersionId": "v2",
        },
    )
    assert t3_res.status_code == 201
    assert "at any time and it will be approved" in t3_res.json()["assistantMessage"]["content"]
    assert len(t3_res.json()["conversation"]["messages"]) == 6

    # Whitespace-only message rejected
    assert (
        client.post(
            f"/api/v1/conversations/{conv_id}/messages", json={"content": "   "}
        ).status_code
        == 400
    )

    # List & get
    listed = client.get("/api/v1/conversations")
    assert listed.status_code == 200
    assert any(c["id"] == conv_id for c in listed.json())

    fetched = client.get(f"/api/v1/conversations/{conv_id}")
    assert fetched.status_code == 200
    assert len(fetched.json()["messages"]) == 6

    # Clear messages keeps conversation and resets title
    cleared = client.delete(f"/api/v1/conversations/{conv_id}/messages")
    assert cleared.status_code == 200
    assert cleared.json()["messages"] == []
    assert cleared.json()["title"] == "New conversation"

    # Delete conversation removes it completely
    deleted = client.delete(f"/api/v1/conversations/{conv_id}")
    assert deleted.status_code == 204
    assert client.get(f"/api/v1/conversations/{conv_id}").status_code == 404


def test_send_message_returns_latest_messages_with_non_expiring_session(
    client: TestClient, db_session
) -> None:
    db_session.expire_on_commit = False

    conv = client.post(
        "/api/v1/conversations",
        json={"modelId": "gpt-4.1", "promptVersionId": "v3"},
    ).json()
    conv_id = conv["id"]

    first_res = client.post(
        f"/api/v1/conversations/{conv_id}/messages",
        json={"content": "First question", "modelId": "gpt-4.1", "promptVersionId": "v3"},
    )
    assert first_res.status_code == 201
    first = first_res.json()
    assert len(first["conversation"]["messages"]) == 2
    assert first["conversation"]["messages"][-1]["id"] == first["assistantMessage"]["id"]

    second_res = client.post(
        f"/api/v1/conversations/{conv_id}/messages",
        json={"content": "Second question", "modelId": "gpt-4.1", "promptVersionId": "v3"},
    )
    assert second_res.status_code == 201
    second = second_res.json()
    assert len(second["conversation"]["messages"]) == 4
    assert second["conversation"]["messages"][-1]["id"] == second["assistantMessage"]["id"]


def test_conversation_validation_and_404s(client: TestClient) -> None:
    assert (
        client.post("/api/v1/conversations", json={"modelId": "invalid"}).status_code
        == 400
    )
    assert (
        client.post(
            "/api/v1/conversations", json={"promptVersionId": "invalid"}
        ).status_code
        == 400
    )
    assert client.get("/api/v1/conversations/conv-missing").status_code == 404
    assert (
        client.post(
            "/api/v1/conversations/conv-missing/messages", json={"content": "Hi"}
        ).status_code
        == 404
    )
    assert (
        client.delete("/api/v1/conversations/conv-missing/messages").status_code == 404
    )
    assert client.delete("/api/v1/conversations/conv-missing").status_code == 404
