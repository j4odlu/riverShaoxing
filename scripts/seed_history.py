"""Manual local HISTORY_TEST import through real APIs, never application startup.

Only newly created objects and their owned children receive explicitly simulated
historical timestamps. Existing business data, identities and grants are untouched.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
PDF = b"%PDF-1.4\n1 0 obj <</Type /Catalog /Pages 2 0 R>> endobj\n2 0 obj <</Type /Pages /Kids [] /Count 0>> endobj\ntrailer <</Root 1 0 R>>\n%%EOF\n"
YEARS = (2023, 2024, 2025, 2026)


def login_headers(client: Any, accounts: dict) -> dict:
    headers = {}
    for role in ("admin", "sales_a", "sales_b", "tech_a", "lab", "lab_manager"):
        account = accounts[role]
        if not account.get("password"):
            raise RuntimeError(
                f"Missing local credential for {role}; rerun manual seed_m6 first"
            )
        response = client.post(
            "/api/v1/login/access-token",
            data={
                "username": account["email"],
                "password": account["password"],
            },
        )
        if response.status_code != 200:
            raise RuntimeError(
                f"Local role login failed: {role} ({response.status_code})"
            )
        headers[role] = {"Authorization": "Bearer " + response.json()["access_token"]}
    return headers


class HistoryRun:
    def __init__(
        self, client: Any, session: Any, accounts: dict, headers: dict, run_id: str
    ):
        if not re.fullmatch(r"[a-z0-9]{8,12}", run_id):
            raise ValueError("run_id must be 8-12 lowercase alphanumeric characters")
        self.client, self.session, self.accounts, self.headers = (
            client,
            session,
            accounts,
            headers,
        )
        self.prefix = "HISTORY_TEST_" + run_id.upper()
        self.manifest: dict = {
            "test_data": True,
            "prefix": self.prefix,
            "years": list(YEARS),
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "time_policy": "Explicit simulated import: only this run's new objects/owned children; original timestamps preserved here",
            "records": {},
            "timestamp_imports": {},
            "checks": [],
        }
        self.year_roots: dict[int, dict[str, set]] = {y: {} for y in YEARS}

    def call(self, method: str, path: str, role: str = "admin", **kwargs: Any) -> Any:
        response = self.client.request(
            method, "/api/v1" + path, headers=self.headers[role], **kwargs
        )
        if response.status_code != 200:
            # API business errors contain no access token/password; never log headers.
            raise RuntimeError(
                f"{method} {path}: {response.status_code}: {response.text[:500]}"
            )
        return response.json()

    def create(
        self,
        year: int,
        table: str,
        suffix: str,
        path: str,
        data: dict,
        role: str = "admin",
    ) -> dict:
        body = {**data, "code": f"{self.prefix}_{year}_{suffix}"}
        if table not in ("customer", "catalogitem"):
            body["request_id"] = str(uuid.uuid4())
        obj = self.call("POST", path, role, json=body)
        self.track(year, table, suffix, obj)
        return obj

    def track(self, year: int, table: str, key: str, obj: dict) -> None:
        self.year_roots[year].setdefault(table, set()).add(uuid.UUID(obj["id"]))
        self.manifest["records"].setdefault(str(year), {})[key] = {
            "id": obj["id"],
            "code": obj.get("code", ""),
            "table": table,
        }

    def action(self, path: str, obj: dict, role: str = "admin", **kwargs: Any) -> dict:
        return self.call("POST", path, role, json={"version": obj["version"], **kwargs})

    def check(self, name: str, passed: bool) -> None:
        self.manifest["checks"].append({"name": name, "passed": bool(passed)})
        if not passed:
            raise AssertionError(name)


def _import_owned_timestamps(run: HistoryRun, year: int) -> None:
    """Constrained import metadata, not a general update/backdating facility.

    Walk only whitelisted owned-child foreign keys from UUIDs returned by this
    run's API creates. Never traverse upwards to employee/customer/item parents.
    Changes and original timestamp values are retained in the local manifest.
    """
    from sqlalchemy import DateTime, or_, select, update
    from sqlmodel import SQLModel

    allowed = {
        "customer",
        "customerassignment",
        "catalogitem",
        "salesorder",
        "salesorderline",
        "fulfillmenttask",
        "stockdocument",
        "stockline",
        "stockledger",
        "workorder",
        "productionrecord",
        "shipment",
        "shipmentline",
        "shippingevent",
        "tracking",
        "trackinghistory",
        "dispatchdeadline",
        "financialbusiness",
        "financialallocation",
        "payment",
        "servicerecord",
        "serviceproduct",
        "servicesupplement",
        "labrequest",
        "labhistory",
        "labexecution",
        "labreport",
        "businessattachment",
        "auditlog",
    }
    owned = {key: set(values) for key, values in run.year_roots[year].items()}
    tables = SQLModel.metadata.tables
    for _ in range(10):
        changed = False
        for name in allowed & tables.keys():
            table = tables[name]
            if "id" not in table.c:
                continue
            clauses = []
            for fk in table.foreign_keys:
                parents = owned.get(fk.column.table.name)
                if parents and fk.column.name == "id":
                    clauses.append(fk.parent.in_(parents))
            if name in ("auditlog", "businessattachment", "shippingevent"):
                source_column = "object_id" if name != "shippingevent" else "source_id"
                roots = set().union(*owned.values())
                if roots:
                    clauses.append(table.c[source_column].in_(roots))
            if not clauses:
                continue
            found = set(
                run.session.execute(select(table.c.id).where(or_(*clauses))).scalars()
            )
            previous = owned.setdefault(name, set())
            if not found <= previous:
                previous.update(found)
                changed = True
        if not changed:
            break
    else:
        raise RuntimeError("Owned-child closure failed to converge")

    # Each root with a code must still have this run's exact unique prefix.
    for name, ids in run.year_roots[year].items():
        table = tables[name]
        if "code" in table.c:
            codes = run.session.execute(
                select(table.c.code).where(table.c.id.in_(ids))
            ).scalars()
            if not all(str(code).startswith(run.prefix + "_") for code in codes):
                raise RuntimeError(
                    "Refusing timestamp import outside this HISTORY_TEST run"
                )

    originals = []
    oldest: datetime | None = None
    for name, ids in owned.items():
        table = tables[name]
        # Never rewrite scheduler deadlines, business dates, or received quantities.
        columns = [
            c
            for c in table.c
            if isinstance(c.type, DateTime)
            and c.name
            not in (
                "due_at",
                "available_at",
                "next_attempt_at",
                "shipping_at",
                "expected_at",
                "signed_at",
            )
        ]
        if not columns or not ids:
            continue
        for row in run.session.execute(
            select(table.c.id, *columns).where(table.c.id.in_(ids))
        ).mappings():
            values = {c.name: row[c.name] for c in columns if row[c.name] is not None}
            for value in values.values():
                if (
                    value.year >= 2026
                ):  # Preserve explicitly supplied historical shipping dates.
                    oldest = min(oldest, value) if oldest else value
            originals.append((table, row["id"], values))
    base = datetime(year, 6, 15, 2, 0, tzinfo=timezone.utc)
    exported = []
    for table, object_id, values in originals:
        converted = {
            name: base + (value - oldest)
            for name, value in values.items()
            if value.year >= 2026 and oldest is not None
        }
        if converted:
            run.session.execute(
                update(table).where(table.c.id == object_id).values(**converted)
            )
            exported.append(
                {
                    "table": table.name,
                    "id": str(object_id),
                    "original": {k: v.isoformat() for k, v in values.items()},
                    "simulated": {k: v.isoformat() for k, v in converted.items()},
                }
            )
    # Explicit business audit marker: not an invisible alteration of historical data.
    from app.modules.audit.models import AuditLog
    from app.models import User
    from sqlmodel import col, select as model_select

    actor = run.session.exec(
        model_select(User).where(col(User.email) == run.accounts["admin"]["email"])
    ).one()
    customer_id = uuid.UUID(run.manifest["records"][str(year)]["CUSTOMER"]["id"])
    run.session.add(
        AuditLog(
            actor_id=actor.id,
            object_type="customer",
            object_id=customer_id,
            object_code=f"{run.prefix}_{year}_CUSTOMER",
            action="history_test.simulated_import",
            changes={
                "test_data": True,
                "year": year,
                "note": "模拟导入时间；不是真实历史业务，原时间保存在本地manifest",
            },
        )
    )
    run.session.commit()
    run.manifest["timestamp_imports"][str(year)] = exported


def build_history(
    client: Any,
    session: Any,
    accounts: dict,
    headers: dict,
    run_id: str,
    *,
    _run: HistoryRun | None = None,
) -> HistoryRun:
    """Exercise real HTTP handlers and services. Caller supplies isolated/local session.

    This function intentionally does not seed/modify existing users or permissions.
    CLI has a stricter dev-only guard; integration tests may call it in river_test.
    """
    from sqlalchemy.engine import make_url

    url = make_url(str(session.bind.url))
    if (
        url.host != "127.0.0.1"
        or url.port != 55439
        or url.database not in ("river_dev", "river_test")
    ):
        raise RuntimeError(
            "History fixtures require explicit local river_dev/river_test"
        )
    run = _run or HistoryRun(client, session, accounts, headers, run_id)
    dictionaries = run.call("GET", "/catalog/dictionaries")
    category = next(c for c in dictionaries["categories"] if c["is_active"])
    unit = next(c for c in dictionaries["units"] if c["is_active"])
    items = {}
    for key, sellable in (("FG", True), ("RAW", False)):
        items[key] = run.create(
            2023,
            "catalogitem",
            key,
            "/catalog/items",
            {
                "name": "跨年度模拟测试" + ("成品" if sellable else "原材料"),
                "specification": "HISTORY_TEST 非真实产品",
                "category_id": category["id"],
                "unit_id": unit["id"],
                "is_sellable": sellable,
                "is_production": True,
                "is_stocked": True,
                "notes": "测试数据；仅验证跨年业务与查询，不证明历史真实性或大数据性能",
            },
        )
    warehouses = run.call("GET", "/inventory/warehouses")
    raw_wh = next(w for w in warehouses if w["code"] == "M3-RAW" and w["is_active"])
    fg_wh = next(w for w in warehouses if w["code"] == "M3-FG" and w["is_active"])
    run.manifest["items"] = {key: obj["id"] for key, obj in items.items()}
    for year in YEARS:
        day, due = f"{year}-06-15", f"{year}-06-20"
        customer = run.create(
            year,
            "customer",
            "CUSTOMER",
            "/customers/",
            {
                "name": f"{year}年跨年度模拟测试客户",
                "category": "HISTORY_TEST跨年模拟",
                "contact_name": "模拟联系人",
                "phone": "000-00000000",
                "address": "仅本地模拟，不含真实客户信息",
                "sales_employee_id": accounts["sales_a"]["employee_id"],
                "technical_employee_id": accounts["tech_a"]["employee_id"],
                "notes": f"HISTORY_TEST 模拟 {year} 年导入，非真实经营历史",
            },
        )
        order = run.create(
            year,
            "salesorder",
            "ORDER",
            "/sales-orders/",
            {
                "customer_id": customer["id"],
                "order_date": day,
                "delivery_date": due,
                "recipient": "模拟收件人",
                "recipient_phone": "000-00000000",
                "delivery_address": "HISTORY_TEST本地测试地址",
                "notes": "测试订单：M2净价无税假设，非真实经营收入",
                "lines": [
                    {
                        "item_id": items["FG"]["id"],
                        "quantity": "20",
                        "unit_price": "100.00",
                    }
                ],
            },
            "sales_a",
        )
        order = run.action(f"/sales-orders/{order['id']}/confirm", order, "sales_a")
        pricing = run.call("GET", f"/sales-orders/{order['id']}/pricing")
        run.check(f"{year} exact order total", Decimal(pricing["total_amount"]) == 2000)
        receipt = run.create(
            year,
            "stockdocument",
            "RECEIPT",
            "/inventory/documents",
            {
                "warehouse_id": raw_wh["id"],
                "kind": "receipt",
                "business_date": day,
                "source_description": "HISTORY_TEST模拟期初原料入库",
                "lines": [{"item_id": items["RAW"]["id"], "quantity": "150"}],
            },
        )
        run.action(f"/inventory/documents/{receipt['id']}/confirm", receipt)
        work = run.create(
            year,
            "workorder",
            "WORK",
            "/production/work-orders",
            {
                "order_line_id": order["lines"][0]["id"],
                "quantity": "20",
                "start_date": day,
                "due_date": due,
                "owner_id": accounts["production"]["employee_id"],
                "notes": "HISTORY_TEST模拟生产工单",
            },
        )
        work = run.action(f"/production/work-orders/{work['id']}/actions/release", work)
        issue = run.create(
            year,
            "stockdocument",
            "ISSUE",
            f"/production/work-orders/{work['id']}/materials",
            {
                "warehouse_id": raw_wh["id"],
                "kind": "material_issue",
                "business_date": day,
                "source_description": "HISTORY_TEST模拟领料",
                "lines": [{"item_id": items["RAW"]["id"], "quantity": "30"}],
            },
        )
        run.action(f"/production/stock-documents/{issue['id']}/confirm", issue)
        returned = run.create(
            year,
            "stockdocument",
            "RETURN",
            f"/production/work-orders/{work['id']}/materials",
            {
                "warehouse_id": raw_wh["id"],
                "kind": "material_return",
                "business_date": day,
                "original_issue_id": issue["id"],
                "source_description": "HISTORY_TEST模拟退料",
                "lines": [{"item_id": items["RAW"]["id"], "quantity": "5"}],
            },
        )
        run.action(f"/production/stock-documents/{returned['id']}/confirm", returned)
        record = run.call(
            "POST",
            f"/production/work-orders/{work['id']}/records",
            json={
                "request_id": str(uuid.uuid4()),
                "production_date": day,
                "good_quantity": "20",
                "rejected_quantity": "0",
                "notes": "HISTORY_TEST模拟生产实绩",
            },
        )
        run.track(year, "productionrecord", "PRODUCTION_RECORD", record)
        finished = run.create(
            year,
            "stockdocument",
            "FINISHED",
            f"/production/work-orders/{work['id']}/finished-receipts",
            {
                "warehouse_id": fg_wh["id"],
                "business_date": day,
                "quantity": "20",
                "source_description": "HISTORY_TEST模拟完工入库",
            },
        )
        run.action(f"/production/stock-documents/{finished['id']}/confirm", finished)
        shipment = run.create(
            year,
            "shipment",
            "SHIPMENT",
            "/shipments/",
            {
                "order_id": order["id"],
                "warehouse_id": fg_wh["id"],
                "shipping_date": day,
                "notes": "HISTORY_TEST模拟发货",
                "lines": [{"order_line_id": order["lines"][0]["id"], "quantity": "20"}],
            },
        )
        shipment = run.action(f"/shipments/{shipment['id']}/actions/confirm", shipment)
        shipment_stock = run.call(
            "GET", f"/inventory/documents/{shipment['stock_document_id']}"
        )
        run.track(year, "stockdocument", "SHIPMENT_STOCK", shipment_stock)
        tracking = run.call(
            "POST",
            f"/shipments/{shipment['id']}/tracking",
            json={
                "request_id": str(uuid.uuid4()),
                "carrier": "HISTORY_TEST模拟物流",
                "tracking_number": f"{run.prefix}_{year}",
                "status": "delivered",
                "shipping_at": day + "T10:00:00+08:00",
                "signed_at": day + "T11:00:00+08:00",
                "notes": "测试物流状态，非真实承运轨迹",
            },
        )
        run.track(year, "tracking", "TRACKING", tracking)
        businesses = run.call(
            "GET", "/finance/business/", params={"search": order["code"], "limit": 100}
        )["data"]
        business = next(b for b in businesses if b["shipment_id"] == shipment["id"])
        business = run.action(f"/finance/business/{business['id']}/confirm", business)
        run.track(year, "financialbusiness", "FINANCE", business)
        payment = run.create(
            year,
            "payment",
            "PAYMENT",
            "/finance/payments/",
            {
                "business_id": business["id"],
                "direction": "receipt",
                "amount": "2000.00",
                "currency": "CNY",
                "paid_on": day,
                "method": "HISTORY_TEST模拟收款记录",
                "counterparty": "模拟往来方",
                "notes": "测试记录，不进行银行操作、不代表会计收入",
            },
        )
        run.action(f"/finance/payments/{payment['id']}/confirm", payment)
        service = run.create(
            year,
            "servicerecord",
            "SERVICE",
            "/service-records/",
            {
                "customer_id": customer["id"],
                "service_date": day,
                "mode": "remote",
                "order_id": order["id"],
                "product_ids": [items["FG"]["id"]],
                "purpose": "HISTORY_TEST跨年模拟服务",
                "content": "测试技术沟通，无真实现场作业",
                "result": "模拟结果",
                "follow_up": "仅验证历史查询",
            },
            "tech_a",
        )
        run.action(f"/service-records/{service['id']}/submit", service, "tech_a")
        _make_lab(run, year, customer, items["FG"], day, due, service, publish=True)
        if year == 2026:
            _make_lab(
                run, year, customer, items["FG"], day, due, service, publish=False
            )
        _import_owned_timestamps(run, year)
    verify_history(run)
    return run


def _make_lab(
    run: HistoryRun,
    year: int,
    customer: dict,
    item: dict,
    day: str,
    due: str,
    service: dict,
    *,
    publish: bool,
) -> None:
    suffix = "LAB" if publish else "PRIVATE_LAB"
    lab = run.create(
        year,
        "labrequest",
        suffix,
        "/laboratory/",
        {
            "customer_id": customer["id"],
            "product_ids": [item["id"]],
            "name": "HISTORY_TEST跨年模拟实验",
            "purpose": "仅验证跨年度追溯与报告权限",
            "requirements": "模拟测试要求",
            "sample_description": "模拟样品，非真实检测",
            "desired_date": due,
            "service_id": service["id"],
        },
        "tech_a",
    )
    lab = run.action(f"/laboratory/{lab['id']}/submit", lab, "tech_a")
    lab = run.action(f"/laboratory/{lab['id']}/receive", lab, "lab_manager")
    lab = run.action(
        f"/laboratory/{lab['id']}/assign",
        lab,
        "lab_manager",
        assignee_id=run.accounts["lab"]["employee_id"],
        planned_date=day,
    )
    lab = run.action(f"/laboratory/{lab['id']}/start", lab, "lab")
    execution = run.call(
        "POST",
        f"/laboratory/{lab['id']}/executions/add",
        "lab",
        json={
            "request_id": str(uuid.uuid4()),
            "execution_date": day,
            "content": "模拟实验内容",
            "method": "模拟方法",
            "process": "模拟过程",
            "data_text": "HISTORY_TEST私有模拟原始资料",
            "result": "模拟结果",
            "conclusion": "非专业检测结论",
            "outcome": "success",
            "remarks": "仅用于测试",
        },
    )
    run.track(year, "labexecution", suffix + "_EXECUTION", execution)
    lab = run.action(f"/laboratory/{lab['id']}/complete", lab, "lab")
    report = run.create(
        year,
        "labreport",
        "REPORT" if publish else "PRIVATE_REPORT",
        f"/laboratory/{lab['id']}/reports/add",
        {
            "name": "HISTORY_TEST模拟报告（非真实检测报告）",
            "report_date": day,
            "summary": "模拟摘要，仅验证历史查询与发布权限",
        },
        "lab",
    )
    attachment = run.call(
        "POST",
        f"/business-files/lab_report/{report['id']}",
        "lab",
        files={"file": ("HISTORY_TEST模拟报告.pdf", PDF, "application/pdf")},
    )
    run.track(
        year,
        "businessattachment",
        "REPORT_FILE" if publish else "PRIVATE_REPORT_FILE",
        attachment,
    )
    if publish:
        report = run.call(
            "POST",
            f"/laboratory/reports/{report['id']}/confirm",
            "lab_manager",
            json={"revision": report["revision"]},
        )
        run.call(
            "POST",
            f"/laboratory/reports/{report['id']}/publish",
            "lab_manager",
            json={"revision": report["revision"]},
        )


def verify_history(run: HistoryRun) -> None:
    """Current authorization on old data, not historical authorization snapshots."""
    domains = {
        "customers": "CUSTOMER",
        "orders": "ORDER",
        "production": "WORK",
        "stock": "RECEIPT",
        "shipments": "SHIPMENT",
        "finance": "FINANCE",
        "services": "SERVICE",
        "lab_requests": "LAB",
        "lab_reports": "REPORT",
    }
    for year in YEARS:
        records = run.manifest["records"][str(year)]
        for domain, key in domains.items():
            result = run.call(
                "GET",
                "/workbench/business",
                params={
                    "domain": domain,
                    "search": run.prefix,
                    "date_from": f"{year}-01-01",
                    "date_to": f"{year}-12-31",
                    "limit": 100,
                },
            )
            run.check(
                f"{year} {domain} historical date/search count includes source",
                records[key]["id"] in {r["id"] for r in result["data"]},
            )
            run.check(
                f"{year} {domain} date range exact",
                all(r["business_date"].startswith(str(year)) for r in result["data"]),
            )
        query = {
            "domain": "orders",
            "search": run.prefix,
            "customer_id": records["CUSTOMER"]["id"],
            "item_id": run.manifest["items"]["FG"],
            "employee_id": run.accounts["sales_a"]["employee_id"],
            "date_from": f"{year}-01-01",
            "date_to": f"{year}-12-31",
        }
        found = run.call("GET", "/workbench/business", "sales_a", params=query)
        run.check(
            f"{year} authorized compound customer/product/person/year query",
            found["count"] == 1 and found["data"][0]["id"] == records["ORDER"]["id"],
        )
        denied = run.call("GET", "/workbench/business", "sales_b", params=query)
        run.check(
            f"{year} unauthorized compound query count hidden",
            denied["count"] == 0 and denied["data"] == [],
        )
        direct = run.client.get(
            "/api/v1/sales-orders/" + records["ORDER"]["id"],
            headers=run.headers["sales_b"],
        )
        run.check(
            f"{year} unauthorized direct historical order denied",
            direct.status_code == 404,
        )
        report = records["REPORT"]
        visible = run.call("GET", "/laboratory/reports/" + report["id"], "sales_a")
        run.check(
            f"{year} published historical report authorized",
            visible["status"] == "published",
        )
        visible_file = run.client.get(
            "/api/v1/business-files/download/"
            + records["REPORT_FILE"]["id"]
            + "/content",
            headers=run.headers["sales_a"],
        )
        run.check(
            f"{year} authorized historical report download",
            visible_file.status_code == 200 and visible_file.content == PDF,
        )
        denied_file = run.client.get(
            "/api/v1/business-files/download/"
            + records["REPORT_FILE"]["id"]
            + "/content",
            headers=run.headers["sales_b"],
        )
        run.check(
            f"{year} unauthorized historical report file denied",
            denied_file.status_code == 404,
        )
        fin = run.call("GET", "/finance/business/" + records["FINANCE"]["id"])
        run.check(
            f"{year} financial amount/payment/outstanding",
            Decimal(fin["amount"]) == 2000
            and Decimal(fin["paid"]) == 2000
            and Decimal(fin["outstanding"]) == 0,
        )
    records = run.manifest["records"]["2026"]
    for role in ("sales_a", "tech_a"):
        reports = run.call(
            "GET",
            "/workbench/business",
            role,
            params={
                "domain": "lab_reports",
                "search": records["PRIVATE_REPORT"]["code"],
            },
        )
        run.check(
            f"{role} unpublished report unified list/count hidden",
            reports["count"] == 0 and reports["data"] == [],
        )
        native = run.call(
            "GET",
            "/laboratory/reports",
            role,
            params={"search": records["PRIVATE_REPORT"]["code"]},
        )
        run.check(
            f"{role} unpublished report native list/count hidden",
            native["count"] == 0 and native["data"] == [],
        )
        for path in (
            "/laboratory/reports/" + records["PRIVATE_REPORT"]["id"],
            "/business-files/lab_report/" + records["PRIVATE_REPORT"]["id"],
            "/business-files/download/"
            + records["PRIVATE_REPORT_FILE"]["id"]
            + "/content",
        ):
            response = run.client.get("/api/v1" + path, headers=run.headers[role])
            run.check(
                f"{role} unpublished private endpoint denied {path.split('/')[1]}",
                response.status_code in (403, 404),
            )
    for key, expected in (("RAW", Decimal(125 * len(YEARS))), ("FG", Decimal(0))):
        rows = run.call(
            "GET", "/inventory/balances", params={"search": run.prefix, "limit": 100}
        )["data"]
        quantity = sum(
            (
                Decimal(r["quantity"])
                for r in rows
                if r["item_id"] == run.manifest["items"][key]
            ),
            Decimal(0),
        )
        run.check(f"{key} four-year stock closing balance", quantity == expected)
        from sqlalchemy import func
        from sqlmodel import col, select
        from app.modules.inventory.models import StockLedger

        ledger_sum = run.session.exec(
            select(func.sum(StockLedger.quantity * StockLedger.direction)).where(
                col(StockLedger.item_id) == uuid.UUID(run.manifest["items"][key])
            )
        ).one()
        run.check(
            f"{key} four-year signed ledger equals balance",
            Decimal(ledger_sum or 0) == quantity,
        )
    combined = run.call(
        "GET",
        "/workbench/business",
        "sales_a",
        params={
            "domain": "orders",
            "search": run.prefix,
            "date_from": "2023-01-01",
            "date_to": "2026-12-31",
            "limit": 2,
        },
    )
    run.check(
        "four-year authorized pagination count",
        combined["count"] == 4 and len(combined["data"]) == 2,
    )
    page2 = run.call(
        "GET",
        "/workbench/business",
        "sales_a",
        params={"domain": "orders", "search": run.prefix, "limit": 2, "offset": 2},
    )
    run.check(
        "four-year pagination no repeated source",
        not ({r["id"] for r in combined["data"]} & {r["id"] for r in page2["data"]}),
    )
    _verify_current_assignment(run)


def _verify_current_assignment(run: HistoryRun) -> None:
    """Reassign this run's oldest customer and restore it using real audited APIs."""
    records = run.manifest["records"]["2023"]
    path = "/customers/" + records["CUSTOMER"]["id"]
    original = run.call("GET", path)
    if not original["code"].startswith(run.prefix + "_2023_") or not run.manifest.get(
        "test_data"
    ):
        raise RuntimeError(
            "Refusing reassignment outside the exact HISTORY_TEST source"
        )
    fields = (
        "code",
        "name",
        "category",
        "contact_name",
        "phone",
        "address",
        "sales_employee_id",
        "technical_employee_id",
        "is_active",
        "notes",
    )
    body = {key: original[key] for key in fields}
    changed = run.call(
        "PUT",
        path,
        json={
            **body,
            "version": original["version"],
            "sales_employee_id": run.accounts["sales_b"]["employee_id"],
            "technical_employee_id": run.accounts["tech_b"]["employee_id"],
        },
    )
    try:
        for role, expected in (("sales_a", 404), ("sales_b", 200)):
            response = run.client.get(
                "/api/v1/sales-orders/" + records["ORDER"]["id"],
                headers=run.headers[role],
            )
            run.check(
                f"2023 reassignment current {role} historical order permission",
                response.status_code == expected,
            )
            entries = run.call(
                "GET",
                "/workbench/business",
                role,
                params={"domain": "orders", "search": records["ORDER"]["code"]},
            )
            run.check(
                f"2023 reassignment current {role} query count",
                entries["count"] == (1 if expected == 200 else 0),
            )
        old_file = run.client.get(
            "/api/v1/business-files/download/"
            + records["REPORT_FILE"]["id"]
            + "/content",
            headers=run.headers["sales_a"],
        )
        run.check(
            "2023 reassignment old owner historical published attachment withdrawn",
            old_file.status_code == 404,
        )
    finally:
        run.call("PUT", path, json={**body, "version": changed["version"]})
    restored = run.call("GET", "/sales-orders/" + records["ORDER"]["id"], "sales_a")
    run.check(
        "2023 reassignment restored without losing original transaction",
        restored["id"] == records["ORDER"]["id"],
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--confirm-demo", action="store_true", required=True)
    parser.add_argument(
        "--verify-manifest",
        type=Path,
        help="Reuse an existing local history manifest; creates no new business chain",
    )
    args = parser.parse_args()
    manifest_path = args.verify_manifest.resolve() if args.verify_manifest else None
    if not args.confirm_demo:
        raise SystemExit("--confirm-demo is required")
    os.environ["BUSINESS_WORKER_ENABLED"] = "false"
    os.chdir(ROOT / "backend")
    sys.path.insert(0, str(ROOT / "backend"))
    from fastapi.testclient import TestClient
    from sqlmodel import Session
    from app.core.config import settings
    from app.core.db import engine
    from app.main import app
    import logging

    logging.getLogger("httpx").setLevel(logging.WARNING)
    if (
        settings.FASTAPI_ENV != "development"
        or settings.DATABASE_URL.path != "/river_dev"
        or settings.DATABASE_URL.hosts()[0]["host"] != "127.0.0.1"
        or settings.DATABASE_URL.hosts()[0]["port"] != 55439
    ):
        raise SystemExit(
            "CLI restricted to development 127.0.0.1:55439/river_dev; never test/production"
        )
    accounts = json.loads(
        (ROOT / ".local/demo-accounts.json").read_text(encoding="utf-8")
    )
    if manifest_path and not manifest_path.is_relative_to(ROOT / ".local/history"):
        raise SystemExit("Verification manifest must stay under .local/history")
    saved = (
        json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path else None
    )
    run_id = (
        saved["prefix"].removeprefix("HISTORY_TEST_").lower()
        if saved
        else uuid.uuid4().hex[:10]
    )
    directory = (
        manifest_path.parent if manifest_path else ROOT / ".local/history" / run_id
    )
    if not manifest_path:
        directory.mkdir(parents=True, exist_ok=False)
    with TestClient(app) as client, Session(engine) as session:
        headers = login_headers(client, accounts)
        run = HistoryRun(client, session, accounts, headers, run_id)
        result = directory / "manifest.json"
        try:
            if saved:
                run.manifest = saved
                run.manifest["checks"] = []
                verify_history(run)
            else:
                build_history(client, session, accounts, headers, run_id, _run=run)
            run.manifest["result"] = "passed"
        except Exception as exc:
            run.manifest["result"] = "failed"
            run.manifest["error_type"] = type(exc).__name__
            print(f"HISTORY_TEST interrupted; partial manifest={result}")
            raise
        finally:
            result.write_text(
                json.dumps(run.manifest, ensure_ascii=False, indent=2), encoding="utf-8"
            )
        passed = sum(c["passed"] for c in run.manifest["checks"])
        print(
            f"HISTORY_TEST: years={len(YEARS)} checks={passed} failed=0; manifest={result}"
        )


if __name__ == "__main__":
    main()
