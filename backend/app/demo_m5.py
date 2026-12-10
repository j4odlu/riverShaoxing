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
    session.commit()
    return accounts
