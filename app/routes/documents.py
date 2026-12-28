from typing import Optional
import uuid

from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    Query,
    UploadFile,
)

from app.core.logging import get_correlation_id
from app.db.session import get_db_session
from app.repositories.audit_repository import AuditRepository
from app.services.auth_service import (
    AuthUser,
    get_current_user,
    resolve_authorized_user_id,
)
from app.services.document_processor import validate_upload_bytes
from app.services.document_store import (
    create_document_record,
    delete_document_record,
    delete_stored_object,
    download_document_bytes,
    get_document_record,
    get_document_signed_url,
    list_documents_for_user,
    mark_document_completed,
    save_document_object,
)
from app.services.rag_service import (
    process_document_bytes,
    remove_document_context,
)


router = APIRouter(
    prefix="/documents",
    tags=["Documents"],
)


@router.get("/{user_id}")
def list_user_documents(
    user_id: str,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: AuthUser = Depends(get_current_user),
):
    effective_user_id = resolve_authorized_user_id(user_id, current_user)
    return {
        "user_id": effective_user_id,
        "documents": list_documents_for_user(effective_user_id, limit=limit, offset=offset),
    }


@router.post("/upload")
async def upload_document(
    user_id: Optional[str] = Query(default=None),
    file: UploadFile = File(...),
    current_user: AuthUser = Depends(get_current_user),
):
    effective_user_id = resolve_authorized_user_id(user_id, current_user)
    content = await file.read()

    try:
        filename, mime_type = validate_upload_bytes(file.filename or "", content)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    doc_id = uuid.uuid4().hex
    storage_key = ""

    try:
        stored = save_document_object(
            filename=filename,
            content=content,
            user_id=effective_user_id,
            doc_id=doc_id,
            content_type=mime_type,
        )
        storage_key = stored.key

        create_document_record(
            doc_id=doc_id,
            user_id=effective_user_id,
            filename=filename,
            file_path=stored.key,
            storage_provider=stored.provider,
            mime_type=mime_type,
            size_bytes=stored.size_bytes,
            sha256=stored.sha256,
            chunks=0,
            status="processing",
        )

        result = process_document_bytes(
            content=content,
            filename=filename,
            user_id=effective_user_id,
            doc_id=doc_id,
        )

        record = mark_document_completed(
            user_id=effective_user_id,
            doc_id=doc_id,
            chunks=int(result["chunks"]),
        ) or {}

        with get_db_session() as session:
            AuditRepository(session).record(
                action="document.uploaded",
                resource_type="document",
                resource_id=doc_id,
                user_id=effective_user_id,
                correlation_id=get_correlation_id(),
                metadata={"filename": filename, "provider": stored.provider, "chunks": result["chunks"]},
            )

        return {
            "message": "Document processed successfully.",
            **record,
        }

    except ValueError as exc:
        delete_document_record(effective_user_id, doc_id)
        delete_stored_object(storage_key)
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception:
        delete_document_record(effective_user_id, doc_id)
        delete_stored_object(storage_key)
        raise HTTPException(status_code=500, detail="Document processing failed.")


@router.get("/{user_id}/{doc_id}/download")
def download_user_document(
    user_id: str,
    doc_id: str,
    current_user: AuthUser = Depends(get_current_user),
):
    effective_user_id = resolve_authorized_user_id(user_id, current_user)
    record = get_document_record(effective_user_id, doc_id)
    if not record:
        raise HTTPException(status_code=404, detail="Document not found.")

    storage_key = str(record["storage_key"])
    signed_url = get_document_signed_url(storage_key, expires_in=300)
    if signed_url:
        return {
            "id": doc_id,
            "filename": record["filename"],
            "signed_url": signed_url,
            "expires_in": 300,
        }

    # Local fallback check verifies object exists cleanly
    _ = download_document_bytes(storage_key)
    return {
        "id": doc_id,
        "filename": record["filename"],
        "storage_provider": record["storage_provider"],
        "size": record["size"],
        "sha256": record["sha256"],
    }


@router.delete("/{user_id}/{doc_id}")
def delete_user_document(
    user_id: str,
    doc_id: str,
    current_user: AuthUser = Depends(get_current_user),
):
    effective_user_id = resolve_authorized_user_id(user_id, current_user)
    record = get_document_record(effective_user_id, doc_id)
    if not record:
        raise HTTPException(status_code=404, detail="Document not found.")

    try:
        remove_document_context(effective_user_id, doc_id)
    except Exception:
        pass

    try:
        delete_stored_object(str(record.get("storage_key", "")))
    except Exception:
        pass

    delete_document_record(effective_user_id, doc_id)

    with get_db_session() as session:
        AuditRepository(session).record(
            action="document.deleted",
            resource_type="document",
            resource_id=doc_id,
            user_id=effective_user_id,
            correlation_id=get_correlation_id(),
        )

    return {
        "message": "Document deleted successfully.",
        "id": doc_id,
    }
