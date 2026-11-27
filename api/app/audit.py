from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.authz import Principal
from app.models import AuditLog


def audit(
    db: AsyncSession,
    principal: Principal,
    action: str,
    entity_type: str,
    entity_id: str,
    details: dict[str, Any] | None = None,
) -> None:
    """Add an audit row to the current transaction.

    `details` must never contain personal data (names, emails, transcripts): ids and
    status values only.
    """
    db.add(
        AuditLog(
            actor_user_id=principal.user_id,
            actor_role=principal.role,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            details=details or {},
        )
    )
