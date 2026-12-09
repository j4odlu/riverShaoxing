"""Explicit local-only demonstration fixtures. Never imported by application startup."""

import secrets

from sqlmodel import Session, select

from app import crud
from app.core.config import settings
from app.models import User, UserCreate
from app.modules.customers.models import Customer, CustomerInput
from app.modules.customers.service import save
from app.modules.organization.models import (
    Department,
    Employee,
    EmployeeRole,
    Position,
    Role,
)

DEPARTMENTS = [
    "销售部",
    "生产部",
    "仓库",
    "财务部",
    "技术服务部",
    "实验室",
    "宣传部",
    "人事部",
    "行政部",
    "总经办",
]


def validate_demo_environment() -> None:
    if (
        settings.FASTAPI_ENV != "development"
        or settings.DATABASE_URL.hosts()[0]["host"] != "127.0.0.1"
        or settings.DATABASE_URL.hosts()[0]["port"] != 55439
        or settings.DATABASE_URL.path not in ("/river_dev", "/river_test")
    ):
        raise RuntimeError(
            "Demo data is restricted to the local river_dev/river_test databases"
        )


def seed_demo(session: Session) -> dict:
    validate_demo_environment()
    departments = {}
    for name in DEPARTMENTS:
        obj = session.exec(select(Department).where(Department.name == name)).first()
        if not obj:
            obj = Department(name=name)
            session.add(obj)
        departments[name] = obj
    position = session.exec(select(Position).where(Position.name == "测试岗位")).first()
    if not position:
        position = Position(name="测试岗位")
        session.add(position)
    configs = {
        "销售人员": (["customers.read", "customers.create", "customers.update"], "own"),
        "销售经理": (
            [
                "customers.read",
                "customers.create",
                "customers.update",
                "customers.assign",
            ],
            "department",
        ),
        "技术服务": (["customers.read"], "own"),
        "总经办": (["customers.read", "audit.read"], "all"),
        "无客户权限": ([], "granted"),
    }
    roles = {}
    for name, (permissions, scope) in configs.items():
        obj = session.exec(select(Role).where(Role.name == f"测试-{name}")).first()
        if not obj:
            obj = Role(
                name=f"测试-{name}", permissions=permissions, customer_scope=scope
            )
            session.add(obj)
        roles[name] = obj
    session.commit()
    specs = [
        ("admin", "系统管理员", "总经办", None),
        ("office", "总经办人员", "总经办", "总经办"),
        ("manager", "销售经理", "销售部", "销售经理"),
        ("sales_a", "销售人员A", "销售部", "销售人员"),
        ("sales_b", "销售人员B", "销售部", "销售人员"),
        ("tech_a", "技术服务人员A", "技术服务部", "技术服务"),
        ("tech_b", "技术服务人员B", "技术服务部", "技术服务"),
        ("warehouse", "仓库人员", "仓库", "无客户权限"),
        ("lab", "实验室人员", "实验室", "无客户权限"),
        ("finance", "财务人员", "财务部", "无客户权限"),
    ]
    accounts, employees = {}, {}
    for key, name, department, role in specs:
        email = (
            str(settings.FIRST_SUPERUSER)
            if key == "admin"
            else f"{key}@demo.example.com"
        )
        user = crud.get_user_by_email(session=session, email=email)
        password = (
            settings.FIRST_SUPERUSER_PASSWORD
            if key == "admin"
            else secrets.token_urlsafe(24)
        )
        created = user is None
        if not user:
            user = crud.create_user(
                session=session,
                user_create=UserCreate(
                    email=email, full_name=f"测试-{name}", password=password
                ),
            )
        employee = session.exec(
            select(Employee).where(Employee.user_id == user.id)
        ).first()
        if not employee:
            employee = Employee(
                name=f"测试-{name}",
                user_id=user.id,
                department_id=departments[department].id,
                position_id=position.id,
            )
            session.add(employee)
            session.flush()
            if role:
                session.add(
                    EmployeeRole(employee_id=employee.id, role_id=roles[role].id)
                )
        employees[key] = employee
        accounts[key] = {
            "email": email,
            "password": password if created or key == "admin" else None,
            "employee_id": str(employee.id),
            "name": f"测试-{name}",
        }
    session.commit()
    admin = session.exec(
        select(User).where(User.email == settings.FIRST_SUPERUSER)
    ).one()
    for suffix in ("A", "B"):
        for number in (1, 2):
            code = f"DEMO-{suffix}-{number}"
            if not session.exec(select(Customer).where(Customer.code == code)).first():
                save(
                    session,
                    admin,
                    CustomerInput(
                        code=code,
                        name=f"测试客户{suffix}{number}",
                        category="测试客户",
                        contact_name="测试联系人",
                        phone="000-00000000",
                        address="仅供本地测试",
                        sales_employee_id=employees[f"sales_{suffix.lower()}"].id,
                        technical_employee_id=employees[f"tech_{suffix.lower()}"].id,
                        notes="模拟数据，不代表真实客户",
                    ),
                )
    return accounts
