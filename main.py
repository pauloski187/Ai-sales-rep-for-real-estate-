from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.api.routes import admin, appointments, chat, leads, properties
from backend.config import get_settings
from backend.database.connection import init_db
from backend.utils.logger import setup_logging

settings = get_settings()
setup_logging(settings.LOG_LEVEL)

app = FastAPI(title=settings.APP_NAME, version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def on_startup() -> None:
    init_db()


app.include_router(chat.router, prefix="/api", tags=["chat"])
app.include_router(leads.router, prefix="/api", tags=["leads"])
app.include_router(appointments.router, prefix="/api", tags=["appointments"])
app.include_router(properties.router, prefix="/api", tags=["properties"])
app.include_router(admin.router, prefix="/api", tags=["admin"])


@app.get("/")
def root() -> dict:
    return {"status": "ok", "service": settings.APP_NAME}


@app.get("/health")
def health() -> dict:
    return {"status": "healthy"}
