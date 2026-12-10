"""A limited view of the existing Employee registry; no parallel HR records."""

import uuid
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import false, func, or_, true
from sqlmodel import col, select

from app.api.deps import CurrentUser, SessionDep
from app.models import User
from app.modules.input import BusinessInput
from app.modules.organization.models import (
    Department,
    Employee,
    EmployeeInput,
    EmployeeRole,
    Position,
)
from app.modules.organization.policy import employee_for, require, roles_for
from app.modules.organization.read_context import read_context
from app.modules.organization.service import save_employee

router = APIRouter(prefix="/personnel", tags=["personnel"])


class PersonInput(BusinessInput):
    name: str = Field(min_length=1, max_length=100)
    department_id: uuid.UUID
    position_id: uuid.UUID | None = None
    is_active: bool = True


class PersonView(PersonInput):
    id: uuid.UUID
    department_name: str
    position_name: str


class PersonnelPage(BaseModel):
    data: list[PersonView]
    count: int
    departments: list[Department]
    positions: list[Position]


def person_scope(session: SessionDep, user: CurrentUser, permission: str) -> Any:
    if user.is_superuser:
        return true()
    employee = employee_for(session, user)
    if not employee:
        return false()
    scopes = {
        r.customer_scope
        for r in roles_for(session, user)
        if permission in r.permissions
    }
    if "all" in scopes:
        return true()
    return or_(
        false(),
        col(Employee.id) == employee.id if "own" in scopes else false(),
        col(Employee.department_id) == employee.department_id
        if "department" in scopes
        else false(),
    )


def view(
    person: Employee, departments: dict[uuid.UUID, str], positions: dict[uuid.UUID, str]
) -> PersonView:
    return PersonView(
        id=person.id,
        name=person.name,
        department_id=person.department_id,
        position_id=person.position_id,
        is_active=person.is_active,
        department_name=departments.get(person.department_id, ""),
        position_name=positions.get(person.position_id, "")
        if person.position_id
        else "",
    )


@router.get("/", response_model=PersonnelPage)
def records(
    session: SessionDep,
    user: CurrentUser,
    search: str = Query("", max_length=100),
    department_id: uuid.UUID | None = None,
    is_active: bool | None = None,
    offset: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
) -> PersonnelPage:
    require(session, user, "people.read")
    with read_context(session):
        clauses = [person_scope(session, user, "people.read")]
        if search:
            clauses.append(
                col(Employee.name).ilike(
                    "%" + search.replace("%", "\\%").replace("_", "\\_") + "%"
                )
            )
        if department_id:
            clauses.append(col(Employee.department_id) == department_id)
        if is_active is not None:
            clauses.append(col(Employee.is_active).is_(is_active))
        count = session.exec(
            select(func.count()).select_from(Employee).where(*clauses)
        ).one()
        employees = session.exec(
            select(Employee)
            .where(*clauses)
            .order_by(col(Employee.name), col(Employee.id))
            .offset(offset)
            .limit(limit)
        ).all()
        departments = list(session.exec(select(Department)).all())
        positions = list(session.exec(select(Position)).all())
        return PersonnelPage(
            data=[
                view(
                    e,
                    {d.id: d.name for d in departments},
                    {p.id: p.name for p in positions},
                )
                for e in employees
            ],
            count=count,
            departments=departments,
            positions=positions,
        )


def save(
    session: SessionDep,
    user: CurrentUser,
    data: PersonInput,
    object_id: uuid.UUID | None = None,
) -> PersonView:
    require(session, user, "people.read")
    require(session, user, "people.manage")
    person = (
        session.exec(
            select(Employee)
            .where(
                col(Employee.id) == object_id,
                person_scope(session, user, "people.read"),
                person_scope(session, user, "people.manage"),
            )
            .with_for_update()
        ).first()
        if object_id
        else None
    )
    if object_id and not person:
        raise HTTPException(404, "人员不存在或无管理范围")
    actor = employee_for(session, user)
    scopes = {
        r.customer_scope
        for r in roles_for(session, user)
        if "people.manage" in r.permissions
    }
    if not user.is_superuser and not (
        "all" in scopes
        or (
            "department" in scopes
            and actor
            and data.department_id == actor.department_id
        )
        or (
            person
            and person.id == (actor.id if actor else None)
            and data.department_id == person.department_id
        )
    ):
        raise HTTPException(403, "人员所属部门超出管理范围")
    account = session.get(User, person.user_id) if person and person.user_id else None
    if not user.is_superuser and account and account.is_superuser:
        raise HTTPException(403, "管理员账号关联员工须由系统管理员维护")
    role_ids = (
        list(
            session.exec(
                select(col(EmployeeRole.role_id)).where(
                    col(EmployeeRole.employee_id) == person.id
                )
            ).all()
        )
        if person
        else []
    )
    employee_input = EmployeeInput(
        **data.model_dump(),
        user_id=person.user_id if person else None,
        role_ids=role_ids,
    )
    # Validate through and reuse the existing Employee write/audit path.
    saved = save_employee(session, user, employee_input, object_id)
    department = session.get(Department, saved.department_id)
    position = session.get(Position, saved.position_id) if saved.position_id else None
    return view(
        saved,
        {saved.department_id: department.name if department else ""},
        {saved.position_id: position.name} if saved.position_id and position else {},
    )


@router.post("/", response_model=PersonView)
def create_person(
    data: PersonInput, session: SessionDep, user: CurrentUser
) -> PersonView:
    return save(session, user, data)


@router.put("/{object_id}", response_model=PersonView)
def update_person(
    object_id: uuid.UUID, data: PersonInput, session: SessionDep, user: CurrentUser
) -> PersonView:
    return save(session, user, data, object_id)
