import uuid
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal

import pytest
from sqlalchemy import text
from sqlmodel import col, select

from app.demo_m2 import seed_m2
from app.modules.audit.models import AuditLog
from app.modules.organization.models import Employee, EmployeeRole, Role
from app.modules.sales.models import FulfillmentTask, SalesOrder
from tests.m2_support import clear_m2
from tests.test_m1 import demo as base_demo  # noqa: F401

API = "/api/v1"


@pytest.fixture
def m2(base_demo, db, client):  # noqa: F811 - imported shared pytest fixture
    accounts, headers = base_demo
    extras = seed_m2(db)
    accounts["production"] = extras["production"]
    login = client.post(
        f"{API}/login/access-token",
        data={
            "username": accounts["production"]["email"],
            "password": accounts["production"]["password"],
        },
    )
    headers["production"] = {"Authorization": f"Bearer {login.json()['access_token']}"}
    items = client.get(f"{API}/catalog/items", headers=headers["admin"]).json()["data"]
    customers = client.get(f"{API}/customers/", headers=headers["admin"]).json()["data"]
    yield accounts, headers, items, customers
    clear_m2(db)


def payload(m2, suffix="A", code=None):
    _, _, items, customers = m2
    products = sorted([i for i in items if i["is_sellable"]], key=lambda x: x["code"])
    return {
        "code": code or f"SO-{uuid.uuid4().hex[:10]}",
        "request_id": str(uuid.uuid4()),
        "customer_id": next(
            c["id"] for c in customers if c["code"] == f"DEMO-{suffix}-1"
        ),
        "order_date": "2026-12-09",
        "delivery_date": "2026-12-15",
        "recipient": "测试收货人",
        "recipient_phone": "00000000000",
        "delivery_address": "测试收货地址",
        "notes": "测试订单",
        "lines": [
            {
                "item_id": products[0]["id"],
                "quantity": "3.0000",
                "unit_price": "0.1050",
            },
            {"item_id": products[1]["id"], "quantity": "2.5", "unit_price": "12.3400"},
        ],
    }


def create(client, m2, role="sales_a", suffix="A"):
    data = payload(m2, suffix)
    r = client.post(f"{API}/sales-orders/", headers=m2[1][role], json=data)
    assert r.status_code == 200, r.text
    return data, r.json()


def confirm(client, m2, order, role="sales_a"):
    return client.post(
        f"{API}/sales-orders/{order['id']}/confirm",
        headers=m2[1][role],
        json={"version": order["version"]},
    )


def test_create_unified_product_raw_material_and_duplicate_code(client, m2):
    _, h, items, _ = m2
    raw = next(i for i in items if not i["is_sellable"])
    fields = {
        k: v
        for k, v in raw.items()
        if k not in {"id", "created_by", "created_at", "updated_at", "version"}
    }
    fields.update(code="NEW-PRODUCT", name="测试新成品", is_sellable=True)
    assert (
        client.post(f"{API}/catalog/items", headers=h["admin"], json=fields).status_code
        == 200
    )
    fields["code"] = "new-product"
    assert (
        client.post(f"{API}/catalog/items", headers=h["admin"], json=fields).status_code
        == 409
    )
    assert (
        client.post(
            f"{API}/catalog/items", headers=h["sales_a"], json=fields
        ).status_code
        == 403
    )


def test_order_multiple_lines_decimal_rounding_and_draft_edit(client, m2):
    data, order = create(client, m2)
    h = m2[1]
    assert len(order["lines"]) == 2 and order["status"] == "draft"
    assert "total_amount" not in order and all(
        "unit_price" not in line for line in order["lines"]
    )
    price = client.get(
        f"{API}/sales-orders/{order['id']}/pricing", headers=h["sales_a"]
    ).json()
    assert Decimal(price["total_amount"]) == Decimal("31.17")
    assert Decimal(price["lines"][0]["amount"]) == Decimal("0.32")
    body = {k: v for k, v in data.items() if k != "request_id"}
    body.update(version=order["version"], notes="草稿已修改")
    r = client.put(f"{API}/sales-orders/{order['id']}", headers=h["sales_a"], json=body)
    assert r.status_code == 200 and r.json()["notes"] == "草稿已修改"
    assert (
        client.put(
            f"{API}/sales-orders/{order['id']}", headers=h["sales_a"], json=body
        ).status_code
        == 409
    )


@pytest.mark.parametrize(
    "field,value",
    [
        ("quantity", "0"),
        ("quantity", "-1"),
        ("quantity", "NaN"),
        ("quantity", "0.00001"),
        ("unit_price", "-1"),
        ("unit_price", "Infinity"),
        ("unit_price", "99999999999"),
        ("unit_price", "0.00001"),
    ],
)
def test_invalid_quantity_price_rejected(client, m2, field, value):
    data = payload(m2)
    data["lines"][0][field] = value
    assert (
        client.post(
            f"{API}/sales-orders/", headers=m2[1]["sales_a"], json=data
        ).status_code
        == 422
    )


def test_disabled_or_not_sellable_item_cannot_order_or_confirm(client, m2):
    data, order = create(client, m2)
    h = m2[1]
    item = next(i for i in m2[2] if i["id"] == data["lines"][0]["item_id"])
    body = {
        k: v
        for k, v in item.items()
        if k not in {"id", "created_by", "created_at", "updated_at"}
    }
    body["is_active"] = False
    assert (
        client.put(
            f"{API}/catalog/items/{item['id']}", headers=h["admin"], json=body
        ).status_code
        == 200
    )
    data["code"], data["request_id"] = "DISABLED-TEST", str(uuid.uuid4())
    assert (
        client.post(f"{API}/sales-orders/", headers=h["sales_a"], json=data).status_code
        == 422
    )
    assert confirm(client, m2, order).status_code == 422
    data["lines"][0]["item_id"] = next(i["id"] for i in m2[2] if not i["is_sellable"])
    assert (
        client.post(f"{API}/sales-orders/", headers=h["sales_a"], json=data).status_code
        == 422
    )


def test_confirm_creates_two_tasks_idempotently_and_freezes_snapshots(client, m2):
    data, order = create(client, m2)
    confirmed = confirm(client, m2, order)
    assert confirmed.status_code == 200
    c = confirmed.json()
    assert len(c["tasks"]) == 2 and all(t["status"] == "pending" for t in c["tasks"])
    assert confirm(client, m2, order).json()["tasks"] == c["tasks"]
    item = next(i for i in m2[2] if i["id"] == data["lines"][0]["item_id"])
    fields = {
        k: v
        for k, v in item.items()
        if k not in {"id", "created_by", "created_at", "updated_at"}
    }
    fields.update(name="确认后的新名称", specification="确认后的新规格")
    assert (
        client.put(
            f"{API}/catalog/items/{item['id']}", headers=m2[1]["admin"], json=fields
        ).status_code
        == 200
    )
    fresh = client.get(
        f"{API}/sales-orders/{order['id']}", headers=m2[1]["sales_a"]
    ).json()
    assert fresh["lines"] == c["lines"]
    body = {k: v for k, v in data.items() if k != "request_id"}
    body["version"] = c["version"]
    assert (
        client.put(
            f"{API}/sales-orders/{order['id']}", headers=m2[1]["sales_a"], json=body
        ).status_code
        == 409
    )
    assert (
        client.delete(
            f"{API}/catalog/items/{item['id']}", headers=m2[1]["admin"]
        ).status_code
        == 405
    )


@pytest.mark.parametrize(
    "role,kind", [("production", "production"), ("warehouse", "warehouse")]
)
def test_department_tasks_do_not_leak_prices_customer_or_full_order(
    client, m2, role, kind
):
    _, order = create(client, m2)
    assert confirm(client, m2, order).status_code == 200
    h = m2[1][role]
    page = client.get(f"{API}/department-tasks/", headers=h).json()
    assert page["count"] == 1 and page["data"][0]["kind"] == kind
    serialized = str(page)
    assert not any(
        k in serialized
        for k in ("unit_price", "total_amount", "pricing_policy", "amount", "notes")
    )
    assert client.get(f"{API}/sales-orders/{order['id']}", headers=h).status_code == 403
    assert (
        client.get(f"{API}/sales-orders/{order['id']}/pricing", headers=h).status_code
        == 403
    )
    assert (
        client.get(f"{API}/customers/{order['customer_id']}", headers=h).status_code
        == 403
    )
    task = page["data"][0]
    if role == "production":
        assert task["recipient_phone"] is None
    received = client.post(f"{API}/department-tasks/{task['id']}/receive", headers=h)
    assert received.status_code == 200 and received.json()["status"] == "received"
    assert (
        client.post(
            f"{API}/department-tasks/{task['id']}/receive", headers=h
        ).status_code
        == 200
    )


def test_customer_related_orders_and_sales_scope(client, m2):
    _, a = create(client, m2)
    _, b = create(client, m2, "sales_b", "B")
    h = m2[1]
    assert client.get(f"{API}/sales-orders/", headers=h["sales_a"]).json()["count"] == 1
    assert client.get(f"{API}/sales-orders/", headers=h["manager"]).json()["count"] == 2
    assert (
        client.get(
            f"{API}/sales-orders/", headers=h["sales_a"], params={"search": b["code"]}
        ).json()["count"]
        == 0
    )
    assert (
        client.get(
            f"{API}/sales-orders/",
            headers=h["sales_a"],
            params={"customer_id": a["customer_id"]},
        ).json()["data"][0]["id"]
        == a["id"]
    )
    assert (
        client.get(f"{API}/sales-orders/{b['id']}", headers=h["sales_a"]).status_code
        == 404
    )
    data = payload(m2, "B")
    assert (
        client.post(f"{API}/sales-orders/", headers=h["sales_a"], json=data).status_code
        == 404
    )


def test_price_permission_not_bypassed_by_list_detail_audit_or_files(client, m2, db):
    _, order = create(client, m2)
    h = m2[1]
    emp = db.get(Employee, uuid.UUID(m2[0]["sales_a"]["employee_id"]))
    # Revoke price only; keep scope and ordinary order read, and add global audit read.
    roles = db.exec(
        select(Role).join(EmployeeRole).where(col(EmployeeRole.employee_id) == emp.id)
    ).all()
    for role in roles:
        role.permissions = [p for p in role.permissions if p != "orders.price"] + [
            "audit.read"
        ]
        db.add(role)
    db.commit()
    assert (
        client.get(
            f"{API}/sales-orders/{order['id']}", headers=h["sales_a"]
        ).status_code
        == 200
    )
    assert (
        client.get(
            f"{API}/sales-orders/{order['id']}/pricing", headers=h["sales_a"]
        ).status_code
        == 403
    )
    assert (
        client.get(
            f"{API}/sales-orders/{order['id']}/audit", headers=h["sales_a"]
        ).status_code
        == 403
    )
    logs = client.get(f"{API}/enterprise/audit", headers=h["sales_a"]).json()
    assert not any(log["object_type"] == "sales_order" for log in logs)
    assert (
        client.get(
            f"{API}/business-files/sales_order/{order['id']}", headers=h["sales_a"]
        ).status_code
        == 403
    )


def test_cancel_closes_pending_tasks_and_cannot_receive_cancelled(client, m2):
    _, order = create(client, m2)
    order = confirm(client, m2, order).json()
    cancelled = client.post(
        f"{API}/sales-orders/{order['id']}/cancel",
        headers=m2[1]["sales_a"],
        json={"version": order["version"], "reason": "测试取消"},
    )
    assert cancelled.status_code == 200 and cancelled.json()["status"] == "cancelled"
    assert all(t["status"] == "cancelled" for t in cancelled.json()["tasks"])
    task = next(t for t in order["tasks"] if t["kind"] == "warehouse")
    assert (
        client.post(
            f"{API}/department-tasks/{task['id']}/receive", headers=m2[1]["warehouse"]
        ).status_code
        == 409
    )
    assert confirm(client, m2, cancelled.json()).status_code == 409


def test_received_task_prevents_direct_cancel_and_cross_department_receive(client, m2):
    _, order = create(client, m2)
    order = confirm(client, m2, order).json()
    task = next(t for t in order["tasks"] if t["kind"] == "warehouse")
    assert (
        client.post(
            f"{API}/department-tasks/{task['id']}/receive", headers=m2[1]["production"]
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"{API}/department-tasks/{task['id']}/receive", headers=m2[1]["warehouse"]
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"{API}/sales-orders/{order['id']}/cancel",
            headers=m2[1]["sales_a"],
            json={"version": order["version"], "reason": "测试取消"},
        ).status_code
        == 409
    )


def test_repeated_create_and_concurrent_confirm_are_idempotent(client, m2, db):
    data, order = create(client, m2)
    assert (
        client.post(f"{API}/sales-orders/", headers=m2[1]["sales_a"], json=data).json()[
            "id"
        ]
        == order["id"]
    )
    data["notes"] = "不同内容不能复用请求标识"
    assert (
        client.post(
            f"{API}/sales-orders/", headers=m2[1]["sales_a"], json=data
        ).status_code
        == 409
    )
    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = list(
            pool.map(lambda _: confirm(client, m2, order).status_code, range(2))
        )
    assert statuses == [200, 200]
    assert len(db.exec(select(FulfillmentTask)).all()) == 2


def test_confirmation_transaction_rolls_back_on_real_database_failure(client, m2, db):
    _, order = create(client, m2)
    db.exec(
        text(
            "CREATE FUNCTION m2_test_fail_task() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN IF NEW.kind = 'warehouse' THEN RAISE EXCEPTION 'test task failure' USING ERRCODE='23514'; END IF; RETURN NEW; END $$"
        )
    )
    db.exec(
        text(
            "CREATE TRIGGER m2_test_fail_task BEFORE INSERT ON fulfillmenttask FOR EACH ROW EXECUTE FUNCTION m2_test_fail_task()"
        )
    )
    db.commit()
    try:
        assert confirm(client, m2, order).status_code == 409
        db.expire_all()
        assert db.get(SalesOrder, uuid.UUID(order["id"])).status == "draft"
        assert not db.exec(select(FulfillmentTask)).all()
        assert not db.exec(
            select(AuditLog).where(col(AuditLog.action) == "order.confirm")
        ).all()
    finally:
        db.exec(text("DROP TRIGGER m2_test_fail_task ON fulfillmenttask"))
        db.exec(text("DROP FUNCTION m2_test_fail_task()"))
        db.commit()


def test_private_attachments_real_upload_download_and_permissions(client, m2):
    _, order = create(client, m2)
    h = m2[1]
    upload = client.post(
        f"{API}/business-files/sales_order/{order['id']}",
        headers=h["sales_a"],
        files={
            "file": (
                "测试订单.pdf",
                b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 100 100] /Contents 4 0 R >>\nendobj\n4 0 obj\n<< /Length 0 >>\nstream\n\nendstream\nendobj\nxref\n0 5\n0000000000 65535 f \n0000000009 00000 n \n0000000058 00000 n \n0000000115 00000 n \n0000000202 00000 n \ntrailer\n<< /Size 5 /Root 1 0 R >>\nstartxref\n251\n%%EOF\n",
                "application/pdf",
            )
        },
    )
    assert upload.status_code == 200
    file = upload.json()
    url = f"{API}/business-files/download/{file['id']}/content"
    assert (
        client.get(url, headers=h["sales_a"]).content
        == b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 100 100] /Contents 4 0 R >>\nendobj\n4 0 obj\n<< /Length 0 >>\nstream\n\nendstream\nendobj\nxref\n0 5\n0000000000 65535 f \n0000000009 00000 n \n0000000058 00000 n \n0000000115 00000 n \n0000000202 00000 n \ntrailer\n<< /Size 5 /Root 1 0 R >>\nstartxref\n251\n%%EOF\n"
    )
    assert client.get(url, headers=h["sales_b"]).status_code == 404
    assert client.get(url, headers=h["warehouse"]).status_code == 403
    assert confirm(client, m2, order).status_code == 200
    assert (
        client.post(
            f"{API}/business-files/sales_order/{order['id']}",
            headers=h["sales_a"],
            files={"file": ("new.txt", b"TEST", "text/plain")},
        ).status_code
        == 409
    )


def test_duplicate_order_edit_rolls_back_header_lines_and_audit(client, m2):
    data, first = create(client, m2)
    _, second = create(client, m2)
    body = {k: v for k, v in data.items() if k != "request_id"}
    body.update(code=second["code"], version=first["version"], notes="不应保存")
    h = m2[1]["sales_a"]
    audit = client.get(f"{API}/sales-orders/{first['id']}/audit", headers=h).json()
    assert (
        client.put(
            f"{API}/sales-orders/{first['id']}", headers=h, json=body
        ).status_code
        == 409
    )
    assert client.get(f"{API}/sales-orders/{first['id']}", headers=h).json() == first
    assert (
        client.get(f"{API}/sales-orders/{first['id']}/audit", headers=h).json() == audit
    )


def test_price_scope_applies_to_writes_uploads_and_creation(client, m2, db):
    data, order = create(client, m2, "sales_b", "B")
    emp = db.get(Employee, uuid.UUID(m2[0]["sales_a"]["employee_id"]))
    broad = Role(
        name="测试跨客户编辑",
        permissions=["customers.read", "orders.read", "orders.create", "orders.update"],
        customer_scope="all",
    )
    narrow = Role(
        name="测试本人价格", permissions=["orders.price"], customer_scope="own"
    )
    for role in db.exec(
        select(Role).join(EmployeeRole).where(col(EmployeeRole.employee_id) == emp.id)
    ).all():
        role.permissions = [p for p in role.permissions if p != "orders.price"]
        db.add(role)
    db.add(broad)
    db.add(narrow)
    db.flush()
    db.add(EmployeeRole(employee_id=emp.id, role_id=broad.id))
    db.add(EmployeeRole(employee_id=emp.id, role_id=narrow.id))
    db.commit()
    h = m2[1]["sales_a"]
    assert client.get(f"{API}/sales-orders/{order['id']}", headers=h).status_code == 200
    assert (
        client.get(f"{API}/sales-orders/{order['id']}/pricing", headers=h).status_code
        == 404
    )
    body = {k: v for k, v in data.items() if k != "request_id"}
    body["version"] = order["version"]
    assert (
        client.put(
            f"{API}/sales-orders/{order['id']}", headers=h, json=body
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"{API}/business-files/sales_order/{order['id']}",
            headers=h,
            files={"file": ("test.txt", b"TEST", "text/plain")},
        ).status_code
        == 404
    )
    other = payload(m2, "B")
    assert client.post(f"{API}/sales-orders/", headers=h, json=other).status_code == 404


def test_cancel_draft_audits_without_tasks_and_replay_cancel_is_safe(client, m2):
    _, order = create(client, m2)
    h = m2[1]["sales_a"]
    url = f"{API}/sales-orders/{order['id']}/cancel"
    body = {"version": order["version"], "reason": "测试草稿取消"}
    r = client.post(url, headers=h, json=body)
    assert r.status_code == 200 and r.json()["tasks"] == []
    assert client.post(url, headers=h, json=body).json() == r.json()
    actions = [
        a["action"]
        for a in client.get(f"{API}/sales-orders/{order['id']}/audit", headers=h).json()
    ]
    assert actions.count("order.cancel") == 1 and "order.create" in actions


def test_customer_changes_do_not_rewrite_confirmed_snapshot_but_access_moves(
    client, m2
):
    _, order = create(client, m2)
    order = confirm(client, m2, order).json()
    h = m2[1]
    c = next(c for c in m2[3] if c["id"] == order["customer_id"])
    body = {
        k: v
        for k, v in c.items()
        if k not in {"id", "created_by", "created_at", "updated_at"}
    }
    body.update(
        name="客户新名称",
        sales_employee_id=m2[0]["sales_b"]["employee_id"],
        technical_employee_id=m2[0]["tech_b"]["employee_id"],
    )
    assert (
        client.put(
            f"{API}/customers/{c['id']}", headers=h["admin"], json=body
        ).status_code
        == 200
    )
    assert (
        client.get(
            f"{API}/sales-orders/{order['id']}", headers=h["sales_a"]
        ).status_code
        == 404
    )
    new = client.get(f"{API}/sales-orders/{order['id']}", headers=h["sales_b"]).json()
    assert (
        new["customer_name"] == order["customer_name"]
        and new["sales_employee_id"] == order["sales_employee_id"]
    )


def test_dictionary_crud_and_catalog_filters(client, m2):
    h = m2[1]
    unit = client.post(
        f"{API}/catalog/dictionaries/units", headers=h["admin"], json={"name": "测试桶"}
    ).json()
    assert (
        client.put(
            f"{API}/catalog/dictionaries/units/{unit['id']}",
            headers=h["admin"],
            json={"name": "测试桶", "is_active": False},
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"{API}/catalog/dictionaries/units",
            headers=h["admin"],
            json={"name": "测试桶"},
        ).status_code
        == 409
    )
    assert (
        client.get(
            f"{API}/catalog/items",
            headers=h["sales_a"],
            params={"search": "DEMO-RAW", "sellable": True},
        ).json()["count"]
        == 0
    )
    assert (
        client.get(
            f"{API}/catalog/items",
            headers=h["sales_a"],
            params={"sellable": True, "limit": 1},
        ).json()["count"]
        == 2
    )


def test_amount_overflow_and_computed_amount_injection_rejected(client, m2):
    data = payload(m2)
    data["lines"][0].update(quantity="9999999999.9999", unit_price="9999999999.9999")
    assert (
        client.post(
            f"{API}/sales-orders/", headers=m2[1]["sales_a"], json=data
        ).status_code
        == 422
    )
    data = payload(m2)
    data["total_amount"] = "0.01"
    assert (
        client.post(
            f"{API}/sales-orders/", headers=m2[1]["sales_a"], json=data
        ).status_code
        == 422
    )


def test_concurrent_create_replay_creates_one_order_and_two_lines(client, m2, db):
    data = payload(m2)

    def post(_):
        return client.post(f"{API}/sales-orders/", headers=m2[1]["sales_a"], json=data)

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(post, range(2)))
    assert all(r.status_code == 200 for r in responses)
    assert responses[0].json()["id"] == responses[1].json()["id"]
    assert len(db.exec(select(SalesOrder)).all()) == 1


def test_cancel_receive_race_serializes_without_orphan_tasks(client, m2, db):
    _, order = create(client, m2)
    order = confirm(client, m2, order).json()
    task = next(t for t in order["tasks"] if t["kind"] == "warehouse")

    def action(kind):
        if kind == "cancel":
            return client.post(
                f"{API}/sales-orders/{order['id']}/cancel",
                headers=m2[1]["sales_a"],
                json={"version": order["version"], "reason": "并发取消测试"},
            ).status_code
        return client.post(
            f"{API}/department-tasks/{task['id']}/receive", headers=m2[1]["warehouse"]
        ).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = list(pool.map(action, ["cancel", "receive"]))
    assert sorted(statuses) == [200, 409]
    db.expire_all()
    final = db.get(SalesOrder, uuid.UUID(order["id"]))
    tasks = db.exec(select(FulfillmentTask)).all()
    assert len(tasks) == 2
    if final.status == "cancelled":
        assert all(t.status == "cancelled" for t in tasks)
    else:
        assert final.status == "confirmed" and any(
            t.status == "received" for t in tasks
        )
