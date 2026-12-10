import uuid
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal

from sqlalchemy import text
from sqlmodel import col, select

from app.modules.finance.models import FinancialBusiness, Payment
from app.modules.organization.models import EmployeeRole, Role
from tests.test_m1 import demo as base_demo  # noqa: F401
from tests.test_m2 import m2 as base_m2  # noqa: F401
from tests.test_m2 import payload
from tests.test_m3_1 import stock as stock_base  # noqa: F401
from tests.test_m4_1 import change, quantity, shipment
from tests.test_m4_1 import shipping as base_shipping  # noqa: F401

shipping = base_shipping
API = "/api/v1"


def businesses(client, shipping):
    response = client.get(f"{API}/finance/business/", headers=shipping[0][1]["finance"])
    assert response.status_code == 200, response.text
    return response.json()["data"]


def confirm_business(client, shipping, obj):
    response = client.post(
        f"{API}/finance/business/{obj['id']}/confirm",
        headers=shipping[0][1]["finance"],
        json={"version": obj["version"]},
    )
    assert response.status_code == 200, response.text
    return response.json()


def payment(client, shipping, obj, amount="500", expense=False):
    data = {
        "code": f"PAY-{uuid.uuid4().hex[:10]}",
        "request_id": str(uuid.uuid4()),
        "business_id": None if expense else obj["id"],
        "expense_id": obj["id"] if expense else None,
        "direction": "payment" if expense else "receipt",
        "amount": amount,
        "currency": "CNY",
        "paid_on": "2026-12-10",
        "method": "测试银行转账记录",
        "counterparty": "测试往来方",
        "notes": "测试收付款，非银行操作",
    }
    response = client.post(
        f"{API}/finance/payments/", headers=shipping[0][1]["finance"], json=data
    )
    return data, response


def payment_action(client, shipping, obj, action="confirm", reason=""):
    return client.post(
        f"{API}/finance/payments/{obj['id']}/{action}",
        headers=shipping[0][1]["finance"],
        json={"version": obj["version"], "reason": reason},
    )


def expense(client, shipping, amount="123.45"):
    stock, _ = shipping
    department = client.get(
        f"{API}/finance/options", headers=stock[1]["finance"]
    ).json()["departments"][0]
    data = {
        "code": f"EXP-{uuid.uuid4().hex[:10]}",
        "request_id": str(uuid.uuid4()),
        "category": "测试独立行政费用",
        "occurred_on": "2026-12-10",
        "amount": amount,
        "currency": "CNY",
        "department_id": department["id"],
        "counterparty": "测试服务往来方",
        "notes": "=测试独立部门费用",
        "customer_id": None,
        "order_id": None,
        "work_order_id": None,
    }
    return data, client.post(
        f"{API}/finance/expenses/", headers=stock[1]["finance"], json=data
    )


def test_financial_1200_800_split_receipts_and_real_balances(client, shipping):
    stock, order = shipping
    _, a = shipment(client, shipping)
    a = change(client, shipping, a.json()).json()
    assert change(client, shipping, a).status_code == 200
    first = businesses(client, shipping)
    assert (
        len(first) == 1
        and Decimal(first[0]["amount"]) == 1200
        and first[0]["status"] == "pending"
    )
    assert "NOT_ACCOUNTING" in first[0]["policy"]
    assert payment(client, shipping, first[0])[1].status_code == 409
    first = confirm_business(client, shipping, first[0])
    assert Decimal(first["outstanding"]) == 1200
    data, p = payment(client, shipping, first)
    assert p.status_code == 200, p.text
    p = p.json()
    assert (
        client.post(
            f"{API}/finance/payments/", headers=stock[1]["finance"], json=data
        ).json()["id"]
        == p["id"]
    )
    assert payment_action(client, shipping, p).status_code == 200
    assert payment_action(client, shipping, p).status_code == 200
    detail = client.get(
        f"{API}/finance/business/{first['id']}", headers=stock[1]["finance"]
    ).json()
    assert Decimal(detail["paid"]) == 500 and Decimal(detail["outstanding"]) == 700
    _, p = payment(client, shipping, first, "700")
    assert payment_action(client, shipping, p.json()).status_code == 200
    _, b = shipment(client, shipping, "8")
    b = change(client, shipping, b.json()).json()
    rows = businesses(client, shipping)
    assert sum(Decimal(r["amount"]) for r in rows) == 2000
    second = next(r for r in rows if r["shipment_id"] == b["id"])
    assert Decimal(second["amount"]) == 800
    pending_csv = client.get(
        f"{API}/finance/export",
        headers=stock[1]["finance"],
        params={"kind": "business", "search": order["code"], "status": "pending"},
    )
    assert (
        pending_csv.status_code == 200
        and b["code"] in pending_csv.text
        and a["code"] not in pending_csv.text
    )
    second = confirm_business(client, shipping, second)
    _, p = payment(client, shipping, second, "800")
    assert payment_action(client, shipping, p.json()).status_code == 200
    summary = client.get(f"{API}/finance/summary", headers=stock[1]["finance"]).json()
    assert (
        Decimal(summary["confirmed_amount"])
        == Decimal(summary["received_amount"])
        == 2000
    )
    assert (
        Decimal(summary["outstanding_amount"]) == 0 and quantity(client, shipping) == 0
    )
    assert (
        change(client, shipping, b, "reverse", "财务已确认禁止普通冲销").status_code
        == 409
    )
    states = client.get(
        f"{API}/sales-orders/{order['id']}/finance-status", headers=stock[1]["sales_a"]
    ).json()
    assert states["confirmed"] == 2 and "amount" not in str(states)


def test_pending_source_reversal_cancels_finance_and_preserves_history(
    client, shipping
):
    _, a = shipment(client, shipping)
    a = change(client, shipping, a.json()).json()
    record = businesses(client, shipping)[0]
    assert (
        change(client, shipping, a, "reverse", "尚未交接且待财务时冲销").status_code
        == 200
    )
    assert businesses(client, shipping)[0]["status"] == "cancelled"
    assert quantity(client, shipping) == 20
    assert (
        client.post(
            f"{API}/finance/business/{record['id']}/confirm",
            headers=shipping[0][1]["finance"],
            json={"version": 2},
        ).status_code
        == 409
    )


def test_competing_receipts_cap_and_append_only_payment_reversal(client, shipping):
    _, a = shipment(client, shipping)
    change(client, shipping, a.json())
    business = confirm_business(client, shipping, businesses(client, shipping)[0])
    _, a = payment(client, shipping, business, "700")
    _, b = payment(client, shipping, business, "700")
    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = list(
            pool.map(
                lambda p: payment_action(client, shipping, p).status_code,
                [a.json(), b.json()],
            )
        )
    assert sorted(statuses) == [200, 409]
    paid = client.get(
        f"{API}/finance/payments/", headers=shipping[0][1]["finance"]
    ).json()["data"]
    original = next(p for p in paid if p["status"] == "confirmed")
    reverse = payment_action(
        client, shipping, original, "reverse", "测试记录纠错，不是银行退款"
    )
    assert reverse.status_code == 200, reverse.text
    assert reverse.json()["reversal_of"] == original["id"]
    assert (
        payment_action(client, shipping, original, "reverse", "重复操作").json()["id"]
        == reverse.json()["id"]
    )
    detail = client.get(
        f"{API}/finance/business/{business['id']}", headers=shipping[0][1]["finance"]
    ).json()
    assert Decimal(detail["paid"]) == 0 and Decimal(detail["outstanding"]) == 1200


def test_independent_expense_payment_precision_and_authorized_export(client, shipping):
    stock, _ = shipping
    data, r = expense(client, shipping)
    assert r.status_code == 200, r.text
    obj = r.json()
    assert obj["order_id"] is None and obj["customer_id"] is None
    assert (
        client.post(
            f"{API}/finance/expenses/", headers=stock[1]["finance"], json=data
        ).json()["id"]
        == obj["id"]
    )
    confirm = client.post(
        f"{API}/finance/expenses/{obj['id']}/confirm",
        headers=stock[1]["finance"],
        json={"version": obj["version"]},
    )
    assert confirm.status_code == 200, confirm.text
    _, p = payment(client, shipping, obj, "123.45", expense=True)
    assert p.status_code == 200, p.text
    assert payment_action(client, shipping, p.json()).status_code == 200
    detail = client.get(
        f"{API}/finance/expenses/{obj['id']}", headers=stock[1]["finance"]
    ).json()
    assert (
        Decimal(detail["paid"]) == Decimal("123.45")
        and Decimal(detail["outstanding"]) == 0
    )
    assert payment(client, shipping, obj, "0.01", expense=True)[1].status_code == 409
    export = client.get(
        f"{API}/finance/export",
        headers=stock[1]["finance"],
        params={"kind": "expenses", "search": obj["code"]},
    )
    assert export.status_code == 200 and "'=测试独立部门费用" in export.text
    for amount in ("0", "-1", "NaN", "Infinity", "0.001", "10000000000000000.00"):
        assert expense(client, shipping, amount)[1].status_code == 422


def test_partition_rounding_tail_and_reissue_after_last_reversal(client, shipping):
    stock, _ = shipping
    data = payload(stock[:4])
    data["lines"] = [dict(data["lines"][0], quantity="3", unit_price="0.335")]
    order = client.post(
        f"{API}/sales-orders/", headers=stock[1]["sales_a"], json=data
    ).json()
    order = client.post(
        f"{API}/sales-orders/{order['id']}/confirm",
        headers=stock[1]["sales_a"],
        json={"version": order["version"]},
    ).json()
    for _ in range(3):
        _, r = shipment(client, shipping, "1", order)
        last = change(client, shipping, r.json()).json()
    rows = [b for b in businesses(client, shipping) if b["order_id"] == order["id"]]
    assert sorted(Decimal(b["amount"]) for b in rows) == [
        Decimal("0.33"),
        Decimal("0.34"),
        Decimal("0.34"),
    ]
    assert sum(Decimal(b["amount"]) for b in rows) == Decimal("1.01")
    assert (
        change(client, shipping, last, "reverse", "最后一批合法冲销后重发").status_code
        == 200
    )
    _, r = shipment(client, shipping, "1", order)
    assert change(client, shipping, r.json()).status_code == 200
    active = [
        b
        for b in businesses(client, shipping)
        if b["order_id"] == order["id"] and b["status"] != "cancelled"
    ]
    assert sum(Decimal(b["amount"]) for b in active) == Decimal("1.01")


def test_finance_insert_failure_rolls_back_shipping_stock_and_event(
    client, shipping, db
):
    _, r = shipment(client, shipping)
    obj = r.json()
    db.exec(
        text(
            "CREATE FUNCTION m43_fail_finance() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'test financial rollback' USING ERRCODE='23514'; END $$"
        )
    )
    db.exec(
        text(
            "CREATE TRIGGER m43_fail_finance BEFORE INSERT ON financialallocation FOR EACH ROW EXECUTE FUNCTION m43_fail_finance()"
        )
    )
    db.commit()
    try:
        assert change(client, shipping, obj).status_code == 409
        db.expire_all()
        assert quantity(client, shipping) == 20
        assert db.exec(select(FinancialBusiness)).all() == []
        assert (
            client.get(
                f"{API}/shipments/{obj['id']}", headers=shipping[0][1]["warehouse"]
            ).json()["status"]
            == "draft"
        )
    finally:
        db.exec(text("DROP TRIGGER m43_fail_finance ON financialallocation"))
        db.exec(text("DROP FUNCTION m43_fail_finance()"))
        db.commit()
    assert change(client, shipping, obj).status_code == 200


def test_financial_sensitive_paths_audit_attachments_and_export_scope(
    client, shipping, db
):
    stock, _ = shipping
    _, a = shipment(client, shipping)
    change(client, shipping, a.json())
    obj = businesses(client, shipping)[0]
    customer_id = shipping[1]["customer_id"]
    assert (
        client.get(
            f"{API}/finance/business/",
            headers=stock[1]["finance"],
            params={"customer_id": customer_id},
        ).json()["count"]
        == 1
    )
    assert (
        client.get(
            f"{API}/finance/business/",
            headers=stock[1]["finance"],
            params={"customer_id": str(uuid.uuid4())},
        ).json()["count"]
        == 0
    )
    assert (
        client.get(
            f"{API}/shipments/",
            headers=stock[1]["sales_a"],
            params={"customer_id": customer_id},
        ).json()["count"]
        == 1
    )
    assert (
        client.get(
            f"{API}/shipments/",
            headers=stock[1]["sales_b"],
            params={"customer_id": customer_id},
        ).json()["count"]
        == 0
    )
    upload = client.post(
        f"{API}/business-files/finance_business/{obj['id']}",
        headers=stock[1]["finance"],
        files={"file": ("业务凭证.txt", b"test financial proof", "text/plain")},
    )
    assert upload.status_code == 200, upload.text
    for role in ("warehouse", "sales_a", "production"):
        h = stock[1][role]
        for path in (
            "/finance/business/",
            "/finance/summary",
            "/finance/export",
            "/finance/payments/",
        ):
            assert client.get(API + path, headers=h).status_code == 403
        assert client.get(
            f"{API}/business-files/download/{upload.json()['id']}/content", headers=h
        ).status_code in (403, 404)
    audit_role = Role(
        name="测试仓库审计不含财务", permissions=["audit.read"], customer_scope="all"
    )
    db.add(audit_role)
    db.flush()
    db.add(
        EmployeeRole(
            employee_id=uuid.UUID(stock[0]["warehouse"]["employee_id"]),
            role_id=audit_role.id,
        )
    )
    db.commit()
    audit = client.get(f"{API}/enterprise/audit", headers=stock[1]["warehouse"]).json()
    assert all(
        a["object_type"] not in ("finance_business", "payment", "expense")
        for a in audit
    )
    assert (
        client.get(f"{API}/inventory/balances", headers=stock[1]["finance"]).status_code
        == 403
    )
    assert (
        client.get(
            f"{API}/production/work-orders", headers=stock[1]["finance"]
        ).status_code
        == 403
    )


def test_read_grant_financial_scope_export_and_concurrent_confirmation_reversal(
    client, shipping, db
):
    from sqlmodel import delete

    stock, order = shipping
    _, r = shipment(client, shipping)
    shipped = change(client, shipping, r.json()).json()
    business = businesses(client, shipping)[0]
    with ThreadPoolExecutor(max_workers=2) as pool:
        finance = pool.submit(
            client.post,
            f"{API}/finance/business/{business['id']}/confirm",
            headers=stock[1]["finance"],
            json={"version": 1},
        )
        reverse = pool.submit(
            change, client, shipping, shipped, "reverse", "并发财务确认与来源撤销"
        )
        statuses = sorted([finance.result().status_code, reverse.result().status_code])
    assert statuses == [200, 409]
    assert quantity(client, shipping) in (8, 20)
    employee_id = uuid.UUID(stock[0]["finance"]["employee_id"])
    db.exec(delete(EmployeeRole).where(col(EmployeeRole.employee_id) == employee_id))
    role = Role(
        name="测试指定客户财务只读导出",
        permissions=["finance.read", "finance.export", "finance.confirm"],
        customer_scope="granted",
    )
    db.add(role)
    db.flush()
    db.add(EmployeeRole(employee_id=employee_id, role_id=role.id))
    db.commit()
    assert (
        client.put(
            f"{API}/customers/{order['customer_id']}/grants",
            headers=stock[1]["admin"],
            json={"employee_id": str(employee_id), "access": "read"},
        ).status_code
        == 200
    )
    assert (
        client.get(
            f"{API}/finance/business/{business['id']}", headers=stock[1]["finance"]
        ).status_code
        == 200
    )
    exported = client.get(f"{API}/finance/export", headers=stock[1]["finance"])
    assert exported.status_code == 200 and shipped["code"] in exported.text
    assert (
        client.post(
            f"{API}/finance/business/{business['id']}/confirm",
            headers=stock[1]["finance"],
            json={"version": 1},
        ).status_code
        == 404
    )
    assert (
        client.get(
            f"{API}/finance/business/",
            headers=stock[1]["finance"],
            params={"search": "NO-ACCESS"},
        ).json()["count"]
        == 0
    )


def test_payment_audit_failure_rolls_back_confirmation_and_outstanding(
    client, shipping, db
):
    _, r = shipment(client, shipping)
    change(client, shipping, r.json())
    business = confirm_business(client, shipping, businesses(client, shipping)[0])
    _, p = payment(client, shipping, business, "500")
    obj = p.json()
    db.exec(
        text(
            "CREATE FUNCTION m43_fail_payment_audit() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN IF NEW.action='payment.confirm' THEN RAISE EXCEPTION 'test rollback' USING ERRCODE='23514'; END IF; RETURN NEW; END $$"
        )
    )
    db.exec(
        text(
            "CREATE TRIGGER m43_fail_payment_audit BEFORE INSERT ON auditlog FOR EACH ROW EXECUTE FUNCTION m43_fail_payment_audit()"
        )
    )
    db.commit()
    try:
        assert payment_action(client, shipping, obj).status_code == 409
        db.expire_all()
        assert db.get(Payment, uuid.UUID(obj["id"])).status == "draft"
        current = client.get(
            f"{API}/finance/business/{business['id']}",
            headers=shipping[0][1]["finance"],
        ).json()
        assert Decimal(current["paid"]) == 0 and Decimal(current["outstanding"]) == 1200
    finally:
        db.exec(text("DROP TRIGGER m43_fail_payment_audit ON auditlog"))
        db.exec(text("DROP FUNCTION m43_fail_payment_audit()"))
        db.commit()
    assert payment_action(client, shipping, obj).status_code == 200


def test_expense_read_does_not_grant_payment_details_files_or_audit(
    client, shipping, db
):
    from sqlmodel import delete

    stock, _ = shipping
    _, r = expense(client, shipping)
    obj = r.json()
    client.post(
        f"{API}/finance/expenses/{obj['id']}/confirm",
        headers=stock[1]["finance"],
        json={"version": obj["version"]},
    )
    _, p = payment(client, shipping, obj, "123.45", expense=True)
    pay_record = p.json()
    upload = client.post(
        f"{API}/business-files/payment/{pay_record['id']}",
        headers=stock[1]["finance"],
        files={"file": ("付款凭证.txt", b"financial proof", "text/plain")},
    )
    assert upload.status_code == 200, upload.text
    employee = uuid.UUID(stock[0]["finance"]["employee_id"])
    db.exec(delete(EmployeeRole).where(col(EmployeeRole.employee_id) == employee))
    role = Role(
        name="测试仅费用查询无收付明细",
        permissions=["expenses.read", "audit.read"],
        customer_scope="all",
    )
    db.add(role)
    db.flush()
    db.add(EmployeeRole(employee_id=employee, role_id=role.id))
    db.commit()
    assert (
        client.get(
            f"{API}/finance/expenses/{obj['id']}", headers=stock[1]["finance"]
        ).status_code
        == 200
    )
    assert (
        client.get(f"{API}/finance/payments/", headers=stock[1]["finance"]).status_code
        == 403
    )
    assert (
        client.get(
            f"{API}/finance/audit/payment/{pay_record['id']}",
            headers=stock[1]["finance"],
        ).status_code
        == 403
    )
    assert (
        client.get(
            f"{API}/business-files/download/{upload.json()['id']}/content",
            headers=stock[1]["finance"],
        ).status_code
        == 403
    )
    audit = client.get(f"{API}/enterprise/audit", headers=stock[1]["finance"]).json()
    assert all(row["object_type"] != "payment" for row in audit)


def test_payment_actions_intersect_read_scope_across_multiple_roles(
    client, shipping, db
):
    from sqlmodel import delete

    stock, _ = shipping
    wh_id = uuid.UUID(stock[0]["warehouse"]["employee_id"])
    writer = Role(
        name="测试仓库自录费用",
        permissions=["expenses.read", "expenses.create"],
        customer_scope="own",
    )
    db.add(writer)
    db.flush()
    db.add(EmployeeRole(employee_id=wh_id, role_id=writer.id))
    db.commit()
    context = client.get(
        f"{API}/enterprise/context", headers=stock[1]["warehouse"]
    ).json()
    data = {
        "code": f"OTHER-{uuid.uuid4().hex[:8]}",
        "request_id": str(uuid.uuid4()),
        "category": "测试其他员工费用",
        "occurred_on": "2026-12-10",
        "amount": "123.45",
        "department_id": context["department"]["id"],
        "notes": "授权范围组合验证",
        "currency": "CNY",
    }
    obj = client.post(
        f"{API}/finance/expenses/", headers=stock[1]["warehouse"], json=data
    ).json()
    assert obj["handler_id"] == str(wh_id)
    assert (
        client.post(
            f"{API}/finance/expenses/{obj['id']}/confirm",
            headers=stock[1]["finance"],
            json={"version": 1},
        ).status_code
        == 200
    )
    _, draft = payment(client, shipping, obj, "10", expense=True)
    draft = draft.json()
    _, confirmed = payment(client, shipping, obj, "20", expense=True)
    confirmed = payment_action(client, shipping, confirmed.json()).json()
    employee = uuid.UUID(stock[0]["finance"]["employee_id"])
    db.exec(delete(EmployeeRole).where(col(EmployeeRole.employee_id) == employee))
    for name, permissions, scope in [
        ("测试财务只读本人", ["finance.read"], "own"),
        ("测试财务付款全局", ["finance.payment", "expenses.read"], "all"),
    ]:
        role = Role(name=name, permissions=permissions, customer_scope=scope)
        db.add(role)
        db.flush()
        db.add(EmployeeRole(employee_id=employee, role_id=role.id))
    db.commit()
    assert (
        client.get(
            f"{API}/finance/expenses/{obj['id']}", headers=stock[1]["finance"]
        ).status_code
        == 200
    )
    assert (
        client.get(
            f"{API}/finance/payments/",
            headers=stock[1]["finance"],
            params={"expense_id": obj["id"]},
        ).json()["count"]
        == 0
    )
    assert payment(client, shipping, obj, "5", expense=True)[1].status_code == 404
    assert payment_action(client, shipping, draft).status_code == 404
    assert (
        payment_action(
            client, shipping, confirmed, "reverse", "不能以全局付款动作绕过本人只读范围"
        ).status_code
        == 404
    )
