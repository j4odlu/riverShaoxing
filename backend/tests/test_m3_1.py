import uuid
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal

import pytest
from sqlalchemy import text
from sqlmodel import select

from app.demo_m3 import seed_m3
from app.modules.inventory.models import StockBalance, StockDocument, StockLedger
from tests.m3_support import clear_m3
from tests.test_m1 import demo as base_demo  # noqa: F401
from tests.test_m2 import m2 as base_m2  # noqa: F401

API = "/api/v1"


@pytest.fixture
def stock(base_m2, db, client):  # noqa: F811
    seed_m3(db)
    warehouses = client.get(
        f"{API}/inventory/warehouses", headers=base_m2[1]["admin"]
    ).json()
    yield (*base_m2, warehouses)
    clear_m3(db)


def doc(client, stock, quantity="100", kind="receipt", lines=None):
    raw = next(i for i in stock[2] if i["code"] == "DEMO-RAW-1")
    warehouse = next(w for w in stock[4] if w["code"] == "M3-RAW")
    data = {
        "code": f"ST-{uuid.uuid4().hex[:10]}",
        "request_id": str(uuid.uuid4()),
        "warehouse_id": warehouse["id"],
        "kind": kind,
        "business_date": "2026-12-09",
        "source_description": "测试初始化或数量业务",
        "lines": lines or [{"item_id": raw["id"], "quantity": quantity}],
    }
    r = client.post(
        f"{API}/inventory/documents", headers=stock[1]["warehouse"], json=data
    )
    assert r.status_code == 200, r.text
    return data, r.json()


def post(client, stock, document):
    return client.post(
        f"{API}/inventory/documents/{document['id']}/confirm",
        headers=stock[1]["warehouse"],
        json={"version": document["version"]},
    )


def balance(client, stock):
    return sum(
        (
            Decimal(r["quantity"])
            for r in client.get(
                f"{API}/inventory/balances", headers=stock[1]["warehouse"]
            ).json()["data"]
        ),
        Decimal("0"),
    )


def test_receipts_adjustments_reversal_reconcile(client, stock):
    _, initial = doc(client, stock)
    assert post(client, stock, initial).status_code == 200
    _, receipt = doc(client, stock, "50")
    posted = post(client, stock, receipt).json()
    assert balance(client, stock) == 150
    assert (
        post(client, stock, receipt).status_code == 200
        and balance(client, stock) == 150
    )
    _, out = doc(client, stock, "30", "adjust_out")
    assert post(client, stock, out).status_code == 200 and balance(client, stock) == 120
    reversed_doc = client.post(
        f"{API}/inventory/documents/{receipt['id']}/reverse",
        headers=stock[1]["warehouse"],
        json={"version": posted["version"], "reason": "测试冲销"},
    )
    assert reversed_doc.status_code == 200 and balance(client, stock) == 70
    report = client.get(f"{API}/inventory/reconcile", headers=stock[1]["warehouse"])
    assert report.status_code == 200 and report.json()["differences"] == []


def test_shortage_and_multi_item_failure_rollback(client, stock, db):
    _, initial = doc(client, stock, "10")
    assert post(client, stock, initial).status_code == 200
    other = next(i for i in stock[2] if i["code"] == "DEMO-FG-1")
    raw = next(i for i in stock[2] if i["code"] == "DEMO-RAW-1")
    _, out = doc(
        client,
        stock,
        kind="adjust_out",
        lines=[
            {"item_id": raw["id"], "quantity": "5"},
            {"item_id": other["id"], "quantity": "1"},
        ],
    )
    assert post(client, stock, out).status_code == 409
    db.expire_all()
    assert balance(client, stock) == 10
    assert db.get(StockDocument, uuid.UUID(out["id"])).status == "draft"
    assert len(db.exec(select(StockLedger)).all()) == 1


def test_first_balance_and_duplicate_confirm_concurrency(client, stock, db):
    _, first = doc(client, stock, "10")
    _, second = doc(client, stock, "20")
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert list(
            pool.map(lambda d: post(client, stock, d).status_code, [first, second])
        ) == [200, 200]
    assert balance(client, stock) == 30
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert list(
            pool.map(lambda _: post(client, stock, first).status_code, range(2))
        ) == [200, 200]
    assert (
        balance(client, stock) == 30 and len(db.exec(select(StockBalance)).all()) == 1
    )


def test_competing_outbound_no_negative(client, stock):
    _, initial = doc(client, stock, "100")
    post(client, stock, initial)
    _, first = doc(client, stock, "70", "adjust_out")
    _, second = doc(client, stock, "70", "adjust_out")
    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = list(
            pool.map(lambda d: post(client, stock, d).status_code, [first, second])
        )
    assert sorted(statuses) == [200, 409] and balance(client, stock) == 30


def test_warehouse_scope_disable_and_unit_guard(client, stock):
    _, initial = doc(client, stock)
    post(client, stock, initial)
    warehouse = stock[4][0]
    body = {
        k: v
        for k, v in warehouse.items()
        if k not in {"id", "department_id", "created_at", "updated_at"}
    }
    body["is_active"] = False
    assert (
        client.put(
            f"{API}/inventory/warehouses/{initial['warehouse_id']}",
            headers=stock[1]["admin"],
            json=body,
        ).status_code
        == 409
    )
    assert (
        client.get(f"{API}/inventory/balances", headers=stock[1]["sales_a"]).status_code
        == 403
    )
    assert (
        client.post(
            f"{API}/inventory/documents/{initial['id']}/confirm",
            headers=stock[1]["production"],
            json={"version": 1},
        ).status_code
        == 403
    )
    raw = next(i for i in stock[2] if i["code"] == "DEMO-RAW-1")
    units = client.get(f"{API}/catalog/dictionaries", headers=stock[1]["admin"]).json()[
        "units"
    ]
    body = {
        k: v
        for k, v in raw.items()
        if k not in {"id", "created_by", "created_at", "updated_at"}
    }
    body["unit_id"] = next(u["id"] for u in units if u["id"] != raw["unit_id"])
    assert (
        client.put(
            f"{API}/catalog/items/{raw['id']}", headers=stock[1]["admin"], json=body
        ).status_code
        == 409
    )


def test_reconcile_detects_real_corruption_and_database_failure_rollback(
    client, stock, db
):
    _, initial = doc(client, stock, "100")
    post(client, stock, initial)
    row = db.exec(select(StockBalance)).one()
    row.quantity = Decimal("99")
    db.add(row)
    db.commit()
    report = client.get(
        f"{API}/inventory/reconcile", headers=stock[1]["warehouse"]
    ).json()
    assert len(report["differences"]) == 1
    row.quantity = Decimal("100")
    db.add(row)
    db.commit()
    db.exec(
        text(
            "CREATE FUNCTION m3_fail_ledger() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'test failure' USING ERRCODE='23514'; END $$"
        )
    )
    db.exec(
        text(
            "CREATE TRIGGER m3_fail_ledger BEFORE INSERT ON stockledger FOR EACH ROW EXECUTE FUNCTION m3_fail_ledger()"
        )
    )
    db.commit()
    _, receipt = doc(client, stock, "50")
    try:
        assert post(client, stock, receipt).status_code == 409
        assert balance(client, stock) == 100
        db.expire_all()
        assert db.get(StockDocument, uuid.UUID(receipt["id"])).status == "draft"
    finally:
        db.exec(text("DROP TRIGGER m3_fail_ledger ON stockledger"))
        db.exec(text("DROP FUNCTION m3_fail_ledger()"))
        db.commit()
