"""Entry point: creates the FastAPI app and plugs in each module's routes."""
from fastapi import FastAPI

from app.api import health, repositories

app = FastAPI(title="DevFlow AI", version="0.2.0")
app.include_router(health.router)
app.include_router(repositories.router)


@app.get("/")
def root() -> dict:
    return {"name": "DevFlow AI", "docs": "/docs", "health": "/health"}
