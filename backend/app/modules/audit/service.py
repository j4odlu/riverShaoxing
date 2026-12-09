import uuid
from typing import Any

from sqlmodel import Session

from app.models import User
from app.modules.audit.models import AuditLog


def record(
    session: Session,
    actor: User,
    action: str,
    kind: str,
    object_id: uuid.UUID,
    code: str,
    before: dict[str, Any],
    after: dict[str, Any],
    context: dict[str, Any] | None = None,
) -> None:
    # Callers pass only explicit business schemas, never authentication payloads.
    changes = {
        k: {"before": before.get(k), "after": v}
        for k, v in after.items()
        if before.get(k) != v
    }
    if context:
        changes["_context"] = context
    session.add(
        AuditLog(
            actor_id=actor.id,
            action=action,
            object_type=kind,
            object_id=object_id,
            object_code=code,
            changes=changes,
        )
    )
