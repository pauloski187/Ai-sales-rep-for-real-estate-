from langchain_groq import ChatGroq

from backend.config import get_settings


class GroqService:
    def __init__(self):
        settings = get_settings()
        if not settings.GROQ_API_KEY:
            raise ValueError("GROQ_API_KEY is required")
        self.client = ChatGroq(
            api_key=settings.GROQ_API_KEY,
            model=settings.GROQ_MODEL,
            temperature=0.2,
            max_tokens=1000,
            timeout=settings.CHAT_AGENT_TIMEOUT_SECONDS,
        )

    def invoke(self, messages):
        return self.client.invoke(messages)
