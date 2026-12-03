"""
FastAPI entry point for the Multi-Agent Campus Assessment System.
Includes Phase 1 Auth/RBAC APIs (/api/v1/*, /health, /ready) while preserving
existing legacy multi-agent assessment endpoints (/api/*).
"""

from pathlib import Path
from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session

from .core.config import get_settings
from .core.logging_config import setup_logging
from .database.session import check_db_connection, get_db
from .routes.assessment_routes import router as assessment_router
from .routes.campus_routes import router as campus_router
from .routes.v1_academic_routes import router as v1_academic_router
from .routes.v1_ai_routes import router as v1_ai_router
from .routes.v1_analytics_routes import router as v1_analytics_router
from .routes.v1_attempt_routes import router as v1_attempt_router
from .routes.v1_auth_routes import router as v1_auth_router
from .routes.v1_question_routes import router as v1_question_router

settings = get_settings()
logger = setup_logging()

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"

app = FastAPI(
    title=settings.app_name,
    description="Industry-ready Multi-Agent Campus Assessment System — Phase 1 Foundation, Auth & RBAC.",
    version="1.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", settings.csrf_header_name],
)

# Phase 1, Phase 2, Phase 3 & Phase 4 v1 routes
app.include_router(v1_auth_router)
app.include_router(v1_academic_router)
app.include_router(v1_question_router)
app.include_router(v1_attempt_router)
app.include_router(v1_ai_router)
app.include_router(v1_analytics_router)

# Preserved existing multi-agent routes
app.include_router(campus_router)
app.include_router(assessment_router)

if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="static")


@app.get("/")
def root():
    return RedirectResponse(url="/docs")


@app.get("/health", tags=["Health"])
def health():
    return {"status": "healthy", "service": settings.app_name, "version": "1.1.0"}


@app.get("/ready", tags=["Health"])
def ready(db: Session = Depends(get_db)):
    if not check_db_connection(db):
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Database unavailable.")
    return {"status": "ready", "database": "connected"}


@app.get("/api/health", tags=["Health"])
def api_health():
    return {"status": "healthy", "service": settings.app_name, "version": "1.1.0"}
