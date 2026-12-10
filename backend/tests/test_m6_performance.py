from sqlalchemy import event

from app.core.db import engine
from tests.test_m1 import demo as base_demo  # noqa:F401
from tests.test_m2 import m2 as base_m2  # noqa:F401
from tests.test_m3_1 import stock as stock_base  # noqa:F401
from tests.test_m6_1 import matters as matters  # noqa:F401

API = "/api/v1"


def measured_get(client, path, headers, limit):
    statements = []

    def capture(_connection, _cursor, statement, _parameters, _context, _executemany):
        if statement.lstrip().upper().startswith("SELECT"):
            statements.append(statement)

    event.listen(engine, "before_cursor_execute", capture)
    try:
        response = client.get(path, headers=headers, params={"limit": limit})
    finally:
        event.remove(engine, "before_cursor_execute", capture)
    assert response.status_code == 200, response.text
    return response.json(), len(statements)


def test_customer_service_lab_and_report_page_queries_do_not_grow_per_row(
    client, matters
):
    from tests.test_m5_1 import create as create_service
    from tests.test_m5_1 import submit
    from tests.test_m5_3 import completed, report, upload

    env = matters
    a = env[0]["lab_manager"]
    response = client.post(
        API + "/login/access-token",
        data={"username": a["email"], "password": a["password"]},
    )
    assert response.status_code == 200
    env[1]["lab_manager"] = {
        "Authorization": "Bearer " + response.json()["access_token"]
    }
    for _ in range(5):
        _, service = create_service(client, env)
        assert submit(client, env, service).status_code == 200
        lab = completed(client, env)
        _, r = report(client, env, lab)
        upload(client, env, r)
    for path, key in (
        ("/service-records/", "tech_a"),
        ("/laboratory/", "lab"),
        ("/laboratory/reports", "lab"),
        ("/workbench/business", "tech_a"),
    ):
        one, small = measured_get(client, API + path, env[1][key], 1)
        many, large = measured_get(client, API + path, env[1][key], 10)
        assert one["count"] >= 5 and many["count"] == one["count"]
        assert len(one["data"]) == 1 and len(many["data"]) >= 5
        assert large <= small + 2, (path, small, large)
        assert large < 50, (path, large)
    # Batch fetching preserves the existing visibility boundary for customers.
    sales = client.get(API + "/laboratory/", headers=env[1]["sales_a"]).json()
    assert len(sales["data"]) == 5
    assert all(
        not row["internal_access"] and row["executions"] == [] and row["reports"] == []
        for row in sales["data"]
    )
    assert (
        client.get(API + "/service-records/", headers=env[1]["sales_b"]).json()["count"]
        == 0
    )
