import uuid
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal

import pytest
from sqlalchemy import text
from sqlmodel import col, select

from app.demo_m4 import seed_m4
from app.modules.inventory.models import StockDocument, StockLedger
from app.modules.shipping.models import ShippingEvent
from tests.test_m1 import demo as base_demo  # noqa: F401
from tests.test_m2 import m2 as base_m2  # noqa: F401
from tests.test_m2 import payload
from tests.test_m3_1 import doc, post
from tests.test_m3_1 import stock as stock_base  # noqa: F401

API = "/api/v1"


@pytest.fixture
def shipping(stock_base, client, db):  # noqa: F811
    seed_m4(db)
    data = payload(stock_base[:4])
    data["lines"] = [dict(data["lines"][0], quantity="20", unit_price="100")]
    order = client.post(
        f"{API}/sales-orders/", headers=stock_base[1]["sales_a"], json=data
    ).json()
    result = client.post(
        f"{API}/sales-orders/{order['id']}/confirm",
        headers=stock_base[1]["sales_a"],
        json={"version": order["version"]},
    )
    assert result.status_code == 200, result.text
    order = result.json()
    _, initial = doc(
        client,
        stock_base,
        lines=[{"item_id": order["lines"][0]["item_id"], "quantity": "20"}],
    )
    assert post(client, stock_base, initial).status_code == 200
    yield stock_base, order


def shipment(client, shipping, quantity="12", order=None):
    stock, base_order = shipping
    order = order or base_order
    data = {
        "code": f"SHIP-{uuid.uuid4().hex[:10]}",
        "request_id": str(uuid.uuid4()),
        "order_id": order["id"],
        "warehouse_id": next(w["id"] for w in stock[4] if w["code"] == "M3-RAW"),
        "shipping_date": "2026-12-10",
        "notes": "仅测试发货",
        "lines": [{"order_line_id": order["lines"][0]["id"], "quantity": quantity}],
    }
    result = client.post(f"{API}/shipments/", headers=stock[1]["warehouse"], json=data)
    return data, result


def change(client, shipping, obj, action="confirm", reason=""):
    return client.post(
        f"{API}/shipments/{obj['id']}/actions/{action}",
        headers=shipping[0][1]["warehouse"],
        json={"version": obj["version"], "reason": reason},
    )


def fulfillment(client, shipping):
    return client.get(
        f"{API}/sales-orders/{shipping[1]['id']}/fulfillment",
        headers=shipping[0][1]["sales_a"],
    ).json()


def quantity(client, shipping):
    item_id = shipping[1]["lines"][0]["item_id"]
    return sum(
        (
            Decimal(b["quantity"])
            for b in client.get(
                f"{API}/inventory/balances", headers=shipping[0][1]["warehouse"]
            ).json()["data"]
            if b["item_id"] == item_id
        ),
        Decimal("0"),
    )


def test_twenty_units_partial_fulfillment_replay_and_reversal(client, shipping, db):
    stock, order = shipping
    data, first = shipment(client, shipping)
    assert first.status_code == 200, first.text
    first = first.json()
    assert (
        client.post(
            f"{API}/shipments/", headers=stock[1]["warehouse"], json=data
        ).json()["id"]
        == first["id"]
    )
    assert quantity(client, shipping) == 20
    result = change(client, shipping, first)
    assert result.status_code == 200, result.text
    assert quantity(client, shipping) == 8
    assert (
        change(client, shipping, first).status_code == 200
        and quantity(client, shipping) == 8
    )
    view = fulfillment(client, shipping)
    assert (
        view["status"] == "partial"
        and Decimal(view["lines"][0]["shipped"]) == 12
        and Decimal(view["lines"][0]["remaining"]) == 8
    )
    assert shipment(client, shipping, "9")[1].status_code == 409
    _, second = shipment(client, shipping, "8")
    second = second.json()
    assert change(client, shipping, second).status_code == 200
    assert (
        quantity(client, shipping) == 0
        and fulfillment(client, shipping)["status"] == "completed"
    )
    assert shipment(client, shipping, "1")[1].status_code == 409
    assert (
        change(
            client, shipping, dict(first, version=2), "reverse", "顺序冲销保护"
        ).status_code
        == 409
    )
    result = change(
        client, shipping, dict(second, version=2), "reverse", "尚未交物流，测试纠错"
    )
    assert result.status_code == 200, result.text
    assert (
        quantity(client, shipping) == 8
        and Decimal(fulfillment(client, shipping)["lines"][0]["reversed"]) == 8
    )
    assert (
        change(client, shipping, dict(second, version=2), "reverse", "重放").status_code
        == 200
    )
    assert (
        client.get(f"{API}/inventory/reconcile", headers=stock[1]["warehouse"]).json()[
            "differences"
        ]
        == []
    )
    assert (
        len(
            db.exec(
                select(StockLedger).where(
                    col(StockLedger.business_type) == "sales_issue"
                )
            ).all()
        )
        == 2
    )
    assert len(db.exec(select(ShippingEvent)).all()) == 3
    assert (
        client.post(
            f"{API}/sales-orders/{order['id']}/cancel",
            headers=stock[1]["sales_a"],
            json={"version": order["version"], "reason": "非法取消发货订单"},
        ).status_code
        == 409
    )


def test_two_orders_compete_for_actual_inventory(client, shipping):
    stock, _ = shipping
    data = payload(stock[:4])
    data["lines"] = [dict(data["lines"][0], quantity="20", unit_price="100")]
    second_order = client.post(
        f"{API}/sales-orders/", headers=stock[1]["sales_a"], json=data
    ).json()
    second_order = client.post(
        f"{API}/sales-orders/{second_order['id']}/confirm",
        headers=stock[1]["sales_a"],
        json={"version": second_order["version"]},
    ).json()
    _, a = shipment(client, shipping, "12")
    _, b = shipment(client, shipping, "12", second_order)
    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = list(
            pool.map(
                lambda d: change(client, shipping, d).status_code, [a.json(), b.json()]
            )
        )
    assert sorted(statuses) == [200, 409] and quantity(client, shipping) == 8


def test_same_order_competing_shipments_and_duplicate_confirm(client, shipping):
    _, a = shipment(client, shipping, "12")
    _, b = shipment(client, shipping, "12")
    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = list(
            pool.map(
                lambda d: change(client, shipping, d).status_code, [a.json(), b.json()]
            )
        )
    assert sorted(statuses) == [200, 409] and quantity(client, shipping) == 8
    _, last = shipment(client, shipping, "8")
    last = last.json()
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert list(
            pool.map(lambda _: change(client, shipping, last).status_code, range(2))
        ) == [200, 200]
    assert quantity(client, shipping) == 0


def test_shipping_event_failure_rolls_back_stock_document_fulfillment(
    client, shipping, db
):
    _, obj = shipment(client, shipping)
    obj = obj.json()
    db.exec(
        text(
            "CREATE FUNCTION m4_fail_event() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'test rollback' USING ERRCODE='23514'; END $$"
        )
    )
    db.exec(
        text(
            "CREATE TRIGGER m4_fail_event BEFORE INSERT ON shippingevent FOR EACH ROW EXECUTE FUNCTION m4_fail_event()"
        )
    )
    db.commit()
    try:
        assert change(client, shipping, obj).status_code == 409
        db.expire_all()
        assert quantity(client, shipping) == 20
        assert fulfillment(client, shipping)["status"] == "pending"
        assert (
            db.get(StockDocument, uuid.UUID(obj["stock_document_id"])).status == "draft"
        )
        assert (
            db.exec(
                select(StockLedger).where(
                    col(StockLedger.business_type) == "sales_issue"
                )
            ).all()
            == []
        )
    finally:
        db.exec(text("DROP TRIGGER m4_fail_event ON shippingevent"))
        db.exec(text("DROP FUNCTION m4_fail_event()"))
        db.commit()
    assert change(client, shipping, obj).status_code == 200


def test_shipping_permissions_snapshot_attachment_and_draft_cancel(client, shipping):
    stock, _ = shipping
    _, obj = shipment(client, shipping)
    obj = obj.json()
    assert not any(
        k in str(obj)
        for k in ("unit_price", "total_amount", "pricing_policy", "request_hash")
    )
    for role in ("sales_b", "production", "finance"):
        assert client.get(
            f"{API}/shipments/{obj['id']}", headers=stock[1][role]
        ).status_code in (403, 404)
    assert (
        client.get(
            f"{API}/shipments/",
            headers=stock[1]["sales_b"],
            params={"search": obj["code"]},
        ).json()["count"]
        == 0
    )
    upload = client.post(
        f"{API}/business-files/shipment/{obj['id']}",
        headers=stock[1]["warehouse"],
        files={"file": ("test.txt", b"test shipping", "text/plain")},
    )
    assert upload.status_code == 200, upload.text
    assert client.get(
        f"{API}/business-files/download/{upload.json()['id']}/content",
        headers=stock[1]["sales_b"],
    ).status_code in (403, 404)
    assert (
        change(client, shipping, obj, "cancel", "测试取消错误草稿").status_code == 200
    )
    assert quantity(client, shipping) == 20
    assert change(client, shipping, obj).status_code == 409


def test_read_only_customer_grant_and_denied_creation_options(client, shipping, db):
    from app.modules.organization.models import EmployeeRole, Role

    stock, order = shipping
    _, result = shipment(client, shipping)
    obj = result.json()
    role = Role(
        name="测试M4指定只读",
        permissions=["orders.read", "shipments.read", "audit.read"],
        customer_scope="granted",
    )
    db.add(role)
    db.flush()
    db.add(
        EmployeeRole(
            employee_id=uuid.UUID(stock[0]["finance"]["employee_id"]), role_id=role.id
        )
    )
    db.commit()
    assert (
        client.put(
            f"{API}/customers/{order['customer_id']}/grants",
            headers=stock[1]["admin"],
            json={"employee_id": stock[0]["finance"]["employee_id"], "access": "read"},
        ).status_code
        == 200
    )
    assert (
        client.get(
            f"{API}/shipments/{obj['id']}", headers=stock[1]["finance"]
        ).status_code
        == 200
    )
    assert (
        client.get(
            f"{API}/shipments/",
            headers=stock[1]["finance"],
            params={"search": obj["code"]},
        ).json()["count"]
        == 1
    )
    readonly_role = Role(
        name="测试M4不可操作仓库",
        permissions=["shipments.create"],
        customer_scope="granted",
    )
    db.add(readonly_role)
    db.flush()
    db.add(
        EmployeeRole(
            employee_id=uuid.UUID(stock[0]["production"]["employee_id"]),
            role_id=readonly_role.id,
        )
    )
    db.commit()
    opts = client.get(f"{API}/shipments/options", headers=stock[1]["production"])
    assert opts.status_code == 200 and opts.json() == {"orders": [], "warehouses": []}
