import posixpath
from types import SimpleNamespace

import pytest
import supabase as supabase_pkg
from sqlalchemy import select

from app.db.models import DocumentModel
from app.db.session import get_db_session
from app.storage.base import StorageConfigurationError
from app.storage.factory import get_object_storage, reset_object_storage_cache
from app.storage.supabase_storage import SupabaseStorageService


class _FakeSupabaseBucketApi:
    def __init__(self, store: dict, fail_on_upload: bool = False):
        self.store = store
        self.fail_on_upload = fail_on_upload

    def upload(self, path: str, file: bytes, file_options=None):
        if self.fail_on_upload:
            raise RuntimeError("Supabase Storage upload timeout")
        self.store[path] = {
            "bytes": bytes(file),
            "options": file_options or {},
        }
        return SimpleNamespace(path=path)

    def download(self, path: str) -> bytes:
        if path not in self.store:
            raise FileNotFoundError(f"Missing in fake supabase: {path}")
        return self.store[path]["bytes"]

    def create_signed_url(self, path: str, expires_in: int, options=None):
        if path not in self.store:
            raise FileNotFoundError(f"Missing in fake supabase: {path}")
        url = f"https://demo.supabase.co/storage/v1/object/sign/nexus-documents/{path}?token=ttl-{expires_in}"
        return {"signedURL": url, "signedUrl": url}

    def remove(self, paths: list[str]):
        removed = []
        for p in paths:
            if p in self.store:
                self.store.pop(p)
                removed.append({"name": posixpath.basename(p)})
        return removed

    def list(self, path: str | None = None, options=None):
        prefix = f"{path.rstrip('/')}/" if path else ""
        search = (options or {}).get("search", "")
        results = []
        for key in self.store:
            if key.startswith(prefix):
                rest = key[len(prefix) :]
                if "/" not in rest and (not search or search in rest):
                    results.append({"name": rest})
        return results


class _FakeSupabaseStorageRoot:
    def __init__(self, fail_on_upload: bool = False, fail_bucket_check: bool = False):
        self.buckets: dict[str, dict] = {"nexus-documents": {}}
        self.fail_on_upload = fail_on_upload
        self.fail_bucket_check = fail_bucket_check

    def from_(self, bucket_name: str):
        return _FakeSupabaseBucketApi(
            self.buckets.setdefault(bucket_name, {}),
            fail_on_upload=self.fail_on_upload,
        )

    def get_bucket(self, bucket_name: str):
        if self.fail_bucket_check or bucket_name not in self.buckets:
            raise RuntimeError("Bucket unreachable")
        return SimpleNamespace(name=bucket_name, public=False)


class _FakeSupabaseClient:
    def __init__(self, fail_on_upload: bool = False, fail_bucket_check: bool = False):
        self.storage = _FakeSupabaseStorageRoot(
            fail_on_upload=fail_on_upload,
            fail_bucket_check=fail_bucket_check,
        )


def _configure_fake_supabase(monkeypatch, fail_on_upload: bool = False, fail_bucket_check: bool = False):
    fake_client = _FakeSupabaseClient(
        fail_on_upload=fail_on_upload,
        fail_bucket_check=fail_bucket_check,
    )
    monkeypatch.setenv("STORAGE_PROVIDER", "supabase")
    monkeypatch.setenv("SUPABASE_URL", "https://demo.supabase.co")
    monkeypatch.setenv("SUPABASE_SECRET_KEY", "sb_secret_test_only")
    monkeypatch.setenv("SUPABASE_STORAGE_BUCKET", "nexus-documents")
    reset_object_storage_cache()
    monkeypatch.setattr(supabase_pkg, "create_client", lambda url, key: fake_client)
    return fake_client


def test_supabase_missing_credentials_returns_503(client, auth_a, monkeypatch):
    monkeypatch.setenv("STORAGE_PROVIDER", "supabase")
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_SECRET_KEY", raising=False)
    monkeypatch.delenv("SUPABASE_STORAGE_BUCKET", raising=False)
    reset_object_storage_cache()

    with pytest.raises(StorageConfigurationError):
        get_object_storage()

    res = client.post(
        "/documents/upload",
        params={"user_id": auth_a["user_id"]},
        files={"file": ("cv.pdf", b"%PDF-1.4 sample content", "application/pdf")},
        headers=auth_a["headers"],
    )
    assert res.status_code == 503
    assert "supabase" in res.json()["detail"].lower()


def test_supabase_valid_pdf_upload_download_delete_and_metadata_consistency(
    client, auth_a, auth_b, monkeypatch
):
    import app.routes.documents as docs_route

    fake_client = _configure_fake_supabase(monkeypatch)
    monkeypatch.setattr(
        docs_route,
        "process_document_bytes",
        lambda content, filename, user_id, doc_id=None: {"filename": filename, "chunks": 2},
    )
    monkeypatch.setattr(docs_route, "remove_document_context", lambda uid, did: 2)

    pdf_bytes = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n%%EOF"
    up_res = client.post(
        "/documents/upload",
        params={"user_id": auth_a["user_id"]},
        files={"file": ("../../Alice_CV.pdf", pdf_bytes, "application/pdf")},
        headers=auth_a["headers"],
    )
    assert up_res.status_code == 200
    body = up_res.json()
    doc_id = body["id"]
    assert body["filename"] == "Alice_CV.pdf"
    assert body["storage_provider"] == "supabase"
    assert body["status"] == "completed"
    assert body["chunks"] == 2
    assert body["size"] == len(pdf_bytes)

    # Confirm private object stored in bucket under user-scoped key & metadata in DB (no binary in DB)
    bucket_dict = fake_client.storage.buckets["nexus-documents"]
    expected_key = f"{auth_a['user_id']}/{doc_id}/Alice_CV.pdf"
    assert expected_key in bucket_dict
    assert bucket_dict[expected_key]["bytes"] == pdf_bytes
    assert bucket_dict[expected_key]["options"]["upsert"] == "false"

    storage_svc = get_object_storage()
    assert isinstance(storage_svc, SupabaseStorageService)
    assert storage_svc.exists(expected_key) is True
    assert storage_svc.health_check() is True

    # Duplicate upload for same user is rejected with 409 Conflict
    dup_res = client.post(
        "/documents/upload",
        params={"user_id": auth_a["user_id"]},
        files={"file": ("Alice_CV_copy.pdf", pdf_bytes, "application/pdf")},
        headers=auth_a["headers"],
    )
    assert dup_res.status_code == 409

    # Different user CAN upload the same PDF cleanly under their own tenant scope
    up_b = client.post(
        "/documents/upload",
        params={"user_id": auth_b["user_id"]},
        files={"file": ("Shared.pdf", pdf_bytes, "application/pdf")},
        headers=auth_b["headers"],
    )
    assert up_b.status_code == 200

    # List documents & verify metadata consistency
    list_a = client.get(f"/documents/{auth_a['user_id']}", headers=auth_a["headers"])
    assert list_a.status_code == 200
    assert len(list_a.json()["documents"]) == 1
    assert list_a.json()["documents"][0]["sha256"] == body["sha256"]

    # Signed URL download (default) + binary stream download
    signed_res = client.get(
        f"/documents/{auth_a['user_id']}/{doc_id}/download",
        params={"expires_in": 180},
        headers=auth_a["headers"],
    )
    assert signed_res.status_code == 200
    assert "token=ttl-180" in signed_res.json()["signed_url"]
    assert signed_res.json()["expires_in"] == 180

    stream_res = client.get(
        f"/documents/{auth_a['user_id']}/{doc_id}/download",
        params={"mode": "stream"},
        headers=auth_a["headers"],
    )
    assert stream_res.status_code == 200
    assert stream_res.content == pdf_bytes
    assert 'filename="Alice_CV.pdf"' in stream_res.headers["content-disposition"]

    # Unauthorized & cross-user isolation
    assert client.get(f"/documents/{auth_a['user_id']}/{doc_id}/download").status_code == 401
    assert (
        client.get(
            f"/documents/{auth_a['user_id']}/{doc_id}/download",
            headers=auth_b["headers"],
        ).status_code
        == 403
    )
    assert (
        client.delete(
            f"/documents/{auth_a['user_id']}/{doc_id}",
            headers=auth_b["headers"],
        ).status_code
        == 403
    )

    # Delete removes Supabase file + DB row
    del_res = client.delete(
        f"/documents/{auth_a['user_id']}/{doc_id}",
        headers=auth_a["headers"],
    )
    assert del_res.status_code == 200
    assert expected_key not in bucket_dict
    assert storage_svc.exists(expected_key) is False
    assert client.get(f"/documents/{auth_a['user_id']}", headers=auth_a["headers"]).json()["documents"] == []


def test_supabase_invalid_files_and_size_limit(client, auth_a, monkeypatch):
    _configure_fake_supabase(monkeypatch)
    monkeypatch.setenv("MAX_UPLOAD_BYTES", "1024")

    oversized = client.post(
        "/documents/upload",
        params={"user_id": auth_a["user_id"]},
        files={"file": ("big.pdf", b"%PDF-1.4 " + b"x" * 2048, "application/pdf")},
        headers=auth_a["headers"],
    )
    assert oversized.status_code == 400

    bad_magic = client.post(
        "/documents/upload",
        params={"user_id": auth_a["user_id"]},
        files={"file": ("spoofed.pdf", b"<html>not pdf</html>", "application/pdf")},
        headers=auth_a["headers"],
    )
    assert bad_magic.status_code == 400


def test_supabase_connection_failure_and_orphan_cleanup(client, auth_a, monkeypatch):
    import app.routes.documents as docs_route

    # 1. Storage upload fails -> 502 and zero DB records created
    _configure_fake_supabase(monkeypatch, fail_on_upload=True, fail_bucket_check=True)
    assert get_object_storage().health_check() is False

    fail_up = client.post(
        "/documents/upload",
        params={"user_id": auth_a["user_id"]},
        files={"file": ("cv.pdf", b"%PDF-1.4 test", "application/pdf")},
        headers=auth_a["headers"],
    )
    assert fail_up.status_code == 502
    with get_db_session() as session:
        assert list(session.scalars(select(DocumentModel)).all()) == []

    # 2. Storage succeeds but text extraction/embedding fails -> both DB row AND Supabase object cleaned up
    fake_client = _configure_fake_supabase(monkeypatch, fail_on_upload=False)
    monkeypatch.setattr(
        docs_route,
        "process_document_bytes",
        lambda **kwargs: (_ for _ in ()).throw(ValueError("No readable text found in document.")),
    )

    fail_proc = client.post(
        "/documents/upload",
        params={"user_id": auth_a["user_id"]},
        files={"file": ("scanned.pdf", b"%PDF-1.4 scanned", "application/pdf")},
        headers=auth_a["headers"],
    )
    assert fail_proc.status_code == 400
    assert fake_client.storage.buckets["nexus-documents"] == {}
    with get_db_session() as session:
        assert list(session.scalars(select(DocumentModel)).all()) == []
