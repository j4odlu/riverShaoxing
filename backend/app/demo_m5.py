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
        for service_role in session.exec(
            select(Role)
            .join(EmployeeRole, col(EmployeeRole.role_id) == col(Role.id))
            .where(col(EmployeeRole.employee_id) == employee_id)
        ).all():
            # Never widen other roles merely because a technician holds them.
            expected_names = (
                {"测试-技术服务", "测试-技术服务人员"}
                if key.startswith("tech_")
                else {"测试-销售人员"}
                if key.startswith("sales_")
                else {"测试-销售经理"}
                if key == "manager"
                else {"测试-总经办"}
            )
            if service_role.name in expected_names:
                service_role.permissions = sorted(set(service_role.permissions) | set(permissions))
                session.add(service_role)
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
    import secrets

    from app import crud
    from app.models import UserCreate
    from app.modules.organization.models import Department

    lab_department = session.exec(
        select(Department).where(col(Department.name) == "实验室")
    ).one()
    email = "lab_manager@demo.example.com"
    user = crud.get_user_by_email(session=session, email=email)
    password = None
    if not user:
        password = secrets.token_urlsafe(24)
        user = crud.create_user(
            session=session,
            user_create=UserCreate(
                email=email, password=password, full_name="测试-实验室负责人"
            ),
        )
    employee = session.exec(
        select(Employee).where(col(Employee.user_id) == user.id)
    ).first()
    if not employee:
        employee = Employee(
            name="测试-实验室负责人", department_id=lab_department.id, user_id=user.id
        )
        session.add(employee)
        session.flush()
    accounts["lab_manager"] = {
        "email": email,
        "password": password,
        "employee_id": str(employee.id),
    }
    for key in (
        "tech_a",
        "tech_b",
        "sales_a",
        "sales_b",
        "manager",
        "lab",
        "lab_manager",
    ):
        permissions = ["lab.read"]
        if key.startswith("tech_"):
            permissions += ["lab.create", "lab.update", "lab.submit", "lab.cancel"]
        if key in ("lab", "lab_manager"):
            permissions += ["lab.work", "lab.report"]
        if key == "lab_manager":
            permissions += [
                "lab.receive",
                "lab.assign",
                "lab.cancel",
                "lab.confirm",
                "lab.publish",
            ]
        role_name = "测试-M5实验-" + key
        role = session.exec(select(Role).where(col(Role.name) == role_name)).first()
        if not role:
            role = Role(
                name=role_name,
                permissions=permissions,
                customer_scope="department" if key == "lab_manager" else "own",
            )
            session.add(role)
            session.flush()
        eid = uuid.UUID(accounts[key]["employee_id"])
        if not session.get(EmployeeRole, (eid, role.id)):
            session.add(EmployeeRole(employee_id=eid, role_id=role.id))
    routing = session.get(ServiceRouting, 1)
    if routing and not routing.lab_department_id:
        routing.lab_department_id = lab_department.id
        session.add(routing)
    session.commit()
    return accounts
