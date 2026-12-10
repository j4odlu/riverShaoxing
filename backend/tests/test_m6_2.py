import uuid

from sqlalchemy import event
from sqlmodel import col, select

from app.core.db import engine
from app.modules.organization.models import Employee, EmployeeRole
from app.modules.shipping.dispatch import scan_once
from tests.test_m1 import demo as base_demo  # noqa:F401
from tests.test_m2 import m2 as base_m2  # noqa:F401
from tests.test_m3_1 import stock as stock_base  # noqa:F401
from tests.test_m6_1 import advance, create
from tests.test_m6_1 import matters as matters  # noqa:F401

API = "/api/v1"


def test_workbench_todo_done_overdue_and_source_filtered_query(client, matters):
    env = matters
    _, obj = create(client, env)
    obj = advance(client, env, obj, "submit")
    h = env[1]["admin_staff"]
    summary = client.get(f"{API}/workbench/summary", headers=h)
    assert summary.status_code == 200, summary.text
    assert (
        summary.json()["todo"] == 1
        and summary.json()["overdue"] == 1
        and summary.json()["done"] == 0
    )
    result = client.get(
        f"{API}/workbench/business",
        headers=h,
        params={"tab": "todo", "domain": "matters", "search": obj["code"]},
    )
    assert result.status_code == 200, result.text
    assert (
        result.json()["count"] == 1 and result.json()["data"][0]["link_id"] == obj["id"]
    )
    assert all(
        k not in result.json()["data"][0]
        for k in ("amount", "unit_price", "data_text", "request_hash")
    )
    assert (
        client.get(
            f"{API}/workbench/business",
            headers=env[1]["sales_b"],
            params={"search": obj["code"]},
        ).json()["count"]
        == 0
    )
    obj = advance(client, env, obj, "receive", "admin_staff")
    obj = advance(
        client, env, obj, "complete", "admin_staff", content="测试统一工作台实际办结"
    )
    final = client.get(f"{API}/workbench/summary", headers=h).json()
    assert final["todo"] == 0 and final["done"] == 1 and final["overdue"] == 0
    assert (
        client.get(
            f"{API}/workbench/business", headers=h, params={"domain": "finance"}
        ).json()["count"]
        == 0
    )
    assert (
        client.get(
            f"{API}/workbench/business",
            headers=h,
            params={
                "date_to": "9999-12-31",
                "employee_id": env[0]["admin_staff"]["employee_id"],
                "tab": "done",
            },
        ).json()["count"]
        == 1
    )
    opts = client.get(f"{API}/workbench/options", headers=h)
    assert opts.status_code == 200, opts.text
    assert opts.json()["customers"] == [] and opts.json()["products"] == []


def test_workbench_search_respects_customer_products_and_price_permission(
    client, matters
):
    env = matters
    customer = next(c for c in env[3] if c["code"] == "DEMO-A-1")
    item = next(p for p in env[2] if p["code"] == "DEMO-FG-1")
    result = client.get(
        f"{API}/workbench/business",
        headers=env[1]["sales_a"],
        params={
            "domain": "customers",
            "customer_id": customer["id"],
            "search": "DEMO-A-1",
            "limit": 1,
        },
    )
    assert result.status_code == 200, result.text
    assert result.json()["count"] == 1
    assert (
        client.get(
            f"{API}/workbench/business",
            headers=env[1]["sales_b"],
            params={"customer_id": customer["id"]},
        ).json()["count"]
        == 0
    )
    assert (
        client.get(
            f"{API}/workbench/business",
            headers=env[1]["sales_a"],
            params={"domain": "catalog", "item_id": item["id"]},
        ).json()["count"]
        == 1
    )
    options = client.get(f"{API}/workbench/options", headers=env[1]["sales_a"])
    assert options.status_code == 200, options.text
    assert any(c["id"] == customer["id"] for c in options.json()["customers"])
    assert all(c["code"] != "DEMO-B-1" for c in options.json()["customers"])
    assert (
        client.get(
            f"{API}/workbench/business",
            headers=env[1]["sales_a"],
            params={"date_from": "2026-12-12", "date_to": "2026-12-01"},
        ).status_code
        == 422
    )


def test_notification_center_paginates_unread_counts_and_bounded_role_queries(
    client, matters
):
    env = matters
    for _ in range(4):
        _, obj = create(client, env)
        obj = advance(client, env, obj, "submit")
        obj = advance(client, env, obj, "receive", "admin_staff")
        advance(client, env, obj, "complete", "admin_staff", content="测试通知分页完成")
    assert scan_once(engine)["events"] == 12
    statements = []

    def capture(_conn, _cursor, statement, _parameters, _context, _executemany):
        statements.append(statement)

    event.listen(engine, "before_cursor_execute", capture)
    try:
        page = client.get(
            f"{API}/workbench/notices",
            headers=env[1]["sales_a"],
            params={"unread": True, "limit": 5, "offset": 5},
        )
        assert page.status_code == 200, page.text
        assert (
            page.json()["count"] == 12
            and len(page.json()["data"]) == 5
            and page.json()["unread_count"] == 12
        )
        assert len([s for s in statements if s.lstrip().startswith("SELECT")]) < 25
    finally:
        event.remove(engine, "before_cursor_execute", capture)
    notice = page.json()["data"][0]
    assert (
        client.post(
            f"{API}/notices/{notice['id']}/read", headers=env[1]["sales_a"]
        ).status_code
        == 200
    )
    updated = client.get(
        f"{API}/workbench/notices", headers=env[1]["sales_a"], params={"unread": True}
    ).json()
    assert updated["count"] == 11 and updated["unread_count"] == 11
    assert (
        client.get(f"{API}/workbench/notices", headers=env[1]["sales_b"]).json()[
            "count"
        ]
        == 0
    )


def test_hr_reuses_employee_without_account_role_escalation(client, matters, db):
    env = matters
    h = env[1]["hr"]
    department = db.get(Employee, uuid.UUID(env[0]["hr"]["employee_id"])).department_id
    body = {
        "name": "测试M6人员档案",
        "department_id": str(department),
        "position_id": None,
        "is_active": True,
    }
    response = client.post(f"{API}/personnel/", headers=h, json=body)
    assert response.status_code == 200, response.text
    person = response.json()
    assert "user_id" not in person and "role_ids" not in person
    response = client.put(
        f"{API}/personnel/{person['id']}", headers=h, json={**body, "is_active": False}
    )
    assert response.status_code == 200, response.text
    assert response.json()["is_active"] is False
    assert (
        client.post(
            f"{API}/personnel/",
            headers=h,
            json={**body, "role_ids": [str(uuid.uuid4())]},
        ).status_code
        == 422
    )
    assert client.get(f"{API}/enterprise/organization", headers=h).status_code == 403
    assert client.get(f"{API}/personnel/", headers=env[1]["sales_a"]).status_code == 403
    admin = db.get(Employee, uuid.UUID(env[0]["admin"]["employee_id"]))
    assert (
        client.put(
            f"{API}/personnel/{admin.id}",
            headers=h,
            json={**body, "name": "不得停用系统管理员", "is_active": False},
        ).status_code
        == 403
    )
    sales = db.get(Employee, uuid.UUID(env[0]["sales_a"]["employee_id"]))
    roles = list(
        db.exec(
            select(col(EmployeeRole.role_id)).where(
                col(EmployeeRole.employee_id) == sales.id
            )
        ).all()
    )
    response = client.put(
        f"{API}/personnel/{sales.id}",
        headers=h,
        json={
            "name": sales.name,
            "department_id": str(sales.department_id),
            "position_id": str(sales.position_id) if sales.position_id else None,
            "is_active": False,
        },
    )
    assert response.status_code == 200, response.text
    db.expire_all()
    assert set(
        db.exec(
            select(col(EmployeeRole.role_id)).where(
                col(EmployeeRole.employee_id) == sales.id
            )
        ).all()
    ) == set(roles)
    assert (
        client.get(f"{API}/workbench/summary", headers=env[1]["sales_a"]).status_code
        == 403
    )


def test_workbench_hides_unpublished_reports_and_internal_records(client, matters):
    from tests.test_m5_3 import completed, publish, report, upload

    env = matters
    a = env[0]["lab_manager"]
    response = client.post(
        f"{API}/login/access-token",
        data={"username": a["email"], "password": a["password"]},
    )
    assert response.status_code == 200, response.text
    env[1]["lab_manager"] = {
        "Authorization": f"Bearer {response.json()['access_token']}"
    }
    obj = completed(client, env)
    _, r = report(client, env, obj)
    upload(client, env, r)
    for key in ("sales_a", "tech_a"):
        page = client.get(
            f"{API}/workbench/business",
            headers=env[1][key],
            params={"domain": "lab_reports"},
        )
        assert page.status_code == 200, page.text
        assert page.json()["count"] == 0
    own = client.get(
        f"{API}/workbench/business",
        headers=env[1]["lab"],
        params={"domain": "lab_reports", "search": r["code"]},
    )
    assert own.status_code == 200, own.text
    assert own.json()["count"] == 1
    publish(client, env, r)
    page = client.get(
        f"{API}/workbench/business",
        headers=env[1]["sales_a"],
        params={"domain": "lab_reports"},
    ).json()
    assert page["count"] == 1
    assert "summary" not in page["data"][0] and "executions" not in page["data"][0]


def test_unconfigured_account_denied_and_read_cache_does_not_survive_request(
    client, matters, db, normal_user_token_headers
):
    from sqlmodel import delete

    assert (
        client.get(
            f"{API}/workbench/summary", headers=normal_user_token_headers
        ).status_code
        == 403
    )
    _, obj = create(client, matters)
    advance(client, matters, obj, "submit")
    h = matters[1]["admin_staff"]
    assert client.get(f"{API}/workbench/summary", headers=h).json()["todo"] == 1
    eid = uuid.UUID(matters[0]["admin_staff"]["employee_id"])
    db.exec(delete(EmployeeRole).where(col(EmployeeRole.employee_id) == eid))
    db.commit()
    result = client.get(f"{API}/workbench/summary", headers=h)
    assert result.status_code == 200, result.text
    assert result.json() == {
        "todo": 0,
        "done": 0,
        "overdue": 0,
        "unread": 0,
        "recent": [],
    }
    page = client.get(f"{API}/workbench/business", headers=h)
    assert page.status_code == 200, page.text
    assert page.json()["count"] == 0 and page.json()["available_domains"] == {}


def test_workbench_only_latest_report_is_actionable(client, matters):
    from tests.test_m5_3 import completed, report, report_action, report_data, upload

    env = matters
    account = env[0]["lab_manager"]
    response = client.post(
        f"{API}/login/access-token",
        data={"username": account["email"], "password": account["password"]},
    )
    assert response.status_code == 200, response.text
    env[1]["lab_manager"] = {
        "Authorization": "Bearer " + response.json()["access_token"]
    }
    obj = completed(client, env)
    _, first = report(client, env, obj)
    upload(client, env, first)
    first = report_action(client, env, first, "confirm").json()
    _, second = report(
        client,
        env,
        obj,
        {
            **report_data(),
            "code": first["code"],
            "previous_report_id": first["id"],
            "correction_reason": "测试更正报告版本",
        },
    )
    rows = client.get(
        f"{API}/workbench/business",
        headers=env[1]["lab_manager"],
        params={"domain": "lab_reports", "tab": "todo"},
    )
    assert rows.status_code == 200, rows.text
    assert [r["id"] for r in rows.json()["data"]] == [second["id"]]
    assert report_action(client, env, first, "publish").status_code == 409


def test_workbench_production_stock_uses_authorized_processing_entry(
    client, matters, db
):
    from tests.test_m2 import payload
    from tests.test_m3_2 import material, release, work

    env = matters
    response = client.post(
        f"{API}/sales-orders/", headers=env[1]["sales_a"], json=payload(env[:4])
    )
    assert response.status_code == 200, response.text
    order = response.json()
    response = client.post(
        f"{API}/sales-orders/{order['id']}/confirm",
        headers=env[1]["sales_a"],
        json={"version": order["version"]},
    )
    assert response.status_code == 200, response.text
    production = (env, response.json())
    _, obj = work(client, production, "1")
    obj = release(client, production, obj)
    _, doc = material(client, production, obj, "1")
    h = env[1]["warehouse"]
    response = client.get(
        f"{API}/workbench/business",
        headers=h,
        params={"domain": "stock", "tab": "todo"},
    )
    assert response.status_code == 200, response.text
    row = next(r for r in response.json()["data"] if r["id"] == doc["id"])
    assert row["route"] == "/production" and row["link_id"] == obj["id"]
    from app.modules.organization.models import Role

    # Use actual assigned role IDs; display names are not policy identifiers.
    for role in db.exec(
        select(Role)
        .join(EmployeeRole, col(Role.id) == EmployeeRole.role_id)
        .where(
            col(EmployeeRole.employee_id)
            == uuid.UUID(env[0]["warehouse"]["employee_id"])
        )
    ).all():
        role.permissions = [p for p in role.permissions if p != "production.read"]
        db.add(role)
    db.commit()
    response = client.get(
        f"{API}/workbench/business",
        headers=h,
        params={"domain": "stock", "tab": "todo"},
    )
    assert response.status_code == 200, response.text
    assert all(r["id"] != doc["id"] for r in response.json()["data"])


def test_repeated_demo_seed_cannot_widen_shared_or_unrelated_roles(client, matters, db):
    from app.demo_m6 import seed_m6
    from app.modules.organization.models import Role
    from tests.test_m5_1 import create as create_service
    from tests.test_m5_1 import submit

    env = matters
    shared = Role(
        name="测试独立角色不可被seed扩权",
        permissions=["customers.read"],
        customer_scope="own",
    )
    db.add(shared)
    db.flush()
    for key in ("tech_a", "sales_a"):
        db.add(
            EmployeeRole(
                employee_id=uuid.UUID(env[0][key]["employee_id"]), role_id=shared.id
            )
        )
    sales_role = db.exec(select(Role).where(col(Role.name) == "测试-销售人员")).one()
    db.add(
        EmployeeRole(
            employee_id=uuid.UUID(env[0]["tech_a"]["employee_id"]),
            role_id=sales_role.id,
        )
    )
    db.commit()
    seed_m6(db)
    seed_m6(db)
    db.refresh(shared)
    assert shared.permissions == ["customers.read"]
    for key in ("sales_a", "sales_b", "warehouse", "admin_staff", "publicity", "hr"):
        response = client.get(API + "/enterprise/context", headers=env[1][key])
        assert response.status_code == 200, response.text
        assert not (
            {
                "services.create",
                "services.update",
                "services.submit",
                "services.supplement",
            }
            & set(response.json()["permissions"])
        )
    _, obj = create_service(client, env)
    assert submit(client, env, obj).status_code == 200
    response = client.post(
        f"{API}/service-records/{obj['id']}/supplements/add",
        headers=env[1]["sales_a"],
        json={
            "request_id": str(uuid.uuid4()),
            "reason": "禁止销售越权补充",
            "content": "测试禁止权限",
        },
    )
    # Use the real API's route, not an unmapped endpoint, to prove denial.
    assert response.status_code == 403, response.text
