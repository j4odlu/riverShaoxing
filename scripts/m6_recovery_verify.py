"""Business read validation against a restored database and independent private files.

M7 login probes persist security throttle counters only inside the recovery copy.

This is intentionally NOT a pytest fixture: project tests delete river_test data.
"""

import hashlib
import json
import os
import sys
import uuid
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.rows import dict_row
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parents[1]


def main():
    url = make_url(os.environ["DATABASE_URL"])
    name = url.database or ""
    work = Path(os.environ["RECOVERY_ARTIFACT_DIR"]).resolve()
    files = Path(os.environ["RECOVERY_ATTACHMENTS"]).resolve()
    if (
        url.host != "127.0.0.1"
        or url.port != 55439
        or not name.startswith("river_restore_")
        or len(name) != 30
    ):
        raise RuntimeError(
            "Refusing verification outside a generated local recovery database"
        )
    if (
        not work.is_relative_to((ROOT / ".local/backups").resolve())
        or files != work / "attachments"
    ):
        raise RuntimeError(
            "Recovery files must be an independent copy under the recovery artifact"
        )
    result = {"status": "in_progress", "checks": [], "not_executed": []}

    def check(label, condition, **info):
        result["checks"].append({"check": label, "passed": bool(condition), **info})
        if not condition:
            raise RuntimeError(label)

    try:
        connection = psycopg.connect(
            url.set(drivername="postgresql").render_as_string(hide_password=False),
            row_factory=dict_row,
        )
        with connection:
            tables = {
                r["tablename"]
                for r in connection.execute(
                    "SELECT tablename FROM pg_tables WHERE schemaname='public'"
                ).fetchall()
            }
            aliases = {
                "feedback": "businessfeedback",
                "laboratory": "labrequest",
                "service_record": "servicerecord",
                "service_supplement": "servicesupplement",
                "lab_request": "labrequest",
                "lab_report": "labreport",
                "lab_execution": "labexecution",
                "finance_business": "financialbusiness",
                "catalog_item": "catalogitem",
                "sales_order": "salesorder",
                "stock_document": "stockdocument",
                "production_record": "productionrecord",
                "dispatch_deadline": "dispatchdeadline",
                "logistics": "tracking",
                "matter": "departmentmatter",
            }
            ids = {}
            for table in tables:
                present = connection.execute(
                    "SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name=%s AND column_name='id'",
                    (table,),
                ).fetchone()
                if present:
                    ids[table] = {
                        str(r["id"])
                        for r in connection.execute(
                            sql.SQL("SELECT id FROM {}").format(sql.Identifier(table))
                        ).fetchall()
                    }
            logical = 0
            for table, type_column, id_column in (
                ("businessattachment", "object_type", "object_id"),
                ("inboxnotice", "source_type", "source_id"),
                ("shippingevent", "source_type", "source_id"),
                ("fulfillmenttask", "kind", "source_id"),
            ):
                if table not in tables:
                    continue
                for row in connection.execute(
                    sql.SQL("SELECT * FROM {}").format(sql.Identifier(table))
                ).fetchall():
                    kind, ident = row[type_column], row.get(id_column)
                    if ident is None and table == "shippingevent":
                        ident = row.get("shipment_id")
                    if (
                        ident is None
                        and table == "fulfillmenttask"
                        and kind in ("production", "warehouse")
                    ):
                        ident, kind = row.get("order_id"), "sales_order"
                    target = aliases.get(kind, kind.replace("_", ""))
                    if target not in ids:
                        # Future milestone tables are included in digests/FKs. Resolve only
                        # an unambiguous UUID here and report the dynamic type explicitly.
                        matches = [
                            t for t, values in ids.items() if str(ident) in values
                        ]
                        check(
                            "dynamic_source_resolution",
                            len(matches) == 1,
                            source_type=kind,
                            candidate_count=len(matches),
                        )
                    else:
                        check(
                            "business_source_reference",
                            ident is not None and str(ident) in ids[target],
                            source_type=kind,
                        )
                    logical += 1
            check(
                "validated_foreign_keys",
                not connection.execute(
                    "SELECT 1 FROM pg_constraint WHERE contype='f' AND NOT convalidated LIMIT 1"
                ).fetchone(),
            )
            if {"stockbalance", "stockledger"} <= tables:
                differences = connection.execute("""WITH totals AS (SELECT warehouse_id,item_id,SUM(direction*quantity) quantity FROM stockledger GROUP BY warehouse_id,item_id)
                    SELECT COUNT(*) count FROM stockbalance b FULL JOIN totals t USING(warehouse_id,item_id)
                    WHERE COALESCE(b.quantity,0)<>COALESCE(t.quantity,0)""").fetchone()[
                    "count"
                ]
                check(
                    "stock_balance_ledger_reconcile",
                    differences == 0,
                    difference_count=differences,
                )
                invalid = connection.execute("""SELECT COUNT(*) count FROM stockledger l JOIN stockline s ON s.id=l.line_id JOIN stockdocument d ON d.id=l.document_id
                    WHERE s.document_id<>d.id OR s.item_id<>l.item_id OR d.warehouse_id<>l.warehouse_id OR l.before_quantity+l.direction*l.quantity<>l.after_quantity""").fetchone()[
                    "count"
                ]
                check(
                    "stock_ledger_source_and_math", invalid == 0, invalid_count=invalid
                )
            if "financialbusiness" in tables:
                invalid = connection.execute(
                    """SELECT COUNT(*) count FROM financialbusiness b WHERE b.amount<>(SELECT COALESCE(SUM(a.amount),0) FROM financialallocation a WHERE a.business_id=b.id)"""
                ).fetchone()["count"]
                check("finance_allocation_totals", invalid == 0, invalid_count=invalid)
                invalid = connection.execute("""SELECT COUNT(*) count FROM financialbusiness b JOIN shipment s ON s.id=b.shipment_id JOIN stockdocument d ON d.id=s.stock_document_id
                    WHERE b.order_id<>s.order_id OR (b.status IN ('pending','confirmed') AND d.status<>'confirmed') OR (b.status='cancelled' AND d.status<>'reversed')""").fetchone()[
                    "count"
                ]
                check(
                    "finance_shipping_source_states",
                    invalid == 0,
                    invalid_count=invalid,
                )
                for source_table, source_column in (
                    ("financialbusiness", "business_id"),
                    ("expense", "expense_id"),
                ):
                    invalid = connection.execute(
                        sql.SQL("""SELECT COUNT(*) count FROM {} s LEFT JOIN
                        (SELECT {}, SUM(CASE WHEN reversal_of IS NULL THEN amount ELSE -amount END) paid
                         FROM payment WHERE status='confirmed' GROUP BY {}) p ON p.{}=s.id
                        WHERE COALESCE(p.paid,0)<0 OR COALESCE(p.paid,0)>s.amount""").format(
                            sql.Identifier(source_table),
                            sql.Identifier(source_column),
                            sql.Identifier(source_column),
                            sql.Identifier(source_column),
                        )
                    ).fetchone()["count"]
                    check(
                        "payment_source_balance",
                        invalid == 0,
                        source_table=source_table,
                        invalid_count=invalid,
                    )
            if "productionrecord" in tables:
                invalid = connection.execute("""SELECT COUNT(*) count FROM workorder w WHERE
                    w.completed_quantity<>(SELECT COALESCE(SUM(p.good_quantity),0) FROM productionrecord p WHERE p.work_order_id=w.id)
                    OR w.rejected_quantity<>(SELECT COALESCE(SUM(p.rejected_quantity),0) FROM productionrecord p WHERE p.work_order_id=w.id)
                    OR w.received_quantity<>(SELECT COALESCE(SUM(l.quantity),0) FROM stockdocument d JOIN stockline l ON l.document_id=d.id
                       WHERE d.work_order_id=w.id AND d.kind='finished_receipt' AND d.status='confirmed')""").fetchone()[
                    "count"
                ]
                check(
                    "production_record_receipt_counters",
                    invalid == 0,
                    invalid_count=invalid,
                )
            for source_table, kind, states in (
                (
                    "departmentmatter",
                    "matter",
                    {
                        "submitted": "pending",
                        "received": "received",
                        "processing": "processing",
                        "completed": "completed",
                        "cancelled": "cancelled",
                    },
                ),
                (
                    "businessfeedback",
                    "feedback",
                    {
                        "submitted": "pending",
                        "received": "received",
                        "assigned": "received",
                        "processing": "processing",
                        "resolved": "resolved",
                        "closed": "completed",
                    },
                ),
                (
                    "labrequest",
                    "laboratory",
                    {
                        "submitted": "pending",
                        "returned": "returned",
                        "received": "received",
                        "assigned": "received",
                        "processing": "processing",
                        "execution_completed": "awaiting_report",
                        "report_published": "completed",
                        "cancelled": "cancelled",
                    },
                ),
            ):
                if source_table not in tables:
                    continue
                roots = connection.execute(
                    sql.SQL("SELECT id,status,submitted_at FROM {}").format(
                        sql.Identifier(source_table)
                    )
                ).fetchall()
                for source in roots:
                    tasks = connection.execute(
                        "SELECT status,order_id FROM fulfillmenttask WHERE kind=%s AND source_id=%s",
                        (kind, source["id"]),
                    ).fetchall()
                    if not source["submitted_at"]:
                        check(
                            "unsubmitted_source_has_no_task",
                            not tasks,
                            source_type=kind,
                        )
                    elif source["status"] in states:
                        check(
                            "task_source_state_consistency",
                            len(tasks) == 1
                            and tasks[0]["order_id"] is None
                            and tasks[0]["status"] == states[source["status"]],
                            source_type=kind,
                        )
            attachment_rows = connection.execute(
                "SELECT * FROM businessattachment ORDER BY created_at DESC"
            ).fetchall()
            for row in attachment_rows:
                path = files / uuid.UUID(str(row["id"])).hex
                check(
                    "restored_attachment_integrity",
                    path.is_file()
                    and path.stat().st_size == row["size"]
                    and (
                        not row.get("sha256")
                        or hashlib.sha256(path.read_bytes()).hexdigest()
                        == row["sha256"]
                    ),
                )

        os.environ["BUSINESS_WORKER_ENABLED"] = "false"
        sys.path.insert(0, str(ROOT / "backend"))
        from fastapi.testclient import TestClient
        from sqlmodel import Session
        from app.api.deps import get_db
        from app.core.db import engine
        from app.main import app
        from app.modules.files import router as business_files

        check("application_database_is_recovery_target", engine.url.database == name)
        business_files.ROOT = files

        def isolated_session():
            with Session(engine) as session:
                yield session

        app.dependency_overrides[get_db] = isolated_session
        accounts = json.loads(
            (ROOT / ".local/demo-accounts.json").read_text(encoding="utf-8")
        )
        headers = {}
        with TestClient(app) as client:
            for role in (
                "admin",
                "sales_a",
                "sales_b",
                "tech_a",
                "tech_b",
                "manager",
                "warehouse",
                "production",
                "finance",
                "lab",
                "lab_manager",
                "office",
                "admin_staff",
                "publicity",
                "hr",
            ):
                account = accounts.get(role)
                check(
                    "restored_role_credentials_available",
                    account is not None,
                    role=role,
                )
                response = client.post(
                    "/api/v1/login/access-token",
                    data={
                        "username": account["email"],
                        "password": account["password"],
                    },
                )
                check(
                    "restored_role_login",
                    response.status_code == 200,
                    role=role,
                    status=response.status_code,
                )
                headers[role] = {
                    "Authorization": "Bearer " + response.json()["access_token"]
                }
            # The response itself is never written to logs/artifacts.
            for role, endpoint in (
                ("warehouse", "/finance/business/"),
                ("finance", "/inventory/balances"),
                ("lab", "/customers/"),
                ("hr", "/enterprise/organization"),
                ("admin_staff", "/finance/business/"),
                ("publicity", "/customers/"),
            ):
                response = client.get("/api/v1" + endpoint, headers=headers[role])
                check(
                    "restored_role_separation",
                    response.status_code in (403, 404),
                    role=role,
                    status=response.status_code,
                )
            for role in headers:
                response = client.get(
                    "/api/v1/workbench/summary", headers=headers[role]
                )
                check(
                    "restored_unified_workbench", response.status_code == 200, role=role
                )
            response = client.get("/api/v1/personnel/", headers=headers["hr"])
            check(
                "restored_personnel_basic_only",
                response.status_code == 200
                and bool(response.json()["data"])
                and all(
                    "user_id" not in r and "role_ids" not in r
                    for r in response.json()["data"]
                ),
            )
            for role in ("admin_staff", "publicity", "office"):
                response = client.get("/api/v1/matters/", headers=headers[role])
                check(
                    "restored_department_matter_read",
                    response.status_code == 200,
                    role=role,
                )
            groups = {
                "published_report": [
                    r for r in attachment_rows if r["object_type"] == "lab_report"
                ],
                "service_image": [
                    r
                    for r in attachment_rows
                    if r["object_type"] == "service_record"
                    and Path(r["filename"]).suffix.lower()
                    in {".png", ".jpg", ".jpeg", ".webp"}
                ],
                "shipment_file": [
                    r for r in attachment_rows if r["object_type"] == "shipment"
                ],
                "financial_file": [
                    r
                    for r in attachment_rows
                    if r["object_type"] in {"finance_business", "payment", "expense"}
                ],
            }
            groups["matter_file"] = [
                r for r in attachment_rows if r["object_type"] == "matter"
            ]
            for label, rows in groups.items():
                allowed_role = {
                    "published_report": "lab_manager",
                    "service_image": "tech_a",
                    "shipment_file": "warehouse",
                    "financial_file": "finance",
                    "matter_file": "admin",
                }[label]
                denied_role = "warehouse" if label != "shipment_file" else "lab"
                # Select an actual restored source accessible to the explicit business role;
                # source data may have accumulated across prior browser exercises.
                selected = None
                for candidate in rows:
                    if label == "published_report":
                        with psycopg.connect(
                            url.set(drivername="postgresql").render_as_string(
                                hide_password=False
                            ),
                            row_factory=dict_row,
                        ) as c:
                            report = c.execute(
                                "SELECT status FROM labreport WHERE id=%s",
                                (candidate["object_id"],),
                            ).fetchone()
                        if not report or report["status"] != "published":
                            continue
                    path = f"/api/v1/business-files/download/{candidate['id']}/content"
                    response = client.get(path, headers=headers[allowed_role])
                    if response.status_code == 200:
                        selected = candidate, path, response
                        break
                check(
                    "restored_private_file_positive_available",
                    selected is not None,
                    category=label,
                    role=allowed_role,
                )
                candidate, path, response = selected
                check(
                    "restored_private_file_bytes",
                    hashlib.sha256(response.content).hexdigest()
                    == hashlib.sha256(
                        (files / uuid.UUID(str(candidate["id"])).hex).read_bytes()
                    ).hexdigest(),
                    category=label,
                )
                denied = client.get(path, headers=headers[denied_role])
                check(
                    "restored_private_file_denied",
                    denied.status_code in (403, 404),
                    category=label,
                    role=denied_role,
                    status=denied.status_code,
                )
                anonymous = client.get(path)
                check(
                    "restored_private_file_anonymous_denied",
                    anonymous.status_code in (401, 403),
                    category=label,
                    status=anonymous.status_code,
                )
                if label == "published_report":
                    with psycopg.connect(
                        url.set(drivername="postgresql").render_as_string(
                            hide_password=False
                        ),
                        row_factory=dict_row,
                    ) as c:
                        owner = c.execute(
                            'SELECT u.email FROM labreport r JOIN labrequest l ON l.id=r.lab_id JOIN customer c ON c.id=l.customer_id JOIN employee e ON e.id=c.sales_employee_id JOIN "user" u ON u.id=e.user_id WHERE r.id=%s',
                            (candidate["object_id"],),
                        ).fetchone()
                    owner_role = next(
                        (
                            role
                            for role, account in accounts.items()
                            if owner
                            and account["email"] == owner["email"]
                            and role in headers
                        ),
                        None,
                    )
                    check(
                        "published_report_current_owner_available",
                        owner_role is not None,
                    )
                    received = client.get(path, headers=headers[owner_role])
                    check(
                        "published_report_current_owner_download",
                        received.status_code == 200,
                        role=owner_role,
                        status=received.status_code,
                    )
            raw = next(
                (r for r in attachment_rows if r["object_type"] == "lab_execution"),
                None,
            )
            if raw:
                path = f"/api/v1/business-files/download/{raw['id']}/content"
                response = client.get(path, headers=headers["sales_a"])
                check(
                    "laboratory_raw_file_not_public",
                    response.status_code in (403, 404),
                    status=response.status_code,
                )
            else:
                result["not_executed"].append(
                    "No laboratory raw file exists in the source snapshot"
                )
        app.dependency_overrides.clear()
        engine.dispose()
        result["source_reference_count"] = logical
        result["status"] = "passed"
    except Exception as error:
        result["status"] = "failed"
        result["error_type"] = type(error).__name__
        raise
    finally:
        result["passed_count"] = sum(c["passed"] for c in result["checks"])
        result["failed_count"] = sum(not c["passed"] for c in result["checks"])
        (work / "verification.json").write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
        )


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print("RESTORE_VERIFICATION_FAILED", type(error).__name__, file=sys.stderr)
        raise SystemExit(1) from None
