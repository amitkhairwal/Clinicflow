import logging

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AuditEntry, User

log = logging.getLogger("clinicflow.audit")


async def record(
    session: AsyncSession,
    request: Request,
    user: User | None,
    action: str,
    resource: str,
    resource_id: str | None = None,
    outcome: str = "ok",
) -> None:
    """Writes one audit row and commits it now, so a failed request still leaves its trace."""
    session.add(
        AuditEntry(
            user_id=user.id if user else None,
            action=action,
            resource=resource,
            resource_id=resource_id,
            outcome=outcome,
            ip=request.client.host if request.client else None,
        )
    )
    await session.commit()
    # Ids only, same as the audit row. A name or phone number never goes in a log line.
    log.info(
        "audit user=%s action=%s resource=%s id=%s outcome=%s",
        user.id if user else None,
        action,
        resource,
        resource_id,
        outcome,
    )
