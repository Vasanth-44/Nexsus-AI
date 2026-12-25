from pathlib import Path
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

from app.services.auth_service import (
    AuthUser,
    get_current_user,
    resolve_authorized_user_id,
)
from app.services.document_store import (
    create_document_record,
    delete_document_file,
    delete_document_record,
    get_document_record,
    list_documents_for_user,
    save_document,
)
from app.services.rag_service import (
    process_document,
    remove_document_context,
)


router = APIRouter(
    prefix="/documents",
    tags=["Documents"],
)


@router.get("/{user_id}")
def list_user_documents(
    user_id: str,
    current_user: AuthUser = Depends(get_current_user),
):
    effective_user_id = resolve_authorized_user_id(user_id, current_user)
    return {
        "user_id": effective_user_id,
        "documents": list_documents_for_user(effective_user_id),
    }


@router.post("/upload")
async def upload_document(
    user_id: Optional[str] = Query(default=None),
    file: UploadFile = File(...),
    current_user: AuthUser = Depends(get_current_user),
):
    effective_user_id = resolve_authorized_user_id(user_id, current_user)
    allowed_extensions = {".pdf", ".txt"}

    raw_filename = file.filename or ""
    filename = Path(raw_filename).name

    extension = ""
    if "." in filename:
        extension = "." + filename.rsplit(".", 1)[1].lower()

    if extension not in allowed_extensions:
        raise HTTPException(
            status_code=400,
            detail="Only PDF and TXT files are supported.",
        )

    content = await file.read()

    if not content:
        raise HTTPException(
            status_code=400,
            detail="Uploaded file is empty.",
        )

    doc_id = uuid.uuid4().hex
    file_path = ""

    try:
        file_path = save_document(
            filename,
            content,
            user_id=effective_user_id,
            doc_id=doc_id,
        )

        result = process_document(
            file_path,
            filename,
            effective_user_id,
            doc_id=doc_id,
        )

        record = create_document_record(
            doc_id=doc_id,
            user_id=effective_user_id,
            filename=filename,
            file_path=file_path,
            size_bytes=len(content),
            chunks=result["chunks"],
        )

        return {
            "message": "Document processed successfully.",
            **record,
        }

    except ValueError as e:
        delete_document_file(file_path)
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        delete_document_file(file_path)
        raise HTTPException(status_code=500, detail=str(e))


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

    delete_document_file(str(record.get("file_path", "")))
    delete_document_record(effective_user_id, doc_id)

    return {
        "message": "Document deleted successfully.",
        "id": doc_id,
    }
