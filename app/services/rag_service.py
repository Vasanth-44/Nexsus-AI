from typing import Dict, List, Optional

from app.services.document_processor import (
    extract_text,
    extract_text_from_bytes,
    split_text,
)
from app.services.vector_store import (
    add_documents,
    delete_document_vectors,
    search_documents,
)


def process_document_bytes(
    content: bytes,
    filename: str,
    user_id: str,
    doc_id: Optional[str] = None,
) -> Dict[str, object]:
    text = extract_text_from_bytes(filename, content)

    if not text.strip():
        raise ValueError("No readable text found in document.")

    documents = split_text(text, filename)

    add_documents(
        documents,
        user_id,
        doc_id=doc_id,
    )

    return {
        "filename": filename,
        "chunks": len(documents),
    }


def process_document(
    file_path: str,
    filename: str,
    user_id: str,
    doc_id: Optional[str] = None,
) -> Dict[str, object]:
    text = extract_text(file_path)

    if not text.strip():
        raise ValueError("No readable text found in document.")

    documents = split_text(text, filename)

    add_documents(
        documents,
        user_id,
        doc_id=doc_id,
    )

    return {
        "filename": filename,
        "chunks": len(documents),
    }


def remove_document_context(user_id: str, doc_id: str) -> int:
    return delete_document_vectors(user_id, doc_id)


def retrieve_context(query: str, user_id: str, k: int = 4) -> str:
    documents = search_documents(query, user_id, k=k)
    return "\n\n".join(document.page_content for document in documents)


def retrieve_context_with_citations(
    query: str, user_id: str, k: int = 4
) -> Dict[str, object]:
    documents = search_documents(query, user_id, k=k)
    citations: List[Dict[str, object]] = [
        {
            "source": doc.metadata.get("source", ""),
            "doc_id": doc.metadata.get("doc_id", ""),
            "chunk_id": doc.metadata.get("chunk_id", ""),
            "score": doc.metadata.get("score", 0.0),
        }
        for doc in documents
    ]
    return {
        "context": "\n\n".join(doc.page_content for doc in documents),
        "citations": citations,
    }
