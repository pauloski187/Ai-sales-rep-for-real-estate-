import sys
import os

# Add the root directory to the Python path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.database.connection import init_db
import logging

if __name__ == "__main__":
    logging.basicConfig(level=logging.ERROR)
    print("🔧 Creating database tables...")
    try:
        init_db()
        print("✅ Database initialized successfully!")
        print("\nCreated tables:")
        print("  - leads")
        print("  - conversations")
        print("  - conversation_messages")
        print("  - agent_profiles")
        print("  - appointments")
    except Exception as e:
        print(f"❌ Database initialization failed: {e}")
        sys.exit(1)
