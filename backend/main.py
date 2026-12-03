"""
FastAPI entry point for the Multi-Agent Campus Assessment System.
"""

from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from .routes.assessment_routes import router as assessment_router
from .routes.campus_routes import router as campus_router

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"

app = FastAPI(
    title="Multi-Agent Campus Assessment System API",
    description="AI-powered multi-agent university campus quality evaluation platform.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(campus_router)
app.include_router(assessment_router)

if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="static")


@app.get("/")
def root():
    return RedirectResponse(url="/static/dashboard.html")


@app.get("/api/health")
def health():
    return {"status": "healthy", "service": "Multi-Agent Campus Assessment System", "version": "1.0.0"}
