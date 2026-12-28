from sqlalchemy import select

from app.core.logging import redact_sensitive
from app.db.models import AuditLogModel
from app.db.session import get_db_session


def test_security_headers_and_correlation_id(client):
    res = client.get("/health/live", headers={"X-Correlation-ID": "corr-123"})
    assert res.status_code == 200
    assert res.headers.get("x-correlation-id") == "corr-123"
    assert res.headers.get("x-content-type-options") == "nosniff"
    assert res.headers.get("x-frame-options") == "DENY"
    assert res.headers.get("referrer-policy") == "strict-origin-when-cross-origin"


def test_sensitive_data_redaction():
    raw = (
        "Authorization: Bearer abc.def.ghi "
        "postgres://user:supersecret@ep-demo.neon.tech/neondb "
        "AIzaSyDemoSecretKey1234567890 "
        "tvly-dev-secretkey999"
    )
    redacted = redact_sensitive(raw)
    assert "abc.def.ghi" not in redacted
    assert "supersecret" not in redacted
    assert "AIzaSyDemoSecretKey1234567890" not in redacted
    assert "tvly-dev-secretkey999" not in redacted


def test_rate_limiting_middleware(client, monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    monkeypatch.setenv("AUTH_RATE_LIMIT_PER_MINUTE", "2")

    # Exceed auth rate limit on third login attempt
    for _ in range(2):
        r = client.post("/auth/login", json={"email": "x@example.com", "password": "bad"})
        assert r.status_code == 401

    limited = client.post("/auth/login", json={"email": "x@example.com", "password": "bad"})
    assert limited.status_code == 429
    assert limited.headers.get("retry-after") == "60"


def test_admin_export_disabled_by_default_and_secret_protected(client, monkeypatch):
    assert client.post("/admin/export-snapshot").status_code == 404

    monkeypatch.setenv("ENABLE_ADMIN_EXPORT", "true")
    monkeypatch.setenv("ADMIN_EXPORT_SECRET", "top-secret-admin-key")

    assert client.post("/admin/export-snapshot").status_code == 403
    assert (
        client.post(
            "/admin/export-snapshot",
            headers={"X-Admin-Export-Key": "wrong-key"},
        ).status_code
        == 403
    )
    ok = client.post(
        "/admin/export-snapshot",
        headers={"X-Admin-Export-Key": "top-secret-admin-key"},
    )
    assert ok.status_code == 200
    assert ok.json()["schema_version"] == "1.0"


def test_audit_log_recorded_for_registration(client, auth_a):
    with get_db_session() as session:
        logs = list(
            session.scalars(
                select(AuditLogModel).where(AuditLogModel.user_id == auth_a["user_id"])
            ).all()
        )
        assert any(log.action == "user.registered" for log in logs)
