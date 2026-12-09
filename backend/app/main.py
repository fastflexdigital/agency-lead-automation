from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.database import database_status
from app.routes.ai_replies import router as ai_replies_router
from app.routes.ai_suggestions import router as ai_suggestions_router
from app.routes.auth import router as auth_router
from app.routes.dashboard import router as dashboard_router
from app.routes.followups import router as followups_router
from app.routes.leads import router as leads_router
from app.routes.public import router as public_router
from app.routes.webhooks import router as webhooks_router
from app.services.dispatcher import start_dispatcher_thread


@asynccontextmanager
async def lifespan(_app: FastAPI):
    thread = None
    stop_event = None
    if settings.dispatch_enabled:
        thread, stop_event = start_dispatcher_thread()
    try:
        yield
    finally:
        if stop_event is not None:
            stop_event.set()
        if thread is not None:
            thread.join(timeout=5)


app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(public_router)
app.include_router(webhooks_router)
app.include_router(leads_router)
app.include_router(ai_suggestions_router)
app.include_router(ai_replies_router)
app.include_router(followups_router)
app.include_router(dashboard_router)


@app.get("/")
def root() -> dict:
    return {
        "app": settings.app_name,
        "status": "ok",
        "docs": "/docs",
    }


@app.get("/api/health")
def health() -> dict:
    return {
        "status": "ok",
        "environment": settings.environment,
        "database": database_status(),
    }
