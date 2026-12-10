import secrets
import uuid
from typing import Any

from sqlmodel import Session, col, select

from app import crud
from app.demo_m5 import seed_m5
from app.models import UserCreate
from app.modules.matters.models import MatterRouting
from app.modules.organization.models import Department, Employee, EmployeeRole, Role


def seed_m6(session: Session) -> dict[str, Any]:
    accounts = seed_m5(session)
    for key, name, department_name in (
        ("admin_staff", "行政人员", "行政部"),
        ("publicity", "宣传人员", "宣传部"),
        ("hr", "人事人员", "人事部"),
    ):
        department = session.exec(
            select(Department).where(col(Department.name) == department_name)
        ).one()
        email = f"{key}@demo.example.com"
        user = crud.get_user_by_email(session=session, email=email)
        password = None
        if not user:
            password = secrets.token_urlsafe(24)
            user = crud.create_user(
                session=session,
                user_create=UserCreate(
                    email=email, password=password, full_name="测试-" + name
                ),
            )
        employee = session.exec(
            select(Employee).where(col(Employee.user_id) == user.id)
        ).first()
        if not employee:
            employee = Employee(
                name="测试-" + name, user_id=user.id, department_id=department.id
            )
            session.add(employee)
            session.flush()
        accounts[key] = {
            "email": email,
            "password": password,
            "employee_id": str(employee.id),
        }
    for key, account in accounts.items():
        eid = uuid.UUID(account["employee_id"])
        configs = [
            (
                "测试-M6员工事项",
                ["matters.read", "matters.create", "matters.update", "matters.submit"],
                "own",
            )
        ]
        if key in ("admin_staff", "publicity", "office"):
            configs.extend(
                [
                    (
                        "测试-M6部门事项接收",
                        ["matters.read", "matters.receive", "matters.assign"],
                        "department",
                    ),
                    ("测试-M6事项受派处理", ["matters.work"], "own"),
                ]
            )
        for name, permissions, scope in configs:
            role = session.exec(select(Role).where(col(Role.name) == name)).first()
            if not role:
                role = Role(name=name, permissions=permissions, customer_scope=scope)
                session.add(role)
                session.flush()
            # This explicit local fixture owns these named test roles. Repair an
            # earlier seed that widened a shared role; never touch arbitrary roles.
            role.permissions, role.customer_scope = permissions, scope
            session.add(role)
            if not session.get(EmployeeRole, (eid, role.id)):
                session.add(EmployeeRole(employee_id=eid, role_id=role.id))
    for kind, key in (
        ("administrative", "admin_staff"),
        ("publicity", "publicity"),
        ("supervision", "office"),
    ):
        if not session.get(MatterRouting, kind):
            person = session.get(Employee, uuid.UUID(accounts[key]["employee_id"]))
            assert person
            session.add(MatterRouting(kind=kind, department_id=person.department_id))
    role = session.exec(
        select(Role).where(col(Role.name) == "测试-M6人员基础管理")
    ).first()
    if not role:
        role = Role(
            name="测试-M6人员基础管理",
            permissions=["people.read", "people.manage"],
            customer_scope="all",
        )
        session.add(role)
        session.flush()
    eid = uuid.UUID(accounts["hr"]["employee_id"])
    if not session.get(EmployeeRole, (eid, role.id)):
        session.add(EmployeeRole(employee_id=eid, role_id=role.id))
    session.commit()
    return accounts
