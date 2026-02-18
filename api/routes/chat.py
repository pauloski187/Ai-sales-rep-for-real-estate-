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
        raise HTTPException(status_code=500, detail=f"Chat failed: {exc}") from exc
