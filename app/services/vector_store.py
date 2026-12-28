import os
from typing import List, Optional

from langchain_core.documents import Document
from langchain_huggingface import HuggingFaceEmbeddings

from app.db.session import get_db_session
from app.repositories.vector_repository import DocumentChunkInput, PgVectorRepository

_embeddings = None


def get_embeddings():
    global _embeddings

    if _embeddings is None:
        model_name = os.getenv(
            "EMBEDDING_MODEL_NAME", "sentence-transformers/all-MiniLM-L6-v2"
        ).strip()
        _embeddings = HuggingFaceEmbeddings(model_name=model_name)

    return _embeddings


def add_documents(
    documents: List[Document],
    user_id: str,
    doc_id: Optional[str] = None,
) -> int:
    if not documents:
        return 0

    resolved_doc_id = doc_id or f"doc_{user_id}"
    texts = [doc.page_content for doc in documents]
    embeddings = get_embeddings().embed_documents(texts)

    chunk_inputs: List[DocumentChunkInput] = []
    for idx, (doc, vector) in enumerate(zip(documents, embeddings)):
        meta = dict(doc.metadata or {})
        meta["user_id"] = user_id
        meta["doc_id"] = resolved_doc_id
        chunk_inputs.append(
            DocumentChunkInput(
                chunk_id=f"{resolved_doc_id}:{idx}",
                chunk_index=idx,
                content=doc.page_content,
                metadata=meta,
                embedding=list(vector),
            )
        )

    with get_db_session() as session:
        return PgVectorRepository(session).add_chunks(
            user_id=user_id,
            document_id=resolved_doc_id,
            chunks=chunk_inputs,
        )


def search_documents(
    query: str,
    user_id: str,
    k: int = 4,
    document_id: Optional[str] = None,
) -> List[Document]:
    query_vector = list(get_embeddings().embed_query(query))
    with get_db_session() as session:
        hits = PgVectorRepository(session).similarity_search(
            user_id=user_id,
            query_embedding=query_vector,
            k=k,
            document_id=document_id,
        )

    return [
        Document(
            page_content=hit.content,
            metadata={
                **hit.metadata,
                "chunk_id": hit.chunk_id,
                "doc_id": hit.document_id,
                "score": round(hit.score, 4),
            },
        )
        for hit in hits
    ]


def delete_document_vectors(user_id: str, doc_id: str) -> int:
    with get_db_session() as session:
        return PgVectorRepository(session).delete_by_document(
            user_id=user_id,
            document_id=doc_id,
        )
