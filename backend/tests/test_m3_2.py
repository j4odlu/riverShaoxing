import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest

from tests.test_m1 import demo as base_demo  # noqa: F401
from tests.test_m2 import m2 as base_m2  # noqa: F401
from tests.test_m2 import payload
from tests.test_m3_1 import balance, doc, post
from tests.test_m3_1 import stock as stock_base  # noqa: F401

API = "/api/v1"


@pytest.fixture
def production(stock_base, client):  # noqa: F811
    data = payload(stock_base[:4])
    data["lines"] = [dict(data["lines"][0], quantity="20")]
    order = client.post(
        f"{API}/sales-orders/", headers=stock_base[1]["sales_a"], json=data
    ).json()
    order = client.post(
        f"{API}/sales-orders/{order['id']}/confirm",
        headers=stock_base[1]["sales_a"],
        json={"version": order["version"]},
    ).json()
    yield stock_base, order


def work(client, production, quantity="20"):
    stock, order = production
    data = {
        "code": f"WO-{uuid.uuid4().hex[:10]}",
        "request_id": str(uuid.uuid4()),
        "order_line_id": order["lines"][0]["id"],
        "quantity": quantity,
        "start_date": "2026-12-09",
        "due_date": "2026-12-15",
        "owner_id": stock[0]["production"]["employee_id"],
        "notes": "测试工单",
    }
    r = client.post(
        f"{API}/production/work-orders", headers=stock[1]["production"], json=data
    )
    assert r.status_code == 200, r.text
    return data, r.json()


def release(client, production, obj):
    r = client.post(
        f"{API}/production/work-orders/{obj['id']}/actions/release",
        headers=production[0][1]["production"],
        json={"version": obj["version"]},
    )
    assert r.status_code == 200, r.text
    return r.json()


def material(client, production, obj, quantity="30", original=None):
    stock, _ = production
    raw = next(i for i in stock[2] if i["code"] == "DEMO-RAW-1")
    warehouse = next(w for w in stock[4] if w["code"] == "M3-RAW")
    data = {
        "code": f"MAT-{uuid.uuid4().hex[:10]}",
        "request_id": str(uuid.uuid4()),
        "warehouse_id": warehouse["id"],
        "kind": "material_return" if original else "material_issue",
        "business_date": "2026-12-09",
        "source_description": "测试领退料",
        "original_issue_id": original,
        "lines": [{"item_id": raw["id"], "quantity": quantity}],
    }
    r = client.post(
        f"{API}/production/work-orders/{obj['id']}/materials",
        headers=stock[1]["production"],
        json=data,
    )
    assert r.status_code == 200, r.text
    return data, r.json()


def confirm_material(client, production, obj):
    return client.post(
        f"{API}/production/stock-documents/{obj['id']}/confirm",
        headers=production[0][1]["warehouse"],
        json={"version": obj["version"]},
    )


def test_material_issue_return_and_duplicate_confirmation(client, production):
    stock, _ = production
    _, initial = doc(client, stock, "100")
    post(client, stock, initial)
    _, receipt = doc(client, stock, "50")
    post(client, stock, receipt)
    _, obj = work(client, production)
    obj = release(client, production, obj)
    data, issued = material(client, production, obj)
    assert confirm_material(client, production, issued).status_code == 200
    assert balance(client, stock) == 120
    assert (
        confirm_material(client, production, issued).status_code == 200
        and balance(client, stock) == 120
    )
    assert (
        client.post(
            f"{API}/production/work-orders/{obj['id']}/materials",
            headers=stock[1]["production"],
            json=data,
        ).json()["id"]
        == issued["id"]
    )
    _, returned = material(client, production, obj, "5", issued["id"])
    assert (
        confirm_material(client, production, returned).status_code == 200
        and balance(client, stock) == 125
    )
    _, excess = material(client, production, obj, "26", issued["id"])
    assert confirm_material(client, production, excess).status_code == 409
    assert balance(client, stock) == 125


def test_allocation_cancel_and_department_price_isolation(client, production):
    stock, order = production
    _, obj = work(client, production, "12")
    _, second = work(client, production, "8")
    data = {
        "code": f"EX-{uuid.uuid4().hex[:8]}",
        "request_id": str(uuid.uuid4()),
        "order_line_id": order["lines"][0]["id"],
        "quantity": "1",
        "start_date": "2026-12-09",
        "due_date": "2026-12-15",
        "owner_id": stock[0]["production"]["employee_id"],
    }
    assert (
        client.post(
            f"{API}/production/work-orders", headers=stock[1]["production"], json=data
        ).status_code
        == 409
    )
    assert (
        client.get(
            f"{API}/production/work-orders", headers=stock[1]["sales_a"]
        ).status_code
        == 403
    )
    assert not any(
        key in str(obj) for key in ("unit_price", "total_amount", "recipient_phone")
    )
    assert (
        client.post(
            f"{API}/sales-orders/{order['id']}/cancel",
            headers=stock[1]["sales_a"],
            json={"version": order["version"], "reason": "不允许取消已下达生产来源"},
        ).status_code
        == 409
    )
    assert (
        client.post(
            f"{API}/production/work-orders/{second['id']}/actions/cancel",
            headers=stock[1]["production"],
            json={"version": second["version"], "reason": "测试取消草稿"},
        ).status_code
        == 200
    )


def test_competing_material_issue_and_cannot_cancel_with_stock_history(
    client, production
):
    stock, _ = production
    _, initial = doc(client, stock, "100")
    post(client, stock, initial)
    _, obj = work(client, production)
    obj = release(client, production, obj)
    _, first = material(client, production, obj, "70")
    _, second = material(client, production, obj, "70")
    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = list(
            pool.map(
                lambda r: confirm_material(client, production, r).status_code,
                [first, second],
            )
        )
    assert sorted(statuses) == [200, 409] and balance(client, stock) == 30
    current = client.get(
        f"{API}/production/work-orders/{obj['id']}", headers=stock[1]["production"]
    ).json()
    assert (
        client.post(
            f"{API}/production/work-orders/{obj['id']}/actions/cancel",
            headers=stock[1]["production"],
            json={"version": current["version"], "reason": "非法取消"},
        ).status_code
        == 409
    )
