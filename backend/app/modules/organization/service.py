import uuid

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, delete, select

from app.models import User
from app.modules.audit.service import record
from app.modules.organization.models import (
    Department,
    DepartmentInput,
    Employee,
    EmployeeInput,
    EmployeeRole,
    Position,
    Role,
    RoleInput,
)


def commit(session: Session) -> None:
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(409, "编号、名称或账号关联重复，或关联对象无效")


def save_department(
    session: Session,
    actor: User,
    data: DepartmentInput,
    object_id: uuid.UUID | None = None,
) -> Department:
    # Serialize hierarchy edits to prevent concurrent requests creating a cycle.
    session.exec(select(Department).with_for_update()).all()
    obj = (
        session.get(Department, object_id) if object_id else Department(name=data.name)
    )
    if not obj:
        raise HTTPException(404, "部门不存在")
    seen = {obj.id}
    parent_id = data.parent_id
    while parent_id:
        if parent_id in seen:
            raise HTTPException(422, "部门层级不能形成循环")
        seen.add(parent_id)
        parent = session.get(Department, parent_id)
        if not parent:
            raise HTTPException(422, "上级部门不存在")
        parent_id = parent.parent_id
    before = obj.model_dump(mode="json") if object_id else {}
    obj.sqlmodel_update(data.model_dump())
    session.add(obj)
    record(
        session,
        actor,
        "department.save",
        "department",
        obj.id,
        obj.name,
        before,
        obj.model_dump(mode="json"),
    )
    commit(session)
    session.refresh(obj)
    return obj


def save_role(
    session: Session, actor: User, data: RoleInput, object_id: uuid.UUID | None = None
) -> Role:
    obj = session.get(Role, object_id) if object_id else Role(name=data.name)
    if not obj:
        raise HTTPException(404, "角色不存在")
    before = obj.model_dump(mode="json") if object_id else {}
    obj.sqlmodel_update(data.model_dump())
    session.add(obj)
    record(
        session,
        actor,
        "role.permissions.save",
        "role",
        obj.id,
        obj.name,
        before,
        obj.model_dump(mode="json"),
    )
    commit(session)
    session.refresh(obj)
    return obj


def save_employee(
    session: Session,
    actor: User,
    data: EmployeeInput,
    object_id: uuid.UUID | None = None,
) -> Employee:
    obj = (
        session.exec(
            select(Employee).where(col(Employee.id) == object_id).with_for_update()
        ).first()
        if object_id
        else Employee(name=data.name, department_id=data.department_id)
    )
    if not obj:
        raise HTTPException(404, "员工不存在")
    if not session.get(Department, data.department_id):
        raise HTTPException(422, "部门不存在")
    if data.position_id and not session.get(Position, data.position_id):
        raise HTTPException(422, "岗位不存在")
    if data.user_id and not session.get(User, data.user_id):
        raise HTTPException(422, "登录账号不存在")
    for role_id in data.role_ids:
        if not session.get(Role, role_id):
            raise HTTPException(422, "角色不存在")
    if data.user_id == actor.id and not data.is_active:
        raise HTTPException(422, "不能停用自己的员工档案")
    before = obj.model_dump(mode="json") if object_id else {}
    before["role_ids"] = [
        str(r)
        for r in session.exec(
            select(col(EmployeeRole.role_id)).where(
                col(EmployeeRole.employee_id) == obj.id
            )
        ).all()
    ]
    obj.sqlmodel_update(data.model_dump(exclude={"role_ids"}))
    session.add(obj)
    try:
        session.flush()
    except IntegrityError:
        session.rollback()
        raise HTTPException(409, "登录账号已关联其他员工")
    session.exec(delete(EmployeeRole).where(col(EmployeeRole.employee_id) == obj.id))
    for role_id in set(data.role_ids):
        session.add(EmployeeRole(employee_id=obj.id, role_id=role_id))
    after = data.model_dump(mode="json")
    record(
        session,
        actor,
        "employee.save" if data.is_active else "employee.disable",
        "employee",
        obj.id,
        obj.name,
        before,
        after,
    )
    commit(session)
    session.refresh(obj)
    return obj
