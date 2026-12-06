from fastapi import FastAPI

from app.config import settings
from app.database import database_status
from app.routes.auth import router as auth_router
from app.routes.dashboard import router as dashboard_router
from app.routes.leads import router as leads_router
from app.routes.public import router as public_router

app = FastAPI(title=settings.app_name, version="0.1.0")

app.include_router(auth_router)
app.include_router(public_router)
app.include_router(leads_router)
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
