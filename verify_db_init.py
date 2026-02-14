from backend.database.connection import init_db
import logging

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print("🚀 Starting database initialization check...")
    try:
        init_db()
        print("🎉 Database initialization test passed!")
    except Exception as e:
        print(f"❌ Database initialization test failed: {e}")
