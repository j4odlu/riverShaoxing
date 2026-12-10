import uuid
from concurrent.futures import ThreadPoolExecutor

from sqlalchemy import text
from sqlmodel import col, select

from app.core.db import engine
from app.modules.feedback.models import BusinessFeedback
from app.modules.organization.models import Employee
from app.modules.sales.models import FulfillmentTask
from app.modules.shipping.dispatch import scan_once
from tests.test_m1 import demo as base_demo  # noqa: F401
from tests.test_m2 import m2 as base_m2  # noqa: F401
from tests.test_m3_1 import stock as stock_base  # noqa: F401
from tests.test_m5_1 import create as create_service
from tests.test_m5_1 import services as services  # noqa: F401
from tests.test_m5_1 import submit as submit_service

API = "/api/v1"


def payload(env):
    customer = next(c for c in env[3] if c["code"] == "DEMO-A-1")
    item = next(p for p in env[2] if p["code"] == "DEMO-FG-1")
    return {
        "code": "FB-" + uuid.uuid4().hex[:10],
        "request_id": str(uuid.uuid4()),
        "customer_id": customer["id"],
        "category": "quality",
        "title": "测试产品使用反馈",
        "description": "测试问题详情",
        "urgency": "normal",
        "product_ids": [item["id"]],
    }


def create(client, env, data=None):
    data = data or payload(env)
    r = client.post(f"{API}/feedback/", headers=env[1]["tech_a"], json=data)
    assert r.status_code == 200, r.text
    return data, r.json()


def act(client, env, obj, action, role="tech_a", **kwargs):
    r = client.post(
        f"{API}/feedback/{obj['id']}/{action}",
        headers=env[1][role],
        json={"version": obj["version"], **kwargs},
    )
    return r


def advance(client, env, obj, action, role="tech_a", **kwargs):
    r = act(client, env, obj, action, role, **kwargs)
    assert r.status_code == 200, r.text
    return r.json()


def assignment(env, db, key="warehouse"):
    employee = db.get(Employee, uuid.UUID(env[0][key]["employee_id"]))
    return {
        "department_id": str(employee.department_id),
        "assignee_id": str(employee.id),
    }


def test_service_multiple_feedback_office_assign_work_return_close_and_shared_task(
    client, services, db
):
    _, source = create_service(client, services)
    assert submit_service(client, services, source).status_code == 200
    data = payload(services)
    data["service_id"] = source["id"]
    _, a = create(client, services, data)
    a = advance(client, services, a, "submit")
    assert advance(client, services, a, "submit")["task_id"] == a["task_id"]
    _, b = create(
        client,
        services,
        {
            **data,
            "code": "FB-" + uuid.uuid4().hex[:10],
            "request_id": str(uuid.uuid4()),
        },
    )
    b = advance(client, services, b, "submit")
    assert a["task_id"] != b["task_id"]
    rows = client.get(
        f"{API}/feedback/",
        headers=services[1]["office"],
        params={
            "service_id": source["id"],
            "item_id": data["product_ids"][0],
            "category": "quality",
            "mine": True,
        },
    ).json()
    assert rows["count"] == 2
    a = advance(client, services, a, "receive", "office")
    a = advance(client, services, a, "assign", "office", **assignment(services, db))
    assert a["task_status"] == "received"
    task = db.get(FulfillmentTask, uuid.UUID(a["task_id"]))
    assert task.order_id is None and str(task.source_id) == a["id"]
    h = services[1]["warehouse"]
    assert client.get(f"{API}/feedback/{a['id']}", headers=h).status_code == 200
    assert client.get(f"{API}/customers/{a['customer_id']}", headers=h).status_code in (
        403,
        404,
    )
    assert client.get(f"{API}/finance/business/", headers=h).status_code in (403, 404)
    assert client.get(
        f"{API}/service-records/{source['id']}", headers=h
    ).status_code in (403, 404)
    assert (
        client.post(
            f"{API}/department-tasks/{a['task_id']}/receive", headers=h
        ).status_code
        == 404
    )
    a = advance(client, services, a, "start", "warehouse")
    a = advance(client, services, a, "progress", "warehouse", content="测试现场核查")
    a = advance(client, services, a, "resolve", "warehouse", content="测试首轮处理结果")
    assert a["status"] == "resolved" and a["task_status"] == "resolved"
    a = advance(client, services, a, "return", "office", reason="测试补充证据后再处理")
    assert a["status"] == "assigned" and a["task_status"] == "received"
    a = advance(
        client, services, a, "resolve", "warehouse", content="测试补充后最终结果"
    )
    a = advance(client, services, a, "close", "office", reason="测试确认结果")
    assert a["status"] == "closed" and a["task_status"] == "completed"
    assert len(a["history"]) == 9
    assert any(x["content"] == "测试首轮处理结果" for x in a["history"])
    assert (
        act(
            client, services, a, "resolve", "warehouse", content="非法改已关闭"
        ).status_code
        == 409
    )
    assert (
        len(
            db.exec(
                select(FulfillmentTask).where(col(FulfillmentTask.kind) == "feedback")
            ).all()
        )
        == 2
    )
    assert scan_once(engine)["events"] >= 1
    assert any(
        n["source_type"] == "feedback"
        for n in client.get(f"{API}/notices/", headers=services[1]["office"]).json()
    )


def test_feedback_reassignment_files_current_scope_and_disabled_employee(
    client, services, db
):
    _, obj = create(client, services)
    obj = advance(client, services, obj, "submit")
    obj = advance(client, services, obj, "receive", "office")
    obj = advance(client, services, obj, "assign", "office", **assignment(services, db))
    headers = services[1]["warehouse"]
    uploaded = client.post(
        f"{API}/business-files/feedback/{obj['id']}",
        headers=headers,
        files={"file": ("evidence.txt", b"test handling evidence", "text/plain")},
    )
    assert uploaded.status_code == 200, uploaded.text
    fid = uploaded.json()["id"]
    assert (
        client.get(
            f"{API}/business-files/download/{fid}/content", headers=headers
        ).status_code
        == 200
    )
    obj = advance(
        client,
        services,
        obj,
        "assign",
        "office",
        reason="测试重新分派",
        **assignment(services, db, "production"),
    )
    assert obj["history"][-1]["reason"] == "测试重新分派"
    assert client.get(f"{API}/feedback/{obj['id']}", headers=headers).status_code == 404
    assert (
        client.get(
            f"{API}/business-files/download/{fid}/content", headers=headers
        ).status_code
        == 404
    )
    assert (
        client.get(
            f"{API}/feedback/", headers=headers, params={"search": obj["code"]}
        ).json()["count"]
        == 0
    )
    assert (
        client.get(
            f"{API}/feedback/{obj['id']}", headers=services[1]["production"]
        ).status_code
        == 200
    )
    employee = db.get(Employee, uuid.UUID(services[0]["production"]["employee_id"]))
    employee.is_active = False
    db.add(employee)
    db.commit()
    assert (
        act(
            client, services, obj, "resolve", "production", content="disabled"
        ).status_code
        == 403
    )


def test_feedback_source_validation_draft_update_and_unauthorized_actions(
    client, services, db
):
    data, obj = create(client, services)
    update = {k: v for k, v in data.items() if k != "request_id"}
    update.update(version=obj["version"], title="测试修改草稿")
    r = client.put(
        f"{API}/feedback/{obj['id']}", headers=services[1]["tech_a"], json=update
    )
    assert r.status_code == 200, r.text
    obj = r.json()
    for key in ("sales_a", "sales_b", "office", "warehouse"):
        assert client.get(
            f"{API}/feedback/{obj['id']}", headers=services[1][key]
        ).status_code in (403, 404)
    assert (
        client.get(f"{API}/feedback/", headers=services[1]["sales_b"]).json()["count"]
        == 0
    )
    bad = payload(services)
    bad["service_id"] = str(uuid.uuid4())
    assert (
        client.post(
            f"{API}/feedback/", headers=services[1]["tech_a"], json=bad
        ).status_code
        == 404
    )
    assert (
        act(
            client, services, obj, "assign", "tech_a", **assignment(services, db)
        ).status_code
        == 403
    )
    obj = advance(client, services, obj, "submit")
    assert (
        client.put(
            f"{API}/feedback/{obj['id']}",
            headers=services[1]["tech_a"],
            json={**update, "version": obj["version"]},
        ).status_code
        == 409
    )
    assert (
        client.get(
            f"{API}/feedback/{obj['id']}", headers=services[1]["sales_a"]
        ).status_code
        == 200
    )
    assert (
        client.get(
            f"{API}/feedback/{obj['id']}", headers=services[1]["sales_b"]
        ).status_code
        == 404
    )
    obj = advance(client, services, obj, "receive", "office")
    assert (
        act(
            client,
            services,
            obj,
            "assign",
            "office",
            department_id=assignment(services, db)["department_id"],
            assignee_id=services[0]["tech_b"]["employee_id"],
        ).status_code
        == 422
    )
    other = next(c for c in services[3] if c["code"] == "DEMO-B-1")
    bad = {**payload(services), "customer_id": other["id"]}
    assert (
        client.post(
            f"{API}/feedback/", headers=services[1]["tech_a"], json=bad
        ).status_code
        == 404
    )


def test_feedback_task_insert_failure_and_concurrent_submit_are_atomic(
    client, services, db
):
    _, obj = create(client, services)
    db.exec(
        text(
            "CREATE FUNCTION m52_fail() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'test' USING ERRCODE='23514'; END $$"
        )
    )
    db.exec(
        text(
            "CREATE TRIGGER m52_fail BEFORE INSERT ON fulfillmenttask FOR EACH ROW EXECUTE FUNCTION m52_fail()"
        )
    )
    db.commit()
    try:
        assert act(client, services, obj, "submit").status_code == 409
        db.expire_all()
        assert db.get(BusinessFeedback, uuid.UUID(obj["id"])).status == "draft"
        assert not db.exec(
            select(FulfillmentTask).where(col(FulfillmentTask.kind) == "feedback")
        ).all()
    finally:
        db.exec(text("DROP TRIGGER m52_fail ON fulfillmenttask"))
        db.exec(text("DROP FUNCTION m52_fail()"))
        db.commit()
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert list(
            pool.map(
                lambda _: act(client, services, obj, "submit").status_code, range(2)
            )
        ) == [200, 200]
    assert (
        len(
            db.exec(
                select(FulfillmentTask).where(col(FulfillmentTask.kind) == "feedback")
            ).all()
        )
        == 1
    )


def test_feedback_notice_insert_failure_is_durable_and_retries_without_duplicates(
    client, services, db
):
    from app.modules.shipping.dispatch_models import InboxNotice
    from app.modules.shipping.models import ShippingEvent

    _, obj = create(client, services)
    advance(client, services, obj, "submit")
    db.exec(
        text(
            "CREATE FUNCTION m52_notice_fail() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'test' USING ERRCODE='23514'; END $$"
        )
    )
    db.exec(
        text(
            "CREATE TRIGGER m52_notice_fail BEFORE INSERT ON inboxnotice FOR EACH ROW EXECUTE FUNCTION m52_notice_fail()"
        )
    )
    db.commit()
    try:
        assert scan_once(engine)["failed"] == 1
        db.expire_all()
        assert (
            db.exec(
                select(ShippingEvent).where(
                    col(ShippingEvent.source_type) == "feedback"
                )
            )
            .one()
            .state
            == "failed"
        )
        assert not db.exec(select(InboxNotice)).all()
    finally:
        db.exec(text("DROP TRIGGER m52_notice_fail ON inboxnotice"))
        db.exec(text("DROP FUNCTION m52_notice_fail()"))
        db.commit()
    assert scan_once(engine)["events"] == 1
    assert scan_once(engine)["events"] == 0
    notices = client.get(f"{API}/notices/", headers=services[1]["office"]).json()
    assert len(notices) == 1 and notices[0]["source_type"] == "feedback"


def test_assignment_accepts_split_read_work_roles_without_customer_escalation(
    client, services, db
):
    from sqlmodel import delete

    from app.modules.organization.models import EmployeeRole, Role

    employee_id = uuid.UUID(services[0]["warehouse"]["employee_id"])
    db.exec(delete(EmployeeRole).where(col(EmployeeRole.employee_id) == employee_id))
    for name, permission in (
        ("测试反馈分离只读", "feedback.read"),
        ("测试反馈分离处理", "feedback.work"),
    ):
        role = Role(name=name, permissions=[permission], customer_scope="own")
        db.add(role)
        db.flush()
        db.add(EmployeeRole(employee_id=employee_id, role_id=role.id))
    db.commit()
    _, obj = create(client, services)
    obj = advance(client, services, obj, "submit")
    obj = advance(client, services, obj, "receive", "office")
    obj = advance(client, services, obj, "assign", "office", **assignment(services, db))
    obj = advance(
        client, services, obj, "resolve", "warehouse", content="测试分离角色合法处理"
    )
    assert obj["status"] == "resolved"
    assert (
        client.get(
            f"{API}/customers/{obj['customer_id']}", headers=services[1]["warehouse"]
        ).status_code
        == 403
    )
    assert (
        client.get(f"{API}/feedback/options", headers=services[1]["warehouse"]).json()[
            "orders"
        ]
        == []
    )
