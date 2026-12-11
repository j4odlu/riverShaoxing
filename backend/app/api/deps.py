import uuid
from collections.abc import Generator
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jwt.exceptions import InvalidTokenError
from pydantic import ValidationError
from sqlmodel import Session

from app.core import security
from app.core.config import settings
from app.core.db import engine
from app.models import TokenPayload, User

reusable_oauth2 = OAuth2PasswordBearer(
    tokenUrl=f"{settings.API_V1_STR}/login/access-token"
)


def get_db() -> Generator[Session]:
    with Session(engine) as session:
        yield session


SessionDep = Annotated[Session, Depends(get_db)]
TokenDep = Annotated[str, Depends(reusable_oauth2)]


def get_current_user(session: SessionDep, token: TokenDep) -> User:
    try:
        payload = jwt.decode(
            token, settings.SECRET_KEY, algorithms=[security.ALGORITHM]
        )
        token_data = TokenPayload(**payload)
        subject = uuid.UUID(str(token_data.sub))
        if payload.get("purpose", "access") != "access":
            raise ValueError("wrong token purpose")
    except InvalidTokenError, ValidationError, ValueError:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Could not validate credentials",
        )
    user = session.get(User, subject)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if payload.get("ver", 0) != user.auth_version:
        raise HTTPException(status_code=403, detail="登录凭据已失效，请重新登录")
    if not user.is_active:
        raise HTTPException(status_code=400, detail="Inactive user")
    from sqlmodel import select

    from app.modules.organization.models import Employee

    employee = session.exec(select(Employee).where(Employee.user_id == user.id)).first()
    if employee and not employee.is_active:
        raise HTTPException(status_code=403, detail="员工已停用")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def get_current_active_superuser(current_user: CurrentUser) -> User:
    if not current_user.is_superuser:
        raise HTTPException(
            status_code=403, detail="The user doesn't have enough privileges"
        )
    return current_user
