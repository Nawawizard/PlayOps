import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.api import audit, auth, comms, events, inventory, master, tasks, users
from app.core import audit as _audit_listeners  # noqa: F401  (registers ORM audit hooks)
from app.core.config import get_settings
from app.core.db import SessionLocal
from app.core.deps import RequestContextMiddleware, authenticate_token
from app.core.errors import AppError
from app.core.ws import hub

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):  # type: ignore[no-untyped-def]
    yield


app = FastAPI(
    title="PlayOps API",
    version="0.1.0",
    description="Internal Operations Management System",
    lifespan=lifespan,
    docs_url="/api/docs" if settings.env != "production" else None,
    openapi_url="/api/openapi.json" if settings.env != "production" else None,
)
app.add_middleware(RequestContextMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition"],
)

API = "/api/v1"
for r in (auth.router, users.router, master.router, audit.router, tasks.router, comms.router, events.router, inventory.router):
    app.include_router(r, prefix=API)


@app.get("/api/health", tags=["system"])
def health() -> dict[str, str]:
    with SessionLocal() as db:
        db.execute(text("SELECT 1"))
    return {"status": "ok", "env": settings.env}


@app.websocket("/api/v1/ws")
async def websocket(ws: WebSocket, token: str = Query(...)) -> None:
    with SessionLocal() as db:
        try:
            user = authenticate_token(db, token)
        except AppError:
            await ws.close(code=4401)
            return
        user_id: uuid.UUID = user.id
    await hub.connect(user_id, ws)
    try:
        while True:
            await ws.receive_text()  # keepalive pings from client
    except WebSocketDisconnect:
        hub.disconnect(user_id, ws)
