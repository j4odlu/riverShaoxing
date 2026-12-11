import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import text
from sqlmodel import select

from app.core.db import engine
from app.demo_m5 import seed_m5
from app.modules.customers.models import Customer
from app.modules.files.router import ROOT
from app.modules.organization.models import Employee
from app.modules.service_records.models import ServiceRecord
from app.modules.shipping.dispatch import scan_once
from app.modules.shipping.models import ShippingEvent
from tests.test_m1 import demo as base_demo  # noqa: F401
from tests.test_m2 import m2 as base_m2  # noqa: F401
from tests.test_m3_1 import stock as stock_base  # noqa: F401

API = "/api/v1"


@pytest.fixture
def services(stock_base, db):  # noqa:F811
    seed_m5(db)
    yield stock_base


def payload(services):
    stock = services
    customer = next(c for c in stock[3] if c["code"] == "DEMO-A-1")
    product = next(p for p in stock[2] if p["code"] == "DEMO-FG-1")
    return {
        "code": f"SRV-{uuid.uuid4().hex[:10]}",
        "request_id": str(uuid.uuid4()),
        "customer_id": customer["id"],
        "service_date": "2026-12-10",
        "mode": "onsite",
        "location": "测试现场",
        "order_id": None,
        "product_ids": [product["id"]],
        "purpose": "测试服务目的",
        "content": "测试现场服务过程",
        "customer_feedback": "测试客户意见",
        "result": "测试结果",
        "follow_up": "测试后续",
    }


def create(client, services, data=None):
    data = data or payload(services)
    r = client.post(f"{API}/service-records/", headers=services[1]["tech_a"], json=data)
    assert r.status_code == 200, r.text
    return data, r.json()


def submit(client, services, obj):
    return client.post(
        f"{API}/service-records/{obj['id']}/submit",
        headers=services[1]["tech_a"],
        json={"version": obj["version"]},
    )


def test_independent_service_products_draft_submit_supplement_and_sales_notice(
    client, services
):
    data, obj = create(client, services)
    assert (
        obj["order_id"] is None and obj["products"][0]["id"] == data["product_ids"][0]
    )
    assert (
        client.post(
            f"{API}/service-records/", headers=services[1]["tech_a"], json=data
        ).json()["id"]
        == obj["id"]
    )
    assert (
        client.get(
            f"{API}/service-records/{obj['id']}", headers=services[1]["sales_a"]
        ).status_code
        == 404
    )
    update = {k: v for k, v in data.items() if k != "request_id"}
    update.update(version=obj["version"], content="测试修改草稿正文")
    update["product_ids"] = []
    r = client.put(
        f"{API}/service-records/{obj['id']}", headers=services[1]["tech_a"], json=update
    )
    assert r.status_code == 200, r.text
    obj = r.json()
    own_audit = client.get(
        f"{API}/service-records/{obj['id']}/audit", headers=services[1]["tech_a"]
    ).json()
    changed_products = next(a for a in own_audit if "products" in a["changes"])
    assert changed_products["changes"]["products"]["after"] == []
    assert (
        changed_products["changes"]["products"]["before"][0]["item_id"]
        == data["product_ids"][0]
    )
    assert submit(client, services, obj).status_code == 200
    assert submit(client, services, obj).status_code == 200
    assert (
        client.put(
            f"{API}/service-records/{obj['id']}",
            headers=services[1]["tech_a"],
            json=dict(update, version=3),
        ).status_code
        == 409
    )
    assert scan_once(engine)["events"] == 1
    notices = client.get(f"{API}/notices/", headers=services[1]["sales_a"]).json()
    assert len(notices) == 1 and notices[0]["source_type"] == "service_record"
    assert (
        client.post(
            f"{API}/notices/{notices[0]['id']}/read", headers=services[1]["sales_a"]
        ).status_code
        == 200
    )
    supplement = {
        "request_id": str(uuid.uuid4()),
        "reason": "测试有痕纠错",
        "content": "测试追加内容",
    }
    first = client.post(
        f"{API}/service-records/{obj['id']}/supplements/add",
        headers=services[1]["tech_a"],
        json=supplement,
    )
    assert first.status_code == 200, first.text
    second = client.post(
        f"{API}/service-records/{obj['id']}/supplements/add",
        headers=services[1]["tech_a"],
        json=supplement,
    )
    assert (
        len(second.json()["supplements"]) == 1
        and second.json()["content"] == "测试修改草稿正文"
    )
    audit = client.get(
        f"{API}/service-records/{obj['id']}/audit", headers=services[1]["sales_a"]
    ).json()
    assert all(a["action"] != "service.save" for a in audit)
    assert any(a["action"] == "service.supplement" for a in audit)


def test_customer_reassignment_keeps_history_but_revokes_old_owner_and_notice(
    client, services, db
):
    _, obj = create(client, services)
    submit(client, services, obj)
    scan_once(engine)
    old = client.get(f"{API}/notices/", headers=services[1]["sales_a"]).json()[0]
    customer = db.get(Customer, uuid.UUID(obj["customer_id"]))
    customer.sales_employee_id = uuid.UUID(services[0]["sales_b"]["employee_id"])
    db.add(customer)
    db.commit()
    assert (
        client.get(
            f"{API}/service-records/{obj['id']}", headers=services[1]["sales_a"]
        ).status_code
        == 404
    )
    new = client.get(
        f"{API}/service-records/{obj['id']}", headers=services[1]["sales_b"]
    )
    assert new.status_code == 200
    assert new.json()["sales_employee_id"] == services[0]["sales_a"]["employee_id"]
    assert new.json()["current_sales_id"] == services[0]["sales_b"]["employee_id"]
    assert client.get(f"{API}/notices/", headers=services[1]["sales_a"]).json() == []
    assert (
        client.post(
            f"{API}/notices/{old['id']}/read", headers=services[1]["sales_a"]
        ).status_code
        == 404
    )


def test_attachments_hash_damage_missing_and_disabled_employee(client, services, db):
    _, obj = create(client, services)
    r = client.post(
        f"{API}/business-files/service_record/{obj['id']}",
        headers=services[1]["tech_a"],
        files={
            "file": (
                "现场.png",
                b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x04\x00\x00\x00\xb5\x1c\x0c\x02\x00\x00\x00\x0bIDATx\xdac\xfc\xff\x1f\x00\x02\xeb\x01\xf5iz\x95@\x00\x00\x00\x00IEND\xaeB`\x82",
                "image/png",
            )
        },
    )
    assert r.status_code == 200, r.text
    attachment = r.json()
    assert len(attachment["sha256"]) == 64
    path = ROOT / uuid.UUID(attachment["id"]).hex
    try:
        assert (
            client.get(
                f"{API}/business-files/download/{attachment['id']}/content",
                headers=services[1]["sales_a"],
            ).status_code
            == 404
        )
        submit(client, services, obj)
        assert (
            client.get(
                f"{API}/business-files/download/{attachment['id']}/content",
                headers=services[1]["sales_a"],
            ).status_code
            == 200
        )
        path.write_bytes(b"corrupted content")
        assert (
            client.get(
                f"{API}/business-files/download/{attachment['id']}/content",
                headers=services[1]["tech_a"],
            ).status_code
            == 409
        )
        path.unlink()
        assert (
            client.get(
                f"{API}/business-files/download/{attachment['id']}/content",
                headers=services[1]["tech_a"],
            ).status_code
            == 404
        )
    finally:
        path.unlink(missing_ok=True)
    employee = db.get(Employee, uuid.UUID(services[0]["tech_a"]["employee_id"]))
    employee.is_active = False
    db.add(employee)
    db.commit()
    assert (
        client.get(
            f"{API}/service-records/{obj['id']}", headers=services[1]["tech_a"]
        ).status_code
        == 403
    )


def test_direct_api_search_scope_source_consistency_and_cancel(client, services):
    data, obj = create(client, services)
    other = next(c for c in services[3] if c["code"] == "DEMO-B-1")
    invalid = dict(
        data, code="WRONG-SOURCE", request_id=str(uuid.uuid4()), customer_id=other["id"]
    )
    assert (
        client.post(
            f"{API}/service-records/", headers=services[1]["tech_a"], json=invalid
        ).status_code
        == 404
    )
    for role in ("sales_b", "warehouse", "finance"):
        assert client.get(
            f"{API}/service-records/{obj['id']}", headers=services[1][role]
        ).status_code in (403, 404)
    assert (
        client.get(
            f"{API}/service-records/",
            headers=services[1]["sales_b"],
            params={"search": obj["code"]},
        ).json()["count"]
        == 0
    )
    assert (
        client.get(
            f"{API}/service-records/options", headers=services[1]["sales_a"]
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"{API}/service-records/{obj['id']}/cancel",
            headers=services[1]["tech_a"],
            json={"version": obj["version"], "reason": "测试错误草稿取消"},
        ).status_code
        == 200
    )
    assert submit(client, services, obj).status_code == 409


def test_submit_event_failure_atomic_and_concurrent_submit_dedupe(client, services, db):
    _, obj = create(client, services)
    db.exec(
        text(
            "CREATE FUNCTION m51_fail() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'test rollback' USING ERRCODE='23514'; END $$"
        )
    )
    db.exec(
        text(
            "CREATE TRIGGER m51_fail BEFORE INSERT ON shippingevent FOR EACH ROW EXECUTE FUNCTION m51_fail()"
        )
    )
    db.commit()
    try:
        assert submit(client, services, obj).status_code == 409
        db.expire_all()
        assert db.get(ServiceRecord, uuid.UUID(obj["id"])).status == "draft"
    finally:
        db.exec(text("DROP TRIGGER m51_fail ON shippingevent"))
        db.exec(text("DROP FUNCTION m51_fail()"))
        db.commit()
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert list(
            pool.map(lambda _: submit(client, services, obj).status_code, range(2))
        ) == [200, 200]
    assert len(db.exec(select(ShippingEvent)).all()) == 1
    with ThreadPoolExecutor(max_workers=2) as pool:
        reports = list(pool.map(lambda _: scan_once(engine), range(2)))
    assert sum(r["events"] for r in reports) == 1


def test_readonly_grant_and_global_audit_cannot_expose_draft_history(
    client, services, db
):
    from sqlmodel import col, delete

    from app.modules.customers.models import CustomerGrant
    from app.modules.organization.models import EmployeeRole, Role

    data, obj = create(client, services)
    employee_id = uuid.UUID(services[0]["sales_b"]["employee_id"])
    db.exec(delete(EmployeeRole).where(col(EmployeeRole.employee_id) == employee_id))
    role = Role(
        name="测试服务仅指定只读",
        permissions=["services.read", "audit.read"],
        customer_scope="granted",
    )
    db.add(role)
    db.flush()
    db.add(EmployeeRole(employee_id=employee_id, role_id=role.id))
    db.add(
        CustomerGrant(
            employee_id=employee_id,
            customer_id=uuid.UUID(obj["customer_id"]),
            access="read",
        )
    )
    db.commit()
    headers = services[1]["sales_b"]
    uploaded = client.post(
        f"{API}/business-files/service_record/{obj['id']}",
        headers=services[1]["tech_a"],
        files={
            "file": (
                "test.png",
                b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x04\x00\x00\x00\xb5\x1c\x0c\x02\x00\x00\x00\x0bIDATx\xdac\xfc\xff\x1f\x00\x02\xeb\x01\xf5iz\x95@\x00\x00\x00\x00IEND\xaeB`\x82",
                "image/png",
            )
        },
    )
    assert uploaded.status_code == 200
    file_id = uploaded.json()["id"]
    assert client.get(f"{API}/service-records/", headers=headers).json()["count"] == 0
    assert (
        client.get(f"{API}/service-records/{obj['id']}", headers=headers).status_code
        == 404
    )
    assert (
        client.get(
            f"{API}/business-files/download/{file_id}/content", headers=headers
        ).status_code
        == 404
    )
    assert all(
        a["object_type"] not in ("service_record", "service_supplement")
        for a in client.get(f"{API}/enterprise/audit", headers=headers).json()
    )
    assert submit(client, services, obj).status_code == 200
    assert (
        client.get(f"{API}/service-records/{obj['id']}", headers=headers).json()[
            "content"
        ]
        == data["content"]
    )
    assert (
        client.get(
            f"{API}/business-files/download/{file_id}/content", headers=headers
        ).status_code
        == 200
    )
    assert all(
        a["action"] != "service.save"
        for a in client.get(f"{API}/enterprise/audit", headers=headers).json()
    )
    assert (
        client.post(
            f"{API}/service-records/{obj['id']}/supplements/add",
            headers=headers,
            json={
                "request_id": str(uuid.uuid4()),
                "reason": "forbidden",
                "content": "forbidden",
            },
        ).status_code
        == 403
    )
    db.exec(delete(CustomerGrant).where(col(CustomerGrant.employee_id) == employee_id))
    db.commit()
    assert client.get(f"{API}/service-records/", headers=headers).json()["count"] == 0
    assert (
        client.get(
            f"{API}/business-files/download/{file_id}/content", headers=headers
        ).status_code
        == 404
    )
