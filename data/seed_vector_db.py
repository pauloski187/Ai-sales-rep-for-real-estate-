import json
import os
import sys

# Ensure the parent directory is in the path so we can import backend packages
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from backend.rag.vector_store import PropertyVectorStore

def seed_database():
    print("🚀 Starting property database seeding...")
    
    # Path to properties.json
    data_path = "backend/data/properties.json"
    
    if not os.path.exists(data_path):
        print(f"❌ Error: {data_path} not found.")
        return

    try:
        with open(data_path, "r") as f:
            properties = json.load(f)
            
        print(f"📄 Loaded {len(properties)} properties from JSON.")
        
        # Initialize vector store
        vector_store = PropertyVectorStore()
        
        # Add properties to vector store
        print("📥 Indexing properties in vector store (this may take a moment)...")
        vector_store.add_properties(properties)
        
        print("✅ Seeding complete! Vector database is ready.")
        
    except Exception as e:
        print(f"❌ Error during seeding: {str(e)}")

if __name__ == "__main__":
    seed_database()
