import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from decimal import Decimal

from sqlalchemy import text
from sqlmodel import select

from app.modules.inventory.models import (
    StockDocument,
    StockLedger,
    Warehouse,
)
from app.modules.organization.models import Employee, EmployeeRole, Role
from app.modules.production.models import WorkOrder
from tests.test_m1 import demo as base_demo  # noqa: F401
from tests.test_m2 import m2 as base_m2  # noqa: F401
from tests.test_m3_1 import doc, post
from tests.test_m3_1 import stock as stock_base  # noqa: F401
from tests.test_m3_2 import (  # noqa: F401
    confirm_material,
    material,
    release,
    work,
)
from tests.test_m3_2 import (
    production as base_production,
)

production = base_production

API = "/api/v1"


def record(client, production, obj, good="20", bad="0", data=None):
    body = data or {
        "request_id": str(uuid.uuid4()),
        "production_date": "2026-12-09",
        "good_quantity": good,
        "rejected_quantity": bad,
        "notes": "测试生产实绩",
    }
    return body, client.post(
        f"{API}/production/work-orders/{obj['id']}/records",
        headers=production[0][1]["production"],
        json=body,
    )


def receipt(client, production, obj, quantity="12"):
    stock, _ = production
    body = {
        "code": f"FG-{uuid.uuid4().hex[:10]}",
        "request_id": str(uuid.uuid4()),
        "warehouse_id": next(w["id"] for w in stock[4] if w["code"] == "M3-FG"),
        "business_date": "2026-12-09",
        "quantity": quantity,
        "source_description": "测试完工成品入库",
    }
    return body, client.post(
        f"{API}/production/work-orders/{obj['id']}/finished-receipts",
        headers=stock[1]["production"],
        json=body,
    )


def qty(client, stock, item_id):
    return sum(
        (
            Decimal(b["quantity"])
            for b in client.get(
                f"{API}/inventory/balances", headers=stock[1]["warehouse"]
            ).json()["data"]
            if b["item_id"] == item_id
        ),
        Decimal("0"),
    )


def current(client, production, obj):
    return client.get(
        f"{API}/production/work-orders/{obj['id']}",
        headers=production[0][1]["production"],
    ).json()


def test_required_numeric_inventory_production_closure(client, production):
    stock, order = production
    raw = next(i for i in stock[2] if i["code"] == "DEMO-RAW-1")
    _, initial = doc(client, stock, "100")
    assert post(client, stock, initial).status_code == 200
    _, incoming = doc(client, stock, "50")
    assert post(client, stock, incoming).status_code == 200
    assert qty(client, stock, raw["id"]) == 150
    _, obj = work(client, production)
    obj = release(client, production, obj)
    issue_data, issued = material(client, production, obj)
    assert confirm_material(client, production, issued).status_code == 200
    assert qty(client, stock, raw["id"]) == 120
    assert (
        client.post(
            f"{API}/production/work-orders/{obj['id']}/materials",
            headers=stock[1]["production"],
            json=issue_data,
        ).json()["id"]
        == issued["id"]
    )
    assert confirm_material(client, production, issued).status_code == 200
    assert qty(client, stock, raw["id"]) == 120
    _, returned = material(client, production, obj, "5", issued["id"])
    assert confirm_material(client, production, returned).status_code == 200
    assert confirm_material(client, production, returned).status_code == 200
    assert qty(client, stock, raw["id"]) == 125
    _, excessive = material(client, production, obj, "26", issued["id"])
    assert confirm_material(client, production, excessive).status_code == 409
    _, excessive_issue = material(client, production, obj, "126")
    assert confirm_material(client, production, excessive_issue).status_code == 409
    body, result = record(client, production, obj, "12")
    assert result.status_code == 200, result.text
    assert (
        record(client, production, obj, data=body)[1].json()["id"]
        == result.json()["id"]
    )
    assert record(client, production, obj, "8")[1].status_code == 200
    assert qty(client, stock, obj["item_id"]) == 0
    first_data, first = receipt(client, production, obj, "12")
    assert first.status_code == 200, first.text
    first = first.json()
    assert (
        client.post(
            f"{API}/production/work-orders/{obj['id']}/finished-receipts",
            headers=stock[1]["production"],
            json=first_data,
        ).json()["id"]
        == first["id"]
    )
    assert confirm_material(client, production, first).status_code == 200
    assert qty(client, stock, obj["item_id"]) == 12
    _, second = receipt(client, production, obj, "8")
    assert second.status_code == 200
    second = second.json()
    assert confirm_material(client, production, second).status_code == 200
    assert confirm_material(client, production, first).status_code == 200
    assert confirm_material(client, production, second).status_code == 200
    assert (
        qty(client, stock, obj["item_id"]) == 20
        and qty(client, stock, raw["id"]) == 125
    )
    assert receipt(client, production, obj, "1")[1].status_code == 409
    latest = current(client, production, obj)
    assert (
        latest["status"] == "completed"
        and Decimal(latest["completed_quantity"]) == 20
        and Decimal(latest["received_quantity"]) == 20
    )
    assert len(latest["records"]) == 2
    progress = client.get(
        f"{API}/sales-orders/{order['id']}/production-progress",
        headers=stock[1]["sales_a"],
    ).json()
    assert len(progress) == 1 and Decimal(progress[0]["received_quantity"]) == 20
    assert (
        client.get(
            f"{API}/sales-orders/{order['id']}/production-progress",
            headers=stock[1]["sales_b"],
        ).status_code
        == 404
    )
    assert (
        client.get(
            f"{API}/sales-orders/{order['id']}/production-progress",
            headers=stock[1]["warehouse"],
        ).status_code
        == 403
    )
    assert (
        client.get(f"{API}/inventory/reconcile", headers=stock[1]["warehouse"]).json()[
            "differences"
        ]
        == []
    )
    assert (
        client.post(
            f"{API}/production/work-orders/{obj['id']}/actions/cancel",
            headers=stock[1]["production"],
            json={"version": latest["version"], "reason": "非法删除历史"},
        ).status_code
        == 409
    )
    # Immutable records: no business delete/update path.
    assert client.delete(
        f"{API}/production/work-orders/{obj['id']}/records/{result.json()['id']}",
        headers=stock[1]["production"],
    ).status_code in (404, 405)
    assert (
        client.post(
            f"{API}/production/stock-documents/{issued['id']}/reverse",
            headers=stock[1]["warehouse"],
            json={"version": 2, "reason": "已经生产禁止直接冲销"},
        ).status_code
        == 409
    )
    assert (
        client.post(
            f"{API}/production/stock-documents/{second['id']}/reverse",
            headers=stock[1]["warehouse"],
            json={"version": 2, "reason": "测试成品入库冲销"},
        ).status_code
        == 200
    )
    assert qty(client, stock, obj["item_id"]) == 12
    assert Decimal(current(client, production, obj)["received_quantity"]) == 12
    assert (
        client.get(f"{API}/inventory/reconcile", headers=stock[1]["warehouse"]).json()[
            "differences"
        ]
        == []
    )
    audits = client.get(
        f"{API}/production/work-orders/{obj['id']}/audit",
        headers=stock[1]["production"],
    ).json()
    assert {"production.record", "stock.confirm", "stock.reverse"}.issubset(
        {a["action"] for a in audits}
    )


def test_parallel_finished_receipts_cap_and_replay(client, production):
    stock, _ = production
    _, obj = work(client, production)
    obj = release(client, production, obj)
    assert record(client, production, obj)[1].status_code == 200
    _, a = receipt(client, production, obj, "12")
    _, b = receipt(client, production, obj, "12")
    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = list(
            pool.map(
                lambda d: confirm_material(client, production, d).status_code,
                [a.json(), b.json()],
            )
        )
    assert sorted(statuses) == [200, 409] and qty(client, stock, obj["item_id"]) == 12
    _, c = receipt(client, production, obj, "8")
    c = c.json()
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert list(
            pool.map(
                lambda _: confirm_material(client, production, c).status_code, range(2)
            )
        ) == [200, 200]
    assert qty(client, stock, obj["item_id"]) == 20


def test_finished_receipt_database_failure_rolls_back_all(client, production, db):
    stock, _ = production
    _, obj = work(client, production)
    obj = release(client, production, obj)
    assert record(client, production, obj)[1].status_code == 200
    _, receipt_result = receipt(client, production, obj, "12")
    document = receipt_result.json()
    db.exec(
        text(
            "CREATE FUNCTION m33_fail() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'test rollback' USING ERRCODE='23514'; END $$"
        )
    )
    db.exec(
        text(
            "CREATE TRIGGER m33_fail BEFORE INSERT ON stockledger FOR EACH ROW EXECUTE FUNCTION m33_fail()"
        )
    )
    db.commit()
    try:
        assert confirm_material(client, production, document).status_code == 409
        db.expire_all()
        assert db.get(StockDocument, uuid.UUID(document["id"])).status == "draft"
        assert db.get(WorkOrder, uuid.UUID(obj["id"])).received_quantity == 0
        assert db.exec(select(StockLedger)).all() == []
        assert qty(client, stock, obj["item_id"]) == 0
    finally:
        db.exec(text("DROP TRIGGER m33_fail ON stockledger"))
        db.exec(text("DROP FUNCTION m33_fail()"))
        db.commit()
    assert confirm_material(client, production, document).status_code == 200


def test_records_validation_bad_quantity_permissions_and_private_files(
    client, production
):
    stock, _ = production
    _, obj = work(client, production)
    obj = release(client, production, obj)
    for bad in ("-1", "NaN", "Infinity", "0.00001", "10000000000"):
        assert record(client, production, obj, bad)[1].status_code == 422
    assert record(client, production, obj, "0", "0")[1].status_code == 422
    assert record(client, production, obj, "21")[1].status_code == 409
    body, r = record(client, production, obj, "10", "2")
    assert r.status_code == 200
    assert current(client, production, obj)["status"] == "partial"
    assert record(client, production, obj, "9")[1].status_code == 409
    assert record(client, production, obj, "8")[1].status_code == 200
    assert current(client, production, obj)["status"] == "completed"
    assert receipt(client, production, obj, "19")[1].status_code == 409
    body["good_quantity"] = "1"
    assert record(client, production, obj, data=body)[1].status_code == 409
    assert client.post(
        f"{API}/production/work-orders/{obj['id']}/records",
        headers=stock[1]["warehouse"],
        json=body,
    ).status_code in (403, 404)
    uploaded = client.post(
        f"{API}/business-files/production_record/{r.json()['id']}",
        headers=stock[1]["production"],
        files={"file": ("测试.txt", b"test production record", "text/plain")},
    )
    assert uploaded.status_code == 200, uploaded.text
    attachment = uploaded.json()
    assert (
        client.get(
            f"{API}/business-files/download/{attachment['id']}/content",
            headers=stock[1]["sales_a"],
        ).status_code
        == 403
    )
    assert (
        client.get(
            f"{API}/business-files/download/{attachment['id']}/content",
            headers=stock[1]["production"],
        ).status_code
        == 200
    )
    assert not any(
        k in str(current(client, production, obj))
        for k in ("unit_price", "total_amount", "recipient_phone", "request_hash")
    )


def test_source_type_constraints_audit_scope_and_disabled_warehouse(
    client, production, db
):
    stock, _ = production
    _, obj = work(client, production)
    obj = release(client, production, obj)
    body, issued = material(client, production, obj)
    body.update(
        code="WRONG-SOURCE",
        request_id=str(uuid.uuid4()),
        original_issue_id=issued["id"],
    )
    assert (
        client.post(
            f"{API}/production/work-orders/{obj['id']}/materials",
            headers=stock[1]["production"],
            json=body,
        ).status_code
        == 422
    )
    body.update(kind="material_return", original_issue_id=None)
    assert (
        client.post(
            f"{API}/production/work-orders/{obj['id']}/materials",
            headers=stock[1]["production"],
            json=body,
        ).status_code
        == 422
    )
    # Finance can read audit globally, yet gains no production or stock object access.
    employee = db.get(Employee, uuid.UUID(stock[0]["finance"]["employee_id"]))
    role = Role(
        name="测试审计无生产权限", permissions=["audit.read"], customer_scope="all"
    )
    db.add(role)
    db.flush()
    db.add(EmployeeRole(employee_id=employee.id, role_id=role.id))
    db.commit()
    audit = client.get(f"{API}/enterprise/audit", headers=stock[1]["finance"])
    assert audit.status_code == 200, audit.text
    assert all(
        a["object_type"]
        not in ("work_order", "stock_document", "production_record", "warehouse")
        for a in audit.json()
    )
    # Disabled warehouse cannot receive a new material request (fresh locked read).
    empty = next(w for w in stock[4] if w["code"] == "M3-FG")
    warehouse = db.get(Warehouse, uuid.UUID(empty["id"]))
    warehouse.is_active = False
    db.add(warehouse)
    db.commit()
    body.update(kind="material_issue", original_issue_id=None, warehouse_id=empty["id"])
    assert (
        client.post(
            f"{API}/production/work-orders/{obj['id']}/materials",
            headers=stock[1]["production"],
            json=body,
        ).status_code
        == 422
    )


def test_warehouse_disable_serializes_with_pending_material_request(
    client, production, db
):
    import time
    from threading import Event

    from sqlalchemy import text
    from sqlmodel import col

    stock, _ = production
    _, obj = work(client, production)
    obj = release(client, production, obj)
    body, _ = material(client, production, obj)
    target = next(w for w in stock[4] if w["code"] == "M3-FG")
    body.update(
        code="DISABLE-RACE", request_id=str(uuid.uuid4()), warehouse_id=target["id"]
    )
    warehouse = db.exec(
        select(Warehouse)
        .where(col(Warehouse.id) == uuid.UUID(target["id"]))
        .with_for_update()
    ).one()
    started = Event()

    def submit():
        started.set()
        return client.post(
            f"{API}/production/work-orders/{obj['id']}/materials",
            headers=stock[1]["production"],
            json=body,
        )

    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(submit)
        assert started.wait(5)
        deadline = time.monotonic() + 5
        blocked = False
        while time.monotonic() < deadline:
            db.exec(text("SELECT pg_stat_clear_snapshot()"))
            blocked = bool(
                db.exec(
                    text(
                        "SELECT count(*) FROM pg_stat_activity WHERE datname=current_database() AND pid<>pg_backend_pid() AND wait_event_type='Lock' AND query ILIKE '%warehouse%' "
                    )
                ).scalar()
            )
            if blocked:
                break
            time.sleep(0.02)
        try:
            assert blocked, "material creation must wait for warehouse decision lock"
            warehouse.is_active = False
            db.add(warehouse)
            db.commit()
            assert future.result(5).status_code == 422
        finally:
            db.rollback()
    assert (
        db.exec(
            select(StockDocument).where(col(StockDocument.code) == "DISABLE-RACE")
        ).first()
        is None
    )


def test_cross_warehouse_draft_fk_and_sorted_inventory_locks_are_compatible(
    client, production, db
):
    from app.modules.inventory.models import StockLine

    stock, _ = production
    items = sorted(
        [i for i in stock[2] if i["is_stocked"]], key=lambda i: uuid.UUID(i["id"]).int
    )[:2]
    assert len(items) == 2
    _, posted = doc(
        client, stock, lines=[{"item_id": i["id"], "quantity": "1"} for i in items]
    )
    # Hold a genuine FK KEY SHARE on the larger item as a draft in another warehouse.
    # Posting locks smaller then larger; NO KEY UPDATE must coexist with this FK lock.
    draft = StockDocument(
        code="CROSS-WH-FK",
        request_id=uuid.uuid4(),
        request_hash="0" * 64,
        warehouse_id=uuid.UUID(next(w["id"] for w in stock[4] if w["code"] == "M3-FG")),
        kind="receipt",
        business_date=date(2026, 12, 9),
        source_description="测试跨仓FK锁竞争",
        created_by=uuid.UUID(posted["created_by"]),
    )
    db.add(draft)
    db.flush()

    def line(item):
        return StockLine(
            document_id=draft.id,
            item_id=uuid.UUID(item["id"]),
            item_code=item["code"],
            item_name=item["name"],
            unit_id=uuid.UUID(item["unit_id"]),
            unit_name="测试单位",
            quantity=Decimal("1"),
        )

    db.add(line(items[1]))
    db.flush()
    with ThreadPoolExecutor(max_workers=1) as pool:
        pending = pool.submit(post, client, stock, posted)
        try:
            response = pending.result(timeout=5)
            assert response.status_code == 200, response.text
            db.add(line(items[0]))
            db.flush()
            db.commit()
        finally:
            db.rollback()
    assert qty(client, stock, items[0]["id"]) == 1
    assert qty(client, stock, items[1]["id"]) == 1


def test_production_record_insert_failure_rolls_back_cumulative_and_audit(
    client, production, db
):
    from sqlmodel import col

    from app.modules.audit.models import AuditLog
    from app.modules.production.models import ProductionRecord

    stock, _ = production
    _, obj = work(client, production)
    obj = release(client, production, obj)
    before = len(db.exec(select(AuditLog)).all())
    db.exec(
        text(
            "CREATE FUNCTION m33_record_fail() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'test rollback' USING ERRCODE='23514'; END $$"
        )
    )
    db.exec(
        text(
            "CREATE TRIGGER m33_record_fail BEFORE INSERT ON productionrecord FOR EACH ROW EXECUTE FUNCTION m33_record_fail()"
        )
    )
    db.commit()
    try:
        assert record(client, production, obj, "12")[1].status_code == 409
        db.expire_all()
        assert db.get(WorkOrder, uuid.UUID(obj["id"])).completed_quantity == 0
        assert (
            db.exec(
                select(ProductionRecord).where(
                    col(ProductionRecord.work_order_id) == uuid.UUID(obj["id"])
                )
            ).all()
            == []
        )
        assert len(db.exec(select(AuditLog)).all()) == before
    finally:
        db.exec(text("DROP TRIGGER m33_record_fail ON productionrecord"))
        db.exec(text("DROP FUNCTION m33_record_fail()"))
        db.commit()
    assert record(client, production, obj, "12")[1].status_code == 200
