"""Create an isolated Windows PostgreSQL development cluster; never touch services.

Run once in a fresh checkout using `python scripts/bootstrap_local.py`.
Secrets are written only to ignored local files. Requires installed PostgreSQL binaries.
"""

import argparse
import os
from pathlib import Path
import secrets
import subprocess


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pg-bin", type=Path, default=Path("D:/PostgreSQL/18/bin"))
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    local = root / ".local"
    data = local / "postgres"
    if data.exists():
        raise SystemExit(
            "Cluster already exists; use pg_ctl start. No data was changed."
        )
    if (root / ".env").exists():
        raise SystemExit(
            "Existing .env preserved. Bootstrap requires a fresh checkout."
        )
    local.mkdir(exist_ok=True)
    password = secrets.token_hex(24)
    secret = secrets.token_hex(32)
    admin = secrets.token_hex(20)
    pwfile = local / "init-password"
    pwfile.write_text(password, encoding="utf-8")
    try:
        subprocess.run(
            [
                str(args.pg_bin / "initdb.exe"),
                "-D",
                str(data),
                "-U",
                "postgres",
                "--pwfile",
                str(pwfile),
                "--auth=scram-sha-256",
                "--encoding=UTF8",
                "--locale=C",
            ],
            check=True,
        )
    finally:
        pwfile.unlink(missing_ok=True)
    with (data / "postgresql.conf").open("a", encoding="utf-8") as f:
        f.write(
            "\nlisten_addresses = '127.0.0.1'\nport = 55439\ntimezone = 'Asia/Shanghai'\n"
        )
    (root / ".env").write_text(
        f"FASTAPI_ENV=development\nPROJECT_NAME=RiverShaoxing\nSECRET_KEY={secret}\nFIRST_SUPERUSER=admin@example.com\nFIRST_SUPERUSER_PASSWORD={admin}\nPOSTGRES_PASSWORD={password}\nDATABASE_URL=postgresql://postgres:{password}@127.0.0.1:55439/river_dev\nSMTP_HOST=localhost\nSMTP_PORT=11025\nSMTP_TLS=False\nEMAILS_FROM_EMAIL=info@example.com\n",
        encoding="utf-8",
    )
    subprocess.run(
        [
            str(args.pg_bin / "pg_ctl.exe"),
            "-D",
            str(data),
            "-l",
            str(local / "postgres.log"),
            "-w",
            "start",
        ],
        check=True,
    )
    env = dict(os.environ, PGPASSWORD=password)
    for name in ("river_dev", "river_test"):
        subprocess.run(
            [
                str(args.pg_bin / "createdb.exe"),
                "-h",
                "127.0.0.1",
                "-p",
                "55439",
                "-U",
                "postgres",
                name,
            ],
            env=env,
            check=True,
        )
    print(
        "Local cluster and river_dev/river_test ready. Credentials are in ignored .env."
    )


if __name__ == "__main__":
    main()
