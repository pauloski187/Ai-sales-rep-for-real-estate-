from backend.config import get_settings

_COLLECTION_NAME = "properties"


def get_chroma_client():
    try:
        chromadb_module = __import__("chromadb", fromlist=["PersistentClient"])
        persistent_client = getattr(chromadb_module, "PersistentClient")
    except Exception:
        return None

    settings = get_settings()
    return persistent_client(path=settings.CHROMA_PERSIST_DIR)


def get_property_collection():
    client = get_chroma_client()
    if client is None:
        return None
    try:
        embeddings_module = __import__("backend.rag.embeddings", fromlist=["get_embedding_function"])
        embedding_function_factory = getattr(embeddings_module, "get_embedding_function", None)
        if not callable(embedding_function_factory):
            return None
        embedding_function = embedding_function_factory()
    except Exception:
        return None
    return client.get_or_create_collection(name=_COLLECTION_NAME, embedding_function=embedding_function)


def upsert_documents(documents: list[dict]) -> int:
    collection = get_property_collection()
    if collection is None:
        return 0
    ids = [d["id"] for d in documents]
    texts = [d["document"] for d in documents]
    metadatas = [d["metadata"] for d in documents]
    collection.upsert(ids=ids, documents=texts, metadatas=metadatas)
    return len(ids)
