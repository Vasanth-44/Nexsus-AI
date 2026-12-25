import os
from pathlib import Path
from typing import Optional

from langchain_chroma import Chroma
from langchain_huggingface import HuggingFaceEmbeddings

from app.services.database import get_data_dir

_embeddings = None
_vector_store = None
_persist_dir = None


def get_persist_directory() -> str:
    override = os.getenv("CHROMA_PERSIST_DIR")
    if override:
        path = Path(override)
        path.mkdir(parents=True, exist_ok=True)
        return str(path)
    path = get_data_dir() / "chroma_db"
    path.mkdir(parents=True, exist_ok=True)
    return str(path)


def get_embeddings():
    global _embeddings

    if _embeddings is None:
        _embeddings = HuggingFaceEmbeddings(
            model_name="sentence-transformers/all-MiniLM-L6-v2"
        )

    return _embeddings


def get_vector_store():
    global _vector_store, _persist_dir

    current_dir = get_persist_directory()
    if _vector_store is None or _persist_dir != current_dir:
        _persist_dir = current_dir
        _vector_store = Chroma(
            collection_name="nexus_documents",
            embedding_function=get_embeddings(),
            persist_directory=current_dir,
        )

    return _vector_store


def add_documents(documents, user_id: str, doc_id: Optional[str] = None):
    for document in documents:
        document.metadata["user_id"] = user_id
        if doc_id:
            document.metadata["doc_id"] = doc_id

    get_vector_store().add_documents(documents)


def search_documents(query: str, user_id: str, k: int = 4):
    return get_vector_store().similarity_search(
        query,
        k=k,
        filter={"user_id": user_id},
    )


def delete_document_vectors(user_id: str, doc_id: str):
    store = get_vector_store()
    store.delete(
        where={
            "$and": [
                {"user_id": user_id},
                {"doc_id": doc_id},
            ]
        }
    )
