import os
from pathlib import Path

import pytest

from app.db.models import EMBEDDING_DIMENSIONS
from app.db.session import get_db_session
from app.repositories.document_repository import DocumentRepository
from app.repositories.user_repository import UserRepository
from app.repositories.vector_repository import DocumentChunkInput, PgVectorRepository
from app.storage.base import StorageConfigurationError
from app.storage.local_storage import LocalObjectStorageService
from app.storage.r2_storage import CloudflareR2StorageService


class _FakeBody:
    def __init__(self, data: bytes):
        self._data = data

    def read(self) -> bytes:
        return self._data


class _FakeS3Client:
    def __init__(self):
        self.objects = {}
        self.presigned_calls = []

    def put_object(self, Bucket, Key, Body, ContentType, Metadata=None):
        self.objects[(Bucket, Key)] = {
            "Body": Body,
            "ContentType": ContentType,
            "Metadata": Metadata or {},
        }

    def get_object(self, Bucket, Key):
        item = self.objects[(Bucket, Key)]
        return {"Body": _FakeBody(item["Body"])}

    def generate_presigned_url(self, ClientMethod, Params, ExpiresIn):
        self.presigned_calls.append((ClientMethod, Params, ExpiresIn))
        return f"https://r2.example.invalid/{Params['Bucket']}/{Params['Key']}?exp={ExpiresIn}"

    def delete_object(self, Bucket, Key):
        self.objects.pop((Bucket, Key), None)

    def head_object(self, Bucket, Key):
        if (Bucket, Key) not in self.objects:
            from botocore.exceptions import ClientError

            raise ClientError({"Error": {"Code": "404", "Message": "Not Found"}}, "HeadObject")
        return {"ContentLength": len(self.objects[(Bucket, Key)]["Body"])}

    def head_bucket(self, Bucket):
        return {"ResponseMetadata": {"HTTPStatusCode": 200}}


def test_r2_storage_operations_and_missing_credentials():
    with pytest.raises(StorageConfigurationError):
        CloudflareR2StorageService(
            bucket_name="",
            access_key_id="",
            secret_access_key="",
            account_id="",
        )

    fake_s3 = _FakeS3Client()
    r2 = CloudflareR2StorageService(
        bucket_name="nexus-private",
        access_key_id="fake-access",
        secret_access_key="fake-secret",
        account_id="acct123",
        client=fake_s3,
    )
    assert r2.endpoint_url == "https://acct123.r2.cloudflarestorage.com"
    assert r2.health_check() is True

    stored = r2.upload_bytes("usr_1/doc_1/cv.pdf", b"%PDF-1.4 sample", "application/pdf")
    assert stored.provider == "r2"
    assert stored.size_bytes == 15
    assert r2.exists("usr_1/doc_1/cv.pdf") is True
    assert r2.download_bytes("usr_1/doc_1/cv.pdf") == b"%PDF-1.4 sample"

    signed = r2.generate_signed_url("usr_1/doc_1/cv.pdf", expires_in=120)
    assert "nexus-private/usr_1/doc_1/cv.pdf" in signed

    r2.delete_object("usr_1/doc_1/cv.pdf")
    assert r2.exists("usr_1/doc_1/cv.pdf") is False


def test_local_storage_blocks_path_traversal(tmp_path: Path):
    local = LocalObjectStorageService(tmp_path / "uploads")
    stored = local.upload_bytes("../../etc/passwd", b"safe-content", "text/plain")
    assert stored.provider == "local"
    assert local.download_bytes("../../etc/passwd") == b"safe-content"
    assert (tmp_path / "uploads" / "etc" / "passwd").exists()


def test_pgvector_repository_isolation_and_dimension_validation(isolated_env: Path):
    with get_db_session() as session:
        users = UserRepository(session)
        users.create("u1", "u1@example.com", "h1")
        users.create("u2", "u2@example.com", "h2")
        docs = DocumentRepository(session)
        docs.create("d1", "u1", "a.txt", "local", "u1/d1/a.txt", "text/plain", 10, "sha1", 1)
        docs.create("d2", "u2", "b.txt", "local", "u2/d2/b.txt", "text/plain", 10, "sha2", 1)

        vec_repo = PgVectorRepository(session)
        emb_a = [1.0, 0.0, 0.0] + [0.0] * (EMBEDDING_DIMENSIONS - 3)
        emb_b = [0.0, 1.0, 0.0] + [0.0] * (EMBEDDING_DIMENSIONS - 3)

        vec_repo.add_chunks(
            "u1",
            "d1",
            [DocumentChunkInput("d1:0", 0, "Alice Python Doc", {"source": "a.txt"}, emb_a)],
        )
        vec_repo.add_chunks(
            "u2",
            "d2",
            [DocumentChunkInput("d2:0", 0, "Bob Kubernetes Doc", {"source": "b.txt"}, emb_b)],
        )

        # Wrong embedding dimension raises ValueError
        with pytest.raises(ValueError, match="Embedding dimension mismatch"):
            vec_repo.add_chunks(
                "u1",
                "d1",
                [DocumentChunkInput("d1:bad", 1, "Bad", {}, [0.1, 0.2])],
            )

        with pytest.raises(ValueError, match="Embedding dimension mismatch"):
            vec_repo.similarity_search("u1", [0.1, 0.2], k=2)

        hits_u1 = vec_repo.similarity_search("u1", emb_a, k=5)
        assert len(hits_u1) == 1
        assert hits_u1[0].content == "Alice Python Doc"

        deleted = vec_repo.delete_by_document("u1", "d1")
        assert deleted == 1
        assert vec_repo.similarity_search("u1", emb_a, k=5) == []


@pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="Set TEST_DATABASE_URL to run live PostgreSQL + pgvector integration test.",
)
def test_live_postgresql_pgvector_integration(monkeypatch):
    from alembic import command
    from alembic.config import Config
    from app.db.session import reset_engine

    monkeypatch.setenv("DATABASE_URL", os.environ["TEST_DATABASE_URL"])
    monkeypatch.setenv("DIRECT_DATABASE_URL", os.environ["TEST_DATABASE_URL"])
    reset_engine()

    cfg = Config("alembic.ini")
    command.upgrade(cfg, "head")

    with get_db_session() as session:
        users = UserRepository(session)
        if not users.get_by_id("pg_test_u1"):
            users.create("pg_test_u1", "pg_test_u1@example.com", "hash")
        docs = DocumentRepository(session)
        if not docs.get_for_user("pg_test_u1", "pg_doc_1"):
            docs.create("pg_doc_1", "pg_test_u1", "pg.txt", "r2", "pg/key", "text/plain", 5, "abc", 1)
        vec_repo = PgVectorRepository(session)
        vec_repo.delete_by_document("pg_test_u1", "pg_doc_1")
        emb = [0.5] + [0.0] * (EMBEDDING_DIMENSIONS - 1)
        vec_repo.add_chunks("pg_test_u1", "pg_doc_1", [DocumentChunkInput("pg_doc_1:0", 0, "PG chunk", {}, emb)])
        hits = vec_repo.similarity_search("pg_test_u1", emb, k=1)
        assert len(hits) == 1
        assert hits[0].content == "PG chunk"
        vec_repo.delete_by_document("pg_test_u1", "pg_doc_1")
