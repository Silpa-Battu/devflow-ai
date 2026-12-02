"""Entry point: creates the FastAPI app and plugs in each module's routes."""
from fastapi import FastAPI

from app.api import cicd, health, pulls, release, repositories, reviews, risk

app = FastAPI(title="DevFlow AI", version="0.8.0")
app.include_router(health.router)
app.include_router(repositories.router)
app.include_router(reviews.router)
app.include_router(pulls.router)
app.include_router(risk.router)
app.include_router(cicd.router)
app.include_router(release.router)


@app.get("/")
def root() -> dict:
    return {"name": "DevFlow AI", "docs": "/docs", "health": "/health"}
