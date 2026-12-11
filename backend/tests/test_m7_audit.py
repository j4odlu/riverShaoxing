import uuid

from app.modules.audit.models import AuditLog
from app.modules.organization.models import EmployeeRole, Role
from tests.test_m1 import customer, update_body
from tests.test_m1 import demo as demo  # noqa:F401

API = "/api/v1"


def test_global_audit_has_customer_scope_and_revocation_and_unknown_default_deny(
    client, demo, db
):
    accounts, headers = demo
    role = Role(name="M7测试审计个人", permissions=["audit.read"], customer_scope="own")
    db.add(role)
    db.flush()
    db.add(
        EmployeeRole(
            employee_id=uuid.UUID(accounts["sales_a"]["employee_id"]), role_id=role.id
        )
    )
    db.add(
        AuditLog(
            actor_id=uuid.UUID(accounts["admin"]["employee_id"]),
            action="test.future",
            object_type="future_private_kind",
            object_id=uuid.uuid4(),
            object_code="M7_UNKNOWN_PRIVATE",
            changes={"private": "must not leak"},
        )
    )
    db.commit()
    own = customer(client, headers["sales_a"])
    other = customer(client, headers["sales_b"], "DEMO-B-1")
    response = client.get(API + "/enterprise/audit", headers=headers["sales_a"])
    assert response.status_code == 200, response.text
    ids = {x["object_id"] for x in response.json()}
    assert own["id"] in ids and other["id"] not in ids
    assert all(
        x["object_type"]
        not in {"future_private_kind", "role", "employee", "user", "department"}
        for x in response.json()
    )
    changed = client.put(
        API + "/customers/" + own["id"],
        headers=headers["admin"],
        json=update_body(own, sales_employee_id=accounts["sales_b"]["employee_id"]),
    )
    assert changed.status_code == 200, changed.text
    response = client.get(API + "/enterprise/audit", headers=headers["sales_a"])
    assert all(x["object_id"] != own["id"] for x in response.json())
    assert (
        client.get(
            API + "/customers/" + own["id"] + "/audit", headers=headers["sales_a"]
        ).status_code
        == 404
    )
    # Revoking the action permission takes effect on the existing JWT.
    role.permissions = []
    db.add(role)
    db.commit()
    assert (
        client.get(API + "/enterprise/audit", headers=headers["sales_a"]).status_code
        == 403
    )


def test_linked_employee_accounts_cannot_be_deleted_and_keep_customer_history(
    client, demo, db
):
    from app.models import User
    from app.modules.organization.models import Employee

    accounts, headers = demo
    employee = db.get(Employee, uuid.UUID(accounts["sales_a"]["employee_id"]))
    assert employee and employee.user_id
    user_id = employee.user_id
    assert (
        client.delete(API + "/users/me", headers=headers["sales_a"]).status_code == 409
    )
    assert (
        client.delete(
            API + "/users/" + str(user_id), headers=headers["admin"]
        ).status_code
        == 409
    )
    db.expire_all()
    assert db.get(Employee, employee.id).user_id == user_id and db.get(User, user_id)
    assert customer(client, headers["sales_a"])["code"] == "DEMO-A-1"
