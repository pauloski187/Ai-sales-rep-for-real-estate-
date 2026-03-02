from backend.rag.document_loader import load_property_documents
from backend.rag import retriever


class FakeCollection:
    def query(self, query_texts, n_results, where=None):
        return {
            "ids": [["1", "2"]],
            "documents": [["Home 1", "Home 2"]],
            "metadatas": [[{"price": 400000, "bedrooms": 3}, {"price": 550000, "bedrooms": 4}]],
            "distances": [[0.11, 0.22]],
        }


def test_document_loader_has_20_properties():
    docs = load_property_documents()
    assert len(docs) >= 20
    assert "metadata" in docs[0]
    assert "document" in docs[0]


def test_semantic_property_search_maps_results(monkeypatch):
    monkeypatch.setattr(retriever, "get_property_collection", lambda: FakeCollection())
    rows = retriever.semantic_property_search("3-bedroom in Austin", k=2, max_price=600000)
    assert len(rows) == 2
    assert rows[0]["id"] == "1"
    assert rows[0]["metadata"]["bedrooms"] == 3
