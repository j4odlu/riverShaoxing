"""M1 acceptance tests against the project's isolated PostgreSQL database."""

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, delete, select

from app.core.config import settings
from app.demo_data import seed_demo
from app.models import User
from app.modules.audit.models import AuditLog
from app.modules.customers.models import Customer, CustomerAssignment, CustomerGrant
from app.modules.organization.models import (
    Department,
    Employee,
    EmployeeRole,
    Position,
    Role,
)

API = "/api/v1"


@pytest.fixture
def demo(db: Session, client: TestClient):
    assert settings.DATABASE_URL.path == "/river_test"
    for model in (
        CustomerGrant,
        CustomerAssignment,
        Customer,
        EmployeeRole,
        Employee,
        Role,
        Position,
        Department,
        AuditLog,
    ):
        db.exec(delete(model))
    for u in db.exec(select(User).where(User.email.like("%@demo.example.com"))).all():
        db.delete(u)
    db.commit()
    accounts = seed_demo(db)
    headers = {}
    for key, a in accounts.items():
        response = client.post(
            f"{API}/login/access-token",
            data={"username": a["email"], "password": a["password"]},
        )
        assert response.status_code == 200
        headers[key] = {"Authorization": f"Bearer {response.json()['access_token']}"}
    yield accounts, headers
    for model in (
        CustomerGrant,
        CustomerAssignment,
        Customer,
        EmployeeRole,
        Employee,
        Role,
        Position,
    ):
        db.exec(delete(model))
    # Departments may have hierarchy; null links before deleting all rows.
    for department in db.exec(select(Department)).all():
        department.parent_id = None
        db.add(department)
    db.commit()
    db.exec(delete(Department))
    db.exec(delete(AuditLog))
    db.commit()


def rows(client, h, **params):
    return client.get(f"{API}/customers/", headers=h, params=params)


def customer(client, h, code="DEMO-A-1"):
    return next(c for c in rows(client, h).json()["data"] if c["code"] == code)


def new_data(accounts, code=None):
    return {
        "code": code or f"T-{uuid.uuid4().hex[:8]}",
        "name": "测试新增客户",
        "category": "集成测试",
        "contact_name": "模拟联系人",
        "phone": "000000",
        "address": "测试地址",
        "sales_employee_id": accounts["sales_a"]["employee_id"],
        "technical_employee_id": accounts["tech_a"]["employee_id"],
        "notes": "虚构测试数据",
    }


def update_body(c, **changes):
    return {
        k: v
        for k, v in dict(c, **changes).items()
        if k not in {"id", "created_by", "created_at", "updated_at"}
    }


def test_admin_organization_accounts_employee_and_roles(client, demo):
    accounts, h = demo
    dep = client.post(
        f"{API}/enterprise/departments", headers=h["admin"], json={"name": "测试子部门"}
    )
    assert dep.status_code == 200
    pos = client.post(
        f"{API}/enterprise/positions", headers=h["admin"], json={"name": "测试新岗位"}
    ).json()
    role = client.post(
        f"{API}/enterprise/roles",
        headers=h["admin"],
        json={
            "name": "测试自定义角色",
            "permissions": ["customers.read"],
            "customer_scope": "granted",
        },
    ).json()
    account = client.post(
        f"{API}/enterprise/accounts",
        headers=h["admin"],
        json={
            "email": "new_employee@demo.example.com",
            "password": "Only-for-this-integration-123",
        },
    )
    assert account.status_code == 200 and "hashed_password" not in account.json()
    data = {
        "name": "测试新员工",
        "department_id": dep.json()["id"],
        "position_id": pos["id"],
        "user_id": account.json()["id"],
        "role_ids": [role["id"]],
    }
    employee = client.post(f"{API}/enterprise/employees", headers=h["admin"], json=data)
    assert employee.status_code == 200
    org = client.get(f"{API}/enterprise/organization", headers=h["admin"]).json()
    assert next(e for e in org["employees"] if e["id"] == employee.json()["id"])[
        "role_ids"
    ] == [role["id"]]


def test_department_hierarchy_cycle_rejected(client, demo):
    _, h = demo
    org = client.get(f"{API}/enterprise/organization", headers=h["admin"]).json()
    root = org["departments"][0]
    child = client.post(
        f"{API}/enterprise/departments",
        headers=h["admin"],
        json={"name": "测试下级", "parent_id": root["id"]},
    ).json()
    r = client.put(
        f"{API}/enterprise/departments/{root['id']}",
        headers=h["admin"],
        json={"name": root["name"], "parent_id": child["id"]},
    )
    assert r.status_code == 422


def test_sales_can_create_and_bind_customer(client, demo):
    a, h = demo
    result = client.post(f"{API}/customers/", headers=h["sales_a"], json=new_data(a))
    assert result.status_code == 200
    c = result.json()
    assert c["sales_employee_id"] == a["sales_a"]["employee_id"]
    assert c["technical_employee_id"] == a["tech_a"]["employee_id"]
    assert c["created_by"]
    assert (
        len(
            client.get(
                f"{API}/customers/{c['id']}/history", headers=h["sales_a"]
            ).json()
        )
        == 1
    )


@pytest.mark.parametrize(
    "role,expected",
    [
        ("sales_a", 2),
        ("sales_b", 2),
        ("manager", 4),
        ("tech_a", 2),
        ("tech_b", 2),
        ("office", 4),
    ],
)
def test_list_search_pagination_and_statistics_scope(client, demo, role, expected):
    _, h = demo
    r = rows(client, h[role], limit=1)
    assert (
        r.status_code == 200
        and r.json()["count"] == expected
        and len(r.json()["data"]) == 1
    )
    dashboard = client.get(f"{API}/enterprise/context", headers=h[role]).json()
    assert dashboard["customer_count"] == expected
    if role in ("sales_a", "tech_a"):
        assert rows(client, h[role], search="测试客户B").json() == {
            "count": 0,
            "data": [],
        }
        assert all("测试客户B" not in c["name"] for c in dashboard["recent_customers"])
    assert rows(client, h[role], category="不存在").json()["count"] == 0


@pytest.mark.parametrize("endpoint", ["", "/history", "/audit"])
def test_modified_object_id_cannot_bypass_scope(client, demo, endpoint):
    _, h = demo
    c = customer(client, h["admin"], "DEMO-B-1")
    assert (
        client.get(
            f"{API}/customers/{c['id']}{endpoint}", headers=h["sales_a"]
        ).status_code
        == 404
    )
    assert (
        client.put(
            f"{API}/customers/{c['id']}",
            headers=h["sales_a"],
            json=update_body(c, name="非法修改"),
        ).status_code
        == 404
    )


@pytest.mark.parametrize("role", ["warehouse", "lab", "finance"])
def test_unauthorized_department_cannot_read_full_customer(client, demo, role):
    _, h = demo
    c = customer(client, h["admin"])
    assert rows(client, h[role]).status_code == 403
    assert client.get(f"{API}/customers/{c['id']}", headers=h[role]).status_code == 403
    assert (
        client.get(f"{API}/enterprise/context", headers=h[role]).json()[
            "customer_count"
        ]
        == 0
    )


def test_reassignment_changes_access_and_preserves_history(client, demo):
    a, h = demo
    c = customer(client, h["admin"])
    body = update_body(
        c,
        sales_employee_id=a["sales_b"]["employee_id"],
        technical_employee_id=a["tech_b"]["employee_id"],
    )
    r = client.put(f"{API}/customers/{c['id']}", headers=h["manager"], json=body)
    assert r.status_code == 200
    assert (
        client.get(f"{API}/customers/{c['id']}", headers=h["sales_a"]).status_code
        == 404
    )
    assert (
        client.get(f"{API}/customers/{c['id']}", headers=h["tech_a"]).status_code == 404
    )
    assert (
        client.get(f"{API}/customers/{c['id']}", headers=h["sales_b"]).status_code
        == 200
    )
    assert (
        client.get(f"{API}/customers/{c['id']}", headers=h["tech_b"]).status_code == 200
    )
    history = client.get(
        f"{API}/customers/{c['id']}/history", headers=h["sales_b"]
    ).json()
    assert (
        len(history) == 2 and history[0]["ended_at"] and history[1]["ended_at"] is None
    )
    assert history[0]["sales_employee_id"] == a["sales_a"]["employee_id"]


def test_employee_disabled_blocks_existing_token_and_preserves_customer(client, demo):
    a, h = demo
    c = customer(client, h["admin"])
    org = client.get(f"{API}/enterprise/organization", headers=h["admin"]).json()
    employee = next(
        e for e in org["employees"] if e["id"] == a["sales_a"]["employee_id"]
    )
    body = {k: v for k, v in employee.items() if k != "id"}
    body["is_active"] = False
    assert (
        client.put(
            f"{API}/enterprise/employees/{employee['id']}",
            headers=h["admin"],
            json=body,
        ).status_code
        == 200
    )
    assert client.get(f"{API}/users/me", headers=h["sales_a"]).status_code == 403
    assert rows(client, h["sales_a"]).status_code == 403
    assert (
        client.get(f"{API}/customers/{c['id']}", headers=h["admin"]).status_code == 200
    )


def test_regular_employee_cannot_elevate_permissions(client, demo):
    a, h = demo
    for endpoint, body in [
        (
            "roles",
            {
                "name": "非法管理员",
                "permissions": ["organization.manage"],
                "customer_scope": "all",
            },
        ),
        ("departments", {"name": "非法部门"}),
        ("employees", {"name": "非法员工", "department_id": str(uuid.uuid4())}),
        (
            "accounts",
            {
                "email": "hacker@demo.example.com",
                "password": "Temporary-test-123",
                "is_superuser": True,
            },
        ),
    ]:
        assert (
            client.post(
                f"{API}/enterprise/{endpoint}", headers=h["sales_a"], json=body
            ).status_code
            == 403
        )
    assert (
        client.patch(
            f"{API}/users/me", headers=h["sales_a"], json={"is_superuser": True}
        ).json()["is_superuser"]
        is False
    )


def test_audit_is_readonly_and_has_business_changes_without_secrets(client, demo):
    a, h = demo
    c = client.post(f"{API}/customers/", headers=h["sales_a"], json=new_data(a)).json()
    r = client.put(
        f"{API}/customers/{c['id']}",
        headers=h["sales_a"],
        json=update_body(c, notes="修改后的测试备注", is_active=False),
    )
    assert r.status_code == 200
    audit = client.get(f"{API}/customers/{c['id']}/audit", headers=h["sales_a"]).json()
    assert (
        len(audit) == 2 and audit[0]["changes"]["notes"]["after"] == "修改后的测试备注"
    )
    assert all(
        word not in str(audit)
        for word in ("hashed_password", "access_token", a["sales_a"]["password"])
    )
    assert (
        client.get(f"{API}/enterprise/audit", headers=h["sales_a"]).status_code == 403
    )
    assert client.delete(
        f"{API}/enterprise/audit/{audit[0]['id']}", headers=h["sales_a"]
    ).status_code in (404, 405)


def test_duplicate_code_and_stale_version_conflict(client, demo):
    a, h = demo
    assert (
        client.post(
            f"{API}/customers/", headers=h["sales_a"], json=new_data(a, "demo-a-1")
        ).status_code
        == 409
    )
    c = customer(client, h["sales_a"])
    body = update_body(c, notes="第一次修改")
    assert (
        client.put(
            f"{API}/customers/{c['id']}", headers=h["sales_a"], json=body
        ).status_code
        == 200
    )
    assert (
        client.put(
            f"{API}/customers/{c['id']}", headers=h["sales_a"], json=body
        ).status_code
        == 409
    )


def test_specified_customer_grant_read_only_and_revocation(client, demo):
    a, h = demo
    c = customer(client, h["admin"], "DEMO-B-1")
    path = f"{API}/customers/{c['id']}/grants"
    assert (
        client.put(
            path,
            headers=h["sales_a"],
            json={"employee_id": a["sales_a"]["employee_id"]},
        ).status_code
        == 403
    )
    assert (
        client.put(
            path,
            headers=h["admin"],
            json={"employee_id": a["sales_a"]["employee_id"], "access": "read"},
        ).status_code
        == 200
    )
    assert (
        client.get(f"{API}/customers/{c['id']}", headers=h["sales_a"]).status_code
        == 200
    )
    assert (
        client.put(
            f"{API}/customers/{c['id']}",
            headers=h["sales_a"],
            json=update_body(c, name="越权编辑"),
        ).status_code
        == 404
    )
    assert (
        client.delete(
            f"{path}/{a['sales_a']['employee_id']}", headers=h["admin"]
        ).status_code
        == 200
    )
    assert (
        client.get(f"{API}/customers/{c['id']}", headers=h["sales_a"]).status_code
        == 404
    )


def test_duplicate_account_link_returns_conflict_and_rolls_back(client, demo, db):
    a, h = demo
    original = db.exec(
        select(Employee).where(Employee.id == uuid.UUID(a["sales_a"]["employee_id"]))
    ).one()
    count = len(db.exec(select(Employee)).all())
    r = client.post(
        f"{API}/enterprise/employees",
        headers=h["admin"],
        json={
            "name": "重复关联测试",
            "department_id": str(original.department_id),
            "user_id": str(original.user_id),
        },
    )
    assert r.status_code == 409
    db.expire_all()
    assert len(db.exec(select(Employee)).all()) == count
    assert not db.exec(
        select(AuditLog).where(AuditLog.object_code == "重复关联测试")
    ).all()


def test_assignment_scope_is_independent_of_update_scope(client, demo, db):
    a, h = demo
    e = db.get(Employee, uuid.UUID(a["sales_a"]["employee_id"]))
    role = Role(
        name="测试全局编辑但本人改派",
        permissions=["customers.read", "customers.update"],
        customer_scope="all",
    )
    assign = Role(
        name="测试本人改派", permissions=["customers.assign"], customer_scope="own"
    )
    db.add(role)
    db.add(assign)
    db.flush()
    db.add(EmployeeRole(employee_id=e.id, role_id=role.id))
    db.add(EmployeeRole(employee_id=e.id, role_id=assign.id))
    db.commit()
    c = customer(client, h["admin"], "DEMO-B-1")
    assert (
        client.put(
            f"{API}/customers/{c['id']}",
            headers=h["sales_a"],
            json=update_body(c, notes="有全局编辑权限"),
        ).status_code
        == 200
    )
    c = customer(client, h["admin"], "DEMO-B-1")
    history_before = client.get(
        f"{API}/customers/{c['id']}/history", headers=h["admin"]
    ).json()
    audit_before = client.get(
        f"{API}/customers/{c['id']}/audit", headers=h["admin"]
    ).json()
    assert (
        client.put(
            f"{API}/customers/{c['id']}",
            headers=h["sales_a"],
            json=update_body(c, sales_employee_id=e.id.hex),
        ).status_code
        == 404
    )

    assert customer(client, h["admin"], "DEMO-B-1") == c
    assert (
        client.get(f"{API}/customers/{c['id']}/history", headers=h["admin"]).json()
        == history_before
    )
    assert (
        client.get(f"{API}/customers/{c['id']}/audit", headers=h["admin"]).json()
        == audit_before
    )


def test_no_auth_and_invalid_pagination_rejected(client, demo):
    _, h = demo
    assert client.get(f"{API}/customers/").status_code == 401
    assert rows(client, h["sales_a"], offset=-1).status_code == 422
    assert rows(client, h["sales_a"], limit=10000).status_code == 422


def test_grant_audit_identifies_recipient_for_create_upgrade_and_revoke(client, demo):
    a, h = demo
    c = customer(client, h["admin"], "DEMO-B-1")
    employee_id = a["sales_a"]["employee_id"]
    path = f"{API}/customers/{c['id']}/grants"
    for access in ("read", "update"):
        assert (
            client.put(
                path,
                headers=h["admin"],
                json={"employee_id": employee_id, "access": access},
            ).status_code
            == 200
        )
    assert client.delete(f"{path}/{employee_id}", headers=h["admin"]).status_code == 200
    audit = client.get(f"{API}/customers/{c['id']}/audit", headers=h["admin"]).json()
    events = [e for e in audit if e["action"] in ("customer.grant", "customer.revoke")]
    assert len(events) == 3
    assert all(e["changes"]["_context"]["employee_id"] == employee_id for e in events)
    assert events[-1]["changes"]["access"] == {"before": None, "after": "read"}


def test_department_manager_cannot_read_other_department(client, demo):
    a, h = demo
    org = client.get(f"{API}/enterprise/organization", headers=h["admin"]).json()
    employee = next(
        e for e in org["employees"] if e["id"] == a["sales_b"]["employee_id"]
    )
    body = {k: v for k, v in employee.items() if k != "id"}
    body["department_id"] = next(
        d["id"] for d in org["departments"] if d["name"] == "生产部"
    )
    assert (
        client.put(
            f"{API}/enterprise/employees/{employee['id']}",
            headers=h["admin"],
            json=body,
        ).status_code
        == 200
    )
    assert rows(client, h["manager"]).json()["count"] == 2
    c = customer(client, h["admin"], "DEMO-B-1")
    assert (
        client.get(f"{API}/customers/{c['id']}", headers=h["manager"]).status_code
        == 404
    )


def test_role_revocation_takes_effect_for_existing_token_and_is_audited(client, demo):
    _, h = demo
    org = client.get(f"{API}/enterprise/organization", headers=h["admin"]).json()
    role = next(r for r in org["roles"] if r["name"] == "测试-销售人员")
    body = {"name": role["name"], "permissions": [], "customer_scope": "own"}
    assert (
        client.put(
            f"{API}/enterprise/roles/{role['id']}", headers=h["admin"], json=body
        ).status_code
        == 200
    )
    assert rows(client, h["sales_a"]).status_code == 403
    logs = client.get(f"{API}/enterprise/audit", headers=h["admin"]).json()
    assert (
        logs[0]["action"] == "role.permissions.save"
        and "permissions" in logs[0]["changes"]
    )


def test_disabled_login_account_cannot_use_existing_token(client, demo, db):
    _, h = demo
    account = db.exec(
        select(User).where(User.email == "sales_a@demo.example.com")
    ).one()
    account.is_active = False
    db.add(account)
    db.commit()
    assert rows(client, h["sales_a"]).status_code == 400
    assert (
        client.get(f"{API}/enterprise/context", headers=h["sales_a"]).status_code == 400
    )


def test_customer_validation_and_assignee_authority(client, demo):
    a, h = demo
    data = new_data(a)
    data["name"] = "   "
    assert (
        client.post(f"{API}/customers/", headers=h["sales_a"], json=data).status_code
        == 422
    )
    data = new_data(a)
    data["sales_employee_id"] = a["sales_b"]["employee_id"]
    assert (
        client.post(f"{API}/customers/", headers=h["sales_a"], json=data).status_code
        == 403
    )
    data = new_data(a)
    data["created_by"] = str(uuid.uuid4())
    assert (
        client.post(f"{API}/customers/", headers=h["sales_a"], json=data).status_code
        == 422
    )


def test_create_respects_department_scope(client, demo):
    a, h = demo
    org = client.get(f"{API}/enterprise/organization", headers=h["admin"]).json()
    sales = next(e for e in org["employees"] if e["id"] == a["sales_b"]["employee_id"])
    body = {k: v for k, v in sales.items() if k != "id"}
    body["department_id"] = next(
        d["id"] for d in org["departments"] if d["name"] == "生产部"
    )
    assert (
        client.put(
            f"{API}/enterprise/employees/{sales['id']}", headers=h["admin"], json=body
        ).status_code
        == 200
    )
    data = new_data(a)
    data["sales_employee_id"] = sales["id"]
    assert (
        client.post(f"{API}/customers/", headers=h["manager"], json=data).status_code
        == 403
    )


def test_concurrent_edit_only_one_version_is_committed(client, demo):
    from concurrent.futures import ThreadPoolExecutor

    _, h = demo
    c = customer(client, h["sales_a"])

    def write(note):
        return client.put(
            f"{API}/customers/{c['id']}",
            headers=h["sales_a"],
            json=update_body(c, notes=note),
        ).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = list(pool.map(write, ["并发修改A", "并发修改B"]))
    assert sorted(statuses) == [200, 409]
    assert customer(client, h["sales_a"])["version"] == c["version"] + 1
