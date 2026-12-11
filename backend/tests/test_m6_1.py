import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import text
from sqlmodel import col, select

from app.core.db import engine
from app.demo_m6 import seed_m6
from app.modules.matters.models import DepartmentMatter
from app.modules.organization.models import Employee
from app.modules.sales.models import FulfillmentTask
from app.modules.shipping.dispatch import scan_once
from tests.test_m1 import demo as base_demo  # noqa:F401
from tests.test_m2 import m2 as base_m2  # noqa:F401
from tests.test_m3_1 import stock as stock_base  # noqa:F401

API = "/api/v1"


@pytest.fixture
def matters(stock_base, db, client):  # noqa:F811
    accounts = seed_m6(db)
    headers = {**stock_base[1]}
    for key in ("admin_staff", "publicity", "hr"):
        r = client.post(
            f"{API}/login/access-token",
            data={
                "username": accounts[key]["email"],
                "password": accounts[key]["password"],
            },
        )
        assert r.status_code == 200, r.text
        headers[key] = {"Authorization": f"Bearer {r.json()['access_token']}"}
    yield (accounts, headers, *stock_base[2:])


def create(client, env, kind="administrative", role="sales_a"):
    data = {
        "request_id": str(uuid.uuid4()),
        "code": "MAT-" + uuid.uuid4().hex[:10],
        "kind": kind,
        "title": "测试暂定部门协作",
        "description": "测试办公事项，不含真实个人信息",
        "requested_date": "2026-12-01",
    }
    r = client.post(f"{API}/matters/", headers=env[1][role], json=data)
    assert r.status_code == 200, r.text
    return data, r.json()


def act(client, env, obj, action, role="sales_a", **kwargs):
    return client.post(
        f"{API}/matters/{obj['id']}/{action}",
        headers=env[1][role],
        json={"version": obj["version"], **kwargs},
    )


def advance(client, env, obj, action, role="sales_a", **kwargs):
    r = act(client, env, obj, action, role, **kwargs)
    assert r.status_code == 200, r.text
    return r.json()


def test_employee_admin_result_and_private_evidence_use_shared_task_and_inbox(
    client, matters, db
):
    env = matters
    data, obj = create(client, env)
    update = {k: v for k, v in data.items() if k != "request_id"}
    update.update(version=obj["version"], title="测试修改后行政申请")
    r = client.put(f"{API}/matters/{obj['id']}", headers=env[1]["sales_a"], json=update)
    assert r.status_code == 200, r.text
    obj = r.json()
    f = client.post(
        f"{API}/business-files/matter/{obj['id']}",
        headers=env[1]["sales_a"],
        files={
            "file": (
                "test.png",
                b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x04\x00\x00\x00\xb5\x1c\x0c\x02\x00\x00\x00\x0bIDATx\xdac\xfc\xff\x1f\x00\x02\xeb\x01\xf5iz\x95@\x00\x00\x00\x00IEND\xaeB`\x82",
                "image/png",
            )
        },
    )
    assert f.status_code == 200, f.text
    assert (
        client.get(
            f"{API}/matters/{obj['id']}", headers=env[1]["admin_staff"]
        ).status_code
        == 404
    )
    obj = advance(client, env, obj, "submit")
    assert obj["overdue"] and obj["task_status"] == "pending"
    assert advance(client, env, obj, "submit")["task_id"] == obj["task_id"]
    task = db.get(FulfillmentTask, uuid.UUID(obj["task_id"]))
    assert (
        task.order_id is None
        and task.customer_id is None
        and str(task.source_id) == obj["id"]
    )
    assert (
        client.post(
            f"{API}/department-tasks/{obj['task_id']}/receive", headers=env[1]["admin"]
        ).status_code
        == 404
    )
    obj = advance(client, env, obj, "receive", "admin_staff")
    obj = advance(client, env, obj, "start", "admin_staff")
    obj = advance(client, env, obj, "progress", "admin_staff", content="测试已核实事项")
    obj = advance(
        client, env, obj, "complete", "admin_staff", content="测试行政处理结果已回传"
    )
    assert (
        obj["task_status"] == "completed"
        and not obj["overdue"]
        and obj["result"] == "测试行政处理结果已回传"
    )
    assert len(obj["history"]) == 5
    assert (
        client.get(
            f"{API}/business-files/download/{f.json()['id']}/content",
            headers=env[1]["sales_a"],
        ).status_code
        == 200
    )
    assert (
        client.get(
            f"{API}/finance/business/", headers=env[1]["admin_staff"]
        ).status_code
        == 403
    )
    assert (
        client.get(f"{API}/customers/", headers=env[1]["admin_staff"]).status_code
        == 403
    )
    assert scan_once(engine)["events"] == 3
    assert scan_once(engine)["events"] == 0
    notices = client.get(f"{API}/notices/", headers=env[1]["sales_a"]).json()
    assert any(
        n["source_type"] == "matter" and "complete" in n["kind"] for n in notices
    )
    audit = client.get(
        f"{API}/matters/{obj['id']}/audit", headers=env[1]["admin_staff"]
    ).json()
    assert all(a["action"] != "matter.save" for a in audit)


def test_same_mechanism_supports_publicity_and_office_supervision_without_hr_expansion(
    client, matters, db
):
    for kind, handler in (("publicity", "publicity"), ("supervision", "office")):
        _, obj = create(client, matters, kind, role="hr")
        obj = advance(client, matters, obj, "submit", "hr")
        assert (
            client.get(
                f"{API}/matters/",
                headers=matters[1][handler],
                params={"kind": kind, "search": obj["code"]},
            ).json()["count"]
            == 1
        )
        obj = advance(client, matters, obj, "receive", handler)
        obj = advance(
            client, matters, obj, "complete", handler, content="测试同源部门协作完成"
        )
        assert obj["status"] == "completed" and obj["kind"] == kind
    assert (
        len(
            db.exec(
                select(FulfillmentTask).where(col(FulfillmentTask.kind) == "matter")
            ).all()
        )
        == 2
    )


def test_default_deny_list_search_files_draft_cancel_and_actor_payload(client, matters):
    env = matters
    data, obj = create(client, env)
    bad = {
        **data,
        "request_id": str(uuid.uuid4()),
        "code": "SPOOF",
        "creator_id": env[0]["sales_b"]["employee_id"],
    }
    assert (
        client.post(f"{API}/matters/", headers=env[1]["sales_a"], json=bad).status_code
        == 422
    )
    f = client.post(
        f"{API}/business-files/matter/{obj['id']}",
        headers=env[1]["sales_a"],
        files={"file": ("test.txt", b"test draft", "text/plain")},
    ).json()
    obj = advance(client, env, obj, "cancel", reason="测试未提交取消")
    for role in ("sales_b", "admin_staff", "publicity", "office"):
        assert (
            client.get(f"{API}/matters/{obj['id']}", headers=env[1][role]).status_code
            == 404
        )
        assert (
            client.get(
                f"{API}/matters/", headers=env[1][role], params={"search": obj["code"]}
            ).json()["count"]
            == 0
        )
        assert (
            client.get(
                f"{API}/business-files/download/{f['id']}/content", headers=env[1][role]
            ).status_code
            == 404
        )
    _, obj = create(client, env)
    obj = advance(client, env, obj, "submit")
    assert act(client, env, obj, "receive", "publicity").status_code == 404
    assert (
        act(client, env, obj, "complete", "sales_a", content="不能自完成").status_code
        == 403
    )
    assert (
        client.get(
            f"{API}/matters/",
            headers=env[1]["sales_a"],
            params={"date_from": "2026-12-12", "date_to": "2026-12-01"},
        ).status_code
        == 422
    )


def test_task_failure_rolls_back_then_concurrent_submit_one_task(client, matters, db):
    _, obj = create(client, matters)
    db.exec(
        text(
            "CREATE FUNCTION m61_fail() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'test rollback' USING ERRCODE='23514'; END $$"
        )
    )
    db.exec(
        text(
            "CREATE TRIGGER m61_fail BEFORE INSERT ON fulfillmenttask FOR EACH ROW EXECUTE FUNCTION m61_fail()"
        )
    )
    db.commit()
    try:
        assert act(client, matters, obj, "submit").status_code == 409
        db.expire_all()
        assert db.get(DepartmentMatter, uuid.UUID(obj["id"])).status == "draft"
        assert not db.exec(
            select(FulfillmentTask).where(col(FulfillmentTask.kind) == "matter")
        ).all()
    finally:
        db.exec(text("DROP TRIGGER m61_fail ON fulfillmenttask"))
        db.exec(text("DROP FUNCTION m61_fail()"))
        db.commit()
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert list(
            pool.map(
                lambda _: act(client, matters, obj, "submit").status_code, range(2)
            )
        ) == [200, 200]
    assert (
        len(
            db.exec(
                select(FulfillmentTask).where(col(FulfillmentTask.kind) == "matter")
            ).all()
        )
        == 1
    )


def test_employee_role_disable_and_multi_role_action_scope(client, matters, db):
    from app.modules.organization.models import EmployeeRole, Role

    _, obj = create(client, matters)
    obj = advance(client, matters, obj, "submit")
    obj = advance(client, matters, obj, "receive", "admin_staff")
    role = Role(
        name="测试事项全读不能自动全操作",
        permissions=["matters.read"],
        customer_scope="all",
    )
    db.add(role)
    db.flush()
    db.add(
        EmployeeRole(
            employee_id=uuid.UUID(matters[0]["publicity"]["employee_id"]),
            role_id=role.id,
        )
    )
    db.commit()
    assert (
        client.get(
            f"{API}/matters/{obj['id']}", headers=matters[1]["publicity"]
        ).status_code
        == 200
    )
    assert (
        act(
            client, matters, obj, "complete", "publicity", content="禁止跨部门处理"
        ).status_code
        == 404
    )
    employee = db.get(Employee, uuid.UUID(matters[0]["admin_staff"]["employee_id"]))
    employee.is_active = False
    db.add(employee)
    db.commit()
    assert (
        act(
            client, matters, obj, "complete", "admin_staff", content="停用不得处理"
        ).status_code
        == 403
    )


def test_matter_notice_failure_retries_in_existing_worker(client, matters, db):
    from app.modules.shipping.models import ShippingEvent

    _, obj = create(client, matters)
    advance(client, matters, obj, "submit")
    db.exec(
        text(
            "CREATE FUNCTION m61_notice_fail() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN IF NEW.source_type='matter' THEN RAISE EXCEPTION 'test rollback' USING ERRCODE='23514'; END IF; RETURN NEW; END $$"
        )
    )
    db.exec(
        text(
            "CREATE TRIGGER m61_notice_fail BEFORE INSERT ON inboxnotice FOR EACH ROW EXECUTE FUNCTION m61_notice_fail()"
        )
    )
    db.commit()
    try:
        assert scan_once(engine)["failed"] == 1
        db.expire_all()
        assert (
            db.exec(
                select(ShippingEvent).where(col(ShippingEvent.source_type) == "matter")
            )
            .one()
            .state
            == "failed"
        )
        assert (
            client.get(f"{API}/notices/", headers=matters[1]["admin_staff"]).json()
            == []
        )
    finally:
        db.exec(text("DROP TRIGGER m61_notice_fail ON inboxnotice"))
        db.exec(text("DROP FUNCTION m61_notice_fail()"))
        db.commit()
    assert scan_once(engine)["events"] == 1
    assert scan_once(engine)["events"] == 0
    assert any(
        n["source_type"] == "matter"
        for n in client.get(f"{API}/notices/", headers=matters[1]["admin_staff"]).json()
    )


def test_date_max_filter_does_not_overflow(client, matters):
    _, obj = create(client, matters)
    result = client.get(
        f"{API}/matters/",
        headers=matters[1]["sales_a"],
        params={"date_to": "9999-12-31"},
    )
    assert result.status_code == 200 and result.json()["count"] == 1
