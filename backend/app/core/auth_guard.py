"""PostgreSQL fixed-window public-auth throttling, shared across app workers."""

import hashlib
from datetime import timedelta

from fastapi import HTTPException, Request
from sqlalchemy import case, delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlmodel import Session, col

from app.core.config import settings
from app.models import AuthThrottle


def guard(session: Session, request: Request, action: str, identity: str) -> None:
    now = session.scalar(select(func.clock_timestamp()))
    assert now is not None
    address = request.client.host if request.client else "unknown"
    # Reserve the shared IP bucket first, so blocked random usernames cannot
    # create an unbounded set of account counters. Keep one lock order.
    limits = [
        (action + ":ip:" + address, settings.AUTH_IP_LIMIT),
        (
            action + ":account-ip:" + address + ":" + identity.strip().casefold(),
            settings.LOGIN_ACCOUNT_IP_LIMIT
            if action == "login"
            else settings.PUBLIC_ACCOUNT_IP_LIMIT,
        ),
    ]
    session.exec(
        delete(AuthThrottle).where(
            col(AuthThrottle.expires_at) < now - timedelta(days=1)
        )
    )
    for value, limit in limits:
        expired = col(AuthThrottle.expires_at) <= now
        base_query = insert(AuthThrottle).values(
            key=hashlib.sha256(value.encode()).hexdigest(),
            attempts=1,
            expires_at=now + timedelta(seconds=settings.AUTH_WINDOW_SECONDS),
        )
        query = base_query.on_conflict_do_update(
            index_elements=["key"],
            set_={
                "attempts": case(
                    (expired, 1),
                    else_=func.least(col(AuthThrottle.attempts) + 1, limit + 1),
                ),
                "expires_at": case(
                    (expired, now + timedelta(seconds=settings.AUTH_WINDOW_SECONDS)),
                    else_=col(AuthThrottle.expires_at),
                ),
            },
        ).returning(col(AuthThrottle.attempts), col(AuthThrottle.expires_at))
        count, until = session.execute(query).one()
        if count > limit:
            session.commit()
            retry_after = max(1, int((until - now).total_seconds()))
            raise HTTPException(
                429,
                "请求过于频繁，请稍后重试",
                headers={"Retry-After": str(retry_after)},
            )
    session.commit()


def login_succeeded(session: Session, request: Request, identity: str) -> None:
    address = request.client.host if request.client else "unknown"
    key = hashlib.sha256(
        ("login:account-ip:" + address + ":" + identity.strip().casefold()).encode()
    ).hexdigest()
    session.exec(delete(AuthThrottle).where(col(AuthThrottle.key) == key))
    session.commit()
