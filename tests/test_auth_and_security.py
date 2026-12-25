from datetime import timedelta

from app.services.auth_service import AuthUser, create_access_token


def test_register_and_duplicate_email(client):
    res = client.post(
        "/auth/register",
        json={
            "email": "User@Example.com",
            "password": "Password123!",
            "full_name": "Test User",
        },
    )
    assert res.status_code == 201
    data = res.json()
    assert data["token_type"] == "bearer"
    assert data["user"]["email"] == "user@example.com"
    assert data["user"]["full_name"] == "Test User"
    assert "password_hash" not in data["user"]

    dup = client.post(
        "/auth/register",
        json={
            "email": "user@example.com",
            "password": "AnotherPassword123!",
        },
    )
    assert dup.status_code == 409


def test_login_success_and_invalid_credentials(client, auth_a):
    ok = client.post(
        "/auth/login",
        json={"email": "alice@example.com", "password": "StrongPass123!"},
    )
    assert ok.status_code == 200
    assert ok.json()["user"]["id"] == auth_a["user_id"]

    wrong_pw = client.post(
        "/auth/login",
        json={"email": "alice@example.com", "password": "WrongPassword!"},
    )
    assert wrong_pw.status_code == 401

    unknown_email = client.post(
        "/auth/login",
        json={"email": "nobody@example.com", "password": "StrongPass123!"},
    )
    assert unknown_email.status_code == 401


def test_missing_invalid_and_expired_tokens(client, auth_a):
    # Missing token on protected endpoints -> 401
    for method, url in [
        ("get", "/auth/me"),
        ("get", f"/progress/{auth_a['user_id']}"),
        ("get", f"/documents/{auth_a['user_id']}"),
        ("get", "/nexus/threads"),
        ("get", "/roadmap"),
    ]:
        res = getattr(client, method)(url)
        assert res.status_code == 401

    # Invalid token -> 401
    bad_res = client.get("/auth/me", headers={"Authorization": "Bearer not-a-jwt"})
    assert bad_res.status_code == 401

    # Expired token -> 401
    user = AuthUser(**auth_a["user"])
    expired_token = create_access_token(user, expires_delta=timedelta(minutes=-5))
    exp_res = client.get("/auth/me", headers={"Authorization": f"Bearer {expired_token}"})
    assert exp_res.status_code == 401


def test_cross_user_isolation_enforced(client, auth_a, auth_b):
    user_a_id = auth_a["user_id"]
    headers_a = auth_a["headers"]
    headers_b = auth_b["headers"]

    # Alice creates progress
    client.post(
        f"/progress/{user_a_id}/skill",
        params={"skill": "Python", "progress": 90, "status": "in_progress"},
        headers=headers_a,
    )

    # Bob cannot read, update, or delete Alice's progress
    assert client.get(f"/progress/{user_a_id}", headers=headers_b).status_code == 403
    assert (
        client.post(
            f"/progress/{user_a_id}/skill",
            params={"skill": "Python", "progress": 10, "status": "not_started"},
            headers=headers_b,
        ).status_code
        == 403
    )
    assert (
        client.delete(
            f"/progress/{user_a_id}/skill",
            params={"skill": "Python"},
            headers=headers_b,
        ).status_code
        == 403
    )

    # Bob cannot spoof Alice's user_id on /nexus/ask, /career/analyze, /documents, or /nexus/history
    assert (
        client.post(
            "/nexus/ask",
            json={"user_id": user_a_id, "message": "Hello", "thread_id": "t1"},
            headers=headers_b,
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/career/analyze",
            json={"user_id": user_a_id, "job_description": "Engineer"},
            headers=headers_b,
        ).status_code
        == 403
    )
    assert client.get(f"/documents/{user_a_id}", headers=headers_b).status_code == 403
    assert client.get(f"/nexus/history/{user_a_id}/t1", headers=headers_b).status_code == 403
    assert client.delete(f"/nexus/history/{user_a_id}/t1", headers=headers_b).status_code == 403
