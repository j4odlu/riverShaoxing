"""Real four-year service/API integration; run only via guarded test_backend.py.

The authoring agent does not run this suite while the parent owns river_test.
"""

import importlib.util
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlmodel import select

from app.modules.customers.models import Customer
from app.modules.organization.models import Employee, EmployeeRole, Role
from tests.test_m1 import demo as base_demo  # noqa: F401
from tests.test_m2 import m2 as base_m2  # noqa: F401
from tests.test_m3_1 import stock as stock_base  # noqa: F401
from tests.test_m6_1 import matters as matters  # noqa: F401

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "m6_seed_history", ROOT / "scripts/seed_history.py"
)
assert SPEC and SPEC.loader
history = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(history)


def snapshot(db, models):
    return {
        model.__name__: {
            str(getattr(obj, "id", getattr(obj, "employee_id", "")))
            + ":"
            + str(getattr(obj, "role_id", "")): obj.model_dump(mode="json")
            for obj in db.exec(select(model)).all()
        }
        for model in models
    }


def test_history_four_year_real_business_current_authorization_and_no_old_data_rewrite(
    client, matters, db
):
    accounts, headers = matters[:2]
    headers = dict(headers)
    manager = client.post(
        "/api/v1/login/access-token",
        data={
            "username": accounts["lab_manager"]["email"],
            "password": accounts["lab_manager"]["password"],
        },
    )
    assert manager.status_code == 200, manager.text
    headers["lab_manager"] = {
        "Authorization": "Bearer " + manager.json()["access_token"]
    }
    before = snapshot(db, (Customer, Employee, Role, EmployeeRole))
    run = history.build_history(client, db, accounts, headers, uuid.uuid4().hex[:10])
    assert len(run.manifest["checks"]) >= 114
    assert all(c["passed"] for c in run.manifest["checks"])
    assert set(run.manifest["records"]) == {"2023", "2024", "2025", "2026"}
    db.expire_all()
    after = snapshot(db, (Customer, Employee, Role, EmployeeRole))
    for model, rows in before.items():
        assert all(after[model][key] == value for key, value in rows.items()), model
    assert len(after["Customer"]) == len(before["Customer"]) + 4
    for year, records in run.manifest["timestamp_imports"].items():
        assert records
        assert all(
            value.startswith(year)
            for row in records
            for value in row["simulated"].values()
        )


def test_history_core_refuses_nonlocal_or_production_database():
    for url in (
        "postgresql://user:unused@127.0.0.1:55439/river_prod",
        "postgresql://user:unused@remote.example:55439/river_dev",
        "postgresql://user:unused@127.0.0.1:5432/river_dev",
    ):
        session = SimpleNamespace(bind=SimpleNamespace(url=url))
        with pytest.raises(RuntimeError, match="explicit local"):
            history.build_history(None, session, {}, {}, "12345678ab")
