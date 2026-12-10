"""Project-local consistent PostgreSQL + immutable attachment backup/recovery exercise.

Never points tests at river_dev and never overwrites an existing database or directory.
Secrets are loaded locally and passed to subprocesses through environment variables only.
"""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

import psycopg
from dotenv import dotenv_values
from psycopg import sql
from psycopg.rows import dict_row
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parents[1]
BACKUPS = ROOT / ".local/backups"
ATTACHMENTS = ROOT / ".local/attachments"
PG_BIN = Path("D:/PostgreSQL/18/bin")


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def checksum(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def configuration():
    values = {k: v for k, v in dotenv_values(ROOT / ".env").items() if v is not None}
    values.update(
        {k: v for k, v in os.environ.items() if k in values or k == "DATABASE_URL"}
    )
    url = make_url(values["DATABASE_URL"])
    if url.host != "127.0.0.1" or url.port != 55439 or url.database != "river_dev":
        raise RuntimeError("Only the designated local river_dev source is allowed")
    return values, url


def pg_environment(values, url, database):
    env = dict(os.environ, **values)
    env.update(
        PGHOST=url.host,
        PGPORT=str(url.port),
        PGUSER=url.username or "postgres",
        PGDATABASE=database,
        PGPASSWORD=url.password or "",
    )
    return env


def connect(url, database=None):
    return psycopg.connect(
        url.set(
            drivername="postgresql", database=database or url.database
        ).render_as_string(hide_password=False),
        autocommit=True,
        row_factory=dict_row,
    )


def table_inventory(connection):
    tables = connection.execute(
        "SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY tablename"
    ).fetchall()
    result = {}
    for entry in tables:
        table = entry["tablename"]
        digest = hashlib.sha256()
        count = 0
        # JSONB canonicalizes keys; sorting covers tables without a primary key too.
        with connection.cursor() as cursor:
            cursor.execute(
                sql.SQL(
                    "SELECT to_jsonb(t)::text AS row FROM public.{} t ORDER BY to_jsonb(t)::text"
                ).format(sql.Identifier(table))
            )
            while rows := cursor.fetchmany(500):
                for row in rows:
                    digest.update(row["row"].encode("utf-8") + b"\n")
                    count += 1
        result[table] = {"count": count, "sha256": digest.hexdigest()}
    return result


def run_local(command, env, log):
    completed = subprocess.run(command, env=env, cwd=ROOT, capture_output=True)
    log.write_bytes(completed.stdout + completed.stderr)
    if completed.returncode:
        raise RuntimeError(f"Local subprocess failed; see {log}")


def backup(values, url):
    BACKUPS.mkdir(parents=True, exist_ok=True)
    folder = BACKUPS / (
        datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        + "_"
        + uuid.uuid4().hex[:10]
    )
    folder.mkdir(exist_ok=False)
    files = folder / "attachments"
    files.mkdir()
    result = {
        "status": "in_progress",
        "source_database": "river_dev",
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    write_json(folder / "manifest.json", result)
    try:
        with connect(url) as connection:
            connection.execute("BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY")
            try:
                snapshot = connection.execute(
                    "SELECT pg_export_snapshot() AS snapshot"
                ).fetchone()["snapshot"]
                result["tables"] = table_inventory(connection)
                result["alembic_versions"] = [
                    row["version_num"]
                    for row in connection.execute(
                        "SELECT version_num FROM alembic_version"
                    ).fetchall()
                ]
                metadata = connection.execute(
                    "SELECT id,object_type,object_id,size,sha256 FROM businessattachment ORDER BY id"
                ).fetchall()
                result["attachments"] = []
                for row in metadata:
                    ident = uuid.UUID(str(row["id"])).hex
                    source, target = ATTACHMENTS / ident, files / ident
                    if not source.is_file() or source.stat().st_size != row["size"]:
                        raise RuntimeError(
                            "A source attachment is missing or has an invalid size"
                        )
                    before = checksum(source)
                    if row["sha256"] and row["sha256"] != before:
                        raise RuntimeError("A source attachment checksum is invalid")
                    shutil.copy2(source, target)
                    if checksum(target) != before or checksum(source) != before:
                        raise RuntimeError(
                            "An immutable attachment changed during backup"
                        )
                    result["attachments"].append(
                        {
                            "id": str(row["id"]),
                            "object_type": row["object_type"],
                            "object_id": str(row["object_id"]),
                            "size": row["size"],
                            "sha256": before,
                        }
                    )
                run_local(
                    [
                        str(PG_BIN / "pg_dump.exe"),
                        "--format=custom",
                        "--no-owner",
                        "--no-privileges",
                        "--snapshot=" + snapshot,
                        "--file=" + str(folder / "database.dump"),
                    ],
                    pg_environment(values, url, "river_dev"),
                    folder / "pg_dump.log",
                )
            finally:
                connection.execute("ROLLBACK")
        result["dump_sha256"] = checksum(folder / "database.dump")
        result["git_commit"] = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        result["working_tree_dirty"] = bool(
            subprocess.run(
                ["git", "status", "--porcelain"],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=True,
            ).stdout.strip()
        )
        result["verification_scripts_sha256"] = {
            filename: checksum(ROOT / "scripts" / filename)
            for filename in ("backup_restore.py", "m6_recovery_verify.py")
        }
        result["consistency"] = (
            "pg_export_snapshot + same-snapshot table digests/attachment metadata + pg_dump --snapshot; immutable UUID files copied and checked"
        )
        result["status"] = "complete"
        write_json(folder / "manifest.json", result)
        return folder
    except Exception as error:
        result["status"] = "failed"
        result["error_type"] = type(error).__name__
        write_json(folder / "manifest.json", result)
        raise


def validate_backup(folder):
    folder = folder.resolve()
    if not folder.is_relative_to(BACKUPS.resolve()) or not folder.is_dir():
        raise RuntimeError(
            "Recovery accepts only an existing project-local backup directory"
        )
    data = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    if (
        data.get("status") != "complete"
        or checksum(folder / "database.dump") != data["dump_sha256"]
    ):
        raise RuntimeError("Backup is incomplete or its dump checksum is invalid")
    for file in data["attachments"]:
        path = folder / "attachments" / uuid.UUID(file["id"]).hex
        if (
            not path.is_file()
            or path.stat().st_size != file["size"]
            or checksum(path) != file["sha256"]
        ):
            raise RuntimeError("Backup attachment integrity validation failed")
    return data


def restore(values, url, folder):
    data = validate_backup(folder)
    name = "river_restore_" + uuid.uuid4().hex[:16]
    work = folder / name
    work.mkdir(exist_ok=False)
    restored_files = work / "attachments"
    shutil.copytree(folder / "attachments", restored_files)
    result = {
        "status": "in_progress",
        "database": name,
        "backup": str(folder),
        "attachments": str(restored_files),
    }
    write_json(work / "result.json", result)
    with connect(url, "postgres") as admin:
        if admin.execute(
            "SELECT 1 FROM pg_database WHERE datname=%s", (name,)
        ).fetchone():
            raise RuntimeError("Refusing to overwrite an existing database")
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    try:
        run_local(
            [
                str(PG_BIN / "pg_restore.exe"),
                "--no-owner",
                "--no-privileges",
                "--exit-on-error",
                "--dbname=" + name,
                str(folder / "database.dump"),
            ],
            pg_environment(values, url, name),
            work / "pg_restore.log",
        )
        with connect(url, name) as connection:
            recovered = table_inventory(connection)
        if recovered != data["tables"]:
            raise RuntimeError(
                "Recovered table counts or complete row digests differ from the snapshot"
            )
        result["table_count"] = len(recovered)
        result["row_count"] = sum(t["count"] for t in recovered.values())
        result["attachment_count"] = len(data["attachments"])
        env = dict(os.environ, **values)
        env["DATABASE_URL"] = url.set(database=name).render_as_string(
            hide_password=False
        )
        env["BUSINESS_WORKER_ENABLED"] = "false"
        env["RECOVERY_ARTIFACT_DIR"] = str(work)
        env["RECOVERY_ATTACHMENTS"] = str(restored_files)
        run_local(
            [sys.executable, str(ROOT / "scripts/m6_recovery_verify.py")],
            env,
            work / "verification.log",
        )
        result["verification"] = json.loads(
            (work / "verification.json").read_text(encoding="utf-8")
        )
        if result["verification"]["status"] != "passed":
            raise RuntimeError("Restored application validation failed")
        result["status"] = "passed"
        result["database_retained"] = True
        write_json(work / "result.json", result)
        return work
    except Exception as error:
        result["status"] = "failed"
        result["error_type"] = type(error).__name__
        result["database_retained"] = True
        write_json(work / "result.json", result)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["backup", "restore", "exercise"])
    parser.add_argument("--confirm-local", action="store_true")
    parser.add_argument("--backup-dir", type=Path)
    args = parser.parse_args()
    if not args.confirm_local:
        parser.error(
            "--confirm-local is required; only the designated local development cluster is supported"
        )
    values, url = configuration()
    for executable in ("pg_dump.exe", "pg_restore.exe"):
        if not (PG_BIN / executable).is_file():
            raise RuntimeError("Required PostgreSQL 18 tools were not found")
    if args.action == "restore":
        if not args.backup_dir:
            parser.error("restore requires --backup-dir")
        folder = args.backup_dir.resolve()
    else:
        folder = backup(values, url)
    print("BACKUP", folder)
    if args.action != "backup":
        work = restore(values, url, folder)
        print("RECOVERY_RESULT", work / "result.json")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        # Avoid echoing driver URLs, environment values, passwords or tokens.
        print(
            "FAILED",
            type(error).__name__,
            "Inspect the local artifact manifest/logs",
            file=sys.stderr,
        )
        raise SystemExit(1) from None
