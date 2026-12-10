"""Validate M4.2 real source data -> M4.3 finance backfill in a disposable PostgreSQL database."""

import os
from pathlib import Path
import secrets
import subprocess
import sys
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal

from dotenv import dotenv_values
from sqlalchemy.engine import make_url
from sqlalchemy import Table, MetaData

ROOT = Path(__file__).resolve().parents[1]


def fixture(phase):
    sys.path.insert(0, str(ROOT / "backend"))
    from sqlmodel import Session, select, col
    from app.core.config import settings
    from app.core.db import engine
    from app.core.security import get_password_hash
    from app.models import User
    from app.modules.organization.models import Department, Employee
    from app.modules.customers.models import Customer
    from app.modules.catalog.models import CatalogItem, ItemCategory, UnitOfMeasure
    from app.modules.inventory.models import (
        Warehouse,
        StockDocument,
        StockLine,
        StockBalance,
        StockLedger,
    )
    from app.modules.inventory.service import apply_movement
    from app.modules.sales.models import (
        SalesOrder,
        SalesOrderLine,
        FulfillmentTask,
        OrderAction,
    )
    from app.modules.shipping.models import Shipment, ShipmentLine, ShippingEvent

    assert str(settings.DATABASE_URL.path).startswith("/river_upgrade_")
    with Session(engine) as session:

        def legacy_add(obj):
            table = Table(
                obj.__tablename__, MetaData(), autoload_with=session.connection()
            )
            values = {
                key: value for key, value in obj.model_dump().items() if key in table.c
            }
            session.execute(table.insert().values(**values))

        if phase == "seed":
            user = User(
                email="migration-only@example.invalid",
                hashed_password=get_password_hash(secrets.token_urlsafe(32)),
                is_superuser=True,
            )
            dept = Department(name="测试迁移部门")
            unit = UnitOfMeasure(name="件")
            category = ItemCategory(name="测试迁移成品")
            session.add_all([user, dept, unit, category])
            session.flush()
            employee = Employee(
                name="测试迁移员工", user_id=user.id, department_id=dept.id
            )
            session.add(employee)
            session.flush()
            warehouse = Warehouse(
                code="MIG-WH",
                name="测试迁移仓",
                warehouse_type="finished",
                manager_id=employee.id,
                department_id=dept.id,
            )
            item = CatalogItem(
                code="MIG-FG",
                name="测试迁移产品",
                specification="测试快照",
                category_id=category.id,
                unit_id=unit.id,
                is_sellable=True,
                is_production=True,
                is_stocked=True,
                created_by=user.id,
            )
            customer = Customer(
                code="MIG-C",
                name="测试迁移客户",
                category="测试",
                contact_name="测试联系人",
                phone="000",
                address="测试地址",
                sales_employee_id=employee.id,
                technical_employee_id=employee.id,
                created_by=user.id,
            )
            session.add_all([warehouse, item, customer])
            session.flush()
            order = SalesOrder(
                code="MIG-SO",
                request_id=uuid.uuid4(),
                request_hash="migration-fixture",
                customer_id=customer.id,
                customer_code=customer.code,
                customer_name=customer.name,
                sales_employee_id=employee.id,
                order_date=date(2026, 12, 1),
                delivery_date=date(2026, 12, 10),
                recipient="测试收货",
                recipient_phone="000",
                delivery_address="测试收货地址",
                status="confirmed",
                total_amount=Decimal("1.01"),
                created_by=user.id,
            )
            session.add(order)
            session.flush()
            line = SalesOrderLine(
                order_id=order.id,
                line_number=1,
                item_id=item.id,
                item_code=item.code,
                item_name=item.name,
                specification=item.specification,
                unit_name="件",
                quantity=Decimal("3"),
                unit_price=Decimal("0.335"),
                amount=Decimal("1.01"),
            )
            task = FulfillmentTask(
                order_id=order.id,
                department_id=dept.id,
                kind="warehouse",
                status="received",
            )
            session.add(line)
            legacy_add(task)
            session.flush()

            def document(code, kind, quantity):
                doc = StockDocument(
                    code=code,
                    request_id=uuid.uuid4(),
                    request_hash="migration-fixture",
                    warehouse_id=warehouse.id,
                    kind=kind,
                    business_date=date(2026, 12, 1),
                    source_description="明确测试升级来源",
                    created_by=user.id,
                )
                session.add(doc)
                session.flush()
                entry = StockLine(
                    document_id=doc.id,
                    item_id=item.id,
                    item_code=item.code,
                    item_name=item.name,
                    unit_id=unit.id,
                    unit_name="件",
                    quantity=Decimal(quantity),
                )
                session.add(entry)
                session.flush()
                return doc, entry

            initial, _ = document("MIG-INITIAL", "receipt", "3")
            apply_movement(session, user, initial)
            initial.status = "confirmed"
            session.add(initial)
            session.commit()
            for number, code in enumerate(("MIG-REVERSED", "MIG-A", "MIG-B", "MIG-C")):
                doc, entry = document(code, "sales_issue", "1")
                ship = Shipment(
                    code=code,
                    request_id=uuid.uuid4(),
                    request_hash="migration-fixture",
                    order_id=order.id,
                    stock_document_id=doc.id,
                    task_id=task.id,
                    department_id=dept.id,
                    customer_code=customer.code,
                    customer_name=customer.name,
                    sales_employee_id=employee.id,
                    recipient="测试收货",
                    recipient_phone="000",
                    delivery_address="测试地址",
                )
                session.add(ship)
                session.flush()
                session.add(
                    ShipmentLine(
                        shipment_id=ship.id,
                        order_line_id=line.id,
                        stock_line_id=entry.id,
                        specification=item.specification,
                    )
                )
                session.flush()
                apply_movement(session, user, doc)
                doc.status = "confirmed"
                doc.confirmed_at = datetime(2026, 12, 1, number, tzinfo=timezone.utc)
                doc.version = 2
                session.add(doc)
                legacy_add(ShippingEvent(shipment_id=ship.id, kind="confirm"))
                session.commit()
                if number == 0:
                    apply_movement(session, user, doc, True)
                    doc.status = "reversed"
                    doc.version = 3
                    session.add(doc)
                    legacy_add(ShippingEvent(shipment_id=ship.id, kind="reverse"))
                    session.commit()
            assert session.exec(select(StockBalance)).one().quantity == 0
            print(
                "PASS: real M4.2 stock sources seeded through unified movement service, 3 active + 1 reversed"
            )
        else:
            from app.modules.finance.models import (
                FinancialBusiness,
                FinancialAllocation,
            )
            from app.modules.shipping.service import post_shipment, create_shipment
            from app.modules.shipping.models import ShipmentCreate

            rows = session.exec(select(FinancialBusiness)).all()
            assert len(rows) == 3 and all(r.status == "pending" for r in rows)
            assert sorted(r.amount for r in rows) == [
                Decimal("0.33"),
                Decimal("0.34"),
                Decimal("0.34"),
            ]
            allocations = session.exec(select(FinancialAllocation)).all()
            assert sum((a.amount for a in allocations), Decimal("0")) == Decimal("1.01")
            reversed_ship = session.exec(
                select(Shipment).where(col(Shipment.code) == "MIG-REVERSED")
            ).one()
            assert all(r.shipment_id != reversed_ship.id for r in rows)
            user = session.exec(select(User)).one()
            order = session.exec(select(SalesOrder)).one()
            line = session.exec(select(SalesOrderLine)).one()
            warehouse = session.exec(select(Warehouse)).one()
            last = session.exec(
                select(Shipment).where(col(Shipment.code) == "MIG-C")
            ).one()
            post_shipment(
                session,
                user,
                last.id,
                "reverse",
                OrderAction(version=2, reason="升级后源冲销"),
            )
            new = create_shipment(
                session,
                user,
                ShipmentCreate(
                    code="MIG-NEW",
                    request_id=uuid.uuid4(),
                    order_id=order.id,
                    warehouse_id=warehouse.id,
                    shipping_date=date(2026, 12, 10),
                    lines=[{"order_line_id": line.id, "quantity": "1"}],
                ),
            )
            post_shipment(session, user, new.id, "confirm", OrderAction(version=1))
            post_shipment(session, user, new.id, "confirm", OrderAction(version=1))
            session.expire_all()
            current = session.exec(
                select(FinancialBusiness).where(
                    col(FinancialBusiness.status) != "cancelled"
                )
            ).all()
            assert len(current) == 3 and sum(
                (r.amount for r in current), Decimal("0")
            ) == Decimal("1.01")
            assert session.exec(select(StockBalance)).one().quantity == 0
            net = sum(
                (
                    row.direction * row.quantity
                    for row in session.exec(select(StockLedger)).all()
                ),
                Decimal("0"),
            )
            assert net == 0
            print(
                "PASS: backfill unique/pending, reversed source excluded, 0.335 tail=1.01; post-upgrade reverse/reissue/replay stock and finance reconcile"
            )


def main():
    if len(sys.argv) == 2:
        fixture(sys.argv[1])
        return
    import psycopg
    from psycopg import sql

    values = dotenv_values(ROOT / ".env")
    url = make_url(values["DATABASE_URL"])
    if url.host != "127.0.0.1" or url.port != 55439 or url.database != "river_dev":
        raise SystemExit("Refusing non-local upgrade validation")
    name = "river_upgrade_" + uuid.uuid4().hex[:12]
    env = dict(os.environ, **{k: v for k, v in values.items() if v is not None})
    env["DATABASE_URL"] = url.set(database=name).render_as_string(hide_password=False)
    env["BUSINESS_WORKER_ENABLED"] = "false"
    with psycopg.connect(
        url.set(drivername="postgresql", database="postgres").render_as_string(
            hide_password=False
        ),
        autocommit=True,
    ) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        try:
            for args in (
                ["uv", "run", "alembic", "upgrade", "2651c489f211"],
                [sys.executable, str(Path(__file__).resolve()), "seed"],
                ["uv", "run", "alembic", "upgrade", "head"],
                [sys.executable, str(Path(__file__).resolve()), "verify"],
            ):
                subprocess.run(args, cwd=ROOT / "backend", env=env, check=True)
        finally:
            assert name.startswith("river_upgrade_")
            admin.execute(
                sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name))
            )


if __name__ == "__main__":
    main()
