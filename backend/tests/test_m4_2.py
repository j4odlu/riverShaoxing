import ast
import subprocess
import sys
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

from sqlalchemy import text
from sqlmodel import col, select

from app.core.db import engine
from app.modules.customers.models import Customer
from app.modules.shipping.dispatch import scan_once
from app.modules.shipping.dispatch_models import DispatchDeadline, InboxNotice
from app.modules.shipping.models import ShippingEvent
from tests.test_m1 import demo as base_demo  # noqa: F401
from tests.test_m2 import m2 as base_m2  # noqa: F401
from tests.test_m3_1 import stock as stock_base  # noqa: F401
from tests.test_m4_1 import change, shipment
from tests.test_m4_1 import shipping as base_shipping  # noqa: F401

shipping = base_shipping
API = "/api/v1"


def ready(client, shipping):
    stock, order = shipping
    response = client.post(
        f"{API}/dispatch-tasks/ready",
        headers=stock[1]["warehouse"],
        json={
            "order_id": order["id"],
            "warehouse_id": next(w["id"] for w in stock[4] if w["code"] == "M3-RAW"),
        },
    )
    assert response.status_code == 200, response.text
    return response.json()


def tracking(client, shipping, obj, status="registered"):
    body = {
        "request_id": str(uuid.uuid4()),
        "carrier": "测试物流公司",
        "tracking_number": f"TR-{uuid.uuid4().hex[:10]}",
        "contact": "00000000000",
        "status": status,
        "shipping_at": "2026-12-10T10:00:00+08:00" if status == "in_transit" else None,
        "expected_at": None,
        "signed_at": None,
        "notes": "测试物流登记",
    }
    response = client.post(
        f"{API}/shipments/{obj['id']}/tracking",
        headers=shipping[0][1]["warehouse"],
        json=body,
    )
    assert response.status_code == 200, response.text
    return body, response.json()


def test_tracking_multi_waybill_history_permissions_and_handoff_guard(client, shipping):
    stock, _ = shipping
    _, result = shipment(client, shipping)
    obj = result.json()
    obj = change(client, shipping, obj).json()
    body, first = tracking(client, shipping, obj)
    _, second = tracking(client, shipping, obj)
    assert (
        len(
            client.get(
                f"{API}/shipments/{obj['id']}/tracking", headers=stock[1]["sales_a"]
            ).json()
        )
        == 2
    )
    assert (
        client.get(
            f"{API}/shipments/{obj['id']}/tracking", headers=stock[1]["sales_b"]
        ).status_code
        == 404
    )
    update = {k: v for k, v in body.items() if k != "request_id"}
    update.update(
        version=first["version"],
        reason="实际交接物流",
        status="in_transit",
        shipping_at="2026-12-10T10:00:00+08:00",
    )
    posted = client.put(
        f"{API}/tracking/{first['id']}", headers=stock[1]["warehouse"], json=update
    )
    assert posted.status_code == 200, posted.text
    assert posted.json()["handoff_at"]
    assert (
        client.put(
            f"{API}/tracking/{first['id']}", headers=stock[1]["warehouse"], json=update
        ).status_code
        == 409
    )
    update.update(
        version=2,
        status="exception",
        shipping_at=None,
        reason="物流信息纠错仍保留交接历史",
    )
    assert client.put(
        f"{API}/tracking/{first['id']}", headers=stock[1]["warehouse"], json=update
    ).json()["handoff_at"]
    assert (
        change(client, shipping, obj, "reverse", "已经交物流不允许简单冲销").status_code
        == 409
    )
    audit = client.get(
        f"{API}/tracking/{first['id']}/audit", headers=stock[1]["sales_a"]
    ).json()
    assert len(audit) == 3 and "request_hash" not in str(audit)
    upload = client.post(
        f"{API}/business-files/logistics/{first['id']}",
        headers=stock[1]["warehouse"],
        files={"file": ("物流凭证.txt", b"test logistics proof", "text/plain")},
    )
    assert upload.status_code == 200, upload.text
    assert (
        client.get(
            f"{API}/business-files/download/{upload.json()['id']}/content",
            headers=stock[1]["sales_a"],
        ).status_code
        == 200
    )
    assert (
        client.get(
            f"{API}/business-files/download/{upload.json()['id']}/content",
            headers=stock[1]["sales_b"],
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"{API}/shipments/{obj['id']}/tracking",
            headers=stock[1]["sales_a"],
            json=body,
        ).status_code
        == 403
    )


def test_twelve_hour_boundary_restart_and_dedupe(client, shipping, db):
    deadline = ready(client, shipping)
    due = datetime.fromisoformat(deadline["due_at"])
    assert scan_once(engine, due - timedelta(microseconds=1))["reminders"] == 0
    assert db.exec(select(InboxNotice)).all() == []
    # A fresh Python process builds a new engine and recovers the persisted deadline.
    code = (
        "from app.core.db import engine; from app.modules.shipping.dispatch import scan_once; from datetime import datetime; print(scan_once(engine,datetime.fromisoformat("
        + repr(due.isoformat())
        + ")))"
    )
    completed = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        check=True,
        timeout=15,
    )
    assert ast.literal_eval(completed.stdout.strip())["reminders"] == 1
    db.expire_all()
    notices = db.exec(select(InboxNotice)).all()
    assert len(notices) >= 2
    assert scan_once(engine, due + timedelta(hours=2))["reminders"] == 0
    assert len(db.exec(select(InboxNotice)).all()) == len(notices)
    row = db.get(DispatchDeadline, uuid.UUID(deadline["id"]))
    db.refresh(row)
    assert row.reminder_state == "sent" and row.attempts == 1
    shown = client.get(f"{API}/notices/", headers=shipping[0][1]["sales_a"]).json()
    assert len(shown) == 1 and shown[0]["kind"] == "shipment_overdue"
    assert client.post(
        f"{API}/notices/{shown[0]['id']}/read", headers=shipping[0][1]["sales_a"]
    ).json()["is_read"]


def test_completed_tasks_stop_and_reverse_restores_original_deadline(
    client, shipping, db
):
    deadline = ready(client, shipping)
    due = datetime.fromisoformat(deadline["due_at"])
    _, a = shipment(client, shipping)
    a = change(client, shipping, a.json()).json()
    assert scan_once(engine, due - timedelta(seconds=1))["reminders"] == 0
    _, b = shipment(client, shipping, "8")
    b = change(client, shipping, b.json()).json()
    assert scan_once(engine, due + timedelta(days=1))["reminders"] == 0
    db.expire_all()
    row = db.get(DispatchDeadline, uuid.UUID(deadline["id"]))
    assert row.state == "completed"
    assert (
        change(client, shipping, b, "reverse", "未交物流，恢复剩余履约").status_code
        == 200
    )
    again = ready(client, shipping)
    assert (
        again["ready_at"] == deadline["ready_at"]
        and again["due_at"] == deadline["due_at"]
    )
    assert scan_once(engine, due + timedelta(days=1))["reminders"] == 1


def test_failed_notification_retry_and_multi_worker_no_duplicates(client, shipping, db):
    deadline = ready(client, shipping)
    due = datetime.fromisoformat(deadline["due_at"])
    db.exec(
        text(
            "CREATE FUNCTION m42_fail_notice() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'test delivery failure' USING ERRCODE='23514'; END $$"
        )
    )
    db.exec(
        text(
            "CREATE TRIGGER m42_fail_notice BEFORE INSERT ON inboxnotice FOR EACH ROW EXECUTE FUNCTION m42_fail_notice()"
        )
    )
    db.commit()
    try:
        report = scan_once(engine, due)
        assert report["failed"] == 1 and report["reminders"] == 0
        db.expire_all()
        row = db.get(DispatchDeadline, uuid.UUID(deadline["id"]))
        assert row.reminder_state == "failed"
        assert db.exec(select(InboxNotice)).all() == []
    finally:
        db.exec(text("DROP TRIGGER m42_fail_notice ON inboxnotice"))
        db.exec(text("DROP FUNCTION m42_fail_notice()"))
        db.commit()
    with ThreadPoolExecutor(max_workers=2) as pool:
        reports = list(pool.map(lambda _: scan_once(engine, due), range(2)))
    assert sum(r["reminders"] for r in reports) == 1
    keys = [n.dedupe_key for n in db.exec(select(InboxNotice)).all()]
    assert len(keys) == len(set(keys)) >= 2


def test_shipping_events_and_current_customer_scope_for_notice(client, shipping, db):
    stock, order = shipping
    _, r = shipment(client, shipping)
    obj = change(client, shipping, r.json()).json()
    assert scan_once(engine)["events"] == 1
    assert scan_once(engine)["events"] == 0
    notices = client.get(f"{API}/notices/", headers=stock[1]["sales_a"]).json()
    assert len(notices) == 1
    customer = db.get(Customer, uuid.UUID(order["customer_id"]))
    customer.sales_employee_id = uuid.UUID(stock[0]["sales_b"]["employee_id"])
    db.add(customer)
    db.commit()
    assert client.get(f"{API}/notices/", headers=stock[1]["sales_a"]).json() == []
    assert (
        client.post(
            f"{API}/notices/{notices[0]['id']}/read", headers=stock[1]["sales_a"]
        ).status_code
        == 404
    )
    assert (
        client.get(
            f"{API}/shipments/{obj['id']}", headers=stock[1]["sales_a"]
        ).status_code
        == 404
    )
    assert (
        client.get(
            f"{API}/shipments/{obj['id']}", headers=stock[1]["sales_b"]
        ).status_code
        == 200
    )


def test_ready_requires_real_inventory_and_department_permission(client, shipping):
    stock, order = shipping
    warehouse = next(w for w in stock[4] if w["code"] == "M3-FG")
    body = {"order_id": order["id"], "warehouse_id": warehouse["id"]}
    assert (
        client.post(
            f"{API}/dispatch-tasks/ready", headers=stock[1]["warehouse"], json=body
        ).status_code
        == 409
    )
    assert (
        client.post(
            f"{API}/dispatch-tasks/ready", headers=stock[1]["sales_a"], json=body
        ).status_code
        == 403
    )
    assert (
        client.get(
            f"{API}/dispatch-tasks/",
            headers=stock[1]["sales_b"],
            params={"search": order["code"]},
        ).json()["count"]
        == 0
    )
    assert client.get(f"{API}/notices/", headers=stock[1]["production"]).json() == []


def test_poison_batch_does_not_starve_new_events_or_locked_orders(client, shipping, db):
    from app.models import get_datetime_utc
    from app.modules.organization.models import Employee
    from app.modules.sales.models import SalesOrder
    from tests.test_m2 import payload

    stock, order = shipping
    _, r = shipment(client, shipping, "1")
    poison = change(client, shipping, r.json()).json()
    data = payload(stock[:4], suffix="B")
    data["lines"] = [dict(data["lines"][0], quantity="1", unit_price="100")]
    normal = client.post(
        f"{API}/sales-orders/", headers=stock[1]["sales_b"], json=data
    ).json()
    normal = client.post(
        f"{API}/sales-orders/{normal['id']}/confirm",
        headers=stock[1]["sales_b"],
        json={"version": normal["version"]},
    ).json()
    _, r = shipment(client, shipping, "1", normal)
    good = change(client, shipping, r.json()).json()
    for i in range(100):
        db.add(
            ShippingEvent(
                shipment_id=uuid.UUID(poison["id"]),
                kind=f"poison:{i}",
                created_at=get_datetime_utc() - timedelta(days=2),
            )
        )
    for key in ("warehouse", "sales_a"):
        employee = db.get(Employee, uuid.UUID(stock[0][key]["employee_id"]))
        employee.is_active = False
        db.add(employee)
    db.commit()
    # A busy order must be skipped, without blocking another order's valid event.
    db.exec(
        select(SalesOrder)
        .where(col(SalesOrder.id) == uuid.UUID(order["id"]))
        .with_for_update()
    ).one()
    with ThreadPoolExecutor(max_workers=1) as pool:
        pending = pool.submit(scan_once, engine)
        try:
            assert (
                pending.result(timeout=10)["events"] == 1
            )  # locked source is skipped, other source is delivered
        finally:
            db.rollback()
    db.add(
        ShippingEvent(
            shipment_id=uuid.UUID(good["id"]), kind="logistics:new-valid-event"
        )
    )
    db.commit()
    # Fair attempts ordering must move past the failing first 100 on the next scan.
    assert scan_once(engine)["failed"] >= 100
    assert scan_once(engine)["events"] >= 1
    db.expire_all()
    event = db.exec(
        select(ShippingEvent).where(
            col(ShippingEvent.shipment_id) == uuid.UUID(good["id"]),
            col(ShippingEvent.kind) == "logistics:new-valid-event",
        )
    ).one()
    assert event.state == "processed"


def test_tracking_change_reason_and_auto_cancel_audit(client, shipping):
    stock, _ = shipping
    _, r = shipment(client, shipping, "12")
    obj = change(client, shipping, r.json()).json()
    body, tracked = tracking(client, shipping, obj)
    update = {k: v for k, v in body.items() if k != "request_id"}
    update.update(
        version=1, reason="测试明确保留物流更正原因", notes="更正联系方式说明"
    )
    assert (
        client.put(
            f"{API}/tracking/{tracked['id']}",
            headers=stock[1]["warehouse"],
            json=update,
        ).status_code
        == 200
    )
    audit = client.get(
        f"{API}/tracking/{tracked['id']}/audit", headers=stock[1]["sales_a"]
    ).json()
    assert any(
        a["changes"].get("reason", {}).get("after") == "测试明确保留物流更正原因"
        for a in audit
    )
    assert (
        change(client, shipping, obj, "reverse", "未交接时纠错冲销").status_code == 200
    )
    history = client.get(
        f"{API}/tracking/{tracked['id']}/audit", headers=stock[1]["sales_a"]
    ).json()
    assert any(
        a["action"] == "logistics.auto_cancel"
        and a["changes"]["status"]["after"] == "cancelled"
        for a in history
    )
