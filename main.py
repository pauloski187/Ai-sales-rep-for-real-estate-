import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.api.routes import analytics, appointments, chat, conversations, leads

logger = logging.getLogger(__name__)

app = FastAPI(
    title="RealtyFlow AI",
    description="AI-powered real estate sales agent with RAG",
    version="1.0.0",
)

# Development CORS policy: allow frontend apps from any origin.
# Restrict this in production to a known list of domains.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["*"],
)

# Core dashboard routers expected by frontend clients.
app.include_router(chat.router, prefix="/api", tags=["chat"])
app.include_router(leads.router, prefix="/api", tags=["leads"])
app.include_router(analytics.router, prefix="/api", tags=["analytics"])
app.include_router(appointments.router, prefix="/api", tags=["appointments"])
app.include_router(conversations.router, prefix="/api", tags=["conversations"])

# Optional feature routers are loaded defensively so missing third-party
# integrations do not block startup of core dashboard APIs.
try:
    from backend.api.routes import follow_ups

    app.include_router(follow_ups.router, prefix="/api", tags=["follow_ups"])
except Exception as err:
    logger.warning("Skipping follow_ups router: %s", err)

try:
    from backend.api.routes import properties

    app.include_router(properties.router, prefix="/api", tags=["properties"])
except Exception as err:
    logger.warning("Skipping properties router: %s", err)


@app.get("/")
async def root():
    """Simple root route used by deployment checks and quick sanity tests."""
    return {"message": "RealtyFlow AI is running!"}


@app.get("/health")
async def health():
    """Liveness endpoint used by monitoring and local test scripts."""
    return {"status": "healthy"}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("backend.main:app", host="0.0.0.0", port=8000, reload=True)
