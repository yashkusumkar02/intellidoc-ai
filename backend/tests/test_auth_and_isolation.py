def register_and_login(client, name: str, email: str, password: str = "StrongPass123!"):
    resp = client.post(
        "/api/auth/register",
        json={"name": name, "email": email, "password": password},
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    return data["access_token"], data["user"]


def test_registration_login_and_me(isolated_env):
    client = isolated_env["client"]

    # Register
    token, user = register_and_login(client, "Alice Tester", "alice@example.com")
    assert user["email"] == "alice@example.com"
    assert token

    # Duplicate email blocked
    dup = client.post(
        "/api/auth/register",
        json={"name": "Alice Two", "email": "alice@example.com", "password": "StrongPass123!"},
    )
    assert dup.status_code == 409

    # Login succeeds
    login_resp = client.post(
        "/api/auth/login",
        json={"email": "alice@example.com", "password": "StrongPass123!"},
    )
    assert login_resp.status_code == 200
    assert login_resp.json()["access_token"]

    # Invalid password rejected
    bad_login = client.post(
        "/api/auth/login",
        json={"email": "alice@example.com", "password": "wrong-password"},
    )
    assert bad_login.status_code == 401

    # /api/auth/me requires valid token
    me_resp = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_resp.status_code == 200
    assert me_resp.json()["name"] == "Alice Tester"

    no_auth = client.get("/api/auth/me")
    assert no_auth.status_code == 401


def test_user_data_isolation_across_endpoints(isolated_env):
    client = isolated_env["client"]
    token_a, _ = register_and_login(client, "User A", "usera@example.com")
    token_b, _ = register_and_login(client, "User B", "userb@example.com")

    headers_a = {"Authorization": f"Bearer {token_a}"}
    headers_b = {"Authorization": f"Bearer {token_b}"}

    # User A creates a knowledge base and uploads a TXT document
    kb_resp = client.post(
        "/api/knowledge-bases",
        json={"name": "A Confidential KB", "description": "Private"},
        headers=headers_a,
    )
    assert kb_resp.status_code == 201
    kb_a_id = kb_resp.json()["id"]

    upload_resp = client.post(
        "/api/documents/upload",
        data={"knowledge_base_id": str(kb_a_id)},
        files={"files": ("secret_a.txt", b"Project Orion revenue reached $50M in Q4.", "text/plain")},
        headers=headers_a,
    )
    assert upload_resp.status_code == 201
    doc_a_id = upload_resp.json()["documents"][0]["id"]

    # User A creates a conversation
    conv_resp = client.post(
        "/api/chat/conversations",
        json={"title": "A Private Chat", "knowledge_base_id": kb_a_id},
        headers=headers_a,
    )
    assert conv_resp.status_code == 201
    conv_a_id = conv_resp.json()["id"]

    # User B must NOT see or access User A's KB, document, preview, or conversation
    assert client.get(f"/api/knowledge-bases/{kb_a_id}", headers=headers_b).status_code == 404
    assert client.get(f"/api/documents/{doc_a_id}", headers=headers_b).status_code == 404
    assert client.get(f"/api/documents/{doc_a_id}/preview", headers=headers_b).status_code == 404
    assert client.delete(f"/api/documents/{doc_a_id}", headers=headers_b).status_code == 404
    assert client.get(f"/api/chat/conversations/{conv_a_id}", headers=headers_b).status_code == 404
    assert client.delete(f"/api/chat/conversations/{conv_a_id}", headers=headers_b).status_code == 404

    # User B listing should not contain User A's document
    docs_b = client.get("/api/documents", headers=headers_b).json()
    assert len(docs_b) == 0
