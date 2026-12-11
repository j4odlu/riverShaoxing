import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import text
from sqlmodel import col, select

from app.core.db import engine
from app.demo_m5 import seed_m5
from app.modules.customers.models import Customer
from app.modules.files.models import BusinessAttachment
from app.modules.files.router import ROOT
from app.modules.laboratory.models import LabReport, LabRequest
from app.modules.organization.models import Employee
from app.modules.sales.models import FulfillmentTask
from app.modules.shipping.dispatch import scan_once
from app.modules.shipping.models import ShippingEvent
from tests.test_m1 import demo as base_demo  # noqa: F401
from tests.test_m2 import m2 as base_m2  # noqa: F401
from tests.test_m3_1 import stock as stock_base  # noqa: F401
from tests.test_m5_1 import create as create_service
from tests.test_m5_1 import submit as submit_service
from tests.test_m5_2 import advance as advance_feedback
from tests.test_m5_2 import create as create_feedback

API = "/api/v1"
PDF = b"%PDF-1.4\n1 0 obj <</Type /Catalog /Pages 2 0 R>> endobj\n2 0 obj <</Type /Pages /Kids [] /Count 0>> endobj\ntrailer <</Root 1 0 R>>\n%%EOF\n"


@pytest.fixture
def laboratory(stock_base, db, client):  # noqa:F811
    accounts = seed_m5(db)
    response = client.post(
        f"{API}/login/access-token",
        data={
            "username": accounts["lab_manager"]["email"],
            "password": accounts["lab_manager"]["password"],
        },
    )
    assert response.status_code == 200, response.text
    headers = {
        **stock_base[1],
        "lab_manager": {"Authorization": f"Bearer {response.json()['access_token']}"},
    }
    yield (accounts, headers, *stock_base[2:])


def payload(env):
    customer = next(c for c in env[3] if c["code"] == "DEMO-A-1")
    product = next(p for p in env[2] if p["code"] == "DEMO-FG-1")
    return {
        "code": "LAB-" + uuid.uuid4().hex[:10],
        "request_id": str(uuid.uuid4()),
        "customer_id": customer["id"],
        "product_ids": [product["id"]],
        "name": "测试通用样品实验",
        "purpose": "测试申请目的",
        "requirements": "测试通用要求",
        "sample_description": "测试样品说明",
        "desired_date": "2026-12-15",
    }


def create(client, env, data=None):
    data = data or payload(env)
    r = client.post(f"{API}/laboratory/", headers=env[1]["tech_a"], json=data)
    assert r.status_code == 200, r.text
    return data, r.json()


def act(client, env, obj, action, role="tech_a", **kwargs):
    return client.post(
        f"{API}/laboratory/{obj['id']}/{action}",
        headers=env[1][role],
        json={"version": obj["version"], **kwargs},
    )


def advance(client, env, obj, action, role="tech_a", **kwargs):
    r = act(client, env, obj, action, role, **kwargs)
    assert r.status_code == 200, r.text
    return r.json()


def processing(client, env):
    _, obj = create(client, env)
    obj = advance(client, env, obj, "submit")
    obj = advance(client, env, obj, "receive", "lab_manager")
    obj = advance(
        client,
        env,
        obj,
        "assign",
        "lab_manager",
        assignee_id=env[0]["lab"]["employee_id"],
        planned_date="2026-12-14",
    )
    return advance(client, env, obj, "start", "lab")


def execution(client, env, obj, outcome="success"):
    data = {
        "request_id": str(uuid.uuid4()),
        "execution_date": "2026-12-10",
        "content": "测试实验内容",
        "method": "测试通用方法说明",
        "process": "测试实验过程",
        "data_text": "测试原始数据：样品A观测记录",
        "result": "测试结果",
        "conclusion": "测试结论",
        "outcome": outcome,
        "remarks": "测试数据，非专业检测结论",
    }
    r = client.post(
        f"{API}/laboratory/{obj['id']}/executions/add", headers=env[1]["lab"], json=data
    )
    assert r.status_code == 200, r.text
    return data, r.json()


def completed(client, env):
    obj = processing(client, env)
    execution(client, env, obj)
    return advance(client, env, obj, "complete", "lab")


def report_data():
    return {
        "request_id": str(uuid.uuid4()),
        "code": "RPT-" + uuid.uuid4().hex[:10],
        "name": "测试通用实验报告",
        "report_date": "2026-12-10",
        "summary": "测试可发布结论摘要，非专业认证报告",
    }


def report(client, env, obj, data=None):
    data = data or report_data()
    r = client.post(
        f"{API}/laboratory/{obj['id']}/reports/add", headers=env[1]["lab"], json=data
    )
    assert r.status_code == 200, r.text
    return data, r.json()


def report_action(client, env, obj, action, role="lab_manager"):
    return client.post(
        f"{API}/laboratory/reports/{obj['id']}/{action}",
        headers=env[1][role],
        json={"revision": obj["revision"]},
    )


def upload(
    client, env, obj, kind="lab_report", role="lab", data=PDF, filename="测试报告.pdf"
):
    r = client.post(
        f"{API}/business-files/{kind}/{obj['id']}",
        headers=env[1][role],
        files={
            "file": (
                filename,
                data,
                "application/pdf" if filename.endswith(".pdf") else "text/plain",
            )
        },
    )
    assert r.status_code == 200, r.text
    return r.json()


def publish(client, env, obj):
    r = report_action(client, env, obj, "confirm")
    assert r.status_code == 200, r.text
    r = report_action(client, env, r.json(), "publish")
    assert r.status_code == 200, r.text
    return r.json()


def test_independent_request_returns_updates_and_shared_task_dedupe(
    client, laboratory, db
):
    env = laboratory
    data, obj = create(client, env)
    assert (
        obj["service_id"] is None
        and obj["feedback_id"] is None
        and obj["products"][0]["id"] == data["product_ids"][0]
    )
    obj = advance(client, env, obj, "submit")
    tid = obj["task_id"]
    assert advance(client, env, obj, "submit")["task_id"] == tid
    assert (
        client.get(
            f"{API}/laboratory/", headers=env[1]["lab_manager"], params={"mine": True}
        ).json()["count"]
        == 1
    )
    obj = advance(client, env, obj, "return", "lab_manager", reason="测试补充样品说明")
    assert obj["task_status"] == "returned"
    update = {k: v for k, v in data.items() if k != "request_id"}
    update.update(version=obj["version"], sample_description="测试已补充资料")
    r = client.put(
        f"{API}/laboratory/{obj['id']}", headers=env[1]["tech_a"], json=update
    )
    assert r.status_code == 200, r.text
    obj = r.json()
    obj = advance(client, env, obj, "submit")
    assert obj["task_id"] == tid
    obj = advance(client, env, obj, "receive", "lab_manager")
    assert advance(client, env, obj, "receive", "lab_manager")["task_id"] == tid
    obj = advance(
        client,
        env,
        obj,
        "assign",
        "lab_manager",
        assignee_id=env[0]["lab"]["employee_id"],
        planned_date="2026-12-14",
    )
    assert (
        advance(
            client,
            env,
            obj,
            "assign",
            "lab_manager",
            assignee_id=env[0]["lab"]["employee_id"],
            planned_date="2026-12-14",
        )["task_id"]
        == tid
    )
    assert (
        len(
            db.exec(
                select(FulfillmentTask).where(col(FulfillmentTask.kind) == "laboratory")
            ).all()
        )
        == 1
    )
    assert (
        client.get(
            f"{API}/customers/{obj['customer_id']}", headers=env[1]["lab"]
        ).status_code
        == 403
    )
    assert (
        client.get(f"{API}/finance/business/", headers=env[1]["lab"]).status_code == 403
    )
    assert client.post(
        f"{API}/department-tasks/{tid}/receive", headers=env[1]["lab"]
    ).status_code in (403, 404)
    assert any(h["reason"] == "测试补充样品说明" for h in obj["history"])


def test_execution_failed_rerun_raw_materials_private_and_completion_is_not_report(
    client, laboratory
):
    env = laboratory
    obj = processing(client, env)
    data, failed = execution(client, env, obj, "failed")
    assert act(client, env, obj, "complete", "lab").status_code == 409
    assert (
        client.post(
            f"{API}/laboratory/{obj['id']}/executions/add",
            headers=env[1]["lab"],
            json=data,
        ).json()["id"]
        == failed["id"]
    )
    raw = upload(
        client,
        env,
        failed,
        "lab_execution",
        data=b"test raw experiment material",
        filename="测试原始资料.txt",
    )
    assert (
        client.get(
            f"{API}/business-files/download/{raw['id']}/content",
            headers=env[1]["tech_a"],
        ).status_code
        == 404
    )
    execution(client, env, obj)
    obj = advance(client, env, obj, "complete", "lab")
    assert (
        obj["status"] == "execution_completed"
        and obj["task_status"] == "awaiting_report"
        and len(obj["executions"]) == 2
    )
    sales = client.get(
        f"{API}/laboratory/{obj['id']}", headers=env[1]["sales_a"]
    ).json()
    assert (
        sales["executions"] == []
        and sales["reports"] == []
        and sales["status"] == "execution_completed"
    )
    assert act(client, env, obj, "cancel", reason="不能删除执行历史").status_code == 409


def test_draft_confirm_publish_are_distinct_and_no_raw_report_audit_leak(
    client, laboratory
):
    env = laboratory
    obj = completed(client, env)
    _, r = report(client, env, obj)
    assert report_action(client, env, r, "publish").status_code == 409
    assert report_action(client, env, r, "confirm").status_code == 409
    f = upload(client, env, r)
    for role in ("sales_a", "tech_a"):
        h = env[1][role]
        assert client.get(f"{API}/laboratory/reports", headers=h).json()["count"] == 0
        assert (
            client.get(f"{API}/laboratory/reports/{r['id']}", headers=h).status_code
            == 404
        )
        assert (
            client.get(
                f"{API}/business-files/lab_report/{r['id']}", headers=h
            ).status_code
            == 404
        )
        assert (
            client.get(
                f"{API}/business-files/download/{f['id']}/content", headers=h
            ).status_code
            == 404
        )
        parent = client.get(f"{API}/laboratory/{obj['id']}", headers=h).json()
        assert parent["reports"] == [] and parent["executions"] == []
        audit = client.get(f"{API}/laboratory/{obj['id']}/audit", headers=h).json()
        assert all(
            x["object_type"] not in ("lab_execution", "lab_report") for x in audit
        )
    confirmed = report_action(client, env, r, "confirm").json()
    assert (
        confirmed["status"] == "confirmed"
        and confirmed["confirmed_at"]
        and not confirmed["published_at"]
    )
    assert (
        client.get(f"{API}/laboratory/reports", headers=env[1]["sales_a"]).json()[
            "count"
        ]
        == 0
    )
    assert (
        client.post(
            f"{API}/business-files/lab_report/{r['id']}",
            headers=env[1]["lab"],
            files={"file": ("forbidden.pdf", PDF, "application/pdf")},
        ).status_code
        == 409
    )
    p = report_action(client, env, confirmed, "publish")
    assert p.status_code == 200, p.text
    p = p.json()
    assert p["status"] == "published" and p["published_at"]
    parent = client.get(
        f"{API}/laboratory/{obj['id']}", headers=env[1]["tech_a"]
    ).json()
    assert (
        parent["status"] == "report_published" and parent["task_status"] == "completed"
    )
    assert (
        client.get(
            f"{API}/business-files/download/{f['id']}/content",
            headers=env[1]["sales_a"],
        ).content
        == PDF
    )
    assert (
        client.get(
            f"{API}/business-files/download/{f['id']}/content",
            headers=env[1]["sales_b"],
        ).status_code
        == 404
    )
    assert (
        client.get(f"{API}/business-files/download/{f['id']}/content").status_code
        == 401
    )
    assert report_action(client, env, p, "publish").status_code == 200
    assert scan_once(engine)["events"] >= 1
    for role in ("tech_a", "sales_a"):
        notices = client.get(f"{API}/notices/", headers=env[1][role]).json()
        assert len([n for n in notices if n["source_type"] == "lab_report"]) == 1
        audit = client.get(
            f"{API}/laboratory/{obj['id']}/audit", headers=env[1][role]
        ).json()
        assert all(
            x["object_type"] != "lab_execution" and x["action"] != "lab.report.save"
            for x in audit
        )


def test_report_versions_immutable_history_and_unpublished_next_version_hidden(
    client, laboratory
):
    env = laboratory
    obj = completed(client, env)
    data, r = report(client, env, obj)
    old_file = upload(client, env, r)
    published = publish(client, env, r)
    update = {k: v for k, v in data.items() if k != "request_id"}
    update["revision"] = published["revision"]
    update["summary"] = "非法覆盖"
    assert (
        client.put(
            f"{API}/laboratory/reports/{r['id']}", headers=env[1]["lab"], json=update
        ).status_code
        == 409
    )
    new = {
        **data,
        "request_id": str(uuid.uuid4()),
        "previous_report_id": r["id"],
        "summary": "测试更正后的摘要",
    }
    assert (
        client.post(
            f"{API}/laboratory/{obj['id']}/reports/add", headers=env[1]["lab"], json=new
        ).status_code
        == 409
    )
    new["correction_reason"] = "测试补充观测说明"
    _, second = report(client, env, obj, new)
    assert second["version"] == 2 and second["previous_report_id"] == r["id"]
    assert (
        client.get(f"{API}/laboratory/reports", headers=env[1]["sales_a"]).json()[
            "count"
        ]
        == 1
    )
    second_file = upload(client, env, second, data=PDF + b"\n% revised test evidence")
    second = publish(client, env, second)
    assert (
        client.get(f"{API}/laboratory/reports", headers=env[1]["sales_a"]).json()[
            "count"
        ]
        == 2
    )
    assert (
        client.get(
            f"{API}/business-files/download/{old_file['id']}/content",
            headers=env[1]["tech_a"],
        ).content
        == PDF
    )
    assert (
        client.get(
            f"{API}/business-files/download/{second_file['id']}/content",
            headers=env[1]["tech_a"],
        ).status_code
        == 200
    )


def test_publish_event_failure_rolls_back_and_concurrent_replay_deduplicates(
    client, laboratory, db
):
    env = laboratory
    obj = completed(client, env)
    _, r = report(client, env, obj)
    upload(client, env, r)
    r = report_action(client, env, r, "confirm").json()
    db.exec(
        text(
            "CREATE FUNCTION m53_publish_fail() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN IF NEW.source_type='lab_report' THEN RAISE EXCEPTION 'test rollback' USING ERRCODE='23514'; END IF; RETURN NEW; END $$"
        )
    )
    db.exec(
        text(
            "CREATE TRIGGER m53_publish_fail BEFORE INSERT ON shippingevent FOR EACH ROW EXECUTE FUNCTION m53_publish_fail()"
        )
    )
    db.commit()
    try:
        assert report_action(client, env, r, "publish").status_code == 409
        db.expire_all()
        assert db.get(LabReport, uuid.UUID(r["id"])).status == "confirmed"
        assert db.get(LabRequest, uuid.UUID(obj["id"])).status == "execution_completed"
        assert (
            db.get(FulfillmentTask, uuid.UUID(obj["task_id"])).status
            == "awaiting_report"
        )
    finally:
        db.exec(text("DROP TRIGGER m53_publish_fail ON shippingevent"))
        db.exec(text("DROP FUNCTION m53_publish_fail()"))
        db.commit()
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert list(
            pool.map(
                lambda _: report_action(client, env, r, "publish").status_code, range(2)
            )
        ) == [200, 200]
    assert (
        len(
            db.exec(
                select(ShippingEvent).where(
                    col(ShippingEvent.source_type) == "lab_report"
                )
            ).all()
        )
        == 1
    )


def test_customer_and_lab_assignee_changes_revoke_current_access_files_and_notices(
    client, laboratory, db
):
    env = laboratory
    obj = completed(client, env)
    _, r = report(client, env, obj)
    f = upload(client, env, r)
    publish(client, env, r)
    scan_once(engine)
    customer = db.get(Customer, uuid.UUID(obj["customer_id"]))
    customer.sales_employee_id = uuid.UUID(env[0]["sales_b"]["employee_id"])
    customer.technical_employee_id = uuid.UUID(env[0]["tech_b"]["employee_id"])
    db.add(customer)
    db.commit()
    for role in ("sales_a", "tech_a"):
        assert (
            client.get(
                f"{API}/laboratory/{obj['id']}", headers=env[1][role]
            ).status_code
            == 404
        )
        assert (
            client.get(
                f"{API}/business-files/download/{f['id']}/content", headers=env[1][role]
            ).status_code
            == 404
        )
        assert (
            client.get(f"{API}/laboratory/reports", headers=env[1][role]).json()[
                "count"
            ]
            == 0
        )
        assert client.get(f"{API}/notices/", headers=env[1][role]).json() == []
    assert (
        client.get(f"{API}/laboratory/{obj['id']}", headers=env[1]["tech_b"]).json()[
            "technical_employee_id"
        ]
        == env[0]["tech_a"]["employee_id"]
    )
    assert (
        client.get(
            f"{API}/business-files/download/{f['id']}/content",
            headers=env[1]["sales_b"],
        ).status_code
        == 200
    )
    staff = db.get(Employee, uuid.UUID(env[0]["lab"]["employee_id"]))
    staff.is_active = False
    db.add(staff)
    db.commit()
    assert (
        client.get(f"{API}/laboratory/{obj['id']}", headers=env[1]["lab"]).status_code
        == 403
    )


def test_source_consistency_multiple_lab_requests_cancel_and_corrupt_report(
    client, laboratory, db
):
    env = laboratory
    _, source = create_service(client, env)
    assert submit_service(client, env, source).status_code == 200
    fbdata = {
        "code": "FB-" + uuid.uuid4().hex[:10],
        "request_id": str(uuid.uuid4()),
        "customer_id": source["customer_id"],
        "category": "need",
        "title": "测试需求",
        "description": "测试实验需求",
        "product_ids": [],
        "service_id": source["id"],
    }
    _, feedback = create_feedback(client, env, fbdata)
    feedback = advance_feedback(client, env, feedback, "submit")
    data = {**payload(env), "service_id": source["id"], "feedback_id": feedback["id"]}
    _, a = create(client, env, data)
    _, b = create(
        client,
        env,
        {
            **data,
            "code": "LAB-" + uuid.uuid4().hex[:10],
            "request_id": str(uuid.uuid4()),
        },
    )
    a = advance(client, env, a, "submit")
    b = advance(client, env, b, "submit")
    assert a["task_id"] != b["task_id"]
    a = advance(client, env, a, "cancel", reason="测试样品取消")
    assert a["task_status"] == "cancelled"
    assert act(client, env, a, "submit").status_code == 409
    obj = completed(client, env)
    _, r = report(client, env, obj)
    f = upload(client, env, r)
    file = db.get(BusinessAttachment, uuid.UUID(f["id"]))
    path = ROOT / file.id.hex
    original = path.read_bytes()
    path.write_bytes(b"X" * len(original))
    try:
        assert report_action(client, env, r, "confirm").status_code == 409
    finally:
        path.write_bytes(original)
    path.unlink()
    assert report_action(client, env, r, "confirm").status_code == 404


def test_internal_data_requires_staff_object_scope_even_with_read_all_role(
    client, laboratory, db
):
    from app.modules.organization.models import EmployeeRole, Role

    env = laboratory
    own = completed(client, env)
    _, own_report = report(client, env, own)
    own_file = upload(client, env, own_report)
    other = completed(client, env)
    _, other_report = report(client, env, other)
    other_file = upload(client, env, other_report)
    # Preserve legitimate raw history but move the second task to another worker.
    other_request = db.get(LabRequest, uuid.UUID(other["id"]))
    other_request.assignee_id = uuid.UUID(env[0]["lab_manager"]["employee_id"])
    db.add(other_request)
    other_task = db.get(FulfillmentTask, uuid.UUID(other["task_id"]))
    other_task.assignee_id = other_request.assignee_id
    db.add(other_task)
    role = Role(
        name="测试客户侧实验全读不得扩大内部权限",
        permissions=["lab.read", "audit.read"],
        customer_scope="all",
    )
    db.add(role)
    db.flush()
    db.add(
        EmployeeRole(
            employee_id=uuid.UUID(env[0]["lab"]["employee_id"]), role_id=role.id
        )
    )
    db.commit()
    h = env[1]["lab"]
    assert (
        client.get(f"{API}/laboratory/{own['id']}", headers=h).json()["internal_access"]
        is True
    )
    visible = client.get(f"{API}/laboratory/{other['id']}", headers=h).json()
    assert (
        visible["internal_access"] is False
        and visible["executions"] == []
        and visible["reports"] == []
    )
    page = client.get(f"{API}/laboratory/reports", headers=h).json()
    assert page["count"] == 1 and page["data"][0]["id"] == own_report["id"]
    assert (
        client.get(
            f"{API}/laboratory/reports/{other_report['id']}", headers=h
        ).status_code
        == 404
    )
    assert (
        client.get(
            f"{API}/business-files/download/{other_file['id']}/content", headers=h
        ).status_code
        == 404
    )
    assert (
        client.get(
            f"{API}/business-files/download/{own_file['id']}/content", headers=h
        ).status_code
        == 200
    )
    audit = client.get(f"{API}/enterprise/audit", headers=h).json()
    assert all(a["object_id"] != other_report["id"] for a in audit)
    assert all(
        a["object_id"] not in [x["id"] for x in other["executions"]] for a in audit
    )


def test_lab_reassignment_revokes_raw_access_and_read_grant_only_reads_published(
    client, laboratory, db
):
    from sqlmodel import delete

    from app.modules.customers.models import CustomerGrant
    from app.modules.organization.models import EmployeeRole, Role

    env = laboratory
    obj = processing(client, env)
    _, e = execution(client, env, obj)
    raw = upload(client, env, e, "lab_execution")
    obj = advance(
        client,
        env,
        obj,
        "assign",
        "lab_manager",
        assignee_id=env[0]["lab_manager"]["employee_id"],
        planned_date="2026-12-14",
        reason="测试人员交接",
    )
    assert (
        client.get(f"{API}/laboratory/{obj['id']}", headers=env[1]["lab"]).status_code
        == 404
    )
    assert (
        client.get(
            f"{API}/business-files/download/{raw['id']}/content", headers=env[1]["lab"]
        ).status_code
        == 404
    )
    # Another request stays with lab, to verify customer read grants independently.
    source = completed(client, env)
    _, r = report(client, env, source)
    f = upload(client, env, r)
    eid = uuid.UUID(env[0]["sales_b"]["employee_id"])
    db.exec(delete(EmployeeRole).where(col(EmployeeRole.employee_id) == eid))
    role = Role(
        name="测试已发布报告指定只读",
        permissions=["lab.read", "audit.read"],
        customer_scope="granted",
    )
    db.add(role)
    db.flush()
    db.add(EmployeeRole(employee_id=eid, role_id=role.id))
    db.add(
        CustomerGrant(
            employee_id=eid, customer_id=uuid.UUID(source["customer_id"]), access="read"
        )
    )
    db.commit()
    assert (
        client.get(f"{API}/laboratory/reports", headers=env[1]["sales_b"]).json()[
            "count"
        ]
        == 0
    )
    published = publish(client, env, r)
    assert (
        client.get(
            f"{API}/business-files/download/{f['id']}/content",
            headers=env[1]["sales_b"],
        ).status_code
        == 200
    )
    assert (
        report_action(client, env, published, "publish", "sales_b").status_code == 403
    )
    assert all(
        a["action"] != "lab.report.save" and a["object_type"] != "lab_execution"
        for a in client.get(f"{API}/enterprise/audit", headers=env[1]["sales_b"]).json()
    )


def test_cancelled_unsubmitted_drafts_remain_private_and_confirmed_report_can_be_corrected(
    client, laboratory
):
    env = laboratory
    _, fb = create_feedback(client, env)
    private_file = client.post(
        f"{API}/business-files/feedback/{fb['id']}",
        headers=env[1]["tech_a"],
        files={"file": ("draft.txt", b"private draft evidence", "text/plain")},
    ).json()
    cancelled = advance_feedback(client, env, fb, "cancel", reason="测试未提交反馈取消")
    assert cancelled["submitted_at"] is None
    assert (
        client.get(f"{API}/feedback/{fb['id']}", headers=env[1]["sales_a"]).status_code
        == 404
    )
    assert (
        client.get(f"{API}/feedback/", headers=env[1]["sales_a"]).json()["count"] == 0
    )
    assert (
        client.get(
            f"{API}/business-files/download/{private_file['id']}/content",
            headers=env[1]["sales_a"],
        ).status_code
        == 404
    )
    _, draft = create(client, env)
    draft = advance(client, env, draft, "cancel", reason="测试未提交实验取消")
    assert (
        client.get(
            f"{API}/laboratory/{draft['id']}", headers=env[1]["sales_a"]
        ).status_code
        == 404
    )
    assert (
        client.get(f"{API}/laboratory/", headers=env[1]["sales_a"]).json()["count"] == 0
    )
    _, submitted = create(client, env)
    submitted = advance(client, env, submitted, "submit")
    submitted = advance(client, env, submitted, "cancel", reason="测试已提交实验取消")
    assert (
        client.get(
            f"{API}/laboratory/{submitted['id']}", headers=env[1]["sales_a"]
        ).status_code
        == 200
    )
    source = completed(client, env)
    data, r = report(client, env, source)
    upload(client, env, r)
    confirmed = report_action(client, env, r, "confirm").json()
    correction = {
        **data,
        "request_id": str(uuid.uuid4()),
        "previous_report_id": confirmed["id"],
        "correction_reason": "测试确认后发现摘要错误，未发布更正",
        "summary": "测试正确摘要",
    }
    _, new = report(client, env, source, correction)
    upload(client, env, new)
    assert report_action(client, env, confirmed, "publish").status_code == 409
    published = publish(client, env, new)
    assert published["version"] == 2
    visible = client.get(f"{API}/laboratory/reports", headers=env[1]["sales_a"]).json()
    assert visible["count"] == 1 and visible["data"][0]["id"] == new["id"]


def test_published_report_notification_failure_retries_with_business_state_preserved(
    client, laboratory, db
):
    env = laboratory
    obj = completed(client, env)
    _, r = report(client, env, obj)
    upload(client, env, r)
    publish(client, env, r)
    db.exec(
        text(
            "CREATE FUNCTION m53_notice_fail() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN IF NEW.source_type='lab_report' THEN RAISE EXCEPTION 'test notice' USING ERRCODE='23514'; END IF; RETURN NEW; END $$"
        )
    )
    db.exec(
        text(
            "CREATE TRIGGER m53_notice_fail BEFORE INSERT ON inboxnotice FOR EACH ROW EXECUTE FUNCTION m53_notice_fail()"
        )
    )
    db.commit()
    try:
        assert scan_once(engine)["failed"] == 1
        db.expire_all()
        assert db.get(LabReport, uuid.UUID(r["id"])).status == "published"
        assert (
            db.exec(
                select(ShippingEvent).where(
                    col(ShippingEvent.source_type) == "lab_report"
                )
            )
            .one()
            .state
            == "failed"
        )
        assert not [
            n
            for n in client.get(f"{API}/notices/", headers=env[1]["sales_a"]).json()
            if n["source_type"] == "lab_report"
        ]
    finally:
        db.exec(text("DROP TRIGGER m53_notice_fail ON inboxnotice"))
        db.exec(text("DROP FUNCTION m53_notice_fail()"))
        db.commit()
    assert scan_once(engine)["events"] == 1
    assert scan_once(engine)["events"] == 0
    assert (
        len(
            [
                n
                for n in client.get(f"{API}/notices/", headers=env[1]["sales_a"]).json()
                if n["source_type"] == "lab_report"
            ]
        )
        == 1
    )
