"""Validate fresh PostgreSQL migrations and milestone rollback in a disposable database."""

import os
from pathlib import Path
import subprocess
import uuid

from dotenv import dotenv_values
import psycopg
from psycopg import sql
from sqlalchemy.engine import make_url

root = Path(__file__).resolve().parents[1]
values = dotenv_values(root / ".env")
url = make_url(values["DATABASE_URL"])
if url.host != "127.0.0.1" or url.port != 55439 or url.database != "river_dev":
    raise SystemExit(
        "Refusing migration checks outside project-local development cluster"
    )
name = "river_migration_" + uuid.uuid4().hex[:12]
admin_url = url.set(drivername="postgresql", database="postgres").render_as_string(
    hide_password=False
)
with psycopg.connect(admin_url, autocommit=True) as admin:
    admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    try:
        env = dict(os.environ, **{k: v for k, v in values.items() if v is not None})
        env["DATABASE_URL"] = url.set(database=name).render_as_string(
            hide_password=False
        )
        for args in (
            ["upgrade", "head"],
            ["check"],
            ["downgrade", "7a2989c3fa3a"],
            ["upgrade", "head"],
            ["check"],
            ["downgrade", "96c024ca6201"],
            ["upgrade", "head"],
            ["check"],
            ["downgrade", "2d9db4efa7ef"],
            ["upgrade", "head"],
            ["check"],
            ["downgrade", "3b9752de6764"],
            ["upgrade", "head"],
            ["check"],
            ["downgrade", "de2228d4a26c"],
            ["upgrade", "head"],
            ["check"],
            ["downgrade", "2651c489f211"],
            ["upgrade", "head"],
            ["check"],
            ["downgrade", "82fbb8c04035"],
            ["upgrade", "head"],
            ["check"],
            ["downgrade", "895b9b72cb56"],
            ["upgrade", "head"],
            ["check"],
            ["downgrade", "87ea12d5c099"],
            ["upgrade", "head"],
            ["check"],
            ["downgrade", "11749449e108"],
            ["upgrade", "head"],
            ["check"],
            ["downgrade", "4c710e5860b5"],
            ["upgrade", "head"],
            ["check"],
            ["downgrade", "a794719f0ee0"],
            ["upgrade", "head"],
            ["check"],
            ["downgrade", "fe56fa70289e"],
            ["upgrade", "head"],
            ["check"],
        ):
            subprocess.run(
                ["uv", "run", "alembic", *args],
                cwd=root / "backend",
                env=env,
                check=True,
            )
        print(
            "PASS: fresh upgrade, M7, M6.1, M5.3, M5.2, M5.1, M4.3, M4.2, M4.1, M3.3, M3.2, M3.1, M2 and M1 downgrade/re-upgrade, all schema checks"
        )
    finally:
        admin.execute(
            sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name))
        )
