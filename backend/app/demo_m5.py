import uuid
from typing import Any

from sqlmodel import Session, col, select

from app.demo_m4 import seed_m4
from app.modules.organization.models import EmployeeRole, Role


def seed_m5(session: Session) -> dict[str, Any]:
    accounts = seed_m4(session)
    for key, permissions in {
        "tech_a": [
            "catalog.read",
            "services.read",
            "services.create",
            "services.update",
            "services.submit",
            "services.supplement",
        ],
        "tech_b": [
            "catalog.read",
            "services.read",
            "services.create",
            "services.update",
            "services.submit",
            "services.supplement",
        ],
        "sales_a": ["services.read"],
        "sales_b": ["services.read"],
        "manager": ["services.read"],
        "office": ["services.read"],
    }.items():
        employee_id = uuid.UUID(accounts[key]["employee_id"])
        for role in session.exec(
            select(Role)
            .join(EmployeeRole, col(EmployeeRole.role_id) == col(Role.id))
            .where(col(EmployeeRole.employee_id) == employee_id)
        ).all():
            if role.name in (
                "测试-技术服务",
                "测试-技术服务人员",
                "测试-销售人员",
                "测试-销售经理",
                "测试-总经办",
            ) or key.startswith("tech_"):
                role.permissions = sorted(set(role.permissions) | set(permissions))
                session.add(role)
    # Specific demo roles; shared M1 "no customer access" role is never widened.
    from app.modules.feedback.models import ServiceRouting
    from app.modules.organization.models import Employee

    for key in (
        "tech_a",
        "tech_b",
        "office",
        "warehouse",
        "production",
        "lab",
        "sales_a",
        "sales_b",
        "manager",
    ):
        permissions = ["feedback.read"]
        if key.startswith("tech_"):
            permissions += [
                "feedback.create",
                "feedback.update",
                "feedback.submit",
                "feedback.work",
            ]
        if key in ("warehouse", "production", "lab"):
            permissions += ["feedback.work"]
        if key == "office":
            permissions += ["feedback.receive", "feedback.assign", "feedback.close"]
        role_name = "测试-M5反馈-" + key
        role = session.exec(select(Role).where(col(Role.name) == role_name)).first()
        if not role:
            role = Role(
                name=role_name,
                permissions=permissions,
                customer_scope="department" if key == "office" else "own",
            )
            session.add(role)
            session.flush()
        employee_id = uuid.UUID(accounts[key]["employee_id"])
        if not session.get(EmployeeRole, (employee_id, role.id)):
            session.add(EmployeeRole(employee_id=employee_id, role_id=role.id))
    if not session.get(ServiceRouting, 1):
        office = session.get(Employee, uuid.UUID(accounts["office"]["employee_id"]))
        assert office
        session.add(ServiceRouting(office_department_id=office.department_id))
    session.commit()
    return accounts
