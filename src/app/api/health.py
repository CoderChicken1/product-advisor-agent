"""Health check: bao gom ca ket noi DB va trang thai pgvector."""

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session

router = APIRouter(tags=["system"])


@router.get("/health")
async def health(session: AsyncSession = Depends(get_session)) -> dict:
    checks: dict[str, object] = {}
    try:
        await session.execute(text("SELECT 1"))
        checks["postgres"] = "ok"
    except Exception as exc:  # noqa: BLE001 - health check bao cao moi loi
        checks["postgres"] = f"error: {type(exc).__name__}"

    try:
        row = await session.execute(
            text("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
        )
        version = row.scalar_one_or_none()
        checks["pgvector"] = version or "missing"
    except Exception as exc:  # noqa: BLE001
        checks["pgvector"] = f"error: {type(exc).__name__}"

    try:
        row = await session.execute(text("SELECT count(*) FROM products"))
        checks["products"] = row.scalar_one()
        row = await session.execute(text("SELECT count(*) FROM chunks"))
        checks["chunks"] = row.scalar_one()
    except Exception:  # noqa: BLE001 - bang chua ton tai o giai doan dau
        checks["products"] = checks["chunks"] = "table missing"

    ok = checks.get("postgres") == "ok" and checks.get("pgvector") not in (None, "missing")
    return {"status": "ok" if ok else "degraded", "checks": checks}
