"""Diem vao cua API."""

import logging

from fastapi import FastAPI

from app.api import health
from app.core.config import settings

logging.basicConfig(level=settings.log_level)

app = FastAPI(
    title="Product Advisor Agent",
    description="Agent tu van san pham dien may - LangGraph + hybrid RAG",
    version="0.1.0",
)

app.include_router(health.router)


@app.get("/")
async def root() -> dict:
    return {"service": "product-advisor-agent", "env": settings.app_env, "docs": "/docs"}
