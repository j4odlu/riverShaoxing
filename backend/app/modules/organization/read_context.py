"""Per-request read-only reuse of role lookups; never enabled by mutation handlers."""

from collections.abc import Iterator
from contextlib import contextmanager

from sqlmodel import Session


@contextmanager
def read_context(session: Session) -> Iterator[None]:
    old = session.info.get("business_read_context")
    if old is None:
        session.info["business_read_context"] = {"employees": {}, "roles": {}}
    try:
        yield
    finally:
        if old is None:
            session.info.pop("business_read_context", None)
