import os
import json
from typing import List, Dict, Any

class PropertyVectorStore:
    """
    A lightweight, in-memory property store for RAG.
    Uses keyword matching and basic ranking as a robust fallback 
    when ChromaDB/Sentence-Transformers are unavailable in the environment.
    """
    def __init__(self, persist_directory: str = None):
        if persist_directory is None:
            # Set path relative to this file's location
            current_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            self.persist_directory = os.path.join(current_dir, "data", "search_index")
        else:
            self.persist_directory = persist_directory
            
        self.index_path = os.path.join(self.persist_directory, "properties_index.json")
        self.properties = []
        self._load_index()

    def _load_index(self):
        if os.path.exists(self.index_path):
            try:
                with open(self.index_path, "r") as f:
                    self.properties = json.load(f)
            except:
                self.properties = []

    def _save_index(self):
        os.makedirs(self.persist_directory, exist_ok=True)
        with open(self.index_path, "w") as f:
            json.dump(self.properties, f)

    def add_properties(self, properties: List[Dict[str, Any]]):
        """Adds property listings to the store."""
        for prop in properties:
            # Create a rich text representation for search
            search_text = (
                f"{prop['location']} {prop['title']} {prop['description']} "
                f"{prop['price']} {prop['bedrooms']} {prop['bathrooms']} "
                f"{' '.join(prop.get('features', []))} {prop.get('neighborhood', '')}"
            ).lower()
            
            entry = {
                "id": str(prop["id"]),
                "content": f"Property at {prop['location']}. {prop['title']}. {prop['description']}",
                "search_text": search_text,
                "metadata": {
                    "address": prop.get("location", ""),
                    "price": prop["price"],
                    "bedrooms": prop["bedrooms"],
                    "bathrooms": prop["bathrooms"],
                    "sqft": prop["sqft"],
                    "images": prop.get("images", [])
                }
            }
            # Update if exists, else append
            self.properties = [p for p in self.properties if p["id"] != entry["id"]]
            self.properties.append(entry)
            
        self._save_index()

    def search(self, query: str, max_results: int = 5) -> List[Dict[str, Any]]:
        """
        Searches for relevant properties using a simple keyword overlap score.
        """
        # Normalize query: lower case, remove punctuation
        clean_query = "".join(c if c.isalnum() or c.isspace() else " " for c in query.lower())
        query_words = set(clean_query.split())
        
        # Stop words to filter out for better matching
        stop_words = {"in", "under", "with", "a", "the", "for", "of", "to", "at", "and"}
        query_words = query_words - stop_words

        if not query_words:
            return self.properties[:max_results]

        scored_results = []
        for prop in self.properties:
            score = 0
            search_text = prop["search_text"].lower()
            
            for word in query_words:
                if word in search_text:
                    # Give higher weight to matches that are whole words
                    if f" {word} " in f" {search_text} ":
                        score += 3
                    else:
                        score += 1
            
            if score > 0:
                scored_results.append((score, prop))

        # Sort by score descending
        scored_results.sort(key=lambda x: x[0], reverse=True)
        
        # Format results for the agent
        final_results = []
        for _, prop in scored_results[:max_results]:
            final_results.append({
                "id": prop["id"],
                "content": prop["content"],
                "metadata": prop["metadata"]
            })
            
        return final_results

def init_chroma():
    """Initializes the store."""
    return PropertyVectorStore()

def get_chroma_client():
    """Returns a client instance (placeholder for compatibility)."""
    return PropertyVectorStore()
