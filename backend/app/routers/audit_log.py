from fastapi import APIRouter, Depends, Query
from sqlalchemy import select

from app.db import SessionDep
from app.deps import require
from app.models import AuditEntry, User
from app.schemas import AuditOut

router = APIRouter(prefix="/audit", tags=["audit"])


@router.get("")
async def list_audit(
    session: SessionDep,
    limit: int = Query(100, ge=1, le=500),
    outcome: str | None = None,
    _: User = Depends(require("admin")),  # noqa: B008
) -> list[AuditOut]:
    query = select(AuditEntry).order_by(AuditEntry.id.desc()).limit(limit)
    if outcome:
        query = query.where(AuditEntry.outcome == outcome)
    rows = await session.scalars(query)
    return [AuditOut.model_validate(r, from_attributes=True) for r in rows]
