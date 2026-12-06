"""Entry point: creates the FastAPI app and plugs in each module's routes."""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.api import assistant, cicd, health, pulls, release, repositories, reviews, risk

app = FastAPI(title="DevFlow AI", version="1.0.0")

# Only the local dashboard may call the API from a browser.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in get_settings().cors_origins.split(",") if o.strip()],
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)
app.include_router(health.router)
app.include_router(repositories.router)
app.include_router(reviews.router)
app.include_router(pulls.router)
app.include_router(risk.router)
app.include_router(cicd.router)
app.include_router(release.router)
app.include_router(assistant.router)


@app.get("/")
def root() -> dict:
    return {"name": "DevFlow AI", "docs": "/docs", "health": "/health"}
