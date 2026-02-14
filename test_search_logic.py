import sys
import os
# Add the project root to sys.path
# Since we are in backend/ and the script is backend/test_search_logic.py
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.rag.vector_store import PropertyVectorStore

def test_search():
    store = PropertyVectorStore()
    query = "Austin"
    print(f"Testing query: '{query}'")
    results = store.search(query)
    print(f"Results found: {len(results)}")
    for res in results:
        print(f"- {res['id']}: {res['content']}")

    query2 = "houses in Austin under $500k"
    print(f"\nTesting query: '{query2}'")
    results2 = store.search(query2)
    print(f"Results found: {len(results2)}")

if __name__ == "__main__":
    test_search()
