from langchain_core.tools import tool
from backend.rag.vector_store import PropertyVectorStore
from backend.agents.booking_tool import booking_tool
import json

class PropertySearchToolWrapper:
    """Wrapper to hold the vector store instance."""
    def __init__(self):
        self.vector_store = PropertyVectorStore()

    def search(self, query: str, max_results: int = 5) -> str:
        results = self.vector_store.search(query, max_results)
        
        if not results:
            return "No properties found matching that criteria."
        
        formatted_results = []
        for res in results:
            meta = res["metadata"]
            images = meta.get("images", [])
            first_image = images[0] if images else "No image available"
            
            prop_str = (
                f"Address: {meta.get('address', 'N/A')}\n"
                f"Price: ${meta.get('price', 'N/A')}\n"
                f"Bedrooms: {meta.get('bedrooms', 'N/A')}\n"
                f"Bathrooms: {meta.get('bathrooms', 'N/A')}\n"
                f"Square Feet: {meta.get('sqft', 'N/A')}\n"
                f"Image: {first_image}\n"
                f"Description Snippet: {res['content'][:200]}..."
            )
            formatted_results.append(prop_str)
            
        return f"Found {len(results)} potential matches:\n\n" + "\n\n---\n\n".join(formatted_results) + "\n\n--- END OF SEARCH RESULTS ---"

# Initialize wrapper
_wrapper = PropertySearchToolWrapper()

@tool
def search_properties(query: str, max_results: int = 5) -> str:
    """
    Search for real estate properties based on user criteria like price range, 
    number of bedrooms, features (pool, garage, etc.), location, or property type. 
    Use this tool whenever the user asks about available properties, homes for sale, 
    or wants to see listings. Always use this tool instead of relying on memory 
    for property information.
    """
    return _wrapper.search(query, max_results)

# Export for use in agents
__all__ = ['search_properties', 'booking_tool']
property_search_tool = search_properties
