"""Isolated real M7 capacity and HTTP benchmark. No production or dev writes."""

import argparse
import concurrent.futures as futures
import hashlib
import json
import math
import os
import platform
import re
import secrets
import subprocess
import threading
import time
import uuid
from pathlib import Path
import httpx
import psycopg
from dotenv import dotenv_values
from psycopg import sql
from sqlalchemy.engine import make_url

MAIN = Path(
    os.environ.get("RIVER_PROJECT_ROOT", str(Path(__file__).resolve().parents[1]))
).resolve()
PG = Path(os.environ.get("RIVER_PG_BIN", "D:/PostgreSQL/18/bin"))


def write(p, v):
    p.write_text(json.dumps(v, ensure_ascii=False, indent=2), encoding="utf-8")


def config():
    v = {k: x for k, x in dotenv_values(MAIN / ".env").items() if x is not None}
    u = make_url(v["DATABASE_URL"])
    if (u.host, u.port, u.database) != ("127.0.0.1", 55439, "river_dev"):
        raise RuntimeError("Wrong local configuration")
    if v.get("FASTAPI_ENV") != "development":
        raise RuntimeError("Capacity tools require explicit development environment")
    return v, u


def conn(u, n):
    if n != "postgres" and not (n.startswith("river_perf_") and len(n) == 27):
        raise RuntimeError("Non isolated database")
    return psycopg.connect(
        u.set(drivername="postgresql", database=n).render_as_string(
            hide_password=False
        ),
        autocommit=True,
    )


def ident(k, n="n"):
    return f"md5('M7_PERF_{k}_'||({n})::text)::uuid"


def clone(c, t, count, values, where="true"):
    pairs = ",".join("'" + k + "'," + v for k, v in values.items())
    c.execute(
        f'INSERT INTO "{t}" SELECT (jsonb_populate_record(NULL::"{t}",b||jsonb_build_object({pairs}))).* FROM generate_series(1,{count})g(n) CROSS JOIN (SELECT to_jsonb(s)b FROM "{t}" s WHERE {where} LIMIT 1)q'
    )


def seed(n, p, u, v, restored=False):
    if not restored:
        backup = MAIN / ".local/backups/20261210T191730Z_312a6f3b49"
        manifest = json.loads((backup / "manifest.json").read_text(encoding="utf-8"))
        if (
            manifest.get("status") != "complete"
            or hashlib.sha256((backup / "database.dump").read_bytes()).hexdigest()
            != manifest["dump_sha256"]
        ):
            raise RuntimeError("Validated baseline dump integrity failed")
        with conn(u, "postgres") as c:
            if c.execute("SELECT 1 FROM pg_database WHERE datname=%s", (n,)).fetchone():
                raise RuntimeError("Refuse overwrite")
            c.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(n)))
        env = dict(
            os.environ,
            **v,
            PGHOST=u.host,
            PGPORT=str(u.port),
            PGUSER=u.username,
            PGPASSWORD=u.password or "",
        )
        r = subprocess.run(
            [
                str(PG / "pg_restore.exe"),
                "--no-owner",
                "--no-privileges",
                "--exit-on-error",
                "--dbname=" + n,
                str(MAIN / ".local/backups/20261210T191730Z_312a6f3b49/database.dump"),
            ],
            env=env,
            capture_output=True,
        )
        (p / "restore.log").write_bytes(r.stdout + r.stderr)
        if r.returncode:
            raise RuntimeError("Restore failed")
    from pwdlib import PasswordHash

    password = secrets.token_urlsafe(30)
    hashed = PasswordHash.recommended().hash(password)
    with conn(u, n) as c:
        c.execute("BEGIN")
        role = uuid.uuid4()
        perms = [
            "customers.read",
            "catalog.read",
            "orders.read",
            "orders.price",
            "tasks.read",
            "inventory.read",
            "production.read",
            "shipments.read",
            "dispatch.read",
            "finance.read",
            "expenses.read",
            "services.read",
            "feedback.read",
            "lab.read",
            "lab.work",
            "matters.read",
            "people.read",
        ]
        c.execute(
            "INSERT INTO role(id,name,permissions,customer_scope) VALUES(%s,%s,%s::json,%s)",
            (role, "M7_PERF_READ_ALL", json.dumps(perms), "all"),
        )
        clone(
            c,
            "user",
            50,
            dict(
                id=ident("user"),
                email="'m7_perf_'||n||'@perf.example.com'",
                hashed_password="'" + hashed + "'",
                is_superuser="false",
                is_active="true",
                full_name="'M7_PERF employee '||n",
            ),
        )
        clone(
            c,
            "employee",
            50,
            dict(
                id=ident("employee"),
                user_id=ident("user"),
                name="'M7_PERF employee '||n",
                is_active="true",
            ),
        )
        c.execute(
            "INSERT INTO employeerole SELECT md5('M7_PERF_employee_'||n)::uuid,%s FROM generate_series(1,50)g(n)",
            (role,),
        )
        day = "date '2023-01-01'+(n%1095)"
        at = "timestamptz '2023-01-01 08:00:00+08'+(n%1095)*interval '1 day'"
        clone(
            c,
            "customer",
            5000,
            dict(
                id=ident("customer"),
                code="'M7_PERF_C_'||n",
                name="'M7_PERF customer '||n",
                notes="'M7_PERF synthetic capacity, not real trade'",
                created_at=at,
                updated_at=at,
            ),
        )
        clone(
            c,
            "catalogitem",
            5000,
            dict(
                id=ident("item"),
                code="'M7_PERF_I_'||n",
                name="'M7_PERF item '||n",
                is_stocked="true",
                is_sellable="true",
                is_production="true",
                notes="'M7_PERF synthetic capacity'",
            ),
        )
        ci = ident("customer", "((n-1)%5000)+1")
        ii = ident("item", "((n-1)%5000)+1")
        clone(
            c,
            "salesorder",
            30000,
            dict(
                id=ident("order"),
                code="'M7_PERF_O_'||n",
                request_id=ident("order_req"),
                customer_id=ci,
                customer_code="'M7_PERF_C_'||(((n-1)%5000)+1)",
                customer_name="'M7_PERF customer '||(((n-1)%5000)+1)",
                status="'confirmed'",
                total_amount="500",
                order_date=day,
                delivery_date=day + "+7",
                created_at=at,
                updated_at=at,
                confirmed_at=at,
                cancelled_at="NULL",
                cancel_reason="''",
                notes="'M7_PERF synthetic snapshot; not workflow proof'",
            ),
        )
        clone(
            c,
            "salesorderline",
            150000,
            dict(
                id=ident("orderline"),
                order_id=ident("order", "((n-1)/5)+1"),
                line_number="((n-1)%5)+1",
                item_id=ii,
                item_code="'M7_PERF_I_'||(((n-1)%5000)+1)",
                item_name="'M7_PERF item '||(((n-1)%5000)+1)",
                quantity="1",
                unit_price="100",
                amount="100",
            ),
        )
        clone(
            c,
            "fulfillmenttask",
            60000,
            dict(
                id=ident("task"),
                order_id=ident("order", "((n-1)/2)+1"),
                kind="CASE WHEN n%2=1 THEN 'production' ELSE 'warehouse' END",
                source_id="NULL",
                customer_id="NULL",
                assignee_id="NULL",
                status="'pending'",
                received_by="NULL",
                received_at="NULL",
            ),
            "kind='production'",
        )
        clone(
            c,
            "stockdocument",
            3000,
            dict(
                id=ident("doc"),
                code="'M7_PERF_D_'||n",
                request_id=ident("doc_req"),
                kind="'receipt'",
                source_description="'M7_PERF synthetic opening receipt'",
                status="'confirmed'",
                work_order_id="NULL",
                original_issue_id="NULL",
                business_date=day,
                created_at=at,
                confirmed_at=at,
            ),
            "kind='receipt' AND status='confirmed'",
        )
        wh = c.execute(
            "SELECT warehouse_id FROM stockdocument WHERE code='M7_PERF_D_1'"
        ).fetchone()[0]
        clone(
            c,
            "stockline",
            300000,
            dict(
                id=ident("stockline"),
                document_id=ident("doc", "((n-1)/100)+1"),
                item_id=ii,
                item_code="'M7_PERF_I_'||(((n-1)%5000)+1)",
                item_name="'M7_PERF item '||(((n-1)%5000)+1)",
                quantity="1",
            ),
        )
        clone(
            c,
            "stockledger",
            300000,
            dict(
                id=ident("ledger"),
                code="'M7_PERF_L_'||n",
                document_id=ident("doc", "((n-1)/100)+1"),
                line_id=ident("stockline"),
                warehouse_id="'" + str(wh) + "'::uuid",
                item_id=ii,
                business_type="'receipt'",
                source_code="'M7_PERF_D_'||(((n-1)/100)+1)",
                direction="1",
                quantity="1",
                before_quantity="(n-1)/5000",
                after_quantity="((n-1)/5000)+1",
                is_reversal="false",
                reversal_of="NULL",
                notes="'M7_PERF imported capacity ledger'",
                occurred_at=at,
            ),
        )
        c.execute(
            "INSERT INTO stockbalance SELECT %s,md5('M7_PERF_item_'||n)::uuid,60 FROM generate_series(1,5000)g(n)",
            (wh,),
        )
        clone(
            c,
            "servicerecord",
            15000,
            dict(
                id=ident("service"),
                code="'M7_PERF_S_'||n",
                request_id=ident("service_req"),
                customer_id=ci,
                customer_code="'M7_PERF_C_'||(((n-1)%5000)+1)",
                customer_name="'M7_PERF customer '||(((n-1)%5000)+1)",
                order_id="NULL",
                status="'submitted'",
                created_at=at,
                updated_at=at,
                submitted_at=at,
                service_date=day,
                content="'M7_PERF snapshot, not genuine service'",
            ),
        )
        clone(
            c,
            "labrequest",
            15000,
            dict(
                id=ident("lab"),
                code="'M7_PERF_LAB_'||n",
                request_id=ident("lab_req"),
                customer_id=ci,
                customer_code="'M7_PERF_C_'||(((n-1)%5000)+1)",
                customer_name="'M7_PERF customer '||(((n-1)%5000)+1)",
                service_id="NULL",
                feedback_id="NULL",
                status="'execution_completed'",
                created_at=at,
                updated_at=at,
                submitted_at=at,
                execution_completed_at=at,
                name="'M7_PERF synthetic lab '||n",
            ),
            "status IN ('execution_completed','report_published')",
        )
        clone(
            c,
            "labexecution",
            15000,
            dict(
                id=ident("execution"),
                lab_id=ident("lab"),
                request_id=ident("execution_req"),
                outcome="'success'",
                content="'M7_PERF synthetic capacity, not real experiment'",
                execution_date=day,
                created_at=at,
            ),
        )
        clone(
            c,
            "labreport",
            15000,
            dict(
                id=ident("report"),
                lab_id=ident("lab"),
                request_id=ident("report_req"),
                code="'M7_PERF_R_'||n",
                name="'M7_PERF draft report '||n",
                version="1",
                revision="1",
                previous_report_id="NULL",
                status="'draft'",
                confirmed_by="NULL",
                confirmed_at="NULL",
                published_by="NULL",
                published_at="NULL",
                report_date=day,
                created_at=at,
            ),
        )
        clone(
            c,
            "fulfillmenttask",
            15000,
            dict(
                id=ident("labtask"),
                order_id="NULL",
                source_id=ident("lab"),
                customer_id=ci,
                status="'awaiting_report'",
                kind="'laboratory'",
            ),
            "kind='laboratory'",
        )
        clone(
            c,
            "inboxnotice",
            50000,
            dict(
                id=ident("notice"),
                dedupe_key="'M7_PERF_N_'||n",
                recipient_id=ident("employee", "((n-1)%50)+1"),
                source_type="'service_record'",
                source_id=ident("service", "((n-1)%15000)+1"),
                order_id="NULL",
                kind="'service.submitted'",
                created_at=at,
                is_read="false",
            ),
        )
        c.execute("COMMIT")
        c.execute("ANALYZE")
        tables = [
            "customer",
            "catalogitem",
            "salesorder",
            "salesorderline",
            "stockdocument",
            "stockline",
            "stockledger",
            "stockbalance",
            "servicerecord",
            "labrequest",
            "labexecution",
            "labreport",
            "fulfillmenttask",
            "inboxnotice",
            "user",
            "employee",
        ]
        counts = {
            t: c.execute(
                sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier(t))
            ).fetchone()[0]
            for t in tables
        }
    write(
        p / "accounts.json",
        [
            dict(email=f"m7_perf_{i}@perf.example.com", password=password)
            for i in range(1, 51)
        ],
    )
    write(
        p / "seed.json",
        dict(
            database=n,
            counts=counts,
            synthetic_snapshot=True,
            not_business_workflow_proof=True,
        ),
    )
    reconcile(n, p, u, "before")


def reconcile(n, p, u, label):
    queries = {
        "stock_balance_ledger": "SELECT count(*) FROM stockbalance b FULL JOIN (SELECT warehouse_id,item_id,sum(direction*quantity)q FROM stockledger GROUP BY 1,2)l USING(warehouse_id,item_id) WHERE coalesce(b.quantity,0)<>coalesce(l.q,0)",
        "order_line_totals": "SELECT count(*) FROM salesorder o WHERE o.code LIKE 'M7_PERF_O_%' AND o.total_amount<>(SELECT sum(amount) FROM salesorderline l WHERE l.order_id=o.id)",
        "ledger_source_math": "SELECT count(*) FROM stockledger l JOIN stockdocument d ON d.id=l.document_id JOIN stockline s ON s.id=l.line_id WHERE (l.code LIKE 'M7_PERF_L_%' OR l.code LIKE 'M7_PERF_OUT_%') AND (d.status<>'confirmed' OR l.business_type<>d.kind OR d.kind NOT IN ('receipt','sales_issue') OR s.document_id<>d.id OR s.item_id<>l.item_id OR l.after_quantity<>l.before_quantity+l.direction*l.quantity)",
        "finance_allocation_totals": "SELECT count(*) FROM financialbusiness b JOIN shipment sh ON sh.id=b.shipment_id JOIN stockdocument d ON d.id=sh.stock_document_id WHERE b.amount<>(SELECT coalesce(sum(amount),0) FROM financialallocation a WHERE a.business_id=b.id) OR b.order_id<>sh.order_id OR (b.status<>'cancelled' AND d.status<>'confirmed') OR EXISTS(SELECT 1 FROM financialallocation a JOIN shipmentline sl ON sl.id=a.shipment_line_id WHERE a.business_id=b.id AND (a.order_line_id<>sl.order_line_id OR sl.shipment_id<>b.shipment_id))",
    }
    queries["shipment_not_over_order"] = (
        "SELECT count(*) FROM salesorderline l JOIN (SELECT s.order_line_id,sum(sl.quantity) qty FROM shipmentline s JOIN stockline sl ON sl.id=s.stock_line_id JOIN shipment sh ON sh.id=s.shipment_id JOIN stockdocument d ON d.id=sh.stock_document_id WHERE d.status='confirmed' GROUP BY s.order_line_id) totals ON totals.order_line_id=l.id WHERE totals.qty>l.quantity"
    )
    for table, field in [
        ("financialbusiness", "business_id"),
        ("expense", "expense_id"),
    ]:
        queries["payment_balance_" + table] = (
            f"SELECT count(*) FROM {table} b WHERE (SELECT coalesce(sum(CASE WHEN reversal_of IS NULL THEN amount ELSE -amount END),0) FROM payment p WHERE p.{field}=b.id AND p.status='confirmed') NOT BETWEEN 0 AND b.amount"
        )
    with conn(u, n) as c:
        result = {k: c.execute(q).fetchone()[0] for k, q in queries.items()}
    write(p / f"reconcile-{label}.json", result)
    if any(result.values()):
        raise RuntimeError("Reconciliation failed")


def enrich(n, p, u):
    with conn(u, n) as c:
        c.execute("BEGIN")
        c.execute(
            "UPDATE stockline l SET unit_id=i.unit_id,unit_name=v.name FROM catalogitem i JOIN unitofmeasure v ON v.id=i.unit_id WHERE l.item_id=i.id AND l.item_code LIKE 'M7_PERF_I_%'"
        )
        c.execute(
            "UPDATE stockledger l SET occurred_at=d.confirmed_at,unit_name=s.unit_name FROM stockdocument d,stockline s WHERE l.document_id=d.id AND l.line_id=s.id AND l.code LIKE 'M7_PERF_L_%'"
        )
        c.execute(
            "UPDATE salesorderline l SET unit_name=v.name FROM catalogitem i JOIN unitofmeasure v ON v.id=i.unit_id WHERE l.item_id=i.id AND l.item_code LIKE 'M7_PERF_I_%'"
        )
        if not c.execute(
            "SELECT 1 FROM workorder WHERE code LIKE 'M7_PERF_W_%' LIMIT 1"
        ).fetchone():
            unit = c.execute(
                "SELECT unit_id FROM catalogitem WHERE code='M7_PERF_I_1'"
            ).fetchone()[0]
            clone(
                c,
                "workorder",
                10000,
                dict(
                    id=ident("work"),
                    code="'M7_PERF_W_'||n",
                    request_id=ident("work_req"),
                    order_line_id=ident("orderline", "((n-1)*5)+1"),
                    task_id=ident("task", "((n-1)*2)+1"),
                    item_id=ident("item", "(((n-1)*5)%5000)+1"),
                    item_code="'M7_PERF_I_'||((((n-1)*5)%5000)+1)",
                    item_name="'M7_PERF synthetic work item'",
                    unit_id="'" + str(unit) + "'::uuid",
                    planned_quantity="1",
                    completed_quantity="0",
                    rejected_quantity="0",
                    received_quantity="0",
                    status="'draft'",
                    notes="'M7_PERF capacity snapshot, not actual production'",
                ),
            )
        c.execute("COMMIT")
        c.execute("ANALYZE")
    reconcile(n, p, u, "enriched")


def enrich_fulfillment(n, p, u):
    reconcile(n, p, u, "fulfillment-before")
    with conn(u, n) as c:
        if c.execute(
            "SELECT 1 FROM shipment WHERE code LIKE 'M7_PERF_SHIP_%' LIMIT 1"
        ).fetchone():
            raise RuntimeError(
                "Fulfillment capacity already exists; refusing overwrite"
            )
        c.execute("BEGIN")
        wh = c.execute(
            "SELECT warehouse_id FROM stockdocument WHERE code='M7_PERF_D_1'"
        ).fetchone()[0]
        day = "date '2023-01-01'+(n%1095)+7"
        at = "timestamptz '2023-01-01 08:00:00+08'+((n%1095)+7)*interval '1 day'"
        order_no = "((n-1)/5)+1"
        owner = "'" + str(wh) + "'::uuid"
        clone(
            c,
            "stockdocument",
            30000,
            dict(
                id=ident("fulfill_doc"),
                code="'M7_PERF_SHIP_'||n",
                request_id=ident("fulfill_doc_req"),
                warehouse_id=owner,
                kind="'sales_issue'",
                status="'confirmed'",
                business_date=day,
                source_description="'M7_PERF synthetic capacity shipment'",
                work_order_id="NULL",
                original_issue_id="NULL",
                created_by=ident("user", "1"),
                created_at=at,
                confirmed_at=at,
                version="1",
            ),
        )
        clone(
            c,
            "stockline",
            150000,
            dict(
                id=ident("fulfill_stockline"),
                document_id=ident("fulfill_doc", order_no),
                item_id=ident("item", "((n-1)%5000)+1"),
                item_code="'M7_PERF_I_'||(((n-1)%5000)+1)",
                item_name="'M7_PERF item '||(((n-1)%5000)+1)",
                quantity="1",
                unit_id="(SELECT unit_id FROM catalogitem WHERE code='M7_PERF_I_1')",
                unit_name="(SELECT u.name FROM unitofmeasure u JOIN catalogitem i ON i.unit_id=u.id WHERE i.code='M7_PERF_I_1')",
            ),
        )
        clone(
            c,
            "stockledger",
            150000,
            dict(
                id=ident("fulfill_ledger"),
                code="'M7_PERF_OUT_'||n",
                document_id=ident("fulfill_doc", order_no),
                line_id=ident("fulfill_stockline"),
                warehouse_id=owner,
                item_id=ident("item", "((n-1)%5000)+1"),
                business_type="'sales_issue'",
                source_code="'M7_PERF_SHIP_'||(" + order_no + ")",
                direction="-1",
                quantity="1",
                before_quantity="60-((n-1)/5000)",
                after_quantity="59-((n-1)/5000)",
                is_reversal="false",
                reversal_of="NULL",
                actor_id=ident("user", "1"),
                occurred_at=at.replace("(n%1095)", "((" + order_no + ")%1095)"),
                notes="'M7_PERF imported fulfillment capacity; not a workflow proof'",
                unit_name="(SELECT u.name FROM unitofmeasure u JOIN catalogitem i ON i.unit_id=u.id WHERE i.code='M7_PERF_I_1')",
            ),
        )
        clone(
            c,
            "shipment",
            30000,
            dict(
                id=ident("fulfill_shipment"),
                code="'M7_PERF_SHIP_'||n",
                request_id=ident("fulfill_ship_req"),
                order_id=ident("order"),
                stock_document_id=ident("fulfill_doc"),
                task_id=ident("task", "n*2"),
                department_id="(SELECT warehouse_department_id FROM orderrouting LIMIT 1)",
                customer_code="'M7_PERF_C_'||(((n-1)%5000)+1)",
                customer_name="'M7_PERF customer '||(((n-1)%5000)+1)",
                notes="'M7_PERF synthetic shipment snapshot; no actual shipment'",
            ),
        )
        clone(
            c,
            "shipmentline",
            150000,
            dict(
                id=ident("fulfill_shipline"),
                shipment_id=ident("fulfill_shipment", order_no),
                order_line_id=ident("orderline"),
                stock_line_id=ident("fulfill_stockline"),
            ),
        )
        clone(
            c,
            "financialbusiness",
            30000,
            dict(
                id=ident("fulfill_finance"),
                shipment_id=ident("fulfill_shipment"),
                order_id=ident("order"),
                amount="500",
                status="'confirmed'",
                created_by=ident("user", "1"),
                confirmed_by=ident("user", "1"),
                created_at=at,
                confirmed_at=at,
                version="1",
            ),
        )
        clone(
            c,
            "financialallocation",
            150000,
            dict(
                id=ident("fulfill_allocation"),
                business_id=ident("fulfill_finance", order_no),
                shipment_line_id=ident("fulfill_shipline"),
                order_line_id=ident("orderline"),
                amount="100",
            ),
        )
        clone(
            c,
            "payment",
            30000,
            dict(
                id=ident("fulfill_payment"),
                code="'M7_PERF_PAY_'||n",
                request_id=ident("fulfill_pay_req"),
                business_id=ident("fulfill_finance"),
                expense_id="NULL",
                direction="'receipt'",
                amount="250",
                currency="'CNY'",
                paid_on=day + "+1",
                method="'M7_PERF simulated receipt'",
                counterparty="'M7_PERF synthetic customer'",
                notes="'M7_PERF capacity import; not bank receipt'",
                status="'confirmed'",
                handler_id=ident("employee", "1"),
                created_by=ident("user", "1"),
                created_at=at,
                confirmed_at=at,
                reversal_of="NULL",
                version="1",
            ),
            "direction='receipt'",
        )
        c.execute(
            "UPDATE stockbalance SET quantity=30 WHERE warehouse_id=%s AND item_id IN(SELECT id FROM catalogitem WHERE code LIKE 'M7_PERF_I_%%')",
            (wh,),
        )
        c.execute(
            "UPDATE fulfillmenttask t SET status='received',received_by=md5('M7_PERF_user_1')::uuid,received_at=o.confirmed_at,department_id=CASE WHEN t.kind='warehouse' THEN (SELECT warehouse_department_id FROM orderrouting LIMIT 1) ELSE (SELECT production_department_id FROM orderrouting LIMIT 1) END FROM salesorder o WHERE t.order_id=o.id AND o.code LIKE 'M7_PERF_O_%' AND t.kind IN('warehouse','production')"
        )
        c.execute("COMMIT")
        c.execute("ANALYZE")
        counts = {
            t: c.execute(
                sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier(t))
            ).fetchone()[0]
            for t in [
                "salesorder",
                "salesorderline",
                "shipment",
                "shipmentline",
                "stockdocument",
                "stockline",
                "stockledger",
                "stockbalance",
                "financialbusiness",
                "financialallocation",
                "payment",
                "fulfillmenttask",
            ]
        }
    write(
        p / "fulfillment-capacity.json",
        dict(
            synthetic_snapshot=True,
            no_outbox_or_production_completion_claim=True,
            added_shipments=30000,
            added_lines=150000,
            added_ledger=150000,
            per_item_remaining="30",
            per_order_amount="500",
            per_order_paid="250",
            counts=counts,
        ),
    )
    reconcile(n, p, u, "fulfillment-after")


def pct(v, p):
    return sorted(v)[min(len(v) - 1, math.ceil(len(v) * p) - 1)]


def load(n, p, u, port, rounds, seconds=0):
    import psutil

    accounts = json.loads((p / "accounts.json").read_text())
    base = f"http://127.0.0.1:{port}"
    login_client = httpx.Client(timeout=30)
    tokens = []
    login = []
    for a in accounts[:25]:
        st = time.perf_counter()
        r = login_client.post(
            base + "/api/v1/login/access-token",
            data=dict(username=a["email"], password=a["password"]),
            timeout=30,
        )
        login.append((time.perf_counter() - st) * 1000)
        if r.status_code != 200:
            raise RuntimeError(f"Login status {r.status_code}")
        if r.headers.get("X-Perf-Database") != n:
            raise RuntimeError("HTTP server is not the selected isolated database")
        tokens.append(r.json()["access_token"])
    login_client.close()
    with conn(u, n) as c:
        customer = c.execute(
            "SELECT id FROM customer WHERE code='M7_PERF_C_1'"
        ).fetchone()[0]
        order = c.execute(
            "SELECT id FROM salesorder WHERE code='M7_PERF_O_1'"
        ).fetchone()[0]
    paths = dict(
        workbench="/workbench/summary",
        customers="/customers/?limit=20",
        customer_detail=f"/customers/{customer}",
        orders="/sales-orders/?limit=20",
        order_detail=f"/sales-orders/{order}",
        balances="/inventory/balances?limit=20",
        ledger="/inventory/ledger?limit=20",
        production="/production/work-orders?limit=20",
        dispatch="/dispatch-tasks/?limit=20",
        finance="/finance/business/?limit=20",
        services="/service-records/?limit=20",
        reports="/laboratory/reports?limit=20",
        history="/workbench/business?date_from=2023-01-01&date_to=2025-12-31&limit=20",
        overview="/workbench/business?limit=20",
    )
    paths["customer360"] = f"/customers/{customer}"
    api_process = psutil.Process(int((p / "server.pid").read_text()))
    api_process.cpu_percent()
    samples = []
    resources = []
    stop = threading.Event()

    def monitor():
        while not stop.wait(0.5):
            with conn(u, n) as c:
                connections = c.execute(
                    "SELECT count(*) FROM pg_stat_activity WHERE datname=%s", (n,)
                ).fetchone()[0]
            resources.append(
                dict(
                    at=time.time(),
                    cpu_percent=psutil.cpu_percent(),
                    api_rss_bytes=api_process.memory_info().rss,
                    api_cpu_percent=api_process.cpu_percent(),
                    memory_available=psutil.virtual_memory().available,
                    db_connections=connections,
                )
            )

    th = threading.Thread(target=monitor, daemon=True)
    th.start()
    started = time.time()

    def req(task, client):
        key, path, i = task
        st = time.perf_counter()
        try:
            r = client.get(
                base + "/api/v1" + path,
                headers={"Authorization": "Bearer " + tokens[i % 25]},
            )
            if key == "customer360":
                sql_total = int(r.headers.get("X-Perf-SQL-Count", 0))
                for suffix in [
                    f"/sales-orders/?customer_id={customer}&limit=10",
                    f"/shipments/?customer_id={customer}&limit=10",
                    f"/finance/business/?customer_id={customer}&limit=10",
                    f"/service-records/?customer_id={customer}&limit=10",
                    f"/feedback/?customer_id={customer}&limit=10",
                    f"/laboratory/?customer_id={customer}&limit=10",
                    f"/laboratory/reports?customer_id={customer}&limit=10",
                ]:
                    part = client.get(
                        base + "/api/v1" + suffix,
                        headers={"Authorization": "Bearer " + tokens[i % 25]},
                    )
                    sql_total += int(part.headers.get("X-Perf-SQL-Count", 0))
                    if part.status_code != 200:
                        r = part
                        break
                r.headers["X-Perf-SQL-Count"] = str(sql_total)
            return dict(
                endpoint=key,
                ms=(time.perf_counter() - st) * 1000,
                status=r.status_code,
                sql=r.headers.get("X-Perf-SQL-Count"),
            )
        except Exception as e:
            return dict(
                endpoint=key,
                ms=(time.perf_counter() - st) * 1000,
                status=0,
                error=type(e).__name__,
            )

    def actor(i):
        ordered = list(paths.items())
        ordered = ordered[i % len(ordered) :] + ordered[: i % len(ordered)]
        data = []
        with httpx.Client(timeout=45) as client:
            while True:
                for key, path in ordered:
                    st = time.time()
                    data.append(req((key, path, i), client))
                    if seconds:
                        time.sleep(max(0, 1 - (time.time() - st)))
                    if seconds and time.time() - started >= seconds:
                        return data
                if not seconds:
                    return data

    with futures.ThreadPoolExecutor(max_workers=25) as pool:
        for batch in pool.map(actor, range(rounds)):
            samples.extend(batch)
            write(
                p / "progress.json",
                dict(done=len(samples), total=rounds * len(paths), latest=batch[-1]),
            )
    stop.set()
    th.join(timeout=2)
    results = {}
    for k in paths:
        data = [x for x in samples if x["endpoint"] == k]
        v = [x["ms"] for x in data]
        target = (
            3000 if k in ["workbench", "history", "overview", "customer360"] else 1000
        )
        results[k] = dict(
            samples=len(v),
            p50_ms=pct(v, 0.5),
            p95_ms=pct(v, 0.95),
            p99_ms=pct(v, 0.99),
            errors=sum(x["status"] != 200 for x in data),
            sql_counts=sorted(set(str(x.get("sql")) for x in data)),
            target_ms=target,
        )
        results[k]["target_met"] = (
            results[k]["errors"] == 0 and results[k]["p95_ms"] <= target
        )
    report = dict(
        database=n,
        port=port,
        concurrency=25,
        distinct_users=25,
        seconds=time.time() - started,
        requested_stability_seconds=seconds,
        endpoints=results,
        login=dict(
            samples=25,
            p50_ms=pct(login, 0.5),
            p95_ms=pct(login, 0.95),
            p99_ms=pct(login, 0.99),
        ),
        hardware=dict(
            platform=platform.platform(),
            cpu=platform.processor(),
            logical_cpu=psutil.cpu_count(),
            physical_cpu=psutil.cpu_count(logical=False),
            ram_bytes=psutil.virtual_memory().total,
            psutil_version=psutil.__version__,
        ),
        resources=resources,
        samples=samples,
    )
    write(p / "load.json", report)
    reconcile(n, p, u, "after")
    print(
        json.dumps(
            {
                k: dict(
                    p95_ms=round(v["p95_ms"], 1),
                    errors=v["errors"],
                    met=v["target_met"],
                )
                for k, v in results.items()
            }
        )
    )


def stability_writes(n, p, u, v, port):
    run = uuid.uuid4().hex[:8]
    prefix = "M7_STAB_" + run.upper()
    password = secrets.token_urlsafe(30)
    from pwdlib import PasswordHash

    hashed = PasswordHash.recommended().hash(password)
    user_ids = [uuid.uuid4() for _ in range(25)]
    employee_ids = [uuid.uuid4() for _ in range(25)]

    def user_id(i):
        return user_ids[i]

    def employee_id(i):
        return employee_ids[i]

    customer, item, warehouse, role = [uuid.uuid4() for _ in range(4)]
    permissions = [
        "customers.read",
        "orders.read",
        "orders.price",
        "orders.create",
        "orders.update",
        "orders.confirm",
        "orders.cancel",
        "inventory.read",
        "inventory.receipt",
        "shipments.read",
        "shipments.create",
        "shipments.update",
        "shipments.confirm",
        "dispatch.read",
        "dispatch.ready",
        "finance.read",
    ]
    with conn(u, n) as c:
        c.execute("BEGIN")
        c.execute(
            "INSERT INTO role(id,name,permissions,customer_scope) VALUES(%s,%s,%s::json,%s)",
            (role, prefix, json.dumps(permissions), "all"),
        )
        for i in range(25):
            clone(
                c,
                "user",
                1,
                dict(
                    id="'" + str(user_id(i)) + "'::uuid",
                    email="'" + prefix.lower() + f"_{i}@perf.example.com" + "'",
                    hashed_password="'" + hashed + "'",
                    is_superuser="false",
                    is_active="true",
                ),
            )
            clone(
                c,
                "employee",
                1,
                dict(
                    id="'" + str(employee_id(i)) + "'::uuid",
                    user_id="'" + str(user_id(i)) + "'::uuid",
                    name="'" + prefix + f" employee {i}" + "'",
                    is_active="true",
                ),
            )
            c.execute("INSERT INTO employeerole VALUES(%s,%s)", (employee_id(i), role))
        clone(
            c,
            "customer",
            1,
            dict(
                id="'" + str(customer) + "'::uuid",
                code="'" + prefix + "_C" + "'",
                name="'" + prefix + " concurrency customer" + "'",
                sales_employee_id="'" + str(employee_id(0)) + "'::uuid",
                technical_employee_id="'" + str(employee_id(0)) + "'::uuid",
            ),
        )
        clone(
            c,
            "catalogitem",
            1,
            dict(
                id="'" + str(item) + "'::uuid",
                code="'" + prefix + "_I" + "'",
                name="'" + prefix + " concurrency item" + "'",
                is_stocked="true",
                is_sellable="true",
                is_production="true",
            ),
        )
        clone(
            c,
            "warehouse",
            1,
            dict(
                id="'" + str(warehouse) + "'::uuid",
                code="'" + prefix + "_W" + "'",
                name="'" + prefix + " concurrency warehouse" + "'",
                manager_id="'" + str(employee_id(0)) + "'::uuid",
                department_id="(SELECT department_id FROM employee WHERE id='"
                + str(employee_id(0))
                + "'::uuid)",
                warehouse_type="'general'",
                is_active="true",
            ),
        )
        c.execute("COMMIT")
    accounts = [
        dict(email=prefix.lower() + f"_{i}@perf.example.com", password=password)
        for i in range(25)
    ]
    write(p / (prefix + "-accounts.json"), accounts)
    base = f"http://127.0.0.1:{port}/api/v1"
    tokens = []
    checks = []

    def check(name, ok, **detail):
        checks.append(dict(check=name, passed=bool(ok), **detail))
        write(p / (prefix + "-result.json"), dict(prefix=prefix, checks=checks))
        if not ok:
            raise RuntimeError("Stability assertion failed: " + name)

    with httpx.Client(timeout=60) as client:
        for a in accounts:
            r = client.post(
                base + "/login/access-token",
                data=dict(username=a["email"], password=a["password"]),
            )
            check("new_actor_login", r.status_code == 200, status=r.status_code)
            if r.headers.get("X-Perf-Database") != n:
                raise RuntimeError("Wrong isolated server")
            tokens.append(r.json()["access_token"])

        def request(i, method, path, body):
            return client.request(
                method,
                base + path,
                headers={"Authorization": "Bearer " + tokens[i % 25]},
                json=body,
            )

        day = "2026-12-11"

        def order(i):
            body = dict(
                code=prefix + f"_O{i}",
                request_id=str(uuid.uuid4()),
                customer_id=str(customer),
                order_date=day,
                delivery_date=day,
                recipient="M7_STAB recipient",
                recipient_phone="000",
                delivery_address="M7_STAB simulated address",
                notes="M7_STAB actual concurrent API simulation",
                lines=[dict(item_id=str(item), quantity="1", unit_price="100")],
            )
            r = request(i, "POST", "/sales-orders/", body)
            return r

        with futures.ThreadPoolExecutor(max_workers=25) as pool:
            created = list(pool.map(order, range(25)))
        check(
            "25_concurrent_orders_created",
            all(r.status_code == 200 for r in created),
            statuses=[r.status_code for r in created],
        )
        orders = [r.json() for r in created]
        with futures.ThreadPoolExecutor(max_workers=25) as pool:
            confirmed = list(
                pool.map(
                    lambda pair: request(
                        pair[0],
                        "POST",
                        f"/sales-orders/{pair[1]['id']}/confirm",
                        dict(version=pair[1]["version"]),
                    ),
                    enumerate(orders),
                )
            )
        check(
            "25_concurrent_order_confirmations",
            all(r.status_code == 200 for r in confirmed),
        )
        orders = [r.json() for r in confirmed]
        r = request(
            0,
            "POST",
            "/inventory/documents",
            dict(
                code=prefix + "_RECEIPT",
                request_id=str(uuid.uuid4()),
                warehouse_id=str(warehouse),
                kind="receipt",
                business_date=day,
                source_description="M7_STAB concurrency receipt10",
                lines=[dict(item_id=str(item), quantity="10")],
            ),
        )
        check("receipt_draft", r.status_code == 200, status=r.status_code)
        stock = r.json()
        r = request(
            0,
            "POST",
            f"/inventory/documents/{stock['id']}/confirm",
            dict(version=stock["version"]),
        )
        check("receipt_confirm", r.status_code == 200, status=r.status_code)
        r = request(
            0,
            "POST",
            "/dispatch-tasks/ready",
            dict(order_id=orders[0]["id"], warehouse_id=str(warehouse)),
        )
        check("persistent_ready_deadline", r.status_code == 200, status=r.status_code)

        def shipment(i, obj):
            r = request(
                i,
                "POST",
                "/shipments/",
                dict(
                    code=prefix + "_SHIP_" + uuid.uuid4().hex[:8],
                    request_id=str(uuid.uuid4()),
                    order_id=obj["id"],
                    warehouse_id=str(warehouse),
                    shipping_date=day,
                    notes="M7_STAB actual concurrency",
                    lines=[dict(order_line_id=obj["lines"][0]["id"], quantity="1")],
                ),
            )
            return r

        drafts = [shipment(i, orders[0]) for i in range(25)]
        check(
            "same_order_25_drafts",
            all(r.status_code == 200 for r in drafts),
            statuses=[r.status_code for r in drafts],
        )

        def post_ship(pair):
            i, obj = pair
            return request(
                i,
                "POST",
                f"/shipments/{obj['id']}/actions/confirm",
                dict(version=obj["version"]),
            )

        with futures.ThreadPoolExecutor(max_workers=25) as pool:
            posted = list(pool.map(post_ship, enumerate([r.json() for r in drafts])))
        statuses = [r.status_code for r in posted]
        check(
            "same_order_only_one_winner",
            statuses.count(200) == 1 and statuses.count(409) == 24,
            statuses=statuses,
        )
        winner = next(r.json() for r in posted if r.status_code == 200)
        with futures.ThreadPoolExecutor(max_workers=25) as pool:
            replays = list(pool.map(post_ship, [(i, winner) for i in range(25)]))
        check("25_replays_idempotent", all(r.status_code == 200 for r in replays))
        different = [shipment(i + 1, obj) for i, obj in enumerate(orders[1:])]
        check("different_order_drafts", all(r.status_code == 200 for r in different))
        with futures.ThreadPoolExecutor(max_workers=25) as pool:
            posted2 = list(
                pool.map(post_ship, enumerate([r.json() for r in different]))
            )
        statuses = [r.status_code for r in posted2]
        check(
            "same_stock_9_remaining_winners",
            statuses.count(200) == 9 and statuses.count(409) == 15,
            statuses=statuses,
        )
        current_order = request(
            0, "GET", f"/sales-orders/{orders[0]['id']}", None
        ).json()
        r = request(
            0,
            "POST",
            f"/sales-orders/{orders[0]['id']}/cancel",
            dict(
                version=current_order["version"],
                reason="M7_STAB illegal shipped cancel test",
            ),
        )
        check(
            "shipped_order_cancel_rejected", r.status_code == 409, status=r.status_code
        )
        with conn(u, n) as c:
            balance = c.execute(
                "SELECT quantity FROM stockbalance WHERE warehouse_id=%s AND item_id=%s",
                (warehouse, item),
            ).fetchone()[0]
            sources = c.execute(
                "SELECT count(*),sum(b.amount) FROM financialbusiness b JOIN shipment sh ON sh.id=b.shipment_id WHERE sh.code LIKE %s",
                (prefix + "_SHIP_%",),
            ).fetchone()
        check(
            "stock_zero_and_ten_finance_sources",
            balance == 0 and sources[0] == 10 and sources[1] == 1000,
            balance=str(balance),
            sources=sources[0],
            amount=str(sources[1]),
        )
    reconcile(n, p, u, "stability-write-after")
    write(
        p / "stability-latest.json",
        dict(
            prefix=prefix,
            customer_id=str(customer),
            item_id=str(item),
            warehouse_id=str(warehouse),
            winner=winner["id"],
            order_ids=[o["id"] for o in orders],
            checks=checks,
        ),
    )


def disconnect_fault(n, p, u, port):
    account = json.loads((p / "accounts.json").read_text())[0]
    with httpx.Client(timeout=20) as client:
        login = client.post(
            f"http://127.0.0.1:{port}/api/v1/login/access-token",
            data=dict(username=account["email"], password=account["password"]),
        )
        if login.status_code != 200 or login.headers.get("X-Perf-Database") != n:
            raise RuntimeError("Wrong isolated HTTP server")
        headers = {"Authorization": "Bearer " + login.json()["access_token"]}
        with conn(u, n) as c:
            killed = c.execute(
                "SELECT count(*) FROM (SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname=current_database() AND pid<>pg_backend_pid() AND state='idle') x"
            ).fetchone()[0]
        statuses = [
            client.get(
                f"http://127.0.0.1:{port}/api/v1/customers/?limit=1", headers=headers
            ).status_code
            for _ in range(3)
        ]
    result = dict(
        terminated_only_own_perf_idle_connections=killed, request_statuses=statuses
    )
    write(p / ("disconnect-" + uuid.uuid4().hex[:8] + ".json"), result)
    print(json.dumps(result))
    if statuses != [200, 200, 200]:
        raise RuntimeError("Stale pooled connection surfaced to business request")


def serve(n, p, u, v, port, worker=False):
    if port not in (8001, 8002):
        raise RuntimeError("Only isolated local ports 8001/8002 are allowed")
    import contextvars
    import sys

    sys.path.insert(0, str(MAIN / "backend"))
    os.environ.update(v)
    os.environ["DATABASE_URL"] = u.set(database=n).render_as_string(hide_password=False)
    os.environ["BUSINESS_WORKER_ENABLED"] = "true" if worker else "false"
    from app.main import app
    from app.core.db import engine
    from app.modules.files import router as business_files
    import shutil

    attachment_root = p / "attachments"
    if not attachment_root.exists():
        shutil.copytree(
            MAIN / ".local/backups/20261210T191730Z_312a6f3b49/attachments",
            attachment_root,
        )
    business_files.ROOT = attachment_root
    from sqlalchemy import event

    counter = contextvars.ContextVar("perf_count", default=None)

    @event.listens_for(engine, "before_cursor_execute")
    def query_count(connection, cursor, statement, parameters, context, many):
        row = counter.get()
        if row is not None:
            row["n"] += 1
            if len(row["sql"]) < 350:
                row["sql"].append(statement)

    @app.middleware("http")
    async def metrics(request, call_next):
        row = {"n": 0, "sql": []}
        token = counter.set(row)
        started = time.perf_counter()
        try:
            response = await call_next(request)
            response.headers["X-Perf-SQL-Count"] = str(row["n"])
            response.headers["X-Perf-Database"] = n
            if time.perf_counter() - started > 1:
                with (p / "slow-queries.jsonl").open("a", encoding="utf-8") as stream:
                    stream.write(
                        json.dumps(
                            dict(
                                route=request.url.path,
                                seconds=time.perf_counter() - started,
                                count=row["n"],
                                sql=row["sql"],
                            )
                        )
                        + "\n"
                    )
            return response
        finally:
            counter.reset(token)

    (p / "server.pid").write_text(str(os.getpid()), encoding="utf-8")
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=port, access_log=False)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "action",
        choices=[
            "seed",
            "populate",
            "enrich",
            "enrich-fulfillment",
            "stability",
            "fault",
            "serve",
            "migrate",
            "load",
            "reconcile",
        ],
    )
    p.add_argument("--confirm-local", action="store_true")
    p.add_argument("--artifact", type=Path)
    p.add_argument("--port", type=int, default=8001)
    p.add_argument("--rounds", type=int, default=25)
    p.add_argument("--seconds", type=int, default=0)
    p.add_argument("--worker", action="store_true")
    a = p.parse_args()
    if not a.confirm_local:
        p.error("--confirm-local required")
    if (
        a.port not in (8001, 8002)
        or not 1 <= a.rounds <= 25
        or not 0 <= a.seconds <= 600
    ):
        p.error("Only ports 8001/8002 and 1..25 isolated actors allowed")
    v, u = config()
    if a.action == "seed":
        n = "river_perf_" + uuid.uuid4().hex[:16]
        d = MAIN / ".local/performance" / n
        d.mkdir(parents=True, exist_ok=False)
        write(d / "identity.json", dict(database=n, created_by_script=True))
        print("PERF_ARTIFACT", d, flush=True)
        seed(n, d, u, v)
        print("SEED_COMPLETE", n)
    else:
        d = a.artifact.resolve()
        if not d.is_relative_to((MAIN / ".local/performance").resolve()):
            raise RuntimeError("Wrong artifact root")
        identity = json.loads((d / "identity.json").read_text())
        n = identity["database"]
        if (
            not identity.get("created_by_script")
            or d.name != n
            or not re.fullmatch(r"river_perf_[0-9a-f]{16}", n)
        ):
            raise RuntimeError("Missing isolated identity")
        if a.action == "enrich-fulfillment":
            enrich_fulfillment(n, d, u)
        elif a.action == "fault":
            disconnect_fault(n, d, u, a.port)
        elif a.action == "stability":
            stability_writes(n, d, u, v, a.port)
        elif a.action == "serve":
            serve(n, d, u, v, a.port, a.worker)
        elif a.action == "migrate":
            env = dict(os.environ, **v)
            env["DATABASE_URL"] = u.set(database=n).render_as_string(
                hide_password=False
            )
            result = subprocess.run(
                ["uv", "run", "alembic", "upgrade", "head"],
                cwd=MAIN / "backend",
                env=env,
                capture_output=True,
            )
            (d / "migration.log").write_bytes(result.stdout + result.stderr)
            if result.returncode:
                raise RuntimeError("Isolated migration failed; inspect local log")
        elif a.action == "enrich":
            enrich(n, d, u)
        elif a.action == "populate":
            seed(n, d, u, v, restored=True)
        elif a.action == "load":
            load(n, d, u, a.port, a.rounds, a.seconds)
        else:
            reconcile(n, d, u, "manual")


if __name__ == "__main__":
    main()
