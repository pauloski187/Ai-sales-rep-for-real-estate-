from fastapi import APIRouter, HTTPException

from backend.agents.chat_agent import RealtyChatAgent
from backend.schemas.chat import ChatRequest, ChatResponse

router = APIRouter()
agent = RealtyChatAgent()


@router.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest) -> ChatResponse:
    try:
        response, lead_id = await agent.respond(session_id=request.session_id, message=request.message)
        return ChatResponse(session_id=request.session_id, response=response, lead_id=lead_id)
    except Exception as exc:
        # Keep demo/chat UI functional even when AI provider keys or upstreams are unavailable.
        fallback = (
            "I’m online, but my advanced AI service is temporarily unavailable. "
            "Please try again shortly, and I can still help with basic lead capture."
        )
        return ChatResponse(session_id=request.session_id, response=fallback, lead_id=None)
