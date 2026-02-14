import os
import sys
# Add the project root to sys.path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from langchain_groq import ChatGroq
from backend.config import get_settings

def diagnostic():
    print("--- Diagnostic Start ---")
    print(f"Python version: {sys.version}")
    try:
        import pydantic
        print(f"Pydantic version: {pydantic.__version__}")
    except ImportError:
        print("Pydantic not found")

    settings = get_settings()
    if not settings.groq_api_key:
        print("Error: GROQ_API_KEY not found in settings")
        return

    print("Initializing ChatGroq...")
    try:
        llm = ChatGroq(
            model="llama-3.3-70b-versatile",
            temperature=0,
            groq_api_key=settings.groq_api_key
        )
        print("Invoking LLM...")
        response = llm.invoke("Say hello and tell me your name.")
        print(f"LLM Response: {response.content}")
        print("✅ LLM check passed!")
    except Exception as e:
        print(f"❌ LLM check failed: {str(e)}")

if __name__ == "__main__":
    diagnostic()
