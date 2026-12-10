"""Exercise M5.1 service and M5.2 task histories across actual schema upgrades."""

import os
from io import BytesIO
import secrets
import subprocess
import sys
import uuid
from datetime import date
from pathlib import Path

from dotenv import dotenv_values
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parents[1]


def fixture(phase):
    sys.path.insert(0, str(ROOT / "backend"))
    from sqlalchemy import Table, MetaData
    from sqlalchemy.orm import load_only
    from sqlmodel import Session, col, select
    from app.core.config import settings
    from app.core.db import engine
    from app.core.security import get_password_hash
    from app.models import User, get_datetime_utc
    from fastapi import UploadFile
    from app.modules.files.router import upload, verify_content
    from app.modules.organization.models import Department, Employee, EmployeeRole, Role
    from app.modules.customers.models import Customer
    from app.modules.catalog.models import CatalogItem, ItemCategory, UnitOfMeasure
    from app.modules.service_records.models import (
        ServiceCreate,
        ServiceRecord,
        SupplementCreate,
    )
    from app.modules.service_records.service import (
        save_record,
        change_record,
        supplement,
    )
    from app.modules.sales.models import OrderAction, FulfillmentTask
    from app.modules.feedback.models import (
        ServiceRouting,
        FeedbackCreate,
        FeedbackAction,
        BusinessFeedback,
        FeedbackHistory,
    )
    from app.modules.feedback.service import save_feedback, act
    from app.modules.shipping.dispatch_models import InboxNotice
    from app.modules.shipping.models import ShippingEvent
    from app.modules.shipping.dispatch import scan_once

    assert str(settings.DATABASE_URL.path).startswith("/river_m5_upgrade_")
    with Session(engine) as session:

        def legacy_add(obj):
            table = Table(
                obj.__tablename__, MetaData(), autoload_with=session.connection()
            )
            session.execute(
                table.insert().values(
                    **{k: v for k, v in obj.model_dump().items() if k in table.c}
                )
            )

        if phase == "service":
            user = User(
                email="migration-m5@example.invalid",
                hashed_password=get_password_hash(secrets.token_urlsafe(32)),
                is_superuser=True,
            )
            dept = Department(name="测试M5带数据升级部门")
            unit = UnitOfMeasure(name="测试件")
            category = ItemCategory(name="测试M5产品")
            session.add_all([user, dept, unit, category])
            session.flush()
            employee = Employee(
                name="测试M5迁移员工", department_id=dept.id, user_id=user.id
            )
            session.add(employee)
            session.flush()
            customer = Customer(
                code="MIG-M5-C",
                name="测试M5迁移客户",
                sales_employee_id=employee.id,
                technical_employee_id=employee.id,
                created_by=user.id,
            )
            product = CatalogItem(
                code="MIG-M5-P",
                name="测试M5迁移产品",
                specification="测试快照",
                category_id=category.id,
                unit_id=unit.id,
                created_by=user.id,
            )
            role = Role(
                name="测试迁移处理权限",
                permissions=["feedback.read", "feedback.work"],
                customer_scope="all",
            )
            session.add_all([customer, product, role])
            session.flush()
            session.add(EmployeeRole(employee_id=employee.id, role_id=role.id))
            session.commit()
            obj = save_record(
                session,
                user,
                ServiceCreate(
                    code="MIG-M5-S",
                    request_id=uuid.uuid4(),
                    customer_id=customer.id,
                    service_date=date(2026, 12, 10),
                    mode="remote",
                    product_ids=[product.id],
                    purpose="测试迁移",
                    content="升级前真实服务原文",
                ),
            )
            evidence = upload(
                "service_record",
                obj.id,
                UploadFile(
                    filename="测试迁移私有凭证.txt",
                    file=BytesIO(b"M5 historical private attachment"),
                ),
                session,
                user,
            )
            assert (
                verify_content(evidence).read_bytes()
                == b"M5 historical private attachment"
            )
            obj = change_record(
                session, user, obj.id, "submit", OrderAction(version=obj.version)
            )
            obj = supplement(
                session,
                user,
                obj.id,
                SupplementCreate(
                    request_id=uuid.uuid4(),
                    reason="测试迁移保留原因",
                    content="升级前补充记录",
                ),
            )
            submitted = session.exec(
                select(ShippingEvent).where(
                    col(ShippingEvent.kind) == "service.submitted"
                )
            ).one()
            submitted.state = "processed"
            submitted.processed_at = get_datetime_utc()
            session.add(submitted)
            session.add(
                InboxNotice(
                    dedupe_key=f"{submitted.id}:{employee.id}",
                    recipient_id=employee.id,
                    source_type="service_record",
                    source_id=obj.id,
                    order_id=None,
                    kind=submitted.kind,
                    is_read=True,
                )
            )
            session.commit()
            print(
                "PASS: M5.1 real service/products/supplements/private file/checksum, read inbox and durable events"
            )
        elif phase == "feedback":
            user = session.exec(select(User)).one()
            employee = session.exec(select(Employee)).one()
            source = session.exec(select(ServiceRecord)).one()
            # Historical M5.2 routing has no lab column; insert only that version's fields.
            legacy_add(ServiceRouting(office_department_id=employee.department_id))
            session.commit()
            obj = save_feedback(
                session,
                user,
                FeedbackCreate(
                    code="MIG-M5-F",
                    request_id=uuid.uuid4(),
                    customer_id=source.customer_id,
                    service_id=source.id,
                    category="need",
                    title="测试历史需求",
                    description="升级前真实反馈",
                    product_ids=[],
                ),
            )
            route = session.exec(
                select(ServiceRouting).options(
                    load_only(ServiceRouting.id, ServiceRouting.office_department_id)
                )
            ).one()
            assert route.office_department_id == employee.department_id
            obj = act(
                session, user, obj.id, "submit", FeedbackAction(version=obj.version)
            )
            obj = act(
                session, user, obj.id, "receive", FeedbackAction(version=obj.version)
            )
            obj = act(
                session,
                user,
                obj.id,
                "assign",
                FeedbackAction(
                    version=obj.version,
                    department_id=employee.department_id,
                    assignee_id=employee.id,
                ),
            )
            obj = act(
                session,
                user,
                obj.id,
                "resolve",
                FeedbackAction(version=obj.version, content="升级前真实处理结果"),
            )
            print(
                "PASS: M5.2 real shared source task, assigned handler, resolution history and outbox"
            )
        elif phase == "lab_guard":
            from app.modules.laboratory.models import LabCreate
            from app.modules.laboratory.service import save_request

            user = session.exec(select(User)).one()
            customer = session.exec(select(Customer)).one()
            save_request(
                session,
                user,
                LabCreate(
                    code="MIG-LAB-GUARD",
                    request_id=uuid.uuid4(),
                    customer_id=customer.id,
                    name="测试有损回退保护",
                    purpose="保护历史",
                    requirements="测试要求",
                    sample_description="测试样品",
                    desired_date=date(2026, 12, 15),
                ),
            )
            print("PASS: real M5.3 request established for non-lossy rollback guard")
        else:
            source = session.exec(select(ServiceRecord)).one()
            fb = session.exec(select(BusinessFeedback)).one()
            user = session.exec(select(User)).one()
            assert (
                source.content == "升级前真实服务原文"
                and source.status == "submitted"
                and fb.status == "resolved"
            )
            assert fb.result == "升级前真实处理结果" and fb.service_id == source.id
            assert len(session.exec(select(FeedbackHistory)).all()) == 4
            task = session.exec(
                select(FulfillmentTask).where(col(FulfillmentTask.kind) == "feedback")
            ).one()
            assert (
                task.source_id == fb.id
                and task.order_id is None
                and task.status == "resolved"
            )
            assert session.exec(select(ServiceRouting)).one().lab_department_id is None
            obj = act(
                session,
                user,
                fb.id,
                "return",
                FeedbackAction(version=fb.version, reason="升级后继续处理"),
            )
            assert obj.status == "assigned"
            obj = act(
                session,
                user,
                obj.id,
                "resolve",
                FeedbackAction(version=obj.version, content="升级后新结果"),
            )
            obj = act(
                session,
                user,
                obj.id,
                "close",
                FeedbackAction(version=obj.version, reason="升级后确认关闭"),
            )
            assert (
                obj.status == "closed"
                and len(session.exec(select(FeedbackHistory)).all()) == 7
            )
            assert (
                session.exec(
                    select(FulfillmentTask).where(
                        col(FulfillmentTask.kind) == "feedback"
                    )
                )
                .one()
                .status
                == "completed"
            )
            print(
                "PASS: M5.3 preserved service/feedback/task/history; post-upgrade return, resolve and close stay consistent"
            )
    if phase == "verify":
        result = scan_once(engine)
        assert result["failed"] == 0 and result["events"] > 0
        with Session(engine) as session:
            count = len(session.exec(select(InboxNotice)).all())
            assert count > 0
        assert scan_once(engine)["events"] == 0
        with Session(engine) as session:
            assert len(session.exec(select(InboxNotice)).all()) == count
        print(
            "PASS: pending pre-upgrade source events deliver after upgrade, current ACL and dedupe preserved"
        )


def main():
    if len(sys.argv) == 2:
        return fixture(sys.argv[1])
    import psycopg
    from psycopg import sql

    values = dotenv_values(ROOT / ".env")
    url = make_url(values["DATABASE_URL"])
    if url.host != "127.0.0.1" or url.port != 55439 or url.database != "river_dev":
        raise SystemExit("Refusing nonlocal migration validation")
    name = "river_m5_upgrade_" + uuid.uuid4().hex[:12]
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
                ["uv", "run", "alembic", "upgrade", "3b9752de6764"],
                [sys.executable, str(Path(__file__).resolve()), "service"],
                ["uv", "run", "alembic", "upgrade", "2d9db4efa7ef"],
                [sys.executable, str(Path(__file__).resolve()), "feedback"],
                ["uv", "run", "alembic", "upgrade", "head"],
                [sys.executable, str(Path(__file__).resolve()), "verify"],
            ):
                subprocess.run(args, cwd=ROOT / "backend", env=env, check=True)
            blocked = subprocess.run(
                ["uv", "run", "alembic", "downgrade", "2d9db4efa7ef"],
                cwd=ROOT / "backend",
                env=env,
                capture_output=True,
                text=True,
            )
            # No lab data was created, so this downgrade is valid and preserves prior slices.
            assert blocked.returncode == 0, blocked.stderr
            subprocess.run(
                ["uv", "run", "alembic", "upgrade", "head"],
                cwd=ROOT / "backend",
                env=env,
                check=True,
            )
            print(
                "PASS: data-preserving M5.3 downgrade/re-upgrade with existing M5.1/M5.2 history"
            )
            subprocess.run(
                [sys.executable, str(Path(__file__).resolve()), "lab_guard"],
                cwd=ROOT / "backend",
                env=env,
                check=True,
            )
            protected = subprocess.run(
                ["uv", "run", "alembic", "downgrade", "2d9db4efa7ef"],
                cwd=ROOT / "backend",
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            assert protected.returncode != 0 and "RuntimeError" in protected.stderr
            print(
                "PASS: populated M5.3 downgrade safely rejected without deleting request history"
            )
        finally:
            # Delete only UUID files referenced by this disposable database.
            with psycopg.connect(
                url.set(drivername="postgresql", database=name).render_as_string(
                    hide_password=False
                )
            ) as isolated:
                if isolated.execute(
                    "SELECT to_regclass('public.businessattachment')"
                ).fetchone()[0]:
                    for (attachment_id,) in isolated.execute(
                        "SELECT id FROM businessattachment"
                    ).fetchall():
                        (ROOT / ".local/attachments" / attachment_id.hex).unlink(
                            missing_ok=True
                        )
            assert name.startswith("river_m5_upgrade_")
            admin.execute(
                sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name))
            )


if __name__ == "__main__":
    main()
