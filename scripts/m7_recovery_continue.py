"""Exercise new simulated API writes only in a previously verified recovery copy."""

import argparse
import hashlib
import json
import os
import re
import sys
import uuid
from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path

from backup_restore import BACKUPS, ROOT, configuration


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--result-file", type=Path, required=True)
    parser.add_argument("--confirm-local", action="store_true")
    args = parser.parse_args()
    if not args.confirm_local:
        parser.error("--confirm-local is required")
    result_file = args.result_file.resolve()
    if not result_file.is_relative_to(BACKUPS.resolve()):
        raise RuntimeError("Recovery evidence must stay in the local backup directory")
    result = json.loads(result_file.read_text(encoding="utf-8"))
    database = result.get("database", "")
    if result.get("status") != "passed" or not re.fullmatch(
        r"river_restore_[0-9a-f]{16}", database
    ):
        raise RuntimeError("Only an already verified independent recovery is allowed")
    attachments = Path(result["attachments"]).resolve()
    if attachments != result_file.parent / "attachments" or not attachments.is_dir():
        raise RuntimeError("Recovery files are not an independent sibling directory")
    values, url = configuration()
    os.environ.update(values)
    os.environ["DATABASE_URL"] = url.set(database=database).render_as_string(
        hide_password=False
    )
    os.environ["BUSINESS_WORKER_ENABLED"] = "false"
    sys.path.insert(0, str(ROOT / "backend"))
    from fastapi.testclient import TestClient
    from app.core.db import engine
    from app.main import app
    from app.modules.files import router as files

    if engine.url.database != database:
        raise RuntimeError("Application does not target the recovery database")
    files.ROOT = attachments
    accounts = json.loads(
        (ROOT / ".local/demo-accounts.json").read_text(encoding="utf-8")
    )
    output = {
        "database": database,
        "test_data": True,
        "checks": [],
        "status": "running",
    }
    prefix = "M7_RESTORE_" + uuid.uuid4().hex[:10].upper()
    try:
        with TestClient(app) as client:
            headers = {}
            for role in ("admin", "sales_a", "sales_b"):
                a = accounts[role]
                r = client.post(
                    "/api/v1/login/access-token",
                    data={"username": a["email"], "password": a["password"]},
                )
                if r.status_code != 200:
                    raise RuntimeError("Recovery role login failed")
                headers[role] = {"Authorization": "Bearer " + r.json()["access_token"]}

            def call(method, path, role="sales_a", expected=200, **kwargs):
                r = client.request(
                    method, "/api/v1" + path, headers=headers[role], **kwargs
                )
                ok = r.status_code == expected
                output["checks"].append(
                    {
                        "method": method,
                        "path": path,
                        "expected": expected,
                        "actual": r.status_code,
                        "passed": ok,
                    }
                )
                if not ok:
                    raise RuntimeError("Recovery business operation failed: " + path)
                return r

            original_finance = call("GET", "/finance/summary", "admin").json()
            customer = call(
                "POST",
                "/customers/",
                "admin",
                json={
                    "code": prefix,
                    "name": "M7恢复后模拟客户",
                    "category": "恢复验证",
                    "contact_name": "测试联系人",
                    "phone": "000000",
                    "address": "仅独立恢复副本",
                    "sales_employee_id": accounts["sales_a"]["employee_id"],
                    "technical_employee_id": accounts["tech_a"]["employee_id"],
                    "notes": "M7模拟数据，不是客户真实业务",
                },
            ).json()
            page = call("GET", "/catalog/items", params={"search": "DEMO-FG-1"}).json()
            item = next(i for i in page["data"] if i["code"] == "DEMO-FG-1")
            order = call(
                "POST",
                "/sales-orders/",
                json={
                    "code": prefix,
                    "request_id": str(uuid.uuid4()),
                    "customer_id": customer["id"],
                    "order_date": datetime.now(ZoneInfo("Asia/Shanghai"))
                    .date()
                    .isoformat(),
                    "delivery_date": datetime.now(ZoneInfo("Asia/Shanghai"))
                    .date()
                    .isoformat(),
                    "recipient": "恢复测试",
                    "recipient_phone": "000000",
                    "delivery_address": "独立恢复副本",
                    "notes": "M7模拟恢复后继续业务",
                    "lines": [
                        {"item_id": item["id"], "quantity": "2", "unit_price": "9.99"}
                    ],
                },
            ).json()
            content = "M7独立恢复附件字节验证".encode()
            file = call(
                "POST",
                f"/business-files/sales_order/{order['id']}",
                files={"file": ("恢复验证.txt", content, "text/plain")},
            ).json()
            for _ in range(2):
                order = call(
                    "POST",
                    f"/sales-orders/{order['id']}/confirm",
                    json={"version": order["version"]},
                ).json()
                if len(order["tasks"]) != 2:
                    raise RuntimeError("Recovery confirm generated duplicate tasks")
            order = call(
                "POST",
                f"/sales-orders/{order['id']}/cancel",
                json={
                    "version": order["version"],
                    "reason": "M7恢复后模拟业务完成，取消无实绩订单",
                },
            ).json()
            if order["status"] != "cancelled" or any(
                t["status"] != "cancelled" for t in order["tasks"]
            ):
                raise RuntimeError(
                    "Recovery cancellation did not preserve source consistency"
                )
            call("GET", f"/sales-orders/{order['id']}", "sales_b", expected=404)
            download = call("GET", f"/business-files/download/{file['id']}/content")
            if (
                download.content != content
                or (attachments / uuid.UUID(file["id"]).hex).read_bytes() != content
            ):
                raise RuntimeError("Recovery attachment bytes differ")
            call(
                "GET",
                f"/business-files/download/{file['id']}/content",
                "sales_b",
                expected=404,
            )
            audit = call("GET", f"/sales-orders/{order['id']}/audit").json()
            if not audit:
                raise RuntimeError("Recovery writes have no audit history")
            if call("GET", "/inventory/reconcile", "admin").json()["differences"]:
                raise RuntimeError("Recovery write exercise caused stock differences")
            if call("GET", "/finance/summary", "admin").json() != original_finance:
                raise RuntimeError("An unshipped recovery order changed finance totals")
            output.update(
                status="passed",
                prefix=prefix,
                customer_id=customer["id"],
                order_id=order["id"],
                attachment_sha256=hashlib.sha256(content).hexdigest(),
            )
    except Exception:
        output["status"] = "failed"
        raise
    finally:
        (result_file.parent / "continue-result.json").write_text(
            json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    print(
        "Recovery-only business continuation passed; evidence:",
        result_file.parent / "continue-result.json",
    )


if __name__ == "__main__":
    main()
