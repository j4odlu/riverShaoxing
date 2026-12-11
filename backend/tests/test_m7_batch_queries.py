from decimal import Decimal

from sqlalchemy import event

from app.core.db import engine
from tests.test_m1 import demo as base_demo  # noqa:F401
from tests.test_m2 import m2 as base_m2  # noqa:F401
from tests.test_m3_1 import stock as stock_base  # noqa:F401
from tests.test_m3_2 import material, release, work
from tests.test_m3_2 import production as production  # noqa:F401
from tests.test_m4_1 import change, shipment
from tests.test_m4_1 import shipping as shipping  # noqa:F401
from tests.test_m4_3 import (
    businesses,
    confirm_business,
    expense,
    payment,
    payment_action,
)

API = "/api/v1"


def measured(client, endpoint, headers, limit):
    queries = []

    def capture(_conn, _cursor, statement, _parameters, _context, _many):
        if statement.lstrip().upper().startswith("SELECT"):
            queries.append(statement)

    event.listen(engine, "before_cursor_execute", capture)
    try:
        result = client.get(API + endpoint, headers=headers, params={"limit": limit})
    finally:
        event.remove(engine, "before_cursor_execute", capture)
    assert result.status_code == 200, result.text
    return result.json(), len(queries)


def test_production_page_batches_documents_lines_people_without_price_leak(
    client, production
):
    for _ in range(5):
        _, obj = work(client, production, "4")
        obj = release(client, production, obj)
        material(client, production, obj, "1")
    for role in ("production", "warehouse"):
        headers = production[0][1][role]
        small, small_queries = measured(client, "/production/work-orders", headers, 1)
        large, large_queries = measured(client, "/production/work-orders", headers, 10)
        assert small["count"] == large["count"] == 5
        assert len(small["data"]) == 1 and len(large["data"]) == 5
        assert large_queries <= small_queries + 2 and large_queries < 25, (
            role,
            small_queries,
            large_queries,
        )
        for row in large["data"]:
            assert row["order_id"] == production[1]["id"]
            assert len(row["documents"]) == 1 and len(row["documents"][0]["lines"]) == 1
            assert "unit_price" not in str(row) and "total_amount" not in str(row)
    assert (
        client.get(
            API + "/production/work-orders", headers=production[0][1]["sales_a"]
        ).status_code
        == 403
    )


def test_finance_pages_and_summary_batch_paid_reversal_totals(client, shipping):
    headers = shipping[0][1]["finance"]
    first_payment = None
    for _ in range(5):
        _, response = shipment(client, shipping, "4")
        assert response.status_code == 200, response.text
        assert change(client, shipping, response.json()).status_code == 200
        business = next(
            b
            for b in businesses(client, shipping)
            if b["shipment_id"] == response.json()["id"]
        )
        business = confirm_business(client, shipping, business)
        _, p = payment(client, shipping, business, "100")
        assert p.status_code == 200, p.text
        confirmed = payment_action(client, shipping, p.json())
        assert confirmed.status_code == 200, confirmed.text
        first_payment = first_payment or confirmed.json()
        _, e = expense(client, shipping, "10")
        assert e.status_code == 200, e.text
        e = client.post(
            f"{API}/finance/expenses/{e.json()['id']}/confirm",
            headers=headers,
            json={"version": e.json()["version"]},
        )
        assert e.status_code == 200, e.text
        _, p = payment(client, shipping, e.json(), "5", True)
        assert p.status_code == 200, p.text
        assert payment_action(client, shipping, p.json()).status_code == 200
    reversed_result = payment_action(
        client, shipping, first_payment, "reverse", "测试批量读取冲销"
    )
    assert reversed_result.status_code == 200, reversed_result.text
    for endpoint in ("/finance/business/", "/finance/expenses/", "/finance/payments/"):
        small, small_queries = measured(client, endpoint, headers, 1)
        large, large_queries = measured(client, endpoint, headers, 20)
        assert large["count"] == small["count"] and large["count"] >= 5
        assert large_queries <= small_queries + 2 and large_queries < 20, (
            endpoint,
            small_queries,
            large_queries,
        )
    summary, queries = measured(client, "/finance/summary", headers, 20)
    assert queries < 20
    assert Decimal(summary["confirmed_amount"]) == 2000
    assert Decimal(summary["received_amount"]) == 400
    assert Decimal(summary["outstanding_amount"]) == 1600
    assert Decimal(summary["expense_amount"]) == 50
    assert Decimal(summary["paid_expense_amount"]) == 25
    for endpoint in ("/finance/business/", "/finance/summary", "/finance/payments/"):
        assert (
            client.get(API + endpoint, headers=shipping[0][1]["warehouse"]).status_code
            == 403
        )


def test_orders_and_dispatch_paginate_with_fixed_batch_queries_and_no_price_leak(
    client, shipping
):
    from tests.test_m2 import payload

    stock = shipping[0]
    for _ in range(5):
        result = client.post(
            API + "/sales-orders/", headers=stock[1]["sales_a"], json=payload(stock[:4])
        )
        assert result.status_code == 200, result.text
        order = result.json()
        result = client.post(
            f"{API}/sales-orders/{order['id']}/confirm",
            headers=stock[1]["sales_a"],
            json={"version": order["version"]},
        )
        assert result.status_code == 200, result.text
    for path, key in [("/sales-orders/", "sales_a"), ("/dispatch-tasks/", "warehouse")]:
        one, small = measured(client, path, stock[1][key], 1)
        many, large = measured(client, path, stock[1][key], 10)
        assert one["count"] == many["count"] == 6
        assert len(one["data"]) == 1 and len(many["data"]) == 6
        assert large <= small + 2 and large < 16, (path, small, large)
        assert "unit_price" not in str(many["data"]) and "total_amount" not in str(
            many["data"]
        )
    denied = client.get(API + "/sales-orders/", headers=stock[1]["sales_b"]).json()
    assert denied["count"] == 0 and denied["data"] == []
