import uuid
from typing import Any

from sqlmodel import Session, col, select

from app.demo_m2 import seed_m2
from app.modules.inventory.models import Warehouse
from app.modules.organization.models import Employee, EmployeeRole, Role


def seed_m3(session: Session) -> dict[str, Any]:
    accounts = seed_m2(session)
    employee = session.get(Employee, uuid.UUID(accounts["warehouse"]["employee_id"]))
    assert employee
    role = session.exec(
        select(Role).where(col(Role.name) == "测试-仓库数量业务")
    ).first()
    if not role:
        role = Role(
            name="测试-仓库数量业务",
            permissions=[
                "catalog.read",
                "inventory.read",
                "inventory.receipt",
                "inventory.issue",
                "inventory.adjust",
                "inventory.reverse",
            ],
            customer_scope="department",
        )
        session.add(role)
        session.flush()
    if not session.get(EmployeeRole, (employee.id, role.id)):
        session.add(EmployeeRole(employee_id=employee.id, role_id=role.id))
    for code, name, kind in (
        ("M3-RAW", "测试原材料仓", "raw"),
        ("M3-FG", "测试成品仓", "finished"),
    ):
        if not session.exec(
            select(Warehouse).where(col(Warehouse.code) == code)
        ).first():
            session.add(
                Warehouse(
                    code=code,
                    name=name,
                    warehouse_type=kind,
                    manager_id=employee.id,
                    department_id=employee.department_id,
                    notes="本地模拟测试数据",
                )
            )
    production_employee = session.get(
        Employee, uuid.UUID(accounts["production"]["employee_id"])
    )
    production_role = session.exec(
        select(Role).where(col(Role.name) == "测试-生产数量业务")
    ).first()
    if not production_role:
        production_role = Role(
            name="测试-生产数量业务",
            permissions=[
                "catalog.read",
                "production.read",
                "production.manage",
                "production.record",
            ],
            customer_scope="department",
        )
        session.add(production_role)
        session.flush()
    if not session.get(EmployeeRole, (production_employee.id, production_role.id)):
        session.add(
            EmployeeRole(employee_id=production_employee.id, role_id=production_role.id)
        )
    role.permissions = sorted(set(role.permissions) | {"production.read"})
    session.add(role)
    session.commit()
    return accounts
