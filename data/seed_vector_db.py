from backend.rag.document_loader import load_property_documents
from backend.rag.vector_store import upsert_documents


def seed() -> int:
    docs = load_property_documents()
    return upsert_documents(docs)


if __name__ == "__main__":
    total = seed()
    print(f"Seeded {total} properties into ChromaDB")
