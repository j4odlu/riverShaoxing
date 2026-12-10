import uuid
from typing import Any

from sqlmodel import Session, col, select

from app.demo_m3 import seed_m3
from app.modules.organization.models import Employee, EmployeeRole, Role


def seed_m4(session: Session) -> dict[str, Any]:
    accounts = seed_m3(session)
    employee = session.get(Employee, uuid.UUID(accounts["warehouse"]["employee_id"]))
    assert employee
    role = session.exec(select(Role).where(col(Role.name) == "测试-M4仓库履约")).first()
    if not role:
        role = Role(
            name="测试-M4仓库履约",
            permissions=[
                "shipments.read",
                "shipments.create",
                "shipments.confirm",
                "shipments.reverse",
            ],
            customer_scope="department",
        )
        session.add(role)
        session.flush()
    if not session.get(EmployeeRole, (employee.id, role.id)):
        session.add(EmployeeRole(employee_id=employee.id, role_id=role.id))
    role.permissions = sorted(
        set(role.permissions) | {"dispatch.read", "dispatch.ready", "logistics.manage"}
    )
    session.add(role)
    for key in ("sales_a", "sales_b", "manager", "office"):
        emp = session.get(Employee, uuid.UUID(accounts[key]["employee_id"]))
        assert emp
        for r in session.exec(
            select(Role)
            .join(EmployeeRole, col(EmployeeRole.role_id) == col(Role.id))
            .where(col(EmployeeRole.employee_id) == emp.id)
        ).all():
            if "orders.read" in r.permissions:
                r.permissions = sorted(
                    set(r.permissions) | {"shipments.read", "dispatch.read"}
                )
                session.add(r)
    finance_employee = session.get(
        Employee, uuid.UUID(accounts["finance"]["employee_id"])
    )
    assert finance_employee
    finance_role = session.exec(
        select(Role).where(col(Role.name) == "测试-M4业务财务")
    ).first()
    if not finance_role:
        finance_role = Role(
            name="测试-M4业务财务",
            permissions=[
                "finance.read",
                "finance.confirm",
                "finance.payment",
                "finance.export",
                "expenses.read",
                "expenses.create",
                "expenses.confirm",
            ],
            customer_scope="all",
        )
        session.add(finance_role)
        session.flush()
    if not session.get(EmployeeRole, (finance_employee.id, finance_role.id)):
        session.add(
            EmployeeRole(employee_id=finance_employee.id, role_id=finance_role.id)
        )
    session.commit()
    return accounts
