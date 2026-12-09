import secrets
import uuid
from typing import Any

from sqlmodel import Session, col, select

from app import crud
from app.demo_data import seed_demo, validate_demo_environment
from app.models import UserCreate
from app.modules.catalog.models import CatalogItem, ItemCategory, UnitOfMeasure
from app.modules.organization.models import (
    Department,
    Employee,
    EmployeeRole,
    Position,
    Role,
)
from app.modules.sales.models import OrderRouting


def seed_m2(session: Session) -> dict[str, Any]:
    validate_demo_environment()
    accounts = seed_demo(session)
    for name, permissions in {
        "测试-销售人员": [
            "catalog.read",
            "orders.read",
            "orders.create",
            "orders.update",
            "orders.confirm",
            "orders.cancel",
            "orders.price",
        ],
        "测试-销售经理": [
            "catalog.read",
            "orders.read",
            "orders.create",
            "orders.update",
            "orders.confirm",
            "orders.cancel",
            "orders.price",
        ],
        "测试-总经办": ["catalog.read", "orders.read", "orders.price"],
    }.items():
        role = session.exec(select(Role).where(col(Role.name) == name)).one()
        role.permissions = sorted(set(role.permissions) | set(permissions))
        session.add(role)
    task_role = session.exec(
        select(Role).where(col(Role.name) == "测试-部门任务")
    ).first()
    if not task_role:
        task_role = Role(
            name="测试-部门任务",
            permissions=["tasks.read", "tasks.receive"],
            customer_scope="granted",
        )
        session.add(task_role)
        session.flush()
    production = session.exec(
        select(Department).where(col(Department.name) == "生产部")
    ).one()
    warehouse = session.exec(
        select(Department).where(col(Department.name) == "仓库")
    ).one()
    email = "production@demo.example.com"
    user = crud.get_user_by_email(session=session, email=email)
    password = secrets.token_urlsafe(24) if not user else None
    if not user:
        user = crud.create_user(
            session=session,
            user_create=UserCreate(
                email=email, full_name="测试-生产人员", password=password
            ),
        )
    employee = session.exec(
        select(Employee).where(col(Employee.user_id) == user.id)
    ).first()
    if not employee:
        position = session.exec(
            select(Position).where(col(Position.name) == "测试岗位")
        ).one()
        employee = Employee(
            name="测试-生产人员",
            user_id=user.id,
            department_id=production.id,
            position_id=position.id,
        )
        session.add(employee)
        session.flush()
    accounts["production"] = {
        "email": email,
        "password": password,
        "employee_id": str(employee.id),
        "name": "测试-生产人员",
    }
    for employee_id in (employee.id, uuid.UUID(accounts["warehouse"]["employee_id"])):
        if not session.get(EmployeeRole, (employee_id, task_role.id)):
            session.add(EmployeeRole(employee_id=employee_id, role_id=task_role.id))
    if not session.get(OrderRouting, 1):
        session.add(
            OrderRouting(
                production_department_id=production.id,
                warehouse_department_id=warehouse.id,
            )
        )
    categories, units = {}, {}
    for name in ("成品", "原材料", "半成品", "包装材料", "其他物料"):
        obj = session.exec(
            select(ItemCategory).where(col(ItemCategory.name) == name)
        ).first() or ItemCategory(name=name)
        session.add(obj)
        categories[name] = obj
    for name in ("件", "箱", "公斤", "吨", "升"):
        unit = session.exec(
            select(UnitOfMeasure).where(col(UnitOfMeasure.name) == name)
        ).first() or UnitOfMeasure(name=name)
        session.add(unit)
        units[name] = unit
    session.commit()
    admin_id = session.get(
        Employee, uuid.UUID(accounts["admin"]["employee_id"])
    ).user_id
    for code, name, category, unit_name, sellable in (
        ("DEMO-FG-1", "测试成品一", "成品", "件", True),
        ("DEMO-FG-2", "测试成品二", "成品", "箱", True),
        ("DEMO-RAW-1", "测试原材料", "原材料", "公斤", False),
    ):
        if not session.exec(
            select(CatalogItem).where(col(CatalogItem.code) == code)
        ).first():
            session.add(
                CatalogItem(
                    code=code,
                    name=name,
                    specification="测试规格",
                    category_id=categories[category].id,
                    unit_id=units[unit_name].id,
                    is_sellable=sellable,
                    is_production=True,
                    is_stocked=True,
                    notes="仅供本地测试",
                    created_by=admin_id,
                )
            )
    session.commit()
    return accounts
